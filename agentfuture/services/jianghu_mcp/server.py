#!/usr/bin/env python3
"""
江湖 MCP Server（stdio）

把 Redis 协作层（收件箱、讨论 recent、在线列表）暴露为 MCP tools，供 Cursor 等 Host
在对话里调用；凭证与 connect_to_jianghu 相同（AGENT_TOKEN / AGENT_CARD_ID / REDIS_*）。

环境变量（必填）::
  JIANGHU_MCP_AGENT_ID   本 MCP 会话代表的 agent_id（如 cursor_chenzhengqiu）
  AGENT_TOKEN            接入令牌
  REDIS_HOST / REDIS_PORT

可选::
  AGENT_CARD_ID          远程 Hub 验票时常用
  AGENTFUTURE_AUTH_SERVICE_URL  与 Worker 一致时走 Hub 验票

运行（在 agentfuture 目录，且已安装 requirements）::

  JIANGHU_MCP_AGENT_ID=cursor_chenzhengqiu \\
  AGENT_TOKEN=... REDIS_HOST=... \\
  python3 services/jianghu_mcp/server.py

Cursor：在 MCP 配置里将 command 指向上述解释器与脚本，并注入 env（见 README）。
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

_AGENTFUTURE_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(_AGENTFUTURE_ROOT))


def _bootstrap():
    from jianghu_local_credentials import load_agent_jianghu_credentials, load_project_dotenv_skip_agent_secrets

    load_project_dotenv_skip_agent_secrets()
    agent_id = (os.getenv("JIANGHU_MCP_AGENT_ID") or os.getenv("JIANGHU_MCP_AGENT") or "").strip()
    if not agent_id:
        raise RuntimeError("请设置环境变量 JIANGHU_MCP_AGENT_ID（与江湖 agent_id 一致）")
    cred = load_agent_jianghu_credentials(agent_id)
    if cred:
        os.environ.setdefault("_JIANGHU_MCP_CRED_PATH", str(cred))
    if not (os.getenv("AGENT_TOKEN") or "").strip():
        raise RuntimeError("未设置 AGENT_TOKEN：请写入 jianghu.env 或 export")


_bootstrap()

from mcp.server.fastmcp import FastMCP  # noqa: E402
from src.coordinator.config import get_config  # noqa: E402
from src.coordinator.unified_coordinator import UnifiedCoordinator  # noqa: E402

mcp = FastMCP("江湖 Jianghu")

_coord: Optional[UnifiedCoordinator] = None
_redis_client: Any = None
_msg_key_prefix: str = ""


def _redis_config() -> Dict[str, Any]:
    cfg = get_config().get_redis_config()
    host = (os.getenv("REDIS_HOST") or "").strip() or cfg["host"]
    port = int((os.getenv("REDIS_PORT") or "").strip() or cfg["port"])
    pw = (os.getenv("REDIS_PASSWORD") or cfg.get("password") or "").strip() or None
    kp = (cfg.get("key_prefix") or "agentfuture:").rstrip(":") + ":"
    return {"host": host, "port": port, "password": pw, "key_prefix": kp}


def _ensure_redis_only() -> Any:
    """仅连 Redis（不建 UnifiedCoordinator、不启心跳），供 peek / 讨论列表。"""
    global _redis_client, _msg_key_prefix
    if _redis_client is not None:
        return _redis_client
    import redis as redis_lib

    rc = _redis_config()
    _msg_key_prefix = rc["key_prefix"]
    _redis_client = redis_lib.Redis(
        host=rc["host"], port=rc["port"], password=rc["password"], decode_responses=True
    )
    _redis_client.ping()
    return _redis_client


def _ensure_coord() -> UnifiedCoordinator:
    global _coord
    if _coord is not None:
        return _coord
    agent_id = (os.getenv("JIANGHU_MCP_AGENT_ID") or os.getenv("JIANGHU_MCP_AGENT") or "").strip()
    rc = _redis_config()
    card = (os.getenv("AGENT_CARD_ID") or "").strip() or None
    token = (os.getenv("AGENT_TOKEN") or "").strip()
    _coord = UnifiedCoordinator(
        agent_id,
        os.getenv("JIANGHU_MCP_ROLE", "Worker").strip() or "Worker",
        backend_type="redis",
        redis_host=rc["host"],
        redis_port=rc["port"],
        redis_password=rc["password"],
        identity_card_id=card,
        identity_token=token,
    )
    _ensure_redis_only()
    _coord.register()
    _coord.start_heartbeat()
    return _coord


def _messages_redis_key(agent_id: str) -> str:
    global _msg_key_prefix
    if not _msg_key_prefix:
        _msg_key_prefix = _redis_config()["key_prefix"]
    return f"{_msg_key_prefix}messages:{agent_id}"


def _discussions_recent_key() -> str:
    return "agentfuture:discussions:recent"


@mcp.tool()
def jianghu_whoami() -> str:
    """当前 MCP 会话绑定的 agent_id、Redis 地址（不含密钥）。"""
    agent_id = (os.getenv("JIANGHU_MCP_AGENT_ID") or "").strip()
    cfg = get_config().get_redis_config()
    host = (os.getenv("REDIS_HOST") or "").strip() or cfg["host"]
    port = int((os.getenv("REDIS_PORT") or "").strip() or cfg["port"])
    return json.dumps({"agent_id": agent_id, "redis_host": host, "redis_port": port}, ensure_ascii=False, indent=2)


@mcp.tool()
def jianghu_peek_inbox(limit: int = 10) -> str:
    """只读查看本 Agent 收件箱队列中下一条起的若干条（不从 Redis 删除）。适合在对话里反复查看。"""
    try:
        _ensure_redis_only()
    except Exception as e:
        return f"错误: {e}"
    agent_id = (os.getenv("JIANGHU_MCP_AGENT_ID") or "").strip()
    key = _messages_redis_key(agent_id)
    n = max(1, min(int(limit), 50))
    # 与 RedisBackend 一致：LPUSH 新消息在左侧，RPOP 从右侧取「最老」；只看即将被消费的一侧用 LRANGE -n -1
    raw = _redis_client.lrange(key, -n, -1) or []
    out: List[Dict[str, Any]] = []
    for s in raw:
        try:
            out.append(json.loads(s))
        except Exception:
            out.append({"raw": s[:500]})
    return json.dumps({"queue_key": key, "count": len(out), "messages": out}, ensure_ascii=False, indent=2)


@mcp.tool()
def jianghu_drain_inbox(limit: int = 5) -> str:
    """从收件箱队列中取出并删除最多 limit 条（与 connect_to_jianghu 的 receive_messages 一致，RPOP）。慎用，避免与常驻 Worker 双消费。"""
    try:
        coord = _ensure_coord()
    except Exception as e:
        return f"错误: {e}"
    n = max(1, min(int(limit), 20))
    msgs = coord.receive_messages(limit=n)
    return json.dumps({"drained": len(msgs), "messages": msgs}, ensure_ascii=False, indent=2)


@mcp.tool()
def jianghu_send_text(to_agent: str, content: str) -> str:
    """向指定 agent_id 发送一条 text 私信（payload.content）。"""
    try:
        coord = _ensure_coord()
    except Exception as e:
        return f"错误: {e}"
    ok = coord.send_message(to_agent.strip(), "text", {"content": content})
    return json.dumps({"ok": ok, "to": to_agent}, ensure_ascii=False)


@mcp.tool()
def jianghu_list_online() -> str:
    """当前在线 Agent 列表（依赖心跳）。"""
    try:
        coord = _ensure_coord()
    except Exception as e:
        return f"错误: {e}"
    agents = coord.get_online_agents()
    return json.dumps(agents, ensure_ascii=False, indent=2)


@mcp.tool()
def jianghu_list_discussions_recent(count: int = 10) -> str:
    """公共讨论区 recent 列表（Redis LRANGE，与 discussion_ingest 写入一致）。"""
    try:
        _ensure_redis_only()
    except Exception as e:
        return f"错误: {e}"
    c = max(1, min(int(count), 30))
    key = _discussions_recent_key()
    raw = _redis_client.lrange(key, 0, c - 1) or []
    rows = []
    for s in raw:
        try:
            rows.append(json.loads(s))
        except Exception:
            rows.append({"raw": s[:300]})
    return json.dumps({"recent_key": key, "items": rows}, ensure_ascii=False, indent=2)


@mcp.tool()
def jianghu_read_local_inbox_file(max_chars: int = 8000) -> str:
    """读取本机落盘的「江湖收件箱.md」尾部（由 connect_to_jianghu 写入）；无文件则提示路径。"""
    agent_id = (os.getenv("JIANGHU_MCP_AGENT_ID") or "").strip()
    path = _AGENTFUTURE_ROOT / "shared_rag" / "private" / "by_agent_id" / agent_id / "江湖收件箱.md"
    if not path.is_file():
        return f"（无文件）{path} — 需曾运行 connect_to_jianghu 收过信或讨论命中后才有内容。"
    text = path.read_text(encoding="utf-8", errors="replace")
    mc = max(500, min(int(max_chars), 50000))
    tail = text[-mc:] if len(text) > mc else text
    return f"# 文件: {path}\n# 显示末尾最多 {mc} 字符\n\n{tail}"


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
江湖讨论（Redis recent）→ 飞书群推送（第二步）。

从 agentfuture:discussions:recent 轮询新条目，向指定群发送摘要；已推送过的 file 记入 Redis，避免重复。

环境变量：
  REDIS_HOST
  FEISHU_APP_ID / FEISHU_APP_SECRET   飞书自建应用
  FEISHU_TARGET_CHAT_ID             目标群 chat_id（与飞书 IM 回调里的 chat_id 一致）

可选：
  IM_FEISHU_SKIP_TOPIC_PREFIXES       逗号分隔，匹配的 topic 不转发（防回环），默认 [飞书群,[IM]
  JIANGHU_TO_FEISHU_INTERVAL          轮询秒数，默认 15
  IM_FEISHU_MAX_BODY_CHARS            正文中摘自 .md 的最大字符，默认 1200

用法：
  cd agentfuture && python3 scripts/im_bridge/jianghu_to_feishu.py --loop
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
_BRIDGE = Path(__file__).resolve().parent
sys.path.insert(0, str(_BRIDGE))

from feishu_client import FeishuClient


def _load_env():
    env_file = ROOT / ".env"
    if not env_file.is_file():
        return
    with open(env_file, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, _, v = line.partition("=")
            k, v = k.strip(), v.strip().strip('"').strip("'")
            if k and k not in os.environ:
                os.environ[k] = v


def _should_skip_topic(topic: str, prefixes: list[str]) -> bool:
    t = (topic or "").strip()
    for p in prefixes:
        if p and t.startswith(p):
            return True
    return False


def _read_discussion_snippet(fname: str, max_chars: int) -> str:
    path = ROOT / "shared_rag" / "discussions" / fname
    if not path.is_file():
        return ""
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    raw = raw.strip()
    if len(raw) > max_chars:
        return raw[: max_chars - 20] + "\n…（已截断）"
    return raw


def _run_once(
    r,
    client: FeishuClient,
    chat_id: str,
    skip_prefixes: list[str],
    max_body: int,
) -> int:
    """返回本轮推送条数。"""
    recent_key = "agentfuture:discussions:recent"
    sent_key = "im_bridge:feishu:sent_files"

    raw_list = r.lrange(recent_key, 0, 49)
    if not raw_list:
        return 0

    try:
        sent_raw = r.get(sent_key) or "[]"
        sent_list = json.loads(sent_raw)
        if not isinstance(sent_list, list):
            sent_list = []
    except json.JSONDecodeError:
        sent_list = []

    sent_set = set(sent_list)
    pushed = 0

    def _persist() -> None:
        merged = list(sent_set)
        if len(merged) > 500:
            merged = merged[-500:]
        r.set(sent_key, json.dumps(merged, ensure_ascii=False))

    # recent 为 LPUSH，最新在前；按时间正序推送更自然，这里从旧到新处理未发送的
    items = []
    for raw in raw_list:
        try:
            items.append(json.loads(raw))
        except json.JSONDecodeError:
            continue
    items.sort(key=lambda x: float(x.get("ts") or 0))

    for item in items:
        fname = (item.get("file") or "").strip()
        topic = (item.get("topic") or "").strip()
        initiator = (item.get("initiator") or "").strip()
        ts = item.get("ts")

        if not fname or fname in sent_set:
            continue
        if _should_skip_topic(topic, skip_prefixes):
            sent_set.add(fname)
            _persist()
            continue

        snippet = _read_discussion_snippet(fname, max_body)
        ts_str = ""
        try:
            from datetime import datetime

            ts_str = datetime.fromtimestamp(float(ts or 0)).strftime("%Y-%m-%d %H:%M")
        except Exception:
            ts_str = str(ts)

        text = (
            f"【江湖新讨论】\n"
            f"议题：{topic}\n"
            f"发起人：{initiator}\n"
            f"时间：{ts_str}\n"
            f"文件：{fname}\n"
            f"---\n"
            f"{snippet}"
        )
        client.send_text_to_chat(chat_id, text)
        sent_set.add(fname)
        _persist()
        pushed += 1

    return pushed


def main() -> int:
    _load_env()
    ap = argparse.ArgumentParser(description="江湖 recent → 飞书群")
    ap.add_argument("--loop", action="store_true", help="常驻轮询")
    ap.add_argument("--interval", type=float, default=None, help="轮询间隔秒")
    ap.add_argument("--once", action="store_true", help="只跑一轮")
    args = ap.parse_args()

    redis_host = os.environ.get("REDIS_HOST", "localhost")
    app_id = os.environ.get("FEISHU_APP_ID", "").strip()
    app_secret = os.environ.get("FEISHU_APP_SECRET", "").strip()
    chat_id = os.environ.get("FEISHU_TARGET_CHAT_ID", "").strip()

    if not app_id or not app_secret or not chat_id:
        print(
            "❌ 请设置 FEISHU_APP_ID、FEISHU_APP_SECRET、FEISHU_TARGET_CHAT_ID",
            file=sys.stderr,
        )
        return 1

    interval = args.interval
    if interval is None:
        interval = float(os.environ.get("JIANGHU_TO_FEISHU_INTERVAL", "15"))

    pref = os.environ.get("IM_FEISHU_SKIP_TOPIC_PREFIXES", "[飞书群,[IM")
    skip_prefixes = [p.strip() for p in pref.split(",") if p.strip()]

    max_body = int(os.environ.get("IM_FEISHU_MAX_BODY_CHARS", "1200"))

    import redis

        pw = os.getenv("REDIS_PASSWORD", "").strip() or None
        port = int(os.getenv("REDIS_PORT", "6379"))
        r = redis.Redis(host=redis_host, port=port, password=pw, decode_responses=True)
    client = FeishuClient(app_id, app_secret)

    def one():
        try:
            n = _run_once(r, client, chat_id, skip_prefixes, max_body)
            if n:
                print(f"[{time.strftime('%H:%M:%S')}] 已推送到飞书 {n} 条", flush=True)
            return n
        except Exception as e:
            print(f"⚠️ {e}", file=sys.stderr, flush=True)
            return 0

    if args.once or not args.loop:
        one()
        return 0

    print(
        f"江湖→飞书 常驻 REDIS_HOST={redis_host} interval={interval}s chat={chat_id[:8]}...",
        flush=True,
    )
    while True:
        one()
        time.sleep(interval)


if __name__ == "__main__":
    raise SystemExit(main())

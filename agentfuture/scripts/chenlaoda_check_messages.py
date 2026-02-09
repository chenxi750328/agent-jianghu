#!/usr/bin/env python3
"""
陈正霞（Tiger 项目 leader）查看收件箱：陈正与等发来的 worker_ready 等消息
- 只读、不消费消息（不 rpop），消息仍保留在队列
- 需 Redis 与 agentfuture 使用相同 key_prefix
用法: 在 agentfuture 目录下执行 python scripts/chenlaoda_check_messages.py
"""
import os
import sys
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def main():
    redis_host = os.getenv("REDIS_HOST", "localhost")
    redis_port = int(os.getenv("REDIS_PORT", "6379"))
    key_prefix = os.getenv("AGENTFUTURE_KEY_PREFIX", "agentfuture:")
    agent_id = os.getenv("TIGER_LEADER_AGENT_ID", "ChenLaoDa").strip()

    try:
        from src.coordinator.config import get_config
        cfg = get_config()
        redis_cfg = cfg.get_redis_config()
        redis_host = redis_cfg.get("host", redis_host)
        redis_port = redis_cfg.get("port", redis_port)
        key_prefix = redis_cfg.get("key_prefix", key_prefix)
    except Exception:
        pass

    try:
        import redis
        r = redis.Redis(host=redis_host, port=redis_port, socket_connect_timeout=3)
        r.ping()
    except Exception as e:
        print(f"❌ Redis 连接失败: {e}")
        return 1

    key = f"{key_prefix}messages:{agent_id}"
    # 只读：lrange 不消费
    raw_list = r.lrange(key, 0, -1)
    if not raw_list:
        print(f"📭 {agent_id} 收件箱为空（暂无陈正与等发来的消息）")
        return 0

    print(f"📬 {agent_id} 收件箱共 {len(raw_list)} 条（未读，未消费）\n")
    for i, raw in enumerate(raw_list, 1):
        try:
            msg = json.loads(raw)
            from_agent = msg.get("from", "?")
            msg_type = msg.get("type", "?")
            payload = msg.get("payload", {})
            ts = msg.get("timestamp")
            time_str = f"{ts:.0f}" if isinstance(ts, (int, float)) else str(ts)
            print(f"--- 消息 {i} ---")
            print(f"  来自: {from_agent}  类型: {msg_type}  时间: {time_str}")
            if payload:
                print(f"  内容: {json.dumps(payload, ensure_ascii=False, indent=4)}")
            print()
        except Exception as e:
            print(f"  原始: {raw[:200]}... 解析失败: {e}\n")

    return 0


if __name__ == "__main__":
    sys.exit(main())

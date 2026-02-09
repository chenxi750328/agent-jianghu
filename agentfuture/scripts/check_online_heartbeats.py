#!/usr/bin/env python3
"""查看当前 Redis 里有哪些 Agent 有心跳（状态页「在线」= 有心跳 key 且 60 秒 TTL 内）。"""
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

def main():
    redis_host = os.environ.get("REDIS_HOST", "localhost")
    try:
        import redis
        r = redis.Redis(host=redis_host, port=6379, decode_responses=True)
        r.ping()
    except Exception as e:
        print(f"❌ Redis 连接失败 ({redis_host}:6379): {e}")
        return 1

    prefix = "agentfuture:"
    pattern = f"{prefix}heartbeat:*"
    keys = list(r.scan_iter(match=pattern))
    print(f"Redis ({redis_host}) 内 heartbeat 键数量: {len(keys)}")
    if not keys:
        print("  无人有心跳，状态页会显示 0 人在线。")
        print("  请确认陈正霞/陈正与/master 常驻进程在运行，且 REDIS_HOST 与生成本页的机器一致。")
        return 0

    for key in sorted(keys):
        agent_id = key.replace(prefix + "heartbeat:", "")
        ttl = r.ttl(key)
        ts = r.get(key)
        ts_str = f" ({time.strftime('%H:%M:%S', time.localtime(float(ts)))})" if ts else ""
        print(f"  - {agent_id}  TTL={ttl}s{ts_str}")
    print("\n若只有 2 个而陈正霞/陈正与/master 应都在线：请检查未显示的那位是否与本机用同一 Redis（REDIS_HOST），且 60 秒内发过心跳。")
    return 0

if __name__ == "__main__":
    sys.exit(main())

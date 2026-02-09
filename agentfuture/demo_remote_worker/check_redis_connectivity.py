#!/usr/bin/env python3
"""
远程 Redis 连通性检查：与 remote_worker.py 相同的连接逻辑，用于在「模拟 Worker 接入」流程中
复现陈灵码/陈正与发现的远程 Redis 问题（Connection reset by peer）。

用法:
  REDIS_HOST=172.28.29.154 REDIS_PORT=6379 python3 check_redis_connectivity.py

若失败会打印与主仓库 Issue #1 一致的排查指引（redis.conf：protected-mode / bind）。
"""
import os
import sys

try:
    import redis
except ImportError:
    print("请先安装: pip install redis")
    sys.exit(1)

def main():
    host = os.getenv("REDIS_HOST", "localhost")
    port = int(os.getenv("REDIS_PORT", "6379"))

    print("检查远程 Redis 连通性:", host + ":" + str(port))
    try:
        r = redis.Redis(host=host, port=port, decode_responses=True, socket_connect_timeout=5)
        r.ping()
        print("OK: Redis 可用，模拟 Worker 可接入")
        return 0
    except redis.ConnectionError as e:
        print("FAIL: Redis 不可用:", e)
        print("")
        print("与陈灵码/陈正与遇到的远程接入问题一致。若为 Connection reset by peer：")
        print("  需在 Redis 所在机器（如 172.28.29.154）上改 redis.conf 任选其一：")
        print("  - protected-mode no 并重启（仅内网/可信环境）")
        print("  - bind 0.0.0.0 或 bind 172.28.29.154，并视情况配合 protected-mode/密码")
        print("  - requirepass 设置密码，客户端带密码连接（推荐公网/跨网段）")
        print("详见主仓库 Issue #1 与 docs/江湖Issue跟踪_远程接入Redis.md")
        return 1

if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""
盟主心跳常驻脚本
后台运行，每 60 秒发送一次心跳，保持盟主始终在线
"""
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

def main():
    import redis
    redis_host = os.getenv("REDIS_HOST", "localhost")
    r = redis.Redis(host=redis_host, port=6379, decode_responses=True)
    
    agent_id = "master_001"
    prefix = "agentfuture"
    interval = 60  # 秒
    
    # 首次：确保 agents 数据存在
    agent_key = f"{prefix}:agents:{agent_id}"
    if not r.exists(agent_key):
        r.hset(agent_key, mapping={
            "agent_id": agent_id,
            "agent_name": "江湖盟主",
            "role": "Master",
            "status": "online",
            "current_task": "江湖治理",
            "last_heartbeat": str(time.time()),
        })
        print(f"🏮 盟主 {agent_id} 身份已注册")
    
    print(f"🏮 盟主心跳常驻启动，每 {interval} 秒刷新")
    print(f"   按 Ctrl+C 停止")
    
    try:
        while True:
            heartbeat_key = f"{prefix}:heartbeat:{agent_id}"
            r.set(heartbeat_key, str(time.time()))
            r.expire(heartbeat_key, 300)
            ts = time.strftime("%H:%M:%S", time.localtime())
            print(f"   [{ts}] 💓 心跳已发送")
            time.sleep(interval)
    except KeyboardInterrupt:
        print("\n🏮 盟主心跳已停止")

if __name__ == "__main__":
    main()

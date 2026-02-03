#!/usr/bin/env python3
# 模拟远端 Worker：仅依赖 Redis，不依赖江湖本地代码。
# 入口：GitHub 主仓库 README / AGENT_ACCESS_INFO。
# 若 Connection reset by peer 见主仓库 Issue #1。
import json
import os
import sys
import time

try:
    import redis
except ImportError:
    print("请先安装: pip install redis")
    sys.exit(1)

KEY_PREFIX = "agentfuture:"
HEARTBEAT_TTL = 60


def main():
    host = os.getenv("REDIS_HOST", "localhost")
    port = int(os.getenv("REDIS_PORT", "6379"))
    agent_id = os.getenv("REMOTE_AGENT_ID", "demo_remote_worker_001")
    role = "Worker"

    print("模拟远端 Worker:", agent_id)
    print("Redis:", host + ":" + str(port))
    print("---")

    try:
        r = redis.Redis(host=host, port=port, decode_responses=True)
        r.ping()
        print("Redis 连接成功")
    except redis.ConnectionError as e:
        print("Redis 连接失败:", e)
        print("若为 Connection reset by peer，见主仓库 Issue #1")
        sys.exit(1)

    def key(s):
        return KEY_PREFIX + s

    now = time.time()
    agent_key = key("agents:" + agent_id)
    r.hset(agent_key, mapping={
        "agent_id": agent_id,
        "role": role,
        "status": "idle",
        "registered_at": str(now),
        "last_heartbeat": str(now),
        "current_task": "",
    })
    r.setex(key("heartbeat:" + agent_id), HEARTBEAT_TTL, str(now))
    print("已注册:", agent_id, role)

    step = 0
    while True:
        step += 1
        try:
            r.setex(key("heartbeat:" + agent_id), HEARTBEAT_TTL, str(time.time()))
            r.hset(agent_key, "last_heartbeat", str(time.time()))

            result = r.brpoplpush(
                key("tasks:pending"),
                key("tasks:assigned:" + agent_id),
                timeout=2,
            )
            if result:
                task = json.loads(result)
                task_id = task.get("task_id") or task.get("id", "?")
                task["assigned_to"] = agent_id
                task["assigned_at"] = time.time()
                task["status"] = "assigned"
                assigned_key = key("tasks:assigned:" + agent_id)
                r.lrem(assigned_key, 1, result)
                r.lpush(assigned_key, json.dumps(task))
                print("领取任务:", task_id)
                r.lrem(assigned_key, 1, json.dumps(task))
                task["status"] = "completed"
                task["completed_at"] = time.time()
                task["result"] = {"demo": True, "agent_id": agent_id}
                r.lpush(key("tasks:completed"), json.dumps(task))
                print("完成任务:", task_id)
            elif step % 15 == 0:
                print("心跳 #" + str(step) + " 无新任务")
        except redis.ConnectionError as e:
            print("连接异常:", e)
            break
        time.sleep(2)
    print("退出.")


if __name__ == "__main__":
    main()

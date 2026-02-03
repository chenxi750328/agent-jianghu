#!/usr/bin/env python3
"""
Redis 协议键名与数据结构单元测试：与 RedisBackend / demo_remote_worker 约定一致。
使用 fakeredis，不依赖真实 Redis。验证键前缀、键名、任务结构。
"""
import json
import time
import pytest

try:
    import fakeredis
except ImportError:
    pytest.skip("需要 fakeredis: pip install fakeredis", allow_module_level=True)

# 与 src/coordinator/redis_backend.py、demo_remote_worker/remote_worker.py 一致
KEY_PREFIX = "agentfuture:"


def _key(s: str) -> str:
    return KEY_PREFIX + s


@pytest.fixture
def r():
    return fakeredis.FakeRedis(decode_responses=True)


def test_key_prefix():
    assert KEY_PREFIX == "agentfuture:"
    assert _key("agents:x") == "agentfuture:agents:x"
    assert _key("tasks:pending") == "agentfuture:tasks:pending"
    assert _key("heartbeat:x") == "agentfuture:heartbeat:x"


def test_agent_registration_keys(r):
    agent_id = "test_agent_001"
    now = str(time.time())
    agent_key = _key(f"agents:{agent_id}")
    r.hset(agent_key, mapping={
        "agent_id": agent_id,
        "role": "Worker",
        "status": "idle",
        "registered_at": now,
        "last_heartbeat": now,
        "current_task": "",
    })
    assert r.exists(agent_key)
    assert r.hget(agent_key, "role") == "Worker"


def test_heartbeat_key(r):
    agent_id = "test_agent_001"
    key = _key(f"heartbeat:{agent_id}")
    r.setex(key, 60, str(time.time()))
    assert r.exists(key)
    assert r.ttl(key) > 0


def test_task_keys_and_structure(r):
    pending_key = _key("tasks:pending")
    task = {
        "task_id": "task_001",
        "description": "测试",
        "type": "test",
        "status": "pending",
        "created_at": time.time(),
    }
    r.lpush(pending_key, json.dumps(task))
    assert r.llen(pending_key) == 1
    raw = r.rpop(pending_key)
    parsed = json.loads(raw)
    assert parsed.get("task_id") == "task_001"
    assert "task_id" in parsed
    # 兼容仅 id 无 task_id 的格式
    task_legacy = {"id": "legacy_001", "type": "test"}
    r.lpush(pending_key, json.dumps(task_legacy))
    raw2 = r.rpop(pending_key)
    parsed2 = json.loads(raw2)
    assert parsed2.get("id") == "legacy_001"


def test_assigned_and_completed_keys(r):
    agent_id = "worker_001"
    assigned_key = _key(f"tasks:assigned:{agent_id}")
    completed_key = _key("tasks:completed")
    task = {"task_id": "t1", "status": "completed", "result": {}}
    r.lpush(assigned_key, json.dumps(task))
    r.lrem(assigned_key, 1, json.dumps(task))
    r.lpush(completed_key, json.dumps(task))
    assert r.llen(assigned_key) == 0
    assert r.llen(completed_key) == 1

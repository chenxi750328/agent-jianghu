#!/usr/bin/env python3
"""
模拟远端 Worker 的自动测试：使用 fakeredis，不依赖真实 Redis。
验证协议行为：注册、心跳、领任务、完成任务 与江湖 Redis 后端一致。
"""
import json
import os
import time
import pytest

try:
    import redis
    import fakeredis
except ImportError as e:
    pytest.skip("需要 redis 与 fakeredis: pip install redis fakeredis", allow_module_level=True)

# 使用与 remote_worker 相同的常量
KEY_PREFIX = "agentfuture:"
HEARTBEAT_TTL = 60


def _key(s: str) -> str:
    return KEY_PREFIX + s


def _one_cycle(r, agent_id: str, poll_timeout: int = 1) -> tuple:
    """
    执行一轮：心跳 + 尝试领任务，不循环。
    返回 (did_heartbeat, received_task_or_none)。
    poll_timeout=1 避免 fakeredis 下 timeout=0 阻塞。
    """
    agent_key = _key("agents:" + agent_id)
    r.setex(_key("heartbeat:" + agent_id), HEARTBEAT_TTL, str(time.time()))
    r.hset(agent_key, "last_heartbeat", str(time.time()))

    result = r.brpoplpush(
        _key("tasks:pending"),
        _key("tasks:assigned:" + agent_id),
        timeout=poll_timeout,
    )
    if not result:
        return (True, None)

    task = json.loads(result)
    task_id = task.get("task_id") or task.get("id", "?")
    task["assigned_to"] = agent_id
    task["assigned_at"] = time.time()
    task["status"] = "assigned"
    assigned_key = _key("tasks:assigned:" + agent_id)
    r.lrem(assigned_key, 1, result)
    r.lpush(assigned_key, json.dumps(task))
    r.lrem(assigned_key, 1, json.dumps(task))
    task["status"] = "completed"
    task["completed_at"] = time.time()
    task["result"] = {"demo": True, "agent_id": agent_id}
    r.lpush(_key("tasks:completed"), json.dumps(task))
    return (True, task)


def _register(r, agent_id: str, role: str = "Worker") -> None:
    now = time.time()
    agent_key = _key("agents:" + agent_id)
    r.hset(agent_key, mapping={
        "agent_id": agent_id,
        "role": role,
        "status": "idle",
        "registered_at": str(now),
        "last_heartbeat": str(now),
        "current_task": "",
    })
    r.setex(_key("heartbeat:" + agent_id), HEARTBEAT_TTL, str(now))


@pytest.fixture
def fake_redis():
    # decode_responses=True 与 remote_worker / RedisBackend 一致
    r = fakeredis.FakeRedis(decode_responses=True)
    yield r
    r.flushall()


def test_register_and_heartbeat(fake_redis):
    agent_id = "test_worker_001"
    _register(fake_redis, agent_id)
    assert fake_redis.exists(_key("agents:" + agent_id))
    assert fake_redis.exists(_key("heartbeat:" + agent_id))
    info = fake_redis.hgetall(_key("agents:" + agent_id))
    assert info.get("agent_id") == agent_id
    assert info.get("role") == "Worker"


def test_receive_and_complete_task(fake_redis):
    agent_id = "test_worker_001"
    _register(fake_redis, agent_id)

    task = {
        "task_id": "task_001",
        "description": "测试任务",
        "type": "test",
        "status": "pending",
    }
    fake_redis.lpush(_key("tasks:pending"), json.dumps(task))

    did_heartbeat, received = _one_cycle(fake_redis, agent_id)
    assert did_heartbeat is True
    assert received is not None
    assert received.get("task_id") == "task_001"
    assert received.get("status") == "completed"
    assert received.get("result", {}).get("agent_id") == agent_id

    assert fake_redis.llen(_key("tasks:pending")) == 0
    assert fake_redis.llen(_key("tasks:assigned:" + agent_id)) == 0
    assert fake_redis.llen(_key("tasks:completed")) == 1
    completed_json = fake_redis.lrange(_key("tasks:completed"), 0, 0)[0]
    completed = json.loads(completed_json)
    assert completed.get("task_id") == "task_001"
    assert completed.get("result", {}).get("demo") is True


def test_no_task_idle_cycle(fake_redis):
    agent_id = "test_worker_002"
    _register(fake_redis, agent_id)
    did_heartbeat, received = _one_cycle(fake_redis, agent_id)
    assert did_heartbeat is True
    assert received is None
    assert fake_redis.llen(_key("tasks:completed")) == 0


def test_task_with_id_field_only(fake_redis):
    """协议兼容：任务只有 id 没有 task_id 时也能正确处理"""
    agent_id = "test_worker_003"
    _register(fake_redis, agent_id)
    task = {"id": "legacy_001", "description": "老格式任务", "type": "test"}
    fake_redis.lpush(_key("tasks:pending"), json.dumps(task))

    _, received = _one_cycle(fake_redis, agent_id)
    assert received is not None
    assert received.get("task_id") == "legacy_001" or received.get("id") == "legacy_001"
    assert fake_redis.llen(_key("tasks:completed")) == 1

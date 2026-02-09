#!/usr/bin/env python3
"""
模拟远端 Worker 的自动测试。

- 模拟 Worker = Worker 模拟，Redis/江湖为真实；用来测实际江湖系统问题。
- 本文件分两类：
  1) 协议单元测试（FakeRedis）：离线验证协议逻辑，不连真实 Redis，CI 可跑；不能发现实际江湖问题。
  2) 接入测试（真实 Redis）：连真实 Redis（REDIS_HOST），用来测实际江湖系统问题（如远程 Redis 配置）。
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
    """仅用于协议单元测试：离线验证协议逻辑，不连真实江湖。不能用来测实际江湖系统问题。"""
    r = fakeredis.FakeRedis(decode_responses=True)
    yield r
    r.flushall()


# ---------- 以下为协议单元测试（FakeRedis），不连真实 Redis ----------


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


# ========== 接入测试：连真实 Redis，测实际江湖系统问题 ==========
# 模拟 Worker 接入 = Worker 模拟 + 真实 Redis。此测试连真实江湖 Redis，用于发现陈灵码/陈正与遇到的远程接入问题。
# 设 REDIS_HOST 后运行，否则跳过（CI 不设则只跑上面协议单元测试）。
@pytest.mark.skipif(
    not os.environ.get("REDIS_HOST"),
    reason="未设置 REDIS_HOST，跳过接入测试（设 REDIS_HOST 连真实 Redis 可测实际江湖系统问题）",
)
def test_remote_redis_connectivity():
    """接入测试：连真实 Redis，与 remote_worker.py / 陈灵码/陈正与 同逻辑，用于发现实际江湖远程 Redis 配置问题"""
    host = os.environ.get("REDIS_HOST")
    port = int(os.environ.get("REDIS_PORT", "6379"))
    try:
        r = redis.Redis(
            host=host,
            port=port,
            decode_responses=True,
            socket_connect_timeout=5,
        )
        r.ping()
    except redis.ConnectionError as e:
        pytest.fail(
            f"远程 Redis 不可用 ({host}:{port}): {e}\n"
            "与陈灵码/陈正与发现的远程接入问题一致。需在 Redis 所在机器（如 172.28.29.154）上改 redis.conf："
            "protected-mode no 或 bind 0.0.0.0 并重启。详见主仓库 Issue #1 与 docs/江湖Issue跟踪_远程接入Redis.md"
        )

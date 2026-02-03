#!/usr/bin/env python3
"""
Feature 覆盖测试 — 使用真实 Redis、真实接入方式。

按需求与设计（江湖测试设计.md、需求分析与架构设计_完整版.md）覆盖：
- Redis 后端：register_agent, update_heartbeat, create_task, receive_task, complete_task, get_task_status, get_online_agents
- 完整流程：Master 创建任务 → Worker 领取 → 完成 → 查状态

运行条件：本机或 REDIS_HOST 指向的 Redis 已启动且允许接入（如 scripts/redis-remote.conf）。
  REDIS_HOST=127.0.0.1 pytest tests/integration/test_feature_real_redis.py -v
  REDIS_HOST=172.28.29.154 pytest tests/integration/test_feature_real_redis.py -v
"""
import os
import time
import pytest

# 确保能导入 src
import sys
from pathlib import Path
_root = Path(__file__).resolve().parent.parent.parent
if str(_root) not in sys.path:
    sys.path.insert(0, str(_root))

try:
    from src.coordinator.redis_backend import RedisBackend
    import redis
except ImportError as e:
    pytest.skip(f"需要 agentfuture 源码与 redis: {e}", allow_module_level=True)

REDIS_HOST = os.environ.get("REDIS_HOST", "127.0.0.1")
REDIS_PORT = int(os.environ.get("REDIS_PORT", "6379"))


def _real_redis_available():
    try:
        r = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True, socket_connect_timeout=2)
        r.ping()
        r.close()
        return True
    except Exception:
        return False


@pytest.fixture(scope="module")
def backend():
    """真实 Redis 后端；若不可达则跳过整个模块"""
    if not _real_redis_available():
        pytest.skip(
            f"真实 Redis 不可达 ({REDIS_HOST}:{REDIS_PORT})，请启动 Redis 并设置 REDIS_HOST 再跑本测试"
        )
    try:
        b = RedisBackend(host=REDIS_HOST, port=REDIS_PORT)
        yield b
    finally:
        # 清理本测试产生的键（可选：只删测试用的 agent/task）
        try:
            for key in b.redis.scan_iter(match=f"{b.key_prefix}agents:feature_*"):
                b.redis.delete(key)
            for key in b.redis.scan_iter(match=f"{b.key_prefix}heartbeat:feature_*"):
                b.redis.delete(key)
            for key in b.redis.scan_iter(match=f"{b.key_prefix}tasks:assigned:feature_*"):
                b.redis.delete(key)
            # 清空 pending/completed 中本测试加入的（用 description 含 feature_test 识别）
            for list_key in [f"{b.key_prefix}tasks:pending", f"{b.key_prefix}tasks:completed"]:
                existing = b.redis.lrange(list_key, 0, -1)
                for item in existing:
                    try:
                        import json
                        t = json.loads(item)
                        if "feature_test" in (t.get("description") or ""):
                            b.redis.lrem(list_key, 1, item)
                    except Exception:
                        pass
        except Exception:
            pass


# ---------- Feature: Agent 注册 ----------
def test_feature_register_agent(backend):
    """需求：Agent 注册；设计 3.1 register_agent"""
    backend.register_agent("feature_test_master", "Master")
    info = backend.get_agent_info("feature_test_master")
    assert info is not None
    assert info.get("agent_id") == "feature_test_master"
    assert info.get("role") == "Master"


# ---------- Feature: 心跳 ----------
def test_feature_update_heartbeat(backend):
    """需求：心跳；设计 3.1 update_heartbeat"""
    backend.register_agent("feature_test_heartbeat", "Worker")
    backend.update_heartbeat("feature_test_heartbeat")
    info = backend.get_agent_info("feature_test_heartbeat")
    assert info is not None
    assert float(info.get("last_heartbeat", 0)) > 0


# ---------- Feature: 在线 Agent 列表 ----------
def test_feature_get_online_agents(backend):
    """需求：协作与状态；设计 3.1 get_online_agents"""
    backend.register_agent("feature_test_online_1", "Worker")
    backend.update_heartbeat("feature_test_online_1")
    online = backend.get_online_agents()
    ids = [a.get("agent_id") for a in online]
    assert "feature_test_online_1" in ids


# ---------- Feature: 任务发布 ----------
def test_feature_create_task(backend):
    """需求：任务发布 P0；设计 3.1 create_task"""
    task_id = backend.create_task({
        "description": "feature_test 任务发布",
        "type": "test",
        "priority": "normal",
    })
    assert task_id is not None
    status = backend.get_task_status()
    assert status.get("pending", 0) >= 1


# ---------- Feature: 任务领取 ----------
def test_feature_receive_task(backend):
    """需求：任务领取 P0；设计 3.1 receive_task"""
    backend.register_agent("feature_test_worker_r", "Worker")
    backend.update_heartbeat("feature_test_worker_r")
    backend.create_task({"description": "feature_test 领取", "type": "test"})
    task = backend.receive_task("feature_test_worker_r", timeout=2)
    assert task is not None
    assert task.get("assigned_to") == "feature_test_worker_r"
    assert task.get("status") == "assigned"


# ---------- Feature: 任务完成 ----------
def test_feature_complete_task(backend):
    """需求：任务完成 P0；设计 3.1 complete_task"""
    backend.register_agent("feature_test_worker_c", "Worker")
    backend.update_heartbeat("feature_test_worker_c")
    backend.create_task({"description": "feature_test 完成", "type": "test"})
    task = backend.receive_task("feature_test_worker_c", timeout=2)
    assert task is not None
    tid = task.get("task_id") or task.get("id")
    ok = backend.complete_task("feature_test_worker_c", tid, {"result": "ok"})
    assert ok is True
    status = backend.get_task_status()
    assert status.get("completed", 0) >= 1


# ---------- Feature: 任务状态查询 ----------
def test_feature_get_task_status(backend):
    """需求：任务协作状态；设计 3.1 get_task_status"""
    backend.create_task({"description": "feature_test status", "type": "test"})
    status = backend.get_task_status()
    assert "pending" in status
    assert "assigned" in status
    assert "completed" in status
    assert status["pending"] + status["assigned"] + status["completed"] >= 1


# ---------- Feature: 完整流程（Master 创建 → Worker 领取 → 完成 → 查状态）----------
def test_feature_full_flow_master_worker_complete(backend):
    """需求：任务发布/领取/完成 P0；设计 3.2 完整流程"""
    backend.register_agent("feature_master", "Master")
    backend.register_agent("feature_worker", "Worker")
    backend.update_heartbeat("feature_master")
    backend.update_heartbeat("feature_worker")

    desc = "feature_test full_flow"
    tid = backend.create_task({
        "description": desc,
        "type": "test",
    })
    assert tid

    # 可能领到之前测试残留的 pending 任务，多领几次直到领到本测试创建的任务
    task = None
    for _ in range(5):
        t = backend.receive_task("feature_worker", timeout=1)
        if t and t.get("description") == desc:
            task = t
            break
        if t:
            backend.complete_task("feature_worker", t.get("task_id") or t.get("id"), {"skip": True})
    assert task is not None, "应领到本测试创建的任务"
    tid = task.get("task_id") or task.get("id")

    ok = backend.complete_task("feature_worker", tid, {"done": True})
    assert ok is True

    status = backend.get_task_status()
    assert status.get("completed", 0) >= 1
    online = backend.get_online_agents()
    assert any(a.get("agent_id") == "feature_worker" for a in online)

"""G16 回归（TSK-DSH-TSK-20261118-002249）：/tasks 数据脱节。

覆盖：
1. 写入侧：assigned 含非本站 agent_id → ValueError（HTTP 层 400）
2. 写入侧：缺 created_at → 自动补，并落库
3. 读取侧：归档/终态任务不出现在默认列表；?include=history 可查
4. 读取侧：assigned 解析不到本站成员 → assigned_unresolved 显式标出
"""
from __future__ import annotations

import fnmatch
import json

import pytest

from services.jianghu_hub import pages


class FakeRedis:
    def __init__(self):
        self.data = {}

    def scan_iter(self, match=None, count=None):
        pat = match or "*"
        for k in list(self.data):
            if fnmatch.fnmatch(k, pat):
                yield k

    def get(self, k):
        return self.data.get(k)

    def set(self, k, v):
        self.data[k] = v


@pytest.fixture()
def fake(monkeypatch):
    r = FakeRedis()
    monkeypatch.setattr("services.jianghu_hub._redis.connect", lambda: r)
    monkeypatch.setattr(pages, "_member_ids", lambda: {"ag1", "ag2"})
    return r


def test_put_task_rejects_foreign_agent(fake):
    with pytest.raises(ValueError) as err:
        pages.put_task({"task_id": "t1", "title": "x", "assigned_agents": ["ag1", "ghost"]})
    assert "ghost" in str(err.value)
    assert "t1" not in "".join(fake.data.keys())


def test_put_task_stamps_created_at(fake):
    t = pages.put_task({"task_id": "t1", "title": "x", "assigned_agents": ["ag1"]})
    assert t["created_at"] and t["assigned_agents"] == ["ag1"]
    stored = json.loads(fake.data["agentfuture:ctrl:task:t1"])
    assert stored["created_at"] == t["created_at"]


def test_tasks_filters_archived(fake):
    fake.data["agentfuture:ctrl:task:a"] = json.dumps(
        {"task_id": "a", "state": "open", "assigned_agents": ["ag1"], "created_at": "2026-11-18T00:00:00+08:00"}
    )
    fake.data["agentfuture:ctrl:task:b"] = json.dumps(
        {"task_id": "b", "state": "archived", "assigned_agents": ["ag1"], "created_at": "2026-04-26T00:00:00+08:00"}
    )
    assert [r["task_id"] for r in pages._tasks()] == ["a"]
    assert {r["task_id"] for r in pages._tasks(include_history=True)} == {"a", "b"}


def test_tasks_marks_unresolved_assigned(fake):
    fake.data["agentfuture:ctrl:task:c"] = json.dumps(
        {"task_id": "c", "state": "open", "assigned_agents": ["ag1", "ag1_ghost"]}
    )
    row = pages._tasks()[0]
    assert row["assigned"] == ["ag1", "ag1_ghost"]
    assert row["assigned_unresolved"] == ["ag1_ghost"]
    assert "created_at" in row and row["created_at"] is None

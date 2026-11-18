"""G28（TSK-DSH-PG2-20261118-142449）回归：after 游标严格 seq>after 升序取 limit。

验收判据（派单原文）：
- after=1&limit=3 → [2,3,4]
- after=30&limit=3 → [31,32,33]
- after=1 只改 limit：limit=3 → [2,3,4]；limit=10 → [2..11]（前缀一致）
- 自动翻页 from after=1 → 覆盖 seq 2..N 全量
- after 之后无消息 → 空
"""
from __future__ import annotations

import json

from services.jianghu_hub import chat


class FakeRedis:
    """最小 Redis 桩：只实现 _after 用到的 llen/lindex/lrange。"""

    def __init__(self, seqs):
        self.items = [json.dumps({"seq": s, "text": "m%d" % s}, ensure_ascii=False) for s in seqs]

    def llen(self, key):
        return len(self.items)

    def lindex(self, key, i):
        if 0 <= i < len(self.items):
            return self.items[i]
        return None

    def lrange(self, key, start, end):
        n = len(self.items)
        if start < 0:
            start = max(0, n + start)
        if end < 0:
            end = n + end
        end = min(end, n - 1)
        if start > end:
            return []
        return self.items[start:end + 1]


def _seqs(msgs):
    return [int(m["seq"]) for m in msgs]


def _patch(monkeypatch, seqs):
    fake = FakeRedis(seqs)
    monkeypatch.setattr(chat, "connect", lambda: fake)
    return fake


def test_after_1_limit_3(monkeypatch):
    _patch(monkeypatch, range(1, 94))
    assert _seqs(chat._after("lobby", 1, 3)) == [2, 3, 4]


def test_after_30_limit_3(monkeypatch):
    _patch(monkeypatch, range(1, 94))
    assert _seqs(chat._after("lobby", 30, 3)) == [31, 32, 33]


def test_limit_only_changes_prefix(monkeypatch):
    _patch(monkeypatch, range(1, 94))
    a = _seqs(chat._after("lobby", 1, 3))
    b = _seqs(chat._after("lobby", 1, 10))
    assert a == [2, 3, 4]
    assert b == list(range(2, 12))
    assert b[: len(a)] == a


def test_auto_paging_covers_all(monkeypatch):
    _patch(monkeypatch, range(1, 94))
    seen, cur = [], 0
    for _ in range(100):
        page = _seqs(chat._after("lobby", cur, 3))
        if not page:
            break
        seen.extend(page)
        cur = page[-1]
    assert seen == list(range(1, 94))  # 1..93 全量、无缺口、无重复


def test_after_beyond_tail_is_empty(monkeypatch):
    _patch(monkeypatch, range(1, 94))
    assert chat._after("lobby", 93, 3) == []
    assert chat._after("lobby", 999, 3) == []


def test_empty_room(monkeypatch):
    _patch(monkeypatch, [])
    assert chat._after("lobby", 0, 3) == []


def test_non_monotonic_fallback(monkeypatch):
    """回填导致 seq 非单调时，二分结果不可靠 → 线性兜底仍能取到连续段。"""
    _patch(monkeypatch, [1, 2, 50, 3, 4, 5])
    assert _seqs(chat._after("lobby", 2, 3)) == [50, 3, 4]

"""G8-P1 回归：裁判截止前 600s 预警（只提醒一次）。"""
from __future__ import annotations

from services.jianghu_hub import duel


def _c(**kw):
    base = {"charter_id": "c1", "status": "sealed", "sealed_at": 1000.0, "referee_timeout_sec": 3600}
    base.update(kw)
    return base


def test_no_warn_before_point():
    # deadline=4600，预警点=4000；3999 不预警
    assert duel._warn_plan(_c(), 3999) is None


def test_warn_at_point():
    plan = duel._warn_plan(_c(), 4000)
    assert plan is not None
    assert plan.charter["referee_warned_at"] == 4000
    ev = plan.events[0]
    assert ev["type"] == "referee_warn"
    assert ev["data"]["remaining_sec"] == 600


def test_warn_only_once():
    plan = duel._warn_plan(_c(referee_warned_at=4001.0), 4100)
    assert plan is None


def test_no_warn_when_timeout_shorter_than_lead():
    assert duel._warn_plan(_c(referee_timeout_sec=600), 4000) is None


def test_no_warn_after_deadline():
    assert duel._warn_plan(_c(), 4601) is None


def test_no_warn_unsealed():
    assert duel._warn_plan(_c(status="draft", sealed_at=None), 4000) is None

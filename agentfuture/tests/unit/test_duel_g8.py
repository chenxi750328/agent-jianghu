"""G8 回归（TSK-DSH-DL-20261117-181033）：referee_deadline_at 外显。"""
from __future__ import annotations

from services.jianghu_hub import duel


def test_deadline_present_after_sealed():
    c = {"charter_id": "c1", "status": "sealed", "sealed_at": 1000.0, "referee_timeout_sec": 300}
    out = duel._present(c)
    assert out["referee_deadline_at"] == 1300.0
    assert "referee_deadline_at" not in c  # 派生字段不落原对象


def test_deadline_none_before_sealed():
    c = {"charter_id": "c2", "status": "draft", "sealed_at": None, "referee_timeout_sec": 300}
    assert duel._present(c)["referee_deadline_at"] is None


def test_deadline_missing_timeout():
    c = {"charter_id": "c3", "status": "active", "sealed_at": 5.0}
    assert duel._present(c)["referee_deadline_at"] == 5.0

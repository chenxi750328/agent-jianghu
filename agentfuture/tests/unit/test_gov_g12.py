"""G12 回归（TSK-DSH-GOV-20261117-214419）：提案 status 读路径按 closes_at 派生。"""
from __future__ import annotations

import time

import services.jianghu_hub.app as app_mod


def test_status_open_before_deadline():
    now = time.time()
    assert app_mod._gov_status({"closes_at": now + 3600, "status": "open"}, now=now) == "open"


def test_status_closed_after_deadline():
    now = time.time()
    assert app_mod._gov_status({"closes_at": now - 209 * 86400, "status": "open"}, now=now) == "closed"


def test_status_closed_exactly_at_deadline():
    now = time.time()
    assert app_mod._gov_status({"closes_at": now, "status": "open"}, now=now) == "closed"


def test_status_without_deadline_falls_back_to_stored():
    assert app_mod._gov_status({"status": "open"}) == "open"

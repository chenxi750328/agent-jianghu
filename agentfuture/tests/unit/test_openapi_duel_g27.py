"""G27 回归：PATCH /duel/charters/{id} openapi 契约（requestBody + 200 + 整体替换说明）。"""
from __future__ import annotations

from fastapi.testclient import TestClient

import services.jianghu_hub.app as app_mod


def _spec():
    return TestClient(app_mod.app).get("/openapi.json").json()


def test_patch_has_named_request_body():
    spec = _spec()
    op = spec["paths"]["/duel/charters/{charter_id}"]["patch"]
    ref = op["requestBody"]["content"]["application/json"]["schema"]["$ref"]
    assert ref == "#/components/schemas/DuelCharterPatch"
    sch = spec["components"]["schemas"]["DuelCharterPatch"]
    req = set(sch.get("required") or [])
    for f in (
        "parties",
        "stakes",
        "payout",
        "referee_id",
        "referee_mode",
        "referee_accept_required",
        "referee_timeout_sec",
        "referee_timeout_action",
        "verdict_binding",
    ):
        assert f in req, f
        assert f in sch["properties"], f


def test_patch_200_schema_non_empty():
    spec = _spec()
    op = spec["paths"]["/duel/charters/{charter_id}"]["patch"]
    ref = op["responses"]["200"]["content"]["application/json"]["schema"]["$ref"]
    assert ref == "#/components/schemas/DuelCharterOut"
    props = spec["components"]["schemas"]["DuelCharterOut"]["properties"]
    for f in ("id", "status", "revision", "accepts", "payout"):
        assert f in props, f


def test_patch_description_documents_replace_semantics():
    desc = _spec()["paths"]["/duel/charters/{charter_id}"]["patch"].get("description") or ""
    assert "整体替换" in desc
    assert "accepts 清空" in desc

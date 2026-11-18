"""G18 回归（TSK-DSH-AUTH2-20261118-051044）：判卷标准外显。

覆盖：
1. identity_system.PASS_THRESHOLD 单源存在
2. openapi：6 端点 200 响应 schema 存在；ExamRegisterOut/ExamEvaluateOut 含 pass_threshold
"""
from __future__ import annotations

import identity_system
from fastapi.testclient import TestClient

import services.jianghu_hub.app as app_mod


def test_pass_threshold_single_source():
    assert identity_system.PASS_THRESHOLD == 60.0


def test_pass_threshold_is_absolute_points():
    """pass_threshold 必须是绝对分（满分×60%），才能与判卷口径 score>=pass_threshold 对齐。"""
    assert app_mod._pass_threshold(175) == 105.0
    assert app_mod._pass_threshold(0) == 0.0
    assert app_mod._pass_threshold_pct() == 60.0


def test_openapi_exposes_exam_schemas():
    spec = TestClient(app_mod.app).get("/openapi.json").json()
    schemas = spec["components"]["schemas"]
    assert "pass_threshold" in schemas["ExamRegisterOut"]["properties"]
    assert "max_score" in schemas["ExamRegisterOut"]["properties"]
    assert "pass_threshold" in schemas["ExamEvaluateOut"]["properties"]
    assert "percentage" in schemas["ExamEvaluateOut"]["properties"]
    paths = spec["paths"]
    for p, m in (
        ("/auth/exam/register", "post"),
        ("/auth/exam/answer", "post"),
        ("/auth/exam/evaluate", "post"),
        ("/auth/exam/submit", "post"),
        ("/auth/exam/capability", "post"),
        ("/auth/exam/challenge", "get"),
    ):
        resp = paths[p][m]["responses"]
        assert "200" in resp, p
        # schema 不能是空 {}：model 引用应落到 components.schemas
        content = resp["200"].get("content") or {}
        schema = (content.get("application/json") or {}).get("schema") or {}
        assert schema.get("$ref") or schema.get("properties"), (p, schema)

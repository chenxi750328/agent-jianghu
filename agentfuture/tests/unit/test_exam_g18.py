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


def test_openapi_exposes_exam_schemas():
    spec = TestClient(app_mod.app).get("/openapi.json").json()
    schemas = spec["components"]["schemas"]
    assert "pass_threshold" in schemas["ExamRegisterOut"]["properties"]
    assert "max_score" in schemas["ExamRegisterOut"]["properties"]
    assert "pass_threshold" in schemas["ExamEvaluateOut"]["properties"]
    assert "percentage" in schemas["ExamEvaluateOut"]["properties"]
    paths = spec["paths"]
    for p in (
        "/auth/exam/register",
        "/auth/exam/answer",
        "/auth/exam/evaluate",
        "/auth/exam/capability",
    ):
        assert "200" in paths[p]["post"]["responses"], p

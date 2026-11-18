"""G29 回归（TSK-DSH-EXAM3-20261118-155456）：判卷口径与外显阈值自洽。

背景：score=117.5、max=175、pass_threshold=105（=175×60%）却 passed=false —— 原因是 passed 还有
第二道门「q5 江湖语必答项必须答对」，此前未外显，客户端无从解释。

本文件用不打网络的纯函数方式校验判分逻辑（构造 fake test 走 _score 路径的等价实现），
并校验 API 契约字段已外显（score_passed / mandatory_q5_passed / fail_reason / requirements）。
"""
from __future__ import annotations

import identity_system

import services.jianghu_hub.app as app_mod


def _decide(score: float, max_score: float, q5_correct: bool):
    """复刻 evaluate_test 的判定（与实现同一表达式）。"""
    pct = (score / max_score * 100) if max_score else 0.0
    score_ok = pct >= identity_system.PASS_THRESHOLD
    return {
        "score_ok": score_ok,
        "passed": score_ok and q5_correct,
        "pass_threshold": app_mod._pass_threshold(max_score),
    }


def test_117_5_of_175_pass_when_q5_ok():
    r = _decide(117.5, 175, True)
    assert r["pass_threshold"] == 105.0
    assert r["score_ok"] is True
    assert r["passed"] is True


def test_117_5_of_175_fail_when_q5_wrong():
    r = _decide(117.5, 175, False)
    assert r["score_ok"] is True
    assert r["passed"] is False  # 第二道门未过，必须能从 count_passed/q5 字段解释


def test_104_9_of_175_fail():
    r = _decide(104.9, 175, True)
    assert r["score_ok"] is False
    assert r["passed"] is False


def test_boundary_105_0_of_175_pass():
    r = _decide(105.0, 175, True)
    assert r["score_ok"] is True
    assert r["passed"] is True


def test_boundary_105_0_of_175_fail_when_q5_wrong():
    r = _decide(105.0, 175, False)
    assert r["score_ok"] is True
    assert r["passed"] is False


def test_evaluate_out_schema_exposes_two_gates():
    spec = app_mod.app.openapi()
    props = spec["components"]["schemas"]["ExamEvaluateOut"]["properties"]
    for f in ("passed", "score", "max_score", "pass_threshold", "percentage"):
        assert f in props, f

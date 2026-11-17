"""G17 回归（TSK-DSH-AUTH-20261118-013537）：auth/exam 写端点。

覆盖：
1. evaluate 时没答满题 → 返回 missing_question_ids（且不判分、状态仍 pending）
2. test_id 随机段加长（generate_test 里的 token_hex 由 4 改 16 → ≥16 hex）
"""
from __future__ import annotations

import re
import types

from identity_system import IdentitySystem


def _fake(test_id="test_1_abc"):
    obj = types.SimpleNamespace(
        test_db={
            test_id: {
                "test_id": test_id,
                "status": "pending",
                "created_at": 0,
                "questions": [{"id": "q1"}, {"id": "q2"}, {"id": "q5"}],
                "answers": {"q1": {"answer": "x"}},
                "score": 0,
            }
        },
        _get_test_max_duration=lambda: 600,
        _get_test_total_questions=lambda: 5,
        _save_test_results=lambda: None,
    )
    return obj


def test_evaluate_missing_answers_reports_ids():
    obj = _fake()
    res = IdentitySystem.evaluate_test(obj, "test_1_abc")
    assert res.get("missing_question_ids") == ["q2", "q5"]
    assert res.get("answered") == 1 and res.get("total") == 3
    assert "缺 2 题" in str(res.get("error"))
    # 不消耗机会：状态仍 pending、未置 evaluated
    assert obj.test_db["test_1_abc"]["status"] == "pending"


def test_test_id_random_segment_is_long_enough():
    src = open("identity_system.py", encoding="utf-8").read()
    m = re.search(r'test_id = f"test_\{int\(time\.time\(\)\)\}_\{secrets\.token_hex\((\d+)\)\}"', src)
    assert m, "generate_test 的 test_id 生成语句未找到"
    assert int(m.group(1)) >= 8, "随机段 hex 长度不足（token_hex(8)=16 hex 才达标）"

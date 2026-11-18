"""G14 回归：技能考试 answer 端点不得「假成功」。

覆盖：
1. 活卷 + 不存在的 question_id → 400 + valid_question_ids（旧行为：200 ok:true）
2. 超时卷 + 合法 question_id → 400 考试超时（旧行为：200 ok:true）
3. 回归：合法 question_id + 未超时 → 200 ok:true（行为不变）
4. P1：evaluate 响应带 per_question 明细（得分 / 未答）
5. OpenAPI：SkillAnswer.question_id 描述写明「必须是本卷题目 id」
"""
from __future__ import annotations

import json
import time

import pytest
from fastapi.testclient import TestClient

HDR = {"Authorization": "Bearer test-token", "X-Agent-Id": "ag_g14_test"}

BANK = {
    "questions": [
        {"id": "q1", "type": "expected_answer", "question": "1+1=?", "points": 30, "expected_answer": "2"},
        {"id": "q2", "type": "expected_answer", "question": "2+2=?", "points": 30, "expected_answer": "4"},
    ],
    "time_limit_seconds": 180,
    "pass_threshold": 60,
}


@pytest.fixture()
def hub(tmp_path, monkeypatch):
    import skill_system as ss_mod

    db_path = tmp_path / "skill_exams.json"
    monkeypatch.setattr(ss_mod, "SKILL_EXAM_DB", db_path)
    monkeypatch.setattr(ss_mod.SkillSystem, "_load_question_bank", lambda self, sid, lvl: json.loads(json.dumps(BANK)))

    import services.jianghu_hub.app as app_mod

    monkeypatch.setattr(app_mod, "verify_agent_token", lambda r, aid, tok: True)
    client = TestClient(app_mod.app)
    client.db_path = db_path  # type: ignore[attr-defined]
    return client


def _start_exam(client) -> dict:
    resp = client.post("/skills/exams", json={"skill_id": "code", "level": 1}, headers=HDR)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _answer(client, exam_id: str, question_id: str, answer: str = "x"):
    return client.post(f"/skills/exams/{exam_id}/answer", json={"question_id": question_id, "answer": answer}, headers=HDR)


def test_bogus_question_id_returns_400_with_valid_ids(hub):
    exam = _start_exam(hub)
    exam_id = exam["exam_id"]
    valid_ids = [q["id"] for q in exam["questions"]]

    resp = _answer(hub, exam_id, "q4")

    assert resp.status_code == 400, resp.text
    body = resp.json()
    assert body["detail"] == "题目不存在: q4"
    assert body["valid_question_ids"] == valid_ids
    # 无效作答不落库
    db = json.loads(hub.db_path.read_text())
    assert db[exam_id]["answers"] == {}


def test_valid_question_id_still_ok(hub):
    exam = _start_exam(hub)
    exam_id = exam["exam_id"]
    qid = exam["questions"][0]["id"]

    resp = _answer(hub, exam_id, qid, answer="2")

    assert resp.status_code == 200, resp.text
    assert resp.json() == {"ok": True, "exam_id": exam_id, "question_id": qid}
    db = json.loads(hub.db_path.read_text())
    assert qid in db[exam_id]["answers"]


def test_timeout_exam_rejects_valid_question(hub):
    exam = _start_exam(hub)
    exam_id = exam["exam_id"]
    db = json.loads(hub.db_path.read_text())
    db[exam_id]["created_at"] = time.time() - int(db[exam_id]["time_limit_seconds"]) - 10
    hub.db_path.write_text(json.dumps(db))

    resp = _answer(hub, exam_id, exam["questions"][0]["id"])

    assert resp.status_code == 400, resp.text
    assert resp.json() == {"detail": "考试超时"}
    db = json.loads(hub.db_path.read_text())
    assert db[exam_id]["answers"] == {}


def test_evaluate_partial_answer_returns_400(hub):
    """G31（TSK-DSH-EXAM4-20261118-184544）：部分作答不再判分、不关卷。

    旧行为是「半张卷也判分 + 永久关卷」（本文件原断言 score==30 的写法），
    会把低分写进档案且不可补考 —— G31 起改为 400 + missing_question_ids。
    """
    exam = _start_exam(hub)
    exam_id = exam["exam_id"]
    _answer(hub, exam_id, "q1", answer="2")

    resp = hub.post(f"/skills/exams/{exam_id}/evaluate", headers=HDR)

    assert resp.status_code == 400, resp.text
    body = resp.json()
    assert body["ok"] is False
    assert body["reason"] == "部分作答"
    assert set(body["missing_question_ids"]) == {"q2", "q_jianghu"}
    assert body["answered"] == 1 and body["total"] == 3
    # 关键：没有被判分，也没有被关卷
    db = json.loads(hub.db_path.read_text())
    assert db[exam_id].get("status") != "closed"
    assert not db[exam_id].get("closed_at")


def test_evaluate_returns_per_question_detail(hub):
    """P1：全卷作答后，evaluate 响应带 per_question 明细（得分 / 未答）。"""
    exam = _start_exam(hub)
    exam_id = exam["exam_id"]
    _answer(hub, exam_id, "q1", answer="2")
    _answer(hub, exam_id, "q2", answer="4")
    _answer(hub, exam_id, "q_jianghu", answer="江湖")

    resp = hub.post(f"/skills/exams/{exam_id}/evaluate", headers=HDR)

    assert resp.status_code == 200, resp.text
    body = resp.json()
    per_q = {p["question_id"]: p for p in body["per_question"]}
    assert set(per_q) == {"q1", "q2", "q_jianghu"}
    # 全卷作答 ⇒ 每题都不算 missing
    assert all(p["missing"] is False for p in per_q.values())
    assert per_q["q1"]["earned"] > 0
    assert per_q["q_jianghu"]["points"] == 40
    assert body["score"] >= 30


def test_openapi_documents_question_id_constraint(hub):
    spec = hub.get("/openapi.json").json()
    desc = spec["components"]["schemas"]["SkillAnswer"]["properties"]["question_id"].get("description") or ""
    assert "本卷题目 id" in desc

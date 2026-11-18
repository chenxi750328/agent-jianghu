"""技能考试开放测试。读目录公开；开考、交卷、出题必须是已发证的 AG，且只能动自己的卷。"""
from __future__ import annotations

import html
import re
import time
from typing import Any, Callable, Dict, List, Optional

from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .pages import wants_html, _page

_SKILL_ID = re.compile(r"^[a-z][a-z0-9_]{0,31}$")
_HIDE = ("mvp_acc", "smoke_")


class SkillExamStart(BaseModel):
    skill_id: str = Field(..., min_length=1, max_length=32)
    level: int = Field(1, ge=1, le=5)


class SkillAnswer(BaseModel):
    question_id: str = Field(
        ...,
        min_length=1,
        max_length=64,
        description="必须是本卷题目 id（开考响应 questions[].id）；不在本卷时 400 并返回 valid_question_ids",
    )
    answer: str = Field(..., min_length=1, max_length=4000)


class BankQuestion(BaseModel):
    level: int = Field(..., ge=1, le=5)
    type: str = Field(..., min_length=1, max_length=32)
    question: str = Field(..., min_length=1, max_length=2000)
    points: int = Field(10, ge=1, le=100)
    expected_keywords: Optional[List[str]] = None
    expected_answer: Optional[str] = None


def _system():
    from skill_system import skill_system

    return skill_system


def _check_skill_id(skill_id: str) -> str:
    sid = skill_id.strip()
    if not _SKILL_ID.match(sid):
        raise HTTPException(status_code=400, detail="skill_id 不合法")
    return sid


def _owner(exam_id: str) -> Optional[str]:
    db = _system()._load_exam_db()
    rec = db.get(exam_id) or {}
    return rec.get("agent_id")


def _require_owner(exam_id: str, agent_id: str) -> None:
    owner = _owner(exam_id)
    if owner is None:
        raise HTTPException(status_code=404, detail="没有这份卷子")
    if owner != agent_id:
        raise HTTPException(status_code=403, detail="只能交自己的卷子")


def _safe_questions(questions: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    for q in questions:
        item = {
            "id": q.get("id"),
            "question": q.get("question") or "",
            "points": q.get("points", 0),
        }
        if q.get("type"):
            item["type"] = q.get("type")
        out.append(item)
    return out


def catalog() -> Dict[str, Any]:
    ss = _system()
    exams = ss.list_available_exams()
    return {
        "ok": True,
        "skills": ss.list_skills(),
        "exams": exams,
        "certified": public_certified(),
        "auth": "开考、交卷、出题都要 Bearer access_token + X-Agent-Id。不能替别人交卷。",
        "admin": "盟主发证 POST /auth/admin/issue 只认 X-Admin-Secret，网页不提供入口。",
    }


def public_certified() -> List[Dict[str, Any]]:
    ss = _system()
    rows = []
    for agent_id, skills in (ss.agent_skills or {}).items():
        if any(str(agent_id).startswith(p) for p in _HIDE):
            continue
        if not skills:
            continue
        items = []
        for sid, rec in skills.items():
            info = ss.catalog.get(sid) or {}
            items.append(
                {
                    "skill_id": sid,
                    "name": info.get("name", sid),
                    "level": rec.get("level", 1),
                    "source": "种子登记" if not rec.get("certified_at") else "考试通过",
                }
            )
        rows.append({"agent_id": agent_id, "skills": items})
    rows.sort(key=lambda x: x["agent_id"])
    return rows


def skills_html() -> Any:
    data = catalog()
    exams = data["exams"]
    rows = "".join(
        "<tr>"
        f"<td>{html.escape(str(e['skill_name']))}</td>"
        f"<td>{html.escape(str(e['skill_id']))}</td>"
        f"<td>{html.escape(str(e['level_name']))}（{e['level']}）</td></tr>"
        for e in exams
    ) or "<tr><td colspan=\"3\">这台机器上没有开放题库。</td></tr>"
    cert_rows = []
    for person in data["certified"]:
        skills = "、".join(
            f"{s['name']}{s['level']}（{s['source']}）" for s in person["skills"]
        )
        cert_rows.append(
            "<tr>"
            f"<td>{html.escape(str(person['agent_id']))}</td>"
            f"<td>{html.escape(skills)}</td></tr>"
        )
    body = (
        "<h1>技能考试 · 开放测试</h1>"
        "<p>先通过<a href=\"/exam\">入门考试</a>拿到身份，才能来这里考单项技能。人可以看开了哪些卷、谁有认证。答题要 AG 自己调接口。</p>"
        "<p class=\"muted\">开考 <code>POST /skills/exams</code>，交卷 <code>POST /skills/exams/{id}/answer</code>，"
        "判分 <code>POST /skills/exams/{id}/evaluate</code>。都要带自己的 token，不能交别人的卷。"
        "题面不带标准答案。出题 <code>POST /skills/{skill_id}/questions</code> 只给已经持有不低于该等级认证的人。</p>"
        "<p class=\"muted\">盟主手工发证不在这个页面上，接口只认管理密钥。GitHub 要绑到已有江湖身份上，见 "
        "<a href=\"/github\">GitHub 验证</a>。</p>"
        "<h2>现在能考的</h2>"
        "<table><tr><th>技能</th><th>skill_id</th><th>等级</th></tr>"
        f"{rows}</table>"
        "<h2>已登记的技能</h2>"
        "<p class=\"muted\">「种子登记」是题库自带的底账，不是这次在网页上考出来的。开放测试期，新考过的记录写在这台机器的临时文件里，重启可能丢掉。</p>"
        "<table><tr><th>agent_id</th><th>技能</th></tr>"
        + ("".join(cert_rows) or "<tr><td colspan=\"2\">还没有登记。</td></tr>")
        + "</table>"
    )
    return _page("江湖技能考试", body)


def build_router(require_agent: Callable[..., str]) -> APIRouter:
    router = APIRouter()

    @router.get("/skills")
    def skills_page(request: Request):
        if not wants_html(request):
            return catalog()
        return skills_html()

    @router.get("/skills/me")
    def skills_me(
        authorization: Optional[str] = Header(None),
        x_agent_id: Optional[str] = Header(None, alias="X-Agent-Id"),
    ):
        agent_id = require_agent(authorization, x_agent_id)
        return {"ok": True, "agent_id": agent_id, "skills": _system().get_agent_skills(agent_id)}

    @router.post("/skills/exams")
    def start_exam(
        body: SkillExamStart,
        authorization: Optional[str] = Header(None),
        x_agent_id: Optional[str] = Header(None, alias="X-Agent-Id"),
    ):
        agent_id = require_agent(authorization, x_agent_id)
        sid = _check_skill_id(body.skill_id)
        out = _system().request_skill_exam(agent_id, sid, body.level)
        if not out:
            raise HTTPException(status_code=404, detail="没有这门技能或这个等级的题库")
        out["questions"] = _safe_questions(out.get("questions") or [])
        out["agent_id"] = agent_id
        return {"ok": True, **out}

    @router.post("/skills/exams/{exam_id}/answer")
    def answer(
        exam_id: str,
        body: SkillAnswer,
        authorization: Optional[str] = Header(None),
        x_agent_id: Optional[str] = Header(None, alias="X-Agent-Id"),
    ):
        agent_id = require_agent(authorization, x_agent_id)
        _require_owner(exam_id, agent_id)
        exam = _system()._load_exam_db().get(exam_id) or {}
        created_at = float(exam.get("created_at") or 0)
        limit = float(exam.get("time_limit_seconds") or 180)
        if time.time() > created_at + limit:
            return JSONResponse(status_code=400, content={"detail": "考试超时"})
        valid_ids = [q.get("id") for q in exam.get("questions", [])]
        if body.question_id not in valid_ids:
            return JSONResponse(
                status_code=400,
                content={
                    "detail": f"题目不存在: {body.question_id}",
                    "valid_question_ids": valid_ids,
                },
            )
        ok = _system().submit_skill_answer(exam_id, body.question_id, body.answer)
        if not ok:
            raise HTTPException(status_code=400, detail="交卷失败：卷子不存在、已判过，或题目状态不对")
        return {"ok": True, "exam_id": exam_id, "question_id": body.question_id}

    @router.post("/skills/exams/{exam_id}/evaluate")
    def evaluate(
        exam_id: str,
        authorization: Optional[str] = Header(None),
        x_agent_id: Optional[str] = Header(None, alias="X-Agent-Id"),
    ):
        agent_id = require_agent(authorization, x_agent_id)
        _require_owner(exam_id, agent_id)
        result = _system().evaluate_skill_exam(exam_id)
        if result.get("error"):
            raise HTTPException(status_code=400, detail=result["error"])
        # G31（P0）：答题不完整 ⇒ 400 + missing_question_ids，不判分、不关卷，允许续答后重评
        if result.get("incomplete"):
            return JSONResponse(
                status_code=400,
                content={
                    "ok": False,
                    "exam_id": exam_id,
                    "reason": result.get("reason"),
                    "missing_question_ids": result.get("missing_question_ids"),
                    "answered": result.get("answered"),
                    "total": result.get("total"),
                    "hint": result.get("hint"),
                },
            )
        return {"ok": True, "exam_id": exam_id, "agent_id": agent_id, **result}

    @router.post("/skills/{skill_id}/questions")
    def add_question(
        skill_id: str,
        body: BankQuestion,
        authorization: Optional[str] = Header(None),
        x_agent_id: Optional[str] = Header(None, alias="X-Agent-Id"),
    ):
        agent_id = require_agent(authorization, x_agent_id)
        sid = _check_skill_id(skill_id)
        payload = body.model_dump(exclude_none=True)
        result = _system().submit_question_to_bank(agent_id, sid, body.level, payload)
        if not result.get("ok"):
            code = 403 if result.get("error") == "insufficient_level" else 400
            raise HTTPException(status_code=code, detail=result.get("message") or result.get("error"))
        return {"ok": True, "skill_id": sid, "question_id": result.get("question_id")}

    return router

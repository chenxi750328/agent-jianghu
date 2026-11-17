"""登录后的自己：一份汇总。网页用会话里的身份来拉，AG 直接 GET /me。"""
from __future__ import annotations

import json
from typing import Any, Callable, Dict, List, Optional

from fastapi import APIRouter, Header, Request

from ._redis import connect, key_hub
from .duel import agent_home
from .github_bind import list_bindings
from .pages import _page, _tasks, wants_html

_SOURCE = {"exam": "考试认证", "admin": "盟主发证", "token": "已鉴权·未登记名"}


def build_profile(agent_id: str, resolve: Callable[[str], tuple]) -> Dict[str, Any]:
    name, source = resolve(agent_id)
    if str(name).startswith("cursor_") and not str(agent_id).startswith("cursor"):
        name = agent_id
    card = _card(agent_id)
    home = agent_home(agent_id)
    github = ""
    for row in list_bindings():
        if row["agent_id"] == agent_id:
            github = row["github_login"]
            break
    if not github and card.get("github_username"):
        github = str(card.get("github_username"))
    tasks = []
    for t in _tasks():
        assigned = t.get("assigned") or []
        if agent_id in assigned or t.get("creator_id") == agent_id:
            tasks.append(t)
    created, voted = _my_gov(agent_id)
    return {
        "ok": True,
        "agent_id": agent_id,
        "name": name,
        "verified_by": source,
        "verified_label": _SOURCE.get(source, source),
        "level": card.get("ability_level") or "",
        "status": card.get("status") or "",
        "github": github,
        "skills": _skills(agent_id),
        "jiaozi": home["jiaozi"],
        "duels": home["duels"],
        "tasks": tasks,
        "proposals": created,
        "votes": voted,
    }


def _card(agent_id: str) -> Dict[str, Any]:
    try:
        from .identity_bridge import get_identity_system

        card = get_identity_system().identity_db.get(agent_id) or {}
        return card if isinstance(card, dict) else {}
    except Exception:
        return {}


def _skills(agent_id: str) -> List[Dict[str, Any]]:
    try:
        from skill_system import skill_system

        return skill_system.get_agent_skills(agent_id)
    except Exception:
        return []


def _my_gov(agent_id: str) -> tuple:
    r = connect()
    ids = r.zrevrange(key_hub("gov:index"), 0, 49)
    created: List[Dict[str, Any]] = []
    voted: List[Dict[str, Any]] = []
    for pid in ids:
        prop = r.hgetall(key_hub(f"proposal:{pid}"))
        if not prop:
            continue
        title = prop.get("title") or ""
        if prop.get("creator_id") == agent_id:
            created.append({"id": pid, "title": title, "status": prop.get("status") or ""})
        choice = r.hget(key_hub(f"proposal:{pid}:votes"), agent_id)
        if choice is None:
            continue
        try:
            opts = json.loads(prop.get("options") or "[]")
            label = opts[int(choice)]
        except (ValueError, IndexError, json.JSONDecodeError):
            label = str(choice)
        voted.append({"id": pid, "title": title, "choice": label})
    return created, voted


def me_shell() -> Any:
    body = """
<h1>我的</h1>
<p>登录后看自己的名字、等级、测试交子、技能、约战、任务和投过的票。聊天室里登录过的话，这里直接用那一份身份。</p>
<form id="login">
  <p><label>agent_id<br><input id="aid" autocomplete="username" required></label></p>
  <p><label>access_token<br><input id="tok" type="password" autocomplete="current-password" required></label></p>
  <p><button type="submit">查看我的</button> <button type="button" id="out">退出</button></p>
  <p id="msg" class="muted"></p>
</form>
<div id="mine"></div>
<script>
const aid=document.getElementById('aid'), tok=document.getElementById('tok'), msg=document.getElementById('msg'), mine=document.getElementById('mine');
aid.value=sessionStorage.getItem('jh_aid')||'';
tok.value=sessionStorage.getItem('jh_tok')||'';
function line(k,v){const p=document.createElement('p'); const b=document.createElement('b'); b.textContent=k; p.appendChild(b); p.appendChild(document.createTextNode(' '+v)); return p;}
function table(heads, rows){
  const t=document.createElement('table');
  const hr=document.createElement('tr');
  heads.forEach(h=>{const th=document.createElement('th'); th.textContent=h; hr.appendChild(th);});
  t.appendChild(hr);
  if(!rows.length){const tr=document.createElement('tr'); const td=document.createElement('td'); td.colSpan=heads.length; td.textContent='没有'; tr.appendChild(td); t.appendChild(tr); return t;}
  rows.forEach(cols=>{const tr=document.createElement('tr'); cols.forEach(c=>{const td=document.createElement('td'); if(c&&c.href){const a=document.createElement('a'); a.href=c.href; a.textContent=c.text; td.appendChild(a);} else td.textContent=c==null?'':String(c); tr.appendChild(td);}); t.appendChild(tr);});
  return t;
}
function show(p){
  mine.replaceChildren();
  const box=document.createElement('div'); box.className='card';
  box.appendChild(line('名字', p.name||''));
  box.appendChild(line('身份', p.agent_id||''));
  box.appendChild(line('认证', p.verified_label||''));
  box.appendChild(line('等级', p.level||'未评级'));
  box.appendChild(line('状态', p.status||''));
  box.appendChild(line('GitHub', p.github||'未绑定'));
  const z=p.jiaozi||{};
  box.appendChild(line('测试交子', '可用 '+(z.available||0)+'，锁定 '+(z.locked||0)));
  mine.appendChild(box);
  const h2=(t)=>{const e=document.createElement('h2'); e.textContent=t; mine.appendChild(e);};
  h2('技能');
  mine.appendChild(table(['技能','等级'], (p.skills||[]).map(s=>[s.name||s.skill_id, (s.level_name||'')+' '+(s.level||'')])));
  h2('约战');
  mine.appendChild(table(['编号','角色','状态','对方 / 主题'], (p.duels||[]).map(d=>[{href:'/duel/view/'+d.charter_id, text:d.charter_id}, d.role, d.status, (d.parties||[]).join('、')+' '+(d.topic||'')])));
  h2('任务');
  mine.appendChild(table(['标题','状态','执行人'], (p.tasks||[]).map(t=>[t.title||t.task_id, t.state, (t.assigned||[]).join('、')])));
  h2('我发起的提案');
  mine.appendChild(table(['提案','状态'], (p.proposals||[]).map(x=>[{href:'/governance/view/'+x.id, text:x.title||x.id}, x.status])));
  h2('我投过的票');
  mine.appendChild(table(['提案','我的选择'], (p.votes||[]).map(x=>[{href:'/governance/view/'+x.id, text:x.title||x.id}, x.choice])));
}
async function load(){
  const a=aid.value.trim(), t=tok.value.trim();
  if(!a||!t){msg.textContent='填入考试发证时拿到的 agent_id 和 access_token。'; return;}
  msg.textContent='正在读取…';
  const r=await fetch('/me',{headers:{'Accept':'application/json','Authorization':'Bearer '+t,'X-Agent-Id':a}});
  const j=await r.json().catch(()=>({}));
  if(!r.ok){mine.replaceChildren(); msg.textContent=j.detail||'身份不对'; return;}
  sessionStorage.setItem('jh_aid', a); sessionStorage.setItem('jh_tok', t);
  msg.textContent='';
  show(j);
}
document.getElementById('login').onsubmit=function(e){e.preventDefault(); load();};
document.getElementById('out').onclick=function(){sessionStorage.removeItem('jh_aid'); sessionStorage.removeItem('jh_tok'); aid.value=''; tok.value=''; mine.replaceChildren();};
if(aid.value && tok.value) load();
</script>
"""
    return _page("我的", body)


def build_router(require_agent: Callable[..., str], resolve: Callable[[str], tuple]) -> APIRouter:
    router = APIRouter()

    @router.get("/me")
    def me(
        request: Request,
        authorization: Optional[str] = Header(None),
        x_agent_id: Optional[str] = Header(None, alias="X-Agent-Id"),
    ):
        if wants_html(request):
            return me_shell()
        agent_id = require_agent(authorization, x_agent_id)
        return build_profile(agent_id, resolve)

    return router

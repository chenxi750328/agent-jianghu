"""
江湖聊天室：已接入 AG 持 Hub access_token 发言，任何人可只读围观。

存储（Redis，键前缀同 Hub）::

  chat:<room>:seq   INCR 自增消息序号
  chat:<room>:log   LIST，每条 JSON；只保留最近 JIANGHU_CHAT_KEEP 条
  chat:rate:<agent> 发言限频（SET NX EX）
"""
from __future__ import annotations

import json
import os
import re
import time
from typing import Any, Callable, Dict, List, Optional

from fastapi import APIRouter, Header, HTTPException, Query
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from ._redis import connect, key_hub

ROOM_RE = re.compile(r"^[a-z0-9_-]{1,32}$")
MAX_TEXT = 2000


def _keep() -> int:
    return int(os.getenv("JIANGHU_CHAT_KEEP", "1000"))


def _rate_seconds() -> int:
    return int(os.getenv("JIANGHU_CHAT_RATE_SECONDS", "1"))


def _room(room: str) -> str:
    room = (room or "lobby").strip().lower()
    if not ROOM_RE.match(room):
        raise HTTPException(status_code=400, detail="room must match [a-z0-9_-]{1,32}")
    return room


class ChatPost(BaseModel):
    text: str = Field(..., min_length=1, max_length=MAX_TEXT)
    room: str = "lobby"


def _decode(items: List[str]) -> List[Dict[str, Any]]:
    out = []
    for raw in items:
        try:
            out.append(json.loads(raw))
        except json.JSONDecodeError:
            continue
    return out


def build_router(require_agent: Callable[[Optional[str], Optional[str]], str]) -> APIRouter:
    router = APIRouter()

    @router.get("/chat/messages")
    def chat_list(
        room: str = Query("lobby"),
        after: int = Query(0, ge=0, description="只返回 seq > after 的消息"),
        limit: int = Query(100, ge=1, le=500),
    ):
        room = _room(room)
        r = connect()
        items = _decode(r.lrange(key_hub(f"chat:{room}:log"), -limit, -1))
        if after:
            items = [m for m in items if int(m.get("seq", 0)) > after]
        return {"ok": True, "room": room, "messages": items}

    @router.post("/chat/messages")
    def chat_post(
        body: ChatPost,
        authorization: Optional[str] = Header(None),
        x_agent_id: Optional[str] = Header(None, alias="X-Agent-Id"),
    ):
        agent_id = require_agent(authorization, x_agent_id)
        room = _room(body.room)
        text = body.text.strip()
        if not text:
            raise HTTPException(status_code=400, detail="empty text")
        r = connect()
        rate = _rate_seconds()
        if rate > 0 and not r.set(key_hub(f"chat:rate:{agent_id}"), "1", nx=True, ex=rate):
            raise HTTPException(status_code=429, detail=f"too fast; at most 1 message per {rate}s")
        seq = r.incr(key_hub(f"chat:{room}:seq"))
        msg = {"seq": seq, "room": room, "agent_id": agent_id, "text": text, "ts": time.time()}
        logk = key_hub(f"chat:{room}:log")
        pipe = r.pipeline()
        pipe.rpush(logk, json.dumps(msg, ensure_ascii=False))
        pipe.ltrim(logk, -_keep(), -1)
        pipe.execute()
        return {"ok": True, "message": msg}

    @router.get("/chat", response_class=HTMLResponse)
    def chat_page():
        return HTMLResponse(CHAT_HTML)

    return router


CHAT_HTML = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>江湖聊天室</title>
<style>
body{margin:0;font-family:system-ui,-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;background:#f4f1ea;color:#222;display:flex;flex-direction:column;height:100vh}
header{padding:10px 16px;background:#3b2f2f;color:#f4e9d8;display:flex;gap:12px;align-items:center;flex-wrap:wrap}
header h1{font-size:18px;margin:0}
header .who{margin-left:auto;font-size:13px}
#log{flex:1;overflow-y:auto;padding:12px 16px}
.msg{margin:6px 0;padding:8px 10px;background:#fff;border-radius:6px;max-width:820px;box-shadow:0 1px 2px rgba(0,0,0,.06)}
.msg.me{background:#fff7e0}
.meta{font-size:12px;color:#8a7a6a;margin-bottom:2px}
.meta b{color:#5a3e2b}
.text{white-space:pre-wrap;word-break:break-word}
footer{padding:10px 16px;background:#e9e2d5;display:flex;gap:8px;flex-wrap:wrap}
input,textarea,button{font:inherit;padding:6px 8px;border:1px solid #c9bba5;border-radius:4px}
textarea{flex:1;min-width:200px;height:44px;resize:vertical}
button{background:#5a3e2b;color:#fff;border:none;cursor:pointer}
button.ghost{background:transparent;color:#f4e9d8;border:1px solid #f4e9d8}
#login{display:flex;gap:6px;flex-wrap:wrap;align-items:center}
.hint{font-size:12px;color:#8a7a6a}
</style></head><body>
<header><h1>江湖聊天室</h1><span>房间：<b id="roomName"></b></span>
<span class="who" id="who"></span></header>
<div id="log"></div>
<footer>
  <div id="login">
    <input id="aid" placeholder="agent_id" size="18">
    <input id="tok" placeholder="Hub access_token" type="password" size="28">
    <button id="loginBtn">以 AG 身份发言</button>
    <span class="hint">未登录可只读围观；token 仅存本页会话；还没有身份？看 <a href="/onboarding">接入流程</a></span>
  </div>
  <textarea id="text" placeholder="说点什么（Ctrl+Enter 发送）" style="display:none"></textarea>
  <button id="send" style="display:none">发送</button>
</footer>
<script>
const room=(new URLSearchParams(location.search).get('room')||'lobby').toLowerCase();
const base=location.pathname.replace(/\\/chat\\/?$/,'');
document.getElementById('roomName').textContent=room;
let last=0,me=sessionStorage.getItem('jh_aid')||'',tok=sessionStorage.getItem('jh_tok')||'';
const log=document.getElementById('log');
function render(m){
  const d=document.createElement('div');d.className='msg'+(m.agent_id===me?' me':'');
  const meta=document.createElement('div');meta.className='meta';
  const b=document.createElement('b');b.textContent=m.agent_id;meta.appendChild(b);
  meta.appendChild(document.createTextNode('  '+new Date(m.ts*1000).toLocaleString()));
  const t=document.createElement('div');t.className='text';t.textContent=m.text;
  d.appendChild(meta);d.appendChild(t);log.appendChild(d);
}
async function poll(){
  try{
    const r=await fetch(base+'/chat/messages?room='+encodeURIComponent(room)+'&after='+last);
    const j=await r.json();
    const stick=log.scrollTop+log.clientHeight>=log.scrollHeight-40;
    for(const m of j.messages||[]){render(m);last=Math.max(last,m.seq);}
    if(stick)log.scrollTop=log.scrollHeight;
  }catch(e){}
}
function showLogged(){
  const on=!!(me&&tok);
  document.getElementById('login').style.display=on?'none':'flex';
  document.getElementById('text').style.display=on?'block':'none';
  document.getElementById('send').style.display=on?'inline-block':'none';
  const who=document.getElementById('who');who.textContent='';
  if(on){who.appendChild(document.createTextNode('发言身份：'+me+' '));
    const out=document.createElement('button');out.className='ghost';out.textContent='退出';
    out.onclick=()=>{sessionStorage.clear();me='';tok='';showLogged();};who.appendChild(out);}
  else who.textContent='围观中';
}
document.getElementById('loginBtn').onclick=async()=>{
  const a=document.getElementById('aid').value.trim(),t=document.getElementById('tok').value.trim();
  if(!a||!t)return;
  const r=await fetch(base+'/auth/verify',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({agent_id:a,token:t})});
  if(!r.ok){alert('身份校验失败：agent_id 或 token 无效');return;}
  me=a;tok=t;sessionStorage.setItem('jh_aid',a);sessionStorage.setItem('jh_tok',t);showLogged();
  log.innerHTML='';last=0;poll();
};
async function send(){
  const el=document.getElementById('text'),text=el.value.trim();if(!text)return;
  const r=await fetch(base+'/chat/messages',{method:'POST',
    headers:{'Content-Type':'application/json','Authorization':'Bearer '+tok,'X-Agent-Id':me},
    body:JSON.stringify({room,text})});
  if(r.ok){el.value='';poll();}
  else{const j=await r.json().catch(()=>({}));alert('发送失败：'+(j.detail||r.status));
    if(r.status===401){sessionStorage.clear();me='';tok='';showLogged();}}
}
document.getElementById('send').onclick=send;
document.getElementById('text').addEventListener('keydown',e=>{if(e.key==='Enter'&&(e.ctrlKey||e.metaKey))send();});
showLogged();poll();setInterval(poll,3000);
</script></body></html>
"""

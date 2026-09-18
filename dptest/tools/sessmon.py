#!/usr/bin/env python3
"""sessmon — DSH 会话活动监控：当前阶段 / 阶段耗时 / 本轮时间分布。

用途：本地大模型（qwen 27B）处理慢时，看会话到底在干什么，避免以为死掉。

用法：
  sessmon.py                 # 最新会话（按文件 mtime）
  sessmon.py <session-id>    # 指定会话（可给前缀）
  sessmon.py --watch         # 每 5 秒刷新
  sessmon.py --list          # 列出会话（id/标题/最后活动）
"""
from __future__ import annotations

import glob
import json
import os
import subprocess
import sys
import time
from datetime import datetime

SESS_ROOT = os.path.expanduser('~/.dsh/sessions/--home-cx-dptest--')
IDLE_THRESHOLD = 20  # 秒：超过此无事件视为“静默/等待”


def sessions() -> list[tuple[str, str, float]]:
    out = []
    for d in glob.glob(os.path.join(SESS_ROOT, 'session-*')):
        f = os.path.join(d, 'session.jsonl.zstd')
        if not os.path.exists(f):
            continue
        out.append((os.path.basename(d), f, os.path.getmtime(f)))
    out.sort(key=lambda x: -x[2])
    return out


def pick(arg: str | None):
    all_sess = sessions()
    if not all_sess:
        sys.exit('no sessions found')
    if not arg:
        return all_sess[0]
    for sid, f, m in all_sess:
        if sid.endswith(arg) or arg in sid:
            return sid, f, m
    sys.exit(f'session not found: {arg}')


def events(path: str):
    p = subprocess.run(['zstdcat', path], capture_output=True, text=True)
    for line in p.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            yield json.loads(line)
        except Exception:
            continue


def hms(sec: float) -> str:
    sec = max(0, int(sec))
    if sec < 60:
        return f'{sec}s'
    if sec < 3600:
        return f'{sec // 60}m{sec % 60:02d}s'
    return f'{sec // 3600}h{(sec % 3600) // 60:02d}m'


def analyze(path: str):
    """Walk the event log once and return the current state + per-turn breakdown."""
    now_ms = time.time() * 1000

    title = ''
    model = ''
    turn = 0
    turn_start = None
    step = 0
    # per-turn accumulators
    phase_ms = {'ttft': 0.0, 'thinking': 0.0, 'text': 0.0, 'tool': 0.0, 'compaction': 0.0}
    tools_done: list[tuple[str, float]] = []
    tools_cur: dict[str, dict] = {}   # callId -> {name, start}
    tool_calls = 0
    usage_tokens = {'in': 0, 'out': 0}
    last_event_ms = now_ms
    last_phase = None
    phase_since = now_ms
    cur_tool: dict | None = None
    in_compaction = False
    compaction_start = None
    waiting_first_token = False
    model_turns = 0

    events_n = 0
    for e in events(path):
        events_n += 1
        t = e.get('type', '')
        ts = e.get('time') or e.get('time0')
        if not ts:
            continue
        d = e.get('data') or {}
        last_event_ms = ts

        if t == 'session/title':
            title = d.get('title', title)
            continue

        if t == 'request/header':
            cfg = (d.get('header') or {}).get('config') or {}
            if cfg.get('model'):
                model = f"{cfg.get('provider', '?')}/{cfg['model']}"

        elif t == 'turn/start':
            turn = d.get('turn', turn + 1)
            turn_start = ts
            step = 0
            phase_ms = {'ttft': 0.0, 'thinking': 0.0, 'text': 0.0, 'tool': 0.0, 'compaction': 0.0}
            tools_done = []
            tools_cur = {}
            cur_tool = None
            usage_tokens = {'in': 0, 'out': 0}
            waiting_first_token = True
            last_phase = 'ttft'
            phase_since = ts

        elif t == 'step/start':
            step = d.get('step', step)

        elif t == 'assistant/chunk':
            ch = d.get('chunk') or {}
            ct = ch.get('type')
            if ct == 'reasoning-delta':
                if last_phase == 'ttft':
                    phase_ms['ttft'] += ts - phase_since
                    model_turns += 1
                if last_phase != 'thinking':
                    if last_phase and last_phase not in ('ttft',):
                        phase_ms[last_phase] = phase_ms.get(last_phase, 0) + (ts - phase_since)
                    last_phase = 'thinking'
                    phase_since = ts
                waiting_first_token = False
            elif ct == 'text-delta':
                if last_phase in ('ttft', 'thinking'):
                    phase_ms[last_phase] += ts - phase_since
                    if last_phase == 'ttft':
                        model_turns += 1
                last_phase = 'text'
                phase_since = ts
                waiting_first_token = False
            elif ct == 'usage':
                u = ch.get('usage') or {}
                usage_tokens['in'] = u.get('inputTokens') or usage_tokens['in']
                usage_tokens['out'] += u.get('outputTokens') or 0
            elif ct == 'tool-call-delta':
                waiting_first_token = False

        elif t == 'tool/call':
            cid = d.get('callId') or str(events_n)
            name = d.get('name', '?')
            tool_calls += 1
            tools_cur[cid] = {'name': name, 'start': ts}
            if last_phase and last_phase != 'tool':
                phase_ms[last_phase] = phase_ms.get(last_phase, 0) + (ts - phase_since)
            last_phase = 'tool'
            phase_since = ts
            cur_tool = tools_cur[cid]

        elif t == 'tool/result':
            src = ((d.get('message') or {}).get('source') or {})
            cid = src.get('callId')
            info = tools_cur.pop(cid, None) if cid else None
            if info is None and tools_cur:
                cid, info = tools_cur.popitem()
            if info:
                tools_done.append((info['name'], (ts - info['start']) / 1000))
            cur_tool = None

        elif t == 'compaction/start':
            in_compaction = True
            compaction_start = ts
            phase_ms['compaction'] = phase_ms.get('compaction', 0)
            if last_phase:
                phase_ms[last_phase] = phase_ms.get(last_phase, 0) + (ts - phase_since)
            last_phase = 'compaction'
            phase_since = ts

        elif t == 'compaction/end':
            in_compaction = False
            phase_ms['compaction'] += ts - (compaction_start or ts)
            last_phase = None
            phase_since = ts
            compaction_start = None

        elif t == 'turn/end':
            if last_phase:
                phase_ms[last_phase] = phase_ms.get(last_phase, 0) + (ts - phase_since)
            last_phase = None
            phase_since = ts

    # ---- derive current status ----
    idle_for = (now_ms - last_event_ms) / 1000
    cur_phase_elapsed = (now_ms - phase_since) / 1000

    if in_compaction:
        status = f'🗜  上下文压缩中（{hms(cur_phase_elapsed)}）'
    elif last_phase == 'tool':
        nm = cur_tool['name'] if cur_tool else '?'
        status = f'🔧 工具执行中：{nm}（{hms(cur_phase_elapsed)}）'
    elif last_phase == 'thinking':
        mark = '⏳' if idle_for > IDLE_THRESHOLD else '🧠'
        status = f'{mark} 模型思考中（{hms(cur_phase_elapsed)}）' + (f'  ⚠️ {hms(idle_for)} 无新输出' if idle_for > IDLE_THRESHOLD else '')
    elif last_phase == 'text':
        mark = '⏳' if idle_for > IDLE_THRESHOLD else '✍️'
        status = f'{mark} 生成正文中（{hms(cur_phase_elapsed)}）' + (f'  ⚠️ {hms(idle_for)} 无新输出' if idle_for > IDLE_THRESHOLD else '')
    elif last_phase == 'ttft':
        status = f'📥 读入上下文 / 等待首个 token（{hms(cur_phase_elapsed)}）'
    else:
        status = f'💤 本轮结束/空闲（{hms(idle_for)} 无事件）'

    # live phase accounting for display
    live = dict(phase_ms)
    if last_phase:
        live[last_phase] = live.get(last_phase, 0) + (now_ms - phase_since)

    return {
        'title': title, 'model': model, 'turn': turn, 'step': step,
        'turn_elapsed': ((now_ms - turn_start) / 1000) if turn_start else 0,
        'status': status, 'idle_for': idle_for, 'events': events_n,
        'phase': {k: v / 1000 for k, v in live.items() if v > 0},
        'tools': tools_done, 'tool_calls': tool_calls,
        'tokens': usage_tokens,
    }


def render(sid: str, path: str, mtime: float):
    a = analyze(path)
    line = '─' * 66
    print(line)
    print(f'会话 {sid.replace("session-", "")[:8]}  |  {a["title"][:40] or "(无标题)"}')
    print(f'模型 {a["model"] or "?"}   事件 {a["events"]} 个   日志更新 {datetime.fromtimestamp(mtime):%H:%M:%S}')
    print(line)
    print(f'当前状态   {a["status"]}')
    if a['turn']:
        print(f'本轮 turn {a["turn"]}（step {a["step"]}）已进行 {hms(a["turn_elapsed"])}')
    if a['phase']:
        order = ['ttft', 'thinking', 'text', 'tool', 'compaction']
        label = {'ttft': '读入/首token', 'thinking': '思考', 'text': '生成', 'tool': '工具', 'compaction': '压缩'}
        parts = [f'{label[k]} {hms(a["phase"][k])}' for k in order if k in a['phase']]
        print('阶段分布   ' + '  |  '.join(parts))
    if a['tools']:
        shown = a['tools'][-6:]
        ts = '  '.join(f'{n} {hms(d)}' for n, d in shown)
        total = sum(d for _, d in a['tools'])
        print(f'工具调用   {a["tool_calls"]} 次（共 {hms(total)}）: {ts}')
    if a['tokens']['in'] or a['tokens']['out']:
        print(f'本turn token  输入 {a["tokens"]["in"]}  输出 {a["tokens"]["out"]}')
    print(line)


def main():
    args = sys.argv[1:]
    watch = '--watch' in args
    args = [a for a in args if a != '--watch']

    if args and args[0] == '--list':
        for sid, f, m in sessions()[:12]:
            a = analyze(f)
            print(f'{sid[:19]}  {datetime.fromtimestamp(m):%m-%d %H:%M}  {a["title"][:30]}')
        return

    sid, path, mtime = pick(args[0] if args else None)
    if not watch:
        render(sid, path, mtime)
        return
    try:
        while True:
            os.system('clear')
            sid, path, mtime = pick(args[0] if args else None)
            render(sid, path, mtime)
            print('\n[每 5 秒刷新，Ctrl+C 退出]')
            time.sleep(5)
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()

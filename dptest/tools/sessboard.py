#!/usr/bin/env python3
"""sessboard — DSH 会话活动看板（浏览器可看的实时页面）。

复用 sessmon 的分析逻辑，输出一个每 4 秒自刷新的 HTML 看板：
每个会话一行/卡片，显示当前阶段、阶段耗时、本轮耗时、最近工具、压缩统计。

用法:
  sessboard.py                 # 监听 127.0.0.1:45999
  SESSBOARD_PORT=8080 sessboard.py
访问: http://127.0.0.1:45999/
"""
from __future__ import annotations

import glob
import html
import http.server
import json
import os
import socketserver
import sys
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sessmon import sessions, analyze, hms  # noqa: E402

PORT = int(os.environ.get('SESSBOARD_PORT', '45999'))
HOST = os.environ.get('SESSBOARD_HOST', '127.0.0.1')

# ------------------------------------------------------------------- caching
import threading as _th

_CACHE = {}
_CACHE_LOCK = _th.Lock()
CACHE_TTL = float(os.environ.get('SESSBOARD_CACHE_TTL', '8'))


def cached(key: str, producer, ttl: float = CACHE_TTL):
    """Memoize an expensive analysis for `ttl` seconds."""
    now = time.time()
    with _CACHE_LOCK:
        hit = _CACHE.get(key)
        if hit and now - hit[0] < ttl:
            return hit[1]
    val = producer()
    with _CACHE_LOCK:
        _CACHE[key] = (now, val)
    return val


def gather_cached(limit: int = 10):
    return cached(f'gather:{limit}', lambda: gather(limit))


def detail_cached(path: str):
    return cached(f'detail:{path}', lambda: analyze_detail(path), ttl=max(CACHE_TTL, 20))


PHASE_LABELS = [
    ('ttft', '读入/首token', '#8b949e'),
    ('thinking', '思考', '#d29922'),
    ('text', '生成', '#3fb950'),
    ('tool', '工具', '#58a6ff'),
    ('compaction', '压缩', '#f85149'),
]


def gather(limit: int = 10):
    out = []
    for sid, path, mtime in sessions()[:limit]:
        try:
            a = analyze(path)
        except Exception as e:
            a = {'title': f'(分析失败: {e})', 'model': '?', 'status': '?', 'phase': {},
                 'tools': [], 'tool_calls': 0, 'tokens': {'in': 0, 'out': 0},
                 'turn': 0, 'step': 0, 'turn_elapsed': 0, 'events': 0, 'idle_for': 0}
        a['sid'] = sid.replace('session-', '')
        a['mtime'] = mtime
        out.append(a)
    return out


def render_html(rows) -> str:
    now = datetime.now().strftime('%H:%M:%S')
    cards = []
    for a in rows:
        total = sum(a['phase'].values()) or 1
        bars = []
        for key, label, color in PHASE_LABELS:
            v = a['phase'].get(key, 0)
            if v <= 0:
                continue
            pct = max(1.5, v / total * 100)
            bars.append(
                f'<div class="seg" style="width:{pct:.2f}%;background:{color}" '
                f'title="{label} {hms(v)}"></div>')
        legend = ' '.join(
            f'<span class="lg"><i style="background:{c}"></i>{l} {hms(a["phase"].get(k,0))}</span>'
            for k, l, c in PHASE_LABELS if a['phase'].get(k, 0) > 0)
        tools = a['tools'][-5:]
        tool_str = ' '.join(f'{html.escape(n)}({hms(d)})' for n, d in tools) or '—'
        cards.append(f'''
<div class="card">
  <div class="hd">
    <span class="sid">{a['sid'][:8]}</span>
    <span class="title">{html.escape(a['title'][:48] or '(无标题)')}</span>
    <span class="when">{datetime.fromtimestamp(a['mtime']):%H:%M:%S}</span>
  </div>
  <div class="model">{html.escape(a['model'] or '?')} · 事件 {a['events']}</div>
  <div class="status">{html.escape(a['status'])}</div>
  <div class="meta">本轮 turn {a['turn']} (step {a['step']}) 已 {hms(a['turn_elapsed'])}
     &nbsp;|&nbsp; 本turn token 入 {a['tokens']['in']} 出 {a['tokens']['out']}
     &nbsp;|&nbsp; 工具 {a['tool_calls']} 次</div>
  <div class="bar">{''.join(bars)}</div>
  <div class="legend">{legend or '<span class="lg">无阶段数据</span>'}</div>
  <div class="tools">最近工具: {tool_str}</div>
</div>''')
    return f'''<!doctype html><html lang="zh"><head><meta charset="utf-8">
<meta http-equiv="refresh" content="4">
<title>DSH 会话看板</title>
<style>
 body{{background:#0d1117;color:#c9d1d9;font:13px/1.5 -apple-system,"Segoe UI",Roboto,"Microsoft YaHei",sans-serif;margin:0;padding:16px}}
 h1{{font-size:15px;margin:0 0 12px;color:#e6edf3;font-weight:600}}
 h1 small{{color:#8b949e;font-weight:400;margin-left:8px}}
 .card{{background:#161b22;border:1px solid #30363d;border-radius:8px;padding:12px 14px;margin-bottom:10px}}
 .hd{{display:flex;align-items:baseline;gap:8px}}
 .sid{{font-family:ui-monospace,monospace;color:#8b949e;font-size:12px}}
 .title{{color:#e6edf3;font-weight:600;flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}}
 .when{{color:#8b949e;font-size:12px}}
 .model{{color:#8b949e;font-size:12px;margin-top:2px}}
 .status{{margin:6px 0 4px;font-size:14px;color:#e6edf3}}
 .meta{{color:#8b949e;font-size:12px}}
 .bar{{display:flex;height:10px;border-radius:5px;overflow:hidden;background:#21262d;margin:8px 0 4px}}
 .seg{{height:100%}}
 .legend{{display:flex;gap:12px;flex-wrap:wrap;font-size:12px;color:#8b949e}}
 .lg{{display:inline-flex;align-items:center;gap:4px}}
 .lg i{{width:8px;height:8px;border-radius:2px;display:inline-block}}
 .tools{{color:#8b949e;font-size:12px;margin-top:4px;font-family:ui-monospace,monospace}}
 .foot{{color:#484f58;font-size:11px;margin-top:14px}}
</style></head><body>
<h1>DSH 会话看板 <small>每 4 秒自动刷新 · 生成于 {now}</small></h1>
{''.join(cards) if cards else '<div class="card">无会话</div>'}
<div class="foot">机器接口: <code>/api</code>(摘要) · <code>/api/all</code>(全量明细) · <code>/api/session/&lt;id&gt;</code>(单会话 steps/tools/compactions) · <code>/metrics</code>(Prometheus 文本)<br>数据源: ~/.dsh/sessions/ · 阶段判定基于会话事件流（读入/思考/生成/工具/压缩）</div>
</body></html>'''




# ---------------------------------------------------------------- detailed API
def analyze_detail(path: str) -> dict:
    """Per-session machine-readable detail: steps / tools / compactions / speed."""
    import subprocess
    p = subprocess.run(['zstdcat', path], capture_output=True, text=True)
    steps, tools, comps = {}, [], []
    evs = 0
    title, model = '', ''
    cur_tool = {}
    comp_start = None
    usage_by_step = {}
    for line in p.stdout.splitlines():
        try:
            e = json.loads(line)
        except Exception:
            continue
        t = e.get('type', '')
        ts = e.get('time') or e.get('time0')
        d = e.get('data') or {}
        if t == 'session/title':
            title = d.get('title', title)
        if not ts:
            continue
        evs += 1
        if t == 'request/header':
            cfg = (d.get('header') or {}).get('config') or {}
            if cfg.get('model'):
                model = f"{cfg.get('provider','?')}/{cfg['model']}"
        elif t == 'assistant/chunk':
            ch = d.get('chunk') or {}
            key = f'{d.get("turn")}/{d.get("step")}'
            st = steps.setdefault(key, {'turn': d.get('turn'), 'step': d.get('step'),
                                        'start': ts, 'first_token': None, 'end': ts,
                                        'input_tokens': 0, 'output_tokens': 0})
            st['end'] = ts
            ct = ch.get('type')
            if ct in ('reasoning-delta', 'text-delta') and st['first_token'] is None:
                st['first_token'] = ts
            if ct == 'usage':
                u = ch.get('usage') or {}
                st['input_tokens'] = u.get('inputTokens') or st['input_tokens']
                st['output_tokens'] += u.get('outputTokens') or 0
        elif t == 'tool/call':
            cur_tool[d.get('callId')] = {'name': d.get('name'), 'start': ts,
                                         'args_preview': str(d.get('arguments', ''))[:180]}
        elif t == 'tool/result':
            cid = ((d.get('message') or {}).get('source') or {}).get('callId')
            info = cur_tool.pop(cid, None) if cid else None
            if info:
                tools.append({'name': info['name'], 'start': info['start'],
                              'duration_s': round((ts - info['start']) / 1000, 1),
                              'args_preview': info['args_preview']})
        elif t == 'compaction/start':
            comp_start = ts
        elif t == 'compaction/end':
            if comp_start:
                comps.append({'start': comp_start, 'end': ts,
                              'duration_s': round((ts - comp_start) / 1000, 1)})
                comp_start = None
        elif t == 'compaction/summary':
            u = d.get('usage') or {}
            if comps:
                comps[-1]['input_tokens'] = u.get('inputTokens')
                comps[-1]['output_tokens'] = u.get('outputTokens')
                comps[-1]['summary_chars'] = len(str(d.get('summary', '')))
    # finalize steps
    step_list = []
    for k, st in steps.items():
        total = (st['end'] - st['start']) / 1000
        ttft = ((st['first_token'] - st['start']) / 1000) if st['first_token'] else None
        gen = ((st['end'] - st['first_token']) / 1000) if st['first_token'] else None
        tps = round(st['output_tokens'] / gen, 1) if gen and gen > 0.5 and st['output_tokens'] else None
        step_list.append({'turn': st['turn'], 'step': st['step'], 'start_ms': st['start'],
                          'total_s': round(total, 1), 'ttft_s': round(ttft, 2) if ttft is not None else None,
                          'generate_s': round(gen, 1) if gen is not None else None,
                          'input_tokens': st['input_tokens'], 'output_tokens': st['output_tokens'],
                          'tok_per_s': tps})
    step_list.sort(key=lambda x: x['start_ms'])
    tps_vals = [s['tok_per_s'] for s in step_list if s['tok_per_s']]
    ttft_vals = [s['ttft_s'] for s in step_list if s['ttft_s'] is not None]
    def med(v):
        return round(sorted(v)[len(v) // 2], 1) if v else None
    return {
        'session': os.path.basename(os.path.dirname(path)).replace('session-', ''),
        'title': title, 'model': model, 'events': evs,
        'last_event_ms': max([s['start_ms'] for s in step_list], default=None),
        'summary': {
            'turn_count': len({s['turn'] for s in step_list}),
            'step_count': len(step_list),
            'tool_calls': len(tools),
            'tool_seconds': round(sum(t['duration_s'] for t in tools), 1),
            'compaction_count': len(comps),
            'compaction_seconds': round(sum(c['duration_s'] for c in comps), 1),
            'gen_tps_median': med(tps_vals),
            'gen_tps_min': min(tps_vals) if tps_vals else None,
            'gen_tps_max': max(tps_vals) if tps_vals else None,
            'ttft_median_s': med([float(x) for x in ttft_vals]),
            'ttft_max_s': max(ttft_vals) if ttft_vals else None,
        },
        'steps': step_list[-40:],
        'tools': tools[-80:],
        'compactions': comps[-20:],
    }


def prometheus(rows) -> str:
    """Prometheus-style text metrics (grep-friendly for scripts/alerting)."""
    out = []
    for a in rows:
        sid = a['sid'][:8]
        lbl = f'{{session="{sid}"}}'
        out.append(f'dsh_session_events{lbl} {a["events"]}')
        out.append(f'dsh_session_turn{lbl} {a["turn"]}')
        out.append(f'dsh_session_turn_elapsed_seconds{lbl} {a["turn_elapsed"]:.1f}')
        out.append(f'dsh_session_idle_seconds{lbl} {a["idle_for"]:.1f}')
        out.append(f'dsh_session_input_tokens{lbl} {a["tokens"]["in"]}')
        out.append(f'dsh_session_output_tokens{lbl} {a["tokens"]["out"]}')
        out.append(f'dsh_session_tool_calls{lbl} {a["tool_calls"]}')
        for k, v in a['phase'].items():
            out.append(f'dsh_session_phase_seconds{{session="{sid}",phase="{k}"}} {v:.1f}')
        ts = 'current_tool' if a['status'].find('工具执行中') >= 0 else 'other'
        out.append(f'dsh_session_status{lbl} 1  # {ts}')
        out.append(f'# status_text{lbl} {a["status"]}')
    return '\n'.join(out) + '\n'


# ------------------------------------------------------------- trend snapshots
SNAP_DIR = os.environ.get('SESSBOARD_SNAP_DIR', '/home/cx/dptest/.sessboard')
SNAP_INTERVAL = float(os.environ.get('SESSBOARD_SNAP_INTERVAL', '30'))


def snapshot_loop():
    """Append one JSON line per session every SNAP_INTERVAL seconds.

    Machine-readable history: each line is a flat metric row, so trend analysis
    (`jq`/pandas) can answer "when did it start getting slow" without re-parsing
    the session logs.
    """
    os.makedirs(SNAP_DIR, exist_ok=True)
    out_path = os.path.join(SNAP_DIR, 'metrics.jsonl')
    while True:
        try:
            rows = gather_cached()
            ts = time.time()
            with open(out_path, 'a', encoding='utf-8') as f:
                for a in rows:
                    f.write(json.dumps({
                        'ts': round(ts, 1),
                        'session': a['sid'][:8],
                        'title': a['title'][:60],
                        'model': a['model'],
                        'status': a['status'],
                        'turn': a['turn'], 'step': a['step'],
                        'turn_elapsed_s': round(a['turn_elapsed'], 1),
                        'idle_s': round(a['idle_for'], 1),
                        'input_tokens': a['tokens']['in'],
                        'output_tokens': a['tokens']['out'],
                        'tool_calls': a['tool_calls'],
                        'phase_seconds': {k: round(v, 1) for k, v in a['phase'].items()},
                        'events': a['events'],
                    }, ensure_ascii=False) + '\n')
        except Exception as e:      # never die on snapshot failure
            print(f'snapshot error: {e}', flush=True)
        time.sleep(SNAP_INTERVAL)


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.split('?')[0]
        # machine-readable detail for one session
        if path.startswith('/api/session/'):
            want = path.rsplit('/', 1)[-1]
            for sid, spath, mtime in sessions():
                if want in sid:
                    body = json.dumps(detail_cached(spath), ensure_ascii=False, default=str).encode()
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/json; charset=utf-8')
                    self.send_header('Content-Length', str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
            body = json.dumps({'error': 'session not found', 'want': want}).encode()
            self.send_response(404)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        # all sessions, detailed
        if path == '/api/all':
            body = json.dumps([detail_cached(sp) for _, sp, _ in sessions()[:6]],
                              ensure_ascii=False, default=str).encode()
            ctype = 'application/json; charset=utf-8'
        elif path == '/metrics.txt' or path == '/metrics':
            body = prometheus(gather_cached()).encode()
            ctype = 'text/plain; charset=utf-8'
        elif path.startswith('/api'):
            body = json.dumps(gather_cached(), ensure_ascii=False, default=str).encode()
            ctype = 'application/json; charset=utf-8'
        else:
            body = render_html(gather_cached()).encode()
            ctype = 'text/html; charset=utf-8'
        self.send_response(200)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == '__main__':
    socketserver.TCPServer.allow_reuse_address = True
    _th.Thread(target=snapshot_loop, daemon=True).start()
    with socketserver.ThreadingTCPServer((HOST, PORT), Handler) as httpd:
        print(f'sessboard on http://{HOST}:{PORT}/  snapshots -> {SNAP_DIR}/metrics.jsonl every {SNAP_INTERVAL:.0f}s', flush=True)
        httpd.serve_forever()

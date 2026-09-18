#!/usr/bin/env python3
"""sess-speed — 从会话日志反推模型真实生成速度（tokens/s）与耗时构成。

对每个 step，取 usage（input/output tokens）与该 step 的首末 chunk 时间戳，
算出实测 prefill/生成速度，用于回答"压缩/生成耗时是否正常"。

用法: sess-speed.py <session前缀> [--last N]
"""
from __future__ import annotations

import glob
import json
import os
import subprocess
import sys
from datetime import datetime

SESS_ROOT = os.path.expanduser('~/.dsh/sessions/--home-cx-dptest--')


def main():
    sid = sys.argv[1] if len(sys.argv) > 1 else '781207bb'
    last_n = 12
    if '--last' in sys.argv:
        last_n = int(sys.argv[sys.argv.index('--last') + 1])

    path = None
    for d in sorted(glob.glob(os.path.join(SESS_ROOT, 'session-*')), key=os.path.getmtime, reverse=True):
        if sid in os.path.basename(d):
            path = d
            break
    if not path:
        sys.exit('session not found')

    p = subprocess.run(['zstdcat', os.path.join(path, 'session.jsonl.zstd')],
                       capture_output=True, text=True)

    # per-step aggregation
    steps = {}          # (turn,step) -> dict
    model = '?'
    for line in p.stdout.splitlines():
        try:
            e = json.loads(line)
        except Exception:
            continue
        t = e.get('type', '')
        ts = e.get('time') or e.get('time0')
        d = e.get('data') or {}
        if t == 'request/header':
            cfg = (d.get('header') or {}).get('config') or {}
            if cfg.get('model'):
                model = f"{cfg.get('provider','?')}/{cfg['model']}"
            continue
        if not ts:
            continue
        if t == 'assistant/chunk':
            ch = d.get('chunk') or {}
            key = (d.get('turn'), d.get('step'))
            st = steps.setdefault(key, {'first': ts, 'first_text': None, 'last': ts, 'usage': None})
            st['last'] = ts
            ct = ch.get('type')
            if ct in ('reasoning-delta', 'text-delta') and st['first_text'] is None:
                st['first_text'] = ts
            if ct == 'usage':
                st['usage'] = ch.get('usage') or {}

    rows = []
    for (turn, step), st in steps.items():
        u = st['usage'] or {}
        it = u.get('inputTokens') or 0
        ot = u.get('outputTokens') or 0
        total = (st['last'] - st['first']) / 1000
        ttft = ((st['first_text'] - st['first']) / 1000) if st['first_text'] else None
        gen = ((st['last'] - st['first_text']) / 1000) if st['first_text'] else None
        rows.append({
            'turn': turn, 'step': step, 'start': st['first'], 'total': total,
            'ttft': ttft, 'gen': gen, 'in': it, 'out': ot,
            'tps': (ot / gen) if gen and gen > 0.5 and ot else None,
        })
    rows.sort(key=lambda r: r['start'])
    rows = [r for r in rows if r['in'] or r['out']][-last_n:]

    print(f'会话 {os.path.basename(path)[:27]}   模型 {model}')
    print('=' * 92)
    print(f'{"时间":>8} {"turn/step":>10} {"输入tok":>8} {"输出tok":>8} {"TTFT":>7} {"生成s":>7} {"tok/s":>7}')
    print('-' * 92)
    for r in rows:
        tm = datetime.fromtimestamp(r['start'] / 1000).strftime('%H:%M:%S')
        print(f'{tm:>8} {str(r["turn"])+"/"+str(r["step"]):>10} {r["in"]:>8} {r["out"]:>8} '
              f'{(f"{r[chr(39)+chr(39)]}" if False else (f"{r["ttft"]:.1f}" if r["ttft"] is not None else "-")):>7} '
              f'{(f"{r[chr(34)+chr(34)]}" if False else (f"{r["gen"]:.1f}" if r["gen"] is not None else "-")):>7} '
              f'{(f"{r["tps"]:.1f}" if r["tps"] else "-"):>7}')

    vals = [r['tps'] for r in rows if r['tps']]
    if vals:
        print('-' * 92)
        print(f'生成速度: 中位 {sorted(vals)[len(vals)//2]:.1f} tok/s  |  范围 {min(vals):.1f}–{max(vals):.1f} tok/s  |  样本 {len(vals)}')
    ttf = [r['ttft'] for r in rows if r['ttft'] is not None]
    if ttf:
        print(f'TTFT(首token延迟): 中位 {sorted(ttf)[len(ttf)//2]:.1f}s  |  最大 {max(ttf):.1f}s  （含长历史 prefill）')


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""sess-timeline — 会话耗时归因：谁占用了时间（模型生成/工具/压缩/等待）。

输出最近 N 小时的时间线块 + 归因统计，回答"时间到底花在哪"。

用法: sess-timeline.py <session-id前缀> [--hours N]
"""
from __future__ import annotations

import glob
import json
import os
import subprocess
import sys
from datetime import datetime

SESS_ROOT = os.path.expanduser('~/.dsh/sessions/--home-cx-dptest--')


def pick(arg: str):
    for d in sorted(glob.glob(os.path.join(SESS_ROOT, 'session-*')), key=os.path.getmtime, reverse=True):
        if arg in os.path.basename(d):
            return d
    sys.exit('not found')


def events(path: str):
    p = subprocess.run(['zstdcat', os.path.join(path, 'session.jsonl.zstd')],
                       capture_output=True, text=True)
    for line in p.stdout.splitlines():
        try:
            yield json.loads(line)
        except Exception:
            continue


def main():
    sid = sys.argv[1] if len(sys.argv) > 1 else '781207bb'
    hours = 3.0
    if '--hours' in sys.argv:
        hours = float(sys.argv[sys.argv.index('--hours') + 1])
    path = pick(sid)

    now = None
    evs = []
    for e in events(path):
        ts = e.get('time') or e.get('time0')
        if ts:
            evs.append((ts, e))
            now = ts
    if not evs:
        sys.exit('no events')
    cutoff = now - hours * 3600 * 1000

    # ---- interval classification ----
    spans = []          # (start, end, kind, label)
    open_tool = {}
    comp_start = None
    comp_other_events = 0
    model_span = None
    tool_spans = []

    def close(span):
        if span:
            spans.append(span)

    for ts, e in evs:
        t = e.get('type', '')
        d = e.get('data') or {}
        if t == 'tool/call':
            cid = d.get('callId')
            name = d.get('name', '?')
            args = str(d.get('arguments', ''))[:200]
            open_tool[cid] = {'start': ts, 'name': name, 'args': args}
        elif t == 'tool/result':
            src = ((d.get('message') or {}).get('source') or {})
            cid = src.get('callId')
            info = open_tool.pop(cid, None) if cid else None
            if info:
                tool_spans.append((info['start'], ts, info['name'], info['args']))
                close((info['start'], ts, 'tool', f"{info['name']}"))
        elif t == 'compaction/start':
            comp_start = ts
        elif t == 'compaction/end':
            if comp_start:
                spans.append((comp_start, ts, 'compaction', 'compaction'))
                comp_start = None
        elif t == 'assistant/chunk':
            ch = d.get('chunk') or {}
            if ch.get('type') in ('reasoning-delta', 'text-delta'):
                if model_span is None:
                    model_span = ts
                else:
                    model_span = ts  # extend
        elif t in ('turn/start', 'turn/end', 'step/start', 'step/end'):
            pass

    # ---- report ----
    print(f'会话 {os.path.basename(path)[:27]}  最近 {hours}h  事件 {len(evs)}')
    print('=' * 78)

    # 1. compaction spans
    cs = [(a, b) for a, b, k, _ in spans if k == 'compaction']
    if cs:
        print(f'\n【上下文压缩】{len(cs)} 次')
        for a, b in cs[-8:]:
            if b < cutoff:
                continue
            print(f'  {datetime.fromtimestamp(a/1000):%m-%d %H:%M:%S} → {datetime.fromtimestamp(b/1000):%H:%M:%S}'
                  f'  持续 {(b-a)/1000/60:.1f} 分钟')
        total = sum((b - a) / 1000 for a, b in cs if b >= cutoff)
        print(f'  合计: {total/60:.1f} 分钟')
    else:
        print('\n【上下文压缩】无')

    # 2. tool spans — top slowest + cursor-related
    ts_recent = [(a, b, n, ar) for a, b, n, ar in tool_spans if b >= cutoff]
    print(f'\n【工具调用】{len(ts_recent)} 次（最近 {hours}h）')
    ts_recent.sort(key=lambda x: -(x[1] - x[0]))
    for a, b, n, ar in ts_recent[:8]:
        dur = (b - a) / 1000
        flag = ' 🎯CURSOR' if ('cursor' in ar.lower() or 'cursor' in n.lower()) else ''
        print(f'  {datetime.fromtimestamp(a/1000):%H:%M:%S} {n:12s} {dur:7.1f}s{flag}  {ar[:70]}')
    total_tool = sum((b - a) / 1000 for a, b, _, _ in ts_recent)
    cursor_spans = [(a, b) for a, b, n, ar in ts_recent if 'cursor' in ar.lower() or 'cursor' in n.lower()]
    cursor_total = sum((b - a) / 1000 for a, b in cursor_spans)
    print(f'  工具合计: {total_tool/60:.1f} 分钟')
    print(f'  其中 CURSOR 相关: {len(cursor_spans)} 次, {cursor_total/60:.1f} 分钟')

    # 3. model generation time (approximate: first→last chunk within a step)
    print('\n【模型生成】按 step 的首末 chunk 估算')
    step_first = {}
    step_last = {}
    for ts, e in evs:
        if ts < cutoff or e.get('type') != 'assistant/chunk':
            continue
        d = e.get('data') or {}
        key = (d.get('turn'), d.get('step'))
        step_first.setdefault(key, ts)
        step_last[key] = ts
    gen_total = 0.0
    gen_slow = []
    for k in step_first:
        dur = (step_last[k] - step_first[k]) / 1000
        gen_total += dur
        if dur > 60:
            gen_slow.append((k, dur, step_first[k]))
    gen_slow.sort(key=lambda x: -x[1])
    for (turn, step), dur, st in gen_slow[:6]:
        print(f'  turn{turn} step{step}: {dur/60:.1f} 分钟 (起 {datetime.fromtimestamp(st/1000):%H:%M:%S})')
    print(f'  生成区间合计: {gen_total/60:.1f} 分钟（含工具等待，粗略）')

    # 4. 时间线块（最近 60 分钟，每块 = 相邻事件间隔 > 30s 的静默）
    print('\n【长静默块】(相邻事件间隔 > 30s，最近 90 分钟)')
    prev = None
    prev_desc = ''
    gaps = []
    for ts, e in evs:
        t = e.get('type', '')
        if prev and ts - prev > 30000 and ts >= now - 90 * 60 * 1000:
            d = e.get('data') or {}
            desc = t
            if t == 'assistant/chunk':
                desc = (d.get('chunk') or {}).get('type', t)
            gaps.append((prev, ts, prev_desc, desc))
        prev = ts
        t2 = e.get('type', '')
        if t2 == 'tool/call':
            prev_desc = 'after tool/call ' + str((e.get('data') or {}).get('name', ''))
        elif t2 == 'compaction/start':
            prev_desc = 'during compaction'
        else:
            prev_desc = t2
    for a, b, pa, pb in gaps[-10:]:
        print(f'  {datetime.fromtimestamp(a/1000):%H:%M:%S} --{(b-a)/1000:6.0f}s--> {datetime.fromtimestamp(b/1000):%H:%M:%S}'
              f'   [{pa} → {pb}]')


if __name__ == '__main__':
    main()

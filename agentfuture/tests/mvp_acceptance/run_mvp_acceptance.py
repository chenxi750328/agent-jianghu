#!/usr/bin/env python3
"""江湖约战原子 MVP · 黑盒验收入口。

进程内（默认）：
    python tests/mvp_acceptance/run_mvp_acceptance.py --gate
线上：
    JIANGHU_HUB_URL=https://auth.agent-jianghu.online JIANGHU_HUB_ADMIN_SECRET=... \
        python tests/mvp_acceptance/run_mvp_acceptance.py --gate
单条：
    ... --case TC-001 [--case TC-MVP-X02]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import secrets
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO))

DEFAULT_PREFIX = "test:mvp_acc:"


def _norm_case_id(s: str) -> str:
    s = s.strip().upper()
    if s.startswith("TC-DUEL-ATOM-") or s.startswith("TC-MVP-"):
        out = s
    elif s.startswith("TC-X") or s.startswith("X"):
        out = "TC-MVP-" + s.split("-")[-1]
    else:
        out = "TC-DUEL-ATOM-" + s.replace("TC-", "")
    return out.replace("017A", "017a").replace("017B", "017b")


def _setup_inprocess_env() -> str:
    prefix = os.environ.setdefault("JIANGHU_HUB_KEY_PREFIX", DEFAULT_PREFIX)
    if not prefix.startswith("test:"):
        sys.exit(f"拒绝运行：进程内模式 JIANGHU_HUB_KEY_PREFIX 必须以 test: 开头（当前 {prefix!r}）")
    os.environ.setdefault("JIANGHU_HUB_ADMIN_SECRET", secrets.token_urlsafe(24))
    os.environ.setdefault("JIANGHU_DUEL_MIN_TIMEOUT_SEC", "1")
    return prefix


def _redis_cleanup(prefix: str) -> int:
    from services.jianghu_hub._redis import connect

    r = connect()
    n = 0
    for k in r.scan_iter(match=f"{prefix}*", count=500):
        n += r.delete(k)
    return n


def _run_case(hub, c) -> dict:
    from harness import CaseFail, CaseSkip, Ctx

    ctx = Ctx(hub)
    t0 = time.time()
    res = {"case_id": c["id"], "title": c["title"], "design_s5": c["s5"], "scope": c["scope"]}
    try:
        c["fn"](ctx)
        res["verdict"] = "PASS"
    except CaseSkip as e:
        res["verdict"] = "SKIP"
        res["reason"] = str(e)
    except AssertionError as e:
        res["verdict"] = "FAIL"
        res["failure_kind"] = getattr(e, "kind", "assertion") if isinstance(e, CaseFail) else "assertion"
        res["reason"] = str(e)
    except Exception as e:  # harness 自身异常与实现缺陷要可区分
        res["verdict"] = "FAIL"
        res["failure_kind"] = "exception"
        res["reason"] = f"{type(e).__name__}: {e}"
        res["traceback"] = traceback.format_exc(limit=6)
    res["evidence"] = ctx.evidence[-40:]
    if ctx.notes:
        res["notes"] = ctx.notes
    res["duration_sec"] = round(time.time() - t0, 2)
    return res


def main() -> int:
    ap = argparse.ArgumentParser(description="江湖约战 MVP 黑盒验收")
    ap.add_argument("--gate", action="store_true", help="任一用例 FAIL 则 exit 1")
    ap.add_argument("--case", action="append", default=[], help="只跑指定用例，可重复（TC-001 / TC-DUEL-ATOM-001 / X02）")
    ap.add_argument("--list", action="store_true", help="列出用例后退出")
    args = ap.parse_args()

    hub_url = os.getenv("JIANGHU_HUB_URL", "").strip()
    online = bool(hub_url)
    prefix = None
    if not online:
        prefix = _setup_inprocess_env()

    from cases import CASES, skip_registry
    from harness import Hub, HttpTransport, InProcessTransport, env_short_timeout

    if args.list:
        for c in CASES:
            print(f"{c['id']:<20} §5{c['s5']:<8} {c['scope']:<11} {c['title']}")
        for sid, title, s5, why in skip_registry():
            print(f"{sid:<20} §5{s5:<8} {'skip':<11} {title}（{why}）")
        return 0

    selected = CASES
    if args.case:
        want = {_norm_case_id(x) for x in args.case}
        selected = [c for c in CASES if c["id"] in want]
        missing = want - {c["id"] for c in selected}
        if missing:
            print(f"未知用例: {sorted(missing)}", file=sys.stderr)
            return 2

    if online:
        admin = os.getenv("JIANGHU_HUB_ADMIN_SECRET", "").strip()
        if not admin:
            print("线上模式需要 JIANGHU_HUB_ADMIN_SECRET", file=sys.stderr)
            return 2
        transport = HttpTransport(hub_url)
        margin = 5.0
    else:
        admin = os.environ["JIANGHU_HUB_ADMIN_SECRET"]
        try:
            pre_clean = _redis_cleanup(prefix)
        except Exception as e:
            print(f"Redis 不可用（进程内模式需要 127.0.0.1:6379）: {e}", file=sys.stderr)
            return 2
        transport = InProcessTransport()
        margin = 1.5

    run_tag = secrets.token_hex(3)
    hub = Hub(transport, admin, id_prefix=f"mvp_acc_{run_tag}_", short_timeout=env_short_timeout(online),
              timeout_margin=margin)
    started = dt.datetime.now()
    print(f"[mvp_acceptance] mode={transport.label} url={hub_url or '-'} prefix={prefix or '-'} "
          f"short_timeout={hub.short_timeout}s cases={len(selected)} duel_routes={hub.route_exists('/duel/faucet')}")

    results = []
    try:
        for c in selected:
            res = _run_case(hub, c)
            results.append(res)
            tail = "" if res["verdict"] == "PASS" else f" [{res.get('failure_kind', '')}] {res.get('reason', '')}"
            print(f"  {res['verdict']:<4} {c['id']:<20} §5{c['s5']:<8} {res['duration_sec']:>6}s{tail}")
    finally:
        revoked, issued = hub.revoke_all()
        cleaned = _redis_cleanup(prefix) if not online else 0

    if not args.case:
        for sid, title, s5, why in skip_registry():
            results.append({"case_id": sid, "title": title, "design_s5": s5, "scope": "skip",
                            "verdict": "SKIP", "reason": why, "evidence": []})
            print(f"  SKIP {sid:<20} §5{s5:<8} {why}")

    summary = {k: sum(1 for r in results if r["verdict"] == k) for k in ("PASS", "FAIL", "SKIP")}
    kinds = {}
    for r in results:
        if r["verdict"] == "FAIL":
            kinds[r["failure_kind"]] = kinds.get(r["failure_kind"], 0) + 1
    report = {
        "suite": "mvp_acceptance",
        "orAnchor": "OR-JH-DUEL-ATOM-01-20260730",
        "contract": "docs/design/江湖约战_MVP_API契约_V1.md",
        "mode": transport.label,
        "hub_url": hub_url or None,
        "key_prefix": prefix,
        "short_timeout_sec": hub.short_timeout,
        "started_at": started.isoformat(timespec="seconds"),
        "finished_at": dt.datetime.now().isoformat(timespec="seconds"),
        "selected": [c["id"] for c in selected],
        "summary": summary,
        "fail_kinds": kinds,
        "identities": {"issued": issued, "revoked": revoked},
        "redis_keys_cleaned": cleaned,
        "results": results,
    }
    out_dir = HERE / "reports"
    out_dir.mkdir(exist_ok=True)
    out = out_dir / f"mvp_acceptance-{started.strftime('%Y%m%d-%H%M%S')}.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[mvp_acceptance] PASS={summary['PASS']} FAIL={summary['FAIL']} SKIP={summary['SKIP']} "
          f"fail_kinds={kinds} revoked={revoked}/{issued} report={out.relative_to(REPO)}")
    if args.gate and summary["FAIL"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

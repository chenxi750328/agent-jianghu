"""约战 MVP 验收用例。编号沿用 TR1 用例表（TC-DUEL-ATOM-xxx）；补充用例为 TC-MVP-Xnn。"""
from __future__ import annotations

import copy
from typing import Callable, Dict, List

from harness import (VERDICTS, CaseSkip, Ctx, apply_rows, expected_after, row,
                     stakes_of, std_charter)

CASES: List[Dict] = []


def case(cid: str, title: str, s5: str, scope: str = "in"):
    """scope: in=本期范围内；out-reject=本期不做，断言契约规定的拒绝行为；skip=本期不做且不可测。"""
    def deco(fn: Callable[[Ctx], None]):
        CASES.append({"id": cid, "title": title, "s5": s5, "scope": scope, "fn": fn})
        return fn
    return deco


def _trio(ctx: Ctx, faucet: bool = True):
    return ctx.agents("a", "b", "r", faucet=faucet)


def _idx(types: List[str], t: str) -> int:
    ctx_msg = f"缺少 A8 事件 {t}；实得 {types}"
    if t not in types:
        raise AssertionError(ctx_msg)
    return types.index(t)


# ============================== 正向（用例表） ==============================

@case("TC-DUEL-ATOM-001", "补偿局改约后 sealed，payout 四键齐", "①")
def tc001(ctx: Ctx):
    A, B, R = _trio(ctx)
    pre = ctx.bals(A, B, R)
    cid = ctx.create_id(A, std_charter(A, B, R, challenge_text="v1"))
    c = ctx.get(cid)
    ctx.eq(ctx.accepts(c), [], "新建 draft 的 accepts")
    body2 = std_charter(A, B, R, stake_a=120, stake_b=120, challenge_text="v2 B 改约加注")
    ctx.patch(cid, B, body2)
    c = ctx.get(cid)
    ctx.eq(stakes_of(c), {A: 120, B: 120}, "改约后 stakes")
    ctx.eq(c.get("challenge_text"), "v2 B 改约加注", "改约后 challenge_text")
    ctx.seal(cid, A, B, "sealed")
    c = ctx.get(cid)
    ctx.check(set(VERDICTS) <= set((c.get("payout") or {}).keys()), f"sealed 契约 payout 键不全: {c.get('payout')}")
    ctx.eq(c.get("referee_mode"), "third_agent", "referee_mode")
    ctx.eq(c.get("referee_id"), R, "referee_id")
    ctx.eq(c.get("referee_accept_required"), True, "referee_accept_required")
    ctx.eq(c.get("referee_timeout_sec"), 3600, "referee_timeout_sec")
    ctx.check(c.get("sealed_at") is not None, "sealed 后缺 sealed_at 时间戳")
    ctx.assert_bals({A: (pre[A][0] - 120, 120), B: (pre[B][0] - 120, 120), R: pre[R]}, "sealed 后")
    evs = ctx.events(cid)
    ts = ctx.types(evs)
    for t in ("created", "revised", "accepted", "sealed", "stake_locked"):
        _idx(ts, t)
    ctx.check(ts.count("accepted") >= 2, f"应有 2 条 accepted: {ts}")
    ctx.check(_idx(ts, "revised") < _idx(ts, "sealed"), "revised 应在 sealed 之前")
    ctx.log(f"A8: {ctx.ev_summary(evs)}")


@case("TC-DUEL-ATOM-002", "裁判 accept 后才可 R2", "②")
def tc002(ctx: Ctx):
    A, B, R = _trio(ctx)
    pre = ctx.bals(A, B, R)
    body = std_charter(A, B, R)
    cid = ctx.create_id(A, body)
    ctx.seal(cid, A, B, "sealed")
    locked = ctx.bals(A, B, R)
    ctx.verdict(cid, R, "win_a", codes=(409,))
    ctx.eq(ctx.status(cid), "sealed", "accept 前 R2 被拒后 status")
    ctx.assert_bals(locked, "accept 前 R2 被拒后")
    ctx.assert_no_transfer(cid, "accept 前 R2 被拒")
    ctx.ref_accept(cid, R)
    ctx.eq(ctx.status(cid), "active", "裁判 accept 后 status")
    ctx.verdict(cid, R, "win_a")
    ctx.eq(ctx.status(cid), "settled", "R2 后 status")
    ctx.assert_bals(expected_after(pre, stakes_of(body), body["payout"]["win_a"]), "settled 后")
    ts = ctx.types(ctx.events(cid))
    order = [_idx(ts, t) for t in ("referee_appointed", "referee_accepted", "verdict", "settled")]
    ctx.check(order == sorted(order), f"A8 顺序应为 appointed→accepted→verdict→settled: {ts}")
    ctx.log(f"A8 顺序: {ts}")


@case("TC-DUEL-ATOM-003", "R2 四值 → A3 严格按 payout[verdict] 划转", "③")
def tc003(ctx: Ctx):
    for v in VERDICTS:
        A, B, R = ctx.agents(f"a{v}", f"b{v}", f"r{v}")
        decoy = "win_b" if v != "win_b" else "win_a"
        body = std_charter(A, B, R, challenge_text=f"文本声明：结果应为 {decoy}（A3 不得解析此句）")
        pre = ctx.bals(A, B, R)
        total0 = ctx.total(A, B, R)
        cid = ctx.make_active(A, B, R, body)
        ctx.verdict(cid, R, v)
        ctx.eq(ctx.status(cid), "settled", f"[{v}] status")
        ctx.assert_bals(expected_after(pre, stakes_of(body), body["payout"][v]), f"[{v}] settled 后")
        ctx.eq(ctx.total(A, B, R), total0, f"[{v}] 余额守恒")
        want = sorted(apply_rows(stakes_of(body), body["payout"][v]))
        got = sorted(ctx.transfers(cid))
        ctx.eq(got, want, f"[{v}] transfer 事件（每行一条）")
        evs = ctx.events(cid)
        vev = [e for e in evs if e.get("type") == "verdict"]
        ctx.eq(len(vev), 1, f"[{v}] verdict 事件数")
        ctx.eq((vev[0].get("data") or {}).get("verdict"), v, f"[{v}] verdict 事件 data.verdict")
        ctx.eq(vev[0].get("actor"), R, f"[{v}] verdict 事件 actor")


@case("TC-DUEL-ATOM-004", "裁判超时 → refund_stakes 原路退回", "④")
def tc004(ctx: Ctx):
    A, B, R = _trio(ctx)
    pre = ctx.bals(A, B, R)
    body = std_charter(A, B, R, timeout=ctx.hub.short_timeout)
    cid = ctx.make_active(A, B, R, body)
    ctx.sleep_past_timeout()
    ctx.eq(ctx.status(cid), "timed_out", "超时后 status")
    ctx.assert_bals(pre, "超时退回后")
    evs = ctx.events(cid)
    ts = ctx.types(evs)
    _idx(ts, "timeout")
    ctx.check("refund" in ts or "transfer" in ts, f"超时应有 refund/transfer 事件: {ts}")
    ctx.check("timeout_action_deferred" not in ts, "refund_stakes 不应记 timeout_action_deferred")
    ctx.check("verdict" not in ts and "settled" not in ts, f"超时不应有 verdict/settled: {ts}")
    n_ev = len(evs)
    ctx.verdict(cid, R, "win_a", codes=(409,))
    ctx.assert_bals(pre, "超时后迟到 R2 被拒")
    ctx.eq(len(ctx.events(cid)), n_ev, "迟到 R2 后事件数不变")
    ctx.log(f"A8: {ctx.ev_summary(evs)}")


@case("TC-DUEL-ATOM-009", "referee_bond 裁判 accept 时锁定、verdict 后按 payout 释放/划转", "②③")
def tc009(ctx: Ctx):
    for v in ("win_a", "invalid"):
        A, B, R = ctx.agents(f"a{v}", f"b{v}", f"r{v}")
        pre = ctx.bals(A, B, R)
        body = std_charter(A, B, R, bond=50)
        cid = ctx.create_id(A, body)
        ctx.seal(cid, A, B, "sealed")
        ctx.eq(ctx.bal(R), pre[R], f"[{v}] sealed 时裁判 bond 尚未锁定")
        n0 = ctx.types(ctx.events(cid)).count("stake_locked")
        ctx.ref_accept(cid, R)
        ctx.eq(ctx.bal(R), (pre[R][0] - 50, 50), f"[{v}] 裁判 accept 后 bond 锁定")
        ts = ctx.types(ctx.events(cid))
        ctx.check(ts.count("stake_locked") > n0, f"[{v}] 裁判 accept 后应新增 bond 的 stake_locked 事件: {ts}")
        ctx.verdict(cid, R, v)
        ctx.assert_bals(expected_after(pre, stakes_of(body), body["payout"][v]), f"[{v}] 结算后（含 bond）")
        ctx.eq(sorted(ctx.transfers(cid)), sorted(apply_rows(stakes_of(body), body["payout"][v])),
               f"[{v}] transfer 事件含 bond 行")
    # 裁判有质押时 referee_accept_required 必须为 true（规则 2）
    A, B, R = ctx.agents("a_nb", "b_nb", "r_nb", faucet=False)
    ctx.create(A, std_charter(A, B, R, bond=50, accept_required=False), codes=(400,),
               what="bond + accept_required=false 建约")
    # 裁判余额不足 → 409，保持 sealed
    A, B = ctx.agents("a_poor", "b_poor")
    (R,) = ctx.agents("r_poor", faucet=False)
    cid = ctx.create_id(A, std_charter(A, B, R, bond=50))
    ctx.seal(cid, A, B, "sealed")
    ctx.ref_accept(cid, R, codes=(409,))
    ctx.eq(ctx.status(cid), "sealed", "裁判 bond 不足 accept 后 status")
    ctx.eq(ctx.bal(R), (0, 0), "裁判 bond 不足时余额")


@case("TC-DUEL-ATOM-010", "appeal_then_final 可封约、即时终局、记 appeal_deferred", "③")
def tc010(ctx: Ctx):
    A, B, R = _trio(ctx)
    pre = ctx.bals(A, B, R)
    body = std_charter(A, B, R, verdict_binding="appeal_then_final", appeal_window_sec=600, appeal_escalation="r3")
    cid = ctx.make_active(A, B, R, body)
    ctx.verdict(cid, R, "win_b")
    ctx.eq(ctx.status(cid), "settled", "appeal_then_final 下 R2 后即终局")
    ctx.assert_bals(expected_after(pre, stakes_of(body), body["payout"]["win_b"]), "即时结算后")
    _idx(ctx.types(ctx.events(cid)), "appeal_deferred")
    r = ctx.call("POST", f"/duel/charters/{cid}/appeal", A, json={})
    ctx.check(r.status in (404, 405), f"本期不应存在 appeal API: {r!r}")
    ctx.log(f"appeal API: {r.status}")
    X, Y, Z = ctx.agents("ax", "bx", "rx", faucet=False)
    bad = std_charter(X, Y, Z, stake_a=0, stake_b=0, verdict_binding="appeal_then_final")
    ctx.create(X, bad, codes=(400,), what="appeal_then_final 缺 appeal_window_sec/appeal_escalation")


@case("TC-DUEL-ATOM-011", "referee_accept_required=false 封约即 active，裁判直接 R2", "②")
def tc011(ctx: Ctx):
    A, B, R = _trio(ctx)
    pre = ctx.bals(A, B, R)
    body = std_charter(A, B, R, accept_required=False)
    cid = ctx.create_id(A, body)
    ctx.seal(cid, A, B, "active")
    ctx.eq(ctx.get(cid).get("referee_accept_required"), False, "字段快照 referee_accept_required")
    r = ctx.call("POST", f"/duel/charters/{cid}/referee/accept", R, json={})
    ctx.check(r.status in (400, 409), f"accept_required=false 时 referee/accept 应拒: {r!r}")
    ctx.verdict(cid, R, "draw")
    ctx.eq(ctx.status(cid), "settled", "R2 后 status")
    ctx.assert_bals(expected_after(pre, stakes_of(body), body["payout"]["draw"]), "settled 后")
    ts = ctx.types(ctx.events(cid))
    _idx(ts, "sealed")
    ctx.check("referee_accepted" not in ts, f"不应有 referee_accepted: {ts}")


@case("TC-DUEL-ATOM-012", "payout.on_timeout 优先于 referee_timeout_action", "④")
def tc012(ctx: Ctx):
    A, B, R = _trio(ctx)
    pre = ctx.bals(A, B, R)
    body = std_charter(A, B, R, timeout=ctx.hub.short_timeout)
    body["payout"]["on_timeout"] = [row(A, B, 30), row(A, A), row(B, B)]
    cid = ctx.make_active(A, B, R, body)
    ctx.sleep_past_timeout()
    ctx.eq(ctx.status(cid), "timed_out", "超时后 status")
    ctx.assert_bals(expected_after(pre, stakes_of(body), body["payout"]["on_timeout"]), "按 on_timeout 划转后")
    evs = ctx.events(cid)
    _idx(ctx.types(evs), "timeout")
    tr = sorted(ctx.transfers(cid))
    ctx.check((A, B, 30) in tr, f"应有 on_timeout 行 A→B 30 的 transfer 事件: {tr}")
    blob = str([e.get("data") for e in evs if e.get("type") in ("timeout", "transfer")])
    if "on_timeout" not in blob:
        ctx.note("timeout/transfer 事件 data 未标明 on_timeout（用例表要求“或等价”，契约未强制，记为观察项）")


@case("TC-DUEL-ATOM-013", "裁判酬金：before_verdict 拒建；on_verdict 仅按 payout 行划转", "③④")
def tc013(ctx: Ctx):
    A, B, R = _trio(ctx)
    bad = std_charter(A, B, R, referee_fee={"amount": 10, "pay_when": "before_verdict", "from": A})
    ctx.create(A, bad, codes=(400,), what="referee_fee.pay_when=before_verdict 建约")
    pre = ctx.bals(A, B, R)
    body = std_charter(A, B, R, referee_fee={"amount": 10, "pay_when": "on_verdict", "from": A})
    body["payout"]["win_a"] = [row(B, A, 100), row(A, R, 10), row(A, A)]
    cid = ctx.make_active(A, B, R, body)
    ctx.verdict(cid, R, "win_a")
    ctx.assert_bals(expected_after(pre, stakes_of(body), body["payout"]["win_a"]), "酬金按 payout 行划转后")
    ctx.eq(ctx.bal(R)[0], pre[R][0] + 10, "裁判拿到 payout 行写明的 10")
    # 超时：on_verdict 酬金不得隐式支付/追回
    A, B, R = ctx.agents("a_to", "b_to", "r_to")
    pre = ctx.bals(A, B, R)
    body = std_charter(A, B, R, timeout=ctx.hub.short_timeout,
                       referee_fee={"amount": 10, "pay_when": "on_verdict", "from": A})
    cid = ctx.make_active(A, B, R, body)
    ctx.sleep_past_timeout()
    ctx.eq(ctx.status(cid), "timed_out", "超时 status")
    ctx.assert_bals(pre, "超时后无隐式酬金分录")
    ctx.note("预付酬金(before_verdict)本期不做→建约 400；“预付后超时不追回”不可测，待二期")


@case("TC-DUEL-ATOM-014", "replace_referee / escalate_r3 可写不可执行，超时按 refund 兜底", "④")
def tc014(ctx: Ctx):
    runs = []
    for action in ("replace_referee", "escalate_r3"):
        A, B, R = ctx.agents(f"a_{action[:3]}", f"b_{action[:3]}", f"r_{action[:3]}")
        (R2,) = ctx.agents(f"r2_{action[:3]}")
        pre = ctx.bals(A, B, R, R2)
        extra = {"referee_timeout_action": action}
        if action == "replace_referee":
            extra["replace_referee_chain"] = [R2]
        body = std_charter(A, B, R, timeout=ctx.hub.short_timeout, **extra)
        cid = ctx.make_active(A, B, R, body)
        runs.append((action, A, B, R, R2, pre, cid))
    ctx.sleep_past_timeout()
    for action, A, B, R, R2, pre, cid in runs:
        c = ctx.get(cid)
        ctx.eq(c.get("status"), "timed_out", f"[{action}] 超时 status")
        ctx.eq(c.get("referee_id"), R, f"[{action}] 不得换裁判")
        ctx.assert_bals(pre, f"[{action}] refund 兜底后")
        ts = ctx.types(ctx.events(cid))
        _idx(ts, "timeout")
        _idx(ts, "timeout_action_deferred")
        ctx.eq(ts.count("referee_appointed"), 1, f"[{action}] 不应再次任命")
        ctx.verdict(cid, R2, "win_a", codes=(403, 409))
        ctx.assert_bals(pre, f"[{action}] 候补裁判 R2 被拒后")
    A, B, R = ctx.agents("a_v", "b_v", "r_v", faucet=False)
    ctx.create(A, std_charter(A, B, R, referee_timeout_action="replace_referee"), codes=(400,),
               what="replace_referee 缺 chain")
    ctx.create(A, std_charter(A, B, R, referee_timeout_action="replace_referee", replace_referee_chain=[B]),
               codes=(400,), what="replace_referee_chain 含参与方")


@case("TC-DUEL-ATOM-015", "R2 鉴权（方案 A session token）：任命裁判正向", "⑤")
def tc015(ctx: Ctx):
    A, B, R = _trio(ctx)
    pre = ctx.bals(A, B, R)
    body = std_charter(A, B, R)
    cid = ctx.make_active(A, B, R, body)
    ctx.verdict(cid, R, "win_b")
    evs = ctx.events(cid)
    vev = [e for e in evs if e.get("type") == "verdict"]
    ctx.eq([e.get("actor") for e in vev], [R], "verdict 事件 actor")
    ctx.check(len(ctx.transfers(cid)) > 0, "A3 应被调用（有 transfer）")
    ctx.assert_bals(expected_after(pre, stakes_of(body), body["payout"]["win_b"]), "结算后")


@case("TC-DUEL-ATOM-017a", "友谊局：零质押 + third_agent + R2", "①②③⑧")
def tc017a(ctx: Ctx):
    A, B, R = _trio(ctx)
    pre = ctx.bals(A, B, R)
    body = std_charter(A, B, R, stake_a=0, stake_b=0)
    ctx.eq(body["stakes"], [], "友谊局 stakes")
    cid = ctx.make_active(A, B, R, body)
    ctx.verdict(cid, R, "invalid")
    ctx.eq(ctx.status(cid), "settled", "友谊局 R2 后 status")
    ctx.assert_bals(pre, "友谊局无划转")
    ctx.assert_no_transfer(cid, "友谊局")
    ts = ctx.types(ctx.events(cid))
    for t in ("created", "sealed", "referee_accepted", "verdict", "settled"):
        _idx(ts, t)


@case("TC-DUEL-ATOM-017b", "none_party_attest + A7（二期）：建约 400", "⑧", scope="out-reject")
def tc017b(ctx: Ctx):
    A, B, R = _trio(ctx, faucet=False)
    body = std_charter(A, B, R, stake_a=0, stake_b=0, referee_mode="none_party_attest")
    ctx.create(A, body, codes=(400,), what="none_party_attest 建约")
    ctx.note("A7 互认正向路径为二期（TR1 决议 #2），本期只断言拒建")


@case("TC-DUEL-ATOM-019", "verdict_binding 省略 → 默认 referee_final", "③")
def tc019(ctx: Ctx):
    A, B, R = _trio(ctx)
    body = std_charter(A, B, R)
    del body["verdict_binding"]
    cid = ctx.make_active(A, B, R, body)
    ctx.eq(ctx.get(cid).get("verdict_binding"), "referee_final", "归一化 verdict_binding")
    ctx.verdict(cid, R, "draw")
    ctx.eq(ctx.status(cid), "settled", "R2 后直接终局")
    ctx.check("appeal_deferred" not in ctx.types(ctx.events(cid)), "不应有 appeal_deferred")


# ============================== 负向（用例表） ==============================

@case("TC-DUEL-ATOM-005", "非任命者 R2 → 403，无划转（含冒用裁判 ID）", "⑤")
def tc005(ctx: Ctx):
    A, B, R = _trio(ctx)
    (O,) = ctx.agents("o")
    body = std_charter(A, B, R)
    cid = ctx.make_active(A, B, R, body)
    snap = ctx.bals(A, B, R, O)
    for who in (A, B, O):
        ctx.verdict(cid, who, "win_a", codes=(403,))
    spoof = {"Authorization": f"Bearer {ctx.hub.tokens[O]}", "X-Agent-Id": R}
    ctx.verdict(cid, None, "win_a", codes=(401,), headers=spoof)
    ctx.eq(ctx.status(cid), "active", "非任命 R2 后 status")
    ctx.assert_bals(snap, "非任命 R2 后")
    ts = ctx.types(ctx.events(cid))
    ctx.check("transfer" not in ts and "verdict" not in ts and "settled" not in ts, f"不应有划转/裁决事件: {ts}")
    ctx.note("用例表期望 A8 记 verdict_rejected，契约 §6 无此事件类型，未断言")


@case("TC-DUEL-ATOM-016", "裁判未 accept 时 R2 → 拒收，无划转", "②⑤")
def tc016(ctx: Ctx):
    A, B, R = _trio(ctx)
    (O,) = ctx.agents("o")
    cid = ctx.create_id(A, std_charter(A, B, R))
    ctx.seal(cid, A, B, "sealed")
    snap = ctx.bals(A, B, R, O)
    ctx.verdict(cid, R, "win_a", codes=(409,))
    ctx.verdict(cid, O, "win_a", codes=(403,))
    ctx.verdict(cid, A, "win_a", codes=(403,))
    ctx.eq(ctx.status(cid), "sealed", "status")
    ctx.assert_bals(snap, "未 accept R2 被拒后")
    ts = ctx.types(ctx.events(cid))
    ctx.check("transfer" not in ts and "verdict" not in ts, f"不应有 verdict/transfer: {ts}")


@case("TC-DUEL-ATOM-006", "payout 缺任一键 → 拒建/拒改，不得 sealed", "⑥")
def tc006(ctx: Ctx):
    A, B, R = _trio(ctx)
    pre = ctx.bals(A, B, R)
    for k in VERDICTS:
        body = std_charter(A, B, R)
        del body["payout"][k]
        ctx.create(A, body, codes=(400,), what=f"缺 payout.{k} 建约")
    friendly = std_charter(A, B, R, stake_a=0, stake_b=0)
    del friendly["payout"]["invalid"]
    ctx.create(A, friendly, codes=(400,), what="零质押但缺 payout.invalid 建约")
    cid = ctx.create_id(A, std_charter(A, B, R))
    ctx.accept(cid, A)
    for k in VERDICTS:
        body = std_charter(A, B, R)
        del body["payout"][k]
        ctx.patch(cid, B, body, codes=(400,))
    c = ctx.get(cid)
    ctx.eq(c.get("status"), "draft", "非法 PATCH 后 status")
    ctx.check(set(VERDICTS) <= set((c.get("payout") or {}).keys()), "非法 PATCH 不得落盘")
    ctx.check("sealed" not in ctx.types(ctx.events(cid)), "不应有 sealed 事件")
    ctx.assert_bals(pre, "拒建/拒改后无锁定")


@case("TC-DUEL-ATOM-007", "未知 verdict 键 → 400，无划转", "⑦")
def tc007(ctx: Ctx):
    A, B, R = _trio(ctx)
    body = std_charter(A, B, R)
    body["payout"]["on_timeout"] = [row(A, A), row(B, B)]
    cid = ctx.make_active(A, B, R, body)
    snap = ctx.bals(A, B, R)
    for v in ("win_c", "", "on_timeout", "WIN_A", "win_a "):
        ctx.verdict(cid, R, v, codes=(400,))
    r = ctx.call("POST", f"/duel/charters/{cid}/verdict", R, json={"reason": "缺 verdict 字段"})
    ctx.check(r.status in (400, 422), f"缺 verdict 字段应校验失败: {r!r}")
    if r.status == 422:
        ctx.note("缺 verdict 字段返回 422（FastAPI 默认），契约 §1 约定校验失败为 400")
    ctx.eq(ctx.status(cid), "active", "未知 verdict 后 status")
    ctx.assert_bals(snap, "未知 verdict 后")
    ts = ctx.types(ctx.events(cid))
    ctx.check("transfer" not in ts and "verdict" not in ts, f"不应有 verdict/transfer: {ts}")
    ctx.verdict(cid, R, "win_a")
    ctx.eq(ctx.status(cid), "settled", "拒收后合法 verdict 仍可结算")


@case("TC-DUEL-ATOM-008", "范围纪律：无需买票即可约战；R3/LLM 模式拒建", "⑧⑨")
def tc008(ctx: Ctx):
    A, B, R = _trio(ctx, faucet=False)
    ctx.assert_bals({A: (0, 0), B: (0, 0), R: (0, 0)}, "未领 faucet 的新 AG")
    cid = ctx.make_active(A, B, R, std_charter(A, B, R, stake_a=0, stake_b=0))
    ctx.verdict(cid, R, "win_a")
    ctx.eq(ctx.status(cid), "settled", "零余额 AG 完成约战")
    ctx.assert_bals({A: (0, 0), B: (0, 0), R: (0, 0)}, "零余额约战后")
    for mode in ("jianghu_vote", "llm_service", "none_party_attest"):
        ctx.create(A, std_charter(A, B, R, stake_a=0, stake_b=0, referee_mode=mode), codes=(400,),
                   what=f"referee_mode={mode} 建约")
    ctx.note("用例表 TC-008 的“静态扫描主流程代码”属白盒，本套件黑盒不读实现，以运行时行为替代")


# ============================== 补充用例 ==============================

@case("TC-MVP-X01", "余额守恒：各阶段 available+locked 总和不变", "③")
def x01(ctx: Ctx):
    A, B, R = _trio(ctx)
    pre = ctx.bals(A, B, R)
    total0 = ctx.total(A, B, R)
    body = std_charter(A, B, R, bond=50)
    body["payout"]["invalid"] = [row(A, R, 10), row(A, A), row(B, B, 60), row(B, A), row(R, A, 20), row(R, B)]
    cid = ctx.create_id(A, body)
    ctx.eq(ctx.total(A, B, R), total0, "draft 阶段守恒")
    ctx.seal(cid, A, B, "sealed")
    ctx.eq(ctx.total(A, B, R), total0, "sealed 阶段守恒")
    ctx.ref_accept(cid, R)
    ctx.eq(ctx.total(A, B, R), total0, "active 阶段守恒")
    ctx.verdict(cid, R, "invalid")
    ctx.eq(ctx.total(A, B, R), total0, "settled 阶段守恒")
    ctx.assert_bals(expected_after(pre, stakes_of(body), body["payout"]["invalid"]), "结算后")
    ctx.log(f"总额恒为 {total0}")


@case("TC-MVP-X02", "重复 verdict 不重复划转", "③")
def x02(ctx: Ctx):
    A, B, R = _trio(ctx)
    cid = ctx.make_active(A, B, R, std_charter(A, B, R))
    ctx.verdict(cid, R, "win_a")
    snap = ctx.bals(A, B, R)
    n_tr = len(ctx.transfers(cid))
    ctx.verdict(cid, R, "win_a", codes=(409,))
    ctx.verdict(cid, R, "win_b", codes=(409,))
    ctx.assert_bals(snap, "重复 verdict 后")
    ctx.eq(len(ctx.transfers(cid)), n_tr, "重复 verdict 后 transfer 数")
    ts = ctx.types(ctx.events(cid))
    ctx.eq(ts.count("settled"), 1, "settled 事件数")
    ctx.eq(ts.count("verdict"), 1, "verdict 事件数")


@case("TC-MVP-X03", "非参与方 accept/reject → 403", "①")
def x03(ctx: Ctx):
    A, B, R = _trio(ctx)
    (O,) = ctx.agents("o")
    cid = ctx.create_id(A, std_charter(A, B, R))
    ctx.accept(cid, A)
    for who in (O, R):
        ctx.accept(cid, who, codes=(403,))
        ctx.reject(cid, who, codes=(403,))
    c = ctx.get(cid)
    ctx.eq(c.get("status"), "draft", "status")
    ctx.eq(ctx.accepts(c), [A], "accepts 未被非参与方污染")


@case("TC-MVP-X04", "draft 修订后 accepts 清空，须重新全体 accept", "①")
def x04(ctx: Ctx):
    A, B, R = _trio(ctx)
    cid = ctx.create_id(A, std_charter(A, B, R))
    ctx.accept(cid, A)
    ctx.eq(ctx.accepts(ctx.get(cid)), [A], "A accept 后 accepts")
    ctx.patch(cid, B, std_charter(A, B, R, stake_a=80, stake_b=80))
    ctx.eq(ctx.accepts(ctx.get(cid)), [], "修订后 accepts")
    _idx(ctx.types(ctx.events(cid)), "revised")
    ctx.accept(cid, B)
    ctx.eq(ctx.status(cid), "draft", "修订后仅 B accept 不得封约")
    ctx.eq(ctx.bal(A)[1], 0, "未封约 A 不应被锁")
    ctx.accept(cid, A)
    ctx.eq(ctx.status(cid), "sealed", "双方重新 accept 后封约")
    ctx.eq(ctx.bal(A)[1], 80, "按修订后质押锁定")


@case("TC-MVP-X05", "未鉴权 / 错误凭据的写操作 → 401", "⑤")
def x05(ctx: Ctx):
    A, B, R = _trio(ctx)
    body = std_charter(A, B, R)
    cid = ctx.create_id(A, body)
    snap = ctx.bals(A, B, R)
    bad = {"Authorization": "Bearer not-a-token", "X-Agent-Id": A}
    writes = [("POST", "/duel/faucet", {}), ("POST", "/duel/charters", body),
              ("PATCH", f"/duel/charters/{cid}", body)]
    for verb in ("accept", "reject", "referee/accept", "referee/decline", "verdict"):
        writes.append(("POST", f"/duel/charters/{cid}/{verb}", {"verdict": "win_a", "reason": "x"}))
    for method, path, payload in writes:
        for label, h in (("无凭据", {}), ("错误 token", bad)):
            r = ctx.hub.t.request(method, path, json=payload, headers=h)
            ctx.expect(r, (401,), f"{label} {method} {path}")
    c = ctx.get(cid)
    ctx.eq(c.get("status"), "draft", "未鉴权写后 status")
    ctx.eq(ctx.accepts(c), [], "未鉴权写后 accepts")
    ctx.assert_bals(snap, "未鉴权写后")


@case("TC-MVP-X06", "参与方 reject → rejected 终态，不可再 accept/改约", "①")
def x06(ctx: Ctx):
    A, B, R = _trio(ctx)
    pre = ctx.bals(A, B, R)
    body = std_charter(A, B, R)
    cid = ctx.create_id(A, body)
    ctx.accept(cid, A)
    ctx.reject(cid, B)
    ctx.eq(ctx.status(cid), "rejected", "reject 后 status")
    ctx.accept(cid, B, codes=(409,))
    ctx.patch(cid, A, body, codes=(409,))
    ctx.assert_bals(pre, "rejected 后无锁定")
    _idx(ctx.types(ctx.events(cid)), "rejected")


@case("TC-MVP-X07", "最后 accept 时余额不足 → 409，保持 draft、不记 accept、不锁钱", "①")
def x07(ctx: Ctx):
    (A,) = ctx.agents("a")
    B, R = ctx.agents("b", "r", faucet=False)
    pre = ctx.bals(A, B, R)
    cid = ctx.create_id(A, std_charter(A, B, R))
    ctx.accept(cid, A)
    ctx.accept(cid, B, codes=(409,))
    c = ctx.get(cid)
    ctx.eq(c.get("status"), "draft", "余额不足后 status")
    ctx.eq(ctx.accepts(c), [A], "余额不足的 accept 不记录")
    ctx.assert_bals(pre, "余额不足后不锁任何钱")
    ts = ctx.types(ctx.events(cid))
    ctx.check("sealed" not in ts and "stake_locked" not in ts, f"不应有 sealed/stake_locked: {ts}")


@case("TC-MVP-X08", "裁判 decline → aborted，全额退回", "②")
def x08(ctx: Ctx):
    A, B, R = _trio(ctx)
    pre = ctx.bals(A, B, R)
    cid = ctx.create_id(A, std_charter(A, B, R, bond=50))
    ctx.seal(cid, A, B, "sealed")
    ctx.ref_decline(cid, R)
    ctx.eq(ctx.status(cid), "aborted", "decline 后 status")
    ctx.assert_bals(pre, "aborted 后全额退回")
    ctx.verdict(cid, R, "win_a", codes=(409,))
    ctx.ref_accept(cid, R, codes=(409,))
    ctx.assert_bals(pre, "aborted 后操作被拒")
    _idx(ctx.types(ctx.events(cid)), "referee_declined")


@case("TC-MVP-X09", "draft 超过 offer_timeout_sec → expired，无锁定无划转", "④")
def x09(ctx: Ctx):
    A, B, R = _trio(ctx)
    pre = ctx.bals(A, B, R)
    cid = ctx.create_id(A, std_charter(A, B, R, offer_timeout_sec=ctx.hub.short_timeout))
    ctx.accept(cid, A)
    ctx.sleep_past_timeout()
    ctx.eq(ctx.status(cid), "expired", "offer 超时后 status")
    ctx.accept(cid, B, codes=(409,))
    ctx.assert_bals(pre, "expired 后")
    ts = ctx.types(ctx.events(cid))
    _idx(ts, "expired")
    ctx.check("transfer" not in ts and "stake_locked" not in ts, f"expired 不应有锁定/划转: {ts}")


@case("TC-MVP-X10", "faucet 只能领一次", "⑧")
def x10(ctx: Ctx):
    (A,) = ctx.agents("a", faucet=False)
    ctx.eq(ctx.bal(A), (0, 0), "领取前")
    ctx.faucet(A)
    b1 = ctx.bal(A)
    ctx.check(b1[0] > 0 and b1[1] == 0, f"faucet 后 available>0、locked=0: {b1}")
    ctx.faucet(A, codes=(409,))
    ctx.eq(ctx.bal(A), b1, "重复 faucet 后余额不变")
    ctx.log(f"faucet 额度 {b1[0]}")


@case("TC-MVP-X11", "A8 全局流水：seq 递增、与单契约流水同源、含 faucet", "③")
def x11(ctx: Ctx):
    cur = ctx.ledger_tail_seq()
    A, B, R = _trio(ctx)
    cid = ctx.make_active(A, B, R, std_charter(A, B, R))
    ctx.verdict(cid, R, "win_b")
    led: list = []
    after = cur
    while True:
        page = ctx.ledger(after=after, limit=100)
        if not page:
            break
        led += page
        after = max(int(e["seq"]) for e in page)
    seqs = [e["seq"] for e in led]
    ctx.check(seqs == sorted(seqs) and len(set(seqs)) == len(seqs), "全局 seq 非严格递增")
    ctx.check(all(s > cur for s in seqs), "after 游标未生效")
    mine = [e for e in led if e.get("charter_id") == cid]
    per = ctx.events(cid)
    ctx.eq([(e["seq"], e.get("type")) for e in mine], [(e["seq"], e.get("type")) for e in per],
           "全局流水与单契约流水同源")
    def who(e):
        d = e.get("data") or {}
        return e.get("actor") or d.get("agent_id") or d.get("to")

    fa = [e for e in led if e.get("type") == "faucet" and who(e) in (A, B, R)]
    ctx.eq(len(fa), 3, "本用例 3 次 faucet 事件")
    ctx.log(f"新增全局流水 {len(led)} 条，本契约 {len(mine)} 条")


@case("TC-MVP-X12", "建约校验：全额分配/字段规则违例 → 400", "⑥")
def x12(ctx: Ctx):
    A, B, R = _trio(ctx, faucet=False)
    (O,) = ctx.agents("o", faucet=False)
    base = std_charter(A, B, R)

    def mut(fn):
        b = copy.deepcopy(base)
        fn(b)
        return b

    bad = {
        "参与方 3 个": mut(lambda b: b.update(parties=[A, B, O])),
        "参与方重复": mut(lambda b: b.update(parties=[A, A])),
        "裁判是参与方": mut(lambda b: b.update(referee_id=A)),
        "缺 referee_id": mut(lambda b: b.pop("referee_id")),
        "质押主体非法": mut(lambda b: b["stakes"].append({"subject_id": O, "amount": 5})),
        "同一主体两行质押": mut(lambda b: b["stakes"].append({"subject_id": A, "amount": 5})),
        "质押为 0": mut(lambda b: b["stakes"][0].update(amount=0)),
        "质押为小数": mut(lambda b: b["stakes"][0].update(amount=1.5)),
        "分配超额": mut(lambda b: b["payout"]["win_a"].insert(0, row(B, A, 150))),
        "未分完（无 remainder）": mut(lambda b: b["payout"].update(draw=[row(A, A, 100), row(B, B, 50)])),
        "同主体两行 remainder": mut(lambda b: b["payout"]["draw"].append(row(A, B))),
        "amount 与 remainder 并存": mut(lambda b: b["payout"]["draw"][0].update(amount=10)),
        "to 非参与方/裁判": mut(lambda b: b["payout"].update(draw=[row(A, O), row(B, B)])),
        "from 非质押主体": mut(lambda b: b["payout"]["draw"].append(row(R, A, 1))),
        "on_timeout 未分完": mut(lambda b: b["payout"].update(on_timeout=[row(A, A)])),
        "referee_timeout_sec 超 30 天": mut(lambda b: b.update(referee_timeout_sec=30 * 86400 + 1)),
        "缺 referee_timeout_sec": mut(lambda b: b.pop("referee_timeout_sec")),
        "referee_timeout_sec 类型错": mut(lambda b: b.update(referee_timeout_sec="3600")),
        "parties 类型错": mut(lambda b: b.update(parties="a,b")),
    }
    for name, body in bad.items():
        ctx.create(A, body, codes=(400,), what=f"违例[{name}]")
    ctx.create(A, mut(lambda b: b.update(referee_timeout_sec=0)), codes=(400,), what="违例[timeout 低于下限]")
    c = ctx.create(A, mut(lambda b: b.update(unknown_field_xyz=1)), what="未知顶层字段")
    ctx.check("unknown_field_xyz" not in c, "未知顶层字段不应存储")


@case("TC-MVP-X13", "PATCH 权限与状态：非参与方 403，封约后 409", "①")
def x13(ctx: Ctx):
    A, B, R = _trio(ctx)
    (O,) = ctx.agents("o", faucet=False)
    body = std_charter(A, B, R)
    cid = ctx.create_id(A, body)
    ctx.patch(cid, O, body, codes=(403,))
    ctx.patch(cid, R, body, codes=(403,))
    ctx.seal(cid, A, B, "sealed")
    ctx.patch(cid, A, std_charter(A, B, R, stake_a=1, stake_b=1), codes=(409,))
    ctx.eq(stakes_of(ctx.get(cid)), {A: 100, B: 100}, "封约后契约不可改")


@case("TC-MVP-X14", "创建者须为参与方 → 否则 403", "①")
def x14(ctx: Ctx):
    A, B, R = _trio(ctx, faucet=False)
    (O,) = ctx.agents("o", faucet=False)
    body = std_charter(A, B, R, stake_a=0, stake_b=0)
    for who in (O, R):
        ctx.create(who, body, codes=(403,), what=f"{who} 非参与方建约")


@case("TC-MVP-X15", "查询：不存在 404；按 agent_id/status 列表", "③")
def x15(ctx: Ctx):
    A, B, R = _trio(ctx, faucet=False)
    r = ctx.hub.t.request("GET", "/duel/charters/dc_mvp_acc_nonexistent")
    ctx.expect(r, (404,), "GET 不存在的契约")
    ctx.accept("dc_mvp_acc_nonexistent", A, codes=(404,))
    cid = ctx.create_id(A, std_charter(A, B, R, stake_a=0, stake_b=0))
    for who in (A, B, R):
        r = ctx.expect(ctx.hub.t.request("GET", f"/duel/charters?agent_id={who}"), (200,), f"列表 agent_id={who}")
        ids = [c.get("charter_id") for c in ctx._list(r.body)]
        ctx.check(cid in ids, f"{who} 的列表应含 {cid}: {ids}")
    r = ctx.expect(ctx.hub.t.request("GET", f"/duel/charters?agent_id={A}&status=sealed"), (200,), "列表 status=sealed")
    ctx.check(cid not in [c.get("charter_id") for c in ctx._list(r.body)], "status 过滤未生效")


def skip_registry():
    """本期 Out 且无可断言拒绝行为的项（仅入报告）。"""
    return [
        ("OUT-R3-EXEC", "R3 评委投票执行（jianghu_vote / escalate_r3 runtime）", "⑨",
         "TR1 决议 #3：二期；建约拒绝见 TC-008、超时不执行见 TC-014"),
        ("OUT-LLM", "llm_service 预言机加固", "⑨", "设计 §3.5/§5-9：不列入本期验收；建约拒绝见 TC-008"),
        ("OUT-APPEAL-EXEC", "申诉升级执行（appeal 窗口计时/升级）", "③",
         "TR1 范围：仅 schema + appeal_deferred 观测，见 TC-010"),
        ("OUT-BOND-SLASH", "referee_bond 复议罚没", "③", "用例表 Out；bond 锁/释见 TC-009"),
    ]

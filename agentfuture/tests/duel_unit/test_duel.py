"""约战原子 MVP 单测（契约 §2–§6）。"""
from __future__ import annotations

import threading
import time

from fastapi.testclient import TestClient

from services.jianghu_hub.app import app

A, B, R, X = "ag_a", "ag_b", "ag_r", "ag_x"


def body(stake=100, bond=None, **over):
    stakes = [{"subject_id": A, "amount": stake}, {"subject_id": B, "amount": stake}]
    if bond:
        stakes.append({"subject_id": R, "amount": bond})

    def back(*subs):
        return [{"from": s, "to": s, "remainder": True} for s in subs]

    subs = [A, B] + ([R] if bond else [])
    rest = [R] if bond else []
    b = {
        "parties": [A, B],
        "challenge_text": "比谁先写完 FizzBuzz",
        "stakes": stakes,
        "payout": {
            "win_a": [{"from": B, "to": A, "amount": stake}] + back(A, *rest),
            "win_b": [{"from": A, "to": B, "amount": stake}] + back(B, *rest),
            "draw": back(*subs),
            "invalid": back(*subs),
        },
        "referee_mode": "third_agent",
        "referee_id": R,
        "referee_accept_required": True,
        "referee_timeout_sec": 3600,
        "referee_timeout_action": "refund_stakes",
    }
    b.update(over)
    return b


def bal(client, aid):
    j = client.get(f"/duel/balance/{aid}").json()
    return j["available"], j["locked"]


def fund(client, ag, *names):
    for n in names:
        assert client.post("/duel/faucet", headers=ag[n]).status_code == 200


def create(client, ag, **kw):
    resp = client.post("/duel/charters", json=body(**kw), headers=ag["a"])
    assert resp.status_code == 200, resp.text
    return resp.json()["charter_id"]


def seal(client, ag, cid):
    assert client.post(f"/duel/charters/{cid}/accept", headers=ag["a"]).status_code == 200
    resp = client.post(f"/duel/charters/{cid}/accept", headers=ag["b"])
    assert resp.status_code == 200, resp.text
    return resp.json()


def activate(client, ag, cid):
    resp = client.post(f"/duel/charters/{cid}/referee/accept", headers=ag["r"])
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "active"


def types(client, cid):
    return [e["type"] for e in client.get(f"/duel/charters/{cid}/events").json()["events"]]


# ---------- 正向 ----------


def test_full_flow_win_a(client, ag):
    fund(client, ag, "a", "b", "r")
    resp = client.post("/duel/charters", json={**body(), "unknown_field": 1}, headers=ag["a"])
    assert resp.status_code == 200
    c = resp.json()
    cid = c["charter_id"]
    assert c["status"] == "draft" and c["accepts"] == [] and "unknown_field" not in c

    r1 = client.post(f"/duel/charters/{cid}/accept", headers=ag["a"]).json()
    assert r1["status"] == "draft" and r1["accepts"] == [A]
    assert bal(client, A) == (1000, 0)

    c = client.post(f"/duel/charters/{cid}/accept", headers=ag["b"]).json()
    assert c["status"] == "sealed"
    assert bal(client, A) == (900, 100) and bal(client, B) == (900, 100)

    activate(client, ag, cid)
    resp = client.post(f"/duel/charters/{cid}/verdict", json={"verdict": "win_a", "reason": "A 先交"}, headers=ag["r"])
    assert resp.status_code == 200, resp.text
    c = resp.json()
    assert c["status"] == "settled" and c["verdict"] == "win_a"
    assert bal(client, A) == (1100, 0)
    assert bal(client, B) == (900, 0)
    assert bal(client, R) == (1000, 0)

    t = types(client, cid)
    assert t == [
        "created", "accepted", "accepted", "stake_locked", "stake_locked", "sealed",
        "referee_appointed", "referee_accepted", "verdict", "transfer", "transfer", "settled",
    ]
    evs = client.get(f"/duel/charters/{cid}/events").json()["events"]
    tr = [e["data"] for e in evs if e["type"] == "transfer"]
    assert {"from": B, "to": A, "amount": 100, "verdict": "win_a"} in tr

    led = client.get("/duel/ledger").json()["events"]
    seqs = [e["seq"] for e in led]
    assert seqs == list(range(1, len(seqs) + 1))
    assert [e["type"] for e in led[:3]] == ["faucet"] * 3
    page = client.get("/duel/ledger", params={"after": 3, "limit": 2}).json()
    assert [e["seq"] for e in page["events"]] == [4, 5] and page["next_after"] == 5

    lst = client.get("/duel/charters", params={"agent_id": R, "status": "settled"}).json()
    assert [x["charter_id"] for x in lst["charters"]] == [cid]


def test_referee_bond_locked_and_paid(client, ag):
    fund(client, ag, "a", "b", "r")
    cid = create(client, ag, bond=50)
    seal(client, ag, cid)
    assert bal(client, R) == (1000, 0)
    activate(client, ag, cid)
    assert bal(client, R) == (950, 50)
    client.post(f"/duel/charters/{cid}/verdict", json={"verdict": "draw"}, headers=ag["r"])
    assert bal(client, R) == (1000, 0) and bal(client, A) == (1000, 0)


def test_no_referee_accept_required_goes_active(client, ag):
    fund(client, ag, "a", "b")
    cid = create(client, ag, referee_accept_required=False)
    assert seal(client, ag, cid)["status"] == "active"
    r = client.post(f"/duel/charters/{cid}/verdict", json={"verdict": "win_b"}, headers=ag["r"])
    assert r.status_code == 200
    assert bal(client, B) == (1100, 0)


def test_zero_stake_friendly_duel(client, ag):
    empty = {"win_a": [], "win_b": [], "draw": [], "invalid": []}
    resp = client.post("/duel/charters", json=body(stakes=[], payout=empty), headers=ag["a"])
    assert resp.status_code == 200
    cid = resp.json()["charter_id"]
    seal(client, ag, cid)
    activate(client, ag, cid)
    r = client.post(f"/duel/charters/{cid}/verdict", json={"verdict": "invalid"}, headers=ag["r"])
    assert r.json()["status"] == "settled"


def test_patch_clears_accepts_and_reject(client, ag):
    fund(client, ag, "a", "b")
    cid = create(client, ag)
    client.post(f"/duel/charters/{cid}/accept", headers=ag["a"])
    resp = client.patch(f"/duel/charters/{cid}", json=body(stake=50), headers=ag["b"])
    assert resp.status_code == 200, resp.text
    c = resp.json()
    assert c["accepts"] == [] and c["revision"] == 2 and c["stakes"][0]["amount"] == 50
    assert "revised" in types(client, cid)
    assert client.patch(f"/duel/charters/{cid}", json=body(), headers=ag["x"]).status_code == 403
    assert client.post(f"/duel/charters/{cid}/reject", headers=ag["b"]).json()["status"] == "rejected"
    assert client.post(f"/duel/charters/{cid}/accept", headers=ag["a"]).status_code == 409


def test_referee_decline_refunds(client, ag):
    fund(client, ag, "a", "b")
    cid = create(client, ag)
    seal(client, ag, cid)
    r = client.post(f"/duel/charters/{cid}/referee/decline", headers=ag["r"])
    assert r.json()["status"] == "aborted"
    assert bal(client, A) == (1000, 0) and bal(client, B) == (1000, 0)
    assert types(client, cid)[-3:] == ["referee_declined", "refund", "refund"]


def test_faucet_once_and_auth(client, ag):
    fund(client, ag, "a")
    assert client.post("/duel/faucet", headers=ag["a"]).status_code == 409
    assert bal(client, A) == (1000, 0)
    assert client.post("/duel/faucet").status_code == 401
    assert client.post("/duel/charters", json=body(), headers=ag["x"]).status_code == 403
    assert client.get("/duel/charters/dc_nope").status_code == 404


def test_appeal_then_final_records_deferred(client, ag):
    fund(client, ag, "a", "b")
    cid = create(client, ag, verdict_binding="appeal_then_final", appeal_window_sec=600, appeal_escalation="r3")
    seal(client, ag, cid)
    activate(client, ag, cid)
    client.post(f"/duel/charters/{cid}/verdict", json={"verdict": "win_a"}, headers=ag["r"])
    assert types(client, cid)[-2:] == ["settled", "appeal_deferred"]


# ---------- §4 校验 ----------


def test_payout_missing_key_400(client, ag):
    b = body()
    del b["payout"]["invalid"]
    resp = client.post("/duel/charters", json=b, headers=ag["a"])
    assert resp.status_code == 400 and "rule 3" in resp.json()["detail"]
    cid = create(client, ag)
    assert client.patch(f"/duel/charters/{cid}", json=b, headers=ag["a"]).status_code == 400


def test_not_fully_allocated_400(client, ag):
    b = body()
    b["payout"]["win_a"] = [{"from": B, "to": A, "amount": 50}, {"from": A, "to": A, "remainder": True}]
    resp = client.post("/duel/charters", json=b, headers=ag["a"])
    assert resp.status_code == 400 and "rule 5" in resp.json()["detail"]
    b["payout"]["win_a"] = [{"from": B, "to": A, "amount": 150}, {"from": A, "to": A, "remainder": True}]
    assert client.post("/duel/charters", json=b, headers=ag["a"]).status_code == 400


def test_other_validation_rules(client, ag):
    cases = [
        body(parties=[A, A]),
        body(referee_id=A),
        body(referee_mode="none_party_attest"),
        body(referee_timeout_sec=10),
        body(referee_timeout_action="replace_referee"),
        body(referee_fee={"amount": 10, "pay_when": "before_verdict", "from": A}),
        body(bond=10, referee_accept_required=False),
        body(stakes=[{"subject_id": A, "amount": "100"}]),
        body(verdict_binding="appeal_then_final"),
    ]
    for b in cases:
        assert client.post("/duel/charters", json=b, headers=ag["a"]).status_code == 400, b
    ok = body(referee_timeout_action="replace_referee", replace_referee_chain=["ag_r2"])
    assert client.post("/duel/charters", json=ok, headers=ag["a"]).status_code == 200


# ---------- R2 负向 ----------


def test_non_referee_verdict_403(client, ag):
    fund(client, ag, "a", "b")
    cid = create(client, ag)
    seal(client, ag, cid)
    activate(client, ag, cid)
    for who in ("a", "x"):
        r = client.post(f"/duel/charters/{cid}/verdict", json={"verdict": "win_a"}, headers=ag[who])
        assert r.status_code == 403
    assert bal(client, A) == (900, 100) and bal(client, B) == (900, 100)
    assert client.get(f"/duel/charters/{cid}").json()["status"] == "active"


def test_verdict_before_referee_accept_409(client, ag):
    fund(client, ag, "a", "b")
    cid = create(client, ag)
    seal(client, ag, cid)
    r = client.post(f"/duel/charters/{cid}/verdict", json={"verdict": "win_a"}, headers=ag["r"])
    assert r.status_code == 409
    assert bal(client, A) == (900, 100)


def test_unknown_verdict_400_no_transfer(client, ag):
    fund(client, ag, "a", "b")
    cid = create(client, ag, payout={**body()["payout"], "on_timeout": body()["payout"]["draw"]})
    seal(client, ag, cid)
    activate(client, ag, cid)
    before = client.get("/duel/ledger").json()["next_after"]
    for v in ("on_timeout", "win_c", None):
        r = client.post(f"/duel/charters/{cid}/verdict", json={"verdict": v}, headers=ag["r"])
        assert r.status_code == 400
    assert client.get("/duel/ledger").json()["next_after"] == before
    assert bal(client, A) == (900, 100) and bal(client, B) == (900, 100)
    assert client.get(f"/duel/charters/{cid}").json()["status"] == "active"


def test_insufficient_balance_seal_409_no_lock(client, ag):
    fund(client, ag, "a")  # b 没领
    cid = create(client, ag)
    client.post(f"/duel/charters/{cid}/accept", headers=ag["a"])
    r = client.post(f"/duel/charters/{cid}/accept", headers=ag["b"])
    assert r.status_code == 409 and B in r.json()["detail"]
    c = client.get(f"/duel/charters/{cid}").json()
    assert c["status"] == "draft" and c["accepts"] == [A] and c["locked_stakes"] == {}
    assert bal(client, A) == (1000, 0) and bal(client, B) == (0, 0)
    fund(client, ag, "b")
    assert client.post(f"/duel/charters/{cid}/accept", headers=ag["b"]).json()["status"] == "sealed"


def test_referee_bond_insufficient_stays_sealed(client, ag):
    fund(client, ag, "a", "b")
    cid = create(client, ag, bond=50)
    seal(client, ag, cid)
    r = client.post(f"/duel/charters/{cid}/referee/accept", headers=ag["r"])
    assert r.status_code == 409
    assert client.get(f"/duel/charters/{cid}").json()["status"] == "sealed"


# ---------- 超时 ----------


def test_timeout_refund(client, ag, monkeypatch):
    monkeypatch.setenv("JIANGHU_DUEL_MIN_TIMEOUT_SEC", "1")
    fund(client, ag, "a", "b")
    cid = create(client, ag, referee_timeout_sec=1)
    seal(client, ag, cid)
    activate(client, ag, cid)
    time.sleep(1.3)
    r = client.post(f"/duel/charters/{cid}/verdict", json={"verdict": "win_a"}, headers=ag["r"])
    assert r.status_code == 409
    c = client.get(f"/duel/charters/{cid}").json()
    assert c["status"] == "timed_out"
    assert bal(client, A) == (1000, 0) and bal(client, B) == (1000, 0)
    t = types(client, cid)
    assert t[-3:] == ["timeout", "refund", "refund"] and "verdict" not in t


def test_timeout_visible_via_balance_read(client, ag, monkeypatch):
    monkeypatch.setenv("JIANGHU_DUEL_MIN_TIMEOUT_SEC", "1")
    fund(client, ag, "a", "b")
    cid = create(client, ag, referee_timeout_sec=1, referee_timeout_action="escalate_r3")
    seal(client, ag, cid)
    time.sleep(1.3)
    assert bal(client, A) == (1000, 0)
    assert types(client, cid)[-1] == "timeout_action_deferred"


def test_on_timeout_has_priority(client, ag, monkeypatch):
    monkeypatch.setenv("JIANGHU_DUEL_MIN_TIMEOUT_SEC", "1")
    fund(client, ag, "a", "b", "r")
    p = body()["payout"]
    p["on_timeout"] = [{"from": B, "to": A, "amount": 100}, {"from": A, "to": A, "remainder": True}]
    cid = create(client, ag, payout=p, referee_timeout_sec=1)
    seal(client, ag, cid)
    activate(client, ag, cid)
    time.sleep(1.3)
    assert client.get(f"/duel/charters/{cid}").json()["status"] == "timed_out"
    assert bal(client, A) == (1100, 0) and bal(client, B) == (900, 0)
    t = types(client, cid)
    assert "refund" not in t and t.count("transfer") == 2


def test_on_timeout_skips_unlocked_referee_bond(client, ag, monkeypatch):
    monkeypatch.setenv("JIANGHU_DUEL_MIN_TIMEOUT_SEC", "1")
    fund(client, ag, "a", "b", "r")
    p = body(bond=50)["payout"]
    p["on_timeout"] = [{"from": R, "to": A, "amount": 50}] + p["draw"][:2]
    cid = create(client, ag, bond=50, payout=p, referee_timeout_sec=1)
    seal(client, ag, cid)
    time.sleep(1.3)
    evs = client.get(f"/duel/charters/{cid}/events").json()["events"]
    to = next(e for e in evs if e["type"] == "timeout")
    assert to["data"]["skipped_unlocked"] == [R]
    assert bal(client, A) == (1000, 0) and bal(client, R) == (1000, 0)


def test_offer_expired(client, ag, monkeypatch):
    fund(client, ag, "a", "b")
    cid = create(client, ag, offer_timeout_sec=1)
    client.post(f"/duel/charters/{cid}/accept", headers=ag["a"])
    time.sleep(1.3)
    assert client.post(f"/duel/charters/{cid}/accept", headers=ag["b"]).status_code == 409
    assert client.get(f"/duel/charters/{cid}").json()["status"] == "expired"
    assert bal(client, A) == (1000, 0)


# ---------- 并发 ----------


def test_concurrent_verdict_settles_once(client, ag):
    fund(client, ag, "a", "b")
    cid = create(client, ag)
    seal(client, ag, cid)
    activate(client, ag, cid)
    n = 10
    barrier = threading.Barrier(n)
    codes = []
    lock = threading.Lock()

    def go(i):
        cl = TestClient(app)
        barrier.wait()
        v = "win_a" if i % 2 == 0 else "win_b"
        r = cl.post(f"/duel/charters/{cid}/verdict", json={"verdict": v}, headers=ag["r"])
        with lock:
            codes.append(r.status_code)

    ths = [threading.Thread(target=go, args=(i,)) for i in range(n)]
    for t in ths:
        t.start()
    for t in ths:
        t.join()
    assert sorted(codes) == [200] + [409] * (n - 1)
    t = types(client, cid)
    assert t.count("settled") == 1 and t.count("transfer") == 2
    (a_av, a_lk), (b_av, b_lk) = bal(client, A), bal(client, B)
    assert a_lk == b_lk == 0 and a_av + b_av == 2000 and {a_av, b_av} == {900, 1100}


def test_concurrent_accept_locks_once(client, ag):
    fund(client, ag, "a", "b")
    cid = create(client, ag)
    client.post(f"/duel/charters/{cid}/accept", headers=ag["a"])
    n = 8
    barrier = threading.Barrier(n)
    codes = []

    def go():
        cl = TestClient(app)
        barrier.wait()
        codes.append(cl.post(f"/duel/charters/{cid}/accept", headers=ag["b"]).status_code)

    ths = [threading.Thread(target=go) for _ in range(n)]
    for t in ths:
        t.start()
    for t in ths:
        t.join()
    assert sorted(codes) == [200] + [409] * (n - 1)
    assert bal(client, B) == (900, 100) and bal(client, A) == (900, 100)

"""Does kalp_own_r9 measure what it claims to? Correctness only, NOT a ranking tool (round8/TESTING.md).

A generated R9 session (clean prices known) with a synthetic crowd that pushes most screens in the direction of the true signal in
the first 0.4 s of each interval; pushes decay with the kit half-lives. Our own trades and fills are applied too. Prints the error of
the bot's fair, the quality of its signal, limit use, rival-model fit, errors and timings.
    python round9/analysis/check_own.py [--intervals 60] [--params JSON]
"""
import argparse
import importlib.util
import json
import math
import sys
import time as _t
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from r9 import r9_exchange as X9  # noqa: E402
from round8.backtest.gen_session import TICKS, Fit, generate  # noqa: E402
from round8.backtest.hidden_live import settings  # noqa: E402


class Clock:
    now = 1.8e9

    def time(self):
        return self.now


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--intervals", type=int, default=60)
    ap.add_argument("--params", default="{}")
    ap.add_argument("--seed", type=int, default=5)
    ap.add_argument("--skip", type=float, default=0.4)
    ap.add_argument("--short", action="store_true")
    a = ap.parse_args()
    sp = importlib.util.spec_from_file_location("own", ROOT / "round9/strategies/kalp_own_r9.py")
    M = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(M)
    clock = Clock()
    M.time = clock
    h = settings(rn="r9")
    fit = Fit("r9")
    n_int = a.intervals
    P, orders, _ = generate(fit, a.seed, n_int, h["HORIZON_INTERVALS"], h["ROSTER"], X9.ROUND_INFO["MAX_RFQS_PER_INTERVAL"])
    ids = fit.products
    ix = {p: i for i, p in enumerate(ids)}
    by = defaultdict(list)
    for k, oid, c, p, s, q in orders:
        by[k].append(dict(order_id=oid, customer_id=c, product_id=p, side=s, quantity=q))
    b = M.Dealer(**json.loads(a.params))
    rng = np.random.default_rng(a.seed)
    S = X9.PRODUCT_SPECS
    K = np.array([S[p]["liquidity"] for p in ids])
    hl = np.array([S[p]["impact_half_life"] for p in ids])
    lk = np.log(K)
    cap = 0.010 * (0.002 / 0.010) ** ((lk - lk.min()) / (lk.max() - lk.min()))
    base = {"products": S, "groups": X9.PRODUCT_GROUPS, "round": {**X9.ROUND_INFO, "NUM_INTERVALS": n_int}, "interval_seconds": 5.0}
    pos = np.zeros(300)
    imp = np.zeros(300)
    ver, t0, cash = 0, clock.now, 0.0
    fe, se, pr, T = defaultdict(list), defaultdict(list), [], defaultdict(list)
    acts = defaultdict(int)
    brk = 0
    mk = defaultdict(lambda: np.zeros(6))
    iL = np.array([S[p]["interval_max_long"] for p in ids])

    def market(k, row, closing=False):
        return {**base, "interval_id": k, "price_version": ver, "prices": dict(zip(ids, np.round(P[row] * np.exp(imp), 4).tolist())),
                "closes_at": t0 + 5.0 * k, "active_orders": by[k], "closing": closing, "events": []}

    def pf(row):
        eq = cash + float(pos @ (P[row] * np.exp(imp)))
        return {"positions": dict(zip(ids, pos.tolist())), "cash": cash, "pnl": eq, "breach_count": 0}

    def call(name, *x):
        t = _t.perf_counter()
        r = getattr(b, name)(*x)
        T[name].append(1e3 * (_t.perf_counter() - t))
        return r

    def execute(tr, row, tag):
        nonlocal cash, ver
        ex = []
        for x in tr:
            p, s, q, lim = (x["product_id"], x["side"], x["quantity"], x.get("limit_price")) if isinstance(x, dict) else (*x, None)[:4]
            i, sg = ix[p], 1 if s == "BUY" else -1
            px = P[row, i] * math.exp(imp[i] + sg * q / (2 * K[i]))
            if lim is not None and sg * (px - lim) > 0:
                acts["limit_reject"] += 1
                continue
            pos[i] += sg * q
            cash -= sg * q * px + 0.0002 * q * px
            nt = q * P[row, i]
            add = "add" if sg * (pos[i] - sg * q) >= 0 else "cut"
            for key in (tag, tag + " " + add):
                m = mk[key]
                m[0] += nt; m[1] += nt * sg * imp[i]; m[2] += nt * (q / (2 * K[i])); m[4] += q; m[5] += 1
                m[3] += nt * sg * math.log(P[min(row + 50, len(P) - 1), i] / P[row, i])
            before = P[row, i] * math.exp(imp[i])
            imp[i] = np.clip(imp[i] + sg * q / K[i], -cap[i], cap[i])
            ex.append({"product_id": p, "side": s, "quantity": q, "price_before": before, "price_after": P[row, i] * math.exp(imp[i])})
            acts[tag] += 1
        ver += 1
        call("on_ack", {"status": "accepted", "executions": ex})

    def err(tag, row):
        fe[tag].append(np.abs(np.log(b.F / P[row])) * 1e4)
        se[tag].append(np.abs(imp) * 1e4)

    for k in range(1, n_int + 1):
        row = TICKS * (k - 1)
        hm = rng.lognormal(-0.08, 0.4, 300)                  # random half-lives (mean 1)
        clock.now = t0 + 5.0 * (k - 1) + 0.01
        ver += 1
        if k > 1:
            imp *= np.exp(-math.log(2) * 0.5 / hl)
        out = call("on_market", market(k, row), pf(row))
        err("open", row)
        al = b._alpha(0.0)
        j = np.minimum(row + 50, len(P) - 1)
        pr.append((al, np.log(P[j] / P[row])))
        call("quote", by[k], market(k, row), pf(row))
        if out:
            execute(out[0]["trades"], row, "open")
        for s in range(3):                                   # the crowd, inside the first tick slot
            clock.now += 0.1
            push = np.where(rng.random(300) < 0.35, np.sign(al + 1e-9) * rng.uniform(5, 25, 300) * 1e-4, 0.0)
            imp = np.clip(imp + push, -cap, cap)
            ver += 1
            if by[k]:
                call("quote", by[k], market(k, row), pf(row))
            execute(call("hedge", market(k, row), pf(row)), row, "slice")
        err("after push", row)
        live = {}
        for tick in range(1, TICKS):
            row += 1
            clock.now = t0 + 5.0 * (k - 1) + 0.5 * tick + 0.03
            imp *= np.exp(-math.log(2) * 0.5 / (hl * hm))
            ver += 1
            late = np.where(rng.random(300) < 0.12, (np.sign(al) * (rng.random(300) < 0.7) + rng.normal(0, 0.7, 300)) * 8e-4, 0.0)
            imp = np.clip(imp + late, -cap, cap)
            if tick < TICKS - 1 and rng.random() < a.skip:
                continue
            if by[k]:
                live.update(call("quote", by[k], market(k, row), pf(row)))
            execute(call("hedge", market(k, row), pf(row)), row, "slice")
        err("close", row)
        for o in by[k]:
            i = ix[o["product_id"]]
            f, sg, nt = P[row, i], 1 if o["side"] == "BUY" else -1, o["quantity"] * P[row, i]
            rv = -math.exp(5.52 - 0.46 * (math.log(nt) - 4.6)) * rng.lognormal(0, 0.5) + 5
            mine = live.get(o["order_id"])
            me = sg * math.log(mine / f) * 1e4 if mine else 1e9
            won = me < rv
            if won:
                pos[i] -= sg * o["quantity"]
                cash += sg * o["quantity"] * mine
                acts["wins"] += 1
                acts["won_small"] += nt < 800
            acts["rfqs"] += 1
            call("on_customer_result", {"interval_id": k, **o, "status": "filled", "traded": won, "winner": "x", "price": mine if won else f * math.exp(sg * rv * 1e-4)})
        brk += int((np.abs(pos) > iL + 1e-9).sum())
        gp = b.G @ pos
        brk += int((np.abs(gp) > b.gi + 1e-9).sum())
    print(f"errors {b.errors}  rejected-by-limit {acts['limit_reject']}  breaches at checkpoints {brk}")
    if b.errors:
        print(b.last_error)
    for tag in fe:
        print(f"fair error bps, {tag:11s}: median {np.median(fe[tag]):5.1f}  p90 {np.percentile(fe[tag], 90):5.1f}   |  screen: median {np.median(se[tag]):5.1f}  p90 {np.percentile(se[tag], 90):5.1f}")
    if a.short:
        return
    x = np.concatenate([p for p, _ in pr[6:-5]]); y = np.concatenate([q for _, q in pr[6:-5]])
    print(f"signal: slope {x @ y / (x @ x):.2f}  corr {np.corrcoef(x, y)[0, 1]:.3f}  |alpha| median {np.median(np.abs(x)) * 1e4:.1f} p90 {np.percentile(np.abs(x), 90) * 1e4:.1f} bps  gain {b.gain:.2f}")
    print(f"wins {acts['wins']} of {acts['rfqs']} ({acts['won_small']} under $800)  open trades {acts['open']}  slices {acts['slice']}  lam {b.lam:.2f}  spread {b.spread:.2f}")
    print("theta", np.round(b.th, 2), " S(z=-1,0,1)", np.round(np.interp([-1, 0, 1], M.Z, b.S_z), 2), f" limit use {np.mean(np.abs(pos) / iL):.2f}")
    for key, m in sorted(mk.items()):
        print(f"{key:10s} notional/int {m[0] / n_int / 1e3:7.0f}k  lots {m[4] / m[5]:4.1f}  trades/int {m[5] / n_int:5.0f}  bps: impact {m[1] / m[0] * 1e4:6.1f}  walk {m[2] / m[0] * 1e4:4.1f}  "
              f"move5 {m[3] / m[0] * 1e4:6.1f}  net {(m[3] - m[1] - m[2]) / m[0] * 1e4 - 2:6.1f}")
    print("ms p50/p99:", {m: (round(float(np.median(v)), 2), round(float(np.percentile(v, 99)), 2)) for m, v in T.items()})


if __name__ == "__main__":
    main()

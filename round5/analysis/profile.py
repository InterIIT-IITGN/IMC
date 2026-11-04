"""Profile a Round 4/5 kit: rules, product specs, price dynamics, formula gaps, RFQ flow and per-customer markouts.

    python round5/analysis/profile.py r5        # or r4, for comparison
    python round5/analysis/profile.py r5 --json round5/analysis/profile_r5.json

Base products = those that settle at LAST_PRICE (found from the rules, not assumed to be P001-P030). Every other rule
is resolved to base legs, rand(lo, hi) at its mean, variance (hi - lo)^2 / 12 kept as settlement risk.
Customer markout: for each RFQ, the move of the product's fair value (resolved formula on the exchange prices of the
legs) from the interval's matching row to h rows later, signed by the customer's side (+ = the price moved the
customer's way), in units of that product's per-tick fair-value sd x sqrt(h). Reported per customer with t-stats on
each half of the history: an informed customer is positive in both halves, an anti-informed ("dumb") one negative.
"""
import argparse
import csv
import json
import re
import statistics as st
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]


def parse_rules(path):
    out, base = {}, []
    for r in csv.DictReader(open(path, newline="")):
        p, s = r["product"], r["settlement"].strip()
        if s.upper() == "LAST_PRICE":
            base.append(p)
            continue
        rnd = re.findall(r"rand\(\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*\)", s)
        mean = sum((float(a) + float(b)) / 2 for a, b in rnd)
        var = sum((float(b) - float(a)) ** 2 / 12 for a, b in rnd)
        s = re.sub(r"rand\(\s*-?[\d.]+\s*,\s*-?[\d.]+\s*\)", "0", s).replace(" ", "")
        terms, const = {}, 0.0
        for sign, body in re.findall(r"([+-]?)([^+-]+)", s):
            sg = -1.0 if sign == "-" else 1.0
            m = re.fullmatch(r"(?:([\d.]+)\*)?(P\d+)(?:\*([\d.]+))?", body)
            if m:
                w = float(m.group(1) or 1) * float(m.group(3) or 1)
                terms[m.group(2)] = terms.get(m.group(2), 0.0) + sg * w
            else:
                const += sg * float(body)
        out[p] = (terms, const + mean, var, len(rnd))
    return out, base


def resolve(rules, base):
    bset, cache = set(base), {}

    def go(p):
        if p in cache:
            return cache[p]
        if p in bset:
            cache[p] = ({p: 1.0}, 0.0, 0.0, 0)
            return cache[p]
        t, c, v, nr = rules[p]
        legs, depth = {}, 0
        for q, w in t.items():
            lq, cq, vq, dq = go(q)
            for k, x in lq.items():
                legs[k] = legs.get(k, 0.0) + w * x
            c += w * cq
            v += w * w * vq
            depth = max(depth, dq + 1)
        cache[p] = ({k: x for k, x in legs.items() if abs(x) > 1e-12}, c, v, depth)
        return cache[p]
    for p in list(rules) + base:
        go(p)
    return cache


def load_specs(rnd):
    sys.path.insert(0, str(ROOT))
    mod = __import__(f"{rnd}.{rnd}_exchange", fromlist=["PRODUCT_SPECS"])
    return mod.PRODUCT_SPECS


def variance_ratio(lp, k):
    r1 = np.diff(lp)
    rk = lp[k:] - lp[:-k]
    return float(np.var(rk) / (k * np.var(r1)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("round", help="r4 or r5")
    ap.add_argument("--json", default="")
    a = ap.parse_args()
    rnd = a.round
    d = ROOT / rnd
    rules, base = parse_rules(d / f"{rnd}_settlement_rules.csv")
    res = resolve(rules, base)
    specs = load_specs(rnd)
    rows = list(csv.DictReader(open(d / f"{rnd}_data.csv", newline="")))
    prods = [c for c in rows[0] if c.startswith("P")]
    px = np.array([[float(r[p]) for p in prods] for r in rows])
    col = {p: i for i, p in enumerate(prods)}
    rf = list(csv.DictReader(open(d / f"{rnd}_rfqs.csv", newline="")))
    out = {"round": rnd}

    # ---------------------------------------------------------------- rules and specs
    nr = [rules[p][3] for p in rules]
    depth = [res[p][3] for p in rules]
    nlegs = [len(res[p][0]) for p in rules]
    sd_rand = [rules[p][2] ** 0.5 for p in rules if rules[p][3]]
    print(f"== {rnd}: {len(prods)} products, {len(base)} base (LAST_PRICE): {base[0]}..{base[-1]}, {len(rules)} formula products")
    print(f"   formula depth (levels above base): {dict(sorted({x: depth.count(x) for x in set(depth)}.items()))}")
    print(f"   base legs per formula product: median {st.median(nlegs)}, max {max(nlegs)}")
    print(f"   rand() terms: {sum(1 for x in nr if x)} rules have one ({sum(nr)} terms); own rand sd median "
          f"{st.median(sd_rand) if sd_rand else 0:.2f}, max {max(sd_rand) if sd_rand else 0:.1f}")
    full_sd = sorted(((res[p][2] ** 0.5), p) for p in rules)
    print(f"   resolved settlement sd (incl. inherited rand): top 5 {[(p, round(s, 1)) for s, p in full_sd[-5:]]}")
    groups = {}
    for p in prods:
        s = specs[p]
        key = (s["max_long"], s["interval_max_long"], s["fee_per_unit"], "base" if p in base else "formula")
        groups.setdefault(key, []).append(s["breach_penalty_per_unit"])
    print("   specs (end limit, interval limit, fee, kind): count, penalty range")
    for k, v in sorted(groups.items(), key=lambda kv: (kv[0][3], kv[0][0])):
        print(f"     {k}: {len(v)} products, penalty {min(v)}-{max(v)}")
    nontrad = [p for p in prods if not specs[p].get("tradable_against_exchange", True)]
    print(f"   not tradable on the exchange: {len(nontrad)} {nontrad[:10]}")
    out["n_products"], out["n_base"], out["base"] = len(prods), len(base), base

    # ---------------------------------------------------------------- data shape and base dynamics
    n = len(rows)
    rounds = sorted({int(r["round"]) for r in rows})
    print(f"\n   data: {n} rows, intervals {rounds[0]}..{rounds[-1]}, ticks/interval 10")
    lpb = np.log(px[:, [col[p] for p in base]])
    sd1 = np.std(np.diff(lpb, axis=0), axis=0)
    vr10 = [variance_ratio(lpb[:, j], 10) for j in range(len(base))]
    vr100 = [variance_ratio(lpb[:, j], 100) for j in range(len(base))]
    rr = np.diff(lpb, axis=0)
    cc = np.corrcoef(rr.T)
    off = cc[~np.eye(len(base), dtype=bool)]
    print(f"   base per-tick log sd: {sd1.min():.4f}..{sd1.max():.4f} (median {np.median(sd1):.4f}); price {px[0, [col[p] for p in base]].min():.0f}..{px[0, [col[p] for p in base]].max():.0f}")
    print(f"   variance ratio 10 ticks: median {np.median(vr10):.2f} (range {min(vr10):.2f}..{max(vr10):.2f}); 100 ticks: median {np.median(vr100):.2f} (range {min(vr100):.2f}..{max(vr100):.2f})")
    print(f"   cross-correlation of base returns: mean {off.mean():+.3f}, |max| {np.abs(off).max():.3f}")
    # EWMA momentum t-stat (half-life 20), pooled
    lam = 0.5 ** (1 / 20)
    sig, nxt = [], []
    for j in range(len(base)):
        r = rr[:, j] / sd1[j]
        m = 0.0
        for t in range(len(r) - 1):
            m = lam * m + (1 - lam) * r[t]
            sig.append(m); nxt.append(r[t + 1])
    sig, nxt = np.array(sig), np.array(nxt)
    beta = float(np.dot(sig, nxt) / np.dot(sig, sig))
    resid = nxt - beta * sig
    tstat = beta / (np.std(resid) / np.sqrt(np.dot(sig, sig)))
    print(f"   EWMA(hl 20) momentum -> next tick: beta {beta:+.3f}, t {tstat:+.1f}  (R3 had t ~ +6)")
    out["vr100_median"], out["momentum_t"] = float(np.median(vr100)), float(tstat)

    # ---------------------------------------------------------------- formula gaps
    fair = np.zeros_like(px)
    for p in prods:
        legs, c, _, _ = res[p]
        fair[:, col[p]] = c + sum(w * px[:, col[k]] for k, w in legs.items())
    gap_sd, gap_phi, gap_mean = [], [], []
    for p in rules:
        g = px[:, col[p]] - fair[:, col[p]]
        gap_sd.append(float(np.std(g))); gap_mean.append(float(np.mean(g)))
        gc = g - g.mean()
        gap_phi.append(float(np.dot(gc[1:], gc[:-1]) / np.dot(gc[:-1], gc[:-1])))
    print(f"\n   formula gap (exchange - resolved formula): sd median {np.median(gap_sd):.3f} (range {min(gap_sd):.3f}..{max(gap_sd):.2f}), "
          f"mean |mean| {np.mean(np.abs(gap_mean)):.3f}, AR(1) phi median {np.median(gap_phi):.3f} (range {min(gap_phi):.3f}..{max(gap_phi):.3f})")
    hl = [np.log(0.5) / np.log(ph) for ph in gap_phi if 0 < ph < 1]
    print(f"   gap half-life: median {np.median(hl):.1f} ticks")
    # direct-parent gap (exchange vs formula on the exchange prices of its direct parents), as Kalp's R4 book uses
    dgap_sd = []
    for p, (t, c, v, k) in rules.items():
        g = px[:, col[p]] - (c + sum(w * px[:, col[q]] for q, w in t.items()))
        dgap_sd.append(float(np.std(g)))
    print(f"   direct-parent gap sd: median {np.median(dgap_sd):.3f}")
    out["gap_sd_median"], out["gap_phi_median"] = float(np.median(gap_sd)), float(np.median(gap_phi))

    # ---------------------------------------------------------------- RFQs
    per_iv = {}
    for r in rf:
        per_iv[int(r["interval_id"])] = per_iv.get(int(r["interval_id"]), 0) + 1
    cust = sorted({r["customer_id"] for r in rf})
    sizes = sorted({r["quantity"] for r in rf})
    prod_count = {}
    for r in rf:
        prod_count[r["product_id"]] = prod_count.get(r["product_id"], 0) + 1
    pc = np.array([prod_count.get(p, 0) for p in prods])
    print(f"\n   RFQs: {len(rf)} in {len(per_iv)} intervals ({min(per_iv.values())}-{max(per_iv.values())} per interval), "
          f"{len(cust)} customers, sizes {sizes}; per product {pc.min()}-{pc.max()} (base {pc[[col[p] for p in base]].mean():.0f}, "
          f"formula {np.mean([prod_count.get(p, 0) for p in rules]):.0f} mean); BUY share {sum(r['side'] == 'BUY' for r in rf) / len(rf):.3f}")
    share = {c: sum(1 for r in rf if r["customer_id"] == c) / len(rf) for c in cust}
    # markouts
    tick_sd = np.std(np.diff(fair, axis=0), axis=0)
    tpi = 10                      # 10 rows per interval (the last "round" holds the single final row)
    H = (5, 10, 20, 30, 50, 100)
    stats = {c: {h: ([], []) for h in H} for c in cust}
    half = len(per_iv) // 2
    for r in rf:
        iv = int(r["interval_id"])
        t0 = (iv - 1) * tpi + (tpi - 1)
        j = col[r["product_id"]]
        s = 1.0 if r["side"] == "BUY" else -1.0
        for h in H:
            if t0 + h < n and tick_sd[j] > 0:
                x = s * (fair[t0 + h, j] - fair[t0, j]) / (tick_sd[j] * h ** 0.5)
                stats[r["customer_id"]][h][0 if iv <= half else 1].append(x)

    def tt(x):
        return float(np.mean(x) / (np.std(x) / len(x) ** 0.5)) if len(x) > 2 else 0.0
    print(f"\n   customer markouts (+ = price moves the customer's way), t-stat first half / second half:")
    print("   " + f"{'cust':<6}{'share':>6}" + "".join(f"{'h=' + str(h):>16}" for h in H))
    out["customers"] = {}
    for c in cust:
        cells, rec = [], {}
        for h in H:
            a1, a2 = stats[c][h]
            t1, t2 = tt(a1), tt(a2)
            m = float(np.mean(a1 + a2)) if a1 + a2 else 0.0
            cells.append(f"{m:+.3f}({t1:+.1f}/{t2:+.1f})")
            rec[h] = {"mean": m, "t1": t1, "t2": t2}
        out["customers"][c] = {"share": share[c], "markout": rec}
        print("   " + f"{c:<6}{share[c]:>6.3f}" + "".join(f"{x:>16}" for x in cells))
    if a.json:
        json.dump(out, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()

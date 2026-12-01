"""R9 EDA part 1: R8 vs R9 (any rounds r6-r9) side by side (specs, formulas, groups, prices, RFQs, customers, events).

    python round8/analysis/compare_r7_r8.py [r6 r7 r8] [section ...]     rounds default r7 r8; sections: specs formulas prices rfqs customers signal events

Same methods as round6/analysis (10 data rows per interval, interval t starts at row 10(t-1);
customer agreement = sign(side) == sign(log return of its own product from interval start to +h intervals)).
"""
import re, sys, importlib
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40)
RPI = 10  # data rows per interval


def load(rn):
    pre = {"r6": "A", "r7": "K", "r8": "M", "r9": "T"}[rn]
    d = pd.read_csv(ROOT / rn / f"{rn}_data.csv")
    r = pd.read_csv(ROOT / rn / f"{rn}_rfqs.csv")
    rules = pd.read_csv(ROOT / rn / f"{rn}_settlement_rules.csv")
    ev = pd.read_csv(ROOT / rn / f"{rn}_events.csv")
    ex = importlib.import_module(f"{rn}.{rn}_exchange")
    prods = [c for c in d.columns if re.fullmatch(pre + r"\d+", c)]
    form = {}
    for _, row in rules.iterrows():
        if row.settlement == "LAST_PRICE":
            continue
        terms = {}
        for t in row.settlement.split("+"):
            m = re.fullmatch(r"(?:([\d.]+)\*)?(" + pre + r"\d+)", t.strip())
            assert m, (row["product"], row.settlement)
            terms[m.group(2)] = terms.get(m.group(2), 0) + float(m.group(1) or 1)
        form[row["product"]] = terms
    indep = [p for p in prods if p not in form]
    depth = {p: 0 for p in indep}

    def dep(p):
        if p not in depth:
            depth[p] = 1 + max(dep(q) for q in form[p])
        return depth[p]

    for p in form:
        dep(p)

    def expand(p):
        if p in indep:
            return {p: 1.0}
        out = {}
        for q, w in form[p].items():
            for z, v in expand(q).items():
                out[z] = out.get(z, 0) + w * v
        return out

    full = {p: expand(p) for p in form}
    return dict(rn=rn, d=d, r=r, ev=ev, ex=ex, prods=prods, form=form, indep=indep, depth=depth, full=full,
                L=np.log(d[prods].to_numpy()), col={p: i for i, p in enumerate(prods)})


def q(s, qs=(0, .1, .5, .9, 1)):
    s = pd.Series(s, dtype=float)
    return " / ".join(f"{s.quantile(x):.4g}" for x in qs) + f"  (mean {s.mean():.4g})"


def specs(R):
    sp = pd.DataFrame(R["ex"].PRODUCT_SPECS).T
    for c in sp.columns:
        sp[c] = pd.to_numeric(sp[c]) if pd.api.types.is_numeric_dtype(pd.to_numeric(sp[c], errors="coerce").dropna()) and pd.to_numeric(sp[c], errors="coerce").notna().all() else sp[c]
    sp["tier"] = ["indep" if p in R["indep"] else f"d{R['depth'][p]}" for p in sp.index]
    print("round constants:", R["ex"].ROUND_INFO)
    cols = ["liquidity", "impact_half_life", "fee_rate", "max_risk", "max_long", "interval_max_long",
            "breach_penalty_per_unit", "max_risk_penalty_per_unit", "tick_size", "lot_size", "fee_per_unit"]
    print("spec quantiles 0/10/50/90/100 by indep vs formula:")
    for c in cols:
        a = sp.loc[sp.tier == "indep", c]; b = sp.loc[sp.tier != "indep", c]
        print(f"  {c:28s} indep {q(a)}\n  {'':28s} form  {q(b)}")
    print("max_long == max_short everywhere:", bool((sp.max_long == sp.max_short).all()),
          "| interval = 2x session:", bool((sp.interval_max_long == 2 * sp.max_long).all()),
          "| max_risk/max_long:", sorted(set((sp.max_risk / sp.max_long).round(2)))[:6])
    print("penalty ratio max_risk_pen / breach_pen:", sorted(set((sp.max_risk_penalty_per_unit / sp.breach_penalty_per_unit).round(2)))[:6])
    print("median by tier:\n", sp.groupby("tier")[["liquidity", "impact_half_life", "fee_rate", "max_risk", "max_long", "breach_penalty_per_unit"]].median().to_string())
    g = R["ex"].PRODUCT_GROUPS
    gw = pd.DataFrame([{"n": len(x["weights"]), "wsum": sum(x["weights"].values()), "wmax": max(x["weights"].values()),
                        "limit": x["limit"], "ilim": x["interval_limit"], "max_risk": x["max_risk"], "measure": x["measure"],
                        "pen": x["breach_penalty_per_unit"], "nindep": sum(p in R["indep"] for p in x["weights"])} for x in g])
    print(f"groups {len(g)}: members {gw.n.value_counts().to_dict()}, measure {gw.measure.value_counts().to_dict()}, "
          f"indep members per group {gw.nindep.value_counts().to_dict()}")
    print("  weight sum", q(gw.wsum), "| limit", gw.limit.value_counts().to_dict(), "| max_risk", gw.max_risk.value_counts().to_dict())
    allm = [p for x in g for p in x["weights"]]
    print("  products in >=1 group:", len(set(allm)), " in >1 group:", int((pd.Series(allm).value_counts() > 1).sum()))
    # do group members share an underlying?
    share = []
    for x in g:
        legs = [set(R["full"].get(p, {p: 1}).keys()) for p in x["weights"]]
        share.append(len(set.intersection(*legs)) > 0)
    print("  groups whose members all share an independent leg:", sum(share), "/", len(g))


def formulas(R):
    form, full = R["form"], R["full"]
    print(f"independent {len(R['indep'])}, formula {len(form)}, depth counts",
          pd.Series([R["depth"][p] for p in form]).value_counts().sort_index().to_dict())
    print("direct legs per formula", pd.Series([len(v) for v in form.values()]).value_counts().sort_index().to_dict())
    print("independent legs after expansion", q([len(v) for v in full.values()]))
    w = [x for v in form.values() for x in v.values()]
    print("direct weights", pd.Series(w).value_counts().sort_index().to_dict())
    print("expanded weight sum", q([sum(v.values()) for v in full.values()]))
    use = pd.Series([z for v in full.values() for z in v]).value_counts()
    print("independent leg usage (formulas touching it):", q(use.reindex(R["indep"]).fillna(0)))
    P = R["d"][R["prods"]]
    gap = pd.DataFrame({p: (P[p] - sum(wt * P[z] for z, wt in form[p].items())) / P[p] * 1e4 for p in form})
    print("formula gap (direct legs) bps: |mean| per product", q(gap.abs().mean()), "| sd", q(gap.std()))
    # gap AR(1) half-life on interval-start rows
    g0 = gap.iloc[::RPI]
    ac = [g0[c].autocorr() for c in g0]
    print("gap lag-1-interval autocorr", q(ac))
    gt = gap.iloc[1:].to_numpy(); gl = gap.iloc[:-1].to_numpy()
    print("gap lag-1-row autocorr (median)", round(np.nanmedian([np.corrcoef(gl[:, i], gt[:, i])[0, 1] for i in range(gt.shape[1])]), 3))


def prices(R):
    d, L, prods, indep = R["d"], R["L"], R["prods"], R["indep"]
    print("rows", len(d), "intervals", d["round"].nunique(), "rows/interval", d.groupby("round").size().value_counts().to_dict(),
          "dt", d.time_s.diff().round(3).value_counts().head(3).to_dict())
    print("price level indep", q(d[indep].iloc[0]), "| formula", q(d[list(R['form'])].iloc[0]))
    li = L[::RPI]
    r1 = np.diff(li, axis=0) * 1e4
    ii = [R["col"][p] for p in indep]; ff = [R["col"][p] for p in R["form"]]
    print("interval log-ret sd bps: indep", q(r1[:, ii].std(0)), "\n                         formula", q(r1[:, ff].std(0)))
    rr = np.diff(L, axis=0) * 1e4
    print("row (0.5 s) log-ret sd bps indep", q(rr[:, ii].std(0)))
    k = (rr[:, ii] ** 4).mean(0) / (rr[:, ii] ** 2).mean(0) ** 2
    print("row kurtosis indep", q(k), "| interval kurtosis", q((r1[:, ii] ** 4).mean(0) / (r1[:, ii] ** 2).mean(0) ** 2))
    ac = [np.corrcoef(r1[:-1, i], r1[1:, i])[0, 1] for i in ii]
    acr = [np.corrcoef(rr[:-1, i], rr[1:, i])[0, 1] for i in ii]
    print("lag-1 autocorr: interval", q(ac), "| row", q(acr))
    for h in (5, 20, 50):
        rh = (li[h:] - li[:-h])[:, ii] * 1e4
        vr = rh.var(0) / (h * r1[:, ii].var(0))
        print(f"variance ratio {h:2d} intervals indep", q(vr))
    drift = (li[-1] - li[0])[ii] * 1e4
    print("whole-history drift bps indep", q(drift), " t-stat of mean drift across indep",
          round(drift.mean() / (drift.std() / np.sqrt(len(drift))), 2))
    c = np.corrcoef(r1[:, ii].T); off = c[np.triu_indices(len(ii), 1)]
    print("cross-corr of indep interval returns", q(off))
    # vol vs liquidity
    sp = pd.DataFrame(R["ex"].PRODUCT_SPECS).T
    print("corr(indep vol, liquidity)", round(np.corrcoef(r1[:, ii].std(0), sp.loc[indep, "liquidity"].astype(float))[0, 1], 3))


def _rfq_arrays(R):
    r, L, col = R["r"], R["L"], R["col"]
    t = r.interval_id.to_numpy(); j = r.product_id.map(col).to_numpy(); s = np.where(r.side == "BUY", 1, -1)
    return r, L, t, j, s, RPI * (t - 1)


def rfqs(R):
    r = R["r"]; n_int = R["d"]["round"].nunique()
    cnt = r.groupby("interval_id").size().reindex(range(1, n_int + 1), fill_value=0)
    print(f"RFQs {len(r)}, intervals {r.interval_id.nunique()} of {n_int}, per interval", q(cnt),
          "zeros", int((cnt == 0).sum()), "| cap", R["ex"].MAX_RFQS_PER_INTERVAL)
    print("  count/cap uniform? mean/cap", round(cnt.mean() / R["ex"].MAX_RFQS_PER_INTERVAL, 3), " count autocorr", round(cnt.autocorr(), 3))
    print("sizes", r.quantity.value_counts(normalize=True).round(3).sort_index().to_dict(), "| BUY share", round((r.side == "BUY").mean(), 4))
    isind = r.product_id.isin(R["indep"])
    print("share on independent", round(isind.mean(), 3), "(indep share of products", round(len(R["indep"]) / len(R["prods"]), 3), ")")
    pc = r.product_id.value_counts()
    print("RFQs per product", q(pc.reindex(R["prods"]).fillna(0)))
    dep = r.product_id.map(lambda p: R["depth"].get(p, 0))
    print("share by depth", dep.value_counts(normalize=True).round(3).sort_index().to_dict())
    print("customers", r.customer_id.nunique(), dict(r.customer_id.value_counts().round(0)))
    notional = (r.quantity * r.apply(lambda x: R["d"][x.product_id].iat[RPI * (x.interval_id - 1)], axis=1)).sum() / n_int
    print("customer notional per interval (at interval-start price)", round(notional, 0))


def customers(R, hs=(1, 2, 3, 4, 5, 6, 8, 10)):
    r, L, t, j, s, base = _rfq_arrays(R)

    def agree(h, m):
        ok = (base + RPI * h < len(L)) & m
        ret = L[base[ok] + RPI * h, j[ok]] - L[base[ok], j[ok]]
        nz = ret != 0
        return (np.sign(ret[nz]) == s[ok][nz]).mean()

    rows = []
    for c in sorted(r.customer_id.unique()):
        m = (r.customer_id == c).to_numpy()
        row = {"cust": c, "n": int(m.sum())}
        for h in hs:
            row[f"h{h}"] = round(agree(h, m), 3)
        # incremental: does the side predict the move AFTER the horizon? (return h..h+5)
        ok = (base + RPI * 10 < len(L)) & m
        row["prev1"] = round((np.sign(L[base[ok], j[ok]] - L[np.maximum(base[ok] - RPI, 0), j[ok]]) == s[ok]).mean(), 3)
        row["h5-10"] = round((np.sign(L[base[ok] + 100, j[ok]] - L[base[ok] + 50, j[ok]]) == s[ok]).mean(), 3)
        rows.append(row)
    tab = pd.DataFrame(rows).set_index("cust")
    se = 0.5 / np.sqrt(tab.n)
    tab["z_h5"] = ((tab.h5 - 0.5) / se).round(1)
    print(tab.sort_values("h5").to_string())
    # horizon: where is sum |agree-0.5| over clearly informed customers peaked, by row (fine grid)
    inf = tab.index[(tab.z_h5.abs() > 4)]
    print("clearly informed (|z| > 4 at h5):", list(inf))
    fine = {}
    for rows_ in list(range(5, 121, 5)):
        tot = 0
        for c in inf:
            m = (r.customer_id == c).to_numpy(); ok = (base + rows_ < len(L)) & m
            ret = L[base[ok] + rows_, j[ok]] - L[base[ok], j[ok]]; nz = ret != 0
            tot += abs((np.sign(ret[nz]) == s[ok][nz]).mean() - .5)
        fine[rows_ / RPI] = round(tot, 4)
    best = max(fine, key=fine.get)
    print("sum |agree-0.5| over informed by horizon (intervals):", fine, "-> peak at", best)
    # stability halves
    half = t <= t.max() / 2
    st = {c: (round(agree(5, (r.customer_id == c).to_numpy() & half), 3), round(agree(5, (r.customer_id == c).to_numpy() & ~half), 3)) for c in inf}
    print("informed h5 agreement 1st/2nd half:", st)
    isind = r.product_id.isin(R["indep"]).to_numpy()
    print("informed h5 agreement indep / formula:", {c: (round(agree(5, (r.customer_id == c).to_numpy() & isind), 3), round(agree(5, (r.customer_id == c).to_numpy() & ~isind), 3)) for c in inf})
    print("by size (all informed pooled, signed toward smart):")
    sgn = {c: np.sign(tab.h5[c] - .5) for c in inf}
    for qq in sorted(r.quantity.unique()):
        vals = [(agree(5, (r.customer_id == c).to_numpy() & (r.quantity == qq).to_numpy()) - .5) * sgn[c] for c in inf]
        print(f"  q{qq}: mean |edge| {np.mean(vals):.4f}")
    return tab


def signal(R):
    """Aggregated signed RFQ flow per (interval, product) vs the next-h return; weight customers by (2x-1) from h5."""
    r, L, t, j, s, base = _rfq_arrays(R)
    x = {}
    for c in r.customer_id.unique():
        m = (r.customer_id == c).to_numpy(); ok = (base + 50 < len(L)) & m
        ret = L[base[ok] + 50, j[ok]] - L[base[ok], j[ok]]; nz = ret != 0
        x[c] = (np.sign(ret[nz]) == s[ok][nz]).mean()
    w = r.customer_id.map(lambda c: 2 * x[c] - 1).to_numpy()
    n_int = R["d"]["round"].nunique(); NP = len(R["prods"])
    S = np.zeros((n_int + 1, NP)); np.add.at(S, (t, j), w * s)
    S1 = np.zeros((n_int + 1, NP)); np.add.at(S1, (t, j), s)
    li = L[::RPI]
    for h in (1, 3, 5, 8):
        T = np.arange(1, n_int + 1 - h)
        Y = (li[T - 1 + h] - li[T - 1]).ravel(); X = S[T].ravel(); X1 = S1[T].ravel(); m = X != 0
        print(f"h={h}: corr(weighted flow, ret) {np.corrcoef(X[m], Y[m])[0, 1]:.4f}  unweighted {np.corrcoef(X1[X1 != 0], Y[X1 != 0])[0, 1]:.4f}  "
              f"cells with flow {m.mean():.3f}")
    # leg projection: formula-product flow projected to independent legs, predicts indep returns?
    ii = [R["col"][p] for p in R["indep"]]
    Sp = S[:, ii].copy()
    for p, wts in R["full"].items():
        k = R["col"][p]
        for z, wt in wts.items():
            Sp[:, R["indep"].index(z)] += wt * S[:, k]
    T = np.arange(1, n_int + 1 - 5)
    Y = (li[T + 4] - li[T - 1])[:, ii].ravel()
    for name, X in (("own indep flow", S[T][:, ii].ravel()), ("own + projected formula flow", Sp[T].ravel())):
        m = X != 0
        print(f"indep 5-interval ret vs {name}: corr {np.corrcoef(X[m], Y[m])[0, 1]:.4f} (cells {m.mean():.3f})")


def events(R):
    ev, L, col = R["ev"], R["L"], R["col"]
    print(ev.to_string(index=False))
    print("window length", (ev.last_interval - ev.first_interval + 1).unique(), "| mean_abs_pct", q(ev.mean_abs_pct),
          "| |pct|/mean_abs", q(ev.pct.abs() / ev.mean_abs_pct), "| all independent:", bool(ev.product_id.isin(R["indep"]).all()))
    for _, e in ev.iterrows():
        k = col[e.product_id]; b = RPI * (int(e.interval) - 1)
        jump = (L[b, k] - L[b - 1, k]) * 100 if b > 0 else np.nan
        pre = (L[b - 1, k] - L[b - RPI, k]) * 100
        # do RFQs before the event point the right way? (customers foreseeing events)
        r = R["r"]; m = (r.product_id == e.product_id) & r.interval_id.between(e.first_interval, int(e.interval) - 1)
        sb = (np.where(r.side[m] == "BUY", 1, -1)).sum()
        print(f"  {e.product_id} int {int(e.interval)} pct {e.pct:+.3f}: data jump at interval start {jump:+.3f}%  "
              f"(prev interval {pre:+.3f}%), net RFQ side in window before {sb:+d} over {int(m.sum())}")


SECTIONS = dict(specs=specs, formulas=formulas, prices=prices, rfqs=rfqs, customers=customers, signal=signal, events=events)

if __name__ == "__main__":
    rounds = [a for a in sys.argv[1:] if re.fullmatch(r"r\d", a)] or ["r7", "r8"]
    want = [a for a in sys.argv[1:] if a in SECTIONS] or list(SECTIONS)
    data = {rn: load(rn) for rn in rounds}
    for sec in want:
        for rn in rounds:
            print(f"\n######## {sec.upper()}  {rn.upper()} ########")
            SECTIONS[sec](data[rn])

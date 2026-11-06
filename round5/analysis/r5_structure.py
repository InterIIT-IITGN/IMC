"""Round 5 market structure: every relation we can measure in the R5 kit (r5/r5_data.csv, r5/r5_rfqs.csv, the rules).

    python round5/analysis/r5_structure.py [graph|bases|gaps|returns|customers|intraday|all]

Each statistic is reported on the whole history and on its two halves (rows 0-1500 / 1500-3000), so a relation that holds in
only one half shows up as unstable. Sections:
  graph      the formula graph: depth, fan-in / fan-out, base loadings, constants, rand terms, rank of the loading matrix W
  bases      the 50 base products: tick sd, fat tails, autocorrelation, variance ratios, momentum, cross-correlation (vs noise),
             lead-lag, volatility clustering, level mean reversion
  gaps       the 250 formula products: local residual e (price - local formula on parents' prices) and total gap G (fair - price):
             AR(1) phi, sd, normality, cross-correlation of residuals, parent-child residual links, lead-lag price vs fair
  returns    how much of each product's price change the base factors explain; residual cross-correlation
  customers  12 ids: shares, sides, sizes, products, run structure, markouts on the product and on the base factors, the side vs
             the current gap
  intraday   tick position inside the 10-tick interval: variance and gap behaviour by position
"""
import collections
import csv
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "round5"))
from formulas import compile_rules  # noqa: E402

F = compile_rules(rnd="r5")
IDS, NB = F["ids"], len(F["roots"]); N = len(IDS); IDX = {k: i for i, k in enumerate(IDS)}
W, C = F["W"], F["c"]
ROWS = list(csv.DictReader(open(ROOT / "r5" / "r5_data.csv")))
X = np.array([[float(r[k]) for k in IDS] for r in ROWS]); T = len(X)
A = np.zeros((N, N)); C0 = np.zeros(N)
for i, k in enumerate(IDS[NB:], NB):
    for j, v in F["local"][k].items():
        if j in IDX: A[i, IDX[j]] = v
        elif j == "constant": C0[i] = v
depth = np.zeros(N, int)
for i in range(NB, N):
    ps = np.nonzero(A[i])[0]; depth[i] = 1 + max(depth[p] for p in ps)
HALVES = {"all": slice(0, T), "h1": slice(0, T // 2), "h2": slice(T // 2, T)}


def q(v, ps=(10, 50, 90)):
    v = np.asarray(v, float); v = v[np.isfinite(v)]
    return " ".join(f"p{p} {np.percentile(v, p):+.3f}" for p in ps)


def ar1(Z):
    return np.array([np.sum(z[1:] * z[:-1]) / max(1e-12, np.sum(z[:-1] ** 2)) for z in Z.T])


def graph():
    print("== GRAPH")
    print(f"products {N}: base {NB}, formula {N - NB}; depth counts {dict(collections.Counter(depth[NB:].tolist()))}")
    fan_in = (A[NB:] != 0).sum(1); fan_out = (A != 0).sum(0)
    print(f"fan-in (direct parents) of formula products: mean {fan_in.mean():.2f}, max {fan_in.max()}; "
          f"parents that are bases {np.mean([np.all(np.nonzero(A[i])[0] < NB) for i in range(NB, N)]):.0%} of products use only bases")
    print(f"fan-out: bases mean {fan_out[:NB].mean():.1f} (max {fan_out[:NB].max()}), formula products mean {fan_out[NB:].mean():.2f}, "
          f"formula products nobody references {np.sum(fan_out[NB:] == 0)}")
    nz = (np.abs(W[NB:]) > 1e-12).sum(1); gross = np.abs(W[NB:]).sum(1); net = W[NB:].sum(1)
    print(f"resolved base legs per formula product: mean {nz.mean():.1f}, max {nz.max()}; gross loading mean {gross.mean():.1f}, "
          f"max {gross.max():.0f}; products with a negative loading {np.mean((W[NB:] < 0).any(1)):.0%}")
    lvl = X[0]
    print(f"price levels: bases {q(lvl[:NB])}; formula {q(lvl[NB:])}; max {lvl.max():,.0f} ({IDS[int(lvl.argmax())]})")
    print(f"constant share of formula price (c / price): {q(C[NB:] / lvl[NB:])}")
    s = np.linalg.svd(W[NB:] / np.linalg.norm(W[NB:], axis=1, keepdims=True), compute_uv=False)
    ev = s ** 2 / np.sum(s ** 2)
    print(f"normalised loading matrix: rank {np.sum(s > 1e-9)} of {NB}; first 5 components explain "
          f"{', '.join(f'{x:.0%}' for x in ev[:5])} (one common 'market' direction if the first is large)")
    use = (np.abs(W[NB:]) > 0).sum(0)
    print(f"bases by number of formula products that load on them: {q(use)}; least used {IDS[int(use.argmin())]} ({use.min()}), "
          f"most {IDS[int(use.argmax())]} ({use.max()})")
    sd_rand = np.sqrt((F["N"] ** 2).sum(1))
    print(f"rand terms: {len(F['shocks'])} primitive; products carrying settlement noise {np.sum(sd_rand > 0)}; noise sd {q(sd_rand[sd_rand > 0])}, "
          f"max {sd_rand.max():.0f} ({IDS[int(sd_rand.argmax())]}); noise sd / price {q((sd_rand / lvl)[sd_rand > 0])}")


def bases():
    print("== BASES")
    B = X[:, :NB]; R = np.diff(B, axis=0); LR = np.diff(np.log(B), axis=0)
    for h, sl in HALVES.items():
        r = LR[sl]
        sd = r.std(0); kurt = ((r - r.mean(0)) ** 4).mean(0) / sd ** 4
        ac = {k: np.array([np.corrcoef(r[k:, j], r[:-k, j])[0, 1] for j in range(NB)]) for k in (1, 2, 5, 10)}
        vr = {k: np.array([np.var(np.log(B[sl][k:, j]) - np.log(B[sl][:-k, j])) / (k * np.var(r[:, j])) for j in range(NB)]) for k in (10, 50, 100)}
        print(f"[{h}] log tick sd {q(sd)} | excess kurtosis {q(kurt - 3)}")
        print(f"      autocorr " + " | ".join(f"lag{k}: mean {v.mean():+.4f} (t {v.mean() / (v.std() / np.sqrt(NB)):+.1f})" for k, v in ac.items()))
        print(f"      variance ratio " + " | ".join(f"VR{k}: mean {v.mean():.3f} {q(v)}" for k, v in vr.items()))
    # momentum: sign of EWMA of past changes vs next change, per base, in per-tick sd units
    for hl in (10, 50, 200):
        lam = .5 ** (1 / hl); e = np.zeros(NB); pnl = []
        for t in range(1, len(R)):
            e = lam * e + (1 - lam) * R[t - 1]; pnl.append(np.sign(e) * R[t] / R.std(0))
        pnl = np.array(pnl); m = pnl.mean(0)
        print(f"momentum EWMA hl {hl:<3}: per-tick edge mean {m.mean():+.4f} sd-units, t over bases {m.mean() / (m.std() / np.sqrt(NB)):+.1f}, "
              f"positive in {np.mean(m > 0):.0%} of bases; h1 {pnl[:len(pnl)//2].mean():+.4f} h2 {pnl[len(pnl)//2:].mean():+.4f}")
    # cross-correlation
    for k in (1, 10, 50):
        Rk = B[k:] - B[:-k] if k > 1 else R
        Rk = Rk[::k]
        cm = np.corrcoef(Rk.T); off = cm[np.triu_indices(NB, 1)]
        noise = 1 / np.sqrt(len(Rk))
        ev = np.linalg.eigvalsh(cm)[::-1]; mp = (1 + np.sqrt(NB / len(Rk))) ** 2
        print(f"cross-corr of {k}-tick changes: mean {off.mean():+.4f}, sd {off.std():.4f} (noise sd {noise:.4f}), |corr|>3 noise sd: "
              f"{np.mean(np.abs(off) > 3 * noise):.1%}; top eigenvalue {ev[0]:.2f} vs random-matrix edge {mp:.2f}")
    # lead-lag: corr(base i change at t, base j change at t+k)
    Z = (R - R.mean(0)) / R.std(0)
    for k in (1, 2, 5):
        L = Z[:-k].T @ Z[k:] / (len(Z) - k); np.fill_diagonal(L, np.nan); v = L[np.isfinite(L)]
        print(f"lead-lag {k} tick(s): mean {v.mean():+.4f}, sd {v.std():.4f} (noise {1 / np.sqrt(len(Z)):.4f}), max |.| {np.abs(v).max():.3f}")
    a = np.abs(Z); vc = np.array([np.corrcoef(a[1:, j], a[:-1, j])[0, 1] for j in range(NB)])
    vc10 = np.array([np.corrcoef(a[10:, j], a[:-10, j])[0, 1] for j in range(NB)])
    print(f"volatility clustering: corr(|r_t|, |r_t-1|) {q(vc)}; lag 10 {q(vc10)}")
    mr = np.array([np.polyfit(np.log(B[:-1, j]), np.diff(np.log(B[:, j])), 1)[0] for j in range(NB)])
    print(f"level mean reversion (slope of next log change on log level): {q(mr)}; implied half-life where < 0: "
          f"median {np.median(np.log(2) / -mr[mr < 0]):,.0f} ticks")
    tot = np.log(B[-1] / B[0]); print(f"total drift over the history (log): {q(tot)}; |drift|/(tick sd*sqrt(T)) {q(np.abs(tot) / (LR.std(0) * np.sqrt(T)))}")
    # drift sign persistence across halves
    d1 = B[T // 2] - B[0]; d2 = B[-1] - B[T // 2]
    print(f"drift sign same in both halves: {np.mean(np.sign(d1) == np.sign(d2)):.0%} of bases (50% = no persistence)")


def gaps():
    print("== GAPS")
    fair = X[:, :NB] @ W.T + C; G = (fair - X)[:, NB:]
    e = (X - (X @ A.T + C0))[:, NB:]
    for name, Z in (("local residual e", e), ("total gap G", G)):
        for h, sl in HALVES.items():
            z = Z[sl]; phi = ar1(z); sd = z.std(0); mu = z.mean(0)
            kurt = ((z - mu) ** 4).mean(0) / sd ** 4 - 3
            print(f"[{h}] {name:<16} phi {q(phi)} | sd {q(sd)} | mean/sd {q(mu / sd)} | excess kurt {q(kurt)}")
    # does e follow AR(1) exactly? AR(2) coefficient and residual autocorr
    b2 = []
    for j in range(e.shape[1]):
        z = e[:, j]; M = np.column_stack([z[1:-1], z[:-2]]); b2.append(np.linalg.lstsq(M, z[2:], rcond=None)[0])
    b2 = np.array(b2); print(f"AR(2) fit of e: a1 {q(b2[:, 0])}, a2 {q(b2[:, 1])} (a2 ~ 0 means AR(1) is the full story)")
    # phi vs depth, sd vs price, sd vs fan-in
    phi = ar1(e); sd = e.std(0); d = depth[NB:]
    print("phi of e by depth: " + ", ".join(f"d{k} {np.median(phi[d == k]):.3f}" for k in sorted(set(d))))
    print(f"sd of e: corr with price level {np.corrcoef(sd, X[0, NB:])[0, 1]:+.3f}, with gross loading {np.corrcoef(sd, np.abs(W[NB:]).sum(1))[0, 1]:+.3f}, "
          f"with own tick sd of the fair value {np.corrcoef(sd, np.diff(fair[:, NB:], axis=0).std(0))[0, 1]:+.3f}")
    print(f"sd of G / sd of e: {q(G.std(0) / sd)} (>1: parents' residuals add up through the tree)")
    # cross-correlation of residual innovations and of residual levels
    u = e[1:] - phi * e[:-1]; cu = np.corrcoef(u.T)[np.triu_indices(e.shape[1], 1)]
    cl = np.corrcoef(e.T)[np.triu_indices(e.shape[1], 1)]
    print(f"cross-corr of residual innovations: mean {cu.mean():+.4f}, sd {cu.std():.4f} (noise {1 / np.sqrt(len(u)):.4f}), max |.| {np.abs(cu).max():.3f}")
    print(f"cross-corr of residual levels: mean {cl.mean():+.4f}, sd {cl.std():.4f} (AR(1) at phi .93 inflates noise ~5x)")
    # parent-child: is a child's residual related to its parents' residuals?
    pc = []
    for i in range(NB, N):
        for p in np.nonzero(A[i])[0]:
            if p >= NB: pc.append(np.corrcoef(u[:, i - NB], u[:, p - NB])[0, 1])
    print(f"parent-child innovation corr (formula parents only, {len(pc)} links): mean {np.mean(pc):+.4f}, {q(pc)}")
    # lead-lag between exchange price change and fair change
    dX = np.diff(X[:, NB:], axis=0); dF = np.diff(fair[:, NB:], axis=0)
    for k in (0, 1, 2, 5):
        c = [np.corrcoef(dF[:len(dF) - k, j], dX[k:, j])[0, 1] for j in range(dX.shape[1])]
        print(f"corr(fair change at t, price change at t+{k}): {q(c)}")
    beta = [np.polyfit(dF[:, j], dX[:, j], 1)[0] for j in range(dX.shape[1])]
    print(f"beta of price change on fair change (same tick): {q(beta)} (1 = price follows the formula one-for-one)")
    # gap change vs base moves: does the gap open when bases move?
    gb = [np.corrcoef(np.abs(np.diff(G[:, j])), np.abs(dF[:, j]))[0, 1] for j in range(G.shape[1])]
    print(f"corr(|gap change|, |fair change|): {q(gb)}")
    # predictability of the gap's next change from the gap (the tradeable edge)
    for h in (1, 5, 10, 20):
        y = G[h:] - G[:-h]; x = G[:-h]
        c = np.array([np.corrcoef(x[:, j], y[:, j])[0, 1] for j in range(G.shape[1])])
        print(f"corr(G_t, G_t+{h} - G_t): {q(c)}  (theory -sqrt((1-phi^h)/2): {-np.sqrt((1 - .933 ** h) / 2):+.3f})")


def returns():
    print("== RETURNS")
    dX = np.diff(X, axis=0); dB = dX[:, :NB]
    pred = dB @ W.T
    r2 = 1 - ((dX - pred) ** 2).sum(0) / ((dX - dX.mean(0)) ** 2).sum(0)
    print(f"share of each formula product's tick change explained by its base legs (W): {q(r2[NB:])}")
    for k in (10, 50, 100):
        dk = X[k:] - X[:-k]; pk = dk[:, :NB] @ W.T
        r2k = 1 - ((dk - pk) ** 2).sum(0) / ((dk - dk.mean(0)) ** 2).sum(0)
        print(f"  over {k} ticks: {q(r2k[NB:])}")
    cm = np.corrcoef(dX[:, NB:].T)[np.triu_indices(N - NB, 1)]
    print(f"cross-corr of formula products' tick changes: mean {cm.mean():+.3f}, {q(cm)} (shared base legs)")
    rs = dX[:, NB:] - pred[:, NB:]; cr = np.corrcoef(rs.T)[np.triu_indices(N - NB, 1)]
    print(f"after removing the base legs: mean {cr.mean():+.4f}, {q(cr)}")
    # how correlated are products in price-change space by depth of the deepest one
    Wn = W[NB:] / np.linalg.norm(W[NB:], axis=1, keepdims=True); sim = Wn @ Wn.T
    print(f"cosine similarity of base loadings between formula products: {q(sim[np.triu_indices(N - NB, 1)])}")


def customers():
    print("== CUSTOMERS")
    rf = list(csv.DictReader(open(ROOT / "r5" / "r5_rfqs.csv")))
    n_iv = max(int(r["interval_id"]) for r in rf)
    print(f"{len(rf)} RFQs, {n_iv} intervals ({len(rf) / n_iv:.0f} per interval); price rows per interval {T / n_iv:.1f}")
    by = collections.defaultdict(list)
    for r in rf: by[r["customer_id"]].append(r)
    fair = X[:, :NB] @ W.T + C; G = fair - X
    sdtick = np.diff(X, axis=0).std(0) + 1e-9
    print(f"{'id':<6}{'share':>6}{'buy%':>6}{'size':>6}{'base%':>6}{'repeat%':>8}" + "".join(f"{'mk' + str(h):>8}" for h in (1, 10, 50, 100)) +
          f"{'t50':>6}{'basemk50':>9}{'side=gap':>9}{'h1/h2 mk50':>14}")
    rows = []
    for c, L in sorted(by.items()):
        side = np.array([1 if r["side"] == "BUY" else -1 for r in L]); j = np.array([IDX[r["product_id"]] for r in L])
        t0 = np.array([(int(r["interval_id"]) - 1) * 10 for r in L]); q_ = np.array([float(r["quantity"]) for r in L])
        mk = {}
        for h in (1, 10, 50, 100):
            ok = t0 + h < T; mk[h] = side[ok] * (X[t0[ok] + h, j[ok]] - X[t0[ok], j[ok]]) / sdtick[j[ok]]
        ok = t0 + 50 < T
        bm = side[ok] * ((X[t0[ok] + 50, :NB] - X[t0[ok], :NB]) * W[j[ok]]).sum(1) / (np.abs(W[j[ok]]) * sdtick[:NB]).sum(1)
        ok0 = (t0 < T) & (j >= NB); sg = np.mean(side[ok0] == np.sign(G[t0[ok0], j[ok0]]))
        half = t0[t0 + 50 < T] < T // 2; m50 = mk[50]
        rep = np.mean([L[k]["product_id"] == L[k - 1]["product_id"] for k in range(1, len(L))])
        t50 = m50.mean() / (m50.std() / np.sqrt(len(m50)))
        rows.append((c, t50))
        print(f"{c:<6}{len(L) / len(rf):>6.1%}{np.mean(side > 0):>6.0%}{q_.mean():>6.1f}{np.mean(j < NB):>6.0%}{rep:>8.1%}" +
              "".join(f"{mk[h].mean():>+8.3f}" for h in (1, 10, 50, 100)) + f"{t50:>+6.1f}{bm.mean():>+9.3f}{sg:>9.1%}"
              f"{m50[half].mean():>+7.3f}/{m50[~half].mean():+.3f}")
    # sides within an interval: are customers' sides correlated (herding)?
    iv = collections.defaultdict(list)
    for r in rf: iv[int(r["interval_id"])].append(1 if r["side"] == "BUY" else -1)
    net = np.array([np.sum(v) for v in iv.values()]); n_ = np.array([len(v) for v in iv.values()])
    print(f"net buy count per interval: sd {net.std():.2f} vs independent-sides sd {np.sqrt(n_.mean()):.2f} (equal = no herding)")
    # product frequency vs uniform
    cnt = collections.Counter(r["product_id"] for r in rf); f = np.array([cnt.get(k, 0) for k in IDS])
    print(f"RFQs per product: mean {f.mean():.0f}, sd {f.std():.1f} (Poisson sd {np.sqrt(f.mean()):.1f}); bases get {f[:NB].sum() / f.sum():.0%} "
          f"(their share of products {NB / N:.0%}); corr(count, price level) {np.corrcoef(f, X[0])[0, 1]:+.3f}")
    sizes = collections.Counter(r["quantity"] for r in rf); print(f"sizes {dict(sizes)}")
    # does aggregate net flow per base (through W) predict the base move?
    imp = np.zeros((n_iv, NB))
    for r in rf:
        imp[int(r["interval_id"]) - 1] += (1 if r["side"] == "BUY" else -1) * float(r["quantity"]) * W[IDX[r["product_id"]]]
    mv = np.array([X[min(T - 1, (k + 1) * 10 + 40), :NB] - X[min(T - 1, k * 10), :NB] for k in range(n_iv)])
    ok = np.arange(n_iv) * 10 + 50 < T
    print(f"corr(interval's net customer flow on a base, base move over the next 50 ticks), all customers: "
          f"{np.corrcoef(imp[ok].ravel(), mv[ok].ravel())[0, 1]:+.4f} (noise {1 / np.sqrt(ok.sum() * NB):.4f})")


def intraday():
    print("== INTRADAY (tick position inside the interval)")
    pos = np.array([int(r["price_version"]) - 1 for r in ROWS]) % 10
    dX = np.diff(X, axis=0); p = pos[1:]
    sd = dX.std(0)
    v = [np.mean((dX[p == k] / sd) ** 2) for k in range(10)]
    print("variance of tick change by position (1 = average): " + " ".join(f"{k}:{x:.2f}" for k, x in enumerate(v)))
    fair = X[:, :NB] @ W.T + C; G = ((fair - X) / (fair - X).std(0).clip(1e-9))[:, NB:]
    print("mean |gap| (sd units) by position: " + " ".join(f"{k}:{np.abs(G[pos == k]).mean():.3f}" for k in range(10)))
    rb = dX[:, :NB] / sd[:NB]
    print("mean base tick change by position (drift inside an interval): " + " ".join(f"{k}:{rb[p == k].mean():+.3f}" for k in range(10)))
    first = pos == 0
    print(f"rows {T}, rows at position 0: {first.sum()}; time step {float(ROWS[1]['time_s']) - float(ROWS[0]['time_s'])} s")


SECTIONS = {"graph": graph, "bases": bases, "gaps": gaps, "returns": returns, "customers": customers, "intraday": intraday}

if __name__ == "__main__":
    for s in (sys.argv[1:] or ["all"]):
        for k, f in SECTIONS.items():
            if s in (k, "all"):
                f(); print()

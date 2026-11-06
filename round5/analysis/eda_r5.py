"""Exploratory analysis of the Round 5 kit (r5/). Also runs on r4/ to validate the customer test.

    python round5/analysis/eda_r5.py            # R5
    python round5/analysis/eda_r5.py --round 4  # same report on R4 (customer types known there)
"""
import argparse, csv, re
import numpy as np, pandas as pd

TPI = 10  # ticks per interval


def parse_rules(path):
    rules, base = {}, []
    for r in csv.DictReader(open(path)):
        s = r['settlement'].strip()
        if s == 'LAST_PRICE':
            base.append(r['product']); continue
        lo = hi = 0.0
        m = re.search(r'rand\(\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*\)', s)
        if m:
            lo, hi = float(m.group(1)), float(m.group(2)); s = s.replace(m.group(0), '0')
        terms, const = {}, 0.0
        for tok in re.findall(r'[+-]?\s*[^+-]+', s.replace(' ', '')):
            tok = tok.strip()
            if not tok: continue
            mm = re.fullmatch(r'([+-]?)(?:([\d.]+)\*)?(P\d{3})', tok)
            if mm:
                w = float(mm.group(2) or 1) * (-1 if mm.group(1) == '-' else 1)
                terms[mm.group(3)] = terms.get(mm.group(3), 0) + w
            else:
                const += float(tok)
        rules[r['product']] = dict(terms=terms, const=const, lo=lo, hi=hi)
    return rules, base


def resolve(rules, base):
    cache, depth = {}, {}
    def go(p):
        if p in cache: return cache[p]
        if p in base:
            cache[p] = ({p: 1.0}, 0.0, 0.0); depth[p] = 0; return cache[p]
        r = rules[p]; legs = {}; c = r['const'] + (r['lo'] + r['hi']) / 2; v = (r['hi'] - r['lo']) ** 2 / 12; d = 0
        for q, w in r['terms'].items():
            lq, cq, vq = go(q); d = max(d, depth[q] + 1)
            for k, x in lq.items(): legs[k] = legs.get(k, 0) + w * x
            c += w * cq; v += w * w * vq
        cache[p] = (legs, c, v); depth[p] = d; return cache[p]
    for p in rules: go(p)
    return cache, depth


def section(t):
    print('\n' + '=' * 100 + '\n' + t + '\n' + '=' * 100)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--round', type=int, default=5); a = ap.parse_args()
    k = a.round; root = f'r{k}/r{k}_'
    D = pd.read_csv(root + 'data.csv'); R = pd.read_csv(root + 'rfqs.csv')
    rules, base = parse_rules(root + 'settlement_rules.csv')
    res, depth = resolve(rules, base)
    prods = [c for c in D.columns if c.startswith('P')]
    X = D[prods].to_numpy(float); idx = {p: i for i, p in enumerate(prods)}
    import ast
    spec_src = open(f'r{k}/r{k}_exchange.py').read().split('PRODUCT_SPECS = ', 1)[1].split('\n}\n', 1)[0] + '\n}'
    S = pd.DataFrame(ast.literal_eval(spec_src)).T

    section('1. STRUCTURE')
    print(f'{len(prods)} products, {len(base)} LAST_PRICE (base), {len(rules)} formula; ticks {len(D)}, intervals {D["round"].max()}')
    nr = sum(1 for r in rules.values() if r['hi'] != r['lo'])
    print(f'formula products with rand(): {nr}; with constant: {sum(1 for r in rules.values() if r["const"])}')
    dd = pd.Series({p: depth[p] for p in rules}); print('dependency depth (1 = only base legs):', dd.value_counts().sort_index().to_dict())
    nl = pd.Series({p: len(res[p][0]) for p in rules}); print('resolved base legs per formula product: ', nl.describe()[['min', '50%', 'mean', 'max']].round(1).to_dict())
    use = pd.Series(0, index=base, dtype=float)
    for p in rules:
        for q in res[p][0]: use[q] += 1
    print('base products used by most formula products:', use.sort_values(ascending=False).head(8).astype(int).to_dict())
    print('base products used by none:', [q for q in base if use[q] == 0])
    rsd = pd.Series({p: np.sqrt(res[p][2]) for p in rules if res[p][2] > 0}).sort_values(ascending=False)
    print('largest settlement uncertainty from rand() (sd, propagated):', rsd.head(10).round(1).to_dict())

    section('2. PRODUCT SPECS (limits / penalties / fees)')
    S['kind'] = ['base' if p in base else 'formula' for p in S.index]
    g = S.groupby(['kind', 'max_long']).agg(n=('fee_per_unit', 'size'), fee=('fee_per_unit', 'mean'),
                                           pen_min=('breach_penalty_per_unit', 'min'), pen_max=('breach_penalty_per_unit', 'max'))
    print(g.round(2)); print('tick sizes', S.tick_size.unique(), 'lot sizes', S.lot_size.unique(),
                             'interval/end ratio', (S.interval_max_long / S.max_long).unique())

    section('3. BASE PRICES')
    B = X[:, [idx[p] for p in base]]; dB = np.diff(B, axis=0)
    sd1 = dB.std(0); lvl = B.mean(0)
    vr10 = np.array([np.diff(B[::10, j]).var() / (10 * dB[:, j].var()) for j in range(len(base))])
    vr100 = np.array([(B[100:, j] - B[:-100, j]).var() / (100 * dB[:, j].var()) for j in range(len(base))])
    tot = B[-1] - B[0]; zt = tot / (sd1 * np.sqrt(len(dB)))
    ac1 = np.array([np.corrcoef(dB[1:, j], dB[:-1, j])[0, 1] for j in range(len(base))])
    tb = pd.DataFrame(dict(level=lvl, tick_sd=sd1, rel_sd_bp=1e4 * sd1 / lvl, ac1=ac1, VR10=vr10, VR100=vr100, move=tot, z_move=zt), index=base)
    print(tb.describe().round(3).T)
    print('\nper-product (first 10 and the strongest drifts):'); print(tb.head(10).round(3))
    print(tb.reindex(tb.z_move.abs().sort_values(ascending=False).index).head(8).round(3))
    # half-split drift persistence
    h = len(B) // 2; z1 = (B[h] - B[0]) / (sd1 * np.sqrt(h)); z2 = (B[-1] - B[h]) / (sd1 * np.sqrt(h))
    print(f'drift sign persistence 1st vs 2nd half: corr(z1,z2) = {np.corrcoef(z1, z2)[0,1]:.2f}; same sign {np.mean(np.sign(z1)==np.sign(z2)):.2f}')
    # per-interval (100-tick windows) momentum: does the last 100-tick move predict the next?
    m100 = B[100::100] - B[:-100:100]
    mm = np.corrcoef(m100[:-1].ravel(), m100[1:].ravel())[0, 1]
    print(f'100-tick move autocorrelation (pooled): {mm:.3f}  (R3-style trend would be clearly > 0)')
    C = np.corrcoef(dB.T); off = C[~np.eye(len(base), dtype=bool)]
    ev = np.linalg.eigvalsh(np.corrcoef((dB / sd1).T))[::-1]
    print(f'tick-return correlation between base products: mean {off.mean():.3f}, max {off.max():.3f}, min {off.min():.3f}; '
          f'top-3 PCA share {ev[:3].round(2)} of {len(base)}')
    # lead-lag
    L = np.corrcoef(np.hstack([dB[:-1], dB[1:]]).T)[:len(base), len(base):]
    np.fill_diagonal(L, 0); i, j = np.unravel_index(np.abs(L).argmax(), L.shape)
    print(f'largest lag-1 cross correlation {L[i,j]:.3f} ({base[i]} -> {base[j]})')
    # jumps
    zz = dB / sd1; print(f'kurtosis of tick returns: median {np.median(((zz-zz.mean(0))**4).mean(0)):.1f}; '
                         f'|move| > 5 sd: {(np.abs(zz) > 5).sum()} of {zz.size}')

    section('4. FORMULA PRODUCTS: exchange price vs resolved fair (rand at midpoint)')
    rows = []
    for p in rules:
        legs, c, v = res[p]
        fair = c + sum(w * X[:, idx[q]] for q, w in legs.items()); px = X[:, idx[p]]; gap = px - fair
        r = rules[p]; half = (r['hi'] - r['lo']) / 2
        ac = np.corrcoef(gap[1:], gap[:-1])[0, 1]
        hl = np.log(0.5) / np.log(ac) if 0 < ac < 1 else np.nan
        rows.append(dict(p=p, price=px.mean(), gap_mean=gap.mean(), gap_sd=gap.std(), ac1=ac, half_life=hl, rand_halfwidth_direct=half,
                         rand_sd_total=np.sqrt(v), depth=depth[p], fee=S.loc[p, 'fee_per_unit'], lim=S.loc[p, 'max_long'],
                         gap_vs_fee=gap.std() / S.loc[p, 'fee_per_unit'], px_tick_sd=np.diff(px).std(), fair_tick_sd=np.diff(fair).std()))
    G = pd.DataFrame(rows).set_index('p')
    print(G.describe().round(3).T)
    print('\ngap mean vs rand: |gap_mean| <= propagated rand sd for', (G.gap_mean.abs() <= G.rand_sd_total + 0.05).mean().round(2), 'of products')
    big = G.reindex(G.gap_mean.abs().sort_values(ascending=False).index).head(12)
    print('largest persistent gaps (exchange - fair):'); print(big[['price', 'gap_mean', 'gap_sd', 'rand_sd_total', 'half_life', 'depth']].round(2))
    print('\ngap sd by depth:'); print(G.groupby('depth')[['gap_sd', 'ac1', 'half_life', 'gap_vs_fee']].median().round(3))
    # is the exchange price of a formula product just fair + AR(1) noise, or does it also lead/lag fair?
    lead = []
    for p in rules:
        legs, c, v = res[p]; fair = c + sum(w * X[:, idx[q]] for q, w in legs.items())
        df, dp = np.diff(fair), np.diff(X[:, idx[p]])
        lead.append((np.corrcoef(dp[1:], df[:-1])[0, 1], np.corrcoef(df[1:], dp[:-1])[0, 1], np.corrcoef(dp, df)[0, 1]))
    lead = np.array(lead)
    print(f'\ncorr(d_price, d_fair) same tick {np.nanmedian(lead[:,2]):.3f}; d_fair(t-1)->d_price(t) {np.nanmedian(lead[:,0]):.3f}; '
          f'd_price(t-1)->d_fair(t) {np.nanmedian(lead[:,1]):.3f}  (medians)')

    section('5. RFQ FLOW')
    print(f'{len(R)} RFQs, {R.interval_id.nunique()} intervals, {R.groupby("interval_id").size().iloc[0]} per interval; sizes {R.quantity.value_counts().sort_index().to_dict()}')
    R['kind'] = np.where(R.product_id.isin(base), 'base', 'formula')
    R['px'] = [X[(i - 1) * TPI, idx[p]] for i, p in zip(R.interval_id, R.product_id)]
    R['notional'] = R.px * R.quantity
    print('share of RFQs on base products', (R.kind == 'base').mean().round(3), '(base are', round(len(base) / len(prods), 3), 'of products)')
    print('notional per interval: mean', R.groupby('interval_id').notional.sum().mean().round(0), '; by kind', R.groupby('kind').notional.sum().div(R.notional.sum()).round(3).to_dict())
    pc = R.product_id.value_counts(); print('RFQs per product: min', pc.min(), 'median', pc.median(), 'max', pc.max(), 'top', pc.head(5).to_dict())
    cs = R.groupby('customer_id').agg(n=('order_id', 'size'), buy=('side', lambda s: (s == 'BUY').mean()), qty=('quantity', 'mean'),
                                      base_share=('kind', lambda s: (s == 'base').mean()), notional=('notional', 'sum'), n_prod=('product_id', 'nunique'))
    print(cs.round(3))
    # per-customer per-interval: do customers repeat product/side within a session?
    R['sgn'] = np.where(R.side == 'BUY', 1, -1)
    rep = R.sort_values(['customer_id', 'product_id', 'interval_id']).groupby(['customer_id', 'product_id']).sgn.apply(lambda s: (s.values[1:] == s.values[:-1]).mean() if len(s) > 1 else np.nan)
    print('P(same side as the customer\'s previous RFQ on the same product), by customer:', rep.groupby(level=0).mean().round(2).to_dict())
    imb = (R.sgn * R.quantity).groupby(R.interval_id).sum().to_numpy(); print(f'net signed units per interval: sd {imb.std():.1f}, ac1 {np.corrcoef(imb[1:], imb[:-1])[0, 1]:.3f}')

    section('6. CUSTOMER INFORMATIVENESS (signed price move after the RFQ, in product tick-sd units)')
    tsd = np.diff(X, axis=0).std(0)
    t0 = ((R.interval_id - 1) * TPI).to_numpy(); j = R.product_id.map(idx).to_numpy(); s = R.sgn.to_numpy()
    out = {}
    for hz in (1, 5, 10, 20, 50, 100):
        ok = t0 + hz < len(X)
        mv = np.full(len(R), np.nan); mv[ok] = s[ok] * (X[t0[ok] + hz, j[ok]] - X[t0[ok], j[ok]]) / (tsd[j[ok]] * np.sqrt(hz))
        R[f'm{hz}'] = mv
    # also look at the move during the interval BEFORE (the customer could be reacting to past moves)
    okb = t0 - 10 >= 0; mb = np.full(len(R), np.nan); mb[okb] = s[okb] * (X[t0[okb], j[okb]] - X[t0[okb] - 10, j[okb]]) / (tsd[j[okb]] * np.sqrt(10)); R['prev10'] = mb
    cols = ['prev10'] + [f'm{h}' for h in (1, 5, 10, 20, 50, 100)]
    agg = R.groupby('customer_id')[cols].agg(['mean', 'count', 'std'])
    T = pd.DataFrame({c: agg[(c, 'mean')] / (agg[(c, 'std')] / np.sqrt(agg[(c, 'count')])) for c in cols})
    M = pd.DataFrame({c: agg[(c, 'mean')] for c in cols})
    print('mean z (>0: price moved the customer\'s way = smart):'); print(M.round(3))
    print('\nt-stats:'); print(T.round(1))
    if k == 4:
        import importlib.util
        sp = importlib.util.spec_from_file_location('p4', 'r4/r4_participant.py'); mod = importlib.util.module_from_spec(sp)
        import sys; sys.path.insert(0, '.'); sp.loader.exec_module(mod)
        print('\nR4 given types:', mod.CUSTOMER_TYPES)
    # absolute price units: what does a smart/dumb customer cost per unit at h=10?
    R['abs10'] = R.sgn * np.array([X[min(a + 10, len(X) - 1), b] - X[a, b] for a, b in zip(t0, j)])
    print('\nmean signed move after 10 ticks in price units per customer, base vs formula:')
    print(R.pivot_table(index='customer_id', columns='kind', values='abs10', aggfunc='mean').round(3))
    # stability: split halves
    h1 = R[R.interval_id <= 150].groupby('customer_id').m10.mean(); h2 = R[R.interval_id > 150].groupby('customer_id').m10.mean()
    print(f'\nhalf-split stability of per-customer m10: corr {np.corrcoef(h1, h2)[0,1]:.2f}'); print(pd.DataFrame(dict(first=h1, second=h2)).round(3).T)
    # does the move happen in the product's own price only, or in its base legs (fair) too?
    fairmv = []
    for (a, b, sg, p) in zip(t0, j, s, R.product_id):
        if p in base or a + 10 >= len(X): fairmv.append(np.nan); continue
        legs, c, v = res[p]
        f0 = sum(w * X[a, idx[q]] for q, w in legs.items()); f1 = sum(w * X[a + 10, idx[q]] for q, w in legs.items())
        fairmv.append(sg * (f1 - f0))
    R['fair10'] = fairmv
    print('\nformula RFQs: signed move after 10 ticks of own price vs of resolved fair (price units):')
    print(R[R.kind == 'formula'].groupby('customer_id')[['abs10', 'fair10']].mean().round(3).T)


if __name__ == '__main__':
    pd.set_option('display.width', 250); pd.set_option('display.max_columns', 30)
    main()

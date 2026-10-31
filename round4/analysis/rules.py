"""Resolve r4_settlement_rules.csv to P001-P030 legs (rand() -> mean) and measure exchange gaps vs formula."""
import csv, re, numpy as np, json

def parse_rules(path='r4/r4_settlement_rules.csv'):
    rules = {}
    for r in csv.DictReader(open(path)):
        s = r['settlement'].strip()
        if s == 'LAST_PRICE':
            continue
        terms = {}; const = 0.0; rnd = 0.0; rvar = 0.0
        m = re.search(r'rand\(\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*\)', s)
        if m:
            lo, hi = float(m.group(1)), float(m.group(2)); rnd = (lo + hi) / 2; rvar = (hi - lo) ** 2 / 12
            s = s.replace(m.group(0), '0')
        for sign, num, prod in re.findall(r'([+-]?)\s*([\d.]+)\s*\*\s*(P\d{3})', s):
            terms[prod] = terms.get(prod, 0) + (-1 if sign == '-' else 1) * float(num)
        s2 = re.sub(r'[+-]?\s*[\d.]+\s*\*\s*P\d{3}', ' ', s)
        for sign, prod in re.findall(r'([+-]?)\s*(P\d{3})', s2):
            terms[prod] = terms.get(prod, 0) + (-1 if sign == '-' else 1)
        s3 = re.sub(r'[+-]?\s*P\d{3}', ' ', s2)
        for tok in re.findall(r'[+-]?\s*[\d.]+', s3):
            const += float(tok.replace(' ', ''))
        rules[r['product']] = (terms, const + rnd, rvar)
    return rules

def resolve(rules):
    """-> {product: (legs{P001-30: w}, const, var)} fully resolved to base products."""
    cache = {}
    def go(p):
        if p in cache: return cache[p]
        if int(p[1:]) <= 30: cache[p] = ({p: 1.0}, 0.0, 0.0); return cache[p]
        t, c, v = rules[p]; legs = {}
        for q, w in t.items():
            lq, cq, vq = go(q)
            for k, x in lq.items(): legs[k] = legs.get(k, 0) + w * x
            c += w * cq; v += w * w * vq
        cache[p] = (legs, c, v); return cache[p]
    for p in rules: go(p)
    return cache

if __name__ == '__main__':
    rules = parse_rules(); R = resolve(rules)
    rows = list(csv.DictReader(open('r4/r4_data.csv')))
    P = [f"P{i:03d}" for i in range(1, 201)]
    X = np.array([[float(r[p]) for p in P] for r in rows]); idx = {p: i for i, p in enumerate(P)}
    print("formula products", len(rules), "max legs", max(len(R[p][0]) for p in rules))
    res = []
    for p in sorted(rules):
        legs, c, v = R[p]
        fair = c + sum(w * X[:, idx[k]] for k, w in legs.items())
        gap = X[:, idx[p]] - fair
        # exch price drift vs fair: gap mean, sd, autocorr(1), half-life proxy
        ac = np.corrcoef(gap[1:], gap[:-1])[0, 1]
        res.append((p, gap.mean(), gap.std(), ac, np.sqrt(v), X[:, idx[p]].mean()))
    print("p  gapmean gapsd ac1 randsd price")
    for r in res[::7]: print("%s %8.3f %7.3f %.3f %6.2f %8.1f" % r)
    g = np.array([[r[1], r[2], r[3], r[4]] for r in res])
    print("mean|gapmean| %.3f med gapsd %.3f med ac1 %.3f" % (np.abs(g[:, 0]).mean(), np.median(g[:, 1]), np.median(g[:, 2])))
    json.dump({p: [R[p][0], R[p][1], R[p][2]] for p in R}, open('round4/analysis/resolved_rules.json', 'w'))

"""Parse a round's settlement rules and resolve every product to its LAST_PRICE (base) legs.

resolve() -> {product: (legs {base: weight}, const (rand at its mean), rand_var)}. Works for any round (R4: 30 bases, R5: 50).
"""
import csv
import re

RAND = re.compile(r'rand\(\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*\)')


def parse_rules(path='r5/r5_settlement_rules.csv'):
    """-> (bases [ids settling at LAST_PRICE], rules {product: (terms {product: w}, const incl. rand mean, rand var)})."""
    bases, rules = [], {}
    for r in csv.DictReader(open(path)):
        p, s = r['product'], r['settlement'].strip()
        if s == 'LAST_PRICE':
            bases.append(p)
            continue
        terms, const, rmean, rvar = {}, 0.0, 0.0, 0.0
        for m in RAND.finditer(s):
            lo, hi = float(m.group(1)), float(m.group(2))
            rmean += (lo + hi) / 2
            rvar += (hi - lo) ** 2 / 12
        s = RAND.sub('0', s)
        for sign, num, prod in re.findall(r'([+-]?)\s*([\d.]+)\s*\*\s*(P\d{3})', s):
            terms[prod] = terms.get(prod, 0) + (-1 if sign == '-' else 1) * float(num)
        s2 = re.sub(r'[+-]?\s*[\d.]+\s*\*\s*P\d{3}', ' ', s)
        for sign, prod in re.findall(r'([+-]?)\s*(P\d{3})', s2):
            terms[prod] = terms.get(prod, 0) + (-1 if sign == '-' else 1)
        s3 = re.sub(r'[+-]?\s*P\d{3}', ' ', s2)
        for tok in re.findall(r'[+-]?\s*[\d.]+', s3):
            const += float(tok.replace(' ', ''))
        rules[p] = (terms, const + rmean, rvar)
    return bases, rules


def resolve(bases, rules):
    cache = {b: ({b: 1.0}, 0.0, 0.0) for b in bases}

    def go(p):
        if p in cache:
            return cache[p]
        t, c, v = rules[p]
        legs = {}
        for q, w in t.items():
            lq, cq, vq = go(q)
            for k, x in lq.items():
                legs[k] = legs.get(k, 0) + w * x
            c += w * cq
            v += w * w * vq
        cache[p] = (legs, c, v)
        return cache[p]

    for p in rules:
        go(p)
    return cache


def check_against_csv(rule_path, data_path):
    """Sanity: row 0 of the history should equal the formula with rand at its mean (R4 behaviour)."""
    import numpy as np
    bases, rules = parse_rules(rule_path)
    R = resolve(bases, rules)
    rows = list(csv.DictReader(open(data_path)))
    r0 = rows[0]
    err = [abs(float(r0[p]) - (R[p][1] + sum(w * float(r0[k]) for k, w in R[p][0].items()))) for p in rules]
    return len(bases), len(rules), float(np.max(err)), float(np.median(err))


if __name__ == '__main__':
    print("R4", check_against_csv('r4/r4_settlement_rules.csv', 'r4/r4_data.csv'))
    print("R5", check_against_csv('r5/r5_settlement_rules.csv', 'r5/r5_data.csv'))

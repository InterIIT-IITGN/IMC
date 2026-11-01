"""Rewrite the data block (between BEGIN-DATA / END-DATA) of a bot file with the resolved R4 rules and base vols."""
import csv, json, sys, numpy as np
sys.path.insert(0, 'round4/analysis')
from rules import parse_rules, resolve

def block():
    R = resolve(parse_rules())
    rows = list(csv.DictReader(open('r4/r4_data.csv')))
    B = np.array([[float(r[f"P{i:03d}"]) for i in range(1, 31)] for r in rows[:1801]])   # train rows 0-1800 only
    sig = np.diff(np.log(B), axis=0).std(0)
    legs = {}
    for p, (l, c, v) in sorted(R.items()):
        if int(p[1:]) > 30:
            legs[p] = (round(c, 4), [(int(k[1:]) - 1, round(w, 4)) for k, w in sorted(l.items()) if abs(w) > 1e-9])
    s = "SIG = %r\nRULES = {\n" % ([round(float(x), 6) for x in sig],)
    for p, (c, l) in legs.items():
        s += "    %r: (%r, %r),\n" % (p, c, tuple(l))
    return s + "}\n"

if __name__ == '__main__':
    path = sys.argv[1]; t = open(path).read()
    a = t.index('# BEGIN-DATA\n') + len('# BEGIN-DATA\n'); b = t.index('# END-DATA')
    open(path, 'w').write(t[:a] + block() + t[b:])

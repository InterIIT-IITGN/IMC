"""Pooled paired differences sz_c4s - raj_v3 over fields F, G, H (and E with sz_c4, no own budget). Diagnostic summary."""
import glob, json, math, sys
pairs = [("out/bt9_f", "sz_c4s"), ("out/bt9_g", "sz_c4s"), ("out/bt9_h", "sz_c4s"), ("out/bt9_e", "sz_c4")]
def st(x):
    n = len(x); m = sum(x) / n; se = math.sqrt(sum((v - m) ** 2 for v in x) / (n - 1) / n); return m, se, m / se
for use in (pairs[:3], pairs):
    D = {"pnl": [], "customer_trades": [], "customer_notional": []}; rank = []
    for d, v in use:
        for f in sorted(glob.glob(d + "/s*/summary.json")):
            j = json.load(open(f))
            if j.get("status") != "completed": continue
            s = j["dealers"]
            for k in D: D[k].append(float(s[v][k]) - float(s["raj_v3"][k]))
    print("fields", [u[0][-1] for u in use], "n", len(D["pnl"]))
    for k, x in D.items():
        m, se, t = st(x); print(f"  d{k}: {m:+,.0f} se {se:,.0f} t {t:+.1f}  ahead {sum(v > 0 for v in x)}/{len(x)}")

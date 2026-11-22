"""Paired comparison of the `ours` slot across arena8 bench files (same field, gen, seeds -> same sessions).

    python -m round8.pair8 round8/results/b1_ports.json round8/results/b2.json --base b1:harsh_v2

Variants are named FILE_STEM:variant; --base picks the reference (prefix match on the stem is enough).
Prints PnL / fills / notional per variant, the paired PnL difference (se, share of sessions ahead) and impact.
"""
import argparse, json
from pathlib import Path
import numpy as np


def load(files):
    out = {}
    for f in files:
        d = json.loads(Path(f).read_text())
        stem = Path(f).stem
        args = d.get("args", {})
        key = (args.get("field"), args.get("gen"), args.get("intervals"), json.dumps(d.get("opts", {}), sort_keys=True))
        for v, ps in d["per_session"].items():
            out[f"{stem}:{v}"] = (key, {int(s): x["ours"] for s, x in ps.items()})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+"); ap.add_argument("--base", required=True)
    a = ap.parse_args()
    V = load(a.files)
    base = [k for k in V if k.startswith(a.base) or k.split(":", 1)[0].startswith(a.base.split(":")[0]) and k.endswith(":" + a.base.split(":")[-1])]
    assert base, ("base not found", a.base, list(V))
    bk = base[0]; bkey, B = V[bk]
    print(f"base {bk}  setting {bkey}")
    print(f"{'variant':34s} {'n':>3s} {'pnl':>9s} {'diff':>8s} {'se':>6s} {'ahead':>5s} {'fills':>6s} {'dfill':>6s} {'notional':>8s} {'impact':>8s} {'pen':>5s} {'brch':>4s}")
    for k, (key, R) in V.items():
        if key != bkey:
            print(f"{k:34s} (different setting {key}, skipped)")
            continue
        seeds = sorted(set(R) & set(B))
        p = np.array([R[s]["pnl"] for s in seeds]); pb = np.array([B[s]["pnl"] for s in seeds])
        d = p - pb
        f = np.array([R[s]["n_fill"] for s in seeds]); fb = np.array([B[s]["n_fill"] for s in seeds])
        nt = np.mean([R[s]["notional"] for s in seeds]); imp = np.mean([R[s]["impact_cost"] for s in seeds])
        pen = np.mean([R[s]["pen_int"] + R[s]["pen_end"] + R[s]["pen_mr"] for s in seeds]); br = np.mean([R[s]["breaches"] for s in seeds])
        se = d.std(ddof=1) / np.sqrt(len(d)) if len(d) > 1 else 0.0
        print(f"{k:34s} {len(seeds):3d} {p.mean():9.0f} {d.mean():+8.0f} {se:6.0f} {(d > 0).mean():5.2f} {f.mean():6.0f} {(f - fb).mean():+6.0f} "
              f"{nt / 1e6:7.2f}M {imp:8.0f} {pen:5.0f} {br:4.1f}")


if __name__ == "__main__":
    main()

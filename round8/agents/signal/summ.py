"""Per-variant breakdown of the `ours` slot in arena8 bench files, paired against a base variant (same seeds).

    .venv-r4/bin/python round8/agents/signal/summ.py round8/agents/signal/unf.json [--base base]
Several files can be given; variants are keyed FILE_STEM:variant and only compared within one file.
"""
import argparse, json
from pathlib import Path
import numpy as np

KEYS = ("pnl", "edge_fair", "inventory_pnl", "fees", "impact_cost", "n_fill", "notional", "ex_units")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+"); ap.add_argument("--base", default="base")
    a = ap.parse_args()
    for f in a.files:
        p = Path(f)
        if not p.exists():
            p = Path(f + ".partial.json")
        d = json.loads(p.read_text())
        per = d["per_session"] if "per_session" in d else {v: x["res"] for v, x in d.items()}
        B = per.get(a.base)
        print(f"== {p.name}  opts {json.dumps(d.get('opts', {}))}")
        print(f"{'variant':12s} {'n':>2s} " + " ".join(f"{k[:9]:>9s}" for k in KEYS) + f" {'dPnL':>8s} {'se':>6s} {'ahead':>5s} {'neg':>4s}")
        for v, R in per.items():
            seeds = sorted(R, key=int)
            m = {k: np.mean([R[s]["ours"][k] for s in seeds]) for k in KEYS}
            line = f"{v:12s} {len(seeds):2d} " + " ".join(
                f"{m[k] / 1e6:8.2f}M" if k == "notional" else f"{m[k]:9.0f}" for k in KEYS)
            if B is not None and v != a.base:
                ss = sorted(set(R) & set(B), key=int)
                dd = np.array([R[s]["ours"]["pnl"] - B[s]["ours"]["pnl"] for s in ss])
                se = dd.std(ddof=1) / np.sqrt(len(dd)) if len(dd) > 1 else float("nan")
                line += f" {dd.mean():+8.0f} {se:6.0f} {(dd > 0).mean():5.2f}"
            else:
                line += " " * 21
            line += f" {sum(R[s]['ours']['pnl'] < 0 for s in seeds):4d}"
            print(line)


if __name__ == "__main__":
    main()

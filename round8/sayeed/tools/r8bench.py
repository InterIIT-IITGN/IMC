"""R8 paired bench on Windows: one process per (variant, session), live-open semantics, then a paired table.

    python r8bench.py run NAME VARS.json GEN SEED0 NSESS INTERVALS MODE [FIELD]     MODE: bal | last | first | unf
    python r8bench.py cmp NAME [BASE]

VARS.json: {variant: [bot path relative to the repo, {params}]}.  Parts: round8/sayeed/tools/out/NAME/{variant}_{seed}.json
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

SP = Path(__file__).parent / "out"
ROOT = str(Path(__file__).resolve().parents[3])
SEATS = [5, 1, 19, 21, 23, 15, 11, 13, 7, 9, 17, 3, 12, 2, 20, 8, 16, 22, 4, 14, 10, 18, 6]
MAXPROC = 26


def run(name, vars_file, gen, seed0, nsess, n_int, mode, field="r6like"):
    V = json.loads(Path(vars_file).read_text())
    out = SP / name
    out.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, OPENBLAS_NUM_THREADS="1", PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    jobs = []
    for i in range(nsess):
        seed = seed0 + i
        if mode == "bal":
            opts = {"order_mode": "session", "seat_map": {str(seed): SEATS[i % len(SEATS)]}, "live_open": True}
        elif mode == "last":
            opts = {"order_mode": "fixed", "seat_of": "ours", "seat": 0, "live_open": True}
        elif mode == "first":
            opts = {"order_mode": "fixed", "seat_of": "ours", "seat": 1, "live_open": True}
        elif mode == "unf":
            opts = {"order_mode": "session", "seat_map": {str(seed): SEATS[i % len(SEATS)]}, "acc_mult": 0.0, "live_open": True}
        else:
            raise SystemExit("mode?")
        for v, spec in V.items():
            f = out / f"{v}_{seed}.json"
            if f.exists():
                continue
            cmd = [sys.executable, "-m", "round8.agents.impact.bench_x", "--workers", "1", "--quiet", "--field", field,
                   "--bench", json.dumps({v: spec}), "--gen", gen, "--sessions", "1", "--intervals", str(n_int),
                   "--seed", str(seed), "--opts", json.dumps(opts), "--out", str(f)]
            jobs.append((cmd, out / f"{v}_{seed}.log"))
    t0 = time.time()
    live = []
    while jobs or live:
        live = [p for p in live if p.poll() is None]
        while jobs and len(live) < MAXPROC:
            cmd, log = jobs.pop(0)
            live.append(subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=open(log, "w"), stderr=subprocess.STDOUT))
        time.sleep(2)
    print(f"{name}: done in {time.time() - t0:.0f} s")
    cmp(name)


def load(name):
    import collections
    D = collections.defaultdict(dict)
    for f in sorted((SP / name).glob("*.json")):
        if ".partial" in f.name:
            continue
        v, seed = f.stem.rsplit("_", 1)
        try:
            j = json.loads(f.read_text())
        except Exception:
            continue
        D[v][seed] = j
    return D


def ours(j):
    """Find our row in whatever the bench wrote."""
    def walk(x):
        if isinstance(x, dict):
            if "ours" in x and isinstance(x["ours"], dict) and "pnl" in x["ours"]:
                return x
            for y in x.values():
                r = walk(y)
                if r is not None:
                    return r
        return None
    return walk(j)


def cmp(name, base=None):
    import numpy as np
    sys.path.insert(0, ROOT)
    D = load(name)
    if not D:
        print("no results"); return
    base = base or ("v3" if "v3" in D else next(iter(D)))
    rows = {}
    for v, per in D.items():
        rows[v] = {s: ours(j) for s, j in per.items()}
    keys = ("pnl", "n_fill", "notional")
    print(f"{name}: base {base}")
    for v, per in rows.items():
        seeds = sorted(s for s in per if per[s] is not None and s in rows[base] and rows[base][s] is not None)
        if not seeds:
            print(v, "no sessions"); continue
        x = {k: np.array([per[s]["ours"][k] for s in seeds]) for k in keys}
        b = {k: np.array([rows[base][s]["ours"][k] for s in seeds]) for k in keys}
        extra = {}
        for k in ("impact", "pen", "penalty", "breaches", "fees"):
            if k in per[seeds[0]]["ours"]:
                extra[k] = np.mean([per[s]["ours"][k] for s in seeds])
        # rank of ours on each measure among bots with pnl > 0 (per-session means)
        labs = list(per[seeds[0]])
        m = {l: {k: np.mean([per[s][l][k] for s in seeds]) for k in keys} for l in labs}
        elig = [l for l in labs if m[l]["pnl"] > 0]
        rk = tuple(int(sum(m[l][k] > m["ours"][k] for l in elig if l != "ours")) for k in keys) if m["ours"]["pnl"] > 0 else None
        best = max((m[l]["pnl"], l) for l in labs if l != "ours")
        se = lambda d: d.std(ddof=1) / np.sqrt(len(d)) if len(d) > 1 else float("nan")
        d = {k: x[k] - b[k] for k in keys}
        print(f"{v:22s} n={len(seeds):2d} PnL {x['pnl'].mean() / 1e3:7.1f}k worst {x['pnl'].min() / 1e3:7.1f}k lose {int((x['pnl'] <= 0).sum())} "
              f"fills {x['n_fill'].mean():6.0f} notl {x['notional'].mean() / 1e6:5.1f}M ranks {rk} | d PnL {d['pnl'].mean() / 1e3:+7.1f}k ({se(d['pnl']) / 1e3:.1f}) "
              f"ahead {int((d['pnl'] > 0).sum())}/{len(seeds)} fills {d['n_fill'].mean():+6.0f} ({se(d['n_fill']):.0f}) notl {d['notional'].mean() / 1e6:+5.2f}M | "
              f"best rival {best[1]} {best[0] / 1e3:.0f}k " + " ".join(f"{k} {val:.0f}" for k, val in extra.items()))


if __name__ == "__main__":
    if sys.argv[1] == "run":
        a = sys.argv[2:]
        run(a[0], a[1], a[2], int(a[3]), int(a[4]), int(a[5]), a[6], *(a[7:8]))
    else:
        cmp(*sys.argv[2:4])

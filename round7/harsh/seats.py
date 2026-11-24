"""Seat test: a few bots in one session with a FIXED exchange order (seat 1 always trades first), seats rotated.

Replica in the fast sim of the team's real-time seat test (bots reach the exchange in a fixed order all session). Every
rotation of the bot list is played on the same sessions, so each bot sits in each seat on identical prices and RFQs.

    python -m round7.harsh.seats --name s4 --sessions 6 --intervals 400 --seed 99000 --gen r7
"""
import argparse
import json
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from round7.harsh import arena23 as A

OUT = Path(__file__).resolve().parent / "results" / "v2"
BOTS = [("kalp_fast", "round7/strategies/kalp_harsh_r7_fast.py", {}),
        ("akshit", "round7/claude/claude_r7.py", {}),
        ("bhavay", "round7/bhavay/Bhavay_r7_v2.py", {}),
        ("sayeed_new", "round7/sayeed/sayeed_r7.py", {})]
EXTRA = [A.F_IMP, A.F_ST]          # two example dealers (no exchange book), always after the team bots


def run(args):
    rot, seed, spec, gen, n_int, opts = args
    s, out, dt = A.job((spec, gen, n_int, seed, opts))
    return rot, seed, out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--sessions", type=int, default=6)
    ap.add_argument("--intervals", type=int, default=400)
    ap.add_argument("--seed", type=int, default=99000)
    ap.add_argument("--gen", default="r7")
    ap.add_argument("--bots", default=None, help="json list [[label, path, params], ...] instead of BOTS")
    ap.add_argument("--workers", type=int, default=18)
    ap.add_argument("--design", default="rotate", help="rotate | williams (4 bots: each bot directly behind each other once)")
    ap.add_argument("--slot", default="bhavay", help="with --variants: the bot each variant replaces")
    ap.add_argument("--variants", default=None, help="json {name: [path, params]}: one full rotation set per variant")
    a = ap.parse_args()
    bots = [tuple(b) for b in json.loads(a.bots)] if a.bots else BOTS
    n = len(bots)
    opts = {"order_mode": "fixed"}
    variants = json.loads(a.variants) if a.variants else {"": None}
    orders = order_list(n, a.design)
    jobs = []
    for vn, v in variants.items():
        vb = [(b[0], v[0], v[1]) if (v is not None and b[0] == a.slot) else b for b in bots]
        for r, ix in enumerate(orders):
            order = [vb[j] for j in ix]
            spec = tuple(tuple(x) for x in [list(b) for b in order] + [list(x) for x in EXTRA])
            jobs += [(f"{vn}|{r}", a.seed + s, spec, a.gen, a.intervals, opts) for s in range(a.sessions)]
    t0 = time.time()
    res = {}
    with ProcessPoolExecutor(a.workers) as ex:
        for r, seed, out in ex.map(run, jobs):
            res[f"{r}:{seed}"] = out
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{a.name}.json").write_text(json.dumps({"args": vars(a), "bots": bots, "variants": variants, "res": res}))
    if a.variants:
        report_variants(a, bots, variants, res, time.time() - t0, orders)
        return
    res = {k.split("|", 1)[1]: v for k, v in res.items()}
    labs = [b[0] for b in bots]
    seeds = [a.seed + s for s in range(a.sessions)]
    lines = [f"{a.name}: {n} bots, fixed order, seats {a.design}, gen {a.gen}, {a.sessions} x {a.intervals} int, seeds {a.seed}+ "
             f"({time.time() - t0:.0f} s)",
             "PnL per session by seat (mean over sessions, se in brackets); fills = customer fills per session"]
    lines.append(f"{'bot':12s} " + " ".join(f"{'seat ' + str(k + 1):>16s}" for k in range(n)) + f" {'mean':>16s} {'fills':>6s}")
    for i, lab in enumerate(labs):
        cells, allp, fills = [], [], []
        for k in range(n):
            r = [o[k] for o in orders].index(i)  # the order in which bot i sits in seat k
            p = np.array([res[f"{r}:{s}"][lab]["pnl"] for s in seeds])
            fills += [res[f"{r}:{s}"][lab]["n_fill"] for s in seeds]
            allp.append(p)
            cells.append(f"{p.mean() / 1e3:+7.1f}k ({p.std(ddof=1) / np.sqrt(len(p)) / 1e3 if len(p) > 1 else 0:4.1f})")
        m = np.mean(allp, axis=0)
        se = m.std(ddof=1) / np.sqrt(len(m)) if len(m) > 1 else 0.0
        lines.append(f"{lab:12s} " + " ".join(f"{c:>16s}" for c in cells) +
                     f" {f'{m.mean() / 1e3:+7.1f}k ({se / 1e3:4.1f})':>16s} {np.mean(fills):6.0f}")
    txt = "\n".join(lines)
    (OUT / f"{a.name}.txt").write_text(txt + "\n")
    print(txt)


def order_list(n, design):
    """Seat orders (lists of bot indices, seat 1 first); every bot sits in every seat exactly once."""
    if design == "williams" and n == 4:
        return [[0, 1, 3, 2], [1, 2, 0, 3], [2, 3, 1, 0], [3, 0, 2, 1]]
    return [list(range(r, n)) + list(range(r)) for r in range(n)]


def report_variants(a, bots, variants, res, secs, orders):
    """One row per variant (the bot in --slot): PnL by seat, seat average, paired difference to the first variant."""
    n = len(bots)
    seeds = [a.seed + s for s in range(a.sessions)]
    lines = [f"{a.name}: variants in slot '{a.slot}', {n} bots fixed order, seats rotated, gen {a.gen}, {a.sessions} x "
             f"{a.intervals} int, seeds {a.seed}+ ({secs:.0f} s)",
             f"{'variant':16s} " + " ".join(f"{'seat ' + str(k + 1):>9s}" for k in range(n)) +
             f" {'mean':>8s} {'d mean':>8s} {'(se)':>6s} {'impact':>7s} {'fills':>6s} | others' mean"]
    ref = None
    i = [b[0] for b in bots].index(a.slot)
    for vn in variants:
        cells, per = [], []
        for k in range(n):
            r = [o[k] for o in orders].index(i)
            p = np.array([res[f"{vn}|{r}:{s}"][a.slot]["pnl"] for s in seeds])
            per.append(p); cells.append(f"{p.mean() / 1e3:+8.1f}k")
        m = np.mean(per, axis=0)
        imp = np.mean([res[f"{vn}|{r}:{s}"][a.slot]["impact_cost"] for r in range(n) for s in seeds])
        fl = np.mean([res[f"{vn}|{r}:{s}"][a.slot]["n_fill"] for r in range(n) for s in seeds])
        oth = {b[0]: np.mean([res[f"{vn}|{r}:{s}"][b[0]]["pnl"] for r in range(n) for s in seeds]) for b in bots
               if b[0] != a.slot}
        if ref is None:
            ref = m; d = "ref"; se = ""
        else:
            x = m - ref; d = f"{x.mean() / 1e3:+7.1f}k"; se = f"{x.std(ddof=1) / np.sqrt(len(x)) / 1e3:5.1f}k"
        lines.append(f"{vn[:16]:16s} " + " ".join(f"{c:>9s}" for c in cells) + f" {m.mean() / 1e3:+7.1f}k {d:>8s} {se:>6s} "
                     f"{imp / 1e3:6.0f}k {fl:6.0f} | " + " ".join(f"{k} {v / 1e3:+.1f}k" for k, v in oth.items()))
    txt = "\n".join(lines)
    (OUT / f"{a.name}.txt").write_text(txt + "\n")
    print(txt)


def lower_priority():
    """Windows: run this process and the workers it starts at below-normal priority (the laptop stays usable)."""
    try:
        import ctypes, sys
        if sys.platform == "win32":
            k = ctypes.windll.kernel32
            k.GetCurrentProcess.restype = ctypes.c_void_p
            k.SetPriorityClass.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
            k.SetPriorityClass(k.GetCurrentProcess(), 0x4000)
    except Exception:
        pass


if __name__ == "__main__":
    lower_priority()
    main()

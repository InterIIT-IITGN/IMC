"""Parameter grid / random search for one bot in the 23-bot arena (shared sessions with a fixed reference bot + 21 rivals).

    python round4/arena/grid.py BOT --stage oat   [--out file.jsonl]     # one-at-a-time sweep around the defaults
    python round4/arena/grid.py BOT --stage random --base '{"risk":3e-4}' --n 40 --seed 1
    python round4/arena/grid.py BOT --stage eval --params '{"risk":3e-4}' --seed0 9000 --pop all --mode synthetic,holdout   # validation

Objective J (per variant, mean over cells): avg session PnL x min(1, orders / (3 x best rival orders)) x min(1, notional / (2 x best
rival notional)). PnL is the eligibility gate and the first ranking; the two factors only bite when the variant's lead over the best
eligible rival in volume or orders shrinks below 2-3x. Raw PnL, orders and notional lead ratios are written for every variant.
Tune on seeds 100+, validate on seeds 9000+ (never the same).
"""
import argparse
import json
from pathlib import Path
import random
import statistics as st
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from round4.sim import points as pts  # noqa: E402

OBJ = {}
REF = str(ROOT / "round4" / "strategies" / "kalp_r4_v2.py")
MODES = {"synthetic": "synth", "holdout": "replay"}

OAT = {
    "risk": [3e-5, 3e-4, 1e-3], "horizon": [6, 24], "shock_weight": [0.02, 0.15], "sweeps": [2, 5],
    "subsidy_order": [1., 3.], "subsidy_volume": [0.2, 0.8, 1.5], "spend_fraction": [0.2, 0.6, 0.8],
    "seed_budget": [100., 500.], "band": [0., 2., 4.], "exchange_weight": [0., 0.25, 0.75, 1.],
    "capacity": [0.7, 0.85], "flow_weight": [0.3, 0.6], "closing_risk": [3., 30.], "rank_target": [1.0, 1.3, 1.6],
    "subsidy_cash": [0., 4., 16., 32.], "auction_pad": [0., 0.5, 2.], "volume_priority": [0., 1., 6.],
    "basis_guard": [False], "allocate": [False], "local": [False], "auction": [False], "learn": [False], "normalized": [False],
}
OAT_V3 = {   # hybrid (round4/strategies/kalp_r4_v3.py): v6 defaults vs the Harsh-style choices
    "guard": [True], "total_alpha": [True], "risk": [1e-5, 1e-4], "exchange_weight": [0.5, 0.75], "closing_risk": [3., 30.],
    "spend_fraction": [0.3, 0.6], "subsidy_cash": [16., 31.], "rank_target": [1.3], "volume_priority": [1., 6.], "impact": [0.0],
    "online": [False], "demean": [False], "horizon": [6, 24], "subsidy_volume": [0.8],
}
RANGES = {   # random-search ranges (log-uniform for floats marked 'log')
    "risk": ("log", 3e-5, 1e-3), "horizon": ("int", 6, 24), "shock_weight": ("log", 0.02, 0.2), "subsidy_order": ("lin", 0, 3),
    "subsidy_volume": ("lin", 0.2, 1.5), "spend_fraction": ("lin", 0.2, 0.8), "seed_budget": ("lin", 0, 500), "band": ("lin", 0, 4),
    "exchange_weight": ("lin", 0, 1), "capacity": ("lin", 0.7, 1.0), "closing_risk": ("log", 3, 30), "rank_target": ("lin", 1.0, 1.6),
    "subsidy_cash": ("lin", 0, 32), "auction_pad": ("lin", 0, 2), "volume_priority": ("lin", 0, 6),
}


def evaluate(bot, params, pops, modes, sessions, rounds, seed0, limits, intervals, ref=REF, jobs=0, refs=None):
    refs = refs or [ref]
    cands = [("v", str(Path(bot).resolve()), params)] + [(f"ref{i}", str(Path(r).resolve()), {}) for i, r in enumerate(refs)]
    res = pts.evaluate(cands, pops, tuple(MODES[m] for m in modes), limits, "default", rounds, sessions, seed0, jobs, intervals)
    cells = []
    for cell, d in res.items():
        o = pts.summarise(d["v"])
        orefs = [pts.summarise(d[f"ref{i}"]) for i in range(len(refs))]
        lead_o = o["orders"] / max(1.0, o["riv_ord"])
        lead_v = o["notional"] / max(1.0, o["riv_vol"])
        j = o["avg_pnl"] * min(1.0, lead_o / 3.0) * min(1.0, lead_v / 2.0)
        cells.append({"cell": "|".join(cell), "pnl": o["avg_pnl"], "orders": o["orders"], "notional": o["notional"], "lead_o": lead_o,
                      "lead_v": lead_v, "J": j, "points": o["total"], "rk": (o["rk_pnl"], o["rk_vol"], o["rk_ord"]), "elig": o["elig"],
                      "stopped": o["stopped"], "pen": o["pen"]})
    if OBJ.get("h2h"):   # head-to-head objective: orders and notional relative to the strongest reference bot in the same sessions
        for c, cell in zip(cells, res.values()):
            rs = [pts.summarise(cell[f"ref{i}"]) for i in range(len(refs))]
            c["J"] = 0.5 * (c["orders"] / max(r["orders"] for r in rs) + c["notional"] / max(r["notional"] for r in rs))
            c["ref_pnl"] = rs[0]["avg_pnl"]
            if c["pnl"] < 0.8 * rs[0]["avg_pnl"]:
                c["J"] *= max(0.0, c["pnl"] / (0.8 * rs[0]["avg_pnl"])) ** 4
    base = OBJ.get("base")
    if base:   # volume objective: mean of orders and notional relative to the baseline variant, PnL floor at 90% of the baseline
        for c in cells:
            b = base[c["cell"]]
            if OBJ.get("kind") == "balanced":     # geometric mean of orders, notional and PnL relative to the baseline
                c["J"] = max(1e-9, c["orders"] / b["orders"] * c["notional"] / b["notional"] * c["pnl"] / b["pnl"]) ** (1 / 3)
            else:
                c["J"] = 0.5 * (c["orders"] / b["orders"] + c["notional"] / b["notional"]) * (
                    1.0 if c["pnl"] >= 0.9 * b["pnl"] else max(0.0, c["pnl"] / (0.9 * b["pnl"])) ** 4)
    return {"J": st.mean(c["J"] for c in cells), "pnl": st.mean(c["pnl"] for c in cells), "orders": st.mean(c["orders"] for c in cells),
            "lead_o": min(c["lead_o"] for c in cells), "lead_v": min(c["lead_v"] for c in cells), "points": st.mean(c["points"] for c in cells),
            "elig": min(c["elig"] for c in cells), "stopped": sum(c["stopped"] for c in cells), "cells": cells}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bot")
    ap.add_argument("--stage", choices=("oat", "random", "eval", "list"), default="oat")
    ap.add_argument("--params", default="{}")
    ap.add_argument("--base", default="{}")
    ap.add_argument("--n", type=int, default=30)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--seed0", type=int, default=100)
    ap.add_argument("--pop", default="competitive,hogwar")
    ap.add_argument("--mode", default="synthetic")
    ap.add_argument("--limits", default="abs")
    ap.add_argument("--sessions", type=int, default=5)
    ap.add_argument("--rounds", type=int, default=2)
    ap.add_argument("--intervals", type=int, default=100)
    ap.add_argument("--out", default="")
    ap.add_argument("--objective", choices=("pnl", "volume", "balanced"), default="pnl",
                    help="volume: J = mean(orders, notional relative to the first variant evaluated), x a PnL-floor penalty (90%% of baseline)")
    ap.add_argument("--ref", default=REF, help="reference bot that plays in the same sessions (default kalp_r4_v2)")
    ap.add_argument("--space", choices=("harsh", "v3"), default="harsh", help="one-at-a-time grid: parameters of the Harsh-style bot or of the hybrid")
    ap.add_argument("--refs", default="", help="comma list of reference bot files played in the same sessions (default: kalp_r4_v2)")
    ap.add_argument("--variants", default="", help="stage 'list': JSON file with a list of parameter dicts")
    ap.add_argument("--h2h", action="store_true", help="objective: orders and notional relative to the strongest reference bot")
    ap.add_argument("--keys", default="", help="random stage: only vary these comma-separated parameters")
    a = ap.parse_args()
    pops = pts.POPULATIONS if a.pop == "all" else tuple(a.pop.split(","))
    modes, limits = a.mode.split(","), tuple(a.limits.split(","))
    base = json.loads(a.base)
    if a.h2h:
        OBJ["h2h"] = True
    refs = a.refs.split(",") if a.refs else None
    if a.stage == "eval":
        variants = [json.loads(a.params)]
    elif a.stage == "list":
        variants = json.load(open(a.variants))
    elif a.stage == "oat":
        space = OAT_V3 if a.space == "v3" else OAT
        variants = [dict(base)] + [{**base, k: v} for k, vs in space.items() for v in vs]
    else:
        r = random.Random(a.seed)
        variants = [dict(base)]          # baseline first (the volume objective is relative to it)
        for _ in range(a.n):
            p = dict(base)
            for k, (kind, lo, hi) in RANGES.items():
                if a.keys and k not in a.keys.split(","):
                    continue
                if r.random() < (0.35 if a.keys else 0.5):
                    continue
                import math
                p[k] = (math.exp(r.uniform(math.log(lo), math.log(hi))) if kind == "log" else r.randint(lo, hi) if kind == "int"
                        else r.uniform(lo, hi))
            variants.append(p)
    out = open(a.out, "a") if a.out else None
    for n, p in enumerate(variants):
        t = time.time()
        res = evaluate(a.bot, p, pops, modes, a.sessions, a.rounds, a.seed0, limits, a.intervals, ref=str(Path(a.ref).resolve()))
        if a.objective in ("volume", "balanced") and n == 0:
            OBJ["kind"] = a.objective
            OBJ["base"] = {c["cell"]: c for c in res["cells"]}
            res["J"] = 1.0
        rec = {"params": p, **{k: v for k, v in res.items() if k != "cells"}, "secs": round(time.time() - t), "cells": res["cells"]}
        line = json.dumps(rec, default=float)
        if out:
            out.write(line + "\n")
            out.flush()
        print(f"J {res['J']:>9.0f} pnl {res['pnl']:>9.0f} ord {res['orders']:>6.0f} lead_o {res['lead_o']:>5.1f} lead_v {res['lead_v']:>5.1f} "
              f"pts {res['points']:>5.0f} {rec['secs']:>3}s {json.dumps(p)}", flush=True)


if __name__ == "__main__":
    main()

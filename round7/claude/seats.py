"""Seat test: the same bots in one session, called in a FIXED order (the first is the fastest at the exchange), every
line-up on the same seeds.

  python -m round7.claude.seats --name NAME --bots '{"kalp": "path", "me": ["path", {"book_lim": 0.5}]}' \
      --mode rotate|pair --ref kalp --sessions 8 --intervals 400 --seed 70000 [--crowd mixed6] [--field war]

rotate: every cyclic rotation of the bots (each bot sits once in every seat).
pair:   every bot other than --ref plays two sessions per seed against the reference: [bot, ref] and [ref, bot].
        With --ref2 N the reference is cloned N times, so "behind" means behind N reference bots.
Crowd bots (if any) are always called after the listed bots.
"""
import argparse, json, sys, time
from multiprocessing import get_context
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from round6.sim import run as R  # noqa: E402
from round6.sim.arena_pair import CROWDS, CORES  # noqa: E402
from round6.sim.market6 import synth_session, ROSTER_R7  # noqa: E402

KEYS = ("pnl", "n_fill", "notional", "impact_cost", "fees", "ex_units", "pen_int", "pen_end", "pen_mr", "breaches", "n_errors")


def job(a):
    tag, lineup, seed, n_int, crowd, field, scale, acc_mult = a
    K, H = R.kit("r7")
    roster = ROSTER_R7
    if acc_mult != 1.0:
        roster = {c: 0.5 + (x - 0.5) * acc_mult for c, x in roster.items()}
    S = synth_session(K, n_int, seed, roster=roster, horizon=4, rfq_max=K.rfq_max, event_informed=False)
    bots = [(lab, R.load_dealer(p, prm)) for lab, p, prm in lineup]
    if crowd:
        bots += [(f"r{j}", R.load_dealer(CORES["r7"], prm)) for j, prm in enumerate(CROWDS[crowd])]
    fld = R.Field(field, R.customer_types(roster), seed, scale) if field and field != "none" else None
    res = R.run_session(K, S, bots, field=fld, seed=seed, quote_every="last", horizon=4, order_mode="fixed",
                        version_on_trade=True)
    return tag, seed, {lab: {k: float(res[lab][k]) for k in KEYS} for lab, _, _ in lineup}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True); ap.add_argument("--bots", required=True)
    ap.add_argument("--mode", default="rotate"); ap.add_argument("--ref", default=None); ap.add_argument("--ref2", type=int, default=1); ap.add_argument("--base", default=None)
    ap.add_argument("--sessions", type=int, default=8); ap.add_argument("--intervals", type=int, default=400)
    ap.add_argument("--seed", type=int, default=70000); ap.add_argument("--crowd", default="")
    ap.add_argument("--field", default="war"); ap.add_argument("--scale", type=float, default=4.0)
    ap.add_argument("--acc-mult", type=float, default=1.0); ap.add_argument("--workers", type=int, default=20)
    a = ap.parse_args()
    raw = json.loads(Path(a.bots[1:]).read_text() if a.bots.startswith("@") else a.bots)
    spec = {k: (v, {}) if isinstance(v, str) else (v[0], v[1]) for k, v in raw.items()}
    labs = list(spec)
    lineups = {}
    if a.mode == "rotate":
        for s in range(len(labs)):
            order = labs[s:] + labs[:s]
            lineups[f"rot{s}"] = [(l, spec[l][0], spec[l][1]) for l in order]
    else:
        refs = [(f"{a.ref}{i}" if i else a.ref, spec[a.ref][0], spec[a.ref][1]) for i in range(a.ref2)]
        for l in labs:
            if l == a.ref:
                continue
            me = (l, spec[l][0], spec[l][1])
            lineups[f"{l}|first"] = [me] + refs
            lineups[f"{l}|behind"] = refs + [me]
    jobs = [(tag, lu, a.seed + s, a.intervals, a.crowd, a.field, a.scale, a.acc_mult)
            for s in range(a.sessions) for tag, lu in lineups.items()]
    t0 = time.time(); out = {}
    with get_context("forkserver").Pool(min(a.workers, len(jobs))) as pool:
        for tag, seed, r in pool.imap_unordered(job, jobs):
            out.setdefault(tag, {})[seed] = r
    seeds = [a.seed + s for s in range(a.sessions)]
    lines = [f"{a.name}: mode={a.mode} {a.sessions} x {a.intervals} int, seeds {a.seed}+, crowd={a.crowd or '-'} field={a.field}x{a.scale:g} "
             f"acc_mult={a.acc_mult:g} ({time.time() - t0:.0f} s)"]

    def st(tag, lab, key="pnl"):
        return np.array([out[tag][s][lab][key] for s in seeds])

    if a.mode == "rotate":
        n = len(labs)
        lines.append(f"{'bot':<14}" + "".join(f"{'seat ' + str(i + 1):>10}" for i in range(n)) + f"{'mean':>10}{'se':>8}{'worst seat':>12}{'fills':>8}{'pen':>7}")
        for l in labs:
            per = {}; fills = []; pen = 0.0
            for s in range(n):
                seat = (labs.index(l) - s) % n
                per[seat] = st(f"rot{s}", l); fills.append(st(f"rot{s}", l, "n_fill").mean())
                pen += sum(st(f"rot{s}", l, k).sum() for k in ("pen_int", "pen_end", "pen_mr"))
            allp = np.mean([per[i] for i in range(n)], axis=0)
            lines.append(f"{l:<14}" + "".join(f"{per[i].mean():>10.0f}" for i in range(n)) + f"{allp.mean():>10.0f}"
                         f"{allp.std(ddof=1) / np.sqrt(len(allp)) if len(allp) > 1 else 0:>8.0f}{min(per[i].mean() for i in range(n)):>12.0f}"
                         f"{np.mean(fills):>8.0f}{pen:>7.0f}")
    else:
        lines.append(f"{'bot':<22}{'first':>9}{'se':>7}{'behind':>9}{'se':>7}{'mean':>9}{'worst s.':>9}{'fills 1st':>10}{'fills beh':>10}"
                     f"{'impact beh':>11}{'ref 1st':>9}{'ref beh':>9}{'pen':>6}")
        for l in labs:
            if l == a.ref:
                continue
            f, b = st(f"{l}|first", l), st(f"{l}|behind", l)
            se = lambda x: x.std(ddof=1) / np.sqrt(len(x)) if len(x) > 1 else 0.0
            pen = sum(st(t, l, k).sum() for t in (f"{l}|first", f"{l}|behind") for k in ("pen_int", "pen_end", "pen_mr"))
            lines.append(f"{l:<22}{f.mean():>9.0f}{se(f):>7.0f}{b.mean():>9.0f}{se(b):>7.0f}{(f.mean() + b.mean()) / 2:>9.0f}{b.min():>9.0f}"
                         f"{st(f'{l}|first', l, 'n_fill').mean():>10.0f}{st(f'{l}|behind', l, 'n_fill').mean():>10.0f}"
                         f"{st(f'{l}|behind', l, 'impact_cost').mean():>11.0f}"
                         f"{st(f'{l}|behind', a.ref).mean():>9.0f}{st(f'{l}|first', a.ref).mean():>9.0f}{pen:>6.0f}")
        if a.base:
            lines.append(f"paired vs {a.base}:  {'d first':>9}{'se':>7}{'d behind':>9}{'se':>7}{'d mean':>9}{'se':>7}")
            for l in labs:
                if l in (a.ref, a.base):
                    continue
                df = st(f"{l}|first", l) - st(f"{a.base}|first", a.base); db = st(f"{l}|behind", l) - st(f"{a.base}|behind", a.base)
                dm = (df + db) / 2
                lines.append(f"{l:<19}{df.mean():>9.0f}{se(df):>7.0f}{db.mean():>9.0f}{se(db):>7.0f}{dm.mean():>9.0f}{se(dm):>7.0f}")
    txt = "\n".join(lines); print(txt)
    d = ROOT / "round7/claude/results"; d.mkdir(exist_ok=True)
    (d / f"{a.name}.txt").write_text(txt + "\n")
    (d / f"{a.name}.json").write_text(json.dumps({t: {str(s): v for s, v in x.items()} for t, x in out.items()}))


if __name__ == "__main__":
    main()

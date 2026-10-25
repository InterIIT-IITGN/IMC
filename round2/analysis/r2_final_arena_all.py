"""Final R2 pick (2026-10-25): solo and shared-pit points for our R2 candidates, incl. stress price fields.

    python round2/analysis/r2_final_arena_all.py solo  OUT.json --fields ... --pops ... --sessions 200 --seed0 N
    python round2/analysis/r2_final_arena_all.py pit   OUT.json --fields ... --pops ... --sessions 300 --seed0 N
Raw per-session (pnl, notional, orders, stopped, penalties, edge) per team is saved; scoring is done in report.py.
"""
import argparse, json, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from round2.sim.points import population, _session  # noqa: E402

CANDS = ["harsh_r2_v1", "harsh_r2_v2", "hem_r2_v1", "hem_r2_v2", "kalp_harsh_r2_v1", "kalp_harsh_adaptive"] + [f"kalp_r2_v{i}" for i in range(1, 8)]
FIELDS = {
    "synth":     dict(source="synth"),
    "replay":    dict(source="replay"),
    "uncertain": dict(source="synth:uncertain"),
    "stress":    dict(source="synth:stress"),
    "calm":      dict(source="synth:calm"),
    "vol15":     dict(source="synth", vol_mult=1.5),
    "vol2_gap05": dict(source="synth", vol_mult=2.0, gap_mult=0.5),
    "gap05":     dict(source="synth", gap_mult=0.5),
    "toxic_heavy": dict(source="synth", toxic="heavy"),
}


def cand(name):
    if name == "kalp_harsh_adaptive":
        return (name, str(ROOT / "round2" / "strategies" / "kalp_harsh_r2_v1.py"), {"adaptive": True})
    return (name, str(ROOT / "round2" / "strategies" / f"{name}.py"), {})


def kwargs(field, seed):
    f = dict(FIELDS[field])
    kw = dict(intervals=20, rfqs=50, limit_offset=(0.03, 0.30), toxic=None, source=f.pop("source"))
    if "toxic" in f:
        from round2.sim.run import TOXIC
        kw["toxic"] = TOXIC[f.pop("toxic")]
    kw.update(f)
    if kw["source"] == "replay":
        kw["start_row"] = (seed * 97) % 996
    return kw


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["solo", "pit"])
    ap.add_argument("out")
    ap.add_argument("--fields", default="synth")
    ap.add_argument("--pops", default="competitive")
    ap.add_argument("--sessions", type=int, default=100)
    ap.add_argument("--seed0", type=int, default=300001)
    ap.add_argument("--jobs", type=int, default=11)
    a = ap.parse_args()
    tasks, meta = [], []
    for field in a.fields.split(","):
        for pn in a.pops.split(","):
            pop = population(pn)
            if a.mode == "solo":
                groups = [(c, [cand(c)] + pop) for c in CANDS]
            else:   # 5 candidates + 18 rivals (drop 4 spread-out rivals) = 23 teams
                rivals = pop[::2][:10]   # 13 of ours + 10 rivals = 23 teams
                groups = [("pit", [cand(c) for c in CANDS] + rivals)]
            for g, bots in groups:
                for k in range(a.sessions):
                    seed = a.seed0 + k
                    # _session takes (cand, pop, seed, kw) and runs [cand] + pop
                    tasks.append((bots[0], bots[1:], seed, kwargs(field, seed)))
                    meta.append((field, pn, g, seed))
    out = {}
    with ProcessPoolExecutor(max_workers=a.jobs) as ex:
        for i, (m, (_, d)) in enumerate(zip(meta, ex.map(_session, tasks, chunksize=2))):
            out.setdefault("|".join(m[:3]), []).append(d)
            if i % 100 == 0:
                print(f"\r{i}/{len(tasks)}", end="", file=sys.stderr, flush=True)
    json.dump(out, open(a.out, "w"))
    print(f"\nsaved {a.out} ({len(tasks)} sessions)", file=sys.stderr)


if __name__ == "__main__":
    main()

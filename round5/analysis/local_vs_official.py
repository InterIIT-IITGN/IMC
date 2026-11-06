"""Why is the official mean PnL higher than our local tests? A ladder on R4 (the round with full official data), our real R4
submission at every step, one change at a time: sim synthetic 10 intervals -> 100 intervals -> history replay -> no rivals /
no customer impact / rand at mean. The official result (116.6k per session) and the real-R4 replay (116.2k) are the targets.

    python round5/analysis/local_vs_official.py [--seeds 8] [--jobs 24]
"""
import argparse, os, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT))
from round4.sim import r4sim as S, points as PT  # noqa: E402
BOT = str(ROOT / "round4" / "final_submission" / "3089_round4.py")

CELLS = {
    "A sim synth, 10 iv, 22 rivals":           dict(source="synth", intervals=10),
    "B sim synth, 100 iv, 22 rivals":          dict(source="synth", intervals=100),
    "C sim synth, 100 iv, no rivals":          dict(source="synth", intervals=100, rivals=0),
    "D sim synth, 100 iv, clean customers":    dict(source="synth", intervals=100, customers="clean"),
    "E sim synth, 100 iv, rand at mean":       dict(source="synth", intervals=100, rand="mean"),
    "F replay history (train), 100 iv":        dict(source="replay", intervals=100, split="train"),
    "G replay history (train), 10 iv":         dict(source="replay", intervals=10, split="train"),
}


def one(args):
    name, seed = args; kw = dict(CELLS[name]); n = kw.pop("rivals", 22)
    bots = [("me", BOT, {})] + (PT.population("competitive", n=n, seed=seed) if n else [])
    r = S.run_session(bots, seed=seed, detail=False, **kw)["dealers"]["me"]
    return name, seed, r["pnl"], r.get("cust_trades", 0), r.get("cust_notional", 0), r.get("penalties", 0), bool(r.get("stopped"))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--seeds", type=int, default=8); ap.add_argument("--jobs", type=int, default=24)
    a = ap.parse_args()
    tasks = [(c, 100 + s) for c in CELLS for s in range(a.seeds)]
    out = {}
    with ProcessPoolExecutor(a.jobs) as ex:
        for name, seed, pnl, ct, cn, pen, stop in ex.map(one, tasks):
            out.setdefault(name, []).append((pnl, ct, cn, pen, stop))
    print("official R4 (real): 116,614 per session; real-R4 replay: 116,248")
    for c in CELLS:
        v = np.array([x[:4] for x in out[c]], float)
        print(f"  {c:<40} PnL {v[:, 0].mean():>10,.0f} (se {v[:, 0].std() / np.sqrt(len(v)):>7,.0f})  fills {v[:, 1].mean():>6,.0f}  "
              f"notional {v[:, 2].mean() / 1e6:5.2f}M  penalties {v[:, 3].mean():>7,.0f}  stops {sum(x[4] for x in out[c])}")


if __name__ == "__main__":
    main()

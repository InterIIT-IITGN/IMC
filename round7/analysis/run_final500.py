"""Overnight driver: every teammate bot, slow and fast builds, 500 synthetic + 500 holdout sessions.

    python round7/analysis/run_final500.py            (runs the whole queue, resumable; writes round7/results/final500/)
    python round7/analysis/run_final500.py --finalize (only regenerate the reports from the chunks that exist)

Queue: chunks of 100 sessions. Order: fast arena first (synth chunk k, holdout chunk k, k = 0..4), then the slow arena in the
same order. Seeds are identical across the two arenas (so the builds can be compared session by session). A chunk whose json
already holds 100 sessions is skipped. After every chunk the reports are regenerated, so partial results are always readable.
The driver asks Windows not to sleep while it runs.
"""
import argparse
import contextlib
import io
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "round7" / "results" / "final500"
SEED0 = 123000
CHUNK, NCHUNK = 100, 5
ARENAS = ("fast", "slow")
MODES = ("synth", "holdout")


def keep_awake():
    try:
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)   # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
    except Exception as e:
        print("keep_awake failed:", e, flush=True)


def chunk_path(arena, mode, k):
    return OUT / f"{arena}_{mode}_c{k}.json"


def n_done(p):
    try:
        return len(json.load(open(p)))
    except Exception:
        return 0


def log(msg):
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line, flush=True)
    with open(OUT / "driver.log", "a") as f:
        f.write(line + "\n")


def run_chunk(arena, mode, k):
    p = chunk_path(arena, mode, k)
    if n_done(p) >= CHUNK:
        return
    cands = json.dumps(json.load(open(OUT / f"arena_{arena}.json")))
    cmd = [sys.executable, str(ROOT / "round7" / "analysis" / "h2h_teammates.py"), "--mode", mode, "--sessions", str(CHUNK),
           "--seed", str(SEED0 + k * CHUNK), "--cands", cands, "--out", str(p)]
    if mode == "synth":
        cmd += ["--intervals", "400"]
    t0 = time.time()
    with open(OUT / f"{arena}_{mode}_c{k}.log", "w") as lf:
        r = subprocess.run(cmd, cwd=ROOT, stdout=lf, stderr=subprocess.STDOUT)
    log(f"{arena} {mode} chunk {k}: exit {r.returncode}, {n_done(p)} sessions, {time.time() - t0:.0f}s")


def merged(arena, mode):
    out = []
    for k in range(NCHUNK):
        p = chunk_path(arena, mode, k)
        if n_done(p) >= CHUNK:
            out += json.load(open(p))
    return out


def finalize():
    sys.path.insert(0, str(ROOT / "round7" / "analysis"))
    import h2h_teammates as H
    summ = ["# Final 500-session test: every teammate bot, slow and fast builds\n",
            f"Generated {time.strftime('%Y-%m-%d %H:%M')}. Chunks of 100 sessions; seeds {SEED0}+. Synthetic = generator fitted on "
            "intervals 1-150, 400 intervals. Holdout = real intervals 151-289 (139 intervals). Every bot has the TRAIN roster as its "
            "prior; mixed6 rival crowd, war x4 field.\n"]
    data = {}
    for arena in ARENAS:
        for mode in MODES:
            d = merged(arena, mode)
            data[(arena, mode)] = d
            if not d:
                continue
            jp = OUT / f"merged_{arena}_{mode}.json"
            json.dump(d, open(jp, "w"))
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                try:
                    H.report(str(jp), 139 if mode == "holdout" else 400)
                except Exception as e:   # the points anchor needs a positive kalp_final PnL; keep the rest
                    print("report error:", repr(e))
            (OUT / f"report_{arena}_{mode}.md").write_text(buf.getvalue(), encoding="utf-8")
            names = [b for b in d[0][1] if not (b[0] == "r" and b[1:].isdigit())]
            n = len(d)
            P = {b: np.array([o[1][b]["pnl"] for o in d]) for b in names}
            F = {b: np.array([o[1][b]["n_fill"] for o in d]) for b in names}
            V = {b: np.array([o[1][b]["notional"] for o in d]) for b in names}
            summ.append(f"\n## {arena} builds, {mode}: {n} sessions\n")
            summ.append("| bot | mean PnL | se | losing | worst | fills | notional | 1st on PnL | paired vs kalp_final (t) |")
            summ.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
            win = np.argmax(np.array([P[b] for b in names]), 0)
            for i, b in enumerate(names):
                diff = P[b] - P["kalp_final"]
                t = "" if b == "kalp_final" else f"{diff.mean() / 1e3:+.1f}k ({diff.mean() / (diff.std(ddof=1) / np.sqrt(n)):+.1f})"
                summ.append(f"| {b} | {P[b].mean() / 1e3:+.1f}k | {P[b].std(ddof=1) / np.sqrt(n) / 1e3:.1f}k | {np.mean(P[b] < 0):.0%} | "
                            f"{P[b].min() / 1e3:+.1f}k | {F[b].mean():,.0f} | {V[b].mean() / 1e6:.2f}M | {np.mean(win == i):.0%} | {t} |")
            if "bhavay" in P and "bhavay_close" in P:
                dd = P["bhavay_close"] - P["bhavay"]
                se = dd.std(ddof=1) / np.sqrt(n)
                summ.append(f"\nClose timing (bhavay_close - bhavay, same sessions, both in the arena): {dd.mean():+,.0f} PnL "
                            f"(se {se:,.0f}, t {dd.mean() / se:+.1f}); fills {np.mean(F['bhavay_close'] - F['bhavay']):+,.0f}, "
                            f"notional {np.mean(V['bhavay_close'] - V['bhavay']) / 1e6:+.3f}M.")
    # slow vs fast, same seeds
    summ.append("\n## Slow vs fast builds (same seeds; outputs should be identical)\n")
    for mode in MODES:
        a, b = data[("fast", mode)], data[("slow", mode)]
        if not a or not b:
            summ.append(f"- {mode}: slow arena not finished yet (fast {len(a)}, slow {len(b)} sessions).")
            continue
        m = min(len(a), len(b))
        fa = {o[0]: o[1] for o in a}; fb = {o[0]: o[1] for o in b}
        seeds = sorted(set(fa) & set(fb))
        worst = 0.0; per = {}
        for s in seeds:
            for bot in fa[s]:
                for k in ("pnl", "n_fill", "notional"):
                    dv = abs(fa[s][bot][k] - fb[s][bot][k]); per[bot] = max(per.get(bot, 0.0), dv); worst = max(worst, dv)
        summ.append(f"- {mode}: {len(seeds)} common sessions; largest absolute difference in PnL / fills / notional over all bots: {worst:.6g}"
                    + ("" if worst == 0 else f" (by bot: {', '.join(f'{k} {v:.3g}' for k, v in per.items() if v > 0)})"))
    (OUT / "SUMMARY.md").write_text("\n".join(summ) + "\n", encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--finalize", action="store_true")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if a.finalize:
        finalize(); sys.exit()
    keep_awake()
    log("driver started")
    for arena in ARENAS:
        for k in range(NCHUNK):
            for mode in MODES:
                try:
                    run_chunk(arena, mode, k)
                    finalize()
                except Exception as e:
                    log(f"ERROR {arena} {mode} chunk {k}: {e!r}")
    log("driver finished")

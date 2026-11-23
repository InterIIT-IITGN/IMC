"""More sessions for the v2 arena, RANDOM call order (as the organisers describe the live run): chunks of 50 synthetic sessions x 400
intervals, fresh seeds, merged after every chunk with the first 100 (round7/results/v2_arena/synth.json) into merged.json,
report_merged.md and SUMMARY.md. Resumable (a finished chunk is skipped)."""
import contextlib, ctypes, io, itertools, json, subprocess, sys, time
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "round7" / "results" / "v2_arena_more"
BASE = ROOT / "round7" / "results" / "v2_arena" / "synth.json"          # 100 sessions, seeds 160000-160099, same arena
CHUNK, NCHUNK, SEED0 = 50, 8, 170000
try:
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)   # keep Windows awake while running
except Exception:
    pass
sys.path.insert(0, str(ROOT / "round7" / "analysis"))


def n_done(p):
    try:
        return len(json.load(open(p)))
    except Exception:
        return 0


def log(msg):
    with open(OUT / "driver.log", "a") as f:
        f.write(f"[{time.strftime('%H:%M:%S')}] {msg}\n")


def finalize():
    import h2h_teammates as H
    data = json.load(open(BASE))
    for k in range(NCHUNK):
        p = OUT / f"chunk{k}.json"
        if n_done(p) >= CHUNK:
            data += json.load(open(p))
    json.dump(data, open(OUT / "merged.json", "w"))
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        try:
            H.report(str(OUT / "merged.json"), 400)
        except Exception as e:
            print("report error", repr(e))
    (OUT / "report_merged.md").write_text(buf.getvalue(), encoding="utf-8")
    n = len(data)
    names = [b for b in data[0][1] if not (b[0] == "r" and b[1:].isdigit())]
    P = {b: np.array([o[1][b]["pnl"] for o in data]) for b in names}
    F = {b: np.array([o[1][b]["n_fill"] for o in data]) for b in names}
    V = {b: np.array([o[1][b]["notional"] for o in data]) for b in names}
    win = np.argmax(np.array([P[b] for b in names]), 0)
    order = sorted(names, key=lambda b: -P[b].mean())
    L = [f"# v2 arena, random order: {n} sessions x 400 intervals ({time.strftime('%H:%M')})\n",
         "| bot | mean PnL | se | losing | worst | fills | notional | 1st on PnL | vs kalp_final (t) | vs harsh_v2 (t) |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    def pr(a, b):
        d = P[a] - P[b]
        return "" if a == b else f"{d.mean() / 1e3:+.1f}k ({d.mean() / (d.std(ddof=1) / np.sqrt(n)):+.1f})"
    for b in order:
        L.append(f"| {b} | {P[b].mean() / 1e3:+.1f}k | {P[b].std(ddof=1) / np.sqrt(n) / 1e3:.1f}k | {np.mean(P[b] < 0):.0%} | {P[b].min() / 1e3:+.0f}k | "
                 f"{F[b].mean():,.0f} | {V[b].mean() / 1e6:.2f}M | {np.mean(win == names.index(b)):.0%} | {pr(b, 'kalp_final')} | {pr(b, 'harsh_v2')} |")
    # stability: the 100 first sessions vs the rest
    L.append("\nMean PnL, first 100 sessions vs the new ones: " + ", ".join(
        f"{b} {P[b][:100].mean() / 1e3:+.1f}k / {P[b][100:].mean() / 1e3:+.1f}k" for b in order[:6]) if n > 100 else "")
    (OUT / "SUMMARY.md").write_text("\n".join(L) + "\n", encoding="utf-8")


cands = json.dumps(json.load(open(ROOT / "round7" / "results" / "v2_arena" / "arena.json")))
log("driver started")
for k in range(NCHUNK):
    p = OUT / f"chunk{k}.json"
    if n_done(p) < CHUNK:
        t0 = time.time()
        cmd = [sys.executable, str(ROOT / "round7" / "analysis" / "h2h_teammates.py"), "--mode", "synth", "--sessions", str(CHUNK), "--intervals", "400",
               "--seed", str(SEED0 + k * CHUNK), "--cands", cands, "--out", str(p)]
        with open(OUT / f"chunk{k}.log", "w") as lf:
            r = subprocess.run(cmd, cwd=ROOT, stdout=lf, stderr=subprocess.STDOUT)
        log(f"chunk {k}: exit {r.returncode}, {n_done(p)} sessions, {time.time() - t0:.0f}s")
    try:
        finalize()
    except Exception as e:
        log(f"finalize error {e!r}")
log("driver finished")

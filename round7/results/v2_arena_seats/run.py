"""Seat-rotating v2 arena: 100 synthetic sessions x 400 intervals, 17 dealers, round-robin seats; the report is appended to the log."""
import ctypes, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
try:
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)   # keep Windows awake while running
except Exception:
    pass
out = ROOT / "round7" / "results" / "v2_arena_seats"
cmd = [sys.executable, str(ROOT / "round7" / "analysis" / "seat_arena.py"), "--cands", str(ROOT / "round7" / "results" / "v2_arena" / "arena.json"),
       "--sessions", "100", "--intervals", "400", "--seed", "160000", "--out", str(out / "synth.json")]
with open(out / "synth.log", "w") as lf:
    r = subprocess.run(cmd, cwd=ROOT, stdout=lf, stderr=subprocess.STDOUT)
print("exit", r.returncode)

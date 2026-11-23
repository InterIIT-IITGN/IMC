"""Run the v2 arena (11 team bots + mixed6 crowd): 100 synthetic sessions x 400 intervals, then write the report."""
import ctypes, json, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
try:
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)   # keep Windows awake while running
except Exception:
    pass
out = ROOT / "round7" / "results" / "v2_arena"
cands = json.dumps(json.load(open(out / "arena.json")))
cmd = [sys.executable, str(ROOT / "round7" / "analysis" / "h2h_teammates.py"), "--mode", "synth", "--sessions", "100", "--intervals", "400",
       "--seed", "160000", "--cands", cands, "--out", str(out / "synth.json")]
with open(out / "synth.log", "w") as lf:
    r = subprocess.run(cmd, cwd=ROOT, stdout=lf, stderr=subprocess.STDOUT)
print("exit", r.returncode)

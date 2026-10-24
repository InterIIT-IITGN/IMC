import sys
from pathlib import Path
import subprocess

def run_test():
    cmd = [
        sys.executable,
        "round2/sim/points.py",
        "round2/strategies/hem_r2_v1.py",
        "round2/strategies/harsh_r2_v1.py",
        "--pop", "competitive",
        "--rounds", "2",
        "--sessions", "20"
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    print(res.stdout)
    if res.stderr:
        print("ERR:", res.stderr)

if __name__ == "__main__":
    run_test()


"""Runs one arena job in its own process so the dashboard can cancel it (kill the process tree).

    python web/arena_worker.py <job.json>

job.json = {"bots": [[label, path, params]], "scenarios": [[field, toxic]], "kwargs": {...run_arena kwargs},
"out": "<result.json>"}. Prints "PROGRESS <done> <total>" lines, writes the result file, prints "DONE".
"""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from round2.sim.arena import run_arena  # noqa: E402


def main():
    job = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))

    def progress(done, total):
        print(f"PROGRESS {done} {total}", flush=True)

    res = run_arena([tuple(b) for b in job["bots"]], [tuple(s) for s in job["scenarios"]],
                    progress=progress, **job["kwargs"])
    Path(job["out"]).write_text(json.dumps(res), encoding="utf-8")
    print("DONE", flush=True)


if __name__ == "__main__":
    main()

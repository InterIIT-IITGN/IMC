"""Arena jobs for the dashboard: many bots in one Round 2 tournament (round2/sim/arena.py).

Each job runs `web/arena_worker.py` as a subprocess (so Cancel can kill it and its pool workers). The
worker reports progress on stdout; the result is saved to web/runs/arena/<job id>.json together with the
request, and reloaded from there after a restart. Recorded sessions are served separately because they are big.
"""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time
import uuid

WEB = Path(__file__).resolve().parent
ROOT = WEB.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from round2.sim.r2sim import FIELDS, INTERVAL_LIMIT_MULTIPLE, SESSION_END_LIMITS  # noqa: E402
from round2.sim.run import TOXIC  # noqa: E402

ARENA_RUNS = WEB / "runs" / "arena"
UPLOAD_BOTS = WEB / "uploads" / "bots"
BOT_DIRS = [("candidates", ROOT / "round2" / "candidates"), ("strategies", ROOT / "round2" / "strategies"),
            ("opponents", ROOT / "round2" / "opponents"), ("kit", ROOT / "round2" / "kit"),
            ("uploaded", UPLOAD_BOTS)]
PREFIX_GROUPS = ("price", "risk", "info", "hyb")
MAX_BOTS = 60
JOBS = {}
LOCK = threading.Lock()


def list_bots():
    """Every bot file the Arena can use: [{path, name, group, folder}], candidates grouped by prefix."""
    out = []
    for folder, d in BOT_DIRS:
        if not d.is_dir():
            continue
        for p in sorted(d.glob("*.py")):
            if p.name.startswith("_"):
                continue
            try:
                if "class Dealer" not in p.read_text(encoding="utf-8", errors="replace"):
                    continue                      # not a bot (e.g. kit/r2_exchange.py)
            except OSError:
                continue
            group = folder
            if folder == "candidates":
                head = p.stem.split("_", 1)[0]
                group = "candidates/" + (head if head in PREFIX_GROUPS else "other")
            out.append({"path": str(p.relative_to(ROOT)).replace("\\", "/"), "name": p.stem,
                        "group": group, "folder": folder})
    return out


def options():
    return {"fields": list(FIELDS), "toxic": list(TOXIC), "bots": list_bots(),
            "limits": {k: {"end": v, "interval": v * INTERVAL_LIMIT_MULTIPLE} for k, v in SESSION_END_LIMITS.items()}}


def save_upload(name, text):
    UPLOAD_BOTS.mkdir(parents=True, exist_ok=True)
    stem = re.sub(r"[^A-Za-z0-9_.-]", "_", Path(name).stem)[:60] or "upload"
    if "class Dealer" not in text:
        raise ValueError("the file must define a class Dealer")
    path = UPLOAD_BOTS / (stem + ".py")
    path.write_text(text, encoding="utf-8")
    return str(path.relative_to(ROOT)).replace("\\", "/")


def _floats(text, n=2):
    parts = [float(x) for x in str(text).split(",")]
    if len(parts) != n:
        raise ValueError("expected two numbers like 0.03,0.30")
    return parts


def _pick(chosen, universe, what):
    chosen = list(chosen or [])
    if "all" in chosen:
        return list(universe)
    for c in chosen:
        if c not in universe:
            raise ValueError(f"unknown {what} {c!r}")
    return chosen


def _persist(job):
    ARENA_RUNS.mkdir(parents=True, exist_ok=True)
    keep = {k: job[k] for k in ("id", "name", "created", "status", "cfg", "log", "done", "total", "finished")}
    if "result" in job:
        keep["result"] = job["result"]
    (ARENA_RUNS / f"{job['id']}.json").write_text(json.dumps(keep), encoding="utf-8")


def start(body, resolve):
    """Validate the request, start the worker, return the job id."""
    bots_in = body.get("bots") or []
    if not 1 <= len(bots_in) <= MAX_BOTS:
        raise ValueError(f"pick between 1 and {MAX_BOTS} bots")
    bots, used = [], {}
    for b in bots_in:
        path = resolve(b["path"])
        if not path.is_file():
            raise ValueError(f"no such bot: {b['path']}")
        params = json.loads(b.get("params") or "{}")
        if not isinstance(params, dict):
            raise ValueError("params must be a JSON object")
        label = path.stem + ("" if not params else " " + json.dumps(params, separators=(",", ":")))
        used[label] = used.get(label, 0) + 1
        if used[label] > 1:
            label += f" #{used[label]}"
        bots.append([label, str(path), params])
    fields = _pick(body.get("fields") or ["mixed"], FIELDS, "field")
    toxic = _pick(body.get("toxic") or ["clean"], TOXIC, "customer situation")
    scenarios = [[f, t] for f in fields for t in toxic]
    mode = body.get("mode", "pit")
    if mode not in ("pit", "heats"):
        raise ValueError("mode must be pit or heats")
    sessions = max(1, int(body.get("sessions", 40)))
    kwargs = {"sessions": sessions, "seed0": int(body.get("seed0", 1)), "source": body.get("source", "synth"),
              "mode": mode, "heat_size": max(2, int(body.get("heat_size", 8))),
              "intervals": max(1, int(body.get("intervals", 20))), "rfqs": max(0, int(body.get("rfqs", 50))),
              "limit_offset": _floats(body.get("limit_offset", "0.03,0.30")),
              "field_mult": float(body.get("field_mult", 1.0)), "record": max(0, min(10, int(body.get("record", 2)))),
              "jobs": int(body.get("jobs", 0)),
              "round_sessions": max(1, int(body.get("round_sessions", 100)))}
    if kwargs["source"] not in ("synth", "replay") and not kwargs["source"].startswith("synth:"):
        raise ValueError("source must be synth, replay or synth:<scenario>")
    job_id = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
    name = (body.get("name") or "").strip() or \
        f"{len(bots)} bots · {len(scenarios)} scenario{'s' if len(scenarios) != 1 else ''} · {mode} · {sessions}"
    cfg = {"bots": [b[0] for b in bots], "bot_paths": [str(Path(b[1]).relative_to(ROOT)).replace("\\", "/") for b in bots],
           "scenarios": scenarios, **{k: v for k, v in kwargs.items() if k != "jobs"}}
    job = {"id": job_id, "name": name, "created": time.time(), "status": "running", "cfg": cfg, "log": [],
           "done": 0, "total": 0, "finished": None, "cancelled": False, "proc": None}
    with LOCK:
        JOBS[job_id] = job
    ARENA_RUNS.mkdir(parents=True, exist_ok=True)
    spec = ARENA_RUNS / f"{job_id}.job.json"
    out = ARENA_RUNS / f"{job_id}.result.json"
    spec.write_text(json.dumps({"bots": bots, "scenarios": scenarios, "kwargs": kwargs, "out": str(out)}), encoding="utf-8")
    threading.Thread(target=_run, args=(job, spec, out), daemon=True).start()
    return job_id


def _kill(proc):
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
        else:
            proc.kill()
    except Exception:  # noqa: BLE001
        pass


def _run(job, spec, out):
    try:
        env = {**os.environ, "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"}
        proc = subprocess.Popen([sys.executable, "-u", str(WEB / "arena_worker.py"), str(spec)], cwd=ROOT, env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        job["proc"] = proc
        for line in proc.stdout:
            line = line.rstrip()
            if line.startswith("PROGRESS "):
                _, d, t = line.split()
                job["done"], job["total"] = int(d), int(t)
            elif line and line != "DONE":
                job["log"].append(line)
                del job["log"][:-200]
        proc.wait()
        if job["cancelled"]:
            job["status"] = "cancelled"
        elif proc.returncode == 0 and out.is_file():
            job["result"] = json.loads(out.read_text(encoding="utf-8"))
            job["status"] = "done"
        else:
            job["status"] = "failed"
            job["log"].append(f"worker exited with code {proc.returncode}")
    except Exception as exc:  # noqa: BLE001
        job["status"] = "failed"
        job["log"].append(repr(exc))
    finally:
        job["finished"] = time.time()
        job["proc"] = None
        for f in (spec, out):
            try:
                f.unlink()
            except OSError:
                pass
        _persist(job)


def cancel(job_id):
    job = JOBS.get(job_id)
    if job and job["status"] == "running":
        job["cancelled"] = True
        if job.get("proc"):
            _kill(job["proc"])


def _load(job_id):
    p = ARENA_RUNS / f"{job_id}.json"
    if not p.is_file():
        return None
    job = json.loads(p.read_text(encoding="utf-8"))
    if job.get("status") == "running":
        job["status"] = "interrupted"
    return job


def get_job(job_id):
    return JOBS.get(job_id) or _load(job_id)


def job_view(job):
    """The run without its recorded sessions (fetched on demand)."""
    res = job.get("result")
    view = {k: job.get(k) for k in ("id", "name", "created", "status", "cfg", "log", "done", "total", "finished")}
    if res:
        view["result"] = {k: v for k, v in res.items() if k != "recorded"}
        view["recorded"] = [{"i": i, "scenario": r["scenario"], "seed": r["seed"], "bots": r["bots"]}
                            for i, r in enumerate(res.get("recorded", []))]
    return view


def recorded_view(job, index):
    rec = (job.get("result") or {}).get("recorded", [])
    if not 0 <= index < len(rec):
        return None
    r = rec[index]
    t = r["trace"]
    bots = r["bots"]
    pv = t["pv"] + [(t["pv"][-1] + 1) if t["pv"] else 1]
    settle = r["settle"]
    fills = {b: [] for b in bots}
    for tr in r["trades"]:
        if tr["label"] in fills:
            fills[tr["label"]].append({"pv": tr["price_version"], "iv": tr["interval_id"], "product": tr["product_id"],
                                       "side": tr["side"], "qty": tr["quantity"], "price": tr["price"],
                                       "source": tr["counterparty"], "pos_after": tr["position_after"]})
    return {"scenario": r["scenario"], "seed": r["seed"], "bots": bots, "pv": pv,
            "prices": {p: [x[p] for x in t["prices"]] + [settle[p]] for p in "ABCDE"},
            "pnl": {b: vals + [vals[-1] if vals else 0] for b, vals in t["pnl"].items()},
            "pos": {b: {p: [x[p] for x in rows] + [rows[-1][p] if rows else 0] for p in "ABCDE"}
                    for b, rows in t["pos"].items()},
            "fills": fills, "limits": options()["limits"]}


def list_jobs():
    seen, out = set(), []
    for job in list(JOBS.values()):
        seen.add(job["id"])
        out.append(job)
    if ARENA_RUNS.is_dir():
        for p in sorted(ARENA_RUNS.glob("*.json"), reverse=True):
            if p.name.endswith((".job.json", ".result.json")) or p.stem in seen:
                continue
            try:
                j = _load(p.stem)
            except (OSError, ValueError):
                continue
            if j:
                out.append(j)
    out.sort(key=lambda j: -j["created"])
    return [{"id": j["id"], "name": j["name"], "status": j["status"], "created": j["created"],
             "done": j.get("done", 0), "total": j.get("total", 0), "bots": len(j["cfg"]["bots"])} for j in out]

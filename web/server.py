"""Local dashboard: Arena (many bots in one Round 2 simulation), Backtest (paired runs) and the data explorer.

    python web/server.py            # then open http://127.0.0.1:8000

Standard library only (plus numpy and the kit itself). Everything runs on the in-memory Round 2 simulator
(round2/sim/r2sim.py) through web/r2_backend.py (Backtest) and web/arena_backend.py (Arena).
"""
import argparse
import json
from pathlib import Path
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

WEB = Path(__file__).resolve().parent
ROOT = WEB.parent
sys.path.insert(0, str(WEB))
from analyze import dataset_summary  # noqa: E402
import arena_backend  # noqa: E402
import r2_backend  # noqa: E402

STATIC = WEB / "static"
RUNS = WEB / "runs"
UPLOADS = WEB / "uploads"
<<<<<<< HEAD
STRATEGIES = ROOT / "strategies"
DATA_DIRS = [ROOT / "demo", ROOT / "data", ROOT / "round2" / "data", UPLOADS]
=======
# Dealer files listed in the dashboard (paths relative to the repo root).
STRATEGY_DIRS = [ROOT / "round2" / "candidates", ROOT / "round2" / "strategies", ROOT / "round2" / "opponents",
                 ROOT / "round2" / "kit"]
# Price and rules CSVs; the first folder's first file is the default.
DATA_DIRS = [ROOT / "round2" / "data", UPLOADS]
>>>>>>> main
TYPES = {".html": "text/html", ".js": "application/javascript", ".css": "text/css", ".json": "application/json",
         ".svg": "image/svg+xml"}


def safe_name(name, suffix):
    stem = re.sub(r"[^A-Za-z0-9_.-]", "_", Path(name).stem)[:60] or "upload"
    return stem + suffix


def csv_files():
    """(data files, rules files) found in the data folders, told apart by their header."""
    data, rules = [], []
    for folder in DATA_DIRS:
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.csv")):
            head = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()[:1]
            head = head[0].strip().lower() if head else ""
<<<<<<< HEAD
            folder_label = str(path.parent.relative_to(ROOT)).replace("\\", "/")
            entry = {"name": path.name, "path": str(path.relative_to(ROOT)).replace("\\", "/"), "folder": folder_label}
=======
            entry = {"name": path.name, "path": str(path.relative_to(ROOT)).replace("\\", "/"),
                     "folder": str(folder.relative_to(ROOT)).replace("\\", "/")}
>>>>>>> main
            if head.startswith("time_s"):
                data.append(entry)
            elif head.replace(" ", "").startswith("product,settlement"):
                rules.append(entry)
    return data, rules


def resolve(relative, folders=None):
    """A path under the kit root, refusing anything that escapes it."""
    path = (ROOT / relative).resolve()
    if ROOT not in path.parents:
        raise ValueError("path outside the kit")
    return path


def strategy_files():
<<<<<<< HEAD
    dirs = [STRATEGIES, ROOT / "round2" / "strats"]
    found = []
    for d in dirs:
        if d.is_dir():
            for p in d.rglob("*.py"):
                if not p.name.startswith("_") and "__pycache__" not in p.parts:
                    found.append(str(p.relative_to(ROOT)).replace("\\", "/"))
    return sorted(set(found))


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def run_job(job_id, cfg):
    job = JOBS[job_id]
    job_dir = RUNS / job_id
    is_fast = cfg.get("fast", True)
    try:
        for index, seed in enumerate(cfg["seeds"]):
            out = job_dir / f"seed_{seed}"
            if is_fast:
                job["log"].append(f"\n===== seed {seed} ({index + 1}/{len(cfg['seeds'])}) [FAST ENGINE] =====")
                code, fast_logs = fast_backtest_session(cfg["bot"], cfg["params"], seed, cfg, out)
                for line in fast_logs:
                    job["log"].append(line)
                if code != 0 or not (out / "results.json").is_file():
                    job["failed_seeds"].append(seed)
                    job["log"].append(f"seed {seed}: fast runner failed")
                    if index == 0:
                        break
                    continue
                job["done_seeds"].append(seed)
            else:
                command = [sys.executable, "-u", str(ROOT / "demo" / "run_demo.py"), "--bot", cfg["bot"],
                           "--params", json.dumps(cfg["params"]), "--opponents", str(cfg["opponents"]),
                           "--intervals", str(cfg["intervals"]), "--seed", str(seed), "--start-row", str(cfg["start_row"]),
                           "--rfqs", str(cfg["rfqs"]), "--data", cfg["data"], "--rules", cfg["rules"],
                           "--port", str(free_port()), "--output", str(out),
                           "--opponent-edges", cfg["opp_edges"]]
                if cfg["opp_bot"]:
                    command += ["--opponent-bot", cfg["opp_bot"]]
                if cfg["interval"]:
                    command += ["--interval", str(cfg["interval"])]
                if cfg["products"]:
                    command += ["--products", json.dumps(cfg["products"])]
                job["log"].append(f"\n===== seed {seed} ({index + 1}/{len(cfg['seeds'])}) =====")
                proc = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        text=True, encoding="utf-8", errors="replace",
                                        env={**__import__("os").environ, "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"})
                job["proc"] = proc
                for line in proc.stdout:
                    job["log"].append(line.rstrip())
                proc.wait()
                if job.get("cancelled"):
                    job["status"] = "cancelled"
                    return
                if not (out / "results.json").is_file():
                    job["failed_seeds"].append(seed)
                    job["log"].append(f"seed {seed}: no results (the bot or pre-flight failed; see the log above)")
                    if index == 0:
                        break
                    continue
                analysis = analyze_session(out)
                analysis["seed"] = seed
                analysis["exit_code"] = proc.returncode
                (out / "analysis.json").write_text(json.dumps(analysis))
                job["done_seeds"].append(seed)
        job["status"] = "done" if job["done_seeds"] else "failed"
    except Exception as exc:     # surfaced in the UI rather than killing the server
        job["log"].append(f"SERVER ERROR: {exc!r}")
        job["status"] = "failed"
    finally:
        job["proc"] = None
        meta = {"id": job_id, "name": cfg["label"], "status": job["status"], "created": job["created"],
                "seeds": job["done_seeds"], "cfg": cfg, "log": job["log"]}
        (job_dir / "meta.json").write_text(json.dumps(meta))


def start_job(body):
    label = (body.get("name") or "dealer").strip()
    if body.get("source"):
        UPLOADS.mkdir(exist_ok=True)
        path = UPLOADS / safe_name(label, ".py")
        path.write_text(body["source"], encoding="utf-8")
        bot = str(path)
    else:
        bot = str(resolve(body["strategy"]))
    seeds = [int(s) for s in re.split(r"[,\s]+", str(body.get("seeds") or "42").strip()) if s][:10] or [42]
    params = body.get("params") or {}
    if isinstance(params, str):
        params = json.loads(params or "{}")
    cfg = {"label": label, "bot": bot, "params": params, "seeds": seeds,
           "opponents": int(body.get("opponents", 2)), "intervals": int(body.get("intervals", 12)),
           "interval": float(body["interval"]) if body.get("interval") else None,
           "start_row": int(body.get("start_row", 0)), "rfqs": int(body.get("rfqs", 3)),
           "data": str(resolve(body["data"])), "rules": str(resolve(body["rules"])),
           "products": json.loads(body["products"]) if body.get("products") else {},
           "opp_edges": str(body.get("opp_edges") or "0.03,0.20"),
           "opp_bot": str(resolve(body["opp_bot"])) if body.get("opp_bot") else "",
           "fast": bool(body.get("fast", True))}
    job_id = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
    (RUNS / job_id).mkdir(parents=True, exist_ok=True)
    JOBS[job_id] = {"id": job_id, "status": "running", "log": [], "done_seeds": [], "failed_seeds": [],
                    "created": time.time(), "cfg": cfg, "proc": None}
    threading.Thread(target=run_job, args=(job_id, cfg), daemon=True).start()
    return job_id


def job_view(job_id):
    if job_id in JOBS:
        j = JOBS[job_id]
        return {"id": job_id, "status": j["status"], "log": j["log"][-400:], "seeds": j["done_seeds"],
                "total_seeds": len(j["cfg"]["seeds"]), "name": j["cfg"]["label"]}
    meta = RUNS / job_id / "meta.json"
    if meta.is_file():
        m = json.loads(meta.read_text())
        return {"id": job_id, "status": m["status"], "log": m["log"][-400:], "seeds": m["seeds"],
                "total_seeds": len(m["cfg"]["seeds"]), "name": m["name"]}
    return None


def list_runs():
=======
>>>>>>> main
    out = []
    for folder in STRATEGY_DIRS:
        if folder.is_dir():
            out += sorted(str(p.relative_to(ROOT)).replace("\\", "/") for p in folder.rglob("*.py")
                          if not p.name.startswith("_") and "__pycache__" not in p.parts)
    return out


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith("text") or "json" in ctype else ""))
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        try:
            if url.path == "/api/files":
                data, rules = csv_files()
                return self.send(200, {"data": data, "rules": rules, "strategies": strategy_files()})
            if url.path == "/api/dataset":
                path = resolve(q["data"])
                rules = resolve(q["rules"]) if q.get("rules") else None
                return self.send(200, dataset_summary(path, rules))
            if url.path == "/api/arena/options":
                return self.send(200, arena_backend.options())
            if url.path == "/api/arena/runs":
                return self.send(200, arena_backend.list_jobs())
            if url.path.startswith("/api/arena/run/"):
                parts = url.path.split("/")
                job_id = parts[4] if len(parts) > 4 else ""
                if not re.fullmatch(r"[\w-]+", job_id):
                    return self.send(400, {"error": "bad id"})
                job = arena_backend.get_job(job_id)
                if not job:
                    return self.send(404, {"error": "unknown arena run"})
                if len(parts) > 5 and parts[5] == "recorded":
                    view = arena_backend.recorded_view(job, int(q["i"]))
                    return self.send(200, view) if view else self.send(404, {"error": "session not recorded"})
                return self.send(200, arena_backend.job_view(job))
            if url.path == "/api/r2/options":
                return self.send(200, r2_backend.options())
            if url.path == "/api/r2/runs":
                return self.send(200, r2_backend.list_jobs())
            if url.path.startswith("/api/r2/run/"):
                parts = url.path.split("/")
                job_id = parts[4] if len(parts) > 4 else ""
                if not re.fullmatch(r"[\w-]+", job_id):
                    return self.send(400, {"error": "bad id"})
                job = r2_backend.get_job(job_id)
                if not job:
                    return self.send(404, {"error": "unknown run"})
                if len(parts) > 5 and parts[5] == "session":
                    view = r2_backend.session_view(job, q["field"], q["toxic"], int(q["seed"]))
                    return self.send(200, view) if view else self.send(404, {"error": "session not recorded"})
                return self.send(200, r2_backend.job_view(job))
            if url.path == "/api/strategy":
                return self.send(200, {"source": resolve(q["path"]).read_text(encoding="utf-8")})
            rel = "index.html" if url.path in ("", "/") else url.path.lstrip("/")
            path = (STATIC / rel).resolve()
            if STATIC not in path.parents or not path.is_file():
                return self.send(404, {"error": "not found"})
            return self.send(200, path.read_bytes(), TYPES.get(path.suffix, "application/octet-stream"))
        except Exception as exc:
            return self.send(400, {"error": str(exc)})

    def do_POST(self):
        url = urlparse(self.path)
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            if url.path == "/api/arena/run":
                return self.send(200, {"id": arena_backend.start(body, resolve)})
            if url.path.startswith("/api/arena/run/") and url.path.endswith("/cancel"):
                arena_backend.cancel(url.path.split("/")[4])
                return self.send(200, {"ok": True})
            if url.path == "/api/arena/upload_bot":
                return self.send(200, {"path": arena_backend.save_upload(body["name"], body["text"])})
            if url.path == "/api/r2/run":
                return self.send(200, {"id": r2_backend.start(body, resolve)})
            if url.path.startswith("/api/r2/run/") and url.path.endswith("/cancel"):
                job = r2_backend.JOBS.get(url.path.split("/")[4])
                if job and job["status"] == "running":
                    job["cancelled"] = True
                return self.send(200, {"ok": True})
            if url.path == "/api/upload_csv":
                UPLOADS.mkdir(exist_ok=True)
                path = UPLOADS / safe_name(body["name"], ".csv")
                path.write_text(body["text"], encoding="utf-8")
                return self.send(200, {"path": str(path.relative_to(ROOT)).replace("\\", "/")})
            return self.send(404, {"error": "not found"})
        except Exception as exc:
            return self.send(400, {"error": str(exc)})


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8000)
    args = p.parse_args()
    RUNS.mkdir(exist_ok=True)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"Dashboard on http://127.0.0.1:{args.port}  (Ctrl+C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

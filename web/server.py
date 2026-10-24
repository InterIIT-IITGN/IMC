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
# Dealer files listed in the dashboard (paths relative to the repo root).
STRATEGY_DIRS = [ROOT / "round2" / "strategies", ROOT / "round2" / "candidates", ROOT / "round2" / "opponents",
                 ROOT / "round2" / "kit", ROOT / "strategies"]
# Price and rules CSVs; the first folder's first file is the default.
DATA_DIRS = [ROOT / "round2" / "data", ROOT / "data", ROOT / "demo", UPLOADS]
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
            entry = {"name": path.name, "path": str(path.relative_to(ROOT)).replace("\\", "/"),
                     "folder": str(folder.relative_to(ROOT)).replace("\\", "/")}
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
    out = []
    for folder in STRATEGY_DIRS:
        if folder.is_dir():
            out += sorted(str(p.relative_to(ROOT)).replace("\\", "/") for p in folder.rglob("*.py")
                          if not p.name.startswith("_") and "__pycache__" not in p.parts)
    return sorted(set(out))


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

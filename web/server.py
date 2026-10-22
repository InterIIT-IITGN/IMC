"""Local dashboard: browse a round's price data, and backtest dealers.

    python web/server.py            # then open http://127.0.0.1:8000

Standard library only (plus numpy and the kit itself). The "Round 2" tab runs the in-memory Round 2
simulator (round2/sim/r2sim.py, through web/r2_backend.py). The Round 1 tabs run `demo/run_demo.py`
(or the fast in-memory engine) with two products and no interval limits.
"""
import argparse
import csv
import json
import os
import re
import shutil
import socket
import statistics as _st
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

WEB = Path(__file__).resolve().parent
ROOT = WEB.parent
sys.path.insert(0, str(WEB))
from analyze import analyze_session, dataset_summary  # noqa: E402
from fast_backend import fast_arena_session, fast_backtest_session  # noqa: E402
import r2_backend  # noqa: E402

STATIC = WEB / "static"
RUNS = WEB / "runs"
ARENA_RUNS = WEB / "arena_runs"
UPLOADS = WEB / "uploads"
# Dealer files listed in the dashboard (paths relative to the repo root).
STRATEGY_DIRS = [ROOT / "round2" / "strategies", ROOT / "round2" / "opponents", ROOT / "round2" / "kit",
                 ROOT / "round1" / "strategies", ROOT / "round1" / "sim_arena"]
# Price and rules CSVs; the first folder's first file is the default.
DATA_DIRS = [ROOT / "round2" / "data", ROOT / "demo", ROOT / "data", UPLOADS]
TYPES = {".html": "text/html", ".js": "application/javascript", ".css": "text/css", ".json": "application/json",
         ".svg": "image/svg+xml"}

JOBS = {}
JOBS_LOCK = threading.Lock()
ARENA_JOBS = {}
ARENA_MAX_BOTS = 40
SIM_FIELD_DIR = ROOT / "round1" / "sim_arena"


# ---------------------------------------------------------------------------
# Arena helpers
# ---------------------------------------------------------------------------

def _arena_edge_from_trades(trades_path):
    """Return {dealer_id: total customer markup} from a trades.csv file."""
    edges = {}
    try:
        with open(trades_path, newline="") as fh:
            for row in csv.DictReader(fh):
                if row.get("counterparty") != "customer":
                    continue
                did = row["dealer_id"]
                sign = 1 if row["side"] == "SELL" else -1
                try:
                    e = sign * (float(row["price"]) - float(row["reference_price"])) * float(row["quantity"])
                    edges[did] = edges.get(did, 0.0) + e
                except (KeyError, ValueError):
                    pass
    except (FileNotFoundError, OSError):
        pass
    return edges


def _arena_session(bots, params_list, seed, row, cfg):
    """Run one session with all bots as dealers. Returns {bot_index: stats} or {"error": msg}."""
    out = Path(tempfile.mkdtemp(prefix="arena_web_"))
    port = free_port()
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1",
           "RFQ_DEMO_DATA": cfg["data"], "RFQ_DEMO_RULES": cfg["rules"],
           "RFQ_DEMO_START": str(row), "RFQ_DEMO_SEED": str(seed),
           "RFQ_DEMO_RFQS": str(cfg["rfqs"]), "RFQ_ARENA_DEALERS": str(len(bots))}
    n = len(bots)
    exchange_cmd = [sys.executable, "-u", "-m", "rfq.exchange", "--config", "demo.arena_exchange",
                    "--rounds", str(cfg["intervals"]), "--port", str(port), "--output", str(out),
                    "--wait-for-dealers", str(n), "--start-timeout", str(max(60, 4 * n)),
                    "--interval", str(cfg.get("interval", "1"))]
    runner_base = [sys.executable, "-u", "-m", "rfq.runner", "--url", f"ws://127.0.0.1:{port}"]
    processes, error = [], None
    try:
        exchange = subprocess.Popen(exchange_cmd, cwd=ROOT, env=env,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        processes.append(exchange)
        ready = False
        for line in exchange.stdout:
            if line.startswith("READY"):
                ready = True
                break
        if not ready:
            error = "exchange did not start"
        else:
            for i, (bot, params) in enumerate(zip(bots, params_list)):
                cmd = runner_base + ["--file", str(bot), "--id", f"dealer_{i + 1}",
                                     "--token", f"local-{i + 1}", "--params", json.dumps(params)]
                processes.append(subprocess.Popen(cmd, cwd=ROOT, env=env,
                                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
            for _ in exchange.stdout:
                pass
            exchange.wait(timeout=300)
            for p in processes[1:]:
                try:
                    p.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    p.terminate()
    except subprocess.TimeoutExpired:
        error = "timed out"
    except Exception as exc:
        error = str(exc)
    finally:
        for p in processes:
            if p.poll() is None:
                p.terminate()
        for p in processes:
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()

    if error:
        shutil.rmtree(out, ignore_errors=True)
        return {"error": error}

    try:
        raw = json.loads((out / "results.json").read_text())
        if raw.get("status") != "completed":
            return {"error": f"status={raw.get('status')}"}
        all_r = raw["results"]
        edges = _arena_edge_from_trades(out / "trades.csv")
        ranking = sorted(all_r, key=lambda k: -all_r[k]["pnl"])
    except Exception as exc:
        return {"error": str(exc)}
    finally:
        shutil.rmtree(out, ignore_errors=True)

    result = {}
    for i in range(n):
        did = f"dealer_{i + 1}"
        r = all_r.get(did)
        if r is None:
            continue
        rank = ranking.index(did) + 1
        result[i] = {"pnl": r["pnl"], "rank": rank, "first": rank == 1,
                     "cust": r["customer_trades"], "exch": r["exchange_trades"],
                     "fees": r["fees_paid"], "pen": r["penalties_paid"],
                     "notional": r["customer_notional"], "edge": edges.get(did, 0.0)}
    return result


def _arena_aggregate(bot_sessions):
    pnl = [r["pnl"] for r in bot_sessions]
    if not pnl:
        return {"n": 0}
    m = _st.mean(pnl)
    sd = _st.pstdev(pnl) if len(pnl) > 1 else 0.0
    return {
        "n": len(pnl), "mean_pnl": round(m, 4), "sd_pnl": round(sd, 4),
        "se_pnl": round(sd / len(pnl) ** 0.5, 4) if pnl else 0.0,
        "median_pnl": round(_st.median(pnl), 4),
        "min_pnl": round(min(pnl), 4), "max_pnl": round(max(pnl), 4),
        "win_rate": round(sum(r["first"] for r in bot_sessions) / len(pnl), 4),
        "mean_rank": round(_st.mean(r["rank"] for r in bot_sessions), 3),
        "mean_cust": round(_st.mean(r["cust"] for r in bot_sessions), 2),
        "total_cust": sum(r["cust"] for r in bot_sessions),
        "mean_notional": round(_st.mean(r["notional"] for r in bot_sessions), 2),
        "total_notional": round(sum(r["notional"] for r in bot_sessions), 2),
        "mean_edge": round(_st.mean(r["edge"] for r in bot_sessions), 4),
        "mean_fees": round(_st.mean(r["fees"] for r in bot_sessions), 4),
        "mean_pen": round(_st.mean(r["pen"] for r in bot_sessions), 4),
    }


def _arena_build_view(job_id, job_data):
    n_bots = len(job_data["cfg"]["bots"])
    sessions = job_data.get("sessions", [])
    per_bot = {i: [s[i] for s in sessions if i in s] for i in range(n_bots)}
    pnl_series = {str(i): [r["pnl"] for r in per_bot[i]] for i in range(n_bots)}
    notional_series = {str(i): [r["notional"] for r in per_bot[i]] for i in range(n_bots)}
    cust_series = {str(i): [r["cust"] for r in per_bot[i]] for i in range(n_bots)}
    stats = {str(i): _arena_aggregate(per_bot[i]) for i in range(n_bots)}
    return {"notional_series": notional_series, "cust_series": cust_series, "id": job_id, "status": job_data["status"], "log": job_data.get("log", [])[-400:],
            "done": job_data["done"], "total": job_data["total"],
            "bots": job_data["cfg"]["bots"], "stats": stats, "pnl_series": pnl_series,
            "kind": job_data["cfg"].get("kind", "arena"), "labels": job_data["cfg"].get("labels")}


def _arena_view(job_id):
    if job_id in ARENA_JOBS:
        return _arena_build_view(job_id, ARENA_JOBS[job_id])
    meta = ARENA_RUNS / job_id / "meta.json"
    if meta.is_file():
        return json.loads(meta.read_text())
    return None


def list_arenas(kind="arena"):
    out = []
    for meta in sorted(ARENA_RUNS.glob("*/meta.json"), reverse=True):
        try:
            m = json.loads(meta.read_text())
            if m.get("kind", "arena") != kind:
                continue
            bot_names = [Path(b).name for b in m.get("bots", [])]
            name = f"{bot_names[0]} vs field of {len(bot_names) - 1}" if kind == "sim" else " vs ".join(bot_names)
            out.append({"id": m["id"], "name": name,
                        "status": m["status"], "done": m.get("done", 0), "total": m.get("total", 0)})
        except (ValueError, KeyError):
            continue
    for job_id, j in ARENA_JOBS.items():
        if j["status"] == "running" and j["cfg"].get("kind", "arena") == kind:
            bot_names = [Path(b).name for b in j["cfg"]["bots"]]
            name = f"{bot_names[0]} vs field of {len(bot_names) - 1}" if kind == "sim" else " vs ".join(bot_names)
            out.insert(0, {"id": job_id, "name": name,
                           "status": "running", "done": j["done"], "total": j["total"]})
    return out


def run_arena_job(job_id, cfg):
    job = ARENA_JOBS[job_id]
    bots = [Path(b) for b in cfg["bots"]]
    params = cfg.get("params", {})
    # In a sim-arena run the params belong to the user's bot (slot 0) only; the field uses its defaults.
    params_list = [params] + [{}] * (len(bots) - 1) if cfg.get("kind") == "sim" else [params] * len(bots)
    names = [Path(b).name for b in cfg["bots"]]
    tasks = [(s, r) for s in cfg["seeds"] for r in cfg["rows"]]
    job["total"] = len(tasks)
    is_fast = cfg.get("fast", True)
    try:
        for i, (seed, row) in enumerate(tasks):
            if job.get("cancelled"):
                job["status"] = "cancelled"
                break
            if is_fast:
                result = fast_arena_session(bots, params_list, seed, row, cfg)
            else:
                result = _arena_session(bots, params_list, seed, row, cfg)
            job["done"] = i + 1
            if "error" not in result:
                job["sessions"].append(result)
                parts = "  ".join(f"{names[k]}={result[k]['pnl']:+.2f}"
                                  for k in sorted(result) if k < len(names))
                job["log"].append(f"[{i + 1}/{len(tasks)}] seed={seed} row={row}  {parts}")
            else:
                job["failed"] += 1
                job["log"].append(f"[{i + 1}/{len(tasks)}] seed={seed} row={row}  ERROR: {result['error']}")
        if not job.get("cancelled"):
            job["status"] = "done" if job["sessions"] else "failed"
    except Exception as exc:
        job["log"].append(f"SERVER ERROR: {exc!r}")
        job["status"] = "failed"
    finally:
        save_dir = ARENA_RUNS / job_id
        save_dir.mkdir(parents=True, exist_ok=True)
        view = _arena_build_view(job_id, job)
        (save_dir / "meta.json").write_text(json.dumps(view))


def start_arena_job(body):
    slots = body.get("bots", [])
    if len(slots) < 2 or len(slots) > ARENA_MAX_BOTS:
        raise ValueError(f"arena needs 2 to {ARENA_MAX_BOTS} bot slots")
    bots = []
    for i, slot in enumerate(slots):
        if slot.get("source"):
            UPLOADS.mkdir(exist_ok=True)
            path = UPLOADS / safe_name(slot.get("name", f"arena_bot{i + 1}"), ".py")
            path.write_text(slot["source"], encoding="utf-8")
            bots.append(str(path))
        else:
            bots.append(str(resolve(slot["strategy"])))

    def parse_range(text):
        out = []
        for part in str(text or "").split(","):
            part = part.strip()
            if not part:
                continue
            if "-" in part and not part.lstrip().startswith("-"):
                try:
                    span, _, step = part.partition(":")
                    lo, _, hi = span.partition("-")
                    out += list(range(int(lo), int(hi) + 1, int(step or 1)))
                    continue
                except ValueError:
                    pass
            try:
                out.append(int(part))
            except ValueError:
                pass
        return out or [42]

    seeds = parse_range(body.get("seeds", "1-4"))[:100]
    rows = parse_range(body.get("rows", "0,300,600,900"))[:100]
    params = body.get("params") or {}
    if isinstance(params, str):
        params = json.loads(params or "{}")
    cfg = {"bots": bots, "params": params, "seeds": seeds, "rows": rows,
           "data": str(resolve(body["data"])), "rules": str(resolve(body["rules"])),
           "intervals": int(body.get("intervals", 12)), "interval": float(body.get("interval", 1)),
           "rfqs": int(body.get("rfqs", 3)), "fast": bool(body.get("fast", True)),
           "kind": body.get("kind", "arena"), "labels": body.get("labels")}
    job_id = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
    ARENA_JOBS[job_id] = {"id": job_id, "status": "running", "log": [],
                          "done": 0, "total": len(seeds) * len(rows),
                          "sessions": [], "failed": 0, "cancelled": False, "cfg": cfg}
    threading.Thread(target=run_arena_job, args=(job_id, cfg), daemon=True).start()
    return job_id


def sim_field():
    """The placeholder rivals in round1/sim_arena/: [{id, path, persona}], sorted by file name."""
    out = []
    for path in sorted(SIM_FIELD_DIR.glob("sa_*.py")):
        persona = path.stem
        try:
            for line in path.read_text(encoding="utf-8").splitlines():
                if "PERSONA:" in line:
                    persona = line.split("PERSONA:", 1)[1].strip().strip("\"' ")
                    break
        except OSError:
            pass
        out.append({"id": path.stem, "path": str(path.relative_to(ROOT)).replace("\\", "/"), "persona": persona})
    return out


def start_sim_job(body):
    """Your bot (slot 0) against the placeholder field. Reuses the arena job machinery."""
    field = {f["id"]: f for f in sim_field()}
    wanted = body.get("field")
    chosen = [field[i] for i in (wanted if wanted else field) if i in field]
    if not chosen:
        raise ValueError("pick at least one rival from the field")
    me = body.get("me") or {}
    if me.get("source"):
        slot = {"source": me["source"], "name": me.get("name", "my_bot")}
        label = Path(slot["name"]).stem
    elif me.get("strategy"):
        slot = {"strategy": me["strategy"]}
        label = Path(me["strategy"]).stem
    else:
        raise ValueError("choose or upload your bot")
    arena_body = dict(body)
    arena_body.update(kind="sim", bots=[slot] + [{"strategy": f["path"]} for f in chosen],
                      labels=[label] + [f["id"] for f in chosen])
    return start_arena_job(arena_body)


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
    return out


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
    out = []
    for meta in sorted(RUNS.glob("*/meta.json"), reverse=True):
        try:
            m = json.loads(meta.read_text())
            out.append({"id": m["id"], "name": m["name"], "status": m["status"], "seeds": m["seeds"],
                        "created": m["created"]})
        except (ValueError, KeyError):
            continue
    for job_id, j in JOBS.items():
        if j["status"] == "running":
            out.insert(0, {"id": job_id, "name": j["cfg"]["label"], "status": "running", "seeds": j["done_seeds"],
                           "created": j["created"]})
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
            if url.path == "/api/runs":
                return self.send(200, list_runs())
            if url.path == "/api/arenas":
                return self.send(200, list_arenas())
            if url.path == "/api/simfield":
                return self.send(200, sim_field())
            if url.path == "/api/simarenas":
                return self.send(200, list_arenas("sim"))
            if url.path.startswith("/api/arena/"):
                parts = url.path.split("/")
                job_id = parts[3] if len(parts) > 3 else ""
                if not re.fullmatch(r"[\w-]+", job_id):
                    return self.send(400, {"error": "bad id"})
                view = _arena_view(job_id)
                return self.send(200, view) if view else self.send(404, {"error": "unknown arena run"})
            if url.path.startswith("/api/run/"):
                parts = url.path.split("/")
                job_id = parts[3]
                if not re.fullmatch(r"[\w-]+", job_id):
                    return self.send(400, {"error": "bad id"})
                if len(parts) == 6 and parts[4] == "seed":
                    out = RUNS / job_id / f"seed_{int(parts[5])}"
                    if not (out / "results.json").is_file():
                        return self.send(404, {"error": "not found"})
                    if (out / "analysis.json").is_file():
                        analysis = json.loads((out / "analysis.json").read_text(encoding="utf-8"))
                    else:
                        analysis = analyze_session(out)
                    analysis["seed"] = int(parts[5])
                    return self.send(200, analysis)
                view = job_view(job_id)
                return self.send(200, view) if view else self.send(404, {"error": "unknown run"})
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
            if url.path == "/api/r2/run":
                return self.send(200, {"id": r2_backend.start(body, resolve)})
            if url.path.startswith("/api/r2/run/") and url.path.endswith("/cancel"):
                job = r2_backend.JOBS.get(url.path.split("/")[4])
                if job and job["status"] == "running":
                    job["cancelled"] = True
                return self.send(200, {"ok": True})
            if url.path == "/api/run":
                return self.send(200, {"id": start_job(body)})
            if url.path == "/api/arena":
                return self.send(200, {"id": start_arena_job(body)})
            if url.path == "/api/simarena":
                return self.send(200, {"id": start_sim_job(body)})
            if url.path.startswith("/api/arena/") and url.path.endswith("/cancel"):
                job = ARENA_JOBS.get(url.path.split("/")[3])
                if job and job["status"] == "running":
                    job["cancelled"] = True
                return self.send(200, {"ok": True})
            if url.path == "/api/upload_csv":
                UPLOADS.mkdir(exist_ok=True)
                path = UPLOADS / safe_name(body["name"], ".csv")
                path.write_text(body["text"], encoding="utf-8")
                return self.send(200, {"path": str(path.relative_to(ROOT)).replace("\\", "/")})
            if url.path.startswith("/api/run/") and url.path.endswith("/cancel"):
                job = JOBS.get(url.path.split("/")[3])
                if job and job.get("proc"):
                    job["cancelled"] = True
                    job["proc"].terminate()
                return self.send(200, {"ok": True})
            return self.send(404, {"error": "not found"})
        except Exception as exc:
            return self.send(400, {"error": str(exc)})


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8000)
    args = p.parse_args()
    RUNS.mkdir(exist_ok=True)
    ARENA_RUNS.mkdir(exist_ok=True)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"Dashboard on http://127.0.0.1:{args.port}  (Ctrl+C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

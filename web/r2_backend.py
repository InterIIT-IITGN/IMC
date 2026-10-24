"""Round 2 backtests for the dashboard, on the in-memory simulator (round2/sim/r2sim.py).

A job runs every (field scenario, toxic situation) x bot group x seed. Bot groups: one group with all bots
(arena) or one group per bot (separate: each bot plays the same sessions on its own, for paired
comparisons). The first `record` seeds keep per-tick series and trades for the drill-down charts.
Results are saved to web/runs/r2/<job id>.json.
"""
from concurrent.futures import ProcessPoolExecutor
import json
import math
import os
from pathlib import Path
import statistics as st
import sys
import threading
import time
import uuid

WEB = Path(__file__).resolve().parent
ROOT = WEB.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from round2.sim.r2sim import (FIELDS, INTERVAL_LIMIT_MULTIPLE, SESSION_END_LIMITS,  # noqa: E402
                              run_session)
from round2.sim.run import TOXIC  # noqa: E402

R2_RUNS = WEB / "runs" / "r2"
REPLAY_ROWS = 1201 - 205
JOBS = {}
STAT_KEYS = ["pnl", "edge_fair", "inventory", "exch_pnl", "penalties", "fees", "cust_units", "cust_trades"]


def options():
    """What the R2 form can choose from."""
    return {"fields": list(FIELDS), "toxic": list(TOXIC),
            "limits": {k: {"end": v, "interval": v * INTERVAL_LIMIT_MULTIPLE} for k, v in SESSION_END_LIMITS.items()}}


def _task(args):
    """One session in a worker process. Returns (key, dealers, meta, compact trace or None)."""
    key, bots, kw = args
    try:
        res = run_session(bots, **kw)
    except Exception as exc:  # noqa: BLE001
        return key, None, {"error": repr(exc)}, None
    trace = None
    if kw.get("record"):
        t = res["trace"]
        names = {f"dealer_{i}": label for i, (label, _, _) in enumerate(bots, 1)}
        fills = {label: [] for label in names.values()}
        for tr in res["trades"]:
            label = names.get(tr["dealer_id"])
            if label is None:
                continue
            fills[label].append({"pv": tr["price_version"], "iv": tr["interval_id"], "product": tr["product_id"],
                                 "side": tr["side"], "qty": tr["quantity"], "price": round(tr["price"], 4),
                                 "ref": round(tr["reference_price"], 4), "source": tr["counterparty"],
                                 "pos_after": tr["position_after"]})
        settle_pv = (t["pv"][-1] + 1) if t["pv"] else 1
        trace = {"pv": t["pv"] + [settle_pv],
                 "prices": {p: [round(x[p], 4) for x in t["prices"]] + [round(res["meta"]["settle"][p], 4)]
                            for p in "ABCDE"},
                 "pnl": {lab: [round(v, 3) for v in vals] + [round(res["dealers"][lab]["pnl"], 3)]
                         for lab, vals in t["pnl"].items()},
                 "pos": {lab: {p: [x[p] for x in rows] + [rows[-1][p] if rows else 0] for p in "ABCDE"}
                         for lab, rows in t["pos"].items()},
                 "fills": fills, "settle_pv": settle_pv,
                 "toxic_ids": res["meta"].get("toxic_ids", [])}
    for d in res["dealers"].values():
        d.pop("by_product", None)
    return key, res["dealers"], res["meta"], trace


def _mean_se(v):
    if not v:
        return None, None
    return st.mean(v), (st.pstdev(v) / math.sqrt(len(v)) if len(v) > 1 else 0.0)


def summarise(job):
    """Per scenario: one row per bot with the run.py columns, plus paired differences vs the first bot."""
    cfg = job["cfg"]
    labels = [b[0] for b in cfg["bots"]]
    out = []
    for scen in cfg["scenarios"]:
        skey = f"{scen[0]}|{scen[1]}"
        rows = []
        per_bot = {}
        for (sk, g, seed), dealers in job["results"].items():
            if sk != skey or not dealers:
                continue
            for lab, d in dealers.items():
                per_bot.setdefault(lab, {})[seed] = d
        for lab in labels:
            sess = list(per_bot.get(lab, {}).values())
            if not sess:
                continue
            m, se = _mean_se([d["pnl"] for d in sess])
            row = {"bot": lab, "n": len(sess), "pnl": m, "se": se, "worst": min(d["pnl"] for d in sess),
                   "stopped": sum(1 for d in sess if d.get("stopped")),
                   "stop_reason": next((d["stopped"] for d in sess if d.get("stopped")), None),
                   "pen_interval": st.mean(d["pen_interval"] for d in sess),
                   "pen_end": st.mean(d["pen_end"] for d in sess)}
            for k in STAT_KEYS[1:]:
                row[k] = st.mean(d[k] for d in sess)
            units = sum(d["cust_units"] for d in sess)
            row["edge_per_unit"] = sum(d["edge_fair"] for d in sess) / units if units else None
            if "toxic_units" in sess[0]:
                row["toxic_units"] = st.mean(d["toxic_units"] for d in sess)
                row["toxic_pnl"] = st.mean(d["toxic_pnl"] for d in sess)
            rows.append(row)
        paired = []
        if len(labels) > 1 and labels[0] in per_bot:
            base = per_bot[labels[0]]
            for lab in labels[1:]:
                other = per_bot.get(lab, {})
                diff = [other[s]["pnl"] - base[s]["pnl"] for s in base if s in other]
                m, se = _mean_se(diff)
                paired.append({"bot": lab, "base": labels[0], "diff": m, "se": se,
                               "better": sum(1 for x in diff if x > 0), "n": len(diff)})
        out.append({"field": scen[0], "toxic": scen[1], "rows": rows, "paired": paired})
    return out


def session_view(job, field, toxic, seed):
    """Merge the recorded traces of every bot group for one (scenario, seed)."""
    skey = f"{field}|{toxic}"
    merged = None
    for (sk, g, sd), tr in job["traces"].items():
        if sk != skey or sd != seed or tr is None:
            continue
        if merged is None:
            merged = {k: tr[k] for k in ("pv", "prices", "settle_pv", "toxic_ids")}
            merged.update(pnl={}, pos={}, fills={})
        for k in ("pnl", "pos", "fills"):
            merged[k].update(tr[k])
    if merged is None:
        return None
    merged["limits"] = options()["limits"]
    return merged


def _key(k):
    return f"{k[0]}#{k[1]}#{k[2]}"


def _save(job):
    R2_RUNS.mkdir(parents=True, exist_ok=True)
    data = {"id": job["id"], "name": job["name"], "status": job["status"], "created": job["created"],
            "cfg": job["cfg"], "done": job["done"], "total": job["total"], "log": job["log"],
            "summary": job.get("summary"),
            "results": {_key(k): v for k, v in job["results"].items()},
            "traces": {_key(k): v for k, v in job["traces"].items() if v}}
    (R2_RUNS / f"{job['id']}.json").write_text(json.dumps(data))


def load_saved(job_id):
    path = R2_RUNS / f"{job_id}.json"
    if not path.is_file():
        return None
    data = json.loads(path.read_text())

    def unkey(s):
        a, b, c = s.split("#")
        return a, int(b), int(c)
    data["results"] = {unkey(k): v for k, v in data["results"].items()}
    data["traces"] = {unkey(k): v for k, v in data["traces"].items()}
    data["cfg"]["scenarios"] = [tuple(s) for s in data["cfg"]["scenarios"]]
    return data


def get_job(job_id):
    return JOBS.get(job_id) or load_saved(job_id)


def job_view(job):
    return {"id": job["id"], "name": job["name"], "status": job["status"], "done": job["done"],
            "total": job["total"], "log": job["log"][-200:], "summary": job.get("summary"),
            "cfg": {k: v for k, v in job["cfg"].items() if k != "bots"} | {"bots": [b[0] for b in job["cfg"]["bots"]]},
            "recorded": sorted({(k[0], k[2]) for k, v in job["traces"].items() if v})}


def list_jobs():
    out = []
    seen = set()
    for job_id, j in sorted(JOBS.items(), reverse=True):
        out.append({"id": job_id, "name": j["name"], "status": j["status"], "done": j["done"], "total": j["total"]})
        seen.add(job_id)
    if R2_RUNS.is_dir():
        for path in sorted(R2_RUNS.glob("*.json"), reverse=True):
            if path.stem in seen:
                continue
            try:
                d = json.loads(path.read_text())
                out.append({"id": d["id"], "name": d["name"], "status": d["status"], "done": d["done"],
                            "total": d["total"]})
            except (ValueError, KeyError, OSError):
                continue
    return out[:60]


def _run(job):
    cfg = job["cfg"]
    tasks = []
    groups = [cfg["bots"]] if cfg["arena"] or len(cfg["bots"]) == 1 else [[b] for b in cfg["bots"]]
    for field, tname in cfg["scenarios"]:
        toxic = TOXIC.get(tname)
        for g, group in enumerate(groups):
            for i, seed in enumerate(cfg["seeds"]):
                row = (seed * 97) % REPLAY_ROWS if cfg["source"] == "replay" else 0
                kw = dict(seed=seed, source=cfg["source"], start_row=row, field=field,
                          field_mult=cfg["field_mult"], intervals=cfg["intervals"], rfqs=cfg["rfqs"],
                          limit_offset=tuple(cfg["limit_offset"]), toxic=toxic, record=i < cfg["record"])
                tasks.append(((f"{field}|{tname}", g, seed), [tuple(b) for b in group], kw))
    job["total"] = len(tasks)
    job["log"].append(f"{len(tasks)} sessions: {len(cfg['scenarios'])} scenario(s) x {len(groups)} group(s) x "
                      f"{len(cfg['seeds'])} seed(s)")
    t0 = time.time()
    try:
        workers = max(1, min(cfg["jobs"], len(tasks)))
        if workers > 1:
            with ProcessPoolExecutor(max_workers=workers) as ex:
                for key, dealers, meta, trace in ex.map(_task, tasks):
                    _collect(job, key, dealers, meta, trace)
                    if job["cancelled"]:
                        ex.shutdown(cancel_futures=True)
                        break
        else:
            for t in tasks:
                _collect(job, *_task(t))
                if job["cancelled"]:
                    break
        job["summary"] = summarise(job)
        job["status"] = "cancelled" if job["cancelled"] else "done"
        job["log"].append(f"finished in {time.time() - t0:.1f} s")
    except Exception as exc:  # noqa: BLE001
        job["status"] = "failed"
        job["log"].append(f"SERVER ERROR: {exc!r}")
    finally:
        try:
            _save(job)
        except OSError as exc:
            job["log"].append(f"could not save the run: {exc!r}")


def _collect(job, key, dealers, meta, trace):
    job["done"] += 1
    if dealers is None:
        job["failed"] += 1
        job["log"].append(f"session {key} failed: {meta.get('error')}")
        return
    job["results"][key] = dealers
    if trace is not None:
        job["traces"][key] = trace


def parse_seeds(text, count, seed0):
    text = str(text or "").strip()
    if text:
        out = []
        for part in text.replace(" ", "").split(","):
            if "-" in part:
                lo, hi = part.split("-")
                out += list(range(int(lo), int(hi) + 1))
            elif part:
                out.append(int(part))
        return out[:2000]
    return list(range(seed0, seed0 + max(1, min(count, 2000))))


def start(body, resolve):
    """body: bots [{strategy|path, params}], seeds text or sessions+seed0, source, fields [], toxic [], ..."""
    bots = []
    for i, b in enumerate(body.get("bots") or []):
        path = resolve(b["strategy"])
        params = b.get("params") or {}
        if isinstance(params, str):
            params = json.loads(params or "{}")
        label = Path(b["strategy"]).stem
        if params:
            label += " " + json.dumps(params, separators=(",", ":"))
        while label in [x[0] for x in bots]:
            label += "'"
        bots.append([label, str(path), params])
    if not bots:
        raise ValueError("choose at least one bot")
    fields = body.get("fields") or ["mixed"]
    if fields == ["all"]:
        fields = list(FIELDS)
    toxic = body.get("toxic") or ["clean"]
    if toxic == ["all"]:
        toxic = list(TOXIC)
    for f in fields:
        if f not in FIELDS:
            raise ValueError(f"unknown field {f!r}")
    for t in toxic:
        if t not in TOXIC:
            raise ValueError(f"unknown toxic situation {t!r}")
    lo, hi = (float(x) for x in str(body.get("limit_offset") or "0.03,0.30").split(","))
    cfg = {"bots": bots, "seeds": parse_seeds(body.get("seeds"), int(body.get("sessions") or 20),
                                              int(body.get("seed0") or 1)),
           "source": body.get("source") or "synth", "scenarios": [(f, t) for f in fields for t in toxic],
           "arena": bool(body.get("arena")), "rfqs": int(body.get("rfqs") or 50),
           "intervals": int(body.get("intervals") or 20), "field_mult": float(body.get("field_mult") or 1.0),
           "limit_offset": [lo, hi], "record": max(0, min(int(body.get("record") or 5), 20)),
           "jobs": int(body.get("jobs") or max(1, (os.cpu_count() or 2) - 1))}
    job_id = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
    name = " vs ".join(b[0] for b in bots)[:80]
    job = {"id": job_id, "name": name, "status": "running", "created": time.time(), "cfg": cfg, "done": 0,
           "total": 0, "failed": 0, "log": [], "results": {}, "traces": {}, "cancelled": False}
    JOBS[job_id] = job
    threading.Thread(target=_run, args=(job,), daemon=True).start()
    return job_id

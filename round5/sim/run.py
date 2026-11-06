"""Evaluate bots in the fast simulator (paired: every bot plays the same seeds / windows), in parallel.

    python round5/sim/run.py BOT[:{json}] [BOT ...] --source replay,synth --sessions 24 --intervals 100 --rounds 4
    python round5/sim/run.py BOT --source r4live --r4 PATH/TO/IMC/r4         (R4 validation on the organisers' live paths)

Each bot is run ALONE against the field (so variants do not take flow from each other); the same seed gives the same
prices, RFQs, hidden limits, rival draws and rand draws for every bot. Output: per-bot PnL decomposition and points
(PS rule, 23 teams) per round of `--sessions` / `--rounds` sessions. --json writes every session result.

Sources: replay  = windows of r5_data.csv + r5_rfqs.csv (rows --rows, default train 0-1800)
         synth   = SynthPrices + SynthRFQs fitted on the train rows (synth_r5.json); customers informed, no base-leg impact
         synthflow = SynthPrices + history-like customer flow that moves prices (market.FlowSynth; validate_flow.py)
         r4live  = R4 kit on the organisers' live R4 paths with the real RFQs; the best rival price is the real winning price
"""
import argparse
import importlib.util
import json
import os
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from round5.sim import engine as E, field as Fd, market as M, points as PT  # noqa: E402
from round5.sim.kit import load_history, load_kit  # noqa: E402

_CACHE = {}


def load_bot(spec):
    path, _, js = spec.partition(":")
    params = json.loads(js) if js else {}
    key = os.path.abspath(path)
    mod = _CACHE.get(key)
    if mod is None:
        s = importlib.util.spec_from_file_location("bot_%d" % len(_CACHE), key)
        mod = importlib.util.module_from_spec(s)
        s.loader.exec_module(mod)
        _CACHE[key] = mod
    return mod.Dealer(**params)


class RealWinners:
    """R4 live: the best rival price of each RFQ is the price that actually won it (and the team that won it)."""
    def __init__(self, K, table, n_int):
        self.K = K
        self.by = {}
        for k, g in table.groupby("interval_id"):
            self.by[int(k)] = (g.fill_price.values.astype(float), g.winner_team.astype(str).values)
        self.teams = sorted(set(str(t) for t in table.winner_team.dropna().unique()) - {"3089"})

    def best(self, ref, prod, qty, side, k, rng):
        p, t = self.by.get(k, (np.full(len(ref), np.nan), np.array(["none"] * len(ref))))
        p = p[:len(ref)]
        sub = np.where(side > 0, ref - p, p - ref)
        price = np.where(np.isnan(p), np.where(side > 0, 1e12, 1e-9), p)
        return price, t[:len(ref)], np.nan_to_num(sub)


def make_session(source, seed, n_int, rows, synth, r4=None, gap_mult=1.0, cust_strength=1.0, type_perm=None, per_interval=None):
    rng = np.random.default_rng(seed)
    T = n_int * 10 + 4
    if source == "replay":
        K = load_kit("r5"); X, q = load_history("r5")
        lo, hi = rows
        starts = np.arange(lo, max(lo + 1, hi - T + 1), 10)
        st = int(starts[rng.integers(len(starts))])
        return K, M.replay_prices(K, X, st, T), M.history_rfqs(q, st // 10, n_int), None, f"replay@{st}"
    if source == "synth":
        K = load_kit("r5")
        P = M.SynthPrices(K, synth)
        X = P.path(T, rng, gap_mult=gap_mult)
        R = M.SynthRFQs(K, synth, strength=cust_strength).draw(X, n_int, rng)
        return K, X, R, None, f"synth#{seed}"
    if source == "synthflow":
        K = load_kit("r5")
        flow = synth["flow"]
        if type_perm is not None:
            # give the smart / dumb / normal roles to other customer ids (fixed per type_perm value)
            ids = sorted(flow["types"]); roles = [flow["types"][c] for c in ids]
            if type_perm == "ud5m_smart":
                roles = [("smart" if c == "UD5M" else r) for c, r in zip(ids, roles)]
            else:
                roles = list(np.random.default_rng(int(type_perm)).permutation(roles))
            flow = {**flow, "types": dict(zip(ids, roles))}
        F = M.FlowSynth(K, synth, flow, strength=cust_strength, per_interval=per_interval)
        X, R = F.path_and_rfqs(T, n_int, rng, gap_mult=gap_mult)
        return K, X, R, None, f"synthflow#{seed}"
    if source == "r4live":
        K = load_kit("r4")
        s = r4[seed % len(r4)]
        t = s["rfq_table"]
        R = {}
        for k, g in t.groupby("interval_id"):
            R[int(k)] = (g.customer_id.values, g.product_id.map(K.idx).values,
                         np.where(g.customer_side == "BUY", 1, -1), g.quantity.values.astype(float))
        return K, s["X"], R, RealWinners(K, t, s["n_int"]), s["name"]
    raise ValueError(source)


def one(job):
    (spec, label, source, seed, n_int, rows, opts) = job
    synth = M.load(M.HERE / "synth_r5.json") if source in ("synth", "synthflow") else None
    r4 = _CACHE.get("r4live")
    if source == "r4live" and r4 is None:
        from round5.sim.r4live import load_r4live
        r4 = [s for s in load_r4live(opts["r4"], load_kit("r4")) if "rfq_table" in s]
        _CACHE["r4live"] = r4
    K, X, R, real, name = make_session(source, seed, n_int, rows, synth, r4, opts.get("gap_mult", 1.0),
                                       opts.get("cust_strength", 1.0), opts.get("type_perm"), opts.get("rfqs"))
    if opts.get("no_rfq"):
        R = {}
    if source == "r4live":
        n_int = 100
    fld = real or (Fd.BotField(K, scale=opts.get("field_scale", 1.0), n_int=n_int) if opts.get("field") == "bots"
                   else Fd.Field(K, scale=opts.get("field_scale", 1.0), n_int=n_int))
    t0 = time.perf_counter()
    res = E.run_session(K, X, R, [(label, load_bot(spec))], field=fld, n_int=n_int, seed=seed,
                        quote_every=opts.get("quote_every", "last"), lag_prob=opts.get("lag_prob", 0.0),
                        types=M.TYPES.get(K.name))
    res["refarb"] = Fd.refarb(K, X, n_int, a=2.0, b=0.25, sd=_gap_sd(K, X))[0] if not real else 0.0
    res["wall"] = time.perf_counter() - t0
    res["name"] = name; res["seed"] = seed; res["source"] = source
    d = res["dealers"][label]
    d.pop("final_pos", None)
    res.pop("settle", None); res.pop("draws", None)
    return spec, label, res


def _gap_sd(K, X):
    sd = np.zeros(K.n)
    sd[K.formula] = (X - K.fair(X))[:, K.formula].std(0)
    return sd


def evaluate(specs, sources=("replay", "synth"), sessions=24, n_int=100, rounds=1, rows=(0, 1800), seed0=1, jobs=None,
             opts=None, labels=None):
    opts = opts or {}
    labels = labels or [f"b{i}" for i in range(len(specs))]
    jobsl = []
    for src in sources:
        for r in range(rounds):
            for s in range(sessions):
                seed = seed0 + 1000 * r + s + {"synth": 500000, "synthflow": 700000}.get(src, 0)
                for spec, lab in zip(specs, labels):
                    jobsl.append((spec, lab, src, seed, n_int, tuple(rows), {**opts, "round": r}))
    with Pool(jobs or os.cpu_count()) as pool:
        out = pool.map(one, jobsl, chunksize=1)
    by = {}
    for (spec, lab, res), job in zip(out, jobsl):
        by.setdefault((lab, job[2], job[6]["round"]), []).append(res)
    summary = {}
    for (lab, src, r), ses in by.items():
        K = load_kit("r4" if src == "r4live" else "r5")
        fld = Fd.BotField(K, n_int=n_int) if opts.get("field") == "bots" else Fd.Field(K, n_int=n_int)
        pts = {}
        if src != "r4live":
            for am in opts.get("arb_mults", [PT.ARB_MULT]):
                p = PT.round_points(ses, lab, fld, arb_mult=am, cost_scale=opts.get("cost_scale", 1.0))
                if not pts:
                    pts = dict(p)
                pts[f"points@{am}"] = p["points"]
                pts[f"rank_pnl@{am}"] = p["rank_pnl"]
        d = [s["dealers"][lab] for s in ses]
        row = {"pnl": np.mean([x["pnl"] for x in d]), "pnl_sd": np.std([x["pnl"] for x in d]),
               "fees": np.mean([x["fees"] for x in d]), "pen": np.mean([x["penalties"] for x in d]),
               "cust": np.mean([x["cust_trades"] for x in d]), "notl": np.mean([x["cust_notional"] for x in d]),
               "edge": np.mean([x["edge_ref"] for x in d]), "ex_units": np.mean([x["ex_units"] for x in d]),
               "rand": np.mean([x["settle_rand"] for x in d]), "errors": sum(len(x["errors"]) for x in d),
               "max_call": max(x["max_call"] for x in d), "refarb": np.mean([s["refarb"] for s in ses]),
               "wall": np.mean([s["wall"] for s in ses]), **pts}
        summary.setdefault((lab, src), []).append(row)
    return summary, by


def show(summary, specs, labels):
    cols = ["points", "pnl_pts", "vol_pts", "ord_pts", "rank_pnl", "rank_vol", "rank_ord", "pnl", "pnl_sd", "cust",
            "notl", "edge", "fees", "pen", "ex_units", "refarb", "max_call", "wall", "errors"]
    for (lab, src), rows in sorted(summary.items(), key=lambda x: (x[0][1], x[0][0])):
        m = {c: np.mean([r.get(c, np.nan) for r in rows]) for c in cols}
        mn = min(r.get("points", np.nan) for r in rows)
        spec = specs[labels.index(lab)]
        print(f"[{src:6s}] {lab:4s} pts {m['points']:7.1f} (min {mn:6.1f}; pnl {m['pnl_pts']:5.0f} vol {m['vol_pts']:4.0f} "
              f"ord {m['ord_pts']:4.0f}; ranks {m['rank_pnl']:.1f}/{m['rank_vol']:.1f}/{m['rank_ord']:.1f}) "
              f"PnL {m['pnl']:9.0f} sd {m['pnl_sd']:7.0f} cust {m['cust']:6.0f} notl {m['notl']/1e6:7.1f}M "
              f"edge {m['edge']:9.0f} fees {m['fees']:6.0f} pen {m['pen']:5.0f} exu {m['ex_units']:7.0f} "
              f"refarb {m['refarb']:7.0f} call {m['max_call']*1000:5.1f}ms wall {m['wall']:4.2f}s err {m['errors']:.0f}  <- {spec[-70:]}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("bots", nargs="+")
    ap.add_argument("--source", default="replay,synth")
    ap.add_argument("--sessions", type=int, default=24)
    ap.add_argument("--rounds", type=int, default=1)
    ap.add_argument("--intervals", type=int, default=100)
    ap.add_argument("--rows", default="0,1800")
    ap.add_argument("--seed0", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=None)
    ap.add_argument("--opts", default="{}", help='json: field_scale, cost_scale, gap_mult, cust_strength, lag_prob, quote_every, r4')
    ap.add_argument("--r4", default=None)
    ap.add_argument("--json", default=None)
    a = ap.parse_args()
    opts = json.loads(a.opts)
    if a.r4:
        opts["r4"] = a.r4
    labels = [f"b{i}" for i in range(len(a.bots))]
    t = time.time()
    summary, by = evaluate(a.bots, a.source.split(","), a.sessions, a.intervals, a.rounds,
                           tuple(int(x) for x in a.rows.split(",")), a.seed0, a.jobs, opts, labels)
    show(summary, a.bots, labels)
    print(f"{sum(len(v) for v in by.values())} sessions in {time.time() - t:.1f}s")
    if a.json:
        Path(a.json).write_text(json.dumps({f"{k[0]}|{k[1]}": v for k, v in summary.items()}, default=float))

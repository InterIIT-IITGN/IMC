"""Tune every R8 bot on R8 data (fast engine): one-at-a-time sweeps around each bot's defaults, then combinations.

    python round8/analysis/tune8.py sweep   --seeds 16 --out round8/results/tune          (stage 1, resumable)
    python round8/analysis/tune8.py report  --out round8/results/tune                     (per bot: every change vs its default)
    python round8/analysis/tune8.py combine --seeds 32 --out round8/results/tune          (stage 2: each bot's winning changes together)
    python round8/analysis/tune8.py holdout --out round8/results/tune                     (stage 2 winners on the real R8 2nd half)
    python round8/analysis/tune8.py write   --out round8/results/tune                     (round8/strategies/<bot>_tuned.py)

Every candidate plays ALONE against the same rivals (bhavay_r8 and harsh_r8 at their defaults, plus the mixed6 crowd), on
synthetic sessions from the R8 TRAIN half (intervals 1-150), 400 intervals, war x4 quote field, random order (arena8.job).
Seeds are shared, so every change is paired with its bot's default on identical sessions.

Score: (1) paired PnL difference vs the bot's default (t); (2) fills and notional ratios; (3) the points proxy: our live R7 row
scaled by the candidate's PnL / fills / notional ratios to bhavay_r8's default here, re-scored on the official R7 table (PS rule),
as the mean over bootstrap draws of the sessions (smoother than the point value, whose ranks move in steps).
Selection for stage 2: proxy gain >= +25 over the bot's default and PnL t >= -1, or PnL t >= 2 with proxy gain >= 0.
"""
import argparse
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1"); os.environ.setdefault("OMP_NUM_THREADS", "1")
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "round8" / "analysis"))
import arena8 as A  # noqa: E402

S = "round8/strategies/"
BOTS = {"bhavay": S + "bhavay_r8.py", "harsh": S + "harsh_r8.py", "akshit": S + "akshit_r8.py", "sayeed": S + "sayeed_r8.py",
        "kalp": S + "kalp_r8_r6set.py"}
RIVALS = {"bhavay": S + "bhavay_r8.py", "harsh": S + "harsh_r8.py"}
ANCHOR = ("bhavay", "default")


def defaults(path):
    import inspect
    from round6.sim import run as R
    sig = inspect.signature(type(R.load_dealer(path, {})).__init__)
    return {k: v.default for k, v in sig.parameters.items() if k != "self"}


def grid(bot, d):
    """Changes to test, as {label: {param: value}}, built from the bot's own defaults (only parameters it has)."""
    g = {}

    def add(label, **kw):
        if all(k in d for k in kw):
            g[label] = kw
    if bot == "kalp":
        for v in (1.0, 2.2): add(f"book_gamma={v}", book_gamma=v)
        for v in (3.0, 10.0): add(f"skew_bps={v}", skew_bps=v)
        for m in (0.5, 1.5): add(f"bonus x{m}", order_bonus=d["order_bonus"] * m, vol_bonus_bps=d["vol_bonus_bps"] * m)
        for v in (0.04, 0.2): add(f"loss_frac={v}", loss_frac=v)
        for v in (0.25, 1.0): add(f"fade_k={v}", fade_k=v)
        for v in (4, 8): add(f"end_intervals={v}", end_intervals=v)
        for v in (0.1, 0.25): add(f"share_target={v}", share_target=v)
        for v in (0.8, 1.2): add(f"alpha_scale={v}", alpha_scale=v)
        return g
    for v in (1.2, 2.0):
        add(f"book_gamma={v}", book_gamma=v, **({"rebook_gamma": v} if "rebook_gamma" in d else {}))
    for v in (d["book_skew_bps"] * 0.5, d["book_skew_bps"] * 1.75): add(f"book_skew_bps={v:g}", book_skew_bps=v)
    for v in (d["skew_bps"] * 0.5, d["skew_bps"] * 1.6): add(f"skew_bps={v:g}", skew_bps=v)
    for m in (0.7, 1.4):
        kw = {"loss_frac": round(d["loss_frac"] * m, 3)}
        if d.get("flow_adapt") and d.get("lf_hi") is not None:
            kw.update(lf_lo=round(d["lf_lo"] * m, 3), lf_hi=round(d["lf_hi"] * m, 3))
        add(f"flow budget x{m}", **kw)
    add("close 6/3", end_intervals=6, book_stop=3)
    add("close 8/4", end_intervals=8, book_stop=4)
    for v in (1.0, 2.0): add(f"gap_w={v}", gap_w=v)
    for v in (0.6, 1.0): add(f"book_lim={v}", book_lim=v)
    for v in (300.0, 1500.0): add(f"prior_strength={v:g}", prior_strength=v)
    for m in (0.5, 1.5): add(f"bonus x{m}", flow_bonus_bps=d["flow_bonus_bps"] * m, order_bonus=d["order_bonus"] * m)
    if d.get("rebook") == "retry":
        add("rebook off", rebook=False)
    if d.get("cap_frac", 0) > 0.96:
        add("cap_frac=0.95", cap_frac=0.95)
    if d.get("gate_from", 0) == 15:
        add("t-gate off", gate_from=100000)
    if d.get("gate_mode") == "ratio":
        for v in (0.8, 1.25): add(f"gate_scale={v}", gate_scale=v)
    return g


def run_jobs(cands, seeds, out_path, workers, mode="synth", n_int=400):
    """cands: {(bot, label): [path, params]}; results appended to out_path as [bot, label, seed, result] (resumable)."""
    rivals = json.loads(json.dumps(RIVALS))
    done = json.load(open(out_path)) if out_path.is_file() else []
    have = {(b, l, s) for b, l, s, _ in done}
    todo = [(k, s) for k in cands for s in seeds if (k[0], k[1], s) not in have]
    jobs = [(mode, s, n_int, "mixed6", {"cand": cands[k]}, 4.0, rivals) for k, s in todo]
    print(f"{len(todo)} sessions to run ({len(done)} done) -> {out_path}", flush=True)
    t0 = time.time()
    with ProcessPoolExecutor(workers) as ex:
        for i, ((k, s), r) in enumerate(zip(todo, ex.map(A.job, jobs, chunksize=1))):
            done.append([k[0], k[1], s, r[1]["cand"]])
            if (i + 1) % 20 == 0 or i + 1 == len(todo):
                json.dump(done, open(out_path, "w"))
                el = time.time() - t0
                print(f"  {i + 1}/{len(todo)}  elapsed {el / 60:.0f} min, ~{el / (i + 1) * (len(todo) - i - 1) / 60:.0f} min left", flush=True)
    return done


def table(done):
    """{(bot, label): {seed: result}}"""
    T = {}
    for b, l, s, r in done:
        T.setdefault((b, l), {})[s] = r
    return T


def proxy_mean(P, F, N, anchor, draws=300, seed=0):
    """Bootstrap mean of the R7-table points proxy (ratios to the anchor's PnL / fills / notional on the same sessions)."""
    rng = np.random.default_rng(seed)
    n = len(P); vals = []
    for _ in range(draws):
        ix = rng.integers(n, size=n)
        if P[ix].mean() <= 0:
            vals.append(0.0); continue
        r = (P[ix].mean() / anchor[0][ix].mean(), F[ix].mean() / anchor[1][ix].mean(), N[ix].mean() / anchor[2][ix].mean())
        vals.append(A.r7_points(r)[0] if r[0] > 0 else 0.0)
    return float(np.mean(vals))


def score(T, key, base, anchor_key):
    seeds = sorted(set(T[key]) & set(T[base]) & set(T[anchor_key]))
    g = lambda k, f: np.array([T[k][s][f] for s in seeds])
    P, F, N = g(key, "pnl"), g(key, "n_fill"), g(key, "notional")
    Pb, Fb, Nb = g(base, "pnl"), g(base, "n_fill"), g(base, "notional")
    anc = (g(anchor_key, "pnl"), g(anchor_key, "n_fill"), g(anchor_key, "notional"))
    d = P - Pb
    se = d.std(ddof=1) / np.sqrt(len(d)) if len(d) > 1 else float("nan")
    return dict(n=len(seeds), pnl=P.mean(), dpnl=d.mean(), t=d.mean() / se if se else 0.0, xf=F.mean() / Fb.mean(),
                xn=N.mean() / Nb.mean(), proxy=proxy_mean(P, F, N, anc), proxy_base=proxy_mean(Pb, Fb, Nb, anc),
                worst=P.min(), ploss=float((P <= 0).mean()))


def selected(sc):
    gain = sc["proxy"] - sc["proxy_base"]
    return (gain >= 25 and sc["t"] >= -1) or (sc["t"] >= 2 and gain >= 0)


def report(out, which="sweep"):
    T = table(json.load(open(out / f"{which}.json")))
    picks = {}
    for bot in BOTS:
        rows = [k for k in T if k[0] == bot and k[1] != "default"]
        if (bot, "default") not in T:
            continue
        base = score(T, (bot, "default"), (bot, "default"), ANCHOR)
        print(f"\n### {bot}  (default: PnL {base['pnl']:,.0f}, proxy {base['proxy']:,.0f}, {base['n']} seeds)")
        print("| change | PnL | diff (t) | x fills | x notional | proxy | proxy gain | worst | pick |")
        print("|---|---:|---:|---:|---:|---:|---:|---:|---|")
        out_rows = []
        for k in rows:
            sc = score(T, k, (bot, "default"), ANCHOR)
            out_rows.append((k[1], sc))
        for label, sc in sorted(out_rows, key=lambda r: -(r[1]["proxy"] - r[1]["proxy_base"])):
            pick = selected(sc)
            if pick:
                picks.setdefault(bot, []).append(label)
            print(f"| {label} | {sc['pnl']:,.0f} | {sc['dpnl']:+,.0f} ({sc['t']:+.1f}) | {sc['xf']:.2f} | {sc['xn']:.2f} | {sc['proxy']:,.0f} | "
                  f"{sc['proxy'] - sc['proxy_base']:+,.0f} | {sc['worst']:,.0f} | {'yes' if pick else ''} |")
    return picks


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stage", choices=("sweep", "report", "combine", "holdout", "write"))
    ap.add_argument("--out", default="round8/results/tune")
    ap.add_argument("--seeds", type=int, default=16)
    ap.add_argument("--seed0", type=int, default=900000)
    ap.add_argument("--workers", type=int, default=11)
    ap.add_argument("--bots", default=",".join(BOTS))
    ap.add_argument("--intervals", type=int, default=400)
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    bots = a.bots.split(",")
    if a.stage == "sweep":
        cands = {}
        for bot in bots:
            d = defaults(BOTS[bot])
            cands[(bot, "default")] = [BOTS[bot], {}]
            for label, kw in grid(bot, d).items():
                cands[(bot, label)] = [BOTS[bot], kw]
        if ANCHOR not in cands:
            cands[ANCHOR] = [BOTS["bhavay"], {}]
        (out / "sweep_cands.json").write_text(json.dumps({f"{b}|{l}": v for (b, l), v in cands.items()}, indent=1))
        run_jobs(cands, [a.seed0 + i for i in range(a.seeds)], out / "sweep.json", a.workers, n_int=a.intervals)
        report(out)
    elif a.stage == "report":
        report(out, "sweep")
        if (out / "combine.json").is_file():
            print("\n## stage 2 (combinations)"); report(out, "combine")
        if (out / "holdout.json").is_file():
            print("\n## stage 2 on the real R8 second half (holdout)"); report(out, "holdout")
    elif a.stage in ("combine", "holdout"):
        import contextlib, io
        with contextlib.redirect_stdout(io.StringIO()):
            picks = report(out, "sweep")
        allc = {tuple(k.split("|")): v for k, v in json.loads((out / "sweep_cands.json").read_text()).items()}
        cands = {}
        for bot in bots:
            cands[(bot, "default")] = [BOTS[bot], {}]
            chosen = picks.get(bot, [])
            if not chosen:
                continue
            merged = {}
            for label in chosen:
                merged.update(allc[(bot, label)][1])
            cands[(bot, "tuned")] = [BOTS[bot], merged]
            print(f"{bot}: tuned = {' + '.join(chosen)} -> {merged}")
        cands.setdefault(ANCHOR, [BOTS["bhavay"], {}])
        (out / "tuned_params.json").write_text(json.dumps({b: v[1] for (b, l), v in cands.items() if l == "tuned"}, indent=1))
        if a.stage == "combine":
            seeds = [a.seed0 + 1000 + i for i in range(a.seeds)]          # fresh seeds: not the ones the picks were made on
            run_jobs(cands, seeds, out / "combine.json", a.workers, n_int=a.intervals)
            report(out, "combine")
        else:
            run_jobs(cands, [a.seed0 + 5000 + i for i in range(max(a.seeds, 12))], out / "holdout.json", a.workers, mode="holdout",
                     n_int=139)
            report(out, "holdout")
    elif a.stage == "write":
        sys.path.insert(0, str(ROOT / "round8" / "strategies"))
        from build_kalp import set_defaults
        tuned = json.loads((out / "tuned_params.json").read_text())
        for bot, prm in tuned.items():
            src = (ROOT / BOTS[bot]).read_text(encoding="utf-8")
            body = set_defaults(src, prm)
            dst = ROOT / BOTS[bot].replace(".py", "_tuned.py")
            # the tuned file's docstring = this header + the source bot's own docstring (its opening quotes are replaced)
            assert body.startswith('"""'), f"{BOTS[bot]} must start with its docstring"
            head = (f'"""{bot} R8 TUNED: {BOTS[bot]} with these defaults changed (round8/analysis/tune8.py, results in '
                    f'round8/results/tune):\n    {prm}\n\n')
            dst.write_text(head + body[3:], encoding="utf-8", newline="\n")
            print("wrote", dst.relative_to(ROOT), prm)


if __name__ == "__main__":
    main()

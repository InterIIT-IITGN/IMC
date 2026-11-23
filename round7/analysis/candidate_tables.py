"""All R7 candidate results in one place (2026-11-19): every saved test, per bot, recomputed from the result files.

    python round7/analysis/candidate_tables.py > round7/results/R7_CANDIDATE_TABLES.md

Bot names used throughout:
    final      kalp_sayeed_r7 (round7/strategies/kalp_sayeed_r7.py = final_submission/3089_round7.py since 2026-11-19)
    sayeed     round7/sayeed/sayeed_r7.py: the same trading logic as `final` (identical in the simulator), without Kalp's
               live engineering (BLAS pin, GC, repair): only the real-time runner tells them apart
    harsh      round7/harsh/harsh_r7_v1.py (the _fast build has identical outputs)
    kalp_F1    Kalp's previous final (final_submission/candidates/3089_round7_prev_kalp_F1.py)
    final+feat final with Kalp's fade and book controller switched on
    raj        round7/raj/raj_r7_kA_end.py (Kalp F1 + end-of-session settings)
"""
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
R = ROOT / "round7" / "results"
OUT = ROOT / "out"


def k(x):
    return f"{x / 1e3:+.1f}k" if abs(x) < 1e7 else f"{x / 1e6:.2f}M"


def u(x):
    return f"{x / 1e3:.1f}k"


def stats(p):
    p = np.asarray(p, float); n = len(p)
    return dict(n=n, mean=p.mean(), sd=p.std(ddof=1) if n > 1 else 0.0, se=p.std(ddof=1) / np.sqrt(n) if n > 1 else 0.0,
                worst=p.min(), ploss=float(np.mean(p < 0)))


def table(rows, cols):
    print("| " + " | ".join(c for c, _ in cols) + " |")
    print("|" + "|".join("---" if i == 0 else "---:" for i in range(len(cols))) + "|")
    for r in rows:
        print("| " + " | ".join(f(r) for _, f in cols) + " |")
    print()


# ---------------------------------------------------------------------------------------------------------------- arena23
def arena23(path, names, title, base=None):
    d = json.load(open(ROOT / path))
    ps = d["per_session"]; seeds = sorted(ps, key=int)
    pts = {}
    txt = (ROOT / path).with_suffix(".txt")
    if txt.exists():
        for line in txt.read_text().splitlines():
            m = re.match(r"\s*\d+\s+(\S+)\s+.*\s(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+([\d.]+)\s+([\d.]+)\s*$", line)
            if m:
                pts[m.group(1)] = dict(P_pnl=int(m.group(2)), P_vol=int(m.group(3)), P_ord=int(m.group(4)),
                                       total=int(m.group(5)), boot=int(m.group(6)), boot_sd=int(m.group(7)), p1=float(m.group(9)))
    a = d["args"]
    print(f"### {title}\n\n`{path}`: {len(seeds)} sessions x {a['intervals']} intervals, gen `{a['gen']}`, seeds {a['seed']}, "
          f"field `{a['field']}` (23 teams, all in the same sessions)\n")
    rows = []
    for lab, nm in names.items():
        if lab not in ps[seeds[0]]:
            continue
        g = lambda key: np.array([ps[s][lab][key] for s in seeds], float)
        st = stats(g("pnl"))
        r = dict(bot=nm, **st, fills=g("n_fill").mean(), notional=g("notional").mean(), edge=g("edge_fair").mean(),
                 impact=g("impact_cost").mean(), ex_units=g("ex_units").mean(),
                 pen=(g("pen_int") + g("pen_end") + g("pen_mr")).mean(), brch=g("breaches").mean(), **pts.get(lab, {}))
        if base and lab != base:
            dd = g("pnl") - np.array([ps[s][base]["pnl"] for s in seeds])
            r["diff"] = f"{k(dd.mean())} ({dd.std(ddof=1) / np.sqrt(len(dd)) / 1e3:.1f}k)"
        else:
            r["diff"] = "" if base else "-"
        rows.append(r)
    table(rows, [("bot", lambda r: f"**{r['bot']}**"), ("PnL", lambda r: k(r["mean"])), ("sd", lambda r: u(r["sd"])),
                 ("se", lambda r: u(r["se"])), ("worst", lambda r: k(r["worst"])), ("P(loss)", lambda r: f"{r['ploss']:.2f}"),
                 (f"vs {names.get(base, '-')} (se)", lambda r: r["diff"]),
                 ("fills", lambda r: f"{r['fills']:,.0f}"), ("notional", lambda r: f"{r['notional'] / 1e6:.2f}M"),
                 ("flow edge", lambda r: k(r["edge"])), ("impact / ex unit", lambda r: f"{r['impact'] / max(r['ex_units'], 1):.2f}"),
                 ("penalties", lambda r: f"{r['pen']:,.0f}"),
                 ("points PnL / vol / ord", lambda r: f"{r.get('P_pnl', 0)} / {r.get('P_vol', 0)} / {r.get('P_ord', 0)}" if "total" in r else "n/a"),
                 ("**points**", lambda r: f"**{r['total']:,}**" if "total" in r else "n/a"),
                 ("bootstrap (sd)", lambda r: f"{r['boot']:,} ({r['boot_sd']:,})" if "boot" in r else "n/a"),
                 ("P(1st)", lambda r: f"{r['p1']:.2f}" if "p1" in r else "n/a")])


# ---------------------------------------------------------------------------------------------------------------- E50
def h2h(path, names, title):
    out = json.load(open(R / path)); n = len(out)
    print(f"### {title}\n\n`round7/results/{path}`: {n} sessions; the bots plus the mixed6 crowd in the same sessions, `war` x4 "
          "field, train-half roster for every bot\n")
    rows = []
    for lab, nm in names.items():
        g = lambda key: np.array([o[1][lab][key] for o in out], float)
        st = stats(g("pnl"))
        rows.append(dict(bot=nm, **st, fills=g("n_fill").mean(), notional=g("notional").mean(), edge=g("edge_fair").mean(),
                         impact=g("impact_cost").mean(), ex_units=g("ex_units").mean(),
                         pen=(g("pen_int") + g("pen_end") + g("pen_mr")).mean(), brch=g("breaches").mean()))
    table(rows, [("bot", lambda r: f"**{r['bot']}**"), ("PnL", lambda r: k(r["mean"])), ("sd", lambda r: u(r["sd"])),
                 ("se", lambda r: u(r["se"])), ("worst", lambda r: k(r["worst"])), ("P(loss)", lambda r: f"{r['ploss']:.2f}"),
                 ("fills", lambda r: f"{r['fills']:,.0f}"), ("notional", lambda r: f"{r['notional'] / 1e6:.2f}M"),
                 ("flow edge", lambda r: k(r["edge"])), ("impact / ex unit", lambda r: f"{r['impact'] / max(r['ex_units'], 1):.2f}"),
                 ("penalties", lambda r: f"{r['pen']:,.0f}"), ("max-risk breaches", lambda r: f"{r['brch']:.2f}")])


# ---------------------------------------------------------------------------------------------------------------- solo / weak
def solo(files, names, title, note=""):
    print(f"### {title}\n\n{note}\n")
    rows = []
    for f in files:
        for r0 in json.load(open(R / "sayeed_vs_kalp" / f)):
            pass
    merged = {}
    for f in files:
        for mode, seed, res in json.load(open(R / "sayeed_vs_kalp" / f)):
            if mode == "solo":
                merged.setdefault(seed, {}).update(res)
    seeds = sorted(s for s in merged if all(nm in merged[s] for nm in names))
    for lab, nm in names.items():
        g = lambda key: np.array([merged[s][lab][key] for s in seeds], float)
        st = stats(g("pnl"))
        rng = np.random.default_rng(0)
        p = g("pnl"); bm = np.array([p[rng.integers(len(p), size=100)].mean() for _ in range(4000)])
        rows.append(dict(bot=nm, **st, fills=g("n_fill").mean(), notional=g("notional").mean(), pen=g("pen").mean(),
                         p0=float(np.mean(bm <= 0)), gross=g("gross").mean()))
    print(f"{len(seeds)} paired sessions\n")
    table(rows, [("bot", lambda r: f"**{r['bot']}**"), ("PnL", lambda r: k(r["mean"])), ("sd", lambda r: u(r["sd"])),
                 ("se", lambda r: u(r["se"])), ("worst", lambda r: k(r["worst"])), ("P(loss)", lambda r: f"{r['ploss']:.2f}"),
                 ("P(100-session mean <= 0)", lambda r: f"{r['p0']:.2f}"),
                 ("fills", lambda r: f"{r['fills']:,.0f}"), ("notional", lambda r: f"{r['notional'] / 1e6:.2f}M"),
                 ("penalties", lambda r: f"{r['pen']:,.0f}")])


# ---------------------------------------------------------------------------------------------------------------- real time
RT = [  # (log, group, {file-name fragment or 'BOT': canonical name})
    ("rt_h2h3", "E54 rows 1-1014", {"BOT": "final", "3089_round7.py": "kalp_F1", "sayeed_r7.py": "sayeed"}),
    ("rt_h2h3_A", "E54 rows 1-1014", {"BOT": "sayeed", "kalp_sayeed_r7.py": "final", "3089_round7.py": "kalp_F1"}),
    ("rt_h2h3_B", "E54 rows 1-1014", {"BOT": "kalp_F1", "sayeed_r7.py": "sayeed", "kalp_sayeed_r7.py": "final"}),
    ("rt_h2h3_oos", "E54 held-out rows", {"BOT": "final", "3089_round7.py": "kalp_F1", "sayeed_r7.py": "sayeed"}),
    ("rt_speed_A", "E56 rows 1-1014", {"BOT": "final (fast)", "kalp_sayeed_r7_pre_speed.py": "final (pre-speed)"}),
    ("rt_speed_B", "E56 held-out rows", {"BOT": "final (pre-speed)", "kalp_sayeed_r7.py": "final (fast)"}),
    ("rt4_S1", "E58 held-out rows", {"BOT": "final", "harsh_r7_v1_fast.py": "harsh", "3089_round7_prev_kalp_F1.py": "kalp_F1",
                                    "kalp_sayeed_r7.py": "final+feat"}),
    ("rt4_S2", "E58 held-out rows", {"BOT": "harsh", "3089_round7_prev_kalp_F1.py": "kalp_F1", "kalp_sayeed_r7.py": "final+feat",
                                    "3089_round7.py": "final"}),
    ("rt4_S3", "E58 held-out rows", {"BOT": "kalp_F1", "kalp_sayeed_r7.py": "final+feat", "3089_round7.py": "final",
                                    "harsh_r7_v1_fast.py": "harsh"}),
    ("rt4_S4", "E58 held-out rows", {"BOT": "final+feat", "3089_round7.py": "final", "harsh_r7_v1_fast.py": "harsh",
                                    "3089_round7_prev_kalp_F1.py": "kalp_F1"}),
]


def realtime():
    recs = []
    for log, group, names in RT:
        txt = (OUT / f"{log}.log").read_text(encoding="utf-8", errors="replace")
        opp = dict(re.findall(r"(dealer_\d+) \(([^)]+)\)", re.search(r"Your bot is dealer_1; opponents: (.*)", txt).group(1)))
        lab = {"dealer_1": names["BOT"]}
        for d, f in opp.items():
            f = Path(f).name
            if f in names:
                lab[d] = names[f]
        board = {}
        for m in re.finditer(r"^(dealer_\d+)\s+([-\d.]+)\s+(\d+)\s+([\d,.]+)\s+([\d,.]+)\s+([\d,.]+)\s+([\d.]+)\s+([\d.]+)\s*$", txt, re.M):
            board[m.group(1)] = dict(pnl=float(m.group(2)), orders=int(m.group(3)), cust_notional=float(m.group(4).replace(",", "")),
                                     ex_notional=float(m.group(5).replace(",", "")), fees=float(m.group(7)), pen=float(m.group(8)))
        t = pd.read_csv(OUT / log / "trades.csv"); ex = t[t.counterparty == "exchange"].copy(); ex["t"] = pd.to_datetime(ex.time_utc)
        first = ex.groupby(["interval_id", "dealer_id"]).t.min().unstack()
        share = first.idxmin(axis=1).value_counts(normalize=True)
        lag = first.sub(first.min(axis=1), axis=0).apply(lambda s: s.dt.total_seconds() * 1000).median()
        late = re.search(r"late messages\s+(\d+)", txt)
        for d, nm in lab.items():
            b = board[d]
            recs.append(dict(session=log, group=group, seat=int(d.split("_")[1]), bot=nm, first=float(share.get(d, 0.0)),
                             lag=float(lag.get(d, np.nan)), **b))
    df = pd.DataFrame(recs)
    win = df.loc[df.groupby("session")["first"].idxmax(), ["session", "bot"]].set_index("session")["bot"].to_dict()
    df["race_winner"] = [win[s] == b for s, b in zip(df.session, df.bot)]
    print("### Every real-time session (organisers' runner, 100 intervals at 5 s, + 2 example dealers in seats 2-3)\n")
    print("| session | rows | seat | bot | PnL | customer orders | customer notional | exchange notional | penalties | first to the exchange | median lag |")
    print("|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|")
    for r in df.sort_values(["session", "seat"]).itertuples():
        print(f"| {r.session} | {r.group} | {r.seat} | {'**' + r.bot + '**' if r.race_winner else r.bot} | {k(r.pnl)} | {r.orders:,} | "
              f"{r.cust_notional / 1e6:.2f}M | {r.ex_notional / 1e6:.1f}M | {r.pen:,.0f} | {r.first:.0%} | {r.lag:.0f} ms |")
    print("\n(bold = that session's race winner: first to the exchange in most intervals)\n")
    print("### Real time, per bot (all sessions above)\n")
    print("| bot | sessions | mean PnL | sd | worst | race wins | PnL as race winner | PnL behind the winner | orders behind | customer notional behind | penalties |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for nm, g in df.groupby("bot"):
        w = g[g.race_winner]; b = g[~g.race_winner]
        print(f"| **{nm}** | {len(g)} | {k(g.pnl.mean())} | {u(g.pnl.std(ddof=1)) if len(g) > 1 else '-'} | {k(g.pnl.min())} | "
              f"{len(w)} | {k(w.pnl.mean()) if len(w) else '-'} | {k(b.pnl.mean()) if len(b) else '-'} | "
              f"{b.orders.mean():,.0f} | {b.cust_notional.mean() / 1e6:.2f}M | {g.pen.sum():,.0f} |" if len(b) else
              f"| **{nm}** | {len(g)} | {k(g.pnl.mean())} | {u(g.pnl.std(ddof=1)) if len(g) > 1 else '-'} | {k(g.pnl.min())} | "
              f"{len(w)} | {k(w.pnl.mean()) if len(w) else '-'} | - | - | - | {g.pen.sum():,.0f} |")
    print()


if __name__ == "__main__":
    print("# R7 candidates: every test in one place (2026-11-19)\n")
    print("Generated by `round7/analysis/candidate_tables.py`. PnL per session; sd = across sessions; se = sd / sqrt(n); "
          "P(loss) = share of losing sessions. Points use the PS rule (N = 23, PnL 2,500 + volume 1,250 + orders 1,250). "
          "In the simulator `final` and `sayeed` trade identically (E51-E52, Raj's 0 / 18,423 replay mismatches); "
          "harsh's fast build trades identically to harsh (E57).\n")
    print("## 1. 23-team shared arenas (closest to the live field: 23 bots, no stand-in rival field)\n")
    arena23("round7/raj/results/arena23_main.json",
            {"harsh": "harsh", "kalp": "final", "sayeed": "sayeed", "kalp_feat": "final+feat", "raj": "raj", "x_exbig": "x_exbig (8511-like)"},
            "1a. Raj, fresh seeds (after the switch: `kalp` = the current final)", base="harsh")
    arena23("round7/harsh/results/final_r6like.json",
            {"harsh": "harsh", "sayeed": "sayeed (= final's logic)", "kalp": "kalp_F1", "raj": "raj", "x_exbig": "x_exbig (8511-like)"},
            "1b. Harsh's final test, fresh seeds (`kalp` = Kalp's F1, run before the switch)", base="harsh")
    arena23("round7/harsh/results/final_holdout.json",
            {"harsh": "harsh", "sayeed": "sayeed (= final's logic)", "kalp": "kalp_F1", "raj": "raj", "x_exbig": "x_exbig (8511-like)"},
            "1c. Harsh's final test, real held-out half (intervals 151-289; one price path)", base="harsh")
    arena23("round7/harsh/results/base_r6like.json",
            {"sayeed": "sayeed (= final's logic)", "kalp": "kalp_F1", "raj": "raj", "x_port": "x_port (R6 final ported)", "x_exbig": "x_exbig (8511-like)"},
            "1d. Harsh's baseline, training-half generator (no harsh in this one)", base="sayeed")
    print("## 2. Our shared arena (E50: team bots + 6 rival bots + stand-in rival quotes)\n")
    h2h("h2h_team/synth.json", {"sayeed_r7": "sayeed (= final's logic)", "kalp_final": "kalp_F1", "raj_kA_end": "raj"},
        "2a. Synthetic, 400 intervals")
    h2h("h2h_team/holdout.json", {"sayeed_r7": "sayeed (= final's logic)", "kalp_final": "kalp_F1", "raj_kA_end": "raj"},
        "2b. Real held-out half, 139 intervals")
    print("## 3. Each bot alone in the same rival crowd (E51-E53, 30 x 400, seeds 81000, paired)\n")
    solo(["run.json", "hybrid1.json", "hybrid2.json", "limits1.json"],
         {"kalp_final": "kalp_F1", "sayeed": "final (= sayeed)", "ks_fade": "final + fade", "ks_bk": "final + book controller",
          "ks_both": "final+feat", "ks_exp": "final, pays penalties for flow", "sayeed_noflow": "final without flow bonuses"},
         "3. Alone in the crowd", "Harsh's bot was not run in this set-up (his flow controller counts the stand-in field as one huge rival).")
    print("## 4. Weaker customers (E55 / E59, 20 x 400, seeds 83000, each alone in the crowd)\n")
    solo(["uninformed.json", "uninformed_harsh.json"], {"kalp_final": "kalp_F1", "ks": "final", "harsh": "harsh"},
         "4a. Customers uninformed")
    solo(["half_informed.json", "half_informed_harsh.json"], {"kalp_final": "kalp_F1", "ks": "final", "harsh": "harsh"},
         "4b. Customers half as informed")
    print("## 5. Real-time runner (organisers' code, live timing)\n")
    realtime()

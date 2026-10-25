"""Score r2_final_arena_all.py output: bootstrap 100-session rounds, score every team with the PDF formula, print per candidate."""
import json, random, statistics as st, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from round2.sim.points import score_round  # noqa: E402

CANDS = ["harsh_r2_v1", "harsh_r2_v2", "hem_r2_v1", "hem_r2_v2", "kalp_harsh_r2_v1", "kalp_harsh_adaptive"] + [f"kalp_r2_v{i}" for i in range(1, 8)]
SHORT = {"harsh_r2_v1": "harsh_v1*", "harsh_r2_v2": "harsh_v2", "hem_r2_v1": "hem_v1", "hem_r2_v2": "hem_v2",
         "kalp_harsh_r2_v1": "kalp_harsh", "kalp_harsh_adaptive": "kh_adapt", **{f"kalp_r2_v{i}": f"kalp_v{i}" for i in range(1, 8)}}


def boot(sessions, cands, nboot=300, size=100, seed=7):
    rng = random.Random(seed)
    teams = list(sessions[0])
    acc = {c: [] for c in cands}
    for _ in range(nboot):
        pick = [rng.choice(sessions) for _ in range(size)]
        table = {t: (st.mean(s[t][0] for s in pick), sum(s[t][1] for s in pick), sum(s[t][2] for s in pick))
                 for t in teams}
        sc = score_round(table, n=len(teams))
        for c in cands:
            acc[c].append(sc[c])
    out = {}
    for c in cands:
        rs = acc[c]
        pn = [s[c][0] for s in sessions]
        out[c] = dict(points=st.mean(r["total"] for r in rs), p10=sorted(r["total"] for r in rs)[len(rs) // 10],
                      pnl_pts=st.mean(r["pnl"] for r in rs), vol_pts=st.mean(r["vol"] for r in rs),
                      ord_pts=st.mean(r["ord"] for r in rs),
                      elig=100 * st.mean(r["eligible"] for r in rs),
                      rk=[st.mean(r[k] for r in rs if r[k]) if any(r[k] for r in rs) else None
                          for k in ("rk_pnl", "rk_vol", "rk_ord")],
                      pnl=st.mean(pn), sd=st.pstdev(pn), se=st.pstdev(pn) / len(pn) ** .5,
                      lose=100 * st.mean(p < 0 for p in pn),
                      orders=st.mean(s[c][2] for s in sessions), notional=st.mean(s[c][1] for s in sessions),
                      pen=st.mean(s[c][4] for s in sessions), stopped=sum(bool(s[c][3]) for s in sessions))
    return out


def main(path):
    d = json.load(open(path))
    res = {}
    for key, sessions in d.items():
        field, pop, grp = key.split("|")
        cands = [c for c in CANDS if c in sessions[0]] if grp == "pit" else [grp]
        res.setdefault(f"{field}|{pop}", {}).update(boot(sessions, cands))
    print(f"{'field|pop':<26}{'bot':<12}{'PTS':>6}{'p10':>6}{'pnl':>6}{'vol':>6}{'ord':>6}{'elig%':>6}"
          f"{'rkP':>5}{'rkV':>5}{'rkO':>5}{'PnL/s':>8}{'se':>5}{'sd':>6}{'lose%':>6}{'ord/s':>7}{'notl/s':>8}{'pen':>5}")
    for fk, bots in res.items():
        for c, o in sorted(bots.items(), key=lambda kv: -kv[1]["points"]):
            f = lambda x: f"{x:.1f}" if x is not None else "-"
            print(f"{fk:<26}{SHORT[c]:<12}{o['points']:>6.1f}{o['p10']:>6.1f}{o['pnl_pts']:>6.1f}{o['vol_pts']:>6.1f}"
                  f"{o['ord_pts']:>6.1f}{o['elig']:>6.0f}{f(o['rk'][0]):>5}{f(o['rk'][1]):>5}{f(o['rk'][2]):>5}"
                  f"{o['pnl']:>8.1f}{o['se']:>5.1f}{o['sd']:>6.0f}{o['lose']:>6.0f}{o['orders']:>7.0f}{o['notional']:>8.0f}{o['pen']:>5.1f}")
        print()
    json.dump(res, open(path.replace(".json", "_scored.json"), "w"))


if __name__ == "__main__":
    for p in sys.argv[1:]:
        main(p)

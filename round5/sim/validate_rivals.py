"""Replay the R4 RFQs (all customer fills of the R4 logs) through the fitted rival models and compare with what happened:
per-team fills, notional, cost per order, price-bin mix, interval profile. 3089 (us in R4) is kept here, since it was in the auction.
    python round5/sim/validate_rivals.py --fills PATH/cust.csv
"""
import argparse, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from round5.sim.field import BotField  # noqa: E402
from round5.sim.kit import load_kit  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("--fills", required=True); a = ap.parse_args()
C = pd.read_csv(a.fills); n = C.session.nunique()
C["z"] = -C["edge"]; C["cost"] = C.z * C.quantity; C["notl"] = C.price * C.quantity
B = BotField(load_kit("r4"), exclude=())
rng = np.random.default_rng(0)
sim_team = np.empty(len(C), dtype=object); sim_z = np.zeros(len(C))
for k, g in C.groupby("interval_id"):
    z = B.quotes(g.reference_price.values, g.quantity.values, k, rng)
    j = np.argmax(z, 1); sim_team[g.index] = np.array(B.teams)[j]; sim_z[g.index] = z[np.arange(len(g)), j]
C["st"] = sim_team; C["sz"] = np.where(np.isfinite(sim_z), sim_z, 0)
C["team"] = C.team.astype(str)
real = C.groupby("team").agg(fills=("z", "size"), notl=("notl", "sum"), cost=("cost", "sum")) / n
sim = C.assign(scost=C.sz * C.quantity).groupby("st").agg(fills=("sz", "size"), notl=("notl", "sum"), cost=("scost", "sum")) / n
T = real.join(sim, rsuffix="_sim", how="outer").fillna(0)
T["cpo"] = T.cost / T.fills.clip(lower=1e-9); T["cpo_sim"] = T.cost_sim / T.fills_sim.clip(lower=1e-9)
pd.set_option("display.width", 200)
print(T.sort_values("fills", ascending=False).round(1).head(16))
print("corr fills %.3f notional %.3f cost %.3f" % (np.corrcoef(T.fills, T.fills_sim)[0, 1], np.corrcoef(T.notl, T.notl_sim)[0, 1],
                                                    np.corrcoef(T.cost, T.cost_sim)[0, 1]))
C["pb"] = pd.qcut(C.reference_price, 6, labels=False)
for t in ["5709", "7882", "2792", "2259", "5624"]:
    r = C[C.team == t].pb.value_counts(normalize=True).sort_index().round(2).tolist()
    s = C[C.st == t].pb.value_counts(normalize=True).reindex(range(6), fill_value=0).round(2).tolist()
    print(t, "price-bin mix real", r, "sim", s)
q = [.1, .25, .5, .75, .9]
print("winning giveaway per unit quantiles real", np.quantile(C.z, q).round(2), "sim", np.quantile(C.sz, q).round(2))

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from round2.sim.r2sim import run_session
from round2.sim.points import population, score_round

def test_stress():
    cand = ("hem_r2_v1", str(ROOT / "round2" / "strategies" / "hem_r2_v1.py"), {})
    pop = population("competitive")
    all_bots = [cand] + pop

    pnl_list, orders_list, notional_list = [], [], []
    print("Running 20 sessions under 2x Volatility & 0.5x Gap Stress...")
    for seed in range(1, 21):
        res = run_session(all_bots, seed=seed, source="synth", vol_mult=2.0, gap_mult=0.5, field="none")
        d = res["dealers"]["hem_r2_v1"]
        pnl_list.append(d["pnl"])
        orders_list.append(d["cust_trades"])
        notional_list.append(d["cust_notional"])
        if d["stopped"]:
            print(f"Seed {seed} STOPPED: {d['stopped']}")
        if d["penalties"] > 0:
            print(f"Seed {seed} PENALTIES: {d['penalties']}")

    avg_pnl = sum(pnl_list) / len(pnl_list)
    avg_ord = sum(orders_list) / len(orders_list)
    min_pnl = min(pnl_list)
    max_pnl = max(pnl_list)
    print(f"\nStress Results: avgPnL={avg_pnl:.2f}, minPnL={min_pnl:.2f}, maxPnL={max_pnl:.2f}, avgOrders={avg_ord:.1f}")

if __name__ == "__main__":
    test_stress()


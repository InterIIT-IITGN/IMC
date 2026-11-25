"""E15: write the fast-simulator plan (round8/analysis/ideas_plan.json) and the two real-time fields (round8/fields/bt_e15a.json,
bt_e15b.json). Bots: B = best_r8, Q = best_r8_qa3, H = harsh_v1 (all three = best_r8_ideas.py with q_alpha 2 / 3 / 1),
R = raj_v3 (raj_r8_v3_ideas.py). Idea names: round8/IDEAS_TESTS.md."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BI, RI = "round8/strategies/best_r8_ideas.py", "round8/strategies/raj_r8_v3_ideas.py"
BOTS = {"B": (BI, {}), "Q": (BI, {"q_alpha": 3.0}), "H": (BI, {"q_alpha": 1.0}), "R": (RI, {})}
S5 = {m: {"loss_frac": round(0.35 * m, 3), "lf_lo": round(0.2 * m, 3), "lf_hi": round(0.6 * m, 3)} for m in (0.7, 1.3)}
MECH = {"S2": {"vol_pow": 0.5}, "S4": {"hl_lognorm": True}, "S6tr": {"settle_trunc": True},
        "S6bs0": {"book_stop": 0, "settle_trunc": True}, "S6ei5": {"end_intervals": 5, "settle_trunc": True},
        "B1": {"late_book": True}, "B2": {"b2_front": 0.6, "b2_k": 0.4}, "B4": {"b4": True}, "S7": {"room_frac": 0.6},
        "B6": {"ev_cut": 0.0}}
STRESS = ["unif", "half", "drift", "h5", "h7", "rfq0", "rfq320", "slow"]


def plan():
    V = {}; sc = {"synth": [], "holdout": []}
    for b, (f, p) in BOTS.items():
        V[b] = [f, p, b]
        sc["synth"].append(b); sc["holdout"].append(b)
        ideas = dict(MECH)
        if b in ("B", "R"):
            ideas["B6h"] = {"ev_cut": 0.5}
        for i, q in ideas.items():
            n = f"{b}_{i}"
            V[n] = [f, {**p, **q}, b]
            sc["synth"].append(n)
            if not i.startswith("B6"):          # the replayed history has no announced events: B6 = the default there
                sc["holdout"].append(n)
    for s in STRESS:
        sc[s] = list(BOTS)
        if s in ("h5", "h7", "drift"):
            sc[s] += ["B_B4", "R_B4"]
    return {"rivals": "round8/fields/rivals_e13.json", "variants": V, "scen": sc,
            "order": ["synth", "holdout"] + STRESS}


def field(out, cands):
    args = [f"{n}={f}:{json.dumps(p)}" if p else f"{n}={f}" for n, (f, p) in cands.items()]
    subprocess.run([sys.executable, str(ROOT / "round8/fields/make_bt_field.py"), out] + args, check=True)


if __name__ == "__main__":
    P = plan()
    (ROOT / "round8/analysis/ideas_plan.json").write_text(json.dumps(P, indent=1))
    print("plan:", {s: len(v) for s, v in P["scen"].items()})
    B, H, Q, R = ({**BOTS[k][1]} for k in "BHQR")
    field("round8/fields/bt_e15a.json", {
        "best_r8": (BI, B), "B_S1": (BI, {**B, "small_bonus": 6.0}), "B_S3": (BI, {**B, "gap_k": 0.2}),
        "B_S5lo": (BI, {**B, **S5[0.7]}), "B_S5hi": (BI, {**B, **S5[1.3]}), "B_B3": (BI, {**B, "b3": True}),
        "B_S7a": (BI, {**B, "room_frac": 0.5}), "B_S7b": (BI, {**B, "room_frac": 0.7}),
        "harsh_v1": (BI, H), "H_S7": (BI, {**H, "room_frac": 0.6})})
    field("round8/fields/bt_e15b.json", {
        "raj_v3": (RI, R), "R_S1": (RI, {**R, "small_bonus": 6.0}), "R_S5lo": (RI, {**R, **S5[0.7]}),
        "R_S5hi": (RI, {**R, **S5[1.3]}), "R_B3": (RI, {**R, "b3": True}), "R_S7": (RI, {**R, "room_frac": 0.6}),
        "best_r8_qa3": (BI, Q), "Q_S7": (BI, {**Q, "room_frac": 0.6}), "Q_S1": (BI, {**Q, "small_bonus": 6.0}),
        "Q_B3": (BI, {**Q, "b3": True})})

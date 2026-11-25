"""E17 fast-simulator plan: the live-session ideas L1-L7 (round8/strategies/make_live.py) on best_r8 and raj_v3, each paired
with its own default on 100 seeds (synth 910000.., real held-out half 915000..).

    python3 round8/analysis/live_plan.py         # writes round8/analysis/live_plan.json
"""
import json
from pathlib import Path

B = "round8/strategies/best_r8_live.py"
R = "round8/strategies/raj_r8_v3_live.py"
IDEAS = {  # name: params (L6 / L7 act on the intra-interval gap trades: best_r8 only, raj_v3 has gap_k 0)
    "L1off": {"smart_off": True},
    "L1w": {"smart_add": 10.0},
    "L2a": {"l2_neg": 2.0},
    "L2c": {"l2_cut": 10.0},
    "L3": {"l3": [-6.0, 0.0, 4.0]},
    "L4": {"l4_lots": 8},
    "L5a": {"l5_hold": 0.4, "l5_min_bps": 0.0},
    "L5b": {"l5_hold": 0.4, "l5_min_bps": 2.0},
    "L6": {"l6_sec": 2.0},
    "L7": {"l7_fade": 1.5, "l7_follow": 0.5},
}
V = {"B": [B, {}, "B"], "R": [R, {}, "R"]}
for n, p in IDEAS.items():
    V["B_" + n] = [B, p, "B"]
    if n not in ("L6", "L7"):
        V["R_" + n] = [R, p, "R"]
names = list(V)
plan = {"rivals": "round8/fields/rivals_e13.json", "variants": V, "scen": {"synth": names, "holdout": names},
        "order": ["synth", "holdout"]}
Path(__file__).with_name("live_plan.json").write_text(json.dumps(plan, indent=1))
print(len(names), "variants")

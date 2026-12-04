"""bt9_comb: harsh_r9 as control, 9 variants of it (harsh_comb_r9.py) and 13 rivals from bt9_all."""
import json

old = {x["name"]: x for x in json.load(open("round9/fields/bt9_all.json"))}
C = "round9/strategies/harsh_comb_r9.py"
variants = {
    "hc_ack": {"ack_fix": True},
    "hc_tox": {"toxic_bps": 25.0},
    "hc_both": {"ack_fix": True, "toxic_bps": 25.0},
    "hc_flow": {"pts_per_k": 22.0},
    "hc_pnl": {"pts_per_k": 45.0},
    "hc_cap": {"book_cap": 0.985},
    "hc_relief": {"relief_bps": 8.0},
    "hc_alpha": {"q_alpha": 1.3},
    "hc_share": {"share": 0.5},
}
rivals = ["own_tox", "own_base", "raj_v3", "hem_v2", "nf_fl", "deepO", "deepV",
          "crowd1", "crowd3", "crowd4", "impact01", "impact02", "impact03"]
field = [old["harsh_r9"]] + [{"name": n, "file": C, "params": p} for n, p in variants.items()] + [old[n] for n in rivals]
assert len(field) == len({x["name"] for x in field}) == 23
json.dump(field, open("round9/fields/bt9_comb.json", "w"), indent=1)

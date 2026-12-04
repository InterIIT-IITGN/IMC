"""bt9_final: kalp_final and harsh_final, their ablations, their sources, and bt9_ob's rivals (seeds 990000..)."""
import json

old = {x["name"]: x for x in json.load(open("round9/fields/bt9_ob.json"))}
K, H = "round9/strategies/kalp_final_r9.py", "round9/strategies/harsh_final_r9.py"
ours = [
    {"name": "kalp_final", "file": K, "params": {}},
    {"name": "harsh_final", "file": H, "params": {}},
    {"name": "kf_noex", "file": K, "params": {"x_fade": 0.6, "chase_max_bps": None}},    # kalp_final without the exchange changes
    {"name": "kf_rank", "file": K, "params": {"rank": True, "share": 0.35, "per_interval": 25.0}},   # PnL-first version
    {"name": "hf_fade", "file": H, "params": {"chase_max_bps": None}},                    # harsh_r9 + x_fade 0.9 only
    {"name": "hf_cap", "file": H, "params": {"x_fade": 0.6}},                             # harsh_r9 + chase cap only
]
keep = ["harsh_r9", "own_base", "ob_cheap", "ob_rank", "own_tox", "hc_pnl", "raj_v3", "hem_v2", "nf_fl", "deepO", "deepV",
        "crowd1", "crowd3", "crowd4", "impact01", "impact02", "impact03"]
field = ours + [old[n] for n in keep]
assert len(field) == len({x["name"] for x in field}) == 23
json.dump(field, open("round9/fields/bt9_final.json", "w"), indent=1)
for x in field:
    print(x["name"], x["file"], x["params"])

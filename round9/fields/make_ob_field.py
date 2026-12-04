"""bt9_ob: own_base with harsh_r9 features (kalp_obh_r9.py), beside harsh_r9, own_base and rivals."""
import json

old = {x["name"]: x for x in json.load(open("round9/fields/bt9_comb.json"))}
F = "round9/strategies/kalp_obh_r9.py"
variants = {
    "ob_params": {"q_alpha": 1.0, "relief_bps": 5.0, "share": 0.35, "per_interval": 25.0},
    "ob_cheap": {"lam_max": 2.0},
    "ob_buckets": {"buckets": True},
    "ob_rank": {"rank": True, "share": 0.35, "per_interval": 25.0},
    "ob_room": {"room_share": True},
    "ob_bookcap": {"book_cap": 0.95},
    "ob_rankbk": {"rank": True, "buckets": True, "share": 0.35, "per_interval": 25.0},
}
keep = ["harsh_r9", "own_base", "own_tox", "hc_ack", "hc_pnl", "raj_v3", "hem_v2", "nf_fl", "deepO", "deepV",
        "crowd1", "crowd3", "crowd4", "impact01", "impact02", "impact03"]
field = [old[n] for n in keep] + [{"name": n, "file": F, "params": p} for n, p in variants.items()]
assert len(field) == len({x["name"] for x in field}) == 23
json.dump(field, open("round9/fields/bt9_ob.json", "w"), indent=1)

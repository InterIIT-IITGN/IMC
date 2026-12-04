"""bt9_all = bt9_nf with raj_v12, harsh_v2, crowd0, impact04 replaced by harsh_r9, raj_v8, hem_v2, own_tox."""
import json

nf = json.load(open("round9/fields/bt9_nf.json"))
imp = {x["name"]: x for x in json.load(open("round9/fields/bt9_imp.json"))}
swap = {
    "raj_v12": {"name": "raj_v8", "file": "round9/raj_bots/raj_v8.py", "params": {}},
    "harsh_v2": {"name": "harsh_r9", "file": "round9/harsh/harsh_r9_v1.py", "params": {}},
    "crowd0": {"name": "hem_v2", "file": "round9/hem/hem_r9_v2.py", "params": {}},
    "impact04": imp["own_tox"],
}
field = [swap.get(x["name"], x) for x in nf]
json.dump(field, open("round9/fields/bt9_all.json", "w"), indent=1)

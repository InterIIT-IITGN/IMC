"""Write a variants file: python mk_vars.py OUT.json name=key:val,key:val ...   (base v3 always first)"""
import json
import sys
from pathlib import Path

BOT = "round8/final_submission/3089_round8.py"
out = {"v3": [BOT, {}]}
for a in sys.argv[2:]:
    name, kv = a.split("=", 1)
    prm = {}
    for x in kv.split(","):
        k, v = x.split(":")
        prm[k] = json.loads(v)
    out[name] = [BOT, prm]
Path(sys.argv[1]).write_text(json.dumps(out, indent=1))
print(len(out), "variants")

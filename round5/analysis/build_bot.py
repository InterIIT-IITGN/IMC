import json, sys
c = json.load(open("round5/analysis/constants.json"))
s = open("round5/strategies/bhavay_r5_v1.template.py").read().replace("__CONST__", json.dumps(c, separators=(",", ":")))
open("round5/strategies/bhavay_r5_v1.py", "w").write(s); print("built", len(s))

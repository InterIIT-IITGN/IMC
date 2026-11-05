"""Local rfq/settlement.py cannot parse rand(); write a copy of the R5 rules with each rand(lo,hi) replaced by its mean."""
import re, sys
src, dst = "r5/r5_settlement_rules.csv", sys.argv[1]
t = open(src).read()
t = re.sub(r"rand\(\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*\)", lambda m: repr((float(m.group(1)) + float(m.group(2))) / 2), t)
open(dst, "w").write(t)

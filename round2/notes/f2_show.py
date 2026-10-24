"""Compact view of an f2_aggr_points --dump file. Usage: python f2_show.py dump.json [--short]"""
import json, sys, re
d = json.load(open(sys.argv[1]))
pops = sorted({k.split("|")[0] for k in d}, key=["r1like", "competitive", "hogwar", "sleepy"].index)
labs = []
for k in d:
    l = k.split("|")[1]
    if l not in labs: labs.append(l)
def short(l):
    l = l.replace("pts_f2_00_base ", "").replace("kalp_r2_v4", "v4").replace("round2/strategies/", "")
    return (l.replace('"min_edge"', "me").replace('"win_bonus"', "b").replace('"target_pw"', "q").replace('"theta"', "th")
             .replace('"wt_target"', "wt").replace('"', "").replace("{", "").replace("}", ""))
print(f"{'setting':<34}" + "".join(f"| {p:^30}" for p in pops))
print(f"{'':<34}" + "".join(f"| {'PTS  +cush  avgPnL sdS el% el+%':^30}" for p in pops))
for l in labs:
    row = f"{short(l):<34}"
    for p in pops:
        a = d.get(f"{p}|{l}|0.0"); b = d.get(f"{p}|{l}|28.0")
        if not a: row += "| " + " " * 30; continue
        row += f"| {a['total']:5.1f} {b['total']:6.1f} {a['avg_pnl']:8.1f} {a['sess_sd']:4.0f} {a['elig']:4.0f} {b['elig']:4.0f} "
    print(row)

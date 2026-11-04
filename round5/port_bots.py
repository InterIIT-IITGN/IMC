"""Port the team's Round 4 bots to Round 5: rebuild each bot's MODEL from the R5 kit and generalise its R4 sizes.

    python round5/port_bots.py                   # every bot in BOTS -> round5/ports/<name>_r5.py
    python round5/port_bots.py --types weak      # also give the bots the weak R5 customer-type estimates

Two MODEL formats are supported (each detected from the bot's own MODEL keys):
  raj      ids, parents, const, W, c, N, sigma, phi, loc_var, tot_var, types   (raj_r4_v5/v51/v6, iit_hybrid_v1, kalp_r4_v3)
           built exactly as round5/build_r5.py (Raj's round4/v5/build.py on the R5 rules), plus "nb"
  harsh    weights, constants, noise, sigma, phi, gap_var, fit_rows              (harsh_r4_v1, raj_r4_hx, bhavay_r4_*)
           weights / constants / noise / sigma reproduce Harsh's R4 MODEL exactly on R4 data; phi = AR(1) of the total gap
           (exchange - resolved formula) and gap_var its variance, within 0.015 of Harsh's R4 values (base: 0 and 1e-4)
Size edits are regex rules for the R4 shapes (200 products, 30 base). Any line still holding 30, 200, 201 or 170 is printed
for review; the [:200] caps stay (the runner's limit is 200 actions per call). Fitting uses training rows 0..1800 only.
"""
import argparse
import ast
import csv
import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "round5"))
from build_r5 import TYPES, TRAIN_ROWS, model as raj_model  # noqa: E402
from formulas import compile_rules  # noqa: E402

BOTS = ["round4/strategies/iit_hybrid_v1.py", "round4/strategies/kalp_r4_v3.py", "round4/rivals_team/raj_r4_v5.py",
        "round4/rivals_team/raj_r4_v51.py", "round4/rivals_team/raj_r4_v6.py", "round4/rivals_team/harsh_r4_v1.py",
        "round4/rivals_team/raj_r4_hx.py", "round4/rivals_team/bhavay_r4_bot.py", "round4/rivals_team/bhavay_r4_v2.py",
        "round4/rivals_team/bhavay_r4_v3.py"]
R4_TYPES_LINE = "self.types={'AU3P':1,'WX2F':1,'ZE1K':1,'CJ4N':-1,'DQ2W':-1,'RT3B':-1}"

SIZE_RULES = [
    (r"range\(1,\s*201\)", "range(1, NP + 1)"),
    (r"\((\s*)200,(\s*)30(\s*)\)", "(NP, NB)"),
    (r"\((\s*)200,(\s*)200(\s*)\)", "(NP, NP)"),
    (r"zeros\(200\)", "zeros(NP)"),
    (r"zeros\(30\)", "zeros(NB)"),
    (r"ones\(200\)", "ones(NP)"),
    (r"\[:30\]", "[:NB]"),
    (r"\[30:\]", "[NB:]"),
    (r"\[:30,", "[:NB,"),
    (r",\s*:30\]", ", :NB]"),
    (r",\s*30:\]", ", NB:]"),
    (r"::201\]", "::NP + 1]"),
    (r"range\(30\)", "range(NB)"),
    (r"range\(200\)", "range(NP)"),
    (r"range\(30,\s*200\)", "range(NB, NP)"),
    (r"\bi\s*<\s*30\b", "i < NB"),
    (r"\bi\s*>=\s*30\b", "i >= NB"),
    (r"\(n,\s*30\)", "(n, NB)"),
]


def harsh_model():
    f = compile_rules(rnd="r5")
    ids, nb = f["ids"], len(f["roots"])
    with open(ROOT / "r5" / "r5_data.csv", newline="") as fh:
        rows = list(csv.DictReader(fh))[:TRAIN_ROWS]
    X = np.array([[float(r[k]) for k in ids] for r in rows])
    G = X - (X[:, :nb] @ f["W"].T + f["c"])
    g0, g1 = G[:-1], G[1:]
    phi = np.sum(g0 * g1, 0) / np.maximum(np.sum(g0 * g0, 0), 1e-12)
    phi[:nb] = 0.0
    var = G.var(0)
    var[:nb] = 1e-4
    sig = np.diff(np.log(X[:, :nb]), axis=0).std(0)
    lists = lambda M: [[(j, float(v)) for j, v in enumerate(row) if abs(v) > 1e-12] for row in M]
    return {"weights": lists(f["W"]), "constants": [float(x) for x in f["c"]], "noise": lists(f["N"]),
            "sigma": [float(x) for x in sig], "phi": [float(x) for x in phi], "gap_var": [float(x) for x in var],
            "fit_rows": [0, TRAIN_ROWS - 1]}


def port(path, types):
    src = (ROOT / path).read_text(encoding="utf-8")
    lines = src.splitlines(keepends=True)
    idx = [i for i, l in enumerate(lines) if l.startswith("MODEL = {")]
    if len(idx) != 1:
        raise SystemExit(f"{path}: expected one MODEL line")
    keys = set(ast.literal_eval(lines[idx[0]][len("MODEL = "):]))
    f = compile_rules(rnd="r5")
    np_, nb = len(f["ids"]), len(f["roots"])
    if "parents" in keys:
        m, fam = raj_model(types), "raj"
    elif "weights" in keys:
        m, fam = harsh_model(), "harsh"
    else:
        raise SystemExit(f"{path}: unknown MODEL format {sorted(keys)}")
    lines[idx[0]] = f"MODEL = {m!r}\nNP, NB = {np_}, {nb}          # R5: products, base (LAST_PRICE) products\n"
    text = "".join(lines)
    head, model_line, body = text.partition(lines[idx[0]])
    counts = {}
    for pat, rep in SIZE_RULES:
        body, k = re.subn(pat, rep, body)
        if k:
            counts[pat] = k
    tmap = {c: (1 if v == "smart" else -1) for c, v in TYPES[types].items()}
    if R4_TYPES_LINE in body:
        body = body.replace(R4_TYPES_LINE, f"self.types={tmap!r}   # R5: {types} customer-type estimates (round5/README.md)")
        counts["types"] = 1
    text = head + model_line + body
    left = [f"{i + 1}: {l.strip()[:120]}" for i, l in enumerate(text.splitlines())
            if not l.startswith("MODEL = {") and re.search(r"\b(30|200|201|170)\b", l) and "[:200]" not in l]
    return text, fam, counts, left


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--types", default="none", choices=sorted(TYPES))
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    out_dir = ROOT / "round5" / "ports"
    out_dir.mkdir(parents=True, exist_ok=True)
    for path in BOTS:
        if a.only and a.only not in path:
            continue
        text, fam, counts, left = port(path, a.types)
        name = Path(path).stem + ("_r5" if a.types == "none" else f"_r5{a.types[0]}") + ".py"
        (out_dir / name).write_text(text, encoding="utf-8")
        print(f"== {name} ({fam}): {sum(counts.values())} edits {counts}")
        for l in left:
            print("   review:", l)


if __name__ == "__main__":
    main()

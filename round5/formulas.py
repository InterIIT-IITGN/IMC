# Copied from origin/raj_v4_final:round4/analysis/formulas.py; only the rules path is parameterised (rnd).
"""Offline affine settlement compiler; preserves every inherited random factor.

No eval, no expression execution. Each rand occurrence is an independent
uniform shock; a parent's shock is shared by every descendant of that parent.
Independence between distinct rand terms is an explicit local-model assumption.
"""
import ast
import csv
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def compile_rules(path=None, rnd="r5"):
    with Path(path or ROOT / f"{rnd}/{rnd}_settlement_rules.csv").open() as f:
        rules = dict(csv.reader(f))
    rules.pop("product")
    ids = list(rules)
    roots = [k for k, v in rules.items() if v == "LAST_PRICE"]
    shocks, local, resolved = [], {}, {}

    def add(a, b, sign=1):
        out = dict(a)
        for key, val in b.items():
            out[key] = out.get(key, 0.0) + sign * val
        return out

    def parse(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return {"constant": float(node.value)}
        if isinstance(node, ast.Name) and node.id in ids:
            return {node.id: 1.0}
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            return {k: (-v if isinstance(node.op, ast.USub) else v) for k, v in parse(node.operand).items()}
        if isinstance(node, ast.BinOp):
            a, b = parse(node.left), parse(node.right)
            if isinstance(node.op, (ast.Add, ast.Sub)):
                return add(a, b, -1 if isinstance(node.op, ast.Sub) else 1)
            if isinstance(node.op, ast.Mult):
                if set(a) == {"constant"}:
                    return {k: a["constant"] * v for k, v in b.items()}
                if set(b) == {"constant"}:
                    return {k: b["constant"] * v for k, v in a.items()}
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "rand" and len(node.args) == 2 and not node.keywords):
            a, b = map(parse, node.args)
            if set(a) == set(b) == {"constant"} and a["constant"] <= b["constant"]:
                low, high = a["constant"], b["constant"]
                key = f"shock_{len(shocks)}"
                shocks.append((key, low, high))
                return {"constant": (low + high) / 2, key: 1.0}
        raise ValueError(f"Unsupported settlement expression: {ast.dump(node)}")

    for key, text in rules.items():
        if text == "LAST_PRICE":
            local[key] = resolved[key] = {key: 1.0}
            continue
        local[key] = parse(ast.parse(text, mode="eval").body)
        expanded = {}
        for ref, weight in local[key].items():
            if ref == "constant" or ref.startswith("shock_"):
                expanded = add(expanded, {ref: weight})
            else:
                if ref not in resolved:
                    raise ValueError(f"Forward reference or cycle: {key} -> {ref}")
                expanded = add(expanded, {k: weight * v for k, v in resolved[ref].items()})
        resolved[key] = expanded
    w = np.array([[resolved[k].get(r, 0.0) for r in roots] for k in ids])
    c = np.array([resolved[k].get("constant", 0.0) for k in ids])
    noise = np.array([[resolved[k].get(r, 0.0) * (hi - lo) / np.sqrt(12)
                       for r, lo, hi in shocks] for k in ids])
    return {"ids": ids, "roots": roots, "rules": rules, "local": local,
            "resolved": resolved, "shocks": shocks, "W": w, "c": c, "N": noise}


def settle(compiled, last, rng=None):
    """Mean if rng is None; otherwise one shared draw per primitive random term."""
    f = compiled
    values = f["W"] @ np.array([last[k] for k in f["roots"]]) + f["c"]
    if rng is not None:
        values += f["N"] @ np.array([rng.uniform(-3 ** .5, 3 ** .5) for _ in f["shocks"]])
    return dict(zip(f["ids"], values.tolist()))

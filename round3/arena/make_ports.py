"""Build Round 3 ports of the earlier Sayeed bots and team submissions: round3/arena/legacy/*.py -> round3/arena/ports/*_r3.py.

Each port is one self-contained file (submittable): the legacy code with its constants retuned for A, B, C = A + B,
followed by chassis_r3.py. Dealer(r3_book=True) (the default) = legacy quoting + the R3 trend book;
Dealer(r3_book=False) = the legacy bot alone with only the constant tweaks.

    python round3/arena/make_ports.py
"""
from pathlib import Path

HERE = Path(__file__).resolve().parent
LEGACY = HERE / "legacy"
PORTS = HERE / "ports"

R1_RULES = ('SETTLEMENT_RULES = {"A": "LAST_PRICE", "B": "2*A"}',
            'SETTLEMENT_RULES = {"A": "LAST_PRICE", "B": "LAST_PRICE", "C": "A + B"}')
R1_MOVE = ('MOVE_STD = {"A": 0.32, "B": 0.64}',
           'MOVE_STD = {"A": 0.318, "B": 0.20, "C": 0.375}   # R3 per-tick price sd (r3_data.csv)')
# a trend book swings about +-450 per session; the R1 drawdown stops (60 PnL, 2.65 R) would trip on it
R1_STOPS = (("drawdown_stop=60.0", "drawdown_stop=400.0"), ("drawdown_stop_R=2.65", "drawdown_stop_R=10.0"))

# Round 3 replacement for the R2 A-E neutral optimisers: C against A + B, A = B = -C, held to settlement.
# {sig} / {ret} / {zero} are filled per bot: _target(...) -> target, or _solve(...) -> (target, value).
R2_SOLVER = '''    def {sig}:
        """R3: neutral gap arb, C against A + B (A = B = -C), with fees x hysteresis and the soft capacity charge.
        With the R3 chassis on, positions are relative to the trend book, so the target deviation is 0."""
        if getattr(self, "_r3_on", False):
            return {zero}
        specs, px = market["products"], market["prices"]
        closing = bool(market.get("closing"))
        if not self.arb_on:
            return {zero}
        caps = {{}}
        for k in KEYS:
            hi, lo = bounds(specs[k], closing)
            caps[k] = (int(math.floor(hi * self.arb_fraction)), int(math.floor(lo * self.arb_fraction)))
        fees = {{k: float(specs[k].get("fee_per_unit", 0.0)) +
                   float(specs[k].get("fee_rate", 0.0)) * px[k] * float(specs[k].get("multiplier", 1.0))
                for k in KEYS}}
        if h is None:
            h = 1.0 if closing or actual_cost else getattr(self, "hysteresis", 1.0)
        shadow = 0.0 if closing or actual_cost else getattr(self, "capacity_value", 0.0)
        reserve = getattr(self, "reserve_units", 0)
        soft = {{k: (max(0, hi - reserve), max(0, lo - reserve)) for k, (hi, lo) in caps.items()}}
        g = px["C"] - px["A"] - px["B"]
        lo_c = -min(caps["C"][1], caps["A"][0], caps["B"][0])
        hi_c = min(caps["C"][0], caps["A"][1], caps["B"][1])
        best_v, best_c = -float("inf"), 0
        for c in range(int(lo_c), int(hi_c) + 1):
            v = -g * c - h * fees["C"] * abs(c - pos.get("C", 0.0))
            v -= h * (fees["A"] * abs(-c - pos.get("A", 0.0)) + fees["B"] * abs(-c - pos.get("B", 0.0)))
            v -= shadow * (max(c - soft["C"][0], -c - soft["C"][1], 0) + max(-c - soft["A"][0], c - soft["A"][1], 0)
                           + max(-c - soft["B"][0], c - soft["B"][1], 0))
            if v > best_v + 1e-9:
                best_v, best_c = v, c
        target = {{"A": float(-best_c), "B": float(-best_c), "C": float(best_c)}}
        return {ret}

'''
R2_TARGET = R2_SOLVER.format(sig="_target(self, market, pos, actual_cost=False, h=None)",
                             zero="{k: 0.0 for k in KEYS}", ret="target")
R2_SOLVE = R2_SOLVER.format(sig="_solve(self, market, pos, h=None, actual_cost=False)",
                            zero="({k: 0.0 for k in KEYS}, 0.0)", ret="(target, best_v)")
R2_FAIR = (('return {"A": a, "B": b, "C": 2 * a, "D": 2 * b, "E": 2 * a + 2 * b}', 'return {"A": a, "B": b, "C": a + b}'),
           ('return {"A": a, "B": b, "C": 2*a, "D": 2*b, "E": 2*a + 2*b}', 'return {"A": a, "B": b, "C": a + b}'))


def replace_method(text, name, new, until):
    start = text.index(f"    def {name}(")
    end = text.index(f"    def {until}(", start)
    return text[:start] + new + text[end:]


def r2_consts(text, name):
    text = sub(text, 'KEYS = ("A", "B", "C", "D", "E")', 'KEYS = ("A", "B", "C")', name)
    text = sub(text, 'WEIGHTS = {"A": (1, 0), "B": (0, 1), "C": (2, 0), "D": (0, 2), "E": (2, 2)}',
               'WEIGHTS = {"A": (1, 0), "B": (0, 1), "C": (1, 1)}', name)
    text = sub(text, 'VOL = {"A": 1.0, "B": 0.62, "C": 2.0, "D": 1.24, "E": 2.35}',
               'VOL = {"A": 1.0, "B": 0.62, "C": 1.18}', name)
    for old, new in R2_FAIR:
        text = text.replace(old, new)
    return text.replace("total_intervals=20", "total_intervals=10")


def sub(text, old, new, name):
    if old not in text:
        raise SystemExit(f"{name}: pattern not found: {old[:60]}")
    return text.replace(old, new)


def port(path):
    text = path.read_text(encoding="utf-8")
    name = path.stem
    if name in ("sub_r2_3089", "hem_r2_v2"):          # sub_r2_3089 = harsh_r2_v2 (the R2 submission)
        text = replace_method(r2_consts(text, name), "_target", R2_TARGET, "hedge")
    elif name == "kalp_harsh_r2_v1":
        text = replace_method(r2_consts(text, name), "_solve", R2_SOLVE, "hedge")
        text = sub(text, 'self.gap_abs += (abs(px["C"]-2*px["A"]) + abs(px["D"]-2*px["B"]) +\n'
                         '                             abs(px["E"]-2*px["A"]-2*px["B"]))/3',
                   'self.gap_abs += abs(px["C"]-px["A"]-px["B"])', name)
    elif name == "kalp_r2_v7":
        # its gap arb maps C to -2A (R2's C = 2A): wrong for R3, so it is off (the chassis owns the exchange book)
        text = sub(text, 'W = {"A": (1.0, 0.0), "B": (0.0, 1.0), "C": (2.0, 0.0), "D": (0.0, 2.0), "E": (2.0, 2.0)}',
                   'W = {"A": (1.0, 0.0), "B": (0.0, 1.0), "C": (1.0, 1.0)}', name)
        text = sub(text, 'PRODUCTS = ("A", "B", "C", "D", "E")', 'PRODUCTS = ("A", "B", "C")', name)
        text = sub(text, "arb=True, arb_frac=1.0", "arb=False, arb_frac=1.0", name)
        text = sub(text, "sig_b=0.197", "sig_b=0.20", name)
        for old, new in R2_FAIR:
            text = text.replace(old, new)
        text = text.replace("total_intervals=20", "total_intervals=10")
    else:
        text = sub(text, *R1_RULES, name)
        if "MOVE_STD = " in text:
            text = sub(text, *R1_MOVE, name)
        for old, new in R1_STOPS:
            if old in text:
                text = text.replace(old, new)
    head = f'"""Round 3 port of {name} (round3/arena/make_ports.py): legacy quoting + R3 chassis (see the end of the file)."""\n'
    return head + text + "\n" + (HERE / "chassis_r3.py").read_text(encoding="utf-8")


def main():
    PORTS.mkdir(exist_ok=True)
    for path in sorted(LEGACY.glob("*.py")):
        out = PORTS / f"{path.stem}_r3.py"
        out.write_text(port(path), encoding="utf-8")
        print(out.relative_to(HERE.parents[1]))


if __name__ == "__main__":
    main()

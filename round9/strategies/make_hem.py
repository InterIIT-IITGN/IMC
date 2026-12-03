"""Build round9/strategies/raj_r9_c4s_hem.py: raj_r9_small_c4s + Hem's two quote add-ons from hem_r9_v2.

    python3 round9/strategies/make_hem.py            # write raj_r9_c4s_hem.py
    python3 round9/strategies/make_hem.py --check    # also rebuild Hem's bot from raj_r9_v3 and compare (AST)

Hem's v2 (round9/team_bots/hem_r9_v2.py) = raj_r9_v3 + two changes, both in the quote value of an RFQ:
  1. group relief: up to group_relief_bps x (how much the fill reduces a group that is past group_relief_start of its
     limit), capped at group_relief_cost_cap currency an order, faded to 0 as the signal turns against the fill.
  2. mid-order tilt: for RFQs of 400-1,600 notional, the per-order bonus moves by mid_order_tilt x itself, up when the
     signal favours the fill (alpha > 10 bps), down when it opposes it (alpha <= -10).
It led raj_v3 on PnL in every team field (Kalp's +7.6k t +1.6, field J +15.7k, J2 +11.7k t +8.3) with the same flow.
The patches below are taken verbatim from Hem's file; --check applies them to raj_r9_v3 and confirms the result is
Hem's bot. With group_relief_bps 0 and mid_order_tilt 0 the built file makes raj_r9_small_c4s's decisions.
"""
import ast
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
HEM = ROOT / "round9" / "team_bots" / "hem_r9_v2.py"
SRC = HERE / "raj_r9_small_c4s.py"
OUT = HERE / "raj_r9_c4s_hem.py"

SIG_ADD = (",\n                 group_relief_bps=3.0, group_relief_start=0.75, group_relief_cost_cap=1.0,\n"
           "                 group_relief_alpha_floor=-5.0, mid_order_tilt=0.5")
ATTR_OLD = "        self.skew_bps = skew_bps               # value of using up / freeing a product's whole limit\n"
QUOTE = "    def _quote(self, orders, market, portfolio):\n"
VALUE_OLD = ("        bonus = self.lam * (self.flow_bonus_bps / self.tilt + self.tilt * self.order_bonus / notional * 1e4)\n"
             "        value = alpha + inventory + bonus\n")


def hem_blocks():
    """The three code blocks Hem added, cut from his file between fixed anchors."""
    h = HEM.read_text()
    i = h.index("        self.skew_bps = skew_bps               # baseline product-inventory value\n")
    j = h.index("        self.flow_bonus_bps = flow_bonus_bps")
    attrs = h[i:j]
    i = h.index("    def _group_relief_value(")
    j = h.index(QUOTE)
    method = h[i:j]
    i = h.index("        bonus = self.lam * (self.flow_bonus_bps")
    j = h.index("        # edge that maximises (edge + value)", i)
    value = h[i:j]
    return attrs, method, value


def patch(text, header):
    attrs, method, value = hem_blocks()
    t = ast.parse(text)
    init = next(fn for c in t.body if isinstance(c, ast.ClassDef) and c.name == "Dealer"
                for fn in c.body if isinstance(fn, ast.FunctionDef) and fn.name == "__init__")
    last = init.args.defaults[-1]
    lines = text.splitlines(keepends=True)
    ln = last.end_lineno - 1
    rest = lines[ln][last.end_col_offset:]
    assert rest.startswith("):"), rest
    lines[ln] = lines[ln][:last.end_col_offset] + SIG_ADD + rest
    text = "".join(lines)
    for old, new in ((ATTR_OLD, attrs), (QUOTE, method + QUOTE), (VALUE_OLD, value)):
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    return header + text


def main():
    OUT.write_text(patch(SRC.read_text(),
                         "# raj_r9_c4s_hem: raj_r9_small_c4s + Hem's group relief and mid-order tilt (hem_r9_v2; on by default).\n"
                         "# Built by round9/strategies/make_hem.py: edit the generator.\n"))
    print("wrote", OUT)
    if "--check" in sys.argv:
        rebuilt = patch((HERE / "raj_r9_v3.py").read_text(), "")
        assert ast.dump(ast.parse(rebuilt)) == ast.dump(ast.parse(HEM.read_text())), "rebuilt Hem bot differs"
        print("check: raj_r9_v3 + these patches == hem_r9_v2 (AST)")
        print(f"raj_r9_c4s_hem: {len(OUT.read_text().splitlines()) - len(SRC.read_text().splitlines())} lines added to raj_r9_small_c4s")


if __name__ == "__main__":
    main()

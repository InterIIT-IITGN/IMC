"""Add a base-price momentum term to a Raj-family dealer (raj_r4_v5 / v51 / v6, iit_hybrid_v1, kalp_r4_v3 and their R5 ports).

    python round5/momentum_patch.py IN.py OUT.py

Why: in the official R4 sessions the top teams earned ~120k per session from exposure to base-price moves (positions x
change of the formula value), while our gap books were close to factor-neutral (round5/README.md). Base prices trend within
live sessions: a sign bet on an EWMA of past moves earns +0.006 to +0.008 per-tick sd, t +5.6 to +8.2 across 32 sessions.

What the patch does (text edits, each checked to apply exactly once):
  * constructor: mom_hl (EWMA half-life of base price changes, ticks), mom_beta (expected next-tick move per unit of that
    EWMA), mom_hmax (horizon cap: the trend is assumed to persist this many ticks at most)
  * _observe: updates the EWMA of each base's price change (spread over skipped price versions)
  * _move: adds W @ (mom_beta * min(h, mom_hmax) * ewma), the trend carried by every product through its base loadings, so
    the book's optimiser takes trend exposure through formula products as well as base products, inside its usual
    risk term and limits. mom_beta = 0 reproduces the original bot exactly.
"""
import re
import sys
from pathlib import Path

EDITS = [
    # constructor parameters (keyword defaults; Dealer() and keyword overrides are unaffected)
    (r"    def __init__\(self, ", "    def __init__(self, mom_hl=20., mom_beta=.1, mom_hmax=40., ", 1),
    (r"\n        m = MODEL\n",
     "\n        m = MODEL\n"
     "        self.mom_hl, self.mom_beta, self.mom_hmax = max(1., float(mom_hl)), float(mom_beta), max(1., float(mom_hmax))\n"
     "        self.mom_lam = .5 ** (1. / self.mom_hl); self.mom = None; self.mom_p = None\n", 1),
    # momentum state, right after the new price vector is stored
    (r"            self\.p = p; self\.pv = pv\n",
     "            self.p = p; self.pv = pv\n"
     "            nbm = self.W.shape[1]\n"
     "            if self.mom_p is None:\n"
     "                self.mom = np.zeros(nbm)\n"
     "            elif gap_versions >= 1:\n"
     "                k = min(100, gap_versions); dec = self.mom_lam ** k\n"
     "                self.mom = dec * self.mom + (1. - dec) * (p[:nbm] - self.mom_p) / k\n"
     "            self.mom_p = p[:nbm].copy()\n", 1),
    # expected move: add the trend carried through the base loadings, and the informed-flow drift
    (r"(    def _move\(self, h, book=False\):\n(?:.*\n)*?)(        return m\n)",
     r"\1        if self.mom_beta and self.mom is not None:\n"
     r"            m = m + self.W @ (self.mom_beta * min(h, self.mom_hmax) * self.mom)\n"
     r"        if self.flow_k and self.fS is not None:\n"
     r"            m = m + self.W @ (self.flow_k * (h if h <= 1. else self.flow_h) * self.fS)\n\2", 1),
    # informed-flow state: parameters, decay with the price versions, update from every new typed RFQ
    (r"    def __init__\(self, ", "    def __init__(self, flow_k=0., flow_tau=100., flow_h=50., ", 1),
    (r"        self\.mom_lam = \.5 \*\* \(1\. / self\.mom_hl\); self\.mom = None; self\.mom_p = None\n",
     "        self.mom_lam = .5 ** (1. / self.mom_hl); self.mom = None; self.mom_p = None\n"
     "        self.flow_k, self.flow_tau, self.flow_h = float(flow_k), max(1., float(flow_tau)), max(1., float(flow_h))\n"
     "        self.fS = None; self.fseen = set()\n", 1),
    (r"            self\.mom_p = p\[:nbm\]\.copy\(\)\n",
     "            self.mom_p = p[:nbm].copy()\n"
     "            if self.fS is None:\n"
     "                self.fS = np.zeros(nbm)\n"
     "            elif gap_versions >= 1:\n"
     "                self.fS *= math.exp(-min(100, gap_versions) / self.flow_tau)\n", 1),
    (r"            self\._flow\(orders\)\n",
     "            self._flow(orders)\n"
     "            self._flow2(orders)\n", 1),
    (r"    def _impact_move\(self, h\):\n",
     "    def _flow2(self, orders):\n"
     "        \"\"\"Informed-flow signal per base: decayed sum of side x type x quantity x base loading of typed customers' RFQs\n"
     "        (R4 live sessions: predicts base moves, +0.07 corr at 100 ticks, ~3e-5 price per tick per unit).\"\"\"\n"
     "        if not self.flow_k or self.fS is None:\n"
     "            return\n"
     "        for o in orders:\n"
     "            oid = o.get(\"order_id\")\n"
     "            if oid is None or oid in self.fseen:\n"
     "                continue\n"
     "            self.fseen.add(oid)\n"
     "            typ = self.types.get(o.get(\"customer_id\"), 0)\n"
     "            i = self.index.get(o.get(\"product_id\"))\n"
     "            if not typ or i is None or o.get(\"side\") not in (\"BUY\", \"SELL\"):\n"
     "                continue\n"
     "            q = float(o.get(\"quantity\", 0.) or 0.)\n"
     "            self.fS += (1. if o[\"side\"] == \"BUY\" else -1.) * typ * q * self.W[i]\n\n"
     "    def _impact_move(self, h):\n", 1),
]


def patch(text):
    for pat, rep, count in EDITS:
        text, k = re.subn(pat, rep, text, count=1)
        if k != count:
            raise SystemExit(f"pattern not found: {pat[:60]!r}")
    return text


def main():
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(patch(src.read_text(encoding="utf-8")), encoding="utf-8")
    print(dst)


if __name__ == "__main__":
    main()

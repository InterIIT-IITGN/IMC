"""Who wins the customer RFQs, by product price bucket (the volume ranking is notional = quantity x price).

    python round5/analysis/who_wins.py [BOT ...] [--pop competitive] [--sessions 4]

Runs shared R5 sim sessions (the given bots, default every round5/ports/*_r5.py, plus rivals), captures the engine's trades and
the generated RFQs, and prints per price bucket: RFQs, share filled, notional, winners, and the winning price's edge against
the exchange price at matching (+ = dealer-favourable), in price units.
"""
import argparse
import collections
import glob
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from round5.sim import r5sim as S, points as P  # noqa: E402

CAPTURE = {}


class _Eng(S.R4Engine):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        CAPTURE["eng"] = self


S.R4Engine = _Eng
_gen = S.SynthCustomers.generate


def _generate(self, interval_id, market, state, rng):
    state, orders = _gen(self, interval_id, market, state, rng)
    CAPTURE.setdefault("rfqs", []).extend((o.order_id, o.product_id, o.quantity, market["prices"][o.product_id]) for o in orders)
    return state, orders


S.SynthCustomers.generate = _generate


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("bots", nargs="*")
    ap.add_argument("--pop", default="competitive")
    ap.add_argument("--sessions", type=int, default=4)
    a = ap.parse_args()
    files = a.bots or sorted(glob.glob(str(ROOT / "round5/ports/*_r5.py")))
    bots = [(Path(f).stem.replace("_r5", ""), f, {}) for f in files]
    edges = [0, 100, 300, 1000, 3000, 10000, 1e9]
    names = ["<100", "100-300", "300-1k", "1k-3k", "3k-10k", ">10k"]
    tot = collections.defaultdict(lambda: {"rfq": 0, "fill": 0, "notional": 0.0, "rfq_notional": 0.0,
                                           "win": collections.Counter(), "wnot": collections.Counter(), "edge": []})
    for s in range(a.sessions):
        CAPTURE.clear()
        res = S.run_session(bots + P.population(a.pop, n=23 - len(bots)), seed=7000 + s, source="synth", limit_mode="abs",
                            customers="default", intervals=10)
        eng = CAPTURE["eng"]
        label = {f"dealer_{i}": lab for i, lab in enumerate(res["dealers"], 1)}
        meta = {oid: (pid, q, px) for oid, pid, q, px in CAPTURE["rfqs"]}
        for oid, (pid, q, px) in meta.items():
            b = np.searchsorted(edges, px, side="right") - 1
            tot[b]["rfq"] += 1
            tot[b]["rfq_notional"] += q * px
        for t in eng.trades:
            if t["counterparty"] != "customer" or t["order_id"] not in meta:
                continue
            pid, q, px = meta[t["order_id"]]
            b = np.searchsorted(edges, px, side="right") - 1
            who = label.get(t["dealer_id"], t["dealer_id"])
            who = who if not who.startswith("r") or "_" in who else "rivals"
            cell = tot[b]
            cell["fill"] += 1
            cell["notional"] += t["quantity"] * t["price"]
            cell["win"][who] += 1
            cell["wnot"][who] += t["quantity"] * t["price"]
            sgn = 1 if t["side"] == "BUY" else -1          # dealer's side
            cell["edge"].append(-sgn * (t["price"] - t["reference_price"]))
    print(f"{a.sessions} sessions, pop {a.pop}, {len(bots)} candidate bots + rivals")
    print(f"{'price':<9}{'RFQs':>6}{'filled':>8}{'notional won':>15}{'of possible':>12}{'edge med':>10}  top winners by notional")
    for b in range(len(names)):
        c = tot[b]
        if not c["rfq"]:
            continue
        top = ", ".join(f"{k} {v / max(1, c['notional']):.0%}" for k, v in c["wnot"].most_common(3))
        em = np.median(c["edge"]) if c["edge"] else float("nan")
        print(f"{names[b]:<9}{c['rfq']:>6}{c['fill'] / c['rfq']:>8.0%}{c['notional']:>15,.0f}{c['notional'] / c['rfq_notional']:>12.0%}"
              f"{em:>10.3f}  {top}")


if __name__ == "__main__":
    main()

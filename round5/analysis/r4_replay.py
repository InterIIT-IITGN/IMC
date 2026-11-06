"""Round 4 counterfactual on the OFFICIAL sessions: what would a bot have earned in the real R4, in our team's seat?

    python round5/analysis/r4_replay.py BOT [BOT ...] [--sessions 0] [--jobs 0]
    python round5/analysis/r4_replay.py 'round4/final_submission/3089_round4.py' 'path.py:{"risk": 1e-5}'

Each official session (r4/official/sessions/session_N with exchange_prices, rfq and settlement_value) is replayed on the
organisers' engine with the R4 rules (r4/r4_exchange.py PRODUCT_SPECS, two-tier limits, penalties, fees) and its real prices
and 5,000 RFQs (real customer ids). The other 22 teams are one field dealer that quotes, for every RFQ, the price that actually
won it (for the RFQs we won, our own fill price: the runner-up is not published). Every R4 RFQ was filled, so a quote that is
better for the customer than the winning price is inside the customer's hidden limit; an equal price is a coin flip.
Settlement uses the official settlement prices, which include the real rand() draws. Exchange liquidity is unlimited and has
no price impact, as in the R4 kit. Reported: PnL, book (exchange trades held to settlement, after fees), customer PnL,
notional, orders, and the points the bot would have scored in our seat against the real field (other teams' published
PnL kept; their orders/notional reduced by the RFQs the bot takes from them).
"""
import argparse
import math
from concurrent.futures import ProcessPoolExecutor
import csv
from dataclasses import asdict
import glob
import json
import os
from pathlib import Path
import statistics as st
import sys

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from rfq.engine import Reject  # noqa: E402
from rfq.models import CustomerOrder, HostConfig  # noqa: E402
from round2.sim.r2sim import MemoryStore, R2Engine, R2Product, _normalise_trades, load_dealer_class  # noqa: E402
from r4.r4_exchange import PRODUCT_SPECS  # noqa: E402

SESS = ROOT / "r4" / "official" / "sessions"
OURS = "3089"
TICKS, FINAL_TICKS = 10, 3


def rows(p):
    with open(p, newline="") as f:
        return list(csv.DictReader(f))


def session_dirs():
    return sorted((s for s in glob.glob(str(SESS / "session_*"))
                   if all(os.path.exists(f"{s}/{k}.csv") for k in ("exchange_prices", "rfq", "settlement_value"))),
                  key=lambda s: int(s.split("_")[-1]))


class Path_:
    def __init__(self, px, settle):
        self.rows, self.final = px, settle

    def initialise(self, products, rng):
        return 0, dict(self.rows[0])

    def step(self, state, dt, rng):
        i = min(state + 1, len(self.rows) - 1)
        return i, dict(self.rows[i])

    def settle(self, state):
        return dict(self.final)


class Customers:
    def __init__(self, rfqs):
        self.by_iv = {}
        for r in rfqs:
            self.by_iv.setdefault(int(r["interval_id"]), []).append(r)

    def generate(self, interval_id, market, state, rng):
        return state, [CustomerOrder(order_id=r["order_id"], customer_id=r["customer_id"], product_id=r["product_id"],
                                     side=r["customer_side"], quantity=float(r["quantity"]), expires_interval=interval_id)
                       for r in self.by_iv.get(interval_id, [])]


BOOST = float(os.environ.get("R4_FIELD_BOOST", "0") or 0)


def run_session(args):
    s, bot = args
    label, path, params = bot
    pids = list(PRODUCT_SPECS)
    px = [{k: float(r[k]) for k in pids} for r in rows(f"{s}/exchange_prices.csv")]
    rfqs = rows(f"{s}/rfq.csv")
    settle = {}
    for r in rows(f"{s}/settlement_value.csv"):
        settle.setdefault(r["product_id"], float(r["settlement_price"]))
    price = {r["order_id"]: float(r["fill_price"]) for r in rfqs if r["fill_price"]}
    winner = {r["order_id"]: r["winner_team"] for r in rfqs}
    intervals = max(int(r["interval_id"]) for r in rfqs)
    products = [R2Product(k, px[0][k], **PRODUCT_SPECS[k]) for k in pids]
    cfg = HostConfig(products=products, price_model=Path_(px, settle), customer_model=Customers(rfqs), interval_seconds=5.0,
                     price_ticks_per_interval=TICKS, final_hedge_seconds=1.5, seed=1000 + int(s.split("_")[-1]),
                     customer_fills_respect_limits=False, reject_breaching_trades=True)
    eng = R2Engine(cfg, MemoryStore())
    prods = {k: asdict(p) for k, p in eng.products.items()}
    eng.register("dealer_1"); eng.register("field")
    me = load_dealer_class(path)(**params)
    stopped = [None]
    field_px = {}; field_x = {}

    def market():
        m = eng.market(); m["products"] = prods
        return m

    def call(fn, *a):
        if stopped[0] or not hasattr(me, fn):
            return None
        try:
            return getattr(me, fn)(*a)
        except Exception as exc:  # noqa: BLE001
            stopped[0] = f"{fn}: {exc!r}"; eng.withdraw("dealer_1")
            return None

    def quote(name, mkt, pf=None):
        if not mkt["active_orders"]:
            return
        if name == "dealer_1":
            q = call("quote", mkt["active_orders"], mkt, pf or eng.portfolio(name))
        else:
            q = {}
            for o in mkt["active_orders"]:
                pf_ = price.get(o["order_id"])
                if pf_ is not None and BOOST:
                    # stronger field: every real concession (winning price inside the exchange price) scaled by 1 + BOOST
                    x = mkt["prices"][o["product_id"]]; c = (1 if o["side"] == "BUY" else -1) * (x - pf_)
                    if c > 0:
                        pf_ = x - (1 if o["side"] == "BUY" else -1) * c * (1 + BOOST)
                        tk = PRODUCT_SPECS[o["product_id"]]["tick_size"]  # on the tick grid, rounded the customer's way
                        pf_ = round((math.floor(pf_ / tk + 1e-9) if o["side"] == "BUY" else math.ceil(pf_ / tk - 1e-9)) * tk, 10)
                q[o["order_id"]] = pf_
                if pf_ is not None and o["order_id"] not in field_px:
                    field_px[o["order_id"]] = pf_
                    field_x[o["order_id"]] = mkt["prices"][o["product_id"]]
        for oid, p in (q or {}).items():
            try:
                eng.set_quote(name, oid, None if p is None else float(p))
            except (Reject, TypeError, ValueError):
                pass

    def hedge(mkt):
        t = call("hedge", mkt, eng.portfolio("dealer_1"))
        if not t or stopped[0]:
            return
        try:
            items = _normalise_trades(t)
        except Exception:  # noqa: BLE001
            return
        for it in items:
            try:
                eng.trade("dealer_1", it, f"a{eng.price_version}")
            except (Reject, TypeError, ValueError):
                pass

    pending, pre = ([], []), None
    for iv in range(1, intervals + 1):
        mkt = market()
        call("on_market", mkt, eng.portfolio("dealer_1"), None)
        quote("dealer_1", mkt, pre); quote("field", mkt)
        for f in pending[0]:
            call("on_fill", f, eng.portfolio("dealer_1"), None)
        for r in pending[1]:
            call("on_customer_result", r)
        hedge(mkt)
        for _ in range(TICKS - 1):
            eng.tick(); mkt = market()
            quote("dealer_1", mkt); quote("field", mkt); hedge(mkt)
        pre = eng.portfolio("dealer_1")
        events = eng.advance(final=(iv == intervals))
        pending = ([], [])
        for _, ev in events:
            if ev.get("type") == "fill" and ev["dealer_id"] == "dealer_1":
                pending[0].append(ev)
            elif ev.get("type") == "customer_results":
                # the field is "the other teams": report the real winner team, as the live results name a dealer
                pending[1].extend({**r, "traded": r["winner"] == "dealer_1",
                                   "winner": r["winner"] if r["winner"] == "dealer_1" else ("team_" + winner.get(r["order_id"], "x"))}
                                  for r in ev["results"])
    mkt = market()
    for f in pending[0]:
        call("on_fill", f, eng.portfolio("dealer_1"), None)
    for r in pending[1]:
        call("on_customer_result", r)
    hedge(mkt)
    for _ in range(FINAL_TICKS):
        eng.tick(); hedge(market())
    eng.finish()
    pf = eng.portfolio("dealer_1")
    fp = field_px
    mine = [t for t in eng.trades if t["dealer_id"] == "dealer_1"]
    cust = [t for t in mine if t["counterparty"] == "customer"]
    sgn = lambda t: 1 if t["side"] == "BUY" else -1
    book = sum(sgn(t) * t["quantity"] * (settle[t["product_id"]] - t["price"]) - t["fee"] for t in mine if t["counterparty"] != "customer")
    cpnl = sum(sgn(t) * t["quantity"] * (settle[t["product_id"]] - t["price"]) for t in cust)
    return {"pnl": pf["pnl"], "book": book, "cust": cpnl, "fees": pf["fees_paid"], "pen": pf["penalties_paid"],
            "orders": len(cust), "notional": sum(t["quantity"] * t["price"] for t in cust), "stopped": stopped[0],
            "overpay": sum(sgn(t) * (t["price"] - fp[t["order_id"]]) * t["quantity"] for t in cust if t["order_id"] in fp),
            "op_rows": [(t["product_id"], t["price"], t["quantity"], sgn(t) * (t["price"] - fp[t["order_id"]]), t.get("customer_id"), field_x[t["order_id"]], sgn(t)) for t in cust if t["order_id"] in fp],
            "alone": sum(1 for t in cust if t["order_id"] not in fp),
            "taken": [(winner[t["order_id"]], t["quantity"] * price[t["order_id"]]) for t in cust if winner.get(t["order_id"]) != OURS],
            "session": int(s.split("_")[-1])}


def official(values, n, weight):
    pts = {}
    for t, v in values.items():
        i = sum(1 for x in values.values() if x > v); k = sum(1 for x in values.values() if x == v)
        pts[t] = sum(((n - (i + j)) / n) ** 2 for j in range(k)) / k * weight
    return pts


def points(table, n):
    elig = {t for t, v in table.items() if v[0] > 0}
    a = official({t: round(table[t][0], 2) for t in elig}, n, 1000.0)
    cust = {t for t in elig if table[t][2] >= 1}
    b = official({t: round(table[t][1], 2) for t in cust}, n, 500.0)
    c = official({t: table[t][2] for t in cust}, n, 500.0)
    out = {t: a.get(t, 0) + b.get(t, 0) + c.get(t, 0) for t in table}
    order = sorted(out, key=lambda t: -out[t])
    return out, {t: order.index(t) + 1 for t in order}, a, b, c


def field_table(sessions):
    """Published per-session averages of every team over the given sessions (final_pnl.csv)."""
    agg = {}
    for s in sessions:
        f = f"{s}/final_pnl.csv"
        if not os.path.exists(f):
            continue
        for r in rows(f):
            a = agg.setdefault(r["team"], [[], [], []])
            a[0].append(float(r["pnl"])); a[1].append(float(r["customer_notional"])); a[2].append(float(r["customer_trades"]))
    return {t: (st.mean(a[0]), st.mean(a[1]), st.mean(a[2])) for t, a in agg.items()}


def parse(spec):
    path, _, p = spec.partition(":{")
    params = json.loads("{" + p) if p else {}
    return (Path(path).stem + ("" if not params else " " + json.dumps(params, separators=(",", ":"))), str(Path(path).resolve()), params)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bots", nargs="+")
    ap.add_argument("--sessions", type=int, default=0, help="first N usable sessions (0 = all)")
    ap.add_argument("--jobs", type=int, default=0)
    ap.add_argument("--dump", default="")
    ap.add_argument("--field-boost", type=float, default=0., help="scale every real winning concession by 1 + X (a stronger field)")
    a = ap.parse_args()
    ss = session_dirs()[: a.sessions or None]
    base = field_table(ss)
    n = len(base)
    print(f"{len(ss)} official R4 sessions; field = {n} teams (published averages over these sessions)")
    if OURS in base:
        p, r, *_ = points(base, n)
        print(f"real: {OURS} PnL {base[OURS][0]:,.0f}, notional {base[OURS][1]:,.0f}, orders {base[OURS][2]:.0f} -> {p[OURS]:.0f} pts, rank {r[OURS]}\n")
    print(f"{'bot':<52}{'PnL':>9}{'book':>9}{'cust':>9}{'fees':>7}{'pen':>6}{'orders':>7}{'notional':>12}{'PTS':>6}{'rank':>5}{'P/V/O pts':>16}{'stop':>5}")
    dump = {}
    if a.field_boost:
        os.environ["R4_FIELD_BOOST"] = str(a.field_boost)
        print(f"field boost {a.field_boost}: rivals concede {1 + a.field_boost:.2f}x their real winning concession\n")
    with ProcessPoolExecutor(max_workers=a.jobs or max(1, (os.cpu_count() or 2) - 2)) as ex:
        for bot in (parse(b) for b in a.bots):
            res = list(ex.map(run_session, [(s, bot) for s in ss]))
            table = dict(base)
            for team, notional in (x for r in res for x in r["taken"]):
                if team in table:
                    p_, v_, o_ = table[team]
                    table[team] = (p_, v_ - notional / len(ss), o_ - 1 / len(ss))
            m = lambda k: st.mean(r[k] for r in res)
            table[OURS] = (m("pnl"), m("notional"), m("orders"))
            pts, rank, pa, pb, pc = points(table, n)
            print(f"{bot[0][:52]:<52}{m('pnl'):>9,.0f}{m('book'):>9,.0f}{m('cust'):>9,.0f}{m('fees'):>7,.0f}{m('pen'):>6,.0f}{m('orders'):>7.0f}"
                  f"{m('notional'):>12,.0f}{pts[OURS]:>6.0f}{rank[OURS]:>5}{pa.get(OURS, 0):>6.0f}/{pb.get(OURS, 0):.0f}/{pc.get(OURS, 0):.0f}"
                  f"{sum(1 for r in res if r['stopped']):>5}   overpay {m('overpay'):,.0f} alone {m('alone'):.0f}", flush=True)
            dump[bot[0]] = {"points": pts[OURS], "rank": rank[OURS], **{k: m(k) for k in ("pnl", "book", "cust", "fees", "pen", "orders", "notional")},
                            "per_session": {r["session"]: r["pnl"] for r in res}, "op_rows": [x for r in res for x in r["op_rows"]]}
    if a.dump:
        json.dump(dump, open(a.dump, "w"), indent=1)


if __name__ == "__main__":
    main()

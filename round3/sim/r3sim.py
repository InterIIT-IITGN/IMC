"""Round 3 in-memory simulator (products A-C, fixed customer roster with informed customers).

Built on the organisers' engine via round2/sim/r2sim.py (two-tier limits, penalties, fees, matching) and adds:
  - Round 3 rules (r3/r3_exchange.py): products A, B, C; C settles at A + B; end limits 50/50/25, interval limits 2x;
    penalties 1.0/0.5/1.5; fees 0.01/0.01/0.02; 10 intervals per session; 50 RFQs per interval
  - prices: "synth" = A, B log-returns are a slow OU drift plus noise (fitted to the variance-ratio curve of
    r3_data.csv, see fit_prices.py), C = A + B + AR(1) gap; "replay" = a window of r3_data.csv with the real RFQs of
    that window (r3_rfqs.csv, 20 per interval, real customers)
  - customers: a fixed roster (the 12 ids of the history). Each id has a type: informed (side follows the future
    fair-value move with probability `accuracy`), or random/uninformed (coin-flip side). The same ids keep the same
    type in every session, as the organisers said.
  - rivals: FieldDealer (one crowd quoting the best rival price per RFQ) and RivalDealer (individual bots, for the
    full 40-team points evaluation in points.py)
  - run_session(): same live call order as r2sim, per-dealer PnL split plus a per-customer breakdown, so you can see
    what each customer id costs or earns

Same seed => identical prices and RFQs whichever bots play (paired comparisons).
"""
import csv
from dataclasses import asdict
import math
from pathlib import Path
import random
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rfq.engine import Reject  # noqa: E402
from rfq.models import CustomerOrder, HostConfig, ReplayCustomers, ReplayPrices, settle_with  # noqa: E402
from round2.sim.r2sim import (MemoryStore, R2Engine, R2Product, _Slot, _normalise_trades,  # noqa: E402
                              load_dealer_class)

DATA = ROOT / "r3" / "r3_data.csv"
RULES = ROOT / "r3" / "r3_settlement_rules.csv"
RFQS = ROOT / "r3" / "r3_rfqs.csv"

# ----------------------------------------------------------------------------------------------
# Round 3 rules (r3/r3_exchange.py; re-check against the live market["products"])
# ----------------------------------------------------------------------------------------------
PRODUCTS = "ABC"
SESSION_END_LIMITS = {"A": 50, "B": 50, "C": 25}
INTERVAL_LIMIT_MULTIPLE = 2
PENALTY_PER_UNIT = {"A": 1.0, "B": 0.5, "C": 1.5}
FEE_PER_UNIT = {"A": 0.01, "B": 0.01, "C": 0.02}
FACTORS = {"A": (1.0, 0.0), "B": (0.0, 1.0), "C": (1.0, 1.0)}   # exposure to the independent factors A and B
INTERVALS = 10
TICKS = 10                       # price updates per interval
FINAL_TICKS = 3                  # final hedge window
SETTLE_ROW = TICKS * INTERVALS + FINAL_TICKS

# customers of the history (r3_rfqs.csv), with their share of the RFQs
ROSTER = {"B7TR": 451, "CN1W": 461, "FK5S": 513, "H3VN": 533, "LW2K": 484, "MR8Y": 474,
          "QX4M": 469, "SA4L": 519, "TJ6D": 535, "VG2P": 553, "YD7H": 509, "ZP9C": 499}
# the three customers whose RFQs lead later moves in the history (stable in both halves; round3/analysis/)
FITTED_INFORMED = ("FK5S", "H3VN", "MR8Y")

# fitted to r3_data.csv by fit_prices.py
SYNTH = {"A0": 100.0, "B0": 50.0, "sigA": 0.00318, "sigB": 0.00399,   # total per-tick log-return sd
         "q": 0.031, "rho": 0.990,                                      # drift share of variance (0.027 fitted, +15% for the
                                                                    # finite-sample bias of VR), persistence per tick
         "gap_sd": 0.0987, "gap_phi": 0.931}
# per-tick price volatility of each product relative to A (dollar units), used to scale rival edges
VOL_REL = {"A": 1.0, "B": 0.62, "C": 1.18}


def r3_products(first_prices, overrides=None):
    overrides = overrides or {}
    out = []
    for key in PRODUCTS:
        limit = SESSION_END_LIMITS[key]
        spec = {"tick_size": 0.01, "lot_size": 1, "max_long": limit, "max_short": limit,
                "interval_max_long": INTERVAL_LIMIT_MULTIPLE * limit,
                "interval_max_short": INTERVAL_LIMIT_MULTIPLE * limit,
                "breach_penalty_per_unit": PENALTY_PER_UNIT[key], "fee_per_unit": FEE_PER_UNIT[key]}
        spec.update(overrides.get(key, {}))
        out.append(R2Product(key, first_prices[key], **spec))
    return out


def formula_fair(prices):
    return {"A": prices["A"], "B": prices["B"], "C": prices["A"] + prices["B"]}


# ----------------------------------------------------------------------------------------------
# Prices
# ----------------------------------------------------------------------------------------------
_CACHE = {}


def _replay():
    if "r" not in _CACHE:
        _CACHE["r"] = ReplayPrices.from_csv(str(DATA), str(RULES))
    return _CACHE["r"]


class PathPrices:
    """A whole price path generated up front (state = row index), so informed customers can look ahead."""
    def __init__(self, rows):
        self.rows = rows
        self.settlements = _replay().settlements

    def initialise(self, products, rng):
        return 0, dict(self.rows[0])

    def step(self, state, dt_seconds, rng):
        i = min(state + 1, len(self.rows) - 1)
        return i, dict(self.rows[i])

    def settle(self, state):
        return settle_with(self.settlements, self.rows[state])


class LazyPath:
    """Synthetic A, B, C rows computed on demand, so customers can push the drift while the session runs (impact mode).

    A, B log-returns = OU drift + white noise; C = A + B + AR(1) gap that starts at 0 (as the data does). All random draws
    are made up front in a fixed order, so the same seed gives the same base path whatever the impulses; with no impulses
    the rows equal the old all-up-front generator. add_impulse(tick, factor, amount) adds `amount` (log-return per tick)
    to the factor's drift from `tick` on; it decays with the drift's persistence rho.
    """
    def __init__(self, seed, n=SETTLE_ROW + 2, vol_mult=1.0, drift_mult=1.0, gap_mult=1.0, params=None, drift_share=1.0):
        p = {**SYNTH, **(params or {})}
        rng = random.Random(seed * 1_000_003 + 29)
        self.n, self.rho = n, p["rho"]
        # variance share scales with the square of the drift scale; drift_share < 1 leaves room for customer impact
        q = min(0.95, p["q"] * drift_mult * drift_mult)
        self.sig, self.draws, self.p0 = {}, {}, {}
        for key, sig in (("A", p["sigA"]), ("B", p["sigB"])):
            sig *= vol_mult
            self.sig[key] = sig
            sd_d, sd_e = sig * math.sqrt(q * drift_share), sig * math.sqrt(1 - q)
            d0 = rng.gauss(0.0, sd_d)
            inn = [0.0] * n
            eps = [0.0] * n
            for i in range(1, n):
                inn[i] = math.sqrt(1 - self.rho * self.rho) * rng.gauss(0.0, sd_d)
                eps[i] = rng.gauss(0.0, sd_e)
            self.draws[key] = (d0, inn, eps)
            self.p0[key] = p[key + "0"]
        phi = p["gap_phi"]
        kg = p["gap_sd"] * math.sqrt(1 - phi * phi) * gap_mult
        self.gap = [0.0] * n
        for i in range(1, n):
            self.gap[i] = phi * self.gap[i - 1] + rng.gauss(0.0, kg)
        self.impulse = {"A": [0.0] * n, "B": [0.0] * n}
        self.state = {k: [self.draws[k][0], self.p0[k]] for k in "AB"}   # drift, price at row `done`
        self.rows = [{"A": self.p0["A"], "B": self.p0["B"], "C": self.p0["A"] + self.p0["B"]}]

    def add_impulse(self, tick, factor, amount):
        if tick < len(self.rows):
            raise ValueError(f"impulse at tick {tick} but rows up to {len(self.rows) - 1} are already fixed")
        if tick < self.n:
            self.impulse[factor][tick] += amount

    def _extend(self, i):
        while len(self.rows) <= i:
            t = len(self.rows)
            row = {}
            for k in "AB":
                d, px = self.state[k]
                _, inn, eps = self.draws[k]
                d = self.rho * d + inn[t] + self.impulse[k][t]
                px = px * math.exp(d + eps[t])
                self.state[k] = [d, px]
                row[k] = px
            row["C"] = row["A"] + row["B"] + self.gap[t]
            self.rows.append(row)

    def __getitem__(self, i):
        if i < 0:
            i += self.n
        if not 0 <= i < self.n:
            raise IndexError(i)
        self._extend(i)
        return self.rows[i]

    def __len__(self):
        return self.n


def synthetic_rows(seed, n=SETTLE_ROW + 2, vol_mult=1.0, drift_mult=1.0, gap_mult=1.0, params=None):
    """The whole synthetic path up front (no customer impact), as a list of rows."""
    path = LazyPath(seed, n, vol_mult, drift_mult, gap_mult, params)
    return [dict(path[i]) for i in range(n)]


def price_model(source, seed, start_row=0, drift_share=1.0, **kw):
    if source == "replay":
        rows = _replay().all_rows
        start = min(max(0, start_row), len(rows) - SETTLE_ROW - 2)
        return PathPrices(rows[start:])
    return PathPrices(LazyPath(seed, drift_share=drift_share, **kw))


# ----------------------------------------------------------------------------------------------
# Customers: a fixed roster, some informed
# ----------------------------------------------------------------------------------------------
class RosterCustomers:
    """50 RFQs per interval from the fixed roster. product uniform A/B/C, size 2/4/10, hidden limit offset.

    mode "lookahead": informed ids' side follows the fair-value move from this interval's matching to `horizon` ticks
              later (capped at settlement): the right way with probability `accuracy`, the wrong way otherwise.
    mode "impact": informed ids flip a coin like everyone else, and the price then moves their way: each informed RFQ adds
              side x impact x (per-tick sd) to the drift of every factor its product touches (C touches A and B), from the
              first tick after the RFQ is published. impact 0.022 is fitted to the history (round3/analysis/calib_flow.py).
              impact_rfqs: the RFQ count per interval the impact is calibrated to; the impulse is scaled by
              sqrt(impact_rfqs / orders_per_interval) so the drift variance does not depend on the RFQ count (None = no
              scaling: with 50 RFQs the customers then push 2.5x the history's drift variance).
    informed_active: probability an informed RFQ really uses the information (1.0 = always).
    Every random draw is made for every RFQ whatever the scenario, so scenarios share the same base RFQs.
    """
    def __init__(self, rows, seed=0, orders_per_interval=50, informed=FITTED_INFORMED, accuracy=0.58, horizon=100,
                 informed_active=1.0, limit_offset=(0.05, 0.25), quantities=(2, 4, 10), roster=None, mode="lookahead",
                 impact=0.022, impact_rfqs=20):
        self.rows, self.count = rows, orders_per_interval
        self.roster = dict(roster or ROSTER)
        self.ids = sorted(self.roster)
        self.weights = [self.roster[c] for c in self.ids]
        self.informed_ids = set(informed or ())
        self.accuracy, self.horizon, self.active = accuracy, horizon, informed_active
        self.limit_offset, self.quantities = limit_offset, quantities
        self.mode = mode
        if mode == "impact" and not hasattr(rows, "add_impulse"):
            raise ValueError("impact mode needs a LazyPath price path (source synth)")
        scale = math.sqrt(impact_rfqs / orders_per_interval) if impact_rfqs else 1.0
        self.kick = {k: impact * scale * rows.sig[k] for k in "AB"} if mode == "impact" else {}
        self.rng = random.Random(seed * 131 + 11)
        self.cust_of = {}                  # order_id -> customer_id
        self.informed_rfq = set()          # order_ids that really carried information

    def generate(self, interval_id, market, state, rng):
        r = self.rng
        lookahead = self.mode == "lookahead"
        if lookahead:
            i0 = min(TICKS * interval_id - 1, len(self.rows) - 1)
            i1 = min(i0 + self.horizon, SETTLE_ROW, len(self.rows) - 1)
            f0, f1 = formula_fair(self.rows[i0]), formula_fair(self.rows[i1])
        out = []
        for i in range(self.count):
            cid = r.choices(self.ids, self.weights)[0]
            pid = PRODUCTS[r.randrange(3)]
            qty = float(self.quantities[r.randrange(len(self.quantities))])
            coin, u_acc, u_act = r.random() < 0.5, r.random(), r.random()
            off = r.uniform(*self.limit_offset) if self.limit_offset else None
            buy = coin
            oid = f"r{interval_id}-{i + 1}"
            if cid in self.informed_ids and u_act < self.active:
                if lookahead and f1[pid] != f0[pid]:
                    up = f1[pid] > f0[pid]
                    buy = up if u_acc < self.accuracy else not up
                    self.informed_rfq.add(oid)
                elif not lookahead:
                    tick = TICKS * (interval_id - 1) + 1
                    for k, w in zip("AB", FACTORS[pid]):
                        if w:
                            self.rows.add_impulse(tick, k, self.kick[k] * (1 if buy else -1))
                    self.informed_rfq.add(oid)
            self.cust_of[oid] = cid
            out.append(CustomerOrder(order_id=oid, customer_id=cid, product_id=pid, side="BUY" if buy else "SELL",
                                     quantity=qty, expires_interval=interval_id, limit_offset=off))
        return state, out


def replay_customers(start_row, limit_offset=(0.05, 0.25)):
    """The history's own RFQs (20 per interval, real customers) for the window starting at start_row."""
    return ReplayCustomers.from_csv(str(RFQS), start_interval=start_row // TICKS, limit_offset=limit_offset)


# Named customer situations for run.py / points.py: kwargs for RosterCustomers
CUSTOMERS = {
    "fit": {},                                                    # the 3 fitted ids, accuracy 0.58
    "clean": {"informed": ()},                                    # nobody informed
    "weak": {"accuracy": 0.54},                                   # the history's hit rate taken at face value
    "strong": {"accuracy": 0.70},
    "many": {"informed": FITTED_INFORMED + ("ZP9C", "VG2P", "B7TR"), "accuracy": 0.62},
    "short": {"horizon": 30},                                     # information worth only 3 intervals
    "other": {"informed": ("CN1W", "QX4M", "SA4L"), "accuracy": 0.62},   # informed ids are NOT the fitted ones
    # impact mode (see RosterCustomers): matches the history's lead/lag pattern better than lookahead (experiments_log)
    "impact": {"mode": "impact"},
    "impact_hi": {"mode": "impact", "impact_rfqs": None},                      # 50 RFQs push 2.5x the drift variance
    "impact_other": {"mode": "impact", "informed": ("CN1W", "QX4M", "SA4L")},
    "impact_many": {"mode": "impact", "informed": FITTED_INFORMED + ("ZP9C", "VG2P", "B7TR"), "impact": 0.016},
}
# exogenous share of the drift variance in impact mode (the customers supply the rest, about 23% in the history)
IMPACT_DRIFT_SHARE = 0.77


# ----------------------------------------------------------------------------------------------
# Rivals
# ----------------------------------------------------------------------------------------------
class RivalDealer:
    """A parametric rival bot: quotes ref +- vol-scaled edge, optional inventory skew, optional knowledge of which
    customers are informed (quotes them wide), optional hedging back inside a fraction of the limits."""
    def __init__(self, ref="exchange", lo=0.02, hi=0.10, skew=0.0, known=(), known_extra=0.0, hedge_frac=None, seed=0,
                 arb_thr=None, arb_size=10, trend_hl=None, trend_book=0.0, trend_sat=0.15, order_bonus=0.0):
        self.ref, self.lo, self.hi, self.skew = ref, lo, hi, skew
        self.known, self.known_extra, self.hedge_frac = set(known), known_extra, hedge_frac
        self.seed = seed
        # a fixed "win bonus" per order (price units per RFQ, paid through the reference): per-unit edge -= bonus / size,
        # the pattern of Round 1's volume teams (winning edge ~ -0.14 per unit at size 2, -0.06 at size 10)
        self.order_bonus = order_bonus
        self.u = {}
        # gap arb: when C - (A + B) is beyond +-arb_thr, hold arb_size units of C the other way against A and B
        # (C settles at A + B, so the gap is locked in; the legs net to zero exposure)
        self.arb_thr, self.arb_size, self.arb = arb_thr, arb_size, 0
        # trend book: hold clip(trend_book x z / trend_sat) of A and B, z = EWMA(hl ticks) of log moves / tick sd
        # (a rival that also found the momentum); customer inventory is then held on top of it, not hedged
        self.trend_hl, self.trend_book, self.trend_sat = trend_hl, trend_book, trend_sat
        self.tm, self.tlast, self.tpv, self.tbook = {"A": 0.0, "B": 0.0}, {}, None, {"A": 0, "B": 0}

    def _u(self, oid):
        v = self.u.get(oid)
        if v is None:
            v = self.u[oid] = random.Random(f"{self.seed}-{oid}").random()
        return v

    def quote(self, orders, market, portfolio):
        prices = market["prices"]
        fair = formula_fair(prices)
        pos = portfolio["positions"]
        out = {}
        for o in orders:
            pid = o["product_id"]
            base = prices[pid] if self.ref == "exchange" else fair[pid]
            e = (self.lo + (self.hi - self.lo) * self._u(o["order_id"])) * VOL_REL[pid]
            if o["customer_id"] in self.known:
                e += self.known_extra * VOL_REL[pid]
            if self.order_bonus:
                e -= self.order_bonus / max(1.0, float(o["quantity"]))
            buy = o["side"] == "BUY"
            shift = self.skew * pos.get(pid, 0.0)
            px = base + e - shift if buy else base - e - shift
            out[o["order_id"]] = None if px <= 0 else round(px, 2)
        return out

    def _trend(self, market):
        trades = []
        if market.get("price_version") != self.tpv:
            self.tpv = market.get("price_version")
            lam = 0.5 ** (1 / self.trend_hl)
            for k in "AB":
                lp = math.log(market["prices"][k])
                if k in self.tlast:
                    self.tm[k] = lam * self.tm[k] + (1 - lam) * (lp - self.tlast[k])
                self.tlast[k] = lp
        cap = self.trend_book / 2 if market.get("closing") else self.trend_book
        sig = {"A": SYNTH["sigA"], "B": SYNTH["sigB"]}
        for k in "AB":
            tgt = int(max(-cap, min(cap, cap * self.tm[k] / sig[k] / self.trend_sat)))
            d = tgt - self.tbook[k]
            if abs(d) >= 5 or (market.get("closing") and d):
                trades.append((k, "BUY" if d > 0 else "SELL", float(abs(d))))
                self.tbook[k] = tgt
        return trades

    def hedge(self, market, portfolio):
        trades = self._trend(market) if self.trend_hl else []
        if self.arb_thr is not None and not market.get("closing"):
            px = market["prices"]
            gap = px["C"] - px["A"] - px["B"]
            target = -self.arb_size if gap > self.arb_thr else self.arb_size if gap < -self.arb_thr else self.arb
            delta = target - self.arb
            if delta:
                side_c = "BUY" if delta > 0 else "SELL"
                other = "SELL" if delta > 0 else "BUY"
                q = float(abs(delta))
                trades += [("C", side_c, q), ("A", other, q), ("B", other, q)]
                self.arb = target
        if self.hedge_frac is None:
            return trades
        for pid, p in portfolio["positions"].items():
            lim = self.hedge_frac * market["products"][pid]["interval_max_long"]
            if abs(p) > lim:
                trades.append((pid, "SELL" if p > 0 else "BUY", float(int(abs(p) - lim))))
        return [t for t in trades if t[2] > 0]


FIELDS = {
    "none": [],
    "tight": [{"ref": "exchange", "lo": 0.00, "hi": 0.04}],
    "medium": [{"ref": "exchange", "lo": 0.02, "hi": 0.10}],
    "wide": [{"ref": "exchange", "lo": 0.05, "hi": 0.20}],
    "smart": [{"ref": "formula", "lo": 0.00, "hi": 0.04}],
    # a crowd of mixed quality; the best price among members wins
    "mixed": [{"ref": "exchange", "lo": -0.10, "hi": 0.00, "p": 0.25},
              {"ref": "exchange", "lo": 0.00, "hi": 0.06},
              {"ref": "formula", "lo": 0.01, "hi": 0.06, "p": 0.6}],
    # the same crowd, but every member knows the informed ids and quotes them wide
    "aware": [{"ref": "exchange", "lo": 0.00, "hi": 0.06, "aware": True},
              {"ref": "formula", "lo": 0.01, "hi": 0.06, "p": 0.6, "aware": True}],
}


class FieldDealer:
    """Quotes, per RFQ, the best price among the scenario's members. Never hedges, has no inventory consequences."""
    def __init__(self, scenario="mixed", seed=0, edge_mult=1.0, informed=FITTED_INFORMED, aware_extra=0.5):
        self.members = FIELDS[scenario] if isinstance(scenario, str) else scenario
        self.rng = random.Random(seed)
        self.edge_mult, self.informed, self.aware_extra = edge_mult, set(informed or ()), aware_extra
        self.drawn = {}

    def _edges(self, order):
        oid = order["order_id"]
        if oid not in self.drawn:
            out = []
            for m in self.members:
                if self.rng.random() >= m.get("p", 1.0):
                    continue
                e = self.rng.uniform(m["lo"], m["hi"]) * VOL_REL[order["product_id"]]
                if m.get("aware") and order["customer_id"] in self.informed:
                    e += self.aware_extra * VOL_REL[order["product_id"]]
                out.append((m["ref"], e * self.edge_mult))
            self.drawn[oid] = out
        return self.drawn[oid]

    def quote(self, orders, market, portfolio):
        prices = market["prices"]
        fair = formula_fair(prices)
        quotes = {}
        for o in orders:
            pid, buy = o["product_id"], o["side"] == "BUY"
            best = None
            for ref, e in self._edges(o):
                base = prices[pid] if ref == "exchange" else fair[pid]
                px = base + e if buy else base - e
                if best is None or (px < best if buy else px > best):
                    best = px
            quotes[o["order_id"]] = None if best is None or best <= 0 else round(best, 2)
        return quotes

    def hedge(self, market, portfolio):
        return []


# ----------------------------------------------------------------------------------------------
# Session
# ----------------------------------------------------------------------------------------------
def run_session(bots, seed=1, source="synth", start_row=0, field="mixed", field_mult=1.0, intervals=INTERVALS, rfqs=50,
                limit_offset=(0.05, 0.25), time_limit=1.0, customers="fit", product_overrides=None, record=False,
                aware_extra=0.5, **price_kw):
    """Run one session. bots: list of (label, path_or_class, params); dealer_1, dealer_2, ... A FieldDealer joins as
    "field" unless field is "none". customers: a name from CUSTOMERS or RosterCustomers kwargs (synth), ignored for
    source "replay" (the history's real RFQs). Returns {"dealers": {label: stats}, "meta": {...}}."""
    ckw = dict(CUSTOMERS[customers]) if isinstance(customers, str) else dict(customers)
    if source != "replay" and ckw.get("mode") == "impact":
        price_kw.setdefault("drift_share", IMPACT_DRIFT_SHARE)
    pm = price_model(source, seed, start_row, **price_kw)
    products = r3_products(pm.rows[0], product_overrides)
    if source == "replay":
        cust = replay_customers(start_row, limit_offset)
        informed_ids = set(FITTED_INFORMED)
    else:
        cust = RosterCustomers(pm.rows, seed=seed, orders_per_interval=rfqs, limit_offset=limit_offset, **ckw)
        informed_ids = cust.informed_ids
    config = HostConfig(products=products, price_model=pm, customer_model=cust,
                        interval_seconds=5.0, price_ticks_per_interval=TICKS, final_hedge_seconds=2.0,
                        seed=seed, customer_fills_respect_limits=False, reject_breaching_trades=True)
    eng = R2Engine(config, MemoryStore())
    prod_dicts = {k: asdict(p) for k, p in eng.products.items()}

    slots = []
    for i, (label, src, params) in enumerate(bots, 1):
        cls = load_dealer_class(src) if isinstance(src, (str, Path)) else src
        name = f"dealer_{i}"
        eng.register(name)
        try:
            bot = cls(**(params or {}))
        except Exception as exc:  # noqa: BLE001
            slot = _Slot(name, None, label)
            slot.stopped = f"constructor: {exc!r}"
            slots.append(slot)
            continue
        slots.append(_Slot(name, bot, label))
    if field and field != "none":
        eng.register("field")
        slots.append(_Slot("field", FieldDealer(field, seed=seed * 7919 + 13, edge_mult=field_mult,
                                                informed=informed_ids, aware_extra=aware_extra), "field", track=False))

    tick_prices = {eng.price_version: dict(eng.prices)}
    trace = {"pv": [], "prices": [], "pos": {s.label: [] for s in slots if s.track},
             "pnl": {s.label: [] for s in slots if s.track}} if record else None

    def call(slot, fn, *args):
        if slot.stopped or slot.bot is None or not hasattr(slot.bot, fn):
            return None
        t0 = time.perf_counter()
        try:
            out = getattr(slot.bot, fn)(*args)
        except Exception:  # noqa: BLE001
            slot.stopped = f"{fn}() raised: " + traceback.format_exc(limit=3).strip().splitlines()[-1]
            eng.withdraw(slot.name)
            return None
        dt = time.perf_counter() - t0
        slot.max_call = max(slot.max_call, dt)
        if dt > time_limit / 2:
            slot.slow += 1
        if dt > time_limit:
            slot.stopped = f"{fn}() took {dt:.2f} s"
            eng.withdraw(slot.name)
            return None
        return out

    def market():
        m = eng.market()
        m["products"] = prod_dicts
        return m

    def do_quote(slot, mkt, pf=None):
        if not mkt["active_orders"]:
            return
        q = call(slot, "quote", mkt["active_orders"], mkt, pf or eng.portfolio(slot.name))
        if not q or slot.stopped:
            return
        for oid, price in q.items():
            try:
                eng.set_quote(slot.name, oid, None if price is None else float(price))
            except (Reject, TypeError, ValueError) as exc:
                code = getattr(exc, "code", "INVALID")
                slot.rejects[code] = slot.rejects.get(code, 0) + 1

    def do_hedge(slot, mkt):
        trades = call(slot, "hedge", mkt, eng.portfolio(slot.name))
        if not trades or slot.stopped:
            return
        try:
            items = _normalise_trades(trades)
        except Exception:  # noqa: BLE001
            slot.stopped = "hedge() returned an unreadable trade list"
            eng.withdraw(slot.name)
            return
        for item in items:
            try:
                eng.trade(slot.name, item, f"a{eng.price_version}")
            except (Reject, TypeError, ValueError) as exc:
                code = getattr(exc, "code", "INVALID")
                slot.rejects[code] = slot.rejects.get(code, 0) + 1

    def snap():
        if record:
            trace["pv"].append(eng.price_version)
            trace["prices"].append(dict(eng.prices))
            for s in slots:
                if s.track:
                    pf = eng.portfolio(s.name)
                    trace["pos"][s.label].append(dict(pf["positions"]))
                    trace["pnl"][s.label].append(pf["pnl"])

    pending = {s.name: ([], []) for s in slots}
    pre_fill = {}
    for iv in range(1, intervals + 1):
        mkt = market()
        for s in slots:
            call(s, "on_market", mkt, eng.portfolio(s.name), None)
        for s in slots:
            do_quote(s, mkt, pre_fill.get(s.name))
        for s in slots:
            fills, results = pending[s.name]
            for f in fills:
                call(s, "on_fill", f, eng.portfolio(s.name), None)
            for r in results:
                call(s, "on_customer_result", r)
            do_hedge(s, mkt)
        snap()
        for _ in range(TICKS - 1):
            eng.tick()
            tick_prices[eng.price_version] = dict(eng.prices)
            mkt = market()
            for s in slots:
                do_quote(s, mkt)
                do_hedge(s, mkt)
            snap()
        pre_fill = {s.name: eng.portfolio(s.name) for s in slots}
        events = eng.advance(final=(iv == intervals))
        tick_prices[eng.price_version] = dict(eng.prices)
        pending = {s.name: ([], []) for s in slots}
        for target, ev in events:
            if ev.get("type") == "fill" and ev["dealer_id"] in pending:
                pending[ev["dealer_id"]][0].append(ev)
            elif ev.get("type") == "customer_results":
                for r in ev["results"]:
                    for s in slots:
                        pending[s.name][1].append({**r, "traded": r["winner"] == s.name})
    mkt = market()
    for s in slots:
        fills, results = pending[s.name]
        for f in fills:
            call(s, "on_fill", f, eng.portfolio(s.name), None)
        for r in results:
            call(s, "on_customer_result", r)
        do_hedge(s, mkt)
    snap()
    for _ in range(FINAL_TICKS):
        eng.tick()
        tick_prices[eng.price_version] = dict(eng.prices)
        mkt = market()
        for s in slots:
            do_hedge(s, mkt)
        snap()
    eng.finish()

    settle = dict(eng.prices)
    cust_of = getattr(cust, "cust_of", None)
    informed_rfq = getattr(cust, "informed_rfq", set())
    out = {}
    for s in slots:
        if not s.track:
            continue
        pf = eng.portfolio(s.name)
        st = {"pnl": pf["pnl"], "fees": pf["fees_paid"], "penalties": pf["penalties_paid"],
              "cust_notional": pf["customer_notional"],
              "cust_trades": 0, "cust_units": 0.0, "edge_fair": 0.0, "edge_mid": 0.0,
              "exch_trades": 0, "exch_units": 0.0, "exch_pnl": 0.0,
              "by_product": {k: {"units": 0.0, "edge": 0.0, "trades": 0} for k in PRODUCTS},
              "by_customer": {}, "informed_units": 0.0, "informed_pnl": 0.0,
              "final_pos": dict(pf["positions"]), "stopped": s.stopped, "slow": s.slow,
              "max_call_ms": round(s.max_call * 1000, 2), "rejects": dict(s.rejects),
              "pen_interval": 0.0, "pen_end": 0.0, "max_abs_pos": {k: 0.0 for k in PRODUCTS}}
        for t in eng.trades:
            if t["dealer_id"] != s.name:
                continue
            k = t["product_id"]
            st["max_abs_pos"][k] = max(st["max_abs_pos"][k], abs(t["position_after"]))
            sgn = 1 if t["side"] == "BUY" else -1
            if t["counterparty"] == "customer":
                fair = formula_fair(tick_prices[t["price_version"]])[k]
                e = -sgn * t["quantity"] * (t["price"] - fair)
                held = sgn * t["quantity"] * (settle[k] - t["price"])      # PnL of this fill if held to settlement
                st["cust_trades"] += 1
                st["cust_units"] += t["quantity"]
                st["edge_fair"] += e
                st["edge_mid"] += -sgn * t["quantity"] * (t["price"] - t["reference_price"])
                bp = st["by_product"][k]
                bp["units"] += t["quantity"]; bp["edge"] += e; bp["trades"] += 1
                cid = (cust_of or {}).get(t["order_id"]) or t.get("customer_id")
                if cid:
                    bc = st["by_customer"].setdefault(cid, {"trades": 0, "units": 0.0, "edge": 0.0, "held": 0.0})
                    bc["trades"] += 1; bc["units"] += t["quantity"]; bc["edge"] += e; bc["held"] += held
                    if cid in informed_ids:
                        st["informed_units"] += t["quantity"]
                        st["informed_pnl"] += held
            else:
                st["exch_trades"] += 1
                st["exch_units"] += t["quantity"]
                st["exch_pnl"] += sgn * t["quantity"] * (settle[k] - t["price"]) - t["fee"]
        for name, cp, iv_id, k, units, charge in eng.penalty_log:
            if name == s.name:
                st["pen_interval" if cp == "interval" else "pen_end"] += charge
        st["inventory"] = st["pnl"] - st["edge_fair"] - st["exch_pnl"] + st["penalties"]
        out[s.label] = st
    res = {"dealers": out, "meta": {"seed": seed, "source": source, "start_row": start_row, "field": field,
                                     "settle": settle, "informed": sorted(informed_ids), "customers": customers}}
    if record:
        res["trace"] = trace
        res["trades"] = eng.trades
    return res

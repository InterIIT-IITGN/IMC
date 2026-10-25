"""Round 2 in-memory simulator: the organisers' engine plus the Round 2 rules our local kit lacks.

What it adds on top of rfq.engine.Engine:
  - two limit tiers per product (R2 kit, r2_exchange.py): interval limits (2x) checked at every interval
    boundary before matching, end-of-session limits checked at settlement; exchange trades that would
    go further beyond the interval limit are rejected; customer fills may cross either limit
  - Round 2 products, fees and penalties (PRODUCT_SPECS below)
  - prices: replay of r2_data.csv, or a synthetic generator fitted to it (unlimited independent paths)
  - customers: 50 RFQs per interval, sizes 2/4/10, hidden limit offset (unknown live; configurable)
  - FieldDealer: one dealer that quotes the best rival price per RFQ under a named scenario
  - run_session(): drives bots in the live call order, enforces "exception or > time limit stops the bot",
    and returns per-dealer PnL split into customer edge, inventory, fees and penalties

Everything is in-process and sequential, so a 20-interval session takes well under a second.
Same seed + same price source = identical prices and RFQs whichever bots play (paired comparisons).
"""
import copy
from dataclasses import asdict, dataclass
import importlib.util
import math
from pathlib import Path
import random
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rfq.engine import Engine, Reject  # noqa: E402
from rfq.models import CustomerOrder, HostConfig, Product, RandomCustomers, ReplayPrices, settle_with  # noqa: E402

DATA = ROOT / "round2" / "data" / "r2_data.csv"
RULES = ROOT / "round2" / "data" / "r2_settlement_rules.csv"

# ----------------------------------------------------------------------------------------------
# Round 2 rules (from the organisers' r2_exchange.py; re-check against the live exchange)
# ----------------------------------------------------------------------------------------------
SESSION_END_LIMITS = {"A": 50, "B": 50, "C": 25, "D": 25, "E": 20}
INTERVAL_LIMIT_MULTIPLE = 2
PENALTY_PER_UNIT = {"A": 1.0, "B": 0.5, "C": 2.0, "D": 1.0, "E": 3.0}
FEE_PER_UNIT = {"A": 0.01, "B": 0.01, "C": 0.02, "D": 0.02, "E": 0.03}
# Exposure of one unit of each product to the two independent factors A and B (settlement formula).
FACTORS = {"A": (1.0, 0.0), "B": (0.0, 1.0), "C": (2.0, 0.0), "D": (0.0, 2.0), "E": (2.0, 2.0)}


@dataclass(frozen=True)
class R2Product(Product):
    interval_max_long: float | None = None
    interval_max_short: float | None = None


def r2_products(first_prices, overrides=None):
    overrides = overrides or {}
    out = []
    for key in "ABCDE":
        limit = SESSION_END_LIMITS[key]
        spec = {"tick_size": 0.01, "lot_size": 1, "max_long": limit, "max_short": limit,
                "interval_max_long": INTERVAL_LIMIT_MULTIPLE * limit,
                "interval_max_short": INTERVAL_LIMIT_MULTIPLE * limit,
                "breach_penalty_per_unit": PENALTY_PER_UNIT[key], "fee_per_unit": FEE_PER_UNIT[key]}
        spec.update(overrides.get(key, {}))
        out.append(R2Product(key, first_prices[key], **spec))
    return out


class R2Engine(Engine):
    """Engine with the Round 2 two-tier limits.

    `excess` (used for penalties, exchange-trade rejection) reads the interval limits, except while
    the settlement checkpoint runs, when it reads the end-of-session limits.
    """
    def __init__(self, config, store):
        super().__init__(config, store)
        self._tier = "interval"
        self.penalty_log = []          # (dealer, checkpoint, interval_id, product, excess, charge)

    def excess(self, product_id, position, checkpoint=None):
        # the organisers' Engine passes the checkpoint ("interval" or "settlement"); older callers do not
        p = self.products[product_id]
        tier = self._tier if checkpoint is None else ("interval" if checkpoint == "interval" else "end")
        if tier == "interval":
            hi = getattr(p, "interval_max_long", None)
            lo = getattr(p, "interval_max_short", None)
            hi = p.max_long if hi is None else hi
            lo = p.max_short if lo is None else lo
        else:
            hi, lo = p.max_long, p.max_short
        over = position - hi if hi is not None else 0.0
        under = -lo - position if lo is not None else 0.0
        return max(0.0, over, under)

    def portfolio(self, name):
        """Engine.portfolio without the deep copy (the account is flat apart from positions)."""
        account = self.accounts[name]
        equity = account["cash"] + sum(q * self.prices[key] * self.products[key].multiplier
                                       for key, q in account["positions"].items())
        out = dict(account)
        out["positions"] = dict(account["positions"])
        out.update(type="portfolio", equity=equity, pnl=equity - self.config.starting_cash,
                   interval_id=self.interval_id, price_version=self.price_version)
        return out

    def apply_penalties(self, checkpoint="interval"):
        self._tier = "interval" if checkpoint == "interval" else "end"
        try:
            events = super().apply_penalties(checkpoint)
        finally:
            self._tier = "interval"
        for _, ev in events:
            self.penalty_log.append((ev["dealer_id"], checkpoint, ev["interval_id"], ev["product_id"],
                                     ev["excess"], ev["charge"]))
        return events


class MemoryStore:
    session_id = "r2sim"

    def commit(self, events, accounts=None, action=None):
        return events

    def lookup(self, name, action_id):
        return None


# ----------------------------------------------------------------------------------------------
# Prices
# ----------------------------------------------------------------------------------------------
_RULES_CACHE = {}


def r2_settlements():
    if "r" not in _RULES_CACHE:
        _RULES_CACHE["r"] = ReplayPrices.from_csv(str(DATA), str(RULES)).settlements
    return _RULES_CACHE["r"]


# Fitted to r2_data.csv (round2/sim/fit_prices.py prints these): per 0.5 s update.
SYNTH = {"A0": 100.0, "B0": 50.0, "sigA": 0.0032, "sigB": 0.0039,
         "phi": 0.945, "gap_sd": {"C": 0.110, "D": 0.113, "E": 0.106}}


class PathPrices:
    """A whole price path generated up front (state = row index), so that a toxic customer model can
    look ahead. Settles with the R2 rules at the row reached."""
    def __init__(self, rows):
        self.rows = rows
        self.settlements = r2_settlements()

    def initialise(self, products, rng):
        return 0, dict(self.rows[0])

    def step(self, state, dt_seconds, rng):
        i = min(state + 1, len(self.rows) - 1)
        return i, dict(self.rows[i])

    def settle(self, state):
        return settle_with(self.settlements, self.rows[state])


def synthetic_rows(seed, n=260, params=None, vol_mult=1.0, gap_mult=1.0):
    """A, B: driftless geometric random walks. C = 2A + gC, D = 2B + gD, E = C + D + gE, each gap an
    independent AR(1) starting at 0 (as the data does)."""
    p = {**SYNTH, **(params or {})}
    rng = random.Random(seed * 1_000_003 + 17)
    a, b, gc, gd, ge = p["A0"], p["B0"], 0.0, 0.0, 0.0
    phi = p["phi"]
    k = math.sqrt(1 - phi * phi) * gap_mult
    rows = []
    for i in range(n):
        if i:
            a *= math.exp(rng.gauss(0.0, p["sigA"] * vol_mult))
            b *= math.exp(rng.gauss(0.0, p["sigB"] * vol_mult))
            gc = phi * gc + rng.gauss(0.0, p["gap_sd"]["C"] * k)
            gd = phi * gd + rng.gauss(0.0, p["gap_sd"]["D"] * k)
            ge = phi * ge + rng.gauss(0.0, p["gap_sd"]["E"] * k)
        c, d = 2 * a + gc, 2 * b + gd
        rows.append({"A": a, "B": b, "C": c, "D": d, "E": c + d + ge})
    return rows


_REPLAY_ROWS = {}


def price_model(source, seed, start_row=0, vol_mult=1.0, gap_mult=1.0):
    if source == "replay":
        if "rows" not in _REPLAY_ROWS:
            _REPLAY_ROWS["rows"] = ReplayPrices.from_csv(str(DATA), str(RULES)).all_rows
        return PathPrices(_REPLAY_ROWS["rows"][start_row:])
    if source.startswith("synth:"):      # scenarios from synth_data.py: base / uncertain / stress / calm
        from round2.sim.synth_data import synth_session_rows
        rows = synth_session_rows(source.split(":", 1)[1], seed)
        if vol_mult != 1.0 or gap_mult != 1.0:
            raise ValueError("vol_mult/gap_mult apply to source='synth' only")
        return PathPrices(rows)
    return PathPrices(synthetic_rows(seed, vol_mult=vol_mult, gap_mult=gap_mult))


# ----------------------------------------------------------------------------------------------
# Customers: random (uninformed, as in R1) or toxic in regimes
# ----------------------------------------------------------------------------------------------
class ToxicCustomers(RandomCustomers):
    """A population of customers, some toxic (informed) and the rest normal (uninformed, as in R1).

    Each RFQ comes from a customer. A toxic customer, when active, picks its side to match the move of
    the product's fair value from this interval's matching to `horizon` updates later, with probability
    `accuracy` (0.5 = no information, 1 = always right). Normal customers pick a side at random.

      toxic_frac   share of the customer population that is toxic
      accuracy     how often an active toxic customer is right
      horizon      updates ahead the toxic customers see (10 = one interval)
      p_active     probability a toxic customer is active in a given interval (regimes), drawn once
                   per session and customer, so every bot faces the same regimes
      id_mode      "fixed": the kit's ids, customer-1..customer-N by position in the interval (R1 used
                   this), so the toxic ones are the same positions every interval;
                   "pool":  each RFQ comes from a random customer of a pool of n_customers ids;
                   "anon":  every RFQ gets a fresh id, so ids carry no information (only flow-level
                   detection such as VPIN can work)
      n_customers  pool size for "pool" (default: RFQs per interval)
    """
    def __init__(self, rows, toxic_frac=0.2, accuracy=0.8, horizon=10, p_active=1.0, id_mode="fixed",
                 n_customers=None, seed=0, **kw):
        super().__init__(**kw)
        self.rows, self.accuracy, self.horizon, self.id_mode = rows, accuracy, horizon, id_mode
        n = n_customers or self.count
        r = random.Random(seed * 31 + 7)
        ids = [f"customer-{i + 1}" for i in range(n)]
        k = int(round(toxic_frac * n))
        self.toxic_ids = set(r.sample(ids, k))
        self.ids = ids
        self.active = {(c, iv): r.random() < p_active for c in self.toxic_ids for iv in range(1, 200)}
        self.toxic_frac = toxic_frac
        self.informed = {}          # order_id -> True for RFQs sent by an active toxic customer
        # Own stream for every toxicity draw, so the base RFQs (product, size, normal sides) are the
        # same in every toxic situation as in clean flow: situations stay paired comparisons.
        self.tox_rng = random.Random(seed * 131 + 3)

    def generate(self, interval_id, market, state, rng):
        state, orders = super().generate(interval_id, market, state, rng)
        rng = self.tox_rng
        i0 = min(10 * interval_id - 1, len(self.rows) - 1)      # row at this interval's matching
        i1 = min(i0 + self.horizon, len(self.rows) - 1)
        f0, f1 = formula_fair(self.rows[i0]), formula_fair(self.rows[i1])
        out = []
        for idx, o in enumerate(orders):
            if self.id_mode == "fixed":
                cid = self.ids[idx % len(self.ids)]
                toxic = cid in self.toxic_ids
            elif self.id_mode == "pool":
                cid = rng.choice(self.ids)
                toxic = cid in self.toxic_ids
            else:
                cid = f"c{interval_id}-{idx + 1}"
                toxic = rng.random() < self.toxic_frac
                if toxic:
                    self.toxic_ids.add(cid)
            side = o.side
            if toxic and self.active.get((cid, interval_id), True):
                up = f1[o.product_id] > f0[o.product_id]
                right = rng.random() < self.accuracy
                side = "BUY" if up == right else "SELL"
                self.informed[o.order_id] = True
            out.append(CustomerOrder(**{**asdict(o), "side": side, "customer_id": cid}))
        return state, out


# ----------------------------------------------------------------------------------------------
# The rival field: one dealer quoting the best rival price per RFQ
# ----------------------------------------------------------------------------------------------
# Edge is per unit, positive = favourable to the dealer, measured from a reference price:
#   ref "exchange": the product's exchange price;  ref "formula": its settlement formula on A and B.
# kind "uniform": U(lo, hi);  kind "size": normal(mu[q], sd[q]) by order size (R1-calibrated).
# scale "vol": multiply the edge by the product's per-update volatility relative to A.
# p: probability the member quotes a given RFQ.
VOL_REL = {"A": 1.0, "B": 0.62, "C": 2.0, "D": 1.24, "E": 2.33}
R1_SIZE = {"kind": "size", "mu": {2: -0.14, 4: -0.10, 10: -0.06}, "sd": {2: 0.06, 4: 0.045, 10: 0.03}}

FIELDS = {
    "none": [],
    # R1 as it happened: clearing price through the mid, size-dependent (round1/POSTMORTEM.md)
    "r1": [{"ref": "exchange", **R1_SIZE}],
    # rational rivals pricing off the exchange price
    "tight": [{"ref": "exchange", "kind": "uniform", "lo": 0.00, "hi": 0.04, "scale": "vol"}],
    "medium": [{"ref": "exchange", "kind": "uniform", "lo": 0.02, "hi": 0.10, "scale": "vol"}],
    "wide": [{"ref": "exchange", "kind": "uniform", "lo": 0.05, "hi": 0.20, "scale": "vol"}],
    # rivals who also price off the settlement formula
    "smart": [{"ref": "formula", "kind": "uniform", "lo": 0.00, "hi": 0.04, "scale": "vol"}],
    # our best guess at R2: some R1 loss-leaders remain, a tight exchange-priced crowd, a few formula pricers
    "mixed": [{"ref": "exchange", **R1_SIZE, "p": 0.25},
              {"ref": "exchange", "kind": "uniform", "lo": 0.00, "hi": 0.06, "scale": "vol"},
              {"ref": "formula", "kind": "uniform", "lo": 0.01, "hi": 0.06, "scale": "vol", "p": 0.6}],
}


def formula_fair(prices):
    a, b = prices["A"], prices["B"]
    return {"A": a, "B": b, "C": 2 * a, "D": 2 * b, "E": 2 * a + 2 * b}


class FieldDealer:
    """Quotes, for every RFQ, the best price among the scenario's members. Never hedges."""
    def __init__(self, scenario="mixed", seed=0, edge_mult=1.0):
        self.members = FIELDS[scenario] if isinstance(scenario, str) else scenario
        self.rng = random.Random(seed)
        self.edge_mult = edge_mult
        self.drawn = {}

    def _edges(self, order):
        oid = order["order_id"]
        if oid not in self.drawn:
            out = []
            for m in self.members:
                if self.rng.random() >= m.get("p", 1.0):
                    continue
                if m["kind"] == "size":
                    q = int(order["quantity"])
                    e = self.rng.gauss(m["mu"].get(q, -0.1), m["sd"].get(q, 0.04))
                else:
                    e = self.rng.uniform(m["lo"], m["hi"])
                if m.get("scale") == "vol":
                    e *= VOL_REL.get(order["product_id"], 1.0)
                out.append((m["ref"], e * self.edge_mult))
            self.drawn[oid] = out
        return self.drawn[oid]

    def quote(self, orders, market, portfolio):
        prices = market["prices"]
        fair = formula_fair(prices)
        quotes = {}
        for o in orders:
            pid = o["product_id"]
            buy = o["side"] == "BUY"
            best = None
            for ref, e in self._edges(o):
                base = prices[pid] if ref == "exchange" else fair[pid]
                px = base + e if buy else base - e
                if best is None or (px < best if buy else px > best):
                    best = px
            if best is None or best <= 0:
                quotes[o["order_id"]] = None
                continue
            # round in the customer's favour by at most half a tick: the field is a crowd of quoters
            quotes[o["order_id"]] = round(round(best / 0.01) * 0.01, 2)
        return quotes

    def hedge(self, market, portfolio):
        return []


# ----------------------------------------------------------------------------------------------
# Bots
# ----------------------------------------------------------------------------------------------
_CLASS_CACHE = {}


def load_dealer_class(path):
    path = Path(path).resolve()
    key = (str(path), path.stat().st_mtime_ns)
    if key not in _CLASS_CACHE:
        spec = importlib.util.spec_from_file_location("r2bot_" + path.stem, str(path))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _CLASS_CACHE[key] = mod.Dealer
    return _CLASS_CACHE[key]


class _Slot:
    """A dealer in the session: the bot object plus its health and bookkeeping."""
    def __init__(self, name, bot, label, track=True):
        self.name, self.bot, self.label, self.track = name, bot, label, track
        self.stopped = None
        self.slow = 0
        self.max_call = 0.0
        self.rejects = {}


def _normalise_trades(trades):
    out = []
    for item in trades or []:
        if isinstance(item, dict):
            d = {"product_id": item.get("product_id"), "side": item.get("side"), "quantity": item.get("quantity")}
            if item.get("limit_price") is not None:
                d["limit_price"] = item["limit_price"]
        else:
            item = list(item)
            d = {"product_id": item[0], "side": item[1], "quantity": item[2]}
            if len(item) > 3 and item[3] is not None:
                d["limit_price"] = item[3]
        if isinstance(d["quantity"], (int, float)) and d["quantity"] == 0:
            continue
        out.append(d)
    return out


def run_session(bots, seed=1, source="synth", start_row=0, field="mixed", field_mult=1.0,
                intervals=20, rfqs=50, limit_offset=(0.03, 0.30), time_limit=1.0, vol_mult=1.0,
                gap_mult=1.0, product_overrides=None, toxic=None, record=False):
    """Run one session.

    bots: list of (label, path_or_class, params). Each becomes dealer_1, dealer_2, ... A FieldDealer
    joins as "field" unless field is "none". Returns {"dealers": {label: stats}, "meta": {...}}
    (and "trace" with per-tick series when record=True).
    toxic: None for uninformed customers (R1), or ToxicCustomers keyword arguments
           (toxic_frac, accuracy, horizon, p_active, id_mode, n_customers).
    """
    pm = price_model(source, seed, start_row, vol_mult, gap_mult)
    products = r2_products(pm.rows[0], product_overrides)
    ckw = dict(orders_per_interval=rfqs, quantities=(2, 4, 10),
               limit_offset=tuple(limit_offset) if limit_offset else None)
    customers = ToxicCustomers(pm.rows, seed=seed, **toxic, **ckw) if toxic else RandomCustomers(**ckw)
    config = HostConfig(products=products, price_model=pm, customer_model=customers,
                        interval_seconds=5.0, price_ticks_per_interval=10, final_hedge_seconds=2.0,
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
            bot = None
            slot = _Slot(name, None, label)
            slot.stopped = f"constructor: {exc!r}"
            slots.append(slot)
            continue
        slots.append(_Slot(name, bot, label))
    if field and field != "none":
        eng.register("field")
        slots.append(_Slot("field", FieldDealer(field, seed=seed * 7919 + 13, edge_mult=field_mult),
                           "field", track=False))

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

    pending = {s.name: ([], []) for s in slots}   # fills, results delivered at the next interval start
    pre_fill = {}
    for iv in range(1, intervals + 1):
        mkt = market()
        for s in slots:
            call(s, "on_market", mkt, eng.portfolio(s.name), None)
        # live order: the new market and its quote() come before the previous match's fills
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
        for _ in range(9):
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
    # final window: fills of the last match, then hedge() on every update
    mkt = market()
    for s in slots:
        fills, results = pending[s.name]
        for f in fills:
            call(s, "on_fill", f, eng.portfolio(s.name), None)
        for r in results:
            call(s, "on_customer_result", r)
        do_hedge(s, mkt)
    snap()
    for _ in range(3):
        eng.tick()
        tick_prices[eng.price_version] = dict(eng.prices)
        mkt = market()
        for s in slots:
            do_hedge(s, mkt)
        snap()
    eng.finish()

    settle = dict(eng.prices)
    out = {}
    for s in slots:
        if not s.track:
            continue
        pf = eng.portfolio(s.name)
        st = {"pnl": pf["pnl"], "fees": pf["fees_paid"], "penalties": pf["penalties_paid"],
              "cust_notional": pf["customer_notional"],
              "cust_trades": 0, "cust_units": 0.0, "edge_fair": 0.0, "edge_mid": 0.0,
              "exch_trades": 0, "exch_units": 0.0, "exch_pnl": 0.0,
              "by_product": {k: {"units": 0.0, "edge": 0.0, "trades": 0} for k in "ABCDE"},
              "final_pos": dict(pf["positions"]), "stopped": s.stopped, "slow": s.slow,
              "max_call_ms": round(s.max_call * 1000, 2), "rejects": dict(s.rejects),
              "pen_interval": 0.0, "pen_end": 0.0, "max_abs_pos": {k: 0.0 for k in "ABCDE"}}
        for t in eng.trades:
            if t["dealer_id"] != s.name:
                continue
            k = t["product_id"]
            st["max_abs_pos"][k] = max(st["max_abs_pos"][k], abs(t["position_after"]))
            sgn = 1 if t["side"] == "BUY" else -1
            if t["counterparty"] == "customer":
                fair = formula_fair(tick_prices[t["price_version"]])[k]
                e = -sgn * t["quantity"] * (t["price"] - fair)
                st["cust_trades"] += 1
                st["cust_units"] += t["quantity"]
                st["edge_fair"] += e
                st["edge_mid"] += -sgn * t["quantity"] * (t["price"] - t["reference_price"])
                bp = st["by_product"][k]
                bp["units"] += t["quantity"]; bp["edge"] += e; bp["trades"] += 1
            else:
                st["exch_trades"] += 1
                st["exch_units"] += t["quantity"]
                st["exch_pnl"] += sgn * t["quantity"] * (settle[k] - t["price"]) - t["fee"]
        for name, cp, iv_id, k, units, charge in eng.penalty_log:
            if name == s.name:
                st["pen_interval" if cp == "interval" else "pen_end"] += charge
        # pnl = edge_fair + inventory (customer fills marked fair -> settlement) + exch_pnl (net of fees) - penalties
        st["inventory"] = st["pnl"] - st["edge_fair"] - st["exch_pnl"] + st["penalties"]
        out[s.label] = st
    res = {"dealers": out, "meta": {"seed": seed, "source": source, "start_row": start_row, "field": field,
                                     "settle": settle}}
    if toxic:
        res["meta"]["toxic_ids"] = sorted(customers.toxic_ids) if customers.id_mode != "anon" else []
        tox = {}
        for s in slots:
            if not s.track:
                continue
            u = e = 0.0
            for t in eng.trades:
                if t["dealer_id"] == s.name and t["counterparty"] == "customer" and customers.informed.get(t["order_id"]):
                    u += t["quantity"]
                    sgn = 1 if t["side"] == "BUY" else -1
                    e += sgn * t["quantity"] * (settle[t["product_id"]] - t["price"])
            out[s.label]["toxic_units"] = u
            out[s.label]["toxic_pnl"] = e
    if record:
        res["trace"] = trace
        res["trades"] = eng.trades
    return res

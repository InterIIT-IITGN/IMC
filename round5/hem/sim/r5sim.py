"""Round 5 in-memory simulator (port of round4/sim/r4sim.py): 300 products P001..P300 (50 bases), 100 RFQs per interval,
12 customers with INFERRED types (round5/hem/sim/customer_types.py), 23 teams. The R4 text below applies with 30 -> 50 bases.

Original R4 docstring:

Built on the organisers' engine (rfq/engine.py through round2/sim/r2sim.py R2Engine: two limit tiers, penalties, fees, matching,
tie-breaking). What this module adds (all derived from the Round 4 kit in r4/):

  rules       PRODUCT_SPECS imported from r4/r4_exchange.py (tick, lot, end/during limits, penalty, fee per product).
              Settlement from r4/r4_settlement_rules.csv: P001-P030 settle at the last price; P031-P200 are linear formulas,
              evaluated in file order on the settled prices of their legs, with a rand(lo, hi) term drawn uniformly ONCE per
              session per rule (hidden until settlement). The exchange price of a formula product tracks the formula with
              rand at its MEAN (the data's gap has mean 0 against that), so it never reveals the draw.
  prices      "synth": P001-P030 independent driftless random walks (per-product tick log-sd fitted to r4_data.csv; the data
              has variance ratio ~1.1 and cross-correlation 0.000), formula products = formula on the legs + AR(1) gap
              (phi 0.93, per-product innovation sd fitted; starts at 0 as in the data). Start levels come from a random
              row of the data. Smart/dumb customers push the legs (see below).
              "replay": a window of r4_data.csv (3,001 rows) starting at start_row (rounded to a multiple of 10) with the
              history's own RFQs of that window (r4_rfqs.csv, 50 per interval); the rand draws are fresh every session.
  customers   50 RFQs per interval, 12 ids with the history's shares, sizes 2/4/10, product sampled from the history's
              empirical product frequencies (nearly uniform: chi2 261 on 199 df), side 50/50. Hidden limit offset
              U(0.05, 0.25) as ReplayCustomers does in r4_exchange.py (limit_mode "abs", price units) or scaled by the
              product's per-interval vol ("vol"). Types from r4_participant.CUSTOMER_TYPES: after an RFQ (whether or not
              anyone fills it) the fair value of the RFQ product ramps in the customer's favour (smart), against (dumb), or
              not at all (normal): total move = impact x the product's per-interval fair sd over `ramp` ticks, spread over
              the legs in proportion to their variance share, starting at the second tick of the interval.
  rivals      RivalDealer (parametrised bot: edge lo/hi in units of the product's per-interval vol, quote off the exchange
              price or the formula, inventory skew, optional hedge back inside a fraction of the limits, order bonus,
              type awareness) and side_income (mean, sd) added to a rival's PnL in the points evaluation to model books we do
              not simulate (arbs, trend). Populations are in points.py.
  run_session same live call order as round3/sim/r3sim.py (quote + hedge on every price update of a candidate, on_market /
              on_fill / on_customer_result at the interval boundary; a bot that raises or takes > time_limit s is withdrawn).
              Rival dealers quote once per interval, on the last price update before matching (equivalent for matching since
              quotes are replaced, and ~10x cheaper).

Same seed => identical prices, RFQs and rand draws whichever bots play (paired comparisons).
Session length: INTERVALS x TICKS price updates (+ FINAL_TICKS hedge-only updates). Configurable via run_session(intervals=).
"""
import csv
from dataclasses import asdict
import importlib.util
import json
import math
from pathlib import Path
import random
import re
import sys
import time
import traceback
import zlib

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from r5.r5_exchange import PRODUCT_SPECS  # noqa: E402
from round5.hem.sim.customer_types import CUSTOMER_TYPES  # noqa: E402
from rfq.engine import Reject  # noqa: E402
from rfq.models import CustomerOrder, HostConfig, Product, ReplayCustomers  # noqa: E402
from rfq.sdk import Customers, Exchange  # noqa: E402
from round5.hem.sim.splits import SPLITS, TRAIN, max_intervals  # noqa: E402
from round2.sim.r2sim import (MemoryStore, R2Engine, _Slot, _normalise_trades,  # noqa: E402
                              load_dealer_class)

DATA = ROOT / "r5" / "r5_data.csv"
RULES = ROOT / "r5" / "r5_settlement_rules.csv"
RFQS = ROOT / "r5" / "r5_rfqs.csv"
PARAMS = Path(__file__).resolve().parent / "synth_params.json"

PIDS = [f"P{i:03d}" for i in range(1, 301)]
IDX = {p: i for i, p in enumerate(PIDS)}
NBASE = 50
NPROD = len(PIDS)
INTERVALS = 10
TICKS = 10                       # price updates per interval
FINAL_TICKS = 3                  # hedge-only updates after the last match
N_RFQ = 100
LIMIT_OFFSET = (0.05, 0.25)      # r4_exchange.py: ReplayCustomers(limit_offset=(0.05, 0.25))

# ----------------------------------------------------------------------------------------------
# Settlement rules: parse, resolve to P001-P030 legs (rand() at its mean), settle with a rand draw
# ----------------------------------------------------------------------------------------------
_TERM = re.compile(r"\s*([+-]?)\s*(?:(rand)\(\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*\)"
                   r"|(?:([\d.]+)\s*\*\s*)?(P\d{3})(?:\s*\*\s*([\d.]+))?|([\d.]+))")


def parse_rule(text):
    """'2*P025 + 0.25*P026 - P003 + 47.09 + rand(0, 60)' -> (terms {product: weight}, const, [(lo, hi), ...])."""
    terms, const, rands, pos, text = {}, 0.0, [], 0, text.strip()
    while pos < len(text):
        m = _TERM.match(text, pos)
        if not m or m.end() == pos:
            raise ValueError(f"cannot parse settlement rule {text!r} at {text[pos:]!r}")
        sign = -1.0 if m.group(1) == "-" else 1.0
        if m.group(2):
            lo, hi = float(m.group(3)), float(m.group(4))
            if sign < 0:
                lo, hi = -hi, -lo
            rands.append((lo, hi))
        elif m.group(6):
            w = float(m.group(5) or m.group(7) or 1.0)
            terms[m.group(6)] = terms.get(m.group(6), 0.0) + sign * w
        else:
            const += sign * float(m.group(8))
        pos = m.end()
    return terms, const, rands


def load_rules(path=RULES):
    rules = {}
    with open(path, newline="", encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            s = row["settlement"].strip()
            if s != "LAST_PRICE":
                rules[row["product"]] = parse_rule(s)
    return rules


RULE_TEXT = load_rules()                      # file order: a formula only references earlier products / base products


def _resolve():
    """legs {base: weight}, constant (rand means included), variance of the rand terms, per product."""
    out = {}
    for p in PIDS[:NBASE]:
        out[p] = ({p: 1.0}, 0.0, 0.0)
    for p, (terms, const, rands) in RULE_TEXT.items():
        legs, c = {}, const + sum((lo + hi) / 2 for lo, hi in rands)
        var = sum((hi - lo) ** 2 / 12 for lo, hi in rands)
        for q, w in terms.items():
            lq, cq, vq = out[q]
            for k, x in lq.items():
                legs[k] = legs.get(k, 0.0) + w * x
            c += w * cq
            var += w * w * vq
        out[p] = (legs, c, var)
    return out


RESOLVED = _resolve()
W = np.zeros((NPROD, NBASE))                     # fair value (rand at its mean) = W @ base_prices + CVEC
CVEC = np.zeros(NPROD)
RAND_SD = np.zeros(NPROD)                        # sd of the unseen rand part of the settlement (chain included)
for _p, (_legs, _c, _v) in RESOLVED.items():
    for _k, _w in _legs.items():
        W[IDX[_p], IDX[_k]] = _w
    CVEC[IDX[_p]] = _c
    RAND_SD[IDX[_p]] = math.sqrt(_v)
LEGS = {p: [(k, w) for k, w in RESOLVED[p][0].items()] for p in PIDS}
CONST = {p: RESOLVED[p][1] for p in PIDS}
FORMULA_IDX = np.arange(NBASE, NPROD)


def formula_fair(prices, pid):
    """Settlement formula on the exchange prices of the legs, rand at its mean (what a bot should use as fair value)."""
    return CONST[pid] + sum(w * prices[k] for k, w in LEGS[pid])


def draw_rands(rng, mode="draw"):
    """One uniform draw per rand() term of every rule, in file order ("mean": every draw at the mean of its range)."""
    if mode == "mean":
        return {p: [(lo + hi) / 2 for lo, hi in rands] for p, (_, _, rands) in RULE_TEXT.items() if rands}
    return {p: [rng.uniform(lo, hi) for lo, hi in rands] for p, (_, _, rands) in RULE_TEXT.items() if rands}


def settle(base_last, rand_draws):
    """Settlement prices of all 200 products. base_last: {P001..P030: last price}."""
    v = dict(base_last)
    for p, (terms, const, _) in RULE_TEXT.items():
        v[p] = const + sum(w * v[q] for q, w in terms.items()) + sum(rand_draws.get(p, ()))
    return v


# ----------------------------------------------------------------------------------------------
# Products / fitted parameters / data
# ----------------------------------------------------------------------------------------------
_CACHE = {}


def params():
    if "p" not in _CACHE:
        if not PARAMS.exists():
            raise SystemExit("run python round5/hem/sim/fit_prices.py first (synth_params.json missing)")
        _CACHE["p"] = json.load(open(PARAMS))
        _CACHE["p"]["scale"] = np.array(_CACHE["p"]["scale"])
    return _CACHE["p"]


def history():
    """r4_data.csv as a (3001, 200) array."""
    if "X" not in _CACHE:
        with open(DATA, newline="") as fh:
            rd = csv.reader(fh)
            head = next(rd)
            assert head[3:] == PIDS
            _CACHE["X"] = np.array([[float(x) for x in row[3:]] for row in rd])
    return _CACHE["X"]


def scale_table(limit_mode):
    """Per-product price scale (dollars) for edges and hidden limits. "vol": the per-interval fair sd. "abs": 1.0 for
    customers' limits (price units, as in r4_exchange.py)."""
    s = params()["scale"]
    return {p: float(s[i]) for i, p in enumerate(PIDS)}


def rival_scale(limit_mode):
    """Rival edges are in units of this: the product's per-interval vol ("vol" mode), or the same clipped to [0.3, 1.5]
    in "abs" mode, where customers' limits are 0.05-0.25 dollars whatever the product (competent rivals know that)."""
    s = scale_table(limit_mode)
    if limit_mode == "vol":
        return s
    return {p: min(1.5, max(0.3, v)) for p, v in s.items()}


def make_products(first_prices):
    return [Product(p, float(first_prices[p]), **PRODUCT_SPECS[p]) for p in PIDS]


# ----------------------------------------------------------------------------------------------
# Price models
# ----------------------------------------------------------------------------------------------
class SynthPrices:
    """Lazily extended path. State = row index. Base legs are driftless random walks plus customer impulses (dollar shifts
    added to the legs); formula products are the formula on the legs plus an AR(1) gap that starts at 0."""
    def __init__(self, seed, intervals=INTERVALS, vol_mult=1.0, gap_mult=1.0, rand_mode="draw"):
        p = params()
        self.n = TICKS * intervals + FINAL_TICKS + 3
        rng = np.random.default_rng(seed * 1_000_003 + 29)
        starts = np.array(p["starts"])
        base0 = starts[rng.integers(len(starts))]
        sig = np.array(p["sig"]) * vol_mult
        ret = rng.normal(size=(self.n, NBASE)) * sig
        ret[0] = 0.0
        self.base = np.exp(np.log(base0) + np.cumsum(ret, axis=0))
        inn = np.array(p["gap_inn"]) * gap_mult
        eps = rng.normal(size=(self.n, NPROD - NBASE)) * inn
        gap = np.zeros((self.n, NPROD - NBASE))
        phi = np.array(p["phi_j"]) if "phi_j" in p else p["phi"]
        mu = np.array(p["gap_mu"]) if "gap_mu" in p else 0.0
        # gap[0] = 0 as in the history (row 0 is exactly the formula); it reaches its stationary law within ~30 ticks
        for t in range(1, self.n):
            gap[t] = mu + phi * (gap[t - 1] - mu) + eps[t]
        self.gap = gap
        self.slope = np.zeros((self.n + 1, NBASE))      # customer impulses: per-tick dollar shifts of the legs
        self.sd_leg = sig * base0                       # dollar sd per tick of each leg
        self._off = np.zeros(NBASE)
        self.rows = []
        self.rands = draw_rands(random.Random(seed * 7919 + 101), rand_mode)
        # impulse shares: leg k of product p moves by w_k s_k^2 / sum_j w_j^2 s_j^2 of the product's total shift
        self.share = {}
        for pid in PIDS:
            ks = [(IDX[k], w) for k, w in LEGS[pid]]
            var = sum(w * w * self.sd_leg[i] ** 2 for i, w in ks)
            self.share[pid] = (np.array([i for i, _ in ks]), np.array([w * self.sd_leg[i] ** 2 / var for i, w in ks]))
        self.sd_interval = {pid: math.sqrt(TICKS) * math.sqrt(sum(w * w * self.sd_leg[IDX[k]] ** 2 for k, w in LEGS[pid]))
                            for pid in PIDS}

    def add_impulse(self, tick, pid, total, ramp):
        """Shift the fair value of `pid` by `total` dollars, linearly over `ramp` ticks starting at `tick`."""
        if tick < len(self.rows):
            raise ValueError(f"impulse at tick {tick} but rows up to {len(self.rows) - 1} are already fixed")
        if tick >= self.n:
            return
        legs, share = self.share[pid]
        end = min(self.n, tick + ramp)
        self.slope[tick:end, legs] += (total * share / ramp)[None, :]

    def _row(self, i):
        i = min(i, self.n - 1)
        while len(self.rows) <= i:
            t = len(self.rows)
            self._off = self._off + self.slope[t]
            b = np.maximum(self.base[t] + self._off, 0.05 * self.base[t])
            full = W @ b + CVEC
            full[FORMULA_IDX] += self.gap[t]
            full = np.maximum(full, 0.01)
            self.rows.append(dict(zip(PIDS, np.round(full, 4).tolist())))
        return self.rows[i]

    def initialise(self, products, rng):
        return 0, dict(self._row(0))

    def step(self, state, dt_seconds, rng):
        i = min(state + 1, self.n - 1)
        return i, dict(self._row(i))

    def settle(self, state):
        row = self._row(state)
        return settle({p: row[p] for p in PIDS[:NBASE]}, self.rands)

    def fair_sd(self, pid):
        return self.sd_interval[pid]


class ReplayPrices:
    """A window of r4_data.csv. Settles with the rules, rand drawn fresh per session (seeded)."""
    def __init__(self, seed, start_row=0, intervals=INTERVALS, rand_mode="draw", split="holdout"):
        self.X = history()
        lo, hi = SPLITS[split]
        self.n = TICKS * intervals + FINAL_TICKS + 3
        if intervals > max_intervals(split):
            raise ValueError(f"the {split} split ({lo}-{hi}) holds at most {max_intervals(split)} intervals, asked for {intervals}")
        self.start = min(max(lo, (start_row // TICKS) * TICKS), hi + 1 - self.n)
        self.split = split
        self.rands = draw_rands(random.Random(seed * 7919 + 101), rand_mode)
        self.rows = {}

    def _row(self, i):
        i = min(i, self.n - 1)
        if i not in self.rows:
            self.rows[i] = dict(zip(PIDS, self.X[self.start + i].tolist()))
        return self.rows[i]

    def initialise(self, products, rng):
        return 0, dict(self._row(0))

    def step(self, state, dt_seconds, rng):
        i = min(state + 1, self.n - 1)
        return i, dict(self._row(i))

    def settle(self, state):
        row = self._row(state)
        return settle({p: row[p] for p in PIDS[:NBASE]}, self.rands)


# ----------------------------------------------------------------------------------------------
# Customers
# ----------------------------------------------------------------------------------------------
def _rfq_stats():
    if "rfq" not in _CACHE:
        cust, prod = {}, {}
        with open(RFQS, newline="") as fh:
            for r in csv.DictReader(fh):
                if int(r["interval_id"]) > TRAIN[1] // TICKS:       # train intervals only (1-180)
                    continue
                cust[r["customer_id"]] = cust.get(r["customer_id"], 0) + 1
                prod[r["product_id"]] = prod.get(r["product_id"], 0) + 1
        ids = sorted(cust)
        _CACHE["rfq"] = (ids, [cust[c] for c in ids], [prod.get(p, 0) for p in PIDS])
    return _CACHE["rfq"]


def cum(w):
    out, s = [], 0.0
    for x in w:
        s += x
        out.append(s)
    return out


# Named customer situations (kwargs of SynthCustomers): impact = total fair-value shift after an RFQ of a smart (+) / dumb (-)
# customer, in units of the product's per-interval fair sd. Calibrated on r4_data.csv + r4_rfqs.csv: the signed fair move
# after smart RFQs is +0.03..+0.05 tick-sd-per-sqrt(tick) at 10-50 ticks (t = 1.7-2.8), dumb -0.02..-0.045, normal ~0.01,
# i.e. about 0.05-0.10 of an interval sd after ~30 ticks. "default" is that, "strong" is 4x it.
CUSTOMERS = {
    "clean": {"impact": 0.0},
    "weak": {"impact": 0.08, "ramp": 30},          # R4 level
    "default": {"impact": 0.15, "ramp": 30},       # R5 train markouts: smart +0.16, dumb -0.13 interval-sd after 30 ticks
    "strong": {"impact": 0.40, "ramp": 30},
}


class SynthCustomers:
    """50 RFQs per interval. All random draws are made for every RFQ whatever the situation (paired sessions)."""
    def __init__(self, path, seed=0, count=N_RFQ, impact=0.15, ramp=30, limit_mode="abs", limit_offset=LIMIT_OFFSET,
                 quantities=(2, 4, 10), types=None):
        ids, cw, pw = _rfq_stats()
        self.path, self.count = path, count
        self.ids, self.cw, self.pw = ids, cum(cw), cum(pw)
        self.impact, self.ramp, self.limit_offset, self.quantities = impact, ramp, limit_offset, quantities
        self.types = dict(CUSTOMER_TYPES if types is None else types)
        self.scale = scale_table(limit_mode) if limit_mode == "vol" else None
        self.rng = random.Random(seed * 131 + 11)
        self.cust_of = {}

    def generate(self, interval_id, market, state, rng):
        r, out = self.rng, []
        cids = r.choices(self.ids, cum_weights=self.cw, k=self.count)
        pids = r.choices(PIDS, cum_weights=self.pw, k=self.count)
        t0 = TICKS * (interval_id - 1) + 1          # rows up to t0 - 1 are already fixed when the RFQs are published
        for i in range(self.count):
            cid, pid = cids[i], pids[i]
            buy = r.random() < 0.5
            qty = float(self.quantities[r.randrange(len(self.quantities))])
            u = r.uniform(*self.limit_offset)
            off = u * self.scale[pid] if self.scale else u
            oid = f"r{interval_id}-{i + 1}"
            kind = self.types.get(cid, "normal")
            if self.impact and kind != "normal" and hasattr(self.path, "add_impulse"):
                sgn = (1.0 if buy else -1.0) * (1.0 if kind == "smart" else -1.0)
                self.path.add_impulse(t0, pid, sgn * self.impact * self.path.fair_sd(pid), self.ramp)
            self.cust_of[oid] = cid
            out.append(CustomerOrder(order_id=oid, customer_id=cid, product_id=pid, side="BUY" if buy else "SELL",
                                     quantity=qty, expires_interval=interval_id, limit_offset=off))
        return state, out


class HistoryCustomers(ReplayCustomers):
    """The history's RFQs (50 per interval) of the replay window; limit offsets drawn as the organisers' exchange does,
    optionally scaled by the product's per-interval vol."""
    def __init__(self, start_row, limit_mode="abs", limit_offset=LIMIT_OFFSET):
        with open(RFQS, newline="") as fh:
            rows = list(csv.DictReader(fh))
        super().__init__(rows, start_interval=(start_row // TICKS), limit_offset=limit_offset)
        self.scale = scale_table(limit_mode) if limit_mode == "vol" else None
        self.cust_of = {}

    def generate(self, interval_id, market, state, rng):
        state, orders = super().generate(interval_id, market, state, rng)
        out = []
        for o in orders:
            self.cust_of[o.order_id] = o.customer_id
            if self.scale:
                o = CustomerOrder(**{**asdict(o), "limit_offset": o.limit_offset * self.scale[o.product_id]})
            out.append(o)
        return state, out


# ----------------------------------------------------------------------------------------------
# Rivals
# ----------------------------------------------------------------------------------------------
class RivalDealer:
    """A parametric rival. Quote = reference +- edge, edge = (lo + (hi - lo) u) x scale(product) in the dealer's favour.

    ref          "exchange" (exchange price) or "formula" (settlement formula on the legs' exchange prices, rand at its mean)
    lo, hi       edge range in units of the product's per-interval vol (negative = through the reference, a loss-leader)
    skew         price shift per full-limit position, in vol units: long -> both sides quoted lower
    hedge_frac   None = never hedge; else trade positions back inside this fraction of the limit (interval limit during the
                 session, end limit in the closing window) at the exchange price, paying fees
    base_cap     None, or a cap (in vol units) on how far a formula-referenced quote base may sit from the exchange price: teams
                 that know customers' hidden limits are measured from the exchange price do not quote far from it
    order_bonus  per-order win bonus: edge -= bonus / size (the R1 volume teams' pattern), vol units
    smart_extra / dumb_extra   extra edge for smart / dumb customers (type awareness; negative dumb_extra = quote them tighter)
    respect_limits  decline an RFQ that would take the position beyond the during-session limit (the starter does)
    side_income  (mean, sd): added to the PnL in the points evaluation (an arb / trend book we do not simulate)
    """
    sparse = True                    # the session calls quote() once per interval, on the last price update

    def __init__(self, ref="exchange", lo=0.02, hi=0.10, skew=0.0, hedge_frac=None, order_bonus=0.0, smart_extra=0.0,
                 dumb_extra=0.0, respect_limits=True, side_income=(0.0, 0.0), seed=0, scale=None, base_cap=None):
        self.ref, self.lo, self.hi, self.skew, self.hedge_frac = ref, lo, hi, skew, hedge_frac
        self.order_bonus, self.smart_extra, self.dumb_extra = order_bonus, smart_extra, dumb_extra
        self.respect_limits, self.side_income, self.seed, self.base_cap = respect_limits, tuple(side_income), seed, base_cap
        self.scale = scale or rival_scale("abs")
        self.types = CUSTOMER_TYPES

    def _u(self, oid):
        return zlib.crc32(f"{self.seed}-{oid}".encode()) / 4294967296.0

    def quote(self, orders, market, portfolio):
        prices, pos, prods = market["prices"], portfolio["positions"], market["products"]
        out = {}
        for o in orders:
            pid, qty, buy = o["product_id"], float(o["quantity"]), o["side"] == "BUY"
            sc = self.scale[pid]
            held = pos.get(pid, 0.0)
            if self.respect_limits:
                pr = prods[pid]
                after = held - qty if buy else held + qty
                if after > pr["interval_max_long"] or after < -pr["interval_max_short"]:
                    out[o["order_id"]] = None
                    continue
            if self.ref == "exchange":
                base = prices[pid]
            else:
                base = formula_fair(prices, pid)
                if self.base_cap is not None:
                    cap = self.base_cap * sc
                    base = min(prices[pid] + cap, max(prices[pid] - cap, base))
            e = (self.lo + (self.hi - self.lo) * self._u(o["order_id"])) * sc
            kind = self.types.get(o["customer_id"])
            if kind == "smart":
                e += self.smart_extra * sc
            elif kind == "dumb":
                e += self.dumb_extra * sc
            if self.order_bonus:
                e -= self.order_bonus * sc / max(1.0, qty)
            shift = self.skew * sc * held / prods[pid]["max_long"] if self.skew else 0.0
            px = base + e - shift if buy else base - e - shift
            out[o["order_id"]] = None if px <= 0 else round(px, 2)
        return out

    def hedge(self, market, portfolio):
        if self.hedge_frac is None:
            return []
        closing = market.get("closing")
        trades = []
        for pid, p in portfolio["positions"].items():
            if not p:
                continue
            pr = market["products"][pid]
            lim = self.hedge_frac * (pr["max_long"] if closing else pr["interval_max_long"])
            if abs(p) > lim:
                q = float(int(abs(p) - lim))
                if q:
                    trades.append((pid, "SELL" if p > 0 else "BUY", q))
        return trades


# ----------------------------------------------------------------------------------------------
# Engine
# ----------------------------------------------------------------------------------------------
class R4Engine(R2Engine):
    pass


def _window_start(seed, intervals, split="holdout"):
    """Start row of the seed's replay window, always inside the split (rows are never taken from train/dev unless asked)."""
    lo, hi = SPLITS[split]
    n = TICKS * intervals + FINAL_TICKS + 3
    span = max(1, hi + 1 - lo - n + 1)
    return lo + ((seed * 97) % span) // TICKS * TICKS


# ----------------------------------------------------------------------------------------------
# Session
# ----------------------------------------------------------------------------------------------
def run_session(bots, seed=1, source="synth", start_row=None, intervals=INTERVALS, rfqs=N_RFQ, customers="default",
                limit_mode="abs", limit_offset=LIMIT_OFFSET, time_limit=1.0, vol_mult=1.0, gap_mult=1.0, detail=True, rand="draw", split="holdout"):
    """Run one session. bots: list of (label, path_or_class, params); they become dealer_1, dealer_2, ...
    A class that subclasses RivalDealer is a rival (quotes once per interval, no per-fill stats unless detail='all').
    customers: a name from CUSTOMERS or SynthCustomers kwargs (synth only; replay uses the history's own RFQs), or a ready
    customer model (an object with generate(); for tests). rand: "draw" (uniform, once per session) or "mean" (organiser-demo
    comparison: the demo's rules file has rand() replaced by its mean).
    Returns {"dealers": {label: stats}, "meta": {...}}."""
    ready = hasattr(customers, "generate")
    ckw = {} if ready else dict(CUSTOMERS[customers]) if isinstance(customers, str) else dict(customers)
    if source == "replay":
        start = _window_start(seed, intervals, split) if start_row is None else start_row
        pm = ReplayPrices(seed, start, intervals, rand, split)
        cust = customers if ready else HistoryCustomers(pm.start, limit_mode, limit_offset)
    else:
        pm = SynthPrices(seed, intervals, vol_mult, gap_mult, rand)
        cust = customers if ready else SynthCustomers(pm, seed=seed, count=rfqs, limit_mode=limit_mode,
                                                      limit_offset=limit_offset, **ckw)
    first = pm._row(0)
    config = HostConfig(products=make_products(first), price_model=pm, customer_model=cust,
                        interval_seconds=5.0, price_ticks_per_interval=TICKS, final_hedge_seconds=2.0,
                        seed=seed, customer_fills_respect_limits=False, reject_breaching_trades=True)
    eng = R4Engine(config, MemoryStore())
    prod_dicts = {k: asdict(p) for k, p in eng.products.items()}
    rscale = rival_scale(limit_mode)

    slots = []
    for i, (label, src, prm) in enumerate(bots, 1):
        cls = load_dealer_class(src) if isinstance(src, (str, Path)) else src
        name = f"dealer_{i}"
        eng.register(name)
        rival = isinstance(cls, type) and issubclass(cls, RivalDealer)
        try:
            bot = cls(**{**(prm or {}), **({"scale": rscale} if rival else {})})
        except Exception as exc:  # noqa: BLE001
            slot = _Slot(name, None, label)
            slot.stopped = f"constructor: {exc!r}"
            slot.rival, slot.detail = rival, not rival
            slots.append(slot)
            continue
        slot = _Slot(name, bot, label)
        slot.rival = rival
        slot.detail = detail == "all" or not rival
        slots.append(slot)

    tick_prices = {eng.price_version: eng.prices}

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

    def set_quotes(slot, q):
        if not q or slot.stopped:
            return
        if not isinstance(q, dict):
            slot.stopped = "quote() did not return a dict"
            eng.withdraw(slot.name)
            return
        for oid, price in q.items():
            try:
                eng.set_quote(slot.name, str(oid), None if price is None else float(price))
            except (Reject, TypeError, ValueError) as exc:
                code = getattr(exc, "code", "INVALID")
                slot.rejects[code] = slot.rejects.get(code, 0) + 1

    def do_quote(slot, mkt, pf=None):
        if not mkt["active_orders"]:
            return
        set_quotes(slot, call(slot, "quote", mkt["active_orders"], mkt, pf or eng.portfolio(slot.name)))

    def exec_trades(slot, items):
        for item in items:
            try:
                eng.trade(slot.name, item, f"a{eng.price_version}")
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
        exec_trades(slot, items)

    def pre_call(slot, fn, *args):
        if slot.bot is None or slot.stopped or not hasattr(slot.bot, fn):
            return
        actions = []
        call(slot, fn, *args, Exchange(actions))
        trades = [{"product_id": a["product_id"], "side": a["side"], "quantity": a["quantity"]}
                  for a in actions if a.get("type") == "trade"]
        if trades and not slot.stopped:
            exec_trades(slot, trades)

    pending = {s.name: ([], []) for s in slots}
    pre_fill = {}
    for iv in range(1, intervals + 1):
        mkt = market()
        for s in slots:
            if not s.rival:
                pre_call(s, "on_market", mkt, eng.portfolio(s.name))
        for s in slots:
            if not s.rival:
                do_quote(s, mkt, pre_fill.get(s.name))
        for s in slots:
            fills, results = pending[s.name]
            if not s.rival:
                for f in fills:
                    pre_call(s, "on_fill", f, eng.portfolio(s.name))
                for r in results:
                    call(s, "on_customer_result", r)
            do_hedge(s, mkt)
        for k in range(TICKS - 1):
            eng.tick()
            tick_prices[eng.price_version] = eng.prices
            mkt = market()
            for s in slots:
                if not s.rival:
                    do_quote(s, mkt)
                    do_hedge(s, mkt)
        for s in slots:                                   # rivals: one quote per interval, on the final pre-match prices
            if s.rival:
                do_quote(s, mkt)
        pre_fill = {s.name: eng.portfolio(s.name) for s in slots if not s.rival}
        events = eng.advance(final=(iv == intervals))
        tick_prices[eng.price_version] = eng.prices
        pending = {s.name: ([], []) for s in slots}
        for target, ev in events:
            if ev.get("type") == "fill" and ev["dealer_id"] in pending:
                pending[ev["dealer_id"]][0].append(ev)
            elif ev.get("type") == "customer_results":
                for s in slots:
                    if not s.rival:
                        for r in ev["results"]:
                            pending[s.name][1].append({**r, "traded": r["winner"] == s.name})
    mkt = market()
    for s in slots:
        fills, results = pending[s.name]
        if not s.rival:
            for f in fills:
                pre_call(s, "on_fill", f, eng.portfolio(s.name))
            for r in results:
                call(s, "on_customer_result", r)
        do_hedge(s, mkt)
    for _ in range(FINAL_TICKS):
        eng.tick()
        tick_prices[eng.price_version] = eng.prices
        mkt = market()
        for s in slots:
            do_hedge(s, mkt)
    eng.finish()

    settle_px = dict(eng.prices)
    cust_of = getattr(cust, "cust_of", {})
    out = {}
    detail_names = {s.name for s in slots if s.detail}
    stats = {}
    for s in slots:
        pf = eng.portfolio(s.name)
        st = {"pnl": pf["pnl"], "fees": pf["fees_paid"], "penalties": pf["penalties_paid"],
              "cust_notional": pf["customer_notional"], "cust_trades": pf["customer_trades"],
              "exch_trades": pf["exchange_trades"], "stopped": s.stopped, "slow": s.slow,
              "max_call_ms": round(s.max_call * 1000, 2), "rejects": dict(s.rejects), "final_pos": pf["positions"],
              "rival": s.rival}
        if s.rival:
            m, sd = getattr(s.bot, "side_income", (0.0, 0.0)) if s.bot is not None else (0.0, 0.0)
            st["extra"] = random.Random(f"{seed}-{s.label}-extra").gauss(m, sd) if (m or sd) else 0.0
        else:
            st["extra"] = 0.0
        if s.name in detail_names:
            st.update({"cust_units": 0.0, "edge_fair": 0.0, "exch_units": 0.0, "exch_pnl": 0.0,
                       "by_type": {k: {"trades": 0, "units": 0.0, "edge": 0.0, "held": 0.0} for k in ("smart", "dumb", "normal")},
                       "pen_interval": 0.0, "pen_end": 0.0})
        stats[s.name] = st
    for t in eng.trades:
        st = stats[t["dealer_id"]]
        if t["dealer_id"] not in detail_names:
            continue
        k = t["product_id"]
        sgn = 1 if t["side"] == "BUY" else -1
        if t["counterparty"] == "customer":
            fair = formula_fair(tick_prices[t["price_version"]], k)
            e = -sgn * t["quantity"] * (t["price"] - fair)
            held = sgn * t["quantity"] * (settle_px[k] - t["price"])
            kind = CUSTOMER_TYPES.get(cust_of.get(t["order_id"]) or t.get("customer_id"), "normal")
            bt = st["by_type"][kind]
            bt["trades"] += 1; bt["units"] += t["quantity"]; bt["edge"] += e; bt["held"] += held
            st["cust_units"] += t["quantity"]
            st["edge_fair"] += e
        else:
            st["exch_units"] += t["quantity"]
            st["exch_pnl"] += sgn * t["quantity"] * (settle_px[k] - t["price"]) - t["fee"]
    for name, cp, iv_id, k, units, charge in eng.penalty_log:
        if name in detail_names:
            stats[name]["pen_interval" if cp == "interval" else "pen_end"] += charge
    for s in slots:
        st = stats[s.name]
        if s.name in detail_names:
            st["inventory"] = st["pnl"] - st["edge_fair"] - st["exch_pnl"] + st["penalties"]
        out[s.label] = st
    return {"dealers": out, "meta": {"seed": seed, "source": source, "customers": customers if not ready else "custom", "limit_mode": limit_mode,
                                     "intervals": intervals, "settle": settle_px}}

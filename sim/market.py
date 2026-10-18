"""Price model and exchange for the simulator, plugged into the kit's own matching engine.

SimPrices    implements the rfq.models PriceModel protocol over a World path, plus impact offsets.
ImpactEngine subclasses rfq.engine.Engine: exchange trades pay a half-spread and a size-dependent
             cost (walking a linear order book), and move the price (permanent + decaying
             temporary impact) for the traded product and every formula product built on it.
             With zero spread/impact it is exactly the kit's Engine.
Matching, limits, penalties, fees and settlement are the kit's code, unchanged.
"""
import math

import numpy as np

from rfq.engine import Engine, Reject, positive
from sim.world import PUBLISHED


class SimPrices:
    """Replays a World path (exogenous prices) and adds the impact of dealers' exchange trades."""

    def __init__(self, world, T, path_seed):
        self.world = world
        self.T = T
        out = world.path(T, path_seed)
        self.P = out["prices"]
        self.regime = out["regime"]
        self.breaks = out["breaks"]
        self.ids = world.ids
        n = len(self.ids)
        # impact propagation: exchange price impact = M @ offsets (formula products inherit their
        # components' impact through the formula, plus their own)
        M = np.eye(n)
        for p in world.products:
            if p.rule is not None:
                j = world.index[p.pid]
                for r, w in p.rule.items():
                    if r != "CONSTANT":
                        M[j] += w * M[world.index[r]]
        self.M = M
        self.current_index = 0
        # per-update absolute move std of each product along this path (scale for customers/impact)
        d = np.diff(self.P, axis=0)
        self.sigma = np.maximum(d.std(axis=0), 1e-6) if len(d) > 1 else np.full(n, 1e-3)

    def _prices(self, state):
        i = state["i"]
        offs = self.M @ (state["perm"] + state["temp"])
        px = np.maximum(self.P[i] + offs, 1e-4)
        return {pid: float(round(px[k], 4)) for k, pid in enumerate(self.ids)}

    def initialise(self, products, rng):
        n = len(self.ids)
        state = {"i": 0, "perm": np.zeros(n), "temp": np.zeros(n), "decay": 1.0}
        self.current_index = 0
        return state, self._prices(state)

    def step(self, state, dt_seconds, rng):
        state["i"] = min(state["i"] + 1, self.T - 1)
        state["temp"] = state["temp"] * state.get("decay", 1.0)
        self.current_index = state["i"]
        return state, self._prices(state)

    def settle(self, state):
        last = self._prices(state)
        return self.world.settle(last)

    def regime_at(self, i):
        return int(self.regime[min(max(i, 0), self.T - 1)])


class ImpactEngine(Engine):
    """Kit Engine + bid/ask spread, depth-dependent cost and price impact on exchange trades."""

    def __init__(self, config, store, world, prices_model):
        super().__init__(config, store)
        self.world = world
        self.pm = prices_model
        c = world.cfg
        n = len(world.ids)
        sig = prices_model.sigma
        lim = np.array([max(world.products[k].spec["max_long"], 1.0) for k in range(n)])
        self.half_spread = c.half_spread_vol * sig                          # price units
        self.lam = c.impact_vol_per_limit * sig / lim                       # price per unit traded
        self.theta = c.impact_permanent
        decay = 0.5 ** (1.0 / max(c.impact_halflife, 1e-9))
        self.price_state["decay"] = decay
        self.publish_book = c.publish_book
        self.impact_cost = {}                                               # dealer -> cost vs mid
        self.liq_mult = np.asarray(c.regime_liquidity)

    def _liq(self):
        return float(self.liq_mult[self.pm.regime_at(self.price_state["i"])])

    def trade(self, name, item, action_id):
        if not isinstance(item, dict):
            raise Reject("INVALID", "trade must be an object")
        key, side = item.get("product_id"), item.get("side")
        if not isinstance(key, str) or key not in self.products or side not in ("BUY", "SELL"):
            raise Reject("INVALID", "unknown product or side")
        p = self.products[key]
        if not p.tradable_against_exchange:
            raise Reject("NOT_TRADABLE", "direct exchange trading disabled")
        quantity = positive(item.get("quantity"), "quantity")
        from rfq.engine import increment_ok
        if not increment_ok(quantity, p.lot_size):
            raise Reject("BAD_LOT", "quantity violates lot size")
        if self.config.reject_breaching_trades and self.worsens_breach(
                name, key, quantity if side == "BUY" else -quantity):
            raise Reject("POSITION_LIMIT", "trade would take the position further beyond its limit")
        k = self.world.index[key]
        mid = self.prices[key]
        liq = self._liq()
        sgn = 1.0 if side == "BUY" else -1.0
        hs = self.half_spread[k] / liq
        lam = self.lam[k] / liq
        price = mid + sgn * (hs + 0.5 * lam * quantity)
        price = max(round(price, 4), 1e-4)
        if item.get("limit_price") is not None:
            limit = positive(item["limit_price"], "limit price")
            if price > limit if side == "BUY" else price < limit:
                raise Reject("LIMIT", "execution price is outside the limit price")
        fill = self.fill(name, key, side, quantity, price, "exchange", action_id=action_id)
        self.impact_cost[name] = self.impact_cost.get(name, 0.0) + abs(price - mid) * quantity * p.multiplier
        if lam > 0:
            move = sgn * lam * quantity
            self.price_state["perm"][k] += self.theta * move
            self.price_state["temp"][k] += (1 - self.theta) * move
            self.prices = self.pm._prices(self.price_state)
        return fill

    def market(self):
        m = super().market()
        if self.publish_book:
            liq = self._liq()
            m["book"] = {pid: {"half_spread": float(self.half_spread[k] / liq),
                               "impact_per_unit": float(self.lam[k] / liq)}
                         for k, pid in enumerate(self.world.ids)}
        return m

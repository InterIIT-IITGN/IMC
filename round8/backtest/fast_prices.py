"""The kit's ReplayPrices with incremental re-pricing after exchange trades, as the live Rounds 6-9 price model does.

Why. rfq/engine.py calls `model.move_price(state, key, factor, half_life=..., prices=current)` when the model has a `reprice`
attribute ("incremental re-pricing (live Rounds 6-9 price model)"). The kit's ReplayPrices has none, so after every exchange
trade it recomputes all 300 prices from every outstanding impact (`row()` -> `outstanding_impacts` over all products). In a
23-bot session with ~13 book traders that kept the demo exchange at 98-99 % of a core for the whole session
(round8/results/bt_v1, profile: ~100 of 213 s in models.py:224/228/331/335), so every bot saw 200-1,600 ms of latency. The
live exchange does not pay that cost; this model removes it.

Exactness. A trade on `key` changes only key's own outstanding impact, so only key and (when key is a LAST_PRICE product)
the formula products exposed to it can change, through `damping`. Those are recomputed with the parent's own `unimpacted()`
and the same clipped outstanding impacts, every other price is carried over: the result equals the parent's `row()` value for
value (test_fast_prices.py checks equality on random trade/tick/event sequences). Ticks, events, settlement and reference
prices use the parent's code unchanged.
"""
import math

from rfq.models import LAST_PRICE, ReplayPrices, add_impact


class FastReplayPrices(ReplayPrices):
    reprice = True

    def _deps(self):
        if not hasattr(self, "_dependents"):
            dep = {}
            for k, legs in self.exposures.items():
                if self.settlements[k] != LAST_PRICE:
                    for b in legs:
                        dep.setdefault(b, []).append(k)
            self._dependents = dep
        return self._dependents

    def _own(self, state, keys):
        """Clipped outstanding log impact of the given products only (outstanding_impacts restricted to keys)."""
        own = {}
        impacts = state["impacts"]
        for k in keys:
            entries = impacts.get(k)
            if entries is None:
                continue
            total = sum(a for a, _ in entries)
            cap = self.caps.get(k)
            own[k] = total if cap is None else max(-cap, min(cap, total))
        return own

    def _needed(self, keys):
        need = set(keys)
        for k in keys:
            if self.settlements[k] != LAST_PRICE:
                need.update(self.exposures[k])
        return need

    def impact_position(self, state, key):
        state = self.overlay(state)
        own = self._own(state, self._needed([key]))
        return own.get(key, 0.0), self.unimpacted(state, key, own), self.caps.get(key)

    def move_price(self, state, key, factor, half_life=None, prices=None):
        new = self.overlay(state)
        new["impacts"] = add_impact(new["impacts"], key, math.log(factor),
                                    math.inf if half_life is None else float(half_life), self.caps.get(key))
        if prices is None:
            return new, self.row(new)
        affected = [key] + (self._deps().get(key, []) if self.settlements[key] == LAST_PRICE else [])
        own = self._own(new, self._needed(affected))
        out = dict(prices)
        for k in affected:
            out[k] = self.unimpacted(new, k, own) * math.exp(own.get(k, 0.0))
        return new, out

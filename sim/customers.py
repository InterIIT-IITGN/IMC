"""Customer models: who sends RFQs, for what, how much, and how far from the price they will trade.

Types (mix is configurable; labels are kept for evaluation, never shown to bots):
  liquidity  random side (with optional order-flow persistence), ordinary sizes and limits
  informed   knows the impact-free price `horizon` updates ahead; trades only when the move is
             large, on the right side, with larger size and wider limits (it can afford to pay)
  momentum   trades in the direction of the recent move (herding / trend-following flow)

Hidden limits ("max distance from the exchange price at matching"):
  abs   U(lo, hi) in price units                       (the demo: 0.03-0.30)
  rel   U(lo, hi) * price                              (the PDF's "0.158*X" example reads this way)
  vol   U(lo, hi) * per-update price-move std          (scale-free across products)
Sizes: a fixed set of quantities (demo 2/4/10) or a notional target scaled per product.
Customer ids: "index" (demo: customer-i by RFQ position), "persistent" (a stable population where
informed customers keep their ids, so identity is learnable), or "random".
"""
from dataclasses import asdict, dataclass

import numpy as np

from rfq.models import CustomerOrder


@dataclass
class CustomerConfig:
    rfqs: float = 3                       # mean RFQs per interval
    rfq_dist: str = "fixed"               # fixed | poisson
    product_zipf: float = 0.0             # 0 = uniform product choice; >0 = popularity skew
    sizes: tuple = (2, 4, 10)             # used when size_mode == "choices"
    size_mode: str = "choices"            # choices | notional
    notional: tuple = (200.0, 2000.0)     # log-uniform target notional when size_mode == "notional"
    limit_mode: str = "abs"
    limit: tuple = (0.03, 0.30)
    mix_informed: float = 0.0
    mix_momentum: float = 0.0
    flow_persistence: float = 0.0         # P(liquidity customer repeats the previous side on a product)
    informed_horizon: tuple = (10, 30)    # updates ahead the informed customer can see
    informed_threshold: float = 1.0       # trade only if |move| > threshold * sigma * sqrt(horizon)
    informed_limit_share: float = 0.5     # will pay up to this share of the expected move
    informed_size_mult: float = 2.0
    momentum_lookback: int = 10
    id_mode: str = "index"
    n_liquidity_ids: int = 40
    n_informed_ids: int = 4


class SimCustomers:
    def __init__(self, world, prices_model, cfg: CustomerConfig, seed=0):
        self.world, self.pm, self.cfg = world, prices_model, cfg
        self.rng = np.random.default_rng([seed, 11])
        self.ids = world.ids
        n = len(self.ids)
        if cfg.product_zipf > 0:
            ranks = self.rng.permutation(n) + 1
            w = 1.0 / ranks ** cfg.product_zipf
        else:
            w = np.ones(n)
        self.weights = w / w.sum()
        self.labels = {}                 # order_id -> type
        self.last_side = {}
        self.specs = {p.pid: p.spec for p in world.products}

    def _limit(self, k, price, scale=1.0):
        lo, hi = self.cfg.limit
        u = self.rng.uniform(lo, hi) * scale
        if self.cfg.limit_mode == "rel":
            return float(u * price)
        if self.cfg.limit_mode == "vol":
            return float(u * self.pm.sigma[k])
        return float(u)

    def _qty(self, pid, price, mult=1.0):
        lot = self.specs[pid]["lot_size"]
        if self.cfg.size_mode == "notional":
            lo, hi = self.cfg.notional
            q = np.exp(self.rng.uniform(np.log(lo), np.log(hi))) * mult / (price * self.specs[pid]["multiplier"])
        else:
            q = float(self.rng.choice(self.cfg.sizes)) * mult
        return float(lot * max(1, round(q / lot)))

    def generate(self, interval_id, market, state, rng):
        c = self.cfg
        prices = market["prices"]
        i = self.pm.current_index
        P = self.pm.P
        n_orders = int(self.rng.poisson(c.rfqs)) if c.rfq_dist == "poisson" else int(c.rfqs)
        orders = []
        for j in range(n_orders):
            u = self.rng.random()
            kind = "informed" if u < c.mix_informed else "momentum" if u < c.mix_informed + c.mix_momentum else "liquidity"
            k = int(self.rng.choice(len(self.ids), p=self.weights))
            pid = self.ids[k]
            px = prices[pid]
            side, limit, qty = None, None, None
            if kind == "informed":
                h = int(self.rng.integers(c.informed_horizon[0], c.informed_horizon[1] + 1))
                # informed customers pick, among a few products, the one with the biggest coming move
                cand = self.rng.choice(len(self.ids), size=min(5, len(self.ids)), replace=False, p=self.weights)
                fut = min(i + h, self.pm.T - 1)
                moves = (P[fut, cand] - P[i, cand]) / (self.pm.sigma[cand] * np.sqrt(max(h, 1)))
                best = int(np.argmax(np.abs(moves)))
                if abs(moves[best]) > c.informed_threshold:
                    k = int(cand[best])
                    pid = self.ids[k]
                    px = prices[pid]
                    move = float(P[fut, k] - P[i, k])
                    side = "BUY" if move > 0 else "SELL"
                    limit = max(self._limit(k, px), c.informed_limit_share * abs(move))
                    qty = self._qty(pid, px, c.informed_size_mult)
                else:
                    kind = "liquidity"
            if kind == "momentum":
                lb = min(c.momentum_lookback, i)
                move = float(P[i, k] - P[i - lb, k]) if lb > 0 else 0.0
                side = "BUY" if move > 0 else "SELL" if move < 0 else str(self.rng.choice(["BUY", "SELL"]))
            if side is None:
                prev = self.last_side.get(pid)
                if prev is not None and self.rng.random() < c.flow_persistence:
                    side = prev
                else:
                    side = str(self.rng.choice(["BUY", "SELL"]))
            self.last_side[pid] = side
            if limit is None:
                limit = self._limit(k, px)
            if qty is None:
                qty = self._qty(pid, px)
            if c.id_mode == "persistent":
                cid = (f"customer-I{self.rng.integers(c.n_informed_ids)}" if kind == "informed"
                       else f"customer-{self.rng.integers(c.n_liquidity_ids)}")
            elif c.id_mode == "random":
                cid = f"customer-{self.rng.integers(10 ** 9)}"
            else:
                cid = f"customer-{j + 1}"
            oid = f"r{interval_id}-{j + 1}"
            self.labels[oid] = kind
            orders.append(CustomerOrder(order_id=oid, customer_id=cid, product_id=pid, side=side,
                                        quantity=qty, expires_interval=interval_id,
                                        limit_offset=max(float(limit), 0.0)))
        return state, orders

    def describe(self):
        return asdict(self.cfg)

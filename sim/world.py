"""Scenario world: the product universe, its relationships and regimes, and exogenous price paths.

A *world* is what an organiser round fixes: the product list, how products relate, every model
parameter, the product specifications and the published settlement rules.  A *path* is one random
realisation of that model (a released history, or one evaluation session).  Same world + different
path seed = "same model, different random path", as in the problem statement.

Price building blocks (all prices positive; per-update = one 0.5 s price version):

  free         factor-driven random walk in log price (sector factors + idiosyncratic noise)
  meanrev      log price mean-reverts to a fixed level (a "stable" product with a known fair value)
  jumpy        random walk with Poisson jumps (fat tails)
  coint        P = a + b * leader + s,  s ~ AR(1)           (unpublished, mean-reverting spread)
  leadlag      returns follow the leader's returns L updates later with weight rho   (unpublished)
  cross        P = c * A / B * exp(u)  (FX-cross-like nonlinear relationship)       (unpublished)
  power        P = c * A^gamma * exp(u)  (nonlinear)                                (unpublished)
  multiple     published: P_settle = k * A (+ c); exchange price = formula + AR(1) gap
  basket       published: P_settle = sum w_i X_i (+ c); exchange price = formula + gap (+ premium)

Regimes (optional, Markov per path): calm / volatile / crisis scale volatility, push correlations up
and thin liquidity.  Relationship breaks (optional, per path): at a random time a coint relation
jumps its level and slope, a lead-lag relation dies, or a basket gap stops mean-reverting.
"""
import json
import math
from dataclasses import asdict, dataclass, field

import numpy as np

FREE, MEANREV, JUMPY, COINT, LEADLAG, CROSS, POWER, MULTIPLE, BASKET = (
    "free", "meanrev", "jumpy", "coint", "leadlag", "cross", "power", "multiple", "basket")
PUBLISHED = (MULTIPLE, BASKET)


@dataclass
class ScenarioConfig:
    name: str = "custom"
    seed: int = 0                          # structure seed (product universe and parameters)
    # ---- universe (counts of each product type)
    n_free: int = 2
    n_meanrev: int = 0
    n_jumpy: int = 0
    n_coint: int = 0
    n_leadlag: int = 0
    n_cross: int = 0
    n_power: int = 0
    n_multiple: int = 1
    n_basket: int = 0
    basket_size: tuple = (2, 4)            # components per basket
    multiple_k_choices: tuple = (0.5, 2.0, 3.0, 4.0)
    multiple_const_prob: float = 0.33
    nested_basket_prob: float = 0.0        # a basket may contain an earlier formula product
    group_size: int = 8                    # free products per sector (one factor per sector + market)
    # ---- dynamics, per 0.5 s update
    price_range: tuple = (50.0, 250.0)
    rel_vol: tuple = (0.0025, 0.0040)      # relative per-update vol (log-uniform across products)
    market_share: tuple = (0.0, 0.0)       # variance share from the common market factor
    sector_share: tuple = (0.0, 0.0)       # variance share from the sector factor
    beta_drift: float = 0.0                # random-walk sd of factor shares per update (changing corr)
    gap_sd_rel: tuple = (0.0004, 0.0006)   # stationary sd of formula gap / formula value
    gap_phi: tuple = (0.92, 0.96)
    gap_premium_rel: tuple = (0.0, 0.0)    # mean basket premium / value (range; sign random)
    meanrev_halflife: tuple = (30, 200)
    jump_rate: float = 0.004
    jump_rel: tuple = (0.01, 0.03)
    coint_halflife: tuple = (8, 60)
    coint_sd_rel: tuple = (0.0015, 0.004)
    coint_slope: tuple = (0.5, 2.0)
    lag_updates: tuple = (1, 3)
    lag_rho: tuple = (0.4, 0.8)
    nonlin_noise_rel: tuple = (0.001, 0.003)   # OU noise around cross/power relationships
    nonlin_halflife: tuple = (5, 30)
    power_gamma: tuple = (0.5, 1.8)
    # ---- regimes and breaks (per path)
    regimes: bool = False
    regime_switch_prob: float = 0.004      # per update
    regime_vol: tuple = (1.0, 1.8, 3.0)    # calm, volatile, crisis
    regime_corr: tuple = (0.0, 0.15, 0.4)  # added variance share of the market factor
    regime_liquidity: tuple = (1.0, 0.6, 0.25)
    regime_start: tuple = (0.75, 0.2, 0.05)
    break_prob: float = 0.0                # per relationship, per path
    # ---- product specifications
    tick_size: float = 0.01
    lot_choices: tuple = (1,)
    multiplier_choices: tuple = (1.0,)
    limit_notional: float = 5000.0         # position limit ~ this / price (demo: 50 A at 100)
    penalty_rel: float = 0.01              # breach penalty per unit / price (demo: 1.0 at 100)
    fee_unit_rel: float = 1e-4             # fee per unit / price (demo: 0.01 at 100)
    fee_rate: float = 0.0                  # fee as a fraction of notional
    untradable_prob: float = 0.0           # a formula product may not be exchange-tradable
    # ---- exchange liquidity (used by sim.market.ImpactEngine; zeros = demo: fill at the price)
    half_spread_vol: float = 0.0           # half-spread in units of per-update vol
    impact_vol_per_limit: float = 0.0      # price impact (vol units) of trading one full limit
    impact_permanent: float = 0.5          # permanent share of impact
    impact_halflife: float = 4.0           # updates for the temporary part to halve
    publish_book: bool = False             # add market["book"] (half spread, depth) for bots

    def to_json(self):
        return json.dumps(asdict(self), indent=1)


def _lu(rng, lo, hi):
    """log-uniform draw."""
    if lo == hi:
        return float(lo)
    return float(math.exp(rng.uniform(math.log(lo), math.log(hi))))


def _u(rng, rng_pair):
    lo, hi = rng_pair
    return float(lo if lo == hi else rng.uniform(lo, hi))


def _phi_from_halflife(h):
    return float(0.5 ** (1.0 / max(h, 1e-9)))


@dataclass
class ProductDef:
    pid: str
    kind: str
    p0: float
    vol: float                    # relative per-update vol (for log processes) / scale
    params: dict = field(default_factory=dict)
    sector: int = -1
    rule: dict = None             # published settlement rule {ref: weight, "CONSTANT": c}
    spec: dict = field(default_factory=dict)


class World:
    """Build the structure once (from config.seed); generate any number of paths."""

    def __init__(self, config: ScenarioConfig):
        self.cfg = c = config
        rng = np.random.default_rng(c.seed)
        self.products = []
        names = iter(f"P{i:03d}" for i in range(10000))
        # ---- free products in sectors
        n_sectors = max(1, math.ceil(c.n_free / max(c.group_size, 1))) if c.n_free else 0
        self.n_sectors = n_sectors
        for i in range(c.n_free):
            self.products.append(ProductDef(next(names), FREE, _lu(rng, *c.price_range), _lu(rng, *c.rel_vol),
                                            {"m_share": _u(rng, c.market_share), "s_share": _u(rng, c.sector_share)},
                                            sector=i // max(c.group_size, 1)))
        for _ in range(c.n_meanrev):
            p0 = _lu(rng, *c.price_range)
            self.products.append(ProductDef(next(names), MEANREV, p0, _lu(rng, *c.rel_vol) * 0.6,
                                            {"level": p0, "phi": _phi_from_halflife(_u(rng, c.meanrev_halflife))}))
        for _ in range(c.n_jumpy):
            self.products.append(ProductDef(next(names), JUMPY, _lu(rng, *c.price_range), _lu(rng, *c.rel_vol),
                                            {"rate": c.jump_rate, "jump": _u(rng, c.jump_rel)}))
        leaders = [p for p in self.products if p.kind in (FREE, MEANREV, JUMPY)]
        if not leaders and (c.n_coint or c.n_leadlag or c.n_cross or c.n_power or c.n_multiple or c.n_basket):
            leaders = [ProductDef(next(names), FREE, _lu(rng, *c.price_range), _lu(rng, *c.rel_vol),
                                  {"m_share": 0.0, "s_share": 0.0}, sector=0)]
            self.products += leaders
        pick = lambda k=1: list(rng.choice(len(leaders), size=k, replace=False))
        # ---- unpublished statistical relationships
        for _ in range(c.n_coint):
            L = leaders[pick()[0]]
            b = _u(rng, c.coint_slope)
            target = _lu(rng, *c.price_range)
            a = target - b * L.p0
            if a < -0.5 * b * L.p0:                 # keep the level comfortably positive
                a = 0.2 * target
            self.products.append(ProductDef(next(names), COINT, a + b * L.p0, 0.0,
                                            {"leader": L.pid, "a": a, "b": b,
                                             "phi": _phi_from_halflife(_u(rng, c.coint_halflife)),
                                             "sd": _u(rng, c.coint_sd_rel) * (a + b * L.p0)}))
        for _ in range(c.n_leadlag):
            L = leaders[pick()[0]]
            self.products.append(ProductDef(next(names), LEADLAG, _lu(rng, *c.price_range), _lu(rng, *c.rel_vol),
                                            {"leader": L.pid, "lag": int(rng.integers(c.lag_updates[0], c.lag_updates[1] + 1)),
                                             "rho": _u(rng, c.lag_rho)}))
        for _ in range(c.n_cross):
            if len(leaders) < 2:
                break
            ia, ib = pick(2)
            A, B = leaders[ia], leaders[ib]
            target = _lu(rng, *c.price_range)
            self.products.append(ProductDef(next(names), CROSS, target, 0.0,
                                            {"a": A.pid, "b": B.pid, "c": target * B.p0 / A.p0,
                                             "phi": _phi_from_halflife(_u(rng, c.nonlin_halflife)),
                                             "sd": _u(rng, c.nonlin_noise_rel)}))
        for _ in range(c.n_power):
            A = leaders[pick()[0]]
            g = _u(rng, c.power_gamma)
            if abs(g - 1) < 0.2:
                g = 1.25 if g >= 1 else 0.75
            target = _lu(rng, *c.price_range)
            self.products.append(ProductDef(next(names), POWER, target, 0.0,
                                            {"a": A.pid, "gamma": g, "c": target / A.p0 ** g,
                                             "phi": _phi_from_halflife(_u(rng, c.nonlin_halflife)),
                                             "sd": _u(rng, c.nonlin_noise_rel)}))
        # ---- published formula products (settle exactly at their formula)
        last_price = [p for p in self.products]          # every product above settles at LAST_PRICE
        formula_done = []
        for _ in range(c.n_multiple):
            A = last_price[int(rng.integers(len(last_price)))]
            k = float(rng.choice(c.multiple_k_choices))
            const = round(float(rng.uniform(1, 20)), 1) if rng.random() < c.multiple_const_prob else 0.0
            self._add_formula(next(names), MULTIPLE, {A.pid: k}, const, rng, formula_done)
        for _ in range(c.n_basket):
            kmin, kmax = c.basket_size
            pool = last_price + (formula_done if rng.random() < c.nested_basket_prob else [])
            k = int(rng.integers(kmin, min(kmax, len(pool)) + 1)) if len(pool) >= kmin else len(pool)
            comps = [pool[i] for i in rng.choice(len(pool), size=max(k, 1), replace=False)]
            w = {p.pid: float(rng.choice([0.5, 1.0, 1.0, 2.0, 3.0])) for p in comps}
            const = float(rng.choice([0.0, 0.0, round(rng.uniform(1, 50), 1)]))
            self._add_formula(next(names), BASKET, w, const, rng, formula_done)
        self.by_id = {p.pid: p for p in self.products}
        # ---- specs
        for p in self.products:
            lot = int(rng.choice(c.lot_choices))
            while lot > 1 and lot * p.p0 * 5 > c.limit_notional:   # big lots only on cheap products
                lot = max(1, lot // 10) if lot >= 10 else 1
            mult = float(rng.choice(c.multiplier_choices))
            limit = max(lot, lot * round(c.limit_notional / (p.p0 * mult) / lot))
            tick = c.tick_size if p.p0 < 1000 else c.tick_size * 10
            p.spec = {"tick_size": tick, "lot_size": lot, "multiplier": mult,
                      "tradable_against_exchange": not (p.kind in PUBLISHED and rng.random() < c.untradable_prob),
                      "max_long": float(limit), "max_short": float(limit),
                      "breach_penalty_per_unit": round(c.penalty_rel * p.p0 * mult, 4),
                      "fee_per_unit": round(c.fee_unit_rel * p.p0 * mult, 4), "fee_rate": c.fee_rate}
        self.ids = [p.pid for p in self.products]
        self.index = {pid: i for i, pid in enumerate(self.ids)}

    def _add_formula(self, pid, kind, weights, const, rng, done):
        c = self.cfg
        value = const + sum(w * self._p0(r, done) for r, w in weights.items())
        prem = _u(rng, c.gap_premium_rel) * value * (1 if rng.random() < 0.5 else -1)
        rule = dict(weights)
        if const:
            rule["CONSTANT"] = const
        p = ProductDef(pid, kind, value + prem, 0.0,
                       {"phi": _u(rng, c.gap_phi), "sd": _u(rng, c.gap_sd_rel) * value, "premium": prem},
                       rule=rule)
        self.products.append(p)
        done.append(p)

    def _p0(self, pid, done):
        for p in self.products:
            if p.pid == pid:
                return p.p0 - (p.params.get("premium", 0.0) if p.kind in PUBLISHED else 0.0)
        raise KeyError(pid)

    # ------------------------------------------------------------------ public structure
    def settlement_rules(self):
        """{pid: 'LAST_PRICE' | 'w*A + ...'} in the published grammar, in dependency order."""
        out = {}
        for p in self.products:
            if p.rule is None:
                out[p.pid] = "LAST_PRICE"
            else:
                terms = [f"{w:g}*{r}" for r, w in p.rule.items() if r != "CONSTANT"]
                if p.rule.get("CONSTANT"):
                    terms.append(f"{p.rule['CONSTANT']:g}")
                out[p.pid] = " + ".join(terms)
        return out

    def engine_rules(self):
        """Settlement rules as rfq.settlement.parse_settlement would return them."""
        return {p.pid: ("LAST_PRICE" if p.rule is None else dict(p.rule)) for p in self.products}

    def truth(self):
        """Hidden model facts (for checking offline estimators; never given to a bot)."""
        return {"config": asdict(self.cfg),
                "products": [{"pid": p.pid, "kind": p.kind, "p0": p.p0, "vol": p.vol, "sector": p.sector,
                              "params": p.params, "rule": p.rule, "spec": p.spec} for p in self.products]}

    # ------------------------------------------------------------------ paths
    def path(self, T, path_seed):
        """Exogenous exchange prices (T x n) plus the regime path and break times.

        Returns dict(prices=np.ndarray[T, n], regime=np.ndarray[T], breaks={pid: t}, fund=...).
        `fund` holds the impact-free LAST_PRICE fundamentals used by informed customers.
        """
        c = self.cfg
        rng = np.random.default_rng([c.seed, path_seed, 7])
        n = len(self.products)
        P = np.zeros((T, n))
        # regime path
        reg = np.zeros(T, dtype=int)
        if c.regimes:
            reg[0] = rng.choice(3, p=np.asarray(c.regime_start) / sum(c.regime_start))
            for t in range(1, T):
                reg[t] = reg[t - 1]
                if rng.random() < c.regime_switch_prob:
                    reg[t] = rng.choice([r for r in range(3) if r != reg[t - 1]])
        volm = np.asarray(c.regime_vol)[reg]
        corr_add = np.asarray(c.regime_corr)[reg]
        # breaks
        breaks = {}
        for p in self.products:
            if p.kind in (COINT, LEADLAG, BASKET, MULTIPLE, CROSS, POWER) and rng.random() < c.break_prob:
                breaks[p.pid] = int(rng.integers(T // 5, T))
        # factors
        mkt = rng.standard_normal(T)
        sec = rng.standard_normal((T, max(self.n_sectors, 1)))
        logp = {}
        rets = {}
        # first pass: free / meanrev / jumpy (vectorised over time per product)
        shares = {}
        for p in self.products:
            if p.kind not in (FREE, MEANREV, JUMPY):
                continue
            eps = rng.standard_normal(T)
            if p.kind == FREE:
                ms, ss = p.params["m_share"], p.params["s_share"]
                if c.beta_drift:
                    ms_t = np.clip(ms + np.cumsum(rng.standard_normal(T) * c.beta_drift), 0, 0.9)
                    ss_t = np.clip(ss + np.cumsum(rng.standard_normal(T) * c.beta_drift), 0, 0.9)
                else:
                    ms_t, ss_t = np.full(T, ms), np.full(T, ss)
                ms_t = np.clip(ms_t + corr_add, 0, 0.95)
                ss_t = np.minimum(ss_t, 0.95 - ms_t)
                idio = np.clip(1 - ms_t - ss_t, 0.02, 1)
                z = np.sqrt(ms_t) * mkt + np.sqrt(ss_t) * sec[:, max(p.sector, 0)] + np.sqrt(idio) * eps
                r = p.vol * volm * z
                r[0] = 0.0
                lp = math.log(p.p0) + np.cumsum(r)
            elif p.kind == MEANREV:
                lp = np.empty(T)
                lp[0] = math.log(p.p0)
                lvl, ph = math.log(p.params["level"]), p.params["phi"]
                for t in range(1, T):
                    lp[t] = lvl + ph * (lp[t - 1] - lvl) + p.vol * volm[t] * eps[t]
                r = np.diff(lp, prepend=lp[0])
            else:  # JUMPY
                jumps = (rng.random(T) < p.params["rate"]) * rng.choice([-1, 1], T) * p.params["jump"]
                r = p.vol * volm * eps + jumps
                r[0] = 0.0
                lp = math.log(p.p0) + np.cumsum(r)
            logp[p.pid] = lp
            rets[p.pid] = np.diff(lp, prepend=lp[0])
            P[:, self.index[p.pid]] = np.exp(lp)
        # dependent products, in definition order
        for p in self.products:
            j = self.index[p.pid]
            tb = breaks.get(p.pid, T + 1)
            if p.kind == COINT:
                L = P[:, self.index[p.params["leader"]]]
                s = np.zeros(T)
                ph, sd = p.params["phi"], p.params["sd"]
                e = rng.standard_normal(T)
                a = np.full(T, p.params["a"])
                b = np.full(T, p.params["b"])
                if tb < T:   # break: level jumps, slope changes, spread becomes much more persistent
                    a[tb:] += rng.choice([-1, 1]) * 4 * sd / math.sqrt(1 - ph * ph)
                    b[tb:] *= rng.uniform(0.8, 1.2)
                for t in range(1, T):
                    phit = ph if t < tb else 0.995
                    s[t] = phit * s[t - 1] + sd * math.sqrt(1 - ph * ph) * e[t]
                P[:, j] = np.maximum(a + b * L + s, 0.05 * p.p0)
            elif p.kind == LEADLAG:
                lr = rets[p.params["leader"]]
                leader = self.by_id[p.params["leader"]]
                lag, rho = p.params["lag"], p.params["rho"]
                e = rng.standard_normal(T)
                follow = np.zeros(T)
                follow[lag:] = lr[:-lag] / max(leader.vol, 1e-12)
                rho_t = np.where(np.arange(T) < tb, rho, 0.0)
                r = p.vol * (rho_t * follow + np.sqrt(1 - rho_t ** 2) * volm * e)
                r[0] = 0.0
                lp = math.log(p.p0) + np.cumsum(r)
                logp[p.pid], rets[p.pid] = lp, np.diff(lp, prepend=lp[0])
                P[:, j] = np.exp(lp)
            elif p.kind in (CROSS, POWER):
                u = np.zeros(T)
                ph, sd = p.params["phi"], p.params["sd"]
                e = rng.standard_normal(T)
                for t in range(1, T):
                    u[t] = ph * u[t - 1] + sd * math.sqrt(1 - ph * ph) * e[t]
                if p.kind == CROSS:
                    base = p.params["c"] * P[:, self.index[p.params["a"]]] / P[:, self.index[p.params["b"]]]
                else:
                    base = p.params["c"] * P[:, self.index[p.params["a"]]] ** p.params["gamma"]
                if tb < T:   # relationship break: a persistent drift away from the relation
                    u[tb:] += np.cumsum(rng.standard_normal(T - tb)) * sd * 0.5
                P[:, j] = base * np.exp(u)
                logp[p.pid] = np.log(P[:, j])
                rets[p.pid] = np.diff(logp[p.pid], prepend=logp[p.pid][0])
            elif p.kind in PUBLISHED:
                value = np.full(T, p.rule.get("CONSTANT", 0.0))
                for r, w in p.rule.items():
                    if r != "CONSTANT":
                        value = value + w * self._settle_col(P, r)
                g = np.zeros(T)
                ph, sd, prem = p.params["phi"], p.params["sd"], p.params["premium"]
                e = rng.standard_normal(T)
                g[0] = prem + sd * rng.standard_normal()
                for t in range(1, T):
                    phit = ph if t < tb else 0.999
                    g[t] = prem + phit * (g[t - 1] - prem) + sd * math.sqrt(1 - ph * ph) * volm[t] * e[t]
                P[:, j] = np.maximum(value + g, 0.05 * value)
        P = np.round(P, 4)
        return {"prices": P, "regime": reg, "breaks": breaks}

    def _settle_col(self, P, pid):
        """Settlement value series of a product (formula products use their formula, recursively)."""
        p = self.by_id[pid]
        if p.rule is None:
            return P[:, self.index[pid]]
        v = np.full(P.shape[0], p.rule.get("CONSTANT", 0.0))
        for r, w in p.rule.items():
            if r != "CONSTANT":
                v = v + w * self._settle_col(P, r)
        return v

    def settle(self, last_prices):
        """Settlement prices from the last exchange prices (LAST_PRICE or formula of settlements)."""
        out = {}
        for p in self.products:
            if p.rule is None:
                out[p.pid] = last_prices[p.pid]
        for p in self.products:
            if p.rule is not None:
                out[p.pid] = p.rule.get("CONSTANT", 0.0) + sum(w * out[r] for r, w in p.rule.items() if r != "CONSTANT")
        return out

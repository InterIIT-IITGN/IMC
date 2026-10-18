"""Tier presets: informed guesses at each round tier, from the problem statement + IMC Prosperity style.

Statement facts used (IMC_TRADING.pdf): Beginner 1-2: 2-40 products, published fixed relationships,
several independent groups, baskets, inventory management.  Moderate 3-5: 60-300 products,
probabilistic relationships to estimate, independent products, mean-reverting spreads, lead-lag,
changing correlations.  Difficult 6-9: 400-1000 products, nonlinear relationships, regime changes,
relationship breaks, market impact, stressed liquidity.  RFQs/interval: 3 in small rounds, 50+ in
large.  Later customers: liquidity-driven and information-driven.  Example limit "0.158*X above the
exchange price" -> limits may scale with the price.

Prosperity-style guesses (labelled as guesses): a "stable" product with a fixed fair value
(meanrev), a volatile jumpy product, basket premia that are not zero-mean, lead-lag pairs,
FX-cross-like nonlinear products, and identifiable informed counterparties (persistent ids).

Every preset takes `seed`: the structure (which products, which relations, parameters) is drawn
from it, so seeds give different plausible rounds of the same tier.  Tune these as real round
releases arrive (calibrate.py-style: fit the preset to the released data_round_x.csv).
"""
from dataclasses import replace

from sim.customers import CustomerConfig
from sim.world import ScenarioConfig


def demo(seed=0):
    """Matches the kit demo: A random walk (0.32/update at 100), B = 2*A with an AR(1) gap
    (phi 0.94, sd 0.10), limits 50/25, fees 0.01/0.02, 3 RFQs, limits U(0.03, 0.30)."""
    sc = ScenarioConfig(name="demo", seed=seed, n_free=1, n_multiple=1, multiple_k_choices=(2.0,),
                        multiple_const_prob=0.0, price_range=(100.0, 100.0), rel_vol=(0.0032, 0.0032),
                        gap_sd_rel=(0.0005, 0.0005), gap_phi=(0.94, 0.94), limit_notional=5000.0,
                        penalty_rel=0.01, fee_unit_rel=1e-4)
    cc = CustomerConfig(rfqs=3, sizes=(2, 4, 10), limit_mode="abs", limit=(0.03, 0.30))
    return sc, cc, {"intervals": 12, "field": "examples"}


def beginner(seed=0):
    """Round 2 guess: ~24-40 products in independent groups, multiples and (nested) baskets with
    small premia, 10-20 RFQs, notional-scaled sizes, price-relative limits; no informed flow."""
    sc = ScenarioConfig(name="beginner", seed=seed, n_free=12, n_meanrev=1, n_jumpy=1, n_multiple=6,
                        n_basket=8, basket_size=(2, 4), nested_basket_prob=0.3, group_size=4,
                        sector_share=(0.2, 0.5), market_share=(0.0, 0.1), price_range=(20.0, 300.0),
                        rel_vol=(0.002, 0.004), gap_sd_rel=(0.0003, 0.0008), gap_phi=(0.90, 0.97),
                        gap_premium_rel=(0.0, 0.0015), lot_choices=(1, 1, 1, 5), limit_notional=6000.0)
    cc = CustomerConfig(rfqs=15, rfq_dist="poisson", product_zipf=0.6, size_mode="notional",
                        notional=(150.0, 2500.0), limit_mode="rel", limit=(0.0003, 0.003))
    return sc, cc, {"intervals": 20, "field": "pro:6"}


def moderate(seed=0):
    """Rounds 3-5 guess: ~150 products; estimated relationships (cointegration, lead-lag),
    mean-reverting spreads, drifting correlations, sector factors; 50 RFQs; 10% informed,
    10% momentum customers; mild spread, no impact yet."""
    sc = ScenarioConfig(name="moderate", seed=seed, n_free=60, n_meanrev=8, n_jumpy=6, n_coint=20,
                        n_leadlag=20, n_multiple=10, n_basket=26, basket_size=(2, 6), nested_basket_prob=0.2,
                        group_size=10, market_share=(0.05, 0.25), sector_share=(0.1, 0.4), beta_drift=0.004,
                        price_range=(10.0, 500.0), rel_vol=(0.0015, 0.005), gap_sd_rel=(0.0003, 0.001),
                        gap_phi=(0.88, 0.97), gap_premium_rel=(0.0, 0.002), coint_halflife=(10, 80),
                        lag_updates=(1, 4), lag_rho=(0.3, 0.8), lot_choices=(1, 1, 5, 10),
                        multiplier_choices=(1.0, 1.0, 1.0, 10.0), limit_notional=8000.0,
                        half_spread_vol=0.1)
    cc = CustomerConfig(rfqs=50, rfq_dist="poisson", product_zipf=0.8, size_mode="notional",
                        notional=(200.0, 4000.0), limit_mode="vol", limit=(0.05, 1.2), mix_informed=0.10,
                        mix_momentum=0.10, flow_persistence=0.3, informed_horizon=(10, 30),
                        informed_threshold=1.0, id_mode="persistent")
    return sc, cc, {"intervals": 20, "field": "pro:10"}


def difficult(seed=0):
    """Rounds 6-9 guess: ~600 products; nonlinear (cross/power) relationships, regime switches
    (vol/correlation/liquidity), relationship breaks, market impact with stressed liquidity,
    20% informed customers, 80 RFQs."""
    sc = ScenarioConfig(name="difficult", seed=seed, n_free=200, n_meanrev=20, n_jumpy=30, n_coint=60,
                        n_leadlag=60, n_cross=40, n_power=40, n_multiple=50, n_basket=100, basket_size=(2, 8),
                        nested_basket_prob=0.3, group_size=20, market_share=(0.05, 0.3), sector_share=(0.1, 0.4),
                        beta_drift=0.006, price_range=(5.0, 800.0), rel_vol=(0.001, 0.006),
                        gap_sd_rel=(0.0003, 0.0015), gap_phi=(0.85, 0.98), gap_premium_rel=(0.0, 0.003),
                        regimes=True, regime_switch_prob=0.004, break_prob=0.15,
                        lot_choices=(1, 1, 5, 10, 100), multiplier_choices=(1.0, 1.0, 1.0, 10.0, 0.1),
                        limit_notional=10000.0, half_spread_vol=0.3, impact_vol_per_limit=3.0,
                        impact_permanent=0.4, impact_halflife=4.0, publish_book=True)
    cc = CustomerConfig(rfqs=80, rfq_dist="poisson", product_zipf=1.0, size_mode="notional",
                        notional=(200.0, 6000.0), limit_mode="vol", limit=(0.05, 1.5), mix_informed=0.20,
                        mix_momentum=0.10, flow_persistence=0.4, informed_horizon=(10, 40),
                        informed_threshold=0.8, informed_size_mult=3.0, id_mode="persistent")
    return sc, cc, {"intervals": 20, "field": "pro:12"}


PRESETS = {"demo": demo, "beginner": beginner, "moderate": moderate, "difficult": difficult}


def get(name, seed=0, **overrides):
    """Preset by name; overrides 'sc.<field>' / 'cc.<field>' / session keys."""
    sc, cc, sess = PRESETS[name](seed)
    scf = {k[3:]: v for k, v in overrides.items() if k.startswith("sc.")}
    ccf = {k[3:]: v for k, v in overrides.items() if k.startswith("cc.")}
    sess = {**sess, **{k: v for k, v in overrides.items() if not k.startswith(("sc.", "cc."))}}
    return replace(sc, **scf), replace(cc, **ccf), sess

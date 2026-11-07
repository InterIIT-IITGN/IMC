"""Round 6 rfq.sdk helpers, written from r6/note.md (the organisers' updated rfq/sdk.py is not in the R6 zip).

install() adds them to the local rfq.sdk module (in-process only; rfq/ on disk is not edited) so the organisers'
r6_participant.py and our bots import them as they will live.
"""
import math


def _lots(quantity, lot_size):
    return int(round(float(quantity) / float(lot_size or 1)))


def impact_fill_price(price, side, quantity, liquidity, lot_size=1):
    """Average fill of `quantity` walking the book from `price`: lot i at price*e^(+-i/k)."""
    n = _lots(quantity, lot_size)
    if n <= 0 or not liquidity:
        return float(price)
    s = 1.0 if side == "BUY" else -1.0
    a = s / float(liquidity)
    # mean of e^(a i), i = 1..n  (geometric series)
    if abs(a) < 1e-15:
        return float(price)
    total = math.exp(a) * (math.expm1(a * n)) / math.expm1(a)
    return float(price) * total / n


def impact_price_after(price, side, quantity, liquidity, lot_size=1):
    n = _lots(quantity, lot_size)
    if not liquidity:
        return float(price)
    return float(price) * math.exp((1 if side == "BUY" else -1) * n / float(liquidity))


def impact_cost(price, side, quantity, liquidity, lot_size=1):
    """Total cost of walking the book versus `price` (positive for both sides)."""
    avg = impact_fill_price(price, side, quantity, liquidity, lot_size)
    return abs(avg - float(price)) * float(quantity)


def price_events(market):
    return list(market.get("events") or [])


def risk_groups(market):
    return list(market.get("groups") or market.get("risk_groups") or [])


def group_position(group, positions, extra=None):
    w = group["weights"]
    total = sum(wt * float(positions.get(p, 0.0)) for p, wt in w.items())
    if extra is not None:
        p, signed = extra
        total += w.get(p, 0.0) * float(signed)
    return total


def breach_count(portfolio):
    for key in ("breach_count", "breaches", "max_risk_breaches"):
        if key in portfolio:
            v = portfolio[key]
            return int(v if not isinstance(v, (list, dict)) else len(v))
    return 0


def is_halted(portfolio):
    return bool(portfolio.get("halted", False))


def round_info(market):
    return dict(market.get("round") or {})


def intervals_left(market):
    info = round_info(market)
    n = info.get("NUM_INTERVALS")
    if n is None:
        return None
    return int(n) - int(market.get("interval_id", 0))


NAMES = ("impact_fill_price", "impact_price_after", "impact_cost", "price_events", "risk_groups", "group_position",
         "breach_count", "is_halted", "round_info", "intervals_left")


def install():
    import rfq.sdk as sdk
    for name in NAMES:
        if not hasattr(sdk, name):
            setattr(sdk, name, globals()[name])
    return sdk


if __name__ == "__main__":
    # worked example from note.md
    print(round(impact_fill_price(160.27, "BUY", 10, 21200), 4), "(note: 160.3116)")
    print(round(impact_cost(160.27, "BUY", 10, 21200), 2), "(note: 0.42)")
    print(round(impact_price_after(160.27, "BUY", 10, 21200), 4), "(note: 160.3456)")
    print(round(impact_fill_price(160.27, "BUY", 20, 21200), 4), "(note: 160.3494)",
          round(impact_price_after(160.27, "BUY", 20, 21200), 4), "(note: 160.4213)")
    print(round(160.27 + (160.3456 - 160.27) * 0.5, 4), "(note after one half-life: 160.3078)")

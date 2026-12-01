"""Exchange config module for the backtester: the round's kit exchange (kit/round_kit.build), fed a generated session.

    rfq.exchange-style: build() reads
      BT_ROUND     r8 (the kit folder: PRODUCT_SPECS, PRODUCT_GROUPS, ROUND_INFO, settlement rules)
      BT_MODE      "live" (default): BT_DATA_DIR/data.csv + rfqs.csv from gen_session.py, events drawn by the kit's PriceEvents
                   from our EVENT_RULES; "history": the published rN_data.csv / rN_rfqs.csv with the history's own events
      BT_HIDDEN    JSON overrides of hidden_live.py
      BT_DEALERS   JSON file {dealer_id: token}
      BT_PRICE_MODEL "fast" (default): fast_prices.FastReplayPrices, the kit's ReplayPrices with incremental re-pricing after
                   exchange trades, as the live price model has (identical prices, test_fast_prices.py); "kit": the kit's own
      RFQ_DEMO_INTERVALS, RFQ_DEMO_SEED   session length and seed (as for the kit demo)
Nothing of the kit is changed: this only chooses the files, the hidden settings and the price model's re-pricing.
"""
import importlib
import json
import os
from pathlib import Path

from kit.round_kit import build as build_kit
from round8.backtest.fast_prices import FastReplayPrices
from round8.backtest.hidden_live import AsModule, settings


def build():
    rn = os.environ.get("BT_ROUND", "r8")
    ex = importlib.import_module(f"{rn}.{rn}_exchange")
    here = Path(ex.HERE)
    os.environ["RFQ_DEMO_RULES"] = str(here / f"{rn}_settlement_rules.csv")
    os.environ.setdefault("RFQ_DEMO_START", "0")
    if os.environ.get("BT_MODE", "live") == "live":
        d = Path(os.environ["BT_DATA_DIR"])
        os.environ["RFQ_DEMO_DATA"] = str(d / "data.csv")
        os.environ["RFQ_DEMO_RFQ_HISTORY"] = str(d / "rfqs.csv")
    else:
        os.environ["RFQ_DEMO_DATA"] = str(here / f"{rn}_data.csv")
        os.environ["RFQ_DEMO_RFQ_HISTORY"] = str(here / f"{rn}_rfqs.csv")
    hidden = AsModule(settings(json.loads(os.environ.get("BT_HIDDEN", "{}")), rn))
    specs = ex.PRODUCT_SPECS
    if float(hidden.HALF_LIFE_MULT) != 1.0:          # live half-lives differ from the kit's (published and applied alike)
        specs = {p: {**v, "impact_half_life": round(float(v["impact_half_life"]) * float(hidden.HALF_LIFE_MULT), 4)}
                 for p, v in specs.items()}
    config = build_kit(here, rn, specs, ex.PRODUCT_GROUPS, ex.ROUND_INFO, hidden)
    if os.environ.get("BT_PRICE_MODEL", "fast") == "fast":
        config.price_model.__class__ = FastReplayPrices
    if os.environ.get("BT_DEALERS"):
        config.dealers = json.loads(Path(os.environ["BT_DEALERS"]).read_text())
    return config

"""Record every callback of one bot in a crowded R7 sim session, with live-shaped inputs and a fake wall clock, so the
same call sequence can be replayed into other versions of the bot (timing and exact-output checks: replay.py).

    python -m round7.perf.record --bot round7/final_submission/3089_round7.py --out out/perf/rec_u.pkl
    python -m round7.perf.record --bot ... --out out/perf/rec_max.pkl --rfq-mode max --intervals 60

Live shapes (rfq/engine.py, rfq/runner.py): the portfolio lists every product in product order and carries pnl; quote() is
called on every price update (quote_every='tick'). The bot's time.monotonic() is a fake clock (0.5 s per price row), so
the quote-skip and in-flight staleness rules behave the same in every replay.
"""
import argparse
import os
import pickle
import sys
import time
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from round6.sim import run as R  # noqa: E402
from round6.sim.arena_pair import CROWDS, CORES  # noqa: E402


class FakeTime:
    """Stand-in for the bot module's `time`: monotonic() returns what the harness sets."""

    def __init__(self, t=1000.0):
        self.t = t

    def monotonic(self):
        return self.t

    def time(self):
        return self.t

    def perf_counter(self):
        return self.t


class Recorder:
    """Wraps a Dealer: converts the sim's inputs to the live shapes, drives the fake clock, records (method, args, clock,
    output) for every call."""

    def __init__(self, inner, clock, products):
        self.inner = inner
        self.clock = clock
        self.products = list(products)
        self.log = []
        self.last_prices = None
        self.n = 0

    def _tick(self, market=None):
        self.n += 1
        if market is not None and market.get("price_version") is not None:
            self.clock.t = max(self.clock.t, 1000.0 + 0.5 * float(market["price_version"]))
        self.clock.t += 1e-5

    def _port(self, portfolio, market):
        pos = portfolio.get("positions") or {}
        prices = (market or {}).get("prices") or self.last_prices or {}
        full = {p: float(pos.get(p, 0.0)) for p in self.products}
        cash = float(portfolio.get("cash", 0.0))
        pnl = cash + sum(q * float(prices.get(p, 0.0)) for p, q in full.items() if q)
        out = dict(portfolio)
        out["positions"] = full
        out["pnl"] = pnl
        out["equity"] = pnl
        out["halted"] = False
        return out

    def _rec(self, method, args, out):
        self.log.append((method, args, self.clock.t, pickle.dumps(out, protocol=pickle.HIGHEST_PROTOCOL)))

    def quote(self, orders, market, portfolio):
        self._tick(market); self.last_prices = market.get("prices")
        portfolio = self._port(portfolio, market)
        out = self.inner.quote(orders, market, portfolio)
        self._rec("quote", (orders, market, portfolio), out)
        return out

    def hedge(self, market, portfolio):
        self._tick(market); self.last_prices = market.get("prices")
        portfolio = self._port(portfolio, market)
        out = self.inner.hedge(market, portfolio)
        self._rec("hedge", (market, portfolio), out)
        return out

    def on_market(self, market, portfolio, exchange=None):
        self._tick(market); self.last_prices = market.get("prices")
        portfolio = self._port(portfolio, market)
        out = self.inner.on_market(market, portfolio, None)
        self._rec("on_market", (market, portfolio, None), out)
        return out

    def on_customer_result(self, result):
        self._tick()
        res = {k: v for k, v in result.items() if k not in ("customer_id", "side")}
        res["winner"] = "me" if result.get("traded") else ("x" if result.get("status") == "filled" else None)
        out = self.inner.on_customer_result(res)
        self._rec("on_customer_result", (res,), out)
        return out

    def on_ack(self, ack):
        self._tick()
        out = self.inner.on_ack(ack)
        self._rec("on_ack", (ack,), out)
        return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--bot", default="round7/final_submission/3089_round7.py")
    ap.add_argument("--params", default="{}")
    ap.add_argument("--out", required=True)
    ap.add_argument("--crowd", default="flowbuy6")
    ap.add_argument("--intervals", type=int, default=100)
    ap.add_argument("--seed", type=int, default=777)
    ap.add_argument("--rfq-mode", default="uniform")
    ap.add_argument("--field", default="informed")
    ap.add_argument("--round", default="r7")
    a = ap.parse_args(argv)
    import json
    opts = {"source": "synth", "intervals": a.intervals, "round": a.round, "rfq_mode": a.rfq_mode}
    K, H, roster, horizon, _ = R.round_cfg(opts)
    S = R.make_session(opts, a.seed)
    types = R.customer_types(roster)
    rivals = [(f"r{j}", R.load_dealer(CORES[K.name], prm)) for j, prm in enumerate(CROWDS[a.crowd])]
    bot_path = str(ROOT / a.bot) if not os.path.isabs(a.bot) else a.bot
    import importlib.util
    spec = importlib.util.spec_from_file_location("rec_bot", bot_path)
    mod = importlib.util.module_from_spec(spec)
    clock = FakeTime()
    spec.loader.exec_module(mod)
    mod.time = clock
    params = json.loads(a.params)
    inner = mod.Dealer(**params)
    rec = Recorder(inner, clock, K.products)
    field = R.Field(a.field, types, a.seed, 1.0)
    t0 = time.time()
    res = R.run_session(K, S, rivals + [("me", rec)], field=field, seed=a.seed, quote_every="tick", horizon=horizon,
                        order_mode="random")
    me = res["me"]
    print(f"session: {a.intervals} intervals, rfq {a.rfq_mode}, crowd {a.crowd}: pnl {me['pnl']:.0f} fills {me['n_fill']} "
          f"breaches {me['breaches']} errors {me['n_errors']} ({time.time() - t0:.0f} s)")
    counts = {}
    for m, *_ in rec.log:
        counts[m] = counts.get(m, 0) + 1
    print("calls:", counts)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, "wb") as f:
        pickle.dump({"bot": a.bot, "params": params, "opts": vars(a), "log": rec.log, "summary": {k: me[k] for k in
                     ("pnl", "n_fill", "notional", "breaches", "n_errors")}}, f, protocol=pickle.HIGHEST_PROTOCOL)
    print("wrote", a.out, f"{os.path.getsize(a.out) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()

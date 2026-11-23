"""The kit's exchange server (rfq.exchange.ExchangeServer) with the two live differences the organisers describe:

  1. updates go out in a random order: every broadcast event is queued to the connected dealers in a fresh random order
     (the kit sends in connection order, so the first to connect is always served first);
  2. results are written only after the last message has reached every bot (after the server's drain, not before it).
     The organisers say neither changes speed or throughput; (2) changes no PnL.

Everything else (engine, matching, impact, limits, penalties, timing, rate limit, drain) is the kit's code. Two measurements
are added, which change nothing (written to latency.json):
  - reaction latency per dealer: for every trade action, the time from the broadcast of the price_version it was decided on
    to its arrival at the exchange (queueing, transport, the runner and the bot's own compute);
  - clock lateness: how late each scheduled price tick fired (an overloaded exchange or machine shows up here).

    python -m round8.backtest.serve --rounds 400 --output OUT --wait-for-dealers 23 --seed 7 --order-seed 7
"""
import argparse
import asyncio
import json
import os
import random
import signal
import time

from rfq.exchange import ExchangeServer, load_config


class LiveServer(ExchangeServer):
    def __init__(self, *args, order_seed=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.order_rng = random.Random(order_seed)
        self.deferred_status = None
        self.version_time, self.reaction, self.lateness = {}, {}, []
        action = self.engine.action

        def timed_action(name, msg):
            if isinstance(msg, dict) and msg.get("type") in ("trade", "trades"):
                sent = self.version_time.get(msg.get("price_version"))
                if sent is not None:
                    self.reaction.setdefault(name, []).append(time.monotonic() - sent)
            return action(name, msg)
        self.engine.action = timed_action

    def step_clock(self):
        due, version = self.next_tick, self.engine.price_version
        super().step_clock()
        if self.started and self.engine.price_version != version and due:
            self.lateness.append(time.monotonic() - due)

    def write_latency(self):
        def q(xs):
            xs = sorted(xs)
            pick = lambda f: round(1000 * xs[min(int(f * len(xs)), len(xs) - 1)], 1)
            return {"n": len(xs), "p50_ms": pick(.5), "p90_ms": pick(.9), "p99_ms": pick(.99), "max_ms": round(1000 * xs[-1], 1)} if xs else {"n": 0}
        out = {"reaction": {n: q(v) for n, v in sorted(self.reaction.items())}, "tick_lateness": q(self.lateness)}
        (self.output / "latency.json").write_text(json.dumps(out, indent=1))

    def publish(self, events):
        now = time.monotonic()
        for _, event in events:
            if event.get("type") in ("prices", "market") and "price_version" in event:
                self.version_time.setdefault(event["price_version"], now)
        for target, event in events:
            if target == "*":
                peers = list(self.peers.values())
                self.order_rng.shuffle(peers)
                for peer in peers:
                    peer.send(event)
            elif target in self.peers:
                self.peers[target].send(event)

    def write_results(self, status):
        if status == "completed" and self.deferred_status is None:
            self.deferred_status = status        # written by main() once run() has drained every queue
            return
        super().write_results(status)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default="round8.backtest.live_exchange")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--rounds", type=int, required=True)
    p.add_argument("--interval", type=float, default=None)
    p.add_argument("--output", required=True)
    p.add_argument("--wait-for-dealers", type=int, required=True)
    p.add_argument("--start-timeout", type=float, default=120.0)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--order-seed", type=int, default=None)
    a = p.parse_args()
    os.environ["RFQ_DEMO_INTERVALS"] = str(a.rounds)
    os.environ["RFQ_DEMO_SEED"] = str(a.seed)
    config = load_config(a.config)
    config.seed = a.seed
    if a.interval is not None:
        config.interval_seconds = a.interval
    service = LiveServer(config, a.host, a.port, a.rounds, a.output, a.wait_for_dealers, a.start_timeout,
                         order_seed=a.order_seed)

    def interrupt(*_):
        raise KeyboardInterrupt
    for name in ("SIGTERM", "SIGHUP"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), interrupt)
    try:
        asyncio.run(service.run())
    except KeyboardInterrupt:
        pass
    if service.deferred_status:
        ExchangeServer.write_results(service, service.deferred_status)
    service.write_latency()
    if service.failure:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

"""Live-shaped and edge-case variants of a recording (record.py), for differential tests with
`replay.py OUT ORIGINAL CANDIDATE --vs-first` (the recording's own outputs no longer apply).

    python -m round7.perf.liveshape out/perf_khf/rec_max.pkl out/perf_khf/rec_max_live.pkl [--seed 1]

Changes: every market and price update carries closes_at (the live clock path of the impact decay), every execution
carries price_before / price_after (live fills), some acks repeat a product or name an unknown one, some executions
miss fields, some intervals get a second on_market (a re-sent market), some quote() / on_market() calls see a
breach count two short of a halt, and some quote() calls get no orders.
"""
import argparse
import copy
import pickle
import random


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("rec")
    ap.add_argument("out")
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args(argv)
    rng = random.Random(a.seed)
    with open(a.rec, "rb") as f:
        rec = pickle.load(f)
    log = []
    for method, args, t, out in rec["log"]:
        args = copy.deepcopy(args)
        if method in ("quote", "hedge", "on_market"):
            market = args[1] if method == "quote" else args[0]
            market["closes_at"] = 1e9
        if method == "on_ack":
            ack = args[0]
            exs = ack.get("executions") or []
            for ex in exs:
                px = float(ex.get("price", 1.0))
                s = 1.0 if ex.get("side") == "BUY" else -1.0
                ex["price_before"] = px * (1 - s * 1e-3)
                ex["price_after"] = px * (1 + s * 2e-3)
            u = rng.random()
            if exs and u < 0.2:
                exs.append(copy.deepcopy(exs[0]))                     # the same product twice
            elif exs and u < 0.3:
                exs.append({**exs[0], "product_id": "NOPE"})          # an unknown product
            elif exs and u < 0.4:
                del exs[-1]["price_before"]                            # a field missing
            elif exs and u < 0.45:
                exs[-1]["price_after"] = None
        if method == "quote" and rng.random() < 0.01:
            args = (args[0], args[1], {**args[2], "breach_count": 8})
        if method == "quote" and rng.random() < 0.01:
            args = ([], args[1], args[2])
        log.append((method, args, t, out))
        if method == "on_market" and rng.random() < 0.15:
            log.append((method, copy.deepcopy(args), t, out))          # the same interval's market again
    rec["log"] = log
    with open(a.out, "wb") as f:
        pickle.dump(rec, f, protocol=pickle.HIGHEST_PROTOCOL)
    print("wrote", a.out, len(log), "calls")


if __name__ == "__main__":
    main()

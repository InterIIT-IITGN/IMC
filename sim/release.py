"""Write a simulated round release, shaped like the organisers' files:

  data_round_<tag>.csv              history at the live resolution (time_s, round, price_version, products)
  settlement_rules_round_<tag>.csv  LAST_PRICE or published formulas (dependency order)
  products_round_<tag>.json         product specifications (as market["products"] shows them)
  truth_round_<tag>.json            HIDDEN model facts: types, relationships, regimes, breaks
                                    (for checking our offline estimators only; never feed to a bot)
  scenario_round_<tag>.json         the preset config + customer config used

Usage: python -m sim.release --preset moderate --world-seed 1 --rows 2401 --out data/sim_moderate_w1
The history uses path seed 0; evaluation sessions in sim.runner use path seeds 1, 2, ... so the
release and the sessions are different random paths of the same model.
"""
import argparse, csv, json, sys
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT)]
from sim import presets          # noqa: E402
from sim.world import World      # noqa: E402


def write_release(preset, world_seed, rows, out, tag=None, overrides=None):
    sc, cc, sess = presets.get(preset, world_seed, **(overrides or {}))
    w = World(sc)
    tag = tag or f"{preset}_w{world_seed}"
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    path = w.path(rows, 0)
    P = path["prices"]
    with open(out / f"data_round_{tag}.csv", "w", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["time_s", "round", "price_version"] + w.ids)
        for t in range(rows):
            wr.writerow([f"{t * 0.5:.1f}", t // 10 + 1, t + 1] + [f"{x:.4f}" for x in P[t]])
    with open(out / f"settlement_rules_round_{tag}.csv", "w", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["product", "settlement"])
        for pid, rule in w.settlement_rules().items():
            wr.writerow([pid, rule])
    specs = {p.pid: {"product_id": p.pid, **p.spec, "initial_price": float(P[0, w.index[p.pid]])} for p in w.products}
    (out / f"products_round_{tag}.json").write_text(json.dumps(specs, indent=1))
    truth = w.truth()
    truth["history"] = {"regime_counts": [int((path["regime"] == r).sum()) for r in range(3)],
                        "breaks": path["breaks"]}
    (out / f"truth_round_{tag}.json").write_text(json.dumps(truth, indent=1, default=float))
    (out / f"scenario_round_{tag}.json").write_text(json.dumps({"preset": preset, "world_seed": world_seed,
                                                                 "scenario": asdict(sc), "customers": asdict(cc),
                                                                 "session": sess}, indent=1, default=list))
    return out, tag


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--preset", default="beginner", choices=sorted(presets.PRESETS))
    ap.add_argument("--world-seed", type=int, default=1)
    ap.add_argument("--rows", type=int, default=2401)
    ap.add_argument("--out", default=None)
    ap.add_argument("--override", default="{}")
    a = ap.parse_args()
    out, tag = write_release(a.preset, a.world_seed, a.rows,
                             a.out or f"data/sim_{a.preset}_w{a.world_seed}", overrides=json.loads(a.override))
    print(f"wrote {out}/*_round_{tag}.*")

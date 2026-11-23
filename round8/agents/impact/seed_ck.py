"""Pre-seed an arena8 bench checkpoint with sessions already computed by an identical run (saves compute).

    python -m round8.agents.impact.seed_ck --src round8/agents/impact/x1_oracle.json.partial.json --src-variant baseline \
        --dst round8/agents/impact/b1.json.partial.json --dst-variant baseline --bench @round8/agents/impact/vars1.json \
        --field r6like --gen r8train --intervals 300 --opts '{...the bench opts...}' --seeds 60000 60001 60002

A session is a function of (field spec, gen, intervals, seed, the session's own seat); arena8 keys its checkpoint by a
signature of (spec, gen, intervals, opts). This writes the source run's per-session results under the destination
bench's signature, for the given seeds only, after checking that the variant's bot and parameters, gen, intervals and
the seats of those seeds are the same in both runs (bench_x and arena8 run the same job; checked on b0x_equiv).
"""
import argparse
import json
from pathlib import Path

from round8 import arena8 as A


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src"); ap.add_argument("--src-variant"); ap.add_argument("--dst"); ap.add_argument("--dst-variant")
    ap.add_argument("--bench"); ap.add_argument("--field", default="r6like"); ap.add_argument("--gen", default="r8train")
    ap.add_argument("--intervals", type=int); ap.add_argument("--opts"); ap.add_argument("--seeds", nargs="+")
    a = ap.parse_args()
    src = json.loads(Path(a.src).read_text())[a.src_variant]
    variants = json.loads(Path(a.bench[1:]).read_text() if a.bench.startswith("@") else a.bench)
    path, prm = variants[a.dst_variant]
    opts = json.loads(a.opts)
    spec = A.build_spec(a.field, [("ours", path, prm)], [])
    sig = json.dumps([spec, a.gen, a.intervals, opts], sort_keys=True, default=str)
    s_spec, s_gen, s_int, s_opts = json.loads(src["sig"])
    assert s_gen == a.gen and s_int == a.intervals, (s_gen, s_int)
    assert json.dumps(s_spec, sort_keys=True) == json.dumps(json.loads(json.dumps(spec)), sort_keys=True), "different field or bot"
    for s in a.seeds:
        assert s_opts.get("seat_map", {}).get(s) == opts.get("seat_map", {}).get(s), ("seat differs", s)
        assert {k: v for k, v in s_opts.items() if k != "seat_map"} == {k: v for k, v in opts.items() if k != "seat_map"}
    dst = Path(a.dst)
    ck = json.loads(dst.read_text()) if dst.exists() else {}
    entry = ck.get(a.dst_variant)
    if entry is None or entry.get("sig") != sig:
        entry = ck[a.dst_variant] = {"sig": sig, "res": {}}
    for s in a.seeds:
        entry["res"][s] = src["res"][s]
    dst.write_text(json.dumps(ck, default=float))
    print(f"seeded {a.dst_variant} with {a.seeds} -> {dst}")


if __name__ == "__main__":
    main()

"""E17 fast simulator: round8/analysis/ideas_fast.py (same session design: candidate alone vs raj_v3 / harsh_v1 / bhavay +
the mixed6 crowd, paired with its own default) on new seeds: synth 910000.., real held-out half 915000...

    docker run -d --cpus 22 -v $PWD:/work -w /work -e OPENBLAS_NUM_THREADS=1 imc-r8-sim python round8/analysis/live_fast.py run \
        --plan round8/analysis/live_plan.json --out round8/results/live/fast.json --workers 22
    ... python round8/analysis/live_fast.py report --plan round8/analysis/live_plan.json --out round8/results/live/fast.json
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ideas_fast as I  # noqa: E402

I.SEED0.clear(); I.SEED0.update({"synth": 910000, "holdout": 915000})

if __name__ == "__main__":
    I.main()

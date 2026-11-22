"""Print arena8 results: full 23-team tables of a bench run, per variant.

    python -m round8.show8 round8/results/b1_ports.json [--variant NAME] [--top 10]
"""
import argparse, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from round7.harsh.arena23 import print_rows  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file"); ap.add_argument("--variant", default=None); ap.add_argument("--top", type=int, default=23)
    a = ap.parse_args()
    d = json.loads(Path(a.file).read_text())
    if "variants" in d:
        for v, rows in d["rows"].items():
            if a.variant and v != a.variant:
                continue
            print_rows(rows[:a.top], f"=== variant {v}: {d['variants'][v]}")
            print()
    else:
        print_rows(d["rows"][:a.top], json.dumps(d.get("args", {})))


if __name__ == "__main__":
    main()

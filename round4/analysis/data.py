"""Explicit development-only data access. There is deliberately no holdout loader.

Price row indices are zero based (header excluded). Fit 0..1800; embargo
1801..1899; development 1900..2400; sealed holdout 2401..3000.
No statistics or strategy decisions may read the sealed suffix.
"""
import csv
import itertools
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BOUNDS = {"train": (0, 1801), "dev": (1900, 2401)}


def prices(split="train"):
    lo, hi = BOUNDS[split]
    with (ROOT / "r4/r4_data.csv").open(newline="") as handle:
        reader = csv.DictReader(handle)
        keys = [k for k in reader.fieldnames if k.startswith("P")]
        rows = [{k: float(r[k]) for k in keys} for r in itertools.islice(reader, lo, hi)]
    if len(rows) != hi - lo:
        raise ValueError("Data length does not match the pinned split")
    return rows


def rfqs(split="train"):
    lo, hi = BOUNDS[split]
    # The supplied history has exactly 50 rows per interval, sorted by interval.
    # Slice before parsing to avoid consuming RFQ records from the sealed suffix.
    first, last = lo // 10 + 1, (hi - 1) // 10
    with (ROOT / "r4/r4_rfqs.csv").open(newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(itertools.islice(reader, (first - 1) * 50, last * 50))
    assert len(rows) == (last - first + 1) * 50
    assert all(first <= int(r["interval_id"]) <= last for r in rows)
    return rows


def export_split(split, directory):
    """Bound the organiser integration replay to an allowed split, too."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    rows = prices(split)
    with (directory / "prices.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["time_s", "round", "price_version", *rows[0]])
        writer.writeheader()
        for i, row in enumerate(rows):
            writer.writerow({"time_s": i / 2, "round": i // 10, "price_version": i, **row})
    orders = rfqs(split)
    offset = BOUNDS[split][0] // 10
    with (directory / "rfqs.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=orders[0].keys())
        writer.writeheader()
        for row in orders:
            writer.writerow({**row, "interval_id": int(row["interval_id"]) - offset})
    return directory / "prices.csv", directory / "rfqs.csv"

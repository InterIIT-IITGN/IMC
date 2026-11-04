"""Round 4 data boundary (adopted from Raj's round4/DATA_POLICY.md, written before any numerical inspection).

Zero-based price rows of r4/r4_data.csv (header excluded), inclusive. Row r belongs to history interval r // 10 + 1.

    train     0 - 1800     the ONLY rows any fit may use (synthetic generator, bot constants)
    embargo   1801 - 1899  unused, so a fit never touches the boundary
    dev       1900 - 2400  development / model selection (replay mode "dev")
    holdout   2401 - 3000  reserved: replay mode "holdout" only; never fit on it

The holdout holds 600 rows = 60 intervals, so a holdout session can be at most MAX_HOLDOUT_INTERVALS long (a short-window
diagnostic; the real round has 100 intervals). Full-length evidence comes from the synthetic generator (synth_gen.py), which
is fitted on train rows only.
"""
TRAIN = (0, 1800)
DEV = (1900, 2400)
HOLDOUT = (2401, 3000)
SPLITS = {"train": TRAIN, "dev": DEV, "holdout": HOLDOUT}
TICKS = 10
FINAL_TICKS = 3          # hedge-only updates after the last match
TAIL = FINAL_TICKS + 3   # rows a session needs beyond TICKS * intervals


def max_intervals(split):
    lo, hi = SPLITS[split]
    return (hi - lo + 1 - TAIL) // TICKS


MAX_HOLDOUT_INTERVALS = max_intervals("holdout")

"""Test a Round 2 bot end to end against the Round 2 demo exchange (r2_exchange.py, products A-E).

From the kit folder, with the virtual environment active:

    python r2/r2_demo.py                                          # r2_participant.py vs 2 example dealers
    python r2/r2_demo.py --bot myteam_round2.py                   # your bot
    python r2/r2_demo.py --bot myteam_round2.py --check-only      # pre-flight check only
    python r2/r2_demo.py --bot myteam_round2.py --seed 7 --start-row 600 --rfqs 50

It is demo/run_demo.py with Round 2 defaults (--exchange r2.r2_exchange, --data r2/r2_data.csv,
--rules r2/r2_settlement_rules.csv, --bot r2/r2_participant.py); every run_demo option works, and
python demo/run_demo.py --help lists them. The summary's penalties line covers both position limits:
during the session (interval checkpoints) and at the end of the session (settlement).
"""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from demo import run_demo  # noqa: E402

DEFAULTS = {"--exchange": "r2.r2_exchange", "--data": str(HERE / "r2_data.csv"),
            "--rules": str(HERE / "r2_settlement_rules.csv"), "--bot": str(HERE / "r2_participant.py")}


def main():
    given = {arg.split("=", 1)[0] for arg in sys.argv[1:]}
    for flag, value in DEFAULTS.items():
        if flag not in given:
            sys.argv += [flag, value]
    run_demo.main()


if __name__ == "__main__":
    main()

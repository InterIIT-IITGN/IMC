"""Test a Round 5 bot end to end against the Round 5 demo exchange (r5_exchange.py).

From the kit folder, with the virtual environment active:

    python r5/r5_demo.py                                          # r5_participant.py vs 2 example dealers
    python r5/r5_demo.py --bot myteam_round5.py                   # your bot
    python r5/r5_demo.py --bot myteam_round5.py --check-only      # pre-flight check only
    python r5/r5_demo.py --bot myteam_round5.py --seed 7 --start-row 600 --rfqs 50

It is kit/run_demo.py with Round 5 defaults (--exchange r5.r5_exchange, --data r5/r5_data.csv,
--rules r5/r5_settlement_rules.csv, --bot r5/r5_participant.py); every run_demo option works, and
python r5/r5_demo.py --help lists them. The summary's penalties line covers both position limits:
during the session (interval checkpoints) and at the end of the session (settlement).
"""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from kit import run_demo  # noqa: E402

DEFAULTS = {"--exchange": "r5.r5_exchange", "--data": str(HERE / "r5_data.csv"),
            "--rules": str(HERE / "r5_settlement_rules.csv"), "--bot": str(HERE / "r5_participant.py"),
            # RFQs are replayed from r5_rfqs.csv; --rfqs only sets the summary's count.
            "--rfqs": "100"}


def main():
    given = {arg.split("=", 1)[0] for arg in sys.argv[1:]}
    for flag, value in DEFAULTS.items():
        if flag not in given:
            sys.argv += [flag, value]
    run_demo.main()


if __name__ == "__main__":
    main()

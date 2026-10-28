"""Test a Round 3 bot end to end against the Round 3 demo exchange (r3_exchange.py, products A-C).

From the kit folder, with the virtual environment active:

    python r3/r3_demo.py                                          # r3_participant.py vs 2 example dealers
    python r3/r3_demo.py --bot myteam_round3.py                   # your bot
    python r3/r3_demo.py --bot myteam_round3.py --check-only      # pre-flight check only
    python r3/r3_demo.py --bot myteam_round3.py --seed 7 --start-row 600 --rfqs 50

It is kit/run_demo.py with Round 3 defaults (--exchange r3.r3_exchange, --data r3/r3_data.csv,
--rules r3/r3_settlement_rules.csv, --bot r3/r3_participant.py); every run_demo option works, and
python r3/r3_demo.py --help lists them. The summary's penalties line covers both position limits:
during the session (interval checkpoints) and at the end of the session (settlement).
"""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from kit import run_demo  # noqa: E402

DEFAULTS = {"--exchange": "r3.r3_exchange", "--data": str(HERE / "r3_data.csv"),
            "--rules": str(HERE / "r3_settlement_rules.csv"), "--bot": str(HERE / "r3_participant.py"),
            # RFQs are replayed from r3_rfqs.csv (20 per interval); --rfqs only sets the summary's count.
            "--rfqs": "20"}


def main():
    given = {arg.split("=", 1)[0] for arg in sys.argv[1:]}
    for flag, value in DEFAULTS.items():
        if flag not in given:
            sys.argv += [flag, value]
    run_demo.main()


if __name__ == "__main__":
    main()

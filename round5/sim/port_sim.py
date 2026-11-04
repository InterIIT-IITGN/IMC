"""Generate round5/sim/ from round4/sim/ (Kalp's R4 simulator): same engine and code, R5 kit constants.

    python round5/sim/port_sim.py && python round5/sim/fit_prices.py

Every replacement is checked against an expected count, so a change in round4/sim/ stops the port instead of half-applying.
Customer types: not published for R5; the simulated world uses the weak estimates of round5/README.md (MW1V, VN9G dumb;
UD5M, BL2Y smart). customers="clean" turns customer impact off.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC, DST = ROOT / "round4" / "sim", ROOT / "round5" / "sim"
TYPES = '{"MW1V": "dumb", "VN9G": "dumb", "UD5M": "smart", "BL2Y": "smart"}'

COMMON = [("from round4.sim", "from round5.sim", None), ("round4/sim/", "round5/sim/", None),
          ("r4sim as S", "r5sim as S", None)]
EDITS = {
    "r4sim.py": [
        ("from r4.r4_exchange import PRODUCT_SPECS", "from r5.r5_exchange import PRODUCT_SPECS", 1),
        ("from r4.r4_participant import CUSTOMER_TYPES  # noqa: E402",
         f"CUSTOMER_TYPES = {TYPES}   # R5: not published; weak estimates (round5/README.md)", 1),
        ('ROOT / "r4" / "r4_data.csv"', 'ROOT / "r5" / "r5_data.csv"', 1),
        ('ROOT / "r4" / "r4_settlement_rules.csv"', 'ROOT / "r5" / "r5_settlement_rules.csv"', 1),
        ('ROOT / "r4" / "r4_rfqs.csv"', 'ROOT / "r5" / "r5_rfqs.csv"', 1),
        ('PIDS = [f"P{i:03d}" for i in range(1, 201)]', "PIDS = sorted(PRODUCT_SPECS)", 1),
        ("NBASE = 30", "NBASE = 50", 1),
        ("N_RFQ = 50", "N_RFQ = 100", 1),
        ("np.zeros((200, NBASE))", "np.zeros((len(PIDS), NBASE))", 1),
        ("CVEC = np.zeros(200)", "CVEC = np.zeros(len(PIDS))", 1),
        ("RAND_SD = np.zeros(200)", "RAND_SD = np.zeros(len(PIDS))", 1),
        ("np.arange(NBASE, 200)", "np.arange(NBASE, len(PIDS))", 1),
        ("rng.normal(size=(self.n, 170))", "rng.normal(size=(self.n, len(PIDS) - NBASE))", 1),
        ("gap = np.zeros((self.n, 170))", "gap = np.zeros((self.n, len(PIDS) - NBASE))", 1),
        ('"""Round 4 in-memory simulator: 200 products P001..P200', '"""Round 5 in-memory simulator (port of round4/sim/r4sim.py): 300 products P001..P300', 1),
    ],
    "fit_prices.py": [("X[:, :30]", "X[:, :S.NBASE]", 1), ("gap[:, 30:]", "gap[:, S.NBASE:]", 1),
                      ("scale[:30]", "scale[:S.NBASE]", 1), ("scale[30:]", "scale[S.NBASE:]", 1)],
    "points.py": [],
    "splits.py": [],
}


def main():
    DST.mkdir(parents=True, exist_ok=True)
    (DST / "__init__.py").write_text("", encoding="utf-8")
    for name, edits in EDITS.items():
        text = (SRC / name).read_text(encoding="utf-8")
        for old, new, count in edits + COMMON:
            got = text.count(old)
            if count is not None and got != count:
                raise SystemExit(f"{name}: {old!r} found {got} times, expected {count}")
            text = text.replace(old, new)
        out = DST / ("r5sim.py" if name == "r4sim.py" else name)
        out.write_text(text, encoding="utf-8")
        print(out.relative_to(ROOT))


if __name__ == "__main__":
    main()

"""round7/claude/bench.py with its output in round7/harsh/results/v2/ (paired variants of one seat in the 23-team arena).

    python -m round7.harsh.bench2 --name NAME --variants @file.json --field r6like --gen r7train --sessions 16 --intervals 400 --seed S
"""
from pathlib import Path

import round7.claude.bench as B

B.OUT = Path(__file__).resolve().parent / "results" / "v2"

def lower_priority():
    """Windows: run this process and the workers it starts at below-normal priority (the laptop stays usable)."""
    try:
        import ctypes, sys
        if sys.platform == "win32":
            k = ctypes.windll.kernel32
            k.GetCurrentProcess.restype = ctypes.c_void_p
            k.SetPriorityClass.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
            k.SetPriorityClass(k.GetCurrentProcess(), 0x4000)
    except Exception:
        pass


if __name__ == "__main__":
    lower_priority()
    B.main()

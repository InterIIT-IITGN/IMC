"""Paired crowded arena at the live length: new final vs the pre-speed final (must be identical).
    python -m round7.perf.arena_exact"""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from round6.sim import arena_pair

if __name__ == "__main__":
    arena_pair.main(["--round", "r7", "--crowd", "mixed6", "--field", "war", "--opts", '{"field_scale": 4}',
                     "--sessions", "6", "--intervals", "400",
                     "--cands", '{"new": ["round7/final_submission/3089_round7.py", {}], '
                                '"old": ["round7/final_submission/candidates/3089_round7_prev_pre_speed.py", {}]}'])

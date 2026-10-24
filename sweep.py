import sys
from pathlib import Path
import json
import copy

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from round2.strategies.harsh_r2_v1 import Dealer as HarshDealer
from round2.strategies.hem_r2_v1 import Dealer as HemDealer
from round2.sim.r2sim import run_session, load_data
from round2.sim.points import score_round

def sweep():
    # Run 20 sessions across competitive population
    print("Testing sweep...")

if __name__ == "__main__":
    pass


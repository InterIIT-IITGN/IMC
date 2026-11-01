"""Build the current V4 standalone candidate from training-only constants."""
import argparse
import hashlib
import json
from round4.analysis.data import ROOT


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--name',default='raj_r4_v4')
    args=parser.parse_args()
    if not args.name.replace('_','').isalnum():raise ValueError('Simple filename required')
    model=json.loads((ROOT/'round4/reports/model.json').read_text())
    core=(ROOT/'round4/strategies/dealer_core.py').read_text()
    header='"""Development challenger: total-formula gaps, portfolio hedging and funded flow. Training prefix only."""\n'
    target=ROOT/f'round4/strategies/{args.name}.py'
    target.write_text(header+'MODEL = '+repr(model)+'\n'+core)
    print(target.relative_to(ROOT),hashlib.sha256(target.read_bytes()).hexdigest())


if __name__=='__main__':main()

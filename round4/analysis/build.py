"""Build a standalone candidate from frozen train-only constants and core code."""
import hashlib
import json
import argparse

from round4.analysis.data import ROOT


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--name',default='raj_r4_v1')
    parser.add_argument('--trend-default',type=float,default=1.)
    parser.add_argument('--risk-default',type=float,default=.003)
    parser.add_argument('--flow-default',type=float,default=1.)
    args=parser.parse_args()
    if not args.name.replace('_','').isalnum():raise ValueError('Simple filename required')
    model=json.loads((ROOT/'round4/reports/model.json').read_text())
    core=(ROOT/'round4/strategies/dealer_core.py').read_text()
    core=core.replace('risk_aversion=.003',f'risk_aversion={args.risk_default!r}').replace('trend_weight=1.',f'trend_weight={args.trend_default!r}')
    core=core.replace('flow_weight=1.',f'flow_weight={args.flow_default!r}')
    header='"""Round 4 candidate: 30-factor settlement-aware RFQ dealer.\nGenerated using training rows 0..1800 only; no holdout used.\n"""\n'
    target=ROOT/f'round4/strategies/{args.name}.py'
    target.write_text(header+'MODEL = '+repr(model)+'\n\n'+core)
    print(target.relative_to(ROOT),hashlib.sha256(target.read_bytes()).hexdigest())


if __name__=='__main__':main()

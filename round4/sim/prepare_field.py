"""Prepare a 23-seat manifest; every rival must be an explicitly supplied file.

python -m round4.sim.prepare_field rival1.py ... rival22.py --output out/r4_field.json
No competitors are invented, no files are executed, and no data are evaluated.
"""
import argparse
import hashlib
import json
from pathlib import Path

from round4.analysis.data import ROOT


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rivals',nargs='+')
    parser.add_argument('--candidate',default='round4/strategies/raj_r4_v4.py')
    parser.add_argument('--output',default='out/round4_research/field23.json')
    args=parser.parse_args()
    if len(args.rivals)!=22:parser.error('Exactly 22 rival files are required for 23 total seats')
    paths=[Path(args.candidate).resolve(),*[Path(p).resolve() for p in args.rivals]]
    if len(set(paths))!=23:parser.error('Every seat needs a distinct source path')
    bots=[]
    for i,p in enumerate(paths):
        if not p.is_file():parser.error(f'File missing: {p}')
        bots.append({'name':'raj_frozen' if i==0 else f'rival_{i:02d}_{p.stem}',
                     'path':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
    spec={'purpose':'Shared 23-seat full-length synthetic comparison; not official competition or real-data holdout',
          'source':'synth','scenario':'fit','rfqs':50,'intervals':100,'starts':[0],'repeats':100,'seed':730000,
          'teams':23,'bots':bots}
    output=Path(args.output);output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(spec,indent=2)+'\n')
    print(output)


if __name__=='__main__':main()

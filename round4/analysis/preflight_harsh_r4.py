"""Organiser preflight on TRAIN rows, adapting its unsupported rand() syntax.

Only for the local check: replace rand by its mean. The submitted bot and
stochastic evaluation retain the original distribution and shared risks.
Does not change the organiser's kit or the original data/rules files.
"""
import csv
import itertools
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]


def main():
    work=ROOT/'out/harsh_r4_preflight';work.mkdir(parents=True,exist_ok=True)
    with open(ROOT/'r4/r4_data.csv',newline='') as source,open(work/'train.csv','w',newline='') as target:
        csv.writer(target).writerows(itertools.islice(csv.reader(source),1802))
    def mean(m):
        value=(float(m[2])+float(m[3]))/2*(-1 if m[1]=='-' else 1)
        return ('- ' if value<0 else '+ ')+repr(abs(value))
    rules=(ROOT/'r4/r4_settlement_rules.csv').read_text()
    rules=re.sub(r'([+-])\s*rand\(\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*\)',mean,rules)
    (work/'rules_mean.csv').write_text(rules)
    env=dict(os.environ,PYTHONUTF8='1',TMP=str(work),TEMP=str(work),OPENBLAS_NUM_THREADS='1')
    p=subprocess.run([sys.executable,str(ROOT/'r4/r4_demo.py'),'--bot',str(ROOT/'round4/strategies/harsh_r4_v1.py'),
                      '--data',str(work/'train.csv'),'--rules',str(work/'rules_mean.csv'),'--check-only'],
                     env=env,cwd=ROOT,capture_output=True,text=True,encoding='utf-8',timeout=120)
    (work/'preflight.txt').write_text(p.stdout+p.stderr,encoding='utf-8')
    print('\n'.join(line.replace('✓','OK').replace('✗','FAIL')
                    for line in p.stdout.splitlines() if '✓' in line or '✗' in line))
    if p.returncode or 'pre-flight passed' not in p.stdout:
        print(p.stdout[-2000:]+p.stderr[-2000:]);raise SystemExit(1)
    print('Full log: '+str(work/'preflight.txt'))


if __name__=='__main__':main()

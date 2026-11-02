"""Frozen strategy: one 100-session round plus disjoint robustness diagnostics.

100 intervals/session and 50 RFQs/interval everywhere except the explicitly
short 45-interval dev diagnostic. Holdout is never opened. No tuning is done.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import inspect
import json
import os
from pathlib import Path
import sys
import time

os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from round4.analysis.evaluate_harsh_r4 import task, aggregate, BOT
from round4.sim import r4sim as S, points as P
from eval.points.official_points import score_round
import numpy as np


def bootstrap(rows):
    labels=list(rows[0]['dealers']);ci=labels.index('candidate')
    data=np.array([[[r['dealers'][k]['pnl'],r['dealers'][k]['cust_notional'],r['dealers'][k]['cust_trades']]
                    for k in labels] for r in sorted(rows,key=lambda r:r['seed'])])
    rng=np.random.default_rng(20261102);linear=[];quadratic=[]
    for _ in range(500):
        a=data[rng.integers(len(data),size=len(data))].sum(0)
        table={k:(a[i,0]/len(data),a[i,1],a[i,2]) for i,k in enumerate(labels)}
        linear.append(score_round(table,1000,True)['candidate']['total'])
        quadratic.append(P.score_round(table)['candidate']['total'])
    return dict(resamples=500,linear_95_interval=np.percentile(linear,[2.5,97.5]).tolist(),
                quadratic_95_interval=np.percentile(quadratic,[2.5,97.5]).tolist(),
                linear_mean=float(np.mean(linear)),quadratic_mean=float(np.mean(quadratic)),
                fraction_perfect=float(np.mean(np.array(linear)==2000.)),
                note='Resamples simulated sessions, conditional on this generator and rival field.')


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--jobs',type=int,default=8)
    ap.add_argument('--output',default='round4/analysis/harsh_r4_evidence/frozen_verification.json')
    ap.add_argument('--seed',type=int,default=61000)
    a=ap.parse_args();prm=json.loads((ROOT/'round4/analysis/harsh_r4_selected.json').read_text())
    cls=S.load_dealer_class(ROOT/BOT);sig=inspect.signature(cls)
    for k,v in prm.items():assert sig.parameters[k].default==v,(k,v,sig.parameters[k].default)
    cases=[('full_round',100,a.seed,'adversarial',{}),
           ('strong_customers',12,a.seed+1000,'adversarial',dict(customers='strong')),
           ('vol_limits',12,a.seed+2000,'adversarial',dict(limit_mode='vol')),
           ('small_gaps',12,a.seed+3000,'adversarial',dict(gap_mult=.25,vol_mult=1.5,customers='strong')),
           ('zero_gaps',12,a.seed+4000,'adversarial',dict(zero_basis=True,customers='clean')),
           ('double_volatility',12,a.seed+5000,'adversarial',dict(vol_mult=2.,gap_mult=.5,customers='strong')),
           ('dev_replay',12,a.seed+6000,'adversarial',dict(source='replay',split='dev',intervals=45)),
           ('cash_clones',4,a.seed+7000,'clones_cash',{}),
           ('static_gaps',12,a.seed+8000,'adversarial',dict(gap_mult=0.,customers='clean'))]
    tasks=[];expected={}
    for label,n,seed,field,changes in cases:
        expected[label]=n
        for i in range(n):
            kw=dict(intervals=100,rfqs=50,source='synth',customers='default',limit_mode='abs');kw.update(changes)
            tasks.append((label,prm,field,seed+i,kw))
    report=dict(mode='verify',stage='frozen',field='adversarial plus cash-clone diagnostic',stress='suite',
                fit_rows=[0,1800],holdout_used=False,seed=a.seed,
                strategy_sha256=hashlib.sha256((ROOT/BOT).read_bytes()).hexdigest(),
                params={label:prm for label in expected},summary={},raw=[],cases=cases)
    path=ROOT/a.output;path.parent.mkdir(parents=True,exist_ok=True)
    start=time.time();groups={};print(f'{len(tasks)} frozen sessions, {a.jobs} workers',flush=True)
    with ProcessPoolExecutor(max_workers=a.jobs) as pool:
        futures=[pool.submit(task,t) for t in tasks]
        for f in as_completed(futures):
            r=f.result();report['raw'].append(r);group=groups.setdefault(r['label'],[]);group.append(r)
            if len(group)==expected[r['label']]:
                s=aggregate(group)
                if len(group)>=100:s['bootstrap']=bootstrap(group)
                report['summary'][r['label']]=s
                report['elapsed']=time.time()-start
                path.write_text(json.dumps(report,indent=2)+'\n')
                print(r['label'],json.dumps({k:v for k,v in s.items() if k!='leaderboard'}),flush=True)
            elif len(report['raw'])%8==0:
                print(f"{len(report['raw'])}/{len(tasks)} elapsed {time.time()-start:.0f}s",flush=True)
    report['elapsed']=time.time()-start;report['complete']=True
    path.write_text(json.dumps(report,indent=2)+'\n')
    print(f'Completed in {time.time()-start:.0f}s: {path}',flush=True)


if __name__=='__main__':main()

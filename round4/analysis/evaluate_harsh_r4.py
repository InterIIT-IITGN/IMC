"""Reproducible 23-team paired training/verification; NEVER opens holdout data.

screen: independent candidate runs on common synthetic seeds, no flow sharing
between alternatives. verify: disjoint synthetic seeds, 100 full-length sessions
per cell by default. dev: fixed 45-interval development windows only.
Reports the organisers' observed LINEAR score and the alternative quadratic rule.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import csv
import itertools
import hashlib
import json
import os
from pathlib import Path
import statistics as st
import sys
import time

# Avoid 18 workers each spawning a BLAS thread pool.
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from round4.sim import r4sim as S, points as P
from eval.points.official_points import score_round

BOT=os.environ.get('R4_BOT','round4/strategies/harsh_r4_v1.py')
RAJ='round4/rivals_team/raj_r4_v4.py'
KALP='round4/strategies/kalp_r4_v2.py'


def field(name):
    if name=='clones_cash':
        rivals=field('selfplay')
        for label,_,params in rivals:
            if label.startswith('self_'):
                i=int(label.split('_')[1]);params['subsidy_cash']=[0.,4.,8.,12.,16.][i%5]
        return rivals
    if name=='adversarial':
        from round4.analysis.harsh_r4_opponents import BasisRival
        out=[('raj_default',RAJ,{}),('kalp_default',KALP,{})]
        for i in range(20):
            out.append((f'basis_{i:02d}',BasisRival,dict(entry_fee=[1.,2.,4.,8.][i%4],
                        entry_z=[0.,.05,.15,.3,.5][i%5],capacity=[.6,.8,1.][i%3],
                        order_bonus=[1.,2.,4.,8.,12.][i%5],volume_bonus=[.1,.3,.6,1.,2.][i%5],
                        ref_mix=[0.,.5,1.][i%3],spend_fraction=[.25,.5,.75][i%3],
                        factor_hedge=bool(i%2),seed=i)))
        return out
    if name=='mixed':
        return [('raj_default',RAJ,{}),('raj_tight',RAJ,dict(band=1,risk_aversion=.000003,horizon=10)),
                ('kalp_default',KALP,{}),('kalp_aggressive',KALP,dict(arb_frac=1.,sub_order=2.5,sub_vol=.4))
                ]+P.population('volwar',18,income=100000)
    if name in ('elite','selfplay'):
        out=[]
        for i in range(10 if name=='elite' else 6):
            out.append((f'raj_{i}',RAJ,dict(risk_aversion=[.000001,.000003,.00001,.00003][i%4],
                        horizon=[2.,6.,10.,18.,30.][i%5],band=1 if i%2 else 2,
                        subsidy_order=[1.,2.,4.,8.][i%4],subsidy_volume=[.2,.5,1.][i%3],
                        learn=bool(i%2),subsidy_fraction=[.3,.5,.7][i%3],seed_budget=500)))
        for i in range(12 if name=='elite' else 6):
            out.append((f'kalp_{i}',KALP,dict(arb_frac=[.6,.8,1.][i%3],hedge_frac=[.35,.6,.9][i%3],
                        sub_order=[1.5,3.,6.,10.][i%4],sub_vol=[.2,.5,1.][i%3],
                        learn=bool(i%2),level0=1.,g0=1.,guard_full=0)))
        if name=='selfplay':
            for i in range(10):
                out.append((f'self_{i}',BOT,dict(risk=[.000001,.000003,.00001,.00003,.0001][i%5],
                            horizon=[2.,4.,8.,16.,32.][i%5],subsidy_order=[1.,2.5,5.,8.,12.][i%5],
                            subsidy_volume=[.2,.4,.8,1.,1.5][i%5],learn=bool(i%2),
                            spend_fraction=[.2,.4,.6,.8,.9][i%5],exchange_weight=.5 if i%3==0 else 0.)))
                # Pin defaults so freezing the candidate's constructor cannot
                # silently change this benchmark field between runs.
                out[-1][2].update(seed_budget=300.,normalized=True,subsidy_cash=0.,
                                  shock_weight=.05,closing_risk=10.,flow_weight=0.,
                                  capacity=1.,band=1.,sweeps=3,rank_target=1.10)
                out[-1][2].update(auction=False,auction_pad=1.)
                out[-1][2].update(allocate=False,basis_guard=False)
                out[-1][2].update(local=False)
                out[-1][2].update(volume_priority=1.)
        assert len(out)==22
        return out
    raise ValueError(name)


def task(t):
    label,params,fname,seed,kw=t
    settings=dict(kw)
    kw=dict(kw)
    zero_basis=kw.pop('zero_basis',False)
    phi_override=kw.pop('phi_override',None)
    parameters=dict(params)
    activity=parameters.pop('_activity',0)
    candidate=BOT
    if activity:
        from round4.analysis.harsh_r4_activity import ActivityDealer
        candidate=ActivityDealer;parameters['activity_power']=activity
    # Fail closed against accidentally evaluating holdout or the default replay.
    assert kw.get('source','synth')=='synth' or kw.get('split')=='dev'
    if kw.get('source')=='replay':
        # Read at most through dev; reserved rows never even enter process memory.
        with open(S.DATA,newline='') as fh:
            reader=csv.reader(fh);next(reader)
            import numpy as np
            S._CACHE['X']=np.array([[float(v) for v in row[3:]] for row in itertools.islice(reader,2401)])
        with open(S.RFQS,newline='') as fh:
            rfqs=list(itertools.islice(csv.DictReader(fh),240*50))
        start=S._window_start(seed,kw['intervals'],'dev')
        customers=S.HistoryCustomers.__new__(S.HistoryCustomers)
        S.ReplayCustomers.__init__(customers,rfqs,start_interval=start//S.TICKS,limit_offset=S.LIMIT_OFFSET)
        customers.scale=S.scale_table(kw['limit_mode']) if kw['limit_mode']=='vol' else None
        customers.cust_of={}
        kw=dict(kw,customers=customers)
    if phi_override is not None:
        q=S.params();q.pop('phi_j',None);q['phi']=float(phi_override)
    original=S.SynthPrices
    if zero_basis:
        assert kw.get('source','synth')=='synth'
        class ZeroBasis(original):
            def __init__(self,*args,**kwargs):
                super().__init__(*args,**kwargs)
                self.gap[:]=0.
        S.SynthPrices=ZeroBasis
    try:
        r=S.run_session([('candidate',candidate,parameters)]+field(fname),seed=seed,detail=False,**kw)
    finally:
        S.SynthPrices=original
    return dict(label=label,params=params,field=fname,seed=seed,settings=settings,
                dealers={k:{j:d[j] for j in ('pnl','extra','cust_notional','cust_trades','fees','penalties','max_call_ms','stopped','rejects')}
                         for k,d in r['dealers'].items()})


def aggregate(rows):
    table={k:(st.mean(r['dealers'][k]['pnl']+r['dealers'][k]['extra'] for r in rows),
              sum(r['dealers'][k]['cust_notional'] for r in rows),
              sum(r['dealers'][k]['cust_trades'] for r in rows)) for k in rows[0]['dealers']}
    a=score_round(table,1000,True)['candidate'];b=P.score_round(table)['candidate']
    pnls=[r['dealers']['candidate']['pnl'] for r in rows]
    scores=dict(linear=a['total'],quadratic=b['total'],pnl_points_linear=a['pts_pnl'],
                volume_points_linear=a['pts_volume'],orders_points_linear=a['pts_orders'],
                pnl_rank=b['rk_pnl'],volume_rank=b['rk_vol'],orders_rank=b['rk_ord'],
                mean_pnl=st.mean(pnls),pnl_se=st.stdev(pnls)/len(pnls)**.5 if len(pnls)>1 else 0,
                min_session_pnl=min(pnls),orders=table['candidate'][2]/len(rows),
                notional=table['candidate'][1]/len(rows),
                fees=st.mean(r['dealers']['candidate']['fees'] for r in rows),
                penalties=sum(r['dealers']['candidate']['penalties'] for r in rows),
                stops=sum(bool(r['dealers']['candidate']['stopped']) for r in rows),
                rejects=sum(sum(r['dealers']['candidate']['rejects'].values()) for r in rows),
                max_call_ms=max(r['dealers']['candidate']['max_call_ms'] for r in rows),sessions=len(rows))
    # Show the entire field, including bots that beat us; no selective rival reporting.
    linear=score_round(table,1000,True);quadratic=P.score_round(table)
    scores['leaderboard']=[dict(team=k,mean_pnl=table[k][0],notional=table[k][1]/len(rows),
                                orders=table[k][2]/len(rows),linear=linear[k]['total'],
                                quadratic=quadratic[k]['total'],pnl_rank=quadratic[k]['rk_pnl'],
                                volume_rank=quadratic[k]['rk_vol'],orders_rank=quadratic[k]['rk_ord'])
                            for k in sorted(table,key=lambda k:-linear[k]['total'])]
    return scores


def variants(stage):
    if stage=='book':
        return {f'h{h}_r{r:g}':dict(horizon=h,risk=r) for h in (2.,6.,12.,24.) for r in (.000001,.00001,.0001)}
    if stage=='quote':
        base=json.loads((ROOT/'round4/analysis/harsh_r4_selected.json').read_text())
        return {f'q{o}_v{v}_x{x}':dict(base,subsidy_order=o,subsidy_volume=v,exchange_weight=x)
                for o,v in ((1.,.2),(2.5,.4),(5.,.8),(8.,1.2)) for x in (0.,.5,1.)}
    if stage=='risk':
        base=json.loads((ROOT/'round4/analysis/harsh_r4_selected.json').read_text())
        return {f'shock{w}_close{c}':dict(base,shock_weight=w,closing_risk=c)
                for w in (0.,.05,.5) for c in (1.,10.,100.)}
    if stage=='finalists':
        base=json.loads((ROOT/'round4/analysis/harsh_r4_selected.json').read_text())
        return {f'q{o}_f{f}':dict(base,subsidy_order=o,subsidy_volume=v,exchange_weight=x,spend_fraction=f)
                for o,v,x in ((1.,.2,0.),(2.5,.4,.5),(5.,.8,.5),(8.,1.2,.5)) for f in (.2,.45,.75)}
    if stage=='confirm':
        base=json.loads((ROOT/'round4/analysis/harsh_r4_selected.json').read_text())
        return dict(selected=base,safer=dict(base,risk=.0003),faster=dict(base,horizon=6.),
                    risk_neutral=dict(base,risk=.00001),raw_learner=dict(base,normalized=False),
                    no_learner=dict(base,learn=False),flow=dict(base,flow_weight=.003),
                    shock_guard=dict(base,shock_weight=.5,closing_risk=100.))
    if stage=='cash':
        base=json.loads((ROOT/'round4/analysis/harsh_r4_selected.json').read_text())
        return {f'volorder{o}_cash{cash}':dict(base,subsidy_order=o,subsidy_cash=cash)
                for o,cash in ((0.,2.),(0.,4.),(0.,8.),(0.,12.),(1.,2.),(1.,4.),(1.,8.),
                               (2.5,2.),(2.5,4.),(2.5,8.))}
    if stage=='auction':
        base=json.loads((ROOT/'round4/analysis/harsh_r4_selected.json').read_text())
        return {f'fund{f}_pad{pad}':dict(base,auction=True,spend_fraction=f,auction_pad=pad)
                for f in (.15,.25,.4) for pad in (0.,1.,3.)}
    if stage=='allocate':
        base=json.loads((ROOT/'round4/analysis/harsh_r4_selected.json').read_text())
        return {f'risk{r}_allocate{alloc}':dict(base,auction=True,auction_pad=1.,
                                             spend_fraction=.4,risk=r,allocate=alloc,basis_guard=True)
                for r in (.000001,.00001,.0001) for alloc in (False,True)}
    if stage=='local':
        base=json.loads((ROOT/'round4/analysis/harsh_r4_selected.json').read_text())
        return {f'fund{f}_local{local}':dict(base,auction=True,auction_pad=1.,spend_fraction=f,
                                           risk=.0001,allocate=True,basis_guard=True,local=local)
                for f in (.25,.4) for local in (False,True)}
    if stage=='priority':
        base=json.loads((ROOT/'round4/analysis/harsh_r4_selected.json').read_text())
        return {f'priority{v}':dict(base,auction=True,auction_pad=1.,spend_fraction=.4,risk=.0001,
                                   allocate=True,basis_guard=True,local=True,volume_priority=v)
                for v in (1.,3.,0.)}
    if stage=='activity':
        base=json.loads((ROOT/'round4/analysis/harsh_r4_selected.json').read_text())
        return {f'power{power}':dict(base,_activity=power) for power in (0.,1.,2.)}
    raise ValueError(stage)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('mode',choices=['screen','verify','dev'])
    ap.add_argument('--stage',default='book');ap.add_argument('--sessions',type=int,default=100)
    ap.add_argument('--jobs',type=int,default=12);ap.add_argument('--seed',type=int,default=11000)
    ap.add_argument('--field',default='mixed');ap.add_argument('--stress',default='default')
    ap.add_argument('--output',required=True);ap.add_argument('--params',default='{}')
    args=ap.parse_args();tasks=[]
    variants_=variants(args.stage) if args.mode=='screen' else {'frozen':json.loads(args.params)}
    fields=args.field.split(',')
    for fname in fields:
        for label,prm in variants_.items():
            for n in range(args.sessions):
                kw=dict(intervals=100,rfqs=50,source='synth',customers='default',limit_mode='abs')
                if args.mode=='dev':kw.update(intervals=45,source='replay',split='dev')
                if args.stress=='strong':kw['customers']='strong'
                elif args.stress=='vol':kw['limit_mode']='vol'
                elif args.stress=='small_gaps':kw.update(gap_mult=.25,vol_mult=1.5,customers='strong')
                elif args.stress=='zero_gaps':kw.update(gap_mult=0.,customers='clean')
                elif args.stress=='short10':kw.update(intervals=10)
                elif args.stress=='short30':kw.update(intervals=30)
                elif args.stress=='phi_walk':kw.update(phi_override=1.0)
                elif args.stress=='phi_slow':kw.update(phi_override=.985)
                elif args.stress=='phi_fast':kw.update(phi_override=.8)
                elif args.stress=='heavy':kw.update(vol_mult=2.,gap_mult=.5,customers='strong')
                tasks.append((label+('@'+fname if len(fields)>1 else ''),prm,fname,args.seed+n,kw))
    rows=[];start=time.time();print(f'{len(tasks)} sessions, {args.jobs} workers; {args.mode}/{args.stage}',flush=True)
    path=ROOT/args.output;path.parent.mkdir(parents=True,exist_ok=True)
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        futures=[pool.submit(task,t) for t in tasks]
        for f in as_completed(futures):
            rows.append(f.result())
            if len(rows)%max(1,len(tasks)//20)==0:print(f'{len(rows)}/{len(tasks)} elapsed {time.time()-start:.0f}s',flush=True)
    groups={}
    for r in rows:groups.setdefault(r['label'],[]).append(r)
    summaries={k:aggregate(v) for k,v in groups.items()}
    report=dict(mode=args.mode,stage=args.stage,fit_rows=[0,1800],holdout_used=False,seed=args.seed,
                strategy_sha256=hashlib.sha256((ROOT/BOT).read_bytes()).hexdigest(),
                field=args.field,stress=args.stress,elapsed=time.time()-start,params=variants_,summary=summaries,raw=rows)
    path.write_text(json.dumps(report,indent=2)+'\n')
    for k,v in sorted(summaries.items(),key=lambda kv:-(kv[1]['linear']+kv[1]['quadratic'])):
        print(k,json.dumps({a:b for a,b in v.items() if a!='leaderboard'}),flush=True)


if __name__=='__main__':main()

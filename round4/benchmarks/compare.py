"""Shared, rotated 23-seat comparisons; raw per-session results and both scores."""
import argparse, json, statistics, hashlib
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from round4.sim import r4sim as S, points as P
from round4.sim.arena import scores

def task(t):
    pop,seed,profiles,gap=t
    bots=[(name,path,prm) for name,path,prm in profiles]+P.population(pop,n=23-len(profiles),income=200.)
    k=seed%23; bots=bots[k:]+bots[:k]
    r=S.run_session(bots,seed=seed,intervals=100,source='synth',gap_mult=gap,detail=False)
    return pop,seed,r

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--sessions',type=int,default=3);ap.add_argument('--seed',type=int,default=810000);ap.add_argument('--jobs',type=int,default=4);ap.add_argument('--output',required=True);ap.add_argument('--profiles',required=True);ap.add_argument('--gap',type=float,default=1.);a=ap.parse_args()
    profiles=json.loads(Path(a.profiles).read_text());tasks=[(p,a.seed+i,profiles,a.gap) for p in ['competitive','volwar','hogwar'] for i in range(a.sessions)]
    out=[]
    with ProcessPoolExecutor(max_workers=a.jobs) as ex:
        for r in ex.map(task,tasks):
            out.append(r);print(f'{len(out)}/{len(tasks)}',flush=True)
    record={'sessions':out,'profiles':profiles,'gap':a.gap,'hashes':{p:hashlib.sha256(Path(p).read_bytes()).hexdigest() for _,p,_ in profiles}}
    Path(a.output).write_text(json.dumps(record,default=str))
    for pop in ['competitive','volwar','hogwar']:
        rows=[r['dealers'] for p,_,r in out if p==pop];table={n:(statistics.mean(r[n]['pnl']+r[n]['extra'] for r in rows),sum(r[n]['cust_notional'] for r in rows),sum(r[n]['cust_trades'] for r in rows)) for n in rows[0]}
        pts=P.score_round(table)
        for n,_,_ in profiles:print(pop,n,table[n],pts[n]['total'],flush=True)
if __name__=='__main__':main()

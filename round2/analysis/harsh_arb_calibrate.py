"""Fast paired calibration of the neutral exchange book, without customer flow."""
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
import json
from pathlib import Path
import statistics as st
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from round2.sim.r2sim import r2_products, synthetic_rows
from round2.strategies.harsh_r2_v1 import Dealer, fair_values


def trial(task):
    h, frac, seed=task
    bot=Dealer(hysteresis=h,arb_fraction=frac)
    rows=synthetic_rows(seed)
    specs={p.product_id:asdict(p) for p in r2_products(rows[0])}
    pos={k:0 for k in 'ABCDE'}
    cash=0.
    fees=0.
    for i,px in enumerate(rows[:204]):
        m=dict(products=specs,prices=px,closing=i>=200,interval_id=min(20,i//10+1))
        target=bot._target(m,pos)
        for k in pos:
            delta=target[k]-pos[k]
            f=specs[k]['fee_per_unit']*abs(delta)
            cash-=delta*px[k]+f
            fees+=f
        pos=target
    fv=fair_values(rows[203])
    pnl=cash+sum(pos[k]*fv[k] for k in pos)
    return h,frac,seed,pnl,fees


if __name__=='__main__':
    hs=[.5,.75,1.,1.25,1.5,2.,2.5,3.,4.]
    tasks=[(h,1.,21001+i) for h in hs for i in range(50)]
    with ProcessPoolExecutor(max_workers=6) as pool:
        rows=list(pool.map(trial,tasks,chunksize=5))
    out={}
    for h in hs:
        rs=[r for r in rows if r[0]==h]
        pnl=[r[3] for r in rs]
        out[str(h)]={'mean':st.mean(pnl),'sd':st.pstdev(pnl),
                     'se':st.stdev(pnl)/len(pnl)**.5,'min':min(pnl),
                     'fees':st.mean(r[4] for r in rs)}
    p=ROOT/'out/harsh_r2/arb_calibration.json'
    p.write_text(json.dumps({'summary':out,'rows':rows},indent=2))
    print(json.dumps(out,indent=2),flush=True)

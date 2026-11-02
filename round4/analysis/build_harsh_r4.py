"""Compile public settlement rules and TRAIN ONLY (rows 0..1800) statistics.

No dev/holdout price or RFQ rows are consumed, even by the CSV reader.
Run from the repository root; regenerates the marked model block deterministically.
"""
import csv
import hashlib
import itertools
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from round4.sim import r4sim as S


def build():
    with open(S.DATA, newline="") as fh:
        rows = list(itertools.islice(csv.DictReader(fh), 1801))
    x = np.array([[float(r[k]) for k in S.PIDS] for r in rows])
    ret = np.diff(np.log(x[:, :30]), axis=0)
    sig = ret.std(0)
    # Preserve primitive shock identity across every descendant, without rounding.
    noise = np.zeros((200, 30))
    primitive = 0
    for p, (parents, _, draws) in S.RULE_TEXT.items():
        i = S.IDX[p]
        for parent, weight in parents.items():
            noise[i] += weight * noise[S.IDX[parent]]
        for lo, hi in draws:
            noise[i, primitive] = (hi-lo) / np.sqrt(12)
            primitive += 1
    gaps = x - x[:, :30] @ S.W.T - S.CVEC
    gj = gaps[:, 30:]
    phi = np.sum(gj[1:]*gj[:-1], axis=0)/np.sum(gj[:-1]**2, axis=0)
    phi = np.clip(.5*phi+.5*np.median(phi), .7, .98)
    inn = (gj[1:]-gj[:-1]*phi).std(0)
    model = dict(weights=[[(int(j), float(w)) for j,w in enumerate(v) if w] for v in S.W],
                 constants=S.CVEC.tolist(),
                 noise=[[(int(j),float(w)) for j,w in enumerate(v) if w] for v in noise],
                 sigma=sig.tolist(), phi=[0.]*30+phi.tolist(),
                 gap_var=[.0001]*30+(inn**2/(1-phi**2)).tolist(),
                 fit_rows=[0,1800])
    vr = {str(h): float(np.mean(np.var(np.log(x[h:,:30]/x[:-h,:30]),axis=0)/(h*sig**2)))
          for h in (10,50,100,300)}
    momentum = {}
    for hl in (10,20,50):
        lam=2**(-1/hl); m=np.zeros(30); cross=[]
        for t,r in enumerate(ret):
            if t>100: cross.append((m.copy(),r))
            m=lam*m+(1-lam)*r
        a,b=np.array([v[0] for v in cross]),np.array([v[1] for v in cross])
        momentum[str(hl)]=[float(np.corrcoef(a[:,i],b[:,i])[0,1]*np.sqrt(len(a))) for i in range(30)]
    # Cross-asset lead/lag is exploratory train evidence, never a test fit.
    corr=np.corrcoef(ret.T); lag=np.corrcoef(ret[:-1].T,ret[1:].T)[:30,30:]
    markouts={}
    from r4.r4_participant import CUSTOMER_TYPES
    with open(S.RFQS,newline="") as fh:
        rfqs=list(itertools.takewhile(lambda r:int(r['interval_id'])<=180,csv.DictReader(fh)))
    fair=x[:,:30]@S.W.T+S.CVEC
    for typ in ('smart','dumb','normal'):
        for h in (10,30,50):
            vals=[]
            for o in rfqs:
                t=(int(o['interval_id'])-1)*10;i=S.IDX[o['product_id']]
                if CUSTOMER_TYPES[o['customer_id']]!=typ or t+h>=len(x):continue
                sd=np.linalg.norm(S.W[i]*x[t,:30]*sig)
                vals.append((1 if o['side']=='BUY' else -1)*(fair[t+h,i]-fair[t,i])/sd)
            a=np.array(vals)
            markouts[f'{typ}_{h}']=dict(n=len(a),mean=float(a.mean()),naive_t=float(a.mean()/a.std()*np.sqrt(len(a))))
    report=dict(fit_rows=[0,1800],rfq_intervals=[1,180],test_data_used=False,
                train_sha256=hashlib.sha256(x.tobytes()).hexdigest(),variance_ratios=vr,
                sigma_range=[float(sig.min()),float(np.median(sig)),float(sig.max())],
                momentum_t=momentum,cross_corr_mean=float(corr[np.triu_indices(30,1)].mean()),
                cross_corr_sd=float(corr[np.triu_indices(30,1)].std()),
                lead_lag_max_abs=float(abs(lag).max()),gap_phi_median=float(np.median(phi)),
                gap_sd_median=float(np.median(gj.std(0))),markouts=markouts,
                note='RFQs overlap: naive markout t statistics overstate independent evidence.')
    bot=ROOT/'round4/strategies/harsh_r4_v1.py'
    text=bot.read_text(encoding='utf-8')
    before,tail=text.split('# BEGIN MODEL\n'); _,after=tail.split('# END MODEL\n')
    bot.write_text(before+'# BEGIN MODEL\nMODEL = '+repr(model)+'\n# END MODEL\n'+after,encoding='utf-8')
    path=ROOT/'round4/analysis/harsh_r4_train.json'
    path.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k not in ('momentum_t','markouts')},indent=2))
    print(json.dumps(markouts,indent=2))


if __name__=='__main__':build()

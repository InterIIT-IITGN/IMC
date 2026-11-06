"""Descriptive R5 study. Training prefix only; no customer labels selected."""
from collections import Counter
import json
import numpy as np
from round5.analysis.data import ROOT,prices,rfqs
from round4.analysis.formulas import compile_rules
from r5.r5_exchange import PRODUCT_SPECS

def main():
    f=compile_rules(ROOT/'r5/r5_settlement_rules.csv');ids=f['ids'];nr=len(f['roots']);ix={k:i for i,k in enumerate(ids)}
    X=np.array([[r[k] for k in ids] for r in prices('train')]);B=X[:,:nr];ret=np.diff(np.log(B),axis=0);sig=ret.std(0)
    fair=B@f['W'].T+f['c'];gap=X-fair;corr=np.corrcoef(ret,rowvar=False);off=corr[np.triu_indices(nr,1)]
    rows=rfqs('train');qty=Counter(r['quantity'] for r in rows);cust=Counter(r['customer_id'] for r in rows);prod=Counter(r['product_id'] for r in rows)
    mom=np.zeros_like(B);lam=.5**(1/15)
    for t in range(1,len(B)):mom[t]=lam*mom[t-1]+(1-lam)*ret[t-1]
    block_edges=[0,450,900,1350,1801];customer={};counts=Counter()
    # Normalize by per-tick formula root volatility, excluding random settlement.
    vol=np.maximum(.01,np.sqrt((f['W']**2)@((B[0]*sig)**2)))
    for r in rows:
        i=ix[r['product_id']];tm=(int(r['interval_id'])-1)*10+9;side=1 if r['side']=='BUY' else -1
        if tm>=len(X):continue
        b=next(j for j in range(4) if block_edges[j]<=tm<block_edges[j+1]);cid=r['customer_id']
        customer.setdefault(cid,{h:[[] for _ in range(4)] for h in [1,10,30]})
        counts[(cid,r['side'])]+=1
        for h in [1,10,30]:
            if tm+h>=block_edges[b+1]:continue
            customer[cid][h][b].append((side*(fair[tm+h,i]-fair[tm,i])/vol[i],side*(X[tm+h,i]-X[tm,i])/vol[i]))
    customer_report={}
    for cid,hs in customer.items():
        customer_report[cid]={'rfqs':cust[cid],'buy_fraction':counts[(cid,'BUY')]/cust[cid],'markouts':{}}
        for h,blocks in hs.items():
            allv=np.array([v for a in blocks for v in a]);means=[float(np.mean([x[0] for x in b])) if b else None for b in blocks]
            customer_report[cid]['markouts'][h]={'n':len(allv),'fair_mean_tick_sd':float(allv[:,0].mean()),'exchange_mean_tick_sd':float(allv[:,1].mean()),'fair_block_means':means,'consistent_nonzero_sign':all(x>0 for x in means if x is not None) or all(x<0 for x in means if x is not None)}
    phi=np.array(json.loads((ROOT/'round5/reports/model.json').read_text())['phi'])
    derived=range(nr,len(ids));shock=np.linalg.norm(f['N'],axis=1);penalty=np.array([PRODUCT_SPECS[k]['breach_penalty_per_unit'] for k in ids])
    top=lambda a,n=8:[{'product':ids[i],'value':float(a[i])} for i in np.argsort(a)[-n:][::-1]]
    depths={k:0 for k in f['roots']}
    for k in ids[nr:]:depths[k]=1+max([depths[j] for j in f['local'][k] if j in depths] or [0])
    gain=[]
    for lo,hi in [(100,850),(950,1750)]:
        a=mom[lo:hi];y=np.log(B[lo+10:hi+10]/B[lo:hi])/10
        gain.append(np.sum(a*y,axis=0)/np.maximum(1e-12,np.sum(a*a,axis=0)))
    r={'split':'train only: price0..1800, RFQ1..180','counts':{'products':len(ids),'roots':nr,'primitive_shocks':len(f['shocks']),'rows':len(X),'rfqs':len(rows),'customers':len(cust),'qty_counts':dict(qty),'customer_counts':dict(cust),'product_rfq_count_min_max':[min(prod.values()),max(prod.values())]},'root_return_corr':{'off_diagonal_mean':float(off.mean()),'sd':float(off.std()),'maximum_absolute':float(abs(off).max())},'root_sigma_quantiles':np.quantile(sig,[0,.25,.5,.75,1]).tolist(),'root_drift_per_tick_mean':float(ret.mean()),'momentum_10tick_regression':{'half_life':15,'median_beta_blocks':[float(np.median(x)) for x in gain],'same_positive_sign_count':int(np.sum((gain[0]>0)&(gain[1]>0))),'warning':'Descriptive overlapping labels, not causal/predictive evidence'},'derived_gap':{'phi_quantiles':np.quantile(phi[nr:],[0,.25,.5,.75,1]).tolist(),'median_half_life_ticks':float(np.median(np.log(.5)/np.log(phi[nr:]))),'stationary_sd_quantiles':np.quantile(gap[:,nr:].std(0),[0,.25,.5,.75,1]).tolist(),'mean_gap_quantiles':np.quantile(gap[:,nr:].mean(0),[0,.25,.5,.75,1]).tolist()},'graph':{'max_depth':max(depths.values()),'max_root_legs':int(np.max(np.sum(f['W']!=0,axis=1))),'max_primitive_shocks_in_product':int(np.max(np.sum(f['N']!=0,axis=1)))},'largest_settlement_random_sd':top(shock),'highest_penalties_per_unit':top(penalty),'customer_markouts':customer_report,'warnings':['No customer type is enabled from this exploratory study.','Overlapping RFQs, shared roots and multiple comparisons prevent treating block signs or naive standard errors as proof of informed trading.','Settlement-shock variance is shared across descendants and is not exchange return volatility.']}
    out=ROOT/'round5/reports';(out/'data_study.json').write_text(json.dumps(r,indent=2)+'\n')
    lines=['# R5 training-data study, 5 November 2026 IST','', 'Only price rows0..1800 and RFQ intervals1..180 were consumed. No holdout data, development statistics or future labels enter this study. It is descriptive research; no new strategy parameter or customer label was selected.', '',f"- Dimensions: {len(ids)}products, {nr}roots, {len(f['shocks'])}primitive shocks, {len(rows)}RFQs from {len(cust)}customers.", f"- Root log-return correlation: mean {off.mean():.4f}, SD {off.std():.4f}, largest absolute pair {abs(off).max():.4f}. Individual extremes among many pairs do not establish predictive lead/lag.",f"- Root tick volatility range: {sig.min():.5f} to {sig.max():.5f}. Existing training report has variance ratios near1; no momentum book is enabled.",f"- Median total-gap phi {np.median(phi[nr:]):.4f}, half-life {r['derived_gap']['median_half_life_ticks']:.2f}ticks. Median exchange-gap SD {np.median(gap[:,nr:].std(0)):.4f}price units.",f"- Formula graph maximum depth {max(depths.values())}; up to {r['graph']['max_root_legs']}root legs and {r['graph']['max_primitive_shocks_in_product']}shared shocks per product.",f"- Largest settlement random SD: {top(shock,1)[0]}. Highest breach penalty/unit: {top(penalty,1)[0]}.", '', '## Customer signed30-tick markouts','', 'Positive means the fair price moved in the customer’s direction. Formula-fair markouts exclude transient exchange-gap changes. Four chronological block means help expose unstable directions but do not establish customer types. Units are initial per-tick formula SD.', '', '| Customer | RFQs | Fair mean | Exchange mean | Four fair block means |','|---|---:|---:|---:|---|']
    for cid,v in sorted(customer_report.items()):
        z=v['markouts'][30];lines.append(f"| {cid} | {v['rfqs']} | {z['fair_mean_tick_sd']:.3f} | {z['exchange_mean_tick_sd']:.3f} | {', '.join(f'{x:.3f}' for x in z['fair_block_means'])} |")
    lines+=['','## Implications / remaining uncertainty','', 'Use live spec limits and prioritise the costliest repairs under the200action cap. Model shared shock risk explicitly; a large formula gap is not guaranteed profit. Formula pricing and a cautious gap book are a starting hypothesis. Customer classification needs more robust blocked analysis and costs/markout checks before trading on it. No R4customer identities transfer automatically. No hidden customer limit prices are in the history. Stress smaller/non-reverting gaps and concentrated100-RFQ flow before claiming robustness.']
    (out/'DATA_STUDY.md').write_text('\n'.join(lines)+'\n');print(json.dumps({k:r[k] for k in ['root_return_corr','derived_gap','graph']},indent=2))
if __name__=='__main__':main()

import sys,glob,numpy as np,pandas as pd
sys.path.insert(0,sys.argv[1])  # repo root, for round4.analysis.rules
from round4.analysis.rules import parse_rules
def resolve(rules):
    cache={}
    def go(p):
        if p in cache: return cache[p]
        if p not in rules: cache[p]=({p:1.0},0.0,0.0); return cache[p]
        t,c,v=rules[p]; legs={}
        for q,w in t.items():
            lq,cq,vq=go(q)
            for k,x in lq.items(): legs[k]=legs.get(k,0)+w*x
            c+=w*cq; v+=w*w*vq
        cache[p]=(legs,c,v); return cache[p]
    for p in rules: go(p)
    return cache
def study(X,P,rules,label,nb):
    R=resolve(rules); idx={p:i for i,p in enumerate(P)}
    form=[p for p in P if p in rules]
    G=np.zeros((len(X),len(form))); G1=np.zeros_like(G)
    for j,p in enumerate(form):
        legs,c,v=R[p]; G[:,j]=X[:,idx[p]]-(c+sum(w*X[:,idx[k]] for k,w in legs.items()))
        t,c1,_=rules[p]; G1[:,j]=X[:,idx[p]]-(c1+sum(w*X[:,idx[k]] for k,w in t.items()))
    ac=lambda M,l=1:np.nanmedian([np.corrcoef(M[l:,j],M[:-l,j])[0,1] for j in range(M.shape[1])])
    print(f'{label}: resolved gap sd(med) {np.median(G.std(0)):.3f} ac1 {ac(G):.3f} ac5 {ac(G,5):.3f} | one-level gap sd {np.median(G1.std(0)):.3f} ac1 {ac(G1):.3f}')
    # gap change: does the gap close by formula moving or by base moving?
    dP=np.diff(X,axis=0); base=[f'P{i:03d}' for i in range(1,nb+1)]
    W=np.zeros((len(form),nb))
    for j,p in enumerate(form):
        for k,w in R[p][0].items(): W[j,int(k[1:])-1]=w
    sig=-(G[:-1]/G.std(0))@W   # if formula rich (gap>0) -> base expected up? sign check
    cs=[np.corrcoef(sig[:,b],dP[:,idx[base[b]]])[0,1] for b in range(nb)]
    fp=np.array([idx[p] for p in form])
    cf=np.nanmedian([np.corrcoef(G[:-1,j],dP[:,fp[j]])[0,1] for j in range(len(form))])
    print(f'   corr(-gap signal, next base move) median {np.nanmedian(cs):.3f};  corr(gap, next formula move) {cf:.3f}')
    # fraction of per-tick |gap| exceeding 2*fee... rough: gap/price
    print('   rand sd median %.2f, n formula %d, max depth legs %d'%(np.median([np.sqrt(R[p][2]) for p in form]),len(form),max(len(R[p][0]) for p in form)))
    fee_like=np.abs(G).mean(0); print('   mean |gap| median %.3f'%np.median(fee_like))
    return G
root=sys.argv[1]
r4=parse_rules(root+'/r4/r4_settlement_rules.csv'); P4=[f'P{i:03d}' for i in range(1,201)]
d=pd.read_csv(root+'/r4/r4_data.csv'); study(d[P4].values,P4,r4,'R4 history',30)
for f in []:
    e=pd.read_csv(f); study(e[P4].values,P4,r4,'R4 live '+f[-30:-20],30)
r5=parse_rules(root+'/r5/r5_settlement_rules.csv'); P5=[f'P{i:03d}' for i in range(1,301)]
d=pd.read_csv(root+'/r5/r5_data.csv'); study(d[P5].values,P5,r5,'R5 history',50)

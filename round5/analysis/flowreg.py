import sys, os; sys.path.insert(0,"."); sys.path.insert(0,"C:/Users/BHAVAY~1/AppData/Local/Temp/claude/c23d10e319972238/ebf78390-8206-47c9-a221-8c523eddb12d/scratchpad")
from replay import *
TY={c:1.0 for c in "AU3P WX2F ZE1K".split()}; TY.update({c:-1.0 for c in "CJ4N DQ2W RT3B".split()})
ss=[s for s in range(1,101) if os.path.exists(f"r4/sessions/session_{s}/trades.csv")][:40]
def build(hl):
    out=[]
    for s in ss:
        ex,sv=session(s); T=len(ex)
        rq=pd.read_csv(f"r4/sessions/session_{s}/rfq.csv",usecols=["interval_id","customer_id","product_id","customer_side","quantity"]); rq=rq[rq.interval_id<=100]
        F=np.zeros((100,30))
        for r in rq.itertuples():
            ty=TY.get(r.customer_id,0.0)
            if ty: F[r.interval_id-1]+=(1 if r.customer_side=="BUY" else -1)*ty*W[int(r.product_id[1:])-1]
        cum=np.zeros(30); fl=np.zeros((100,30))
        for k in range(100): cum=cum*0.5**(1/hl)+F[k]; fl[k]=cum
        out.append((ex,fl))
    return out
if __name__=="__main__":
    psd=np.diff(pd.read_csv("r4/r4_data.csv")[P].values[:1800],axis=0).std(axis=0)
    for hl in (2,8,30):
        data=build(hl)
        for h in (10,30,100):
            Y=[];G=[];Fp=[]
            for ex,fl in data:
                T=len(ex); gap=(ex[:,:30]@W.T+C-ex)[:,30:]
                for k in range(3,98):
                    t=k*10
                    if t+h>=T: continue
                    Y.append((ex[t+h,30:]-ex[t,30:])/psd[30:]); G.append(gap[t]/psd[30:]); Fp.append((W[30:]@fl[k])/ (psd[30:]/np.maximum(np.abs(W[30:]).sum(axis=1),1e-9)) * 0+ (W[30:]@fl[k]))
            Y=np.concatenate(Y); G=np.concatenate(G); Fp=np.concatenate(Fp)
            # normalise flow projection per product by its own sd so coefficient is comparable
            A=np.c_[G,Fp,np.ones(len(G))]; b,*_=np.linalg.lstsq(A,Y,rcond=None)
            res=Y-A@b; se=np.sqrt(res.var()/len(Y)/np.var(Fp)) 
            print("hl",hl,"h",h,"coef gap %.3f flow %.4f (t~%.1f) flow-sd units %.3f"%(b[0],b[1],b[1]/se, b[1]*Fp.std()),flush=True)

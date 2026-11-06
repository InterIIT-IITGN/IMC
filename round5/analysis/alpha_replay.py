import sys, os; sys.path.insert(0,"."); sys.path.insert(0,"C:/Users/BHAVAY~1/AppData/Local/Temp/claude/c23d10e319972238/ebf78390-8206-47c9-a221-8c523eddb12d/scratchpad")
from replay import *
from flowreg import TY
psd=np.diff(pd.read_csv("r4/r4_data.csv")[P].values[:1800],axis=0).std(axis=0)
def prep(s):
    ex,sv=session(s); rq=pd.read_csv(f"r4/sessions/session_{s}/rfq.csv",usecols=["interval_id","customer_id","product_id","customer_side","quantity"]); rq=rq[rq.interval_id<=100]
    F=np.zeros((100,30))
    for r in rq.itertuples():
        ty=TY.get(r.customer_id,0.0)
        if ty: F[r.interval_id-1]+=(1 if r.customer_side=="BUY" else -1)*ty*W[int(r.product_id[1:])-1]
    return ex,sv,F
def run(ex,sv,F,flow_mult=1.0,hl=8,th=0.6,kf=1.0,bth=0.0,gcoef=0.873,bmult=1.0,fcoef=0.0004):
    T=len(ex); pos=np.zeros(200); cash=0; fees=0; cum=np.zeros(30); lam=0.5**(1/hl)
    fair=ex[:,:30]@W.T+C; gap=(fair-ex)[:,30:]
    thr=th*gsd+kf*fee[30:]
    for t in range(T):
        if t%10==0 and t//10<100: cum=cum*lam+F[t//10]
        closing=t>=T-3; hi=End if closing else Lim
        proj=W[30:]@cum
        al=gcoef*gap[t]+flow_mult*fcoef*psd[30:]*proj
        if closing: al=gap[t]
        tt=1.2*fee[30:] if closing else thr
        f=np.where(al>tt,hi[30:],np.where(al<-tt,-hi[30:],np.clip(pos[30:],-hi[30:],hi[30:])))
        tgt=np.zeros(200); tgt[30:]=f
        ab=bmult*fcoef*psd[:30]*cum
        tgt[:30]=np.where(ab>bth*psd[:30],hi[:30],np.where(ab<-bth*psd[:30],-hi[:30],0.0))
        d=tgt-pos; cash-=(d*ex[t]).sum(); fees+=(abs(d)*fee).sum(); pos=tgt
    return cash+(pos*sv).sum()-fees, abs(d).sum()
if __name__=="__main__":
    ss=[1,6,7,8,9,10,11,16,17,18]; D={s:prep(s) for s in ss}
    for kw in [dict(flow_mult=0),dict(flow_mult=0.5),dict(flow_mult=1),dict(flow_mult=2),dict(flow_mult=3),dict(flow_mult=1,hl=3),dict(flow_mult=1,hl=20),dict(flow_mult=2,bmult=0),dict(flow_mult=2,bmult=2)]:
        r=np.array([run(*D[s],**kw)[0] for s in ss]); print(kw,"PnL %.0f sd %.0f"%(r.mean(),r.std()),flush=True)

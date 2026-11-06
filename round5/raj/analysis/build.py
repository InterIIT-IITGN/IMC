"""Fit prefix-only R5 constants and port Harsh's tested R4 architecture."""
import hashlib,json
import numpy as np
from round5.analysis.data import ROOT,prices,rfqs
from round4.analysis.formulas import compile_rules

def main():
    f=compile_rules(ROOT/'r5/r5_settlement_rules.csv');n,nr=len(f['ids']),len(f['roots'])
    assert f['ids'][:nr]==f['roots']
    X=np.array([[v[k] for k in f['ids']] for v in prices()]);B=X[:,:nr]
    ret=np.diff(np.log(B),axis=0);sig=ret.std(0)
    gap=X-B@f['W'].T-f['c'];phi=np.ones(n)
    for i in range(nr,n):phi[i]=np.clip(np.dot(gap[:-1,i],gap[1:,i])/max(1e-10,np.dot(gap[:-1,i],gap[:-1,i])),.5,.995)
    sparse=lambda a:[[(int(j),float(v)) for j,v in enumerate(row) if v] for row in a]
    model={'weights':sparse(f['W']),'noise':sparse(f['N']),'constants':f['c'].tolist(),'sigma':sig.tolist(),'phi':phi.tolist(),'gap_var':gap.var(0).tolist(),'fit_rows':[0,1800],'ids':f['ids'],'root_count':nr,'shock_count':len(f['shocks'])}
    source=(ROOT/'round4/strategies/harsh_r4_v1.py').read_text();core=source[source.index('class Dealer:'):]
    core=core.replace("self.ids=tuple('P%03d'%i for i in range(1,201))", "self.ids=tuple(MODEL['ids']);self.n=len(self.ids);self.nroot=MODEL['root_count']")
    core=core.replace('np.zeros((200,30))','np.zeros((self.n,self.nroot))',1).replace('np.zeros((200,30))',"np.zeros((self.n,MODEL['shock_count']))",1)
    core=core.replace('np.zeros(30)','np.zeros(self.nroot)').replace('[:30]','[:self.nroot]').replace('[30:]','[self.nroot:]').replace('i<30','i<self.nroot').replace('range(200)','range(self.n)').replace('[::201]','[::self.n+1]')
    core=core.replace("self.types={'AU3P':1,'WX2F':1,'ZE1K':1,'CJ4N':-1,'DQ2W':-1,'RT3B':-1}","self.types={}  # R5 types unpublished; never reuse R4 identities")
    core=core.replace("self.rate_fee=arr('fee_rate',0)","self.rate_fee=arr('fee_rate',0);self.penalty=arr('breach_penalty_per_unit',0)")
    core=core.replace("(2 if breach else 1 if abs(target[i])<abs(pos[i]) else 0,qty*self.p[i])", "(2 if breach else 1 if abs(target[i])<abs(pos[i]) else 0, min(qty,max(0.,pos[i]-hi[i],lo[i]-pos[i]))*self.penalty[i],qty*self.p[i])")
    core=core.replace("        return trades[:200]", "        trades.sort(key=lambda t: float(market.get('products',{}).get(t[0],{}).get('breach_penalty_per_unit',0))*t[2],reverse=True)\n        return trades[:200]")
    header='"""R5 initial port of Harsh R4 architecture (3075d13). Training rows0..1800.\nUnconfirmed competition settings; not a selected final submission.\n"""\nimport math\nimport numpy as np\nfrom rfq.sdk import round_quote\n'
    target=ROOT/'round5/strategies/raj_r5_v1.py';target.write_text(header+'MODEL = '+repr(model)+'\n\n'+core)
    by={};sd=np.maximum(np.diff(X,axis=0).std(0),.01)
    for o in rfqs():
        i=f['ids'].index(o['product_id']);t=(int(o['interval_id'])-1)*10+9;h=10
        if t+h>=len(X):continue
        v=(1 if o['side']=='BUY' else -1)*(X[t+h,i]-X[t,i])/sd[i]
        by.setdefault(o['customer_id'],[]).append(float(v))
    report={'train_rows':[0,1800],'training_rfqs':18000,'products':n,'roots':nr,'primitive_shocks':len(f['shocks']),'root_sigma_range':[float(sig.min()),float(sig.max())],'median_total_gap_phi':float(np.median(phi[nr:])),'max_settlement_shock_sd':float(np.linalg.norm(f['N'],axis=1).max()),'variance_ratios':{h:float(np.median(np.var(np.log(B[h:]/B[:-h]),axis=0)/(h*np.var(ret,axis=0)))) for h in [10,50,100]},'customer_10tick_signed_markouts':{k:{'n':len(v),'mean':float(np.mean(v)),'naive_se':float(np.std(v)/len(v)**.5)} for k,v in by.items()},'customer_warning':'Overlapping observations; exploratory only. No types or flow coefficients enabled.','source_sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'train_values_sha256':hashlib.sha256(X.tobytes()).hexdigest()}
    (ROOT/'round5/reports/model.json').write_text(json.dumps(model)+'\n');(ROOT/'round5/reports/training.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items() if not k.startswith('customer')},indent=2))
if __name__=='__main__':main()

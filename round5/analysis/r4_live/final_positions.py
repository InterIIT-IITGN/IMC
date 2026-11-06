import sys,glob,os,pandas as pd,numpy as np
R=sys.argv[1]
fp=pd.concat([pd.read_csv(f) for f in glob.glob(R+'/sessions/*/final_pnl.csv')])
print('sessions',fp.session.nunique(),'teams',fp.team.nunique())
g=fp.groupby('team').pnl.agg(['mean','std','min','count']).sort_values('mean',ascending=False)
print(g.round(0))
# price paths: same across sessions?
eps=sorted(glob.glob(R+'/sessions/*/exchange_prices.csv'))
d=pd.read_csv(R+'/r4_data.csv')
base=[f'P{i:03d}' for i in range(1,31)]
for f in eps[:4]:
    e=pd.read_csv(f); print(os.path.basename(os.path.dirname(f)),len(e),e.interval_id.max(), e[base].iloc[0].values[:3], e[base].iloc[-1].values[:3])
print('data first',d[base].iloc[0].values[:3],'last',d[base].iloc[-1].values[:3], len(d))
# do final drifts agree across sessions?
ch=[]
for f in eps:
    e=pd.read_csv(f); ch.append(np.sign(e[base].iloc[-1].values-e[base].iloc[0].values))
ch=np.array(ch); print('mean sign of session move per base product:',np.round(ch.mean(0),2))
dd=np.sign(d[base].iloc[-1].values-d[base].iloc[0].values); print('history sign:',dd.astype(int))
# top team position vs drift
s=fp[fp.team==7669][['session']+[f'position_{p}' for p in base]]
print('7669 mean base positions',np.round(s.iloc[:,1:].mean().values,0))
for t in [3089,5709,7669,2152]:
    s=fp[fp.team==t][[f'position_{p}' for p in base]].values
    print(t,'corr sign pos vs history drift',np.round((np.sign(s)*dd).mean(),2),'mean |pos|',np.abs(s).mean().round(1))

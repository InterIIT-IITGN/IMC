import sys,glob,os,pandas as pd,numpy as np
R=sys.argv[1]; rows=[]
for f in sorted(glob.glob(R+'/sessions/*/trades.csv')):
    t=pd.read_csv(f,usecols=['session','team','interval_id','counterparty','customer_id','product_id','side','customer_side','quantity','price','reference_price'])
    t=t[t.counterparty!='exchange']; rows.append(t)
C=pd.concat(rows); C.to_parquet if False else None
C['ds']=np.where(C.side=='BUY',1,-1)
C['edge']=-C.ds*(C.price-C.reference_price)       # dealer edge per unit vs exchange price
C['bps']=C.edge/C.reference_price*1e4
C['base']=C.product_id.str[1:].astype(int)<=30
typ={'AU3P':'smart','WX2F':'smart','ZE1K':'smart','CJ4N':'dumb','DQ2W':'dumb','RT3B':'dumb'}
C['ctype']=C.customer_id.map(typ).fillna('normal')
C.to_csv(sys.argv[2],index=False)
n=C.session.nunique(); print('sessions',n,'customer fills',len(C))
pd.set_option('display.width',300); pd.set_option('display.max_columns',40)
g=C.groupby('team').agg(fills=('edge','size'),units=('quantity','sum'),edge_u=('edge','mean'),bps_mean=('bps','mean'),bps_p10=('bps',lambda x:x.quantile(.1)),bps_med=('bps','median'),bps_p90=('bps',lambda x:x.quantile(.9)))
g['fills']/=n; g['units']/=n
print(g.sort_values('fills',ascending=False).round(2))
big=g[g.fills>50].index
print('\nmedian bps by size, top flow teams'); print(C[C.team.isin(big)].pivot_table(index='team',columns='quantity',values='bps',aggfunc='median').round(1))
print('\nmedian bps by customer type'); print(C[C.team.isin(big)].pivot_table(index='team',columns='ctype',values='bps',aggfunc='median').round(1))
print('\nfills share by customer type'); print(C[C.team.isin(big)].pivot_table(index='team',columns='ctype',values='edge',aggfunc='size').div(n).round(0))
print('\nmedian bps base vs formula'); print(C[C.team.isin(big)].pivot_table(index='team',columns='base',values='bps',aggfunc='median').round(1))

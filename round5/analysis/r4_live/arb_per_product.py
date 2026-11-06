import sys,glob,os,pandas as pd,numpy as np
R=sys.argv[1]; rows=[]
for f in sorted(glob.glob(R+'/sessions/*/trades.csv')):
    d=os.path.dirname(f)
    if not os.path.exists(d+'/settlement_value.csv'): continue
    t=pd.read_csv(f,usecols=['team','counterparty','product_id','side','quantity','price','fee'])
    t=t[t.team.isin([7669,3089,5709,4389])&(t.counterparty=='exchange')]
    lp=pd.read_csv(d+'/settlement_value.csv').groupby('product_id').last_exchange_price.first()
    t['g']=np.where(t.side=='BUY',1,-1)*t.quantity*(t.product_id.map(lp)-t.price)-t.fee
    rows.append(t.groupby(['team','product_id']).agg(g=('g','sum'),u=('quantity','sum'),n=('g','size'),fee=('fee','sum')))
X=pd.concat(rows).groupby(['team','product_id']).sum()/len(rows)
W=X.unstack('team'); W.columns=[f'{a}{b}' for a,b in W.columns]
rules=pd.read_csv(sys.argv[2])
W['diff_g']=W['g7669']-W['g3089']
W=W.join(rules.set_index(rules.columns[0])[[rules.columns[1]]].rename(columns={rules.columns[1]:'rule'}),how='left')
W['has_rand']=W.rule.astype(str).str.contains('rand')
W['fee_u']=W['fee7669']/W['u7669']
print('total net exchange gain per session  7669 %.0f  3089 %.0f  diff %.0f'%(W['g7669'].sum(),W['g3089'].sum(),W.diff_g.sum()))
W['base']=W.index.str[1:].astype(int)<=30
print(W.groupby(['base','has_rand']).agg(n=('diff_g','size'),diff=('diff_g','sum')))
pd.set_option('display.width',400); pd.set_option('display.max_columns',40)
W['fee_bucket']=pd.cut(W.fee_u,[0,0.015,0.025,0.035,0.045,0.06])
print(W.groupby('fee_bucket',observed=True).agg(n=('diff_g','size'),diff=('diff_g','sum'),g7669=('g7669','sum'),g3089=('g3089','sum'),u7669=('u7669','sum'),u3089=('u3089','sum'),n7669=('n7669','sum'),n3089=('n3089','sum'),fee3089=('fee3089','sum'),fee7669=('fee7669','sum')).round(0))
pd.set_option('display.width',400); pd.set_option('display.max_columns',40); pd.set_option('display.max_colwidth',45)
cols=['g7669','g3089','g5709','u7669','u3089','n7669','n3089','diff_g','fee_u','rule']
print(W.sort_values('diff_g',ascending=False)[cols].head(12).round(1))
print(W.sort_values('diff_g')[cols].head(6).round(1))

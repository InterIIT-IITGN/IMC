import sys,glob,os,pandas as pd,numpy as np
R=sys.argv[1]; rows=[]
for f in sorted(glob.glob(R+'/sessions/*/trades.csv')):
    d=os.path.dirname(f)
    if not os.path.exists(d+'/settlement_value.csv'): continue
    t=pd.read_csv(f,usecols=['team','interval_id','counterparty','product_id','side','quantity','price','fee'])
    sv=pd.read_csv(d+'/settlement_value.csv')
    st=sv.groupby('product_id').settlement_price.first(); lp=sv.groupby('product_id').last_exchange_price.first()
    t['sq']=np.where(t.side=='BUY',1,-1)*t.quantity
    t['form']=t.product_id.str[1:].astype(int)>30
    t['ex']=t.counterparty=='exchange'
    t['trade']=t.sq*(t.product_id.map(lp)-t.price)   # vs last exchange price
    t['term']=t.sq*(t.product_id.map(st)-t.product_id.map(lp))
    t['abs_early']=np.where(t.interval_id<=50,t.quantity,0)
    g=t.groupby(['team','ex','form']).agg(trade=('trade','sum'),term=('term','sum'),fee=('fee','sum'),units=('quantity','sum')).reset_index()
    g['s']=d; rows.append(g)
X=pd.concat(rows); n=X.s.nunique()
P=(X.groupby(['team','ex','form'])[['trade','term','fee','units']].sum()/n).reset_index()
P['src']=pd.Series(np.where(P.ex,'ex','cu'))+pd.Series(np.where(P.form,'_form','_base'))
W=P.pivot(index='team',columns='src',values=['trade','term','units'])
W.columns=[a+':'+b for a,b in W.columns]
W=W.fillna(0)
W['pnl_check']=W[[c for c in W if c.startswith(('trade','term'))]].sum(1)-P.groupby('team').fee.sum()
W['ex_form_per_unit']=(W['trade:ex_form']+W['term:ex_form'])/W['units:ex_form']
pd.set_option('display.width',300); pd.set_option('display.max_columns',30)
print(W.sort_values('pnl_check',ascending=False)[['pnl_check','trade:ex_form','term:ex_form','trade:ex_base','term:ex_base','trade:cu_form','term:cu_form','trade:cu_base','term:cu_base','units:ex_form','ex_form_per_unit']].round(1))

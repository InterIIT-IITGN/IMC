import sys,glob,os,pandas as pd,numpy as np
R=sys.argv[1]; out=[]
for f in sorted(glob.glob(R+'/sessions/*/trades.csv')):
    d=os.path.dirname(f)
    if not (os.path.exists(d+'/settlement_value.csv') and os.path.exists(d+'/final_pnl.csv')): continue
    t=pd.read_csv(f,usecols=['session','team','interval_id','counterparty','product_id','side','quantity','price','fee','reference_price','customer_id'])
    sv=pd.read_csv(d+'/settlement_value.csv'); fp=pd.read_csv(d+'/final_pnl.csv')
    st=sv.groupby('product_id').settlement_price.first()
    t['sq']=np.where(t.side=='BUY',1,-1)*t.quantity
    t['S']=t.product_id.map(st)
    t['mtm']=t.sq*(t.S-t.price)          # PnL of the trade held to settlement
    t['edge_ref']=t.sq*(t.reference_price-t.price)  # vs exchange price at the time
    t['cust']=t.counterparty!='exchange'
    t['base']=t.product_id.str[1:].astype(int)<=30
    g=t.groupby(['team','cust']).agg(mtm=('mtm','sum'),fee=('fee','sum'),edge=('edge_ref','sum'),q=('quantity','sum'),n=('quantity','size'),notl=('price',lambda x: 0)).unstack('cust')
    r=pd.DataFrame({'session':t.session.iloc[0],
      'ex_mtm':g[('mtm',False)],'ex_fee':g[('fee',False)],'ex_units':g[('q',False)],'ex_n':g[('n',False)],
      'cu_mtm':g[('mtm',True)] if ('mtm',True) in g else 0,'cu_edge':g[('edge',True)] if ('edge',True) in g else 0,'cu_units':g[('q',True)] if ('q',True) in g else 0,'cu_n':g[('n',True)] if ('n',True) in g else 0}).fillna(0)
    # exchange base vs formula split
    gb=t[~t.cust].groupby(['team','base']).mtm.sum().unstack().fillna(0)
    r['ex_base']=gb.get(True,0); r['ex_formula']=gb.get(False,0)
    r['pnl']=fp.set_index('team').pnl
    r['resid']=r.pnl-(r.ex_mtm+r.cu_mtm-r.ex_fee)
    out.append(r.reset_index()); print(d, file=sys.stderr)
A=pd.concat(out); A.to_csv(sys.argv[2],index=False)
M=A.groupby('team').mean(numeric_only=True).drop(columns='session').sort_values('pnl',ascending=False)
pd.set_option('display.width',250); print(len(out),'sessions'); print(M.round(0))

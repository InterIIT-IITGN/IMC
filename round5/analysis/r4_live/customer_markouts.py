import sys,numpy as np,pandas as pd
root=sys.argv[1]
for rd,nP in [('r4',200),('r5',300)]:
    d=pd.read_csv(f'{root}/{rd}/{rd}_data.csv'); q=pd.read_csv(f'{root}/{rd}/{rd}_rfqs.csv')
    P=[f'P{i:03d}' for i in range(1,nP+1)]; X=d[P].values
    q['row']=(q.interval_id-1)*10
    out=[]
    for h in [10,50,200]:
        ok=q.row+h<len(X)
        qq=q[ok]; ci=qq.product_id.str[1:].astype(int).values-1; r=qq.row.values
        mv=(X[r+h,ci]-X[r,ci])/X[r,ci]*1e4  # bps
        s=np.where(qq.side=='BUY',1,-1)
        m=pd.DataFrame({'c':qq.customer_id,'v':s*mv}).groupby('c').v.agg(['mean','std','size'])
        m[f't{h}']=m['mean']/(m['std']/np.sqrt(m['size'])); out.append(m[[f't{h}']].join(m['mean'].rename(f'bps{h}')))
    print(rd); print(pd.concat(out,axis=1).round(2).sort_values('t200'))

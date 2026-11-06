import pandas as pd,numpy as np
C=pd.read_csv('cust.csv'); n=C.session.nunique()
C['notl']=C.price*C.quantity; C['cost']=-C.edge*C.quantity
C['pxb']=pd.qcut(C.reference_price,[0,.2,.4,.6,.8,.95,1])
pd.set_option('display.width',300); pd.set_option('display.max_columns',40)
print('clearing cost by price bucket x size (all winners): cost per order | bps')
print(C.pivot_table(index='pxb',columns='quantity',values='cost',aggfunc='median',observed=True).round(1))
print(C.pivot_table(index='pxb',columns='quantity',values='bps',aggfunc='median',observed=True).round(0))
print('\nwho wins each price bucket (share %)')
w=C.pivot_table(index='team',columns='pxb',values='edge',aggfunc='size',observed=True).fillna(0)
print((w/w.sum()*100).round(0).loc[['5709','7882','3089','2792','8511','5624','2259','7114'] if w.index.dtype==object else [5709,7882,3089,2792,8511,5624,2259,7114]])
t=C.groupby('team').agg(fills=('cost','size'),notl=('notl','sum'),cost=('cost','sum'))
t=t/n; t['cost_per_order']=t.cost/t.fills; t['cost_per_1k_notl']=t.cost/t.notl*1000; t['notl_per_fill']=t.notl/t.fills
print('\nefficiency'); print(t[t.fills>20].sort_values('fills',ascending=False).round(2))
print('\nmedian bps by interval bucket'); C['ib']=pd.cut(C.interval_id,[0,10,25,50,75,90,100])
print(C[C.team.isin([5709,7882,3089,2792,8511,5624,2259])].pivot_table(index='team',columns='ib',values='bps',aggfunc='median',observed=True).round(0))
# smart/dumb markouts: customer side vs later move isn't available here; use settlement later

"""Refit Kalp's simulator using only the fixed training prefix."""
import json
import numpy as np
from round4.analysis.data import prices, ROOT
from round4.sim import r4sim as S

def main():
    X=np.array([[r[p] for p in S.PIDS] for r in prices('train')]); B=X[:,:30]
    sig=np.diff(np.log(B),axis=0).std(0)
    g=(X-B@S.W.T-S.CVEC)[:,30:]
    phi=float(np.median([np.corrcoef(g[1:,j],g[:-1,j])[0,1] for j in range(170)]))
    out={'sig':sig.tolist(),'phi':phi,'gap_inn':(g[1:]-phi*g[:-1]).std(0).tolist(),
         'scale':(np.sqrt(10)*np.sqrt(S.W**2@(sig*B[0])**2)).tolist(),'starts':B[::10].tolist(),
         'provenance':'training rows 0..1800 only; replaces full-history upstream fit'}
    S.PARAMS.write_text(json.dumps(out))
if __name__=='__main__':main()

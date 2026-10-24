"""Prove that the optional research speedup preserves all trading outcomes."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from round2.analysis.harsh_r2_research import worker


if __name__=='__main__':
    tasks=[]
    for bot in ('harsh_r2_v1','kalp_r2_v7'):
        for pop in ('competitive','tightmm','r1like','arbheavy','hogwar'):
            for seed in (71001,71002):
                for fast in (False,True):
                    scenario={'name':pop,'population':pop,'population_seed':17,'fast_quotes':fast}
                    tasks.append((bot,f'round2/strategies/{bot}.py',{},scenario,seed,(bot,pop,seed)))
    with ProcessPoolExecutor(max_workers=8) as pool:
        results=list(pool.map(worker,tasks))
    ignore={'max_call_ms','slow'}
    def semantic(x):
        return {lab:{k:v for k,v in d.items() if k not in ignore} for lab,d in x.items()}
    for a,b in zip(results[::2],results[1::2]):
        assert a[:2]==b[:2]
        assert semantic(a[2])==semantic(b[2]),a[:2]
        print('PASS exact outcomes',a[0],flush=True)
    print('All 24 teams: exact PnL, fills, positions, fees, penalties, rejects and stops',flush=True)

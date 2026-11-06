"""R5 bounded readers. Reserved suffix has no loader."""
import csv,itertools
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
BOUNDS={'train':(0,1801),'dev':(1900,2401)}

def prices(split='train'):
    lo,hi=BOUNDS[split]
    with (ROOT/'r5/r5_data.csv').open(newline='') as f:
        r=csv.DictReader(f);ids=[k for k in r.fieldnames if k.startswith('P')]
        rows=[{k:float(v[k]) for k in ids} for v in itertools.islice(r,lo,hi)]
    if len(rows)!=hi-lo:raise ValueError('Pinned data split length mismatch')
    return rows

def rfqs(split='train'):
    lo,hi=BOUNDS[split];first,last=lo//10+1,(hi-1)//10
    with (ROOT/'r5/r5_rfqs.csv').open(newline='') as f:
        rows=list(itertools.islice(csv.DictReader(f),(first-1)*100,last*100))
    if len(rows)!=(last-first+1)*100:raise ValueError('RFQ count mismatch')
    assert all(first<=int(v['interval_id'])<=last for v in rows)
    return rows

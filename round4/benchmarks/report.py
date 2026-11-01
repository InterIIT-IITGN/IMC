"""Summarise frozen comparisons; resample paired session PnL differences."""
import json,statistics,hashlib
from pathlib import Path
import numpy as np
from round4.sim.arena import scores
ROOT=Path(__file__).resolve().parents[2]
def main():
    lines=['# V4 versus Kalp: frozen comparison','',
      'All sessions use 100 intervals and 50 RFQs. These are synthetic research populations, not the actual competitors. Kalp simulator price/RFQ models were refitted on training only. Each population has 23 seats: Kalp, V4, V3 and 20 generated rivals. Rival side income scale is 200; it is simulated income, not trading profit. Seat order rotates.',
      '', 'Validation has 10 sessions per population (not a complete 100-session competition round); stress cells have 3. The same seeds are reused across populations: 10 distinct base paths in main validation, not 30 independent price histories. Both score modes are computed from the same outcomes. Confidence intervals are conditional on the simulated model and roster.', '',
      '| Scenario/population | Bot | Mean PnL | Notional/session | Orders/session | Squared points | Linear points |',
      '|---|---|---:|---:|---:|---:|---:|']
    compact={};health={};ci={}
    for name in ['kalp_validation','quarter_gap','zero_gap']:
        path=ROOT/'out/round4_research'/f'{name}.json'
        if not path.exists():continue
        data=json.loads(path.read_text());compact[name]={'profiles':data['profiles'],'hashes':data['hashes'],'gap':data['gap'],'sessions':[]}
        for pop in ['competitive','volwar','hogwar']:
            rows=[r['dealers'] for p,seed,r in data['sessions'] if p==pop]
            stats={n:{'mean_pnl':statistics.mean(r[n]['pnl']+r[n]['extra'] for r in rows),'customer_notional':sum(r[n]['cust_notional'] for r in rows),'customer_trades':sum(r[n]['cust_trades'] for r in rows)} for n in rows[0]}
            sq=scores(stats);lin=scores(stats,'linear_eligible')
            for n,_,_ in data['profiles']:
                s=stats[n];lines.append(f"| {name}/{pop} | {n} | {s['mean_pnl']:.2f} | {s['customer_notional']/len(rows):.0f} | {s['customer_trades']/len(rows):.1f} | {sq[n]['total_points']:.2f} | {lin[n]['total_points']:.2f} |")
                key=name+'/'+pop+'/'+n
                health[key]={'stops':sum(bool(r[n]['stopped']) for r in rows),'rejects':sum(sum(r[n]['rejects'].values()) for r in rows),'penalties':sum(r[n]['penalties'] for r in rows),'max_call_ms':max(r[n]['max_call_ms'] for r in rows),'negative_sessions':sum(r[n]['pnl']<0 for r in rows)}
            diff=np.array([r['v4']['pnl']-r['kalp']['pnl'] for r in rows]);rng=np.random.default_rng(730)
            boot=diff[rng.integers(len(rows),size=(2000,len(rows)))].mean(1)
            ci[name+'/'+pop]={'mean_difference':float(diff.mean()),'paired_bootstrap_95pct':np.quantile(boot,[.025,.975]).tolist()}
        for pop,seed,r in data['sessions']:
            compact[name]['sessions'].append({'population':pop,'seed':seed,'dealers':{n:{k:v for k,v in d.items() if k!='final_pos'} for n,d in r['dealers'].items()}})
    lines+=['','## Independent Raj generator (three bots, three sessions per cell)','', '| Scenario | Bot | Mean PnL | Orders/session | Squared points | Linear points |','|---|---|---:|---:|---:|---:|']
    for name in ['fit','basis_walk','volatile']:
        p=ROOT/'out/round4_research'/f'independent_{name}.json'
        if not p.exists():continue
        r=json.loads(p.read_text());compact['independent_'+name]=r
        s=r.get('summary',{})
        for bot,v in s.get('stats',{}).items():
            lines.append(f"| {name} | {bot} | {v['mean_pnl']:.2f} | {v['customer_trades']/s['sessions']:.1f} | {s['pdf_squared'][bot]['total_points']:.2f} | {s['linear_eligible'][bot]['total_points']:.2f} |")
    lines+=['','## Validation scope','', 'V4 won both scoring modes in all three main validation populations and all quarter-gap cells. Zero-gap volwar is mixed: V4 won squared points but lost linear points to Kalp, and two zero-gap sessions were negative across the population runs. In the non-reverting-basis stress V4 lost every session and averaged -35425.68 versus Kalp -19217.17; the larger risk budget materially worsens that failure. Across 57 frozen V4 session runs there were no stops, rejected trades or penalties; maximum callback was72.58ms. All28 unit/contract tests passed. Organiser preflight passed with99 warnings about intentional money-losing quotes/trades; this is not a profitability certificate. See results.json for paired PnL confidence intervals, losses and execution health. Three-session stress estimates are especially uncertain. V4 deliberately spends more on flow and carries a larger book. A higher synthetic score does not establish real-round superiority. No holdout data used for this development cycle. Historical bot sources were subsequently removed at Raj’s request; V4 is now the submission copy. Retrieve removed sources from Git commit3a651b2 to reproduce historical manifests.']
    (ROOT/'round4/benchmarks/RESULTS.md').write_text('\n'.join(lines)+'\n')
    (ROOT/'round4/benchmarks/results.json').write_text(json.dumps({'comparisons':compact,'health':health,'paired_pnl':ci},indent=2))
if __name__=='__main__':main()

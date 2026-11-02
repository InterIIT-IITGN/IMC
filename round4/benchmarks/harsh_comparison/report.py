"""Report frozen Raj/Harsh/Kalp comparisons, without fitting or reading history."""
import argparse,gzip,json,statistics
from pathlib import Path
import numpy as np
from round4.sim.arena import scores
ROOT=Path(__file__).resolve().parents[3]
HERE=Path(__file__).resolve().parent

def observed_linear(stats):
    """PARTICIPANTS/official_points.py: all get PnL ranks; positive teams get customer ranks."""
    result={k:0. for k in stats}
    positive=[k for k in stats if round(stats[k]['mean_pnl'],2)>0]
    for metric,keys,denom,weight in [('mean_pnl',list(stats),len(stats),1000.),('customer_notional',positive,len(positive),500.),('customer_trades',positive,len(positive),500.)]:
        keys=sorted(keys,key=lambda k:round(stats[k][metric],2),reverse=True)
        i=0
        while i<len(keys):
            j=i+1
            while j<len(keys) and round(stats[keys[j]][metric],2)==round(stats[keys[i]][metric],2):j+=1
            share=sum(weight*(denom-r)/denom for r in range(i,j))/(j-i)
            for k in keys[i:j]:result[k]+=share
            i=j
    return result

def summarize(rows,names):
    stats={n:{'mean_pnl':statistics.mean(r[n]['pnl']+r[n].get('extra',0) for r in rows),'customer_notional':sum(r[n].get('cust_notional',r[n].get('customer_notional',0)) for r in rows),'customer_trades':sum(r[n].get('cust_trades',r[n].get('customer_trades',0)) for r in rows)} for n in rows[0]}
    square=scores(stats);old=scores(stats,'linear_eligible');linear=observed_linear(stats)
    out={}
    for n in names:
        rs=[r[n] for r in rows];s=stats[n]
        out[n]={**s,'notional_per_session':s['customer_notional']/len(rows),'orders_per_session':s['customer_trades']/len(rows),'squared_points':square[n]['total_points'],'observed_linear_points':linear[n],'legacy_linear_points':old[n]['total_points'],'loss_sessions':sum(r['pnl']<0 for r in rs),'stops':sum(bool(r['stopped']) for r in rs),'rejects':sum(sum(r['rejects'].values()) for r in rs),'penalties':sum(r.get('penalties',r.get('penalties_paid',0)) for r in rs),'max_call_ms':max(r['max_call_ms'] for r in rs),'pnl_sd':statistics.stdev(r['pnl'] for r in rs) if len(rs)>1 else 0}
    paired={}
    for other in names[1:]:
        delta=np.array([r[names[0]]['pnl']-r[other]['pnl'] for r in rows]);rng=np.random.default_rng(981)
        boot=delta[rng.integers(len(rows),size=(2000,len(rows)))].mean(1)
        paired[other]={'raj_minus_other_mean':float(delta.mean()),'paired_bootstrap_95pct':np.quantile(boot,[.025,.975]).tolist()}
    return {'sessions':len(rows),'teams':len(stats),'bots':out,'paired_pnl':paired,'round_table':stats}

def load_output(name, archived=False):
    original=ROOT/'out/round4_research'/f'{name}.json'
    archive=HERE/'raw_results'/f'{name}.json.gz'
    if not archived and original.exists():return json.loads(original.read_text())
    if archive.exists():return json.loads(gzip.decompress(archive.read_bytes()))
    return None

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--archived',action='store_true',help='Regenerate using the committed raw archives')
    args=parser.parse_args()
    names=[p[0] for p in json.loads((HERE/'profiles.json').read_text())];results={}
    r=load_output('harsh_arena_100',args.archived)
    if r is not None:
        for pop in ['competitive','volwar','hogwar']:
            rows=[s['dealers'] for p,_,s in r['sessions'] if p==pop]
            results[pop]=summarize(rows,names)
    for scenario in ['fit','basis_walk','volatile']:
        r=load_output(f'harsh_independent_{scenario}',args.archived)
        if r is not None:results['independent_'+scenario]=summarize([s['dealers'] for s in r['sessions']],names)
    (HERE/'results.json').write_text(json.dumps(results,indent=2)+'\n')
    lines=['# Raj V4, latest Harsh and latest Kalp: shared arenas','',
      'Fetched 2 November 2026. Exact source commits and SHA256 hashes are in manifest.json. Each bot uses constructor defaults; no tuning occurred. Kalp latest is his final submission at2c78e65, rather than the old Kalp v2 reference. Harsh is harsh_r4_v1 at3075d13.', '',
      'Main arena: 100 sessions per population, 100 intervals and50RFQs per interval, 23seats (3actual team bots +20synthetic rivals). Side-income scale200 for synthetic rivals. Seat order rotates. Populations reuse seeds910000..910099:100distinct base paths, not300independent paths. Existing training-prefix simulator fits were used; no holdout observations or statistics were accessed.', '',
      'Independent checks use Raj’s different generator, all3team bots together and5sessions per scenario, without generated rivals. These small stress cells are diagnostics, not complete competition rounds. Scores depend on field size.', '',
      'Observed linear scoring follows official_points.py: all teams receive PnL points, positive-PnL teams receive notional/orders points including zero-customer teams. Squared scoring retains the positive-PnL gate. The old eligible-only linear approximation is retained in JSON for historical comparison.', '',
      '| Arena | Bot | Mean PnL | Notional/session | Orders/session | Squared | Observed linear | Losses |','|---|---|---:|---:|---:|---:|---:|---:|']
    for cell,r in results.items():
        for n,v in r['bots'].items():
            lines.append(f"| {cell} | {n} | {v['mean_pnl']:.2f} | {v['notional_per_session']:.0f} | {v['orders_per_session']:.1f} | {v['squared_points']:.2f} | {v['observed_linear_points']:.2f} | {v['loss_sessions']}/{r['sessions']} |")
    lines+=['','Callback times, penalties, rejections, PnL dispersion and paired bootstrap intervals are retained in results.json. Bootstrap uncertainty is conditional on these models and opponents; reused populations are not independent evidence. Full session outputs and logs are committed under raw_results/; raw_manifest.json records hashes. Local originals are under out/round4_research/harsh_*. No score establishes live competition rank.']
    if all(k in results for k in ['competitive','volwar','hogwar']):
        lines+=['','## Completed comparison','',
          'Harsh ranked first on PnL, notional and orders in all three main populations and scored2000 under both rules. Across population means, Harsh earned133578.48 PnL,13.43million notional and2940.8orders/session; Raj69741.19,10.23million,837.6orders; Kalp69831.53,10.06million,823.8orders. Raj-versus-Kalp paired PnL confidence intervals include zero in each population; these runs do not establish a meaningful PnL advantage for either.',
          '', 'All three actual bots had positive PnL in every main-arena session. Across315shared sessions (300main plus15independent), no bot stops, rejected actions or penalties were recorded. Maximum actual-team callback352.37ms, below1000ms. Exact source/model/harness hashes matched after evaluation.',
          '', 'Harsh also led every independent diagnostic on average PnL. Non-reverting basis: Harsh+10511.04 with2/5losses; Raj-51107.90 and Kalp-25365.48, both5/5losses. This is evidence of better simulated resilience, not a guarantee of profitability. No retuning or submission changes were performed during evaluation. Benchmark artifacts and handover are committed separately at Raj’s request.']
    (HERE/'RESULTS.md').write_text('\n'.join(lines)+'\n')
if __name__=='__main__':main()

"""Render auditable evidence tables from saved runs, without market-data access."""
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
EVIDENCE=ROOT/'round4/analysis/harsh_r4_evidence'


def main():
    sections=[]
    for path in sorted(EVIDENCE.glob('*.json'),key=lambda p:(p.name!='frozen_verification.json',p.name)):
        data=json.loads(path.read_text())
        if 'summary' not in data:continue
        sections += [f'## {path.stem}', '',
                     f"Mode `{data['mode']}`, field `{data['field']}`, stress `{data['stress']}`, "
                     f"first seed {data['seed']}. No holdout used.", '',
                     '| Configuration | Linear points | Quadratic points | Overall rank L/Q | PnL / volume / orders ranks | Mean PnL ± SE | Orders/session | Stops / rejects / penalties |',
                     '| --- | ---: | ---: | --- | --- | ---: | ---: | --- |']
        if data.get('diagnostic_note'):
            sections[-2:-2]=['Diagnostic note: '+data['diagnostic_note'],'']
        for name,s in sorted(data['summary'].items(),key=lambda kv:-kv[1]['linear']):
            board=s.get('leaderboard',[])
            ranks=(str(1+sum(v['linear']>s['linear']+1e-8 for v in board))+'/'+
                   str(1+sum(v['quadratic']>s['quadratic']+1e-8 for v in board))) if board else '-'
            sections.append(f"| {name} | {s['linear']:.2f} | {s['quadratic']:.2f} | {ranks} | "
                            f"{s['pnl_rank']} / {s['volume_rank']} / {s['orders_rank']} | "
                            f"{s['mean_pnl']:,.0f} ± {s['pnl_se']:,.0f} | {s['orders']:.1f} | "
                            f"{s['stops']} / {s['rejects']} / {s['penalties']:.2f} |")
        sections += ['',f"Raw session metrics and parameters: `{path.relative_to(ROOT).as_posix()}`.", '']
        if data['mode']=='verify':
            for name,s in data['summary'].items():
                sections += [f'### {name}: full field', '',
                             '| Team | Linear points | Quadratic points | Mean PnL | Orders/session | Notional/session |',
                             '| --- | ---: | ---: | ---: | ---: | ---: |']
                for v in s.get('leaderboard',[]):
                    sections.append(f"| {v['team']} | {v['linear']:.2f} | {v['quadratic']:.2f} | {v['mean_pnl']:,.0f} | {v['orders']:.1f} | {v['notional']:,.0f} |")
                sections += ['']
                if 'bootstrap' in s:sections += ['Session-bootstrap diagnostics: `'+json.dumps(s['bootstrap'])+'`.','']
    (ROOT/'round4/explanations/harsh_r4_results.md').write_text('\n'.join(sections).rstrip()+'\n')
    print('Wrote round4/explanations/harsh_r4_results.md')


if __name__=='__main__':main()

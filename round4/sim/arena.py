"""Shared R4 arena with unchanged organiser accounting and explicit data boundaries.

Run: python -m round4.sim.arena --spec round4/reports/development_spec.json
Paths in a spec are repository-relative. Every bot plays in the SAME sessions.
This is development replay, not an independent final 23-team competition.
"""
import argparse
import copy
from concurrent.futures import ProcessPoolExecutor,as_completed
from collections import defaultdict
from dataclasses import asdict
import hashlib
import importlib.util
import json
from pathlib import Path
import time

import numpy as np

from rfq.engine import Engine,Reject
from round4.analysis.data import ROOT
from round4.sim.exchange import configuration


class Store:
    session_id="round4-local"
    def commit(self,events,accounts=None,action=None):return events
    def lookup(self,name,action_id):return None


def load(path):
    spec=importlib.util.spec_from_file_location("r4_bot_"+hashlib.sha256(str(path).encode()).hexdigest()[:10],path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module.Dealer


def run_session(bots,start=0,seed=1,intervals=10,split="dev",noise_scale=1.,rotate=0,record=False,
                source="replay",scenario="fit",rfqs=50):
    if source=="replay":config=configuration(split,start,seed,noise_scale)
    elif source=="synth":
        from round4.sim.synthetic import configuration as synthetic_configuration
        config=synthetic_configuration(seed,intervals,scenario,rfqs,noise_scale)
    else:raise ValueError('Source must be replay or synth')
    if intervals*10+3>=len(config.price_model.rows):raise ValueError("Session crosses allowed split endpoint")
    eng=Engine(config,Store())
    specs={p.product_id:asdict(p) for p in config.products}
    slots=[]
    rotated=bots[rotate%len(bots):]+bots[:rotate%len(bots)]
    for i,item in enumerate(rotated):
        name=f"dealer_{i+1:02d}";eng.register(name)
        bot=load(ROOT/item["path"])(**item.get("params",{}))
        unsupported=[k for k in ('on_market','on_fill','on_timer','on_customer_order','on_ack') if callable(getattr(bot,k,None))]
        if unsupported:
            raise ValueError(f"{item['name']}: callbacks {unsupported} require the full organiser runner; this synchronous arena must not silently omit them")
        slots.append({"name":name,"label":item["name"],"bot":bot,
                      "max_call_ms":0.,"stopped":None,"rejects":defaultdict(int)})
    def call(s,method,*args):
        if s["stopped"] or not hasattr(s["bot"],method):return None
        t=time.perf_counter()
        try:
            result=getattr(s["bot"],method)(*copy.deepcopy(args))
            elapsed=1000*(time.perf_counter()-t)
            s["max_call_ms"]=max(elapsed,s["max_call_ms"])
            if elapsed>1000:raise TimeoutError(f"{method}: {elapsed:.1f} ms")
            return result
        except Exception as e:
            s["stopped"]=f"{method}: {type(e).__name__}: {e}";eng.withdraw(s["name"])
            return None
    def market():return {**eng.market(),"products":specs}
    def quote(s,m,pf=None):
        if not m["active_orders"]:return
        ans=call(s,"quote",m["active_orders"],m,eng.portfolio(s["name"]) if pf is None else pf)
        if ans is None:return
        if not isinstance(ans,dict):
            s["stopped"]="quote return is not a dict";eng.withdraw(s["name"]);return
        for oid,price in ans.items():
            try:eng.set_quote(s["name"],oid,price)
            except (Reject,ValueError,TypeError) as e:s["rejects"][getattr(e,"code","INVALID")]+=1
    def hedge(s,m):
        ans=call(s,"hedge",m,eng.portfolio(s["name"]))
        if ans is None:return
        if not isinstance(ans,list) or len(ans)>200:
            s["stopped"]="invalid hedge list/action limit";eng.withdraw(s["name"]);return
        for item in ans:
            try:
                k,side,q=item
                eng.trade(s["name"],{"product_id":k,"side":side,"quantity":q},f"a{eng.price_version}")
            except (Reject,ValueError,TypeError) as e:s["rejects"][getattr(e,"code","INVALID")]+=1
    pending=[];pre_fill={};trace=[]
    for iv in range(intervals):
        m=market()
        for s in slots:quote(s,m,pre_fill.get(s["name"]))
        for s in slots:
            for result in pending:call(s,"on_customer_result",{**result,"traded":result["winner"]==s["name"]})
            hedge(s,m)
        for _ in range(9):
            eng.tick();m=market()
            for s in slots:quote(s,m);hedge(s,m)
        if record:trace.append({"pv":eng.price_version,"portfolio":{s["label"]:eng.portfolio(s["name"]) for s in slots}})
        pre_fill={s["name"]:eng.portfolio(s["name"]) for s in slots}
        events=eng.advance(final=iv==intervals-1)
        pending=[r for _,ev in events if ev["type"]=="customer_results" for r in ev["results"]]
    m=market()
    for s in slots:
        for result in pending:call(s,"on_customer_result",{**result,"traded":result["winner"]==s["name"]})
        hedge(s,m)
    for _ in range(3):
        eng.tick();m=market()
        for s in slots:hedge(s,m)
    eng.finish()
    output={}
    for s in slots:
        pf=eng.portfolio(s["name"])
        output[s["label"]]={k:pf[k] for k in ["pnl","customer_trades","customer_notional","fees_paid","penalties_paid","exchange_trades"]}
        output[s["label"]].update(stopped=s["stopped"],rejects=dict(s["rejects"]),max_call_ms=s["max_call_ms"])
    result={"seed":seed,"start":start,"split":split if source=="replay" else "synthetic", "source":source,"scenario":scenario,
            "intervals":intervals,"noise_scale":noise_scale,"dealers":output}
    if record:result.update(trace=trace,trades=eng.trades)
    return result


def scores(stats,mode="pdf_squared"):
    n=len(stats);out={k:{"points_pnl":0.,"points_volume":0.,"points_orders":0.} for k in stats}
    for metric,column,weight in [("mean_pnl","points_pnl",1000),("customer_notional","points_volume",500),("customer_trades","points_orders",500)]:
        eligible=[k for k,v in stats.items() if v["mean_pnl"]>0 and (metric=="mean_pnl" or v["customer_trades"]>0)]
        eligible.sort(key=lambda k:round(stats[k][metric],2),reverse=True)
        denominator=n if mode=="pdf_squared" else len(eligible)
        power=2 if mode=="pdf_squared" else 1
        i=0
        while i<len(eligible):
            j=i+1
            while j<len(eligible) and round(stats[eligible[j]][metric],2)==round(stats[eligible[i]][metric],2):j+=1
            points=float(np.mean([weight*((denominator-r)/denominator)**power for r in range(i,j)]))
            for k in eligible[i:j]:out[k][column]=points
            i=j
    for k in out:out[k]["total_points"]=sum(out[k].values())
    return out


def summarize(results):
    stats={}
    for name in results[0]["dealers"]:
        rows=[r["dealers"][name] for r in results];pnl=np.array([r["pnl"] for r in rows])
        stats[name]={"mean_pnl":float(pnl.mean()),"pnl_sd":float(pnl.std(ddof=1)) if len(pnl)>1 else 0.,
                     "min_pnl":float(pnl.min()),"loss_fraction":float(np.mean(pnl<0)),
                     "customer_trades":sum(r["customer_trades"] for r in rows),
                     "customer_notional":sum(r["customer_notional"] for r in rows),
                     "fees_paid":sum(r["fees_paid"] for r in rows),"penalties_paid":sum(r["penalties_paid"] for r in rows),
                     "stops":sum(r["stopped"] is not None for r in rows),"rejects":sum(sum(r["rejects"].values()) for r in rows),
                     "max_call_ms":max(r["max_call_ms"] for r in rows)}
    return {"sessions":len(results),"distinct_price_windows":len({(r["split"],r["seed"] if r["split"]=="synthetic" else r["start"]) for r in results}),
            "stats":stats,"pdf_squared":scores(stats),"linear_eligible":scores(stats,"linear_eligible")}


def _job(args):
    index,kwargs=args
    return index,run_session(**kwargs)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec",required=True)
    parser.add_argument("--output",default="out/round4_research/arena.json")
    parser.add_argument("--jobs",type=int,default=1)
    args=parser.parse_args()
    spec=json.loads(Path(args.spec).read_text())
    bots=spec["bots"]
    if len({b["name"] for b in bots})!=len(bots):raise ValueError("Unique bot names required")
    if spec.get("teams",len(bots))!=len(bots):raise ValueError("Supply exactly one explicit file per seat; no hidden rival fillers")
    provenance=[{**b,"sha256":hashlib.sha256((ROOT/b["path"]).read_bytes()).hexdigest()} for b in bots]
    for b,p in zip(bots,provenance):
        if b.get('sha256') and b['sha256']!=p['sha256']:raise ValueError(f"Frozen source changed: {b['name']}")
    jobs=[]
    for repetition in range(spec.get("repeats",1)):
        for start in spec.get("starts",[0,120,240,360]):
            index=len(jobs)
            jobs.append((index,dict(bots=bots,start=start,seed=spec.get('seed',410000)+index,
                                   intervals=spec.get('intervals',10),split=spec.get('split','dev'),
                                   noise_scale=spec.get('noise_scale',1),rotate=index,source=spec.get('source','replay'),
                                   scenario=spec.get('scenario','fit'),rfqs=spec.get('rfqs',50))))
    completed={}
    if args.jobs==1:
        for job in jobs:
            i,result=_job(job);completed[i]=result
            print(f"session {len(completed)}/{len(jobs)}: "+", ".join(f"{k}={v['pnl']:.1f}" for k,v in result['dealers'].items()),flush=True)
    else:
        with ProcessPoolExecutor(max_workers=max(1,args.jobs)) as pool:
            futures=[pool.submit(_job,job) for job in jobs]
            for future in as_completed(futures):
                i,result=future.result();completed[i]=result
                print(f"session {len(completed)}/{len(jobs)} (seed {result['seed']}): "+", ".join(f"{k}={v['pnl']:.1f}" for k,v in result['dealers'].items()),flush=True)
    results=[completed[i] for i in sorted(completed)]
    result={"provenance":provenance,"spec":spec,"summary":summarize(results),"sessions":results}
    output=Path(args.output);output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result["summary"],indent=2))


if __name__=="__main__":main()

"""Run the actual organizer WebSocket runner with the R2 two-tier engine.

The bundled service predates interval limits. Inject the tested R2 engine into
its Engine constructor, without editing any organizer source files. A full
20 x 5-second session checks the strategy's asynchronous callback behavior.
"""
import asyncio
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
import rfq.exchange as exchange
from rfq.models import HostConfig, RandomCustomers
from round2.sim.r2sim import R2Engine, r2_products, price_model


async def main():
    output=ROOT/'out/harsh_r2_v2/live'
    output.mkdir(parents=True,exist_ok=True)
    pm=price_model('replay',99023,start_row=800)
    config=HostConfig(products=r2_products(pm.rows[0]),price_model=pm,
                      customer_model=RandomCustomers(orders_per_interval=50,
                                                     quantities=(2,4,10),limit_offset=(.03,.30)),
                      seed=99023,interval_seconds=5.,price_ticks_per_interval=10,
                      final_hedge_seconds=2.,customer_fills_respect_limits=False,
                      reject_breaching_trades=True)
    exchange.Engine=R2Engine
    service=exchange.ExchangeServer(config,port=0,rounds=20,output=output,
                                    wait_for_dealers=3,start_timeout=30)
    server=asyncio.create_task(service.run())
    await asyncio.wait_for(service.ready.wait(),10)
    processes=[]
    logs=[]
    try:
        for i,path in enumerate(['round2/strategies/harsh_r2_v2.py','round2/opponents/hem_r2_v1.py','round2/strategies/harsh_r2_v1.py'],1):
            log=(output/f'dealer_{i}.log').open('w',encoding='utf-8')
            logs.append(log)
            p=await asyncio.create_subprocess_exec(sys.executable,'-u','-m','rfq.runner',
                 '--file',str(ROOT/path),'--id',f'dealer_{i}','--token',f'local-{i}',
                 '--url',f'ws://127.0.0.1:{service.port}',cwd=ROOT,stdout=log,stderr=log)
            processes.append(p)
        await asyncio.wait_for(server,150)
        for p in processes:
            await asyncio.wait_for(p.wait(),15)
    finally:
        for p in processes:
            if p.returncode is None:
                p.kill()
                await p.wait()
        for log in logs:
            log.close()
        if not server.done():
            server.cancel()
    result=json.loads((output/'results.json').read_text())
    print(json.dumps(result,indent=2),flush=True)
    text=(output/'dealer_1.log').read_text(encoding='utf-8')
    for bad in ('BOT STOPPED','REJECT','Traceback','PENALTY'):
        assert bad not in text, (bad,text[-1500:])
    assert 'FINAL PnL=' in text
    assert all(p.returncode==0 for p in processes)
    print('PASS: full 20-interval, 50-RFQ live runner session',flush=True)


if __name__=='__main__':
    asyncio.run(main())

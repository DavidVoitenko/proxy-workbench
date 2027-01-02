import asyncio,sys,time,multiprocessing as mp
sys.path.insert(0,'.')
from tests.fuzz import targets
def threads():
    for i in range(50000): targets.LOOP.run_until_complete(asyncio.to_thread(int))
def quick():
    while True: targets.LOOP.run_until_complete(asyncio.sleep(0))
if __name__=='__main__':
    how=sys.argv[1]; ctx=mp.get_context(how); ps=[ctx.Process(target=t) for t in (threads,quick,quick,quick)]
    b=time.time(); [p.start() for p in ps]; ps[0].join(60)
    print(how,'the one with threads is','stuck' if ps[0].is_alive() else 'done',round(time.time()-b,1)); [p.kill() for p in ps]

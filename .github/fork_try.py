import asyncio,sys,time,multiprocessing as mp
sys.path.insert(0,'.')
from tests.fuzz import targets
def work(n):
    for i in range(20000): targets.LOOP.run_until_complete(asyncio.wait_for(asyncio.to_thread(int), None))
    print('done',n,flush=True)
if __name__=='__main__':
    how=sys.argv[1]; ctx=mp.get_context(how); ps=[ctx.Process(target=work,args=(n,)) for n in range(4)]
    b=time.time(); [p.start() for p in ps]; [p.join(max(.1,90-(time.time()-b))) for p in ps]
    print(how,'stuck:',sum(p.is_alive() for p in ps),round(time.time()-b,1)); [p.kill() for p in ps]

import sys,time,multiprocessing as mp
sys.path.insert(0,'.')
from tests.fuzz import targets
raw=b'GET /status HTTP/1.1\r\nHost: 127.0.0.1:8080\r\n\r\n'
def work(n):
    for i in range(20000): targets.gateway_client(raw)
    print('done',n,flush=True)
if __name__=='__main__':
    how=sys.argv[1]; ctx=mp.get_context(how); ps=[ctx.Process(target=work,args=(n,)) for n in range(4)]
    b=time.time(); [p.start() for p in ps]; [p.join(max(.1,60-(time.time()-b))) for p in ps]
    print(how,'stuck:',sum(p.is_alive() for p in ps),round(time.time()-b,1)); [p.kill() for p in ps]

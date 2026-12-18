"""Share one local result queue between HTTP clients. This example makes no requests."""
import asyncio
import sys

if not getattr(sys.modules.get('proxybroker'), 'WORKBENCH_LOCAL', False):
    raise SystemExit('Use proxy-workbench proxybroker run --file FILE --confirm-owner THIS_SCRIPT')

from proxybroker import Broker, ProxyPool
from proxybroker.errors import NoProxyError


async def show(pool, scheme):
    try:
        proxy = await pool.get(scheme=scheme)
    except NoProxyError:
        print(scheme, 'unavailable')
        return
    try:
        print(scheme, proxy.uri)
    finally:
        pool.put(proxy)


async def main():
    queue = asyncio.Queue(maxsize=1)
    pool = ProxyPool(queue)
    broker = Broker(queue)
    await asyncio.gather(broker.find(types=['HTTP', 'HTTPS'], limit=10),
                         show(pool, 'http'), show(pool, 'https'))
    await queue.join()


if __name__ == '__main__':
    asyncio.run(main())

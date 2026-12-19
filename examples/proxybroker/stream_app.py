"""Borrow the first checked result while a local selection is still running."""
import asyncio
import sys

if not getattr(sys.modules.get('proxybroker'), 'WORKBENCH_LOCAL', False):
    raise SystemExit('Use proxy-workbench proxybroker run --file FILE --confirm-owner THIS_SCRIPT')

from proxybroker import Broker, ProxyPool
from proxybroker.errors import NoProxyError


async def show(pool, scheme):
    try:
        row = await pool.get(scheme)
    except NoProxyError:
        print(scheme, 'unavailable')
        return
    try:
        print(scheme, 'ready')
    finally:
        pool.put(row)


async def main():
    queue = asyncio.Queue(1)
    broker = Broker(queue)
    async with ProxyPool(queue) as pool:
        async with asyncio.TaskGroup() as group:
            group.create_task(broker.find(types=['HTTP', 'HTTPS']))
            group.create_task(show(pool, 'http'))
            group.create_task(show(pool, 'https'))
        await queue.join()
    print('both complete')


if __name__ == '__main__':
    asyncio.run(main())

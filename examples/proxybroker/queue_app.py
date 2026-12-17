"""Print matching results from a ProxyBroker queue, without connecting to them."""
import asyncio
import sys
import time

if not getattr(sys.modules.get('proxybroker'), 'WORKBENCH_LOCAL', False):
    raise SystemExit('Use proxy-workbench proxybroker run --file FILE --confirm-owner THIS_SCRIPT')

from proxybroker import Broker


async def show(proxies):
    while True:
        proxy = await proxies.get()
        try:
            if proxy is None:
                return
            if proxy.checked_at <= time.time() < proxy.valid_until:
                print(proxy.host, proxy.port, proxy.geo.code)
        finally:
            proxies.task_done()


async def main():
    proxies = asyncio.Queue(maxsize=1)
    broker = Broker(proxies)
    await asyncio.gather(
        broker.find(types=['HTTP', 'HTTPS'], countries=['DE', 'NL'], limit=10),
        show(proxies),
    )


if __name__ == '__main__':
    asyncio.run(main())

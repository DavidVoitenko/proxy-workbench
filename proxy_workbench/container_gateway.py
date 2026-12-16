"""Authenticated Compose listener over the shared export."""
import asyncio
import os
import signal

from . import gateway, paths
from .container_health import GATEWAY_TOKEN, gateway_options


async def serve():
    os.umask(0o077)
    options = gateway_options(os.environ)
    bind = gateway.Bind(host='0.0.0.0', lan=True)
    pool = gateway.Pool(paths.default_data(), **options)
    # gateway.start enables the desktop's local-client exception for a LAN
    # bind. Set the stricter container policy before accepting any connection.
    listener = gateway.Gateway(pool, token=os.environ[GATEWAY_TOKEN], bind=bind,
                               allow_local_without_auth=False, private=True)
    await pool.arefresh()
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    loop.add_signal_handler(signal.SIGTERM, stop.set)
    server = await asyncio.start_server(listener.handle, bind.listen_host, bind.port,
                                        limit=gateway.MAX_HEAD)
    async with server:
        listener.refresher = asyncio.create_task(listener.refresh_loop())
        try:
            await stop.wait()
        finally:
            server.close()
            await listener.shutdown()


if __name__ == '__main__':
    asyncio.run(serve())

"""Authenticated Compose listener over the shared export."""
import asyncio
import os
import signal

from . import server as gateway
from proxy_workbench.base import paths, project_sign
from .container_health import GATEWAY_TOKEN, gateway_options


class _Listener(gateway.Gateway):
    def _client_authenticated(self, user, password, writer):
        # The pool is the public one, so the user name may choose a session or a country, as on the other gateways.
        return self.password_ok(password, writer)


def _listener(pool, token, bind):
    # Keep strict container authentication and redaction, but use public route policy.
    return _Listener(pool, token=token, bind=bind, allow_local_without_auth=False,
                     private=True, public_pool=True)


async def serve():
    os.umask(0o077)
    options = gateway_options(os.environ)
    project_sign.banner()
    bind = gateway.Bind(host='0.0.0.0', lan=True)
    pool = gateway.Pool(paths.default_data(), **options)
    listener = _listener(pool, os.environ[GATEWAY_TOKEN], bind)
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

"""One anonymous HEAD over an already approved corporate CONNECT route."""
import asyncio
from contextlib import ExitStack
import logging
import threading

import httpx

from proxy_workbench.reports.doctor_connectivity import _context


async def _head(url: str, upstream: str) -> int:
    # Explicit contexts verify both TLS layers without enabling SSLKEYLOGFILE.
    proxy = httpx.Proxy(upstream, ssl_context=_context() if upstream.startswith('https://') else None)
    request = httpx.Request('HEAD', url, headers={'Connection': 'close'})
    # No Client, environment proxy selection, auth, cookie jar, redirect
    # processing, response body consumption or HTTPX request logging.
    async with asyncio.timeout(10), httpx.AsyncHTTPTransport(
        proxy=proxy, verify=_context(), trust_env=False, retries=0,
    ) as transport:
        response = await transport.handle_async_request(request)
        try:
            return response.status_code
        finally:
            await response.aclose()


def _run(request):
    # Low-level debug traces include hostnames and received headers. Suppress
    # just these traces in this CLI thread, including on a failed TLS tunnel.
    thread = threading.get_ident()

    def other_thread(record):
        return record.thread != thread

    with ExitStack() as stack:
        for name in ('httpcore.connection', 'httpcore.proxy', 'httpcore.http11'):
            logger = logging.getLogger(name)
            logger.addFilter(other_thread)
            stack.callback(logger.removeFilter, other_thread)
        return asyncio.run(request, debug=False)


def head(url: str, upstream: str) -> int | None:
    try:
        return _run(_head(url, upstream))
    except (OSError, ValueError, httpx.HTTPError, httpx.InvalidURL):
        return None

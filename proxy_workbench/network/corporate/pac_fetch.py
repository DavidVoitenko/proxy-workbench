"""One anonymous GET for an approved, public HTTPS PAC endpoint."""
from __future__ import annotations

import asyncio
import re
import socket

import httpx

from proxy_workbench.gateway.allowlist_from_usage_limits import _public_address
from .pac_status import _run
from proxy_workbench.reports.doctor_connectivity import _context
from proxy_workbench.integrations.workload_proxy import FORBIDDEN_HOSTS


class DownloadError(Exception):
    """Only a stable code may leave the transport."""


async def _body(response: httpx.Response, limit: int) -> bytes:
    headers = response.headers
    length = headers.get('Content-Length')
    if (response.status_code != 200 or 'Content-Range' in headers
            or headers.get('Content-Encoding', 'identity').lower() != 'identity'
            or ('Transfer-Encoding' in headers
                and (length is not None or headers['Transfer-Encoding'].lower() != 'chunked'))
            or (length is not None and not re.fullmatch('[0-9]{1,10}', length))):
        raise DownloadError('pac_download_refused')
    if length is not None and int(length) > limit:
        raise DownloadError('pac_too_large')
    raw = bytearray()
    async for chunk in response.aiter_raw():
        if len(raw) + len(chunk) > limit:
            raise DownloadError('pac_too_large')
        raw.extend(chunk)
    if length is not None and len(raw) != int(length):
        raise DownloadError('pac_download_refused')
    if not raw:
        raise DownloadError('pac_empty')
    return bytes(raw)


async def _download(host: str, path: str, limit: int, *, port=443) -> bytes:
    async with asyncio.timeout(10):
        rows = await asyncio.get_running_loop().getaddrinfo(
            host + '.', port, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP)
        # Reject the entire answer set on any local or metadata destination.
        if any(row[4][0] in FORBIDDEN_HOSTS for row in rows):
            raise DownloadError('pac_destination_refused')
        try:
            address = _public_address(rows)
        except ValueError:
            raise DownloadError('pac_destination_refused') from None
        # The socket gets only the checked literal. Use the approved hostname
        # for both TLS certificate verification and the HTTP Host field.
        request = httpx.Request(
            'GET', httpx.URL(scheme='https', host=address, port=port, path=path),
            headers={'Host': host if port == 443 else f'{host}:{port}', 'Accept-Encoding': 'identity', 'Connection': 'close',
                     'Cache-Control': 'no-store'},
            extensions={'sni_hostname': host},
        )
        async with httpx.AsyncHTTPTransport(verify=_context(), trust_env=False, retries=0) as transport:
            response = await transport.handle_async_request(request)
            try:
                return await _body(response, limit)
            finally:
                await response.aclose()


def host_subscription(host, port, path, limit):
    """One explicitly approved Workbench subscription. Never widen an ordinary PAC fetch."""
    if not 1024 <= port <= 65535 or not re.fullmatch(r'/profiles/[A-Za-z0-9_-]{43}', path):
        raise DownloadError('pac_download_refused')
    try:
        return _run(_download(host, path, limit, port=port))
    except (OSError, ValueError, httpx.HTTPError, httpx.InvalidURL):
        raise DownloadError('pac_download_failed') from None


def download(host: str, path: str, limit: int) -> bytes:
    try:
        return _run(_download(host, path, limit))
    except (OSError, ValueError, httpx.HTTPError, httpx.InvalidURL):
        raise DownloadError('pac_download_failed') from None

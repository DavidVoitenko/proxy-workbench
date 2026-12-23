"""One explicit signed HTTPS check using Playwright's standalone request API."""
from __future__ import annotations

import os
from urllib.parse import urlsplit

from .web_bot_auth import AuthError, Signer


def signed_playwright_request(playwright, url: str, *, signer: Signer,
                              method: str = 'GET', port=None) -> int:
    """Return one HTTP status. No browser, persistent cookies, redirects or retries."""
    from proxy_workbench.gateway import client_adapters as clients

    if type(signer) is not Signer:
        raise AuthError('invalid_signer')
    # Validate method and pinned origin before even checking the gateway.
    headers = signer.headers(method, url)
    parts = urlsplit(url)
    # The driver's WHATWG URL parser strips explicit :443 and dot segments
    # (including encoded dots), and escapes an apostrophe in the query.
    if (parts.port == 443 or "'" in parts.query or any(
            segment.lower().replace('%2e', '.') in ('.', '..') for segment in parts.path.split('/'))):
        raise AuthError('invalid_target_uri')
    if os.environ.get('NODE_TLS_REJECT_UNAUTHORIZED') == '0':
        raise AuthError('tls_verification_required')

    from playwright.sync_api import Error

    gateway = clients._gateway(port)
    gateway.available()
    proxy = {'server': gateway.server}
    if gateway.password:
        proxy.update(username='workbench', password=gateway.password)
    try:
        context = playwright.request.new_context(proxy=proxy)
        try:
            response = context.fetch(url, method=method, headers=headers,
                                     max_redirects=0, max_retries=0, timeout=8000)
            return response.status
        finally:
            # Disposing the context releases all buffered responses and its cookie jar.
            context.dispose()
    except Error:
        # Playwright call logs can contain URLs, request headers and proxy details.
        raise AuthError('request_failed') from None

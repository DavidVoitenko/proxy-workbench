"""Small adapters for an existing loopback Proxy Workbench gateway.

Only the gateway receives the local password. No control API key is needed.
Each factory checks the listener once, without fetching a site or retrying.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from http.client import HTTPConnection, HTTPException
import json
import os
from urllib.parse import urlsplit

from .server import DEFAULT_HOST, DEFAULT_PORT
from proxy_workbench.base.i18n import tr
from proxy_workbench.base.secrets import proxy_authorization


class GatewayError(RuntimeError):
    """A local configuration or readiness failure with a stable code."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class _Gateway:
    port: int
    password: str = field(repr=False)

    @property
    def server(self):
        return f'http://{DEFAULT_HOST}:{self.port}'

    def headers(self):
        if not self.password:
            return {}
        return {'Proxy-Authorization': proxy_authorization('workbench', self.password)}

    def available(self):
        # Direct origin-form request to the listener. Never follow a redirect
        # or use the caller's HTTP_PROXY, even for the readiness check.
        conn = HTTPConnection(DEFAULT_HOST, self.port, timeout=2)
        try:
            conn.request('GET', '/status', headers=self.headers())
            with conn.getresponse() as response:
                if response.status == 407:
                    raise GatewayError('authentication', tr(
                        'Проверьте пароль шлюза в PROXY_WORKBENCH_GATEWAY_TOKEN.',
                        'Check the gateway password in PROXY_WORKBENCH_GATEWAY_TOKEN.'))
                if response.status != 200:
                    raise ValueError()
                limit = 256 * 1024
                raw = response.read(limit + 1)
                if len(raw) > limit:
                    raise ValueError()
                status = json.loads(raw)
                count = status.get('available') if isinstance(status, dict) else None
                if type(count) is not int or count < 0:
                    raise ValueError()
        except (OSError, HTTPException):
            raise GatewayError('offline', tr(
                'Запустите Proxy Workbench и локальный шлюз. Проверьте порт.',
                'Start Proxy Workbench and its local gateway. Check the port.')) from None
        except (ValueError, RecursionError):
            raise GatewayError('invalid_status', tr(
                'Не удалось прочитать состояние шлюза. Проверьте его порт.',
                'Cannot read gateway status. Check the gateway port.')) from None
        finally:
            conn.close()
        if not count:
            raise GatewayError('empty', tr(
                'В пуле нет доступных прокси. Запустите проверку и проверьте фильтры шлюза.',
                'No proxies available. Run a scan and check the gateway filters.'))
        return count


def _gateway(port):
    if port is None:
        configured = os.environ.get('PROXY_WORKBENCH_GATEWAY_PORT', str(DEFAULT_PORT))
        if configured.isascii() and configured.isdecimal() and len(configured) <= 5:
            port = int(configured)
    if type(port) is not int or not 1 <= port <= 65535:
        raise GatewayError('invalid_port', tr('Укажите порт шлюза от 1 до 65535.',
                                              'Choose a gateway port from 1 to 65535.'))
    return _Gateway(port, os.environ.get('PROXY_WORKBENCH_GATEWAY_TOKEN', ''))


def check_gateway(*, port=None):
    """Return the number of available proxies or raise GatewayError."""
    return _gateway(port).available()


_SIGNATURE_FIELDS = {'Signature-Agent', 'Signature-Input', 'Signature'}


def _signer_gateway(port, signer):
    if signer is not None and not callable(getattr(signer, 'headers', None)):
        raise TypeError('Expected a signer with headers(method, url)')
    gateway = _gateway(port)
    gateway.available()
    return gateway


def _signature_headers(signer, method, url, headers, body):
    parts = urlsplit(url)
    if (method not in ('GET', 'HEAD') or parts.scheme != 'https' or not parts.hostname
            or parts.username is not None or '#' in url or body not in (None, b'')
            or headers.get('Content-Length', '0') != '0'
            or headers.get('Host', parts.netloc).lower() != parts.netloc.lower()):
        raise ValueError('Expected a bodyless HTTPS GET or HEAD with a matching Host')
    for key in headers:
        if key.lower().startswith('signature') or key.lower() in (
                'authorization', 'proxy-authorization', 'cookie', 'cookie2', 'transfer-encoding'):
            raise ValueError('Incompatible headers for a signed request')
    fields = signer.headers(method, url)
    if (type(fields) is not dict or fields.keys() != _SIGNATURE_FIELDS
            or any(type(value) is not str or not value.strip() or not value.isascii()
                   or not value.isprintable() for value in fields.values())):
        raise ValueError('Invalid signature headers')
    return fields


def requests_session(*, port=None, signer=None):
    """Return a requests.Session with an HTTP proxy for HTTP and HTTPS."""
    try:
        import requests
    except ImportError:
        raise GatewayError('missing_requests', tr('Установите requests в окружение приложения.',
                                                  'Install requests in your application environment.')) from None
    gateway = _signer_gateway(port, signer)

    # Keep the password out of Session.proxies, request headers and URLs.
    class LocalAdapter(requests.adapters.HTTPAdapter):
        def proxy_headers(self, proxy):
            return gateway.headers() if proxy == gateway.server else {}

        def send(self, request, **kwargs):
            if signer is not None:
                # A request-specific mapping must not bypass the chosen gateway.
                kwargs['proxies'] = {'http': gateway.server, 'https': gateway.server}
                verify = kwargs.get('verify', True)
                if verify is not True and not (isinstance(verify, str) and verify):
                    raise ValueError('Signed requests require TLS verification')
                wire = request.copy()
                wire.headers.update(_signature_headers(
                    signer, wire.method, wire.url, wire.headers, wire.body))
                try:
                    return super().send(wire, **kwargs)
                finally:
                    # Response and exception objects may retain the wire request.
                    for name in _SIGNATURE_FIELDS:
                        wire.headers.pop(name, None)
            return super().send(request, **kwargs)

    if signer is None:
        session = requests.Session()
    else:
        class SignedSession(requests.Session):
            def resolve_redirects(self, *args, **kwargs):
                # Also suppress Response.next when allow_redirects=False.
                return iter(())

        session = SignedSession()
    session.trust_env = False
    for scheme in ('http', 'https'):
        session.proxies[scheme] = gateway.server
        session.mount(scheme + '://', LocalAdapter())
    return session


def httpx_client(*, port=None, signer=None):
    """Return a synchronous httpx.Client with a proxy-scoped credential."""
    import httpx

    gateway = _signer_gateway(port, signer)
    proxy = httpx.Proxy(gateway.server, headers=gateway.headers())
    if signer is None:
        return httpx.Client(proxy=proxy, trust_env=False)

    class SignedTransport(httpx.HTTPTransport):
        def handle_request(self, request):
            # Hooks have already run. Sign a separate wire request so HTTPX
            # never copies signature headers into a redirect or auth retry.
            try:
                body = request.content
            except httpx.RequestNotRead:
                raise ValueError('Cannot sign a streaming request') from None
            if {'sni_hostname', 'target'} & request.extensions.keys():
                raise ValueError('Cannot override TLS identity or target for signed requests')
            # HTTPX uses "/" on the wire even if the caller supplied only an origin.
            url = request.url.copy_with(raw_path=request.url.raw_path)
            fields = _signature_headers(signer, request.method, str(url), request.headers, body)
            wire = httpx.Request(request.method, request.url, headers=request.headers,
                                 extensions=request.extensions)
            wire.headers.update(fields)
            return super().handle_request(wire)

    class SignedClient(httpx.Client):
        def send(self, request, *, auth=httpx.USE_CLIENT_DEFAULT, **kwargs):
            if auth is httpx.USE_CLIENT_DEFAULT:
                auth = self.auth
            if auth is not None:
                raise ValueError('Cannot combine authentication and signing')
            kwargs['follow_redirects'] = False
            response = super().send(request, auth=None, **kwargs)
            response.next_request = None
            return response

    return SignedClient(transport=SignedTransport(proxy=proxy, trust_env=False), trust_env=False)


def signed_playwright_request(playwright, url: str, *, signer, method: str = 'GET', port=None) -> int:
    """Issue one signed GET or HEAD with sync_playwright(), returning only the status."""
    from proxy_workbench.sites.signed_playwright import signed_playwright_request as request

    try:
        return request(playwright, url, signer=signer, method=method, port=port)
    except ModuleNotFoundError as exc:
        if exc.name not in ('playwright', 'playwright.sync_api'):
            raise
        raise GatewayError('missing_playwright', tr('Установите Playwright в окружение приложения.',
                                                    'Install Playwright in your application environment.')) from None


async def signed_scrapy_fetch(crawler, url: str, *, signer, port=None, method: str = 'GET'):
    """Check robots.txt and return one signed Scrapy response from an async spider."""
    from proxy_workbench.sites.signed_scrapy import fetch

    try:
        return await fetch(crawler, url, signer=signer, method=method, port=port)
    except ModuleNotFoundError as exc:
        if exc.name not in ('scrapy', 'scrapy.exceptions'):
            raise
        raise GatewayError('missing_scrapy', tr('Установите Scrapy в окружение приложения.',
                                                'Install Scrapy in your application environment.')) from None


def _report_refusal(response, body, port, header_file, refusal_sha256):
    """An exact operator-provided fixture, never a general refusal heuristic."""
    import base64
    import httpx
    import hashlib
    import re
    from proxy_workbench.sites import owner_fetch_cli
    from proxy_workbench.base.route_policy import unique_fields

    try:
        if (type(port) is not int or not 1 <= port <= 65535
                or response.url != f'http://127.0.0.1:{port}/api/fetch' or response.status != 200
                or type(refusal_sha256) is not str or not re.fullmatch('[0-9a-f]{64}', refusal_sha256)
                or type(body) is not bytes or len(body) > 384 * 1024):
            raise ValueError
        data = json.loads(body.decode('utf-8'), object_pairs_hook=unique_fields)
        if (type(data) is not dict or type(data['status']) is not int or not 200 <= data['status'] < 300
                or type(data['bytes']) is not int or not 0 < data['bytes'] <= 262144
                or not re.fullmatch('[a-f0-9]{64}', data['receipt'])):
            raise ValueError
        payload = base64.b64decode(data['body_base64'], validate=True)
        if len(payload) != data['bytes']:
            raise ValueError
        if hashlib.sha256(payload).hexdigest() != refusal_sha256:
            return {'reported': False}
        # Never use a URL or credential supplied by the response. One report,
        # no redirects, second GET or scheduled retry, even after a lost reply.
        token = owner_fetch_cli._header_token(header_file)
        raw, wait = owner_fetch_cli._post(port, token, dict(receipt=data['receipt'],
                                                         feedback='refused', pause_upstream=True))
        answer = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_fields)
        if (type(answer) is not dict or set(answer) != {'scope', 'paused', 'retry_after'}
                or answer['scope'] != 'endpoint_service' or answer['paused'] is not True
                or type(answer['retry_after']) is not int or answer['retry_after'] < 900
                or answer['retry_after'] != wait):
            raise ValueError
        return {'reported': True, 'retry_after': wait}
    except (owner_fetch_cli._Error, httpx.HTTPError, ValueError, TypeError, KeyError, OSError, RecursionError, AttributeError):
        raise GatewayError('unconfirmed_feedback', tr(
            'Пауза не подтверждена. Остановите запросы и проверьте квитанцию.',
            'Pause unconfirmed. Stop requests and check the receipt.')) from None


def report_playwright_refusal(response, *, port, header_file, refusal_sha256):
    """Check a sync Playwright response to the local owner POST and report an exact refusal once."""
    from playwright.sync_api import APIResponse, Error

    try:
        if not isinstance(response, APIResponse):
            raise ValueError
        return _report_refusal(response, response.body(), port, header_file, refusal_sha256)
    except (Error, ValueError):
        raise GatewayError('invalid_response', tr('Ответ недоступен.', 'Response unavailable.')) from None


async def report_scrapy_refusal(response, *, port, header_file, refusal_sha256):
    """Check an existing Scrapy response to the local owner POST, outside the downloader."""
    from scrapy.http import Response
    from scrapy.utils.asyncio import run_in_thread

    if not isinstance(response, Response):
        raise GatewayError('invalid_response', tr('Ответ недоступен.', 'Response unavailable.'))
    return await run_in_thread(_report_refusal, response, response.body, port, header_file, refusal_sha256)


def launch_chromium(playwright, *, port=None, headless=True, channel=None):
    """Launch bundled Chromium or a supported browser channel via sync_playwright()."""
    gateway = _gateway(port)
    gateway.available()
    proxy = {'server': gateway.server}
    if gateway.password:
        proxy.update(username='workbench', password=gateway.password)
    options = {'channel': channel} if channel else {}
    return playwright.chromium.launch(proxy=proxy, headless=headless, **options)


class ScrapyGatewayMiddleware:
    """Install at priority 760 after HttpProxyMiddleware. No retry hooks."""

    def __init__(self):
        self._gateway = _gateway(None)
        self._gateway.available()

    def process_request(self, request, spider=None):
        # Overwrite both the previous route and any authentication associated
        # with it. Never set Authorization, which belongs to the target site.
        request.meta['proxy'] = self._gateway.server
        request.meta['dont_retry'] = True
        request.headers.pop(b'Proxy-Authorization', None)
        if self._gateway.password:
            request.headers[b'Proxy-Authorization'] = self._gateway.headers()['Proxy-Authorization'].encode('ascii')

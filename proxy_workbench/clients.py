"""Small synchronous adapters for an existing loopback Proxy Workbench gateway.

Only the gateway receives the local password. No control API key is needed.
Each factory checks the listener once, without fetching a site or retrying.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from http.client import HTTPConnection, HTTPException
import json
import os

from .gateway import DEFAULT_HOST, DEFAULT_PORT
from .i18n import tr
from .secrets import proxy_authorization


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


def requests_session(*, port=None):
    """Return a requests.Session with an HTTP proxy for HTTP and HTTPS."""
    try:
        import requests
    except ImportError:
        raise GatewayError('missing_requests', tr('Установите requests в окружение приложения.',
                                                  'Install requests in your application environment.')) from None
    gateway = _gateway(port)
    gateway.available()

    # Keep the password out of Session.proxies, request headers and URLs.
    class LocalAdapter(requests.adapters.HTTPAdapter):
        def proxy_headers(self, proxy):
            return gateway.headers() if proxy == gateway.server else {}

    session = requests.Session()
    session.trust_env = False
    for scheme in ('http', 'https'):
        session.proxies[scheme] = gateway.server
        session.mount(scheme + '://', LocalAdapter())
    return session


def httpx_client(*, port=None):
    """Return a synchronous httpx.Client with a proxy-scoped credential."""
    import httpx

    gateway = _gateway(port)
    gateway.available()
    proxy = httpx.Proxy(gateway.server, headers=gateway.headers())
    return httpx.Client(proxy=proxy, trust_env=False)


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

"""Network checks, CORS, TLS and HTTP transport for the /v1 control API."""
from __future__ import annotations

import ipaddress
import json
import re
import select
import ssl
import threading
import time
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlsplit

from .v1_contract import API_VERSION, LOOPBACK_HOSTS, Request, Response
from .v1_errors import ApiError, _LoginPaused
from proxy_workbench.base.branding import PRODUCT_NAME, PRODUCT_VERSION
from proxy_workbench.base.i18n import tr
from proxy_workbench.base.local_network import BoundedLocalHTTPServer

_SINGLE_HEADERS = ('Host', 'Origin', 'Authorization', 'Content-Length')


def bad_framing(headers):
    """Reject ambiguous HTTP framing or duplicate security-sensitive headers."""
    if headers.get_all('Transfer-Encoding'):
        return 'Transfer-Encoding is not supported'
    for name in _SINGLE_HEADERS:
        if len(headers.get_all(name) or ()) > 1:
            return f'duplicate {name} header'
    length = headers.get('Content-Length')
    if length is not None and not re.fullmatch(r'\d+', length.strip()):
        return 'the Content-Length header is not a number'
    return None


_BRACKETED_HOST = re.compile(r'^\[([^\[\]]+)\](?::([0-9]{1,5}))?$')
_PORT_TEXT = re.compile(r'^[0-9]{1,5}$')


def _valid_port(text):
    return bool(_PORT_TEXT.fullmatch(text)) and 1 <= int(text) <= 65535


def host_header_name(host):
    """The name part of a ``Host`` header: no port, no IPv6 brackets, lower case."""
    name = (host or '').strip(' \t')
    if not name or any(ord(ch) <= 0x20 or ord(ch) == 0x7f for ch in name):
        return ''
    if name.startswith('['):
        match = _BRACKETED_HOST.fullmatch(name)
        if not match or ':' not in match.group(1):
            return ''
        if match.group(2) is not None and not _valid_port(match.group(2)):
            return ''
        try:
            ipaddress.IPv6Address(match.group(1))
        except ValueError:
            return ''
        return match.group(1).lower()
    if ']' in name or '[' in name:
        return ''
    if name.count(':') == 1:
        host_part, port_part = name.rsplit(':', 1)
        if not host_part or not _valid_port(port_part):
            return ''
        return host_part.lower()
    if ':' in name:
        try:
            ipaddress.IPv6Address(name)
        except ValueError:
            return ''
        return name.lower()
    return name.lower()


def is_loopback_host(host):
    """True for localhost, 127.0.0.1 and ::1, with or without a valid port."""
    return host_header_name(host) in LOOPBACK_HOSTS


class ControlHTTPServer(BoundedLocalHTTPServer):
    """Interrupt idle conditional reads on either HTTP listener's shutdown."""

    max_connections = 64
    client_timeout = 15

    def __init__(self, *args, **kwargs):
        self._stop_waits = threading.Event()
        super().__init__(*args, **kwargs)

    def shutdown(self):
        self._stop_waits.set()
        return super().shutdown()

    def server_close(self):
        self._stop_waits.set()
        return super().server_close()

    def finish_request(self, request, client_address):
        try:
            super().finish_request(request, client_address)
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            # A watcher can close during the reply or the next keep-alive
            # read. Do not log its address and a traceback on disconnect.
            pass

    def wait_cancelled(self, connection, seconds):
        # A long poll has already consumed its request. Stop waiting on EOF
        # or unexpected input without reading bytes from a subsequent request.
        until = time.monotonic() + seconds
        while (remaining := until - time.monotonic()) > 0:
            if self._stop_waits.wait(min(.25, remaining)):
                return True
            try:
                readable, _, failed = select.select([connection], [], [connection], 0)
            except (OSError, ValueError):
                return True
            if readable or failed:
                return True
        return self._stop_waits.is_set()


class ControlHTTPMixin:
    """Validate the configured listener and forward HTTP requests to handle()."""

    def blocked_upload(self, handler):
        """Reject a blocked sender before buffering a potentially large request body."""
        peer = handler.client_address[0]
        retry = self.auth_backoff.retry_after(peer)
        if retry:
            self.stats['requests'] += 1
            self.stats['denied'] += 1
            self.stats['rate_limited'] += 1
            request = Request(handler.command, handler.path, headers=dict(handler.headers), client_host=peer)
            return self._error(request, _LoginPaused(retry))

    def _check_config(self):
        """A network bind the Host check cannot serve is refused at construction."""
        if self.config.loopback_only and not is_loopback_host(self.config.host):
            raise ValueError(tr(
                'Для сетевого адреса включите allow_remote_bind и задайте allowed_hosts.',
                'A network bind requires allow_remote_bind and allowed_hosts.'))
        if not self.config.loopback_only and not self.config.allowed_hosts:
            raise ValueError(tr(
                f'API на {self.config.host} доступно из сети: задайте allowed_hosts, '
                'иначе проверка Host закроет всё.',
                f'the API on {self.config.host} is reachable from the network: set allowed_hosts, '
                'otherwise the Host check rejects everything'))

    def make_server(self, config=None):
        """A threading HTTP server around :meth:`handle`."""
        if config is not None:
            self.config = config
            self._check_config()
        api = self

        class Handler(BaseHTTPRequestHandler):
            server_version = f'{PRODUCT_NAME}/{PRODUCT_VERSION}'
            sys_version = ''
            protocol_version = 'HTTP/1.1'

            def log_message(self, *args):
                pass

            def do_GET(self):
                self._dispatch('GET')

            def do_HEAD(self):
                self._dispatch('HEAD')

            def do_POST(self):
                self._dispatch('POST')

            def do_PATCH(self):
                self._dispatch('PATCH')

            def do_PUT(self):
                # No route takes PUT; the pipeline answers the documented 405
                # with an Allow header instead of the stock HTML 501 page.
                self._dispatch('PUT')

            def do_DELETE(self):
                self._dispatch('DELETE')

            def do_OPTIONS(self):
                self._dispatch('OPTIONS')

            def _dispatch(self, method):
                if message := bad_framing(self.headers):
                    self.close_connection = True
                    body = json.dumps({'error': {
                        'code': 'E_VALIDATION_SCHEMA', 'message': message}}).encode('utf-8')
                    return self._send(Response(400, body, 'application/json; charset=utf-8'),
                                      head_only=method == 'HEAD')
                url = urlsplit(self.path)
                try:
                    # A negative length would make ``read`` wait for EOF and
                    # hold the worker thread until the client gave up.
                    length = max(0, int(self.headers.get('Content-Length') or 0))
                except ValueError:
                    length = 0
                # an oversized body is refused without being buffered in full
                capped = min(length, api.config.max_body_bytes + 1)
                if capped and (blocked := api.blocked_upload(self)):
                    self.close_connection = True
                    return self._send(blocked, head_only=method == 'HEAD')
                body = self.rfile.read(capped) if capped else b''
                if length > capped:
                    self.close_connection = True
                response = api.handle(Request(method=method, path=url.path, query=url.query,
                                              headers=dict(self.headers.items()), body=body,
                                              client_host=self.client_address[0],
                                              wait_cancelled=lambda delay: self.server.wait_cancelled(
                                                  self.connection, delay)))
                try:
                    self._send(response, head_only=method == 'HEAD')
                finally:
                    # The client can leave before the first event, even during the headers.
                    if response.stream is not None:
                        response.stream.close()

            def _send(self, response, head_only=False):
                self.send_response(response.status)
                self.send_header('Content-Type', response.content_type)
                self.send_header('X-Content-Type-Options', 'nosniff')
                self.send_header('Cache-Control', 'no-store')
                self.send_header('X-Workbench-Api-Version', API_VERSION)
                lower_names = {name.lower() for name, _ in response.headers}
                if ('access-control-allow-origin' not in lower_names
                        and 'cross-origin-resource-policy' not in lower_names):
                    self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
                for name, value in response.headers:
                    self.send_header(name, value)
                if self.close_connection and 'connection' not in lower_names:
                    self.send_header('Connection', 'close')
                if response.stream is None:
                    self.send_header('Content-Length', str(len(response.body)))
                    self.end_headers()
                    if not head_only:
                        self.wfile.write(response.body)
                    return
                self.send_header('Transfer-Encoding', 'chunked')
                self.end_headers()
                if head_only:
                    return
                for frame in response.stream:
                    payload = frame.encode('utf-8')
                    self.wfile.write(b'%x\r\n' % len(payload) + payload + b'\r\n')
                    self.wfile.flush()
                self.wfile.write(b'0\r\n\r\n')
                self.wfile.flush()

        server = ControlHTTPServer((self.config.host, self.config.port), Handler)
        server.daemon_threads = True
        if self.config.tls_cert:
            try:
                context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                context.minimum_version = ssl.TLSVersion.TLSv1_2
                context.load_cert_chain(self.config.tls_cert, self.config.tls_key)
                server.socket = context.wrap_socket(server.socket, server_side=True)
            except Exception:
                server.server_close()
                raise
        return server

    def _check_network(self, request):
        """Host, Origin and CORS follow the real model, not convenience."""
        host = (request.header('Host') or '').strip()
        if self.config.allowed_hosts:
            name = host_header_name(host)
            if name not in {allowed.lower() for allowed in self.config.allowed_hosts}:
                raise ApiError('E_AUTH_ORIGIN', status=403, details={'host': name},
                               action=tr('добавьте это имя в allowed_hosts',
                                         'add this name to allowed_hosts'))
        elif self.config.loopback_only and not is_loopback_host(host):
            raise ApiError('E_AUTH_ORIGIN', status=403, details={'host': host},
                           action=tr('локальный API принимает только loopback Host',
                                     'the local API accepts a loopback Host only'))
        origin = (request.header('Origin') or '').strip()
        if origin and origin not in self.config.allowed_origins:
            raise ApiError('E_AUTH_ORIGIN', status=403, details={'origin': origin},
                           action=tr('добавьте Origin в allowed_origins',
                                     'add the Origin to allowed_origins'))

    def _cors_headers(self, request):
        origin = (request.header('Origin') or '').strip()
        if not origin or origin not in self.config.cors_origins:
            return ()
        return (('Access-Control-Allow-Origin', origin),
                ('Access-Control-Allow-Methods', 'GET, POST, PATCH, DELETE, OPTIONS'),
                ('Access-Control-Allow-Headers',
                 'Authorization, Content-Type, Idempotency-Key, If-Match, If-None-Match'),
                ('Access-Control-Expose-Headers', 'ETag, Location, Retry-After, Warning'),
                ('Access-Control-Max-Age', '600'), ('Vary', 'Origin'))

    def _preflight(self, request):
        origin = (request.header('Origin') or '').strip()
        headers = self._cors_headers(request)
        if not headers:
            raise ApiError('E_AUTH_ORIGIN', status=403, details={'origin': origin},
                           action=tr('этот Origin не разрешён', 'this Origin is not allowed'))
        return Response(204, b'', 'text/plain; charset=utf-8', headers)

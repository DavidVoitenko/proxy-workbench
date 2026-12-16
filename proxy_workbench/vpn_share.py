"""Private, explicitly configured HTTPS handoff. No management routes or DNS discovery."""
from __future__ import annotations

import json
import re
import socketserver
import threading
from contextlib import suppress
from http.server import ThreadingHTTPServer

from . import route_policy, vpn_invite_page, vpn_share_tls, vpn_subscription
from .vpn_exits import VpnError
from .vpn_invites import Invitations


_ASSETS = {
    '/invite': ('text/html; charset=utf-8', vpn_invite_page.page),
    '/invite.js': ('text/javascript; charset=utf-8', vpn_invite_page.script),
    '/invite.css': ('text/css; charset=utf-8', vpn_invite_page.stylesheet),
}


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    block_on_close = False
    allow_reuse_address = False

    def __init__(self, settings, handler):
        self.settings = settings
        self.slots = threading.BoundedSemaphore(12)
        super().__init__((settings.host, settings.port), handler)

    def server_bind(self):
        # The configured IP is already canonical. Avoid a reverse lookup.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def verify_request(self, request, client_address):
        return self.settings.allows(client_address[0])

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            request.settimeout(vpn_subscription.REQUEST_TIMEOUT)
            context = self.settings.context()
            with context.wrap_socket(request, server_side=True) as tls:
                self.finish_request(tls, client_address)
        except Exception:
            pass  # Never echo the request line, peer or TLS diagnostics.
        finally:
            request.close()
            self.slots.release()

    def handle_error(self, request, client_address):
        pass


class DeviceShare:
    """One bounded listener for a Preview, bound only after explicit user approval."""

    def __init__(self, owner):
        self.owner = owner
        self.settings = None
        self.ready = 'off'
        try:
            self.settings = vpn_share_tls.load_settings()
            if self.settings is not None:
                self.ready = 'ready'
        except VpnError:
            self.ready = 'invalid'
        self._ledger = Invitations(clock=owner._clock, monotonic=owner._monotonic)
        self._shared = set()
        self._server = None
        self._stopping = threading.Event()

    def _open(self):
        if self.settings is None or self._stopping.is_set():
            raise VpnError('invalid_share_settings')
        self.settings.context()
        if self._server is None:
            try:
                server = _Server(self.settings, _handler(self))
            except OSError:
                raise VpnError('share_unavailable') from None
            self._server = server
            self._stop_timer = threading.Event()
            worker = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': .1},
                                      name='pwb-device-https', daemon=True)
            try:
                worker.start()
                threading.Thread(target=self._watch, args=(self._stop_timer,),
                                 name='pwb-device-expiry', daemon=True).start()
            except Exception:
                if worker.is_alive():
                    server.shutdown()
                server.server_close()
                self._server = None
                raise VpnError('share_unavailable') from None

    def _watch(self, stop):
        while not stop.wait(1):
            with self.owner._lock:
                if stop.is_set() or self._stopping.is_set():
                    break
                try:
                    self.settings.context()
                    active = {r['grant']['id'] for r in self.owner.status()['served']}
                    for key in set(self._ledger.sweep()) | (self._shared - active):
                        self._forget(key)
                        with suppress(VpnError):
                            self.owner.revoke(key)
                    if not self._shared:
                        self._close_listener()
                        break
                except Exception:
                    self.close()
                    break

    def _forget(self, key):
        self._ledger.revoke(key)
        self._shared.discard(key)

    def _close_listener(self):
        server, self._server = self._server, None
        if server is not None:
            self._stop_timer.set()
            server.shutdown()
            server.server_close()

    def close(self):
        with self.owner._lock:
            self._stopping.set()
            for key in tuple(self._shared):
                with suppress(VpnError):
                    self.owner.revoke(key)
            self._shared.clear()
            self._ledger.clear()
            self._close_listener()

    def revoke(self, key):
        with self.owner._lock:
            self._forget(key)
            if not self._shared:
                self._close_listener()

    def describe(self, key):
        with self.owner._lock:
            if key in self._shared:
                return 'claimed' if self._ledger.is_active(key) else 'pending'
            return None

    def offer(self, issued, *, kind, minutes):
        """Exchange a new, owner-issued local URL for a short-lived URL fragment."""
        grant = issued['grant']
        key = grant['id']
        with self.owner._lock:
            if self.owner._closed or not self.owner._permits_delivery():
                raise VpnError('preview_expired')
            self._open()
            try:
                token = issued['url'].rsplit('/', 1)[-1]
                ttl = min(minutes, 10)
                ticket = self._ledger.create(key, token, kind=kind, expires_at=grant['expires_at'], minutes=ttl)
                self._shared.add(key)
                return dict(grant=grant, invitation=self.settings.origin + '/invite#' + ticket, minutes=ttl)
            except Exception:
                self.revoke(key)
                raise

    def _claim(self, ticket):
        with self.owner._lock:
            if self._stopping.is_set() or not self.owner._permits_delivery() or self.owner._limited():
                raise VpnError('denied')
            try:
                key, token, kind = self._ledger.claim(ticket)
            except VpnError:
                self.owner._fail()
                raise
            served = self.owner._served.get(vpn_subscription._digest(token))
            if (not self.accepts(key) or served is None or served.grant_id != key or served.kind != kind or
                    not any(item['grant']['id'] == key for item in self.owner.status()['served'])):
                self._forget(key)
                raise VpnError('denied')
            return dict(url=self.settings.origin + '/sub/' + token, kind=kind)

    def accepts(self, key):
        return key in self._shared and not self._stopping.is_set() and self._ledger.is_active(key)


def _handler(share):
    owner = share.owner

    class Handler(vpn_subscription._handler(owner)):
        def _send(self, status, content=b'', mime=None):
            self.close_connection = True
            self._reply_started = True
            self.send_response_only(status)
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Security-Policy', "default-src 'none'; script-src 'self'; style-src 'self'; "
                             "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
            self.send_header('Referrer-Policy', 'same-origin')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
            if mime:
                self.send_header('Content-Type', mime)
            self.send_header('Connection', 'close')
            self.send_header('Content-Length', str(len(content)))
            self.end_headers()
            if content:
                self.wfile.write(content)

        def _addressed(self):
            return (self.server is share._server and not share._stopping.is_set()
                    and self.headers.get_all('Host') == [share.settings.origin[8:]]
                    and self.headers.get_all('Sec-Fetch-Site') in (None, ['none'], ['same-origin'])
                    and 'Transfer-Encoding' not in self.headers and 'Expect' not in self.headers)

        def do_GET(self):
            if (not self._addressed() or self.headers.get_all('Content-Length') not in (None, ['0'])
                    or 'Origin' in self.headers):
                return self._send(403)
            if self.path in _ASSETS:
                mime, asset = _ASSETS[self.path]
                return self._send(200, asset(), mime)
            if not vpn_subscription._PATH.fullmatch(self.path):
                return self._send(404)
            try:
                with owner._reads:
                    owner._request(self, share=share)
            except Exception:
                if not getattr(self, '_reply_started', False):
                    self._send(404)

        def do_POST(self):
            if (not self._addressed() or self.path != '/claim'
                    or self.headers.get_all('Origin') != [share.settings.origin]
                    or self.headers.get_all('Content-Type') != ['application/json']
                    or len(self.headers.get_all('Content-Length', [])) != 1
                    or not re.fullmatch('[1-9][0-9]{0,2}', self.headers.get('Content-Length', ''))):
                return self._send(403)
            try:
                raw = self.rfile.read(int(self.headers['Content-Length']))
                body = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
                if type(body) is not dict or set(body) != {'ticket'}:
                    raise VpnError('denied')
                result = share._claim(body['ticket'])
                payload = json.dumps(result).encode('ascii')
            except Exception:
                return self._send(404)
            self._send(200, payload, 'application/json; charset=utf-8')

    return Handler

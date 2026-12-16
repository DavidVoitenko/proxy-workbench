"""Private HTTPS handoff and optional per-device self-service. No desktop API."""
from __future__ import annotations

from collections import deque
import json
import os
import re
import socketserver
import threading
from contextlib import suppress
from http.server import ThreadingHTTPServer

from . import phone_control, phone_control_page, route_policy, vpn_invite_page, vpn_reach_page, vpn_share_tls, vpn_subscription
from .vpn_reach import Reach
from .vpn_exits import VpnError
from .vpn_invites import Invitations, picture_payload
from .vpn_personal import _selection


_ASSETS = {
    '/phone': ('text/html; charset=utf-8', phone_control_page.page),
    '/phone.js': ('text/javascript; charset=utf-8', phone_control_page.script),
    '/phone.css': ('text/css; charset=utf-8', phone_control_page.stylesheet),
    '/check': ('text/html; charset=utf-8', vpn_reach_page.page),
    '/check.js': ('text/javascript; charset=utf-8', vpn_reach_page.script),
    '/check.css': ('text/css; charset=utf-8', vpn_reach_page.stylesheet),
    '/invite': ('text/html; charset=utf-8', vpn_invite_page.page),
    '/invite.js': ('text/javascript; charset=utf-8', vpn_invite_page.script),
    '/invite.css': ('text/css; charset=utf-8', vpn_invite_page.stylesheet),
}


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    block_on_close = False
    # A new check can follow immediately after the previous TLS connection
    # closed. Rebind the exact address past TIME_WAIT, never share a listener.
    allow_reuse_address = os.name == 'posix'
    allow_reuse_port = False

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
        self._reach = Reach(clock=owner._clock, monotonic=owner._monotonic)
        self._reach_failures = deque(maxlen=vpn_subscription.FAIL_LIMIT)
        self._server = None
        self._stopping = threading.Event()
        self.phone = phone_control.Controls(self)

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
                    if self._shared:
                        active = {r['grant']['id'] for r in self.owner.status()['served']}
                        for key in set(self._ledger.sweep()) | (self._shared - active):
                            self._forget(key)
                            with suppress(VpnError):
                                self.owner.revoke(key)
                        # A failed phone clock invalidates that capability,
                        # never unrelated subscriptions on the listener.
                        with suppress(VpnError):
                            self.phone.sweep()
                    if self._close_if_idle():
                        break
                except Exception:
                    self.close()
                    break

    def _forget(self, key):
        self.phone.forget(key)
        self._ledger.revoke(key)
        self._shared.discard(key)
        if not any(item.grant_id == key for item in self.owner._served.values()):
            self.owner._https_only.discard(key)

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
            self.phone.clear()
            self._ledger.clear()
            self._reach.clear()
            self._reach_failures.clear()
            self._close_listener()

    def revoke(self, key):
        with self.owner._lock:
            self._forget(key)
            self._close_if_idle()

    def _close_if_idle(self):
        if self._shared or self._reach.status()['state'] == 'pending':
            return False
        self._close_listener()
        return True

    def check_link(self):
        """One pending exchange per owner. This creates no subscription or proxy access."""
        with self.owner._lock:
            if self.owner._closed or not self.owner._permits_delivery():
                raise VpnError('preview_expired')
            self._open()
            try:
                issued = self._reach.issue()
                issued['url'] = self.settings.origin + '/check#' + issued.pop('ticket')
                return issued
            except Exception:
                self._reach.clear()
                self._close_if_idle()
                raise

    def check_status(self):
        with self.owner._lock:
            return self._reach.status()

    def cancel_check(self, identifier):
        with self.owner._lock:
            result = self._reach.revoke(identifier)
            self._close_if_idle()
            return result

    def _exchange(self, server, path, body):
        # The request may have been held open across a listener restart.
        # The guard is checked again after the complete body has arrived.
        with self.owner._lock:
            if (self._stopping.is_set() or self.owner._closed or server is not self._server
                    or not self.owner._permits_delivery()):
                raise VpnError('denied')
            now = self.owner._monotonic()
            failures = self._reach_failures
            while failures and now - failures[0] >= vpn_subscription.FAIL_WINDOW:
                failures.popleft()
            if len(failures) >= vpn_subscription.FAIL_LIMIT:
                raise VpnError('denied')
            try:
                if path == '/check/begin' and set(body) == {'ticket'}:
                    return {'challenge': self._reach.begin(body['ticket'])}
                if path == '/check/finish' and set(body) == {'challenge'}:
                    self._reach.finish(body['challenge'])
                    return {'confirmed': True}
                raise VpnError('denied')
            except VpnError:
                # A mistyped check link cannot consume a subscription's error budget.
                failures.append(now)
                raise

    def describe(self, key):
        with self.owner._lock:
            if key in self._shared:
                return 'claimed' if self._ledger.is_active(key) else 'pending'
            return None

    def require_https_exits(self, selection):
        # TLS on this listener cannot protect a plaintext hop from the
        # phone to a proxy. Check the whole selection before opening it.
        with self.owner._desk.lock:
            keys = set(_selection(selection))
            available = self.owner._pool._available(keys)
            if keys != set(available) or any(
                    not item['proxy'].startswith('https://') for _, item in available.values()):
                raise VpnError('https_exit_required')

    def offer(self, issued, *, kind, minutes):
        """Exchange a new, owner-issued local URL for a short-lived URL fragment."""
        grant = issued['grant']
        key = grant['id']
        with self.owner._lock:
            if self.owner._closed or not self.owner._permits_delivery():
                raise VpnError('preview_expired')
            self.require_https_exits(grant['selection'])
            self._open()
            try:
                token = issued['url'].rsplit('/', 1)[-1]
                ttl = min(minutes, 10)
                ticket = self._ledger.create(key, token, kind=kind, expires_at=grant['expires_at'], minutes=ttl)
                self._shared.add(key)
                self.owner._https_only.add(key)
                return dict(grant=grant, invitation=self.settings.origin + '/invite#' + ticket, minutes=ttl)
            except Exception:
                self.revoke(key)
                raise

    def pictures(self, body):
        """Desktop-only mutation. An empty set withdraws pictures before claim."""
        if set(body) != {'action', 'id', 'ticket', 'pictures', 'confirm_pictures', 'sequence'}:
            raise VpnError('invalid_request')
        if type(body['id']) is not str or type(body['sequence']) is not int or not 1 <= body['sequence'] <= 2**31:
            raise VpnError('invalid_request')
        if body['confirm_pictures'] is not True:
            raise VpnError('confirmation_required')
        payload = picture_payload(body['pictures'])
        with self.owner._lock:
            if (self._server is None or self._stopping.is_set() or self.owner._closed
                    or body['id'] not in self._shared or not self.owner._permits_delivery()):
                raise VpnError('denied')
            self._ledger.set_pictures(body['id'], body['ticket'], payload, body['sequence'])
            return {'attached': bool(payload)}

    def _claim(self, ticket, *, peer=None):
        with self.owner._lock:
            if self._stopping.is_set() or not self.owner._permits_delivery() or self.owner._limited():
                raise VpnError('denied')
            try:
                key, token, kind, pictures = self._ledger.claim_with_pictures(ticket)
            except VpnError:
                self.owner._fail()
                raise
            served = self.owner._served.get(vpn_subscription._digest(token))
            if (not self.accepts(key) or key not in self.owner._https_only
                    or served is None or served.grant_id != key or served.kind != kind):
                self._forget(key)
                raise VpnError('denied')
            try:
                self.settings.context()
                with self.owner._desk.lock:
                    self.owner._check_shared(served)
                if not self.owner._permits_delivery():
                    raise VpnError('denied')
            except Exception:
                self._forget(key)
                with suppress(VpnError):
                    self.owner.revoke(key)
                raise VpnError('denied') from None
            if peer is not None:
                self.phone.claimed(key, peer)
            result = dict(url=self.settings.origin + '/sub/' + token, kind=kind)
            if pictures:
                result['pictures'] = pictures
            return result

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
            images = 'img-src data:; ' if self.path == '/invite' else ''
            self.send_header('Content-Security-Policy', images + "default-src 'none'; script-src 'self'; style-src 'self'; "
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
            if (not self._addressed() or self.path not in ('/claim', '/check/begin', '/check/finish', *phone_control.ROUTES)
                    or self.headers.get_all('Origin') != [share.settings.origin]
                    or self.headers.get_all('Content-Type') != ['application/json']
                    or len(self.headers.get_all('Content-Length', [])) != 1
                    or not re.fullmatch('[1-9][0-9]{0,2}', self.headers.get('Content-Length', ''))):
                return self._send(403)
            try:
                raw = self.rfile.read(int(self.headers['Content-Length']))
                body = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
                if type(body) is not dict:
                    raise VpnError('denied')
                if self.path == '/claim':
                    if set(body) != {'ticket'}:
                        raise VpnError('denied')
                    with owner._lock:
                        if self.server is not share._server:
                            raise VpnError('denied')
                        result = share._claim(body['ticket'], peer=self.client_address[0])
                        return self._send(200, json.dumps(result).encode('ascii'),
                                          'application/json; charset=utf-8')
                else:
                    if any(name in self.headers for name in ('Cookie', 'Authorization', 'Proxy-Authorization')):
                        raise VpnError('denied')
                    if self.path in phone_control.ROUTES:
                        # Serialize the short response with desktop cancellation.
                        # A delayed reader cannot obtain a fresh proof afterwards.
                        with owner._lock:
                            result = share.phone.exchange(self.server, self.client_address[0], self.path, body)
                            payload = json.dumps(result).encode('ascii')
                            return self._send(200, payload, 'application/json; charset=utf-8')
                    result = share._exchange(self.server, self.path, body)
                payload = json.dumps(result).encode('ascii')
            except Exception:
                if getattr(self, '_reply_started', False):
                    return
                return self._send(404)
            self._send(200, payload, 'application/json; charset=utf-8')

    return Handler

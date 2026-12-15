"""Same-machine subscription server for one explicitly approved device profile.

Integration contract (GUI). Every method raises only VpnError with a fixed code.

    subs = Subscriptions(desk)                 # opens no socket, file or vault
    answer = subs.issue(selection, kind='sing-box' | 'links', ttl=seconds, confirm=True,
                        include_credentials=False, confirm_credentials=False)
    answer['grant']    # public dict from GrantStore (id, state, expires_at, selection...)
    answer['url']      # 'http://127.0.0.1:<port>/sub/<token>' - SECRET, show once, never log
    subs.revoke(grant_id)  -> public grant summary (idempotent, waits for an in-flight reply)
    subs.status()          -> JSON-safe dict, no token, URL, address or credential
    subs.close()           # idempotent: stops the listener, revokes this session's grants

Optional keywords of the constructor: data (grant store directory, default
desk.path.parent), clock (wall time for the pool and the store), monotonic
(rate limiter clock).

Rules:
- Nothing listens until the first successful issue(). The listener binds only
  127.0.0.1 on a kernel-chosen port. No LAN address, DNS or route change.
- `selection` is the vpn_personal shape [{'id', 'revision', 'storage'}] taken
  from PersonalPool.candidates(). issue() renders the profile once before the
  grant exists, so an undeliverable selection never produces a token.
- Every flag is a strict bool. Credentials are included only when both
  include_credentials and confirm_credentials are True.
- Only tokens issued by this instance are served. They live in memory as a
  SHA-256 digest; a new instance, close() or a locked/closed desk never brings
  an earlier grant back. On any refusal for a known token (revoked, expired,
  stale revision, locked vault, missing or unchecked access, store failure)
  the grant is revoked and forgotten; the owner must issue a new one. A closed
  desk stops the whole service.
- Every GET re-runs GrantStore.authorize() (revocation, expiry, revision) and
  PersonalPool.approve()/resolve() on a private pool. Reading a subscription
  never runs a check, provider sync or any outbound connection.
- HTTP: GET /sub/<token> only, exact Host 127.0.0.1:<port>, no Origin, no
  query, no CORS, no redirect, Cache-Control: no-store. Every refusal is a
  bodiless 403/404/405; after FAIL_LIMIT refusals in FAIL_WINDOW seconds every
  request gets 429. Nothing is logged: no URL, token or client address.
"""
from __future__ import annotations

from collections import deque
import hashlib
from http.server import BaseHTTPRequestHandler
from pathlib import Path
import re
import threading
import time

from . import vpn_devices, vpn_grants
from .local_network import LocalHTTPServer
from .vpn_exits import VpnError
from .vpn_personal import PersonalPool


HOST = '127.0.0.1'
KINDS = ('links', 'sing-box')
FAIL_LIMIT = 20
FAIL_WINDOW = 60.0
REQUEST_TIMEOUT = 5.0
UPDATE_INTERVAL_HOURS = 1

_PATH = re.compile(r'/sub/(pwg_[A-Za-z0-9_-]{43})')
_TYPES = {'links': 'text/plain; charset=utf-8', 'sing-box': 'application/json'}
_RENDER = {'links': vpn_devices.render_links, 'sing-box': vpn_devices.render_sing_box}
_HEADERS = (
    ('Cache-Control', 'no-store, max-age=0'),
    ('Pragma', 'no-cache'),
    ('X-Content-Type-Options', 'nosniff'),
    ('Referrer-Policy', 'no-referrer'),
    ('Content-Security-Policy', "default-src 'none'; frame-ancestors 'none'"),
    ('Cross-Origin-Resource-Policy', 'same-origin'),
)


def _digest(token):
    return hashlib.sha256(b'pwb-vpn-subscription-v1\0' + token.encode('ascii')).digest()


class _Served:
    __slots__ = ('grant_id', 'kind', 'credentials')

    def __init__(self, grant_id, kind, credentials):
        self.grant_id = grant_id
        self.kind = kind
        self.credentials = credentials


class _Server(LocalHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def handle_error(self, request, client_address):
        # The default prints a traceback with the client address to stderr.
        pass


class Subscriptions:
    """One owner-approved delivery point per issue(); see the module header."""

    def __init__(self, desk, *, data=None, clock=time.time, monotonic=time.monotonic):
        self._desk = desk
        self._data = Path(desk.path.parent if data is None else data)
        self._clock = clock
        self._monotonic = monotonic
        self._pool = PersonalPool(desk, clock=clock)
        self._store = None
        self._lock = threading.RLock()
        self._served = {}
        self._failures = deque()
        self._server = None
        self._thread = None
        self._closed = False

    def __repr__(self):
        return 'Subscriptions(<private>)'

    def __reduce__(self):
        raise TypeError('Subscriptions cannot be serialized')

    # -- owner actions ---------------------------------------------------

    def issue(self, selection, *, kind, ttl, confirm, include_credentials=False, confirm_credentials=False) -> dict:
        """Owner action: grant one device the current approved selection. The
        returned 'url' carries the only copy of the token."""
        if confirm is not True or type(include_credentials) is not bool or type(confirm_credentials) is not bool:
            raise VpnError('confirmation_required')
        if include_credentials and not confirm_credentials:
            raise VpnError('confirmation_required')
        if type(kind) is not str or kind not in KINDS:
            raise VpnError('invalid_kind')
        with self._lock:
            if self._closed or self._desk.closed:
                raise VpnError('closed')
            store = self._grants()
            # Prove the profile renders before any token exists.
            try:
                available = self._pool.candidates()
                self._pool.approve(selection, confirm=True)
                self._render(self._pool.resolve(), kind, include_credentials)
            finally:
                self._pool.revoke()
            issued = store.issue(selection, available=available, ttl=ttl, confirm=True)
            grant = issued.grant
            try:
                port = self._listen()
            except BaseException:
                self._end(grant['id'])
                raise
            token = issued.take()
            self._served[_digest(token)] = _Served(grant['id'], kind, include_credentials)
            return dict(grant=grant, url=f'http://{HOST}:{port}/sub/{token}')

    def revoke(self, grant_id) -> dict:
        """Idempotent; also ends grants left by an earlier run. After it returns
        no reply for this grant is generated."""
        with self._lock:
            for digest, served in list(self._served.items()):
                if served.grant_id == grant_id:
                    del self._served[digest]
            return self._grants().revoke(grant_id)

    def status(self) -> dict:
        with self._lock:
            served = {item.grant_id: item for item in self._served.values()}
            grants, store = [], 'not_created'
            if self._store is not None:
                try:
                    rows = self._store.status()['grants']
                    store = 'ok'
                except VpnError:
                    rows, store = [], 'unavailable'
                for row in rows:
                    item = served.get(row['id'])
                    if item is not None:
                        grants.append(dict(grant=row, kind=item.kind, credentials=item.credentials))
            port = self._server.server_address[1] if self._server is not None else None
            return dict(listening=port is not None, port=port, closed=self._closed, store=store,
                        rate_limited=self._limited(), served=grants)

    def close(self) -> None:
        """Stop serving and revoke every grant issued by this instance."""
        with self._lock:
            served, self._served = list(self._served.values()), {}
            self._closed = True
            server, self._server = self._server, None
            thread, self._thread = self._thread, None
            self._pool.revoke()
            for item in served:
                try:
                    self._store.revoke(item.grant_id)
                except VpnError:
                    pass
        if server is not None:
            server.shutdown()
            server.server_close()
        if thread is not None and thread is not threading.current_thread():
            thread.join(REQUEST_TIMEOUT)

    # -- internals -------------------------------------------------------

    def _grants(self):
        if self._store is None:
            self._store = vpn_grants.GrantStore(self._data, clock=self._clock)
        return self._store

    @staticmethod
    def _render(exits, kind, credentials):
        return _RENDER[kind](exits, include_credentials=credentials, confirm=credentials).to_bytes()

    def _end(self, grant_id):
        try:
            self._store.revoke(grant_id)
        except VpnError:
            pass

    def _listen(self):
        if self._server is None:
            try:
                server = _Server((HOST, 0), _handler(self))
            except OSError:
                raise VpnError('server_unavailable') from None
            thread = threading.Thread(target=server.serve_forever, kwargs=dict(poll_interval=0.1),
                                      name='vpn-subscription', daemon=True)
            thread.start()
            self._server, self._thread = server, thread
        return self._server.server_address[1]

    def _limited(self):
        now = self._monotonic()
        while self._failures and now - self._failures[0] >= FAIL_WINDOW:
            self._failures.popleft()
        return len(self._failures) >= FAIL_LIMIT

    def _fail(self):
        self._failures.append(self._monotonic())

    def _request(self, handler):
        """Return (status, body, content type). Runs on a server thread."""
        with self._lock:
            server = self._server
            if self._closed or server is None:
                return 404, b'', None
            if self._limited():
                return 429, b'', None
            hosts = handler.headers.get_all('Host') or []
            if (handler.client_address[0] != HOST or hosts != [f'{HOST}:{server.server_address[1]}']
                    or handler.headers.get('Origin') is not None):
                self._fail()
                return 403, b'', None
            match = _PATH.fullmatch(handler.path)
            served = self._served.get(_digest(match.group(1))) if match else None
            if served is None:
                self._fail()
                return 404, b'', None
            token = match.group(1)
            if self._desk.closed:
                self._fail()
                halt = True
            else:
                halt = False
                try:
                    grant = self._store.authorize(token, available=self._pool.candidates())
                    if grant.grant_id != served.grant_id:
                        raise VpnError('denied')
                    self._pool.approve(grant.rows(), confirm=True)
                    body = self._render(self._pool.resolve(), served.kind, served.credentials)
                    return 200, body, _TYPES[served.kind]
                except Exception:
                    # Fail closed: this token never works again.
                    self._fail()
                    self._served.pop(_digest(token), None)
                    self._end(served.grant_id)
                finally:
                    self._pool.revoke()
        if halt:
            self.close()
        return 404, b'', None


def _handler(owner):
    class Handler(BaseHTTPRequestHandler):
        server_version = 'pwb'
        sys_version = ''
        timeout = REQUEST_TIMEOUT

        def log_message(self, format, *args):
            pass

        def send_error(self, code, message=None, explain=None):
            # Malformed requests: no echo of the request line in the body.
            self._reply(code if code in (400, 408, 414, 431) else 400)

        def _reply(self, status, body=b'', content_type=None):
            try:
                self.send_response_only(status)
                self.send_header('Server', 'pwb')
                self.send_header('Date', self.date_time_string())
                for name, value in _HEADERS:
                    self.send_header(name, value)
                if status == 405:
                    self.send_header('Allow', 'GET')
                if status == 429:
                    self.send_header('Retry-After', str(int(FAIL_WINDOW)))
                if content_type is not None:
                    self.send_header('Content-Type', content_type)
                    self.send_header('profile-update-interval', str(UPDATE_INTERVAL_HOURS))
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Connection', 'close')
                self.end_headers()
                if body and self.command != 'HEAD':
                    self.wfile.write(body)
            except OSError:
                pass
            self.close_connection = True

        def do_GET(self):
            try:
                status, body, content_type = owner._request(self)
            except Exception:
                status, body, content_type = 404, b'', None
            self._reply(status, body, content_type)

        def _refuse(self):
            with owner._lock:
                owner._fail()
            self._reply(405)

        do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = do_TRACE = do_CONNECT = _refuse

    return Handler

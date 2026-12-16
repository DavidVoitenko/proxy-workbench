"""Same-machine subscription server for one explicitly approved device profile.

Integration contract (GUI). Every method raises only VpnError with a fixed code.

    subs = Subscriptions(desk)                 # opens no socket, file or vault
    answer = subs.issue(selection, kind='sing-box' | 'links', ttl=seconds, confirm=True,
                        include_credentials=False, confirm_credentials=False)
    answer['grant']    # public dict from GrantStore (id, state, expires_at, selection...)
    answer['url']      # 'http://127.0.0.1:<port>/sub/<token>' - SECRET, show once, never log
    subs.renew(grant_id, ttl=seconds, confirm=True) -> status(), no URL or token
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
from contextlib import suppress
import hashlib
import hmac
import json
import secrets
from http.server import BaseHTTPRequestHandler
from pathlib import Path
import re
import threading
import time

from . import route_policy, vpn_devices, vpn_grants
from .local_network import LocalHTTPServer
from .vpn_exits import VpnError
from .vpn_personal import PersonalPool


HOST = '127.0.0.1'
KINDS = tuple(vpn_devices.RENDERERS)
FAIL_LIMIT = 20
FAIL_WINDOW = 60.0
REQUEST_TIMEOUT = 5.0
UPDATE_INTERVAL_HOURS = 1

_PATH = re.compile(r'/sub/(pwg_[A-Za-z0-9_-]{43})')
_TYPES = {'links': 'text/plain; charset=utf-8', 'sing-box': 'application/json',
          'clash':'application/yaml', 'base64':'text/plain; charset=us-ascii'}
_RENDER = vpn_devices.RENDERERS
_STANDARD_RENDERERS = _RENDER.copy()
_MAX_SEALED_PROFILE = 256 * 1024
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


def normalized_policy(kind, document):
    """Restrict portable profiles to the exact-host subset both clients implement."""
    if document is None:
        return None
    if kind not in ('sing-box', 'clash') or type(document) is not dict:
        raise VpnError('invalid_policy')
    try:
        policy = route_policy.Policy(document).document()
    except (ValueError, TypeError, RecursionError):
        raise VpnError('invalid_policy') from None
    rules = vpn_devices._destination_rules(policy)
    if len({host for host, _ in rules}) != len(rules):
        raise VpnError('invalid_policy')
    return policy


def _policy_digest(document):
    if document is None:
        return None
    return hashlib.sha256(vpn_grants._policy_text(document).encode('ascii')).digest()


def render_profile(exits, kind, credentials, confirm, document):
    # Give the renderer an independent copy. Its output is compared with
    # the original approved rules even if a renderer mutates its argument.
    options = {} if document is None else {'destination_policy': route_policy.Policy(document).document()}
    content = _RENDER[kind](exits, include_credentials=credentials, confirm=confirm, **options).to_bytes()
    if document is not None:
        vpn_devices.verify_restricted_profile(kind, content, exits, credentials, document)
    return content


_STANDARD_PROFILE = render_profile


def _profile_binding(token, served, exits, document):
    # Exit.id deliberately excludes the password. Authenticate all inputs,
    # including credentials even when the device won't receive them.
    members = [(item.id, item.source.value, item.udp, item.ipv6,
                item.entry.endpoint.scheme, item.entry.endpoint.host, item.entry.endpoint.port,
                item.entry.username, item.entry.password) for item in exits]
    payload = json.dumps([served.grant_id, served.kind, served.credentials, document, members],
                         separators=(',', ':'), ensure_ascii=False).encode()
    return hmac.digest(token, b'pwb-subscription-input-v1\0' + payload, 'sha256')


class _Served:
    __slots__ = ('grant_id', 'kind', 'credentials', 'identities', 'policy_digest', 'country_plan', 'sealed')

    def __init__(self, grant, kind, credentials, available, policy, country_plan):
        self.sealed = None
        self.country_plan = country_plan
        self.policy_digest = _policy_digest(policy)
        self.grant_id = grant['id']
        self.kind = kind
        self.credentials = credentials
        # Keep only the selected opaque proofs. A reopened vault can have
        # identical public rows but must not be asked for its credentials.
        self.identities = {}
        for row in grant['selection']:
            key = row['id'], row['revision'], row['storage']
            self.identities[key] = available.identities[key]


    def checked_policy(self, policy):
        document = policy.document() if policy is not None else None
        if _policy_digest(document) != self.policy_digest:
            raise VpnError('denied')
        return document


class _Server(LocalHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def handle_error(self, request, client_address):
        # The default prints a traceback with the client address to stderr.
        pass


class Subscriptions:
    """One owner-approved delivery point per issue(); see the module header."""

    def __init__(self, desk, *, data=None, clock=time.time, monotonic=time.monotonic, permits_delivery=None):
        self._desk = desk
        self._permits_delivery = permits_delivery if permits_delivery is not None else lambda: True
        self._data = Path(desk.path.parent if data is None else data)
        self._clock = clock
        self._monotonic = monotonic
        self._pool = PersonalPool(desk, clock=clock)
        self._store = None
        self._lock = threading.RLock()
        # Serialize device reads (including the failure limit), without
        # making owner revocation wait for an uncommitted profile.
        self._reads = threading.Lock()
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

    def issue(self, selection, *, kind, ttl, confirm, include_credentials=False, confirm_credentials=False,
              destination_policy=None, country_plan=None) -> dict:
        """Owner action: grant one device the current approved selection. The
        returned 'url' carries the only copy of the token."""
        if confirm is not True or type(include_credentials) is not bool or type(confirm_credentials) is not bool:
            raise VpnError('confirmation_required')
        if include_credentials and not confirm_credentials:
            raise VpnError('confirmation_required')
        if type(kind) is not str or kind not in KINDS:
            raise VpnError('invalid_kind')
        policy = normalized_policy(kind, destination_policy)
        if country_plan is not None:
            from .vpn_country_plan import CountryPlan
            if type(country_plan) is not CountryPlan or policy is None or len(country_plan.bindings) < 2:
                raise VpnError('invalid_policy')
        with self._lock, self._desk.lock:
            if self._closed or self._desk.closed:
                raise VpnError('closed')
            store = self._grants()
            # Prove the profile renders before any token exists.
            try:
                available = self._pool.candidates()
                self._pool.approve(selection, confirm=True)
                if country_plan is None:
                    self._render(self._pool.resolve(), kind, include_credentials, policy)
                else:
                    country_plan.render(self._pool, kind, policy, include_credentials, confirm_credentials)
            finally:
                self._pool.revoke()
            issued = store.issue(selection, available=available, ttl=ttl, confirm=True,
                                 destination_policy=policy)
            grant = issued.grant
            try:
                port = self._listen()
            except BaseException:
                self._end(grant['id'])
                raise
            token = issued.take()
            self._served[_digest(token)] = _Served(grant, kind, include_credentials, available, policy, country_plan)
            if country_plan is not None:
                grant['country_routed'] = True
            return dict(grant=grant, url=f'http://{HOST}:{port}/sub/{token}')

    def renew(self, grant_id, *, ttl, confirm) -> dict:
        """Reset the lifetime of an active local grant without reissuing its URL."""
        if confirm is not True:
            raise VpnError('confirmation_required')
        with self._lock, self._desk.lock:
            if self._closed or self._desk.closed:
                raise VpnError('closed')
            grant_id = vpn_grants._grant_id(grant_id)
            served = next((item for item in self._served.values() if item.grant_id == grant_id), None)
            if served is None:
                raise VpnError('unknown_grant')
            vpn_grants._ttl(ttl)
            served.sealed = None
            # Never prompt for a credential on an inactive grant. The write
            # transaction below owns the final expiry and revocation checks.
            grants = self._store.status()['grants']
            grant = next((row for row in grants if row['id'] == grant_id), None)
            available = []
            if grant is not None and grant['state'] == 'active':
                document = served.checked_policy(self._store.destination_policy(grant_id))
                rows = grant['selection']
                available = self._pool.candidates()
                # Missing or rotated accesses go straight to the store so it
                # can distinguish temporary unavailability from a stale grant.
                if all(available.identities.get(key) == proof for key, proof in served.identities.items()):
                    try:
                        self._pool.approve(rows, confirm=True)
                        if served.country_plan is None:
                            self._render(self._pool.resolve(), served.kind, served.credentials, document)
                        else:
                            served.country_plan.render(self._pool, served.kind, document,
                                                       served.credentials, served.credentials)
                    finally:
                        self._pool.revoke()
                    # A credential prompt or rendering can outlast a check.
                    available = self._pool.candidates()
                    if served.country_plan is not None:
                        # A fresh access can still have moved to another country
                        # during the last eligibility read. Keep its original binding.
                        served.country_plan.check(self._pool)
            self._store.renew(grant_id, ttl=ttl, available=available)
            return self.status()

    def revoke(self, grant_id) -> dict:
        """Idempotent; also ends grants left by an earlier run. After it returns
        no reply for this grant is generated."""
        with self._lock:
            for digest, served in list(self._served.items()):
                if served.grant_id == grant_id:
                    served.sealed = None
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
                active = {row['id'] for row in rows if row['state'] == 'active'}
                for grant_id, item in served.items():
                    if grant_id not in active:
                        item.sealed = None
                for row in rows:
                    item = served.get(row['id'])
                    if item is not None and row['state'] == 'active':
                        if item.country_plan is not None:
                            row['country_routed'] = True
                        grants.append(dict(grant=row, kind=item.kind, credentials=item.credentials))
            port = self._server.server_address[1] if self._server is not None else None
            return dict(listening=port is not None, port=port, closed=self._closed, store=store,
                        rate_limited=self._limited(), served=grants)

    def close(self) -> None:
        """Stop serving and revoke every grant issued by this instance."""
        with self._lock:
            self._clear_profiles()
            served, self._served = list(self._served.values()), {}
            self._closed = True
            # Every approval has its own finally. Revoking the pool here
            # would wait for the desk lock held by a pending vault prompt,
            # delaying both listener shutdown and persistent revocation.
            for item in served:
                try:
                    self._store.revoke(item.grant_id)
                except VpnError:
                    pass
            self._stop_listener()

    def stop_idle_listener(self):
        """Keep a separate HTTPS check alive without leaving a profile server open."""
        with self._lock:
            if self._served:
                return False
            self._stop_listener()
            return True

    def _stop_listener(self):
        server, self._server = self._server, None
        thread, self._thread = self._thread, None
        # A simultaneous close/status must not report a stopped listener
        # while its socket is still open. The accept loop never takes
        # this lock, and the server does not join daemon request threads.
        if server is not None:
            server.shutdown()
            server.server_close()
        if thread is not None and thread is not threading.current_thread():
            thread.join(REQUEST_TIMEOUT)

    # -- internals -------------------------------------------------------

    def _clear_profiles(self):
        for served in self._served.values():
            served.sealed = None

    def _grants(self):
        if self._store is None:
            self._store = vpn_grants.GrantStore(self._data, clock=self._clock)
        return self._store

    @staticmethod
    def _render(exits, kind, credentials, document=None):
        return render_profile(exits, kind, credentials, credentials, document)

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

    def _profile(self, token, served):
        # Retain this exact authorization until rendering finishes. A second
        # authorize() would charge two uses for a single device request.
        with self._desk.lock:
            available = self._pool.candidates()
            grant = self._store.authorize(token, available=available)
            if grant.grant_id != served.grant_id:
                raise VpnError('denied')
            document = served.checked_policy(grant.destination_policy())
            rows = grant.rows()
            try:
                self._pool.approve(rows, confirm=True)
                if served.country_plan is not None:
                    return grant, served.country_plan.render(self._pool, served.kind, document,
                                                             served.credentials, served.credentials)
                exits = self._pool.resolve()
            finally:
                self._pool.revoke()
        return grant, self._refresh_profile(token, served, exits, document)

    def _refresh_profile(self, token, served, exits, document):
        # No callable or closure belongs in the cache. A changed renderer
        # must run its own validation and can never inherit a previous output.
        render = self._render
        if (render is not _STANDARD_RENDER or render_profile is not _STANDARD_PROFILE
                or _RENDER[served.kind] is not _STANDARD_RENDERERS[served.kind]):
            served.sealed = None
            return render(exits, served.kind, served.credentials, document)

        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        # Grant tokens contain 256 random bits. Derive a separate encryption
        # key per grant, only while the caller presents the original token.
        secret = token.encode('ascii')
        binding = _profile_binding(secret, served, exits, document)
        cipher = AESGCM(hmac.digest(secret, b'pwb-subscription-seal-v1\0', 'sha256'))
        cached = served.sealed
        if cached is not None and hmac.compare_digest(binding, cached[0]):
            vpn_devices._check_consent(served.credentials, served.credentials)
            content = cipher.decrypt(cached[1], cached[2], binding)
            if document is None:
                vpn_devices._approved(exits)
            else:
                vpn_devices.verify_restricted_profile(served.kind, content, exits, served.credentials, document)
            return content

        served.sealed = None
        content = render(exits, served.kind, served.credentials, document)
        if len(content) <= _MAX_SEALED_PROFILE:
            nonce = secrets.token_bytes(12)
            sealed = binding, nonce, cipher.encrypt(nonce, content, binding)
            with self._lock:
                if self._served.get(_digest(token)) is served and len(self._served) <= vpn_grants.MAX_ACTIVE:
                    served.sealed = sealed
        return content

    def _device_traffic(self, grant_id):
        """Only verified directional counts for this grant's own measured period."""
        from . import device_usage
        try:
            ledger = device_usage.DeviceUsageStore(self._data, clock=self._clock, read_only=True)
            with ledger._transaction(write=False) as conn:
                now, rolled = ledger._tick(conn, write=False)
                row = conn.execute('SELECT * FROM device_policies WHERE device_id=?', (grant_id,)).fetchone()
                if rolled or row is None or row['limit_source'] != 'measured':
                    return None
                policy = ledger._policy_dict(row, now)
                limit = policy['limit_bytes']
                if (policy['state'] != 'active' or policy['period'] not in device_usage.PERIODS
                        or type(limit) is not int or not 0 < limit <= device_usage.MAX_BYTES):
                    return None
                start, end = device_usage.period_window(now, policy['period'])
                data, _ = ledger._evaluate_buckets_for_budget(conn, grant_id, start, end, 'measured')
                up, down = data['bytes_up'], data['bytes_down']
                if (data['state'] == 'complete' and data['sessions'] > 0
                        and all(type(n) is int and 0 <= n <= device_usage.MAX_BYTES for n in (up, down))
                        and up + down == data['total_bytes']):
                    return up, down, limit
        except (VpnError, ValueError, TypeError, OverflowError, OSError, LookupError):
            # A missing or unreadable optional meter never supplies a zero.
            pass
        return None

    def _validate_delivery(self, grant, served):
        # Recheck at handoff, after reacquiring the listener lock. Reopening
        # an encrypted file can preserve revisions but changes unlock identity.
        with self._desk.lock:
            metadata = self._pool.subscription_metadata(served.identities)
            if served.country_plan is not None:
                served.country_plan.check(self._pool)
            if not self._store._still_active(grant):
                raise VpnError('denied')
            return metadata

    def _deny(self, handler, digest, served):
        with self._lock:
            self._fail()
            served.sealed = None
            self._served.pop(digest, None)
            self._end(served.grant_id)
            if self._desk.closed:
                self.close()
            return handler._reply(404)

    def _request(self, handler, *, share=None):
        """Serialize grant removal with delivery, without locking the desk during I/O."""
        with self._lock:
            server = self._server
            if self._closed or server is None:
                return handler._reply(404)
            if not self._permits_delivery():
                self._clear_profiles()
                return handler._reply(404)
            if self._limited():
                return handler._reply(429)
            hosts = handler.headers.get_all('Host') or []
            if share is None:
                allowed = handler.client_address[0] == HOST and hosts == [f'{HOST}:{server.server_address[1]}']
            else:
                allowed = (share.owner is self and share._server is handler.server
                           and share.settings.allows(handler.client_address[0])
                           and hosts == [share.settings.origin[8:]])
            if not allowed or handler.headers.get('Origin') is not None:
                self._fail()
                return handler._reply(403)
            match = _PATH.fullmatch(handler.path)
            digest = _digest(match.group(1)) if match else None
            served = self._served.get(digest)
            if served is None or (share is not None and not share.accepts(served.grant_id)):
                self._fail()
                return handler._reply(404)

        try:
            grant, body = self._profile(match.group(1), served)
            traffic = self._device_traffic(grant.grant_id)
        except Exception:
            return self._deny(handler, digest, served)

        with self._lock:
            if self._served.get(digest) is not served:
                return handler._reply(404)
            try:
                metadata = self._validate_delivery(grant, served)
                if share is not None:
                    if share._server is not handler.server or not share.accepts(served.grant_id):
                        return handler._reply(404)
                    share.settings.context()
            except Exception:
                return self._deny(handler, digest, served)
            if not self._permits_delivery():
                self._clear_profiles()
                return handler._reply(404)
            sent = handler._reply(200, body, _TYPES[served.kind], metadata=metadata, traffic=traffic)
            if sent:
                # The peer may have already read the complete response.
                # A journal failure must not trigger a second HTTP reply.
                with suppress(VpnError):
                    self._store.record_delivery(served.grant_id)
            return sent


_STANDARD_RENDER = Subscriptions._render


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

        def _reply(self, status, body=b'', content_type=None, *, metadata=None, traffic=None):
            """True only for a complete profile write to the local socket."""
            self._reply_started = True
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
                    self.send_header('profile-title', 'Proxy Workbench')
                if status == 200 and metadata is not None:
                    fields = []
                    if traffic is not None:
                        up, down, total = traffic
                        fields.extend((f'upload={up}', f'download={down}', f'total={total}'))
                    if metadata['paid_until'] is not None:
                        fields.append(f"expire={metadata['paid_until']}")
                    if fields:
                        self.send_header('subscription-userinfo', '; '.join(fields))
                    remaining = metadata['gateway_remaining_bytes']
                    if remaining is not None:
                        self.send_header('X-PWB-Gateway-Remaining-Bytes', str(remaining))
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Connection', 'close')
                self.end_headers()
                if body and self.command != 'HEAD':
                    written = self.wfile.write(body)
                    return status == 200 and written == len(body)
            except OSError:
                pass
            finally:
                self.close_connection = True
            return False

        def do_GET(self):
            try:
                with owner._reads:
                    owner._request(self)
            except Exception:
                if not getattr(self, '_reply_started', False):
                    self._reply(404)

        def _refuse(self):
            with owner._lock:
                owner._fail()
            self._reply(405)

        do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = do_TRACE = do_CONNECT = _refuse

    return Handler

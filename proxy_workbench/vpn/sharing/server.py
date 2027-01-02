"""Same-machine subscription server for one explicitly approved device profile.

Integration contract (GUI). Every method raises only VpnError with a fixed code.

    subs = Subscriptions(desk)                 # opens no socket, file or vault
    answer = subs.issue(selection, kind='sing-box' | 'links', ttl=seconds, confirm=True,
                        include_credentials=False, confirm_credentials=False)
    answer['grant']    # public dict from GrantStore (id, state, expires_at, selection...)
    answer['url']      # 'http://127.0.0.1:<port>/sub/<token>' - SECRET, show once, never log
    subs.renew(grant_id, ttl=seconds, confirm=True) -> status(), no URL or token
    subs.rollover_client(grant_id, pin=pin, version='1.14.9', minimum='1.14.0') -> confirmation preview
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
- Each new GET calls GrantStore.authorize(). One explicit HTTPS retry
  rechecks the live grant without another use. Both paths re-run
  PersonalPool.approve()/resolve() on a private pool. Reading a subscription
  never runs a check, provider sync or any outbound connection.
- HTTP: GET /sub/<token> only, exact Host 127.0.0.1:<port>, no Origin, no
  query, no CORS, no redirect, Cache-Control: no-store. Every refusal is a
  bodiless 403/404/405. A temporary composition conflict returns a bodiless
  503. After FAIL_LIMIT refusals in FAIL_WINDOW seconds every
  request gets 429. Nothing is logged: no URL, token or client address.
"""
from __future__ import annotations

from collections import Counter, deque
from contextlib import ExitStack, closing, nullcontext, suppress
from dataclasses import dataclass, field, replace
import hashlib
import hmac
import json
import secrets
from http.server import BaseHTTPRequestHandler
from pathlib import Path
import re
import sqlite3
import threading
import time

from ..devices import bundle_check as device_bundle_check
from proxy_workbench.base import route_policy
from ..clients import devices as vpn_devices
from . import grants as vpn_grants
from proxy_workbench.base.local_network import LocalHTTPServer
from ..exits import VpnError
from ..personal import MAX_AGE, PersonalPool


HOST = '127.0.0.1'
KINDS = tuple(vpn_devices.RENDERERS)
FAIL_LIMIT = 20
FAIL_WINDOW = 60.0
REQUEST_TIMEOUT = 5.0
UPDATE_INTERVAL_HOURS = 1
REFRESH_KINDS = ('sing-box', 'clash', 'base64')
REQUIREMENTS_SCHEMA = 'subscription-requirements/1'

_MIHOMO_HEADER = 'X-PWB-Mihomo-Profile'
_REFRESH_REQUEST = re.compile(r'(start|retry) ([0-9a-f]{32})')
_RETRY_SECONDS = 30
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


def _entity_tag(token, kind, body):
    # A public digest of a small profile could be used to guess its contents.
    # Different device URLs must not serve as a cross-device equality oracle.
    key = token.encode('ascii')
    payload = b'pwb-subscription-etag-v1\0' + kind.encode('ascii') + b'\0' + body
    return '"' + hmac.digest(key, payload, 'sha256').hex() + '"'


def _mihomo_profile(body, origin, token, hours):
    """Turn a validated personal Clash profile into a private, self-refreshing config."""
    profile = json.loads(body)
    group, = profile['proxy-groups']
    del profile['proxies'], group['proxies']
    group.update({'use': ['Approved'], 'empty-fallback': 'REJECT'})
    # Without a provider-specific dialer Mihomo routes its first download
    # through the empty group or the site's final REJECT. Never add a
    # DIRECT exception to the device's rules. Keep caches separate by URL.
    cache_id = hmac.digest(token.encode('ascii'), b'pwb-provider-file-v1', 'sha256').hex()
    profile['proxy-providers'] = {'Approved': {
        'type': 'http', 'url': origin + '/sub/' + token, 'proxy': 'DIRECT',
        'path': f'./pwb-{cache_id}.yaml', 'interval': hours * 3600,
        'health-check': {'enable': False},
    }}
    # The core can include the complete URL in a provider error message.
    profile.update({'etag-support': True, 'log-level': 'silent', 'geo-auto-update': False})
    return (json.dumps(profile, separators=(',', ':')) + '\n').encode('ascii')


_TAG = re.compile(r'(?:W/)?"[\x21\x23-\x7e\x80-\xff]*"')


def _matches(headers, tag, *, wildcard=True):
    values = headers.get_all('If-None-Match') or []
    if not values or sum(map(len, values)) > 8192:
        return False
    field = ','.join(values).strip(' \t')
    if field == '*':
        return wildcard
    # Weak comparison for GET. Commas inside quoted opaque tags are data.
    found = False
    while field:
        match = _TAG.match(field)
        if not match:
            return False
        found |= match[0].removeprefix('W/') == tag
        field = field[match.end():].lstrip(' \t')
        if not field:
            return found
        if not field.startswith(','):
            return False
        field = field[1:].lstrip(' \t')
    return False


@dataclass(frozen=True, slots=True)
class Refresh:
    """Positions in the original sorted grant, never new account identifiers."""
    positions: tuple[int, ...]
    limit: int
    hours: int = UPDATE_INTERVAL_HOURS
    revision: int = 0
    # A phone can only narrow the latest desktop composition. A new desktop
    # composition supersedes both the filter and the saved restore point.
    country: str | None = None
    original: Refresh | None = None

    def select(self, pool, rows):
        subset = [rows[n - 1] for n in self.positions]
        if self.limit < len(subset):
            return pool.rank(subset, limit=self.limit)
        return subset


@dataclass(frozen=True, slots=True)
class ClientVersion:
    """An owner declaration for one activated device. Never infer it from HTTP."""
    minimum: str
    version: str | None

    @classmethod
    def parse(cls, kind, value):
        if kind not in device_bundle_check.PROGRAMS:
            raise VpnError('invalid_kind')
        if value == 'off':
            return None
        if (type(value) is not dict or set(value) != {'program', 'minimum', 'version'}
                or value['program'] != device_bundle_check.PROGRAMS[kind]):
            raise VpnError('invalid_request')
        device_bundle_check.approved_minimum(kind, value['minimum'])
        if value['version'] is not None:
            device_bundle_check.release(value['version'])
        return cls(value['minimum'], value['version'])

    def status(self, kind):
        if self.version is None:
            return 'unknown'
        if device_bundle_check.release(self.version) < device_bundle_check.approved_minimum(kind, self.minimum):
            return 'old'
        try:
            device_bundle_check.approved_minimum(kind, self.version)
        except VpnError:  # Above the maximum verified sing-box release.
            return 'unverified'
        return 'compatible'


def client_summary(kind, client, *, typed_dns=False):
    if kind not in device_bundle_check.PROGRAMS:
        return None
    limits = device_bundle_check.profile_limits(kind, typed_dns=typed_dns)
    if client is None:
        return dict(limits, status='off', minimum=limits['profile_minimum_version'], version=None)
    return dict(limits, status=client.status(kind), minimum=client.minimum, version=client.version)


def _client_stamp(pin):
    from proxy_workbench.base.local_files import local_path
    from proxy_workbench.workspace.transfer import _stat_stamp

    try:
        return _stat_stamp(local_path(pin.path).lstat())
    except (OSError, ValueError):
        raise VpnError('invalid_client_pin') from None


@dataclass(frozen=True, repr=False, slots=True)
class _ClientBinding:
    """One validated local release and exact device profile. Never run a binary on GET."""
    pin: device_bundle_check.Pin
    stamp: tuple
    version: str
    profile: bytes

    def current(self):
        try:
            return self.stamp == _client_stamp(self.pin)
        except VpnError:
            return False


@dataclass(slots=True)
class RefreshReport:
    """One owner-only observation per link, independent of the live token."""
    kind: str
    last: dict | None = None
    checked_version: str | None = None
    # Up to four fixed combinations of representation and request source.
    # Keep the successful write independent of the last attempt, including 304.
    transfers: dict = field(default_factory=dict)

    # The panel's global request number includes page checks and startup files.
    # Count ordinary profiles separately, beginning before rendering so a
    # refresh already in flight cannot satisfy a later owner's checkpoint.
    profile_number: int = 0
    full_number: int = 0
    profile_reason: str | None = None
    profile_http: int | None = None
    profile_checked_at: int | None = None
    # Retain only the approval scope for ended links and the target of the
    # latest direct attempt. A refusal can precede a profile revision change.
    rules_scope: tuple[str, str] | None = field(default=None, repr=False)
    profile_digest: str | None = field(default=None, repr=False)

    def transfer(self, variant, revision, result, stamp, rows=None, *, reason=None, http=None):
        previous = self.transfers.get(variant, {})
        if variant == 'profile':
            # A rate-limited request can be refused before rendering starts.
            if result == 'started' or previous.get('result') != 'started':
                self.profile_number += 1
            self.profile_reason, self.profile_http = reason, http
            # A completed 304 is a successful refresh, even if a later
            # attempt fails. Page checks and startup files never reset it.
            if result in ('sent', 'not_modified'):
                self.profile_checked_at = stamp if stamp is not None else 0
            if result == 'sent':
                self.full_number = self.profile_number
        full = previous.get('full')
        if result == 'sent':
            full = dict(revision=revision, at=stamp)
            if variant == 'profile':
                full['members'] = tuple(row['id'][-10:] for row in rows)
        self.transfers[variant] = dict(revision=revision, result=result, at=stamp, full=full)

    def handoff(self, revision):
        files = {}
        for variant, attempt in self.transfers.items():
            full = attempt['full']
            if full:
                full = dict(full, current=full['revision'] == revision)
            files[variant] = dict(attempt, full=full)
        return dict(revision=revision, files=files)

    def profile_status(self, served, after=0):
        revision = served.refresh.revision
        attempt = self.transfers.get('profile', {})
        recent = self.profile_number > after and attempt.get('revision') == revision
        full = attempt.get('full')
        current = full and self.full_number > after and full['revision'] == revision
        return dict(revision=revision, number=self.profile_number,
                    result=attempt['result'] if recent else 'waiting',
                    reason=self.profile_reason if recent else None,
                    http=self.profile_http if recent else None,
                    full=dict(full, number=self.full_number) if current else None,
                    client=served.client_summary(), pinned=served.binding is not None)

    def record(self, refresh, client, status, reason, stamp):
        version = client.version if client else None
        previous = self.checked_version
        rollback = bool(version and previous and
                        device_bundle_check.release(version) < device_bundle_check.release(previous))
        self.last = dict(number=self.last['number'] + 1 if self.last else 1, at=stamp, http=status,
                         reason=reason, revision=refresh.revision, version=version,
                         minimum=client.minimum if client else None, rollback_from=previous if rollback else None)
        if reason in ('sent', 'not_modified') and version:
            self.checked_version = version

    def snapshot(self):
        return dict(self.last) if self.last else None


def ended_reason(row):
    # The expiry sweep revokes an expired grant when it detaches the listener.
    if row and (row['state'] == 'expired' or
                row['ended_at'] is not None and row['ended_at'] >= row['expires_at']):
        return 'expired'
    if row and row['state'] == 'revoked':
        return 'revoked'
    return 'access_conflict'


def _profile_grants(store, keys):
    """Read every selected grant in one snapshot without a SQLite busy wait.

    The normal store transaction can wait ten seconds even before checking
    the schema. A monitor must release the listener to let revocation proceed.
    """
    marks = ','.join('?' for _ in keys)
    try:
        uri = store._path.as_uri() + '?mode=ro'
        with vpn_grants._database(store._path), closing(
                sqlite3.connect(uri, uri=True, timeout=0, isolation_level=None)) as conn:
            conn.row_factory = sqlite3.Row
            conn.execute('PRAGMA trusted_schema=OFF')
            conn.execute('BEGIN')
            vpn_grants._schema(conn)
            rows = conn.execute(f'SELECT id, state, ended_at, expires_at FROM grants WHERE id IN ({marks})',
                                tuple(keys))
            grants = {row['id']: row for row in rows}
            now, rolled = store._tick(conn, write=False)
            return grants, now, rolled
    except sqlite3.Error as error:
        if getattr(error, 'sqlite_errorcode', 0) & 255 in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
            raise VpnError('busy') from None
        raise VpnError('store_unavailable') from None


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


def render_profile(exits, kind, credentials, confirm, document, *, allowed_ports=None):
    # Give the renderer an independent copy. Its output is compared with
    # the original approved rules even if a renderer mutates its argument.
    options = {} if document is None else {'destination_policy': route_policy.Policy(document).document()}
    if allowed_ports is not None:
        if document is None or kind not in ('sing-box', 'clash'):
            raise VpnError('invalid_policy')
        options['allowed_ports'] = allowed_ports
    content = _RENDER[kind](exits, include_credentials=credentials, confirm=confirm, **options).to_bytes()
    if document is not None:
        vpn_devices.verify_restricted_profile(kind, content, exits, credentials, document, allowed_ports=allowed_ports)
    return content


_STANDARD_PROFILE = render_profile


def _client_profile_ok(served, client, exits, document, body):
    if exits is not None and document is None:
        ordered = vpn_devices._approved(exits)
        expected = [vpn_devices._expected(served.kind, item, served.credentials) for item in ordered]
        if vpn_devices._records(served.kind, body, ordered) != expected:
            raise VpnError('incompatible_target')
    return served.kind != 'sing-box' or vpn_devices._structure_ok(json.loads(body), client.version)


def _profile_binding(token, served, exits, document):
    # Exit.id deliberately excludes the password. Authenticate all inputs,
    # including credentials even when the device won't receive them.
    members = [(item.id, item.source.value, item.udp, item.ipv6,
                item.entry.endpoint.scheme, item.entry.endpoint.host, item.entry.endpoint.port,
                item.entry.username, item.entry.password) for item in exits]
    payload = json.dumps([served.grant_id, served.kind, served.credentials, document, members],
                         separators=(',', ':'), ensure_ascii=False).encode()
    return hmac.digest(token, b'pwb-subscription-input-v1\0' + payload, 'sha256')


def _direct_options(kind, credentials, country_plan):
    if country_plan is None or not country_plan.approved_direct:
        return {}
    scope = json.dumps((kind, credentials), separators=(',', ':')).encode('ascii')
    return dict(direct_proof=hashlib.sha256(scope + b'\0' + country_plan.proof_bytes()).digest())


@dataclass(frozen=True, slots=True)
class _RefreshReceipt:
    """One HTTPS write attempt. No token, request ID, peer address or profile."""
    request: bytes
    profile: bytes
    revision: int
    wall: float
    monotonic: float

    def current(self, owner, refresh):
        return (refresh.revision == self.revision
                and 0 <= owner._monotonic() - self.monotonic < _RETRY_SECONDS
                and 0 <= owner._clock() - self.wall < _RETRY_SECONDS)


class _Served:
    __slots__ = ('grant_id', 'kind', 'credentials', 'identities', 'policy_digest', 'country_plan', 'sealed',
                 'refresh', '_client', 'binding', 'last_result', 'last_sent_at', 'last_checked_at',
                 'last_revision', 'last_members', 'receipt', 'regional_dns', 'region_updates', '_file_sha256')

    def __init__(self, grant, kind, credentials, available, policy, country_plan):
        self.sealed = self.receipt = self.regional_dns = self.region_updates = None
        # Kept only on this live, opaque object. Ended reports can outlive a link.
        self._file_sha256 = None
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
        size = len(self.identities)
        self.refresh = Refresh(tuple(range(1, size + 1)), size)
        # Keep this outside Refresh so phone country selection/restore cannot overwrite it.
        self._client = self.binding = None
        self.last_result = self.last_sent_at = self.last_checked_at = self.last_revision = None
        self.last_members = ()

    @property
    def client(self):
        return self._client

    @client.setter
    def client(self, value):
        # A normal desktop edit can pause a pinned link, but cannot undo
        # its floor or claim that a different release has been verified.
        if self.binding is not None:
            floor = device_bundle_check.release(self.client.minimum)
            if value is None or device_bundle_check.release(value.minimum) < floor:
                raise VpnError('invalid_client_minimum')
            if value.version != self.binding.version and value.status(self.kind) == 'compatible':
                raise VpnError('version_mismatch')
        self._client = value

    def direct_options(self):
        options = _direct_options(self.kind, self.credentials, self.country_plan)
        if options:
            size = len(self.identities)
            if self.refresh != Refresh(tuple(range(1, size + 1)), size) or self.client is not None:
                raise VpnError('denied')
        return options

    def describe_routes(self, grant):
        if self.region_updates:
            grant.update(region_updates=self.region_updates.mode, region_country=self.region_updates.country,
                         region_revision=self.region_updates.revision)
        if self.regional_dns is not None:
            grant['dns_revision'] = self.regional_dns.measured.revision
            if self.regional_dns.sing_box_version is not None:
                grant['dns_client_version'] = self.regional_dns.sing_box_version
        if self.country_plan is not None:
            grant['country_routed'] = True
            if self.country_plan.approved_direct:
                grant['direct_routed'] = True

    def client_summary(self):
        return client_summary(self.kind, self.client, typed_dns=self.regional_dns is not None)

    def requirements(self, expires_at, scope):
        # Only owner-visible policy. Never copy the grant, pin, delivery proof or profile.
        return dict(id=self.grant_id, scope=scope, format=self.kind, revision=self.refresh.revision,
                    expires_at=expires_at, client=self.client_summary(),
                    pinned_version=self.binding.version if self.binding else None,
                    dns_client_version=self.regional_dns.sing_box_version if self.regional_dns else None)

    def check_members(self, keys):
        if tuple(keys) != tuple((*key, proof) for key, proof in self.identities.items()):
            raise VpnError('denied')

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
        self._https_only = set()
        self._refresh_reports = {}
        # Local links must never appear as claimed invitations or acquire
        # the HTTPS refresh editor. Keep their bounded reports separate.
        self._dns_reports = {}
        # Only ordered checkpoints and public release metadata. These never
        # enter status(), the grant store or the interruption journal.
        self._dns_receipts = {}
        self._region_floor = None
        self._approval_key = secrets.token_bytes(32)
        self._failures = deque()
        self._server = None
        self._thread = None
        self._closed = False
        self._pin_review = None

    def __repr__(self):
        return 'Subscriptions(<private>)'

    def __reduce__(self):
        raise TypeError('Subscriptions cannot be serialized')

    # -- owner actions ---------------------------------------------------

    def issue(self, selection, *, kind, ttl, confirm, include_credentials=False, confirm_credentials=False,
              destination_policy=None, country_plan=None, confirm_direct_subscription=False) -> dict:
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
            from ..country_plan import CountryPlan
            if type(country_plan) is not CountryPlan or policy is None or len(country_plan.bindings) < 2:
                raise VpnError('invalid_policy')
        options = _direct_options(kind, include_credentials, country_plan)
        if confirm_direct_subscription is not bool(options):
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
                                 destination_policy=policy, **options)
            grant = issued.grant
            try:
                port = self._listen()
            except BaseException:
                self._end(grant['id'])
                raise
            token = issued.take()
            served = _Served(grant, kind, include_credentials, available, policy, country_plan)
            self._served[_digest(token)] = served
            served.describe_routes(grant)
            return dict(grant=grant, url=f'http://{HOST}:{port}/sub/{token}')

    def _dns_candidate(self, served, measured):
        if served is None or served.grant_id in self._https_only or served.region_updates:
            raise VpnError('not_active')
        if (served.kind not in ('clash', 'sing-box') or served.country_plan is not None
                or served.client is not None):
            raise VpnError('invalid_kind')
        if tuple(served.identities) != (measured.account,):
            raise VpnError('confirmation_required')
        old = served.regional_dns.measured if served.regional_dns else None
        if old and (old.public_key != measured.public_key or old.country != measured.country
                    or old.revision >= measured.revision):
            raise VpnError('plan_changed')

    def review_regional_dns(self):
        """Owner-only hints. Never render a profile or read a proxy password during review."""
        from . import dns as vpn_subscription_dns
        with self._lock:
            if self._closed or self._desk.closed or not self._permits_delivery():
                raise VpnError('not_active')
            measured = vpn_subscription_dns.current_measurement(self._desk)
            if measured is None:
                raise VpnError('invalid_lab_profile')
            ids = []
            if self._served:
                served = {item.grant_id: item for item in self._served.values()}
                grants, now, rolled = _profile_grants(self._store, served)
                for key, grant in grants.items():
                    if not rolled and grant['state'] == 'active' and now < grant['expires_at']:
                        with suppress(VpnError):
                            self._dns_candidate(served[key], measured)
                            ids.append(key)
            return dict(approval=measured.approval(), transport=measured.transport,
                        ca_sha256=measured.ca_sha256, ids=ids,
                        sing_box=device_bundle_check.profile_limits('sing-box', typed_dns=True))

    def bind_regional_dns(self, grant_id, approval, *, confirm):
        """Opt one local device grant into one already measured revision."""
        key = vpn_grants._grant_id(grant_id)
        measured, _ = self._bind_dns({key: (None, None, approval)}, confirm)
        return dict(id=key, dns_revision=measured.revision, transport=measured.transport)

    def bind_regional_dns_batch(self, devices, approval, *, confirm, observe=False):
        """Apply one reviewed DNS publication to all named local grants or none."""
        from . import dns as vpn_subscription_dns
        choices = vpn_subscription_dns.batch_choices(devices, approval)
        if type(observe) is not bool:
            raise VpnError('invalid_request')
        measured, wait = self._bind_dns(choices, confirm, observe=observe)
        result = dict(ids=list(choices), dns_revision=measured.revision, transport=measured.transport)
        if observe:
            result['wait'] = wait
        return result

    def dns_receipts(self):
        """Return fresh copies of the original requests, never cached delivery verdicts."""
        with self._lock:
            if self._closed or self._desk.closed or not self._permits_delivery():
                raise VpnError('not_active')
            return dict(receipts=[dict(country=country, transport=transport,
                                       wait=dict(wait, devices=[dict(p) for p in wait['devices']]))
                                  for country, transport, wait in reversed(self._dns_receipts.values())])

    def dns_remaining(self, proof):
        """Read the original group once. Never accept a caller-selected subset."""
        if type(proof) is not str or not re.fullmatch('[0-9a-f]{64}', proof):
            raise VpnError('invalid_request')
        # The GET body can reach the client just before the listener records
        # the write. Allow one monitor interval for that handoff to finish.
        if not self._lock.acquire(timeout=0.2):
            raise VpnError('busy')
        try:
            if self._closed or self._desk.closed or not self._permits_delivery():
                raise VpnError('not_active')
            receipt = self._dns_receipts.get(proof)
            if receipt is None:
                raise VpnError('plan_changed')
            _, _, wait = receipt
            checkpoints = {p['id']: (p['revision'], p['after']) for p in wait['devices']}
            rows = self._profile_batch(checkpoints, {}, wait['dns_revision'])
            full, excluded, devices = 0, Counter(), []
            for row in rows:
                result = row['result']
                # A later 304 or broken write does not undo an earlier full file.
                if row['full'] is not None:
                    full += 1
                elif result in ('waiting', 'started', 'not_modified', 'write_failed', 'refused'):
                    step = {'started': 'wait', 'refused': 'review'}.get(result, 'refresh')
                    devices.append(dict(id=row['id'], format=self._dns_reports[row['id']].kind,
                                        result=result, next=step))
                else:
                    excluded[result] += 1
            return dict(dns_revision=wait['dns_revision'], devices=devices,
                        counts=dict(total=len(rows), full=full, excluded=dict(excluded)))
        finally:
            self._lock.release()

    def forget_dns_receipt(self, proof, *, confirm):
        if type(proof) is not str or not re.fullmatch('[0-9a-f]{64}', proof):
            raise VpnError('invalid_request')
        if confirm is not True:
            raise VpnError('confirmation_required')
        with self._lock:
            if self._dns_receipts.pop(proof, None) is None:
                raise VpnError('plan_changed')
            return dict(forgotten=True)

    def _dns_batch(self, revision, points):
        # Bind order and starting counters to this listener, without keeping
        # an unbounded list of batches. The owner may vary only the timeout.
        scope = json.dumps([revision, points], sort_keys=True, separators=(',', ':')).encode()
        return hmac.digest(self._approval_key, b'dns-batch\0' + scope, 'sha256').hex()

    def _bind_dns(self, choices, confirm, *, observe=False):
        from . import dns as vpn_subscription_dns
        with self._lock, self._desk.lock, ExitStack() as publication:
            if self._closed or self._desk.closed or not self._permits_delivery():
                raise VpnError('not_active')
            measured = getattr(self._desk, '_dns_measured', None)
            if confirm is not True or measured is None:
                raise VpnError('confirmation_required')
            grants = {item.grant_id: item for item in self._served.values()}
            planned = []
            for key, (kind, credentials, approval) in choices.items():
                served = grants.get(key)
                self._dns_candidate(served, measured)
                if (type(approval) is not dict
                        or kind is not None and (served.kind != kind or served.credentials is not credentials)):
                    raise VpnError('confirmation_required')
                binding = vpn_subscription_dns.approve(served.kind, measured, approval)
                row = self._store._active_grant(key)
                served.check_members(vpn_grants._keys(row['selection']))
                document = served.checked_policy(vpn_grants._checked_policy(row))
                refresh = replace(served.refresh, revision=served.refresh.revision + 1)
                planned.append((served, binding, refresh, row, document))

            identity = self._pool.candidates().identities.get(measured.account)
            vpn_subscription_dns.lock_publication(self._desk, publication)
            for served, binding, _, row, document in planned:
                if identity != served.identities[measured.account]:
                    raise VpnError('selection_changed')
                rows = self._store._public(row, self._clock())['selection']
                exits, _ = self._resolve_profile(served, rows, document)
                body = self._render(exits, served.kind, served.credentials, document)
                vpn_subscription_dns.render_locked(self._desk, binding, body, credentials=served.credentials)

            # An external grant command may have revoked an earlier member
            # while we checked the others. Compare all rows in one snapshot.
            with self._store._transaction(write=False) as conn:
                vpn_subscription_dns.check_current(self._desk, measured)
                now, rolled = self._store._tick(conn, write=False)
                for served, _, _, row, _ in planned:
                    current = conn.execute('SELECT * FROM grants WHERE id=?', (served.grant_id,)).fetchone()
                    if rolled or current != row or now >= row['expires_at']:
                        raise VpnError('not_active')
            if not self._permits_delivery():
                raise VpnError('preview_expired')
            # Snapshot under the same lock as GET start and the revision
            # change. A client can refresh before the owner receives our reply.
            points = []
            for served, binding, refresh, _, _ in planned:
                if observe:
                    report = self._track(self._dns_reports, served)
                    points.append(dict(id=served.grant_id, revision=refresh.revision, after=report.profile_number))
                served.regional_dns = binding
                served.refresh = refresh
                served.sealed = None
            wait = None
            if observe:
                proof = self._dns_batch(measured.revision, points)
                wait = dict(action='wait-profiles', devices=points, timeout=3,
                            dns_revision=measured.revision, dns_batch=proof)
                if len(self._dns_receipts) >= vpn_grants.MAX_ACTIVE:
                    del self._dns_receipts[next(iter(self._dns_receipts))]
                saved = dict(wait, devices=[dict(p) for p in points])
                self._dns_receipts[proof] = measured.country, measured.transport, saved
            return measured, wait

    def _profile_proof(self, rows, body):
        # Different accounts can have the same redacted wire representation.
        scope = json.dumps(rows, sort_keys=True, separators=(',', ':')).encode()
        return hmac.digest(self._approval_key, b'profile\0' + scope + b'\0' + body, 'sha256')

    def _rollover_plan(self, key, pin, client):
        """Under both locks. Rebuild without authorizing a GET or consulting the cache."""
        served = next((item for item in self._served.values() if item.grant_id == key), None)
        if (self._closed or self._desk.closed or not self._permits_delivery() or served is None
                or key not in self._https_only or key not in self._refresh_reports):
            raise VpnError('not_active')
        kind = served.kind
        if kind not in device_bundle_check.PROGRAMS or served.region_updates:
            raise VpnError('invalid_kind')
        previous = served.client_summary()['minimum']
        if device_bundle_check.approved_minimum(kind, client.minimum) < device_bundle_check.release(previous):
            raise VpnError('invalid_client_minimum')
        if client.status(kind) != 'compatible':
            raise VpnError('incompatible_target')
        grant, members = self._checked_group(served)
        refresh = served.refresh
        rows = refresh.select(self._pool, self._store._public(grant, self._clock())['selection'])
        if refresh.country is not None:
            from ..personal import _selection, observed_country
            if any(observed_country(members[k][1], now=self._clock()) != refresh.country for k in _selection(rows)):
                raise VpnError('selection_changed')
        document = served.checked_policy(vpn_grants._checked_policy(grant))
        exits, body = self._resolve_profile(served, rows, document)
        if exits is not None:
            body = self._render(exits, kind, served.credentials, document)
        if not _client_profile_ok(served, client, exits, document, body):
            raise VpnError('incompatible_target')
        binding = _ClientBinding(pin, _client_stamp(pin), client.version, self._profile_proof(rows, body))
        grant = self._check_shared(served)
        plan = dict(id=key, revision=refresh.revision, kind=kind, program=device_bundle_check.PROGRAMS[kind],
                    previous_minimum=previous, minimum=client.minimum, version=client.version, sha256=pin.sha256,
                    credentials=served.credentials, members=[row['id'][-10:] for row in rows],
                    expires_at=grant['expires_at'], renewals=grant['renewals'])
        private = json.dumps([plan, pin.path, binding.stamp, binding.profile.hex()], sort_keys=True).encode()
        plan['confirmation'] = hmac.digest(self._approval_key, b'rollover\0' + private, 'sha256').hex()
        return served, plan, binding, body

    def rollover_client(self, grant_id, *, pin, version, minimum, confirm=None, _scope=nullcontext) -> dict:
        """Preview, then validate the exact profile with an owner-pinned local core."""
        key = vpn_grants._grant_id(grant_id)
        if type(pin) is not device_bundle_check.Pin:
            raise VpnError('invalid_client_pin')
        client = ClientVersion(minimum, version)
        with _scope(), self._lock, self._desk.lock:
            served, plan, binding, body = self._rollover_plan(key, pin, client)
            if confirm is None:
                return plan
            if (type(confirm) is not str or not confirm.isascii()
                    or not hmac.compare_digest(confirm, plan['confirmation'])):
                raise VpnError('plan_changed')

        # Probe the exact version before giving even a verified Mihomo
        # executable the profile. Do not block owner revocation on a process.
        kind = served.kind
        with device_bundle_check.verified_versions([(kind, pin, version)]):
            # Desktop may have closed or withdrawn consent during the version probe.
            if _scope is not nullcontext:
                with _scope():
                    if not binding.current() or served.refresh.revision != plan['revision']:
                        raise VpnError('plan_changed')
                    self._check_shared(served)
            report = device_bundle_check.check(kind, version, pin, body, approved=device_bundle_check.release(minimum))
            if report['status'] != 'passed':
                raise VpnError(report['status'])
            if report['installed_version'] != version:
                raise VpnError('version_mismatch')
        with _scope(), self._lock, self._desk.lock:
            current, fresh, _, _ = self._rollover_plan(key, pin, client)
            if current is not served or fresh != plan or not binding.current() or not self._permits_delivery():
                raise VpnError('plan_changed')
            served._client, served.binding = client, binding
            served.refresh = replace(served.refresh, revision=served.refresh.revision + 1)
            served.sealed = None
            return dict(id=key, revision=served.refresh.revision, client=served.client_summary(), checked=True)

    def renew(self, grant_id, *, ttl, confirm, approved_direct=(), confirm_direct=False,
              confirm_direct_subscription=False) -> dict:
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
            options = served.direct_options()
            expected = served.country_plan.approved_direct if options else ()
            if (confirm_direct is not bool(expected) or confirm_direct_subscription is not bool(expected)
                    or type(approved_direct) not in (tuple, list) or tuple(approved_direct) != expected):
                raise VpnError('invalid_policy')
            served.sealed = None
            # Never prompt for a credential on an inactive grant. The write
            # transaction below owns the final expiry and revocation checks.
            grants = self._store.status()['grants']
            grant = next((row for row in grants if row['id'] == grant_id), None)
            available = []
            if grant is not None and grant['state'] == 'active':
                document = served.checked_policy(self._store.destination_policy(grant_id, **options))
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
            self._store.renew(grant_id, ttl=ttl, available=available, **served.direct_options())
            return self.status()

    def revoke(self, grant_id) -> dict:
        """Idempotent; also ends grants left by an earlier run. After it returns
        no reply for this grant is generated."""
        with self._lock:
            for digest, served in list(self._served.items()):
                if served.grant_id == grant_id:
                    served.sealed = served._file_sha256 = None
                    del self._served[digest]
            self._https_only.discard(grant_id)
            return self._grants().revoke(grant_id)

    def compare_profile(self, grant_id, *, share, revision, number, sha256):
        """Compare one owner-selected file against an exact, completed HTTPS write."""
        if (type(grant_id) is not str or not vpn_grants._GRANT_ID.fullmatch(grant_id)
                or type(revision) is not int or revision < 0 or type(number) is not int or number < 1
                or type(sha256) is not str or not re.fullmatch('[0-9a-f]{64}', sha256)):
            raise VpnError('invalid_request')
        with self._lock:
            served = next((s for s in self._served.values() if s.grant_id == grant_id), None)
            report = self._refresh_reports.get(grant_id)
            if (self._closed or self._desk.closed or not self._permits_delivery()
                    or served is None or report is None or grant_id not in self._https_only
                    or share.owner is not self or not share.accepts(grant_id)):
                raise VpnError('not_active')
            # A second full write can change the bytes without a settings edit.
            # profile_status excludes writes from an older revision.
            full = report.profile_status(served)['full']
            if (full is None or full['revision'] != revision or full['number'] != number
                    or served._file_sha256 is None):
                raise VpnError('plan_changed')
            if not self._desk.lock.acquire(blocking=False):
                raise VpnError('busy')
            try:
                # Check all original accounts, policy and the live grant without
                # resolving credentials, rendering a new file or consuming a GET.
                self._check_shared(served)
                if not self._permits_delivery() or not share.accepts(grant_id):
                    raise VpnError('not_active')
                return dict(id=grant_id, revision=revision, number=number,
                            matches=hmac.compare_digest(served._file_sha256, bytes.fromhex(sha256)))
            finally:
                self._desk.lock.release()

    def wait_for_profile(self, grant_id, *, revision, after=0, timeout=0) -> dict:
        """Observe an activated link without authorizing a read or contacting a device.

        Return the latest completed ordinary profile attempt after the checkpoint
        for this revision. A full write remains visible across later attempts.
        The timeout bounds waiting for a request, independent of the grant clock.
        """
        key = vpn_grants._grant_id(grant_id)
        if (type(revision) is not int or revision < 0 or type(after) is not int or after < 0
                or type(timeout) not in (int, float) or not 0 <= timeout <= 30):
            raise VpnError('invalid_request')
        deadline = time.monotonic() + timeout
        number = None
        while True:
            # Allow one brief lock handoff (e.g. expiry sweep or finishing GET write)
            # before reporting busy, while deadline still bounds polling.
            if not self._lock.acquire(timeout=max(0.2, deadline - time.monotonic())):
                raise VpnError('busy')
            try:
                report = self._refresh_reports.get(key)
                # Revoking the last grant can close the service and clear the
                # reports while an owner is waiting. Only an already recognized
                # link can still return an end reason in that case.
                if report is not None:
                    number = report.profile_number
                if number is None:
                    raise VpnError('not_active')
                with self._store._transaction(write=False) as conn:
                    now, rolled = self._store._tick(conn, write=False)
                    grant = conn.execute('SELECT state, ended_at, expires_at FROM grants WHERE id=?',
                                         (key,)).fetchone()
                if not grant or grant['state'] != 'active':
                    return dict(result=ended_reason(grant), number=number, full=None)
                if now >= grant['expires_at']:
                    return dict(result='expired', number=number, full=None)
                item = next((s for s in self._served.values() if s.grant_id == key), None)
                if (report is None or item is None or key not in self._https_only or self._closed
                        or self._desk.closed or rolled or not self._permits_delivery()):
                    raise VpnError('not_active')
                if revision != item.refresh.revision or after > report.profile_number:
                    raise VpnError('plan_changed')
                observation = report.profile_status(item, after)
            finally:
                self._lock.release()
            remaining = deadline - time.monotonic()
            if remaining <= 0 or observation['full'] or observation['result'] not in ('waiting', 'started'):
                return observation
            # A separate owner process can revoke or shorten the grant without
            # waking this process. Recheck the live store between short sleeps.
            time.sleep(min(remaining, 0.2))

    def wait_for_profiles(self, devices, *, timeout=0, dns_revision=None, dns_batch=None) -> dict:
        """Observe activated HTTPS links or one approved local DNS batch."""
        if (type(devices) is not list or not 2 <= len(devices) <= vpn_grants.MAX_ACTIVE
                or type(timeout) not in (int, float) or not 0 <= timeout <= 30):
            raise VpnError('invalid_request')
        checkpoints = {}
        for row in devices:
            if (type(row) is not dict or set(row) != {'id', 'revision', 'after'}
                    or type(row['id']) is not str or not vpn_grants._GRANT_ID.fullmatch(row['id'])
                    or row['id'] in checkpoints
                    or any(type(row[k]) is not int or row[k] < 0 for k in ('revision', 'after'))):
                raise VpnError('invalid_request')
            checkpoints[row['id']] = row['revision'], row['after']

        if dns_revision is not None or dns_batch is not None:
            if (type(dns_revision) is not int or dns_revision < 1 or type(dns_batch) is not str
                    or not re.fullmatch('[0-9a-f]{64}', dns_batch)):
                raise VpnError('invalid_request')
            if not hmac.compare_digest(dns_batch, self._dns_batch(dns_revision, devices)):
                raise VpnError('plan_changed')

        deadline = time.monotonic() + timeout
        numbers = {}
        while True:
            # Allow one brief lock handoff (e.g. expiry sweep or finishing GET write)
            # before reporting busy, while deadline still bounds polling.
            if not self._lock.acquire(timeout=max(0.2, deadline - time.monotonic())):
                raise VpnError('busy')
            try:
                # A second tab can forget a receipt while this wait sleeps.
                if dns_batch is not None and dns_batch not in self._dns_receipts:
                    raise VpnError('plan_changed')
                rows = self._profile_batch(checkpoints, numbers, dns_revision)
            except VpnError as error:
                if error.code != 'busy' or time.monotonic() >= deadline:
                    raise
                rows = None
            finally:
                self._lock.release()
            remaining = deadline - time.monotonic()
            if rows is not None:
                pending = sum(row['full'] is None and row['result'] in ('waiting', 'started') for row in rows)
                if not pending or remaining <= 0:
                    counts = dict(total=len(rows), pending=pending,
                                  full=sum(row['full'] is not None for row in rows),
                                  by_result=dict(Counter(row['result'] for row in rows)))
                    result = dict(devices=rows, counts=counts)
                    if dns_revision is not None:
                        result['dns_revision'] = dns_revision
                    return result
            # Recheck completed rows too. A later edit, revoke or expiry must
            # invalidate an earlier write while another link is still pending.
            time.sleep(max(0, min(remaining, 0.2)))

    def _profile_batch(self, checkpoints, numbers, dns_revision=None):
        # Under the listener lock. Remember only counters, so a wait that
        # outlives revoke-all can still report the end of known links.
        local = dns_revision is not None
        reports = self._dns_reports if local else self._refresh_reports
        for key in checkpoints:
            report = reports.get(key)
            if report is not None:
                numbers[key] = report.profile_number
            elif key not in numbers:
                raise VpnError('not_active')
        grants, now, rolled = _profile_grants(self._store, checkpoints)
        served = {item.grant_id: item for item in self._served.values()}
        rows = []
        if local:
            from . import dns as vpn_subscription_dns
            measured = vpn_subscription_dns.current_measurement(self._desk, dns_revision)
        for key, (revision, after) in checkpoints.items():
            grant, item = grants.get(key), served.get(key)
            if not grant or grant['state'] != 'active':
                result = ended_reason(grant)
            elif now >= grant['expires_at']:
                result = 'expired'
            elif (rolled or self._closed or self._desk.closed or not self._permits_delivery()
                  or item is None or (key in self._https_only) == local or key not in reports):
                raise VpnError('not_active')
            elif revision > item.refresh.revision or after > numbers[key]:
                raise VpnError('plan_changed')
            elif revision < item.refresh.revision or local and (
                    item.regional_dns is None or item.regional_dns.measured != measured):
                result = 'superseded'
            else:
                status = reports[key].profile_status(item, after)
                rows.append(dict(id=key, **status))
                continue
            rows.append(dict(id=key, revision=revision, result=result, number=numbers[key], full=None))
        return rows

    def status(self) -> dict:
        with self._lock:
            served = {item.grant_id: item for item in self._served.values()}
            grants, store = [], 'not_created'
            requirements = []
            can_export = False
            if self._store is not None:
                try:
                    state = self._store.status()
                    rows = state['grants']
                    can_export = state.get('clock_rollback') is False
                    store = 'ok'
                except VpnError:
                    rows, store = [], 'unavailable'
                if store == 'ok':
                    active = {row['id'] for row in rows if row['state'] == 'active'}
                    for grant_id, item in served.items():
                        if grant_id not in active:
                            item.sealed = None
                for row in rows:
                    item = served.get(row['id'])
                    if item is not None and row['state'] == 'active':
                        item.describe_routes(row)
                        device = dict(grant=row, kind=item.kind, credentials=item.credentials)
                        report = self._refresh_reports.get(item.grant_id)
                        if report is not None:
                            device['handoff'] = report.handoff(item.refresh.revision)
                            device['profile_refresh'] = report.profile_status(item)
                            device['profile_refresh'].update(checked_at=report.profile_checked_at,
                                                             hours=item.refresh.hours)
                        grants.append(device)
                        shared = item.grant_id in self._https_only
                        if not shared or report is not None:  # Pending invitations have no active client.
                            requirements.append(item.requirements(row['expires_at'], 'claimed' if shared else 'local'))
            port = self._server.server_address[1] if self._server is not None else None
            result = dict(listening=port is not None, port=port, closed=self._closed, store=store,
                          rate_limited=self._limited(), served=grants)
            if requirements and can_export:
                result['client_requirements'] = dict(schema=REQUIREMENTS_SCHEMA, count=len(requirements),
                                                     devices=requirements)
            return result

    def close(self) -> None:
        """Stop serving and revoke every grant issued by this instance."""
        with self._lock:
            self._clear_profiles()
            served, self._served = list(self._served.values()), {}
            self._https_only.clear()
            self._refresh_reports.clear()
            self._dns_reports.clear()
            self._dns_receipts.clear()
            self._pin_review = None
            self._closed = True
            # Every approval has its own finally. Revoking the pool here
            # would wait for the desk lock held by a pending vault prompt,
            # delaying both listener shutdown and persistent revocation.
            for item in served:
                item._file_sha256 = None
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
    def _render(exits, kind, credentials, document=None, *, allowed_ports=None):
        return render_profile(exits, kind, credentials, credentials, document, allowed_ports=allowed_ports)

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

    def _shared_members(self, served):
        """Under the desk lock, check the original group without resolving credentials."""
        members = self._pool._available(set(served.identities))
        for key, proof in served.identities.items():
            member = members.get(key)
            if (not member or member[0].identity.hex() != proof or
                    not member[1]['proxy'].startswith('https://')):
                raise VpnError('selection_changed')
        return members

    def _check_shared(self, served):
        return self._checked_group(served)[0]

    def _checked_group(self, served):
        if served.direct_options():
            raise VpnError('denied')
        members = self._shared_members(served)
        if served.country_plan is not None:
            served.country_plan.check(self._pool)
        row = self._store._active_grant(served.grant_id)
        served.check_members(vpn_grants._keys(row['selection']))
        served.checked_policy(vpn_grants._checked_policy(row))
        return row, members

    def _claimed(self, served):
        self._track(self._refresh_reports, served)

    def _track(self, reports, served):
        if served.grant_id in reports:
            return reports[served.grant_id]
        # Keep recent ended links without retaining their digests, account proofs or cache.
        if len(reports) >= 2 * vpn_grants.MAX_ACTIVE:
            live = {item.grant_id for item in self._served.values()}
            for key in tuple(reports):
                if key not in live:
                    del reports[key]
                    if reports is self._dns_reports:
                        for proof, (_, _, wait) in tuple(self._dns_receipts.items()):
                            if any(point['id'] == key for point in wait['devices']):
                                del self._dns_receipts[proof]
                    break
        reports[served.grant_id] = RefreshReport(served.kind)
        return reports[served.grant_id]

    def _resolve_profile(self, served, rows, document):
        try:
            self._pool.approve(rows, confirm=True)
            if served.country_plan is not None:
                return None, served.country_plan.render(self._pool, served.kind, document,
                                                         served.credentials, served.credentials)
            return self._pool.resolve(), None
        finally:
            self._pool.revoke()

    def _resume_grant(self, token, served):
        # _check_shared rechecks the active row, rules, full selection and
        # current identities before resolving any passwords. Rebuild only
        # from this live row, never from a saved policy or an old profile.
        row = self._check_shared(served)
        if not hmac.compare_digest(row['verifier'][-32:], vpn_grants._verifier(token)):
            raise VpnError('denied')
        policy = row['destination_policy'] if served.policy_digest is not None else None
        return vpn_grants.Authorization(row['id'], int(row['expires_at']), vpn_grants._keys(row['selection']), policy)

    def _profile(self, token, served, refresh, client, retry=False):
        with self._desk.lock:
            if retry:
                grant = self._resume_grant(token, served)
            else:
                available = self._pool.candidates()
                grant = self._store.authorize(token, available=available, **served.direct_options())
            if grant.grant_id != served.grant_id:
                raise VpnError('denied')
            served.check_members(grant._keys)
            document = served.checked_policy(grant.destination_policy())
            if refresh is not served.refresh:
                return grant, None, None, 'selection_conflict'
            eligibility = client.status(served.kind) if client is not None else 'off'
            if eligibility not in ('off', 'compatible'):
                # Still validate the grant. Skip credential resolution and even a sealed cache hit.
                return grant, None, None, 'core_' + eligibility
            try:
                rows = refresh.select(self._pool, grant.rows())
            except VpnError as error:
                if error.code == 'incomparable_checks':
                    return grant, None, None, 'incomparable'
                raise
            exits, body = self._resolve_profile(served, rows, document)
            if served.region_updates and served.region_updates.mode == 'rules' and refresh is served.refresh:
                # The signed restriction is verified under the publication lock
                # at handoff. Never generate an unrestricted fallback or derive
                # identities from the redacted wire profile.
                from .region import RestrictedProfile
                return grant, RestrictedProfile(exits, document), rows, None
        if exits is not None:
            body = self._refresh_profile(token, served, exits, document)
        if client is not None and not _client_profile_ok(served, client, exits, document, body):
            return grant, None, None, 'core_profile'
        return grant, body, rows, None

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
        from . import usage as device_usage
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

    def _validate_delivery(self, grant, served, refresh, rows):
        # Recheck at handoff, after reacquiring the listener lock. Reopening
        # an encrypted file can preserve revisions but changes unlock identity.
        with self._desk.lock:
            # Authorize the full original grant even when only some of its
            # members are in the profile. Report balances for those sent.
            identities = served.identities
            if rows is not None and len(rows) < len(identities):
                from ..personal import _selection
                identities = {key: identities[key] for key in _selection(rows)}
            metadata = self._pool.subscription_metadata(identities)
            if served.country_plan is not None:
                served.country_plan.check(self._pool)
            current = refresh is served.refresh and rows is not None
            if current and refresh.limit < len(refresh.positions):
                try:
                    current = rows == refresh.select(self._pool, grant.rows())
                except VpnError as error:
                    if error.code != 'incomparable_checks':
                        raise
                    current = False
            members = self._shared_members(served) if served.grant_id in self._https_only else {}
            if current and refresh.country is not None:
                # A profile prepared before the last check changed must never
                # be delivered (even with a matching ETag) as that country.
                from ..personal import observed_country
                now = self._clock()
                current = bool(members) and all(
                    observed_country(members[key][1], now=now) == refresh.country for key in identities)
            if not self._store._still_active(grant, **served.direct_options()):
                raise VpnError('denied')
            return metadata if current else None

    def _refusal_reason(self, served, error):
        """Best effort only, after refusal. Never resolve credentials or change the decision."""
        with suppress(Exception):
            state = self._store.status()
            row = next((r for r in state['grants'] if r['id'] == served.grant_id), None)
            if not row or row['state'] != 'active':
                return ended_reason(row)
            if isinstance(error, VpnError) and error.code in ('incompatible_target', 'invalid_kind', 'invalid_exit'):
                return 'no_format'
            if self._desk.lock.acquire(blocking=False):
                try:
                    ids = tuple(key[0] for key in served.identities)
                    now = self._clock()
                    for item in self._desk._items(access_ids=ids):
                        if (item['id'], item['revision'], item['storage']) not in served.identities:
                            continue
                        if item['over_limit']:
                            return 'traffic_limit'
                        stamp = item['checked_at']
                        if item['status'] != 'passed' or not stamp or now - stamp >= MAX_AGE:
                            return 'stale_checks'
                finally:
                    self._desk.lock.release()
        return 'access_conflict'

    def _deny(self, handler, digest, served, error, observe):
        with self._lock:
            self._fail()
            if served.grant_id in self._refresh_reports or served.grant_id in self._dns_reports:
                observe(404, self._refusal_reason(served, error))
            served.sealed = served._file_sha256 = None
            self._served.pop(digest, None)
            self._https_only.discard(served.grant_id)
            self._end(served.grant_id)
            if self._desk.closed:
                self.close()
            return handler._reply(404)

    def _record(self, served, event, rows=None):
        # A socket write cannot establish that the client imported the file.
        # The live summary survives journal truncation during this session.
        stamp = None
        with suppress(Exception):
            stamp = int(self._store._now())
        served.last_result = (event, stamp)
        if event in ('sent', 'not_modified'):
            served.last_checked_at = stamp
            # A startup file contains the provider URL, not its membership.
            # Only the provider GET can acknowledge a pending exit change.
            if rows is not None:
                served.last_revision = served.refresh.revision
                served.last_members = tuple(row['id'][-10:] for row in rows)
        if event == 'sent':
            served.last_sent_at = stamp
        # Never try a second HTTP reply after committing the response.
        with suppress(VpnError):
            if event == 'sent':
                self._store.record_delivery(served.grant_id)
            else:
                self._store._record_exchange(served.grant_id, event)

    def _invite_current(self, share, served, peer):
        key = served.grant_id
        claim = share._claims.get(key)
        return (claim is not None and claim.revision == served.refresh.revision
                and 0 <= self._monotonic() - claim.monotonic < 60
                and 0 <= self._clock() - claim.at < 60
                and hmac.compare_digest(share.phone._peers.get(key, b''), share.phone._peer(key, peer)))

    def _refresh_request(self, handler, served, share, startup):
        # Both listeners serialize reads. Only a matching retry can spend
        # the receipt, and it does so before rendering, even on failure.
        values = handler.headers.get_all('X-PWB-Refresh')
        if values is None:
            served.receipt = None
            return None, None
        match = _REFRESH_REQUEST.fullmatch(values[0]) if len(values) == 1 else None
        if not match or share is None:
            raise VpnError('denied')
        peer = handler.client_address[0]
        condition = handler.headers.get_all('If-None-Match')
        # Page checks always require the full activation copy. Their receipts
        # and those of an independent client must never be interchangeable.
        expected = None
        if 'X-PWB-Invite-Check' in handler.headers:
            tags = handler.headers.get_all('If-Match', [])
            if (handler.headers.get_all('X-PWB-Invite-Check') != ['1'] or condition is not None
                    or len(tags) != 1 or not re.fullmatch(r'"[0-9a-f]{64}"', tags[0])
                    or not self._invite_current(share, served, peer)):
                raise VpnError('denied')
            expected = tags[0]
        scope = json.dumps([served.grant_id, match[2], peer, bool(startup), condition, expected]).encode('ascii')
        request = hmac.digest(self._approval_key, b'refresh\0' + scope, 'sha256')
        receipt = served.receipt
        if match[1] == 'start':
            served.receipt = None
            return request, None
        if (receipt is None or not hmac.compare_digest(request, receipt.request)
                or not receipt.current(self, served.refresh)):
            raise VpnError('denied')
        served.receipt = None
        return request, receipt

    def _request(self, handler, *, share=None):
        """Serialize grant removal with delivery, without locking the desk during I/O."""
        with self._lock:
            server = self._server
            if self._closed or server is None:
                return handler._reply(404)
            if not self._permits_delivery():
                self._clear_profiles()
                return handler._reply(404)
            limited = self._limited()
            hosts = handler.headers.get_all('Host') or []
            if share is None:
                allowed = handler.client_address[0] == HOST and hosts == [f'{HOST}:{server.server_address[1]}']
            else:
                allowed = (share.owner is self and share._server is handler.server
                           and share.settings.allows(handler.client_address[0])
                           and hosts == [share.settings.origin[8:]])
            if not allowed or handler.headers.get('Origin') is not None:
                if limited:
                    return handler._reply(429)
                self._fail()
                return handler._reply(403)
            match = _PATH.fullmatch(handler.path)
            digest = _digest(match.group(1)) if match else None
            served = self._served.get(digest)
            if (served is None or (served.grant_id in self._https_only) != (share is not None)
                    or (share is not None and not share.accepts(served.grant_id))):
                if limited:
                    return handler._reply(429)
                self._fail()
                return handler._reply(404)
            startup = handler.headers.get_all(_MIHOMO_HEADER)
            if startup is not None and (startup != ['1'] or share is None or served.kind != 'clash'
                                        or served.country_plan is not None or served.region_updates):
                self._fail()
                return handler._reply(404)
            refresh, client = served.refresh, served.client
            report = self._refresh_reports.get(served.grant_id)
            if share is None and served.kind in ('clash', 'sing-box') and served.country_plan is None:
                report = self._track(self._dns_reports, served)

            variant = 'startup' if startup else 'profile'
            if 'X-PWB-Invite-Check' in handler.headers:
                variant = 'page_' + variant

            direct = report if variant == 'profile' else None

            def transfer(result, rows=None, *, reason=None, http=None):
                if report is not None:
                    stamp = None
                    with suppress(Exception):
                        stamp = int(self._store._now())
                    if direct and direct.rules_scope and (result == 'started' or http == 429):
                        direct.profile_digest = served.region_updates.digest
                    report.transfer(variant, refresh.revision, result, stamp, rows, reason=reason, http=http)
                    return stamp

            def observe(status, reason, rows=None):
                if report is not None:
                    result = reason if reason in ('sent', 'not_modified', 'write_failed') else 'refused'
                    stamp = transfer(result, rows, reason=reason, http=status)
                    report.record(refresh, client, status, reason, stamp)

            if limited:
                observe(429, 'limited')
                return handler._reply(429)
            try:
                request, receipt = self._refresh_request(handler, served, share, startup)
            except VpnError:
                self._fail()
                return handler._reply(404)
            transfer('started')

        try:
            grant, body, rows, pending = self._profile(match.group(1), served, refresh, client, receipt is not None)
            if body is not None and startup:
                body = _mihomo_profile(body, share.settings.origin, match.group(1), refresh.hours)
            # Regional settings are applied under the release lock at handoff.
            tag = None if body is None or served.regional_dns or served.region_updates else _entity_tag(
                match.group(1), served.kind, body)
            unchanged = tag is not None and _matches(handler.headers, tag)
            traffic = self._device_traffic(grant.grant_id)
        except Exception as error:
            return self._deny(handler, digest, served, error, observe)

        with self._lock, ExitStack() as publication:
            if self._served.get(digest) is not served:
                observe(404, 'revoked')
                return handler._reply(404)
            try:
                if share is not None:
                    if share._server is not handler.server or not share.accepts(served.grant_id):
                        observe(404, 'access_conflict')
                        return handler._reply(404)
                    share.settings.context()
                candidate = None
                if body is not None and served.region_updates and refresh is served.refresh:
                    from . import region as vpn_subscription_region
                    try:
                        with self._desk.lock:
                            candidate = vpn_subscription_region.render(self, served, body, publication, direct)
                    except (OSError, ValueError, RuntimeError):
                        rows, pending = None, 'selection_conflict'
                elif body is not None and served.regional_dns is not None and refresh is served.refresh:
                    from . import dns as vpn_subscription_dns
                    if share is not None:
                        raise VpnError('denied')
                    try:
                        with self._desk.lock:
                            body = vpn_subscription_dns.render(
                                self._desk, served.regional_dns, body, publication, credentials=served.credentials)
                    except VpnError:
                        # Keep a live URL pending while a new pair is being reviewed.
                        rows, pending = None, 'selection_conflict'
                    else:
                        tag = _entity_tag(match.group(1), served.kind, body)
                        unchanged = _matches(handler.headers, tag)
                metadata = self._validate_delivery(grant, served, refresh, rows)
                if metadata is not None and candidate is not None:
                    try:
                        with self._desk.lock:
                            body, refresh = vpn_subscription_region.commit(self, served, candidate)
                    except (OSError, ValueError, RuntimeError):
                        metadata, pending = None, 'selection_conflict'
                    else:
                        scope = served.kind + ':region:' + served.region_updates.digest
                        tag = _entity_tag(match.group(1), scope, body)
                        # A wildcard cannot prove the cached copy includes the current restrictions.
                        unchanged = _matches(handler.headers, tag, wildcard=served.region_updates.mode != 'rules')
                        # The CLI can revoke a grant during the final signature
                        # or DNS file checks even while we hold the listener lock.
                        metadata = self._validate_delivery(grant, served, refresh, rows)
            except Exception as error:
                return self._deny(handler, digest, served, error, observe)
            if not self._permits_delivery():
                observe(404, 'access_conflict')
                self._clear_profiles()
                return handler._reply(404)
            # Check the final representation even on a sealed cache hit,
            # after computing If-None-Match and just before committing headers.
            binding = served.binding
            if metadata is not None and binding is not None and (
                    not binding.current() or binding.version != client.version
                    or not hmac.compare_digest(binding.profile, self._profile_proof(rows, body))):
                metadata, pending = None, 'core_profile'
            if metadata is None:
                served.sealed = None
                handler._reply(503)
                observe(503, pending or 'selection_conflict')
                self._record(served, 'refresh_pending')
                return False
            if request is not None:
                if 'X-PWB-Invite-Check' in handler.headers and (
                        not self._invite_current(share, served, handler.client_address[0])
                        or not hmac.compare_digest(handler.headers['If-Match'], tag)):
                    transfer('refused')
                    return handler._reply(412)
                proof = self._profile_proof(rows, body)
                if receipt is None:
                    # Arm before writing. A successful socket write alone
                    # cannot tell us whether the client got the response.
                    served.receipt = _RefreshReceipt(request, proof, refresh.revision,
                                                     self._clock(), self._monotonic())
                elif not receipt.current(self, refresh) or not hmac.compare_digest(proof, receipt.profile):
                    self._fail()
                    transfer('refused', http=404)
                    return handler._reply(404)
            sent = handler._reply(304 if unchanged else 200, b'' if unchanged else body, _TYPES[served.kind],
                                  metadata=metadata, traffic=traffic, tag=tag, hours=refresh.hours,
                                  exits=len(rows))
            # Bind the actual wire bytes and the full-write counter under the
            # same lock. Page checks, startup YAML, 304 and short writes do not count.
            if share is not None and direct is not None and sent and not unchanged:
                served._file_sha256 = hashlib.sha256(body).digest()
            event = 'not_modified' if unchanged else 'sent'
            observe((304 if unchanged else 200) if sent else None, event if sent else 'write_failed', rows)
            self._record(served, event if sent else 'write_failed', None if startup else rows)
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
            # Older http.server versions leave the 0.9 sentinel in place
            # when parsing fails, suppressing the entire error status line.
            self.request_version = 'HTTP/1.0'
            self.close_connection = True
            # Malformed requests: no echo of the request line in the body.
            self._reply(code if code in (400, 408, 414, 431) else 400)

        def _reply(self, status, body=b'', content_type=None, *, metadata=None, traffic=None,
                   tag=None, hours=UPDATE_INTERVAL_HOURS, exits=None, page_challenge=None):
            """True only for a complete 200 write or completed conditional response."""
            self._reply_started = True
            try:
                self.send_response_only(status)
                self.send_header('Server', 'pwb')
                self.send_header('Date', self.date_time_string())
                for name, value in _HEADERS:
                    self.send_header(name, value)
                if status == 405:
                    self.send_header('Allow', 'GET')
                if status in (429, 503):
                    self.send_header('Retry-After', str(int(FAIL_WINDOW)))
                if content_type is not None:
                    self.send_header('Vary', _MIHOMO_HEADER)
                    if status == 200:
                        self.send_header('Content-Type', content_type)
                        if page_challenge is not None:
                            self.send_header('X-PWB-Page-Challenge', page_challenge)
                    if tag is not None:
                        self.send_header('ETag', tag)
                    if exits is not None:
                        self.send_header('announce', f'Approved exits: {exits}')
                    self.send_header('profile-update-interval', str(hours))
                    self.send_header('profile-title', 'Proxy Workbench')
                if status in (200, 304) and metadata is not None:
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
                if status != 304:
                    self.send_header('Content-Length', str(len(body)))
                self.send_header('Connection', 'close')
                self.end_headers()
                if status == 304:
                    return True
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

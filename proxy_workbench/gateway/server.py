"""Rotating proxy gateway: one local address that spreads client connections over measured upstreams.

Browsers, scripts and apps point at ``127.0.0.1:8899`` as an HTTP or SOCKS5
proxy.  LAN access is an explicit opt-in with its own interface choice and its
own password; the wildcard address itself is never used as a QR target.
SOCKS5 CONNECT is implemented, while UDP ASSOCIATE is intentionally rejected
because the local relay has no authenticated UDP path.

Rules this module keeps, because each of them was a defect or a requirement:

* a concurrency slot is **reserved before** the first ``await`` that can block
  and is released on success, on error and on cancellation;
* one absolute deadline covers the whole client handshake, not just the first
  byte, and the number of accepted clients is bounded;
* an open TCP stream is never moved to another upstream: the request that was
  already written to one upstream is never written to another, unless the owner
  installs a rotation policy and the request is safe to repeat (:mod:`.rotation`);
* ``connected`` is not ``working``: only bytes from the target prove an HTTP
  upstream works, and a target that refused is not the proxy's fault
* the local denylist is applied **before** any network call, and a new rule
  revokes new admissions immediately; the fate of already open streams is a
  separate, explicit ``on_deny`` policy;
* the gateway password is a separate identity from the GUI session token and
  the API token, and the default bind stays on loopback (defect 18, R12,
  the shared contract);
* an upstream credential is produced only by :mod:`proxy_workbench.base.secrets`
  and lives only for the handshake that needs it, and a rejected credential is
  **indistinguishable** from a missing one and from a dead proxy (F04, defect 1
  of the area list: the listener used to speak to a password-protected proxy
  without ever authenticating, so every such address failed forever).
"""
from __future__ import annotations

import asyncio
import base64
import contextlib
import dataclasses
import hmac
import inspect
import ipaddress
import json as json
import logging as logging
import random as random
import re
import secrets
import socket
import struct
import threading
import time
from collections import OrderedDict as OrderedDict
from datetime import date as date
from pathlib import Path as Path

from proxy_workbench.network import pace
from proxy_workbench.base import private_dial as personal_dial, route_policy, secrets as secretstore, tls
from proxy_workbench.proxies.checks import socks4
from proxy_workbench.web.api.server import is_loopback
from proxy_workbench.base.auth_backoff import AuthBackoff
from .stats import GatewayStats
from .http_asset_cache import HttpAssetCache
from proxy_workbench.base.traffic_budget import TrafficLimit
from proxy_workbench.base.i18n import tr

# Keep existing gateway imports available to callers. The listener, resolver
# and tunnel entry points stay here so runtime overrides apply to new dials.
from . import exit_screen as exit_screen, quarantine as gateway_quarantine
from proxy_workbench.proxies.checks.geography import geoip as geoip
from proxy_workbench.proxies.checks import reputation as reputation
from proxy_workbench.web.api.server import Exports as Exports, select as select
from .clients import (
    GatewayClientMixin, POOL_OPTION as POOL_OPTION, SESSION as SESSION,
    _left as _left, _relay_destination as _relay_destination, _valid_target_host,
    client_options as client_options, split_target as split_target,
)
from .pool import (
    Binding, Pool, REVOKE_POLICIES, STICKY_MODES, STRATEGIES, SUPPORTED,
    CACHE_LIMIT as CACHE_LIMIT, HEALTH_DECAY as HEALTH_DECAY, HEALTH_FAULT as HEALTH_FAULT,
    HEALTH_GOOD as HEALTH_GOOD, HEALTH_OUTCOMES as HEALTH_OUTCOMES, HEALTH_PRIOR as HEALTH_PRIOR,
    HEALTH_TARGET as HEALTH_TARGET, Lease as Lease, REMOTE_DNS as REMOTE_DNS,
    SCOPING_KEYS as SCOPING_KEYS, SESSIONS_LIMIT as SESSIONS_LIMIT,
)
from .relay import (
    DestinationDenied, GatewayRelayMixin, MAX_HEAD, ProxyRejected, TargetRefused, TargetUnresolved, UpstreamError,
    _auth_challenge, authorization_header, http_status, read_exactly, read_head,
    BODY_HEADERS as BODY_HEADERS, HOP_HEADERS as HOP_HEADERS, SENSITIVE_HEADERS as SENSITIVE_HEADERS,
    ReplayGuard as ReplayGuard, _abort_writer as _abort_writer, _close_client as _close_client,
    _drain_relay as _drain_relay, _forward_body as _forward_body, _forward_fields as _forward_fields,
    _http_field as _http_field, _relay_exit as _relay_exit, pipe as pipe, response_head as response_head,
)
from .rotation.automatic import RotationMixin
from .stats import (
    CountedWriter as CountedWriter, classify_target_host as classify_target_host,
    openmetrics_requested as openmetrics_requested,
)

DEFAULT_HOST = '127.0.0.1'
DEFAULT_PORT = 8899
MAX_CLIENTS = 512
LIVE_CONTROL_TIMEOUT = 2.0
BACKGROUND_CLOSE_TIMEOUT = 5.0
#: The one word recorded for an upstream the gateway could not use.
#:
#: A refused connection, a handshake that answered with garbage, a ``407`` and a
#: wrong password are the same verdict on purpose: an observer of the pool must
#: not be able to learn *why* one address is unusable, because "the proxy asked
#: for a password we do not have" and "the proxy rejected the password we have"
#: are the same kind of secret - whether the gateway holds a credential for a
#: given address (see ``AccessCredentials``).
UNUSABLE = 'unusable'
#: A name without an address, or one that cannot be encoded, fails through every proxy. None has to rest for it.
NO_SUCH_TARGET = (TargetUnresolved, UnicodeError)
#: The wildcard a LAN listener binds when no address was named.  It is never a
#: published address: :func:`display_host` replaces it with a real interface.
LAN_WILDCARD_V4 = '0.0.0.0'
LAN_WILDCARD_V6 = '::'


def new_gateway_token():
    """A fresh password for gateway clients.

    The gateway password is a separate identity from the GUI session token and
    from the API token.  This function never reads
    either of them, so a LAN phone password can never become a control secret.
    """
    return secrets.token_urlsafe(24)


def resolve_token(bind, token=None):
    """The gateway password for a bind: explicit, freshly generated, or none.

    On a LAN bind a password is mandatory, and when the caller did not supply
    one the gateway makes its own.  It never reads the GUI session token and
    never reads the API token: those are different identities (the shared contract,
    defect 18).  A loopback listener keeps the old behaviour, where a token is
    used when given and none is invented when not.
    """
    if bind.local:
        return token, ('explicit' if token else 'none')
    return (token or new_gateway_token()), ('explicit' if token else 'generated')


def local_interface_addresses(*, describe=False):
    """Keep normal route lookups cheap. Enumerate adapters only for LAN consent."""
    if describe:
        from .lan import interfaces
        return interfaces()
    from proxy_workbench.base.local_network import route_addresses
    return {address for address in route_addresses() if ipaddress.ip_address(address).version == 4}


def lan_interfaces(*, describe=False):
    """Concrete addresses a phone on the same LAN could dial, best first.

    Local route metadata only: no DNS, packets, scan or third-party service.
    """
    candidates = local_interface_addresses(describe=True) if describe else local_interface_addresses()
    found = []
    for candidate in sorted(candidates):
        try:
            address = ipaddress.ip_address(candidate)
        except ValueError:
            continue
        if address.is_loopback or address.is_link_local or not address.is_private:
            continue
        if candidate not in found:
            found.append(candidate)
    if describe:
        from .lan import private_interfaces
        return private_interfaces(found, candidates)
    return found


def display_host(bind_host, interface=None):
    """Return an address a phone on the same LAN can actually dial.

    Binding to ``0.0.0.0`` is useful for a desktop acting as a phone gateway,
    but the wildcard address itself is not a valid QR target.  An explicit
    ``interface`` wins, so the user can choose which adapter is published.
    """
    if interface:
        return interface
    if bind_host not in ('0.0.0.0', '::', ''):
        return bind_host
    found = lan_interfaces()
    return found[0] if found else DEFAULT_HOST


@dataclasses.dataclass(frozen=True)
class Bind:
    """Where a listener listens and what is visible about it.

    ``lan`` is the explicit opt-in.  Without it only loopback is allowed, so
    the local default stays local and a phone needs a deliberate decision.

    ``host`` is what the caller *asked for*; :attr:`listen_host` is the address
    the socket really binds.  They differ in exactly one case, and the case is
    the whole point of the opt-in: LAN with a loopback address means "open me
    to the network", so the listener binds the wildcard and publishes a concrete
    interface (:attr:`published_host`).  A caller that asked for a wildcard
    without ``lan`` is refused in :meth:`__post_init__` instead.
    """

    host: str = DEFAULT_HOST
    port: int = DEFAULT_PORT
    lan: bool = False
    interface: str | None = None

    def __post_init__(self):
        if not 0 <= int(self.port) <= 65535:
            raise ValueError('port')
        if not is_loopback(self.host) and not self.lan:
            raise ValueError(tr(
                f'Адрес {self.host} доступен из сети: LAN включается явно (bind.lan=True) и с выбором интерфейса.',
                f'the address {self.host} is reachable from the network: enable LAN explicitly '
                f'(bind.lan=True) and choose an interface.'))
        if self.interface and is_loopback(self.interface):
            raise ValueError(tr('Интерфейс LAN не может быть loopback.',
                                'the LAN interface cannot be a loopback address.'))

    @property
    def listen_host(self):
        """The address ``asyncio.start_server`` is given.

        With LAN on and no address of its own, the listener takes the wildcard
        for the family the requested loopback address belongs to, so
        ``--lan`` is a real opt-in rather than a flag that changes nothing.
        With an interface chosen, only that address is bound.
        """
        if not self.lan:
            return self.host
        if self.interface:
            return self.interface
        if is_loopback(self.host):
            return LAN_WILDCARD_V6 if ':' in self.host else LAN_WILDCARD_V4
        return self.host

    @property
    def local(self):
        """Whether the listener is reachable only from this computer."""
        return is_loopback(self.listen_host)

    @property
    def published_host(self):
        """The address to hand to a client; loopback while LAN is off.

        Derived from :attr:`listen_host`, not from ``host``: a LAN opt-in that
        kept the default loopback address binds the wildcard, and publishing
        ``127.0.0.1`` for it would hand a phone an address it cannot reach.
        """
        return display_host(self.listen_host, self.interface) if self.lan else self.host

    def as_dict(self):
        return dict(host=self.host, port=int(self.port), lan=self.lan, interface=self.interface,
                    listen_host=self.listen_host, local=self.local,
                    published_host=self.published_host if self.lan else self.host)


class AccessCredentials:
    """A row's access identity, resolved into the bytes one transport needs.

    This is the F04 path the listener was missing: an endpoint that was
    imported with its own username/password is dialled with that credential, so
    ``import -> worker check -> scoped gateway`` is a real chain instead of a
    promise.  Three rules keep it honest:

    * the value is built by :func:`proxy_workbench.base.secrets.transport_credentials`
      and by nothing else - the gateway has no second place that formats a
      password, so no URL, log line, snapshot or exception can carry one;
    * it is resolved for the exact ``(access_id, access_revision)`` the row
      names, so a rotated password can never inherit the old one's evidence and
      a superseded revision is refused rather than sent;
    * an endpoint with *several* usable access identities is ambiguous, and an
      ambiguous row gets no credential at all.  Two credentials of one address
      are two identities; merging them would be worse than
      not authenticating.

    Nothing here raises into the relay path.  A locked vault, a missing secret,
    a wrong scheme or an ambiguous row all end as "no credential", and the
    upstream then simply fails like any other unusable address - see
    ``UNUSABLE`` for why that indistinguishability is deliberate.
    """

    def __init__(self, store, *, lock=None):
        #: ``secrets.AccessStore``; its connection must allow the calling
        #: thread, because the listener resolves off the event loop.
        self.store = store
        self.lock = lock or threading.RLock()
        #: Local diagnostics only.  Deliberately absent from ``snapshot()``,
        #: which the listener serves to anybody who may ask it.
        self.problems = 0
        self.resolved = 0

    def _candidate(self, row):
        """The access this row was measured with, or a refusal.

        A row that names its access is taken at its word.  A row that only
        names an endpoint - which is what ``api.public_row`` produces today -
        is authenticated only when that endpoint has exactly one usable access;
        several means ambiguous, because two credentials of one address are two
        identities and merging them is worse than not authenticating.
        """
        access_id = row.get('access_id')
        if access_id:
            return self.store.require(access_id)
        endpoint_id = row.get('endpoint_id')
        if not endpoint_id:
            # No reference at all: this row was never measured with a
            # credential, which is the ordinary open-proxy case and not a fault.
            return None
        candidates = [access for access in self.store.list_for_endpoint(endpoint_id)
                      if self.store.usable(access)]
        if len(candidates) == 1:
            return candidates[0]
        if candidates:
            raise secretstore.SecretConflictError(
                'endpoint %s has more than one usable access' % endpoint_id,
                action='let the row name the access it was measured with')
        raise secretstore.SecretNotProvided(
            'endpoint %s has no usable access' % endpoint_id,
            action='re-enter the credential for this access')

    def __call__(self, row, scheme):
        with self.lock:
            try:
                access = self._candidate(row)
                if access is None:
                    return None
                resolved = self.store.resolve(access.id, access_revision=row.get('access_revision'))
                try:
                    credentials = secretstore.transport_credentials(access, resolved, scheme=scheme)
                finally:
                    resolved.scrub()
                if not credentials.authenticated:
                    return None
                self.resolved += 1
                return credentials
            except secretstore.SecretError:
                self.problems += 1
                return None

    def as_json(self):
        """A describable form for the local operator; never a credential."""
        return dict(resolved=self.resolved, unavailable=self.problems)


async def resolve(host, port, family=socket.AF_UNSPEC):
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        if family == socket.AF_INET and address.version == 6:
            raise TargetUnresolved(socket.EAI_FAMILY, 'SOCKS4 carries only IPv4')
        return address.compressed
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, port, family=family, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise TargetUnresolved(*exc.args) from None
    if not infos:
        raise UpstreamError('DNS')
    return infos[0][4][0]


async def open_tunnel(proxy, host, port, forward=False, ssl_context=None, credentials=None, *,
                      connect_address=None, own=True, connect_timeout=None):
    """A stream to host:port through `proxy`, after the proxy's own handshake.

    With ``forward`` an HTTP proxy gets the plain request itself instead of a
    CONNECT tunnel, since many HTTP proxies allow CONNECT only to port 443.
    An ``https://`` upstream is reached over TLS with the proxy host name as
    the server name, so certificate verification stays on.

    ``credentials`` is a :class:`proxy_workbench.base.secrets.TransportCredentials`,
    built by :class:`AccessCredentials` from the row this proxy was picked
    from.  It is used for the proxy's own handshake only - never for the
    target - and the caller drops it as soon as those bytes are on the wire.
    The shared pool treats each handshake refusal as ``UNUSABLE``. A private
    listener supplies ``connect_address`` and can distinguish an explicit
    refusal from a lost route or a destination error without exposing details.
    """
    if not _valid_target_host(host) or isinstance(port, bool):
        raise UpstreamError('BAD_TARGET')
    try:
        port = int(port)
    except (TypeError, ValueError):
        raise UpstreamError('BAD_TARGET') from None
    if not 1 <= port <= 65535:
        raise UpstreamError('BAD_TARGET')
    scheme, _, address = proxy.partition('://')
    if scheme not in SUPPORTED:
        # Refused before any socket is opened, so an address the gateway cannot
        # speak to is never dialled.
        raise UpstreamError('UNSUPPORTED')
    proxy_host, _, proxy_port = address.rpartition(':')
    proxy_host = proxy_host.strip('[]')
    # A caller that checked DNS pins the vetted IP. Preserve the hostname
    # for the upstream TLS certificate, including when using an IPv6 address.
    options = dict(ssl=ssl_context or tls.default_context(), server_hostname=proxy_host) if scheme == 'https' else {}
    try:
        async with contextlib.AsyncExitStack() as stack:
            if connect_timeout is not None:
                await stack.enter_async_context(asyncio.timeout(connect_timeout))
            if isinstance(connect_address, personal_dial.Route):
                reader, writer = await connect_address.open_stream(int(proxy_port), limit=MAX_HEAD, **options)
            else:
                connect_host = proxy_host if connect_address is None else str(ipaddress.ip_address(connect_address))
                await stack.enter_async_context(pace.dialing(connect_host, own=own))
                reader, writer = await asyncio.open_connection(connect_host, int(proxy_port), limit=MAX_HEAD, **options)
    except ConnectionRefusedError:
        # Only the private listener pins an already vetted proxy address.
        # Refusals during DNS or the later target handshake are ambiguous.
        if connect_address is None or isinstance(connect_address, personal_dial.Route) and connect_address.used_other:
            # One family had no route, so the refusal does not establish
            # that the provider is down across both addresses.
            raise
        raise ProxyRejected('TCP_REFUSED') from None
    try:
        if scheme in ('http', 'https') and forward:
            pass
        elif scheme in ('http', 'https'):
            target = f'[{host}]:{port}' if ':' in host else f'{host}:{port}'
            # RFC 7231: the credential belongs to the proxy, so it rides in the
            # CONNECT the gateway makes on the client's behalf.
            lines = [f'CONNECT {target} HTTP/1.1', f'Host: {target}']
            if (header := authorization_header(credentials)):
                lines.append(header)
            writer.write(('\r\n'.join(lines) + '\r\n\r\n').encode())
            await writer.drain()
            head = await read_head(reader)
            status = http_status(head)
            if status != 200:
                if status == 407 and connect_address is not None and _auth_challenge(head):
                    raise ProxyRejected('CONNECT_REFUSED')
                raise UpstreamError('CONNECT_REFUSED')
        elif scheme in ('socks4', 'socks4a'):
            # SOCKS4 has no credential sub-negotiation, and F04 refuses to
            # invent one: a row whose access is not a SOCKS4 identity simply
            # gets no credential here.
            if scheme == 'socks4a':
                # SOCKS4a: DSTIP 0.0.0.x marks a hostname AFTER the
                # NUL-terminated USERID (empty for an unauthenticated row).
                name = host.encode('idna')
                if len(name) > 255:
                    raise UpstreamError('SOCKS4A_NAME_TOO_LONG')
                if not name or b'\x00' in name:
                    raise UpstreamError('SOCKS4A_BAD_NAME')
                writer.write(socks4.connect_request(b'\x00\x00\x00\x01', port) + name + b'\x00')
            else:
                ip = await resolve(host, port, socket.AF_INET)
                writer.write(socks4.connect_request(ipaddress.IPv4Address(ip).packed, port))
            await writer.drain()
            try:
                socks4.check_reply(await read_exactly(reader, socks4.REPLY_SIZE))
            except socks4.Socks4Error as exc:
                raise UpstreamError(str(exc)) from None
        elif scheme in ('socks5', 'socks5h'):
            # The offer is derived from the access, never widened: an access
            # with a credential offers only 0x02, one without only 0x00.
            greeting = getattr(credentials, 'socks5_greeting', b'') or b'\x05\x01\x00'
            writer.write(greeting)
            await writer.drain()
            answer = await read_exactly(reader, 2)
            if connect_address is not None and answer == b'\x05\xff':
                raise ProxyRejected('SOCKS5_AUTH')
            if answer[0] != 5 or answer[1] not in (0, 2) or answer[1] not in greeting[2:]:
                raise UpstreamError('SOCKS5_AUTH')
            if answer[1] == 2:
                # RFC 1929.  A rejection ends in the same error as "no
                # acceptable method", so the pool cannot tell them apart.
                auth = getattr(credentials, 'socks5_auth', b'')
                if not auth:
                    raise UpstreamError('SOCKS5_AUTH')
                writer.write(auth)
                await writer.drain()
                result = await read_exactly(reader, 2)
                if connect_address is not None and result[0] == 1 and result[1] != 0:
                    raise ProxyRejected('SOCKS5_AUTH')
                if result != b'\x01\x00':
                    raise UpstreamError('SOCKS5_AUTH')
            if scheme == 'socks5':
                # socks5 resolves locally, socks5h lets the proxy do it.
                host = await resolve(host, port)
            try:
                ip = ipaddress.ip_address(host)
                target = (b'\x01' if ip.version == 4 else b'\x04') + ip.packed
            except ValueError:
                name = host.encode('idna')
                target = b'\x03' + bytes([len(name)]) + name
            writer.write(b'\x05\x01\x00' + target + struct.pack('>H', port))
            await writer.drain()
            reply = await read_exactly(reader, 4)
            if reply[0] != 5 or reply[2] != 0 or reply[3] not in (1, 3, 4):
                raise UpstreamError('SOCKS5_BAD_REPLY')
            if connect_address is not None and reply[1] == 5:
                raise TargetRefused('SOCKS5_REJECTED_5')
            if reply[1] != 0:
                raise UpstreamError(f'SOCKS5_REJECTED_{reply[1]}')
            skip = {1: 4, 4: 16}.get(reply[3])
            if skip is None:
                skip = (await read_exactly(reader, 1))[0]
                if not skip:
                    raise UpstreamError('SOCKS5_BAD_REPLY')
            await read_exactly(reader, skip + 2)
        else:
            raise UpstreamError('UNSUPPORTED')
    except BaseException:
        writer.close()
        raise
    return reader, writer


def credential_state(source):
    """Describe the credential source of a listener without describing a secret.

    Three shapes, because the caller may supply nothing, an
    :class:`AccessCredentials` or a source of its own: what is published is
    whether upstream authentication is possible at all and how many stored
    credentials turned out to be unusable.
    """
    if source is None:
        return dict(mode='none', resolved=0, unavailable=0)
    described = getattr(source, 'as_json', None)
    if callable(described):
        return dict(mode='access-store', **described())
    return dict(mode='external', resolved=0, unavailable=0)


class Gateway(GatewayClientMixin, GatewayRelayMixin, RotationMixin):
    _broker_quality = None  # Only on a dedicated, owner-configured private listener.
    _prefer_connect = False  # Only an explicitly configured personal HTTP(S) listener.
    _media_filter = None  # Installed only by an opted-in personal listener.
    _domain_blocklist = None  # Installed only by an opted-in personal listener.
    _asset_cache = None  # Installed only by an explicit loopback opt-in.

    def __init__(self, pool, token=None, attempts=8, connect_timeout=8, idle_timeout=300,
                 allow_local_without_auth=False, *, handshake_timeout=30, response_timeout=15,
                 max_clients=MAX_CLIENTS, max_session=0, bind=None, token_origin=None,
                 drain_timeout=2.0, ssl_context=None, refresh_interval=2.0,
                 credentials=None, binding=None, private=False, traffic_budget=None,
                 asset_cache=None, public_pool=False, rotation=None):
        self.pool = pool
        self._traffic = GatewayStats(private=private)
        # Authentication and reporting privacy are independent of the upstream pool.
        self._public_pool = not private or public_pool
        self._personal_only_refusals = 0
        self.traffic_budget = traffic_budget
        if asset_cache is not None and not isinstance(asset_cache, HttpAssetCache):
            raise TypeError('asset_cache must be an HttpAssetCache instance or None')
        self._asset_cache = asset_cache
        self.bind = bind or Bind()
        self.token, origin = resolve_token(self.bind, token)
        self.lan_active = None
        self.auth_backoff = AuthBackoff('Gateway')
        self.token_origin = token_origin or origin
        self.attempts = max(1, int(attempts))
        self.connect_timeout = connect_timeout
        # Seconds before the next proxy joins a connect attempt that has not answered.
        self.stagger = min(2.0, float(connect_timeout))
        self.idle_timeout = idle_timeout
        # A connection to a shared address always requires the LAN password,
        # even if the kernel reports a source address belonging to this host.
        self.allow_local_without_auth = allow_local_without_auth and not self.bind.lan
        self.handshake_timeout = handshake_timeout
        self.response_timeout = response_timeout
        self.max_clients = max(1, int(max_clients))
        #: Seconds, as a float: 0 means "as long as the client is idle-free", a
        #: positive value caps the life of one relayed connection and is visible
        #: in the snapshot.  Rounded to a whole number it would silently turn
        #: every sub-second cap into "no cap at all", so the fraction is kept.
        self.max_session = max(0.0, float(max_session))
        if self._asset_cache is not None and self._asset_cache.enabled:
            if not self.bind.local or self.bind.lan:
                raise ValueError('HTTP asset cache requires a loopback-only, non-LAN bind')
        self.drain_timeout = drain_timeout
        self.ssl_context = ssl_context
        self.refresh_interval = float(refresh_interval)
        #: ``row, scheme -> TransportCredentials | None``; see
        #: :class:`AccessCredentials`.  ``None`` means this listener never
        #: authenticates to an upstream, which is the correct behaviour for a
        #: pool of open proxies.
        self.credentials = credentials
        if binding is not None:
            # What one listener serves.  The pool holds it, so there is exactly
            # one binding in force and no way for the GUI to store one that the
            # listener ignores.
            self.pool.default_binding = binding
        self.refresher = None
        # asyncio.Server.wait_closed() waits for listening sockets, not for
        # client handler tasks.  Track the latter so Background.close() can
        # cancel and await them before the helper loop is stopped.
        self.tasks = set()
        # Bounded separately from accepted clients so shutdown can cancel
        # in-flight 503 drains immediately instead of waiting on their read.
        self._rejecting = set()
        self.connections = {}
        self.streams = {}
        self._live = {}
        self.shutting_down = False
        self.closed_sessions = 0
        if rotation is not None:
            self.set_rotation(rotation)

    @property
    def asset_cache(self):
        """Optional RAM-only static HTTP asset cache for this listener."""
        return self._asset_cache

    @property
    def binding(self):
        """The binding this listener serves right now."""
        return self.pool.default_binding

    def set_binding(self, binding):
        """Serve another pool/generation/profile, and say what that yields.

        The GUI stores a pool choice and used to keep serving the default pool,
        because the listener was built without it.  Applying it here makes the
        choice real at run time, and the report tells the caller how many rows
        the new binding can serve *right now* - a binding that pins a
        generation the current export does not carry serves nothing, and saying
        so is better than letting a client meet a 502 it cannot explain.
        """
        with self.pool.lock:
            self.pool.default_binding = binding if binding is not None else Binding()
            self.pool.cache.clear()
            rows = len(self.pool.matching(None, self.pool.default_binding))
        if self._asset_cache is not None:
            self._asset_cache.invalidate()
        return dict(binding=self.pool.default_binding.as_dict(), rows=rows,
                    generation=self.pool.generation,
                    profile=(self.pool.status or {}).get('profile'))

    async def aset_binding(self, binding):
        """:meth:`set_binding` on the loop that owns the pool.

        The install itself is in-memory and instant; it is a coroutine so the
        caller can be sure it ran on the thread that serves the clients, which is
        what ``Background`` does.
        """
        return self.set_binding(binding)

    async def _credentials_for(self, proxy, tier=None):
        """Resolve the credential of the row this proxy was chosen from.

        Off the event loop: the vault may be the OS keychain, and a locked
        keychain can take seconds.  The whole call is inside the caller's
        ``connect_timeout`` and the client's handshake deadline, so a slow store
        costs this one client and never the listener.
        """
        source, pool = (self.credentials, self.pool) if tier is None else (tier.credentials, tier.pool)
        if source is None:
            return None
        row = pool.row_for(proxy)
        if row is None:
            return None
        scheme = proxy.partition('://')[0]
        if scheme not in ('http', 'https', 'socks5', 'socks5h'):
            return None
        try:
            if inspect.iscoroutinefunction(source):
                return await source(row, scheme)
            return await asyncio.to_thread(source, row, scheme)
        except (secretstore.SecretError, OSError, ValueError, TypeError):
            # An unusable credential is an unusable upstream, never a listener
            # error: the client is told the same thing it is told for a dead
            # proxy, and the pool records the same verdict.
            return None

    # --- upstream selection --------------------------------------------------

    async def _tunnel(self, proxy, host, port, forward, tier=None):
        credentials = await (self._credentials_for(proxy) if tier is None else self._credentials_for(proxy, tier))
        # One address with several logins is several exits: see FixedPool.
        address = proxy if tier is None else proxy.partition('#')[0]
        stream = await open_tunnel(address, host, port, forward, ssl_context=self.ssl_context,
                                   credentials=credentials)
        return stream, credentials

    async def _connect_request(self, host, port, *, http_tunnel=False, **options):
        """A failed request has no relay to record its final outcome."""
        # Plain HTTP remains visible to response accounting inside CONNECT.
        exchange = self._traffic.begin('forward' if http_tunnel or options.get('forward') else 'tunnel')
        transfer = self.traffic_budget.attach() if self.traffic_budget is not None else None
        try:
            if transfer and transfer.stopped:
                raise TrafficLimit
            connect = self.connect if options.get('attempt') is None else self._connect_rotating
            lease, stream = await connect(host, port, **options)
            if transfer and transfer.stopped:
                self._discard(lease, stream)
                raise TrafficLimit
        except TrafficLimit:
            exchange.finish('stopped')
            raise
        except (OSError, UpstreamError, ValueError, asyncio.CancelledError) as exc:
            if transfer and transfer.stopped:
                exchange.finish('stopped')
                raise TrafficLimit from None
            self._finish_setup_error(exchange, exc)
            raise
        finally:
            if transfer:
                transfer.close()
        exchange.select(lease.proxy if self._shared(lease) else None)
        lease.exchange = exchange
        return lease, stream

    def _finish_setup_error(self, exchange, exc):
        exchange.finish('error')

    def _handshake_failed(self, proxy, error):
        if isinstance(error, NO_SUCH_TARGET):
            return self.pool.outcome(proxy, 'no_response')
        self._failed_attempt(proxy, 'handshake_failed', UNUSABLE)

    def _failed_attempt(self, proxy, kind, detail):
        self.pool.outcome(proxy, kind, detail=detail)
        self._traffic.failed_attempt(proxy)

    async def connect(self, host, port, forward=False, request=None, session=None, binding=None,
                      sticky=None, attempt=None):
        """A tunnel through a working proxy, with the slot already reserved.

        The returned lease owns the concurrency slot; the caller must release it
        (or use ``with``) whatever happens to the stream.

        Attempts are staggered rather than strictly one after another: when a
        proxy has not answered within ``stagger`` seconds, the next one starts
        alongside it and the first tunnel wins.  One after another, three dead
        proxies cost a client three full connect timeouts before a 502.  A
        strict sticky session keeps the sequential order, because it may only
        fall through when its own proxy failed.

        ``attempt`` comes from an enabled rotation policy. It names the pool to
        use and the exits that this site has already refused.
        """
        if self._public_pool and route_policy.requires_personal_exit(host):
            self._personal_only_refusals += 1
            raise UpstreamError('PERSONAL_EXIT_REQUIRED')
        if self._asset_cache is not None and self._asset_cache.replay_only:
            raise UpstreamError('NO_PROXIES')
        tried = set()
        pending = {}
        staggered = set()
        failures = 0
        winner = None
        tier = None if attempt is None or attempt.tier.pool is self.pool else attempt.tier
        pool = self.pool if tier is None else tier.pool
        strict = bool(session and pool._sticky(binding, sticky) == 'strict')

        holds = getattr(pool, 'service_holds', None)

        def failed(lease, kind, exc=None):
            if attempt is not None:
                # Also without an error: Windows repeats a refused connection for two seconds,
                # so a dead exit loses there by the stagger and never by its refusal.
                attempt.dial_failed(lease.proxy)
            if tier is not None:
                pool.outcome(lease.proxy, 'no_response' if isinstance(exc, NO_SUCH_TARGET) else kind, detail=UNUSABLE)
                self._traffic.failed_attempt(None)
            elif exc is not None:
                self._handshake_failed(lease.proxy, exc)
            else:
                self._failed_attempt(lease.proxy, kind, kind)

        def start_next():
            if self.traffic_budget is not None and self.traffic_budget.exhausted:
                raise TrafficLimit
            while True:
                lease = pool.reserve(request=request, exclude=tried if attempt is None else attempt.exclusions(tried),
                                     session=session, sticky=sticky, binding=binding, commit_session=strict)
                if lease is None:
                    return False
                if holds is None or not holds.blocked(lease.proxy, host, port):
                    break
                # A site-specific report stops this request. Do not penalize
                # the endpoint globally, retry it or select a replacement
                # unless the owner enabled rotation for this very site.
                lease.release()
                if attempt is None or not attempt.pause(lease.proxy):
                    raise DestinationDenied('SERVICE_PAUSED')
            lease.attempt, lease.session = attempt, session
            tried.add(lease.proxy)
            self.pool.stats['retries'] += len(tried) > 1
            task = asyncio.ensure_future(asyncio.wait_for(
                self._tunnel(lease.proxy, host, port, forward, **({} if tier is None else {'tier': tier})),
                self.connect_timeout))
            pending[task] = (lease, time.monotonic())
            return True

        try:
            if not start_next():
                self.pool.stats['failed'] += attempt is None
                raise UpstreamError('NO_PROXIES')
            while pending:
                can_add = not strict and len(tried) < self.attempts
                done, _ = await asyncio.wait(list(pending), timeout=self.stagger if can_add else None,
                                             return_when=asyncio.FIRST_COMPLETED)
                if not done and can_add:
                    # The wait itself establishes that these attempts have
                    # missed the policy deadline.  Comparing clocks again in
                    # cleanup can lose a few milliseconds on Windows.
                    staggered.update(pending)
                # A child (e.g. a cancelled DNS lookup) can itself raise
                # CancelledError. Keep all leases in pending for cleanup.
                if any(task.cancelled() for task in done):
                    raise asyncio.CancelledError
                for task in list(pending):
                    if task not in done:
                        continue
                    lease, started = pending[task]
                    try:
                        stream, credentials = task.result()
                    except (OSError, UpstreamError, ValueError, UnicodeError) as exc:
                        del pending[task]
                        lease.release()
                        failed(lease, 'handshake_failed', exc)
                        failures += 1
                        continue
                    # The plain-HTTP path still has to write the credential onto the
                    # wire, so it rides on the lease and is dropped the moment the
                    # request is written.
                    lease.credentials = credentials
                    pool.connected(lease.proxy, (time.monotonic() - started) * 1000)
                    if session:
                        pool.bind_session(session, lease.proxy)
                    # Other simultaneous successes stay in pending for cleanup.
                    del pending[task]
                    winner = (lease, stream)
                    return winner
                if strict and failures:
                    break
                # Either the stagger ran out or everything that finished failed.
                if not strict and len(tried) < self.attempts:
                    start_next()
            self.pool.stats['failed'] += attempt is None
            raise UpstreamError('NO_WORKING_PROXY')
        finally:
            # A loser that was still connecting after the stagger has proved
            # too slow for this gateway.  Count it, or it gets picked again on
            # every request and delays every other connection forever.
            unfinished = {task for task in pending if not task.done()}
            for task in unfinished:
                task.cancel()
            try:
                if unfinished:
                    # Collect child cancellations without swallowing a shutdown
                    # or handshake deadline directed at this client.
                    await asyncio.gather(*unfinished, return_exceptions=True)
            except BaseException:
                if winner is not None:
                    self._discard(*winner)
                raise
            finally:
                for task, (lease, _) in pending.items():
                    lease.release()
                    slow = winner is not None and task in unfinished and task in staggered
                    if slow:
                        failed(lease, 'slow_connect')
                    if task.cancelled():
                        continue
                    try:
                        stream = task.result()[0]
                    except (OSError, UpstreamError, ValueError, UnicodeError) as exc:
                        if winner is not None and not slow:  # A refusal may meet the cancellation.
                            failed(lease, 'handshake_failed', exc)
                    except BaseException:
                        pass
                    else:
                        with contextlib.suppress(Exception):
                            stream[1].close()

    # --- authentication ------------------------------------------------------

    def local_client(self, writer=None):
        """Whether a connection originated on this computer."""
        if writer is None:
            return False
        peer = writer.get_extra_info('peername')
        try:
            address = peer[0]
            return is_loopback(address) or address in local_interface_addresses()
        except (IndexError, TypeError):
            return False

    def password_ok(self, password, writer=None):
        if self.lan_active is not None and not self.lan_active():
            return False  # The handshake may have started before suspension.
        if not self.token:
            return not self.bind.lan
        if self.allow_local_without_auth and self.local_client(writer):
            return True
        return hmac.compare_digest(password or b'', self.token.encode())

    def _client_authenticated(self, user, password, writer):
        # A password-protected personal port is not a pool selector. Never
        # interpret extra session or provider options on that local account.
        # The container is private only in what it shows: it serves the shared pool.
        if self._traffic.private and not self._public_pool and self.token and user != b'workbench':
            return False
        return self.password_ok(password, writer)

    @staticmethod
    def basic_credentials(headers):
        scheme, _, encoded = headers.get(b'proxy-authorization', b'').partition(b' ')
        if scheme.lower() != b'basic':
            return b'', b''
        try:
            user, _, password = base64.b64decode(encoded, validate=True).partition(b':')
        except ValueError:
            return b'', b''
        return user, password

    # --- lifecycle -----------------------------------------------------------

    def live_connections(self):
        """GUI only. Call on the listener loop, which owns both relays and byte updates."""
        now = time.monotonic()
        return [dict(id=key, duration_ms=int((now - started) * 1000), **fields, **exchange.bytes)
                for key, (task, started, fields, exchange) in self._live.items()
                if not task.done() and not task.cancelling()]

    def _tunnel_endpoint(self, client, listener, host):
        """On the listener loop, match the still-open HTTPS client's TCP four-tuple."""
        matches = []
        for task, _, fields, _ in self._live.values():
            writer = self.connections.get(task)
            if (writer is None or writer.is_closing() or task.done() or task.cancelling()
                    or fields['transport'] != 'connect' or fields['host'] != host or fields['port'] != 443):
                continue
            if writer.get_extra_info('peername') == client and writer.get_extra_info('sockname') == listener:
                # The relay builds this from the winning lease and suppresses
                # credentials and private exits. Never look in the current pool.
                matches.append(fields['exit'])
        return matches[0] if len(matches) == 1 else None

    async def connections_with_apps(self):
        """Resolve only local clients still attached to the same live relay."""
        from .local_client_app import resolve_clients
        pairs = {}
        for key, (task, _, _, _) in self._live.items():
            writer = self.connections.get(task)
            if writer is None or writer.is_closing():
                continue
            peer, local = writer.get_extra_info('peername'), writer.get_extra_info('sockname')
            if peer and local and is_loopback(peer[0]) and is_loopback(local[0]):
                pairs[key] = (peer[:2], local[:2])
        if not pairs:
            return self.live_connections()
        # A process lookup may take time. Keep it off the relay loop and
        # rebuild the snapshot afterwards so closed clients cannot return.
        try:
            apps = await asyncio.to_thread(resolve_clients, list(pairs.values()))
        except (OSError, ValueError, RuntimeError):
            apps = {}
        rows = self.live_connections()
        for row in rows:
            name = apps.get(pairs.get(row['id']))
            if name:
                row['application'] = name
        return rows

    async def close_connection(self, connection_id):
        """Cancel the exact relay and let its normal cleanup settle slots and accounting."""
        if not isinstance(connection_id, str) or not re.fullmatch('[a-f0-9]{32}', connection_id):
            return False
        entry = self._live.get(connection_id)
        if entry is None or self.shutting_down:
            return False
        task = entry[0]
        if task.done() or task.cancelling() or not task.cancel():
            return False
        # A concurrent close cannot cancel the same task during its finally block.
        await asyncio.wait((task,))
        return True

    def set_denylist(self, denylist):
        """Install a denylist and, under ``on_deny='close'``, drop denied streams.

        The policy lives in one place, :meth:`Pool.revoke_streams`, so what is
        revoked from the pool and what is cut on the wire can never disagree.
        ``keep`` is the default and it is a real decision, not an omission: an
        open stream belongs to a client that already has bytes on the wire, and
        cutting it is the user's call, not a side effect of adding a rule.
        """
        self.pool.set_denylist(denylist)
        if self._asset_cache is not None:
            self._asset_cache.invalidate()
        denied = set(self.pool.revoke_streams())
        if not denied:
            return []
        closed = []
        for task, lease in list(self.streams.items()):
            if lease.proxy in denied and not task.done():
                writer = self.connections.get(task)
                if writer is not None:
                    with contextlib.suppress(OSError, RuntimeError):
                        writer.close()
                task.cancel()
                closed.append(lease.proxy)
        return closed

    async def shutdown(self, grace=None):
        """Stop serving and end every client connection with a bounded wait."""
        self.shutting_down = True
        initial_clients = len(self.tasks)
        refresher, self.refresher = self.refresher, None
        if refresher is not None and not refresher.done():
            refresher.cancel()
        rejecting = [task for task in self._rejecting if not task.done()]
        for task in rejecting:
            task.cancel()
        if refresher is not None and not refresher.done():
            with contextlib.suppress(asyncio.CancelledError):
                await refresher
        if rejecting:
            await asyncio.gather(*rejecting, return_exceptions=True)
        grace = self.drain_timeout if grace is None else grace
        loop = asyncio.get_running_loop()
        deadline = loop.time() + max(0.0, grace)
        while self.tasks and loop.time() < deadline:
            await asyncio.sleep(0.01)
        pending = [task for task in self.tasks if not task.done()]
        for task in pending:
            task.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        self._traffic.clear_recent()
        if self.rotation is not None:
            await self.rotation.aclose()
        if self._asset_cache is not None:
            self._asset_cache.clear()
        return dict(drained=initial_clients - len(pending), forced=len(pending),
                    closed_sessions=self.closed_sessions)

    def traffic_snapshot(self, *, include_proxies=False):
        """Thread-safe statistics for local controls. Private listeners retain no addresses."""
        report = self._traffic.snapshot(include_proxies=include_proxies, include_privacy=True)
        if self.traffic_budget is not None:
            report['budget'] = self.traffic_budget.snapshot()
        return report

    def state(self):
        """Visible state of the listener: bind, identity and policy, no secrets."""
        state = self.pool.state()
        if self._traffic.private:
            state['top'] = []
        return dict(state, bind=self.bind.as_dict(),
                    personal_only_refusals=self._personal_only_refusals,
                    listen_address=self.listen_address(),
                    token_origin=self.token_origin, authenticated=bool(self.token),
                    lan=self.bind.lan, reachable_from_lan=self.reachable_from_lan,
                    interfaces=lan_interfaces(),
                    # Whether upstream authentication is even possible for this
                    # listener, and how often a stored credential was not
                    # usable.  Deliberately NOT part of ``snapshot()``, which the
                    # listener serves to anybody who asks; ``state()`` is the
                    # local operator's view.  No value is ever published.
                    credentials=credential_state(self.credentials),
                    handshake_timeout=self.handshake_timeout, connect_timeout=self.connect_timeout,
                    idle_timeout=self.idle_timeout, max_session=self.max_session,
                    max_clients=self.max_clients, clients=len(self.tasks),
                    refresh_interval=self.refresh_interval,
                    closing=self.shutting_down, supported=list(SUPPORTED),
                    strategies=list(STRATEGIES), sticky_modes=list(STICKY_MODES),
                    revoke_policies=list(REVOKE_POLICIES),
                    rotation=self.rotation.snapshot() if self.rotation is not None else {'enabled': False},
                    asset_cache=(self._asset_cache.snapshot()
                                 if self._asset_cache is not None else {'enabled': False}))

    def listen_address(self):
        """``host:port`` the socket really bound, brackets for IPv6."""
        host = self.bind.listen_host
        return f'[{host}]:{self.bind.port}' if ':' in host else f'{host}:{self.bind.port}'

    @property
    def reachable_from_lan(self):
        """Whether another machine on this network can actually use the listener.

        F17 asks for a visible difference between a local proxy and a phone
        connection.  All three conditions are required: the bind is not
        loopback, LAN was asked for, and a password exists - a listener that
        other machines can reach without one is not a phone connection, it is
        an open relay.
        """
        return bool(self.bind.lan and not self.bind.local and self.token)

    async def refresh_loop(self, interval=None):
        """Follow the current export without reading a file on the event loop.

        The rows a client may be served are pinned to a binding; this loop only
        decides *when* the listener notices that the export or the denylist
        moved, so the wait is a visible interval instead of a hidden block in
        the middle of somebody's request.
        """
        interval = self.refresh_interval if interval is None else interval
        while not self.shutting_down:
            await asyncio.sleep(interval)
            try:
                await self.pool.arefresh()
                if self.rotation is not None:
                    await self.rotation.arefresh()
            except (OSError, ValueError, KeyError, TypeError):
                continue


def resolve_bind(host, port, lan=None, bind=None, interface=None):
    """One bind out of the ways a caller may ask for it.

    ``bind=`` wins and ``lan=`` must agree with it, so a contradictory pair is
    refused rather than half-applied.  Without either, LAN is off and the
    listener stays on loopback.  ``interface`` chooses which adapter a LAN
    listener binds and publishes; it is meaningless without the opt-in, so it is
    refused rather than quietly ignored.
    """
    if interface is not None and not (lan or (bind is not None and bind.lan)):
        raise ValueError(tr('Интерфейс LAN требует явного включения LAN (lan=True).',
                            'a LAN interface requires the explicit opt-in (lan=True).'))
    if bind is None:
        return Bind(host=host, port=port, lan=bool(lan) if lan is not None else False,
                    interface=interface)
    if lan is not None and bool(lan) != bind.lan:
        raise ValueError(tr('bind.lan противоречит аргументу lan.', 'bind.lan contradicts the lan argument.'))
    if interface is not None and interface != bind.interface:
        raise ValueError(tr('Интерфейс противоречит bind.interface.',
                            'interface contradicts bind.interface.'))
    return bind


def listener_binding(binding, default_binding=None):
    """The one binding a listener serves, or a refusal when two disagree.

    A GUI stores a pool choice and a caller may also pass the pool's own
    default.  Silently preferring one of them is how a listener ends up serving
    a pool the user did not pick, so two different answers are an error.
    """
    if binding is None:
        return default_binding
    if default_binding is not None and default_binding.as_dict() != binding.as_dict():
        raise ValueError(tr('Указаны разные привязки шлюза.', 'Two different gateway bindings were given.'))
    return binding


async def start(data, host=DEFAULT_HOST, port=DEFAULT_PORT, token=None, filters=None,
                strategy='round-robin', max_per_proxy=0, session_ttl=600, *, bind=None, lan=None,
                interface=None, sticky='failover', denylist=None, denylist_path=None, denylist_normalizer=None,
                on_deny='keep', bindings=None, default_binding=None, binding=None,
                credentials=None, traffic_budget=None, pool_factory=None,
                handshake_timeout=30, max_clients=MAX_CLIENTS,
                max_session=0, cache_limit=CACHE_LIMIT, attempts=8, connect_timeout=8,
                idle_timeout=300, refresh_interval=2.0, response_timeout=15,
                max_failures=2, cooldown=300, asset_cache=None, lan_check=None, rotation=None):
    """Listen for proxy clients and spread their connections over the export.

    A non-loopback address needs ``lan=True`` (or ``bind=Bind(lan=True)``) and its
    own password.  When none is given, a dedicated one is generated here - never
    the GUI session token and never the API token.  With ``lan=True`` and a
    loopback address the listener binds the wildcard instead, because asking for
    LAN and getting a loopback socket back is the bug this closes.

    ``binding`` is the pool, generation, profile and policy this listener
    serves; ``credentials`` resolves a chosen row's access identity into the
    bytes the upstream handshake needs (see :class:`AccessCredentials`).
    """
    bind = resolve_bind(host, port, lan, bind, interface)
    default_binding = listener_binding(binding, default_binding)
    pool = (pool_factory or Pool)(
        data, filters, strategy, max_per_proxy=max_per_proxy, session_ttl=session_ttl,
        sticky=sticky, denylist=denylist, denylist_path=denylist_path,
        denylist_normalizer=denylist_normalizer, on_deny=on_deny,
        cache_limit=cache_limit, bindings=bindings, default_binding=default_binding,
        max_failures=max_failures, cooldown=cooldown)
    gateway = Gateway(pool, token, attempts=attempts, connect_timeout=connect_timeout,
                      idle_timeout=idle_timeout,
                      handshake_timeout=handshake_timeout, max_clients=max_clients,
                      max_session=max_session, bind=bind,
                      refresh_interval=refresh_interval, response_timeout=response_timeout,
                      credentials=credentials, traffic_budget=traffic_budget,
                      asset_cache=asset_cache, rotation=rotation)
    # The first read happens before the listener opens, off the loop, so the very
    # first client already sees a real generation.
    await pool.arefresh()
    if rotation is not None:
        await rotation.arefresh()
    if lan_check is not None:
        # A long export read may have outlived desktop approval. Recheck
        # before creating the socket, then wait for the owner to publish it.
        lan_check()
        gateway.lan_active = lambda: False
    server = await asyncio.start_server(gateway.handle, bind.listen_host, bind.port, limit=MAX_HEAD)
    gateway.listen_port = server.sockets[0].getsockname()[1]
    server.gateway = gateway
    server.bind = bind
    gateway.refresher = asyncio.get_running_loop().create_task(gateway.refresh_loop())
    return server


class Background:
    """The gateway on its own event loop thread, for the GUI."""

    def _new_loop(self):
        return asyncio.new_event_loop()

    def _listen(self, data, **options):
        return start(data, **options)

    def __init__(self, data, host=DEFAULT_HOST, port=DEFAULT_PORT, token=None, **options):
        bind = resolve_bind(host, port, options.pop('lan', None), options.pop('bind', None),
                            options.pop('interface', None))
        self.bind = bind
        self.loop = self._new_loop()
        try:
            self.server = self.loop.run_until_complete(self._listen(data, bind=bind, token=token, **options))
        except BaseException:
            self.loop.close()
            raise
        self.host = bind.host
        self.listen_host = bind.listen_host
        self.display_host = bind.published_host
        self.token = self.server.gateway.token
        self.token_origin = self.server.gateway.token_origin
        self.lan = bind.lan
        self.port = self.server.sockets[0].getsockname()[1]
        self.thread = threading.Thread(target=self.loop.run_forever, daemon=True)
        self._closed = False
        self.shutdown_report = None
        try:
            self.thread.start()
        except RuntimeError:
            # Binding and the refresh task precede Thread.start(). Retire both
            # on our own loop so a failed replacement cannot occupy its port.
            from .recovery import close_runner
            close_runner(self)
            raise

    @property
    def gateway(self):
        return self.server.gateway

    def state(self):
        """The same visible state the GUI and the API show; no secret values."""
        return dict(self.server.gateway.state(), port=self.port, interfaces=lan_interfaces())

    def _live_control(self, *, close=False, connection_id=None, applications=False, replay=False, tunnel=None):
        default = None if tunnel is not None else False if close or replay else []
        if self._closed or self.loop.is_closed():
            return default
        if threading.current_thread() is self.thread:
            raise RuntimeError('use Gateway methods on the listener loop')
        deadline = time.monotonic() + LIVE_CONTROL_TIMEOUT
        cancelled = threading.Event()

        async def run():
            # A stalled loop must never act on an already expired close request.
            if cancelled.is_set() or time.monotonic() >= deadline:
                raise TimeoutError
            if self.gateway.shutting_down:
                return default
            if tunnel is not None:
                return self.gateway._tunnel_endpoint(*tunnel)
            if close:
                return await self.gateway.close_connection(connection_id)
            if replay:
                return self.gateway.enter_asset_replay()
            if applications:
                return await self.gateway.connections_with_apps()
            return self.gateway.live_connections()

        operation = run()
        try:
            pending = asyncio.run_coroutine_threadsafe(operation, self.loop)
        except RuntimeError:
            operation.close()
            return default
        try:
            return pending.result(max(0, deadline - time.monotonic()))
        except TimeoutError:
            cancelled.set()
            pending.cancel()
            raise

    def live_connections(self, *, applications=False):
        """Return a detached snapshot only for a local operator's explicit request."""
        return self._live_control(applications=applications)

    def tunnel_endpoint(self, client, listener, host):
        """Internal lookup for a signed GET on this specific loopback listener."""
        if (self.lan or self.listen_host != DEFAULT_HOST or listener != (DEFAULT_HOST, self.port)
                or not client or client[0] != DEFAULT_HOST):
            return None
        return self._live_control(tunnel=(client, listener, host))

    def close_connection(self, connection_id):
        return self._live_control(close=True, connection_id=connection_id)

    def set_binding(self, binding):
        """Apply a stored pool choice to the running listener.

        The GUI validates and stores a binding in ``POST /api/gateway/config``
        and then rebuilds the listener; this is the path for a caller that would
        rather not restart, and it reports the same way a fresh listener would:
        how many rows the new binding can serve right now.
        """
        if self._closed:
            raise ValueError('the gateway is closed')
        return asyncio.run_coroutine_threadsafe(
            self.server.gateway.aset_binding(binding), self.loop).result(5)

    def set_rotation(self, rotation):
        """Install a :class:`proxy_workbench.gateway.rotation.automatic.Rotation` in the running listener, or None."""
        return self._rotation_call('set_rotation', rotation)

    def rotate(self, host=None, session=None, close=False):
        """Ask for another exit from the thread of a GUI or an API."""
        return self._rotation_call('rotate', host, session, close)

    def _rotation_call(self, name, *args):
        if self._closed:
            raise ValueError('the gateway is closed')

        async def call():
            return getattr(self.server.gateway, name)(*args)
        return asyncio.run_coroutine_threadsafe(call(), self.loop).result(5)

    def close(self):
        if self._closed:
            return
        gateway = self.server.gateway

        async def stop():
            # Drain accept callbacks that were queued before close while the
            # listening socket is still valid.  Closing first can make a
            # callback create a transport against an already-detached server.
            for _ in range(4):
                await asyncio.sleep(0)
            self.server.close()
            for _ in range(2):
                await asyncio.sleep(0)
            if self.lan:
                return await gateway.shutdown(grace=0)
            return await gateway.shutdown()

        stopped = False
        try:
            self.shutdown_report = asyncio.run_coroutine_threadsafe(stop(), self.loop).result(BACKGROUND_CLOSE_TIMEOUT)
            stopped = True
        except (TimeoutError, RuntimeError):
            # A misbehaving client must not make us close an event loop with
            # live tasks.  The loop/thread remain available for a later retry;
            # normal handler cancellation completes within the bounded wait.
            pass
        if stopped and not self.loop.is_closed():
            self.loop.call_soon_threadsafe(self.loop.stop)
        self.thread.join(BACKGROUND_CLOSE_TIMEOUT)
        if stopped and not self.thread.is_alive():
            if not self.loop.is_closed():
                self.loop.close()
            self._closed = True

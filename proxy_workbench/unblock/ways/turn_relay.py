"""Carry the UDP of a personal VPN server through a TURN server, the way video calls travel.

    core -> UDP 127.0.0.1 -> TURN (udp, tcp or tls) -> UDP port of the VPN server

The TURN account belongs to the user: a static login or the shared secret of a
personal coturn. Nothing here looks for credentials. The VPN protocol keeps its
own encryption, so the TURN server sees only ciphertext and the two addresses.

Several allocations can run side by side because services limit the speed of
one. WireGuard and AmneziaWG accept a peer that moves between addresses, so
their packets are spread over all allocations. A QUIC connection (Hysteria 2,
TUIC) must keep one address, so each local socket keeps one allocation. Mihomo
opens separate TUIC connections for TCP and UDP: sockets share an allocation
when there are more of them.
"""
from __future__ import annotations

import asyncio
import base64
from collections import OrderedDict
from dataclasses import dataclass, field
import hmac
import ipaddress
import random
import re
import socket
import ssl
import struct
import time
import urllib.parse

from . import stun
from ..nodes.model import UnblockError, host as valid_host, port as valid_port


TRANSPORTS = ('udp', 'tcp', 'tls')
SPREADS = ('auto', 'packet', 'flow')
DEFAULT_PORTS = {'udp': 3478, 'tcp': 3478, 'tls': 5349}
MAX_STREAMS = 8
KINDS = ('wireguard', 'hysteria2', 'tuic')

CHANNEL = stun.FIRST_CHANNEL
_BACKLOG = 256 * 1024           # bytes waiting in one transport; more would only add delay
_BUFFER = 1 << 20
_MAX_FLOWS = 64
_CANDIDATES = 4                 # addresses of the TURN name to try, and servers in one chain of redirects
_TUNNEL_MTU = 1280              # leaves room for TURN, UDP and IPv6 headers on mobile networks
# Answers of a running fake-ip tunnel: Mihomo here (unblock/nodes/profile.py, vpn/core.py) and the sing-box default.
_FAKE_IP = tuple(map(ipaddress.ip_network, ('198.18.0.0/15', 'fdfe:dcba:9876::/47', 'fc00::/18')))

_BUSY = frozenset({'turn_quota', 'turn_capacity'})
_REFUSED = frozenset({'turn_auth_failed', 'turn_forbidden', 'turn_peer_forbidden', 'turn_bad_request',
                      'turn_family_unsupported', 'turn_transport_unsupported', 'turn_tls_failed',
                      'turn_downgrade', 'turn_algorithm_unsupported'})


@dataclass(frozen=True)
class Timers:
    """Seconds. The defaults follow RFC 8656; tests use shorter values."""

    rto: float = 0.5            # first retransmission over UDP, then doubled
    lifetime: int = 600         # requested allocation lifetime
    bind: float = 240.0         # a permission lives 300, a channel 600; one renewal covers both
    quiet: float = 20.0         # nothing received for this long: ask the server, keep the NAT open
    mute: float = 3.0           # packets leave but nothing comes back for this long: ask the server
    probe: float = 5.0          # deadline of a renewal
    farewell: float = 1.0       # deadline of the deletion when closing
    doubt: float = 1.0          # wait for an authenticated answer after an unsigned refusal
    backoff: tuple = (0.5, 30.0)
    busy: float = 60.0          # quota or capacity, RFC 8656 section 7.4
    refused: float = 300.0      # wrong account or forbidden address: only the user can fix it
    flow: float = 60.0          # a QUIC socket silent for this long is gone


@dataclass(frozen=True, repr=False)
class Credentials:
    username: str
    password: str
    expires: int | None = None


@dataclass(frozen=True)
class Settings:
    """A TURN server of the user. The account never reaches `repr`, `public()` or errors.

    `secret` is the shared secret of the TURN REST scheme (`use-auth-secret` in
    coturn). Then `username` is an optional label and `password` stays empty.
    `fingerprint` is the SHA-256 of a self-signed certificate for `tls`.
    """

    host: str
    port: int = 0
    transport: str = 'udp'
    username: str = field(default='', repr=False)
    password: str = field(default='', repr=False)
    secret: str = field(default='', repr=False)
    streams: int = 1
    spread: str = 'auto'
    sni: str | None = None
    fingerprint: str | None = None
    ttl: int = 86400
    timeout: float = 10.0

    def __post_init__(self):
        if self.transport not in TRANSPORTS:
            raise UnblockError('unsupported_transport')
        def put(name, value):
            object.__setattr__(self, name, value)

        put('host', valid_host(self.host))
        put('port', valid_port(self.port or DEFAULT_PORTS[self.transport]))
        if type(self.streams) is not int or not 1 <= self.streams <= MAX_STREAMS:
            raise UnblockError('invalid_streams')
        if (self.spread not in SPREADS or type(self.ttl) is not int or not 60 <= self.ttl <= 30 * 86400
                or type(self.timeout) not in (int, float) or not 0 < self.timeout <= 120):
            raise UnblockError('invalid_field')
        if self.sni is not None:
            put('sni', valid_host(self.sni))
        if self.fingerprint is not None:
            digest = re.sub(r'[:\s]', '', self.fingerprint).lower() if type(self.fingerprint) is str else ''
            if not re.fullmatch(r'[0-9a-f]{64}', digest):
                raise UnblockError('invalid_fingerprint')
            put('fingerprint', digest)
        self._check_account()

    def _check_account(self):
        if any(type(value) is not str for value in (self.username, self.password, self.secret)):
            raise UnblockError('invalid_turn_credentials')
        if not self.secret and not (self.username and self.password):
            raise UnblockError('turn_credentials_required')
        if self.secret and self.password:
            raise UnblockError('invalid_turn_credentials')
        try:
            username = stun.opaque(self.username) if self.username else ''
            stun.opaque(self.password or self.secret).encode()
            # RFC 8489 section 14.3: fewer than 509 bytes. The REST form adds a time stamp.
            if len(username.encode()) > 480:
                raise UnblockError('invalid_turn_credentials')
        except (stun.StunError, UnicodeError):
            raise UnblockError('invalid_turn_credentials') from None
        object.__setattr__(self, 'username', username)

    @classmethod
    def from_url(cls, url, username='', password='', **options):
        """RFC 7065: `turn:host:port?transport=tcp` or `turns:host`. The URL has no account."""
        try:
            scheme, colon, rest = url.strip().partition(':')
            target, _, query = rest.partition('?')
            wanted = urllib.parse.parse_qs(query, strict_parsing=True) if query else {}
            parts = urllib.parse.urlsplit('//' + target)
            name, number = parts.hostname, parts.port or 0
        except (AttributeError, ValueError):
            raise UnblockError('invalid_turn_url') from None
        carried = wanted.pop('transport', ['tcp' if scheme.lower() == 'turns' else 'udp'])
        transport = {('turn', 'udp'): 'udp', ('turn', 'tcp'): 'tcp', ('turns', 'tcp'): 'tls'}.get(
            (scheme.lower(), carried[0].lower()))
        if not colon or not name or '@' in target or parts.path or wanted or len(carried) != 1:
            raise UnblockError('invalid_turn_url')
        if transport is None:
            raise UnblockError('unsupported_transport')
        return cls(name, number, transport, username, password, **options)

    def credentials(self, now=None):
        """The account of one allocation. With a secret it is `expiry:name` and its HMAC-SHA1."""
        if not self.secret:
            return Credentials(self.username, self.password)
        expires = int(time.time() if now is None else now) + self.ttl
        username = f'{expires}:{self.username}' if self.username else str(expires)
        digest = hmac.new(self.secret.encode(), username.encode(), 'sha1').digest()
        return Credentials(username, base64.b64encode(digest).decode(), expires)

    def public(self):
        return dict(host=self.host, port=self.port, transport=self.transport, streams=self.streams,
                    spread=self.spread, sni=self.sni, account='secret' if self.secret else 'password')


def _lifetime(seconds):
    return stun.ATTR_LIFETIME, struct.pack('!I', seconds)


def _tls_context(settings):
    try:
        context = ssl.create_default_context()
    except ssl.SSLError:                # one damaged entry in the certificate store of Windows
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    if settings.fingerprint:            # compared after the handshake, before any request
        context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
        return context
    try:
        import certifi                  # comes with httpx; a packaged Python may have no system roots
        context.load_verify_locations(certifi.where())
    except (ImportError, OSError):
        pass
    return context


class _Link(stun.Session):
    """One allocation with one channel to the VPN server."""

    def __init__(self, settings, address, peer, timers, deliver, server_name=None):
        credentials = settings.credentials()
        super().__init__(credentials.username, credentials.password, stream=settings.transport != 'udp',
                         rto=timers.rto, doubt=timers.doubt)
        self.settings, self.address, self.peer, self.timers = settings, address, peer, timers
        self.renew_at, self.deliver = credentials.expires, deliver
        self.server_name = server_name or settings.sni or settings.host
        self.channel, self.relayed, self.wake = None, None, asyncio.Event()
        self.ready = self.suspect = False
        self.probed = self.expires = self.refresh_at = self.bind_at = 0.0

    def backlog(self):
        return self.transport.get_write_buffer_size()

    def lost(self, code='turn_lost'):
        super().lost(code)
        self.wake.set()

    def trouble(self):
        """ICMP or a local network error. Ask the server before giving a working allocation up."""
        if not self.ready:
            self.lost('turn_unreachable')
        elif asyncio.get_running_loop().time() - self.probed > 1:
            self.check()

    def check(self):
        self.suspect = True
        self.wake.set()

    # Allocation

    async def open(self):
        tls = _tls_context(self.settings) if self.settings.transport == 'tls' else None
        await self.connect(self.address, tls=tls, server_name=self.server_name,
                           fingerprint=self.settings.fingerprint)
        if not self.stream:             # a large TCP buffer would only hide a slow path
            _enlarge(self.transport.get_extra_info('socket'))
        family = ipaddress.ip_address(self.peer[0]).version
        wanted = [(stun.ATTR_TRANSPORT, bytes([stun.UDP_PROTOCOL, 0, 0, 0])), _lifetime(self.timers.lifetime)]
        if family == 6:
            wanted.append((stun.ATTR_ADDRESS_FAMILY, b'\x02\0\0\0'))
        reply = await self.request(stun.ALLOCATE, *wanted, timeout=self.settings.timeout)
        self.ready = True               # from here on there is something to delete
        try:
            self.relayed = stun.decode_address(reply.get(stun.ATTR_RELAYED_ADDRESS) or b'', reply.transaction)
        except stun.StunError:
            raise UnblockError('turn_bad_response') from None
        if ipaddress.ip_address(self.relayed[0]).version != family:
            raise UnblockError('turn_family_unsupported')
        self._extend(reply)
        await self._authorise(self.settings.timeout)

    def _extend(self, reply):
        now, lifetime = asyncio.get_running_loop().time(), stun.number(reply, stun.ATTR_LIFETIME)
        lifetime = lifetime or self.timers.lifetime
        self.expires = now + lifetime
        self.refresh_at = now + max(lifetime / 2, lifetime - 60)

    async def _authorise(self, timeout):
        """Permission and channel. A server without channels still relays Send indications."""
        permission, channel = await asyncio.gather(
            self.request(stun.CREATE_PERMISSION, (stun.ATTR_PEER_ADDRESS, self.peer), timeout=timeout),
            self.request(stun.CHANNEL_BIND, (stun.ATTR_CHANNEL_NUMBER, struct.pack('!HH', CHANNEL, 0)),
                         (stun.ATTR_PEER_ADDRESS, self.peer), timeout=timeout),
            return_exceptions=True)
        if isinstance(channel, BaseException):
            if not isinstance(channel, stun.Refusal) or channel.status == 437 or self.channel is not None:
                raise channel           # RFC 8656 section 12.3: out of step, start afresh
            if isinstance(permission, BaseException):
                raise permission
        else:
            self.channel = CHANNEL
        self.bind_at = asyncio.get_running_loop().time() + self.timers.bind

    async def _refresh(self):
        self._extend(await self.request(stun.REFRESH, _lifetime(self.timers.lifetime),
                                        timeout=self.timers.probe))

    async def maintain(self):
        """Keep the allocation, the permission and the channel. Ends only with an error."""
        loop = asyncio.get_running_loop()
        while self.error is None:
            now = loop.time()
            due = min(self.refresh_at, self.bind_at, self.seen + self.timers.quiet)
            if due > now and not self.suspect:
                await _pause(self.wake, due - now)
                continue
            self.suspect, self.probed = False, now
            try:
                if self.bind_at <= now:
                    await self._authorise(self.timers.probe)
                else:
                    await self._refresh()
            except UnblockError as error:
                # A crowded path can lose a renewal while data still arrives.
                if error.code != self.silence() or self.seen <= now or loop.time() >= self.expires:
                    self.lost(error.code)
        raise UnblockError(self.error.code)

    async def close(self):
        """Delete the allocation so it does not count against the quota, then disconnect."""
        if self.transport is None:
            return
        try:
            if self.ready and self.error is None:
                await self.request(stun.REFRESH, _lifetime(0), timeout=self.timers.farewell)
        except UnblockError:
            pass
        finally:
            self.transport.abort()

    # Data

    def send(self, data):
        if self.error is not None or self.backlog() > _BACKLOG:
            return False
        if asyncio.get_running_loop().time() - max(self.seen, self.probed) > self.timers.mute:
            self.check()                # one dead allocation of several would lose its share of packets
        if self.channel is not None:
            self.write(stun.channel_data(self.channel, data, stream=self.stream))
        else:
            self.write(stun.encode(stun.SEND, stun.INDICATION,
                                   [(stun.ATTR_PEER_ADDRESS, self.peer), (stun.ATTR_DATA, data)]))
        return True

    def channel_data(self, channel, payload):
        if channel == CHANNEL:
            self._arrived(payload)

    def indication(self, message):
        sender, payload = message.get(stun.ATTR_PEER_ADDRESS), message.get(stun.ATTR_DATA)
        if (message.method == stun.DATA and sender and payload is not None
                and stun.decode_address(sender, message.transaction) == self.peer):
            self._arrived(payload)

    def _arrived(self, payload):
        self.seen = asyncio.get_running_loop().time()
        self.deliver(payload)


class _Slot:
    """A place for one allocation. The link in it changes after a break."""

    def __init__(self, index):
        self.index, self.link, self.task = index, None, None
        self.flows, self.visited = [], []       # local QUIC sockets, addresses of the current attempt
        self.status, self.code, self.opened = 'connecting', None, None
        self.sent = self.received = self.restarts = 0
        self.nudge = asyncio.Event()

    def settle(self, code):
        """The outcome of the first attempt, for `start`."""
        if self.opened is not None and not self.opened.done():
            self.opened.set_result(code)


@dataclass(eq=False, slots=True)
class _Flow:
    address: tuple
    seen: float = 0.0
    slot: _Slot | None = None


class _Local(asyncio.DatagramProtocol):
    def __init__(self, relay):
        self.relay = relay

    def datagram_received(self, data, address):
        self.relay._outgoing(data, address)

    def error_received(self, _error):
        """The local client closed its socket. The next packet names the new one."""


class Relay:
    """A local UDP port that ends at the VPN server behind the TURN server.

        relay = Relay(Settings('turn.example.org', username='me', password='...'))
        node = await relay.attach(node)     # or: port = await relay.start(host, port)
        ...
        await relay.close()
    """

    def __init__(self, settings, *, timers=Timers()):
        self.settings, self.timers = settings, timers
        self._run, self._local, self._slots, self._peer = None, None, [], None
        self._flows, self._client, self._turn, self._mode = OrderedDict(), None, 0, 'packet'
        self._known, self._stale, self._dropped = [], False, 0

    async def start(self, peer_host, peer_port, local_port=0):
        """Connect and return the local UDP port. `auto` spreads single packets here."""
        return await self._start(peer_host, peer_port, local_port, self.settings.spread)

    async def attach(self, node, local_port=0):
        """Start for a node and return its copy that goes through this relay."""
        host, port = endpoint(node)
        spread = self.settings.spread
        if spread == 'auto':
            spread = 'packet' if node.kind == 'wireguard' else 'flow'
        wrapped = wrap(node, port)              # a node that cannot be wrapped starts nothing
        return wrapped.replace(port=await self._start(host, port, local_port, spread))

    async def _start(self, peer_host, peer_port, local_port, spread):
        if self._run is not None:
            raise UnblockError('relay_running')
        peer_host, peer_port = valid_host(peer_host), valid_port(peer_port)
        local_port = valid_port(local_port) if local_port else 0
        run = self._run = object()              # close() and a new start() may come during any wait
        self._mode = 'flow' if spread == 'flow' else 'packet'
        self._dropped, self._turn = 0, 0
        try:
            peer = (await _resolve(peer_host, peer_port, 'peer_dns_failed'))[0]
            if self._run is not run:
                raise UnblockError('relay_closed')
            local = await self._listen(local_port)
            if self._run is not run:
                local.close()
                raise UnblockError('relay_closed')
            self._peer, self._local = peer, local
            self._slots = [_Slot(index) for index in range(self.settings.streams)]
            first = self._slots[0]
            first.opened = asyncio.get_running_loop().create_future()
            first.task = asyncio.create_task(self._supervise(first))
            # One allocation proves the account before the others are requested.
            await asyncio.wait({first.opened, first.task}, return_when=asyncio.FIRST_COMPLETED)
            if self._local is not local or first.opened.cancelled():
                raise UnblockError('relay_closed')
            if not first.opened.done():
                first.task.result()
            if first.opened.result() is not None:
                raise UnblockError(first.opened.result())
            for slot in self._slots[1:]:
                slot.task = asyncio.create_task(self._supervise(slot))
            return self._port()
        except BaseException:
            if self._run is run:
                await self.close()
            raise

    async def _listen(self, port):
        plain = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            plain.setblocking(False)
            _enlarge(plain)
            plain.bind(('127.0.0.1', port))
            transport, _ = await asyncio.get_running_loop().create_datagram_endpoint(
                lambda: _Local(self), sock=plain)
            return transport
        except OSError:
            plain.close()
            raise UnblockError('port_busy') from None
        except BaseException:
            plain.close()
            raise

    def _port(self):
        return self._local.get_extra_info('sockname')[1] if self._local else None

    async def close(self):
        """Stop, delete the allocations on the server and free the local port."""
        run, slots, self._slots = self._run, self._slots, []
        local, self._local = self._local, None
        if local is not None:
            local.close()
        for slot in slots:
            if slot.opened is not None and not slot.opened.done():
                slot.opened.cancel()
            if slot.task is not None:
                slot.task.cancel()
        try:
            await asyncio.gather(*(slot.task for slot in slots if slot.task), return_exceptions=True)
        finally:
            if self._run is run:                # another close() may have finished and start() followed
                self._flows.clear()
                self._client = self._run = None
        await asyncio.sleep(0)          # transports close their sockets in the next loop step

    def check(self):
        """The computer woke up or changed networks: test every allocation now."""
        for slot in self._slots:
            slot.nudge.set()
            if slot.link is not None:
                slot.link.check()

    def state(self):
        """Counters and closed codes. No account and no address of the user."""
        connected = sum(slot.link is not None for slot in self._slots)
        running = self._run is not None
        code = ('stopped' if not running else 'connected' if connected and connected == len(self._slots)
                else 'degraded' if connected
                else next((slot.code for slot in self._slots if slot.code), 'connecting'))
        # What a tunnel on this computer must leave alone: every address that may be tried and redirects in use.
        bypass = dict.fromkeys([address[0] for address in self._known[:_CANDIDATES]]
                               + [address[0] for slot in self._slots for address in slot.visited])
        return dict(running=running, code=code, local_port=self._port(),
                    server=self.settings.public(), peer=_label(self._peer) if running and self._peer else None,
                    spread=self._mode, connected=connected, dropped=self._dropped, bypass=list(bypass),
                    streams=[dict(status=slot.status, code=slot.code, sent=slot.sent, received=slot.received,
                                  restarts=slot.restarts, relayed=_label(slot.link.relayed) if slot.link else None)
                             for slot in self._slots])

    # Allocations

    async def _supervise(self, slot):
        """One allocation for as long as the relay runs, with pauses that match the reason."""
        loop, pause = asyncio.get_running_loop(), self.timers.backoff[0]
        while True:
            link, wait = None, 0.0
            try:
                slot.status = 'connecting'
                link = await self._open(slot)
                born = loop.time()
                slot.link, slot.status, slot.code = link, 'connected', None
                slot.settle(None)
                await self._hold(link, slot)
            except UnblockError as error:
                slot.code, slot.status = error.code, 'waiting'
                slot.nudge.clear()          # check() from here on, even while the old link closes, ends the pause
                if link is not None and loop.time() - born > self.timers.backoff[1]:
                    pause = self.timers.backoff[0]
                wait = pause * random.uniform(0.8, 1.2)
                if link is None:            # nothing has worked with this account yet: do not insist
                    wait = (self.timers.busy if error.code in _BUSY
                            else self.timers.refused if error.code in _REFUSED else wait)
                pause = min(pause * 2, self.timers.backoff[1])
                slot.settle(error.code)
            finally:
                slot.link = None
                if link is not None:
                    await link.close()
            slot.restarts += 1
            if wait:
                await _pause(slot.nudge, wait)

    async def _hold(self, link, slot):
        """Until a failure, or until a REST account nears its end. The slots do not renew together."""
        left = None if link.renew_at is None else (link.renew_at - time.time()) * (0.9 - 0.03 * slot.index)
        try:
            async with asyncio.timeout(left):
                await link.maintain()
        except TimeoutError:
            return

    async def _open(self, slot):
        if not self._known or self._stale:
            try:
                self._known = await _resolve(self.settings.host, self.settings.port, 'turn_dns_failed')
            except UnblockError:
                if not self._known:
                    raise                   # otherwise the last good addresses are better than none
        failure = None
        for address in self._known[:_CANDIDATES]:
            try:
                link = await self._allocate(address, slot)
            except UnblockError as error:
                self._stale = True              # whatever went wrong, the name may have moved
                if error.code not in ('turn_unreachable', 'turn_lost'):
                    raise
                failure = error
                continue
            self._stale = False
            return link
        raise failure

    async def _allocate(self, address, slot):
        """Allocate at one address. Follows signed redirects and retries a taken client port."""
        slot.visited = visited = [address]
        name, refused = None, []
        try:
            while True:
                link = _Link(self.settings, address, self._peer, self.timers,
                             lambda payload: self._incoming(slot, payload), name)
                try:
                    async with asyncio.timeout(self.settings.timeout):
                        await link.open()
                    return link
                except TimeoutError:
                    refused.append(link)
                    raise UnblockError(link.silence()) from None
                except stun.Refusal as refusal:
                    refused.append(link)        # still open, so that the next socket gets another port
                    target = next((item for item in refusal.alternates
                                   if item not in visited and _may_redirect(address[0], *item)), None)
                    if target and len(visited) < _CANDIDATES:
                        visited.append(target)
                        address, name = target, valid_host(refusal.domain) if refusal.domain else name
                    elif refusal.status != 437 or len(refused) > 2:
                        raise UnblockError(refusal.code) from None
                except BaseException:
                    refused.append(link)
                    raise
        finally:
            await asyncio.gather(*(link.close() for link in refused))

    # Packets

    def _outgoing(self, data, address):
        slot = self._by_packet(address) if self._mode == 'packet' else self._by_flow(address)
        if slot is None or slot.link is None or not slot.link.send(data):
            self._dropped += 1
        else:
            slot.sent += len(data)

    def _incoming(self, slot, payload):
        clients = self._listeners(slot) if self._mode == 'flow' else [self._client] if self._client else []
        if not clients or self._local is None or self._local.get_write_buffer_size() > _BACKLOG:
            self._dropped += 1
            return
        slot.received += len(payload)
        for client in clients:
            self._local.sendto(payload, client)

    def _listeners(self, slot):
        """Every live socket of the allocation: a QUIC packet does not name its connection to us.

        QUIC ignores a packet that it cannot decrypt, so a copy for a neighbour does no harm.
        """
        if len(slot.flows) < 2:
            return [flow.address for flow in slot.flows]
        live = [flow.address for flow in slot.flows if self._live(flow)]
        return live or [max(slot.flows, key=lambda flow: flow.seen).address]

    def _live(self, flow):
        return asyncio.get_running_loop().time() - flow.seen <= self.timers.flow

    def _by_packet(self, address):
        """The connected allocation with the shortest queue, in turn when queues are equal."""
        self._client = address
        ready = [slot for slot in (*self._slots[self._turn:], *self._slots[:self._turn]) if slot.link is not None]
        if not ready:
            return None
        best = min(ready, key=lambda slot: slot.link.backlog())     # the first of equal ones
        self._turn = (best.index + 1) % len(self._slots)
        return best

    def _by_flow(self, address):
        """The allocation of this socket: at first the one with the fewest live sockets."""
        flow = self._flows.get(address)
        if flow is None:
            flow = self._flows[address] = _Flow(address)
            while len(self._flows) > _MAX_FLOWS:
                self._assign(self._flows.popitem(last=False)[1], None)
        flow.seen = asyncio.get_running_loop().time()
        self._flows.move_to_end(address)
        if flow.slot is None or flow.slot.link is None:
            ready = [slot for slot in self._slots if slot.link is not None]
            if ready:
                self._assign(flow, min(ready, key=lambda slot: sum(map(self._live, slot.flows))))
        return flow.slot

    @staticmethod
    def _assign(flow, slot):
        if flow.slot is not None:
            flow.slot.flows.remove(flow)
        flow.slot = slot
        if slot is not None:
            slot.flows.append(flow)


def _may_redirect(here, host, port):
    """Same family, and a server on the internet cannot point the client into a local network."""
    here, there = ipaddress.ip_address(here), ipaddress.ip_address(host)
    return port > 0 and there.version == here.version and (there.is_global or not here.is_global)


async def _pause(event, seconds):
    """Sleep that the event cuts short, also when it was set a moment before."""
    try:
        async with asyncio.timeout(seconds):    # wait_for() of Python 3.11 can swallow a cancellation
            await event.wait()
    except TimeoutError:
        pass
    event.clear()


def _enlarge(plain):
    for option in (socket.SO_RCVBUF, socket.SO_SNDBUF):
        try:
            plain.setsockopt(socket.SOL_SOCKET, option, _BUFFER)
        except OSError:
            pass


def _label(address):
    return f'[{address[0]}]:{address[1]}' if ':' in address[0] else f'{address[0]}:{address[1]}'


async def _resolve(name, port, code):
    """Addresses of a name, IPv4 first. A fake-ip answer of a running tunnel is not an address."""
    try:
        return [(str(ipaddress.ip_address(name)), port)]
    except ValueError:
        pass
    try:
        async with asyncio.timeout(10):
            rows = await asyncio.get_running_loop().getaddrinfo(name, port, type=socket.SOCK_DGRAM)
    except (OSError, UnicodeError):
        raise UnblockError(code) from None
    found = [host for host in dict.fromkeys(row[4][0] for row in rows)
             if not any(ipaddress.ip_address(host) in net for net in _FAKE_IP)]
    if not found:
        raise UnblockError(code)
    return [(host, port) for host in sorted(found, key=lambda host: ':' in host)]


def endpoint(node):
    """The UDP address of the VPN server as the TURN server must see it."""
    if node.kind not in KINDS or node.options.get('realm-opts'):    # a realm sends traffic past `server`
        raise UnblockError('turn_needs_udp_node')
    host = node.options.get('ip') if node.kind == 'tuic' else None      # Mihomo dials `ip` when it is set
    return host or node.server, node.port


def wrap(node, local_port):
    """A copy of the node that dials the relay on 127.0.0.1 and still names its own server in TLS."""
    if node.kind not in KINDS or node.options.get('realm-opts'):
        raise UnblockError('turn_needs_udp_node')
    changes = dict(server='127.0.0.1', port=valid_port(local_port), ip_version=None)
    if node.kind == 'wireguard':
        # A new allocation is a new address for the server. It learns it from the next packet.
        mtu = node.options.get('mtu')
        changes.update(mtu=min(mtu, _TUNNEL_MTU) if type(mtu) is int and mtu > 0 else _TUNNEL_MTU,
                       persistent_keepalive=node.options.get('persistent-keepalive') or 25)
    else:
        changes['sni'] = node.options.get('sni') or node.server
    if node.kind == 'hysteria2':
        changes.update(ports=None, hop_interval=None)       # the relay has one fixed port at the server
    if node.kind == 'tuic':
        changes['ip'] = None
    return node.replace(**changes)


_PRIVATE = ('0.0.0.0-0.255.255.255', '10.0.0.0-10.255.255.255', '100.64.0.0-100.127.255.255',
            '127.0.0.0-127.255.255.255', '169.254.0.0-169.254.255.255', '172.16.0.0-172.31.255.255',
            '192.0.0.0-192.0.0.255', '192.168.0.0-192.168.255.255', '198.18.0.0-198.19.255.255',
            '224.0.0.0-255.255.255.255', '::', '::1', '::ffff:0:0-::ffff:ffff:ffff', '64:ff9b::-64:ff9b::ffff:ffff',
            'fc00::-fdff:ffff:ffff:ffff:ffff:ffff:ffff:ffff', 'fe80::-febf:ffff:ffff:ffff:ffff:ffff:ffff:ffff')
_EVERYTHING = ('0.0.0.0-255.255.255.255', '::-ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff')


_COTURN = """\
# /etc/turnserver.conf
listening-port=3478
tls-listening-port=5349
min-port=49152
max-port=49407
realm={realm}

# Temporary accounts from one secret. Create it with: openssl rand -hex 32
use-auth-secret
static-auth-secret=REPLACE_WITH_YOUR_SECRET
stale-nonce=600

# Certificate for the tls transport. Without it only udp and tcp work.
cert=/etc/letsencrypt/live/{realm}/fullchain.pem
pkey=/etc/letsencrypt/live/{realm}/privkey.pem

# This server must not become a way into other networks.
no-tcp-relay
no-multicast-peers
{peers}

# Limits for one account and for the whole server.
user-quota={quota}
total-quota={total}
"""


def server_notes(peer=None, *, realm='turn.example.org', streams=MAX_STREAMS):
    """A coturn configuration to show to the owner of the server. Nothing is executed.

    `peer` is the address of the VPN server. With it the TURN server relays to
    that address only; without it private networks stay closed.
    """
    realm = valid_host(realm)
    if type(streams) is not int or not 1 <= streams <= MAX_STREAMS:
        raise UnblockError('invalid_streams')
    try:
        allowed = [f'allowed-peer-ip={ipaddress.ip_address(peer)}'] if peer is not None else []
    except ValueError:
        raise UnblockError('invalid_server') from None
    peers = [f'denied-peer-ip={item}' for item in (_EVERYTHING if allowed else _PRIVATE)] + allowed
    quota = 2 * streams         # a device that lost its network leaves allocations until they expire
    return dict(
        config=_COTURN.format(realm=realm, peers='\n'.join(peers), quota=quota, total=quota * 8),
        ports=[dict(protocol=protocol, port=port, purpose=purpose) for protocol, port, purpose in (
            ('udp', '3478', 'turn'), ('tcp', '3478', 'turn'), ('tcp', '5349', 'turn_tls'),
            ('udp', '49152-49407', 'relay'))],
        notes=['Open the listed ports in the firewall of the server and of the hosting provider.',
               'The UDP port of the VPN server must accept packets from the address of the TURN server.',
               'On one machine use its public address as the VPN server address: coturn refuses 127.0.0.1.',
               'Behind NAT add external-ip=PUBLIC/PRIVATE.',
               'coturn runs as its own user: let that user read the certificate and its key.',
               'Listening on 443 instead of 5349 passes more networks if that port is free.'])

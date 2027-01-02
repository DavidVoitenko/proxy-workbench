"""A way home without an open port on the router.

Many homes have no address of their own, because the provider keeps them behind one. A meeting point brings such a
home and a device together: both say where their routers let datagrams through, both send a few at the same moment,
and from then on they talk directly. It is the "realm" of Hysteria 2, which the pinned core knows
(https://v2.hysteria.network/docs/advanced/Realms/). Here are the choice of the meeting point, a look at whether this
network can do it at all, the listener of the core and the link for a device.

The meeting point learns the addresses of the home and of the device. It never carries or sees their traffic. The
public one belongs to the authors of Hysteria, who promise nothing. An own one works the same way.
"""
from __future__ import annotations

from contextlib import suppress
from dataclasses import dataclass, field, replace
import http.client
import json
import re
import secrets
import socket
import time
from urllib.parse import quote, urlsplit

from proxy_workbench.base import tls
from ..nodes.model import UnblockError, host as _host, port as _port
from ..nodes.public_nodes import public_host
from ..servers import portmap, server


PUBLIC = 'https://realm.hy2.io'
TOKEN = 'public'
#: Two of them, because only two answers show whether the router keeps one port for everybody. The core gives up when a
#: single one of the names cannot be resolved, so there are no more than needed.
STUN = 'stun.cloudflare.com:3478', 'stun.nextcloud.com:3478'
#: How a home is entered when nobody can open a port for it. Every code is a state of `look` too.
CLOSED = 'meeting_random', 'meeting_udp', 'meeting_silent', 'meeting_denied', 'meeting_full', 'meeting_taken'

_TIMEOUT = 8.0
_DEAF = 9.0                         # After ten seconds the meeting point answers without having heard from the home.
_TTL = 60.0                         # A home that has left without a word is forgotten after this time.
_PROOF = 25.0
_AGAIN = 3.0                        # A home whose address has just changed is away for a moment, until it has signed in again.
_STEP = 4                           # As in `expandSymmetricNATCandidates` of the core.
_NOWHERE = '127.0.0.1:9'            # A knock of our own needs an address. This one never leaves the computer.


def _new_name():
    """Nobody can guess it, and whoever knows it can ask for the address of the home. 128 bits, as in a key."""
    return 'h' + secrets.token_hex(16)


@dataclass(frozen=True)
class Point:
    """One meeting point and the name of this home there."""

    url: str = PUBLIC
    token: str = field(default=TOKEN, repr=False)
    name: str = field(default_factory=_new_name, repr=False)
    stun: tuple = STUN

    def __post_init__(self):
        parts = urlsplit(self.url)
        if (parts.scheme != 'https' or not parts.hostname or parts.path or parts.query or parts.fragment
                or parts.username is not None or not re.fullmatch(r'[!-~]{1,256}', self.token)
                or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{5,63}', self.name) or not self.stun):
            raise UnblockError('invalid_meeting')
        vars(self).update(stun=tuple(self.stun))

    @property
    def place(self):
        """Host and port of the meeting point."""
        parts = urlsplit(self.url)
        return parts.hostname, parts.port or 443

    @property
    def place_text(self):
        return self.url.removeprefix('https://')

    @property
    def own(self):
        return self.url != PUBLIC

    def options(self, **more):
        """`realm-opts` of the core, the same on both sides."""
        return {'enable': True, 'server-url': self.url, 'token': self.token, 'realm-id': self.name,
                'stun-servers': list(self.stun), **more}


def choose(address='', token='', before=None):
    """The point that a person has typed, or the public one. The same point keeps the name, so earlier codes stay good."""
    text = ''.join(str(address or '').split()).rstrip('/')
    token = str(token or '').strip()
    if not text:
        url, token = PUBLIC, TOKEN
    else:
        if text.startswith('realm://'):         # As the program of the meeting point writes it.
            login, _, text = text.removeprefix('realm://').rpartition('@')
            token = token or login
            text = text.partition('/')[0]
        elif '://' in text and not text.startswith('https://'):
            raise UnblockError('https_required')
        try:
            parts = urlsplit('//' + text.removeprefix('https://'))
            name, number = _host(parts.hostname or ''), parts.port
            if parts.path or parts.query or parts.fragment or parts.username is not None:
                raise ValueError
        except (ValueError, UnblockError):
            raise UnblockError('invalid_meeting') from None
        if not public_host(name):
            raise UnblockError('public_address_required')
        name = f'[{name}]' if ':' in name else name
        url = 'https://' + name + (f':{_port(number)}' if number not in (None, 443) else '')
        if before is not None and url == before.url:
            token = token or before.token
        if not token:
            raise UnblockError('meeting_denied')
    if before is not None and url == before.url:
        return replace(before, token=token)
    return Point(url, token)


def renamed(point):
    return replace(point, name=_new_name())


def load(path):
    """`(point, whether it is in use)`. A damaged file is an error, because its name stands in every code."""
    saved = portmap.load_private(path, None)
    if saved is None:
        return None, False
    if saved['schema'] != 1:
        raise ValueError
    return Point(saved['url'], saved['token'], saved['name'], tuple(saved['stun'])), saved['on'] is True


def save(path, point, on):
    portmap.save_private(path, dict(schema=1, on=on, url=point.url, token=point.token, name=point.name,
                                    stun=list(point.stun)))


# The core ---------------------------------------------------------------------

def _any_address():
    """One socket for both families, or IPv4 alone where this system has no other."""
    with suppress(OSError), socket.socket(socket.AF_INET6, socket.SOCK_DGRAM) as probe:
        probe.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        probe.bind(('::', 0))
        return '::'
    return '0.0.0.0'


def listen(document, point, port):
    """Leave one listener, which waits at the meeting point. No port is open to strangers, so there is no cover site."""
    listener = next(row for row in document['listeners'] if row['type'] == 'hysteria2')
    listener.pop('masquerade', None)
    # Without `proxy` the rules for guests would refuse what the core itself says to the meeting point.
    listener.update(listen=_any_address(), port=port, **{'realm-opts': point.options(proxy='DIRECT')})
    document['listeners'] = [listener]


def node(point, plan, ident):
    """The home for one device."""
    host, number = point.place
    found = next(item for item in server.client_nodes(replace(plan, hysteria_port=number), ident)
                 if item.kind == 'hysteria2')
    return found.replace(name='Home', server=host, port=number, realm_opts=point.options())


# What this network can do -------------------------------------------------------

def _endpoint(text):
    parts = urlsplit('//' + text)
    return parts.hostname, parts.port or 3478


def _seen(servers, family, *, timeout=2.0):
    """Where each server sees one and the same socket: {server: (address, port)}. Several tries, a datagram may get lost."""
    from ..ways import stun

    found, asked = {}, {}
    with suppress(OSError), socket.socket(family, socket.SOCK_DGRAM) as sock:
        places = {}
        for text in servers:
            with suppress(OSError, UnicodeError):
                places[text] = socket.getaddrinfo(*_endpoint(text), family, socket.SOCK_DGRAM)[0][4]
        end, pause = time.monotonic() + timeout, .25
        while len(found) < len(places) and (now := time.monotonic()) < end:
            for text, place in places.items():
                if text not in found:
                    request = stun.encode(stun.BINDING, stun.REQUEST)
                    asked[request[8:20]] = text
                    with suppress(OSError):
                        sock.sendto(request, place)
            until, pause = min(end, now + pause), pause * 2
            while len(found) < len(places) and (left := until - time.monotonic()) > 0:
                sock.settimeout(left)
                with suppress(TimeoutError, ConnectionError, stun.StunError):     # Windows tells of a closed port here.
                    message = stun.decode(sock.recv(1500))
                    value = message.get(stun.ATTR_MAPPED_ADDRESS)
                    if message.transaction in asked and value and (message.method, message.kind) == (
                            stun.BINDING, stun.SUCCESS):
                        found[asked[message.transaction]] = stun.decode_address(value, message.transaction)[:2]
    return found


@dataclass(frozen=True)
class Network:
    """What two STUN servers have seen. `random`: another port for every server, so nobody knows which one to try."""

    address: str | None = None
    address6: str | None = None
    random: bool = False

    @property
    def usable(self):
        """The address at which a device can be answered."""
        return self.address6 if self.random or self.address is None else self.address

    @property
    def refusal(self):
        if self.address is None and self.address6 is None:
            return 'meeting_udp'
        return None if self.usable else 'meeting_random'


def network(servers=STUN):
    """Ask from one socket. Changes nothing, but the servers learn the address of this network."""
    four = sorted(set(_seen(servers, socket.AF_INET).values()), key=lambda item: item[1])
    six = [address for address, _ in _seen(servers, socket.AF_INET6).values()
           if portmap.address_kind(address) == 'public'] if portmap.ipv6_address() else []
    # Ports in a row can be guessed, and the core does so.
    random = len({address for address, _ in four}) > 1 or any(
        after - before > _STEP for (_, before), (_, after) in zip(four, four[1:]))
    return Network(four[0][0] if four else None, six[0] if six else None, random)


# The meeting point ----------------------------------------------------------------

def ask(point, method, path, body=None, *, token=None, timeout=_TIMEOUT):
    """Status and answer. Past every proxy of this computer: the core goes the same way."""
    host, number = point.place
    connection = http.client.HTTPSConnection(host, number, timeout=timeout, context=tls.default_context())
    try:
        connection.request(method, '/v1/' + quote(point.name, safe='') + path,
                           None if body is None else json.dumps(body).encode(), {
                               'Authorization': 'Bearer ' + (token or point.token), 'User-Agent': 'proxy-workbench',
                               **({} if body is None else {'Content-Type': 'application/json'})})
        reply = connection.getresponse()
        raw = reply.read(64 * 1024)
        with suppress(ValueError):
            answer = json.loads(raw)
            if type(answer) is dict:
                return reply.status, answer
        return reply.status, {}
    except (OSError, http.client.HTTPException, ValueError):
        raise UnblockError('meeting_silent') from None
    finally:
        connection.close()


def _refused(status, answer):
    """The code for an answer that is no answer to our question."""
    if status in (401, 403) and answer.get('error') == 'invalid_token':
        return 'meeting_denied'
    if status == 429 and answer.get('error') in ('ip_limit_reached', 'realm_limit_reached'):
        return 'meeting_full'
    return 'meeting_silent'


def try_name(point, addresses):
    """Register for a moment, because the core cannot say why it was refused. False: the name is still in use."""
    status, answer = ask(point, 'POST', '', dict(addresses=addresses))
    session = answer.get('session_id')
    if status == 200 and type(session) is str:
        with suppress(UnblockError):
            ask(point, 'DELETE', '', token=session)
        return True
    if status == 409:
        return False
    raise UnblockError(_refused(status, answer))


def knock(point):
    """Ask for the home as a device does: 'here', 'deaf' when it does not answer any more, or 'gone'."""
    return _call(point)[0]


def _call(point):
    """The same, and the addresses at which the home is."""
    begun = time.monotonic()
    status, answer = ask(point, 'POST', '/connect', dict(
        addresses=[_NOWHERE], nonce=secrets.token_hex(16), obfs=secrets.token_hex(32)), timeout=_TIMEOUT + _DEAF)
    if status == 200:
        places = answer.get('addresses')
        return 'here' if time.monotonic() - begun < _DEAF else 'deaf', [
            text.rpartition(':')[0].strip('[]') for text in (places if type(places) is list else ()) if type(text) is str]
    if status == 404 and answer.get('error') == 'realm_not_found':
        return 'gone', []
    if status == 503 and answer.get('error') == 'rate_limited':
        return 'here', []                       # Many devices at the same time.
    raise UnblockError(_refused(status, answer))


def _hindrance(point, found):
    """What `found` says against this network, or None. Where nothing at all answers there is no internet, and UDP is not to blame."""
    if found.refusal == 'meeting_udp':
        try:
            ask(replace(point, name=_new_name()), 'GET', '')        # Any answer will do.
        except UnblockError:
            return 'offline'
    return found.refusal


def look(point):
    """Whether a home in this network can be met, before anything is opened: 'ready', 'offline' or one of `CLOSED`."""
    found = network(point.stun)
    code = _hindrance(point, found)
    if code is None:
        try:
            knock(replace(point, name=_new_name()))     # A name that nobody has. "Not here" is the right answer.
        except UnblockError as exc:
            code = exc.code
    return dict(state=code or 'ready', host=point.place[0], own=point.own,
                only_ipv6=code is None and ':' in found.usable)


def met(node):
    """The meeting point of a saved home, None for every other server. One with TLS settings of its own is not ours."""
    realm = node.options.get('realm-opts') or {}
    if not realm.get('enable') or realm.keys() & {'sni', 'name-cert-verify', 'fingerprint', 'skip-cert-verify'}:
        return None
    with suppress(UnblockError):
        return Point(realm.get('server-url', ''), realm.get('token', ''), realm.get('realm-id', ''),
                     tuple(realm.get('stun-servers') or ()))


def why(node):
    """The other side: what a saved home that does not answer has to say. Asks the servers that its code names."""
    point = met(node)
    if point is None:
        raise UnblockError('unsupported_link')
    found = network(point.stun)
    code = _hindrance(point, found)
    if code in (None, 'meeting_random'):
        try:
            state, places = _call(point)
            if state == 'gone':
                time.sleep(_AGAIN)
                state, places = _call(point)
            if state != 'here':
                code = 'home_away'
            elif found.address in places and not (found.address6 and any(':' in place for place in places)):
                code = 'same_address'           # Behind the router of the home itself. Most of them let nobody out and in again.
        except UnblockError as exc:
            code = exc.code
    return dict(state=code or 'ready', host=point.place[0])


def shown(sharing):
    """For the state of the service: where a running home or a running share waits, None while it has a port."""
    if not sharing.meets:
        return None
    return dict(host=sharing.point.place[0], own=sharing.point.own, silent=getattr(sharing.ports, 'silent', False))


class Door(portmap.PortMap):
    """In the place of the router: no port is asked for, the home only waits at the meeting point."""

    def __init__(self, point, **more):
        super().__init__(**more)
        self.point, self.silent, self._bad, self._own_name = point, False, 0, True
        self.met = False                        # Whether the home was found there since the last `open`.

    @property
    def pace(self):
        """Seconds between two looks. The core notices most changes by itself and sooner."""
        return 120 if self.met and not self._bad else 15

    def _local(self):
        return portmap.local_address('192.0.2.1') or portmap.local_address('2001:4860:4860::8888')

    def _tunnelled(self):
        gateway = (portmap.default_gateways() if self.gateways is None else self.gateways).get(4)
        return bool(gateway) and portmap.tunnelled(portmap.local_address(gateway))

    def open(self, wanted):
        with self._lock:
            self._cancelled.clear()
            self.met = False
            if self._tunnelled():
                raise UnblockError('vpn_is_on')
            found = network(self.point.stun)
            if code := _hindrance(self.point, found):
                raise UnblockError(code)
            if self._cancelled.is_set():
                raise UnblockError('cancelled')
            address = found.usable
            shown = f'[{address}]:9' if ':' in address else f'{address}:9'
            self._own_name = try_name(self.point, [shown])
            self.silent, self._bad = False, 0
            self.mappings = [portmap.Mapping(protocol, inside, inside, address, 'direct', confirmed=False,
                                             handle=dict(local=self._local()))
                             for protocol, inside, _ in wanted]
            return portmap.Opened(address, tuple(self.mappings))

    def prove(self):
        """Wait until the core has taken its place there. A name that is still in use may be ours, from before a crash."""
        end = time.monotonic() + _PROOF + (0 if self._own_name else _TTL)
        while True:
            if self._cancelled.is_set():
                raise UnblockError('cancelled')
            code = 'core_timeout' if self._own_name else 'meeting_taken'
            try:
                if knock(self.point) == 'here':
                    self.met = True
                    return
            except UnblockError as exc:
                code = exc.code
            if time.monotonic() >= end:
                raise UnblockError(code)
            self._cancelled.wait(1)

    def moved(self):
        """Whether to begin again. Devices that are in talk to the home directly, so a silent meeting point ends nothing."""
        if not self.mappings:
            return True
        rule, local = self.mappings[0], self._local()
        if local is None or self._tunnelled():
            return False                        # Offline, or behind a VPN: there is nothing better to open yet.
        if local != rule.handle['local']:
            return True
        # The provider may show another address every time, so only the answer of the home itself counts.
        try:
            state = knock(self.point)
        except UnblockError:
            self.silent = True                  # The core asks again by itself.
            return False
        self.silent, self._bad = False, 0 if state == 'here' else self._bad + 1
        self.met = self.met or state == 'here'
        return self._bad >= 2

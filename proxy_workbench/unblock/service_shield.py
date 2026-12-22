"""How much one stranger may learn: one server, two servers of different owners, or Tor.

With two servers the first one knows the address of the person and not the sites, the second one knows the sites and
not the person. That is true only while three things are: the two have different owners, nothing on this computer
speaks to the second one directly, not even a test, and nothing falls back to one server in silence.

The second one also needs an encryption of its own that the first one cannot open: through a plain proxy, or one whose
certificate nobody checks, the first server would read the names of the sites. The passwords of public servers are
published, so for them only a key or a checked certificate of the server itself counts.

So the search asks a possible second server only through a first one. A pair counts when every needed site opens
through both, the sites see another address than the first server has, and both countries are measured. Signs that two
servers belong together: an address, its network and its company, a name, an account, the list that published them.
What they do not share says little: two servers of one owner in two companies cannot be told from those of two owners.
Somebody who watches both of them can still compare the times of the traffic.

Points of contact: `profile.Options.pairs` builds the configuration, `service_auto` has the way `double` of this
module and no other one while two servers are chosen, `service_connection` keeps the pairs of a session.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
from dataclasses import dataclass
from functools import lru_cache
import hashlib
import hmac
import ipaddress
import re
import secrets
import threading
import time
from urllib.parse import urlsplit

from .. import pace
from . import cdn, controller, service_countries, service_sites
from .model import SECRETS, UnblockError
from .profile import carries_udp, encrypted, is_local, needs_udp
from .service_jobs import action, blocking, job


LEVELS = ('one', 'two', 'tor')
#: Pairs in one session: the one in use and those that take over.
PAIRS = 4
#: Seconds for the first servers and for everything, and the first servers that are enough.
FIRST, WHOLE, FIRSTS = 20.0, 80.0, 8
#: Second servers that are tried at once, and in one search.
PART, MOST = 48, 480
#: Seconds until spare pairs are looked for again, and how long a pair stays away that the person did not want.
REFILL, AWAY = 300.0, 1800.0
#: Seconds after a start until the spare pairs must have answered.
SETTLED = 30.0
#: Nothing of the chosen level works now, which another network or another minute can change.
LATER = ('no_pair', 'no_first_server', 'tor_failed', 'tor_bootstrap_timeout')
#: What the person can do something about. Every other trouble of a search is "nothing of that level now", with its reason.
_TOLD = (*LATER, 'public_nodes_need_consent', 'own_not_encrypted', 'second_server_seen', 'tor_missing')
#: A busy computer did not start the core in time, or its port is not free yet. That says nothing about the servers.
_SLOW = ('core_timeout', 'listener_unverified', 'core_start_failed', 'controller_unavailable', 'port_unavailable')
_TAG = re.compile(r'(?:@|t\.me/)([A-Za-z0-9_]{4,32})')
_SHARED = frozenset({'com', 'net', 'org', 'co', 'gov', 'edu', 'ac'})      # The part of a country before a name: co.uk.


# Who may belong together -------------------------------------------------------

def literal(text):
    """The address that a text names itself, or None for a name."""
    with suppress(ValueError):
        found = ipaddress.ip_address(text)
        return getattr(found, 'ipv4_mapped', None) or found
    return None


@lru_cache(maxsize=1)
def _companies():
    return [(name, ipaddress.ip_network(text)) for name, ranges in cdn.BUILTIN.items() for text in ranges.networks]


def _company(address):
    return next((name for name, network in _companies() if network.version == address.version and address in network), None)


def _wide(address):
    return str(ipaddress.ip_network((address, 16 if address.version == 4 else 32), strict=False))


def of_address(text, asn=None):
    """What an address tells about its owner."""
    if (address := literal(text)) is None:
        return frozenset()
    marks = {('address', str(address)), ('network', _wide(address))}
    if company := _company(address):
        marks.add(('company', company))
    number = asn and (asn.lookup(str(address)) or {}).get('asn')
    if number:
        marks.add(('provider', number))
    return frozenset(marks)


def _domain(name):
    parts = name.rstrip('.').lower().split('.')
    return '.'.join(parts[-3:] if len(parts) > 2 and parts[-2] in _SHARED else parts[-2:])


def signs(node, asn=None):
    """Everything that two servers of one owner would have in common. A shared sign keeps them out of one pair."""
    options, marks = node.options, set()
    download = (options.get('xhttp-opts') or {}).get('download-settings') or {}
    headers = {**((options.get('ws-opts') or {}).get('headers') or {})}
    for host in (node.server, download.get('server')):
        if host:
            marks |= of_address(host, asn) or {('name', _domain(host))}
    for name in (node.sni, headers.get('Host'), headers.get('host')):
        if type(name) is str and name:
            marks.add(('name', _domain(name)) if literal(name) is None else ('address', name))
    marks |= {('account', value) for key, value in options.items() if key in SECRETS and type(value) is str and value not in ('', 'none')}
    if key := (options.get('reality-opts') or {}).get('public-key'):
        marks.add(('account', key))
    marks |= {('list', tag.lower()) for tag in _TAG.findall(node.name)}
    return frozenset(marks)


def carried(first, second):
    """Whether the second server can be reached through the first. A stranger's word about UDP is not enough, and for UDP
    the core looks up a name itself.
    """
    return not needs_udp(second) or (first.source == 'personal' and carries_udp(first) and literal(second.server) is not None)


#: Two servers in one company are common, and in different pairs that says nothing about their owners.
_OWNERS = frozenset({'address', 'network', 'name', 'account', 'list'})


def owners(marks):
    return {mark for mark in marks if mark[0] in _OWNERS}


def mixed(pairs, asn=None):
    """Whether somebody has a first server in one of these pairs and a second one in another."""
    firsts, seconds = set(), set()
    for pair in pairs:
        firsts |= owners(signs(pair.first.node, asn) | of_address(pair.first.address, asn))
        seconds |= owners(signs(pair.second.node, asn) | of_address(pair.second.address, asn))
    return bool(firsts & seconds)


# The search ----------------------------------------------------------------------

@dataclass(frozen=True)
class Seen:
    """One server as it was measured, a second one through its first."""

    node: object
    delay: int | None = None
    code: str | None = None
    address: str | None = None          # What sites see behind it. Private, never shown.
    country: str | None = None
    sites: tuple = ()

    @property
    def ok(self):
        return self.code is None


class _Look(controller._Scan):
    """Temporary cores. With `via` (key of a second server -> its first one) nothing here speaks to it directly."""

    def __init__(self, cores, *, via, sites, network, address, judge, seconds=None, **options):
        super().__init__(cores, **options)
        self.seconds, self.began = seconds, None
        self.via, self.sites, self.network, self.address, self.judge = via, sites, network, address, judge

    def stopped(self):
        # A busy computer needs many seconds to start a core. They do not count against the servers.
        return super().stopped() or bool(self.seconds and self.began and time.monotonic() > self.began + self.seconds)

    def _proxies(self, users, nodes):
        rows = super()._proxies(users, nodes)
        firsts = {}
        for row, node in zip(rows, nodes):
            if (first := self.via.get(node.key)) is not None:
                row['dialer-proxy'] = firsts.setdefault(first.key, (f'first{len(firsts)}', first))[0]
        # Behind the others: the core names a node it refuses by its place in this list.
        return rows + [controller.with_own_dns(first.outbound(name)) for name, first in firsts.values()]

    def _run(self, core, nodes):
        password = secrets.token_urlsafe(24)
        named = self._load(core, nodes, password)
        port = controller._free_port()
        core.listen(port)
        self.began = self.began or time.monotonic()
        expected = controller.expected_status(self.url)

        def work(user):
            node = named[user]
            try:
                delay = core.controller.delay(user, self.url, self.timeout, expected)
            except UnblockError as exc:
                if exc.code == 'controller_unavailable' and not self.stopped():
                    raise
                return Seen(node, code='timeout' if exc.code == 'timeout' else 'unknown')
            return self._open(user, node, delay, port, password)

        def paced(user):
            first = self.via.get(named[user].key) or named[user]
            return pace.through_core(lambda: work(user), first.server, controller._how, self.stopped)
        controller.measure(list(named), paced, parallel=self.parallel, stopped=self.stopped, found=self.found)

    def _open(self, user, node, delay, port, password):
        async def ask():
            opened = await service_sites.visits(self.network(port, (user, password)), list(self.sites), self.timeout
                                                ) if self.sites else {}
            code = next((code for code in opened.values() if code), None)
            if code is not None:
                return Seen(node, delay, code)
            found = await self.address(f'http://{user}:{password}@{controller.LOOPBACK}:{port}')
            if found is None:                   # Without it nobody knows where the way comes out.
                return Seen(node, delay, 'address_unknown')
            return Seen(node, delay, None, str(found), found.country, tuple(opened))
        seen = asyncio.run(ask())
        return seen if not seen.ok else Seen(node, delay, self.judge(seen), seen.address, seen.country, seen.sites)


@dataclass(frozen=True)
class Pair:
    first: Seen
    second: Seen

    @property
    def ident(self):
        return f'{self.first.node.key[:16]}:{self.second.node.key[:16]}'

    def public(self):
        """For the page: the measured countries, and whose servers these are. No address and no name of a stranger."""
        return dict(id=self.ident, latency_ms=self.second.delay, **{
            name: dict(country=seen.country, own=seen.node.source == 'personal',
                       name=seen.node.name if seen.node.source == 'personal' else None)
            for name, seen in (('entry', self.first), ('exit', self.second))})


class Search:
    """One search for pairs. Blocks: it belongs into a thread."""

    def __init__(self, shield, settings, *, dns, stopped, address, own_address):
        self.shield, self.service, self.settings = shield, shield._service, settings
        self.dns, self.stopped, self.address, self.own_address = dns, stopped, address, own_address
        self.asn = shield.asn()
        self._signs, self._places = {}, {}

    def signs(self, node):
        if node.key not in self._signs:
            self._signs[node.key] = signs(node, self.asn)
        return self._signs[node.key]

    def place(self, node):
        """The country as it is known before a measurement, or None."""
        if node.key not in self._places:
            self._places[node.key] = service_countries.of(self.service, node)
        return self._places[node.key]

    def strangers(self, first, second):
        """Whether two servers can be a pair: different owners and countries, as far as anybody can tell."""
        return (carried(first.node, second) and not self.signs(first.node) & self.signs(second)
                and not of_address(first.address, self.asn) & self.signs(second)
                and first.country != self.place(second))

    def run(self, firsts, seconds, want=PAIRS):
        """Pairs that open everything, the fastest first. `seconds` are asked only through `firsts`."""
        service, end = self.service, time.monotonic() + WHOLE
        url = service.extra.get('test_url') or controller.TEST_URL
        options = dict(url=url, dns=self.dns, network=service.sites.network, address=self.address)

        def late(until):
            return lambda: self.stopped() or time.monotonic() > until
        with controller.Cores(service.data) as cores:
            self.shield.tell('first', 0, len(firsts))
            look = _Look(cores, via={}, sites=(), judge=self._first, timeout=5.0, want=FIRSTS, parallel=32,
                         seconds=FIRST, cancelled=late(end), on_result=self.shield.step, **options)
            for start in range(0, len(firsts), PART):
                if look.stopped():
                    break
                look.run(firsts[start:start + PART])
            ready = sorted((row for row in look.results.values() if row.ok), key=lambda row: row.delay)
            if not ready:
                raise UnblockError('cancelled' if self.stopped() else 'no_first_server')
            # All of these have seen the address now, so none of their owners gets a second server in any pair.
            taken = {mark for row in ready for mark in owners(self.signs(row.node) | of_address(row.address, self.asn))}
            seconds = [node for node in seconds if not taken & self.signs(node)]
            self.shield.tell('second', 0, len(seconds))
            found, rest = {}, seconds
            while rest and len(found) < want and not late(end)():
                part, via, load = [], {}, dict.fromkeys((row.node.key for row in ready), 0)
                later = []
                for node in rest:
                    fitting = [row for row in ready if self.strangers(row, node)] if len(part) < PART else ()
                    if len(part) == PART:
                        later.append(node)
                    elif fitting:
                        # Quick ones carry more, and none carries all: when it ends, not every pair may end with it.
                        first = min(fitting, key=lambda row: (load[row.node.key], row.delay))
                        load[first.node.key] += 1
                        via[node.key] = first
                        part.append(node)
                rest = later
                if not part:
                    break
                look = _Look(cores, via={key: row.node for key, row in via.items()}, sites=self.service.sites.ours(self.settings),
                             judge=lambda row: self._second(via[row.node.key], row), timeout=8.0,
                             want=want - len(found), parallel=24, cancelled=late(end), on_result=self.shield.step, **options)
                look.run(part)
                for key, row in look.results.items():
                    if row.ok and not owners(of_address(row.address, self.asn)) & taken:
                        found[key] = Pair(via[key], row)
        if self.stopped():
            raise UnblockError('cancelled')
        if not found:
            raise UnblockError('no_pair')
        return sorted(found.values(), key=lambda pair: pair.second.delay)

    def _first(self, seen):
        wanted = self.settings['entry_country']
        if seen.country is None:
            return 'address_unknown'
        return 'other_country' if seen.country == self.settings['country'] or wanted not in ('', seen.country) else None

    def _second(self, first, seen):
        """Why a measured pair is none, or None: what counts is what the sites see."""
        if seen.address in (first.address, first.node.server, self.own_address):
            return 'address_visible' if seen.address == self.own_address else 'one_owner'
        if of_address(seen.address, self.asn) & (of_address(first.address, self.asn) | self.signs(first.node)):
            return 'one_owner'
        if None in (seen.country, first.country) or seen.country == first.country or (
                self.settings['country'] and seen.country != self.settings['country']):
            return 'other_country'
        return None


# What the service keeps -----------------------------------------------------------

class Shield:
    """The chosen level, and the pairs of the running connection."""

    def __init__(self, service):
        self._service, self._lock = service, threading.Lock()
        self._pairs, self._asn = {}, ()
        self.stage, self.done, self.total = None, 0, 0
        self._away = {}                         # Key of a second server the person did not want -> until when.

    def asn(self):
        """The offline list of providers, when it is on this computer."""
        from .. import geoip
        if self._asn == ():
            self._asn = geoip.AsnDB.load_optional(geoip.asn_path(self._service.data))
        return self._asn

    # Progress, for the page

    def tell(self, stage, done=0, total=0):
        self.stage, self.done, self.total = stage, done, total

    def step(self, _row):
        self.done += 1

    # The pairs

    def keep(self, pairs):
        with self._lock:
            self._pairs.update((pair.ident, pair) for pair in pairs)
            used = {*(self._service.connection.settings.get('pairs') or ())}
            for ident in [ident for ident in self._pairs if ident not in used][:-40]:
                del self._pairs[ident]

    def pair(self, ident):
        with self._lock:
            return self._pairs.get(ident)

    def nodes(self, idents=None):
        """The servers of these pairs, or of all that are known."""
        with self._lock:
            pairs = list(self._pairs.values()) if idents is None else [self._pairs.get(ident) for ident in idents]
        if None in pairs:
            raise UnblockError('no_pair')
        return list({node.key: node for pair in pairs for node in (pair.first.node, pair.second.node)}.values())

    def unseen(self, nodes):
        """The servers of these that may be spoken to directly now. The second ones of strangers in the pairs in use may
        not: a test from here, or a phone at the same address, would show them who comes through the first ones.
        """
        connection, seconds = self._service.connection, set()
        for ident in connection.settings.get('pairs') or () if connection.session is not None else ():
            if (pair := self.pair(ident)) is not None and pair.second.node.source != 'personal':
                seconds |= signs(pair.second.node) | of_address(pair.second.address)
        seconds = {mark for mark in seconds if mark[0] in ('address', 'account')}
        return [node for node in nodes if not signs(node) & seconds] if seconds else list(nodes)

    def current(self):
        """The pair that carries the traffic now, or None."""
        connection = self._service.connection
        session, pairs = connection.session, connection.settings.get('pairs') or ()
        now = session.state()['current'] if session is not None and pairs else None
        return next((self.pair(ident) for ident in pairs if now and ident.endswith(':' + now['id'])), None)

    def ready(self):
        """The pairs of the session whose second server answered at its last test, without the present one."""
        connection = self._service.connection
        good = {ident for ident, row in connection.health().items() if row['code'] is None}
        now = self.current()
        return [ident for ident in connection.settings.get('pairs') or ()
                if ident.partition(':')[2] in good and (now is None or ident != now.ident)]

    def send_away(self, ident):
        self._away[ident.partition(':')[2]] = time.monotonic() + AWAY

    def away(self, node):
        return self._away.get(node.key[:16], 0) > time.monotonic()

    def separate(self):
        """What the list of connections of the core says about the second servers. Blocks.

        One to a second server has to be a connection of the core itself, carried by the first server of its pair. True
        when one is there and no other leads there, False when one goes another way, None when there is none to see.
        """
        connection = self._service.connection
        session, pairs = connection.session, [self.pair(ident) for ident in connection.settings.get('pairs') or ()]
        if session is None:
            return None
        names = {node.key: node.name for node in session.live()}
        ways = {(pair.second.node.server, str(pair.second.node.port)): names.get(pair.first.node.key)
                for pair in pairs if pair is not None}
        rows = [(inner, by, ways[host, port]) for inner, host, port, by in session.routes() if (host, port) in ways]
        if any(by != first for inner, by, first in rows if inner or by == 'DIRECT'):
            return False
        return any(inner for inner, _, _ in rows) or None

    # For the page

    def view(self):
        service = self._service
        options, connection = service.options(), service.connection
        view, settings, now = connection.view(), connection.settings, None
        pair = None
        if view['phase'] == 'connected' and view['way'] not in (None, 'without_server'):
            now = ('two' if settings.get('pairs') or settings['chain'] else
                   'tor' if (view['current'] or {}).get('tool') == 'tor' else 'one')
            pair = self.current() if settings.get('pairs') else None
        return dict(level=options['shield'], now=now, pair=pair and pair.public(),
                    spare=len(self.ready()) if pair else 0, stage=self.stage, done=self.done, total=self.total,
                    entry_country=options['entry_country'], own_place=options['own_place'],
                    own=len(own_servers(service)), tor=service.tor_available())


def own_servers(service):
    return service.usable(False, only='keys', country='')


def checked(before, changes):
    """The settings of this module as they came from a request. Raises for what cannot be."""
    if changes.get('shield', 'one') not in LEVELS or changes.get('own_place', '') not in ('', 'entry', 'exit'):
        raise UnblockError('invalid_request')
    if 'entry_country' in changes:
        changes = dict(changes, entry_country=service_countries.clean(changes['entry_country']))
    now = {**before, **changes}
    if now['entry_country'] and now['entry_country'] == now['country']:
        if 'entry_country' in changes:
            raise UnblockError('same_country')
        changes = dict(changes, entry_country='')       # The country of the exit was chosen later, so it counts.
    return changes


def kept(settings):
    """What a level needs from a connection. The person cannot lose it by another setting."""
    return settings if settings.get('shield', 'one') == 'one' else {**settings, 'hide_address': True, 'kill_switch': True}


# The way of the search ---------------------------------------------------------------

class Double:
    """The part of `service_auto.Auto` that finds a pair, proves it in use and keeps others ready."""

    _refill = 0.0

    @property
    def shielded(self):
        """Whether the search may not go on with one server."""
        return bool(self._settings) and self._settings.get('shield', 'one') != 'one'

    async def _step_double(self):
        service, settings, shield = self._service, self._settings, self._service.shield
        own = own_servers(service)
        if not self._consent and len(own) < 2:
            raise UnblockError('public_nodes_need_consent')
        if self._consent:
            self._prepare(['public'])
            lists = self._ready.get('public')
            if self._few() and lists is not None and not await self._first(lists):
                await self._packed()            # The lists are out of reach. What came with the application is left.
            if self._few():
                await self._wait('public', 30)
        await self._component()
        if (task := self._ready.get('direct')) is not None:
            with suppress(Exception):
                await asyncio.shield(task)
        generation, errors = self._generation, []
        for firsts, seconds in await blocking(self._roles, own):
            if not firsts or not seconds:
                continue
            search = Search(shield, settings, dns=await blocking(self._names, firsts + seconds),
                            stopped=lambda: generation != self._generation, address=self._see(),
                            own_address=str(self._direct[1]) if self._direct else None)
            try:
                pairs = await self._patiently(lambda: blocking(search.run, firsts, seconds))
            except UnblockError as exc:
                if exc.code not in ('no_pair', 'no_first_server'):
                    raise
                errors.append(exc)              # An own server did not help here, so two of strangers may.
                continue
            finally:
                shield.tell(None)
            shield.keep(pairs)
            return self._through(pairs)
        raise errors[-1] if errors else UnblockError('no_pair')

    async def _patiently(self, work):
        """The work, and once more when only this computer was too slow for it. There is no other way to go on with."""
        try:
            return await work()
        except UnblockError as exc:
            if not self.shielded or exc.code not in _SLOW:
                raise
        await asyncio.sleep(2)
        return await work()

    def _vainly(self, code):
        """Why a search at this level has found nothing: (code, reason)."""
        known = code if code in _TOLD else 'no_pair' if self._settings['shield'] == 'two' else 'tor_failed'
        return known, None if known == code else code

    def _few(self):
        return len(self._service.usable(True, only='public', country='')) < PART

    @staticmethod
    def _see():
        from . import service_auto
        return service_auto.exit_address

    def _through(self, pairs):
        return dict(only='double', pairs=[pair.ident for pair in pairs], strategy='fallback',
                    allow_public=any(node.source != 'personal' for pair in pairs
                                     for node in (pair.first.node, pair.second.node)))

    def _names(self, nodes):
        """How the names of first servers are found: over encrypted DNS, as in the connection itself."""
        from . import profile, runtime
        with suppress(UnblockError):
            options = self._service.connection.options({**self._settings, 'pairs': [], 'chain': []})
            return runtime.Session._resolver(profile.build(nodes[:1], options, mixed_port=1, control_port=2, secret='-'))
        return None

    def _roles(self, own):
        """(possible first servers, possible second ones), the best choice first. No server of a stranger has both roles."""
        service, settings, shield = self._service, self._settings, self._service.shield
        service_countries._database(service, True)
        checks = {entry.node.key: entry.check for entry, _ in service.entries()}
        wanted, near = settings['country'], settings['entry_country']

        def place(node):
            return service_countries.of(service, node)

        def order(node):
            check = checks.get(node.key)
            return (1, 0) if check is None else (0, check['delay'] or 0) if check['ok'] else (2, 0)
        strangers = [] if not self._consent else sorted((
            node for node in service.usable(True, only='public', country='')
            # A name would have to be asked for here. An address is known, and so is who else has it.
            if literal(node.server) is not None and not needs_udp(node)), key=order)
        behind = [node for node in strangers if encrypted(node, True)]
        seconds = [node for node in behind if place(node) == wanted] if wanted else []
        # Half of all networks is only ever asked to be a first server: it has seen the address, so it should not see the
        # sites on another day. In a chosen country there may be too few of the others.
        half = {node.key: self._second_half(node) for node in strangers}
        firsts = [node for node in strangers if not half[node.key] and place(node) != wanted]
        if wanted:
            seconds.sort(key=lambda node: not half[node.key])
        else:
            seconds = [node for node in behind if half[node.key]]
        if near:
            firsts = [node for node in firsts if place(node) == near]
            seconds = [node for node in seconds if place(node) != near]
        fresh = [node for node in seconds if not shield.away(node)]
        firsts, seconds = firsts[:5 * PART], (fresh or seconds)[:MOST]
        rows = []
        if own:
            here = [node for node in own if not wanted or place(node) in (wanted, None)]
            exits = [node for node in here if not is_local(node.server) and encrypted(node)]
            if settings['own_place'] == 'exit' and not exits:
                raise UnblockError('own_not_encrypted')
            entries = [node for node in own if not near or place(node) in (near, None)]
            as_first, as_second = (entries, seconds), (firsts, exits)
            rows = dict(entry=[as_first], exit=[as_second]).get(settings['own_place'], [as_first, as_second])
            # Two of them need no stranger. Each has its turn as the first one, for any may be down now. One that cannot
            # be the second begins.
            entries = sorted(entries, key=lambda node: (node in exits, order(node)))
            rows[:0] = [([node], rest) for node in entries[:3] if (rest := [other for other in exits if other.key != node.key])]
        return [*rows, (firsts, seconds)]

    def _second_half(self, node):
        salt = self._service.private.get('shield_salt')
        if not salt:
            salt = secrets.token_hex(16)
            self._service.private.set(shield_salt=salt)
        return bool(hmac.new(salt.encode(), _wide(literal(node.server)).encode(), hashlib.sha256).digest()[0] & 1)

    async def _proved(self):
        """Raises unless the running connection is what a pair promises. Asked in use, not in a test."""
        connection, shield = self._service.connection, self._service.shield
        if any((await self._service.sites.live(self._service.sites.ours(self._settings), connection.session.port)).values()):
            raise UnblockError('sites_not_open')
        hidden, pair = await self._measure(), shield.current()
        ident = self._exit[0]
        if hidden is False or self._address is None or pair is None:
            raise UnblockError('address_visible', ident)
        if str(self._address) in (pair.first.address, pair.first.node.server):
            raise UnblockError('address_visible', ident)
        if self._country in (None, pair.first.country):
            raise UnblockError('other_country', ident)
        apart = await self._separate()
        if not apart:
            raise UnblockError('no_working_node' if apart is None else 'second_server_seen', ident)

    async def _separate(self):
        """`Shield.separate` while a site is open through the pair, so that there is something to see."""
        shield, port = self._service.shield, self._service.connection.session.port
        url = urlsplit(self._service.extra.get('test_url') or controller.TEST_URL)
        target = f'{url.hostname}:{url.port or (443 if url.scheme == "https" else 80)}'
        writer = None
        try:
            async with asyncio.timeout(10):
                reader, writer = await asyncio.open_connection(controller.LOOPBACK, port)
                writer.write(f'CONNECT {target} HTTP/1.1\r\nHost: {target}\r\n\r\n'.encode())
                await writer.drain()
                await reader.readuntil(b'\r\n\r\n')
                while (found := await blocking(shield.separate)) is None:
                    await asyncio.sleep(.1)     # The core says yes to the program first and dials after that.
                return found
        except (OSError, EOFError, TimeoutError, asyncio.LimitOverrunError):
            return None
        finally:
            if writer is not None:
                writer.close()

    def _spare_wanted(self, now):
        """Whether the last pair is in use, so that others have to be found while it still works."""
        if self.way != 'double' or self._service.shield.ready():
            return False
        if not self._refill:                    # The others have not been asked yet when the first one has answered.
            self._refill = now + SETTLED
        if now < self._refill:
            return False
        self._refill = now + REFILL
        return True

    async def _more_pairs(self):
        """Other pairs beside the present one. It goes on, and only the list behind it becomes longer."""
        shield, connection = self._service.shield, self._service.connection
        now, before = shield.current(), connection.settings
        if now is None:
            return
        try:
            found = await self._step_double()
        except UnblockError:
            return
        finally:
            for task in self._ready.values():
                task.cancel()
            self._ready = {}
        others = [ident for ident in found['pairs'] if ident.partition(':')[2] != now.ident.partition(':')[2]
                  and not mixed([now, shield.pair(ident)], shield.asn())]
        if not others or connection.settings is not before or not connection.steady():
            return
        connection.begin({**before, 'pairs': [now.ident, *others][:PAIRS],
                          'allow_public': before['allow_public'] or found['allow_public']})

    async def other_pair(self):
        """The person wants other servers. A ready pair takes over at once, otherwise a search does."""
        shield, connection = self._service.shield, self._service.connection
        now, ready = shield.current(), shield.ready()
        if now is not None:
            shield.send_away(now.ident)
        if now is not None and ready:
            before = connection.settings
            connection.begin({**before, 'pairs': ready})
            while connection.starting or connection._turn.locked():
                await asyncio.sleep(.05)
            self._refill = 0.0
            try:
                if connection.code or connection.session is None:
                    raise UnblockError(connection.code or 'no_pair')
                return await self._proved()
            except UnblockError:
                connection.code = None
        way, held = self.way, connection.steady()
        try:
            await self._search('double')
        except BaseException:
            self.way = way if held else None    # Given up by the person, and the present pair goes on.
            raise
        if (code := self.code) is not None:
            if held and connection.steady():
                self.way, self.code, self._again, connection.code = way, None, 0.0, None
            raise UnblockError(code)


@job('shield.other', key='auto')
async def other(service, job):
    """"Another pair": two other servers, found and proved before the traffic goes there."""
    if service.auto.way != 'double':
        raise UnblockError('not_running')
    async with service.auto._gate:
        await service.auto.other_pair()
    return dict(way=service.auto.way)


@action('shield.places')
def places(service):
    """Countries for the two choices of a pair: how many servers are known in each, and how many can be the second one."""
    counts = {}
    service_countries._database(service, True)
    for node in service.usable(True, only='public', country=''):
        if literal(node.server) is not None and not needs_udp(node) and (code := service_countries.of(service, node)):
            count, behind = counts.get(code, (0, 0))
            counts[code] = count + 1, behind + encrypted(node, True)
    return dict(places=[dict(country=code, count=count, behind=behind)
                        for code, (count, behind) in sorted(counts.items(), key=lambda row: -row[1][0])])

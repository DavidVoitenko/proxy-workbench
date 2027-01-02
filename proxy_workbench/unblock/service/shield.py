"""How much one stranger may learn: one server, two servers of different owners, or Tor.

With two servers the first one knows the address of the person and not the sites, the second one knows the sites and
not the person. That is true only while three things are: the two have different owners, nothing on this computer
speaks to the second one directly, not even a test, and nothing falls back to one server in silence.

That holds across the days too. A server that has carried a connection alone has seen the address together with the
sites, so nothing of its owner becomes a second server later. One that was only asked in a test has seen the address
and no site: it is taken when hardly any others are left, and then the page says so. See `Met`.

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
import base64
from contextlib import suppress
from dataclasses import dataclass, replace
from functools import lru_cache, partial
import hashlib
import hmac
import ipaddress
import json
import re
import secrets
import threading
import time
from urllib.parse import urlsplit

from proxy_workbench.network import pace
from ..ways import cdn, warp
from ..connection import controller, pins
from . import countries as service_countries, rules as service_rules, sites as service_sites
from ..nodes.model import SECRETS, UnblockError
from ..nodes.profile import carries_udp, encrypted, is_local, needs_udp, proven
from .jobs import action, blocking, job


SEALED = 'sealed'
LEVELS = ('one', SEALED, 'two', 'tor')
#: Pairs in one session: the one in use and those that take over.
PAIRS = 4
#: Seconds for the first servers and for everything, and the first servers that are enough.
FIRST, WHOLE, FIRSTS = 20.0, 80.0, 8
#: Second servers that are tried at once, and in one search.
PART, MOST = 48, 480
#: Saved servers that are enough on each side of a border. With fewer the search waits for the lists.
SIDE = 12
#: Seconds until spare pairs are looked for again, and how long a pair stays away that the person did not want.
REFILL, AWAY = 300.0, 1800.0
#: Servers that were asked from here, the marks of those that carried a connection alone, and the days until they count no more.
ASKED, ALONE, DAYS = 6000, 1500, 30
#: Seconds until a site or an address that did not answer in use is asked once more.
ONCE_MORE = 1.0
#: Pauses before the questions whether the whole computer comes out at the second server.
CARD = 0, 1, 3
#: Seconds after a start until the spare pairs must have answered.
SETTLED = 30.0
#: Nothing of the chosen level works now, which another network or another minute can change.
LATER = ('no_pair', 'no_first_server', 'tor_failed', 'tor_bootstrap_timeout',
         'warp_no_endpoint', 'warp_unreachable', 'warp_unavailable')
#: What the person can do something about. Every other trouble of a search is "nothing of that level now", with its reason.
_TOLD = (*LATER, 'public_nodes_need_consent', 'own_not_encrypted', 'second_server_seen', 'tor_missing',
         'terms_required', 'warp_rejected', 'warp_rate_limited')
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
    # Behind Reality and ShadowTLS the name belongs to a cover site, which strangers choose alike. The phone leaves it out too.
    covered = options.get('reality-opts') or options.get('shadow-tls-opts') or options.get('plugin') == 'shadow-tls'
    for name in (None if covered else node.sni, headers.get('Host'), headers.get('host')):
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
    return quiet(second) and (not needs_udp(second) or (
        first.source == 'personal' and carries_udp(first) and literal(second.server) is not None))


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


def quiet(node):
    """Whether the core finds the way to this server without a question to anybody about its name.

    For ECH without its keys the core asks a DNS server from here, and that one learns who wants to go where.
    """
    download = (node.options.get('xhttp-opts') or {}).get('download-settings') or {}
    if node.source != 'personal' and literal(download.get('server') or node.server) is None:
        return False
    return not any((ech or {}).get('enable') and not ech.get('config')
                   for ech in (node.options.get('ech-opts'), download.get('ech-opts')))


class Met:
    """Which servers of strangers know the address of this person already. Only salted hashes, in a file of its own."""

    def __init__(self, path):
        from .service import Private
        self._file, self._lock, self._last = Private(path), threading.RLock(), None

    def _hash(self, mark):
        with self._lock:
            if not (salt := self._file.get('salt', '')):
                salt = secrets.token_hex(16)
                self._file.set(salt=salt)
        return hmac.new(salt.encode(), '\0'.join(map(str, mark)).encode(), hashlib.sha256).hexdigest()[:12]

    def ask(self, nodes):
        """These get a connection from this computer itself, as in every ordinary test. Blocks."""
        fresh = [self._hash(('server', node.server)) for node in nodes if node.source != 'personal']
        with self._lock, suppress(UnblockError):            # A full disk must not end a search.
            before = self._file.get('asked', [])
            if {*fresh} - {*before}:
                fresh = dict.fromkeys(fresh)
                self._file.set(asked=[*(item for item in before if item not in fresh), *fresh][-ASKED:])

    def carry(self, node, asn=None):
        """This one carries everything alone: it sees the address and the sites. Blocks."""
        with self._lock, suppress(UnblockError):
            now = int(time.time())
            if node.source == 'personal' or self._last and self._last[0] == node.key and 0 <= now - self._last[1] < 3600:
                return
            rows = {mark: at for mark, at in self._file.get('alone', {}).items() if now - at < DAYS * 86400}
            rows.update((self._hash(mark), now) for mark in owners(signs(node, asn)))
            self._file.set(alone=dict(sorted(rows.items(), key=lambda row: row[1])[-ALONE:]))
            self._last = node.key, now

    def split(self, nodes, marks):
        """(never spoken to from here, only asked in a test). Whoever has carried a connection alone is in neither."""
        with self._lock:
            asked, alone = {*self._file.get('asked', [])}, {*self._file.get('alone', {})}
        fresh, tested = [], []
        for node in nodes:
            if not alone or not alone & {self._hash(mark) for mark in owners(marks(node))}:
                (tested if self._hash(('server', node.server)) in asked else fresh).append(node)
        return fresh, tested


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
    warp: bool = False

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

    def _links(self, node):
        first = self.via.get(node.key)          # The name of a second one is never looked up from here, see `quiet`.
        return (node,) if first is None else (first,)

    def _run(self, core, nodes):
        password = secrets.token_urlsafe(24)
        named = self._load(core, nodes, password)
        port = controller._free_port()
        core.listen(port)
        self.began = self.began or time.monotonic()
        expected = controller.expected_status(self.url)

        def work(user):
            node = named[user]
            direct = self.via.get(node.key) or node
            self.spoken[direct.key] = direct    # It sees who asks now, whether it answers or not.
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
        controller.measure(list(named), paced, parallel=self.parallel, stopped=self.stopped, found=self.found,
                           serial_key=lambda user: controller._wg_key(named[user]))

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
            return Seen(node, delay, None, str(found), found.country, tuple(opened), getattr(found, 'warp', False))
        seen = asyncio.run(ask())
        return seen if not seen.ok else Seen(node, delay, self.judge(seen), seen.address, seen.country, seen.sites, seen.warp)


@dataclass(frozen=True)
class Pair:
    first: Seen
    second: Seen
    met: bool = False                   # The second one has seen the address before, in a test.

    @property
    def ident(self):
        return f'{self.first.node.key[:16]}:{self.second.node.key[:16]}'

    def public(self):
        """For the page: the measured countries, and whose servers these are. No address and no name of a stranger."""
        from .connection import is_warp
        return dict(id=self.ident, latency_ms=self.second.delay, met=self.met, **{
            name: dict(country=seen.country, own=seen.node.source == 'personal' and not is_warp(seen.node),
                       name=seen.node.name if seen.node.source == 'personal' and not is_warp(seen.node) else None,
                       **({'warp': True} if name == 'exit' and is_warp(seen.node) else {}))
            for name, seen in (('entry', self.first), ('exit', self.second))})


class Search:
    """One search for pairs. Blocks: it belongs into a thread."""

    def __init__(self, shield, settings, *, dns, stopped, address, own_address, met=False):
        self.shield, self.service, self.settings, self.met = shield, shield._service, settings, met
        self.dns, self.stopped, self.address, self.own_address = dns, stopped, address, own_address
        self.asn = shield.asn()
        self._signs, self._places = {}, {}

    def unwanted(self, country):
        """Whether the person wants no server there."""
        return service_rules.avoided(self.service, '', country, self.settings)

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
            try:
                for start in range(0, len(firsts), PART):
                    if look.stopped():
                        break
                    look.run(firsts[start:start + PART])
            finally:
                self.shield.met.ask(list(look.spoken.values()))
            ready = sorted((row for row in look.results.values() if row.ok), key=lambda row: row.delay)
            if not ready:
                raise UnblockError('cancelled' if self.stopped() else 'no_first_server')
            # All that were asked have seen the address now, also those that are too slow, in another country or silent.
            # So none of their owners gets a second server in any pair.
            taken = {mark for node in list(look.spoken.values()) if node.source != 'personal' for mark in owners(self.signs(node))}
            taken |= {mark for row in ready for mark in owners(self.signs(row.node) | of_address(row.address, self.asn))}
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
                        found[key] = Pair(via[key], row, self.met and row.node.source != 'personal')
        if self.stopped():
            raise UnblockError('cancelled')
        if not found:
            raise UnblockError('no_pair')
        return sorted(found.values(), key=lambda pair: pair.second.delay)

    def _first(self, seen):
        wanted = self.settings['entry_country']
        if seen.country is None:
            return 'address_unknown'
        return 'other_country' if seen.country == self.settings['country'] or wanted not in ('', seen.country) or (
            self.unwanted(seen.country)) else None

    def _second(self, first, seen):
        """Why a measured pair is none, or None: what counts is what the sites see."""
        if seen.address in (first.address, first.node.server, self.own_address):
            return 'address_visible' if seen.address == self.own_address else 'one_owner'
        if of_address(seen.address, self.asn) & (of_address(first.address, self.asn) | self.signs(first.node)):
            return 'one_owner'
        if None in (seen.country, first.country) or seen.country == first.country or self.unwanted(seen.country) or (
                self.settings['country'] and seen.country != self.settings['country']):
            return 'other_country'
        return None


def _rank_key(seen):
    return (seen.delay or 0) + (0 if proven(seen.node) else controller.UNVERIFIED_PENALTY_MS), not proven(seen.node), seen.delay or 0


def register_through_servers(service, cores, first_nodes, dns, stopped, *, remove_old=None, path=None):
    """Register (or replace) a WARP account strictly through `first_nodes` in a temporary core. Blocks.

    Never connects directly to Cloudflare.
    """
    # Every name of a server is looked up here first. A core of its own would follow it into the home network as well.
    known = {node.key for node in pins.look(list(first_nodes)[:24])}
    candidates = [node for node in first_nodes if node.key in known][:4]
    if not candidates:
        raise UnblockError('no_first_server')
    core = controller.Core(cores)
    target_path = service.folder / 'warp.json' if path is None else path
    try:
        password = secrets.token_urlsafe(24)
        users, rows = [], []
        for idx, node in enumerate(candidates):
            user = f'reg{idx}'
            users.append((user, node))
            rows.append(controller.with_own_dns(node.outbound(user)))
        auth = [f'{user}:{password}' for user, _ in users]
        rules = [f'IN-USER,{user},{user}' for user, _ in users] + ['MATCH,REJECT']
        config = dict(
            controller._idle(core.controller.port, core.secret),
            **{'mixed-port': 0, 'proxies': rows, 'authentication': auth, 'rules': rules, 'hosts': pins.table(candidates)},
        )
        if dns:
            config['dns'] = dns
        core.controller.load(json.dumps(config).encode('utf-8'))
        port = controller._free_port()
        core.listen(port)
        last_error = None
        for user, _node in users:
            if stopped():
                raise UnblockError('cancelled')
            proxy = f'http://{user}:{password}@{controller.LOOPBACK}:{port}'
            fetch = partial(warp.http_fetch, proxy=proxy, timeout=10.0)
            try:
                async def _do():
                    if remove_old is not None:
                        await warp.remove(remove_old, fetch=fetch)
                    account = await warp.register(fetch, accept_terms=True)
                    return replace(account, via_server=True)
                account = asyncio.run(_do())
                warp.save(account, target_path)
                return account
            except UnblockError as exc:
                last_error = exc
                if exc.code in ('terms_required', 'warp_rate_limited', 'warp_rejected'):
                    raise
        raise last_error or UnblockError('warp_unreachable')
    finally:
        core.close()


async def register_through_any(service, stopped, *, remove_old=None):
    """Find a working UDP-capable first server and register (or replace) WARP strictly through it."""
    from .connection import is_warp
    own = [node for node in own_servers(service) if carries_udp(node) and not is_warp(node)]
    consent = service.options()['allow_public']
    strangers = [] if not consent else [
        node for node in service_rules.allowed(service, service.usable(True, only='public', country=''), service.options())
        if carries_udp(node) and not is_warp(node) and literal(node.server) is not None
    ]
    pool = sorted(own, key=lambda n: (not proven(n),)) + sorted(strangers, key=lambda n: (not proven(n),))
    if not pool:
        raise UnblockError('public_nodes_need_consent' if not consent else 'no_first_server')
    if not service.core()['installed']:
        raise UnblockError('core_missing')
    def work():
        with controller.Cores(service.data) as cores:
            return register_through_servers(service, cores, pool, None, stopped, remove_old=remove_old)
    return await blocking(work)


class SealedSearch(Search):
    """Search for (UDP first server -> Cloudflare WARP) pairs.

    WARP exits near the first server (Anycast), so the two may share a country. The first server
    may never be in Cloudflare's ranges, and WARP must answer with `warp=on` and a different IP.
    """

    def _first(self, seen):
        wanted_entry = self.settings['entry_country']
        if seen.country is None:
            return 'address_unknown'
        if seen.address == self.own_address:
            return 'address_visible'
        if ('company', 'cloudflare') in of_address(seen.address, self.asn):
            return 'one_owner'
        if wanted_entry not in ('', seen.country) or self.unwanted(seen.country):
            return 'other_country'
        return None

    def _second(self, first, seen):
        if not seen.warp:
            return 'address_visible'
        if seen.address in (first.address, first.node.server, self.own_address):
            return 'address_visible' if seen.address == self.own_address else 'one_owner'
        if of_address(seen.address, self.asn) & (of_address(first.address, self.asn) | self.signs(first.node)):
            return 'one_owner'
        if seen.country is None or self.unwanted(seen.country) or (
                self.settings['country'] and seen.country != self.settings['country']):
            return 'other_country'
        return None

    def run(self, firsts, *, account=None, register_through=None, want=PAIRS):
        service, end = self.service, time.monotonic() + WHOLE
        url = service.extra.get('test_url') or controller.TEST_URL
        options = dict(url=url, dns=self.dns, network=service.sites.network)

        def late(until):
            return lambda: self.stopped() or time.monotonic() > until

        with controller.Cores(service.data) as cores:
            self.shield.tell('first', 0, len(firsts))
            look = _Look(cores, via={}, sites=(), judge=self._first, address=self.address,
                         timeout=5.0, want=FIRSTS, parallel=24, seconds=FIRST,
                         cancelled=late(end), on_result=self.shield.step, **options)
            try:
                for start in range(0, len(firsts), PART):
                    if look.stopped():
                        break
                    look.run(firsts[start:start + PART])
            finally:
                self.shield.met.ask(list(look.spoken.values()))
            ready = sorted((row for row in look.results.values() if row.ok), key=_rank_key)
            if not ready:
                raise UnblockError('cancelled' if self.stopped() else 'no_first_server')
            if account is None:
                if register_through is None:
                    raise UnblockError('terms_required')
                account = register_through(cores, ready)
            endpoints = [ep for ep in warp.candidates(account, limit=min(32, max(12, len(ready) * 4)), ipv6=False)
                         if literal(ep.host) is not None]
            if not endpoints:
                raise UnblockError('warp_no_endpoint')
            self.shield.tell('second', 0, len(ready))
            winner, failed_firsts = None, set()
            warp_address = partial(self.address, allow_warp=True)
            for port_offset in (0, 1):
                if winner is not None or late(end)():
                    break
                pending = [row for row in ready if row.node.key not in failed_firsts]
                if not pending:
                    break
                batch, via = [], {}
                for idx, first in enumerate(pending[:PART]):
                    base_ep = endpoints[idx % len(endpoints)]
                    alt_port = warp.PORTS[(port_offset + idx) % len(warp.PORTS)] if port_offset else base_ep.port
                    ep = warp.Endpoint(base_ep.host, alt_port)
                    # Make each (host, port) distinct across the batch so profile._paired accepts all pairs.
                    if any(item.server == ep.host and item.port == ep.port for item in batch):
                        continue
                    node = warp.sealed_node(account, ep, first.node, name=f'WARP {port_offset * PART + idx}')
                    via[node.key] = first
                    batch.append(node)
                if not batch:
                    continue
                look = _Look(
                    cores,
                    via={key: row.node for key, row in via.items()},
                    sites=self.service.sites.ours(self.settings),
                    address=warp_address,
                    judge=lambda row: self._second(via[row.node.key], row),
                    timeout=8.0,
                    want=1,
                    parallel=1,
                    cancelled=late(end),
                    on_result=self.shield.step,
                    **options,
                )
                look.run(batch)
                for key, row in look.results.items():
                    first_row = via[key]
                    if row.ok and winner is None:
                        winner = Pair(first_row, row, False)
                    elif not row.ok:
                        failed_firsts.add(first_row.node.key)
        if self.stopped():
            raise UnblockError('cancelled')
        if winner is None:
            raise UnblockError('no_pair')
        pairs = [winner]
        used_endpoints = {(winner.second.node.server, winner.second.node.port)}
        spares = [row for row in ready if row.node.key != winner.first.node.key and row.node.key not in failed_firsts]
        ep_pool = [warp.Endpoint(ep.host, p) for p in warp.PORTS for ep in endpoints]
        for idx, first_row in enumerate(spares):
            if len(pairs) >= want:
                break
            chosen_ep = next((ep for ep in ep_pool if (ep.host, ep.port) not in used_endpoints), None)
            if chosen_ep is None:
                break
            used_endpoints.add((chosen_ep.host, chosen_ep.port))
            spare_node = warp.sealed_node(account, chosen_ep, first_row.node, name=f'WARP spare {idx}')
            pairs.append(Pair(first_row, Seen(spare_node, code='not_checked'), False))
        return pairs


# What the service keeps -----------------------------------------------------------

class Shield:
    """The chosen level, and the pairs of the running connection."""

    def __init__(self, service):
        self._service, self._lock = service, threading.Lock()
        self._pairs, self._asn = {}, ()
        self.stage, self.done, self.total = None, 0, 0
        self._away = {}                         # Key of a second server the person did not want -> until when.
        self.met = Met(service.folder / 'met.json')
        self.proved = None                      # The pair that has kept its promises in use. Only that one is called so.
        self._epoch = 0
        self._warp_cache = (None, None)

    def _warp_accounts(self):
        paths = warp.account_paths(self._service.folder)
        stamps = []
        for path in paths:
            try:
                info = path.stat()
                stamps.append((path, info.st_mtime_ns, info.st_size))
            except OSError:
                stamps.append((path, None, None))
        stamp = tuple(stamps)
        if self._warp_cache[0] != stamp:
            try:
                accounts = warp.load_accounts(self._service.folder)
            except UnblockError:
                return ()                       # The password store is closed. The next look may find it open.
            self._warp_cache = stamp, tuple(account for _, account in accounts)
        return self._warp_cache[1]

    def _warp_account(self):
        accounts = self._warp_accounts()
        return accounts[0] if accounts else None

    def running_warp_key(self):
        """Private key of the currently running WARP/sealed tunnel, or None."""
        from .connection import is_warp
        connection = self._service.connection
        session = connection.session
        if session is None or connection.holding:
            return None
        state = session.state()
        if state.get('state') == 'off':
            return None
        if (pair := self.current()) is not None and is_warp(pair.second.node):
            return pair.second.node.options.get('private-key')
        if (cur := state.get('current')) is not None:
            with suppress(UnblockError):
                node = self._service.find(cur['id'])
                if is_warp(node):
                    return node.options.get('private-key')
        if connection.settings.get('only') == SEALED:
            for ident in connection.settings.get('pairs') or ():
                if (pair := self.pair(ident)) is not None and is_warp(pair.second.node):
                    return pair.second.node.options.get('private-key')
        return None

    def asn(self):
        """The offline list of providers, when it is on this computer."""
        from proxy_workbench.proxies.checks.geography import geoip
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
            if (pair := self.pair(ident)) is not None:
                seconds |= signs(pair.second.node) | of_address(pair.second.address)
        seconds = owners(seconds)
        return [node for node in nodes if not signs(node) & seconds] if seconds else list(nodes)

    def current(self):
        """The pair that carries the traffic now, or None."""
        connection = self._service.connection
        session, pairs = connection.session, connection.settings.get('pairs') or ()
        now = session.state()['current'] if session is not None and pairs else None
        return next((self.pair(ident) for ident in pairs if now and ident.endswith(':' + now['id'])), None)

    def carried(self, ident):
        """This server of a stranger carries a connection alone. Blocks."""
        with suppress(UnblockError):
            self.met.carry(self._service.find(ident), self.asn())

    def unproved(self):
        """Whether a pair carries the traffic that nobody has looked at in use: it has just taken over, or is back."""
        return (now := self.current()) is not None and self.proof(now) != self.proved

    def proven(self, node):
        """Whether this second server belongs to the pair that was proved in use, in this network."""
        proved = self.proved
        pair = self.pair(proved[0]) if proved is not None else None
        return pair is not None and pair.second.node.key == node.key and self.proof(pair) == proved

    def invalidate(self):
        """A restart or a network change also invalidates a measurement still in progress."""
        self._epoch += 1
        self.proved = None

    def proof(self, pair):
        return pair.ident, self._epoch, self._service.network()

    def ready(self):
        """The pairs of the session ready to take over, without the present one."""
        connection = self._service.connection
        health = connection.health()
        sealed = connection.settings.get('only') == SEALED
        now = self.current()
        result = []
        for ident in connection.settings.get('pairs') or ():
            if now is not None and ident == now.ident:
                continue
            row = health.get(ident.partition(':')[2])
            if (row is None and sealed) or (row is not None and row['code'] is None):
                result.append(ident)
        return result

    def taken_apart(self):
        """The pairs of the session with a server that the person has removed, switched off or no longer wants."""
        from .connection import is_warp
        service, settings = self._service, self._service.connection.settings
        entries = {entry.node.key: entry.enabled for entry, _ in service.entries()}
        removed, own = service.store.unwanted(), {node.key for node in own_servers(service)}
        withdrawn = not settings.get('once') and not service.options()['allow_public']
        warp_gone = not settings.get('once') and not service.options()['use_warp']
        keys = {account.private_key for account in self._warp_accounts()}

        def gone(seen):
            node = seen.node
            if is_warp(node):
                if warp_gone or not keys or node.options.get('private-key') not in keys:
                    return True
                return seen.country is not None and service_rules.avoided(service, '', seen.country, settings)
            if withdrawn and node.source != 'personal':
                return True                     # The person has taken back the yes to servers of strangers.
            # Strangers come and go with the lists, so one that is only missing there has not been removed.
            return (node.key not in own if node.source == 'personal' else node.key in removed or entries.get(node.key) is False
                    ) or service_rules.avoided(service, '', seen.country, settings)

        def ends(pair):
            # A pair that nobody knows any more cannot be shown to be the person's own.
            return withdrawn if pair is None else gone(pair.first) or gone(pair.second)
        return [ident for ident in settings.get('pairs') or () if ends(self.pair(ident))]

    def agreed(self, idents):
        """Those of these pairs that may go on without a consent to servers of strangers: the person's own."""
        from .connection import is_warp
        pairs = {ident: self.pair(ident) for ident in idents}
        return [ident for ident, pair in pairs.items() if pair is not None and pair.first.node.source == 'personal' and (
            is_warp(pair.second.node) or pair.second.node.source == 'personal')]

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
        current = self.current()
        if session is None or current is None:
            return None
        def endpoint(host, port):
            return literal(host) or host, str(port)
        names = {node.key: node.name for node in session.live()}
        ways = {}
        for pair in pairs:
            if pair and pair.first.node.key in names:
                target = endpoint(pair.second.node.server, pair.second.node.port)
                ways.setdefault(target, set()).add(names[pair.first.node.key])
        wanted = endpoint(current.second.node.server, current.second.node.port)
        found = None
        for inner, host, port, by in session.routes():
            target = endpoint(host, port)
            if target in ways:
                if by == 'DIRECT' or inner and by not in ways[target]:
                    return False
                if inner and target == wanted and by == names.get(current.first.node.key):
                    found = True
        return found

    # For the page

    def shown(self, view):
        """The connection as everybody is told about it, also the menu and the terminal: a search that has found two
        servers says "connected" only when they are proved in use.
        """
        service = self._service
        if view['phase'] != 'connected' or not service.connection.settings.get('pairs') or (
                (now := self.current()) is not None and self.proof(now) == self.proved):
            return view
        return dict(view, phase='checking', way=None, address_hidden=None)

    def view(self):
        service = self._service
        options, connection = service.options(), service.connection
        view, settings, now = connection.view(), connection.settings, None
        pair = None
        if view['phase'] == 'connected' and view['way'] not in (None, 'without_server'):
            # Nobody has compared the servers of a chain by hand or looked at the way through them, so it is no pair.
            only = settings.get('only')
            now = ('chain' if settings['chain'] else 'sealed' if only == 'sealed' else 'two' if settings.get('pairs') else
                   'tor' if (view['current'] or {}).get('tool') == 'tor' else 'one')
            pair = self.current() if settings.get('pairs') else None
            if now in ('two', 'sealed') and (pair is None or self.proof(pair) != self.proved):
                now = pair = None               # Not yet proved in use, so nothing is claimed.
        accounts = self._warp_accounts()
        try:
            own_count = len(own_servers(service))
        except UnblockError as exc:
            if exc.code not in ('vault_locked', 'vault_key_lost'):
                raise
            own_count = 0
        return dict(level=options['shield'], now=now, pair=pair and pair.public(),
                    proving=bool(settings.get('pairs')) and view['phase'] == 'connected' and pair is None,
                    walled=service.auto.walled(), spare=len(self.ready()) if pair else 0, stage=self.stage, done=self.done, total=self.total,
                    entry_country=options['entry_country'], own_place=options['own_place'],
                    own=own_count, tor=service.tor_available(),
                    warp=dict(consent=bool(options['use_warp']), registered=bool(accounts),
                              via_server=all(account.via_server for account in accounts) if accounts else None,
                              direct=any(not account.via_server for account in accounts)))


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
        if self.walled():
            raise UnblockError('no_pair')
        if not self._consent and len(own) < 2:
            raise UnblockError('public_nodes_need_consent')
        if self._consent:
            self._prepare(['public'])
            lists = self._ready.get('public')
            if await blocking(self._few) and lists is not None and not await self._first(lists):
                await self._packed()            # The lists are out of reach. What came with the application is left.
            if await blocking(self._few):
                try:
                    await self._wait('public', 30)
                except UnblockError:            # One dead list holds up all the others. What is saved may do.
                    if not service.usable(True, only='public', country=''):
                        raise
        await self._component()
        if (task := self._ready.get('direct')) is not None:
            with suppress(Exception):
                await asyncio.shield(task)
        generation, errors = self._generation, []
        for firsts, seconds, met in await blocking(self._roles, own):
            if not firsts or not seconds:
                continue
            search = Search(shield, settings, met=met, dns=await blocking(self._names, firsts + seconds),
                            stopped=lambda: generation != self._generation or self.walled(), address=self._see(),
                            own_address=str(self._direct[1]) if self._direct else None)
            def run():
                if self.walled():               # The last pair can die while the lists or the core are getting ready.
                    raise UnblockError('no_pair')
                return search.run(firsts, seconds)
            try:
                pairs = await self._patiently(lambda: blocking(run))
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

    async def _step_sealed(self, *, exclude_first=None):
        from .connection import is_warp
        service, settings, shield = self._service, self._settings, self._service.shield
        if self.walled():
            raise UnblockError('no_pair')
        if settings.get('use_warp') is not True:
            raise UnblockError('terms_required')
        own = [node for node in service_rules.allowed(service, own_servers(service), settings)
               if carries_udp(node) and not is_warp(node) and node.key != exclude_first]
        if not self._consent and not own:
            raise UnblockError('public_nodes_need_consent')
        if self._consent:
            self._prepare(['public'])
            lists = self._ready.get('public')
            if await blocking(self._few) and lists is not None and not await self._first(lists):
                await self._packed()
            if await blocking(self._few):
                try:
                    await self._wait('public', 30)
                except UnblockError:
                    if not service.usable(True, only='public', country=''):
                        raise
        await self._component()
        if (task := self._ready.get('direct')) is not None:
            with suppress(Exception):
                await asyncio.shield(task)
        generation = self._generation
        firsts = await blocking(self._roles_sealed, own, exclude_first)
        if not firsts:
            raise UnblockError('no_first_server')
        running_key = shield.running_warp_key()
        account, target_path = await blocking(partial(warp.pick_account, service.folder, exclude_key=running_key))
        dns = await blocking(self._names, firsts)
        stopped = lambda: generation != self._generation or self.walled()
        search = SealedSearch(
            shield, settings, dns=dns, stopped=stopped, address=self._see(),
            own_address=str(self._direct[1]) if self._direct else None,
        )
        def reg_through(cores, ready):
            return register_through_servers(service, cores, [row.node for row in ready], dns, stopped, path=target_path)
        def run():
            if self.walled():
                raise UnblockError('no_pair')
            return search.run(firsts, account=account, register_through=reg_through)
        try:
            pairs = await self._patiently(lambda: blocking(run))
        finally:
            shield.tell(None)
        shield.keep(pairs)
        return dict(only='sealed', pairs=[pair.ident for pair in pairs], strategy='fallback',
                    allow_public=any(pair.first.node.source != 'personal' for pair in pairs))

    def _roles_sealed(self, own, exclude_first=None):
        from .connection import is_warp
        service, settings, shield = self._service, self._settings, self._service.shield
        service_countries._database(service, True)
        checks = {entry.node.key: entry.check for entry, _ in service.entries()}
        wanted, near = settings['country'], settings['entry_country']
        asn = shield.asn()

        def place(node):
            return service_countries.of(service, node)

        def order(node):
            check = checks.get(node.key)
            delay = check['delay'] or 0 if check and check['ok'] else 9999
            return (check is not None and not check['ok'], check is None,
                    0 if proven(node) else 1, delay + (0 if proven(node) else controller.UNVERIFIED_PENALTY_MS))

        def ok_first(node):
            if node.key == exclude_first or not carries_udp(node) or is_warp(node) or shield.away(node):
                return False
            if ('company', 'cloudflare') in of_address(node.server, asn):
                return False
            if near and place(node) not in (near, None):
                return False
            if not near and wanted and node.source != 'personal' and place(node) not in (wanted, None):
                return False
            return True

        pool = list(own)
        if self._consent:
            strangers = [node for node in service_rules.allowed(service, service.usable(True, only='public', country=''), settings)
                         if literal(node.server) is not None and ok_first(node)]
            pool += sorted(strangers, key=order)
            if self.limits:
                reserve = [node for node in service_rules.allowed(service, service.reserve.nodes(packed=True), settings)
                           if literal(node.server) is not None and ok_first(node)]
                pool += [node for node in reserve if node.key not in {n.key for n in pool}]
        return [node for node in pool if ok_first(node) or node in own][:5 * PART]

    def walled(self):
        """Whether no search for a pair can work here: the connection of the whole computer is closed, and the kill switch
        lets only the core of the administrator out. Not even one that is tied to the real network card gets past it.
        """
        connection, settings = self._service.connection, self._settings
        session = connection.session
        return (session is not None and bool(settings) and settings.get('shield') in ('two', 'sealed') and connection.captured()
                and session.state()['state'] != 'on')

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
        known = code if code in _TOLD else 'no_pair' if self._settings['shield'] in ('two', 'sealed') else 'tor_failed'
        return known, None if known == code else code

    def _few(self):
        """Whether the saved servers can hardly make a pair: that takes two countries, and perhaps certain ones. Blocks."""
        service, wanted = self._service, {self._settings['country'], self._settings['entry_country']} - {''}
        service_countries.known_places(service)
        places = [service_countries.of(service, node) for node in service.usable(True, only='public', country='')]
        there = [places.count(place) for place in wanted or {*places} - {None}] or [0]
        return len(places) < PART or len(places) - max(there) < SIDE or bool(wanted) and min(there) < SIDE

    @staticmethod
    def _see():
        from . import auto as service_auto
        return service_auto.exit_address

    def _through(self, pairs):
        return dict(only='double', pairs=[pair.ident for pair in pairs], strategy='fallback',
                    allow_public=any(node.source != 'personal' for pair in pairs
                                     for node in (pair.first.node, pair.second.node)))

    def _names(self, nodes):
        """How the names of first servers are found: over encrypted DNS, as in the connection itself."""
        from ..nodes import profile
        from ..connection import runtime
        with suppress(UnblockError):
            options = self._service.connection.options({**self._settings, 'pairs': [], 'chain': []})
            if options.lan:
                options = replace(options, lan=False)
            return runtime.Session._resolver(profile.build(nodes[:1], options, mixed_port=1, control_port=2, secret='-'))
        return None

    def _roles(self, own):
        """(possible first servers, possible second ones, whether these have met the person), the best choice first.

        No server of a stranger has both roles, not even in another pair that runs now or on another day.
        """
        service, settings, shield = self._service, self._settings, self._service.shield
        service_countries._database(service, True)
        checks = {entry.node.key: entry.check for entry, _ in service.entries()}
        wanted, near = settings['country'], settings['entry_country']

        def place(node):
            return service_countries.of(service, node)

        def order(node):
            check = checks.get(node.key)
            return (1, 0) if check is None else (0, check['delay'] or 0) if check['ok'] else (2, 0)
        own = service_rules.allowed(service, own, settings)
        strangers = [] if not self._consent else sorted((
            node for node in service_rules.allowed(service, service.usable(True, only='public', country=''), settings)
            # A name would have to be asked for here. An address is known, and so is who else has it.
            if literal(node.server) is not None and not needs_udp(node)), key=order)
        asn, known = shield.asn(), {}

        def marks(node):
            if node.key not in known:
                known[node.key] = signs(node, asn)
            return known[node.key]
        pairs = [pair for ident in service.connection.settings.get('pairs') or () if (pair := shield.pair(ident)) is not None
                 ] if service.connection.session is not None else []
        used = [{mark for pair in pairs if (seen := getattr(pair, side)).node.source != 'personal'
                 for mark in owners(marks(seen.node) | of_address(seen.address, asn))} for side in ('first', 'second')]
        behind = [node for node in strangers if encrypted(node, True) and quiet(node) and not (used[0] and used[0] & marks(node))]
        strangers = [node for node in strangers if not (used[1] and used[1] & marks(node))]
        seconds = [node for node in behind if place(node) == wanted] if wanted else []
        # Half of all networks is only ever asked to be a first server: it has seen the address, so it should not see the
        # sites on another day. In a chosen country there may be too few of the others.
        half = {node.key: self._second_half(node) for node in (*strangers, *behind)}
        firsts = [node for node in strangers if not half[node.key] and place(node) != wanted]
        # Whoever listens on the way knows the published passwords too. Behind one of those he would read which server is
        # the second one, so a key or a certificate goes first here as well. What was silent stays the last.
        firsts.sort(key=lambda node: (order(node)[0] == 2, not encrypted(node, True)))
        if wanted:
            seconds.sort(key=lambda node: not half[node.key])
        else:
            seconds = [node for node in behind if half[node.key]]
        if near:
            firsts = [node for node in firsts if place(node) == near]
            seconds = [node for node in seconds if place(node) != near]
        if service.connection.session is not None and not pairs:
            now = (service.connection.session.state()['current'] or {}).get('id')
            for node in self._running_nodes():
                if node.key[:16] == now:
                    shield.met.carry(node, asn)
        fresh, tested = shield.met.split(seconds, marks)
        # Those that know the address from a test have their turn only when hardly any others are left.
        firsts, groups = firsts[:5 * PART], [(fresh, False), *([(tested, True)] if len(fresh) < PART else [])]
        groups = [([node for node in group if not shield.away(node)] or group)[:MOST] for group, _ in groups]
        seconds, rows = groups[0], []
        if own:
            here = [node for node in own if not wanted or place(node) in (wanted, None)]
            exits = [node for node in here if not is_local(node.server) and encrypted(node) and quiet(node)]
            if settings['own_place'] == 'exit' and not exits:
                raise UnblockError('no_pair' if any(encrypted(node) and not quiet(node) for node in here) else 'own_not_encrypted')
            entries = [node for node in own if not near or place(node) in (near, None)]
            as_first, as_second = (entries, seconds, False), (firsts, exits, False)
            rows = dict(entry=[as_first], exit=[as_second]).get(settings['own_place'], [as_first, as_second])
            # Two of them need no stranger. Each has its turn as the first one, for any may be down now. One that cannot
            # be the second begins.
            entries = sorted(entries, key=lambda node: (node in exits, order(node)))
            rows[:0] = [([node], rest, False) for node in entries[:3] if (rest := [other for other in exits if other.key != node.key])]
            if len(groups) > 1 and settings['own_place'] != 'exit':
                rows.append((entries, groups[1], True))
        return [*rows, (firsts, seconds, False), *((firsts, group, True) for group in groups[1:])]

    def _second_half(self, node):
        salt = self._service.private.get('shield_salt')
        if not salt:
            salt = secrets.token_hex(16)
            self._service.private.set(shield_salt=salt)
        return bool(hmac.new(salt.encode(), _wide(literal(node.server)).encode(), hashlib.sha256).digest()[0] & 1)

    async def _proved(self):
        """Raises unless the running connection is what a pair promises. Asked in use, not in a test."""
        from .connection import is_warp
        connection, shield = self._service.connection, self._service.shield
        pair = shield.current()
        if pair is None:
            raise UnblockError('no_working_node')
        proof = shield.proof(pair)
        sealed = is_warp(pair.second.node)
        if any((await self._service.sites.live(
                self._service.sites.ours(self._settings), connection.session.port, connection.door)).values()):
            raise UnblockError('sites_not_open')
        hidden = await self._measure()
        ident = self._exit[0]
        if ident != pair.second.node.key[:16]:
            raise UnblockError('no_working_node')
        if hidden is False or self._address is None:
            raise UnblockError('address_visible', ident)
        if sealed and not getattr(self._address, 'warp', False):
            raise UnblockError('address_visible', ident)
        asn = shield.asn()
        if of_address(self._address, asn) & (of_address(pair.first.address, asn) | signs(pair.first.node, asn)):
            raise UnblockError('address_visible', ident)
        if sealed:
            wanted = self._settings['country']
            if self._country is None or (wanted and self._country != wanted) or (
                    service_rules.avoided(self._service, '', self._country, self._settings)):
                raise UnblockError('other_country', ident)
        elif self._country != pair.second.country or self._country in (None, pair.first.country) or (
                service_rules.avoided(self._service, '', self._country, self._settings)):
            raise UnblockError('other_country', ident)
        apart = await self._separate()
        if not apart:
            raise UnblockError('no_working_node' if apart is None else 'second_server_seen', ident)
        if (now := shield.current()) is None or shield.proof(now) != proof:
            raise UnblockError('no_working_node', ident)        # Another one took over during the questions.
        if sealed:
            cur_view = connection.view().get('current')
            delay = pair.second.delay if pair.second.delay is not None else (cur_view and cur_view.get('latency_ms'))
            updated = replace(pair, second=replace(
                pair.second, delay=delay, code=None, address=str(self._address),
                country=self._country, warp=bool(getattr(self._address, 'warp', False)),
            ))
            shield.keep([updated])
        shield.proved = proof
        await connection.let_in()
        if connection.captured():
            try:
                await self._through_the_card(ident, sealed=sealed, first_address=pair.first.address)
            except UnblockError:
                shield.proved = None
                connection.look()
                raise

    async def _through_the_card(self, ident, *, sealed=False, first_address=None):
        """The whole computer: a question without any proxy settings has to come out at the second server as well."""
        found = None
        for pause in CARD:                      # The network card of the core may have appeared a moment ago.
            await asyncio.sleep(pause)
            if (found := await (self._see()(allow_warp=True) if sealed else self._see()())) is not None:
                break
        own = self._direct[1] if self._direct and self._direct[0] == self._service.network() else None
        if found is not None and (found == own or sealed and (not getattr(found, 'warp', False) or found == first_address)):
            raise UnblockError('address_visible', ident)
        # A server may leave through several addresses, but not in several countries.
        if found is None or found != self._address and (own is None or getattr(found, 'country', None) != self._country):
            raise UnblockError('no_working_node', ident)

    async def _take_over(self):
        """Another pair of the session carries the traffic now. One that breaks its promise in use leaves at once, and
        the next one is asked. When none is left, nothing goes out until a search has found others.
        """
        shield, connection = self._service.shield, self._service.connection
        kind = 'sealed' if connection.settings.get('only') == 'sealed' else 'double'
        while (not shield.unproved() and shield.current() or await connection.prove()) and (pair := shield.current()) is not None:
            try:
                try:
                    if shield.proof(pair) != shield.proved:
                        await self._proved()
                except UnblockError as exc:
                    if exc.code not in ('sites_not_open', 'no_working_node') and self._address is not None:
                        raise
                    await asyncio.sleep(ONCE_MORE)      # One lost answer says little about a pair.
                    await self._proved()
            except UnblockError as exc:
                if (now := shield.current()) is not None and now.ident != pair.ident:
                    continue                    # It has gone by itself meanwhile.
                shield.send_away(pair.ident)
                self._service.event(exc.code)
                await connection.without(pair.second.node.key[:16])
            else:
                self.way, self._again, self._dead, self._failures = kind, 0.0, 0.0, 0
                self.code = connection.code = connection.reason = None
                return
        await self._search(kind)

    async def take_apart(self, pairs):
        """The person has taken a server of these pairs out of the list. They end at once, and the others go on."""
        connection = self._service.connection
        for ident in pairs:
            if ident in (connection.settings.get('pairs') or ()):
                await connection.without(ident.partition(':')[2])
        if not connection.settings.get('once') and not self._service.options()['allow_public']:
            self._consent = False
            self._base, self._settings = ({**settings, 'allow_public': False} for settings in (self._base, self._settings))
        if not connection.settings.get('once') and not self._service.options()['use_warp']:
            self._base, self._settings = ({**settings, 'use_warp': False} for settings in (self._base, self._settings))
        if connection.settings.get('only') in ('double', 'sealed') and not connection.settings['pairs'] and not self.running:
            self.lost()                         # Closed until there is another pair, and the search for it begins now.

    async def _separate(self):
        """`Shield.separate` while a site is open through the pair, so that there is something to see."""
        shield, port, door = self._service.shield, self._service.connection.session.port, self._service.connection.door
        url = urlsplit(self._service.extra.get('test_url') or controller.TEST_URL)
        target = f'{url.hostname}:{url.port or (443 if url.scheme == "https" else 80)}'
        writer = None
        try:
            async with asyncio.timeout(10):
                reader, writer = await asyncio.open_connection(controller.LOOPBACK, port)
                account = 'Proxy-Authorization: Basic ' + base64.b64encode(':'.join(door).encode()).decode() + '\r\n' if door else ''
                writer.write(f'CONNECT {target} HTTP/1.1\r\nHost: {target}\r\n{account}\r\n'.encode())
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

    def _unproved(self):
        connection = self._service.connection
        if not connection.settings.get('pairs') or connection.session is None or connection.starting or (
                connection.stopping or connection.holding or connection._turn.locked()):
            return False
        state = connection.session.state()
        return state['state'] == 'on' and self._service.shield.unproved() or state['code'] == 'exit_unproven'

    def _spare_wanted(self, now):
        """Whether the last pair is in use, so that others have to be found while it still works."""
        if self.way not in ('double', 'sealed') or self._service.shield.ready():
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
            found = await (self._step_sealed(exclude_first=now.first.node.key) if self.way == 'sealed' else self._step_double())
        except UnblockError:
            return
        finally:
            for task in self._ready.values():
                task.cancel()
            self._ready = {}
        if self.way == SEALED:
            others = [ident for ident in found['pairs'] if ident.partition(':')[0] != now.ident.partition(':')[0]]
        else:
            others = [ident for ident in found['pairs'] if ident.partition(':')[2] != now.ident.partition(':')[2]
                      and not mixed([now, shield.pair(ident)], shield.asn())]
        if not others or connection.settings is not before or not connection.steady():
            return
        connection.begin({**before, 'pairs': [now.ident, *others][:PAIRS],
                          'allow_public': before['allow_public'] or found['allow_public']})

    async def other_pair(self):
        """The person wants other servers. A ready pair takes over at once, otherwise a search does."""
        shield, connection = self._service.shield, self._service.connection
        kind = 'sealed' if self.way == 'sealed' else 'double'
        now, ready = shield.current(), shield.ready()
        if now is not None:
            shield.send_away(now.ident)
        if now is not None and ready:
            before = connection.settings
            connection.begin({**before, 'pairs': ready, 'proving': f'proof-{secrets.token_hex(12)}'})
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
            await self._search(kind)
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
    if service.auto.way not in ('double', 'sealed'):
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
            counts[code] = count + 1, behind + (encrypted(node, True) and quiet(node))
    return dict(places=[dict(country=code, count=count, behind=behind)
                        for code, (count, behind) in sorted(counts.items(), key=lambda row: -row[1][0])])

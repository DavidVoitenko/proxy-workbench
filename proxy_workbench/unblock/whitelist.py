"""Networks that open only an approved list of sites, as Russian mobile operators do.

What public measurements agree on, December 2026:

* The destination address decides first, per block and not per company. One AS
  passes with one /24 and fails with the next one.
* Many operators also compare the TLS name. With a foreign address no name helps.
* Port 443 survives; other ports usually do not. UDP differs by operator and month.
* Lists differ by operator, region and even base station, and change weekly.
* Approved are the addresses of approved services, not the cloud they run in. On 10 December 35 phone
  modems reached the storage of Yandex Cloud on 34 and a rented server of the same cloud on 4, while 2-5
  of them let any address through. The name decided on about 8 of 33 (`MEASURED`, one author, one hour).

So a published list is a hint. Only a handshake made here and now is a proof, and every
answer says which of the two it is: `passed_here` against `listed_*`. The bundled lists keep
their date, origin and method. Nothing here resolves names or sends application data.
"""
from __future__ import annotations

import asyncio
from collections import Counter
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timezone
from functools import lru_cache
import ipaddress
import json
from pathlib import Path
import random
import re
import ssl
import time

from .. import pace
from .model import Node, UnblockError, host as _host, port as _port


_DATA = Path(__file__).with_name('whitelist_data.json')

#: How a list was made, from the strongest to the weakest.
#: sim        its author got an answer through a phone while limits were on
#: user       the person added it
#: official   named by the ministry or an operator
#: community  collected by volunteers, the method is mixed or unknown
EVIDENCE = ('sim', 'user', 'official', 'community')

#: What is known about an address or a name, from the best to the worst.
#: 'local' is a relay on this computer: the lists cannot judge what it dials.
PLACES = ('passed_here', *(f'listed_{item}' for item in EVIDENCE), 'local', 'withdrawn', 'unlisted',
          'unresolved', 'no_answer_here')

#: One TCP connection and TLS greeting. Any TLS answer counts, an alert too: the
#: name and the address reached the server and its answer came back.
OUTCOMES = ('passed',
            'no_tcp', 'refused', 'unreachable',                      # before the name was sent
            'tls_silent', 'tls_reset', 'tls_partial', 'not_tls')     # after it was sent
_BEFORE_NAME = frozenset(OUTCOMES[1:4])
_WORTH_REPEATING = frozenset({'no_tcp', 'tls_silent', 'tls_reset', 'tls_partial'})

MAX_PROBES = 1000
MAX_ENTRIES = 50_000
MAX_USER_ENTRIES = 5000
MAX_LIST_BYTES = 4 * 1024 * 1024
_SHORTEST = {4: 8, 6: 16}

#: Names on no known list. If they pass, this address is not filtered by name.
CONTROL_NAMES = ('example.com', 'www.wikipedia.org')
#: Foreign services on no list. If most of them open, limits are off now. Not resolvers
#: only: a country may close those without any approved list, or an operator open one under it.
CONTROL_ADDRESSES = (('1.1.1.1', 'one.one.one.one'), ('185.15.59.224', 'www.wikipedia.org'),
                     ('8.8.8.8', 'dns.google'), ('140.82.121.4', 'github.com'),
                     ('130.89.148.77', 'www.debian.org'), ('104.20.23.154', 'example.com'))
#: Sent while addresses are tested. Taken in turn: repeating one name is a pattern of its own.
GREETING_NAMES = ('yandex.ru', 'vk.com', 'ozon.ru', 'gosuslugi.ru', 'rutube.ru')

#: Zones of the country's own sites. `direct_domains` sends them outside the tunnel.
COUNTRY_ZONES = ('ru', 'su', 'xn--p1ai', 'moscow', 'xn--80adxhks', 'tatar')
#: Approved sites that show the visitor's address. Outside the tunnel they would look like a broken one.
_ADDRESS_ECHO = frozenset({'checkip.amazonaws.com', 'ifconfig.me', 'ipify.org'})


# --- entries ------------------------------------------------------------------------------------

def _items(values):
    """Entries of a list or of pasted text, without comments."""
    if isinstance(values, bytes):
        values = values.decode('utf-8', 'replace')
    if not isinstance(values, str):
        return [str(value).strip() for value in values]
    lines = (line.partition('#')[0] for line in values.splitlines())
    return [item for line in lines for item in re.split(r'[\s,;]+', line) if item]


def _network(text):
    try:
        network = ipaddress.ip_network(text, strict=False)
    except ValueError:
        raise UnblockError('invalid_range') from None
    if (network.prefixlen < _SHORTEST[network.version] or not network.is_global
            or network.is_multicast or network.is_reserved):
        raise UnblockError('invalid_range')
    return network


def _name(text):
    """A DNS name out of the spellings used by lists: `*.a.ru`, `domain:a.ru`, `a.ru:443`."""
    match = re.fullmatch(r'(?:(?:domain|full):)?(?:\*?\.)?([^\s:/]+)(?::[0-9]{1,5})?', str(text).strip())
    try:
        name = _host(match[1]).rstrip('.') if match else ''
    except UnblockError:
        name = ''
    if '.' not in name or name.rpartition('.')[2].isdigit():
        raise UnblockError('invalid_name')
    return name


def _parents(name):
    """The name itself and every domain above it."""
    labels = name.split('.')
    return ['.'.join(labels[index:]) for index in range(len(labels))]


def split_entries(text):
    """Pasted text as the two arguments of `Lists.with_user`."""
    names, subnets = [], []
    for item in _items(text):
        try:
            subnets.append(str(_network(item)))
        except UnblockError:
            names.append(item)          # `with_user` judges it
    return dict(names=names, subnets=subnets)


def _outermost(names):
    """Drop names already covered by a shorter one, because a domain covers its subdomains."""
    known = set(names)
    return tuple(sorted(name for name in known if not any(p in known for p in _parents(name)[1:])))


def _collapse(networks):
    return tuple(str(item) for version in (4, 6) for item in
                 ipaddress.collapse_addresses(n for n in networks if n.version == version))


@dataclass(frozen=True)
class Source:
    """One list with its origin. `kind`: 'names', 'subnets' or 'withdrawn' (subnets reported closed)."""

    id: str
    kind: str
    evidence: str
    date: str | None                    # when the content was measured or last seen to change
    entries: tuple = field(repr=False)
    operators: tuple = ()               # empty: several or not stated
    origin: str | None = None
    update: str | None = field(default=None, repr=False)
    format: str = field(default='lines', repr=False)
    checked: str | None = None          # the last successful download by this application

    def public(self):
        return dict(id=self.id, kind=self.kind, evidence=self.evidence, date=self.date, count=len(self.entries),
                    operators=list(self.operators), origin=self.origin, checked=self.checked,
                    updates=self.update is not None)


@dataclass(frozen=True)
class Listed:
    """One match. `exact` is False when only a parent domain or a wider subnet is on the list."""

    source: str
    evidence: str
    date: str | None
    entry: str
    exact: bool
    operators: tuple = ()


@dataclass(frozen=True)
class Refreshed:
    """`lists` is complete even after failures: a source that failed keeps its last good copy."""

    lists: Lists
    changed: tuple = ()
    failed: tuple = ()                  # (source id, code)


@lru_cache(maxsize=1)
def _data():
    return json.loads(_DATA.read_text(encoding='utf-8'))


@lru_cache(maxsize=1)
def _bundled():
    keys = ('id', 'kind', 'evidence', 'date', 'origin', 'update', 'format')
    return tuple(Source(entries=tuple(row['entries'].split()), operators=tuple(row['operators']),
                        **{key: row[key] for key in keys}) for row in _data()['sources'])


class _Table:
    """Subnets by prefix length. A lookup costs one step per length in use, not per entry."""

    def __init__(self):
        self.lengths = {}

    def add(self, network, value):
        key = (network.version, network.prefixlen)
        self.lengths.setdefault(key, {}).setdefault(int(network.network_address), []).append(value)

    def find(self, address):
        width, number = address.max_prefixlen, int(address)
        for (version, length), rows in sorted(self.lengths.items(), reverse=True):
            if version == address.version:
                yield from rows.get(number >> (width - length) << (width - length), ())


class Lists:
    """Approved names and subnets: the bundled set, its refreshed copies and the person's own list."""

    def __init__(self, sources=None):
        self.sources = tuple(_bundled() if sources is None else sources)
        self._names, self._open, self._closed = {}, _Table(), _Table()
        for source in self.sources:
            for entry in source.entries:
                if source.kind == 'names':
                    self._names.setdefault(entry, []).append(source)
                else:
                    table = self._closed if source.kind == 'withdrawn' else self._open
                    table.add(ipaddress.ip_network(entry), (source, entry))

    @property
    def date(self):
        """The newest date among the lists, for the interface."""
        return max((s.date for s in self.sources if s.date), default=None)

    def public(self):
        return dict(date=self.date, sources=[item.public() for item in self.sources])

    def source(self, source_id):
        return next((item for item in self.sources if item.id == source_id), None)

    def with_user(self, names=(), subnets=()):
        """A copy with the person's own entries instead of their previous ones. Text or lists."""
        names = tuple(dict.fromkeys(_name(item) for item in _items(names)))
        subnets = tuple(dict.fromkeys(str(_network(item)) for item in _items(subnets)))
        if len(names) + len(subnets) > MAX_USER_ENTRIES:
            raise UnblockError('too_many_entries')
        own = [Source(f'user-{kind}', kind, 'user', None, entries)
               for kind, entries in (('names', names), ('subnets', subnets)) if entries]
        return Lists([*(s for s in self.sources if s.evidence != 'user'), *own])

    async def refresh(self, fetch, *, today=None) -> Refreshed:
        """Download the lists that still change, from the addresses in the bundled file.

        `fetch` is `async (url) -> bytes | str`. A copy that is damaged or lost more than half
        of its entries does not replace the old one.
        """
        today = today or datetime.now(timezone.utc).date().isoformat()
        sources, changed, failed = [], [], []
        for source in self.sources:
            if source.update:
                try:
                    entries = _parse(source, await _download(fetch, source.update))
                    if entries != source.entries:
                        changed.append(source.id)
                        source = replace(source, entries=entries, date=today)
                    source = replace(source, checked=today)
                except UnblockError as exc:
                    failed.append((source.id, exc.code))
            sources.append(source)
        return Refreshed(Lists(sources), tuple(changed), tuple(failed))

    def to_dict(self):
        """What a restart must not lose: downloaded copies and the person's entries."""
        own = {s.kind: list(s.entries) for s in self.sources if s.evidence == 'user'}
        return dict(schema=1, user=dict(names=own.get('names', []), subnets=own.get('subnets', [])),
                    sources=[dict(id=s.id, date=s.date, checked=s.checked, entries=list(s.entries))
                             for s in self.sources if s.checked])

    @classmethod
    def from_dict(cls, value):
        """Saved copies on top of the bundled set. A newer bundled list wins over an older copy."""
        try:
            if value['schema'] != 1:
                raise ValueError
            saved = {row['id']: row for row in value['sources']}
            sources = []
            for source in _bundled():
                if (row := saved.get(source.id)) and source.update and _day(row['date']) >= source.date:
                    source = replace(source, entries=_entries(source.kind, row['entries']), date=row['date'],
                                     checked=_day(row['checked']))
                sources.append(source)
            return cls(sources).with_user(**{key: value['user'][key] for key in ('names', 'subnets')})
        except (KeyError, TypeError, ValueError, AttributeError, UnblockError):
            raise UnblockError('invalid_lists') from None

    def find_address(self, address):
        """Matches of one address among the open subnets and among the withdrawn ones."""
        def found(table):
            return tuple(Listed(source.id, source.evidence, source.date, entry,
                                entry.endswith(f'/{address.max_prefixlen}'), source.operators)
                         for source, entry in table.find(address))
        return found(self._open), found(self._closed)

    def find_name(self, name):
        return tuple(Listed(source.id, source.evidence, source.date, entry, entry == name, source.operators)
                     for entry in _parents(name) for source in self._names.get(entry, ()))

    def candidates(self, limit=60):
        """Names worth trying first: tested through a phone, then named officially, one site at a time."""
        def order(item):
            name, sources = item
            sims = sum(source.evidence in ('sim', 'user') for source in sources)
            return -sims, -len(sources), name.count('.'), name

        sites, turn = Counter(), []
        for name, _ in sorted(self._names.items(), key=order):
            site = '.'.join(name.split('.')[-2:])
            turn.append((sites[site], len(turn), name))
            sites[site] += 1
        return tuple(name for _, _, name in sorted(turn)[:limit])


def _day(text):
    return datetime.strptime(text, '%Y-%m-%d').date().isoformat()


async def _download(fetch, url):
    try:
        body = await fetch(url)
    except UnblockError:
        raise
    except Exception:
        raise UnblockError('list_unavailable') from None
    if not isinstance(body, (bytes, str)) or len(body) > MAX_LIST_BYTES:
        raise UnblockError('list_invalid')
    return body


def _entries(kind, items):
    """Validated entries in a stable order. A few bad lines are skipped, more means a wrong file."""
    if not items or len(items) > MAX_ENTRIES:
        raise UnblockError('list_invalid')
    good, bad = [], 0
    for item in items:
        try:
            good.append(_name(item) if kind == 'names' else _network(item))
        except UnblockError:
            bad += 1
    if not good or bad * 20 > len(items):
        raise UnblockError('list_invalid')
    return tuple(sorted(set(good))) if kind == 'names' else _collapse(good)


def _parse(source, body):
    if source.format == 'sing-box':
        try:
            found = [rule.get(key, ()) for rule in json.loads(body)['rules'] for key in ('domain', 'domain_suffix')]
            # sing-box also accepts one string where a list is expected.
            items = [item for value in found for item in ([value] if isinstance(value, str) else value)]
        except (KeyError, TypeError, ValueError, AttributeError, RecursionError):
            raise UnblockError('list_invalid') from None
    else:
        items = _items(body)
    entries = _entries(source.kind, items)
    if source.kind != 'withdrawn' and len(entries) * 2 < len(source.entries):
        raise UnblockError('list_shrunk')
    return entries


# --- probes -------------------------------------------------------------------------------------

@lru_cache(maxsize=1)
def _tls():
    # The certificate is not judged: Reality shows the one of its cover site. Nothing private is sent.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
    context.set_alpn_protocols(['h2', 'http/1.1'])
    return context


async def handshake(address, port, name=None, timeout=6.0):
    """One TCP connection and TLS greeting. Returns one of OUTCOMES.

    The ClientHello is Python's own. A filter that judges the fingerprint may stop it
    where a browser passes, so a failure is weaker evidence than a success.
    """
    try:
        async with asyncio.timeout(timeout), pace.dialing(address):
            reader, writer = await asyncio.open_connection(address, port)
    except TimeoutError:
        return 'no_tcp'
    except ConnectionRefusedError:
        return 'refused'
    except OSError:
        return 'unreachable'
    incoming, outgoing, answered = ssl.MemoryBIO(), ssl.MemoryBIO(), False
    try:
        tls = _tls().wrap_bio(incoming, outgoing, server_hostname=name)
        async with asyncio.timeout(timeout):
            while True:
                try:
                    tls.do_handshake()
                    writer.write(outgoing.read())       # finish it, so the server sees no fault
                    return 'passed'
                except ssl.SSLWantReadError:
                    pass
                except ssl.SSLError:
                    return 'passed'             # an alert is the server's answer too
                writer.write(outgoing.read())
                await writer.drain()
                data = await reader.read(16384)
                if not data:
                    return 'tls_partial' if answered else 'tls_reset'
                if not answered and data[0] not in (0x15, 0x16):
                    return 'not_tls'
                answered = True
                incoming.write(data)
    except TimeoutError:
        return 'tls_partial' if answered else 'tls_silent'
    except OSError:
        return 'tls_partial' if answered else 'tls_reset'
    finally:
        writer.transport.abort()


@dataclass(frozen=True)
class Probe:
    """`target` is the name or the subnet this handshake speaks for."""

    target: str
    address: str
    name: str | None
    outcome: str
    ms: int
    tries: int = 1

    @property
    def passed(self):
        return self.outcome == 'passed'


@dataclass(frozen=True)
class Scan:
    """What answered in one network at one time. It says nothing about another network or day."""

    kind: str                           # 'sni': names at one server; 'cidr': addresses of subnets
    port: int
    probes: tuple
    controls: tuple
    finished: int
    network: str | None = None
    address: str | None = None          # the server of an 'sni' scan
    stopped: str | None = None          # 'address_closed', 'enough' or 'limit'
    untried: tuple = ()

    @property
    def passed(self):
        return tuple(dict.fromkeys(probe.target for probe in self.probes if probe.passed))

    @property
    def silent(self):
        """Tried without an answer. For a subnet this may only mean that nothing listens there."""
        good = set(self.passed)
        return tuple(dict.fromkeys(probe.target for probe in self.probes if probe.target not in good))

    @property
    def filtered(self):
        """Whether the filter is visibly at work, None when these probes cannot tell.

        'sni': the server answers to listed names only. 'cidr': listed subnets
        answer and the control addresses do not.
        """
        opened, count = sum(probe.passed for probe in self.controls), len(self.controls)
        if self.kind == 'sni':
            # A control lost before its name was sent says nothing about names.
            closed = any(probe.outcome not in _BEFORE_NAME for probe in self.controls) and not opened
            return False if opened else True if closed and self.passed else None
        return False if opened * 2 > count else True if count and opened * 4 <= count and self.passed else None

    def current(self, network=None, *, now=None, max_age=3600):
        """Still usable: the same network, and recent. Operators switch several times a day."""
        age = (time.time() if now is None else now) - self.finished
        return self.network == network and 0 <= age <= max_age

    def public(self):
        return dict(kind=self.kind, address=self.address, port=self.port, passed=list(self.passed),
                    silent=list(self.silent), untried=len(self.untried), filtered=self.filtered,
                    finished=self.finished, stopped=self.stopped)


class _Run:
    """Pace, budget and repeats shared by both scans. Cancelling it closes every open probe."""

    def __init__(self, connect, port, timeout, rate, parallel, limit, on_progress):
        numbers = ((timeout, 0.05, 60), (rate, 0.1, 1000), (parallel, 1, 16), (limit, 1, MAX_PROBES))
        if any(type(v) not in (int, float) or not low <= v <= high for v, low, high in numbers):
            raise UnblockError('invalid_scan_option')
        self.connect, self.port, self.timeout, self.pause = connect, _port(port), timeout, 1 / rate
        self.parallel, self.left, self.progress, self.next = int(parallel), int(limit), on_progress, 0.0
        self.done, self.total = 0, 0

    async def one(self, target, address, name, timeout, tries=1):
        self.left -= 1
        clock = asyncio.get_running_loop().time
        start = max(clock(), self.next)
        self.next = start + self.pause
        await asyncio.sleep(start - clock())
        await (pace.CURRENT.turn(urgent=True) if self.connect is handshake and pace.outside(address) else asyncio.sleep(0))
        started = clock()
        outcome = await self.connect(address, self.port, name, timeout)
        if outcome not in OUTCOMES:
            raise UnblockError('invalid_probe')
        return Probe(target, address, name, outcome, round((clock() - started) * 1000), tries)

    async def sweep(self, jobs, stop=lambda probes: False):
        """Probes in the order of `jobs`, None for those the budget or `stop` left out."""
        results, queue = [None] * len(jobs), iter(enumerate(jobs))
        self.total += len(jobs)

        async def worker():
            for index, job in queue:
                if self.left <= 0 or stop([probe for probe in results if probe]):
                    return
                results[index] = await self.one(*job, self.timeout)
                self.done += 1
                if self.progress is not None:
                    self.progress(self.done, self.total, results[index])

        tasks = [asyncio.create_task(worker()) for _ in range(min(self.parallel, len(jobs)))]
        try:
            await asyncio.gather(*tasks)
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
        return results

    async def again(self, probes, stop=lambda probes: False):
        """Repeat doubtful failures one at a time and more patiently: phones lose first packets."""
        result = list(probes)
        for index, probe in enumerate(result):
            if self.left <= 0 or stop([item for item in result if item]):
                break
            if probe and probe.outcome in _WORTH_REPEATING:
                result[index] = await self.one(probe.target, probe.address, probe.name, self.timeout * 2,
                                               probe.tries + 1)
        return result


def _literal(value):
    try:
        return str(ipaddress.ip_address(str(value).strip().removeprefix('[').removesuffix(']')))
    except ValueError:
        raise UnblockError('address_required') from None


async def scan_sni(connect, server, names, *, port=443, control=CONTROL_NAMES, want=None, retries=1,
                   timeout=6.0, rate=5, parallel=3, limit=MAX_PROBES, network=None, on_progress=None) -> Scan:
    """Which TLS names reach `server`, normally the person's own, through this network.

    `connect` is `handshake` or a function like it, `server` a literal address, `control`
    are names on no list. The scan stops early when the address does not answer at all, as
    no name can help then, or when `want` names passed. `on_progress(done, total, probe)`.
    """
    address = _literal(server)
    names = list(dict.fromkeys(_name(name) for name in names))
    control = [name for name in dict.fromkeys(_name(name) for name in control) if name not in names]
    if not names:
        raise UnblockError('no_names')
    run = _Run(connect, port, timeout, rate, parallel, limit, on_progress)
    wanted = set(names)

    def closed(probes):
        return len(probes) >= 3 and all(probe.outcome in _BEFORE_NAME for probe in probes)

    def enough(probes):
        return want is not None and sum(p.passed for p in probes if p.target in wanted) >= want

    jobs = [(name, address, name) for name in (*control, *names)]
    probes = await run.sweep(jobs, lambda probes: closed(probes) or enough(probes))
    for _ in range(retries):
        done = [probe for probe in probes if probe]
        if closed(done):
            break
        probes = await run.again(probes, enough)
    done = [probe for probe in probes if probe]
    untried = tuple(job[0] for job, probe in zip(jobs, probes) if probe is None and job[0] in wanted)
    stopped = 'address_closed' if closed(done) else 'enough' if enough(done) else 'limit' if untried else None
    return Scan('sni', run.port, tuple(p for p in done if p.target in wanted),
                tuple(p for p in done if p.target not in wanted), int(time.time()), network, address,
                stopped, untried)


def _pick(network, count, draw):
    """Different host addresses of a subnet, without the first and last one of an IPv4 /24."""
    if network.num_addresses <= count:
        return [str(address) for address in network]
    chosen = {}
    for _ in range(count * 8):
        address = network[draw.randrange(network.num_addresses)]
        if network.version == 6 or int(address) & 255 not in (0, 255) or network.num_addresses < 256:
            chosen[str(address)] = None
    return list(chosen)[:count]


async def scan_cidr(connect, ranges, *, port=443, names=GREETING_NAMES, control=CONTROL_ADDRESSES, per_range=2,
                    timeout=6.0, rate=5, parallel=3, limit=MAX_PROBES, network=None, on_progress=None,
                    seed=None) -> Scan:
    """Which subnets answer through this network, by up to `per_range` addresses of each.

    An answer proves that the address passes. Silence proves nothing for a subnet: most
    addresses have no HTTPS server. Prefer single addresses known to listen, or `dense_ranges()`.
    Some operators complete a TCP connection and drop the TLS greeting, so a name is sent too.
    """
    networks = list(dict.fromkeys(_network(str(item)) for item in ranges))
    names = [_name(name) for name in names]
    if not networks or not names:
        raise UnblockError('no_ranges' if not networks else 'no_names')
    if type(per_range) is not int or not 1 <= per_range <= 16:
        raise UnblockError('invalid_scan_option')
    run = _Run(connect, port, timeout, rate, parallel, limit, on_progress)
    draw = random.Random(seed)
    queue = {str(item): _pick(item, per_range, draw) for item in networks}
    control = [(_literal(address), name) for address, name in control]
    controls = await run.sweep([(address, address, name) for address, name in control])
    probes, tried = [], set()
    for turn in range(per_range):
        good = {probe.target for probe in probes if probe.passed}
        left = [key for key, addresses in queue.items() if key not in good and len(addresses) > turn]
        if not left or run.left <= 0:
            break
        jobs = [(key, queue[key][turn], names[index % len(names)]) for index, key in enumerate(left)]
        found = [probe for probe in await run.sweep(jobs) if probe]
        tried.update(probe.target for probe in found)
        probes += found
    untried = tuple(key for key in queue if key not in tried)
    return Scan('cidr', run.port, tuple(probes), tuple(probe for probe in controls if probe), int(time.time()),
                network, None, 'limit' if untried else None, untried)


# --- decisions ----------------------------------------------------------------------------------

@dataclass(frozen=True)
class Evidence:
    """`code` is one of PLACES. `open_network` marks an answer received while limits were off."""

    code: str
    listed: tuple = ()
    withdrawn: tuple = ()
    at: int | None = None               # when it was tried here
    open_network: bool = False

    @property
    def tried_here(self):
        return self.at is not None

    @property
    def place(self):
        return PLACES.index(self.code)

    def public(self):
        return dict(asdict(self), tried_here=self.tried_here)


def _scans(value):
    return () if value is None else (value,) if isinstance(value, Scan) else tuple(value)


def _best(listed):
    return 'listed_' + min((item.evidence for item in listed), key=EVIDENCE.index)


def address_evidence(address, lists, scan=None):
    """What is known about one literal address. `scan` is a Scan, several of them, or None."""
    address = _literal(address)
    if not ipaddress.ip_address(address).is_global:
        return Evidence('local')
    listed, withdrawn = lists.find_address(ipaddress.ip_address(address))
    seen = []
    for item in _scans(scan):
        # A silent greeting speaks about the name, not about the address.
        rows = [probe.passed for probe in item.probes
                if probe.address == address and (probe.passed or probe.outcome in _BEFORE_NAME)]
        if rows:
            free = any(rows) and item.kind == 'cidr' and item.filtered is False
            seen.append((not free, item.finished, any(rows)))
    # The newest scan decides, but an answer while limits were off never replaces one under them.
    limited, tried, opened = max(seen, default=(False, None, False))
    code = 'passed_here' if opened else 'no_answer_here'
    if not limited:
        newest = max((item.date for item in withdrawn if item.date), default='')
        # A later test through a phone, or the person's own entry, outweighs an older removal.
        kept = [item for item in listed
                if not withdrawn or item.evidence == 'user' or item.evidence == 'sim' and item.date > newest]
        code = _best(kept) if kept else 'withdrawn' if withdrawn else 'unlisted'
    return Evidence(code, listed, withdrawn, tried, opened and not limited)


def name_evidence(name, lists, scan=None, address=None):
    """What is known about one TLS name. Scans of another server than `address` do not count."""
    name = _name(name)
    # A test through a phone covered one exact name, the official lists name whole sites.
    listed = tuple(item for item in lists.find_name(name) if item.exact or item.evidence != 'sim')
    seen = []
    for item in _scans(scan):
        if item.kind == 'sni' and (address is None or item.address == address):
            rows = [probe.passed for probe in item.probes
                    if probe.target == name and probe.outcome not in _BEFORE_NAME]
            if rows:
                seen.append((item.finished, any(rows), any(rows) and item.filtered is False))
    tried, opened, free = max(seen, default=(None, False, False))
    code = 'passed_here' if opened else 'no_answer_here' if seen else _best(listed) if listed else 'unlisted'
    return Evidence(code, listed, (), tried, free)


@dataclass(frozen=True)
class Ranked:
    node: Node
    address: Evidence
    name: Evidence | None               # None: this node sends no TLS name

    def public(self):
        return dict(node=self.node.public(), address=self.address.public(),
                    name=self.name.public() if self.name else None)


def networks(node):
    """The protocols that carry a node itself: 'tcp', 'udp' or both. Checked against Mihomo v1.19.35."""
    options = node.options
    if node.over_udp or options.get('plugin') == 'kcptun':
        return ('udp',)
    native = node.kind in ('ss', 'ssr') and options.get('udp') and not options.get('udp-over-tcp')
    return ('tcp', 'udp') if native else ('tcp',)


def rank(nodes, lists, scan=None, *, addresses=None):
    """Nodes in the order to try them under an approved list, with the reason for each.

    The address decides first, then the TLS name, port 443 and TCP. `addresses` maps a server
    name to its literal addresses; without it such a node is `unresolved`: nothing here asks DNS.
    """
    result = []
    for number, node in enumerate(nodes):
        found = [node.server] if _valid(ipaddress.ip_address, node.server) else (addresses or {}).get(node.server, ())
        known = [address_evidence(address, lists, scan) for address in found]
        place = min(known, key=lambda item: item.place, default=Evidence('unresolved'))
        name = None
        if node.security != 'none' and _valid(_name, node.sni or node.server):
            literal = found[0] if len(found) == 1 else None
            name = name_evidence(node.sni or node.server, lists, scan if literal else None, literal)
        key = (place.place, name.place if name else PLACES.index('unlisted'), node.port != 443,
               'tcp' not in networks(node), number)
        result.append((key, Ranked(node, place, name)))
    return tuple(item for _, item in sorted(result, key=lambda row: row[0]))


def _valid(check, text):
    try:
        return bool(check(text))
    except (ValueError, UnblockError):
        return False


def with_name(node, name):
    """The node with another TLS name, in the field that the core reads for this type."""
    fields = ('servername', 'sni') if node.kind in ('vless', 'vmess') else ('sni', 'servername')
    return node.replace(**{fields[0]: name, fields[1]: None})


def choose_sni(node, passed, server_names=()):
    """The same Reality node with a name that passed here and that its server accepts.

    `passed` is a Scan of this very server or a list of names. A Reality server accepts only
    its own `server-names`: give them, or only the current name can be chosen. That one
    stays when it passed.
    """
    if node.security != 'reality':
        raise UnblockError('reality_required')
    if isinstance(passed, Scan):
        if passed.kind != 'sni' or _valid(ipaddress.ip_address, node.server) and passed.address != node.server:
            raise UnblockError('scan_of_another_server')
        passed = passed.passed
    passed = [_name(name) for name in passed]
    if not passed:
        raise UnblockError('no_name_passed')
    declared = [_name(name) for name in (node.sni, *server_names) if _valid(_name, name)]
    chosen = next((name for name in declared if name in passed), None)
    if chosen is None:
        raise UnblockError('name_not_on_server', passed[0])     # one to add to `server-names` there
    return node if chosen == node.sni else with_name(node, chosen)


# --- hosting ------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Hosting:
    """How many announced /24 blocks of a provider hold a listed address: not a chance to get one."""

    id: str
    name: str
    kind: str                           # 'server': rents servers; 'cdn': only a front for a site
    site: str | None
    asns: tuple
    mixed: bool                         # the network also carries the company's own services
    blocks: int
    listed: dict                        # evidence -> number of blocks
    withdrawn: int
    passed_here: tuple                  # subnets of this provider that answered in this network
    examples: tuple                     # blocks with the strongest evidence
    date: str                           # when the provider's networks were read
    lists_date: str | None
    measured: dict | None = None        # see `MEASURED`

    @property
    def closed(self):
        """Most phones did not reach a server rented there. Then the published blocks promise too much."""
        return self.measured is not None and self.measured['opened'] * 2 < self.measured['of']

    def public(self):
        return dict(asdict(self), closed=self.closed, notes=HOSTING_NOTES)


#: One rented server of a provider tried through many phones in one hour: modems that reached it, of how many.
MEASURED = {'yandex-cloud': dict(opened=4, of=35, date='2026-12-10',
                                 origin='https://habr.com/ru/companies/redatlas/articles/1119292/')}
#: Texts belong to the interface. Each one is a documented finding, see the module docstring.
HOSTING_NOTES = ('check_the_issued_address', 'neighbour_blocks_differ', 'lists_change', 'providers_split_networks')


def _blocks(entries):
    """/24 numbers touched by IPv4 entries. A single listed address marks its block."""
    result = set()
    for entry in entries:
        network = ipaddress.ip_network(entry)
        if network.version == 4:
            result.update(range(int(network.network_address) >> 8, (int(network.broadcast_address) >> 8) + 1))
    return result


@lru_cache(maxsize=1)
def _providers():
    hosting = _data()['hosting']
    return hosting['date'], tuple((row, frozenset(_blocks(row['prefixes'].split()))) for row in hosting['providers'])


def _cidr(block):
    return f'{ipaddress.ip_address(block << 8)}/24'


def advise_hosting(lists, scan=None, *, kind=None):
    """Providers whose networks hold approved addresses, best first.

    They also hand out addresses that are not approved: test the issued one with
    `scan_cidr` from the phone before paying for more than an hour.
    """
    date, providers = _providers()
    closed = set().union(*(_blocks(s.entries) for s in lists.sources if s.kind == 'withdrawn'))
    layers = {}
    for source in lists.sources:
        if source.kind == 'subnets':
            layers.setdefault(source.evidence, set()).update(_blocks(source.entries))
    # One address answered, so a tested range wider than its /24 proves nothing about the rest.
    answered = [(probe.target, block) for item in _scans(scan) if item.kind == 'cidr' and item.filtered is not False
                for probe in item.probes if probe.passed for block in _blocks([probe.address])]
    result = []
    for row, blocks in providers:
        if kind is not None and row['kind'] != kind:
            continue
        here = tuple(dict.fromkeys(target if len(_blocks([target])) == 1 else _cidr(block)
                                   for target, block in answered if block in blocks))
        found, left = {}, set(blocks) - closed
        for evidence in EVIDENCE:
            hits = left & layers.get(evidence, set())
            if hits:
                found[evidence] = hits
                left -= hits
        if not found and not here:
            continue
        best = sorted(next(iter(found.values()), ()))
        examples = tuple(_cidr(block) for block in best[::max(1, len(best) // 6)][:6])
        result.append(Hosting(row['id'], row['name'], row['kind'], row['site'], tuple(row['asns']), row['mixed'],
                              len(blocks), {key: len(value) for key, value in found.items()},
                              len(blocks & closed), here, examples, date, lists.date, MEASURED.get(row['id'])))
    return tuple(sorted(result, key=lambda item: (-len(item.passed_here), item.closed, -item.listed.get('sim', 0),
                                                  -sum(item.listed.values()), item.id)))


def dense_ranges(provider=None):
    """Listed /24 blocks where at least half of the addresses had an HTTPS server in July 2026.

    One random address answered in 28 of 42 of them from an open network on 22 December 2026,
    so two or three probes of a block mean something. `provider` is an id of `advise_hosting`.
    """
    blocks = _blocks(_data()['dense'].split())
    if provider is not None:
        chosen = [networks for row, networks in _providers()[1] if row['id'] == provider]
        if not chosen:
            raise UnblockError('unknown_provider')
        blocks &= chosen[0]
    return tuple(_cidr(block) for block in sorted(blocks))


# --- profile ------------------------------------------------------------------------------------

def direct_domains(lists=None, *, country=True) -> tuple:
    """Domains for `profile.Options(mode='except', direct_domains=...)`; the rest uses the chain.

    The country's sites and banks refuse or question foreign addresses, so they go outside
    the tunnel. With `country=False` only listed sites and banks do. Prefer that while limits
    are on: an ordinary site of the country is closed directly then, but opens through the chain.
    """
    names = {entry for source in (Lists() if lists is None else lists).sources if source.kind == 'names'
             for entry in source.entries if source.evidence == 'user' or entry not in _ADDRESS_ECHO}
    return _outermost([*names, *_data()['banks'].split(), *(COUNTRY_ZONES if country else ())])

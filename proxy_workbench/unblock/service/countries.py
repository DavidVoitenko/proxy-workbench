"""A choice of a country instead of a server: where the known servers are, and how fast the best one there is.

The place of a server is what a check has seen, else what the seller has named, else what the country database of the application
says about its address, else a flag, a code or a name of a country in its title. A title is only a claim of its
owner, so it counts last, and nobody is connected to a stranger's server on its word: the test of a chosen country
looks where sites see the server. Nothing else is asked over the network for this.

Points of contact with the other modules: `of` gives the country of a row in the list, `only` keeps the servers of
the chosen country, `Lists` knows every server of the public lists and gives the search its next portion, and the
saved option `country` ("" is the fastest one) belongs to `start` and `auto.start`.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
from dataclasses import replace
import itertools
import json
import re
import threading
import time
from weakref import WeakKeyDictionary

from proxy_workbench.base.held import BRIEF, patiently
from ..nodes.model import UnblockError
from .jobs import action, blocking, job
from .tools import agreed

#: Names that owners of lists write, in English, Russian and Chinese. Codes that are also words of this trade (ID, IP, WS, IN, TO) need a flag.
NAMES = {
    'AE': 'emirates|uae|dubai|оаэ|эмират|阿联酋|阿拉伯', 'AL': 'albania|албани', 'AM': 'armenia|армени',
    'AR': 'argentina|аргентин|阿根廷', 'AT': 'austria|vienna|австри|奥地利',
    'AU': 'australia|sydney|австрали|澳大利亚|澳洲', 'AZ': 'azerbaijan|азербайджан',
    'BE': 'belgium|brussels|бельги|比利时', 'BG': 'bulgaria|sofia|болгари|保加利亚', 'BR': 'brazil|brasil|бразили|巴西',
    'CA': 'canada|toronto|montreal|канад|加拿大', 'CH': 'switzerland|zurich|швейцари|瑞士', 'CL': 'chile|чили|智利',
    'CN': 'china|китай', 'CY': 'cyprus|кипр', 'CZ': 'czech|prague|чехи|捷克',
    'DE': 'germany|frankfurt|berlin|германи|德国', 'DK': 'denmark|copenhagen|дани|丹麦',
    'EE': 'estonia|tallinn|эстони|爱沙尼亚', 'ES': 'spain|madrid|испани|西班牙', 'FI': 'finland|helsinki|финлянд|芬兰',
    'FR': 'france|paris|франци|法国|法國', 'GB': 'united kingdom|britain|england|london|британи|англи|英国|英國',
    'GE': 'georgia|tbilisi|грузи', 'GR': 'greece|греци|希腊', 'HK': 'hong ?kong|гонконг|香港', 'HR': 'croatia|хорвати',
    'HU': 'hungary|budapest|венгри|匈牙利', 'IE': 'ireland|dublin|ирланди|爱尔兰', 'IL': 'israel|израил|以色列',
    'IN': 'india|mumbai|инди[яи]|印度(?!尼)', 'IS': 'iceland|исланди|冰岛', 'IT': 'italy|milan|итали|意大利',
    'JP': 'japan|tokyo|osaka|япони|日本|东京', 'KR': 'korea|seoul|коре[яи]|韩国|韓國|首尔',
    'KZ': 'kazakhstan|almaty|казахстан|哈萨克斯坦', 'LT': 'lithuania|vilnius|литв|立陶宛',
    'LU': 'luxembourg|люксембург|卢森堡', 'LV': 'latvia|riga|латви|拉脱维亚', 'MD': 'moldova|молдов|摩尔多瓦',
    'MX': 'mexico|мексик|墨西哥', 'MY': 'malaysia|малайзи|马来西亚',
    'NL': 'netherlands|holland|amsterdam|нидерланд|голланди|荷兰|荷蘭', 'NO': 'norway|oslo|норвеги|挪威',
    'NZ': 'new zealand|новая зеланди|新西兰', 'PL': 'poland|warsaw|польш|波兰',
    'PT': 'portugal|lisbon|португали|葡萄牙', 'RO': 'romania|bucharest|румыни|罗马尼亚',
    'RS': 'serbia|belgrade|серби|塞尔维亚', 'RU': 'russia|moscow|росси|俄罗斯', 'SE': 'sweden|stockholm|швеци|瑞典',
    'SG': 'singapore|сингапур|新加坡|狮城', 'SI': 'slovenia|словени', 'SK': 'slovakia|словаки|斯洛伐克',
    'TH': 'thailand|таиланд|泰国', 'TR': 'turkey|turkiye|istanbul|турци|土耳其', 'TW': 'taiwan|taipei|тайван|台湾|台灣',
    'UA': 'ukraine|kyiv|kiev|украин|乌克兰',
    'US': 'united states|usa|america|new york|los angeles|chicago|dallas|miami|сша|америк|美国|美國',
    'VN': 'vietnam|вьетнам|越南', 'ZA': 'south africa|юар|南非',
}
#: Every country that a server of the public lists named in December 2026, and the others of `NAMES`. They can be found on the
#: page also before the lists are read, and when no server names them today: one that names no country may be there.
USUAL = tuple("""
    US DE NL FR JP GB SG CA HK CH FI ES SE RU PL IT BE KR TW RO BR AE AT LT EE TR UA IL AU IN BG MX CZ NO SK IE VN PT CN
    MY ZA LV HR GR MD SC TH IR AL AR KH IS HU NZ NG LK RS KZ DK PH CO EG TM NP PE BA LU CY BY VE CL ME MO LI SA MK NE EC
    JO AM ID IQ AZ GE SI""".split())
#: Two letters on a flag or in a title that are no country.
NOWHERE = frozenset({'AP', 'EU', 'UN', 'XX', 'ZZ'})
#: Servers that one search for a country looks at, and how many it may show in the list of a country.
PORTION, SHOWN = 300, 50
MORE_PORTION, MORE_WANT = 60, 8
FEW_COUNTRY = 20
ORDERS = ('speed', 'name', 'many', 'region')
_WORDS = re.compile('|'.join(f'(?P<{code}>{words})' for code, words in NAMES.items()), re.I)
_CODES = re.compile(r'(?<![A-Za-z0-9])(' + '|'.join(sorted(set(NAMES) - {'IN', 'IS', 'NO', 'BE', 'AT', 'AM'})) + r')(?![A-Za-z])')
_FLAG, _WAY = re.compile('[\U0001F1E6-\U0001F1FF]{2}'), re.compile('->|→|➜')
_PLACES = 5000                                      # Countries of servers that are remembered after a check.
_known: WeakKeyDictionary = WeakKeyDictionary()     # service -> {(node key, title): code or None}


def from_title(title):
    """The country that a title claims, or None."""
    flags = _FLAG.findall(title)
    for flag in reversed(flags) if _WAY.search(title) else flags:       # "A -> B" comes out in B.
        code = ''.join(chr(ord(sign) - 0x1F1E6 + 65) for sign in flag)
        if code not in NOWHERE:
            return code
    if word := _WORDS.search(title):
        return word.lastgroup
    code = _CODES.search(title)
    return code and code[1]


def _database(service, load=False):
    """The country database of the desktop application. Reading it takes a moment, so only `countries` does that."""
    application = service.application
    if application is None:
        return None
    if load:
        with suppress(Exception):               # A damaged or missing database only means fewer known places.
            application.geo()
    return (getattr(application, 'geo_cache', None) or (None, None))[1]


def of(service, node):
    """The country of one server as two letters, or None."""
    ident = node.key[:16]
    # Seen by a check of this proxy, noted by the search for proxies, named by the seller.
    for name in ('seen', 'countries', 'promised'):
        if found := service.private.get(name, {}).get(ident):
            return found
    cache, database = _known.setdefault(service, {}), _database(service)
    key = node.key, node.name, database is not None
    if key not in cache:
        if len(cache) > 20000:
            cache.clear()
        cache[key] = found = (database and database.lookup(node.server)) or from_title(node.name)
        return found                            # Another thread may be emptying the memory at this moment.
    return cache.get(key)


def wanted(service):
    return service.options()['country']


def moved(service, country):
    """The person chooses this country, "" for the fastest one. A server that was picked by hand before stands somewhere else
    then, and it would stay in use with the new country only written on the page.
    """
    chosen = service.private.get('selected')
    if country is None or not chosen or country == wanted(service):
        return
    try:
        place = of(service, service.find(chosen))
    except UnblockError:
        place = None
    if country != place:
        service.private.forget('selected')


def only(service, nodes, country=None):
    """The servers of the chosen country, by default the saved one. Without a choice all of them."""
    country = wanted(service) if country is None else country
    return [node for node in nodes if of(service, node) == country] if country else nodes


def known_places(service):
    """Load the country database, if this computer has one. Blocks."""
    _database(service, True)


def seen(service, places):
    """Remember where sites have seen these servers: {id: country}. The oldest are forgotten first. Blocks."""
    known = service.private.get('seen', {})
    if fresh := {ident: place for ident, place in places.items() if known.get(ident) != place}:
        old = dict.fromkeys(list(known)[:max(0, len(known) + len(fresh) - _PLACES)])
        with suppress(UnblockError):            # A full disk must not end a search.
            service.private.merge('seen', **{**old, **fresh})


def kept(service):
    """Public servers that stay in the list when other ones come: those that work here, the favourites, and those that
    have opened the sites that the person needs.
    """
    stars = {*service.private.get('stars', {}), *service.opened.order(), *service.pins.saved().values(),
             *(node.key[:16] for node in service.connection.live_main()),
             service.private.get('selected')}
    return [entry.node for entry, public in service.entries() if 'public' in entry.groups and (
        public['id'] in stars or entry.check and entry.check['ok'])]


def _banned_keys(service):
    """Full keys of public servers that the person removed or asked never to use again."""
    return service.store.unwanted() | set(service.private.get('banned', {}))


def _saved_order(service):
    order = service.private.get('country_order')
    return order if order in ORDERS else 'speed'


class Lists:
    """Every server of the public lists as they were read last. Only a few of them are tried at once.

    The servers stay in memory. The file keeps their numbers, so that the page can show them after a restart.
    """

    FRESH, AGAIN = 6 * 3600, 1800.0     # Seconds until the lists are read anew, and until a silent server has another chance.
    GONE = 24 * 3600                    # Seconds until a server is forgotten that no list names any more.

    def __init__(self, service):
        self._service, self.path = service, service.folder / 'lists.json'
        self.nodes, self.at = (), None
        self._counted = None, 0.0, {}           # The nodes that were counted last, when, and the numbers.
        self._gate, self._vain, self._saved = asyncio.Lock(), {}, None
        self._named, self._few = {}, False      # {node key: when a list has named it}. Whether most lists were silent.
        self.turn = {}                          # When "another server" has left a server: {id: time}.
        self.skip = frozenset()                 # Ids that the next search leaves out: the person wants another one.
        self._reading = False
        self._step = ''                         # '' | 'named' | 'rest'
        self._widened = False
        self._last_done = 0
        self._last_total = 0
        self._more = None                       # None or dict(country=..., done=..., total=...)
        self._more_lock = threading.Lock()
        self._found = {}                        # {node.key: dict(node=..., latency_ms=..., at=...)} found beside connection
        self._country_read = {}                 # {country: timestamp} when servers/XX.txt was last tried

    # What is in them

    @property
    def fresh(self):
        return bool(self.nodes) and self.lately(self.at)

    def lately(self, at):
        """Whether a reading at that time will do. One that got only a few of the lists is repeated soon."""
        from ..nodes import spread
        jitter = 0 if self._few else spread.jitter_seconds(self._service.spread_seed(), 'lists', spread.JITTER_SECONDS)
        return at is not None and 0 <= time.time() - at < ((self.AGAIN if self._few else self.FRESH) + jitter)

    def country_checked(self, country):
        """True if `servers/XX.txt` for `country` was already tried recently."""
        at = self._country_read.get(country)
        return at is not None and 0 <= time.time() - at < self.AGAIN

    async def read_country(self, country, *, strict=False):
        """Load `servers/XX.txt` for one country using the same mirrors and checks. Returns True if new servers were added."""
        from ..nodes import public_nodes
        code = clean(country)
        if not code or self.country_checked(code):
            return False
        self._country_read[code] = time.time()
        try:
            from proxy_workbench.delivery import fallback_sources
            source = public_nodes.fresh_country(code)
            with (public_nodes.seeded(self._service.spread_seed()),
                  public_nodes.with_fallback(fallback_sources.list_backup_roots(self._service.data))):
                found = await public_nodes.collect(
                    self._service.fetch(partial=True, strict=strict),
                    consent=True,
                    sources=[source],
                    limit=400,
                )
            fallback_sources.record_collected_lists(self._service.data, found.reports)
        except UnblockError:
            return False
        matched = [node for node in found.nodes if of(self._service, node) == code]
        if not matched:
            return False
        now = time.time()
        merged = {node.key: node for node in self.nodes}
        before = len(merged)
        for node in matched:
            merged.setdefault(node.key, node)
            self._named[node.key] = now
        self.nodes = tuple(merged.values())
        await blocking(self._save)
        return len(merged) > before

    async def read(self, early=None, *, strict=False):
        """Download the lists, unless that was done lately. What is known already stays when some do not answer.

        One slow list holds up all others. `early()`, a coroutine function, is called when some of them are here.
        `strict`: while a connection is on, only through it.
        """
        from ..nodes import public_nodes
        async with self._gate:
            if self.fresh:
                if early is not None:
                    await early()
                    await asyncio.sleep(0)
                return
            known = self.nodes
            signalled = False
            self._reading = True

            async def some(nodes):
                nonlocal signalled
                signalled = True
                self.nodes = tuple({node.key: node for node in (*known, *nodes)}.values())
                if early is not None:
                    await early()
            try:
                try:
                    from proxy_workbench.delivery import fallback_sources
                    from ..nodes import opens as opens_mod
                    with (opens_mod.with_opens(self._service.opens),
                          public_nodes.with_fallback(fallback_sources.list_backup_roots(self._service.data))):
                        found = await public_nodes.collect(self._service.fetch(partial=True, strict=strict), consent=True,
                                                           limit=public_nodes.MAX_LISTED, early=some)
                    fallback_sources.record_collected_lists(self._service.data, found.reports)
                except UnblockError:
                    if not self.nodes:
                        raise
                    return
                now = time.time()
                named = {**self._named, **dict.fromkeys((node.key for node in found.nodes), now)}
                before = () if found.complete else [node for node in known if now - named.get(node.key, 0) < self.GONE]
                self.nodes = tuple({node.key: node for node in (*before, *found.nodes)}.values())
                self._named = {node.key: named[node.key] for node in self.nodes}
                self._few = sum(report.state == 'ok' for report in found.reports) * 2 < len(found.reports)
                self.at = int(now)
                await blocking(self._save)
                if early is not None and not signalled:
                    await early()
                    await asyncio.sleep(0)
            finally:
                self._reading = False

    def _save(self):
        from ..servers.portmap import save_private
        self._saved = dict(at=self.at, counts=self._count())
        self._service.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        with suppress(OSError, UnblockError):   # Only the numbers after a restart would be missing.
            save_private(self.path, self._saved)

    def _count(self):
        """{country: number of servers}. Several keys of one server count once.

        The page asks every two seconds during a search, and there can be twenty thousand servers. So the numbers stay for a while.
        """
        nodes, at, counts = self._counted
        if nodes is self.nodes and time.monotonic() - at < 30:
            return dict(counts)
        counts, known = {}, set()
        for node in self.nodes:
            if (place := (node.server, node.port)) not in known:
                known.add(place)
                code = of(self._service, node) or ''
                counts[code] = counts.get(code, 0) + 1
        self._counted = self.nodes, time.monotonic(), counts
        return dict(counts)

    def summary(self):
        """(time of the last reading or None, {country: servers}). Under "" are those that name no country."""
        if self.nodes:
            return self.at, self._count()
        if self._saved is None:
            try:
                found = json.loads(patiently(lambda: self.path.read_text('utf-8'), BRIEF))
            except (FileNotFoundError, ValueError):
                self._saved = {}
            except OSError:
                return None, {}
            else:
                self._saved = {}
                if type(found) is dict and type(found.get('at')) is int and type(found.get('counts')) is dict:
                    self._saved = dict(at=found['at'], counts={
                        code: count for code, count in found['counts'].items()
                        if re.fullmatch('([A-Z]{2})?', code) and type(count) is int and count > 0})
        return self._saved.get('at'), self._saved.get('counts', {})

    # What the search takes from them

    def note(self, nodes):
        """These servers were looked at in vain. The next portion leaves them out."""
        place, now = self._service.network(), time.monotonic()
        for node in nodes:
            self._vain[place, node.key] = now
        while len(self._vain) > 20000:
            del self._vain[next(iter(self._vain))]

    def forgive(self, since):
        """The network itself was gone. What was looked at after that moment has another chance at once."""
        self._vain = {key: at for key, at in list(self._vain.items()) if at < since}

    def untried(self, nodes):
        place, now = self._service.network(), time.monotonic()
        return [node for node in nodes if now - self._vain.get((place, node.key), -self.AGAIN) >= self.AGAIN]

    def left(self, country):
        """(servers that are said to be there, those of them that were not looked at yet). Blocks."""
        away = _banned_keys(self._service)
        there = [node for node in self.nodes if node.key not in away and of(self._service, node) == country]
        return len({(node.server, node.port) for node in there}), len({
            (node.server, node.port) for node in self.untried(there)})

    def portion(self, country, size=PORTION, *, seed=None):
        """The next servers to look at: those that are said to be there, then those that name no country. Blocks."""
        from ..nodes import spread
        away, turns, rows = _banned_keys(self._service), {}, []
        untried = self.untried(self.nodes)
        if seed:
            untried = spread.shuffle_order(untried, lambda node: node.key, seed)
        for node in untried:
            if node.key not in away and (code := of(self._service, node)) in (country, None):
                turn = turns[node.server] = turns.get(node.server, 0) + 1
                rows.append((code is None, turn, node))     # Ten keys of one server fall silent together.
        return [row[-1] for row in sorted(rows, key=lambda row: row[:2])[:size]]

    def elsewhere(self, countries, size, *, seed=None):
        """Servers outside these countries, as the lists mix them. Blocks."""
        from ..nodes import spread
        away = _banned_keys(self._service)
        found = [node for node in self.nodes if node.key not in away and of(self._service, node) not in countries]
        if seed:
            found = spread.shuffle_order(found, lambda node: node.key, seed)
        return list(itertools.islice(found, size))


def clean(country):
    country = country.strip().upper()
    if country and not re.fullmatch('[A-Z]{2}', country):
        raise UnblockError('invalid_country')
    return country


def _rows(service):
    rows, seen = {}, set()

    def of_country(code):
        return rows.setdefault(code, dict(country=code, count=0, own=0, working=0, latency_ms=None))

    def add(code, own, check):
        row = of_country(code)
        row['count'] += 1
        row['own'] += own
        if check and check['ok']:
            row['working'] += 1
            delay = check['delay']
            if delay is not None and (row['latency_ms'] is None or delay < row['latency_ms']):
                row['latency_ms'] = delay
    allowed, looked = service.options()['allow_public'], service.private.get('seen', {})
    away = _banned_keys(service)
    for entry, public in service.entries():
        if entry.enabled and (entry.node.source == 'personal' or entry.node.key not in away) and (code := of(service, entry.node)):
            seen.add((entry.node.server, entry.node.port))
            # A stranger's server that answers is not yet one of this country: only its title says so.
            own = entry.node.source == 'personal'
            add(code, own, entry.check if own or public['id'] in looked else None)
    if allowed:
        for node in service.reserve.nodes():
            if node.key not in away and (node.server, node.port) not in seen and (code := of(service, node)):
                add(code, False, None)
        with suppress(UnblockError, OSError):   # Found by the proxy part and not taken over yet.
            for row in service.proxies.rows()[1]:
                if (row['host'], row['port']) not in seen and row.get('country'):
                    add(row['country'], False, dict(ok=True, delay=row.get('latency_ms')))
        for code, count in service.lists.summary()[1].items():
            if code:                            # The servers above come from these lists as well.
                of_country(code)['count'] = max(count, of_country(code)['count'])
    return sorted(rows.values(), key=lambda row: (not row['own'], not row['working'], row['latency_ms'] or 1e9, -row['count']))


async def _answer(service):
    await blocking(known_places, service)
    rows = await blocking(_rows, service)
    known = {row['country'] for row in rows}
    at, counts = await blocking(service.lists.summary) if service.options()['allow_public'] else (None, {})
    stale = bool(service.options()['allow_public']) and not service.lists.lately(at)
    hidden_wait = service.promise.hidden_wish() and service.shield.shown(service.connection.view())['phase'] != 'connected'
    return dict(countries=rows, usual=[code for code in USUAL if code not in known], chosen=wanted(service),
                read_at=at, unnamed=counts.get('', 0),
                due=stale and not hidden_wait,
                read_asks=stale and hidden_wait,
                order=_saved_order(service),
                banned=len(await blocking(_banned_keys, service)),
                reading=service.lists._reading)


@job('countries', wait=True)
async def countries(service, job):
    """Countries of the known servers, the person's own first, then the fastest. `usual` are worth a search.

    `count` is what the lists say, `working` and `latency_ms` are measured. `due` says that the public lists were
    not read lately: `countries.read` does that.
    """
    return await _answer(service)


@job('countries.read', key='lists', agree=(bool, False))
async def countries_read(service, job, agree):
    """Read the public lists and answer as `countries`. Only with the consent to servers of strangers."""
    agreed(service.options()['allow_public'])
    if service.limits():
        raise UnblockError('whitelist_only')    # Nothing can be downloaded in this network.
    view = service.shield.shown(service.connection.view())
    connected = view['phase'] == 'connected'
    if not connected:
        from .truth import ask_first
        ask_first(service, agree)
    # Nobody waits for these numbers, so whoever wants to stay hidden is not shown to the sites with the lists.
    await service.lists.read(strict=service.promise.hidden_wish() and (connected or not agree))
    return await _answer(service)


@job('countries.servers', wait=True, country=str)
async def servers(service, job, country):
    """The servers of one country that were looked at: the favourites first, then the working ones by speed."""
    country = clean(country)
    rows = [row for row in await blocking(service.rows) if row['country'] == country and row['enabled'] and (
        row.get('star') or row['source'] == 'personal' or row['last'] and row['last']['ok'])]
    rows.sort(key=lambda row: (not row.get('star'), not (row['last'] and row['last']['ok']), not row['country_checked'],
                               (row['last'] or {}).get('latency_ms') or 1e9))
    known, left = await blocking(service.lists.left, country)
    away = await blocking(_banned_keys, service)
    if away:
        gone = {public['id'] for entry, public in await blocking(service.entries) if entry.node.key in away}
        rows = [row for row in rows if row['source'] == 'personal' or row['id'] not in gone]
    seen_ids = {row['id'] for row in rows}
    stars = service.private.get('stars', {})
    listed = [dict(
        id=row['id'], name=row['name'] if row['source'] == 'personal' else None, own=row['source'] == 'personal',
        star=bool(row.get('star')), ok=row['last'] and row['last']['ok'],
        latency_ms=row['last'] and row['last']['latency_ms'], at=row['last'] and row['last']['at'],
        checked=row['country_checked']) for row in rows]
    for key, item in list(service.lists._found.items()):
        node = item['node']
        ident = node.key[:16]
        if key in away or ident in seen_ids or of(service, node) != country:
            continue
        seen_ids.add(ident)
        listed.append(dict(
            id=ident, name=None, own=False, star=ident in stars, ok=True,
            latency_ms=item['latency_ms'], at=item['at'], checked=True, extra=True))
    listed.sort(key=lambda row: (not row['star'], not row['ok'], not row['checked'], row['latency_ms'] or 1e9))
    can_more = bool(
        country
        and service.options()['allow_public']
        and service.promise.options()['shield'] == 'one'
        and service.connection.settings.get('shield', 'one') == 'one'
        and service.connection.steady()
        and not service.connection.captured()
        and not service.auto.running
        and (left > 0 or not service.lists.nodes or (known < FEW_COUNTRY and not service.lists.country_checked(country)))
    )
    banned = len(away)
    return dict(country=country, known=known, left=left, can_more=can_more, banned=banned, servers=listed[:SHOWN])


@action('countries.order', order=str)
def order(service, order):
    """Remember how the Countries list is ordered."""
    if order not in ORDERS:
        raise UnblockError('invalid_option')
    service.private.set(country_order=order)
    return dict(order=order)


def _find_extra(service, ident):
    """Find a server found by `countries.more` that has not yet been saved into `service.store`."""
    for key, item in list(service.lists._found.items()):
        if key[:16] == ident:
            return key, item
    return None, None


def _promote_extra(service, ident):
    """Move a server from `service.lists._found` into `service.store` so it can be selected or starred."""
    from ..connection import controller
    key, item = _find_extra(service, ident)
    if item is None:
        return None
    node = item['node']
    service.store.save_public([node], replace=False)
    service.remember([controller.Result(node, item['latency_ms'])])
    service.lists._found.pop(key, None)
    return node


@action('countries.pick', id=str)
def pick(service, id):
    """Save a server found by `countries.more` into the store and select it."""
    connection = service.connection
    running = connection.session is not None
    if (service.promise.options()['shield'] != 'one'
            or service.options()['shield'] != 'one'
            or running and connection.settings.get('shield', 'one') != 'one'):
        raise UnblockError('shield_on')
    if running and (connection.settings['chain'] or connection.settings.get('without_server')):
        raise UnblockError('not_allowed')
    extra_key, extra_item = _find_extra(service, id)
    if extra_item is not None:
        if not service.options()['allow_public'] and (not running or not connection.settings['allow_public']):
            raise UnblockError('public_nodes_need_consent')
        _promote_extra(service, id)
    else:
        service.find(id)
    before = service.previous.before()
    connection.select(id)
    service.previous.changed(before, id)
    return dict(id=id)


@action('countries.ban', id=str)
def ban(service, id):
    """Never try this public server again. It can be allowed back from the Countries page."""
    extra_key, extra_item = _find_extra(service, id)
    if extra_item is not None:
        node = extra_item['node']
        in_store = any(public['id'] == id for _, public in service.entries())
    else:
        node = service.find(id)
        in_store = True
    if node.source != 'public':
        raise UnblockError('not_allowed')
    if extra_key is not None:
        service.lists._found.pop(extra_key, None)
    was_in_session = (service.connection.session is not None and
                      id in {row['id'] for row in service.connection.session.state()['nodes']})
    service.private.merge('banned', **{node.key: int(time.time())})
    service.private.merge('stars', **{id: None})
    service.opened.drop([id])
    service.hours.drop([id])
    if in_store:
        with suppress(UnblockError):
            service.store.remove(id)
    if service.private.get('selected') == id:
        service.private.forget('selected')
    if was_in_session and not service.connection.candidates(service.connection.settings):
        service.loop.submit(service.connection.without(id))
    elif in_store or was_in_session:
        service.connection.renew()
    return dict(banned=len(_banned_keys(service)))


@action('countries.pardon')
def pardon(service):
    """Allow all servers that the person removed or asked never to use again."""
    before = len(_banned_keys(service))
    service.private.forget('banned')
    service.store.save_public([], replace=False, restore=True)
    return dict(restored=before, banned=0)


@action('countries.now')
def now(service):
    """Honest in-memory snapshot of what the service is doing right now."""
    lists, auto, sites = service.lists, service.auto, service.sites
    if auto.running and sites.busy and sites.total > 0:
        lists._last_done = min(sites.done, sites.total)
        lists._last_total = sites.total
    elif not auto.running:
        lists._last_done = lists._last_total = 0
        lists._widened = False
        lists._step = ''
    country = (auto.looked or {}).get('country') or (auto.wishes('country') if auto.running else '')
    opening = bool(auto.running and (service.connection.starting or any(row['state'] == 'chosen' for row in auto.steps)))
    reserve = any(row['action'] == 'reserve.refresh' and row['state'] == 'running' for row in service.jobs.rows())
    read_at, counts = lists.summary()
    lists_count = sum(1 for code in counts if code)
    step = 'reading' if lists._reading else ('opening' if opening else lists._step)
    more = lists._more
    return dict(reading=lists._reading, countries=lists_count, read_at=read_at, running=auto.running,
                country=country, step=step, widened=lists._widened, done=lists._last_done, total=lists._last_total,
                more=dict(more) if more else None, reserve=reserve)


def _more_candidates(service, country):
    """Untried, non-banned servers that name `country` and are not already working in the store."""
    from ..nodes import spread
    away = _banned_keys(service)
    working = {entry.node.key for entry, _ in service.entries() if entry.enabled and entry.check and entry.check['ok']}
    found = set(service.lists._found)
    untried = spread.shuffle_order(service.lists.untried(service.lists.nodes), lambda node: node.key, service.spread_seed())
    turns, rows = {}, []
    for node in untried:
        if (node.key in away or node.key in working or node.key in found
                or service.guard.bad(node) or of(service, node) != country):
            continue
        turn = turns[node.server] = turns.get(node.server, 0) + 1
        rows.append((turn, node))
    candidates = [row[-1] for row in sorted(rows, key=lambda row: row[0])[:MORE_PORTION]]
    return service.shield.unseen(candidates)


@job('countries.more', key='countries_more', country=str)
async def more(service, job, country):
    """Search for more working servers that name `country` beside a running connection without touching it."""
    from ..connection import controller, runtime
    from ..nodes import profile
    from . import sites as service_sites
    country = clean(country)
    if not country:
        raise UnblockError('invalid_country')
    agreed(service.options()['allow_public'])
    if (service.promise.options()['shield'] != 'one'
            or service.options()['shield'] != 'one'
            or service.connection.settings.get('shield', 'one') != 'one'):
        raise UnblockError('shield_on')
    if not service.connection.steady():
        raise UnblockError('not_running')
    if service.connection.captured():
        raise UnblockError('not_allowed')
    if service.auto.running:
        raise UnblockError('busy')
    if not service.lists.nodes:
        await service.lists.read(strict=service.promise.hidden_wish())
    await blocking(known_places, service)
    known, _ = await blocking(service.lists.left, country)
    if known < FEW_COUNTRY:
        await service.lists.read_country(country, strict=service.promise.hidden_wish())
    candidates = await blocking(_more_candidates, service, country)
    if not candidates:
        return dict(country=country, found=0, checked=0, left=0)
    settings = {**service.options(), 'country': country, 'allow_public': True}
    if service.promise.hidden():
        settings['hide_address'] = True
    options = service.connection.options(settings)
    needed = service.sites.ours({**settings, 'needed': list(settings['must_open'] or service_sites.blocked_sites.SITES)})
    need_exit = service.exits.needed(settings)
    own = await service.exits.own() if need_exit else None
    hidden = service.exits.beside_the_sites(settings)
    here = service.exits.here()
    initial_session = service.connection.session
    progress = dict(country=country, done=0, total=len(candidates))
    service.lists._more = progress
    job.progress(0, len(candidates))

    def stopped():
        conn = service.connection
        return (job.stopped() or service.auto.running or conn.stopping
                or conn.session is None or conn.session is not initial_session or conn.captured())

    def search():
        lock = threading.Lock()
        done, places, good, failed, delays = 0, {}, [], [], {}

        while not service.lists._more_lock.acquire(timeout=0.05):
            if stopped():
                raise UnblockError('cancelled')
        try:
            def on_check(row):
                nonlocal done
                with lock:
                    done += 1
                    current = min(done, len(candidates))
                    progress['done'] = current
                    if row.ok:
                        delays[row.node.key] = row.delay
                    elif row.code != 'not_checked':
                        failed.append(row.node)
                job.progress(current, len(candidates))

            def on_result(row):
                if isinstance(row, service_sites.Seen):
                    if row.address:
                        service.exits.keep((row.node,), *row.address, here)
                    exit_ok = not need_exit or (
                        bool(row.address) and service.exits.verdict(settings, own)(row.node, row.address[0]) is None)
                    with lock:
                        if row.place is not None:
                            places[row.node.key[:16]] = row.place
                        if row.ok and exit_ok:
                            good.append(row.node)
                        else:
                            failed.append(row.node)
                else:
                    with lock:
                        failed.append(row.node)

            dns = None
            with suppress(UnblockError):
                probe_options = replace(options, lan=False) if options.lan else options
                dns = runtime.Session._resolver(profile.build(candidates, probe_options, mixed_port=1, control_port=2, secret='-'))
            url = {'url': service.extra['test_url']} if 'test_url' in service.extra else {}
            spoken = {}
            with service.sites._noted(spoken), controller.Cores(service.data) as cores:
                rows = controller.check(service.data, candidates, want=24, dns=dns, cancelled=stopped,
                                        on_result=on_check, cores=cores, spoken=spoken, **url)
                alive = [row.node for row in controller.rank(rows, seed=service.spread_seed()) if row.ok]
                if alive and not stopped():
                    scan = service_sites._Scan(cores, list(needed), timeout=8.0, want=MORE_WANT, dns=dns,
                                               cancelled=stopped, on_result=on_result, on_site=lambda *_: None,
                                               network=service.sites.network, country=country, hidden=hidden)
                    scan.spoken = spoken
                    scan.run(alive)
            if stopped():
                raise UnblockError('cancelled')
            if failed:
                service.lists.note(failed)
            if places:
                seen(service, places)
            checked_at = int(time.time())
            for node in good:
                service.lists._found[node.key] = dict(node=node, latency_ms=delays.get(node.key), at=checked_at)
            while len(service.lists._found) > 200:
                del service.lists._found[next(iter(service.lists._found))]
            return dict(country=country, found=len(good), checked=done, left=service.lists.left(country)[1])
        finally:
            service.lists._more_lock.release()

    try:
        return await blocking(search)
    finally:
        if service.lists._more is progress:
            service.lists._more = None


@action('countries.star', id=str, on=bool)
def star(service, id, on):
    """A favourite is tried before all others, and it stays when other public servers come."""
    if on:
        _promote_extra(service, id)
        service.find(id)
    service.private.merge('stars', **{id: int(time.time()) if on else None})


@job('countries.other', key='other', wait=True)
async def other(service, job):
    """Go on through another working server of the same country. The present one stays when there is none.

    The session keeps a few servers that have passed the same test, so nothing is searched for here. With two servers
    it is another pair, and with Tor there is nothing to choose from.
    """
    connection = service.connection
    while connection.session is not None and (connection.starting or connection._turn.locked()):
        await asyncio.sleep(.05)                # The change before this one is still on its way.
    if not connection.steady():
        raise UnblockError('not_running')
    if connection.settings.get('pairs'):
        async with service.auto._gate:
            await service.auto.other_pair()
        return dict(way=service.auto.way)
    if service.options()['shield'] != 'one':
        raise UnblockError('shield_on')
    state = connection.session.state()
    current, place, turn = state['current'], {row['id']: row['country'] for row in service.rows()}, service.lists.turn
    if current is None:
        raise UnblockError('no_other_server')
    turn[current['id']] = time.monotonic()
    stars, chosen = service.private.get('stars', {}), wanted(service)
    rows = [row for row in state['nodes'] if row['id'] != current['id'] and row['code'] is None
            and row['delay'] is not None and (not chosen or place.get(row['id']) == chosen)]
    if not rows:
        service.lists.skip = frozenset({current['id']})     # The search that follows looks for another one.
        raise UnblockError('no_other_server')
    # The one that was not used for the longest time, a favourite before the others, then the fastest.
    row = min(rows, key=lambda row: (turn.get(row['id'], 0.0), row['id'] not in stars, row['delay']))
    before = service.previous.before()
    connection.select(row['id'])
    service.previous.changed(before, row['id'])
    return dict(id=row['id'], country=place.get(row['id']), latency_ms=row['delay'])


@job('site_countries.find', key='site_country', country=str)
async def find_for_site(service, job, country):
    """Find and verify a working server for one country rule using the same checks as the main connection."""
    from ..connection import controller, runtime
    from ..nodes import profile
    from . import rules as service_rules, sites as service_sites
    country = clean(country)
    if not country:
        raise UnblockError('invalid_country')
    connection = service.connection
    settings = service_rules._wishes(service, connection.settings if connection.session is not None else None)
    reason = service_rules.site_countries_waits(service, settings)
    if reason in ('shield', 'tor'):
        raise UnblockError('shield_on')
    if reason is not None:
        raise UnblockError('not_allowed')
    if country in settings['avoid_countries']:
        raise UnblockError('countries_avoided')
    if connection.captured() or settings['kill_switch'] or service.promise.closed_wish() or service.guard.holds:
        raise UnblockError('not_allowed')
    if service.auto.running:
        raise UnblockError('busy')
    generation = connection.generation
    allow_public = bool(settings['allow_public'])
    weak = connection.settings.get('weak_link') if connection.session is not None else settings['weak_link']

    def stopped():
        now = service.options()
        return (job.stopped() or service.auto.running or connection.stopping or connection.starting
                or generation != connection.generation or connection.captured() or service.guard.holds
                or service.promise.closed_wish() or now['kill_switch'] or country in now['avoid_countries']
                or allow_public and not now['allow_public']
                or now['strict_network'] and not settings['strict_network']
                or now['checked_only'] and not settings['checked_only'])

    def ensure_allowed():
        if stopped():
            raise UnblockError('cancelled')

    ensure_allowed()
    await blocking(known_places, service)

    def gather():
        away = _banned_keys(service)
        seen_map = service.private.get('seen', {})
        items, keys = [], set()
        for entry, public in service.entries():
            node = entry.node
            if not entry.enabled or node.key in keys or node.key in away:
                continue
            if service.guard.bad(node):
                continue
            if node.source == 'personal':
                if of(service, node) == country and not (entry.check and entry.check['ok'] and public['id'] in seen_map):
                    items.append(node)
                    keys.add(node.key)
            elif allow_public and of(service, node) == country and seen_map.get(public['id']) != country:
                items.append(node)
                keys.add(node.key)
        return items, keys

    candidates, have = await blocking(gather)
    if allow_public and len(candidates) < 8:
        if not service.lists.nodes:
            ensure_allowed()
            await service.lists.read(strict=service.promise.hidden_wish())
        known, _ = await blocking(service.lists.left, country)
        if known < FEW_COUNTRY:
            ensure_allowed()
            await service.lists.read_country(country, strict=service.promise.hidden_wish())
        extra = await blocking(_more_candidates, service, country)
        for node in extra:
            if node.key not in have:
                candidates.append(node)
                have.add(node.key)
    from .connection import is_warp
    ensure_allowed()
    candidates = service_rules.allowed(service, candidates, dict(settings, game_mode=False))
    candidates = [node for node in candidates if not profile.is_local(node.server) and not is_warp(node)]
    candidates = service.shield.unseen(candidates[:MORE_PORTION])
    if not candidates:
        return dict(country=country, found=0, checked=0, need_public=not allow_public)

    assigned = [site for site, code in (settings.get('site_countries') or {}).items() if code == country]
    reserved = service.pins._expanded(service.pins.saved())
    needed = list(service_sites.main_sites(assigned[:service_sites.MAX_SITES], reserved))
    probe_settings = {**settings, 'country': country, 'site_countries': {}}
    options = service.connection.options(probe_settings)
    progress_total = len(candidates)
    job.progress(0, progress_total)

    def search():
        lock = threading.Lock()
        done, places, good, failed, checked_rows = 0, {}, [], [], []
        while not service.lists._more_lock.acquire(timeout=0.05):
            if stopped():
                raise UnblockError('cancelled')
        try:
            def on_check(row):
                nonlocal done
                with lock:
                    done += 1
                    checked_rows.append(row)
                    if not row.ok and row.code != 'not_checked':
                        failed.append(row.node)
                job.progress(min(done, progress_total), progress_total)

            def on_result(row):
                if isinstance(row, service_sites.Seen):
                    service.sites.note(row.node, row.sites)
                    with lock:
                        if row.place is not None:
                            places[row.node.key[:16]] = row.place
                        if row.ok:
                            good.append(row.node)
                        else:
                            failed.append(row.node)
                else:
                    with lock:
                        failed.append(row.node)

            dns = None
            with suppress(UnblockError):
                probe_options = replace(options, lan=False) if options.lan else options
                dns = runtime.Session._resolver(profile.build(candidates, probe_options, mixed_port=1, control_port=2, secret='-'))
            url = {'url': service.extra['test_url']} if 'test_url' in service.extra else {}
            if weak:
                url['timeout'] = 12.0
            spoken = {}
            ensure_allowed()
            with service.sites._noted(spoken), controller.Cores(service.data) as cores:
                rows = controller.check(service.data, candidates, want=8, dns=dns, cancelled=stopped,
                                        on_result=on_check, cores=cores, spoken=spoken, **url)
                alive = [row.node for row in controller.rank(rows, seed=service.spread_seed()) if row.ok]
                if alive and not stopped():
                    scan = service_sites._Scan(cores, needed, timeout=12.0 if weak else 8.0, want=2, dns=dns,
                                               cancelled=stopped, on_result=on_result, on_site=lambda *_: None,
                                               network=service.sites.network, country=country)
                    scan.spoken = spoken
                    scan.run(alive)
            if stopped():
                raise UnblockError('cancelled')
            if checked_rows:
                service.remember(checked_rows)
            if places:
                seen(service, places)
            if failed:
                service.lists.note(failed)
            public_good = [node for node in good if node.source == 'public']
            if public_good:
                service.store.save_public(public_good, replace=False)
                service.remember([row for row in checked_rows if row.node.key in {node.key for node in public_good}])
            if good and service.connection.session is not None:
                service.connection.renew()
            return dict(country=country, found=len(good), checked=done, need_public=False)
        finally:
            service.lists._more_lock.release()

    return await blocking(search)

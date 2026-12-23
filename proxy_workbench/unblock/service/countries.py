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
import itertools
import json
import re
import time
from weakref import WeakKeyDictionary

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
PORTION, SHOWN = 300, 12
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
    """Public servers that stay in the list when other ones come: those that work here, and the favourites."""
    stars = service.private.get('stars', {})
    return [entry.node for entry, public in service.entries() if 'public' in entry.groups and (
        public['id'] in stars or entry.check and entry.check['ok'])]


class Lists:
    """Every server of the public lists as they were read last. Only a few of them are tried at once.

    The servers stay in memory. The file keeps their numbers, so that the page can show them after a restart.
    """

    FRESH, AGAIN = 6 * 3600, 1800.0     # Seconds until the lists are read anew, and until a silent server has another chance.
    GONE = 24 * 3600                    # Seconds until a server is forgotten that no list names any more.

    def __init__(self, service):
        self._service, self.path = service, service.folder / 'lists.json'
        self.nodes, self.at = (), None
        self._gate, self._vain, self._saved = asyncio.Lock(), {}, None
        self._named, self._few = {}, False      # {node key: when a list has named it}. Whether most lists were silent.
        self.turn = {}                          # When "another server" has left a server: {id: time}.
        self.skip = frozenset()                 # Ids that the next search leaves out: the person wants another one.

    # What is in them

    @property
    def fresh(self):
        return bool(self.nodes) and self.lately(self.at)

    def lately(self, at):
        """Whether a reading at that time will do. One that got only a few of the lists is repeated soon."""
        return at is not None and 0 <= time.time() - at < (self.AGAIN if self._few else self.FRESH)

    async def read(self, early=None, *, strict=False):
        """Download the lists, unless that was done lately. What is known already stays when some do not answer.

        One slow list holds up all others. `early()`, a coroutine function, is called when some of them are here.
        `strict`: while a connection is on, only through it.
        """
        from ..nodes import public_nodes
        async with self._gate:
            if self.fresh:
                return
            known = self.nodes

            async def some(nodes):
                self.nodes = tuple({node.key: node for node in (*known, *nodes)}.values())
                if early is not None:
                    await early()
            try:
                found = await public_nodes.collect(self._service.fetch(partial=True, strict=strict), consent=True,
                                                   limit=public_nodes.MAX_LISTED, early=some)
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

    def _save(self):
        from ..servers.portmap import save_private
        self._saved = dict(at=self.at, counts=self._count())
        self._service.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        with suppress(OSError, UnblockError):   # Only the numbers after a restart would be missing.
            save_private(self.path, self._saved)

    def _count(self):
        """{country: number of servers}. Several keys of one server count once."""
        counts, known = {}, set()
        for node in self.nodes:
            if (place := (node.server, node.port)) not in known:
                known.add(place)
                code = of(self._service, node) or ''
                counts[code] = counts.get(code, 0) + 1
        return counts

    def summary(self):
        """(time of the last reading or None, {country: servers}). Under "" are those that name no country."""
        if self.nodes:
            return self.at, self._count()
        if self._saved is None:
            self._saved = {}
            with suppress(OSError, ValueError):
                found = json.loads(self.path.read_text('utf-8'))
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
        there = [node for node in self.nodes if of(self._service, node) == country]
        return len({(node.server, node.port) for node in there}), len({
            (node.server, node.port) for node in self.untried(there)})

    def portion(self, country, size=PORTION):
        """The next servers to look at: those that are said to be there, then those that name no country. Blocks."""
        away, turns, rows = self._service.store.unwanted(), {}, []
        for node in self.untried(self.nodes):
            if node.key not in away and (code := of(self._service, node)) in (country, None):
                turn = turns[node.server] = turns.get(node.server, 0) + 1
                rows.append((code is None, turn, node))     # Ten keys of one server fall silent together.
        return [row[-1] for row in sorted(rows, key=lambda row: row[:2])[:size]]

    def elsewhere(self, countries, size):
        """Servers outside these countries, as the lists mix them. Blocks."""
        away = self._service.store.unwanted()
        found = (node for node in self.nodes if node.key not in away and of(self._service, node) not in countries)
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
    for entry, public in service.entries():
        if entry.enabled and (code := of(service, entry.node)):
            seen.add((entry.node.server, entry.node.port))
            # A stranger's server that answers is not yet one of this country: only its title says so.
            own = entry.node.source == 'personal'
            add(code, own, entry.check if own or public['id'] in looked else None)
    if allowed:
        for node in service.reserve.nodes():
            if (node.server, node.port) not in seen and (code := of(service, node)):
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
    return dict(countries=rows, usual=[code for code in USUAL if code not in known], chosen=wanted(service),
                read_at=at, unnamed=counts.get('', 0),
                due=bool(service.options()['allow_public']) and not service.lists.lately(at))


@job('countries', wait=True)
async def countries(service, job):
    """Countries of the known servers, the person's own first, then the fastest. `usual` are worth a search.

    `count` is what the lists say, `working` and `latency_ms` are measured. `due` says that the public lists were
    not read lately: `countries.read` does that.
    """
    return await _answer(service)


@job('countries.read', key='lists')
async def countries_read(service, job):
    """Read the public lists and answer as `countries`. Only with the consent to servers of strangers."""
    agreed(service.options()['allow_public'])
    if service.limits():
        raise UnblockError('whitelist_only')    # Nothing can be downloaded in this network.
    # Nobody waits for these numbers, so whoever wants to stay hidden is not shown to the sites with the lists.
    await service.lists.read(strict=service.options()['hide_address'])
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
    return dict(country=country, known=known, left=left, servers=[dict(
        id=row['id'], name=row['name'] if row['source'] == 'personal' else None, own=row['source'] == 'personal',
        star=bool(row.get('star')), ok=row['last'] and row['last']['ok'],
        latency_ms=row['last'] and row['last']['latency_ms'], at=row['last'] and row['last']['at'],
        checked=row['country_checked']) for row in rows[:SHOWN]])


@action('countries.star', id=str, on=bool)
def star(service, id, on):
    """A favourite is tried before all others, and it stays when other public servers come."""
    if on:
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
    connection.select(row['id'])
    return dict(id=row['id'], country=place.get(row['id']), latency_ms=row['delay'])

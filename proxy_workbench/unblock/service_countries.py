"""A choice of a country instead of a server: where the known servers are, and how fast the best one there is.

The place of a server is what a check has seen, else what the seller has named, else what the country database of the application
says about its address, else a flag, a code or a name of a country in its title. A title is only a claim of its
owner, so it counts last. Nothing is asked over the network for this.

Points of contact with the other modules: `of` gives the country of a row in the list, `only` keeps the servers of
the chosen country, and the saved option `country` ("" is the fastest one) belongs to `start` and `auto.start`.
"""
from __future__ import annotations

from contextlib import suppress
import re
from weakref import WeakKeyDictionary

from .model import UnblockError
from .service_jobs import blocking, job

#: Names that owners of lists write. Codes that are also words of this trade (ID, IP, WS, IN, TO) need a flag.
NAMES = {
    'AE': 'emirates|uae|dubai|оаэ|эмират', 'AL': 'albania|албани', 'AM': 'armenia|армени', 'AR': 'argentina|аргентин',
    'AT': 'austria|vienna|австри', 'AU': 'australia|sydney|австрали', 'AZ': 'azerbaijan|азербайджан',
    'BE': 'belgium|brussels|бельги', 'BG': 'bulgaria|sofia|болгари', 'BR': 'brazil|brasil|бразили',
    'CA': 'canada|toronto|montreal|канад', 'CH': 'switzerland|zurich|швейцари', 'CL': 'chile|чили',
    'CN': 'china|китай', 'CY': 'cyprus|кипр', 'CZ': 'czech|prague|чехи', 'DE': 'germany|frankfurt|berlin|германи',
    'DK': 'denmark|copenhagen|дани', 'EE': 'estonia|tallinn|эстони', 'ES': 'spain|madrid|испани',
    'FI': 'finland|helsinki|финлянд', 'FR': 'france|paris|франци', 'GB': 'united kingdom|britain|england|london|британи|англи',
    'GE': 'georgia|tbilisi|грузи', 'GR': 'greece|греци', 'HK': 'hong ?kong|гонконг', 'HR': 'croatia|хорвати',
    'HU': 'hungary|budapest|венгри', 'IE': 'ireland|dublin|ирланди', 'IL': 'israel|израил', 'IN': 'india|mumbai|инди[яи]',
    'IS': 'iceland|исланди', 'IT': 'italy|milan|итали', 'JP': 'japan|tokyo|osaka|япони', 'KR': 'korea|seoul|коре[яи]',
    'KZ': 'kazakhstan|almaty|казахстан', 'LT': 'lithuania|vilnius|литв', 'LU': 'luxembourg|люксембург',
    'LV': 'latvia|riga|латви', 'MD': 'moldova|молдов', 'MX': 'mexico|мексик', 'MY': 'malaysia|малайзи',
    'NL': 'netherlands|holland|amsterdam|нидерланд|голланди', 'NO': 'norway|oslo|норвеги', 'NZ': 'new zealand|новая зеланди',
    'PL': 'poland|warsaw|польш', 'PT': 'portugal|lisbon|португали', 'RO': 'romania|bucharest|румыни', 'RS': 'serbia|belgrade|серби',
    'RU': 'russia|moscow|росси', 'SE': 'sweden|stockholm|швеци', 'SG': 'singapore|сингапур', 'SI': 'slovenia|словени',
    'SK': 'slovakia|словаки', 'TH': 'thailand|таиланд', 'TR': 'turkey|turkiye|istanbul|турци', 'TW': 'taiwan|taipei|тайван',
    'UA': 'ukraine|kyiv|kiev|украин', 'US': 'united states|usa|america|new york|los angeles|chicago|dallas|miami|сша|америк',
    'VN': 'vietnam|вьетнам', 'ZA': 'south africa|юар',
}
#: Where free servers are found most often. Offered before the application knows any server.
USUAL = ('NL', 'DE', 'US', 'FR', 'GB', 'FI', 'PL', 'SE', 'SG', 'JP', 'CA', 'TR')
_WORDS = re.compile('|'.join(f'(?P<{code}>{words})' for code, words in NAMES.items()), re.I)
_CODES = re.compile(r'(?<![A-Za-z0-9])(' + '|'.join(sorted(set(NAMES) - {'IN', 'IS', 'NO', 'BE', 'AT', 'AM'})) + r')(?![A-Za-z])')
_FLAG = re.compile('[\U0001F1E6-\U0001F1FF]{2}')
_known: WeakKeyDictionary = WeakKeyDictionary()     # service -> {(node key, title): code or None}


def from_title(title):
    """The country that a title claims, or None."""
    if flag := _FLAG.search(title):
        return ''.join(chr(ord(sign) - 0x1F1E6 + 65) for sign in flag[0])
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
        cache[key] = (database and database.lookup(node.server)) or from_title(node.name)
    return cache[key]


def wanted(service):
    return service.options()['country']


def only(service, nodes, country=None):
    """The servers of the chosen country, by default the saved one. Without a choice all of them."""
    country = wanted(service) if country is None else country
    return [node for node in nodes if of(service, node) == country] if country else nodes


def clean(country):
    country = country.strip().upper()
    if country and not re.fullmatch('[A-Z]{2}', country):
        raise UnblockError('invalid_country')
    return country


def _rows(service):
    rows, seen = {}, set()

    def add(code, own, check):
        row = rows.setdefault(code, dict(country=code, count=0, own=0, working=0, latency_ms=None))
        row['count'] += 1
        row['own'] += own
        if check and check['ok']:
            row['working'] += 1
            delay = check['delay']
            if delay is not None and (row['latency_ms'] is None or delay < row['latency_ms']):
                row['latency_ms'] = delay
    allowed = service.options()['allow_public']
    for entry, _ in service.entries():
        if entry.enabled and (code := of(service, entry.node)):
            seen.add((entry.node.server, entry.node.port))
            add(code, entry.node.source == 'personal', entry.check)
    if allowed:
        for node in service.reserve.nodes():
            if (node.server, node.port) not in seen and (code := of(service, node)):
                add(code, False, None)
        with suppress(UnblockError, OSError):   # Found by the proxy part and not taken over yet.
            for row in service.proxies.rows()[1]:
                if (row['host'], row['port']) not in seen and row.get('country'):
                    add(row['country'], False, dict(ok=True, delay=row.get('latency_ms')))
    return sorted(rows.values(), key=lambda row: (not row['own'], not row['working'], row['latency_ms'] or 1e9, -row['count']))


@job('countries', wait=True)
async def countries(service, job):
    """Countries of the known servers, the person's own first, then the fastest. `usual` are worth a search."""
    await blocking(_database, service, True)
    rows = await blocking(_rows, service)
    known = {row['country'] for row in rows}
    return dict(countries=rows, usual=[code for code in USUAL if code not in known], chosen=wanted(service))

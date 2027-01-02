"""A voluntary report without personal data: which ways out worked on one operator this week.

Every value comes from a closed list in this file: the operator, a large region if
the person wants to name it, mobile or home, the week, and a result for each way.
There is no field for an address, a server, a domain, a name or a device, and no
free text, so nothing else can be written down even by mistake. `audit` proves it
for one report, and every function that hands a report out runs it first.

The report is a short plain text. The person reads the same characters that will
leave the computer and then chooses the way: a file, a QR code or a public GitHub
issue. Nothing in this module opens a connection.
"""
from __future__ import annotations

from collections import Counter
from contextlib import suppress
from dataclasses import dataclass, field, fields
from datetime import datetime, timedelta, timezone
import ipaddress
import os
from pathlib import Path
import secrets
from statistics import median
from urllib.parse import quote, urlencode

from proxy_workbench.base.branding import PROJECT_URL
from ..nodes.model import UnblockError


TITLE = 'Proxy Workbench field report 1'
MAX_TEXT = 4096

#: Countries where the state is regularly reported to block sites or VPN. Very small
#: ones are left out on purpose: one report from there would point at a few people.
COUNTRIES = {
    'ae': 'United Arab Emirates', 'az': 'Azerbaijan', 'by': 'Belarus', 'cn': 'China', 'cu': 'Cuba', 'eg': 'Egypt',
    'et': 'Ethiopia', 'iq': 'Iraq', 'ir': 'Iran', 'kg': 'Kyrgyzstan', 'kz': 'Kazakhstan', 'mm': 'Myanmar',
    'pk': 'Pakistan', 'ru': 'Russia', 'sa': 'Saudi Arabia', 'sd': 'Sudan', 'sy': 'Syria', 'th': 'Thailand',
    'tj': 'Tajikistan', 'tm': 'Turkmenistan', 'tr': 'Turkey', 'ug': 'Uganda', 'uz': 'Uzbekistan', 've': 'Venezuela',
    'vn': 'Vietnam', 'ye': 'Yemen',
}

#: Large operators only. A small local provider would narrow the report down to a
#: street, so its customers choose `<country>-other`, which exists for every country.
#: Who is large, for the countries added on 30 December 2026: networks with about a twentieth of the people online or
#: more in https://stats.labs.apnic.net/cgi-bin/aspop?c=AZ (one such page for every country), and the nationwide mobile
#: operators of https://en.wikipedia.org/wiki/List_of_mobile_network_operators_in_the_Middle_East_and_Africa and its
#: neighbours for Asia, Europe and the Americas. Internet from satellites is left out on purpose, although many use it in
#: a few of these countries: the dish itself is forbidden in some of them.
OPERATORS = {
    'ae-du': 'du', 'ae-etisalat': 'e& (Etisalat)',
    'az-azercell': 'Azercell', 'az-azeronline': 'AzerOnline', 'az-aztelekom': 'Aztelekom', 'az-bakcell': 'Bakcell',
    'az-katv1': 'KATV1', 'az-nar': 'Nar', 'az-uninet': 'Uninet',
    'by-a1': 'A1', 'by-beltelecom': 'Beltelecom', 'by-life': 'life:)', 'by-mts': 'MTS',
    'cn-mobile': 'China Mobile', 'cn-telecom': 'China Telecom', 'cn-unicom': 'China Unicom',
    'cu-etecsa': 'ETECSA, Cubacel',
    'eg-etisalat': 'e& (Etisalat)', 'eg-orange': 'Orange', 'eg-vodafone': 'Vodafone', 'eg-we': 'WE (Telecom Egypt)',
    'et-ethiotelecom': 'Ethio Telecom', 'et-safaricom': 'Safaricom Ethiopia',
    'iq-asiacell': 'Asiacell', 'iq-earthlink': 'EarthLink', 'iq-hulum': 'Hulum', 'iq-korek': 'Korek',
    'iq-newroz': 'Newroz Telecom', 'iq-zain': 'Zain',
    'ir-asiatech': 'AsiaTech', 'ir-irancell': 'Irancell', 'ir-mci': 'Hamrah-e Aval (MCI)', 'ir-mobinnet': 'MobinNet',
    'ir-rightel': 'RighTel', 'ir-shatel': 'Shatel', 'ir-tci': 'Mokhaberat (TCI)',
    'kg-beeline': 'Beeline', 'kg-kyrgyztelecom': 'Kyrgyztelecom', 'kg-mega': 'MegaCom', 'kg-o': 'O!',
    'kg-saima': 'Saima Telecom',
    'kz-beeline': 'Beeline', 'kz-kazakhtelecom': 'Kazakhtelecom', 'kz-kcell': 'Kcell, activ',
    'kz-tele2': 'Tele2, Altel',
    'mm-atom': 'ATOM', 'mm-mpt': 'MPT', 'mm-mytel': 'Mytel', 'mm-ooredoo': 'Ooredoo',
    'pk-jazz': 'Jazz', 'pk-ptcl': 'PTCL', 'pk-ufone': 'Ufone', 'pk-zong': 'Zong',
    'ru-beeline': 'Beeline', 'ru-domru': 'Dom.ru (ER-Telecom)', 'ru-megafon': 'MegaFon', 'ru-mgts': 'MGTS',
    'ru-mts': 'MTS', 'ru-rostelecom': 'Rostelecom', 'ru-t2': 'T2', 'ru-ttk': 'TTK', 'ru-yota': 'Yota',
    'sa-mobily': 'Mobily', 'sa-salam': 'Salam', 'sa-stc': 'stc', 'sa-zain': 'Zain',
    'sd-mtn': 'MTN', 'sd-sudani': 'Sudani (Sudatel)', 'sd-zain': 'Zain',
    'sy-syriatel': 'Syriatel', 'sy-telecom': 'Syrian Telecom', 'sy-zain': 'Zain Syria (formerly MTN)',
    'th-3bb': '3BB', 'th-ais': 'AIS', 'th-nt': 'NT (National Telecom)', 'th-true': 'True, dtac',
    'tj-babilon': 'Babilon', 'tj-megafon': 'MegaFon', 'tj-tcell': 'Tcell', 'tj-tojiktelecom': 'Tojiktelecom',
    'tj-zet': 'ZET-Mobile',
    'tm-tmcell': 'TMCELL (Altyn Asyr)', 'tm-turkmentelecom': 'Turkmentelecom',
    'tr-superonline': 'Turkcell Superonline', 'tr-turkcell': 'Turkcell', 'tr-turknet': 'TurkNet',
    'tr-turksat': 'Turksat Kablonet', 'tr-turktelekom': 'Turk Telekom', 'tr-vodafone': 'Vodafone',
    'ug-airtel': 'Airtel', 'ug-mtn': 'MTN',
    'uz-beeline': 'Beeline', 'uz-mobiuz': 'Mobiuz', 'uz-ucell': 'Ucell', 'uz-uztelecom': 'Uztelecom, Uzmobile',
    've-cantv': 'CANTV, Movilnet', 've-digitel': 'Digitel', 've-fibex': 'Fibex', 've-inter': 'Inter',
    've-movistar': 'Movistar', 've-netuno': 'NetUno',
    'vn-fpt': 'FPT', 'vn-mobifone': 'MobiFone', 'vn-vietnamobile': 'Vietnamobile', 'vn-viettel': 'Viettel',
    'vn-vnpt': 'VNPT, VinaPhone',
    'ye-sabafon': 'Sabafon', 'ye-yemenmobile': 'Yemen Mobile', 'ye-yemennet': 'YemenNet', 'ye-you': 'YOU',
    **{f'{code}-other': 'Other' for code in COUNTRIES},
}

#: Parts of the largest countries, millions of people each. Optional.
REGIONS = {
    'cn-central-south': 'Central and South', 'cn-east': 'East', 'cn-north': 'North', 'cn-northeast': 'Northeast',
    'cn-northwest': 'Northwest', 'cn-southwest': 'Southwest',
    'ir-1': 'Tehran, Alborz, Qazvin, Mazandaran, Semnan, Golestan, Qom',
    'ir-2': 'Isfahan, Fars, Bushehr, Chaharmahal and Bakhtiari, Hormozgan, Kohgiluyeh and Boyer-Ahmad',
    'ir-3': 'East and West Azerbaijan, Ardabil, Zanjan, Gilan, Kurdistan',
    'ir-4': 'Kermanshah, Ilam, Lorestan, Hamadan, Markazi, Khuzestan',
    'ir-5': 'Razavi, North and South Khorasan, Kerman, Yazd, Sistan and Baluchestan',
    'ru-central': 'Central', 'ru-far-east': 'Far East', 'ru-north-caucasus': 'North Caucasus',
    'ru-northwest': 'Northwest', 'ru-siberia': 'Siberia', 'ru-south': 'South', 'ru-ural': 'Ural', 'ru-volga': 'Volga',
    'tr-aegean': 'Aegean', 'tr-black-sea': 'Black Sea', 'tr-central': 'Central Anatolia',
    'tr-east': 'Eastern Anatolia', 'tr-marmara': 'Marmara', 'tr-mediterranean': 'Mediterranean',
    'tr-southeast': 'Southeastern Anatolia',
}

NETWORKS = ('mobile', 'home')
WHITELIST = ('on', 'off', 'unknown')

#: Built-in strategies of `desync_strategy`. A strategy made by the person is not reported.
_STRATEGIES = ('split', 'split-first', 'segments', 'disorder', 'records', 'records-split', 'oob',
               'records-disorder', 'records-oob', 'records-segments')
_BRIDGES = ('vanilla', 'obfs4', 'webtunnel', 'snowflake', 'meek_lite')

#: Ways out, in the order in which a report lists them.
METHODS = ('reality_tcp', 'ws_cdn', 'hysteria2', 'amneziawg', 'chain', 'dns_tunnel', 'turn', 'telegram_ws',
           *(f'desync:{name}' for name in _STRATEGIES), *(f'tor_{name}' for name in _BRIDGES))
RESULTS = ('works', 'unstable', 'fails')
LATENCY = ('fast', 'medium', 'slow')
_FAST, _MEDIUM = 300, 1000              # upper bounds in milliseconds
_STEADY = 0.8                           # share of good tries from which a way "works"

_HEAD = ('country', 'region', 'operator', 'network', 'week', 'whitelist')
_NONE = 'none'                          # a region that the person kept to themselves
_OLDEST = 52                            # weeks

#: Check results that look like interference on the way. The rest is about the server
#: itself: a closed port, a wrong key or a lost name says nothing about the operator.
_BLOCKED = frozenset({'timeout', 'tls'})

#: This computer, the home network, a VPN overlay and fake DNS answers of a tunnel. A server
#: there is reached before the operator, or it is the near end of some other way out.
_LOCAL = tuple(ipaddress.ip_network(item) for item in (
    '0.0.0.0/8', '10.0.0.0/8', '100.64.0.0/10', '127.0.0.0/8', '169.254.0.0/16', '172.16.0.0/12', '192.168.0.0/16',
    '198.18.0.0/15', '::/127', 'fc00::/7', 'fe80::/10'))
#: AmneziaWG settings that change the packets. With these values they are plain WireGuard.
_PLAIN = {**dict.fromkeys(('jc', 's1', 's2', 's3', 's4', 'i1', 'i2', 'i3', 'i4', 'i5', 'header-protection-key',
                           'content-padding-addition', 'random-trailers'), 0), 'h1': 1, 'h2': 2, 'h3': 3, 'h4': 4}


# --- weeks --------------------------------------------------------------------------------------

def clock(now):
    return (now or datetime.now(timezone.utc)).astimezone(timezone.utc)


def week_of(now=None):
    """The ISO week in UTC, such as '2026-W52'. The day and the hour are never kept."""
    year, week, _ = clock(now).isocalendar()
    return f'{year}-W{week:02}'


def weeks(now=None, back=_OLDEST, ahead=1):
    """The accepted weeks, newest first. One week ahead covers clocks around midnight on Monday."""
    now = clock(now)
    return tuple(week_of(now - timedelta(weeks=number)) for number in range(-ahead, back + 1))


def monday(week):
    return datetime.strptime(f'{week}-1', '%G-W%V-%u').replace(tzinfo=timezone.utc)


# --- the report ---------------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class Line:
    method: str
    result: str
    latency: str | None = None          # never set for a way that failed


@dataclass(frozen=True, slots=True)
class Report:
    """Made by `build` or `parse`. Fields are read by `audit`, so do not add one without a list."""

    country: str
    region: str | None
    operator: str
    network: str
    week: str
    whitelist: str
    lines: tuple[Line, ...]

    def public(self):
        return dict({name: getattr(self, name) for name in _HEAD},
                    methods=[dict(method=line.method, result=line.result, latency=line.latency) for line in self.lines])


@dataclass(frozen=True)
class Audit:
    """`fields` lists every value of the text with the number of values its list allows.

    `problems` names places only ('operator', 'line 9'), never what was found there.
    """

    ok: bool
    problems: tuple[str, ...] = ()
    fields: tuple[tuple[str, str, int], ...] = ()

    def public(self):
        return dict(ok=self.ok, problems=list(self.problems),
                    fields=[dict(field=name, value=value, choices=choices) for name, value, choices in self.fields])


def operators(country):
    return tuple(name for name in OPERATORS if name.startswith(f'{country}-'))


def regions(country):
    return tuple(name for name in REGIONS if name.startswith(f'{country}-'))


def choices():
    """Everything the form may offer."""
    return dict(networks=list(NETWORKS), methods=list(METHODS), countries=[
        dict(id=code, name=name, operators=[dict(id=item, name=OPERATORS[item]) for item in operators(code)],
             regions=[dict(id=item, name=REGIONS[item]) for item in regions(code)])
        for code, name in COUNTRIES.items()])


_VALUES = tuple(name + (f', {latency}' if latency else '') for name in RESULTS
                for latency in ((None,) if name == 'fails' else (None, *LATENCY)))


def _value(line):
    return line.result if line.latency is None else f'{line.result}, {line.latency}'


def _rows(report, now):
    """(field, value, allowed values) of every line of the text after the title."""
    country = report.country if type(report.country) is str else ''
    rows = [('country', report.country, tuple(COUNTRIES)),
            ('region', _NONE if report.region is None else report.region, (_NONE, *regions(country))),
            ('operator', report.operator, operators(country)),
            ('network', report.network, NETWORKS),
            ('week', report.week, weeks(now)),
            ('whitelist', report.whitelist, WHITELIST)]
    return rows + [(line.method, _value(line), _VALUES) for line in report.lines]


def _problems(report, now):
    if type(report) is not Report or type(report.lines) is not tuple or not report.lines:
        return ['report']
    for number, line in enumerate(report.lines, len(_HEAD) + 2):
        # Exact types: a subclass of str could print something other than what it compares to.
        if (type(line) is not Line or type(line.method) is not str or line.method not in METHODS
                or type(line.result) is not str or type(line.latency) not in (str, type(None))):
            return [f'line {number}']
    places = [METHODS.index(line.method) for line in report.lines]
    if places != sorted(set(places)):
        return ['order']                # the order of the tests or a repeated way could carry data too
    if report.region == _NONE:
        return ['region']
    return [name for name, value, allowed in _rows(report, now) if type(value) is not str or value not in allowed]


def _render(report):
    head = {name: getattr(report, name) for name in _HEAD}
    head['region'] = report.region or _NONE
    rows = [*head.items(), *((line.method, _value(line)) for line in report.lines)]
    return '\n'.join([TITLE, *(f'{name} = {value}' for name, value in rows)]) + '\n'


def _read(text):
    """The report in a text of exactly the expected form. Values are checked by `_problems`."""
    if type(text) is not str or len(text) > MAX_TEXT or not text.endswith('\n'):
        raise UnblockError('report_invalid', 'report')
    title, *rows = text[:-1].split('\n')
    if title != TITLE:
        raise UnblockError('report_invalid', 'line 1')
    head, lines = {}, []
    for number, row in enumerate(rows):
        name, mark, value = row.partition(' = ')
        expected = _HEAD[number:number + 1] or METHODS
        if not mark or name not in expected or (number >= len(_HEAD) and value not in _VALUES):
            raise UnblockError('report_invalid', f'line {number + 2}')
        if number < len(_HEAD):
            head[name] = value
        else:
            result, _, latency = value.partition(', ')
            lines.append(Line(name, result, latency or None))
    if len(head) < len(_HEAD) or not lines:
        raise UnblockError('report_invalid', 'report')
    if head['region'] == _NONE:
        head['region'] = None
    return Report(**head, lines=tuple(lines))


def audit(report, *, now=None) -> Audit:
    """Prove that a report, or the text of one, holds nothing except values from the closed lists.

    For a text every character is accounted for: it must equal the text rendered
    again from the values that were read, so a space or a note has nowhere to hide.
    """
    text = report
    if type(report) is str:
        try:
            report = _read(report)
        except UnblockError as error:
            return Audit(False, (error.detail,))
    problems = _problems(report, now)
    if not problems and type(text) is str and _render(report) != text:
        problems = ['report']
    if problems:
        return Audit(False, tuple(problems))
    return Audit(True, (), tuple((name, value, len(allowed)) for name, value, allowed in _rows(report, now)))


def text_of(report, *, now=None):
    """The exact text that leaves the computer, or UnblockError('report_rejected')."""
    checked = audit(report, now=now)
    if not checked.ok:
        raise UnblockError('report_rejected', checked.problems[0])
    return report if type(report) is str else _render(report)


def parse(text, *, now=None) -> Report:
    """Read a report that somebody sent. Only line ends and outer blank lines may differ."""
    if type(text) in (bytes, bytearray):
        if len(text) > MAX_TEXT * 2:
            raise UnblockError('report_invalid', 'report')
        try:
            text = bytes(text).decode('ascii')
        except UnicodeDecodeError:
            raise UnblockError('report_invalid', 'report') from None
    if type(text) is not str or len(text) > MAX_TEXT * 2:
        raise UnblockError('report_invalid', 'report')
    report = _read(text.replace('\r\n', '\n').strip('\n') + '\n')
    problems = _problems(report, now)
    if problems:
        raise UnblockError('report_invalid', problems[0])
    return report


# --- results of this computer -------------------------------------------------------------------

@dataclass(frozen=True)
class Attempt:
    """Tries of one way: `worked` out of `tried`. True and False count as one try.

    `target` groups the tries of one server and stays in this process.
    """

    method: str
    worked: int
    tried: int = 1
    latency_ms: float | None = None
    target: str = field(default='', repr=False)


@dataclass(frozen=True)
class Collected:
    attempts: tuple[Attempt, ...]
    skipped: dict                       # reason -> number of nodes, for the interface


def _address(text):
    try:
        address = ipaddress.ip_address(text)
    except ValueError:
        return None
    return getattr(address, 'ipv4_mapped', None) or address


def _behind_cdn(address):
    from ..ways import cdn

    return address is not None and any(address in ipaddress.ip_network(net) for ranges in cdn.BUILTIN.values()
                                       for net in ranges.family(address.version))


def _local(name, addresses):
    name = name.rstrip('.')
    return (name == 'localhost' or name.endswith(('.localhost', '.local'))
            or any(address in net for address in addresses if address is not None for net in _LOCAL))


def _disguised(options):
    return any(str(options.get(name) or 0) not in ('0', str(plain)) for name, plain in _PLAIN.items())


def method_of(node, addresses=None):
    """(way, None) for a saved node, or (None, reason) when the list has no honest name for it.

    `addresses` maps a server name to its literal addresses. A WebSocket node counts
    as `ws_cdn` only when its address belongs to a CDN; nothing here asks DNS. A node on
    this computer is the entrance of a relay or a tunnel, whose kind the node cannot tell.
    """
    literal = _address(node.server)
    known = [literal] if literal is not None else [_address(item) for item in (addresses or {}).get(node.server, ())]
    if _local(node.server, known):
        return None, 'local_server'
    behind_cdn = [_behind_cdn(item) for item in known]
    if node.security == 'reality' and node.transport == 'tcp':
        return 'reality_tcp', None
    if node.kind == 'hysteria2':
        return 'hysteria2', None
    if node.kind == 'wireguard' and _disguised(node.options.get('amnezia-wg-option') or {}):
        # WARP entries are blocked by address, which would be blamed on AmneziaWG.
        if any(behind_cdn) or node.server.rstrip('.').endswith('.cloudflareclient.com'):
            return None, 'not_in_list'
        return 'amneziawg', None
    if node.kind in ('vless', 'vmess', 'trojan') and node.security == 'tls' and node.transport == 'ws':
        if not known:
            return None, 'cdn_unknown'
        return ('ws_cdn', None) if all(behind_cdn) else (None, 'not_in_list')
    return None, 'not_in_list'


def desync_method(strategy):
    """The way for a built-in strategy, or None for one that was changed by hand."""
    from ..ways.desync_strategy import DEFAULTS

    name = f'desync:{strategy.name}'
    return name if strategy in DEFAULTS and name in METHODS else None


def collect(checks, *, method=None, addresses=None, now=None) -> Collected:
    """Attempts from `controller.Result` rows or `store.Entry` records of the current network.

    `method` names the way when it is not visible in the node: 'chain', 'turn' or
    'dns_tunnel'. A failure counts only if it looks like blocking and the node is the
    person's own: most public nodes are simply gone.

    A check from another week is left out, because the report names this one.
    """
    found, skipped = [], Counter()
    start = monday(week_of(now)).timestamp()
    for row in checks:
        check = row.check if hasattr(row, 'check') else dict(delay=row.delay, code=row.code, ok=row.code is None)
        if (not check or check['code'] == 'not_checked'
                or not start <= check.get('at', start) < start + 7 * 86400):
            skipped['not_checked'] += 1
            continue
        name, reason = (method, None) if method else method_of(row.node, addresses)
        if name is None:
            skipped[reason] += 1
        elif not check['ok'] and check['code'] not in _BLOCKED:
            skipped['server_problem'] += 1
        elif not check['ok'] and row.node.source == 'public':
            skipped['public_node'] += 1
        else:
            # The saved share covers the last checks without their dates. It may lower a success of
            # this week, but it never softens a failure: the good checks may be a month old.
            share = check.get('success', 1) if check['ok'] else 0
            found.append(Attempt(name, round(share * 100), 100, check['delay'], row.node.key))
    return Collected(tuple(found), dict(skipped))


def _line(method, tries):
    """The best server speaks for the way: a dead server beside it proves nothing."""
    targets = {}
    for item in tries:
        targets.setdefault(item.target, []).append(item)
    results = {}
    for rows in targets.values():
        share = sum(row.worked for row in rows) / sum(row.tried for row in rows)
        result = 'works' if share >= _STEADY else 'unstable' if share else 'fails'
        delays = [row.latency_ms for row in rows if row.worked and row.latency_ms is not None]
        results.setdefault(result, []).extend(delays)
    result = min(results, key=RESULTS.index)
    delays = results[result]
    if result == 'fails' or not delays:
        return Line(method, result)
    delay = median(delays)
    return Line(method, result, 'fast' if delay < _FAST else 'medium' if delay < _MEDIUM else 'slow')


def _sane(item):
    return (type(item) is Attempt and type(item.worked) in (int, bool) and type(item.tried) is int
            and 0 <= item.worked <= item.tried and item.tried > 0
            and (item.latency_ms is None or type(item.latency_ms) in (int, float) and item.latency_ms >= 0))


def build(results, *, operator, region=None, network, whitelist=None, now=None) -> Report:
    """A report from `Attempt` rows. `operator` carries the country: 'ru-mts', 'ir-other'.

    `whitelist` is `diagnose.WhitelistReport.active`; None means it was not measured
    and is written as 'unknown'.
    """
    if type(operator) is not str or operator not in OPERATORS:
        raise UnblockError('invalid_operator')
    country = operator.partition('-')[0]
    if region is not None and (type(region) is not str or region not in regions(country)):
        raise UnblockError('invalid_region')
    if type(network) is not str or network not in NETWORKS:
        raise UnblockError('invalid_network')
    if whitelist is not None and type(whitelist) is not bool:
        raise UnblockError('invalid_whitelist')
    ways = {}
    for item in results:
        if not _sane(item):
            raise UnblockError('invalid_attempt')
        if type(item.method) is not str or item.method not in METHODS:
            raise UnblockError('invalid_method')
        ways.setdefault(item.method, []).append(item)
    if not ways:
        raise UnblockError('nothing_to_report')
    report = Report(country, region, operator, network, week_of(now),
                    'unknown' if whitelist is None else 'on' if whitelist else 'off',
                    tuple(_line(name, ways[name]) for name in METHODS if name in ways))
    text_of(report, now=now)
    return report


# --- handing it out -----------------------------------------------------------------------------

#: A GitHub address longer than this fails. Measured 2026-12-22: signed out, GitHub sends the
#: person to its login page and repeats the address inside, encoded twice; a form of 5000
#: characters survived that, one of 6000 came back empty and one of 7000 gave an error page.
MAX_LINK = 5000
ISSUES = f'{PROJECT_URL}/issues/new'

#: What the person must know before choosing a way. 'opening_shows_text': the whole report is a
#: part of the address, so GitHub and the browser history have it as soon as the form opens.
WARNINGS = {
    'file': ('receiver_sees_sender',),
    'qr': ('receiver_sees_sender',),
    'github': ('opening_shows_text', 'public_for_everyone', 'linked_to_github_account', 'copies_remain_after_deletion'),
}


@dataclass(frozen=True)
class Draft:
    """A filled GitHub form. Nothing is published until the person presses the button on that page,
    but opening `url` already hands the text to GitHub: show `WARNINGS['github']` before it."""

    title: str
    body: str
    url: str

    def public(self):
        return {item.name: getattr(self, item.name) for item in fields(self)}


def github_draft(report, *, now=None) -> Draft:
    """The address of a new issue with the title and the text filled in, and nothing else.

    No labels: GitHub answers 404 when a person without rights to the repository uses them.
    """
    body = text_of(report, now=now)
    report = _read(body)
    title = f'Field report: {report.operator}, {report.network}, {report.week}'
    url = f'{ISSUES}?{urlencode(dict(title=title, body=body), quote_via=quote)}'
    if len(url) > MAX_LINK:
        raise UnblockError('link_too_long')
    return Draft(title, body, url)


def qr_svg(report, *, now=None):
    """The text itself as a QR code, without any address to open."""
    from ..sharing.share import qr_svg as draw

    return draw(text_of(report, now=now))


def write_private(path, body, code, modified=None):
    """Replace a file atomically, readable by its owner only. `code` names the failure."""
    temporary = path.with_name(f'.{path.name}.{secrets.token_hex(4)}.tmp')
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0)
    try:
        with os.fdopen(os.open(temporary, flags, 0o600), 'wb') as stream:
            stream.write(body)
            stream.flush()
            os.fsync(stream.fileno())
        if modified is not None:
            os.utime(temporary, (modified, modified))
        os.replace(temporary, path)
    except OSError:
        with suppress(OSError):
            temporary.unlink(missing_ok=True)
        raise UnblockError(code) from None


def file_name(report):
    return f'field-report-{report.operator}-{report.network}-{report.week}.txt'


def save(report, path, *, now=None) -> Path:
    """Write the text to a file, or into a folder under `file_name`. Replaces atomically.

    The file date is set to the Monday of the week, because it can travel with the file.
    """
    text, path = text_of(report, now=now), Path(path)
    if path.is_dir():
        path /= file_name(_read(text))
    write_private(path, text.encode('ascii'), 'file_unwritable', monday(_read(text).week).timestamp())
    return path


def preview(report, *, now=None):
    """Everything the interface shows before the person decides. Nothing has been sent.

    notes: 'region_narrows_the_circle'; 'nothing_worked' when every way failed, which a computer
    without any connection reports too, so the person should first open an ordinary site.
    """
    text = text_of(report, now=now)
    report = _read(text)
    notes = ['region_narrows_the_circle'] if report.region else []
    if all(line.result == 'fails' for line in report.lines):
        notes.append('nothing_worked')
    return dict(text=text, report=report.public(), audit=audit(text, now=now).public(), sent=False,
                notes=notes,
                file=dict(name=file_name(report), content=text, warnings=list(WARNINGS['file'])),
                qr=dict(svg=qr_svg(report, now=now), warnings=list(WARNINGS['qr'])),
                github=dict(github_draft(report, now=now).public(), warnings=list(WARNINGS['github'])))

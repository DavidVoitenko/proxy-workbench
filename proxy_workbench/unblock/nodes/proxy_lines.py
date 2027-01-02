"""Proxies as sellers write them: lines, tables, cards with labels, cells below each other, JSON and links.

This is the only reader of proxies. `split_plain` takes what it understands out of a text and leaves the rest,
such as keys and subscriptions, for `formats.parse`. Nobody should have to learn one spelling and rewrite what
they were given. Nothing is fetched or executed. What cannot be read is reported by its line and a code, never
by its text, because it may hold a password. A proxy is never saved without a login that stands beside it.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass, field, replace
import ipaddress
import json
import re
from urllib.parse import parse_qs, unquote

from . import links
from .model import MAX_NODES, UnblockError, host, port


class Unreadable(UnblockError):
    """Why one line cannot be used. It is reported with the number of the line and is never the answer of an action."""


@dataclass(frozen=True)
class Skip:
    """One entry that was not read. JSON entries have no line."""

    line: int | None
    code: str


@dataclass(frozen=True)
class Plain:
    """One proxy. Without `kind` the proxy itself has to be asked.

    `other` is a second reading of the same line, for a login that looks like an address.
    `country` is what the seller promises, an ISO code. `last` is the last line of a proxy written in several.
    """

    line: int
    host: str
    port: int
    username: str | None = field(default=None, repr=False)
    password: str | None = field(default=None, repr=False)
    kind: str | None = None
    country: str | None = None
    other: 'Plain | None' = field(default=None, repr=False)
    last: int | None = None


_CODES = frozenset('''AD AE AF AG AL AM AO AR AT AU AZ BA BD BE BF BG BH BI BJ BN BO BR BS BT BW BY BZ CA CD CF CG CH CI CL CM CN
CO CR CU CV CY CZ DE DJ DK DM DO DZ EC EE EG ER ES ET FI FJ FR GA GB GD GE GH GM GN GQ GR GT GW GY HK HN HR HT HU ID IE IL IN IQ
IR IS IT JM JO JP KE KG KH KM KP KR KW KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MG MK ML MM MN MO MR MT MU MV MW MX MY MZ
NA NE NG NI NL NO NP NZ OM PA PE PG PH PK PL PR PS PT PY QA RO RS RU RW SA SB SC SD SE SG SI SK SL SM SN SO SR SS ST SV SY SZ TD
TG TH TJ TL TM TN TO TR TT TW TZ UA UG UK US UY UZ VA VC VE VN VU WS YE ZA ZM ZW'''.split())
_NAMES = {name: code for code, names in (row.split(':') for row in '''AT:austria,австрия|AU:australia,австралия|AM:armenia,армения
|BE:belgium,бельгия|BG:bulgaria,болгария|BR:brazil,бразилия|BY:belarus,беларусь,белоруссия|CA:canada,канада|CH:switzerland,швейцария
|CN:china,китай|CZ:czechia,czech republic,czech,чехия|DE:germany,deutschland,германия|DK:denmark,дания|EE:estonia,эстония
|ES:spain,испания|FI:finland,финляндия|FR:france,франция|GB:united kingdom,great britain,england,uk,великобритания,англия
|GE:georgia,грузия|GR:greece,греция|HK:hong kong,гонконг|HU:hungary,венгрия|ID:indonesia,индонезия|IE:ireland,ирландия
|IL:israel,израиль|IN:india,индия|IT:italy,италия|JP:japan,япония|KG:kyrgyzstan,киргизия,кыргызстан|KR:south korea,korea,корея
|KZ:kazakhstan,казахстан|LT:lithuania,литва|LV:latvia,латвия|MD:moldova,молдова,молдавия|MX:mexico,мексика|MY:malaysia,малайзия
|NL:netherlands,holland,the netherlands,нидерланды,голландия|NO:norway,норвегия|PL:poland,польша|PT:portugal,португалия
|RO:romania,румыния|RS:serbia,сербия|RU:russia,russian federation,россия|SE:sweden,швеция|SG:singapore,сингапур|SK:slovakia,словакия
|TH:thailand,таиланд|TR:turkey,türkiye,turkiye,турция|TW:taiwan,тайвань|UA:ukraine,украина|US:united states,usa,america,сша
|UZ:uzbekistan,узбекистан|VN:vietnam,вьетнам|ZA:south africa,юар'''.replace('\n', '').split('|')) for name in names.split(',')}
#: A word next to an address. "HTTPS" there means an HTTP proxy that opens HTTPS sites, or one behind TLS: it is asked.
_KINDS = {'http': 'http', 'https': None, 'socks5': 'socks5', 'socks5h': 'socks5', 'socks': None, 'socks4': 'socks4',
          'socks4a': 'socks4', 'http(s)': 'http', 'http/https': 'http', 'http/s': 'http', 'http/socks5': None}
_SCHEMES = {'http': 'http', 'https': 'https', 'socks': 'socks5', 'socks5': 'socks5', 'socks5h': 'socks5', 'socks4': 'socks4',
            'socks4a': 'socks4'}
_NOISE = re.compile(r'elite|anonymous|transparent|high|low|medium|anonymity|online|alive|live|working|ok|good|yes|no|private|'
                    r'shared|residential|mobile|datacenter|isp|ipv4|ipv6|v4|v6|\d+(?:[.,]\d+)? ?(?:ms|s|sec|мс|с|%)|'
                    r'\d{4}-\d\d-\d\d|\d\d\.\d\d\.\d{4}|\d\d:\d\d(?::\d\d)?', re.I)
#: An address, or a name with a real last label: "12:30", "v1.2:80" and "note:5" are ordinary text.
_HOST = (r'(?:(?:\d{1,3}\.){3}\d{1,3}|\[[0-9A-Fa-f:.]+\]|'
         r'(?:[A-Za-z0-9](?:[A-Za-z0-9_-]{0,61}[A-Za-z0-9])?\.)+(?:[A-Za-z]{2,24}|xn--[A-Za-z0-9-]{2,59}))')
_ADDRESS = rf'(?P<host>{_HOST}):(?P<port>\d{{1,5}})'
#: How an address and a login stand together. The first two are the usual ones.
_FORMS = tuple(re.compile(text) for text in (
    _ADDRESS + r'(?::(?P<user>[^\s:]+)(?::(?P<word>\S*))?)?',
    r'(?P<user>[^\s:@]+)(?::(?P<word>\S*))?@' + _ADDRESS,
    _ADDRESS + r'@(?P<user>[^\s:]+)(?::(?P<word>\S*))?',
    r'(?P<user>[^\s:]+):(?P<word>\S+):' + _ADDRESS,
    _ADDRESS + r'/(?P<user>[^\s:/]+):(?P<word>\S+)'))
#: "1.2.3.4:80:bob:word:socks5" and "socks5:1.2.3.4:80:bob:word".
_KIND_BEHIND = re.compile(rf'(?P<proxy>{_HOST}:\d{{1,5}}(?::\S+)?|\S+@{_HOST}:\d{{1,5}})[:,;|](?P<kind>https?|socks[45]?[ah]?)', re.I)
_KIND_BEFORE = re.compile(r'(?P<kind>https?|socks[45]?[ah]?)[:,;|](?P<proxy>[^\s/]\S*)', re.I)
_LITERAL = re.compile(r'(?:\d{1,3}\.){3}\d{1,3}(?!\d)|\[')
_BULLET = re.compile(r'(?:[-*•–—]|\d{1,5}[.)])\s+')
_LINK = re.compile(r'(https?|socks(?:4a?|5h?)?)://', re.I)
#: A profile of a client. Its fields look like a letter with an address and a port, but `formats` has to read it whole.
_FILE = re.compile(r'\A\s*(?:\{|\[\s*[{"])|^[ \t]*(?:["\']?(?:proxies|Proxy|proxy-providers|outbounds|mixed-port)["\']?[ \t]*:[ \t]*(?:[\[{]|$)|'
                   r'\[(?:Interface|Peer)\]|-[ \t]+(?:\{[ \t]*)?["\']?(?:name|type|server)["\']?[ \t]*:)', re.M)
_COMMAND = re.compile(r'(?:(?:^|\s)(?:-x|--proxy|--socks5(?:-hostname)?)[ =]|\b[a-z_]*proxy\s*[=:])\s*["\']?'
                      r'((?:https?|socks(?:4a?|5h?)?)://[^\s"\']+)', re.I)
#: `curl -x address:port -U login:password`, the example in the account of many sellers.
_CURL = re.compile(r'\bcurl\b(?=.*\s(?:-x|--proxy)[ =]\s*["\']?(?P<place>[^\s"\']+))(?=.*\s(?:-U|--proxy-user)[ =]\s*["\']?(?P<login>[^\s"\']+))')
#: The link of a mobile proxy that changes its address: behind the proxy, alone or in brackets.
_CHANGE = re.compile(r'(?<=\S)\s*+(?:[\[(<]\s*+)?https?://[^\s/?]+[/?][^\s]+$')
_FLAG = re.compile('[\U0001f1e6-\U0001f1ff]{2}')
_CIPHER = re.compile(r'^[^\w\n]*(?:method|cipher|encryption|uuid|sni|метод|шифрование)\b[^:=\n]*[:=]', re.I | re.M)
_LABELS = {'host': 'ip|host|hostname|address|server|proxy|proxy ip|proxy address|proxy host|ip address|ip адрес|ip-адрес|адрес|хост|'
                   'сервер|айпи|прокси',
           'port': 'port|proxy port|порт', 'http': 'http port|port http|https port|port https|порт http|порт https|http порт|'
                   'port (http)|порт (http)|порт (https)|порт http/https|порт http(s)|port http/https',
           'socks5': 'socks5 port|port socks5|socks port|порт socks5|socks5 порт|port (socks5)|порт (socks5)|порт socks',
           'username': 'user|username|login|user name|proxy user|proxy username|логин|пользователь|имя пользователя',
           'password': 'pass|password|passwd|pwd|proxy pass|proxy password|пароль',
           'kind': 'type|protocol|scheme|proxy type|тип|протокол|тип прокси',
           'country': 'country|country code|country_code|geo|location|страна|гео|локация'}
_LABELS = {name.replace(' ', gap): key for key, names in _LABELS.items() for name in names.split('|') for gap in ' _'}
#: The labels of a card. A value ends at a space, at its closing quote, or where the next label begins.
_ALONE = rf'(?<![\w.:@/-])(?:(?:https?|socks[45]?[ah]?)(?:://|[ \t]+))?{_HOST}:\d{{1,5}}(?=/?[,;.)]*(?:\s|$))'
_CARD = re.compile(r'''(?<![\w.:/@?&])["']?(?:
    (?P<port>(?:(?:https?|socks5?|proxy)[ /_-]*)?(?:port|порт)(?:[ ]*\(?(?:https?(?:/https?|\(s\))?|socks5?)\)?)?)
    |(?P<host>(?:proxy[ _](?:ip|address|host))|ip(?:[ -]?(?:address|адрес))?|host(?:name)?|server|address|proxy|айпи|хост|сервер|адреса?|прокс[иі])
    |(?P<username>(?:proxy[ _]?)?(?:login|user(?:[ _-]?name)?)|логин|логін|имя[ ]пользователя|пользователь|користувач)
    |(?P<password>(?:proxy[ _]?)?(?:pass(?:word|wd)?|pwd)|пароль)
    |(?P<kind>(?:proxy[ _])?type|protocol|scheme|тип(?:[ ]прокси)?|протокол)
    |(?P<country>country(?:[ _]code)?|geo|location|страна|країна|гео|локация))["']?[ \t]{0,9}(?:[:=\t]\s{0,99}|[ ][–—-][ ]\s{0,9}|(?P<space>[ ])(?=\S{1,1024}[ \t]{0,9}$))
    (?:(?P<quote>["'])(?P<quoted>[^\n]{1,1024}?)(?P=quote)(?=[\s,;}\]]|$)
    |(?P<value>\S{1,1024}?)(?=[,;|]{0,99}+(?:\s|$)|[,;]["']?\w{1,20}["']?[:=]))|(?P<alone>''' + _ALONE + ')', re.I | re.X | re.M)
_PARTS = ('host', 'port', 'username', 'password', 'kind', 'country', 'alone')
#: Words about a login. Where it cannot be read, the proxy is refused and not saved without it.
_LOGIN = re.compile('login|passw|pwd|логин|логін|парол', re.I)
_SENTENCE = ' \t"\'`«»“”<>()[],;.!'


def _country(text):
    """The promised country in a comment. The comment itself is dropped: sellers write logins there too."""
    text = text.strip(' \t-–—#/()[]{}<>"\',;|')
    words = re.findall(r'[^\W\d_]+', text)
    for word in words:
        if len(word) == 2 and word in _CODES:
            return 'GB' if word == 'UK' else word
    for size in (3, 2, 1):
        for start in range(len(words) - size + 1):
            if code := _NAMES.get(' '.join(words[start:start + size]).lower()):
                return code
    return None


def _make(number, name, given, user=None, word=None, kind=None, country=None):
    address = name.strip('[]')
    if not re.search('[A-Za-z]', address) or ':' in address:
        address = str(ipaddress.ip_address(address))        # "300.1.1.1" is neither an address nor a name.
    return Plain(number, host(address), port(int(given)), user or None, (word or '') if user else None, kind, country)


def _joined(text, number, kinds=2):
    """An address with an optional login in one word, in each of the usual orders, also with the kind beside it."""
    if len(text) > 1024:
        return None
    for form in (_KIND_BEHIND, _KIND_BEFORE) if kinds else ():
        if (match := form.fullmatch(text)) and (row := _joined(match['proxy'], number, kinds - 1)):
            return replace(row, kind=row.kind or _KINDS.get(match['kind'].lower()))
    found = []
    for form in _FORMS:
        if match := form.fullmatch(text):
            parts = match.groupdict()
            if parts['word'] == '' and form in (_FORMS[0], _FORMS[2]):
                return None                                 # "1.2.3.4:80:bob:" was cut off, and the password is lost.
            if parts['word'] is None and parts['user'] and parts['port'] == '22':
                continue                                    # "root@host:22" is a server for SSH.
            try:
                row = _make(number, parts['host'], parts['port'], parts['user'], parts['word'])
            except (UnblockError, ValueError):
                continue
            literal = bool(_LITERAL.match(parts['host']))
            found.append((not literal, len(found), row))
    if not found:
        return None
    if _LITERAL.match(text) and _FORMS[0].fullmatch(text):  # Nobody has an address with a port as a login.
        return found[0][2]
    found.sort(key=lambda item: item[:2])
    if len(found) > 1 and '@' in text and found[0][0]:
        found.sort(key=lambda item: item[2].password is not None and '@' in (item[2].username or '') + item[2].password)
    best = found[0][2]
    other = next((row for *_, row in found[1:] if (row.host, row.port) != (best.host, best.port)), None)
    return replace(best, other=other)


def _says(word):
    """Whether a whole word describes a proxy: a kind, a country or noise. "k3DE8s" is a password and names no country."""
    return word.lower() in _KINDS or word in _CODES or word.lower() in _NAMES or bool(_NOISE.fullmatch(word))


def _comment(word):
    """Whether a word opens a comment, although a password may begin with the same sign."""
    return bool(re.fullmatch(r'[#<–—-]+|//|[(\[{<].*[)\]}>]', word)) or word[0] in '#([{<–—-' and _says(word.strip('#()[]{}<>–—-,'))


def _described(words, row, kind):
    """What stands behind an address: a login in one or two words, then a kind, a country or noise."""
    words = ' '.join(words).split()
    if len(words) > 3 and row.username is None and (match := re.match(      # "1.2.3.4:80 login bob password word"
            r'(?:login|user(?:name)?|логин|логін):? (\S+) (?:pass(?:word)?|pwd|пароль):? (\S+)', ' '.join(words), re.I)):
        row, words = replace(row, username=match[1], password=match[2]), words[4:]
    while words and words[0].lower() in _KINDS:
        kind, words = kind or _KINDS[words[0].lower()], words[1:]
    if words and row.username is None and not _says(words[0]) and not re.match(r'[#(\[{<–—-]|//', words[0]):
        user, colon, secret = words[0].partition(':')
        if colon and user and secret:
            row, words = replace(row, username=user, password=secret), words[1:]
        elif not colon and len(words) > 1 and ' '.join(words[:2]).lower() not in _NAMES \
                and not _says(words[1]) and not _comment(words[1]):
            row, words = replace(row, username=user, password=words[1]), words[2:]
    for word in words:
        if re.match(r'[#(\[{<–—-]|//', word):
            break
        if word.lower() in _KINDS:
            kind = kind or _KINDS[word.lower()]
    return replace(row, kind=row.kind or kind, country=row.country or _country(' '.join(words)))


def _is_kind(word):
    return word.strip('[]():').lower() in _KINDS


def _words(words, number):
    """One proxy from separate words: an address with its port, or both apart, with whatever stands around."""
    kind = country = None
    while words and (_is_kind(words[0]) or _BULLET.fullmatch(words[0] + ' ')
                     or len(words) > 1 and words[0].upper() == words[0] and words[0] in _CODES):
        if _is_kind(words[0]):
            kind = _KINDS[words[0].strip('[]():').lower()] or kind
        else:
            country = _country(words[0])
        words = words[1:]
    if not words:
        return None
    row, rest = _joined(words[0], number), words[1:]
    if row is None and len(words) > 1 and re.fullmatch(_HOST, words[0]) and re.fullmatch(r'\d{1,5}', words[1]):
        with_port = f'{words[0]}:{words[1]}'
        row, rest = _joined(with_port, number), words[2:]
    if row is None and len(words) == 4 and re.fullmatch(_HOST, words[2]) and re.fullmatch(r'\d{1,5}', words[3]):
        row, rest = _joined(f'{words[2]}:{words[3]}', number), []
        row = row and replace(row, username=words[0], password=words[1])
    if row is None:
        return None
    row = _described(rest, row, kind)
    return replace(row, country=country or row.country)


def telegram(text, number=1):
    """The proxy inside a link of Telegram, or None. Raises for the kind that carries nothing but Telegram."""
    match = re.search(r'(?:tg://|(?<![\w./-])(?:https?://)?(?:t|telegram)\.me/)(socks|proxy)\?(\S+)', text, re.I)
    if not match:
        return None
    if match[1].lower() == 'proxy':
        raise Unreadable('telegram_proxy')
    q = {key: values[0] for key, values in parse_qs(match[2].strip(_SENTENCE)).items()}
    try:
        return _make(number, q['server'], q['port'], q.get('user'), q.get('pass'), 'socks5')
    except (KeyError, ValueError):
        raise Unreadable('invalid_link') from None


def _linked(line, number):
    """`scheme://...` when `links` cannot read it: the login behind the port, or signs in the password that a link escapes."""
    match = _LINK.match(line)
    if not match:
        return None
    kind, body = _SCHEMES[match[1].lower()], line[match.end():]
    if _LINK.match(body):                                   # "http://socks5://..." of a careless export.
        return _linked(body, number) or _made(links.parse_link(body), number)
    first, *rest = body.split()
    plain = not rest and re.fullmatch(rf'(?:[^\s@/?#]*@)?{_HOST}:\d{{1,5}}/?(?:[?#]\S*)?', first)
    if plain and kind not in ('https', 'socks4') and not (kind == 'http' and re.match(r'[^\s:@]+:?@', first)):
        return None                                         # An ordinary link. A login without a password needs `plain_node`.
    first, _, name = first.partition('#') if re.match(rf'(?:[^\s@]*@)?{_HOST}:\d{{1,5}}/?(?:\?[^#]*)?#', first) else (first, '', '')
    if plain and '?' in first:
        return None
    row = _joined(first.rstrip('/'), number)
    if row is None:
        return None
    if plain and row.username:
        row = replace(row, username=unquote(row.username), password=unquote(row.password))
    row = _described(rest, replace(row, kind=kind), None)
    return replace(row, country=row.country or _country(unquote(name)))


def plain(line, number=1):
    """One line as `Plain`, or None when it is something else. Raises a code when only its form is wrong."""
    line = line.replace('\u00a0', ' ').replace('\u200b', '').strip().rstrip(',;')
    if not line or len(line) > 1024:
        return None
    line = _FLAG.sub(lambda match: ' ' + ''.join(chr(ord(sign) - 0x1f1e6 + 65) for sign in match[0]) + ' ', line)
    line = re.sub(r'^[^\w\x00-\x7f]+', '', line).strip()     # A tick or another picture in front.
    given = line
    if match := _CURL.search(line):
        scheme, _, place = match['place'].rpartition('://')
        line = f'{scheme}://{match["login"]}@{place}' if scheme else f'{match["login"]}@{place}'
    line = _CHANGE.sub('', line)
    if not line or not line.replace('\t', ' ').isprintable():
        return None
    try:
        if (found := telegram(line, number)) or (found := _COMMAND.search(line)) is None and (found := _linked(line, number)):
            return _known(found)
        if found is not None:                               # `curl -x http://...`, `https_proxy=...`
            return _known(_linked(found[1], number) or _made(links.parse_link(found[1]), number))
        if '://' in line:                                   # An ordinary link is read by `links`, but only when it is alone.
            if line != given and _LINK.match(line):
                return _known(_made(links.parse_link(line), number))
            return None if _LINK.match(line) or (found := _within(line, number)) is None else _known(found)
        if re.match(rf'{_HOST}(?::\s|\s+:)', line):
            line = re.sub(r'\s*:\s*', ':', line)            # "1.2.3.4 : 80 : bob : word"
        if (found := _joined(line, number)) is not None:
            return _known(found)
        line = _BULLET.sub('', line, count=1).lstrip('"\'`(<').rstrip('"\'`)>') if line[0] in '"\'`(<-*•–—0123456789' else line
        if (found := _joined(line, number)) is not None:
            return _known(found)
        if match := re.fullmatch(_ADDRESS + r'(?P<note>#.*)', line):
            return _make(number, match['host'], match['port'], country=_country(match['note']))
        for separator in ('\t', ';', '|', ',', None):
            if separator is None or separator in line:
                words = [word.strip(' "\'') for word in line.split(separator)]
                if (found := _words([word for word in words if word], number)) is not None:
                    return _known(found)
        if (match := re.match(r'([0-9A-Fa-f:]+):\d{1,5}(?:\s|$)', line)) and match[1].count(':') > 1:
            ipaddress.IPv6Address(match[1])
            raise Unreadable('ipv6_brackets')
        if (found := _sentence(line, number)) is not None:
            return _known(found)
    except (KeyError, ValueError, IndexError):
        return None
    return None


def _within(line, number):
    """The only link of a proxy between other words. An address of a site is none: it has no login and a name."""
    words = [word.strip(_SENTENCE) for word in line.split()]
    rows = [row for word in words if _LINK.match(word) and (row := _linked(word, number) or _address(word, number))]
    return rows[0] if len(rows) == 1 and (rows[0].username or _LITERAL.match(rows[0].host) and not _LOGIN.search(line)) else None


def _sentence(line, number):
    """The only proxy between other words: with its login, or an address in digits when nothing is said about a login."""
    rows = [row for word in line.split() if (row := _joined(word.strip(_SENTENCE), number))]
    if len(rows) != 1 or rows[0].username is None and (not _LITERAL.match(rows[0].host) or _LOGIN.search(line)):
        return None
    kinds = {_KINDS[word] for word in map(str.lower, re.findall(r'[\w/]+', line)) if word in _KINDS} - {None}
    return replace(rows[0], kind=rows[0].kind or (kinds.pop() if len(kinds) == 1 else None))


def _known(row):
    if row.kind == 'socks4':
        raise Unreadable('socks4_unsupported')
    return row


def _made(node, number):
    return Plain(number, node.server, node.port, node.options.get('username'), node.options.get('password'),
                 'https' if node.options.get('tls') else node.kind)


# Tables, letters and JSON ------------------------------------------------------

def _record(number, given):
    """A proxy from named fields. A separate port for each kind gives a proxy each."""
    given = {key: str(value).strip() for key, value in given.items() if value not in (None, '')}
    if 'host' not in given:
        return []
    kind = _KINDS.get(given.get('kind', '').lower())
    country = given.get('country', '')
    country = country.upper() if country.upper() in _CODES else _country(country)
    ports = [(given[name], name) for name in ('http', 'socks5') if name in given] or [(given.get('port'), kind)]
    if ports == [(None, kind)]:
        row = _joined(given['host'], number)                # A column with `host:port` in it.
        if row is None:
            return []
        login = row.username or given.get('username'), row.password or given.get('password')
        return [replace(row, username=login[0], password=(login[1] or '') if login[0] else None, kind=kind, country=country)]
    return [_make(number, given['host'], number_, given.get('username'), given.get('password'), kind_, country)
            for number_, kind_ in ports]


def _table(lines):
    """Rows of a table whose first line names its columns, or None. The numbers are those of the lines."""
    first = next((index for index, line in enumerate(lines) if line.strip()), None)
    if first is None:
        return None
    for separator in ('\t', ';', '|', ','):
        head = [_LABELS.get(name.strip(' "\'').lower()) for name in lines[first].split(separator)]
        if 'host' in head and len(head) > 1 and (set(head) & {'port', 'http', 'socks5'} or len(set(head) - {None}) > 1):
            break
    else:
        return None
    rows, refused, used = [], [], {first}
    for index in range(first + 1, len(lines)):
        if not lines[index].strip():
            continue
        used.add(index)
        try:
            cells = next(csv.reader([lines[index]], delimiter=separator, skipinitialspace=True))
            found = _record(index + 1, {name: cell for name, cell in zip(head, cells) if name})
            if not found:
                raise ValueError
            rows += map(_known, found)
        except UnblockError as exc:
            refused.append(Skip(index + 1, exc.code))
        except (ValueError, csv.Error, StopIteration):
            refused.append(Skip(index + 1, 'invalid_entry'))
    return rows, refused, used


def _cards(text, whole):
    """Labels with their values, one dictionary for each address. `whole` tells whether a line is one proxy by itself."""
    cards, line, at, labels = [], 0, 0, list(_CARD.finditer(text))
    if any((found['username'] or found['password']) and not found['space'] for found in labels):
        labels = [found for found in labels if not found['space']]          # "Login details" is a heading then.
    for index, found in enumerate(labels):
        if found['space'] and found.start() and text[found.start() - 1] != '\n':
            continue                            # "Port 80" is a label only on a line of its own.
        line, at = line + text.count('\n', at, found.start()), found.start()
        label = next(name for name in _PARTS if found[name])
        if label != 'alone' and whole(line):
            continue                            # "proxy:word@1.2.3.4:80" is a login and not a label.
        value = found['alone'] or found['quoted'] or found['value']
        if label == 'host' and not (re.fullmatch(_HOST, value) or _address(value, line + 1)):
            if not cards or not (place := _country(value)):
                continue
            label, value = 'country', place     # "Host: Germany"
        elif label == 'country':                # Its name may have several words.
            end = labels[index + 1].start() if index + 1 < len(labels) else len(text)
            value = text[found.start('quoted' if found['quoted'] else 'value'):end].partition('\n')[0]
        if label in ('host', 'alone') or not cards:
            cards.append(dict(line=line, ports=[], used=set()))
        card, last = cards[-1], line + found[0].count('\n')
        card['last'] = last
        card['used'].update(range(line, last + 1))
        if label == 'port':
            kind = re.search('https?|socks5?', found['port'], re.I)
            card['ports'].append((re.match(r'\d*', value)[0], kind and kind[0].lower()))
        else:
            card.setdefault(label, value)
    if len(cards) > 1 and not {'host', 'alone'} & set(cards[0]):
        for label in ('username', 'password', 'kind', 'country'):           # Here the login stands before its address.
            if label in cards[0] and label not in cards[-1]:
                for card, above in zip(cards[:0:-1], cards[-2::-1]):
                    if label in above:
                        card[label] = above.pop(label)
                    if above is cards[0]:
                        card['line'], card['used'] = min(card['line'], above['line']), card['used'] | above['used']
    return cards


def _address(text, number):
    """`host:port` with everything around it, as the value of a label. None when it is something else."""
    if len(text) > 1024:
        return None
    try:
        if re.fullmatch(rf'(?:https?|socks5?h?)://(?:[^\s@/]*@)?{_HOST}:\d{{1,5}}/?', text, re.I):
            return _made(links.parse_link(text), number)
        return plain(text, number)
    except UnblockError:
        return None


def _letter(lines):
    """`IP: ... Port: ... Login: ...` in one line or below each other, also with the address alone in its line."""
    rows, refused, used, whole = [], [], set(), {}

    def one(index):
        if index not in whole:
            whole[index] = bool(_joined(lines[index].strip(), 1))
        return whole[index]
    for card in _cards('\n'.join(lines), one):
        named, first = ('username' in card, 'password' in card), card.get('alone') or card.get('host', '')
        if named[0] and [('22', None)] == card['ports']:
            continue                            # A server for SSH.
        if 'alone' in card and not (any(named) or card['ports'] or 'kind' in card):
            continue                            # Nothing is said about it, so its own line tells more.
        kind = card.get('kind', '').strip('.').lower()
        kind = kind if kind in _KINDS else re.split('[/,]', kind)[0]
        if kind and kind not in _KINDS:
            continue                            # A server of another kind, described with the same words.
        try:
            place = card.get('country', '')
            place = place if place in _CODES else _country(place)
            found = []
            for port_, own in [(None, None)] if ':' in first.strip('[]') and _address(first, 1) else card['ports']:
                row = _address(f'{first}:{port_}' if port_ else first, card['line'] + 1)
                if row is None or row.username is None and named == (False, True):
                    continue                    # A password alone belongs to Shadowsocks, Trojan and the like.
                if row.username is None and named[0]:
                    row = replace(row, username=card['username'], password=card.get('password', ''))
                found.append(_known(replace(row, kind=(_KINDS[own or kind] if own or kind else None) or row.kind,
                                            country=place or row.country, last=card['last'] + 1)))
        except UnblockError as exc:
            refused.append(Skip(card['line'] + 1, exc.code))
        else:
            if not found:
                continue
            rows += found
        used |= card['used']
    return rows, refused, used


def _stacks(lines, used):
    """Cells one below another, as a page copies them: an address, a port, a login and a password."""
    rows, block = [], []

    def done():
        words = [lines[index].strip() for index in block]
        if 2 <= len(words) <= 6 and re.fullmatch(rf'{_HOST}(?::\d{{1,5}})?', words[0]) and not any(
                re.search(r'\s|://', word) or _joined(word, 1) for word in words[1:]):
            row = _words(words, block[0] + 1)
            if row and (row.username or all(re.fullmatch(r'\d{1,5}', word) or _says(word) for word in words[1:])):
                rows.append(replace(_known(row), last=block[-1] + 1))
                used.update(block)
        block.clear()
    for index, line in enumerate(lines):
        if not line.strip() or index in used or re.match(r'\s*(?:\d{1,3}\.){3}\d{1,3}(?::\d{1,5})?\s*$', line):
            done()
        if line.strip() and index not in used:
            block.append(index)
    done()
    return rows


def _field(name):
    return _LABELS.get(str(name).lower().replace('_', ' ')) or _LABELS.get(str(name).lower())


def _objects(text):
    """A JSON answer of a seller: objects with an address and a port. None when it is another format."""
    if text.lstrip()[:1] not in ('{', '['):
        return None
    try:
        value = json.loads(text)
    except (ValueError, RecursionError):
        return None
    for name in ('results', 'data', 'proxies', 'list', 'items'):
        if type(value) is dict and type(value.get(name)) in (list, dict):
            value = value[name]
    if type(value) is dict and not any(name == 'port' or _field(name) in ('port', 'http', 'socks5') and str(part).isdigit()
                                       for name, part in value.items()):
        value = list(value.values())
    items = [value] if type(value) is dict else value
    rows, refused = [], []
    for item in items if type(items) is list else ():
        if type(item) is str:
            with_code = plain(item, 1) if len(item) < 1024 else None
            if with_code is None:
                return None
            rows.append(with_code)
            continue
        if type(item) is not dict or 'server' in item and 'type' in item or 'tag' in item or 'protocol' in item and 'settings' in item:
            return None                                     # A profile of a client: `formats` reads it.
        given = {}
        for name, value in item.items():
            key = _field(name)
            if key and type(value) in (str, int) and key not in given:
                given[key] = value
        try:
            found = _record(1, given)
            if not found:
                return None
            rows += map(_known, found)
        except UnblockError as exc:
            refused.append(Skip(None, exc.code))
        except ValueError:
            refused.append(Skip(None, 'invalid_entry'))
    return (rows, refused) if rows or refused else None


def split_plain(text):
    """(`Plain` rows, skipped lines, the text without them). The numbers of the other lines stay."""
    text = re.sub(r'\r\n?', '\n', text.lstrip('\ufeff'))
    if (found := _objects(text)) is not None:
        return found[0][:MAX_NODES], found[1], ''
    if _FILE.search(text) or _CIPHER.search(text) and not _LINK.search(text):
        return [], [], text
    lines = text.split('\n')
    if (found := _table(lines)) is not None and found[0]:
        rows, skipped, used = found
    else:
        rows, skipped, used = _letter(lines)
        rows += _stacks(lines, used)
    rest = []
    for index, line in enumerate(lines):
        rest.append('' if index in used else line)
        if index in used or not line.strip():
            continue
        try:
            if (row := plain(line, index + 1)) is not None:
                several = [plain(word, index + 1) for word in re.split(r'[\s,;]+', line.strip(' ,;'))]
                rows += several if len(several) > 1 and all(several) else [row]
            elif not (several := _several(line, index + 1)):
                continue
            else:
                rows += several
        except UnblockError as exc:
            skipped.append(Skip(index + 1, exc.code))
        rest[-1] = ''
    rows.sort(key=lambda row: row.line)
    return rows[:MAX_NODES], sorted(skipped, key=lambda row: row.line), '\n'.join(rest)


def _several(line, number):
    """Several addresses in one line, or nothing."""
    words = re.split(r'[\s,;]+', line.strip(' ,;'))
    if len(words) < 2 or '://' in line:
        return []
    found = [_joined(word, number) for word in words]
    return found if all(found) else []

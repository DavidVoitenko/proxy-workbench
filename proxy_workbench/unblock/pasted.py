"""Proxies as sellers write them: a card with labels, table cells, any separator, a link of Telegram.

`formats` reads keys, files and the plain `host:port:login:password`. What it does not recognize comes here:
nobody should have to learn one spelling and rewrite what they were given. Only text that holds an address with
a port, and exactly a login with a password or neither, counts. A kind named in the text is kept in the row.
"""
from __future__ import annotations

from dataclasses import replace
from itertools import groupby
import re
from urllib.parse import parse_qs, urlsplit

from .formats import _ADDRESS, Plain, Skip, plain
from .model import UnblockError


#: `https` is no answer: most sellers call a proxy for HTTPS sites so, and few mean TLS up to the proxy.
_KINDS = {'http': 'http', 'https': None, 'socks': 'socks5', 'socks5': 'socks5', 'socks5h': 'socks5'}
_KIND = r'(?P<kind>https?|socks(?:[45]a?h?)?)'
_BEFORE = re.compile(_KIND + r'(?:://|\s*[:;|,)]\s*|\s+)(?=\S)', re.I)
_AFTER = re.compile(r'(?:\s*[:;|,(]\s*|\s+)' + _KIND + r'\)?$', re.I)
_WITH_PORT = re.compile(_ADDRESS)
_IP = re.compile(r'(?:\d{1,3}\.){3}\d{1,3}(?![\d.])')
_LOGIN_AFTER = re.compile(_ADDRESS + r'[@/](?P<user>[^\s:]+):(?P<word>\S+)')
_LOGIN_BEFORE = re.compile(r'(?P<user>[^\s:]+):(?P<word>[^\s:]+):' + _ADDRESS)
#: The file of a program. It is read as a whole, and its addresses with ports are often no proxies.
_CONFIG = re.compile(r'\A\s*(?:\{|\[\s*[{"])|^(?:proxies|proxy-providers|outbounds):\s*\n\s*-', re.M)
#: Words about a login. Where it cannot be read, the proxy is refused and not saved without it.
_LOGIN = re.compile('login|passw|pwd|логин|логін|парол', re.I)
_LINK = re.compile(_KIND + r'://(?P<rest>[^\s"\'<>]+)', re.I)
#: Links that Telegram opens. `proxy` is its own kind, which carries nothing but Telegram.
_TELEGRAM = re.compile(r'(?:tg://|(?:https?://)?(?:t|telegram)\.me/)(socks|proxy)\?\S+', re.I)
#: An address without a name for it, alone between other words, also with a kind before it.
_BARE = r'(?<![\w.:@/-])(?:(?:https?|socks5?h?)(?:://|[ \t]+))?' + re.sub(r'\?P<\w+>', '?:', _ADDRESS) + r'(?=/?[,;.)]*(?:\s|$))'
_HOST = re.compile(re.sub(r'\?P<\w+>', '?:', _ADDRESS[:_ADDRESS.rindex(':(?P<port>')]) + r'(?::\d{1,5})?')
#: A value ends at a space, at its closing quote, or where the next label begins.
_LABEL = re.compile(r'''(?<![\w.])["']?(?:
    (?P<host>ip(?:[ -]?(?:address|адрес))?|host(?:name)?|server|address|proxy|хост|сервер|адреса?|прокс[иі])
    |(?P<port>(?:(?:https?|socks5?)[ /-]*)?(?:port|порт)(?:[ ]*\(?(?:https?(?:/https?)?|socks5?)\)?)?)
    |(?P<user>login|user(?:[ _-]?name)?|логин|логін|имя[ ]пользователя|пользователь|користувач)
    |(?P<word>pass(?:word)?|pwd|пароль)
    |(?P<type>type|protocol|тип|протокол))["']?[ \t]{0,9}(?:[:=\t]\s{0,99}|[ ][–—-][ ]\s{0,9}|(?P<space>[ ])(?=\S{1,1024}[ \t]{0,9}$))
    (?:(?P<quote>["'])(?P<quoted>[^\n]{1,1024}?)(?P=quote)(?=[\s,;}\]]|$)
    |(?P<value>\S{1,1024}?)(?=[,;]*(?:\s|$)|[,;]["']?\w{1,20}["']?[:=]))|(?P<bare>''' + _BARE + ')', re.I | re.X | re.M)


def _named(text):
    """The kind of a proxy by its name. Raises for a kind that the core does not have."""
    name = text.lower()
    if name not in _KINDS:
        raise UnblockError('unsupported_type')
    return _KINDS[name]


def telegram(line, number=1):
    """The proxy inside a link of Telegram, or None. Raises for the kind that only Telegram can use."""
    found = _TELEGRAM.search(line)
    if found is None:
        return None
    if found[1].lower() == 'proxy':
        raise UnblockError('unsupported_type')
    query = {name: values[0] for name, values in parse_qs(urlsplit(found[0]).query).items()}
    row = plain(f'{query.get("server", "")}:{query.get("port", "")}', number)
    if row is None:
        raise UnblockError('invalid_link')
    return replace(row, username=query.get('user'), password=query.get('pass'), kind='socks5')


def _row(text, number):
    """One proxy without a kind around it: the plain forms, the rare orders, then cells of a table."""
    text = re.sub(r'\s*:\s*', ':', text.strip(' \t"\'`«»“”<>,;/'))
    if found := plain(text, number):
        return found
    if found := _LOGIN_AFTER.fullmatch(text) or _LOGIN_BEFORE.fullmatch(text):
        row = plain(f'{found["host"]}:{found["port"]}', number)
        return row and replace(row, username=found['user'], password=found['word'])
    cells = [cell for cell in re.split(r'[\s;|,]+', text) if cell]
    if not cells or not _HOST.fullmatch(cells[0]):
        return None
    size = 1 if _WITH_PORT.fullmatch(cells[0]) else 2       # The port has a cell of its own, or not.
    row, login = plain(':'.join(cells[:size]), number), cells[size:]
    if len(login) == 1:
        login = login[0].split(':', 1)
    if row is None or len(login) not in (0, 2) or login and (':' in login[0] or not all(login)):
        return None
    return replace(row, username=login[0], password=login[1]) if login else row


def loose(line, number=1):
    """One line that nothing else recognizes, as `Plain`, or None."""
    line = line.strip()
    if len(line) > 1024:
        return None
    line = re.sub(r'\s+(?:#|//).*$', '', line)
    line = re.sub(r'\s*\[https?://[^\]\s]*\]?$', '', line)      # A link that changes the address of a mobile proxy.
    line = re.sub(r'^(?:\d{1,4}[.)]\s+|[-*•–—]\s+)', '', line).strip(' \t"\'`«»“”<>,;')
    if not line or not line.isprintable() and '\t' not in line:
        return None
    if link := _LINK.search(line):              # Also inside of a sentence or of a command.
        row = _row(link['rest'], number) or link.start() == 0 and _row(line[link.start('rest'):], number)
        return replace(row, kind=_named(link['kind'])) if row else None
    if '://' in line:
        return None
    if row := _row(line, number):
        return row
    for pattern in (_BEFORE.match, _AFTER.search):
        if found := pattern(line):
            row = _row(line[:found.start()] + line[found.end():], number)
            if row:
                return replace(row, kind=_named(found['kind']))
    words = line.split()
    rows = [row for word in words if (row := plain(word.strip('"\'`«»“”<>,;'), number))]
    if len(rows) == 1 and (rows[0].username or _IP.match(rows[0].host) and not _LOGIN.search(line)):
        return rows[0]                          # In a sentence, or in a row of a public list.
    if len(words) > 4 and _IP.fullmatch(words[0]):
        return plain(':'.join(words[:2]), number)
    return None


def _cards(text):
    """The labels with their values, one dictionary for each address."""
    cards, line, at, labels = [], 1, 0, list(_LABEL.finditer(text))
    if any((found['user'] or found['word']) and not found['space'] for found in labels):
        labels = [found for found in labels if not found['space']]          # "Login details" is a heading then.
    for found in labels:
        if found['space'] and found.start() and text[found.start() - 1] != '\n':
            continue                            # "Port 80" is a label only on a line of its own.
        line, at = line + text.count('\n', at, found.start()), found.start()
        label = next(name for name in ('host', 'port', 'user', 'word', 'type', 'bare') if found[name])
        value = found['bare'] or found['quoted'] or found['value']
        if label == 'host' and not (_HOST.fullmatch(value) or loose(value)):
            continue                            # "Host: Germany"
        if label in ('host', 'bare') or not cards:
            cards.append(dict(line=line, ports=[]))
        cards[-1]['last'] = line + found[0].count('\n')
        if label == 'port':
            kind = re.search('https?|socks5?', found['port'], re.I)
            cards[-1]['ports'].append((re.match(r'\d*', value)[0], kind and kind[0]))
        else:
            cards[-1].setdefault(label, value)
    if len(cards) > 1 and not {'host', 'bare'} & set(cards[0]):
        for label in ('user', 'word', 'type'):  # Here the login stands before its address.
            if label in cards[0] and label not in cards[-1]:
                for card, above in zip(cards[:0:-1], cards[-2::-1]):
                    card.update({label: above[label]} if label in above else {})
                    card['line'] = min(card['line'], above['line'] if above is cards[0] else card['line'])
                    above.pop(label, None)
    return cards


def card(text, bare=False):
    """Proxies from labels with values. Each new address begins another proxy; every named port is one more.

    With `bare` only an address that holds its port counts, together with the login that is written out beside it.
    """
    rows = []
    for item in _cards(text):
        named = bool(item.get('user')), bool(item.get('word'))
        if bare and ('bare' not in item and item['ports'] or not all(named)):
            continue
        if 'bare' in item and not (any(named) or item['ports'] or item.get('type')):
            continue                            # Nothing is said about it, so its own line tells more.
        if item.get('type') and not re.fullmatch(_KIND, re.split('[/,]', item['type'])[0], re.I):
            continue                            # A server of another kind, described with the same words.
        kind = re.split('[/,]', item['type'])[0] if item.get('type') else None
        for number, own in item['ports'] or [('', None)]:
            row = loose(f'{item.get("bare") or item.get("host", "")}:{number}'.rstrip(':'), item['line'])
            if row is None or row.username is None and named == (False, True):
                continue                        # A password alone belongs to Shadowsocks, Trojan and the like.
            if row.username is None and all(named):
                row = replace(row, username=item['user'], password=item['word'])
            told = _named(own or kind) if own or kind else None
            rows.append(replace(row, kind=told or row.kind, last=item['last']))
    return rows


def _stacked(lines):
    """Two to four cells one below another, as a page copies them. None for anything else."""
    lines = [(number, line.strip()) for number, line in lines if line.strip()]
    if not 2 <= len(lines) <= 4 or any(re.search(r'\s|://', line) for _, line in lines):
        return None
    if not _HOST.fullmatch(lines[0][1]) or any(plain(line) for _, line in lines[1:]):
        return None
    row = _row(' '.join(line for _, line in lines), lines[0][0])
    return row and replace(row, last=lines[-1][0])


def split(text):
    """What has to be read before the keys: (rows, skipped lines, the text without them)."""
    text = re.sub(r'\r\n?', '\n', text.lstrip('\ufeff'))
    rest = text.split('\n')
    if row := _stacked(enumerate(rest, 1)):
        return [row], [], ''
    blocks = [list(block) for full, block in groupby(enumerate(rest, 1), lambda item: bool(item[1].strip())) if full]
    if len(blocks) > 1 and all(rows := [_stacked(block) for block in blocks]):
        return rows, [], ''
    rows, skipped = [] if _CONFIG.search(text) else card(text, bare=True), []
    for row in rows:                            # Read as a line of its own, the address would lose the login.
        rest[row.line - 1:row.last] = [''] * (row.last - row.line + 1)
    if not _TELEGRAM.search(text):
        return rows, skipped, '\n'.join(rest)
    for index, line in enumerate(rest):
        try:
            row = telegram(line, index + 1)
        except UnblockError as exc:
            skipped.append(Skip(index + 1, exc.code))
        else:
            if row is None:
                continue
            rows.append(row)
        rest[index] = ''
    return rows, skipped, '\n'.join(rest)


def rescue(text, lines=None):
    """The rows and the refused lines of a text that was not recognized. `lines` are the numbers to look at."""
    if lines is None and (rows := card(text)):
        return rows, []
    rows, refused = [], []
    for number, line in enumerate(text.split('\n'), 1):
        if line.strip() and (lines is None or number in lines):
            try:
                row = loose(line, number)
            except UnblockError as exc:
                refused.append(Skip(number, exc.code))
                continue
            if row:
                rows.append(row)
    return rows, refused

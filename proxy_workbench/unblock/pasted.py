"""Proxies as sellers write them: a card with labels, table cells, any separator, a link of Telegram.

`formats` reads keys, files and the plain `host:port:login:password`. What it does not recognize comes here:
nobody should have to learn one spelling and rewrite what they were given. Only text that holds an address with
a port, and exactly a login with a password or neither, counts. A kind named in the text is kept in the row.
"""
from __future__ import annotations

from dataclasses import replace
import re
from urllib.parse import parse_qs, urlsplit

from .formats import _ADDRESS, Plain, Skip, plain
from .model import UnblockError


#: `https` is no answer: most sellers call a proxy for HTTPS sites so, and few mean TLS up to the proxy.
_KINDS = {'http': 'http', 'https': None, 'socks': 'socks5', 'socks5': 'socks5', 'socks5h': 'socks5'}
_KIND = r'(?P<kind>https?|socks(?:[45]a?h?)?)'
_BEFORE = re.compile(_KIND + r'(?:://|\s*[:;|,)]\s*|\s+)(?=\S)', re.I)
_AFTER = re.compile(r'(?:\s*[:;|,(]\s*|\s+)' + _KIND + r'\)?$', re.I)
_IP = re.compile(r'(?:\d{1,3}\.){3}\d{1,3}(?![\d.])')
_LOGIN_AFTER = re.compile(_ADDRESS + r'[@/](?P<user>[^\s:]+):(?P<word>\S+)')
_LOGIN_BEFORE = re.compile(r'(?P<user>[^\s:]+):(?P<word>[^\s:]+):' + _ADDRESS)
_LINK = re.compile(_KIND + r'://(?P<rest>[^\s"\'<>]+)', re.I)
#: Links that Telegram opens. `proxy` is its own kind, which carries nothing but Telegram.
_TELEGRAM = re.compile(r'(?:tg://|(?:https?://)?(?:t|telegram)\.me/)(socks|proxy)\?\S+', re.I)
_LABEL = re.compile(r'''(?<![\w.])["']?(?:
    (?P<host>ip(?:[ -]?(?:address|адрес))?|host(?:name)?|server|address|proxy|хост|сервер|адреса?|прокс[иі])
    |(?P<port>(?:(?:https?|socks5?)[ /-]*)?(?:port|порт)(?:[ ]*\(?(?:https?(?:/https?)?|socks5?)\)?)?)
    |(?P<user>login|user(?:[ _-]?name)?|логин|логін|имя[ ]пользователя|пользователь|користувач)
    |(?P<word>pass(?:word)?|pwd|пароль)
    |(?P<type>type|protocol|тип|протокол))["']?[ \t]*(?:[:=\t]|[ ][–—-][ ])\s*["']?(?P<value>[^\s"',;]+)''', re.I | re.X)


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
        raise UnblockError('invalid_entry')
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
    if len(cells) > 1 and ':'.join(cells).count(':') in (1, 3):
        return plain(':'.join(cells), number)
    return None


def loose(line, number=1):
    """One line that nothing else recognizes, as `Plain`, or None."""
    line = re.sub(r'\s+(?:#|//).*$', '', line.strip())
    line = re.sub(r'\s*\[https?://[^\]\s]*\]?$', '', line)      # A link that changes the address of a mobile proxy.
    line = re.sub(r'^(?:\d{1,4}[.)]\s+|[-*•–—]\s+)', '', line).strip(' \t"\'`«»“”<>,;')
    if not line or len(line) > 1024 or not line.isprintable() and '\t' not in line:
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
    if len(rows) == 1 and (rows[0].username or _IP.match(rows[0].host)):
        return rows[0]                          # In a sentence, or in a row of a public list.
    if len(words) > 4 and _IP.fullmatch(words[0]):
        return plain(':'.join(words[:2]), number)
    return None


def card(text):
    """Proxies from labels with values. Each new address begins another proxy; every named port is one more."""
    cards = []
    for found in _LABEL.finditer(text):
        label = next(name for name in ('host', 'port', 'user', 'word', 'type') if found[name])
        if label == 'host' or not cards:
            cards.append(dict(line=text.count('\n', 0, found.start()) + 1, ports=[]))
        cards[-1]['last'] = text.count('\n', 0, found.start()) + 1
        if label == 'port':
            kind = re.search('https?|socks5?', found['port'], re.I)
            cards[-1]['ports'].append((found['value'], kind and kind[0]))
        else:
            cards[-1].setdefault(label, found['value'])
    rows = []
    for item in cards:
        if item.get('type') and not re.fullmatch(_KIND, re.split('[/,]', item['type'])[0], re.I):
            continue                            # A server of another kind, described with the same words.
        kind = re.split('[/,]', item['type'])[0] if item.get('type') else None
        for number, own in item['ports'] or [('', None)]:
            row = loose(f'{item.get("host", "")}:{number}'.rstrip(':'), item['line'])
            if row is None:
                continue
            if row.username is None and (item.get('user') is None) == (item.get('word') is None):
                row = replace(row, username=item.get('user'), password=item.get('word'))
            named = _named(own or kind) if own or kind else None
            rows.append(replace(row, kind=named or row.kind, last=item['last']))
    return rows


def _stacked(text):
    """Two to four cells one below another, as a page copies them. None for anything else."""
    lines = [(number, line.strip()) for number, line in enumerate(text.split('\n'), 1) if line.strip()]
    if not 2 <= len(lines) <= 4 or any(re.search(r'\s|://', line) for _, line in lines):
        return None
    if not re.fullmatch(_ADDRESS[:_ADDRESS.rindex(':(?P<port>')] + r'(?::\d{1,5})?', lines[0][1]) or any(
            plain(line) for _, line in lines[1:]):
        return None
    whole = ':'.join(line for _, line in lines)
    row = plain(whole, lines[0][0]) if whole.count(':') in (1, 3) else None
    return row and replace(row, last=lines[-1][0])


def split(text):
    """What has to be read before the keys: (rows, skipped lines, the text without them)."""
    text = re.sub(r'\r\n?', '\n', text.lstrip('\ufeff'))
    if row := _stacked(text):
        return [row], [], ''
    rows, skipped, rest = [], [], text.split('\n')
    if not _TELEGRAM.search(text):
        return rows, skipped, text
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

"""Line and column boundaries for local, private-list imports.

Only explicit labels can turn prose into a record. The ordinary endpoint
parser still validates every address. No input is included in diagnostics.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
import re

from .importer import ROLE_ALIASES


_DELIMITERS = ('\t', ';', '|', ',')
_ORDERS = {
    'host,port,user,password', 'host,port,password,user',
    'user,password,host,port', 'password,user,host,port',
    'host,user,password', 'host,password,user',
}
_NAMES = {
    'host': (*ROLE_ALIASES['host'], 'proxy host', 'хост', 'адрес', 'сервер', 'прокси'),
    'port': (*ROLE_ALIASES['port'], 'порт'),
    'scheme': (*ROLE_ALIASES['scheme'], 'протокол', 'тип'),
    'user': ('username', 'user', 'login', 'user name', 'proxy user', 'proxy login', 'proxy username',
             'логин', 'пользователь', 'логин прокси'),
    'password': ('password', 'pass', 'passwd', 'pwd', 'proxy password', 'пароль', 'пароль прокси'),
}
_ROLES = {name: key for key, names in _NAMES.items() for name in names}
_LABEL = re.compile(r'([\w ]{1,24})\s*(?:=\s*|:\s+)(.*)')
_COMPACT = re.compile(r'([\w ]{1,24}):([^\s]+)')
_PAIR = re.compile(r'([\w ]{1,24}):? *(?:\t|\|) *([^\t|]+)')
_SERVICE = re.compile(r'(?:api[ _-]?(?:key|token)|(?:access[ _-]?|refresh[ _-]?)?token|authorization|'
                      r'bearer|key|otp|url|link|action|(?:change|rotate)[ _-]?ip|токен|ключ|смена ip) *[:=]',
                      re.IGNORECASE)
_BULLET = re.compile(r'^(?:[-*•]|\d{1,4}[.)]) +')
_CREDENTIAL_LINE = re.compile(
    r'^(?:(?:https?|socks5h?)://)?(?:[^:@\s;,|]+:[^@\s]*@|'
    r'(?:[\w.-]+|\[[a-f0-9:.]+\]):[0-9]{1,5}:[^@:\s;,|]+:)',
    re.IGNORECASE)
_SECOND_ENDPOINT = re.compile(r'[,;|\t]\s*(?:[\w.-]+://)?(?:[^@\s,;|]+@)?(?:[\w.-]+|\[[a-f0-9:.]+\]):[0-9]{1,5}\b',
                              re.IGNORECASE)


class FormatError(Exception):
    """Only these explicitly raised codes may appear in an issue."""


@dataclass(frozen=True, repr=False)
class Record:
    address: str
    user: str | None = None
    password: str | None = None


def _role(word):
    return _ROLES.get(word.strip().casefold().replace('_', ' '))


def _named(cell):
    cell = cell.strip()
    match = _LABEL.fullmatch(cell)
    if not match:
        match = _COMPACT.fullmatch(cell)
        # Keep a complete user:password@host:port line intact.
        if match and _role(match[1]) == 'user' and re.search(r'@[^\s]+:[0-9]{1,5}/?$', match[2]):
            return None
        if match and _role(match[1]) == 'host' and re.match(r'[0-9]{1,5}:[^:@]+:', match[2]):
            return None
    if match and (role := _role(match[1])):
        return role, match[2]
    return None


def _message_text(raw):
    # Skip a complete link with a path/query, never a table row whose first
    # cell is a proxy URL. A root URL with a port is valid proxy syntax.
    if re.fullmatch(r'https?://[^/\s?#,;|]+(?:[?#]\S*|/[^\s,;|]+)', raw, re.I):
        return True
    return ' ' in raw and not re.search(r'[0-9:=@|\t;,"]', raw.removesuffix(','))


def _block_field(raw, *, table, in_block):
    if not any(sep in raw for sep in _DELIMITERS):
        return _named(raw)
    # A two-column vertical table is explicitly labeled on every line.
    # An ordinary header such as host | port takes precedence.
    pair = _PAIR.fullmatch(raw) if not table else None
    if pair and (role := _role(pair[1])) and (in_block or not _role(pair[2])):
        if not _named(pair[2]) and '"' not in pair[2]:
            return role, pair[2].strip()
    return None


def _check_address(raw):
    bare = re.sub(r'^[A-Za-z][0-9A-Za-z]*://', '', raw)
    if any(c.isspace() for c in raw) or '://' in bare or _SERVICE.match(bare):
        raise FormatError('invalid_address')


def _standalone(raw):
    # A numeric reference or token is indistinguishable from a single-label
    # host without a scheme. Such hosts can still use an explicit proxy field.
    name, _, number = raw.partition(':')
    if '.' not in name and not name.startswith('[') and number.isdigit() and name.lower() != 'localhost':
        raise FormatError('invalid_address')
    _check_address(raw)
    return Record(raw)


def _record(fields, *, labeled=False):
    """Keep raw credentials separate, including literal percent signs."""
    host = fields.get('host', '').strip()
    if not host:
        raise FormatError('invalid_address')
    scheme = fields.get('scheme', '').strip().lower()
    if 'scheme' in fields and scheme not in ('http', 'https', 'socks5', 'socks5h'):
        raise FormatError('unsupported_scheme')
    if 'port' in fields:
        port = fields['port'].strip()
        if not re.fullmatch('[0-9]{1,5}', port) or not re.fullmatch(r'[\w.-]+|\[[a-fA-F0-9:.]+\]', host):
            raise FormatError('invalid_address')
        host = f'{host}:{port}'
    if scheme:
        if '://' in host:
            raise FormatError('invalid_table')
        host = f'{scheme}://{host}'
    _check_address(host)
    if 'user' in fields or 'password' in fields:
        for key in ('user', 'password'):
            value = fields.get(key)
            if (not value or '://' in value or _SERVICE.match(value)
                    or (labeled and any(c.isspace() for c in value))):
                raise FormatError('invalid_credentials')
        if '@' in host:
            raise FormatError('invalid_table')
    return Record(host, fields.get('user'), fields.get('password'))


def _header(columns):
    if (None in columns or len(set(columns)) != len(columns) or 'host' not in columns
            or ('user' in columns) != ('password' in columns)):
        raise FormatError('invalid_table')
    return columns


class MixedRows:
    """One header applies only to the current contiguous table."""

    def __init__(self, order=None):
        if order is not None and (not isinstance(order, str) or order not in _ORDERS):
            raise FormatError('invalid_table')
        self.order = order.split(',') if order else None
        self.header = None
        self.delimiter = None
        self.quoted = False

    def _row(self, raw):
        wrapped = raw.startswith('|') and raw.endswith('|') and raw.count('|') >= 3
        if wrapped:
            raw = raw[1:-1].strip()
        delimiters = ['|'] if wrapped else [sep for sep in _DELIMITERS if sep in raw]
        if not delimiters:
            self.header = None
            return _standalone(raw)
        if not wrapped and not self.header and not self.order and _CREDENTIAL_LINE.match(raw):
            if _SECOND_ENDPOINT.search(raw):
                raise FormatError('invalid_table')
            return _standalone(raw)
        if self.header and self.delimiter in delimiters:
            delimiter = self.delimiter
        else:
            self.header = None
            delimiter = delimiters[0]
        try:
            cells = next(csv.reader([raw], delimiter=delimiter, strict=True))
        except csv.Error:
            # A continuation of a broken CSV cell may itself resemble an
            # endpoint. Never give it another chance as an independent line.
            self.quoted = raw.count('"') % 2 == 1
            raise FormatError('invalid_table') from None
        if wrapped:
            cells = [cell.strip() for cell in cells]
        if (self.header and delimiter == '|' and len(cells) == len(self.header)
                and all(re.fullmatch(r':?-{3,}:?', cell.strip()) for cell in cells)):
            return None
        roles = [_role(cell) for cell in cells]
        if 'host' in roles and ('port' in roles or all(roles)):
            self.header = None
            self.header = _header(roles)
            self.delimiter = delimiter
            return None
        pairs = [_named(cell) for cell in cells]
        if all(pairs):
            self.header = None
            if len(dict(pairs)) != len(pairs):
                raise FormatError('invalid_table')
            return _record(dict(pairs), labeled=True)
        columns = self.header or self.order
        if not columns and any(pairs):
            raise FormatError('invalid_table')
        if not columns and len(cells) == 2 and ('.' in cells[0] or cells[0].startswith('[')):
            columns = ['host', 'port']
        if not columns:
            raise FormatError('ambiguous_columns' if len(cells) in (3, 4) else 'invalid_table')
        if len(cells) != len(columns):
            raise FormatError('invalid_table')
        return _record(dict(zip(columns, cells)))

    def records(self, lines):
        """Yield the physical line number and either a record or a fixed code."""
        block = {}
        start = 0
        # A sentinel also flushes the last block without giving it a new line number.
        for line in range(1, len(lines) + 2):
            original = lines[line - 1] if line <= len(lines) else ''
            if self.quoted:
                self.quoted = original.count('"') % 2 == 0
                continue
            raw = _BULLET.sub('', original.strip(' '))
            named = _block_field(raw, table=self.header, in_block=block) if len(original) <= 4096 else None
            # An account login in a letter must not attach to a later proxy.
            if block and (not named or (named[0] == 'host' and block.keys() & {'host', 'user', 'password'})):
                try:
                    yield start, _record(block, labeled=True), None
                except FormatError as exc:
                    yield start, None, str(exc)
                block = {}
            if not raw.strip() or raw.startswith('#'):
                self.header = None
                continue
            if len(original) > 4096:
                yield line, None, 'too_long'
                continue
            # Do not let an action link, account token or letter footer
            # become a candidate or bridge unrelated blocks of credentials.
            if _SERVICE.match(raw) or (len(lines) > 1 and not named and _message_text(raw)):
                self.header = None
                continue
            if named:
                self.header = None
                if not block:
                    start = line
                if named[0] in block:
                    block = {}
                    yield line, None, 'invalid_table'
                else:
                    block[named[0]] = named[1]
                continue
            try:
                record = self._row(raw)
            except FormatError as exc:
                yield line, None, str(exc)
                continue
            if record:
                yield line, record, None

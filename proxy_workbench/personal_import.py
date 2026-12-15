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
    'user': ('username', 'user', 'login', 'user name', 'логин', 'пользователь'),
    'password': ('password', 'pass', 'passwd', 'pwd', 'пароль'),
}
_ROLES = {name: key for key, names in _NAMES.items() for name in names}
_LABEL = re.compile(r'([\w ]{1,24})\s*(?:=\s*|:\s+)(.*)')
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
    match = _LABEL.fullmatch(cell.strip())
    if match and (role := _role(match[1])):
        return role, match[2]
    return None


def _record(fields):
    """Keep raw credentials separate, including literal percent signs."""
    host = fields.get('host', '').strip()
    if not host or any(c.isspace() for c in host):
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
    if 'user' in fields or 'password' in fields:
        if not fields.get('user') or not fields.get('password'):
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
        delimiters = [sep for sep in _DELIMITERS if sep in raw]
        if not delimiters:
            self.header = None
            # A numeric password in a pasted letter is not a host:port pair.
            name, _, number = raw.partition(':')
            if _role(name) in ('user', 'password', 'port') and number.isdigit():
                raise FormatError('invalid_credentials')
            return Record(raw)
        if not self.header and not self.order and _CREDENTIAL_LINE.match(raw):
            if _SECOND_ENDPOINT.search(raw):
                raise FormatError('invalid_table')
            return Record(raw)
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
            return _record(dict(pairs))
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
            named = _named(raw) if len(original) <= 4096 and not any(s in raw for s in _DELIMITERS) else None
            if block and (not named or (named[0] == 'host' and 'host' in block)):
                try:
                    yield start, _record(block), None
                except FormatError as exc:
                    yield start, None, str(exc)
                block = {}
            if not raw.strip() or raw.startswith('#'):
                self.header = None
                continue
            if len(original) > 4096:
                yield line, None, 'too_long'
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

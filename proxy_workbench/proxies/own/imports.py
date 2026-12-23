"""Line and column boundaries for local, private-list imports.

Only explicit labels can turn prose into a record. The ordinary endpoint
parser still validates every address. No input is included in diagnostics.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from ..sources.importer import ROLE_ALIASES

_DELIMITERS = ('\t', ';', '|', ',')
_ORDERS = {
    'host,port,user,password', 'host,port,password,user',
    'user,password,host,port', 'password,user,host,port',
    'host,user,password', 'host,password,user',
}
_NAMES = {
    'host': (*ROLE_ALIASES['host'], 'proxy host', 'хост', 'адрес', 'сервер', 'прокси',
             'ip адрес', 'адрес прокси', 'хост прокси', 'адреса', 'проксі', 'ip адреса', 'адреса проксі',
             'adresse', 'ip adresse', 'proxy adresse', 'servidor', 'dirección', 'direccion',
             'dirección ip', 'direccion ip'),
    'port': (*ROLE_ALIASES['port'], 'порт', 'порт прокси', 'порт проксі', 'puerto'),
    'scheme': (*ROLE_ALIASES['scheme'], 'протокол', 'тип', 'схема', 'protokoll', 'typ',
               'protocolo', 'tipo'),
    'user': ('username', 'user', 'login', 'user name', 'proxy user', 'proxy login', 'proxy username',
             'логин', 'пользователь', 'логин прокси', 'имя пользователя', 'пользователь прокси',
             'логін', 'користувач', "ім'я користувача", 'логін проксі',
             'benutzer', 'benutzername', 'anmeldename', 'usuario', 'nombre de usuario'),
    'password': ('password', 'pass', 'passwd', 'pwd', 'proxy password', 'пароль', 'пароль прокси',
                 'пароль проксі', 'passwort', 'kennwort', 'contraseña', 'contrasena'),
}
# Table-only columns that never carry an address or a credential. Their cells
# are dropped. Any other unrecognized heading still rejects the table, so a
# token, key or second password column can never be silently discarded.
_SAFE = (
    *ROLE_ALIASES['country'], 'страна', 'країна', 'land', 'país', 'pais', 'region', 'регион', 'регіон',
    'región', 'city', 'город', 'місто', 'stadt', 'ciudad',
    'comment', 'comments', 'note', 'notes', 'description', 'комментарий', 'примечание', 'описание',
    'коментар', 'примітка', 'опис', 'kommentar', 'notiz', 'bemerkung', 'beschreibung', 'comentario',
    'nota', 'notas', 'descripción', 'descripcion',
    'label', 'tag', 'name', 'название', 'метка', 'назва', 'мітка', 'bezeichnung', 'etiqueta',
    'id', '№', 'no', 'nr', 'номер',
    'expires', 'expiry', 'expiration', 'valid until', 'срок', 'срок действия', 'действует до',
    'термін дії', 'дійсний до', 'gültig bis', 'ablaufdatum', 'vencimiento', 'válido hasta',
    'provider', 'провайдер', 'постачальник', 'anbieter', 'proveedor', 'status', 'статус', 'estado',
)


def _fold(word):
    """Spelling variants of one heading: case, ё, NBSP, hyphens, apostrophes, colon."""
    word = re.sub(r"[\u2019\u02bc`\u00b4]", "'", word.casefold().replace('ё', 'е'))
    return ' '.join(re.sub(r'[_\-]+', ' ', word).split()).removesuffix(':').strip()


def _index(groups):
    index = {}
    for key, names in groups:
        for name in names:
            if index.setdefault(_fold(name), key) != key:
                raise AssertionError(f'heading {name!r} has two meanings')
    return index


_ROLES = _index(_NAMES.items())
_COLUMNS = _index([*_NAMES.items(), ('skip', _SAFE)])
_FIELD_NAME = r"([\w '’ʼ`´-]{1,32})"
_LABEL = re.compile(_FIELD_NAME + r'\s*(?:=\s*|:\s+)(.*)')
_COMPACT = re.compile(_FIELD_NAME + r':("[^\r\n]*|[^\s]+)')
_PAIR = re.compile(_FIELD_NAME + r':? *(?:\t|\|) *([^\t|]+)')
_BLOCK_VALUE = re.compile(_FIELD_NAME + r' *([:=|\t]) *(.*)')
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
_FOUR = re.compile(r'([\w.-]+|\[[a-f0-9:.]+\]):([0-9]{1,5}):([^:]*):(.*)', re.IGNORECASE)
_QUOTED = re.compile(r'"((?:[^"]|"")*)"')


class FormatError(Exception):
    """Only these explicitly raised codes may appear in an issue."""


class _UnclosedQuote(FormatError):
    """Skip possible continuation lines without retrying them as addresses."""


def _literal(value, code):
    """Remove one pair of field quotes. CSV doubled quotes represent one quote."""
    match = _QUOTED.fullmatch(value)
    if not match:
        if value.count('"') % 2:
            raise _UnclosedQuote(code)
        raise FormatError(code)
    return match[1].replace('""', '"')


def _outside_quotes(raw):
    """Hide quoted separators while keeping original field offsets."""
    masked = list(raw)
    start = 0
    while (pos := raw.find('"', start)) != -1:
        before = pos - 1
        while before >= 0 and raw[before] == ' ':
            before -= 1
        if before >= 0 and raw[before] not in (*_DELIMITERS, ':', '='):
            start = pos + 1
            continue
        field = _QUOTED.match(raw, pos)
        if not field:
            raise _UnclosedQuote('invalid_table')
        start = field.end()
        masked[pos:start] = ' ' * (start - pos)
    return ''.join(masked)


@dataclass(frozen=True, repr=False)
class Record:
    address: str
    user: str | None = None
    password: str | None = None


def _role(word):
    return _ROLES.get(_fold(word))


def _columns(cells):
    """Header roles; trailing empty headings from a spreadsheet export are dropped."""
    cells = list(cells)
    while len(cells) > 1 and not cells[-1].strip():
        cells.pop()
    return [_COLUMNS.get(_fold(cell)) for cell in cells]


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
    if re.fullmatch(r'https?://[^/\s?#,;|]+(?:[?#]\S*|/[^\s,;|]+)', raw, re.IGNORECASE):
        return True
    return ' ' in raw and not re.search(r'[0-9:=@|\t;,"]', raw.removesuffix(','))


def _block_field(raw, *, table, in_block):
    if (field := _BLOCK_VALUE.fullmatch(raw)):
        role = _role(field[1])
        if not in_block and role in ('user', 'password') and field[3].startswith('"') and raw.count('"') % 2:
            raise _UnclosedQuote('invalid_credentials')
        if in_block and role in ('user', 'password'):
            # A credential occupies the rest of its own line. Never send
            # any part of it back through the endpoint or CSV parser.
            separator, value = field[2], field[3]
            if (role == 'user' and {'user', 'password'} <= in_block.keys()
                    and _CREDENTIAL_LINE.match(raw) and re.search(r'@[^\s]+:[0-9]{1,5}/?$', value)):
                # The preceding pair is complete. Preserve an adjacent
                # standalone user:password@host:port record.
                return None
            if separator in (':', '=') and value.startswith('\t'):
                value = value[1:].lstrip(' ')
            elif separator == ':' and value.startswith('| '):
                # A vertical table can have a colon after the label.
                value = value[1:].lstrip(' ')
            if value.startswith('"'):
                _literal(value, 'invalid_credentials')  # reject unfinished blocks before the next physical line
                return role, value
            if (separator in ('|', '\t') and re.search(r'[|\t]', value)
                    or role == 'user' and re.search(r'@[^\s]+:[0-9]{1,5}/?$', value)
                    or _SECOND_ENDPOINT.search(value)
                    or any(_named(part) or _SERVICE.match(part.strip())
                           for part in re.split(r'[;,|\t]', value)[1:])):
                raise FormatError('invalid_credentials')
            return role, value
    if not any(sep in raw for sep in _DELIMITERS):
        return _named(raw)
    # A two-column vertical table is explicitly labeled on every line.
    # An ordinary header such as host | port takes precedence.
    pair = _PAIR.fullmatch(raw) if not table else None
    if (pair and (role := _role(pair[1])) and (in_block or not _role(pair[2]))
            and not _named(pair[2]) and '"' not in pair[2]):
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
            if labeled and value and value.startswith('"'):
                value = fields[key] = _literal(value, 'invalid_credentials')
            elif labeled and value and any(c.isspace() for c in value):
                raise FormatError('invalid_credentials')
            if (not value or not value.strip() or '://' in value or _SERVICE.match(value.strip())
                    or (labeled and any(_SERVICE.match(part.strip()) for part in re.split(r'[;,|\t]', value)[1:]))):
                raise FormatError('invalid_credentials')
        if '@' in host:
            raise FormatError('invalid_table')
    return Record(host, fields.get('user'), fields.get('password'))


def _header(columns):
    named = [column for column in columns if column != 'skip']
    if (None in columns or len(set(named)) != len(named) or 'host' not in columns
            or ('user' in columns) != ('password' in columns)):
        raise FormatError('invalid_table')
    return columns


def exported_access(fields):
    """One explicitly mapped private export row. Credentials are literal cells."""
    from . import desk as personal

    fields = fields.copy()
    if type(fields.get('port')) is int:
        fields['port'] = str(fields['port'])
    if fields.keys() not in ({'scheme', 'host', 'port'}, {'scheme', 'host', 'port', 'user', 'password'}):
        raise FormatError('invalid_table')
    if fields.get('user') in (None, '') and fields.get('password') in (None, ''):
        fields.pop('user', None)
        fields.pop('password', None)
    if any(type(value) is not str or '\ufffd' in value for value in fields.values()):
        raise FormatError('invalid_table')
    host = fields['host'].strip()
    if ':' in host and not host.startswith('['):
        fields['host'] = '[' + host + ']'
    row = _record(fields)
    entry = personal.parse_entry(row.address)
    if row.user is None:
        return entry
    scheme = entry.endpoint.scheme
    return personal.Entry(entry.endpoint, personal._credential(row.user, scheme, login=True),
                          personal._credential(row.password, scheme))


class MixedRows:
    """One header applies only to the current contiguous table."""

    def __init__(self, order=None):
        if order is not None and (not isinstance(order, str) or order not in _ORDERS):
            raise FormatError('invalid_table')
        self.order = order.split(',') if order else None
        self.header = None
        self.delimiter = None
        self.quoted = False
        self.separator = None

    def _row(self, raw):
        wrapped = raw.startswith('|') and raw.endswith('|') and raw.count('|') >= 3
        if wrapped:
            raw = raw[1:-1].strip()
        if '"' in raw and not wrapped and (fields := _FOUR.fullmatch(raw)):
            host, port, user, password = fields.groups()
            if user.startswith('"') or password.startswith('"'):
                if not password.startswith('"') and _SECOND_ENDPOINT.search(password):
                    raise FormatError('invalid_credentials')
                return _record({'host': host, 'port': port, 'user': user, 'password': password}, labeled=True)
        visible = _outside_quotes(raw) if '"' in raw else raw
        delimiters = ['|'] if wrapped else [sep for sep in _DELIMITERS if sep in visible]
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
            delimiter = self.separator if self.separator in delimiters else delimiters[0]
        if '"' in raw:
            # Keep the quotes after a label (Login="...") until _record.
            # Ordinary quoted CSV cells are already literal at this point.
            cells = []
            start = 0
            for end, char in enumerate(visible + delimiter):
                if char == delimiter:
                    cell = raw[start:end]
                    stripped = cell.strip(' ')
                    if stripped.startswith('"'):
                        cell = _literal(stripped, 'invalid_table')
                    elif wrapped:
                        cell = cell.strip()
                    cells.append(cell)
                    start = end + 1
        else:
            cells = raw.split(delimiter)
            if wrapped:
                cells = [cell.strip() for cell in cells]
        if (self.header and delimiter == '|' and len(cells) == len(self.header)
                and all(re.fullmatch(r':?-{3,}:?', cell.strip()) for cell in cells)):
            return None
        roles = _columns(cells)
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
        if len(cells) > len(columns) and not any(cell.strip() for cell in cells[len(columns):]):
            cells = cells[:len(columns)]
        if len(cells) != len(columns):
            raise FormatError('invalid_table')
        return _record({key: value for key, value in zip(columns, cells) if key != 'skip'})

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
            if block and len(original) > 4096:
                # Do not silently downgrade an overlong credential to an
                # unauthenticated host/port pair.
                field = _BLOCK_VALUE.match(raw[:64])
                if field and _role(field[1]) in ('user', 'password'):
                    block = {}
                    yield line, None, 'too_long'
                    continue
            try:
                named = _block_field(raw, table=self.header, in_block=block) if len(original) <= 4096 else None
            except FormatError as exc:
                self.quoted = isinstance(exc, _UnclosedQuote)
                yield start if block else line, None, str(exc)
                block = {}
                continue
            # An account login in a letter must not attach to a later proxy.
            if block and (not named or (named[0] == 'host' and set(block) != {'scheme'})):
                try:
                    yield start, _record(block, labeled=True), None
                except FormatError as exc:
                    yield start, None, str(exc)
                block = {}
            if not raw.strip() or raw.startswith('#'):
                self.header = None
                continue
            # A spreadsheet hint such as sep=; names the delimiter of the next tables.
            if (hint := re.fullmatch(r'sep=([\t;|,])', raw.strip(' '), re.IGNORECASE)):
                self.header, self.separator = None, hint[1]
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
                    yield start, None, 'invalid_table'
                else:
                    block[named[0]] = named[1]
                continue
            try:
                record = self._row(raw)
            except FormatError as exc:
                self.quoted = isinstance(exc, _UnclosedQuote) and raw.count('"') % 2 == 1
                yield line, None, str(exc)
                continue
            if record:
                yield line, record, None

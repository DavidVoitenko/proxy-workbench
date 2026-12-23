"""Proxy lists for the import dialogs of antidetect browsers.

Each line layout below comes from the vendor's own documentation, linked next to
its definition. Those dialogs have no escape syntax, so a value that would be
read as a separator is reported as skipped instead of being written broken.
`antidetect_push` sends the same rows to a browser's API, where any value fits.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
import os
from pathlib import Path
import tempfile
from urllib.parse import quote, urlsplit

from proxy_workbench.unblock.nodes import model
from proxy_workbench.unblock.nodes.model import UnblockError


MAX_ROWS = 5000
MAX_ACCOUNT = 255           # The SOCKS5 limit, and the shortest vendor limit (Octo Browser).
MAX_LABEL = 100
MAX_LINK = 512              # The shortest vendor limit (Dolphin{anty}).
SCHEMES = ('http', 'https', 'socks4', 'socks5', 'ssh')
LOCAL_USER = 'workbench'    # The account name of every protected local port.
_FORMULA = '=+-@'


def change_link(value):
    """A provider's link that changes the exit address, safe inside `[...]` and `{...}`."""
    if type(value) is not str or len(value) > MAX_LINK or not value.isascii() or not value.isprintable() \
            or any(c in value for c in ' "<>\\^`|'):
        raise UnblockError('invalid_change_url')
    try:
        parts = urlsplit(value)
        bracketed = '[' in parts.netloc or ']' in parts.netloc
        known = parts.scheme in ('http', 'https') and parts.hostname and parts.port != 0
    except ValueError:
        raise UnblockError('invalid_change_url') from None
    if not known or bracketed:
        raise UnblockError('invalid_change_url')
    for char in '[]{}':
        value = value.replace(char, quote(char))
    if len(value) > MAX_LINK:
        raise UnblockError('invalid_change_url')
    return value


def _account(value):
    if value is None:
        return ''
    if type(value) is not str or len(value.encode('utf-8', 'surrogatepass')) > MAX_ACCOUNT or not value.isprintable():
        raise UnblockError('invalid_account')
    return value


def clean_label(value, reserved=''):
    """One printable line that no spreadsheet treats as a formula."""
    text = ''.join(c if c.isprintable() and c not in reserved else ' ' for c in str(value or ''))
    return ' '.join(text.split()).lstrip(_FORMULA + ' ')[:MAX_LABEL].rstrip()


@dataclass(frozen=True)
class Row:
    """One proxy. The account and the change link never reach `repr` or `public()`."""

    scheme: str
    host: str
    port: int
    username: str = field(default='', repr=False)
    password: str = field(default='', repr=False)
    country: str = ''
    label: str = ''
    change_url: str = field(default='', repr=False)

    @classmethod
    def of(cls, value):
        """Validate a `Row`, a mapping or any object with the same attribute names."""
        read = value.get if isinstance(value, Mapping) else lambda name: getattr(value, name, None)
        scheme = read('scheme')
        scheme = scheme.lower() if type(scheme) is str else ''
        scheme = 'socks5' if scheme == 'socks5h' else scheme
        if scheme not in SCHEMES:
            raise UnblockError('unsupported_scheme')
        host = model.host(read('host'))
        if '%' in host:     # A scoped address means nothing on another device.
            raise UnblockError('invalid_server')
        link = read('change_url')
        return cls(scheme, host, model.port(read('port')), _account(read('username')), _account(read('password')),
                   clean_label(read('country')), clean_label(read('label')), change_link(link) if link else '')

    @property
    def address(self):
        return f'[{self.host}]:{self.port}' if ':' in self.host else f'{self.host}:{self.port}'

    @property
    def identity(self):
        return self.scheme, self.host, self.port, self.username, self.password

    @property
    def title(self):
        """A name for services that require one. It holds no account data."""
        return self.label or f'{self.country} {self.scheme} {self.address}'.strip()

    def public(self):
        return dict(scheme=self.scheme, host=self.host, port=self.port, country=self.country, label=self.label,
                    account=bool(self.username or self.password), change_url=bool(self.change_url))


def _aligned(values, count):
    """One value per row from a single string, a sequence of the same length or None."""
    if values is None:
        return [None] * count
    if type(values) is str:
        return [values] * count
    values = list(values)
    if len(values) != count:
        raise UnblockError('length_mismatch')
    return values


def prepare(rows, *, include_credentials, names=None, change_url=None):
    """Validated `(index, Row)` pairs and the rows that cannot be used, with a reason.

    `names` is one name per row or a prefix that receives a number. `change_url`
    is one link for all rows or one per row, and replaces the link of the row.
    Such a link usually carries an access key, so it leaves with the credentials.
    """
    rows = list(rows)
    if len(rows) > MAX_ROWS:
        raise UnblockError('too_many_rows')
    if type(names) is str:      # An empty prefix keeps the names of the rows. The number must survive the limit.
        names = [f'{names[:MAX_LABEL - 5]} {number}' for number in range(1, len(rows) + 1)] if names.strip() else None
    names, links = _aligned(names, len(rows)), _aligned(change_url, len(rows))
    usable, skipped, seen = [], [], set()
    for index, (value, name, link) in enumerate(zip(rows, names, links)):
        try:
            row = Row.of(value)
            if name:
                row = replace(row, label=clean_label(name))
            if link:
                row = replace(row, change_url=change_link(link))
        except UnblockError as error:
            skipped.append(dict(index=index, reason=error.code))
            continue
        if not include_credentials:
            row = replace(row, username='', password='', change_url='')
        if row.identity in seen:
            skipped.append(dict(index=index, reason='duplicate'))
            continue
        seen.add(row.identity)
        usable.append((index, row))
    return usable, skipped


def _url(row):
    account = f'{row.username}:{row.password}@' if row.username else ''
    return f'{row.scheme}://{account}{row.address}'


def _colon(row):
    return f'{row.address}:{row.username}:{row.password}' if row.username else row.address


def _plain(row, name, link):
    return _colon(row)


def _octo(row, name, link):
    return _url(row)


def _adspower(row, name, link):
    return _url(row) + (f'[{link}]' if link else '') + (f'{{{name}}}' if name else '')


def _dolphin(row, name, link):
    return _url(row) + (f':{name}' if name else '') + (f'[{link}]' if link else '')


def _gologin(row, name, link):
    return _url(row) + (f'[{link}]' if link else '') + (f':{name}' if name else '')


def _morelogin(row, name, link):
    return _url(row) + (f'[{link}]' if link else '')


def _kameleo(row, name, link):
    account = f'{quote(row.username, safe="")}:{quote(row.password, safe="")}@' if row.username else ''
    return account + row.address


@dataclass(frozen=True)
class Format:
    id: str
    title: str
    schemes: tuple
    line: object = field(repr=False)
    doc: str
    extension: str = 'txt'
    typed: bool = True          # False: one file holds one proxy type, chosen in the import dialog.
    name: str = ''              # 'always', 'account' (only next to a login) or '' (no name in the text).
    change_url: str = ''        # The same values for the link that changes the address.
    ipv6: bool = False          # True only where the vendor documents the bracketed form.
    batch: int = 0              # The most lines one import accepts. 0: not stated.
    reserved: str = ''          # Characters the import would read as separators inside an account.
    layout: tuple = ()          # What to choose in the dialog: with an account, without one.

    def public(self):
        return dict(id=self.id, title=self.title, extension=self.extension, schemes=list(self.schemes),
                    typed=self.typed, name=bool(self.name), change_url=bool(self.change_url), ipv6=self.ipv6,
                    batch=self.batch, doc=self.doc)


_INCOGNITON = 'https://docs.incogniton.com/proxy-management/integrating-proxies'

FORMATS = {item.id: item for item in (
    # socks5://username:password@192.168.0.1:8000[Change IP URL]{remark}, IPv6 host in [ ], up to 500 lines.
    Format('adspower', 'AdsPower', ('http', 'https', 'socks5', 'ssh'), _adspower,
           'https://help.adspower.com/docs/proxy_list',
           name='always', change_url='always', ipv6=True, batch=500, reserved=':@/?#[]{}'),
    # socks5://login:password@192.168.0.1:8000 and, from the FAQ, ":name" and then "[link]" at the end:
    # https://docs.dolphin-anty.com/en/faq/proxy
    Format('dolphin', 'Dolphin{anty}', ('http', 'socks4', 'socks5'), _dolphin,
           'https://docs.dolphin-anty.com/en/working-with-proxies/how-to-add-a-proxy-in-dolphin-anty',
           name='account', change_url='always', reserved=':@/?#[]'),
    # socks5://login:password@192.168.0.1:8000[https://change-my-ip.com]:name. Without a login the
    # third field is read as one, so a name or a link is written only next to an account.
    Format('gologin', 'GoLogin', ('http', 'socks5'), _gologin,
           'https://gologin.com/docs/proxy/proxy-management/adding-proxies',
           name='account', change_url='account', reserved=':@/?#[]'),
    # ip:port:username:password or ip:port, protocol chosen in the dialog, up to 25 in "Proxy list".
    Format('multilogin', 'Multilogin', ('http', 'https', 'socks5'), _plain,
           'https://multilogin.com/help/http-and-socks-proxies/', typed=False, batch=25, reserved=':'),
    # protocol://login:password@ip:port in "Bulk Add"; names are a prefix typed in the same window.
    Format('octo', 'Octo Browser', ('http', 'https', 'socks5', 'ssh'), _octo,
           'https://docs.octobrowser.net/en/proxy/bulk-add/', reserved=':@/?#'),
    # The type and the {host}:{port}:{user}:{pass} layout are chosen in the import window.
    Format('undetectable', 'Undetectable', ('http', 'socks5'), _plain,
           'https://docs.undetectable.io/mass-management/proxy-manager/', typed=False, reserved=':',
           layout=('{host}:{port}:{user}:{pass}', '{host}:{port}')),
    # ip:port:username:password, one per line, pasted into "Bulk add". The form names its web type "HTTPS".
    Format('incogniton', 'Incogniton', ('http', 'https', 'socks5'), _plain, _INCOGNITON,
           typed=False, reserved=':'),
    # The same rows through "Load from file", which takes a CSV file.
    Format('incogniton_csv', 'Incogniton (CSV)', ('http', 'https', 'socks5'), _plain, _INCOGNITON,
           extension='csv', typed=False, reserved=':,;"\''),
    # ProxyType://ProxyAccount:ProxyPassword@ProxyHost:ProxyPort[Refresh URL], IPv6 host in [ ], up to 100.
    Format('morelogin', 'MoreLogin', ('http', 'https', 'socks5', 'ssh'), _morelogin,
           'https://support.morelogin.com/en/articles/10204324-add-proxy',
           change_url='always', ipv6=True, batch=100, reserved=':@/?#[]{}'),
    # username:password@hostname:port for one profile at a time, URL-encoded, IPv6 host in [ ].
    Format('kameleo', 'Kameleo', ('http', 'https', 'socks5', 'ssh'), _kameleo,
           'https://help.kameleo.io/article/53-supported-proxy-connection-strings',
           typed=False, ipv6=True, batch=1),
)}


@dataclass(frozen=True)
class Export:
    """Ready text plus everything that did not fit into it."""

    format: Format
    lines: tuple = field(repr=False)
    skipped: tuple = ()     # dict(index, reason)
    omitted: tuple = ()     # dict(index, field): the row is written without this field
    scheme: str = ''        # The proxy type to choose in the browser when the text does not carry it.
    layout: str = ''        # The line layout to choose in the browser, where it asks for one.

    @property
    def content(self):
        return ''.join(line + '\n' for line in self.lines).encode()

    @property
    def parts(self):
        """The same lines in pieces that one import accepts."""
        size = self.format.batch or len(self.lines) or 1
        return tuple(''.join(line + '\n' for line in self.lines[start:start + size]).encode()
                     for start in range(0, len(self.lines), size))

    @property
    def filename(self):
        kind = f'-{self.scheme}' if self.scheme else ''
        return f'proxies-{self.format.id.removesuffix("_csv")}{kind}.{self.format.extension}'

    def public(self):
        return dict(format=self.format.id, count=len(self.lines), parts=len(self.parts), filename=self.filename,
                    scheme=self.scheme, layout=self.layout, skipped=list(self.skipped), omitted=list(self.omitted))


def _refusal(fmt, row, scheme, layout):
    """Why this row cannot be a line of this format, or None."""
    if row.scheme not in fmt.schemes:
        return 'unsupported_scheme'
    if scheme and row.scheme != scheme:
        return 'other_scheme'
    if ':' in row.host and not fmt.ipv6:
        return 'ipv6_not_documented'
    if bool(row.username) != bool(row.password):
        return 'incomplete_account'
    if fmt.reserved and any(c.isspace() or c in fmt.reserved for c in row.username + row.password):
        return 'reserved_character'
    if fmt.extension == 'csv' and any(value[:1] in tuple(_FORMULA) for value in (row.username, row.password)):
        return 'formula'
    if fmt.layout and layout and fmt.layout[not row.username] != layout:
        return 'other_layout'
    return None


def export(rows, fmt, *, include_credentials, names=None, change_url=None, scheme=None):
    """Lines for one import dialog, with the skipped rows and the reasons.

    A format without the proxy type in its text holds one type per file: `scheme`,
    or the type of the first suitable row.
    """
    fmt = FORMATS.get(fmt) if type(fmt) is str else fmt
    if not isinstance(fmt, Format):
        raise UnblockError('unknown_format')
    if scheme is not None and scheme not in fmt.schemes:
        raise UnblockError('unsupported_scheme')
    usable, skipped = prepare(rows, include_credentials=include_credentials, names=names, change_url=change_url)
    lines, omitted, layout = [], [], ''
    for index, row in usable:
        reason = _refusal(fmt, row, scheme, layout)
        if reason:
            skipped.append(dict(index=index, reason=reason))
            continue
        if not fmt.typed:
            scheme = row.scheme
        if fmt.layout:
            layout = fmt.layout[not row.username]
        values = dict(name=clean_label(row.label or row.country, ':[]{}'), change_url=row.change_url)
        for key, value in values.items():
            place = getattr(fmt, key)
            if value and not (place == 'always' or place == 'account' and row.username):
                omitted.append(dict(index=index, field=key))
                values[key] = ''
        lines.append(fmt.line(row, values['name'], values['change_url']))
    skipped.sort(key=lambda item: item['index'])
    return Export(fmt, tuple(lines), tuple(skipped), tuple(omitted), scheme or '', layout)


def render(rows, fmt, *, include_credentials, names=None, change_url=None, scheme=None) -> bytes:
    """The text alone. Use `export` to show which rows did not fit."""
    return export(rows, fmt, include_credentials=include_credentials, names=names, change_url=change_url,
                  scheme=scheme).content


def save(path, content):
    """Replace a file atomically. Only the current user can read it, since it may hold passwords."""
    path = Path(path)
    handle, temporary = tempfile.mkstemp(prefix='.antidetect-', dir=path.parent)     # Created with mode 0600.
    try:
        with os.fdopen(handle, 'wb') as output:
            output.write(content)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
    return path


def local_row(port, password='', *, scheme='socks5', host='127.0.0.1', label='', country=''):
    """A Workbench port as a proxy. A protected port uses a fixed account name and its own key."""
    return Row.of(dict(scheme=scheme, host=host, port=port, username=LOCAL_USER if password else '',
                       password=password, label=label, country=country))


def group_rows(status, *, scheme='socks5', ids=None):
    """Running group ports from `GroupPorts.status()`. One port accepts both HTTP and SOCKS5."""
    if scheme not in ('http', 'socks5'):
        raise UnblockError('unsupported_scheme')
    wanted = None if ids is None else set(ids)
    return [local_row(group['port'], scheme=scheme, host=group['host'], label=group['name'],
                      country=group.get('country') or '')
            for group in status['groups'] if group['running'] and (wanted is None or group['id'] in wanted)]

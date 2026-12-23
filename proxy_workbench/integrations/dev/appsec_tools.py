"""Settings that chain Burp Suite, OWASP ZAP or mitmproxy to a Workbench port.

    your browser or app -> the tool -> a Workbench port -> your own service

    render(tool, host, port, username, password, targets) -> {file name: bytes}
        The upstream proxy and the hosts under test, in the tool's own format.
        Traffic of other hosts is dropped (Burp), left out of the scope (ZAP) or
        passed on undecrypted and unrecorded (mitmproxy).
    save(directory, files, replace=False) -> [Path]
        Private files, because they may hold the password of the port.
    har_summary(path, targets=None) -> dict
        The redirect report for a HAR of ZAP or mitmproxy. Burp has no HAR
        export, so its "Save items" XML is read as one.
    main(argv) -- the same from a terminal.

Nothing here starts a tool, sends a request or touches a certificate store.

Sources of the formats, checked with ZAP 2.17.1 and mitmproxy 12.3.2:
    https://docs.mitmproxy.org/stable/concepts/options/
    https://www.zaproxy.org/docs/desktop/addons/automation-framework/environment/
    https://www.zaproxy.org/docs/desktop/addons/network/options/connection/
    https://portswigger.net/burp/documentation/desktop/settings/network/connections
    https://portswigger.net/burp/documentation/desktop/settings/project/scope
"""
from __future__ import annotations

import argparse
import base64
from dataclasses import dataclass
import getpass
import ipaddress
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit
from xml.parsers import expat

from proxy_workbench.sites.regions import redirect_report
from proxy_workbench.base.i18n import tr, utf8_output
from proxy_workbench.unblock.nodes import model
from proxy_workbench.unblock.nodes.model import UnblockError


TOOLS = ('burp', 'zap', 'mitmproxy')
HOST = '127.0.0.1'
LOCAL_USER = 'workbench'    # The account name of every protected local port.
MAX_TARGETS = 64
MAX_ACCOUNT = 255
CONTEXT = 'workbench'
SPIDER_MINUTES = 5
_PORTS = {'http': 80, 'https': 443}
_MONTHS = ('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec')


# --------------------------------------------------------------------------- hosts under test

@dataclass(frozen=True)
class Target:
    """One host of the user's own application. Without a port, any port of it."""

    host: str
    port: int | None = None
    scheme: str = ''
    subdomains: bool = False

    @classmethod
    def of(cls, value):
        """`app.example.test`, `*.example.test` or `https://app.example.test:8443`."""
        if isinstance(value, cls):
            return value
        if type(value) is not str or not value.isprintable():
            raise UnblockError('invalid_target')
        text = value.strip()
        text = f'[{text}]' if ':' in text and _address(text) else text
        try:
            parts = urlsplit(text if '://' in text else '//' + text)
            scheme, name, number = parts.scheme.lower(), parts.hostname or '', parts.port
        except ValueError:
            raise UnblockError('invalid_target') from None
        if scheme not in ('', *_PORTS) or number == 0 or '@' in parts.netloc:
            raise UnblockError('invalid_target')
        if parts.path not in ('', '/') or parts.query or parts.fragment:
            raise UnblockError('target_path')
        subdomains = name.startswith('*.')
        name = _host(name.removeprefix('*.'))
        if subdomains and ('.' not in name or _address(name)):
            raise UnblockError('target_too_wide')
        if number is None:
            number = _PORTS.get(scheme)
        elif not scheme:
            scheme = {80: 'http', 443: 'https'}.get(number, '')
        return cls(name, number, scheme, subdomains)

    @property
    def local(self):
        """An address of this computer. A remote exit cannot reach it, so the tool connects directly."""
        address = _address(self.host)
        return address.is_loopback if address else self.host == 'localhost' or self.host.endswith('.localhost')

    @property
    def pattern(self):
        """The host as a regular expression that Python and Java read the same way."""
        if ':' in self.host:
            return rf'\[?{self.host}\]?'
        # A label cannot hold a slash, so "https://other/app.example.test" does not match.
        return ('([a-z0-9_-]+[.])*' if self.subdomains else '') + self.host.replace('.', '[.]')

    @property
    def url_pattern(self):
        """Everything up to the path, with a port only where the address would show one."""
        port = '(:[0-9]+)?' if self.port is None else f':{self.port}'
        if self.scheme and self.port == _PORTS[self.scheme]:
            port = f'({port})?'
        return f'{self.scheme or "https?"}://{self.pattern}{port}'

    @property
    def url(self):
        """A page to start from. Without a scheme it is a guess: development servers and unusual ports speak HTTP."""
        plain = self.local if self.port is None else self.port % 1000 != 443        # 443, 8443 and 9443 are HTTPS.
        scheme = self.scheme or ('http' if plain else 'https')
        port = '' if self.port in (None, _PORTS[scheme]) else f':{self.port}'
        return f'{scheme}://{f"[{self.host}]" if ":" in self.host else self.host}{port}/'


def _address(host):
    try:
        return ipaddress.ip_address(host)
    except ValueError:
        return None


def _host(value):
    """An address, or a DNS name in the ASCII form that the tools compare with."""
    address = _address(value)
    if address:
        if address.is_unspecified or address.is_multicast or getattr(address, 'scope_id', None):
            raise UnblockError('invalid_target')
        return str(address)
    if value == '*':
        raise UnblockError('target_too_wide')
    try:
        return redirect_report.normalize_domain(value)
    except redirect_report.InputError:
        raise UnblockError('invalid_target') from None


def parse_targets(values):
    """Distinct targets in the given order. At least one: a tool without a scope would record everything."""
    values = [values] if isinstance(values, (str, Target)) else list(values or ())
    if not values:
        raise UnblockError('no_targets')
    targets = list(dict.fromkeys(Target.of(value) for value in values))
    if len(targets) > MAX_TARGETS:
        raise UnblockError('too_many_targets')
    return targets


# --------------------------------------------------------------------------- settings of the tools

@dataclass(frozen=True, repr=False)
class _Upstream:
    host: str
    port: int
    username: str
    password: str


def _upstream(host, port, username, password):
    username, password = username or '', password or ''
    for value in (username, password):
        # HTTP Basic has one meaning for ASCII only: the tools encode other letters differently.
        if type(value) is not str or len(value) > MAX_ACCOUNT or not value.isascii() \
                or not value.isprintable():
            raise UnblockError('invalid_account')
    if ':' in username:
        raise UnblockError('invalid_account')
    if bool(username) != bool(password):
        raise UnblockError('incomplete_account')
    return _Upstream(model.host(host), model.port(port), username, password)


def _burp(upstream, targets):
    """A partial project configuration. Settings that it does not name keep their values."""
    # The first matching rule wins and no match means a direct connection, so the last rule takes every host.
    # An empty proxy host is Burp's way to write "connect directly".
    servers = [dict(auth_type='none', destination_host=name, enabled=True, proxy_host='', proxy_port=0)
               for target in targets if target.local
               for name in ((target.host, '*.' + target.host) if target.subdomains else (target.host,))]
    rule = dict(auth_type='none', destination_host='*', enabled=True, proxy_host=upstream.host,
                proxy_port=upstream.port)
    if upstream.username:
        rule.update(auth_type='basic', username=upstream.username, password=upstream.password)
    include = []
    for target in targets:
        entry = dict(enabled=True, protocol=target.scheme or 'any', host=f'^{target.pattern}$')
        if target.port is not None:
            entry['port'] = f'^{target.port}$'
        include.append(entry)
    document = dict(
        project_options=dict(connections=dict(
            out_of_scope_requests=dict(drop_all_out_of_scope=True, scope_option='suite'),
            upstream_proxy=dict(servers=[*servers, rule], use_user_options=False))),
        target=dict(scope=dict(advanced_mode=True, exclude=[], include=include)))
    return {'burp-project.json': json.dumps(document, indent=2) + '\n'}


def _properties(values):
    """Java properties. The values are printable ASCII, so only a backslash and a leading space need care."""
    lines = []
    for key, value in values:
        value = str(value).replace('\\', '\\\\')
        if value[:1] == ' ':
            value = '\\' + value
        lines.append(f'{key}={value}\n')
    return ''.join(lines)


def _zap(upstream, targets):
    """Connection settings for `-configfile` and an automation plan with the scope.

    The plan alone cannot sign in to the proxy: ZAP reads the account from it but
    leaves `authEnabled` off. It still names the proxy, because without the first
    file it must fail instead of connecting directly.
    """
    base = 'network.connection.httpProxy.'
    values = [(base + 'enabled', 'true'), (base + 'host', upstream.host), (base + 'port', upstream.port),
              (base + 'authEnabled', 'true' if upstream.username else 'false')]
    if upstream.username:
        values += [(base + 'username', upstream.username), (base + 'password', upstream.password)]
    for number, target in enumerate(target for target in targets if target.local):
        entry = f'{base}exclusions.exclusion({number}).'
        values += [(entry + 'host', f'^{target.pattern}$'), (entry + 'enabled', 'true')]
    # Protected mode: crawling and active scans work only inside the scope of the plan.
    values.append(('view.mode', 'protect'))

    text = json.dumps       # A JSON string of ASCII text is a double-quoted YAML scalar.
    plan = ['env:', '  contexts:', f'  - name: {text(CONTEXT)}', '    urls:']
    # ZAP opens every address of `urls`. A wildcard widens the scope but does not name a page to start from.
    pages = [target for target in targets if not target.subdomains] or targets
    plan += [f'    - {text(target.url)}' for target in pages]
    plan.append('    includePaths:')
    plan += [f'    - {text(target.url_pattern + "(/.*)?")}' for target in targets]
    # ZAP also takes every address of `urls` for an expression, where a dot is any character. Without this
    # rule the scope of app.example.test holds app-example.test, and the crawl would open that foreign host.
    own = '|'.join(target.url_pattern for target in targets)
    plan += ['    excludePaths:', f'    - {text(f"(?!(?:{own})(?:/.*)?$).*")}']
    plan += ['  parameters:', '    failOnError: true', '    progressToStdout: true',
             '  proxy:', f'    hostname: {text(upstream.host)}', f'    port: {upstream.port}']
    if upstream.username:
        plan += [f'    username: {text(upstream.username)}', f'    password: {text(upstream.password)}']
    plan += ['jobs:', '- type: spider', '  parameters:', f'    context: {text(CONTEXT)}',
             f'    maxDuration: {SPIDER_MINUTES}', '    postForm: false', '    logoutAvoidance: true']
    # The HAR is written even when one of the hosts did not answer and the plan stops there.
    plan += ['- type: passiveScan-wait', '- type: export', '  alwaysRun: true', '  parameters:',
             f'    context: {text(CONTEXT)}', '    type: har', '    source: all', '    fileName: "zap.har"']
    return {'zap.properties': _properties(values), 'zap-plan.yaml': '\n'.join(plan) + '\n'}


def _mitmproxy(upstream, targets):
    """`config.yaml` of a separate confdir, which also keeps the certificate authority of this setup."""
    if any(target.local for target in targets):
        raise UnblockError('local_target')      # In upstream mode every request goes to the upstream proxy.
    text, any_port = json.dumps, '[0-9]+'
    address = f'[{upstream.host}]' if ':' in upstream.host else upstream.host
    lines = ['mode:', f'- {text(f"upstream:http://{address}:{upstream.port}")}']
    if upstream.username:
        lines.append(f'upstream_auth: {text(f"{upstream.username}:{upstream.password}")}')
    lines += [f'listen_host: {text(HOST)}', 'allow_hosts:']
    lines += [f'- {text(f"^{target.pattern}:{target.port or any_port}$")}' for target in targets]
    # allow_hosts covers CONNECT only. Plain HTTP of other hosts still passes, so it is kept out of the records.
    records = ' | '.join('~u "^' + target.url_pattern.replace('\\', '\\\\') + '/"' for target in targets)
    lines.append(f'save_stream_filter: {text(records)}')
    return {'config.yaml': '\n'.join(lines) + '\n'}


_RENDER = {'burp': _burp, 'zap': _zap, 'mitmproxy': _mitmproxy}


def render(tool, host, port, username, password, targets) -> dict:
    """File names and contents for one tool. With an account, the contents hold the password."""
    if tool not in TOOLS:
        raise UnblockError('unknown_tool')
    upstream = _upstream(host, port, username, password)
    return {name: text.encode('ascii') for name, text in _RENDER[tool](upstream, parse_targets(targets)).items()}


def launch(tool, directory):
    """The command that starts the tool with saved files. The user runs it, not Workbench."""
    if tool not in TOOLS:
        raise UnblockError('unknown_tool')
    folder = Path(directory).absolute()
    if tool == 'burp':
        return ['java', '-jar', 'burpsuite.jar', f'--config-file={folder / "burp-project.json"}']
    if tool == 'zap':       # A separate home, so the usual settings of ZAP stay as they are.
        return ['zap.bat' if os.name == 'nt' else 'zap.sh', '-dir', str(folder / 'zap-home'),
                '-configfile', str(folder / 'zap.properties'), '-autorun', str(folder / 'zap-plan.yaml')]
    return ['mitmweb', '--set', f'confdir={folder}', '--set', f'hardump={folder / "mitmproxy.har"}']


def save(directory, files, *, replace=False):
    """Write every file with mode 0600, each one atomically. An existing file needs `replace`.

    The tools later keep the recorded traffic in this folder, and ZAP a copy of the
    password. Their files are as open as the folder, so a shared one is refused.
    """
    folder = Path(directory)
    paths = [folder / name for name in files]
    try:
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        if os.name == 'posix' and folder.stat().st_mode & 0o077:
            raise UnblockError('open_folder')
        if not replace and any(os.path.lexists(path) for path in paths):
            raise UnblockError('output_exists')
        for path, content in zip(paths, files.values()):
            handle, temporary = tempfile.mkstemp(prefix='.appsec-', dir=folder)
            try:
                with os.fdopen(handle, 'wb') as output:
                    output.write(content)
                    output.flush()
                    os.fsync(output.fileno())
                os.replace(temporary, path)
            except BaseException:
                Path(temporary).unlink(missing_ok=True)
                raise
    except OSError:
        raise UnblockError('output_failed') from None
    return paths


def group_port(data, selector):
    """The saved port of one group, by its ID or its exact name. Group ports have no password."""
    from proxy_workbench.gateway import group_metrics     # Pulls in the gateway, which the rest of this module does not need.

    state, groups, _ = group_metrics.read_snapshot(data)
    if state != group_metrics.OK:
        raise UnblockError('groups_unavailable')
    found = [group for group in groups if group['id'] == selector] \
        or [group for group in groups if group['name'] == selector]
    if len(found) != 1:
        raise UnblockError('ambiguous_group' if found else 'unknown_group')
    return found[0]['port']


# --------------------------------------------------------------------------- recorded traffic

class _BurpItems:
    """Streams a "Save items" file into HAR entries: address, method, status and Location, nothing else."""

    FIELDS = frozenset(('time', 'url', 'method', 'status', 'response'))
    HEAD = 256 * 1024       # Response headers end long before this. The body is not kept.
    DEPTH = 8               # A field of an item is the third level.

    def __init__(self):
        self.entries, self.path, self.item, self.size, self.encoded = [], [], {}, 0, False
        self.parser = expat.ParserCreate()
        self.parser.buffer_text = True
        self.parser.StartElementHandler = self._start
        self.parser.EndElementHandler = self._end
        self.parser.CharacterDataHandler = self._text
        self.parser.EntityDeclHandler = self._entity

    @staticmethod
    def _entity(*_):
        raise ValueError('entity')      # Burp declares elements only. An entity could expand without a limit.

    def _start(self, name, attributes):
        self.path.append(name)
        if self.path[0] != 'items' or len(self.path) > self.DEPTH:
            raise ValueError('structure')
        if self.path[1:] == ['item']:
            self.item, self.encoded = {}, False
        elif self._field():
            self.item[name], self.size = [], 0
            if name == 'response':
                self.encoded = attributes.get('base64') == 'true'

    def _field(self):
        return len(self.path) == 3 and self.path[1] == 'item' and self.path[2] in self.FIELDS

    def _text(self, text):
        if self._field() and self.size < self.HEAD:
            self.item[self.path[2]].append(text[:self.HEAD - self.size])
            self.size += len(text)

    def _end(self, name):
        self.path.pop()
        if self.path == ['items'] and name == 'item':
            if len(self.entries) >= redirect_report.MAX_ENTRIES:
                raise UnblockError('invalid_har', f'more than {redirect_report.MAX_ENTRIES} items')
            self.entries.append(self._entry({key: ''.join(parts) for key, parts in self.item.items()}))

    def _entry(self, item):
        status, location = item.get('status', '').strip(), self._location(item.get('response', ''))
        return dict(startedDateTime=_burp_time(item.get('time', '')),
                    request=dict(method=item.get('method', ''), url=item.get('url', '')),
                    response=dict(status=int(status) if status.isdecimal() else 0,
                                  headers=[dict(name='Location', value=location)] if location else []))

    def _location(self, text):
        if self.encoded:
            text = ''.join(text.split())
            text = base64.b64decode(text[:len(text) // 4 * 4]).decode('latin-1')
        for line in re.split('\r?\n', text)[1:]:
            name, _, value = line.partition(':')
            if not line or name.strip().lower() == 'location':
                return value.strip()
        return ''


def _burp_time(text):
    """`Mon May 29 07:23:20 WIB 2023` without the zone: one file is written by one computer."""
    match = re.fullmatch(r'\w{3} (\w{3}) (\d\d) (\d\d:\d\d:\d\d) .* ?(\d{4})', text.strip())
    if not match or match[1] not in _MONTHS:
        return None
    return f'{match[4]}-{_MONTHS.index(match[1]) + 1:02}-{match[2]}T{match[3]}+00:00'


def _documents(path):
    """HAR documents to choose from: the file itself, or a Burp table in both directions."""
    limit = redirect_report.DEFAULT_MAX_BYTES
    try:
        if not path.is_file():
            raise UnblockError('har_unreadable')
        with path.open('rb') as handle:
            start = handle.read(256).removeprefix(b'\xef\xbb\xbf').lstrip()
            if start.startswith(b'<'):
                if os.fstat(handle.fileno()).st_size > limit:
                    raise UnblockError('har_too_large')
                handle.seek(0)
                items = _BurpItems()
                items.parser.ParseFile(handle)
                return [dict(log=dict(version='1.2', entries=rows)) for rows in (items.entries, items.entries[::-1])]
        if path.stat().st_size > limit:
            raise UnblockError('har_too_large')
    except OSError:
        raise UnblockError('har_unreadable') from None
    except (expat.ExpatError, ValueError):
        raise UnblockError('invalid_har') from None
    return [redirect_report.read_har(path, limit, 'file')]


def _report(document, hosts):
    entries, counters = redirect_report.parse_entries(document, hosts or (), 'file')
    if hosts is None:
        hosts = {entry.host for entry in entries}
        entries, counters = redirect_report.parse_entries(document, hosts, 'file')
    return redirect_report.build_report([(redirect_report.DEFAULT_REGION, entries, counters)], hosts)


def har_summary(path, targets=None):
    """The report of `redirect_report`: statuses, counters and categories, no addresses or headers.

    `targets` are your own hosts with their subdomains. Without them every recorded
    host is in scope, which suits a file that the tool has already filtered.
    """
    hosts = None if targets is None else list(dict.fromkeys(target.host for target in parse_targets(targets)))
    try:
        reports = [_report(document, hosts) for document in _documents(Path(path))]
    except redirect_report.InputError as error:
        raise UnblockError('invalid_har', str(error)) from None
    # Burp writes the rows as its table is sorted and rounds the time to a second. Within one
    # second only the direction with more complete chains can be the order of the requests.
    return min(reports, key=lambda report: report['totals']['problem_chains'])


# --------------------------------------------------------------------------- command line

MESSAGES = {
    'invalid_target': (
        'Укажите адрес своего сервиса: app.example.test, *.example.test или app.example.test:8443.',
        'Name your own service: app.example.test, *.example.test or app.example.test:8443.'),
    'target_path': ('Укажите только хост и порт, без пути и параметров.',
                    'Give the host and port only, without a path or query.'),
    'target_too_wide': ('Шаблон должен относиться к одному домену, например *.example.test.',
                        'A wildcard must stay inside one domain, for example *.example.test.'),
    'no_targets': ('Добавьте хотя бы один --target: адрес своего сервиса.',
                   'Add at least one --target: the address of your own service.'),
    'too_many_targets': (f'Допускается не больше {MAX_TARGETS} адресов.',
                         f'At most {MAX_TARGETS} targets are accepted.'),
    'local_target': (
        'mitmproxy отправляет в порт Workbench все запросы, поэтому адрес этого компьютера ему не подходит. '
        'Уберите его из --target и открывайте напрямую.',
        'mitmproxy sends every request to the Workbench port, so an address of this computer does not work there. '
        'Remove it from --target and open it directly.'),
    'unknown_tool': ('Выберите burp, zap или mitmproxy.', 'Choose burp, zap or mitmproxy.'),
    'invalid_server': ('Неверный адрес порта Workbench.', 'The address of the Workbench port is not valid.'),
    'invalid_port': ('Укажите порт от 1 до 65535.', 'Choose a port from 1 to 65535.'),
    'invalid_account': ('Логин и пароль принимаются только из печатных символов ASCII, логин без двоеточия.',
                        'The login and password must be printable ASCII, the login without a colon.'),
    'incomplete_account': ('Нужны и логин, и пароль.', 'Both a login and a password are required.'),
    'groups_unavailable': ('В этой папке данных нет сохранённых портов групп.',
                           'This data folder has no saved group ports.'),
    'unknown_group': ('Такой группы нет. Укажите её точное имя или ID.', 'No such group. Give its exact name or ID.'),
    'ambiguous_group': ('Это имя у нескольких групп. Укажите ID.', 'Several groups share this name. Give the ID.'),
    'output_exists': ('В папке уже есть такой файл. Выберите другую папку или добавьте --replace.',
                      'The folder already has such a file. Choose another folder or add --replace.'),
    'open_folder': ('Эту папку могут открыть другие пользователи компьютера, а в ней будут пароль и записи трафика. '
                    'Укажите новую папку.',
                    'Other users of this computer can open this folder, and it will hold the password and recorded '
                    'traffic. Choose a new folder.'),
    'output_failed': ('Не удалось записать файлы в эту папку.', 'The files could not be written to this folder.'),
    'har_unreadable': ('Не удалось прочитать файл.', 'The file could not be read.'),
    'har_too_large': ('Файл больше 64 МиБ.', 'The file is larger than 64 MiB.'),
    'invalid_har': ('Это не HAR 1.2 и не XML из Burp «Save items».',
                    'This is neither HAR 1.2 nor Burp "Save items" XML.'),
}


def _parser():
    parser = argparse.ArgumentParser(prog='proxy-workbench appsec-tools', description=tr(
        'Настройки Burp Suite, OWASP ZAP и mitmproxy для проверки своего приложения через порт Workbench.',
        'Burp Suite, OWASP ZAP and mitmproxy settings for testing your own application through a Workbench port.'))
    parser.add_argument('--tool', choices=TOOLS)
    route = parser.add_mutually_exclusive_group()
    route.add_argument('--port', help=tr('порт Workbench', 'Workbench port'))
    route.add_argument('--group', help=tr(
        'ID или точное имя группы, вместе с --data', 'group ID or exact name, with --data'))
    route.add_argument('--har', type=Path, metavar='FILE', help=tr(
        'отчёт о редиректах из HAR или из XML Burp', 'redirect report from a HAR file or Burp XML'))
    parser.add_argument('--data', type=Path, help=tr('папка данных приложения', 'data folder of the app'))
    parser.add_argument('--host', default=HOST, help=tr('адрес порта Workbench', 'address of the Workbench port'))
    parser.add_argument('--target', action='append', metavar='HOST', help=tr(
        'адрес своего сервиса, можно несколько раз', 'address of your own service, repeatable'))
    parser.add_argument('--username', help=tr(f'логин порта с паролем, обычно {LOCAL_USER}',
                                              f'login of a protected port, {LOCAL_USER} by default'))
    parser.add_argument('--password-stdin', action='store_true', help=tr(
        'прочитать пароль порта из стандартного ввода', 'read the password of the port from standard input'))
    parser.add_argument('--output', type=Path, metavar='FOLDER', help=tr('папка для файлов', 'folder for the files'))
    parser.add_argument('--replace', action='store_true', help=tr('заменить прежние файлы', 'replace existing files'))
    return parser


def _password():
    try:
        if sys.stdin.isatty():
            return getpass.getpass(tr('Пароль порта: ', 'Password of the port: '))
        # Bytes, because Windows would read a UTF-8 file in its own code page.
        line = sys.stdin.buffer.readline(4 * MAX_ACCOUNT)
        return line.decode('utf-8-sig').rstrip('\r\n')
    except (AttributeError, EOFError, OSError, ValueError):     # No input at all, or not a line of text.
        raise UnblockError('invalid_account') from None


def _setup(args):
    port = group_port(args.data, args.group) if args.group else args.port
    password = _password() if args.password_stdin else ''
    username = (LOCAL_USER if args.username is None else args.username) if args.password_stdin else ''
    files = render(args.tool, args.host, port, username, password, args.target)
    for path in save(args.output, files, replace=args.replace):
        print(path)
    command = launch(args.tool, args.output)
    print(tr('Запуск:', 'Start:'), subprocess.list2cmdline(command) if os.name == 'nt' else shlex.join(command))
    if password:
        print(tr('В файлах записан пароль порта. Не публикуйте их.',
                 'The files hold the password of the port. Keep them private.'))
    return 0


def main(argv=None):
    utf8_output()
    parser = _parser()
    args = parser.parse_args(argv)
    if args.har is None and not (args.tool and args.output and (args.port or args.group)):
        parser.error(tr('нужны --tool, --port или --group, --target и --output, либо --har',
                        'give --tool, --port or --group, --target and --output, or --har'))
    if args.har is not None and (args.tool or args.output):
        parser.error(tr('--har не сочетается с --tool и --output', '--har cannot be combined with --tool or --output'))
    if bool(args.group) != bool(args.data):
        parser.error(tr('--group и --data нужны вместе', '--group and --data go together'))
    if args.group and args.password_stdin:
        parser.error(tr('у порта группы нет пароля', 'a group port has no password'))
    if args.username is not None and not args.password_stdin:
        parser.error(tr('--username нужен вместе с --password-stdin', '--username needs --password-stdin'))
    try:
        if args.har is None:
            return _setup(args)
        report = har_summary(args.har, args.target)
    except UnblockError as error:
        reason = f' ({error.detail})' if error.detail else ''
        print(tr('Ошибка:', 'Error:'), tr(*MESSAGES[error.code]) + reason, file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if redirect_report.has_problems(report) else 0


if __name__ == '__main__':
    sys.exit(main())

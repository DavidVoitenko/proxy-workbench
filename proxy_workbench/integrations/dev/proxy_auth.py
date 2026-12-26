"""Detect NTLM/Negotiate (Windows account) challenges on HTTP 407 without asking for passwords."""
import base64
from dataclasses import dataclass
import re
import socket
import time
from urllib.parse import urlsplit

from proxy_workbench.base.i18n import tr

MAX_HEAD_BYTES = 16384
MAX_LINES = 64
DEFAULT_TIMEOUT = 5.0
_HOST = re.compile(r'^[A-Za-z0-9.\-:\[\]]{1,253}$')
_STATUS = re.compile(rb'^HTTP/1\.[01] ([0-9]{3})(?: [^\r\n]*)?$')
_TOKEN_CHARS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789!#$%&'*+-.^_`|~")
_TOKEN68 = re.compile(r'^[A-Za-z0-9\-._~+/]+=*$')
_KNOWN_SCHEMES = ('ntlm', 'negotiate', 'basic', 'digest', 'kerberos', 'bearer', 'scram-sha-256')


class ProxyAuthError(ValueError):
    pass


@dataclass(frozen=True)
class AuthDiagnosis:
    status: int
    schemes: tuple
    windows_account: bool
    kind: str
    summary: str
    steps: tuple

    def as_dict(self):
        return {
            'status': self.status,
            'schemes': list(self.schemes),
            'windows_account': self.windows_account,
            'kind': self.kind,
            'summary': self.summary,
            'steps': list(self.steps),
        }


def validate_proxy_url(proxy_url):
    """Validate an http://host:port URL and refuse credentials without echoing them."""
    if not isinstance(proxy_url, str) or not proxy_url.strip():
        raise ProxyAuthError(tr('Укажите адрес прокси в виде http://HOST:PORT.',
                                'Pass the proxy address as http://HOST:PORT.'))
    if '@' in proxy_url:
        raise ProxyAuthError(tr(
            'Уберите логин и пароль из адреса. Proxy Workbench не спрашивает и не хранит пароль Windows.',
            'Remove the username and password from the address. Proxy Workbench never asks for or stores a Windows password.',
        ))
    try:
        parsed = urlsplit(proxy_url.strip())
    except ValueError:
        raise ProxyAuthError(tr('Некорректное имя узла прокси.', 'Invalid proxy host.')) from None
    if parsed.scheme.lower() != 'http' or parsed.username is not None or parsed.password is not None:
        raise ProxyAuthError(tr('Поддерживается только адрес http://HOST:PORT без логина и пароля.',
                                'Only http://HOST:PORT without credentials is supported.'))
    host = parsed.hostname
    if not host or not _HOST.fullmatch(host):
        raise ProxyAuthError(tr('Некорректное имя узла прокси.', 'Invalid proxy host.'))
    try:
        port = parsed.port
    except ValueError:
        raise ProxyAuthError(tr('Некорректный порт прокси.', 'Invalid proxy port.')) from None
    if port is None or not 1 <= port <= 65535:
        raise ProxyAuthError(tr('Укажите порт от 1 до 65535.', 'Choose a port from 1 to 65535.'))
    return host, port


def _token_has_ntlm(encoded):
    try:
        raw = base64.b64decode(encoded, validate=True)
    except ValueError:
        return False
    return b'NTLMSSP\x00' in raw


def _skip_ws(text, pos, *, commas=False):
    skip = ' \t,' if commas else ' \t'
    n = len(text)
    while pos < n and text[pos] in skip:
        pos += 1
    return pos


def _read_token(text, pos):
    start = pos
    n = len(text)
    while pos < n and text[pos] in _TOKEN_CHARS:
        pos += 1
    return text[start:pos], pos


def _skip_quoted(text, pos):
    pos += 1
    n = len(text)
    while pos < n:
        ch = text[pos]
        if ch == '\\' and pos + 1 < n:
            pos += 2
            continue
        if ch == '"':
            return pos + 1
        pos += 1
    return n


def parse_challenges(headers):
    """Extract unique lowercase Proxy-Authenticate schemes without keeping raw tokens."""
    found = []
    for header in headers:
        if not isinstance(header, str):
            continue
        n = len(header)
        pos = 0
        expect_scheme = True
        current_scheme = None
        while pos < n:
            pos = _skip_ws(header, pos, commas=True)
            if pos >= n:
                break
            if header[pos] == '"':
                pos = _skip_quoted(header, pos)
                continue
            if not expect_scheme and current_scheme == 'negotiate':
                end = pos
                while end < n and header[end] not in ' \t,':
                    end += 1
                word = header[pos:end]
                if _TOKEN68.fullmatch(word):
                    if _token_has_ntlm(word) and 'ntlm' not in found:
                        found.append('ntlm')
                    pos = end
                    expect_scheme = True
                    continue
            token, next_pos = _read_token(header, pos)
            if not token:
                pos += 1
                continue
            after = _skip_ws(header, next_pos)
            # Auth-params have `key = value` (value does not start with '=');
            # token68 values only carry trailing '=' padding.
            if after < n and header[after] == '=':
                val_pos = _skip_ws(header, after + 1)
                if val_pos < n and header[val_pos] != '=' and header[val_pos] not in ' \t,':
                    if header[val_pos] == '"':
                        pos = _skip_quoted(header, val_pos)
                    else:
                        _, pos = _read_token(header, val_pos)
                        if pos == val_pos:
                            pos = val_pos + 1
                    expect_scheme = False
                    continue
                pad_pos = after
                while pad_pos < n and header[pad_pos] == '=':
                    pad_pos += 1
                pos = pad_pos
                expect_scheme = True
                continue
            pos = after
            scheme = token.lower()
            current_scheme = scheme
            if scheme in _KNOWN_SCHEMES and scheme not in found:
                found.append(scheme)
            expect_scheme = after < n and header[after] == ','
    return tuple(found)


def inspect_407(status_code, headers):
    """Classify a proxy response and explain what to do without requesting any password."""
    schemes = parse_challenges(headers)
    if status_code != 407:
        return AuthDiagnosis(
            status=status_code,
            schemes=schemes,
            windows_account=False,
            kind='no_auth',
            summary=tr(
                f'Прокси не запросил учётную запись Windows (код {status_code}).',
                f'The proxy did not ask for a Windows account (status {status_code}).',
            ),
            steps=(
                tr('Если доступ работает, дополнительная настройка входа не нужна.',
                   'If access works, no extra sign-in setup is needed.'),
            ),
        )
    has_ntlm = 'ntlm' in schemes
    has_neg = 'negotiate' in schemes or 'kerberos' in schemes
    if has_ntlm and has_neg:
        return AuthDiagnosis(
            status=407,
            schemes=schemes,
            windows_account=True,
            kind='windows_negotiate_ntlm',
            summary=tr(
                'Прокси вернул 407 и просит учётную запись Windows (Negotiate и NTLM). '
                'Proxy Workbench не спрашивает и не хранит ваш пароль Windows.',
                'The proxy answered 407 and asks for a Windows account (Negotiate and NTLM). '
                'Proxy Workbench never asks for or stores your Windows password.',
            ),
            steps=(
                tr('Для входа через Kerberos (Negotiate) без пароля в файле используйте режим PAC из docs/gateway/corporate-pac.md.',
                   'For Kerberos (Negotiate) sign-in without a saved password, use the PAC mode in docs/gateway/corporate-pac.md.'),
                tr('Если сеть требует только NTLM, обратитесь к ИТ-отделу за одобренным локальным шлюзом или отдельным прокси без NTLM.',
                   'If the network requires NTLM only, ask IT for an approved local bridge or a separate proxy without NTLM.'),
                tr('Подробности о работе в компании: docs/start/use-at-work.ru.md.',
                   'More about using the app at work: docs/start/use-at-work.md.'),
            ),
        )
    if has_ntlm:
        return AuthDiagnosis(
            status=407,
            schemes=schemes,
            windows_account=True,
            kind='windows_ntlm',
            summary=tr(
                'Прокси вернул 407 и просит вход по NTLM (учётная запись Windows). '
                'Proxy Workbench не спрашивает и не хранит ваш пароль Windows.',
                'The proxy answered 407 and asks for NTLM (Windows account sign-in). '
                'Proxy Workbench never asks for or stores your Windows password.',
            ),
            steps=(
                tr('Обычные программы из терминала часто не умеют NTLM. Не вписывайте пароль Windows в переменные или файлы настроек.',
                   'Command-line tools often cannot handle NTLM. Do not write your Windows password into variables or config files.'),
                tr('Попросите ИТ-отдел разрешить Kerberos (Negotiate) или выдать одобренный локальный прокси без NTLM.',
                   'Ask IT to enable Kerberos (Negotiate) or provide an approved local proxy without NTLM.'),
                tr('Подробности: docs/automation/windows-proxy-407.ru.md и docs/start/use-at-work.ru.md.',
                   'Details: docs/automation/windows-proxy-407.md and docs/start/use-at-work.md.'),
            ),
        )
    if has_neg:
        return AuthDiagnosis(
            status=407,
            schemes=schemes,
            windows_account=True,
            kind='windows_negotiate',
            summary=tr(
                'Прокси вернул 407 и просит Negotiate (Kerberos / учётная запись Windows). '
                'Proxy Workbench не спрашивает и не хранит ваш пароль Windows.',
                'The proxy answered 407 and asks for Negotiate (Kerberos / Windows account). '
                'Proxy Workbench never asks for or stores your Windows password.',
            ),
            steps=(
                tr('Для входа через Kerberos (Negotiate) без пароля в файле используйте режим PAC из docs/gateway/corporate-pac.md.',
                   'For Kerberos (Negotiate) sign-in without a saved password, use the PAC mode in docs/gateway/corporate-pac.md.'),
                tr('Он работает с одобренным HTTPS-прокси для указанных сервисов на порту 443 и защищает локальный порт разовым ключом (local_user и local_key).',
                   'It works with an approved HTTPS proxy for listed hosts on port 443 and protects the local port with a one-time key (local_user and local_key).'),
            ),
        )
    if 'basic' in schemes:
        return AuthDiagnosis(
            status=407,
            schemes=schemes,
            windows_account=False,
            kind='basic',
            summary=tr(
                'Прокси вернул 407 и просит логин и пароль (Basic), а не учётную запись Windows.',
                'The proxy answered 407 and asks for a username and password (Basic), not a Windows account.',
            ),
            steps=(
                tr('Добавьте этот прокси в личные прокси и откройте локальный порт без пароля для инструментов: docs/proxies/personal.ru.md.',
                   'Add this proxy under own proxies and open a passwordless local port for tools: docs/proxies/personal.md.'),
            ),
        )
    shown = ', '.join(schemes) if schemes else tr('не указан', 'unspecified')
    return AuthDiagnosis(
        status=407,
        schemes=schemes,
        windows_account=False,
        kind='other_407',
        summary=tr(
            f'Прокси вернул 407 с неизвестной схемой входа: {shown}. Пароль не запрашивается.',
            f'The proxy answered 407 with an unsupported auth scheme: {shown}. No password is requested.',
        ),
        steps=(
            tr('Уточните у администратора сети, какой способ входа нужен для прокси.',
               'Ask your network administrator which sign-in method this proxy requires.'),
        ),
    )


def inspect_response_head(raw):
    """Safely parse a bounded HTTP response head and classify any 407 challenge."""
    if not isinstance(raw, (bytes, bytearray)):
        raise ProxyAuthError(tr('Некорректный ответ прокси.', 'Invalid proxy response.'))
    if len(raw) > MAX_HEAD_BYTES:
        raise ProxyAuthError(tr('Ответ прокси слишком длинный.', 'Proxy response head is too large.'))
    head = bytes(raw).split(b'\r\n\r\n', 1)[0]
    lines = head.split(b'\r\n')
    if not lines or len(lines) > MAX_LINES:
        raise ProxyAuthError(tr('Некорректный заголовок ответа прокси.', 'Malformed proxy response headers.'))
    match = _STATUS.match(lines[0])
    if not match:
        raise ProxyAuthError(tr('Не удалось прочитать статус HTTP от прокси.', 'Could not read HTTP status from proxy.'))
    status_code = int(match.group(1))
    headers = []
    for line in lines[1:]:
        name, sep, value = line.partition(b':')
        if sep and name.strip().lower() == b'proxy-authenticate':
            headers.append(value.decode('latin-1', errors='replace').strip())
    return inspect_407(status_code, headers)


def probe_proxy(proxy_url, *, timeout=DEFAULT_TIMEOUT, target='example.com:443'):
    """Send a credential-free CONNECT request and classify the response head."""
    host, port = validate_proxy_url(proxy_url)
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not 0.5 <= timeout <= 15.0:
        raise ProxyAuthError(tr('Таймаут должен быть от 0.5 до 15 секунд.',
                                'Timeout must be between 0.5 and 15 seconds.'))
    if not re.fullmatch(r'[A-Za-z0-9.\-]+:[0-9]{1,5}', target):
        raise ProxyAuthError(tr('Некорректный проверочный адрес.', 'Invalid probe target.'))
    request = f'CONNECT {target} HTTP/1.1\r\nHost: {target}\r\n\r\n'.encode('ascii')
    deadline = time.monotonic() + float(timeout)
    chunks = bytearray()
    with socket.create_connection((host, port), timeout=timeout) as sock:
        sock.sendall(request)
        while True:
            head_end = chunks.find(b'\r\n\r\n')
            if head_end != -1:
                if head_end + 4 > MAX_HEAD_BYTES:
                    raise ProxyAuthError(tr('Ответ прокси слишком длинный.', 'Proxy response head is too large.'))
                break
            if len(chunks) > MAX_HEAD_BYTES:
                raise ProxyAuthError(tr('Ответ прокси слишком длинный.', 'Proxy response head is too large.'))
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ProxyAuthError(tr('Прокси не ответил вовремя.', 'Proxy timed out.'))
            sock.settimeout(remaining)
            try:
                data = sock.recv(4096)
            except TimeoutError:
                raise ProxyAuthError(tr('Прокси не ответил вовремя.', 'Proxy timed out.')) from None
            if not data:
                raise ProxyAuthError(tr('Прокси закрыл соединение до конца ответа.',
                                        'Proxy closed the connection before the complete response headers.'))
            chunks.extend(data)
    return inspect_response_head(chunks[:head_end + 4])

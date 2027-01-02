"""One fixed opt-in direct HTTPS check. No proxy, redirects, cookies or application settings."""
import http.client
import io
import ipaddress
import queue
import re
import socket
import ssl
import threading
import time

from proxy_workbench.base.diagnostics import HealthCheck
from proxy_workbench.base.i18n import tr


HOST = 'www.google.com'
TIMEOUT = 5
MAX_HEAD = 8192
_REQUEST = b'GET /generate_204 HTTP/1.1\r\nHost: www.google.com\r\nConnection: close\r\n\r\n'


def _left(deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError
    return remaining


def _resolve(deadline):
    # The system resolver has no portable per-call timeout. Only DNS runs
    # in this daemon. A late answer can never initiate a connection.
    answers = queue.SimpleQueue()

    def resolve():
        try:
            rows = socket.getaddrinfo(HOST, 443, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP)
        except TimeoutError:
            rows = None
        except OSError:
            rows = ()
        answers.put(rows)

    threading.Thread(target=resolve, daemon=True).start()
    try:
        rows = answers.get(timeout=_left(deadline))
    except queue.Empty:
        raise TimeoutError from None
    if rows is None:
        raise TimeoutError
    for family, _, _, _, address in rows:
        ip = ipaddress.ip_address(address[0])
        if family in (socket.AF_INET, socket.AF_INET6) and ip.is_global and not ip.is_multicast:
            return family, (str(ip), 443)
    raise socket.gaierror


def _context():
    # Keep verification enabled even when the optional certifi module is
    # missing. Construct the context without honoring SSLKEYLOGFILE.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_default_certs()
    try:
        import certifi
    except ImportError:
        pass
    else:
        context.load_verify_locations(cafile=certifi.where())
    return context


def _response(stream, deadline):
    """Bound the entire header and check for an unexpected body without downloading it."""
    head = bytearray()
    while b'\r\n\r\n' not in head:
        if len(head) >= MAX_HEAD:
            return None, False
        stream.settimeout(_left(deadline))
        chunk = stream.recv(min(1024, MAX_HEAD - len(head)))
        if not chunk:
            return None, False
        head.extend(chunk)
    raw, _, body = head.partition(b'\r\n\r\n')
    line, _, fields = raw.partition(b'\r\n')
    match = re.fullmatch(rb'HTTP/1\.[01] ([1-5][0-9]{2})(?: [^\r\n]*)?', line)
    if not match:
        return None, False
    status = int(match[1])
    if status != 204 or body:
        return status, False
    headers = http.client.parse_headers(io.BytesIO(fields + b'\r\n\r\n'))
    if (headers.defects or 'Transfer-Encoding' in headers
            or headers.get_all('Content-Length', []) not in ([], ['0'])):
        return status, False
    stream.settimeout(_left(deadline))
    return status, not stream.recv(1)


def _probe():
    deadline = time.monotonic() + TIMEOUT
    family, address = _resolve(deadline)
    try:
        context = _context()
    except (OSError, ValueError) as exc:
        raise ssl.SSLError from exc
    with socket.socket(family, socket.SOCK_STREAM) as raw:
        raw.settimeout(_left(deadline))
        raw.connect(address)
        raw.settimeout(_left(deadline))
        with context.wrap_socket(raw, server_hostname=HOST) as stream:
            stream.settimeout(_left(deadline))
            stream.sendall(_REQUEST)
            result = _response(stream, deadline)
            _left(deadline)
            return result


def advice(code):
    """Fixed lookup shared by the check and the offline --explain path."""
    entry = {
        'INTERNET_DNS': (tr('Нет публичного адреса www.google.com.', 'No public address for www.google.com.'),
                         tr('Проверьте настройки DNS.', 'Check your DNS settings.')),
        'INTERNET_TIMEOUT': (tr('Время ожидания www.google.com истекло.', 'The www.google.com check timed out.'),
                             tr('Повторите проверку позже.', 'Try again later.')),
        'INTERNET_TLS': (tr('Сбой проверки TLS для www.google.com.', 'TLS verification failed for www.google.com.'),
                         tr('Проверьте часы и доверенные сертификаты.', 'Check your clock and trusted certificates.')),
        'INTERNET_RESPONSE': (tr('Неожиданный ответ www.google.com.', 'Unexpected reply from www.google.com.'),
                              tr('Проверьте, требуется ли вход в сеть.', 'Check whether your network requires sign-in.')),
        'INTERNET_CONNECT': (tr('Не удалось подключиться к www.google.com напрямую.',
                                'Could not connect directly to www.google.com.'),
                             tr('Проверьте доступ к этому адресу без прокси.',
                                'Check whether direct access to this address is allowed.')),
    }.get(code)
    if not entry:
        return None
    detail, action = entry
    action += tr(' По одному сервису нельзя судить о доступности всего интернета.',
                 ' One service cannot establish whether the whole internet is reachable.')
    return code, detail, action


def check():
    status = None
    try:
        status, ok = _probe()
        code = None if ok else 'INTERNET_RESPONSE'
    except TimeoutError:
        code = 'INTERNET_TIMEOUT'
    except socket.gaierror:
        code = 'INTERNET_DNS'
    except ssl.SSLError:
        code = 'INTERNET_TLS'
    except http.client.HTTPException:
        code = 'INTERNET_RESPONSE'
    except (OSError, RuntimeError, ValueError):
        code = 'INTERNET_CONNECT'
    params = dict(host=HOST, status=status)
    if code is None:
        return HealthCheck('internet', True, detail=tr('Прямой HTTPS-запрос к www.google.com вернул 204.',
                                                      'Direct HTTPS to www.google.com returned 204.'), params=params)
    _, detail, action = advice(code)
    if status is not None:
        detail += f' HTTP {status}.'
    return HealthCheck('internet', False, code, detail, action, params)

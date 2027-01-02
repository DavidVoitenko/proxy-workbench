"""Ask a proxy itself what it is and why it does not work, in the words a person can act on.

The core only says that a proxy failed. Here the greeting of the proxy is read step by step: a wrong login,
an address that is not on the list of the seller, a term that is over, no way for HTTPS, a forged certificate.
A login goes to its own proxy only, and no answer of a proxy is stored or shown: only a code is.
"""
from __future__ import annotations

import base64
from concurrent.futures import Future
from contextlib import ExitStack, suppress
from dataclasses import dataclass
import ipaddress
import re
import selectors
import ssl
import threading
import time
from types import SimpleNamespace
from urllib.parse import quote

from proxy_workbench.network import pace
from .model import UnblockError


TARGET = 'www.gstatic.com'
TEST_URL = f'https://{TARGET}/generate_204'
PLAIN_URL = f'http://{TARGET}/generate_204'
TRACE_URL = 'https://1.1.1.1/cdn-cgi/trace'
_MAX = 4096
#: What sellers write into a refusal. The number of the answer comes first, these words only refine it.
_WORDS = (('proxy_paid_out', r'expire|traffic|quota|balance|bandwidth|payment|suspend|not active|inactive|renew'),
          ('proxy_busy', r'too many|limit|concurren|threads'),
          ('proxy_address_refused', r'white ?list|allow ?list|ip auth|your ip|ip address|not allowed ip|unauthori[sz]ed ip'))


@dataclass(frozen=True)
class Report:
    """`code` is None for a working proxy. `address` and `country` are what sites see."""

    code: str | None
    ms: int | None = None
    kind: str | None = None             # The real kind when it is not the one that was named.
    address: str | None = None
    country: str | None = None


def _connect(host, port, timeout):
    try:
        return pace.connect((host, port), timeout)
    except OSError:
        raise UnblockError('proxy_silent') from None        # Nobody is there, so another greeting is useless.


def _context(trusting):
    from proxy_workbench.base import tls
    context = tls.default_context()
    if trusting:
        context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
    return context


def _head(target, login=''):
    return f'CONNECT {target}:443 HTTP/1.1\r\nHost: {target}:443\r\n{login}\r\n'.encode()


def _aside(work, *args):
    """Run a blocking call in a thread of its own. Returns its future."""
    future = Future()

    def run():
        try:
            future.set_result(work(*args))
        except BaseException as exc:            # The one who waits for it gets it.
            future.set_exception(exc)
    threading.Thread(target=run, name='unblock-proxy', daemon=True).start()
    return future


def _said(future, end, default=None):
    """The answer of `_aside` when it comes before `end`, a moment of the monotonic clock."""
    try:
        return future.result(max(0.0, end - time.monotonic()))
    except Exception:
        return default


def kind_of(row, timeout=4.0, likely=None):
    """`socks5`, `http`, `https` or `socks4`, asked from the proxy itself. No login is sent. None if unclear.

    Most proxies wait for the rest of a greeting they do not know, so asking in turn costs all of `timeout` each
    time. SOCKS5 and HTTP are asked at once, and the rare kinds after half of the time, beside the first two.
    """
    def ask(greeting, size, secure):
        with suppress(OSError, ValueError), pace.connect((row.host, row.port), timeout) as sock:
            sock.settimeout(timeout)
            # Any certificate will do here: only a greeting without a login is sent.
            with _context(True).wrap_socket(sock, server_hostname=row.host) if secure else sock as line:
                line.sendall(greeting)
                return line.recv(size)
        return b''

    def tls():
        return ask(_head(TARGET), 5, True) == b'HTTP/'

    def old():
        # An address out of the documentation range: the proxy only has to answer in its own form.
        reply = ask(b'\4\1\1\xbb\0\0\0\1\0' + TARGET.encode() + b'\0', 8, False)
        return len(reply) >= 2 and reply[0] == 0 and 0x5a <= reply[1] <= 0x5d

    rare, asked = [_aside(tls)] if likely == 'https' else [], []

    def more():
        if not asked:
            rare.extend(_aside(work) for work in (tls, old)[len(rare):])
            asked.append(time.monotonic())
    found = _first(row, timeout, more)
    if found == 'http' and likely == 'https':   # A web server behind TLS also answers a plain request, with "400".
        return 'https' if _said(rare[0], time.monotonic() + min(timeout, 2)) else 'http'
    if found:
        return found
    more()
    end = asked[0] + timeout / 2 + .4
    return 'https' if _said(rare[0], end) else 'socks4' if _said(rare[1], end) else None


def _first(row, timeout, more):
    """The SOCKS5 greeting and the HTTP one at once. After half of `timeout` in silence `more()` is called."""
    with selectors.DefaultSelector() as waiting, ExitStack() as opened:
        for kind, greeting, answer in (('socks5', b'\5\2\0\2', b'\5'), ('http', _head(TARGET), b'HTTP/')):
            try:
                sock = opened.enter_context(pace.connect((row.host, row.port), timeout))
            except OSError:
                if not waiting.get_map():
                    raise UnblockError('proxy_silent') from None    # Nobody is there.
                continue                        # Only one connection at a time is allowed.
            sock.settimeout(timeout)
            with suppress(OSError):             # Hung up at once: reading tells it again below.
                sock.sendall(greeting)
            waiting.register(sock, selectors.EVENT_READ, (kind, answer))
        begin, asked = time.monotonic(), False
        while waiting.get_map() and (left := begin + timeout - time.monotonic()) > 0:
            if not asked and left <= timeout / 2:
                asked = True
                more()
            for key, _ in waiting.select(left if asked else left - timeout / 2):
                kind, answer = key.data
                waiting.unregister(key.fileobj)
                with suppress(OSError):
                    if key.fileobj.recv(5).startswith(answer):
                        return kind
    return None


def _read(sock, size):
    data = b''
    while len(data) < size:
        part = sock.recv(size - len(data))
        if not part:
            raise EOFError
        data += part
    return data


def _socks5(sock, user, word):
    sock.sendall(b'\5\2\0\2' if user else b'\5\1\0')
    reply = _read(sock, 2)
    if reply[0] != 5:
        return 'proxy_other_kind'
    if reply[1] == 0xff:
        return 'proxy_address_refused' if user else 'proxy_login_needed'
    if reply[1] == 2:
        if not user:                            # It asks for a login although none was offered.
            return 'proxy_login_needed'
        name, secret = user.encode()[:255], (word or '').encode()[:255]
        with suppress(EOFError, ConnectionError):   # Some hang up instead of saying no.
            sock.sendall(b'\1' + bytes([len(name)]) + name + bytes([len(secret)]) + secret)
            if _read(sock, 2)[1] == 0:
                name = None
        if name is not None:
            return 'proxy_login_wrong'
    sock.sendall(b'\5\1\0\3' + bytes([len(TARGET)]) + TARGET.encode() + b'\1\xbb')
    status = _read(sock, 4)[1]
    return None if status == 0 else 'proxy_forbids' if status == 2 else 'proxy_no_way'


def _http(sock, user, word, again):
    login = ''
    if user:
        token = base64.b64encode(f'{user}:{word or ""}'.encode()).decode()
        login = f'Proxy-Authorization: Basic {token}\r\n'
    sock.sendall(_head(TARGET, login))
    text = b''
    try:
        while len(text) < _MAX and (part := sock.recv(_MAX)):
            text += part
            if b'\r\n\r\n' in text:
                if text[:12].endswith(b'200'):
                    break
                sock.settimeout(1)                  # Its words come with the refusal, and the line may stay open.
    except (TimeoutError, ConnectionError):
        if not text:
            raise
    if not text:
        raise EOFError
    match = re.match(rb'HTTP/\d(?:\.\d)? (\d{3})', text)
    if not match:
        return 'proxy_other_kind'
    status, text = int(match[1]), text.decode('latin-1').lower()
    if 200 <= status < 300:
        return None
    if status == 402:
        return 'proxy_paid_out'
    if status == 429:
        return 'proxy_busy'
    said = next((code for code, words in _WORDS if re.search(words, text)), None)
    if status == 407:
        return said if said and user else 'proxy_login_wrong' if user else 'proxy_login_needed'
    if said:
        return said
    if status in (400, 403, 404, 405, 501) and again(login):
        return 'proxy_no_https'
    return ('proxy_forbids' if user else 'proxy_address_refused') if status in (401, 403) else 'proxy_no_way'


def greet(node, timeout=6.0):
    """The code of the first refusal between this computer and an open way to a site, or None. Blocks."""
    o = node.options
    user, word = o.get('username'), o.get('password')

    def line():
        sock = _connect(node.server, node.port, timeout)
        sock.settimeout(timeout)
        if not o.get('tls'):
            return sock
        # Like the core: a proxy with a wrong certificate may be somebody else, and it does not get the login.
        return _context(o.get('skip-cert-verify')).wrap_socket(sock, server_hostname=node.sni or node.server)

    def again(login):
        """Whether it passes a page without HTTPS, although it refuses the way that HTTPS needs."""
        with suppress(OSError, UnblockError), line() as sock:
            sock.sendall(f'GET {PLAIN_URL} HTTP/1.1\r\nHost: {TARGET}\r\n{login}Connection: close\r\n\r\n'.encode())
            return bool(re.match(rb'HTTP/\d(?:\.\d)? 2\d\d', sock.recv(64)))
        return False
    try:
        with line() as sock:
            return _socks5(sock, user, word) if node.kind == 'socks5' else _http(sock, user, word, again)
    except TimeoutError:
        return 'proxy_silent'
    except (EOFError, ConnectionError):
        return 'proxy_closed'
    except ssl.SSLCertVerificationError:
        return 'proxy_certificate'
    except ssl.SSLError:
        return 'proxy_other_kind'
    except OSError:
        return 'proxy_silent'


def address(node):
    """The proxy as httpx wants it. It holds the login, so it is never logged."""
    o, name = node.options, f'[{node.server}]' if ':' in node.server else node.server
    login = f'{quote(o["username"], safe="")}:{quote(o.get("password") or "", safe="")}@' if o.get('username') else ''
    scheme = 'socks5h' if node.kind == 'socks5' else 'https' if o.get('tls') else 'http'
    return f'{scheme}://{login}{name}:{node.port}'


def trace(client):
    """(address, country) that sites see, or two times None."""
    with suppress(Exception):
        rows = dict(row.partition('=')[::2] for row in client.get(TRACE_URL).text.splitlines())
        place = rows.get('loc', '')
        return str(ipaddress.ip_address(rows['ip'])), place if re.fullmatch('[A-Z]{2}', place) else None
    return None, None


def _otherwise(node, timeout):
    """The kind of a proxy that is not of the kind it was saved with, or None."""
    with suppress(UnblockError):
        named = 'https' if node.options.get('tls') else node.kind
        kind = kind_of(SimpleNamespace(host=node.server, port=node.port), timeout, likely=named)
        return kind if kind != named else None
    return None


def examine(node, timeout=6.0):
    """What is wrong with one HTTP or SOCKS5 proxy, or how it works. Blocks up to a few timeouts."""
    import httpx
    asked, code, other = _aside(greet, node, timeout), None, None
    try:
        try:
            code = asked.result(min(2.5, timeout / 2))
            if code in ('proxy_other_kind', 'proxy_closed'):
                other = _otherwise(node, min(timeout, 4.0))
        except TimeoutError:
            # An HTTP proxy that is taken for SOCKS5 waits for more and says nothing. It is asked beside the first try.
            other = _otherwise(node, timeout / 2)
            code = None if other else asked.result(timeout * 3)
    except UnblockError as exc:
        return Report(exc.code)                     # Nobody is there.
    except TimeoutError:
        return Report('proxy_silent')
    if other:
        return Report('socks4_unsupported' if other == 'socks4' else 'proxy_other_kind', kind=other)
    if code:
        return Report(code)
    start = time.monotonic()
    try:
        way = httpx.Proxy(address(node), ssl_context=_context(node.options.get('skip-cert-verify')) if node.options.get('tls') else None)
        with httpx.Client(proxy=way, verify=_context(False), trust_env=False, timeout=timeout + 2) as client:
            reply = client.get(TEST_URL)
            if reply.status_code != 204:            # A login page or an advertisement instead of the test page.
                return Report('tls_intercepted')
            taken = round((time.monotonic() - start) * 1000)
            return Report(None, taken, None, *trace(client))
    except httpx.TimeoutException:
        return Report('proxy_no_way')
    except httpx.HTTPError as exc:
        return Report('tls_intercepted' if 'CERTIFICATE_VERIFY' in str(exc).upper() else 'proxy_no_way')
    except Exception:                               # Never let a text with the login out of here.
        return Report('proxy_no_way')

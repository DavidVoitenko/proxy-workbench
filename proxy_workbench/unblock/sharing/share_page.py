"""One delivery to one phone in the home network: a short-lived HTTPS page with a code.

The page itself holds nothing private. The phone sends the code, gets the keys
once, and the listener closes after that or when the time is over. The code is
in the URL fragment of the QR, so it never appears in a request line.

Without the owner's certificate the page uses its own, made for this delivery.
The browser then warns about it. `fingerprint` lets a careful person compare it,
and applications cannot fetch the subscription by address: they check
certificates, so the page offers the file and the text instead.
"""
from __future__ import annotations

import base64
from contextlib import suppress
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import socket
import socketserver
import ssl
import tempfile
import threading
import time
from urllib.parse import quote

from . import share
from proxy_workbench.base import project_sign
from ..nodes.model import UnblockError
from .share_words import WORDS


MINUTES = 10
HOLD = 180                              # seconds that remain at least after the code was used
GRACE = 30                              # seconds left after everything was fetched
LONGEST = 120                           # seconds a running download may go past the end
_ALPHABET = '0123456789ABCDEFGHJKMNPQRSTVWXYZ'      # no I, L, O and U
_WRONG_PER_DEVICE = 5
_WRONG_TOTAL = 40
_BODY = 1024
_TIMEOUT = 10
_REQUEST = 15                           # seconds for a handshake and a request together
_REST = 2                               # seconds for the rest of a request that was refused
_HOME = tuple(ipaddress.IPv4Network(item) for item in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16'))
_POLICY = ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; base-uri 'none'; "
           "form-action 'none'; frame-ancestors 'none'")


#: Networks of containers and virtual machines. No phone in the room is in one of them.
_VIRTUAL = re.compile(r'docker|br-|virbr|veth|vmnet|vnic|vboxnet|bridge\d{3}|lxc|lxd|podman|cni|utun|tun|tap|wg|zt|tailscale')


def addresses() -> list:
    """Home network addresses of this computer, the one with the default route first.

    While a VPN takes the whole computer, the default route is the tunnel, and only the names tell which one is home.
    """
    from proxy_workbench.gateway.lan import interfaces
    from proxy_workbench.base.local_network import route_addresses

    # A tunnel is a point-to-point address. No phone in the room can reach it.
    found = {host: item for host, item in interfaces().items()
             if ipaddress.ip_network(item.network).prefixlen <= 30}
    main = route_addresses()
    if not found:
        found = dict.fromkeys(host for host in main if ':' not in host)
    rows = [dict(host=host, name=item.name if item else '', network=item.network if item else host + '/24')
            for host, item in found.items() if _is_home(host)]
    for row in rows:
        row['network'] = str(ipaddress.ip_network(row['network'], strict=False))
    return sorted(rows, key=lambda row: (row['host'] not in main, bool(_VIRTUAL.match(row['name'])), row['host']))


def _is_home(value):
    try:
        address = ipaddress.IPv4Address(value)
    except ValueError:
        return False
    return any(address in network for network in _HOME)


def _code():
    text = ''.join(secrets.choice(_ALPHABET) for _ in range(10))
    return text[:5] + '-' + text[5:]


def _normal(code):
    text = re.sub(r'[\s-]', '', code).upper()
    return text.translate(str.maketrans('ILO', '110'))


def _own_certificate(address):
    """A context with a new certificate for this address, and its SHA-256."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, 'Proxy Workbench ' + address)])
    now = datetime.now(timezone.utc)
    certificate = (
        x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=2))
        .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(address))]), False)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), True)
        .add_extension(x509.ExtendedKeyUsage([x509.ExtendedKeyUsageOID.SERVER_AUTH]), False)
        .sign(key, hashes.SHA256()))
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    pem = certificate.public_bytes(serialization.Encoding.PEM) + key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    # OpenSSL only reads files. The folder is private, and the key lives there for a moment.
    with tempfile.TemporaryDirectory(prefix='pwb-share-') as folder:
        path = Path(folder) / 'page.pem'
        with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as stream:
            stream.write(pem)
        context.load_cert_chain(path)
    return context, certificate.fingerprint(hashes.SHA256()).hex()


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    block_on_close = False
    allow_reuse_address = os.name == 'posix'

    def __init__(self, page, address):
        self.page = page
        self._slots = threading.BoundedSemaphore(8)
        self._streams, self._over = {}, False       # connection: when it started, None once it has asked
        super().__init__(address, _Handler)

    def server_bind(self):
        socketserver.TCPServer.server_bind(self)        # no reverse lookup of an address we already know
        self.server_name, self.server_port = self.server_address[:2]

    def verify_request(self, request, client_address):
        return self.page._allows(client_address[0])

    def process_request(self, request, client_address):
        if not self._slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            request.settimeout(_TIMEOUT)
            with self.page._context().wrap_socket(request, server_side=True, do_handshake_on_connect=False) as stream:
                self._streams[stream] = time.monotonic()
                try:
                    if not self._over:
                        stream.do_handshake()
                        self.finish_request(stream, client_address)
                finally:
                    self._streams.pop(stream, None)
        except Exception:
            pass                        # never print a peer, a request line or TLS details
        finally:
            request.close()
            self._slots.release()

    def handle_error(self, request, client_address):
        pass

    def service_actions(self):
        """One byte every few seconds never meets the timeout of a socket, and there are few slots."""
        late = time.monotonic() - _REQUEST
        for stream, started in list(self._streams.items()):
            if started is not None and started < late:
                _cut(stream)

    def drain(self, seconds=2):
        """Let the answers in progress leave."""
        deadline = time.monotonic() + seconds
        for _ in range(8):
            self._slots.acquire(timeout=max(0, deadline - time.monotonic()))

    def cut(self):
        """End what is left, so that no connection outlives the page."""
        self._over = True
        for stream in list(self._streams):
            _cut(stream)


def _drop_rest(stream):
    """Read what a refused request still sends, up to the moment the phone hangs up.

    A socket that closes with unread data is reset, and the reset can take the answer with it
    (RFC 9112, section 9.6): instead of a refusal the browser would show a broken connection.
    """
    until = time.monotonic() + _REST
    with suppress(OSError):             # past the TLS layer, the content does not matter
        socket.socket.shutdown(stream, socket.SHUT_WR)
        while (left := until - time.monotonic()) > 0:
            stream.settimeout(left)
            if not socket.socket.recv(stream, 1 << 16):
                break


def _cut(stream):
    # Past the TLS layer: another thread is inside it and only has to wake up.
    with suppress(OSError):
        socket.socket.shutdown(stream, socket.SHUT_RDWR)


class _Handler(BaseHTTPRequestHandler):
    server_version = 'page'
    sys_version = ''

    def log_message(self, *args):
        pass

    def parse_request(self):
        complete = super().parse_request()
        if self.command != 'POST':
            self._asked()
        return complete

    def _asked(self):
        """The request has been read. From here on the answer takes its own time."""
        if self.connection in self.server._streams:
            self.server._streams[self.connection] = None

    def finish(self):
        super().finish()
        if self.server._streams.get(self.connection) is not None:
            _drop_rest(self.connection)

    def _send(self, status, body=b'', mime='application/json', extra=()):
        self.send_response(status)
        for name, value in (('Content-Type', mime), ('Content-Length', str(len(body))),
                            ('Cache-Control', 'no-store'), ('Referrer-Policy', 'no-referrer'),
                            ('X-Content-Type-Options', 'nosniff'), ('Content-Security-Policy', _POLICY),
                            ('Connection', 'close'), *extra):
            self.send_header(name, value)
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    def _known_host(self):
        # Another site must not reach this page through a name that resolves here.
        page = self.server.page
        return self.headers.get_all('Host') == [page.address.removeprefix('https://')]

    def do_GET(self):
        page = self.server.page
        if not self._known_host():
            return self._send(421)
        if self.path in _ASSETS:
            mime, body = _ASSETS[self.path]
            return self._send(200, body, mime)
        file, name = page._fetch(self.path, self.client_address[0], count=self.command == 'GET')
        if file is None:
            return self._send(404)
        # Safari offers to install a profile only when it opens as a page.
        extra = [] if file.mime == 'application/x-apple-aspen-config' else [
            ('Content-Disposition', f"attachment; filename*=UTF-8''{quote(file.name, safe='')}")]
        if name:
            extra.append(('Profile-Title', 'base64:' + base64.b64encode(name.encode()).decode()))
        whole = False
        try:
            self._send(200, file.content, file.mime, extra)
            whole = True
        finally:
            if self.command == 'GET':
                page._sent(self.path, whole)

    do_HEAD = do_GET

    def do_POST(self):
        page = self.server.page
        if not self._known_host() or self.headers.get('Origin') not in (None, page.address):
            return self._send(421)
        try:
            size = int(self.headers.get('Content-Length', ''))
            if not 0 < size <= _BODY or self.headers.get_content_type() != 'application/json':
                raise ValueError
            body = json.loads(self.rfile.read(size))
            self._asked()
            if type(body) is not dict or any(type(value) is not str for value in body.values()):
                raise ValueError
            ''.join(body.values()).encode()     # half of a surrogate pair is no text
        except (ValueError, RecursionError):
            return self._send(400)
        peer = self.client_address[0]
        try:
            answer = self._reply(page, body, peer)
            if answer is None:
                return self._send(404)
        except UnblockError as exc:
            return self._send(403, json.dumps({'code': exc.code}).encode())
        return self._send(200, json.dumps(answer, ensure_ascii=False).encode())

    def _reply(self, page, body, peer):
        if self.path == '/open' and body.keys() == {'code', 'retry'}:
            return page._open(body['code'], body['retry'], peer)
        if self.path == '/done' and body.keys() == {'token'}:
            return page._done(body['token'], peer)
        return None


class SharePage:
    """Serve one `share.Export`, some files, or both. Nothing starts before `start()`.

    `settings` is `vpn_share_tls.Settings` with the owner's certificate. Only then can an
    application fetch the subscription by address. `device` limits the page to one address.
    `strangers` says on the page whose servers these are. `feed` is the address of a list that
    renews itself, see `share_home.Feed`; the application then takes that instead of the keys.
    """

    _gives = True                       # False for a page with nothing to fetch, see `family_page`.
    _hold = HOLD                        # Seconds to keep waiting after opening; 0 keeps the original deadline.

    def __init__(self, export=None, *, files=(), title=share.TITLE, host=None, network=None, port=0,
                 minutes=MINUTES, device=None, settings=None, strangers=False, feed=None, profile_kind=None,
                 clock=time.monotonic):
        if type(minutes) is not int or not 1 <= minutes <= 60:
            raise UnblockError('invalid_lifetime')
        self._export, self._title, self._clock, self._settings = export, title, clock, settings
        self._strangers, self._feed, self._profile_kind = strangers, feed, profile_kind
        # The text on the page is enough for clients that take links, so there is nothing to fetch later.
        self._files = [*([export.file] if export is not None and export.file and not export.links else []), *files]
        if (self._gives and not self._files and not (export and export.links)) or len(self._files) > 8:
            raise UnblockError('nothing_to_share')
        if settings is not None:
            host, port, network = settings.host, settings.port, None
        elif host is None:
            found = addresses()
            if not found:
                raise UnblockError('no_home_network')
            host, network = found[0]['host'], network or found[0]['network']
        if type(port) is not int or port != 0 and not 1024 <= port <= 65535:
            raise UnblockError('invalid_port')
        self._host, self._port, self._device = str(host), port, device
        try:
            self._network = ipaddress.ip_network(network or f'{self._host}/24', strict=False)
            if ipaddress.ip_address(self._host) not in self._network or self._network.prefixlen < 16:
                raise ValueError
            if device is not None and ipaddress.ip_address(device) not in self._network:
                raise ValueError
        except ValueError:
            raise UnblockError('invalid_address') from None
        if not (_is_home(self._host) or ipaddress.ip_address(self._host).is_loopback):
            raise UnblockError('not_a_home_address')    # keys never go to a public interface
        self._minutes, self._code, self._token = minutes, _code(), secrets.token_urlsafe(24)
        self._lock, self._stop, self._finished = threading.Lock(), threading.Event(), threading.Event()
        self._state, self._peer, self._retry, self._received, self._taken = 'ready', None, None, False, set()
        self._wrong, self._deadline, self._tls, self._server = {}, 0.0, None, None
        self._active, self._confirmed, self._whole = 0, False, set()
        self.fingerprint = None

    def __repr__(self):
        return f'SharePage({self._state})'

    # --- The owner's side ---

    def start(self):
        with self._lock:
            if self._state != 'ready':
                raise UnblockError('already_started')
            if self._settings is None:
                self._tls, self.fingerprint = _own_certificate(self._host)
            try:
                server = self._server = self._serve((self._host, self._port))
            except OSError:
                raise UnblockError('port_unavailable') from None
            self._port = server.server_port
            self._state, self._deadline = 'waiting', self._clock() + 60 * self._minutes
        for target, arguments in ((server.serve_forever, (.05,)), (self._watch, ())):
            threading.Thread(target=target, args=arguments, name='pwb-share-page', daemon=True).start()
        return self

    def _serve(self, place):
        return _Server(self, place)

    @property
    def address(self):
        """What a person can type. Without the code."""
        return f'https://{self._host}:{self._port}'

    @property
    def code(self):
        return self._code

    @property
    def url(self):
        """For the QR. It opens the delivery, so treat it like the keys themselves."""
        return f'{self.address}/#{self._code}'

    def qr_svg(self):
        return share.qr_svg(self.url)

    def status(self) -> dict:
        """Safe for the interface: no code, keys or addresses of files."""
        with self._lock:
            left = max(0, round(self._deadline - self._clock())) if self._state in ('waiting', 'opened') else 0
            return dict(state=self._state, seconds=left, device=self._peer, address=self.address,
                        fingerprint=self.fingerprint, wrong_codes=sum(self._wrong.values()))

    def wait(self, timeout=None) -> bool:
        """True when the page has closed and its last answer has left."""
        return self._finished.wait(timeout)

    def close(self):
        self._end('closed')

    def __enter__(self):
        return self.start()

    def __exit__(self, *_):
        self.close()

    # --- The phone's side ---

    def _context(self):
        return self._settings.context() if self._settings is not None else self._tls

    def _allows(self, peer):
        if self._device is not None and peer != self._device:
            return False
        if self._settings is not None:
            return self._settings.allows(peer)
        return ipaddress.ip_address(peer) in self._network

    def _open(self, code, retry, peer):
        with self._lock:
            if self._state not in ('waiting', 'opened') or self._clock() >= self._deadline:
                raise UnblockError('expired')
            if self._wrong.get(peer, 0) >= _WRONG_PER_DEVICE:
                raise UnblockError('too_many_attempts')
            if len(retry) < 16 or not hmac.compare_digest(_normal(code).encode(), _normal(self._code).encode()):
                self._wrong[peer] = self._wrong.get(peer, 0) + 1
                raise UnblockError('wrong_code')
            if self._state == 'opened':
                # The same page asks again after a lost answer or a reload. Another device does not get in.
                if peer != self._peer or not hmac.compare_digest(retry.encode(), self._retry):
                    raise UnblockError('already_used')
            else:
                self._state, self._peer, self._retry = 'opened', peer, retry.encode()
                if self._hold:
                    self._deadline = max(self._deadline, self._clock() + self._hold)
            return self._payload()

    def _payload(self):
        export, files = self._export, []
        for index, file in enumerate(self._files):
            entry = dict(name=file.name, url=f'/f/{self._token}/{index}/{quote(file.name, safe="")}')
            files.append(entry)
        result = dict(title=self._title, token=self._token, files=files, links=[], deeplink=None, client=None,
                      install=[], strangers=self._strangers, updates=self._feed is not None,
                      profile_kind=self._profile_kind, sign=project_sign.card())
        if export is not None:
            item = export.client
            result.update(client=item.name, links=list(export.links), install=[list(row) for row in item.install])
            if self._feed is not None:
                url = share.deeplink(item.id, self._feed, self._title)
                if item.id == 'karing':
                    url += '&update-interval=1'     # hours; without it 12, whatever the answer says (scheme_handler.dart)
                result['deeplink'] = dict(url=url, systems=None)
            elif export.deeplink:
                result['deeplink'] = dict(url=export.deeplink, systems=item.direct_systems)
            elif self._settings is not None and item.subscribe:
                result['deeplink'] = dict(url=share.deeplink(item.id, f'{self.address}/s/{self._token}', self._title),
                                          systems=None)
        # Nothing left to fetch: the listener may close as soon as the phone confirms this answer.
        result['last'] = not files and not (self._settings and result['deeplink'] and not export.deeplink
                                            and self._feed is None)
        return result

    def _fetch(self, path, peer, count):
        parts = path.split('/')
        with self._lock:
            if (self._state != 'opened' or peer != self._peer or self._clock() >= self._deadline or len(parts) < 3
                    or not hmac.compare_digest(parts[2].encode(), self._token.encode())):
                return None, None
            file = name = None
            if parts[1] == 'f' and len(parts) == 5 and re.fullmatch('[0-7]', parts[3]):
                file = self._files[int(parts[3])] if int(parts[3]) < len(self._files) else None
            elif (parts[1] == 's' and len(parts) == 3 and self._settings is not None and self._export is not None
                    and self._export.client.subscribe):
                file, name = self._export.subscription(), self._title
            if file is not None and count:
                self._active += 1
                self._taken.add(parts[3] if parts[1] == 'f' else 's')
                if 's' in self._taken or len(self._taken) == len(self._files):
                    self._received = True
                    self._deadline = min(self._deadline, self._clock() + GRACE)
            return file, name

    def _sent(self, path, whole):
        """The download that `_fetch` counted has ended. A broken one was not received, so it may start again."""
        parts = path.split('/')
        key = parts[3] if parts[1] == 'f' else 's'
        with self._lock:
            self._active -= 1
            if whole:
                self._whole.add(key)
            elif key not in self._whole and not self._confirmed:    # browsers also ask twice and drop one
                self._taken.discard(key)
                self._received, self._deadline = False, max(self._deadline, self._clock() + HOLD)

    def _done(self, token, peer):
        with self._lock:
            if self._state != 'opened' or peer != self._peer or not hmac.compare_digest(
                    token.encode(), self._token.encode()):
                raise UnblockError('denied')
            self._received, self._confirmed, self._deadline = True, True, self._clock()
        return {'closed': True}

    def _watch(self):
        while not self._stop.wait(.1):
            with self._lock:
                locked = sum(self._wrong.values()) >= _WRONG_TOTAL
                # New requests stop at the deadline. A download that already runs may end.
                over = self._clock() >= self._deadline + (LONGEST if self._active else 0)
            if locked or over:
                self._end('locked' if locked else 'expired')

    def _end(self, state):
        with self._lock:
            closing = self._stop.is_set()
            if self._state in ('waiting', 'opened', 'ready'):
                self._state = 'delivered' if self._received else state
            server, self._server = self._server, None
            self._stop.set()
            # A closed page keeps nothing it could still give away.
            self._export, self._files, self._code, self._token = None, [], '', secrets.token_urlsafe(24)
        if closing:
            self._finished.wait()               # another thread is letting the last answer out
            return
        try:
            if server is not None:
                server.shutdown()
                server.server_close()
                server.drain()
                server.cut()
        finally:
            self._finished.set()


# --- The page ----------------------------------------------------------------

_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="color-scheme" content="dark">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Proxy Workbench</title>
<link rel="stylesheet" href="/page.css">
</head>
<body>
<main>
<h1 id="title">Proxy Workbench</h1>
<form id="ask" hidden>
<label for="code" id="ask-label"></label>
<input id="code" autocomplete="off" autocapitalize="characters" spellcheck="false" maxlength="16">
<button id="send"></button>
</form>
<section id="result" hidden></section>
<p id="status" role="status"></p>
<noscript>JavaScript is required to receive the keys.</noscript>
</main>
<script src="/page.js"></script>
</body>
</html>
"""

_STYLE = """:root { color-scheme: dark; font: 18px/1.45 system-ui, sans-serif; background: #080c12; color: #f9fcfb; }
body { margin: 0; }
main { max-width: 34rem; margin: 0 auto; padding: 1rem 1.1rem 3rem; }
h1 { font-size: 1.4rem; margin: .5rem 0 1rem; }
h2 { font-size: 1rem; margin: 1.5rem 0 .5rem; }
p { margin: .5rem 0; }
ol { list-style: none; counter-reset: step; margin: 0; padding: 0; }
li { counter-increment: step; position: relative; padding: 0 0 1.1rem 2.6rem; }
li::before { content: counter(step); position: absolute; left: 0; top: .1rem; width: 1.8rem; height: 1.8rem;
  border-radius: 50%; background: #8883; text-align: center; line-height: 1.8rem; font-weight: 600; }
input { font: inherit; width: 100%; box-sizing: border-box; padding: .7rem; margin: .5rem 0; letter-spacing: .1em; }
button, .button { font: inherit; display: block; width: 100%; box-sizing: border-box; padding: .85rem 1rem;
  min-height: 3.4rem; margin: .4rem 0; border: 1px solid #8886; border-radius: .8rem; background: #8882; color: inherit;
  text-align: center; text-decoration: none; overflow-wrap: anywhere; }
.main { background: #1664d9; border-color: #1664d9; color: #fff; font-weight: 600; }
.warn { border-left: .25rem solid #d98a16; padding-left: .7rem; }
#status:not(:empty) { position: sticky; bottom: .5rem; padding: .7rem 1rem; border-radius: .8rem; background: #0f1622;
  border: 1px solid #8886; }
textarea { font: 12px/1.4 ui-monospace, monospace; width: 100%; box-sizing: border-box; height: 4.5rem; }
footer { margin-top: 2.5rem; font-size: .8rem; color: #acbebd; overflow-wrap: anywhere; }
footer p { margin: 0; }
footer a { color: inherit; display: inline-block; padding: .4rem 0; }
[hidden] { display: none; }
"""

#: Shared with the page of `share_home`.
_TOOLS = r"""'use strict';
const TEXT = WORDS;
const lang = (navigator.languages || [navigator.language || '']).map(item => item.slice(0, 2).toLowerCase())
  .map(item => ({be: 'ru', kk: 'ru', ky: 'ru'})[item] || item).find(item => TEXT[item]) || 'en';
const say = {...TEXT.en, ...TEXT[lang]};
document.documentElement.lang = lang;
const at = id => document.getElementById(id);

function element(tag, text, kind) {
  const item = document.createElement(tag);
  item.textContent = text;
  if (kind) item.className = kind;
  return item;
}

function link(text, url, kind) {
  const item = element('a', text, 'button' + (kind ? ' ' + kind : ''));
  item.href = url;
  item.rel = 'noreferrer';
  return item;
}

function button(text, action, kind) {
  const item = element('button', text, kind);
  item.type = 'button';
  item.addEventListener('click', action);
  return item;
}

function step(text, ...items) {
  const item = element('li', '');
  if (text) item.append(element('p', text));
  item.append(...items);
  return item;
}

function area(text) {
  const item = element('textarea', text);
  item.readOnly = true;
  return item;
}

async function copy(area) {
  try {
    await navigator.clipboard.writeText(area.value);
    return true;
  } catch (error) {                 // a page without TLS has no clipboard, and an iPhone needs the range
    area.focus();
    area.select();
    if (area.setSelectionRange) area.setSelectionRange(0, area.value.length);
    try { return document.execCommand('copy'); } catch (failure) { return false; }
  }
}

// Where the application comes from. The other side sends this only while its owner leaves the sign on.
function sign(project) {
  const item = element('footer', ''), place = element('a', project.url.replace('https://', ''));
  place.href = project.url;
  place.target = '_blank';
  place.rel = 'noopener noreferrer';
  item.append(element('p', project.text[lang] || project.text.en), place);
  return item;
}
""".replace('WORDS', json.dumps(WORDS, ensure_ascii=False))

_SCRIPT = _TOOLS + r"""
const system = /iPhone|iPad|iPod/.test(navigator.userAgent)
  || (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1) ? 'ios'
  : /Android/.test(navigator.userAgent) ? 'android' : 'desktop';
const status = text => { at('status').textContent = text; };

// This tab only, so that a reload while the page is open does not need a new code.
const memory = {
  get(name) { try { return sessionStorage.getItem(name); } catch (error) { return null; } },
  set(name, value) { try { sessionStorage.setItem(name, value); } catch (error) { /* storage is refused */ } }
};

function retryKey() {
  let key = memory.get('retry');
  if (!key) {
    key = Array.from(crypto.getRandomValues(new Uint8Array(16)), b => b.toString(16).padStart(2, '0')).join('');
    memory.set('retry', key);
  }
  return key;
}

async function post(path, body) {
  const answer = await fetch(path, {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(body), credentials: 'omit', cache: 'no-store'});
  const data = await answer.json().catch(() => ({}));
  if (!answer.ok) throw Object.assign(new Error('refused'), {code: data.code || 'failed'});
  return data;
}

// The ways to put the keys into the application, the shortest first.
function ways(data, words) {
  const found = [];
  if (data.deeplink && (!data.deeplink.systems || data.deeplink.systems.includes(system)))
    found.push([link(words(say.add), data.deeplink.url), element('p', words(say.confirm))]);
  if (data.links.length) {
    const keys = area(data.links.join('\n'));
    found.push([button(say.copy, async () => status(await copy(keys) ? words(say.copied) : say.manual)), keys]);
  }
  for (const file of data.files) {
    const profile = file.name.endsWith('.mobileconfig');
    found.push([link(profile ? say.profile_get : say.file + ' ' + file.name, file.url),
      ...(profile || !data.client ? [] : [element('p', words(say.open_file))])]);
  }
  return found;
}

function show(data) {
  const box = at('result'), steps = element('ol', '');
  const words = text => text.replaceAll('{app}', data.client || '');
  const profile = data.files.some(file => file.name.endsWith('.mobileconfig'));
  const store = data.install.find(row => row[0] === system);
  const [first, ...others] = ways(data, words);
  at('title').textContent = data.client || data.title;
  if (store) steps.append(step('', link(words(say.install), store[1], 'main')));
  if (first) {
    first[0].className += ' main';
    steps.append(step('', ...first));
  }
  if (profile) steps.append(step(say.profile_set));
  if (data.client) steps.append(step(words(say.connect)));
  box.replaceChildren(steps);
  if (data.strangers) box.append(element('p', say.strangers, 'warn'));
  if (data.updates) box.append(element('p', words(say.updates)));
  if (profile) box.append(element('p', data.profile_kind === 'ikev2' ? say.profile_vpn_note : say.profile_note));
  if (others.length) box.append(...(data.client ? [element('h2', say.other)] : []), ...others.flat());
  if ((data.client || data.profile_kind === 'ikev2') && !data.strangers) box.append(element('p', say.keep));
  const finish = () => post('/done', {token: data.token}).then(() => true, () => false);
  // A visit to the store takes a while, and the browser may load this page anew when the person comes back.
  if (data.last && !store) {
    finish();
  } else {
    const done = button(say.done, async () => {
      done.disabled = true;
      await finish();
      done.remove();
      status(say.closed);
    });
    box.append(done);
  }
  if (data.sign) box.append(sign(data.sign));
  box.hidden = false;
  status('');
}

async function receive(code) {
  at('ask').hidden = true;
  status(say.wait);
  try {
    const data = await post('/open', {code, retry: retryKey()});
    memory.set('code', code);
    show(data);
  } catch (error) {
    status(say[error.code] || say.failed);
    if (!error.code || error.code === 'wrong_code') at('ask').hidden = false;
  }
}

at('ask-label').textContent = say.ask;
at('send').textContent = say.send;
at('ask').addEventListener('submit', event => {
  event.preventDefault();
  if (at('code').value.trim()) receive(at('code').value.trim());
});
const given = location.hash.slice(1) || memory.get('code');
// Keep the code out of the history and of a shared address.
history.replaceState(null, '', location.pathname);
if (given) receive(given); else at('ask').hidden = false;
"""

_ASSETS = {
    '/': ('text/html; charset=utf-8', _PAGE.encode()),
    '/page.css': ('text/css; charset=utf-8', _STYLE.encode()),
    '/page.js': ('text/javascript; charset=utf-8', _SCRIPT.encode()),
}

"""Two things a phone in the same Wi-Fi can use while this computer is on.

`WifiProxy` lends the connection of this computer to one iPhone without any application:
the phone takes one address in Settings, Wi-Fi, Configure Proxy, Automatic. `Feed` is the
address of a list of strangers' servers that an application on the phone renews by itself.

Both answer without TLS. A certificate of our own would be refused by the system and by the
applications, and there is nothing to hide: a proxy setting is readable in the Wi-Fi anyway, and
the servers in the list are public. That is why the person's own keys never go through here.

Facts read on 2026-12-22. A device needs no Local Network permission for its own proxy and
for Safari, other applications ask for it (Apple TN3179). iCloud Private Relay leaves traffic
through a proxy alone (WWDC21, session 10096). The automatic setting has no field for a
login, so the proxy knows the one phone by its address and refuses everybody else.
"""
from __future__ import annotations

import asyncio
import base64
from contextlib import suppress
import hmac
import ipaddress
import json
import re
import secrets
import time
from urllib.parse import urlsplit

from . import share, share_page
from .. import project_sign
from .model import UnblockError
from .profile import LOCAL_NAMES


MINUTES, LONGEST = 120, 720
GONE = 90                               # seconds without a connection or without our address, then it ends
_HEAD, _WAIT, _IDLE, _PLACES = 32 << 10, 15, 600, 256
#: Without a server for every site some names are looked up here and opened from here. Then only the ports of
#: sites and of Telegram are lent, so that a name which leads back to this computer finds hardly any service of it.
_PORTS = frozenset({80, 443, 5222})
_HOP = frozenset({'connection', 'proxy-connection', 'proxy-authorization', 'keep-alive', 'te', 'trailer', 'upgrade'})


class _Refused(Exception):
    def __init__(self, status):
        self.status = status


class _Port:
    """A listener on one home address that answers only devices of that network."""

    def __init__(self, *, host=None, network=None, port=0):
        if host is None:
            found = share_page.addresses()
            if not found:
                raise UnblockError('no_home_network')
            host, network = found[0]['host'], found[0]['network']
        self.host, self.port = host, port
        self._network = ipaddress.ip_network(network or f'{host}/24', strict=False)
        address = ipaddress.ip_address(host)
        if not (share_page._is_home(host) or address.is_loopback) or address not in self._network:
            raise UnblockError('not_a_home_address')
        self._server, self._tasks = None, set()

    async def start(self):
        try:
            self._server = await asyncio.start_server(self._accept, self.host, self.port, limit=_HEAD)
        except OSError:
            if not self.port:
                raise UnblockError('port_unavailable') from None
            self.port = 0               # The port of the last time is taken. The address changes, and the page shows it.
            return await self.start()
        self.port = self._server.sockets[0].getsockname()[1]
        return self

    async def close(self):
        server, self._server = self._server, None
        if server is not None:
            server.close()
        for task in list(self._tasks):
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)

    @property
    def open(self):
        return self._server is not None

    @property
    def address(self):
        return f'http://{self.host}:{self.port}'

    async def _accept(self, reader, writer):
        task = asyncio.current_task()
        self._tasks.add(task)
        try:
            peer = writer.get_extra_info('peername')[0]
            if len(self._tasks) <= _PLACES and ipaddress.ip_address(peer) in self._network:
                await self._serve(reader, writer, peer)
        except _Refused as exc:
            with suppress(OSError):
                writer.write(_answer(exc.status))
                await writer.drain()
        except asyncio.CancelledError:
            pass                        # `close` ends us. Nobody waits for the result of this task.
        except Exception:
            pass                        # Never print a device, an address or a request.
        finally:
            self._tasks.discard(task)
            writer.close()

    async def _serve(self, reader, writer, peer):
        raise NotImplementedError

    async def _request(self, reader, first=b''):
        """The first line and the headers of one request."""
        try:
            async with asyncio.timeout(_WAIT):
                head = first + await reader.readuntil(b'\r\n\r\n')
            line, *rows = head[:-4].decode('latin-1').split('\r\n')
            method, target, version = line.split(' ')
            headers = [(name.strip(), value.strip()) for name, _, value in (row.partition(':') for row in rows)]
        except (ValueError, asyncio.IncompleteReadError, asyncio.LimitOverrunError):
            raise _Refused(400) from None
        if version not in ('HTTP/1.1', 'HTTP/1.0') or not re.fullmatch('[A-Z]+', method):
            raise _Refused(400)
        return method, target, headers

    def _ours(self, method, headers):
        """Another site must not read an answer through a name that leads here."""
        hosts = [value for name, value in headers if name.lower() == 'host']
        if hosts != [f'{self.host}:{self.port}'] or method not in ('GET', 'HEAD'):
            raise _Refused(404)


def _answer(status, body=b'', mime='text/plain; charset=utf-8', extra=()):
    reason = {200: 'OK', 204: 'No Content', 400: 'Bad Request', 403: 'Forbidden', 404: 'Not Found',
              411: 'Length Required', 502: 'Bad Gateway', 503: 'Service Unavailable'}[status]
    rows = [f'HTTP/1.1 {status} {reason}', f'Content-Type: {mime}', f'Content-Length: {len(body)}',
            'Cache-Control: no-store', 'Referrer-Policy: no-referrer', 'X-Content-Type-Options: nosniff',
            'Connection: close', *(f'{name}: {value}' for name, value in extra)]
    return ('\r\n'.join(rows) + '\r\n\r\n').encode('latin-1') + body


def _same(one, other):
    return hmac.compare_digest(one.encode(), other.encode())


# --- The list that renews itself -----------------------------------------------


class Feed(_Port):
    """One address with public servers for the applications of the home network.

    `make(client, group)` returns a `share.Export` and may block. When it raises there is nothing new, and the
    application keeps the list that it has: so the list also lives on when this computer is off.
    """

    HOURS = 1

    def __init__(self, make, *, token=None, title=share.TITLE, clock=time.time, **place):
        super().__init__(**place)
        self.token = token if type(token) is str and re.fullmatch('[A-Za-z0-9_-]{32,64}', token) else (
            secrets.token_urlsafe(24))
        self._make, self._title, self._clock = make, title, clock
        self.asked, self.asked_at, self.count = 0, None, 0

    def url(self, client, group='strangers'):
        """Several phones may ask for different groups, so the address says which."""
        return f'{self.address}/{self.token}/{share.client(client).id}.{group}'

    def view(self):
        return dict(running=self.open, asked=self.asked, asked_at=self.asked_at, count=self.count)

    async def _serve(self, reader, writer, peer):
        method, target, headers = await self._request(reader)
        self._ours(method, headers)
        _, token, name, *rest = [*target.split('/'), '', '']
        client, _, group = name.partition('.')
        if not _same(token, self.token) or client not in share.CLIENTS or any(rest):
            raise _Refused(404)
        try:
            export = await asyncio.to_thread(self._make, client, group)
            file = export.subscription()
        except UnblockError:
            raise _Refused(503) from None
        if method == 'GET':
            self.asked, self.asked_at, self.count = self.asked + 1, int(self._clock()), export.count
        name = 'base64:' + base64.b64encode(self._title.encode()).decode()
        writer.write(_answer(200, file.content if method == 'GET' else b'', file.mime, (
            ('Profile-Title', name), ('Profile-Update-Interval', self.HOURS))))
        await writer.drain()


# --- The connection of this computer, for one phone ------------------------------


def lent(host, port, everything=True):
    """Whether the phone may ask for this place. Never this computer, the home network or their names."""
    if type(host) is not str or not 0 < port < 65536 or not everything and port not in _PORTS:
        return False
    host = host.rstrip('.').lower()
    if '%' in host:                     # the zone of an IPv6 address may hold any text, a new line too
        return False
    with suppress(ValueError):
        address = ipaddress.ip_address(host.strip('[]'))
        address = getattr(address, 'ipv4_mapped', None) or address
        return address.is_global and not address.is_multicast
    labels = host.split('.')
    # `127.1` and `0x7f.1` are addresses for the system, not names.
    return (len(labels) > 1 and labels[-1] not in ('localhost', *LOCAL_NAMES) and 'home.arpa' != '.'.join(labels[-2:])
            and not re.fullmatch('[0-9]+|0x[0-9a-f]*', labels[-1]) and re.fullmatch(r'[a-z0-9._-]+', host) is not None)


class WifiProxy(_Port):
    """Lend a local port to the first phone that opens the secret address, for a limited time.

    `upstream()` returns (port, whether every site goes through a server), or None while there is no connection.
    """

    def __init__(self, upstream, *, minutes=MINUTES, clock=time.monotonic, **place):
        super().__init__(**place)
        if type(minutes) is not int or not 1 <= minutes <= LONGEST:
            raise UnblockError('invalid_lifetime')
        self._upstream, self._clock, self._minutes = upstream, clock, minutes
        self.token, self._check = secrets.token_urlsafe(18), f'check-{secrets.token_hex(8)}.invalid'
        self.device, self.state, self._deadline, self._seen, self._life = None, 'ready', 0.0, 0.0, None

    async def start(self):
        await super().start()
        self.state, self._seen = 'waiting', self._clock()
        self._deadline = self._seen + 60 * self._minutes
        self._life = asyncio.ensure_future(self._watch())
        return self

    async def close(self, state='closed'):
        if self.state != 'closed':
            self.state = state
        life, self._life = self._life, None
        if life is not None and life is not asyncio.current_task():
            life.cancel()
        await super().close()

    async def _watch(self):
        turn, here = 0, True
        while True:
            await asyncio.sleep(1)
            now, turn = self._clock(), turn + 1
            if turn % 10 == 0:              # asking the system for its addresses is not free
                here = await asyncio.to_thread(self._here)
            if here and self._upstream() is not None:
                self._seen = now
            if now >= self._deadline or now - self._seen > GONE:
                # The phone goes on with its usual internet then, see `pac`.
                return await self.close('expired' if now >= self._deadline else 'lost')

    def _here(self):
        """Another network has another address, and nobody there may use this."""
        return ipaddress.ip_address(self.host).is_loopback or self.host in {
            row['host'] for row in share_page.addresses()}

    @property
    def url(self):
        """For the QR. The first phone that opens it is the one."""
        return f'{self.address}/{self.token}'

    def view(self):
        left = max(0, round(self._deadline - self._clock())) if self.open else 0
        return dict(running=self.open, state=self.state, seconds=left, device=self.device)

    def pac(self):
        """What goes through the computer. When the port is closed, the phone goes directly and is not cut off.

        A computer that is switched off does not even refuse. Apple's network code then waits: 20 seconds for this
        file, more than a minute for a connection (URLSession, 2026-12-22). So the page asks to turn the setting off.

        `captive.apple.com` tells the iPhone whether this Wi-Fi has internet (Apple 101555). It asks without
        encryption, which a stranger's server may not carry, and the phone would then leave the Wi-Fi.
        """
        return ('function FindProxyForURL(url, host) {\n'
                "  if (isPlainHostName(host) || /\\.(local|lan|home\\.arpa)$/i.test(host) || host.indexOf(':') >= 0 ||\n"
                "      host === 'captive.apple.com' ||\n"
                '      /^(10|127|169\\.254|192\\.168|172\\.(1[6-9]|2[0-9]|3[01]))\\.[0-9.]+$/.test(host)) return "DIRECT";\n'
                f'  return "PROXY {self.host}:{self.port}; DIRECT";\n}}\n').encode()

    # Requests

    async def _serve(self, reader, writer, peer):
        try:
            async with asyncio.timeout(_WAIT):
                first = await reader.readexactly(1)
        except asyncio.IncompleteReadError:
            return
        if first == b'\x05':
            return await self._socks(reader, writer, peer)
        method, target, headers = await self._request(reader, first)
        if target.startswith('/'):
            return await self._page(writer, method, target, headers, peer)
        if peer != self.device:
            raise _Refused(403)
        if method == 'CONNECT':
            host, port = self._place('//' + target)
            other = await self._through(host, port)
            writer.write(b'HTTP/1.1 200 Connection established\r\n\r\n')
            return await self._relay(reader, writer, *other)
        await self._plain(reader, writer, method, target, headers)

    async def _page(self, writer, method, target, headers, peer):
        self._ours(method, headers)
        _, token, rest = [*target.split('/', 2), ''][:3]
        name, _, suffix = token.partition('.')
        status, policy = 200, share_page._POLICY
        if target in ('/page.css', '/wifi.js'):
            mime, body = _ASSETS[target]
        elif not rest and _same(name, self.token) and suffix in ('', 'json', 'pac'):
            if self.device is None and not suffix and method == 'GET':
                self.device, self.state = peer, 'opened'
            if peer != self.device:         # the phone of somebody else gets an explanation, not the address
                if suffix:
                    raise _Refused(403)
                status = 403
            else:
                policy = policy.replace("connect-src 'self'", f"connect-src 'self' http://{self._check}")
            mime, body = {
                '': ('text/html; charset=utf-8', _PAGE), 'pac': ('application/x-ns-proxy-autoconfig', self.pac()),
                'json': ('application/json', json.dumps(dict(
                    pac=self.url + '.pac', check=f'http://{self._check}/', seconds=self.view()['seconds'],
                    telegram=f'tg://socks?server={self.host}&port={self.port}',
                    sign=project_sign.card())).encode())}[suffix]
        else:
            raise _Refused(404)
        writer.write(_answer(status, body if method == 'GET' else b'', mime, (('Content-Security-Policy', policy),)))
        await writer.drain()

    def _place(self, url):
        try:
            parts = urlsplit(url)
            host, port = parts.hostname, parts.port or 80
        except ValueError:
            raise _Refused(400) from None
        found = self._upstream()
        if found is None:
            raise _Refused(503)
        if host is None or not lent(host, port, found[1]):
            raise _Refused(403)
        return host, port

    async def _local(self):
        found = self._upstream()
        if found is None:
            raise _Refused(503)
        try:
            async with asyncio.timeout(5):
                return await asyncio.open_connection('127.0.0.1', found[0], limit=_HEAD)
        except OSError:
            raise _Refused(502) from None

    async def _through(self, host, port):
        """A tunnel through the local port of the connection."""
        reader, writer = await self._local()
        try:
            where = f'[{host}]:{port}' if ':' in host else f'{host}:{port}'
            writer.write(f'CONNECT {where} HTTP/1.1\r\nHost: {where}\r\n\r\n'.encode('ascii'))
            async with asyncio.timeout(40):
                head = await reader.readuntil(b'\r\n\r\n')
            if not re.match(rb'HTTP/1\.[01] 200 ', head):
                raise _Refused(502)
        except (OSError, asyncio.IncompleteReadError, asyncio.LimitOverrunError):
            writer.close()
            raise _Refused(502) from None
        except BaseException:
            writer.close()
            raise
        self.state = 'working'
        return reader, writer

    async def _plain(self, reader, writer, method, target, headers):
        """One request of a page without encryption. The connection ends with it, so the next one is checked too."""
        if urlsplit(target).hostname == self._check:
            self.state = 'working'          # only a phone that uses the proxy comes here
            writer.write(_answer(204, extra=(('Access-Control-Allow-Origin', self.address),)))
            return await writer.drain()
        if not target.lower().startswith('http://'):
            raise _Refused(400)
        self._place(target)
        sizes = [value for name, value in headers if name.lower() == 'content-length']
        if any(name.lower() == 'transfer-encoding' for name, _ in headers):
            raise _Refused(411)
        if len(sizes) > 1 or sizes and not re.fullmatch('[0-9]{1,15}', sizes[0]):
            raise _Refused(400)
        source, sink = await self._local()
        try:
            rows = [f'{method} {target} HTTP/1.1', *(f'{name}: {value}' for name, value in headers
                                                    if name.lower() not in _HOP), 'Connection: close']
            sink.write(('\r\n'.join(rows) + '\r\n\r\n').encode('latin-1'))
            self.state = 'working'

            async def body(left):
                while left and (data := await reader.read(min(left, 1 << 16))):
                    left -= len(data)
                    sink.write(data)
                    await sink.drain()
            sending = asyncio.ensure_future(body(int(sizes[0]) if sizes else 0))
            try:
                await _pump(source, writer)
            finally:
                sending.cancel()
        finally:
            sink.close()

    async def _socks(self, reader, writer, peer):
        """What Telegram speaks: SOCKS5 without a login, connections only."""
        async with asyncio.timeout(_WAIT):
            methods = await reader.readexactly((await reader.readexactly(1))[0])
            if peer != self.device or 0 not in methods:
                writer.write(b'\x05\xff')
                return await writer.drain()
            writer.write(b'\x05\x00')
            version, command, _, kind = await reader.readexactly(4)
            size = {1: 4, 4: 16}.get(kind) or (await reader.readexactly(1))[0]
            raw = await reader.readexactly(size)
            port = int.from_bytes(await reader.readexactly(2), 'big')
        host = raw.decode('latin-1') if kind == 3 else str(ipaddress.ip_address(raw)) if kind in (1, 4) else ''
        code, other = 0, None
        try:
            if version != 5 or command != 1:
                code = 7
            else:
                found = self._upstream()
                if found is None or not lent(host, port, found[1]):
                    code = 2
                else:
                    other = await self._through(host, port)
        except (_Refused, OSError, TimeoutError):
            code = 5
        writer.write(bytes((5, code, 0, 1, 0, 0, 0, 0, 0, 0)))
        if other is not None:
            await self._relay(reader, writer, *other)
        else:
            await writer.drain()

    @staticmethod
    async def _relay(reader, writer, source, sink):
        try:
            async with asyncio.TaskGroup() as group:
                group.create_task(_pump(reader, sink))
                group.create_task(_pump(source, writer))
        except* (OSError, TimeoutError):
            pass
        finally:
            sink.close()


async def _pump(reader, writer):
    while True:
        async with asyncio.timeout(_IDLE):
            data = await reader.read(1 << 16)
        if not data:
            break
        writer.write(data)
        await writer.drain()
    with suppress(OSError, RuntimeError):
        writer.write_eof()


# --- The page of the phone -------------------------------------------------------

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
<ol id="steps"></ol>
<p id="status" role="status"></p>
<div id="notes"></div>
<noscript>JavaScript is required here.</noscript>
</main>
<script src="/wifi.js"></script>
</body>
</html>
""".encode()

_SCRIPT = r"""
const status = text => { at('status').textContent = text; };

function show(data) {
  at('title').textContent = say.w_title;
  const address = area(data.pac);
  const copied = button(say.w_copy, async () => status(await copy(address) ? say.w_copied : say.manual), 'main');
  const check = button(say.w_check, async () => {
    check.disabled = true;
    status(say.wait);
    let good = false;
    // Only a phone that already uses the proxy gets an answer from this name.
    try {
      good = (await fetch(data.check + Math.random(), {cache: 'no-store', credentials: 'omit'})).ok;
    } catch (error) { /* not set up yet */ }
    check.disabled = false;
    status(good ? say.w_ok : say.w_no);
  }, 'main');
  at('steps').replaceChildren(step(say.w_copy_step, copied, address), step(say.w_set), step(say.w_check_step, check));
  at('notes').replaceChildren(element('p', say.w_direct), element('p', say.w_limits), link(say.w_telegram, data.telegram),
    element('p', say.w_telegram_note), element('p', say.w_end), ...(data.sign ? [sign(data.sign)] : []));
}

async function receive() {
  try {
    const answer = await fetch(location.pathname + '.json', {cache: 'no-store'});
    if (answer.status === 403) status(say.already_used);
    else show(await answer.json());
  } catch (error) {
    status(say.failed);
  }
}

receive();
"""

_ASSETS = {
    '/page.css': ('text/css; charset=utf-8', share_page._STYLE.encode()),
    '/wifi.js': ('text/javascript; charset=utf-8', (share_page._TOOLS + _SCRIPT).encode()),
}

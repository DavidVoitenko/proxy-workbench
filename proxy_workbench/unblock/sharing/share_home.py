"""Two things the devices of the same home network can use while this computer is on.

`WifiProxy` lends the connection of this computer to chosen devices without any application on them.
An iPhone takes one address in Settings, Wi-Fi, Configure Proxy, Automatic; several iPhones each get a
code of their own. A console or a television knows only an address and a port and cannot open a page
first, so it simply asks, and the person at the computer lets it in. `Feed` is the address of a list of
strangers' servers that an application on the phone renews by itself.

Both answer without TLS. A certificate of our own would be refused by the system and by the
applications, and there is nothing to hide: a proxy setting is readable in the Wi-Fi anyway, and
the servers in the list are public. That is why the person's own keys never go through here.

Facts read on 2026-12-22. A device needs no Local Network permission for its own proxy and
for Safari, other applications ask for it (Apple TN3179). iCloud Private Relay leaves traffic
through a proxy alone (WWDC21, session 10096). The automatic setting has no field for a
login, so the proxy knows each device by its address and refuses everybody else.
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
from proxy_workbench.base import project_sign
from ..nodes import profile_singbox
from ..nodes.model import UnblockError
from ..nodes.profile import LOCAL_NAMES


MINUTES, LONGEST = 120, 720
DEVICES, INVITE, ASKING = 8, 900, 600   # devices at once; seconds that an unused code and a question stay
PORTS = 8888, 8080, 3128                # easy to type with a remote control. After them any free one.
GONE = 90                               # seconds without a connection or without our address, then it ends
_HEAD, _WAIT, _IDLE, _PLACES = 32 << 10, 15, 600, 256
#: Without a server for every site some names are looked up here and opened from here. Then only the ports of
#: sites and of Telegram are lent, so that a name which leads back to this computer finds hardly any service of it.
_PORTS = frozenset({80, 443, 5222})
_HOP = frozenset({'connection', 'proxy-connection', 'proxy-authorization', 'keep-alive', 'te', 'trailer', 'upgrade'})
_PROFILE = re.compile(r'wifi([01])_[A-Za-z0-9_-]{32}')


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
        self.host, self.port, self._ports = host, port, (port,)
        self._network = ipaddress.ip_network(network or f'{host}/24', strict=False)
        address = ipaddress.ip_address(host)
        if not (share_page._is_home(host) or address.is_loopback) or address not in self._network:
            raise UnblockError('not_a_home_address')
        self._server, self._tasks = None, set()

    async def start(self):
        for port in dict.fromkeys((*self._ports, 0)):   # When the port of the last time is taken, the page shows another.
            with suppress(OSError):
                await self._listen(port)
                return self
        raise UnblockError('port_unavailable')

    async def _taken(self, port):
        """Whether another program answers here. The system would let us take the visitors of one on all addresses."""
        with suppress(OSError, TimeoutError):
            async with asyncio.timeout(1):
                _, writer = await asyncio.open_connection(self.host, port)
            writer.close()
            return True
        return False

    async def _listen(self, port):
        if port and await self._taken(port):
            raise OSError('another program has this port')
        self._server = await asyncio.start_server(self._accept, self.host, port, limit=_HEAD)
        self.port = self._server.sockets[0].getsockname()[1]

    async def close(self):
        server, self._server = self._server, None
        if server is not None:
            server.close()
        await self._end()

    async def _end(self, peer=None):
        """End the connections of one device, or all of them."""
        tasks = [task for task in self._tasks if peer in (None, task.get_name())]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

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
            task.set_name(peer)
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
    reason = {200: 'OK', 204: 'No Content', 302: 'Found', 400: 'Bad Request', 403: 'Forbidden', 404: 'Not Found',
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
    application keeps the list that it has: so the list also lives on when this computer is off. An application that
    names its version of sing-box gets a profile in the words of this version: `make(client, group, version=...)`.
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
            version = next((found for name, value in headers if name.lower() == 'user-agent'
                            and (found := profile_singbox.version_of(value))), None)
            export = await asyncio.to_thread(self._make, client, group, **(dict(version=version) if version else {}))
            file = export.subscription()
        except UnblockError:
            raise _Refused(503) from None
        if method == 'GET':
            self.asked, self.asked_at, self.count = self.asked + 1, int(self._clock()), export.count
        name = 'base64:' + base64.b64encode(self._title.encode()).decode()
        writer.write(_answer(200, file.content if method == 'GET' else b'', file.mime, (
            ('Profile-Title', name), ('Profile-Update-Interval', self.HOURS))))
        await writer.drain()


# --- The connection of this computer, for the devices at home ---------------------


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


_NAMES = (('PlayStation', 'playstation'), ('Nintendo Switch', 'nintendo'), ('Xbox', 'xbox'),
          ('iPhone', 'iphone'), ('iPad', 'ipad'), ('Apple TV', 'appletv|apple tv'), ('Samsung TV', 'tizen'),
          ('LG TV', 'web0s|webos'), ('Android', 'android'), ('Windows', 'windows nt'), ('Mac', 'macintosh'))


def _named(headers):
    """What a device says about itself in a request. Only a hint: anybody can write there anything."""
    text = ' '.join(value for name, value in headers if name.lower() == 'user-agent').lower()
    return next((name for name, words in _NAMES if re.search(words, text)), None)


class WifiProxy(_Port):
    """Lend a local port to chosen devices of the home network.

    `upstream()` returns (port, whether every site goes through a server), or None while there is no connection.

    A phone comes in with a code: the first one that opens it owns it, and `invite` makes the next. A device that
    cannot open a page asks for a site and is refused; `asking` then holds its address until somebody at the
    computer says `allow` or `remove`.

    With `minutes` everything ends after that time or with the connection. With None it stays until somebody turns
    it off: without a connection or in another network the port is closed, and it opens again under the same number.
    `saved` is what `memory()` returned the last time, `changed` is called when that would be something else, and
    `fits()` may refuse to open again here, for example in a network of strangers. It may block.
    """

    def __init__(self, upstream, *, minutes=MINUTES, clock=time.monotonic, ports=(), saved=None, changed=None,
                 fits=None, **place):
        super().__init__(port=ports[0] if ports else 0, **place)
        if minutes is not None and (type(minutes) is not int or not 1 <= minutes <= LONGEST):
            raise UnblockError('invalid_lifetime')
        self._upstream, self._clock, self._minutes = upstream, clock, minutes
        self._changed, self._fits = changed or (lambda: None), fits or (lambda: True)
        self._ports, self._check = ports or self._ports, f'check-{secrets.token_hex(8)}.invalid'
        #: address -> its state, and whether a code or a hand let it in
        self.devices, self.asking, self._refused = {}, {}, {}
        self._codes, self.token, self._made = {}, None, 0.0     # code -> the address of the phone that opened it
        self.state, self._deadline, self._seen, self._life = 'ready', None, 0.0, None
        self._moved = False             # the devices know an address that this computer no longer has
        self.profile_direct = lambda: False
        for address in (saved or {}).get('devices', ()):
            self.devices[address] = dict(state='opened', by='hand', says=None)
        for code, address in (saved or {}).get('codes', {}).items():
            self.devices.setdefault(address, dict(state='opened', by='code', says=None))
            self._codes[code] = address

    def memory(self):
        """What the next start needs, so that nobody has to set up a device again. The codes are secrets."""
        return dict(host=self.host, network=str(self._network), port=self.port,
                    devices=[address for address, row in self.devices.items() if row['by'] == 'hand'],
                    codes={code: address for code, address in self._codes.items() if address})

    async def start(self, wait=False):
        """`wait` opens the port only when there is a connection to lend, for the start of the application."""
        self._seen = self._clock()
        if wait:
            self.state, self._seen = 'paused', self._seen - GONE
        else:
            await super().start()
            self.state = 'waiting'
            self._changed()
        self._deadline = None if self._minutes is None else self._seen + 60 * self._minutes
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
        turn, rest, here = 0, 0, None
        while True:
            await asyncio.sleep(1)
            now = self._clock()
            if here is None or turn % 10 == 0:              # asking the system for its addresses is not free
                here = await asyncio.to_thread(self._here)
                self._moved = not here or self._moved and not self.open
            turn += 1
            if here and self._upstream() is not None:
                self._seen = now
                if not self.open and turn > rest:
                    await self._again()
                    rest = turn + 10                        # Only a taken port or a strange network comes here twice.
            if self._deadline is not None and (now >= self._deadline or now - self._seen > GONE):
                # The phone goes on with its usual internet then, see `pac`.
                return await self.close('expired' if now >= self._deadline else 'lost')
            if self.open and now - self._seen > GONE:
                self.state = 'paused'
                await super().close()

    async def _again(self):
        """Open under the old number, which the devices know. While somebody else has it, this is tried again."""
        self._moved = True
        if await asyncio.to_thread(self._fits):
            with suppress(OSError):
                await self._listen(self.port)
                self.state, self._moved = 'waiting', False

    # Who may use it

    def invite(self):
        """A code for one more phone. An unused one is given again while it is fresh."""
        now = self._clock()
        if self._codes.get(self.token, self) is not None or now - self._made > INVITE / 2:
            self._full()
            self._codes = {code: owner for code, owner in self._codes.items() if owner}
            self.token, self._made = secrets.token_urlsafe(18), now
            self._codes[self.token] = None
        return self.url

    def _full(self):
        if len(self.devices) >= DEVICES:
            raise UnblockError('too_many_devices', str(DEVICES))

    def admit_profile(self, code, peer):
        """Only a successful claim over HTTPS can pair a managed PAC with an address."""
        if not self.open or not _PROFILE.fullmatch(code) or ipaddress.ip_address(peer) not in self._network:
            raise UnblockError('denied')
        if peer not in self.devices:
            self._full()
        self._codes = {key: owner for key, owner in self._codes.items()
                       if owner != peer or not _PROFILE.fullmatch(key)}
        self._admit(code, peer, [])

    def _managed(self, peer):
        return any(owner == peer and _PROFILE.fullmatch(key) for key, owner in self._codes.items())

    def allow(self, address):
        """Let in a device that has asked, also after a no. Nobody can let in an address that nobody has seen."""
        row = self.asking.get(address) or self._refused.get(address)
        if row is None:
            raise UnblockError('unknown_device')
        self._full()
        self.asking.pop(address, None)
        self._refused.pop(address, None)
        self.devices[address] = dict(state='opened', by='hand', says=row['says'])
        self._changed()

    async def remove(self, address):
        """Take the access away, or do not ask about this address again until the next start."""
        asked, known = self.asking.pop(address, None), self.devices.pop(address, None)
        if asked is None and known is None:
            raise UnblockError('unknown_device')
        self._codes = {code: owner for code, owner in self._codes.items() if owner != address}
        if asked is not None:
            self._refused[address] = asked
        if known is not None:
            await self._end(address)
            self._changed()

    def _asks(self, peer, headers=()):
        """Somebody wants to use the connection and may not."""
        if peer in self._refused or peer == self.host and not ipaddress.ip_address(peer).is_loopback:
            return                                          # A page in the browser of this very computer is no device.
        before = self.asking.pop(peer, None)
        self.asking[peer] = dict(at=self._clock(), says=_named(headers) or before and before['says'])
        while len(self.asking) > DEVICES:
            del self.asking[next(iter(self.asking))]

    def _works(self, peer):
        if peer in self.devices:                            # It may have been removed a moment ago.
            self.devices[peer]['state'] = 'working'

    def _here(self):
        """Another network has another address, and nobody there may use this."""
        return ipaddress.ip_address(self.host).is_loopback or self.host in {
            row['host'] for row in share_page.addresses()}

    @property
    def url(self):
        """For the QR. The first phone that opens it is the one."""
        return f'{self.address}/{self.token}'

    def view(self):
        """`state` speaks about the phone of the last code, `devices` about everybody. No code is in here.

        `invited` says whether that code still waits for its phone, `moved` that the old address no longer leads here.
        `sites_only` says that not every site goes through a server, so only the ports of sites and Telegram are lent.
        """
        now, last, found = self._clock(), self.devices.get(self._codes.get(self.token)), self._upstream()
        forever = self._deadline is None
        return dict(running=self.open or forever and self.state == 'paused',
                    state=last['state'] if self.open and last else self.state,
                    seconds=None if forever else max(0, round(self._deadline - now)) if self.open else 0,
                    host=self.host, port=self.port, moved=self._moved and not self.open,
                    sites_only=found is not None and not found[1],
                    invited=self.token in self._codes and self._codes[self.token] is None and now - self._made <= INVITE,
                    refused=[dict(address=address, says=row['says']) for address, row in self._refused.items()],
                    devices=[dict(row, address=address) for address, row in self.devices.items()],
                    asking=[dict(address=address, says=row['says']) for address, row in self.asking.items()
                            if now - row['at'] < ASKING])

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

    def profile_pac(self, direct=False):
        """No exceptions, including IPv6 literals and the captive portal check."""
        fallback = '; DIRECT' if direct and self.profile_direct() else ''
        return ('function FindProxyForURL(url, host) {\n'
                f'  return "PROXY {self.host}:{self.port}{fallback}";\n}}\n').encode()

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
        if peer not in self.devices:
            self._asks(peer, headers)
            raise _Refused(403)
        if method == 'CONNECT':
            host, port = self._place('//' + target)
            other = await self._through(host, port, peer)
            writer.write(b'HTTP/1.1 200 Connection established\r\n\r\n')
            return await self._relay(reader, writer, *other)
        await self._plain(reader, writer, method, target, headers, peer)

    async def _page(self, writer, method, target, headers, peer):
        self._ours(method, headers)
        _, token, rest = [*target.split('/', 2), ''][:3]
        name, _, suffix = token.partition('.')
        status, policy, extra = 200, share_page._POLICY, ()
        if target == '/':
            # Typed by hand, because the camera did not open the code. Nobody types a code of 24 signs, so the person
            # at the computer says yes instead, and the page asks again until then.
            mime, body = 'text/html; charset=utf-8', _PAGE
            if peer in self.devices:
                status, extra = 302, (('Location', '/' + self._own_code(peer)),)
            else:
                self._asks(peer, headers)
        elif target in ('/page.css', '/wifi.js'):
            mime, body = _ASSETS[target]
        elif profile := _PROFILE.fullmatch(name):
            if target != f'/{name}.pac' or self._codes.get(name) != peer or peer not in self.devices:
                raise _Refused(404)
            mime, body = 'application/x-ns-proxy-autoconfig', self.profile_pac(profile[1] == '1')
        elif not rest and suffix in ('', 'json', 'pac') and (code := self._code(name)) is not None:
            if self._codes[code] is None and not suffix and method == 'GET':
                self._admit(code, peer, headers)
            if self._codes[code] is None or peer not in self.devices:
                # The phone of somebody else gets an explanation, not the address. It may also be the same phone
                # under a new address of the home network: then a person at the computer lets it in again.
                self._asks(peer, headers)
                if suffix:
                    raise _Refused(403)
                status = 403
            else:
                policy = policy.replace("connect-src 'self'", f"connect-src 'self' http://{self._check}")
            mime, body = {
                '': ('text/html; charset=utf-8', _PAGE), 'pac': ('application/x-ns-proxy-autoconfig', self.pac()),
                'json': ('application/json', json.dumps(dict(
                    pac=f'{self.address}/{code}.pac', check=f'http://{self._check}/', seconds=self.view()['seconds'],
                    telegram=f'tg://socks?server={self.host}&port={self.port}',
                    sign=project_sign.card())).encode())}[suffix]
        else:
            raise _Refused(404)
        writer.write(_answer(status, body if method == 'GET' else b'', mime, (
            ('Content-Security-Policy', policy), *extra)))
        await writer.drain()

    def _code(self, name):
        """The known code with this name. An unused one ends after a while: somebody may have photographed it."""
        found = [code for code in self._codes if _same(code, name)]
        if not found or self._codes[found[0]] is None and self._clock() - self._made > INVITE:
            return None
        return found[0]

    def _own_code(self, peer):
        """The code of a phone that is already in, a new one if a person let it in without any."""
        found = next((code for code, owner in self._codes.items() if owner == peer and not _PROFILE.fullmatch(code)), None)
        if found is None:
            found = secrets.token_urlsafe(18)
            self._codes[found] = peer
            self._changed()
        return found

    def _admit(self, code, peer, headers):
        if peer not in self.devices and len(self.devices) >= DEVICES:
            return
        self._codes[code] = peer
        self.asking.pop(peer, None)
        self._refused.pop(peer, None)
        self.devices.setdefault(peer, dict(state='opened', by='code', says=None))
        self.devices[peer]['says'] = _named(headers) or self.devices[peer]['says']
        self._changed()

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

    async def _local(self, peer):
        found = self._upstream()
        if found is None or not found[1] and self._managed(peer):
            raise _Refused(503)
        try:
            async with asyncio.timeout(5):
                return await asyncio.open_connection('127.0.0.1', found[0], limit=_HEAD)
        except OSError:
            raise _Refused(502) from None

    async def _through(self, host, port, peer):
        """A tunnel through the local port of the connection."""
        reader, writer = await self._local(peer)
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
        self._works(peer)
        return reader, writer

    async def _plain(self, reader, writer, method, target, headers, peer):
        """One request of a page without encryption. The connection ends with it, so the next one is checked too."""
        if urlsplit(target).hostname == self._check:
            self._works(peer)               # only a phone that uses the proxy comes here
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
        source, sink = await self._local(peer)
        try:
            rows = [f'{method} {target} HTTP/1.1', *(f'{name}: {value}' for name, value in headers
                                                    if name.lower() not in _HOP), 'Connection: close']
            sink.write(('\r\n'.join(rows) + '\r\n\r\n').encode('latin-1'))
            self._works(peer)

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
            if peer not in self.devices or 0 not in methods:
                if peer not in self.devices:
                    self._asks(peer)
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
                    other = await self._through(host, port, peer)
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
  if (location.pathname === '/') {
    at('title').textContent = say.w_title;
    status(say.w_allow);
    return setTimeout(() => location.reload(), 3000);
  }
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

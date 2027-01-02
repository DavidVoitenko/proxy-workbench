"""The page on which a hotel, a cafe or a train wants a sign-in, in a window of its own.

Before the sign-in no server can be reached, and a browser of this computer may be kept behind the connection. So a
disposable window of Chrome, Chromium or Edge gets a way out of its own: a small port on this computer. It lets out the check
address and the page to which the network leads from there, and refuses everything else. As soon as the network lets
everybody out, the window closes and the search goes on. After ten minutes it closes in any case.

What the network itself writes into its answers tells which sites belong to its page: where it leads to, where its form goes,
and other names of the same owner. Whatever else the page asks for is shown to the person and opens when he says so.

Nothing is written down: the window has a folder of its own that is deleted, and the names live in memory until the end.
Programs that do not use this port are not touched, and no setting of the computer or of the connection changes.
"""
from __future__ import annotations

import asyncio
import atexit
from collections import OrderedDict
from contextlib import suppress
from html import unescape
import ipaddress
import re
import socket
import time
from urllib.parse import urljoin, urlsplit
from weakref import WeakKeyDictionary, ref

from ...connection.local_ports import LOOPBACK
from ...nodes.model import UnblockError
from ..jobs import action, blocking, job
from ..truth import ask_first


#: Both answer without encryption, so a network can put its own page there. The first one is also what `diagnose.portal` asks.
CHECK, OPEN = 'http://example.com/', b'Example Domain'
SECOND = 'http://connectivitycheck.gstatic.com/generate_204'    # For a place where the first one is closed.
SECONDS = 600                       # The window closes after that, whatever happens in it.
LOOK, PATIENCE = 3.0, 8.0           # Seconds between two questions whether the network is open, and for one answer.
MOST = 12                           # Sites that may belong to one page without a word of the person.
HEAD, PAGE = 64 * 1024, 512 * 1024  # How much of an answer is looked at.
LINE = 1024                         # An address may be cut in two by the network.
_HEADS = frozenset({'connection', 'proxy-connection', 'keep-alive', 'proxy-authorization', 'accept-encoding', 'upgrade'})
#: Where an answer leads: a refresh, the target of a form, or a line of script.
_LEADS = re.compile(
    rb'''(?is)<meta\b[^>]{0,500}?\burl\s{0,9}=\s{0,9}['"]?([^"'>\s]{1,500})|<form\b[^>]{0,500}?\baction\s{0,9}=\s{0,9}["']?([^"'>\s]{1,500})'''
    rb'''|\blocation(?:\.href|\.replace|\.assign)?\s{0,9}[=(]\s{0,9}["']([^"'\s]{1,500})["']''')
#: Some networks put their page into a frame. Inside of that page a frame is most likely an advertisement.
_FRAMES = re.compile(rb'''(?is)<i?frame\b[^>]{0,500}?\bsrc\s{0,9}=\s{0,9}["']?([^"'>\s]{1,500})''')
_CHUNK = re.compile(rb'\r\n[0-9a-fA-F]{1,8}\r\n')
_DIGITS = re.compile(r'(?:[0-9]+|0x[0-9a-f]*)(?:\.(?:[0-9]+|0x[0-9a-f]*)){0,3}')
_NAME = re.compile(r'(?=.{1,253}\Z)[a-z0-9_](?:[a-z0-9_-]{0,62})(?:\.[a-z0-9_](?:[a-z0-9_-]{0,62}))*')
#: This computer, a link without a router, and answers that the core of a VPN makes up.
_NEVER = tuple(ipaddress.ip_network(item) for item in (
    '0.0.0.0/8', '127.0.0.0/8', '169.254.0.0/16', '198.18.0.0/15', '::/127', 'fe80::/10', 'fc00::/18', 'fdfe:dcba::/32'))
#: A browser asks its maker for this and that by itself. The page of the network does not need it.
_MAKERS = frozenset('google googleapis gstatic gvt1 gvt2 microsoft skype msn bing'.split())


def blocked_host(raw):
    """Whether this name or address never opens from the window: this computer, no address at all, or a made-up one.

    Short, octal and hexadecimal forms of an address are refused as well, because browsers understand them.
    """
    if type(raw) is not str or not raw or len(raw) > 255:
        return True
    host = raw.strip().lower().removeprefix('[').removesuffix(']').rstrip('.')
    if not host or host == 'localhost' or host.endswith('.localhost'):
        return True
    if ':' not in host and not _DIGITS.fullmatch(host):
        return not _NAME.fullmatch(host)
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return True
    address = getattr(address, 'ipv4_mapped', None) or address
    return any(address.version == net.version and address in net for net in _NEVER)


def _place(url):
    """(host, port) of an address of a page, or None."""
    with suppress(ValueError):
        parts = urlsplit(url)
        if parts.scheme.lower() in ('http', 'https') and parts.hostname:
            return parts.hostname.rstrip('.'), parts.port or (443 if parts.scheme.lower() == 'https' else 80)
    return None


def _owner(host):
    """The part of a name that one owner has: `example.com`, `example.co.uk`. None for an address in digits."""
    labels = host.split('.')
    if ':' in host or labels[-1].isdigit():
        return None
    count = 3 if len(labels[-1]) == 2 and len(labels) > 2 and len(labels[-2]) <= 3 else 2
    return '.'.join(labels[-count:]) if len(labels) >= count else None


def _head(raw):
    """(first line, [(name, value)]) of a request or an answer."""
    first, *rows = raw.decode('latin-1').split('\r\n')
    return first, [(name.strip().lower(), value.strip()) for name, colon, value in (row.partition(':') for row in rows) if colon]


def _plain(body):
    """The text of a page without the lengths of its parts."""
    return _CHUNK.sub(b'', body)


_REFUSED = '''<!doctype html><meta charset="utf-8"><title>Proxy Workbench</title><style>html{color-scheme:light dark}
body{font:17px/1.5 system-ui,sans-serif;max-width:30rem;margin:20vh auto;padding:0 1.5rem}</style>
<p lang="en">Only the sign-in page of this network opens here.</p>
<p lang="ru">Здесь открывается только страница входа в эту сеть.</p>'''.encode()


class Gate:
    """The way out of the window. `dial` and `blocked` are replaced by tests, which have the whole internet on one computer."""

    def __init__(self, check=CHECK, second=SECOND, *, dial=None, blocked=blocked_host):
        self._checks, self._blocked = (check, second), blocked
        self._connect = dial or self._dial
        self._own = {_place(url)[0] for url in self._checks}
        self.places = {}                        # Host -> its ports that open.
        for url in self._checks:
            host, port = _place(url)
            self.places.setdefault(host, set()).add(port)
        self.asked = OrderedDict()              # What the page wanted besides, for the person to decide.
        self.shown = self.port = self._server = None
        self._busy = set()

    async def start(self):
        self._server = await asyncio.start_server(self._serve, LOOPBACK, 0, limit=HEAD)
        self.port = self._server.sockets[0].getsockname()[1]
        return self.port

    async def close(self):
        """Also ends whatever still goes through."""
        server, self._server = self._server, None
        if server is not None:
            server.close()
        for task in (busy := [*self._busy]):
            task.cancel()
        await asyncio.gather(*busy, return_exceptions=True)

    # What opens

    def _trust(self, url, base=''):
        """The network has led here itself."""
        place = _place(urljoin(base, unescape(url)))
        if place is None or self._blocked(place[0]) or place[0] in self._own:
            return
        if place[0] in self.places or len(self.places) < MOST + len(self._own):
            self.places.setdefault(place[0], set()).update((place[1], 80, 443))
            self.asked.pop(place[0], None)
            self.shown = True

    def allow(self, host):
        """The person has read this name in the window of the application and wants it to open too."""
        if host not in self.asked:
            raise UnblockError('invalid_request')
        del self.asked[host]
        self.places.setdefault(host, set()).update((80, 443))

    def opens(self, host, port):
        if self._blocked(host):
            return False
        if port in self.places.get(host, ()):
            return True
        owner = _owner(host) if port in (80, 443) and host not in self._own else None
        return owner is not None and any(_owner(known) == owner for known in self.places.keys() - self._own)

    def _note(self, host):
        if self.shown and host not in self._own and not self._blocked(host) and (
                _owner(host) or '').partition('.')[0] not in _MAKERS:
            self.asked[host] = self.asked.pop(host, 0) + 1
            while len(self.asked) > 8:
                self.asked.popitem(last=False)

    def _learn(self, url, status, heads, body=b''):
        """Where this answer leads. Only what comes without encryption can be read, and that is the network itself."""
        if 300 <= status < 400:
            for name, value in heads:
                if name == 'location':
                    self._trust(value, url)
        text = _plain(body)
        for kind in (_LEADS, _FRAMES) if _place(url)[0] in self._own else (_LEADS,):
            for found in kind.finditer(text):
                self._trust(next(filter(None, found.groups())).decode('latin-1'), url)

    # Its own question

    async def look(self, seconds=PATIENCE):
        """`open` when the network lets everybody out, `page` when it answers with its own page, None without an answer."""
        for index, url in enumerate(self._checks):
            answer = None
            with suppress(OSError, EOFError, TimeoutError, ValueError, asyncio.LimitOverrunError):
                async with asyncio.timeout(seconds):
                    answer = await self._ask(url)
            if answer is None:
                continue                        # The second address is only for a place where the first one is closed.
            status, heads, body = answer
            if status == 200 and OPEN in body if not index else status == 204:
                return 'open'
            self.shown = True
            self._learn(url, status, heads, body)
            return 'page'
        return None

    async def _ask(self, url):
        parts, (host, port) = urlsplit(url), _place(url)
        reader, writer = await self._connect(host, port)
        try:
            name = host if port == 80 else f'{host}:{port}'
            writer.write(f'GET {parts.path or "/"} HTTP/1.1\r\nHost: {name}\r\nUser-Agent: Mozilla/5.0\r\n'
                         'Accept: text/html\r\nConnection: close\r\n\r\n'.encode())
            first, heads = _head(await reader.readuntil(b'\r\n\r\n'))
            body = b''
            with suppress(OSError, TimeoutError):
                async with asyncio.timeout(3):  # A server may forget to close.
                    while len(body) < HEAD and (part := await reader.read(HEAD)):
                        body += part
            return int(first.split(' ')[1]), heads, body
        except IndexError:
            raise ValueError from None
        finally:
            writer.close()

    async def _dial(self, host, port):
        """An ordinary connection, as a browser without any VPN would make it. Each address is checked, not only the name."""
        loop, error = asyncio.get_running_loop(), OSError('blocked')
        for family, kind, proto, _, address in await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM):
            if self._blocked(address[0].partition('%')[0]):
                continue
            try:
                async with asyncio.timeout(10):
                    return await asyncio.open_connection(address[0], port, family=family, proto=proto, limit=HEAD)
            except (OSError, TimeoutError) as exc:
                error = exc
        raise error

    # The window

    async def _serve(self, reader, writer):
        task = asyncio.current_task()
        self._busy.add(task)
        try:
            async with asyncio.timeout(30):
                raw = await reader.readuntil(b'\r\n\r\n')
            await self._pass(raw, reader, writer)
        except (OSError, EOFError, TimeoutError, ValueError, asyncio.LimitOverrunError):
            pass
        finally:
            self._busy.discard(task)
            writer.close()

    async def _refuse(self, writer, status=b'403 Forbidden', body=b''):
        writer.write(b'HTTP/1.1 ' + status + b'\r\nContent-Type: text/html; charset=utf-8\r\nCache-Control: no-store\r\n'
                     b'Connection: close\r\nContent-Length: ' + str(len(body)).encode() + b'\r\n\r\n' + body)
        await writer.drain()

    async def _pass(self, raw, reader, writer):
        first, heads = _head(raw)
        method, _, rest = first.partition(' ')
        url, _, version = rest.rpartition(' ')
        tunnel = method == 'CONNECT'
        place = _place('https://' + url if tunnel else url) if version.startswith('HTTP/1.') else None
        if place is None or not tunnel and not url.lower().startswith('http://'):
            return await self._refuse(writer)
        host, port = place
        if not self.opens(host, port):
            self._note(host)
            return await self._refuse(writer, body=b'' if tunnel else _REFUSED)
        try:
            there, away = await self._connect(host, port)
        except (OSError, TimeoutError):
            return await self._refuse(writer, b'502 Bad Gateway')
        try:
            if tunnel:
                writer.write(b'HTTP/1.1 200 Connection established\r\n\r\n')
                return await self._both(reader, writer, there, away)
            parts = urlsplit(url)
            path = (parts.path or '/') + ('?' + parts.query if parts.query else '')
            kept = [f'{name}: {value}' for name, value in heads if name not in _HEADS]
            away.write('\r\n'.join([f'{method} {path} HTTP/1.1', *kept, 'connection: close', '', '']).encode('latin-1'))
            await self._both(reader, writer, there, away, url=url)
        finally:
            away.close()

    async def _both(self, reader, writer, there, away, url=None):
        """Until the other side has said everything. The window asks for each page over a connection of its own."""
        up = asyncio.ensure_future(self._copy(reader, away))
        try:
            if url is not None:
                async with asyncio.timeout(60):
                    first, heads = _head(await there.readuntil(b'\r\n\r\n'))
                status = int(first.split(' ')[1]) if first.startswith('HTTP/1.') else 0
                self._learn(url, status, heads)
                kept = [f'{name}: {value}' for name, value in heads if name not in _HEADS]
                writer.write('\r\n'.join([first, *kept, 'connection: close', '', '']).encode('latin-1'))
                kind = next((value for name, value in heads if name == 'content-type'), 'text/html').lower()
                await self._copy(there, writer, (url, status, heads) if 'html' in kind else None)
            else:
                down = asyncio.ensure_future(self._copy(there, writer))
                try:
                    await asyncio.wait((up, down), return_when=asyncio.FIRST_COMPLETED)
                finally:
                    down.cancel()
        finally:
            up.cancel()
            await asyncio.gather(up, return_exceptions=True)

    async def _copy(self, source, target, page=None):
        before, read = b'', 0
        with suppress(OSError):
            while part := await source.read(16384):
                if page is not None and read < PAGE:        # Before the window has it, or it would be quicker than we are.
                    self._learn(*page, before + part)
                    before, read = (before + part)[-LINE:], read + len(part)
                target.write(part)
                await target.drain()


class SignIn:
    """One attempt at a time. `state` is what the page shows:

    `idle`, `running`, `signed_in`, `timeout`, `stopped`, `closed` by the person, `open` when there is nothing to sign in to,
    `no_answer`, `no_browser`, and `whole` while all programs are led through the VPN, this window too.
    """

    def __init__(self, service):
        self._where, self._task, self._browser = ref(service), None, None
        self.state, self.gate, self.own, self.goes_on, self._end = 'idle', None, False, False, 0.0

    @property
    def _service(self):
        return self._where()

    def view(self):
        running = self.state == 'running'
        return dict(state=self.state, active=running, own=self.own, goes_on=self.goes_on,
                    left=max(0, int(self._end - time.monotonic())) if running else 0,
                    asked=[*self.gate.asked] if running and not self.own else [])

    async def start(self, seconds=SECONDS, pause=LOOK, gate=Gate, launch=None):
        await self.stop()
        if self._service.connection.captured():
            self.state = 'whole'
            return self.view()
        ready = asyncio.get_running_loop().create_future()
        self._task = asyncio.ensure_future(self._go(ready, seconds, pause, gate, launch or self._launch))
        await asyncio.wait((ready, self._task), return_when=asyncio.FIRST_COMPLETED)
        return self.view()

    async def stop(self):
        task, self._task = self._task, None
        if task is not None and not task.done():
            task.cancel()
            await asyncio.wait((task,))
        elif self.state != 'idle':
            self.state = 'stopped'
        return self.view()

    async def _go(self, ready, seconds, pause, make, launch):
        state, self.goes_on, self.own = 'stopped', False, False
        self.gate = gate = make()
        try:
            await gate.start()
            found = await gate.look()
            if found != 'page':
                state = found or 'no_answer'
                return
            self.own = not await launch(gate)
            if self.own and not await self._ordinary():
                state = 'no_browser'
                return
            self.state, self._end = 'running', time.monotonic() + seconds
            if not ready.done():
                ready.set_result(None)
            while True:
                await asyncio.sleep(min(pause, max(0, self._end - time.monotonic())))
                if await gate.look() == 'open':
                    state = 'signed_in'
                    return
                if self._browser is not None and self._browser[0].poll() is not None:
                    state = 'closed'
                    return
                if time.monotonic() >= self._end:
                    state = 'timeout'
                    return
        finally:
            await asyncio.shield(asyncio.ensure_future(self._put_away(gate)))
            if state == 'signed_in':
                self.goes_on = self._go_on()
            self.state = state

    async def _launch(self, gate):
        """The window. False when this computer has no browser that obeys a proxy of its own."""
        from proxy_workbench.gateway import launch_browser
        for path in (await blocking(launch_browser.installed)).values():
            opening = asyncio.ensure_future(blocking(launch_browser.launch_isolated, path, f'http://{LOOPBACK}:{gate.port}', CHECK))
            try:
                self._browser = await asyncio.shield(opening)
                return True
            except asyncio.CancelledError:      # It opens all the same, so it has to be closed.
                with suppress(OSError):
                    self._browser = await opening
                raise
            except OSError:
                pass
        return False

    async def _ordinary(self):
        """The usual browser shows the page as well, unless it is kept behind the connection."""
        service = self._service
        if service.promise.closed_wish() or service.guard.holds or service.connection.session is not None:
            return False
        import webbrowser
        return bool(await blocking(webbrowser.open, CHECK))

    async def _put_away(self, gate):
        await gate.close()
        if (browser := self._browser) is not None:
            from proxy_workbench.gateway import launch_browser
            await blocking(launch_browser.close_isolated, *browser)
            self._browser = None                # Only now. Until then the end of the application looks after it.

    def _go_on(self):
        """The search that has met this page waits for its next turn. That is now. Whether anything goes on by itself."""
        auto, connection = self._service.auto, self._service.connection
        if (vain := auto._vain) is not None:
            vain.ask = vain.probe = time.monotonic()
            self._service.wake()
        return vain is not None or auto.running or connection.session is not None


_attempts = WeakKeyDictionary()


def attempt(service):
    if service not in _attempts:
        _attempts[service] = SignIn(service)
    return _attempts[service]


@atexit.register
def _leave_nothing():
    """The application ends while a window is open."""
    for found in [*_attempts.values()]:
        browser, found._browser = found._browser, None
        if browser is not None:
            from proxy_workbench.gateway import launch_browser
            with suppress(Exception):
                launch_browser.close_isolated(*browser)


@action('sign_in.status')
def sign_in_status(service):
    return attempt(service).view()


@job('sign_in.start', key='sign_in', wait=True, agree=(bool, False))
async def sign_in_start(service, job, agree):
    """Show the page of this network. Whoever runs the network sees this computer, as with every sign-in."""
    ask_first(service, agree)
    return await attempt(service).start()


@action('sign_in.allow', host=str)
def sign_in_allow(service, host):
    """Let one more site out that the page asks for."""
    found = attempt(service)
    if found.state != 'running' or found.own:
        raise UnblockError('not_running')

    async def allow():
        found.gate.allow(host)
    service.loop.run(allow())
    return found.view()


@action('sign_in.stop')
def sign_in_stop(service):
    return service.loop.run(attempt(service).stop(), 20)

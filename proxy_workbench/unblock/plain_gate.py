"""The end of the way for traffic without encryption that a stranger's server could read and change.

The core sends the ports of `profile.PLAIN_PORTS` to this small SOCKS5 server on this computer and to nobody else.
A browser gets a page that says what happened and leads to the encrypted copy of the site. Everything else is closed
at once. Nothing is ever passed on, and what was stopped is only kept in memory until the connection ends.
"""
from __future__ import annotations

import asyncio
from collections import OrderedDict
from contextlib import suppress
from html import escape
import ipaddress
import re
import struct
import time

from .profile import LOOPBACK, PAGE_PORTS


KINDS = {21: 'files', 25: 'mail', 110: 'mail', 143: 'mail', 587: 'mail', **dict.fromkeys(PAGE_PORTS, 'page')}
#: Systems and browsers ask these pages whether there is internet. A page of ours would look like a login to a Wi-Fi.
QUESTIONS = frozenset('''captive.apple.com www.msftconnecttest.com www.msftncsi.com ipv6.msftconnecttest.com
detectportal.firefox.com connectivitycheck.gstatic.com connectivitycheck.android.com clients3.google.com
connectivity-check.ubuntu.com nmcheck.gnome.org network-test.debian.org networkcheck.kde.org ping.archlinux.org'''.split())
_NAME = re.compile(r'[A-Za-z0-9_-]{1,63}(?:\.[A-Za-z0-9_-]{1,63})*')
_PATH = re.compile(r'/[!-~]{0,2000}')
_TEXTS = dict(
    ru=('Страница остановлена', 'Она открывается без шифрования. Владелец чужого сервера мог бы её прочитать и изменить.',
        'Открыть с шифрованием', 'Если не откроется, сайт не умеет иначе. Открыть его как есть можно в Proxy Workbench: '
        '«Защита от чужих серверов».'),
    en=('Page stopped', 'It opens without encryption. The owner of a stranger’s server could read and change it.',
        'Open with encryption', 'If that fails, the site has no other way. You can open it as it is in Proxy Workbench: '
        '“Protection from strangers’ servers”.'))
_PAGE = '''<!doctype html><html lang="{lang}"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>{title}</title><style>html{{color-scheme:dark}}body{{margin:0;min-height:100vh;display:grid;place-items:center;
background:#050807;color:#eef4f1;font:17px/1.5 system-ui,sans-serif}}main{{max-width:30rem;padding:2rem}}
h1{{font-size:1.7rem;margin:0 0 .75rem}}b{{overflow-wrap:anywhere}}p{{margin:0 0 1rem;color:#b9c7c0}}
a{{display:inline-block;margin:.5rem 0 1.25rem;padding:.8rem 1.4rem;border-radius:2rem;background:#1fcf8a;color:#03130c;
font-weight:600;text-decoration:none}}a:focus-visible{{outline:3px solid #fff;outline-offset:3px}}small{{color:#93a39b}}
</style><main><h1>{title}</h1><p><b>{host}</b></p><p>{why}</p>{link}<p><small>{more}</small></p></main></html>'''


def answer(head, host):
    """The page for a browser that opens a site, or None for a program that would only misread it."""
    lines = head.decode('latin-1').split('\r\n')
    fields = {name.strip().lower(): value.strip() for name, _, value in (line.partition(':') for line in lines[1:])}
    if fields.get('upgrade-insecure-requests') != '1' or host in QUESTIONS:
        return None                             # Every browser says this when a person opens a page, and nobody else.
    parts, lang = lines[0].split(' '), 'ru' if fields.get('accept-language', '').lower().startswith('ru') else 'en'
    path = parts[1] if len(parts) == 3 and _PATH.fullmatch(parts[1]) else '/'
    title, why, button, more = _TEXTS[lang]
    place = f'[{host}]' if ':' in host else host
    body = _PAGE.format(lang=lang, title=title, host=escape(host), why=why, more=more,
                        link=f'<a rel="noreferrer" href="https://{escape(place + path, quote=True)}">{button}</a>').encode()
    return (b'HTTP/1.1 403 Forbidden\r\nContent-Type: text/html; charset=utf-8\r\nCache-Control: no-store\r\n'
            b"Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'\r\nReferrer-Policy: no-referrer\r\n"
            b'Connection: close\r\nContent-Length: ' + str(len(body)).encode() + b'\r\n\r\n' + body)


class Gate:
    """Started before a connection. The person's own rows are in `pages` and `kinds`."""

    def __init__(self):
        self.port = self._server = None
        self.forget()
        self._expected = {}                     # Our own questions whether the rule works: name -> event

    def forget(self):
        self.pages, self.kinds, self.total = OrderedDict(), {}, 0       # site -> time, kind -> [count, time]

    async def start(self):
        if self._server is None:
            server = await asyncio.start_server(self._serve, LOOPBACK, 0, limit=16384)
            self._server, self.port = server, server.sockets[0].getsockname()[1]
        return self.port

    async def close(self):
        server, self._server, self.port = self._server, None, None
        if server is not None:
            server.close()

    async def expect(self, name, ask, patience=5.0):
        """Whether the request that `ask` makes for this name ends here."""
        came = self._expected[name] = asyncio.Event()
        try:
            async with asyncio.timeout(patience):
                await ask()
                await came.wait()
            return True
        except (OSError, EOFError, TimeoutError):
            return came.is_set()
        finally:
            del self._expected[name]

    def _note(self, host, port, opened):
        if host in QUESTIONS:
            return
        kind, now = KINDS.get(port, 'other'), int(time.time())
        if kind == 'page' and not opened:
            kind = 'program'
        row = self.kinds.setdefault(kind, [0, 0])
        row[0], row[1], self.total = row[0] + 1, now, self.total + 1
        if opened:
            self.pages.pop(host, None)
            self.pages[host] = now
            while len(self.pages) > 20:
                self.pages.popitem(last=False)

    async def _serve(self, reader, writer):
        try:
            async with asyncio.timeout(10):
                await self._talk(reader, writer)
        except (OSError, EOFError, TimeoutError, asyncio.LimitOverrunError, ValueError):
            pass
        finally:
            writer.close()

    async def _talk(self, reader, writer):
        version, count = await reader.readexactly(2)
        await reader.readexactly(count)
        if version != 5:
            return
        writer.write(b'\5\0')
        _, command, _, kind = await reader.readexactly(4)
        if kind == 3:
            host = (await reader.readexactly((await reader.readexactly(1))[0])).decode('ascii').rstrip('.').lower()
            if not _NAME.fullmatch(host):
                return
        else:
            host = str(ipaddress.ip_address(await reader.readexactly({1: 4, 4: 16}[kind]))) if kind in (1, 4) else ''
        port, = struct.unpack('>H', await reader.readexactly(2))
        if command != 1 or not host:
            return
        writer.write(b'\5\0\0\1' + bytes(6))
        await writer.drain()
        if (expected := self._expected.get(host)) is not None:
            return expected.set()
        page = None
        if port in PAGE_PORTS:
            with suppress(EOFError, TimeoutError, asyncio.LimitOverrunError):
                async with asyncio.timeout(5):
                    page = answer(await reader.readuntil(b'\r\n\r\n'), host)
        self._note(host, port, page is not None)
        if page is not None:
            writer.write(page)
            await writer.drain()
            with suppress(OSError):             # A form may still be on its way. Unread bytes would reset the page.
                writer.write_eof()
            with suppress(TimeoutError):
                async with asyncio.timeout(1):
                    while await reader.read(65536):
                        pass

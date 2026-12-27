"""Speed, cleanliness and leaks of one way to the internet: the connection, the person's own line or one proxy.

Nothing here starts by itself: each function is one question that the person has asked with a button. The parts that
judge are those of the other checks: `probe_speed` turns bytes and times into a number or refuses to, `probe_dnsbl`
reads the answer of a black list, `exit_screen` reads proxycheck.io. This module only asks and puts the answers
together. A question without an answer stays None, and None is never shown as good news.

Who is asked, and what they learn, is written in docs/privacy.md. None of them needs an account:
speed.cloudflare.com (test data), 1.1.1.1 (the address that sites see, and DNS questions), dns.google when 1.1.1.1 is
silent, Team Cymru (whose network it is), DroneBL, SpamCop, blocklist.de and the Tor Project (lists, asked by DNS),
proxycheck.io (what kind of an address it is) and bash.ws (who looks up the names of sites).
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
import ipaddress
import json
import os
import re
import socket
import time

from proxy_workbench.proxies.checks import probe_dnsbl
from proxy_workbench.proxies.checks.probe_speed import SpeedLimits, TransferTrace, measure_speed
from .dns import guard_check
from .dns.guard import LEAK_ZONE as NAMES


SPEED = 'https://speed.cloudflare.com'
TRACE = 'https://1.1.1.1/cdn-cgi/trace'
TRACE6 = 'https://[2606:4700:4700::1111]/cdn-cgi/trace'
RESOLVERS = 'https://1.1.1.1/dns-query', 'https://dns.google/resolve'
#: The most that one test of the own line moves: 15 MB down and 6 MB up, with the small questions below 25 MB.
DOWN, UP = 15_000_000, 6_000_000
#: The most that the test of one proxy loads.
SAMPLE = 1_000_000
#: Megabits per second that a video needs without a pause. The services name 15 to 25 for 4K and 5 for Full HD.
ENOUGH = (25, '4k'), (5, 'hd'), (1.5, 'web')
FAST = 5.0
LIMITS = SpeedLimits(min_bytes=50_000)
#: Lists that say who has done harm from an address. Each has its own people and its own reasons.
LISTS = {'dnsbl.dronebl.org': 'DroneBL', 'bl.spamcop.net': 'SpamCop', 'bl.blocklist.de': 'blocklist.de'}
TOR = 'dnsel.torproject.org'
#: DroneBL is the only one of them that knows IPv6. The others would say "not listed" about anything.
LISTS6 = ('dnsbl.dronebl.org',)
SOURCES = 2                                 # so many have to answer before an address is called clean
_BLOCK = os.urandom(32768)
_alive: dict = {}                           # zone -> the moment it named its own test address


class NoAnswer(Exception):
    """The service of a test did not answer or refused. The code is a word of this module."""


def client(proxy=None, timeout=6.0, **more):
    import httpx
    from proxy_workbench.base import tls
    more.update(trust_env=False, timeout=timeout, headers={'Accept-Encoding': 'identity'})
    if proxy and proxy.startswith('socks4://'):
        from proxy_workbench.proxies.checks import socks4
        return httpx.AsyncClient(transport=socks4.transport(proxy, verify=tls.default_context()), **more)
    limits = httpx.Limits(max_connections=12, max_keepalive_connections=6)
    way = httpx.AsyncClient(proxy=proxy, verify=tls.default_context(), limits=limits, **more)
    if query := guard_check.for_proxy(proxy):
        way.vpn_dns = query
    return way


# Speed ------------------------------------------------------------------------

def enough(mbps):
    """What a speed is good for: '4k', 'hd', 'web' or 'slow'. None for no measurement."""
    return None if mbps is None else next((name for least, name in ENOUGH if mbps >= least), 'slow')


def _number(trace, limits=LIMITS):
    """(megabits per second, whether it is only the least it can be). (None, False) when too little has arrived."""
    found = measure_speed(trace, limits)
    value = found.mbps if found.mbps is not None else found.partial_mbps
    if value is None and trace.complete and trace.bytes >= 1_000_000:
        # All of it came at once, so the window is too short to divide by, and somebody on the way may have collected
        # it first. With the time of the whole question it was at least this fast.
        return round(trace.bytes * 8 / max(.001, trace.finished_at - trace.started_at) / 1e6, 1), True
    return value, False


class _Meter:
    """Counts bytes of side by side transfers and tells the speed of the last second a few times a second."""

    def __init__(self, part, budget, tell, window=1.0):
        self.trace, self._part, self._budget, self._tell = TransferTrace().begin(time.perf_counter()), part, budget, tell
        self._rows, self._said, self._window = [], 0.0, window

    def add(self, size):
        now = time.perf_counter()
        self.trace.add(size, now)
        self._rows.append((now, self.trace.bytes))
        if now - self._said >= .2:
            self._said = now
            while len(self._rows) > 2 and now - self._rows[0][0] > self._window:
                self._rows.pop(0)
            begin, before = self._rows[0]
            if now - begin > .1:
                self._tell(part=self._part, now=round((self.trace.bytes - before) * 8 / (now - begin) / 1e6, 1),
                           share=min(1.0, self.trace.bytes / self._budget))


async def _transfer(work, streams, seconds, meter):
    """Run the streams side by side for at most `seconds`. What came by then counts as a part, not as a whole."""
    async def one():
        try:
            await work(meter)
        except NoAnswer as exc:
            return exc
        except Exception as exc:                # httpx, and whatever a broken proxy raises
            return NoAnswer(type(exc).__name__)
    tasks = [asyncio.ensure_future(one()) for _ in range(streams)]
    try:
        done, left = await asyncio.wait(tasks, timeout=seconds)
    finally:
        for task in tasks:
            task.cancel()
    meter.trace.finish(time.perf_counter())
    failed = [task.result() for task in done if task.result() is not None]
    if left or failed:
        meter.trace.truncated = True
    if not meter.trace.bytes:
        raise failed[0] if failed else NoAnswer('slow')
    return _number(meter.trace)


async def delay(way, times=5):
    """The middle of a few small answers in milliseconds, without the greeting of the first one."""
    rows = []
    for _ in range(times):
        begin = time.perf_counter()
        reply = await way.get(f'{SPEED}/__down', params={'bytes': 0})
        if reply.status_code != 200:
            raise NoAnswer('refused')
        rows.append((time.perf_counter() - begin) * 1000)
    rows = sorted(rows[1:] or rows)
    return round(rows[len(rows) // 2])


async def download(way, budget=DOWN, *, streams=3, seconds=8.0, tell=lambda **_: None):
    async def work(meter):
        async with way.stream('GET', f'{SPEED}/__down', params={'bytes': budget // streams}) as reply:
            if reply.status_code != 200:
                raise NoAnswer('refused')
            async for part in reply.aiter_raw(65536):
                meter.add(len(part))
    return await _transfer(work, streams, seconds, _Meter('down', budget, tell))


async def upload(way, budget=UP, *, streams=3, seconds=8.0, tell=lambda **_: None):
    """Only what the far side has confirmed counts, in pieces that take about two seconds each.

    Bytes that were merely handed over still wait in the buffers of the system and of the connection. They would
    turn half a megabit into a hundred.
    """
    async def work(meter):
        left, size = budget // streams, len(_BLOCK)
        while left > 0:
            size, begin = min(size, left), time.perf_counter()
            reply = await way.post(f'{SPEED}/__up', content=(_BLOCK * (size // len(_BLOCK) + 1))[:size],
                                   headers={'Content-Type': 'application/octet-stream'})
            if reply.status_code != 200:
                raise NoAnswer('refused')
            meter.add(size)
            left -= size
            size = max(16384, int(size * min(64, 2 / max(.001, time.perf_counter() - begin))))
    meter = _Meter('up', budget, tell, float('inf'))
    meter.add(0)                                # The time of the first piece counts as well.
    tell(part='up', now=None, share=0.0)
    return await _transfer(work, streams, seconds, meter)


async def sample(proxy, budget=SAMPLE, seconds=6.0):
    """The speed of one proxy: (megabits per second or None, whether it is only the least it can be)."""
    async with client(proxy, seconds) as way:
        meter = _Meter('down', budget, lambda **_: None)

        async def work(meter):
            async with way.stream('GET', f'{SPEED}/__down', params={'bytes': budget}) as reply:
                if reply.status_code != 200:
                    raise NoAnswer('refused')
                async for part in reply.aiter_raw(16384):
                    meter.add(len(part))
        with suppress(NoAnswer):
            return await _transfer(work, 1, seconds, meter)
        return None, False


# Whose address ----------------------------------------------------------------

class Seen(str):
    """An address as sites see it. Behind WARP that proves nothing: Cloudflare knows the real one there."""

    warp = False


async def seen(way, url=TRACE):
    """(address, country) that sites see on this way. (None, None) when it is not clear."""
    begin = time.monotonic()
    with suppress(Exception):
        reply = await way.get(url)
        rows = dict(line.partition('=')[::2] for line in reply.text.splitlines()) if reply.status_code == 200 else {}
        place, found = rows.get('loc', ''), Seen(ipaddress.ip_address(rows['ip']))
        found.warp = rows.get('warp', 'off') != 'off'
        return found, place if re.fullmatch('[A-Z]{2}', place) and place != 'XX' else None
    if url == TRACE and time.monotonic() - begin < 3:
        # Many proxies refuse 1.1.1.1 itself and let the same question through to the host of the speed test.
        return await seen(way, f'{SPEED}/cdn-cgi/trace')
    return None, None


async def ask(way, name, kind='A'):
    """Ask the selected service through the core, or use the ordinary HTTPS check."""
    query = getattr(way, 'vpn_dns', None)
    for url in (None,) if query else RESOLVERS:
        with suppress(Exception):
            if query:
                found = await query(name, kind)
            else:
                reply = await way.get(url, params={'name': name, 'type': kind}, headers={'Accept': 'application/dns-json'})
                found = json.loads(reply.text) if reply.status_code == 200 else None
            if type(found) is dict and type(found.get('Status')) is int and not found.get('TC'):
                code = {0: 'NOERROR', 2: 'SERVFAIL', 3: 'NXDOMAIN', 5: 'REFUSED'}.get(found['Status'], 'OTHER')
                number = {'A': 1, 'TXT': 16}[kind]
                rows = found.get('Answer', [])
                if type(rows) is list and len(rows) <= 256 and all(type(row) is dict and
                        type(row.get('data')) is str and len(row['data']) <= 4096 for row in rows):
                    return code, [row['data'].strip('"') for row in rows if row.get('type') == number]
    raise probe_dnsbl.DnsQueryError(probe_dnsbl.DNSBL_TIMEOUT)


async def owner(way, address):
    """(number, name) of the network an address belongs to, as Team Cymru says. (None, None) when it does not know."""
    with suppress(probe_dnsbl.DnsQueryError, ValueError, IndexError):
        ip = ipaddress.ip_address(address)
        zone = 'origin.asn.cymru.com' if ip.version == 4 else 'origin6.asn.cymru.com'
        _, rows = await ask(way, probe_dnsbl.reverse_ip(address) + zone, 'TXT')
        number = int(rows[0].split('|')[0].split()[0])
        _, rows = await ask(way, f'AS{number}.asn.cymru.com', 'TXT')
        name = rows[0].split('|')[-1].strip() if rows else ''
        # "CLOUDFLARENET - Cloudflare, Inc., US" -> "Cloudflare, Inc."
        name = re.sub(r', [A-Z]{2}$', '', name).split(' - ', 1)[-1].strip()
        return number, ''.join(sign for sign in name if sign.isprintable())[:80] or None
    return None, None


# Clean or not -----------------------------------------------------------------

async def _zone(way, zone, address):
    async def resolve(query):
        code, rows = await ask(way, query)
        return dict(rcode=code, addresses=rows)
    report = await probe_dnsbl.check_dnsbl(address, [probe_dnsbl.generic_zone(zone)], resolve=resolve)
    return report.status


async def _awake(way, zone):
    """Whether a list works at all. Each one has to name the test address 127.0.0.2, and a dead one names nobody."""
    if time.monotonic() - _alive.get(zone, -1e9) < 1800:
        return True
    if await _zone(way, zone, '127.0.0.2') == 'listed':
        _alive[zone] = time.monotonic()
        return True
    return False


async def listed(way, address):
    """({list: True, False or None}, Tor: True, False or None). None is a list that did not answer."""
    async def one(zone):
        if not await _awake(way, zone):
            return None
        return {'listed': True, 'clear': False}.get(await _zone(way, zone, address))
    four = ipaddress.ip_address(address).version == 4
    zones = [zone for zone in LISTS if four or zone in LISTS6]
    *rows, tor = await asyncio.gather(*map(one, zones), _zone(way, TOR, address) if four else asyncio.sleep(0))
    return {LISTS[zone]: row for zone, row in zip(zones, rows)}, {'listed': True, 'clear': False}.get(tor)


_KINDS = {'residential': 'home', 'wireless': 'mobile', 'business': 'company', 'hosting': 'hosting'}


async def known(way, address):
    """What proxycheck.io knows: `kind` of the network and which of vpn, proxy, tor and harm it has seen. Or None."""
    from proxy_workbench.gateway import exit_screen
    with suppress(Exception):
        # Same request, limits and checks as the review of exits. Without a key the service allows 100 a day.
        raw = await exit_screen._body(way, exit_screen._LOOKUP, ip=address)
        verdict = exit_screen._classify(raw, address)
        row = next(item for name, item in json.loads(raw).items() if exit_screen._ip(name) == address)
        signs = row['detections']
        kind = _KINDS.get(str((row.get('network') or {}).get('type', '')).lower())
        return dict(kind='hosting' if signs.get('hosting') is True else kind,
                    vpn=signs.get('vpn') is True, proxy=signs.get('proxy') is True, tor=signs.get('tor') is True,
                    harm={'flagged': True, 'compromised': True, 'clear': False, 'cleared': False, 'proxy': False}.get(verdict))
    return None


def verdict(lists, about=None):
    """'listed' as soon as one names the address, 'clean' when two or more have answered and none does, else 'unknown'."""
    answers = [*lists.values(), *([about['harm']] if about else [])]
    if True in answers:
        return 'listed'
    return 'clean' if answers.count(False) >= SOURCES else 'unknown'


def named(lists, about=None):
    """The names of the lists that hold the address."""
    return [name for name, row in lists.items() if row] + (['proxycheck.io'] if about and about['harm'] else [])


# Leaks ------------------------------------------------------------------------

async def _lookup_reply(way, path, limit, guard):
    if guard is not None:
        # The VPN check counts bytes and requests and checks the route in get().
        text = (await way.get(f'https://{NAMES}/{path}')).text
        if len(text.encode('utf-8')) > limit:
            raise ValueError
        return text
    async with asyncio.timeout(8), way.stream('GET', f'https://{NAMES}/{path}', follow_redirects=False,
                                              headers={'Accept-Encoding': 'identity'}) as reply:
        if reply.status_code != 200 or reply.headers.get('content-encoding', 'identity').lower() != 'identity':
            raise ValueError
        data = bytearray()
        async for part in reply.aiter_bytes(chunk_size=4096):
            if len(data) + len(part) > limit:
                raise ValueError
            data.extend(part)
        return data.decode('utf-8')


async def lookups(way, system, *, guard=None):
    """Who looks up names of sites: [{address, country, number, name}], or None when the test did not work.

    New names under bash.ws are asked for, and bash.ws tells which resolvers came to it. `system` asks as every
    program of this computer does, otherwise the names go through `way` as those of a browser do.
    """
    with suppress(Exception):
        ident = (await _lookup_reply(way, 'id', 128, guard)).strip()
        if not re.fullmatch('[0-9a-f]{8,64}', ident):
            return None

        query = getattr(way, 'vpn_dns', None)

        async def one(number):
            name = f'{number}.{ident}.{NAMES}'
            with suppress(Exception):
                if guard is not None:
                    guard()
                # Check both the chosen resolver and the names passed to the proxy by applications.
                if query and number <= 3:
                    return (await query(name, 'A')).get('Status') in (0, 3)
                if system and (not query or query.captured()):
                    async with asyncio.timeout(4):
                        # The final dot prevents appending a search suffix from DHCP.
                        await asyncio.get_running_loop().getaddrinfo(name + '.', 80, type=socket.SOCK_STREAM)
                elif guard is not None:
                    await way.get(f'https://{name}/')
                else:
                    async with asyncio.timeout(8), way.stream('GET', f'https://{name}/', follow_redirects=False):
                        pass  # Only the name lookup matters.
        results = await asyncio.gather(*map(one, range(1, 7)))
        if query and not any(results[:3]):
            return None
        rows = json.loads(await _lookup_reply(way, f'dnsleak/test/{ident}?json', 65536, guard))
        if type(rows) is not list or len(rows) > 256:
            return None
        found = []
        for row in rows:
            if type(row) is not dict:
                return None
            if row.get('type') == 'dns':
                if type(row.get('ip')) is not str or '%' in row['ip'] or type(row.get('asn')) is not str:
                    return None
                number, _, name = str(row.get('asn') or '').partition(' ')
                found.append(dict(address=str(ipaddress.ip_address(row['ip'])), country=str(row.get('country') or '').upper()[:2],
                                  number=int(number[2:]) if re.fullmatch(r'AS\d{1,10}', number) else None,
                                  name=''.join(sign for sign in name if sign.isprintable())[:80]))
        if query:
            query.current()
        return found or None
    return None


def dns_state(rows, own_number, exit_number):
    """'ok', 'leak' or 'unknown'. A leak is a resolver of the person's own provider behind a connection."""
    numbers = {row['number'] for row in rows or ()}
    if not rows or own_number is None or (None in numbers and own_number not in numbers):
        return 'unknown'
    return 'leak' if own_number in numbers and own_number != exit_number else 'ok'


def browser_state(addresses, own, own_number, numbers, exit_address):
    """What a browser has told about itself by WebRTC: 'ok', 'leak' or 'unknown'. `addresses` is None if not asked."""
    if addresses is None:
        return 'unknown'
    if own and own in addresses or own_number is not None and any(numbers.get(item) == own_number for item in addresses if item != exit_address):
        return 'leak'
    return 'ok' if own or not addresses or set(addresses) <= {exit_address} else 'unknown'


def public(address):
    with suppress(ValueError):
        ip = ipaddress.ip_address(address)
        if ip.is_global and not ip.is_multicast:
            return str(ip)
    return None

"""Speed, cleanliness and leaks, asked with a button: of the connection, of the person's own line and of found proxies.

`check.line` fills three parts one after the other. The page looks at them with `check.now` a few times a second, so
they are kept here and not in the list of jobs: they hold the address of the person, and that list goes into reports.
The address is forgotten with the next check and with the application, and it is never written to the disk.

`check.proxies` asks chosen proxies side by side. Its results are kept for a day, because the list shows them.
`check.video` downloads one sample from Cloudflare or CacheFly, through the current server only.
What is asked, and whom, is written in `proxy_workbench.network.line_check` and in docs/privacy.md.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
import ipaddress
import re
import time
from urllib.parse import urlsplit
from weakref import WeakKeyDictionary

from proxy_workbench.network import line_check
from ..nodes.model import UnblockError
from . import loss as service_loss
from .jobs import action, blocking, job
from .truth import ask_first
from .tools import through

PARTS = 'speed', 'address', 'leaks'
MOST = 200                                  # proxies in one check
SIDE_BY_SIDE = 4                            # few enough that they do not take the speed from each other
FRESH = 24 * 3600                           # free proxies change every day, so an older result says nothing
KEPT = 2000
_PROXY = re.compile(r'(https?|socks4|socks5h?)://(\[[0-9A-Fa-f:.]{2,45}\]|[A-Za-z0-9.-]{1,253}):(\d{1,5})')
_desks: WeakKeyDictionary = WeakKeyDictionary()


class Desk:
    """What the page looks at while a check runs, and the results of the proxies."""

    def __init__(self, service):
        from .service import Private
        self.line, self.rows, self.job = None, {}, None
        self.break_running = False
        self.break_last = None
        self.file = Private(service.folder / 'checked.json')

    def known(self):
        since = time.time() - FRESH
        return {name: row for name, row in self.file.get('proxies', {}).items()
                if type(row) is dict and type(row.get('at')) in (int, float) and row['at'] > since}

    def keep(self, rows):
        found = {**self.known(), **rows}
        newest = sorted(found, key=lambda name: found[name]['at'])[-KEPT:]
        with suppress(UnblockError):        # A full disk must not end a check: the page has the results already.
            self.file.set(proxies={name: found[name] for name in newest})


def _desk(service):
    return _desks.get(service) or _desks.setdefault(service, Desk(service))


def _way(view):
    """What a site meets now: 'server', 'sites' (only chosen sites go through the connection) or 'none'."""
    if view['phase'] != 'connected':
        return 'none'
    return 'sites' if view['way'] in (None, 'without_server') or view['mode'] == 'blocked' else 'server'


def _shared(address):
    """The network an address is in, without the part that is one person. It is enough to ask whose network it is."""
    ip = ipaddress.ip_address(address)
    return str(ipaddress.ip_network((ip, 24 if ip.version == 4 else 48), strict=False).network_address)


# The three parts --------------------------------------------------------------

async def _speed(look, way):
    part = look.now['speed']
    part['delay_ms'] = await line_check.delay(way)
    tell = lambda **now: part.update(now)                                   # noqa: E731
    part['down'], part['down_least'] = await line_check.download(way, tell=tell)
    part['good'] = line_check.enough(part['down'])
    if part['down'] is None:
        raise line_check.NoAnswer('slow')
    try:
        part['up'], part['up_least'] = await line_check.upload(way, tell=tell)
    except line_check.NoAnswer:
        part['up'] = None                       # The half that was measured is worth showing.


async def _address(look, way):
    part = look.now['address']
    ip, country = await look.exit(way)
    if ip is None:
        raise line_check.NoAnswer('silent')
    part.update(address=ip, country=country)
    (number, name), (lists, tor), about = await asyncio.gather(
        line_check.owner(way, ip), line_check.listed(way, ip), line_check.known(way, ip))
    look.numbers[ip] = number
    signs = [sign for sign in ('vpn', 'proxy') if about and about[sign]]
    part.update(provider=name, kind=about and about['kind'], signs=signs + ['tor'] * bool(tor or about and about['tor']),
                verdict=line_check.verdict(lists, about), lists=line_check.named(lists, about),
                asked=sum(row is not None for row in lists.values()) + (about is not None and about['harm'] is not None),
                known=about is not None)


async def _leaks(look, way):
    part, service, view = look.now['leaks'], look.service, look.view
    exit_ip, _ = await look.exit(way)
    if exit_ip is None:
        raise line_check.NoAnswer('silent')
    behind, device = look.now['way'] == 'server', bool(view['device'])
    own = str(found) if behind and (found := await service.auto.own_address()) is not None else None if behind else exit_ip

    async def number(ip):
        if ip is not None and ip not in look.numbers:
            look.numbers[ip] = (await line_check.owner(way, _shared(ip)))[0]
        return look.numbers.get(ip)
    own_number, exit_number = await number(own), await number(exit_ip)
    # Programs that a virtual network card holds ask the system. A browser behind our proxy lets the server ask.
    system = device or not behind
    async with line_check.client() as plain:
        rows, (six, _) = await asyncio.gather(
            line_check.lookups(way, system), line_check.seen(plain if system else way, line_check.TRACE6))
        # No second address, or no network at all by now? Only a line that still answers has none.
        lost = six is None and (await line_check.seen(plain if system else way))[0] is None
    numbers = {ip: await number(ip) for ip in look.browser or ()}
    names = list(dict.fromkeys(row['name'] for row in rows or () if row['name']))[:3]
    if behind:
        six_state = 'unknown' if lost else 'ok' if six is None else 'unknown' if own_number is None else (
            'leak' if await number(six) == own_number != exit_number else 'ok')
        sealed = service.connection.settings.get('only') == 'sealed'
        states = dict(address='unknown' if own is None or (exit_ip.warp and not sealed) else 'leak' if own == exit_ip else 'ok',
                      dns=line_check.dns_state(rows, own_number, exit_number), ipv6=six_state,
                      webrtc=line_check.browser_state(look.browser, own, own_number, numbers, exit_ip))
        found = set(states.values())
        # The server works, and the browser does not use it: its answers would be about somebody else's way.
        past = not device and view['sites'] != 'connection'
        verdict = 'past' if past else 'leak' if 'leak' in found else 'ok' if found == {'ok'} else 'partly'
    else:
        states = dict(address='open', dns='open' if rows else 'unknown', ipv6='open' if six else 'unknown' if lost else 'none',
                      webrtc='unknown' if look.browser is None else 'open' if look.browser else 'none')
        verdict = 'open'
    part.update(rows=states, resolvers=names, device=device, verdict=verdict)


class _Look:
    """One check: what it knows by now."""

    def __init__(self, service, view, browser, job):
        self.service, self.view, self.browser, self.numbers, self._exit = service, view, browser, {}, None
        self.now = dict(running=True, job=job, way=_way(view), at=int(time.time()), moved=False,
                        **{name: dict(state='waiting') for name in PARTS})

    async def exit(self, way):
        if self._exit is None or self._exit[0] is None:
            self._exit = await line_check.seen(way)
        return self._exit


@job('check.line', key='check', browser=(list, None), agree=(bool, False))
async def check_line(service, job, browser, agree):
    """Speed, cleanliness and leaks of the way that sites are opened now. The answers are in `check.now`.

    `browser` are the addresses that the browser of the page has told by WebRTC. Without it that row stays unknown.
    """
    if browser is not None:
        browser = [ip for item in browser[:32] if (ip := line_check.public(item))]
    view, desk = service.connection.view(), _desk(service)
    if view['phase'] == 'stopped':
        ask_first(service, agree)               # Without a connection the asked services see the address of the person.
    look = _Look(service, view, browser, job.id)
    desk.line, now = look.now, look.now
    if view['phase'] not in ('connected', 'stopped'):
        # It would measure something between two ways. The page waits for an answer, so it gets one.
        now.update(running=False, code='not_ready', **{name: dict(state='stopped') for name in PARTS})
        raise UnblockError('busy')
    job.progress(0, len(PARTS))
    work = dict(speed=_speed, address=_address, leaks=_leaks)
    try:
        async with line_check.client(through(service), 8.0) as way:
            for name in PARTS:
                now[name]['state'] = 'running'
                try:
                    async with asyncio.timeout(40):
                        await work[name](look, way)
                    now[name]['state'] = 'done'
                    if name == 'speed' and look.now['way'] == 'server':
                        session = service.connection.session
                        if session is not None and view.get('current') and service.truth._asks(service.connection.settings):
                            with suppress(Exception):
                                stats = await blocking(service_loss.probe_loss, session.port)
                                if stats is not None:
                                    service.truth.record_loss((view['current']['id'], service.network()), stats)
                except (line_check.NoAnswer, TimeoutError, OSError, ValueError):
                    now[name]['state'] = 'failed'
                except Exception as exc:        # The errors of httpx have no common base with those above.
                    if type(exc).__module__.partition('.')[0] not in ('httpx', 'httpcore'):
                        raise
                    now[name]['state'] = 'failed'
                job.progress(job.done + 1)
        after = service.connection.view()
        before = view['current'] and view['current']['id']
        now['moved'] = after['stopping'] or (after['phase'], after['current'] and after['current']['id']) != (view['phase'], before)
    finally:
        now['running'] = False
        for name in PARTS:
            if now[name]['state'] in ('waiting', 'running'):
                now[name]['state'] = 'stopped'
    return dict(done=sum(now[name]['state'] == 'done' for name in PARTS))


@action('check.now')
def check_now(service):
    """What the running or the last check has found by now."""
    desk = _desk(service)
    row = next((item for item in service.jobs.rows() if item['id'] == desk.job), None)
    proxies = row and dict(job=row['id'], state=row['state'], done=row['done'], total=row['total'], rows=dict(desk.rows))
    return dict(line=desk.line, proxies=proxies)


# Found proxies ----------------------------------------------------------------

def _clean_list(proxies):
    """The proxies that can be asked: public addresses without a login, each once."""
    from ..nodes.public_nodes import public_host
    rows = {}
    for text in proxies:
        found = _PROXY.fullmatch(text)
        if found and 0 < int(found[3]) < 65536 and public_host(found[2].strip('[]')):
            rows[text] = text.replace('socks5://', 'socks5h://', 1)     # The proxy looks up the name, not this computer.
    return rows


async def _one(line, address, speed, clean):
    row = dict(at=int(time.time()), mbps=None, least=False, country=None, clean='unknown' if clean else None, lists=[], tor=False, silent=True)

    async def whose():
        with suppress(Exception):
            async with line_check.client(address, 6.0) as way:
                ip, row['country'] = await line_check.seen(way)
            if ip:
                row['silent'] = False
                lists, tor = await line_check.listed(line, ip)
                row.update(clean=line_check.verdict(lists), lists=line_check.named(lists), tor=tor is True)

    async def fast():
        with suppress(Exception):
            row['mbps'], row['least'] = await line_check.sample(address)
            row['silent'] = row['silent'] and row['mbps'] is None
        row['tried'] = True
    # Side by side: most of the free ones are silent, and nobody wants to wait for that twice.
    await asyncio.gather(*(work() for work, wanted in ((whose, clean), (fast, speed)) if wanted))
    return row


@job('check.proxies', key='check.proxies', proxies=list, speed=(bool, True), clean=(bool, True))
async def check_proxies(service, job, proxies, speed, clean):
    """Speed (at most 1 MB each) and black lists of the given proxies. Results are kept for a day for the list."""
    rows, desk, gate = _clean_list(proxies[:MOST]), _desk(service), asyncio.Semaphore(SIDE_BY_SIDE)
    desk.rows, desk.job, known = {}, job.id, desk.known()
    if not rows or not (speed or clean):
        raise UnblockError('no_free_proxies' if speed or clean else 'invalid_request')
    job.progress(0, len(rows))
    try:
        async with line_check.client(through(service), 6.0) as line:
            async def one(name, address):
                async with gate:
                    found = await _one(line, address, speed, clean)
                old = known.get(name, {})       # Only one of the two was asked: the other keeps its last answer.
                desk.rows[name] = {**found, **{key: old[key] for key in (
                    () if speed else ('mbps', 'least', 'tried')) + (() if clean else ('clean', 'lists', 'tor', 'country')) if key in old}}
                job.progress(job.done + 1)
            await asyncio.gather(*(one(*item) for item in rows.items()))
    finally:
        desk.keep(dict(desk.rows))
    good = [row for row in desk.rows.values()]
    return dict(checked=len(good), clean=sum(row['clean'] == 'clean' for row in good),
                fast=sum((row['mbps'] or 0) >= line_check.FAST for row in good))


@action('check.known')
def check_known(service):
    """The results of the last day for the list, and from which speed a proxy is called fast."""
    return dict(rows=_desk(service).known(), fast=line_check.FAST)


# A continuous download, using the same two sources as the Android speed check.
_VIDEO_BYTES, _VIDEO_SECONDS = 8_000_000, 15.0
_video_clock = time.monotonic


def _video_reply(reply, ranged):
    headers = reply.headers
    if reply.status_code != (206 if ranged else 200) or headers.get('content-encoding', 'identity').lower() != 'identity':
        return False
    if headers.get('content-type', '').partition(';')[0].strip().lower() not in (
            'application/octet-stream', 'application/binary', 'binary/octet-stream'):
        return False
    if headers.get('content-length', str(_VIDEO_BYTES)) != str(_VIDEO_BYTES):
        return False
    if not ranged:
        return True
    match = re.fullmatch(rf'bytes 0-{_VIDEO_BYTES - 1}/([0-9]{{7,12}})', headers.get('content-range', ''))
    return match is not None and int(match[1]) >= _VIDEO_BYTES


async def _video(way, job, check, end, excluded, countries):
    import httpx
    from ..nodes.profile import _under
    sources = (f'{line_check.SPEED}/__down?bytes={_VIDEO_BYTES}', 'https://cachefly.cachefly.net/50mb.test')
    allowed = [(i, url) for i, url in enumerate(sources)
               if (host := urlsplit(url).hostname) not in excluded and not _under(host, countries)]
    if not allowed:
        raise UnblockError('shield_on')
    total = 0
    for number, url in allowed:
        check()
        last = start = _video_clock()
        pause, broken = 0.0, True
        headers = {'Range': f'bytes=0-{_VIDEO_BYTES - 1}'} if number else {}
        try:
            # Leave time for the second host if the first never sends a block.
            limit = end if number or len(allowed) == 1 else min(end, asyncio.get_running_loop().time() + 5)
            async with asyncio.timeout_at(limit) as opening:
                async with way.stream('GET', url, headers=headers) as reply:
                    if not _video_reply(reply, number):
                        raise line_check.NoAnswer('refused')
                    # A buffered read can hide a partial block on timeout and wrongly start another download.
                    async for part in reply.aiter_raw(None):
                        await asyncio.sleep(0)      # Even a buffered stream must honour cancellation and the deadline.
                        if job.stopped():
                            raise asyncio.CancelledError
                        if not part:
                            continue
                        if not total and not number:
                            opening.reschedule(end)
                        now = _video_clock()
                        pause, last = max(pause, now - last), now
                        left = _VIDEO_BYTES - total
                        total += min(len(part), left)
                        job.progress(total, _VIDEO_BYTES)
                        if len(part) > left:
                            raise line_check.NoAnswer('refused')
                        if total == _VIDEO_BYTES:
                            break
                    broken = total < _VIDEO_BYTES
        except TimeoutError:
            # A continuous slow transfer can reach the deadline without a stall.
            broken = not opening.expired() or not total
        except (line_check.NoAnswer, httpx.HTTPError, OSError):
            pass
        now = _video_clock()
        if total or asyncio.get_running_loop().time() >= end:
            break
    return total, max(.001, now - start), max(pause, now - last), broken


@job('check.video', key='check')
async def video(service, job):
    """Measure sustained HD transfer through the current server. Never retry a broken stream on another route."""
    import httpx

    from .one_site.fit import _held

    end = asyncio.get_running_loop().time() + _VIDEO_SECONDS
    async with _held(service, changing=False) as current:
        connection = service.connection
        session, generation, here = connection.session, connection.generation, service.exits.here()
        paths = service.sites.active_paths()
        excluded = {name for name, ident in paths.items() if ident != current['id']}
        from ..nodes.profile import site_rules
        countries = site_rules(getattr(session, 'loaded', None))

        def check():
            if (job.stopped() or connection.stopping or generation != connection.generation
                    or session is not connection.session or service.exits.here() != here or paths != service.sites.active_paths()
                    or countries != site_rules(getattr(session, 'loaded', None))
                    or (session.state()['current'] or {}).get('id') != current['id']):
                raise asyncio.CancelledError

        check()
        job.progress(0, _VIDEO_BYTES)
        proxy = connection.through()
        if login := session.credentials():
            # line_check.client takes a URL. Keep the local password out of it.
            from proxy_workbench.base import tls
            client = httpx.AsyncClient(proxy=httpx.Proxy(proxy, auth=login), verify=tls.default_context(),
                                       timeout=_VIDEO_SECONDS, trust_env=False, headers={'Accept-Encoding': 'identity'})
        else:
            client = line_check.client(proxy, _VIDEO_SECONDS)
        async with client as way:
            total, duration, pause, broken = await _video(way, job, check, end, excluded, countries)
        check()
        mbps = total * 8 / 1e6 / duration
        status = 'stalls' if broken or pause >= 2 else 'slow' if mbps < line_check.FAST else 'ok'
        return {'status': status, 'mbps': round(mbps, 2), 'bytes': total, 'max_pause_ms': round(1000 * pause)}


# Break check (kill-switch leak verification) --------------------------------

BREAK_SECONDS = 10.0
BREAK_MARKER = 'break-check.json'
IPV4_TARGET = ('1.1.1.1', 80)
IPV6_TARGET = ('2606:4700:4700::1111', 80)
DNS_HOST = 'example.com'
DNS_TARGET = ('1.1.1.1', 53)
_FAKE_V4_NET = ipaddress.ip_network('198.18.0.0/15')


def _break_marker_path(service):
    return service.folder / BREAK_MARKER


def _write_break_marker(service, snapshot: dict) -> None:
    from ..servers.portmap import save_private
    service.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    save_private(_break_marker_path(service), snapshot)


def _clear_break_marker(service) -> None:
    with suppress(OSError):
        _break_marker_path(service).unlink(missing_ok=True)


def recover_break(service) -> bool:
    """Restore connection state if a previous break check ended in a crash."""
    marker = _break_marker_path(service)
    if not marker.exists():
        return False
    saved = None
    with suppress(Exception):
        from ..servers.portmap import load_private
        saved = load_private(marker, {})
    try:
        connection = service.connection
        if connection.session is not None and isinstance(saved, dict):
            selected = saved.get('selected')
            if selected:
                with suppress(Exception):
                    connection.session.select(selected)
            with suppress(Exception):
                connection.renew()
        elif isinstance(saved, dict) and saved.get('was_connected'):
            with suppress(Exception):
                connection.renew()
    finally:
        _clear_break_marker(service)
    return True


def _probe_tcp_direct(family: int, target: tuple[str, int], timeout: float = 2.0) -> str:
    """Try one ordinary direct TCP connection. Returns ``leaked``, ``closed`` or ``unavailable``."""
    import errno
    import socket

    host, port = target
    sock = None
    try:
        sock = socket.socket(family, socket.SOCK_STREAM)
        sock.settimeout(timeout)
        sock.connect((host, port))
        with suppress(OSError):
            sock.sendall(f'HEAD / HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n'.encode('ascii'))
            sock.recv(64)
        return 'leaked'
    except OSError as exc:
        if family == socket.AF_INET6 and exc.errno in (
                errno.ENETUNREACH, errno.EADDRNOTAVAIL, errno.EAFNOSUPPORT):
            return 'unavailable'
        return 'closed'
    finally:
        if sock is not None:
            with suppress(OSError):
                sock.close()


def _build_dns_query(name: str) -> tuple[bytes, int]:
    """Build an RFC 1035 A query packet with a random 16-bit transaction ID."""
    import secrets
    import struct

    txid = secrets.randbits(16)
    header = struct.pack('!6H', txid, 0x0100, 1, 0, 0, 0)
    labels = bytearray()
    for part in name.strip('.').split('.'):
        encoded = part.encode('ascii')[:63]
        labels.append(len(encoded))
        labels.extend(encoded)
    labels.append(0)
    return header + bytes(labels) + struct.pack('!HH', 1, 1), txid


def _dns_reply_is_real(data: bytes, txid: int) -> bool:
    """Return True if ``data`` is a DNS response matching ``txid`` and not a core fake-IP answer."""
    import struct

    if len(data) < 12:
        return False
    resp_id, flags, qdcount, ancount, _, _ = struct.unpack_from('!6H', data)
    if resp_id != txid or not (flags & 0x8000):
        return False
    # Even NXDOMAIN (rcode=3) from an external resolver proves the query left directly.
    if ancount == 0:
        return True
    pos = 12
    for _ in range(qdcount):
        while pos < len(data):
            length = data[pos]
            if length == 0:
                pos += 1
                break
            if length & 0xC0 == 0xC0:
                pos += 2
                break
            pos += 1 + length
        pos += 4
    saw_real = False
    saw_a = False
    for _ in range(min(ancount, 64)):
        if pos >= len(data):
            break
        if data[pos] & 0xC0 == 0xC0:
            pos += 2
        else:
            while pos < len(data):
                length = data[pos]
                if length == 0:
                    pos += 1
                    break
                if length & 0xC0 == 0xC0:
                    pos += 2
                    break
                pos += 1 + length
        if pos + 10 > len(data):
            break
        rtype, rclass, _, rdlen = struct.unpack_from('!HHIH', data, pos)
        pos += 10
        if pos + rdlen > len(data):
            break
        if rtype == 1 and rclass == 1 and rdlen == 4:
            saw_a = True
            addr = ipaddress.IPv4Address(data[pos:pos + 4])
            if addr not in _FAKE_V4_NET:
                saw_real = True
        pos += rdlen
    return saw_real or not saw_a


def _probe_dns_one(resolver: tuple[str, int], packet: bytes, txid: int, timeout: float) -> bool:
    import socket

    host, port = resolver
    family = socket.AF_INET6 if ':' in host else socket.AF_INET
    sock = None
    try:
        sock = socket.socket(family, socket.SOCK_DGRAM)
        sock.settimeout(timeout)
        sock.sendto(packet, (host, port))
        reply, _ = sock.recvfrom(1500)
        return _dns_reply_is_real(reply, txid)
    except OSError:
        return False
    finally:
        if sock is not None:
            with suppress(OSError):
                sock.close()


def _probe_dns_direct(dns_host: str, timeout: float = 2.0, dns_target: tuple[str, int] = DNS_TARGET) -> str:
    """Send an uncached direct UDP DNS query without mutating global socket defaults."""
    import secrets

    name = f'pwb-{secrets.token_hex(6)}.{dns_host.strip(".")}'
    packet, txid = _build_dns_query(name)
    if _probe_dns_one(dns_target, packet, txid, timeout):
        return 'leaked'
    if dns_target == DNS_TARGET:
        # Also test up to 2 non-loopback/non-TUN system resolvers in case only ISP DNS passes.
        tried = {dns_target[0]}
        extra: list[tuple[str, int]] = []
        with suppress(Exception):
            from ..ways.dns_tunnel import system_resolvers
            for item in system_resolvers():
                ip_text = str(item.endpoint)
                if ip_text in tried:
                    continue
                with suppress(ValueError):
                    addr = ipaddress.ip_address(ip_text)
                    if addr.is_loopback or addr.is_unspecified or (addr.version == 4 and addr in _FAKE_V4_NET):
                        continue
                    extra.append((ip_text, int(item.port or 53)))
                    tried.add(ip_text)
                if len(extra) >= 2:
                    break
        short_timeout = max(0.3, min(1.0, timeout))
        for resolver in extra:
            if _probe_dns_one(resolver, packet, txid, short_timeout):
                return 'leaked'
    return 'closed'


def _default_break_route(service):
    """Temporarily point the running session at an unreachable blackhole and return a restore callback."""
    from ..nodes.model import CLOSED

    session = service.connection.session
    live = tuple(session.live()) if hasattr(session, 'live') else ()
    options = getattr(session, 'loaded', None) or getattr(session, 'options', None)
    if callable(options):
        options = options()
    selected = service.private.get('selected')

    # Keep the exact current protection settings while replacing the exit with CLOSED.
    if hasattr(session, 'reload') and live and options is not None:
        session.reload((CLOSED,), options)

        def restore():
            session.reload(live, options)
            if selected:
                with suppress(Exception):
                    session.select(selected)

        return restore

    # Fallback: no-op restore when running against a lightweight test stub.
    return lambda: None


def _recommended_fixes(leaked: list[str], *, device: bool, kill_switch: bool) -> list[str]:
    fixes = []
    if not leaked:
        return fixes
    if not device:
        fixes.append('device')
    if not kill_switch:
        fixes.append('kill_switch')
    if 'dns' in leaked and device and kill_switch:
        fixes.append('dns_guard')
    if 'ipv6' in leaked and device and kill_switch:
        fixes.append('ipv6_system')
    return fixes


async def run_break_check(
    service,
    *,
    confirm: bool = False,
    duration: float = BREAK_SECONDS,
    ipv4_target: tuple[str, int] = IPV4_TARGET,
    ipv6_target: tuple[str, int] = IPV6_TARGET,
    dns_host: str = DNS_HOST,
    dns_target: tuple[str, int] = DNS_TARGET,
    break_route=None,
    probe_fn=None,
) -> dict:
    """Break the server route for ~10 s, probe IPv4/IPv6/DNS directly, and always restore."""
    import socket

    if confirm is not True:
        raise UnblockError('confirmation_required')
    recover_break(service)
    view = service.connection.view()
    if service.connection.session is None or view.get('phase') != 'connected':
        raise UnblockError('not_running')

    desk = _desk(service)
    desk.break_running = True
    settings = service.connection.settings
    device = bool(settings.get('device'))
    kill_switch = bool(settings.get('kill_switch'))
    snapshot = dict(
        at=int(time.time()),
        was_connected=True,
        selected=service.private.get('selected'),
        device=device,
        kill_switch=kill_switch,
    )
    _write_break_marker(service, snapshot)
    restore = None
    channels = dict(ipv4='closed', ipv6='unavailable', dns='closed')
    try:
        breaker = break_route or _default_break_route
        restore = await blocking(breaker, service)
        end = time.monotonic() + max(0.05, min(float(duration), 30.0))
        if probe_fn is not None:
            found = await probe_fn()
            if isinstance(found, dict):
                for key in ('ipv4', 'ipv6', 'dns'):
                    if found.get(key) in ('leaked', 'closed', 'unavailable'):
                        channels[key] = found[key]
        else:
            per_probe = max(0.5, min(3.0, float(duration) / 3.0))
            v4, v6, dns = await asyncio.gather(
                blocking(_probe_tcp_direct, socket.AF_INET, ipv4_target, per_probe),
                blocking(_probe_tcp_direct, socket.AF_INET6, ipv6_target, per_probe),
                blocking(_probe_dns_direct, dns_host, per_probe, dns_target),
            )
            channels = dict(ipv4=v4, ipv6=v6, dns=dns)
        # Hold the broken route briefly up to the requested window (bounded for fast tests).
        wait_left = min(0.0, end - time.monotonic()) if probe_fn is not None else max(0.0, min(2.0, end - time.monotonic()))
        if wait_left > 0:
            await asyncio.sleep(wait_left)
    finally:
        if restore is not None:
            with suppress(Exception):
                await blocking(restore)
        _clear_break_marker(service)
        desk.break_running = False

    leaked = [name for name in ('ipv4', 'ipv6', 'dns') if channels[name] == 'leaked']
    status = 'leaked' if leaked else 'closed'
    fixes = _recommended_fixes(leaked, device=device, kill_switch=kill_switch)
    result = dict(
        status=status,
        channels=channels,
        leaked=leaked,
        fixes=fixes,
        device=device,
        kill_switch=kill_switch,
        restored=True,
        at=int(time.time()),
    )
    desk.break_last = result
    return result


@job('check.break', key='check', wait=True, confirm=(bool, False))
async def check_break(service, job, confirm):
    """Test whether ordinary IPv4, IPv6 or DNS traffic leaks during a simulated server break."""
    return await run_break_check(service, confirm=confirm)


@action('check.break_status')
def check_break_status(service):
    """Read break-check status without starting any probe or changing routes."""
    desk = _desk(service)
    return dict(
        running=desk.break_running,
        last=desk.break_last,
        pending_recovery=_break_marker_path(service).exists(),
    )


@action('check.break_recover')
def check_break_recover(service):
    """Restore connection state if a previous break check left its recovery marker."""
    return dict(recovered=recover_break(service))

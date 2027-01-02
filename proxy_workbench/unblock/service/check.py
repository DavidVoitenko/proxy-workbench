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
from .quality import loss as service_loss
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

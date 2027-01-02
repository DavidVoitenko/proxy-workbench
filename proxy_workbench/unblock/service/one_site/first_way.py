"""The first opening of a site: the direct way and the one through the VPN are compared, and the better one is remembered.

Off until the person switches it on. The page itself never waits and never goes out twice: its connection takes the usual
way, and beside it the core gets two questions of our own, one for each way. Each asks for the front page of that name, with
no login, no cookie and nothing in it that came from the person. The answer counts from the next connection on.

What the lists of the person say stays as it is, and so do the sites that have to stay in the VPN: needed sites, sites with a
country or a server of their own, AI services, sites that show an address, and what our own checks ask. A site that is often
blocked is not asked directly without a second yes, because the provider would see its name. When a direct question meets a
block, the names beside it are not asked directly any more.

Each name is asked itself, and all names of one site go one way, so that a page with several of them does not show two
addresses. The site moves when one of its names is clearly better off that way and none is worse off, and the names that are
open at that time move together. A single name that loses by it takes the whole site back to the usual way.

Only exact names are remembered, for some hours, for this network, and in memory: that would be a history of visited sites,
so nothing of it gets on the disk.
"""
from __future__ import annotations

import asyncio
from collections import OrderedDict
from dataclasses import dataclass, replace
from functools import lru_cache, partial
import secrets
import threading
import time
from urllib.parse import urlsplit

from proxy_workbench.proxies.checks import ai_services
from proxy_workbench.unblock.diagnosis import blocked_sites
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.nodes.profile import MAX_FIRST, _only_apps, _page_name, country_names, targets
from proxy_workbench.unblock.nodes.public_nodes import public_host
from ..jobs import action, blocking, report


#: How long a result counts, when a site that is in use is asked again, and the same after no answer on either way.
LASTS, RENEW, DOUBT = 6 * 3600.0, 1800.0, 600.0
#: The same when another server carries the traffic by now.
MOVED = 300.0
#: Seconds between two looks at the open pages, and between two changes of the running configuration.
LOOK, APPLY = 2.0, 10.0
TIMEOUT, TOGETHER, WAITING, KEPT = 8.0, 3, 60, 100
#: The other way has to be faster by this part and by so many milliseconds. A site must not move for a trifle.
PART, GAIN = .7, 150
#: What a direct question says when the network does not let it through.
CLOSED = frozenset({'tls_intercepted', 'block_page', 'site_unreachable', 'throttled'})
SHOWS = frozenset(blocked_sites.SHOW_ADDRESS)
BLOCKED = frozenset(blocked_sites.BLOCKED)


@lru_cache(maxsize=1)
def _ours():
    """What our own checks ask through the connection. Past the server their answers would say nothing about it."""
    from ..guard import KNOWN
    return frozenset((*KNOWN, *blocked_sites.SITES, *blocked_sites.SPARE))


@lru_cache(maxsize=1)
def _ai():
    return frozenset(name.removeprefix('www.') for preset in ai_services.services()
                     for name in ai_services.hosts(preset.access.site))


def _covers(names, name):
    """Whether this set has the name itself or one above it. A list of the person can be very long."""
    while name:
        if name in names:
            return True
        name = name.partition('.')[2]
    return False


def usual_way(mode):
    return 'direct' if mode == 'blocked' else 'vpn'


#: Endings under which anybody gets a name of his own: `a.github.io` and `b.github.io` are two sites. Nobody contacts these
#: names, they only say where a site begins. So they are not written like addresses: the last part, then what stands before it.
HOSTING = frozenset(f'{name}.{end}' for end, names in dict(
    app='csb framer lovable netlify ngrok ngrok-free ondigitalocean railway replit streamlit up.railway vercel web',
    co='carrd repl',
    com='appspot blogspot firebaseapp githubusercontent googleusercontent hatenablog herokuapp livejournal medium mooo myshopify '
        'onrender pythonanywhere substack trycloudflare tumblr weebly wixsite wordpress zendesk',
    dev='deno fly pages r2 replit workers',
    io='bitbucket codesandbox gitbook github gitlab itch ngrok readthedocs webflow',
    lt='loca', me='glitch',
    net='azureedge azurefd azurewebsites b-cdn cloudfront ddns dynv6 sytes',
    org='altervista duckdns eu hopto neocities no-ip zapto',
    ru='narod ucoz', sh='surge', site='notion', space='hf', website='framer', ws='tilda').items() for name in names.split())
#: The same with parts of their own between the name and the ending, like a region. There each name is a site for itself.
STORES = frozenset(f'{name}.{end}' for end, names in dict(
    app='run', com='amazonaws backblazeb2 digitaloceanspaces storage.googleapis wasabisys', net='core.windows fastly').items()
    for name in names.split())
#: What countries put before their own ending: `shop.co.uk` is a site, and `co.uk` is none.
REGISTRY = frozenset('''
ac ad adv art asn assn biz blog co com ed edu eng firm gc gen go gob gouv gov gr gub id idv in ind inf info int law lg ltd me med
mil mob msk mus name ne net ngo nhs nic nom or org ph plc pp pro re res sch school spb sport store tm tv vet web
'''.split())
#: These countries also sell names under short names of their regions, too many to list them.
REGIONS = frozenset('br ca it jp no pl tr ua us za'.split())


@lru_cache(maxsize=2000)
def family(name):
    """The site to which a name belongs, or a little less: in doubt two names are two sites."""
    if _covers(STORES, name):
        return name
    parts = name.removeprefix('www.').split('.')
    for place in range(1, len(parts) - 1):
        if '.'.join(parts[place:]) in HOSTING:
            return '.'.join(parts[place - 1:])
    short = len(parts) > 2 and len(parts[-1]) == 2 and (
        parts[-2] in REGISTRY or len(parts[-2]) <= 3 and parts[-1] in REGIONS)
    return '.'.join(parts[-3 if short else -2:])


@dataclass(frozen=True)
class Found:
    """One comparison. `direct` and `vpn` are (code, milliseconds), and no code means that the site has opened."""

    site: str
    way: str
    direct: tuple
    vpn: tuple
    server: str | None
    at: int
    began: float
    end: float


def better(usual, direct, vpn):
    """'direct' or 'vpn'. The usual way stays unless the other one opens the site and is clearly better."""
    ways = dict(direct=direct, vpn=vpn)
    other = next(way for way in ways if way != usual)
    (code, spent), (its_code, its) = ways[usual], ways[other]
    if its_code is not None:
        return usual
    return other if code is not None or its < spent * PART and spent - its >= GAIN else usual


def worse(usual, direct, vpn):
    """Whether this name loses by the other way: it opens only on the usual one, or the other one does not even reach it."""
    def rank(code):
        return 0 if code is None else 2 if code in CLOSED else 1
    other, its = (direct, vpn) if usual == 'vpn' else (vpn, direct)
    return rank(other[0]) > rank(its[0])


class FirstWay:
    """The memory of one service."""

    def __init__(self, service):
        self._service, self._lock = service, threading.Lock()
        self._login = f'first-{secrets.token_hex(12)}'
        self._place, self._count = None, 0      # The network and the usual way of the results, and how often they were dropped.
        self._rows, self._shut = {}, {}         # site -> Found, and family -> until when it is not asked directly
        self._named = None, frozenset()         # What the rules of the person name, for these options of the core.
        self._waiting, self._running = OrderedDict(), {}
        self._look_at = self._apply_at = self._again = 0.0
        self._looking = None

    # What the person has chosen

    def chosen(self, settings):
        """(compare, also sites that are often blocked). A connection for one time has choices of its own."""
        source = settings if settings.get('once') else self._service.options()
        return bool(source.get('first_way')), bool(source.get('first_way_blocked'))

    def _tor_active(self):
        tools = getattr(self._service, 'tools', None)
        tor = tools.get('tor') if isinstance(tools, dict) else None
        if tor is None or getattr(tor, 'node', None) is None:
            return False
        session = self._service.connection.session
        if session is None:
            return False
        current = session.state().get('current')
        return bool(current and current.get('id') == tor.node.key[:16])

    def paused(self, settings, mode, options=None):
        """Why nothing is compared although it is switched on, or None."""
        if settings.get('country') and usual_way(mode) == 'vpn':
            return 'country'
        if (self._service.promise.closed_wish() or settings.get('hide_address') or settings.get('kill_switch')
                or settings.get('shield', 'one') != 'one' or settings.get('chain') or settings.get('pairs')
                or settings.get('proving') or settings.get('only') in ('double', 'sealed', 'tor') or self._tor_active()):
            return 'protected'
        if settings.get('without_server') or settings.get('use_desync') and mode == 'blocked':
            return 'without_server'
        if settings.get('listen') or self._service.extra.get('gateway') or self._service.extra.get('lan'):
            return 'others'
        saved = None if settings.get('once') else self._service.options()
        if (settings.get('apps_mode') == 'only' or (options is not None and _only_apps(options))
                or (saved is not None and saved.get('apps_mode') == 'only')):
            return 'programs'
        return 'weak' if settings.get('weak_link') or (saved is not None and saved.get('weak_link')) else None

    def kept(self):
        saved = self._service.private.get('first_way_keep', [])
        return tuple(name for name in saved if type(name) is str)[:KEPT] if type(saved) is list else ()

    def keeps(self, name, options, settings, allowed):
        """Why this name goes as the rules say and is never compared, or None. `options` are those of the running core."""
        vpn = usual_way(options.mode) == 'vpn'
        if not _page_name(name) or not public_host(name) or _covers(SHOWS, name) or vpn and name in _ours():
            return 'own'
        if _covers(self.kept(), name):
            return 'yours'
        if self._named[0] is not options:
            listed = targets(options.domains)[0]
            if options.mode != 'all':
                listed += (*targets(options.direct_domains)[0], *country_names(options.direct_countries))
            self._named = options, frozenset((*listed, *options.site_countries, *options.site_pins))
        if _covers(self._named[1], name):
            return 'rule'
        needed = (*(settings.get('must_open') or ()), *self._service.options()['must_open'], urlsplit(options.test_url).hostname or '',
                  *(self._service.sites.asked() if vpn else ()))
        if _covers({site.removeprefix('www.') for site in needed}, name):
            return 'needed'
        if _covers(_ai(), name):
            return 'ai'
        return 'blocked' if vpn and not allowed and _covers(BLOCKED, name) else None

    def _met_a_block(self, name, allowed):
        """Whether a direct question has just met a block beside this name. The provider has seen enough then."""
        return not allowed and self._place[1] == 'vpn' and self._shut.get(family(name), 0.0) > time.monotonic()

    # What the core gets

    def options(self, settings, mode, options=None):
        """The fields of `profile.Options` for a connection with these settings."""
        if not self.chosen(settings)[0] or self.paused(settings, mode, options):
            return {}
        usual, connection = usual_way(mode), self._service.connection
        field = 'first_direct' if usual == 'vpn' else 'first_vpn'
        result, now = dict(first_login=self._login), time.monotonic()
        # The names of an open page move together, so a site waits until all of them have been asked. What has moved stays there.
        there = frozenset(getattr(getattr(connection.session, 'options', None), field, None) or ())
        with self._lock:
            asking = {family(name) for name in (*self._waiting, *list(self._running))}
            mine = self._place is not None and self._place[1] == usual
            names = tuple(sorted(site for site, row in self._rows.items() if row.way != usual and row.end > now and (
                site in there or family(site) not in asking))) if mine else ()
        if usual == 'direct' and names:
            # Without a working server these sites go back to the way that they had before.
            session = connection.session
            if session is None or session.state()['state'] != 'on':
                names = ()
        if names:
            result[field] = names
        return result

    # While connected

    async def tick(self):
        """Called once a second."""
        connection = self._service.connection
        session = connection.session
        options = getattr(session, 'loaded', None)
        if options is None:
            for task in list(self._running.values()):
                task.cancel()
            return self.clear()
        settings, now = connection.settings, time.monotonic()
        on, allowed = self.chosen(settings)
        if not on or self.paused(settings, options.mode, options):
            for task in list(self._running.values()):
                task.cancel()                   # Nobody asks directly after a stronger wish.
        if not on:
            self.clear()
        elif network := self._service.network():        # Without any network nothing is forgotten yet.
            place = network, usual_way(options.mode)
            if place != self._place:
                self.clear()
                self._place = place
            self._trim(options, settings, allowed)
            if (not self.paused(settings, options.mode, options) and connection.steady()
                    and options.first_login == self._login and hasattr(session, 'open_pages')):
                if now >= self._look_at and (self._looking is None or self._looking.done()):
                    self._look_at = now + LOOK
                    self._looking = asyncio.ensure_future(self._look(session, options, settings, allowed))
                self._begin(session, allowed)
        await self._follow(session)

    def clear(self):
        """Forget everything that was found out. What is being asked now does not count either."""
        with self._lock:
            self._rows, self._shut, self._count = {}, {}, self._count + 1
            self._waiting.clear()

    def _trim(self, options, settings, allowed):
        """Old results go, and so do those of a site that a rule of the person names by now."""
        now = time.monotonic()
        with self._lock:
            items = list(self._rows.items())
        for site, row in items:
            if row.end <= now or self.keeps(site, options, settings, allowed):
                with self._lock:
                    self._rows.pop(site, None)
        with self._lock:
            self._shut = {name: end for name, end in self._shut.items() if end > now}
        self._settle(allowed)                   # One that has just gone may have moved the others.

    async def _look(self, session, options, settings, allowed):
        try:
            pages = await blocking(session.open_pages)
        except UnblockError:
            return                              # The core is being replaced. The next look asks the new one.
        now, server = time.monotonic(), self._server()
        for name, plain in pages.items():
            row = self._rows.get(name)
            if row is None and not plain:
                continue                        # A rule of the person leads it.
            if row is not None and now - row.began < (MOVED if row.server != server else RENEW):
                continue
            if name in self._running or name in self._waiting or self._met_a_block(name, allowed) or self.keeps(
                    name, options, settings, allowed):
                continue
            with self._lock:
                self._waiting[name] = None
                while len(self._waiting) > WAITING:
                    self._waiting.popitem(last=False)

    def _server(self):
        return (self._service.connection.view()['current'] or {}).get('id')

    def _begin(self, session, allowed):
        """The next comparisons. Names of one site have to wait for each other: the first one tells whether it is blocked."""
        busy = {family(name) for name in self._running}
        for name in list(self._waiting):
            if len(self._running) >= TOGETHER:
                return
            if family(name) in busy:
                continue
            with self._lock:
                self._waiting.pop(name, None)
            if self._met_a_block(name, allowed):
                continue
            busy.add(family(name))
            self._running[name] = asyncio.ensure_future(self._one(name, session, allowed))

    async def _one(self, name, session, allowed):
        try:
            await self._compare(name, session, allowed)
        except Exception as exc:
            report(exc, 'first_way')
        finally:
            self._running.pop(name, None)

    async def _compare(self, name, session, allowed):
        from ..sites import judge
        service, count, server, port = self._service, self._count, self._server(), session.port

        async def ask(way):
            """One small visit of our own. A redirect is an answer: following it would ask a site that nobody has checked."""
            network, start = service.sites.network(port, (f'{self._login}-{way}',) * 2), time.monotonic()
            visit = await network.visit(name, 443, name, timeout=TIMEOUT)
            return judge(visit), round((time.monotonic() - start) * 1000)
        direct, vpn = await asyncio.gather(ask('direct'), ask('vpn'))
        if (self._place[1] == 'vpn' and direct[0] is None and vpn[0] == 'site_unreachable'
                and await service.sites._silent(port, login=(f'{self._login}-vpn',) * 2)):
            return                              # The server is silent altogether. That says nothing about this site.
        connection, usual = service.connection, self._place[1]
        if (count != self._count or connection.session is not session or not connection.steady()
                or session.loaded.first_login != self._login or server != self._server()):
            return                              # Something has changed on the way, and either answer may belong to it.
        now = time.monotonic()
        lasts = DOUBT if direct[0] is not None and vpn[0] is not None else LASTS
        with self._lock:
            if count != self._count or _covers(self.kept(), name):
                return
            if usual == 'vpn' and not allowed and direct[0] in CLOSED:
                self._shut[family(name)] = now + LASTS
            self._rows.pop(name, None)
            self._rows[name] = Found(name, usual, direct, vpn, server, int(time.time()), now, now + lasts)
            while len(self._rows) > MAX_FIRST:  # The oldest one, and first those that go the usual way anyway.
                del self._rows[next((site for site, row in self._rows.items() if row.way == usual), next(iter(self._rows)))]
        self._settle(allowed)

    def _settle(self, allowed):
        """One way for all names of each site. What has been measured decides it, and nothing else is remembered."""
        stranger, now, sites = self._stranger(), time.monotonic(), {}
        with self._lock:
            if self._place is None:
                return
            usual = self._place[1]
            for name, row in self._rows.items():
                if row.end > now:
                    sites.setdefault(family(name), []).append(row)
            for site, rows in sites.items():
                way = usual
                # Beside a block nobody is asked directly any more, so the names there could only go two ways.
                shut = usual == 'vpn' and not allowed and self._shut.get(site, 0.0) > now
                if not shut and not any(worse(usual, row.direct, row.vpn) for row in rows) and any(
                        # Speed alone is no reason to show a stranger one more site.
                        better(usual, row.direct, row.vpn) != usual and not (
                            usual == 'direct' and stranger and row.direct[0] is None) for row in rows):
                    way = 'direct' if usual == 'vpn' else 'vpn'
                for row in rows:
                    if row.way != way:
                        self._rows[row.site] = replace(row, way=way)

    def _stranger(self):
        return (self._service.connection.view()['current'] or {}).get('source') != 'personal'

    async def _follow(self, session):
        """Give the names to the running core. What is taken back goes at once, and new names a few at a time."""
        connection = self._service.connection
        if connection.session is not session or connection.starting or connection.stopping or connection._turn.locked():
            return
        now, wanted = time.monotonic(), self._wanted(session)
        if now < self._again:
            return
        given = {name: getattr(session.options, name) for name in wanted}
        if given == wanted or now < self._apply_at and given['first_login'] == wanted['first_login'] and all(
                {*given[name]} <= {*wanted[name]} for name in ('first_direct', 'first_vpn')):
            return
        async with connection._turn:
            if connection.session is not session or connection.stopping or session.state()['state'] in ('off', 'starting'):
                return
            self._apply_at = time.monotonic() + APPLY
            try:
                await blocking(partial(session.change, **self._wanted(session)))
            except UnblockError as exc:
                self._again = time.monotonic() + APPLY      # The old names go on until then.
                report(exc, 'first_way')

    def _wanted(self, session):
        return {**dict(first_login='', first_direct=(), first_vpn=()),
                **self.options(self._service.connection.settings, session.options.mode, session.options)}

    # What the interface shows

    def view(self):
        """The list of ways: what goes where now, how long each way took, and what is never compared."""
        connection, now = self._service.connection, time.monotonic()
        session, saved = connection.session, self._service.options()
        settings = connection.settings if session is not None else saved
        options = getattr(session, 'loaded', None)
        mode = options.mode if options is not None else settings['mode']
        on, allowed = self.chosen(settings)
        paused, usual = self.paused(settings, mode, options) if on else None, usual_way(mode)
        with self._lock:
            rows, waiting = list(self._rows.values()), len(self._waiting) + len(self._running)

        def told(found):
            return dict(ok=found[0] is None, code=found[0], ms=found[1])
        return dict(
            enabled=on, blocked=allowed, paused=paused, usual=usual, waiting=waiting, kept=list(self.kept()),
            items=[dict(site=row.site, way=row.way, direct=told(row.direct), vpn=told(row.vpn), at=row.at,
                        left=max(0, round(row.end - now))) for row in reversed(rows)])


@action('first_way.forget', site=(str, None))
def forget(service, site):
    """Forget what was found out about one site, or about all of them. They are compared again at their next opening."""
    first = service.first_way
    if site is None:
        first.clear()
    else:
        name = service.pins.clean_site(site)
        with first._lock:                       # The names of one site were found out together.
            first._rows = {found: row for found, row in first._rows.items() if family(found) != family(name)}
            first._shut.pop(family(name), None)
    return first.view()


@action('first_way.keep', site=str, keep=(bool, True))
def keep_site(service, site, keep):
    """Never compare this site and the names below it: it goes as the rules say. `"keep": false` allows it again."""
    first, name = service.first_way, service.pins.clean_site(site)
    saved = [item for item in first.kept() if item != name]
    if keep:
        if len(saved) >= KEPT:
            raise UnblockError('too_many_sites')
        saved.append(name)
    service.private.set(first_way_keep=saved or None)
    if keep:
        with first._lock:
            for site_name in [s for s in first._rows if _covers((name,), s)]:
                first._rows.pop(site_name, None)
            for site_name in [s for s in first._waiting if _covers((name,), s)]:
                first._waiting.pop(site_name, None)
    return first.view()

"""The first opening of a site: the direct way and the one through the VPN are compared, and the better one is remembered.

Off until the person switches it on. The page itself never waits and never goes out twice: its connection takes the usual
way, and beside it the core gets two questions of our own, one for each way. Each asks for the front page of that name, with
no login, no cookie and nothing in it that came from the person. The answer counts from the next connection on.

What the lists of the person say stays as it is, and so do the sites that have to stay in the VPN: needed sites, sites with a
country or a server of their own, AI services, sites that show an address, and what our own checks ask. A site that is often
blocked is not asked directly without a second yes, because the provider would see its name. When a direct question meets a
block, the names beside it are not asked directly any more.

Only exact names are remembered, for some hours, for this network, and in memory: that would be a history of visited sites,
so nothing of it gets on the disk.
"""
from __future__ import annotations

import asyncio
from collections import OrderedDict
from dataclasses import dataclass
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


#: Multi-tenant hosting suffixes whose subdomains belong to different sites.
_HOSTING_2 = frozenset({
    'github.io', 'gitlab.io', 'bitbucket.io', 'pages.dev', 'workers.dev', 'r2.dev',
    'vercel.app', 'netlify.app', 'herokuapp.com', 'appspot.com', 'web.app',
    'firebaseapp.com', 'blogspot.com', 'wordpress.com', 'tumblr.com', 'substack.com',
    'cloudfront.net', 'amazonaws.com', 'azurewebsites.net', 'azureedge.net', 'fly.dev',
    'onrender.com', 'railway.app', 'surge.sh', 'itch.io', 'readthedocs.io',
    'neocities.org', 'glitch.me', 'replit.dev', 'deno.dev', 'streamlit.app', 'hf.space',
    'trycloudflare.com', 'duckdns.org', 'ddns.net', 'eu.org', 'googleusercontent.com',
    'githubusercontent.com',
})
_HOSTING_3 = frozenset({
    's3.amazonaws.com', 'storage.googleapis.com', 'blob.core.windows.net',
})


def family(name):
    """The site to which a name belongs, keeping multi-tenant hosting suffixes apart."""
    cleaned = name.rstrip('.').lower()
    parts = cleaned.split('.')
    if len(parts) <= 2:
        return cleaned
    if len(parts) >= 4 and '.'.join(parts[-3:]) in _HOSTING_3:
        return '.'.join(parts[-4:])
    if '.'.join(parts[-2:]) in _HOSTING_2:
        return '.'.join(parts[-3:])
    return '.'.join(parts[-3 if len(parts[-1]) == 2 and len(parts[-2]) <= 3 else -2:])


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


class FirstWay:
    """The memory of one service."""

    def __init__(self, service):
        self._service, self._lock = service, threading.Lock()
        self._login = f'first-{secrets.token_hex(12)}'
        self._place, self._count = None, 0      # The network and the usual way of the results, and how often they were dropped.
        self._rows, self._shut, self._families = {}, {}, {}   # site -> Found, family -> until shut, family -> (way, end)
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
        result, now = dict(first_login=self._login), time.monotonic()
        with self._lock:
            mine = self._place is not None and self._place[1] == usual
            names = tuple(sorted(site for site, row in self._rows.items() if row.way != usual and row.end > now)) if mine else ()
        if usual == 'direct' and names:
            # Without a working server these sites go back to the way that they had before.
            session = connection.session
            if session is None or session.state()['state'] != 'on':
                names = ()
        if names:
            result['first_direct' if usual == 'vpn' else 'first_vpn'] = names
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
            self._rows, self._shut, self._families, self._count = {}, {}, {}, self._count + 1
            self._waiting.clear()

    def _family_way(self, fam, now):
        """(way, end) of an active family decision, or (None, 0.0)."""
        entry = self._families.get(fam)
        if entry is not None and entry[1] > now:
            return entry
        return None, 0.0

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
            active_families = {family(site) for site in self._rows}
            self._families = {fam: entry for fam, entry in self._families.items()
                              if entry[1] > now and fam in active_families}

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
        fam, usual = family(name), self._place[1]
        now_check = time.monotonic()
        with self._lock:
            existing_way, existing_end = self._family_way(fam, now_check)
            is_renew = name in self._rows
            rep = next((row for site_key, row in self._rows.items() if family(site_key) == fam), None)
        if existing_way == usual and not is_renew and (rep is None or rep.server == server):
            direct = rep.direct if rep is not None else (None, 0)
            vpn = rep.vpn if rep is not None else (None, 0)
            with self._lock:
                if count != self._count or _covers(self.kept(), name):
                    return
                self._rows.pop(name, None)
                self._rows[name] = Found(name, usual, direct, vpn, server, int(time.time()), now_check, existing_end)
                self._trim_rows(usual)
            return

        async def ask(way):
            """One small visit of our own. A redirect is an answer: following it would ask a site that nobody has checked."""
            network, start = service.sites.network(port, (f'{self._login}-{way}',) * 2), time.monotonic()
            visit = await network.visit(name, 443, name, timeout=TIMEOUT)
            return judge(visit), round((time.monotonic() - start) * 1000)
        direct, vpn = await asyncio.gather(ask('direct'), ask('vpn'))
        if (usual == 'vpn' and direct[0] is None and vpn[0] == 'site_unreachable'
                and await service.sites._silent(port, login=(f'{self._login}-vpn',) * 2)):
            return                              # The server is silent altogether. That says nothing about this site.
        connection = service.connection
        if (count != self._count or connection.session is not session or not connection.steady()
                or session.loaded.first_login != self._login or server != self._server()):
            return                              # Something has changed on the way, and either answer may belong to it.
        now = time.monotonic()
        lasts = DOUBT if direct[0] is not None and vpn[0] is not None else LASTS
        with self._lock:
            if count != self._count or _covers(self.kept(), name):
                return
            existing_way, _ = self._family_way(fam, now)
            family_members = [site_key for site_key in self._rows if family(site_key) == fam]
            rollback = False
            if existing_way is not None and existing_way != usual:
                chosen_res = direct if existing_way == 'direct' else vpn
                if chosen_res[0] is None:
                    if is_renew and len(family_members) == 1:
                        way = better(usual, direct, vpn)
                        if usual == 'direct' and way == 'vpn' and direct[0] is None and self._stranger():
                            way = usual
                        rollback = way == usual
                    else:
                        way = existing_way
                else:
                    # One name of the family failed on the non-usual way: roll the whole family back to usual.
                    way = usual
                    rollback = True
            else:
                way = better(usual, direct, vpn)
                if usual == 'direct' and way == 'vpn' and direct[0] is None and self._stranger():
                    way = usual                         # Speed alone is no reason to show a stranger one more site.
            if usual == 'vpn' and not allowed and direct[0] in CLOSED:
                self._shut[fam] = now + LASTS
            if rollback:
                for site_key in family_members:
                    existing_row = self._rows[site_key]
                    self._rows[site_key] = Found(site_key, usual, existing_row.direct, existing_row.vpn,
                                                 existing_row.server, existing_row.at, existing_row.began, now + lasts)
            elif way != usual and (existing_way is None or existing_way == usual):
                for site_key in family_members:
                    if site_key != name and self._rows[site_key].way == usual:
                        self._rows.pop(site_key, None)
            self._rows.pop(name, None)
            self._rows[name] = Found(name, way, direct, vpn, server, int(time.time()), now, now + lasts)
            self._families[fam] = (way, now + lasts)
            self._trim_rows(usual)

    def _trim_rows(self, usual):
        while len(self._rows) > MAX_FIRST:  # The oldest one, and first those that go the usual way anyway.
            del self._rows[next((site for site, row in self._rows.items() if row.way == usual), next(iter(self._rows)))]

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
        fam = family(name)
        with first._lock:
            for site_key in [key for key in first._rows if key == name or family(key) == fam]:
                first._rows.pop(site_key, None)
            first._families.pop(fam, None)
            first._shut.pop(fam, None)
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
            fam = family(name)
            if not any(family(s) == fam for s in first._rows):
                first._families.pop(fam, None)
    return first.view()

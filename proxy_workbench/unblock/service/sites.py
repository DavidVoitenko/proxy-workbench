"""Do the sites that a person needs open through a node? Asked before the traffic goes there, and again later.

A node may answer a ping and still be useless: the site refuses its address, shows a captcha, or the
network cuts a download after 16-20 KB. So each site is really visited through the node with the real
core: TLS with a valid certificate, an ordinary page and enough bytes. The same code reads a page here
and in the diagnosis. An AI service is asked by its own rule from the service catalog, because its page may
open where the service refuses the country.
"""
from __future__ import annotations

import asyncio
import base64
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field, replace
import re
import secrets
import threading
import time
from urllib.parse import urlsplit

from proxy_workbench.proxies.checks import ai_services
from proxy_workbench.network import pace
from ..diagnosis import blocked_sites, diagnose_net
from ..connection import controller
from ..nodes import opens
from ..nodes.model import Node, UnblockError, host
from ..nodes.profile import _under, encrypted, proven, site_rules
from .first_round import Turns
from .jobs import Reported, blocking, job


MAX_SITES = 8
#: How long a result describes a node, and the time between two looks at a running connection.
FRESH, PERIOD, WEAK_PERIOD = 600.0, 300.0, 1200.0
WANT, FEW = 5, 3                    # nodes that are enough to start with, and too few to go on with
MANY = 30                           # longer lists are first reduced to the nodes that answer at all
_ENOUGH = 24                        # of them that answered are enough for a try with the sites
#: Seconds on top of a budget when servers answer and none of them has opened every site yet.
GRACE = 20.0
#: What a site says when the network has cut or swallowed the connection. Every other refusal is of the site itself.
_CUT = frozenset({None, 'throttled', 'site_unreachable'})
#: Many sites stand behind this company, and it refuses many servers of strangers: 140 of 375 that opened everything
#: else. A server through which it opens comes first.
BEHIND = 'www.cloudflare.com'
#: Servers that a site must have refused, without opening through any, before the fault is ours and not theirs.
_ALL_REFUSED = 6
_TOGETHER = 6                       # visits at once through one node: a free proxy drops more than that
_TLS = frozenset({'untrusted', 'mismatch', 'expired', 'not_tls'})
_LOCATION = re.compile(r'(?m)^loc=([A-Z]{2})\r?$')
_SERVICES = {'instagram': 'www.instagram.com', 'reddit': 'www.reddit.com', 'google_search': 'www.google.com'}
_BY_HOST = {name.removeprefix('www.'): ident for ident, name in _SERVICES.items()}
_SEARCH = diagnose_net.Ask('/search?q=weather', find=re.compile(
    r'^(?:https?://(?:[a-z0-9-]+\.)*google\.[a-z]{2,}(?:\.[a-z]{2})?)?/sorry(?:[/?]|$)'
    r'|unusual traffic from your computer network|our systems have detected unusual traffic'
    r'|id=["\']captcha-form["\']|докажите, что вы человек|необычный трафик'
    r'|verify you are human|prove you(?:\'re| are) human', re.I))


def _site_id(site):
    return _BY_HOST.get(site.removeprefix('www.'), site)


def main_sites(sites, countries):
    """Temporary cores send every site to the candidate, including sites reserved for another exit."""
    for names in (sites, blocked_sites.SITES):
        if found := tuple(name for name in names if not _under(name, countries)):
            return found
    raise UnblockError('sites_not_open')


def typed(text):
    """The host in what a person typed or copied from a browser: `https://example.org/page` is `example.org`."""
    text = text.strip()
    name = re.split('[/?#]', re.sub('^[^/?#]*://', '', text))[0].rpartition('@')[2]
    return host(re.sub(r'^([^:]+|\[.+]):\d{1,5}$', r'\1', name))


def clean(sites):
    """Site names from what a person typed: an address of a page is fine, a repeated site counts once.

    `chatgpt` stands for its site and `ai` for all AI services. They do not count against `MAX_SITES`.
    """
    found = {}
    for text in sites:
        if (short := ai_services.expand(text)) is not None:
            found.update(dict.fromkeys(short))
            continue
        from .one_site import fit_more
        if (media := fit_more.expand(text)) is not None:
            found.update(dict.fromkeys(media))
            continue
        name = _SERVICES.get(text.strip().lower()) or typed(text).rstrip('.').lower()
        if '.' not in name or name.rpartition('.')[2].isdigit() or ':' in name:
            raise UnblockError('invalid_domain')
        found[name] = None
    if sum(ai_services.service(name) is None for name in found) > MAX_SITES:
        raise UnblockError('too_many_sites')
    return list(found)


@dataclass(frozen=True)
class Seen:
    """The sites through one node: name -> None when it opened, else a code."""

    node: Node
    sites: dict = field(default_factory=dict)
    behind: bool | None = None          # Whether `BEHIND` opened. It is no condition, only a better place.
    place: str | None = None            # The country in which sites see it. Asked only when one is `wanted`.
    wanted: str = ''
    exit: str | None = None             # Why its exit does not hide the address, when that is promised.
    address: tuple = ()                 # Private: what sites see behind it, in brackets when somebody has asked.

    @property
    def ok(self):
        return bool(self.sites) and not any(self.sites.values()) and not self.elsewhere and self.exit is None

    @property
    def elsewhere(self):
        """Not in the country that was asked for. A title is a claim, so a stranger has to be seen there."""
        return bool(self.wanted) and self.place != self.wanted and (
            self.place is not None or self.node.source == 'public')


class Through(diagnose_net.Network):
    """The visits of the diagnosis through a local port of the core. The server resolves the names."""

    stream = diagnose_net._Stream

    def __init__(self, port, login=None):
        self._port, self._login = port, login

    async def _open(self, ip, port, timeout):
        target, extra = f'{ip}:{port}', ''
        if self._login:
            extra = f'Proxy-Authorization: Basic {base64.b64encode(":".join(self._login).encode()).decode()}\r\n'
        try:
            async with asyncio.timeout(timeout):
                reader, writer = await asyncio.open_connection(controller.LOOPBACK, self._port)
                try:
                    writer.write(f'CONNECT {target} HTTP/1.1\r\nHost: {target}\r\n{extra}\r\n'.encode())
                    await writer.drain()
                    head = await reader.readuntil(b'\r\n\r\n')
                    if head.split(None, 2)[1:2] != [b'200']:
                        raise ConnectionResetError
                except BaseException:
                    writer.close()
                    raise
                return 'ok', self.stream(reader, writer)
        except (OSError, EOFError, asyncio.LimitOverrunError) as exc:
            return diagnose_net._socket_outcome(exc) if isinstance(exc, OSError) else 'reset', None


class Witness(diagnose_net.Network):
    """The ordinary network, and whether any site has answered in it. For a look that does not end in time."""

    def __init__(self):
        self.answered, self._dates = False, set()

    async def visit(self, *args, **options):
        found = await super().visit(*args, **options)
        self.answered = self.answered or found.tls == 'ok'
        if found.tls == 'expired':
            self._dates.add(args[2] if len(args) > 2 else args[0])
        return found

    @property
    def dated(self):
        """Whether certificates of several sites are good except for their dates: then the clock here is wrong."""
        return len(self._dates) >= 2 and not self.answered


def judge(visit):
    """None when the site opened, else what a person gets instead."""
    page = visit.http
    if visit.tcp != 'ok' or visit.tls != 'ok':
        return 'tls_intercepted' if visit.tls in _TLS else 'site_unreachable'
    if page is None or not page.status:
        return 'site_unreachable'
    if page.block_page:
        return 'block_page'
    if page.captcha:
        return 'site_captcha'
    if page.status == 429:
        return 'site_rate_limited'
    if page.status in (401, 403, 407, 451):
        return 'site_refused'
    if page.status >= 500:
        return 'site_error'
    # `sample`: more came than was asked for. Everything else stopped in the middle.
    return None if page.outcome in ('complete', 'sample') else 'throttled'


async def look(network, site, timeout):
    """Open one site like a browser: a redirect to another host is followed."""
    name, code = site, 'site_unreachable'
    for _ in range(3):
        search = _site_id(name) == 'google_search'
        visit = await network.visit(name, 443, name, timeout=timeout, **({'ask': _SEARCH} if search else {}))
        code = judge(visit)
        if search and (code is None or code in blocked_sites.REFUSALS) and visit.http is not None and visit.http.found:
            return 'site_captcha'
        target = visit.http.target if code is None else None
        if target is None or target[0] == name or target[1] != 443:
            break
        name = target[0]
    return code


async def _asked(network, preset, index, timeout):
    """One probe of an AI service: None when it answered as it does where it works."""
    probe = preset.probes[index]
    url, find = urlsplit(probe.url), ai_services.pattern(preset, index)
    path = url.path + ('?' + url.query if url.query else '')
    code = None
    for method in dict.fromkeys((probe.method, 'GET')):
        visit = await network.visit(url.hostname, 443, url.hostname, timeout=timeout,
                                    ask=diagnose_net.Ask(path, method, find))
        page = visit.http
        if visit.tls != 'ok' or page is None or not page.status or page.block_page:
            return judge(visit)
        code = ai_services.verdict(preset, probe, page.status, page.found, challenge=page.captcha)
        if code == 'site_unclear' and page.outcome not in ('complete', 'sample'):
            return 'throttled'
        if code != 'site_refused':
            break                               # Only a page says whether the address or the country is refused.
    return code


async def exit_country(network, timeout):
    """The country of the address that sites see, or None."""
    probe = ai_services.catalog().preset(ai_services.TRACE).probes[0]
    url = urlsplit(probe.url)
    for _ in range(2):
        visit = await network.visit(url.hostname, 443, url.hostname, timeout=timeout,
                                    ask=diagnose_net.Ask(url.path, find=_LOCATION))
        if visit.http is not None and visit.http.found:
            return visit.http.found
    return None


async def _service(network, preset, timeout, country):
    """An AI service: its own answers, then its published list where the answers do not name the country."""
    for index in range(len(preset.probes)):
        code = await _asked(network, preset, index, timeout)
        if code is not None:
            return code                         # The service has refused: it is not asked any more.
    if preset.access.outside_decides:
        where = await country()
        return 'site_unclear' if where is None else 'site_country' if where in preset.access.outside else None
    return None


async def visits(network, sites, timeout, found=None):
    """All sites at once. What stopped in the middle is asked again: one lost packet is not a verdict."""
    gate, trace = asyncio.Semaphore(_TOGETHER), []

    async def country():
        if not trace:
            trace.append(asyncio.ensure_future(exit_country(network, timeout)))
        return await trace[0]

    async def ask(site):
        preset = ai_services.service(site)
        from .one_site import fit_more
        media = None if preset is not None else fit_more.media_service(site)
        async with gate:
            if preset is not None:
                return await _service(network, preset, timeout, country)
            if media is not None:
                return await fit_more.check_media(network, media, timeout)
            return await look(network, site, timeout)

    async def one(site):
        code = await ask(site)
        if code in ('throttled', 'site_error'):
            code = await ask(site)
        if found is not None:
            found(site, code)
        return site, code
    try:
        return dict(await asyncio.gather(*map(one, sites)))
    finally:
        for task in trace:
            task.cancel()


def row(site, ok, code):
    """A line for the page. The one of an AI or media service carries its id."""
    preset = ai_services.service(site)
    if preset is not None:
        return dict(site=site, ok=ok, code=code, service=preset.preset_id)
    from .one_site import fit_more
    media = fit_more.media_service(site)
    return dict(site=site, ok=ok, code=code, **({} if media is None else dict(service=media.id)))


def _how(seen):
    """What the connections to the server came to. Another code than silence is an answer that passed it."""
    return 'silent' if set(seen.sites.values()) <= {'site_unreachable'} else 'open'


class _Scan(controller._Scan):
    """The temporary cores of the ordinary test, with a visit of each site in the place of a ping."""

    def __init__(self, cores, sites, *, timeout, want, dns, cancelled, on_result, on_site, network, country='',
                 hidden=None, hidden_async=None, first=False, warm_core=None, phase_timer=None):
        super().__init__(cores, url=controller.TEST_URL, timeout=timeout, want=want, parallel=12, dns=dns,
                         cancelled=cancelled, on_result=on_result, warm_core=warm_core)
        self.sites, self.on_site, self.network, self.country = sites, on_site, network, country
        self.hidden = hidden                # What `service_exit` says about (node, port, login), or None when nobody asks.
        self.hidden_async = hidden_async
        self.first = bool(first)
        self.calm = False                   # Somebody uses the line meanwhile.
        self.began = self.greeted = None    # Called when the core is ready to ask, and when a server has greeted a site.
        self.phase_timer = phase_timer
        self.trial_options = None

    def _proxies(self, users, nodes):
        from ..nodes import profile
        proxies = super()._proxies(users, nodes)
        if options := self.trial_options:
            for proxy, node in zip(proxies, nodes):
                profile.trial_proxy(proxy, node, options)
            if options.fragment:
                proxies.append(dict(name=profile.DESYNC, type='socks5', server=controller.LOOPBACK,
                                    port=options.desync_port, udp=False))
        return proxies

    def _run(self, core, nodes):
        from . import fast as service_fast
        password = secrets.token_urlsafe(24)
        named = self._load(core, nodes, password)
        port = controller._free_port()
        core.listen(port)
        turns = Turns(greeted=self.greeted) if self.first or self.calm else None
        if self.began is not None:
            self.began()

        def look(user, node):
            more = [BEHIND] if node.source == 'public' and BEHIND not in self.sites else []
            network = self.network(port, (user, password))
            if turns is not None:
                network = turns.paced(network, node.key)
            use_concurrent = service_fast.CONCURRENT_EXIT_PROOF and (self.hidden_async is not None or self.first)
            if use_concurrent:
                hidden_coro = None
                if self.hidden_async is not None:
                    hidden_coro = lambda: self.hidden_async(node, port, user, password)
                elif self.hidden is not None:
                    hidden_coro = lambda: asyncio.to_thread(self.hidden, node, port, user, password)
                found, behind, place, code, seen = asyncio.run(service_fast.probe_node_async(
                    network,
                    self.sites,
                    site_timeout=self.timeout,
                    on_site=lambda site, status: self.on_site(node, site, status),
                    check_behind=bool(more),
                    behind_host=BEHIND,
                    behind_timeout=service_fast.FIRST_BEHIND_TIMEOUT if self.first else self.timeout,
                    hidden_async=hidden_coro,
                    country=self.country,
                    first=self.first,
                    phase_timer=self.phase_timer,
                ))
                sites = {site: found[site] for site in self.sites}
                return Seen(node, sites, behind, place, self.country, code, seen)
            place, code, seen = None, None, ()
            found = asyncio.run(visits(network, [*self.sites, *more], self.timeout,
                                       lambda site, code: site in self.sites and self.on_site(node, site, code)))
            sites = {site: found[site] for site in self.sites}
            if not any(sites.values()):
                if self.hidden is not None:
                    address, code = self.hidden(node, port, user, password)
                    place, seen = getattr(address, 'country', None), (address,)
                if self.country and place is None:
                    place = asyncio.run(exit_country(network, self.timeout))
            return Seen(node, sites, found[BEHIND] is None if more else None, place, self.country, code, seen)

        def work(user):
            # The core opens one connection to the server for each site.
            node = named[user]
            self.spoken[node.key] = node
            try:
                return pace.through_core(lambda: look(user, node), node.server, _how, self.stopped,
                                         len(self.sites) + bool(self.country or self.hidden or self.hidden_async))
            finally:
                if turns is not None:
                    turns.over(node.key)
        controller.measure(list(named), work, parallel=self.parallel, stopped=self.stopped, found=self.found,
                           serial_key=lambda user: controller._wg_key(named[user]), stop_event=self._stop_event)


    def found(self, result):
        # A server that is refused by half of the web does not count towards the goal while others are left.
        if getattr(result, 'behind', None) is False and result.ok:
            with self._lock:
                if not self.stopped() and result.node.key not in self.results:
                    self.want += self.want < 3 * WANT
                    self.few += bool(self.few)
        super().found(result)


class Sites:
    """What is known about the sites and nodes of one service. Kept in memory: it is true here and now only."""

    network, direct = Through, diagnose_net.Network     # A test brings its own certificates.
    clean = staticmethod(clean)

    def __init__(self, service):
        self._service, self._lock = service, threading.Lock()
        self._period = PERIOD
        self._arrivals = None, {}              # Only the last parallel check, never a history of visited sites.
        self._known, self._sites = {}, ()       # (network, node key) -> (time, {site: code})
        self._country = ''                      # Where a node has to come out, or nowhere special.
        self._hidden = None                     # Asks where it comes out, when the address has to stay hidden.
        self._settings_for_scan = None
        self._first_round = self._calm = False
        self._few = 0                           # So many servers are enough once no other one answers, see `controller`.
        self._behind = {}                       # node key -> whether `BEHIND` opened
        self._delays = {}                       # node key -> measured ms from the latest narrow scan
        self._before = {}                       # id -> place of those that opened these sites on other days, see `opened`
        self._refused, self._deaf = {}, set()   # site -> nodes that it refused, and sites that refuse everybody
        self._declined = {}                     # (server, site) -> expiry, only an ordering hint between presses
        self._rows, self._looks = {}, 0         # What the page shows: {site: [ok, code]}
        self._held = None                       # The same while another way is being tried, see `aside`.
        self.done = self.total = 0
        self._answers = False                   # In this look some server has answered.
        self._heard = threading.Event()         # And has greeted a site, which comes before.
        self._asking = None                     # Since when they are asked. The start of a core is not their silence.
        self._due, self._task = 0.0, None
        self._soon = False                      # Somebody has asked for the next look, so a change of the servers does not end that.

    @property
    def busy(self):
        """Whether servers are being looked at. A cancelled look may end beside the next one."""
        return self._looks > 0

    # Rows for the page

    def rows(self):
        with self._lock:
            rows = self._rows if self._held is None else self._held
            return [row(site, ok, code) for site, (ok, code) in rows.items()]

    @contextmanager
    def aside(self):
        """Try another way while the present one works. A failure must not look like one of the present way."""
        with self._lock:
            self._held = before = dict(self._rows)
        try:
            yield
        except BaseException:
            with self._lock:
                self._rows = before
            raise
        finally:
            self._held = None

    def about(self, node, place):
        """The same rows for one node of the list, or None when nobody has looked. `place` is the present network."""
        known = self._recent(node, place)
        return known and [row(site, code is None, code) for site, code in known.items()]

    def reset(self, sites=()):
        with self._lock:
            self._rows = {site: (None, None) for site in sites}

    def forget(self, sites):
        """Drop the refusals and start with empty rows: a site or a node may work again."""
        self._known = {key: row for key, row in list(self._known.items()) if not any(row[1].values())}
        self.reset(sites)

    def clear(self):
        """Forget everything: another network, or a way that has just died."""
        self._known, self._refused = {}, {}
        self._arrivals = None, {}

    def again(self, node):
        """This node leaves from another address now, so what its sites have said is old."""
        self._known.pop((self._service.network(), node.key), None)
        with self._lock:
            self._declined = {pair: end for pair, end in self._declined.items() if pair[0] != node.key}

    def drop(self, nodes, code='site_unreachable'):
        """These nodes have passed and must not be chosen any more."""
        for node in nodes:
            if (found := self._recent(node)) is not None and not any(found.values()):
                self.keep(node, dict.fromkeys(self._sites, code))

    def refuse(self, node, code):
        """It may open every site. It does not keep what was promised."""
        if self._sites:
            self.keep(node, dict.fromkeys(self._sites, code))

    def show(self, sites, found):
        """Rows of a way that has no node."""
        with self._lock:
            self._rows = {site: (found[site] is None, found[site]) for site in sites}

    def soon(self, seconds):
        """Look at the running connection after that time and not in five minutes."""
        self._due, self._soon = time.monotonic() + seconds, True

    def _show(self, found):
        """Show the best candidate so far: the one that opened most of the sites."""
        with self._lock:
            if set(found) == set(self._rows) and sum(code is None for code in found.values()) >= sum(
                    ok is True for ok, _ in self._rows.values()):
                self._rows = {site: (found[site] is None, found[site]) for site in self._rows}

    # Results

    def _recent(self, node, place=None):
        """The system is asked for the network each time, so a long list brings its own `place`."""
        at, found = self._known.get((self._service.network() if place is None else place, node.key), (0.0, None))
        return found if found and time.monotonic() - at < FRESH and tuple(found) == self._sites else None

    def ours(self, settings):
        """The sites that a way has to open. Those that the person has named stay. The others are our choice.

        A site of ours that refuses whoever asks says something about our question and nothing about the servers, so
        a spare one takes its place. Once it was the rule of Wikipedia against nameless programs, and no Linux computer
        could connect any more.
        """
        needed = tuple(settings['needed'])
        if settings.get('must_open') or not self._deaf.intersection(needed):
            return needed
        spare = [site for site in blocked_sites.SPARE if site not in self._deaf]
        kept = [site for site in needed if site not in self._deaf]
        return tuple([*kept, *spare][:len(needed)])

    def lenient(self, settings, found):
        """Without a server a refusal of a site of ours is an answer: the network has let the question through."""
        if settings.get('must_open'):
            return found
        return {site: None if code in blocked_sites.REFUSALS else code for site, code in found.items()}

    def suspects(self):
        """Sites that have refused every server so far, and enough of them."""
        return [site for site, nodes in list(self._refused.items())
                if nodes and len(nodes) >= _ALL_REFUSED and site not in self._deaf]

    def _hear(self, settings):
        """Whether a site that refuses every server refuses this computer as well. Blocks. True when `ours` has changed."""
        found = self.suspects()
        if (not found or settings.get('must_open') or self._service.promise.closed_wish()
                or self._service.guard.holds or settings.get('kill_switch') or settings.get('hide_address')
                or settings.get('shield', 'one') != 'one' or settings.get('site_countries')):
            return False
        direct = asyncio.run(visits(self.direct(), found, 6.0))
        for site in found:
            if direct[site] is None:            # It opens here, so it does look at the address of a server.
                self._refused[site] = None
            else:
                self._deaf.add(site)
        return bool(self._deaf.intersection(found))

    def note(self, node, found):
        """Only an explicit refusal counts. A fresh success cancels it immediately."""
        with self._lock:
            end = time.monotonic() + FRESH
            for site, code in found.items():
                pair = node.key, _site_id(site)
                if code is None or code in blocked_sites.REFUSALS:
                    self._declined.pop(pair, None)
                if code in blocked_sites.REFUSALS:
                    self._declined[pair] = end
            while len(self._declined) > 2000:
                del self._declined[next(iter(self._declined))]

    def declined(self, sites):
        wanted, now = set(map(_site_id, sites)), time.monotonic()
        with self._lock:
            return {key for (key, site), end in self._declined.items() if end > now and site in wanted}

    def keep(self, node, found):
        found = {site: found.get(site, 'site_unreachable') for site in self._sites}
        self.note(node, found)
        for site, code in found.items():
            if code is None:
                self._refused[site] = None      # It has opened through somebody. Its refusals are about servers.
            elif code in blocked_sites.REFUSALS and self._refused.setdefault(site, set()) is not None:
                self._refused[site].add(node.key)
        self._known[self._service.network(), node.key] = time.monotonic(), found
        while len(self._known) > 2000:
            del self._known[next(iter(self._known))]

    def wanted(self, settings):
        if settings.get('ladder'):              # `service_auto` also watches a way without a server.
            return self.ours(settings)
        return () if settings.get('without_server') else tuple(settings.get('must_open') or ())

    def passed(self, node):
        """Whether every site opened through the node at its last look in this network, however long ago."""
        _, found = self._known.get((self._service.network(), node.key), (0.0, None))
        return found is not None and not any(found.values())

    def asked(self):
        """The sites that the looks at this connection ask through it."""
        return self._sites

    def active_paths(self, sites=()):
        session = self._service.connection.session
        paths = session.site_paths() if session is not None and hasattr(session, 'site_paths') else {}
        options = getattr(session, 'loaded', None)
        if sites and (rules := site_rules(options)):
            paths = dict(paths)
            countries = session.country_exits() if hasattr(session, 'country_exits') else {}
            pins = session.pin_exits() if hasattr(session, 'pin_exits') else set()
            for site in sites:
                for suffix, (code, ident) in rules.items():
                    if _under(site, (suffix,)):
                        target = countries.get(code) if code else ident
                        paths[site] = target if not ident or ident == target and ident in pins else None
                        break
        return paths

    def _by_server(self, current, paths, found):
        results = {}
        for site, code in found.items():
            if ident := paths.get(site, current['id']):
                results.setdefault(ident, {})[site] = code
        return [(self._service.find(ident), answers) for ident, answers in results.items()]

    def checked_pair(self, nodes):
        place = self._service.network()
        return len(nodes) >= 2 and all((seen := self._recent(node, place)) and not any(seen.values()) for node in nodes[:2])

    def paths(self, nodes, wanted):
        """The first successful answer for each requested site, among two servers that passed every check."""
        pair = nodes[:2]
        place, arrivals = self._arrivals
        if not wanted or not self.checked_pair(pair):
            return ()
        if place != self._service.network():
            arrivals = {}                       # A live route can outlast the comparison that chose it.
        previous = self.active_paths()
        ids = [node.key[:16] for node in pair]
        paths = []
        for name in wanted[:MAX_SITES]:
            if previous.get(name) in ids:
                paths.append(name + '>' + previous[name])
            elif all((name, ident) in arrivals for ident in ids):
                paths.append(name + '>' + min(ids, key=lambda ident: arrivals[name, ident]))
        return tuple(paths)

    def _nearest(self, nodes, wanted_country=None, *, sites=None):
        """Local refusals last. Where the robot has results, prefer countries where all services opened."""
        sites = self._sites if sites is None else sites
        services = ai_services.chosen(sites)
        optional = set(map(_site_id, sites)).intersection(_SERVICES)
        refused = self.declined(sites)
        opens_doc = self._service.opens.current() if services or optional else None
        optional.intersection_update(item['id'] for item in (opens_doc or {}).get('services', ()))
        if not (services or optional):
            return sorted(nodes, key=lambda node: node.key in refused) if refused else nodes
        from . import countries as service_countries
        country = self._country if wanted_country is None else wanted_country

        def key(node):
            code = service_countries.of(self._service, node)
            if type(code) is not str:
                code = None
            place = ai_services.country_place(services, code, opens_doc) if services else 0
            for service in optional:
                state = opens.service_state(opens_doc, service, code)
                place = max(place, 0 if state == 'opened' else 2 if state == 'refused' else 1)
            return node.key in refused, bool(country) and code != country, place

        return sorted(nodes, key=key)

    def steady(self, settings):
        """Settings that keep one address while it works: AI services end sessions whose address keeps changing."""
        return dict(strategy='fallback', steady_ai=True) if settings['strategy'] == 'auto' and ai_services.chosen(
            settings['must_open']) else {}

    # Before a start

    def choose(self, nodes, settings, options, stopped, *, first=True, budget=None, want=WANT, silent=None,
               calm=False):
        """The nodes through which every site opens. Blocks. Raises `sites_not_open` when there is none.

        `budget` is a time limit in seconds: what has passed by then is enough. `silent`: when no server at all has
        greeted a site so many seconds after the question the look ends, because others wait for their turn. `calm`: the
        person uses the line meanwhile, so the servers load their pages one after another.
        """
        from . import fast as service_fast
        sites = self.wanted(settings)
        reserved = site_rules(options)
        self._sites = sites = main_sites(sites, reserved) if reserved else sites
        self._country = settings.get('country', '') if settings.get('ladder') else ''
        self._settings_for_scan = settings
        self._first_round, self._calm = bool(first), calm
        self._hidden = self._service.exits.beside_the_sites(settings)
        # A first working server can carry traffic while the watch looks for backups.
        self._few = (2 if getattr(options, 'two_paths', False) else 1) if first and budget is not None else 0
        chosen, stars = self._service.private.get('selected'), self._service.private.get('stars', {})
        # Approved addresses go first under limits, and servers that check their certificate where somebody reads
        # along. Both say more than the kind of a server.
        ordered = (settings.get('only') == 'reserve' or bool(self._service.limits())
                   or 'tls_intercepted' in getattr(self._service.recent(), 'codes', ()))
        keep_order = ordered or (settings['strategy'] in ('fallback', 'manual') and not settings.get('ladder'))
        ranked = self._service.ranked(nodes, settings)
        if not keep_order:
            hours = self._service.hours.order()
            country_ranks = self._service.country_hours.order() if service_fast.COUNTRY_HOUR_ORDER else {}
            if hours or country_ranks:
                from . import countries as service_countries
                ranked.sort(key=lambda node: (
                    hours.get(node.key[:16], 0),
                    country_ranks.get(service_countries.of(self._service, node), 0) if country_ranks else 0,
                ))
        nodes = self._nearest(ranked, wanted_country=settings.get('country', ''))
        self._before = before = self._service.opened.order(sites) if settings.get('must_open') else {}
        nodes.sort(key=lambda node: before.get(node.key[:16], len(before)))
        nodes.sort(key=lambda node: node.key[:16] not in stars)
        if refused := self.declined(sites):
            nodes.sort(key=lambda node: node.key in refused)
        nodes.sort(key=lambda node: node.key[:16] != chosen)
        place = self._service.network()
        good = [node for node in nodes if (found := self._recent(node, place)) and not any(found.values())]
        rest = [node for node in nodes if self._recent(node, place) is None]
        captured = self._service.connection.captured() and not first
        if (getattr(options, 'two_paths', False) and settings.get('must_open') and not captured
                and (not settings.get('ladder') or budget is not None) and good and len(good) + len(rest) >= 2
                and not self.paths(good, settings['must_open'])):
            # A cached success from ordinary mode says nothing about which path answered first.
            good, rest = [], [*good, *rest]
        if chosen and rest and rest[0].key[:16] == chosen:
            need = max(1, want - len(good))
        else:
            need = want - len(good)
        if settings.get('ladder') and good and budget is None:
            need = 0                            # The ladder has just tested them. More are looked for later.
        if first or not good:
            self.reset(sites)
        for node in good[:1]:
            self._show(self._recent(node))
        # Temporary cores inside a whole-computer VPN would measure that VPN and not the node.
        if captured and not good and settings.get('ladder'):
            good = rest[:20]                    # Nothing can be tested beside this VPN. The look through it follows.
        if need > 0 and rest and not captured:
            with self._lock:
                self._looks += 1
            try:
                end, self._answers = None if budget is None else time.monotonic() + budget, False
                self._asking = None
                self._heard.clear()

                def over():
                    if silent is not None and self._asking is not None and not self._heard.is_set() and (
                            time.monotonic() > self._asking + silent):
                        return True
                    # A filter that lets few servers through needs more tests than an open network.
                    return stopped() or end and time.monotonic() > end + (min(GRACE, budget) if self._answers else 0)
                named = bool(settings.get('must_open'))
                found = self._look(rest, sites, options, lambda: over() or not named and self.suspects(), need, in_order=ordered)
                if not found and not over() and self._hear(settings):
                    # One of our own sites refuses everybody. The servers that opened the others come first now.
                    known = {node.key: self._recent(node, place) or {} for node in rest}
                    rest.sort(key=lambda node: sum(code is None for code in known[node.key].values()), reverse=True)
                    self._sites = sites = self.wanted(settings)
                    self.reset(sites)
                    found = self._look(rest, sites, options, over, need, in_order=True)
                good += found
            finally:
                with self._lock:
                    self._looks -= 1
                # For another day. Who comes out in the wrong place has a code of his own here, and is not learned.
                self._service.opened.learn([(node, seen) for node in rest if (seen := self._recent(node, place))])
        if stopped():
            raise UnblockError('cancelled')
        if settings['strategy'] == 'manual' and chosen:
            good = [node for node in good if node.key[:16] == chosen]
        if not good:
            codes = {code for node in nodes for code in (self._recent(node, place) or {}).values()}
            for code in ('address_visible', 'address_unknown'):
                if code in codes:               # The sites have opened through it. That is the nearest miss.
                    raise UnblockError(code)
            # In a network with an approved list only an address on that list helps: the wizard explains it.
            raise Reported('sites_not_open', 'whitelist_only' if self._service.limits() else
                           'site_refuses_all' if settings.get('must_open') and self.suspects() else None)
        order = {node.key: index for index, node in enumerate(nodes)}
        good.sort(key=lambda node: (node.key[:16] not in stars, self._behind.get(node.key) is False, order[node.key]))
        better = [node for node in good if self._behind.get(node.key) is not False or node.key[:16] in stars]
        # The core takes the fastest of those it gets, so the lesser ones go along only when there is no choice.
        found = better if len(better) >= min(FEW, want) else good
        if settings.get('checked_only'):
            local_tools = {tool.node.key for tool in list(self._service.tools.values()) if tool.node is not None}
            checked = [node for node in found if proven(node) or node.key in local_tools]
            if not checked:
                raise Reported('sites_not_open', None)
            found = checked
        checked = [node for node in found if proven(node)]
        unchecked = [node for node in found if not proven(node)]
        if checked and unchecked:
            checks = {entry.node.key: entry.check for entry, _ in self._service.entries()}
            def delay_of(node):
                row = checks.get(node.key)
                return row['delay'] if row and row.get('ok') and type(row.get('delay')) is int else None
            c_delays = [d for d in (delay_of(n) for n in checked) if d is not None]
            u_delays = [d for d in (delay_of(n) for n in unchecked) if d is not None]
            if not (c_delays and u_delays and min(u_delays) + controller.UNVERIFIED_PENALTY_MS < min(c_delays)):
                found = checked
            else:
                found = sorted(found, key=lambda node: ((delay_of(node) or 0) + (0 if proven(node) else controller.UNVERIFIED_PENALTY_MS),
                                                        not proven(node), order[node.key]))
        # Spread public nodes of similar speed using this device's seed while keeping stars, pinned and own exact.
        if self._delays:
            from ..nodes import spread
            seed = self._service.spread_seed()

            def worth(node):
                return self._delays[node.key] + (0 if proven(node) else controller.UNVERIFIED_PENALTY_MS)

            fixed = [node for node in found if node.source == 'personal' or node.key[:16] in stars or node.key[:16] == chosen]
            public_front = [node for node in found if node not in fixed and self._behind.get(node.key) is not False and node.key in self._delays]
            public_back = [node for node in found if node not in fixed and self._behind.get(node.key) is False and node.key in self._delays]
            public_rest = [node for node in found if node not in fixed and node.key not in self._delays]
            found = [
                *fixed,
                *spread.order_by_speed(public_front, worth, lambda node: node.key, seed),
                *spread.order_by_speed(public_back, worth, lambda node: node.key, seed),
                *public_rest,
            ]
        # A stranger's server without a proof of its own could be anybody on the way. It is for want of another one.
        found = [node for node in found if node.source == 'personal' or encrypted(node)] or found
        if getattr(options, 'two_paths', False) and (paths := self.active_paths()):
            winners = {paths[site] for site in sites if site in paths}
            found.sort(key=lambda node: node.key[:16] not in winners)
        return tuple(found)

    def _asks(self):
        self._asking = self._asking or time.monotonic()

    @contextmanager
    def _noted(self, spoken):
        """These servers have seen the address of this computer, however the look at them ends."""
        try:
            yield
        finally:
            self._service.shield.met.ask(list(spoken.values()))

    def _look(self, nodes, sites, options, stopped, want, in_order=False):
        from ..nodes import profile
        from ..connection import runtime
        from . import countries as service_countries
        partial, counting = {}, True
        arrivals = {} if getattr(options, 'two_paths', False) else None
        if arrivals is not None:
            self._arrivals = self._service.network(), arrivals
        arrival_order = 0
        places, country, stars = {}, self._country, self._service.private.get('stars', {})

        def site(node, name, code):
            nonlocal arrival_order
            self._answers = self._answers or code is None       # Somebody is about to pass, so the time is not over yet.
            if arrivals is not None and code is None:
                with self._lock:
                    arrival_order += 1
                    arrivals[name, node.key[:16]] = time.monotonic_ns(), arrival_order
            found = partial.setdefault(node.key, {})
            found[name] = code
            if len(found) == len(sites):
                self._show(found)

        def done(row):
            self.done += counting
            if isinstance(row, Seen):
                if row.place is not None:
                    places[row.node.key[:16]] = row.place
                self.keep(row.node, row.sites)
                if row.address:                 # Not of those that were cut off because the search had enough.
                    self._service.exits.keep((row.node,), *row.address)
                if row.exit or row.elsewhere:   # The sites have opened, and not as it was asked for.
                    self.keep(row.node, dict.fromkeys(sites, row.exit or 'other_country'))
                if country and not row.ok:
                    self._service.lists.note([row.node])
                if row.behind is not None:
                    self._behind[row.node.key] = row.behind
            else:                               # The core itself did not take the key.
                self.keep(row.node, dict.fromkeys(sites, row.code or 'invalid'))

        dns = None
        self.done, self.total = 0, len(nodes)
        self._delays = {}
        with suppress(UnblockError):            # The servers are found the way the connection will find them.
            probe_options = replace(options, lan=False) if options.lan else options
            dns = runtime.Session._resolver(profile.build(nodes, probe_options, mixed_port=1, control_port=2, secret='-'))
        spoken = {}
        from . import fast as service_fast
        first = bool(getattr(self, '_first_round', False))
        weak = getattr(options, 'weak_link', False)
        short = first and not weak and service_fast.SHORT_FIRST_ROUND
        hidden_async = (
            self._service.exits.beside_the_sites_async(self._settings_for_scan, first=short)
            if self._settings_for_scan is not None and service_fast.CONCURRENT_EXIT_PROOF
            else None
        )
        phase_timer = getattr(self._service.auto, '_phases', None)
        with self._noted(spoken), controller.Cores(self._service.data) as cores:
            scan_timeout = 12.0 if weak else (service_fast.FIRST_SITE_TIMEOUT if short else 8.0)
            scan = _Scan(cores, list(sites), timeout=scan_timeout, want=want,
                         dns=dns, cancelled=stopped, on_result=done,
                         on_site=site, network=self.network, country=country, hidden=self._hidden,
                         hidden_async=hidden_async, first=short, warm_core=self._service.warm,
                         phase_timer=phase_timer)
            scan.greeted, scan.began, scan.calm = self._heard.set, self._asks, self._calm
            if getattr(options, 'trial', ()):
                scan.trial_options = options
            scan.spoken, scan.few = spoken, self._few
            if scan.few:
                scan.quiet = 0.0 if (scan.few == 1 and short) else .2

            def nearer(node):                   # The favourites first, then those that are said to be in the country.
                return node.key[:16] not in stars, bool(country) and service_countries.of(self._service, node) != country
            try:
                if len(nodes) > MANY:
                    counting = False            # The servers that are tested first are the longer list.
                    self._narrow(sorted(nodes, key=nearer), scan, cores, dns, in_order, nearer, weak)
                else:
                    self._open(nodes, scan)
            finally:
                service_countries.seen(self._service, places)
            return [row.node for row in scan.results.values() if row.ok]

    @staticmethod
    def _open(nodes, scan):
        for start in range(0, len(nodes), 48):
            if scan.stopped():
                break
            scan.run(nodes[start:start + 48])

    def _narrow(self, nodes, scan, cores, dns, in_order, nearer, weak):
        """A long list in parts: who answers at all goes on to the sites at once, before the next part is tested.

        The first part is a look at a few servers of every kind. The kinds that pass here come more often after it.
        """
        from ..diagnosis import passing
        from . import fast as service_fast
        from . import countries as service_countries
        memory, url = self._service.passing, {}
        looked, before = [], memory.companies()
        if 'test_url' in self._service.extra:
            url = {'url': self._service.extra['test_url']}
        if weak:
            url['timeout'] = 12.0

        def tested(row):
            self.done += 1
            self._answers = self._answers or row.ok
        # Those that have opened the sites on another day are among the first, whatever their kind is.
        selected = self._service.private.get('selected')
        refused = self.declined(self._sites)
        chosen = [node for place, node in enumerate(nodes) if node.key[:16] == selected and not place
                  or node.key[:16] in self._before and node.key not in refused and not nearer(node)[1]]
        left, part = list(nodes), nodes[:passing.FIRST] if in_order else memory.first(nodes, chosen)
        # Where the order says something, or the person has favourites, the first of them are waited for.
        loved = nodes[0].key[:16] in self._service.private.get('stars', {})
        quick = {} if in_order or chosen or loved else {'enough': _ENOUGH + _ENOUGH // 2, 'few': 2 * FEW}
        short = bool(getattr(self, '_first_round', False)) and not weak and service_fast.SHORT_FIRST_ROUND
        phase_timer = getattr(self._service.auto, '_phases', None)
        country_ranks = (self._service.country_hours.order()
                         if not in_order and service_fast.COUNTRY_HOUR_ORDER else {})
        wave = 0
        while part and not scan.stopped():
            wave += 1
            # Those that answer first are the quick ones. With enough of them nobody waits for the silent rest.
            # Start the real TLS visits as soon as one wave has answered. Keep the rest for the next wave.
            goal = 2 * FEW if self._few and quick else _ENOUGH
            wave_opts = dict(url)
            wave_quick = dict(quick)
            if short and wave == 1 and quick:
                wave_opts.setdefault('timeout', service_fast.FIRST_PROBE_TIMEOUT)
                wave_quick['few'] = service_fast.FIRST_NARROW_FEW
                wave_quick['quiet'] = service_fast.FIRST_NARROW_QUIET
            probe_start = time.monotonic()
            rows = controller.check(self._service.data, part, want=goal, dns=dns, cancelled=scan.stopped,
                                    on_result=tested, cores=cores, spoken=scan.spoken,
                                    warm_core=self._service.warm, **wave_quick, **wave_opts)
            if phase_timer is not None:
                phase_timer.record('probes', time.monotonic() - probe_start)
            self._service.remember(rows)
            memory.learn(rows)
            for row in rows:
                if row.ok and row.delay is not None:
                    self._delays[row.node.key] = row.delay
            if self._country:                   # The lists hold back what is silent, so the next look asks others.
                self._service.lists.note([row.node for row in rows if not row.ok and row.code != 'not_checked'])
            # `check` keeps the order it got. For the reserve that says more than a delay.
            alive = self._nearest([row.node for row in (rows if in_order else controller.rank(rows, seed=self._service.spread_seed())) if row.ok])
            if country_ranks:
                alive.sort(key=lambda node: country_ranks.get(service_countries.of(self._service, node), 0))
            alive.sort(key=lambda node: node.key[:16] not in self._before)
            alive.sort(key=nearer)
            if refused:
                alive.sort(key=lambda node: node.key in refused)
            self._open(alive, scan)
            seen = [scan.results[node.key] for node in alive if node.key in scan.results]
            cut = [row for row in seen if isinstance(row, Seen) and _CUT.issuperset(row.sites.values())]
            memory.learn(cut)
            looked += passing.judged(rows, {row.node.key for row in cut if any(row.sites.values())},
                                     {row.node.key for row in seen if isinstance(row, Seen) and None in row.sites.values()})
            memory.hosted(looked, before)
            over = {row.node.key for row in rows if row.code != 'not_checked'}
            left = [node for node in left if node.key not in over] if over else []
            # Whoever was silent a moment ago comes after all that nobody has asked yet. The first answers end a wave, so a
            # server of a company that passes here has perhaps only been slower by a moment: it is asked again at once.
            silent = set() if in_order else {node.key for node in part} - memory.passes(part)
            part = (left if in_order else [*memory.order([node for node in left if node.key not in silent]),
                                           *(node for node in left if node.key in silent)])[:passing.NEXT]

    # While connected

    async def live(self, sites, port, account=None):
        """The sites through the running connection, exactly as a browser of this computer gets them. `account`: see
        `Connection.door`.
        """
        self.reset(sites)

        def found(site, code):
            with self._lock:
                if site in self._rows:
                    self._rows[site] = code is None, code
        timeout = 12.0 if self._service.connection.settings.get('weak_link') else 8.0
        return await visits(self.network(port, account) if account else self.network(port), list(sites), timeout, found)

    def tick(self):
        """Called once a second. Starts a look when its time has come."""
        connection = self._service.connection
        if not connection.steady() or not self.wanted(connection.settings):
            if not self._soon or connection.session is None:
                self._due, self._soon = 0.0, False
            return
        period = WEAK_PERIOD if connection.settings.get('weak_link') else PERIOD
        if self._period != period:
            self._period, self._due = period, 0.0
        if not self._due:
            self._due = time.monotonic() + period       # The start has just looked.
        elif time.monotonic() >= self._due and (self._task is None or self._task.done()):
            self._due, self._soon = time.monotonic() + period, False
            self._task = asyncio.ensure_future(self._round())

    async def _round(self):
        with suppress(UnblockError):
            await self.recheck()

    async def recheck(self):
        """Look at the sites through the running connection, and move to another node when one stopped opening."""
        connection = self._service.connection
        await connection.wait_settled(timeout=20.0)     # A click during a change waits for its end.
        settings, view = dict(connection.settings), connection.view()
        sites, current = self.wanted(settings), view['current']
        if not connection.steady():
            raise UnblockError('not_running')
        if not sites:
            await blocking(connection.session.test)
            return []
        self._sites = sites
        paths = self.active_paths(sites)
        found = await self.live(sites, view['port'])
        if any(found.values()):
            await asyncio.sleep(1)
            found = await self.live(sites, view['port'])
        now = connection.view()
        if settings.get('without_server'):
            if any(found.values()):
                self._service.auto.lost()
            return self.rows()
        if current is None or not now['current'] or now['current']['id'] != current['id'] or paths != self.active_paths(sites):
            return self.rows()                  # Another node has taken over during the look.
        with suppress(UnblockError):
            results = self._by_server(current, paths, found)
            if not (settings['chain'] or settings.get('pairs')):    # There it is the work of two servers.
                await blocking(self._service.opened.learn, results)
            if set(found.values()) == {'site_unreachable'} and await self._silent(view['port']):
                return self.rows()              # The node or the network is down: the session looks after that.
            for node, answers in results:
                if len(answers) == len(sites):
                    self.keep(node, answers)
                else:
                    self.note(node, answers)
                    # Keep the age and the answers of sites that went through the other server.
                    key = self._service.network(), node.key
                    if (previous := self._known.get(key)) and tuple(previous[1]) == sites:
                        self._known[key] = previous[0], {**previous[1], **answers}
            if not any(found.values()):
                self._service.guard.opens()
                enough = 2 if now.get('two_paths') else FEW
                if len(connection.health()) < enough and not (settings.get('weak_link') or settings['chain']
                                                              or settings.get('pairs') or connection.captured()):
                    await self._more(connection, settings)
                return self.rows()
            failure = next(((site, code) for site, code in found.items() if code and paths.get(site, current['id'])), None)
            if failure is None:
                return self.rows()
            site, code = failure
            node = self._service.find(paths.get(site, current['id']))
            self._service.event('site_stopped_opening', node.name, reason=code, site=site)
            for node, answers in results:
                if doubted := [site for site, code in answers.items() if code == 'tls_intercepted']:
                    await self._service.guard.certificates(node, doubted)
            if settings.get('pairs'):
                self._service.auto.lost()       # Only the search knows how to find another pair.
            elif not settings['chain']:
                await connection.replace()
        return self.rows()

    async def _silent(self, port, login=None):
        url = urlsplit(self._service.extra.get('test_url') or controller.TEST_URL)
        if url.scheme != 'https':
            return False
        visit = await self.network(port, login).visit(url.hostname, url.port or 443, url.hostname, timeout=8.0)
        return visit.tls != 'ok'

    async def _more(self, connection, settings):
        """Few nodes are left. Look for others while everything still works."""
        nodes, options = await blocking(connection.prepare, settings, connection.bypass_port())
        rows, generation = self._rows, connection.generation
        chosen = await blocking(self.choose, nodes, settings, options, lambda: generation != connection.generation,
                                first=False, budget=GRACE, want=FEW, calm=True)
        with self._lock:
            self._rows = rows
        if generation == connection.generation and {node.key[:16] for node in chosen} - connection.health().keys():
            await connection.replace()


@job('sites.check', key='sites', sites=(list, [ai_services.ALL]), agree=(bool, False))
async def check(service, job, sites, agree):
    """Sites and AI services as this computer gets them now: through the connection while one runs, else directly.

    `agree`: see `service_truth.ask_first`.
    """
    sites, view = clean(sites), service.connection.view()
    if not sites:
        raise UnblockError('invalid_request')
    through = service.connection.session is not None and bool(view['port'])
    if not through:
        from .truth import ask_first
        ask_first(service, agree)
    paths = service.sites.active_paths(sites)
    network = service.sites.network(view['port']) if through else service.sites.direct()
    job.progress(0, len(sites))
    country, found = await asyncio.gather(
        exit_country(network, 8.0), visits(network, sites, 8.0, lambda site, code: job.progress(job.done + 1)))
    if through and view['current'] and view['mode'] == 'all' and not (
            service.connection.settings.get('pairs') or service.connection.settings.get('chain')):
        current = service.connection.view()['current']
        if current and current['id'] == view['current']['id'] and paths == service.sites.active_paths(sites):
            with suppress(UnblockError):
                for node, answers in service.sites._by_server(current, paths, found):
                    service.sites.note(node, answers)
    return dict(through=through, country=country, checks=[row(site, found[site] is None, found[site]) for site in sites])


@job('recheck')
async def recheck(service, job):
    """"A site stopped opening": look at the listed sites now, and move on when the node is to blame."""
    return dict(checks=await service.sites.recheck())

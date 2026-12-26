"""What does not follow the connection: programs that go online directly, and ads and trackers that go nowhere.

Both are choices of the person that last, so they do not belong to one connection: `given` puts them into the options of
each, and `follow` gives a change to the one that runs. The list of names is downloaded only after the person has
switched it on. It is a public one, and nothing about the person goes with the question.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
from functools import lru_cache
import os
from pathlib import Path
import re
import sys
import tempfile
import time

from proxy_workbench.base.held import patiently
from ..nodes.model import UnblockError
from .jobs import blocking, code_of, job


MOST = 50                           # programs
FRESH = 7 * 24 * 3600               # the list of names is asked for again after a week
LATER = 6 * 3600                    # and after a failure not at once
SOON = 60                           # Without any list yet, the next try is near.
_LARGEST = 16 * 1024 * 1024
#: The application and the checks of a connection need these, whatever a list says.
NEEDED = ('github.com', 'api.github.com', 'raw.githubusercontent.com', 'release-assets.githubusercontent.com',
          'objects.githubusercontent.com', 'adguardteam.github.io', 'www.gstatic.com', 'www.google.com',
          'speed.cloudflare.com', 'one.one.one.one', 'dns.google', 'dns.quad9.net', 'bash.ws')


# Programs without the VPN -------------------------------------------------------

@lru_cache(maxsize=1)
def told_apart():
    """Whether the core can tell the programs of this computer apart. macOS 27 no longer lets it."""
    from ..connection.elevated import sees_programs
    return sees_programs()


_BOXES = ('/snap/', '/var/lib/snapd/', '/flatpak/app/', '/flatpak/exports/')


def _starter(path):
    """Whether a rule for this Linux file would do nothing, because another file runs or because it runs from elsewhere.

    Scripts and `.desktop` files start another one, and so does snap: all its links lead to `snapd`. The core was asked
    on Ubuntu 24.04. A program of a snap has the number of its revision in its path, one of Flatpak another path inside
    than outside, and an AppImage runs from a folder with a new name each time.
    """
    if os.path.basename(path) in ('snap', 'snapd', 'flatpak') or any(folder in path + '/' for folder in _BOXES):
        return True
    try:
        with open(path, 'rb') as handle:
            head = handle.read(11)
    except IsADirectoryError:
        return True
    except OSError:                             # Gone or not readable: the page says so, and nothing is claimed here.
        return False
    return head[:4] != b'\x7fELF' or head[8:10] == b'AI'


def clean_programs(paths, saved=()):
    """Whole paths, each once. The system calls a program by the file behind every link.

    On Linux only a real program is taken. One that is `saved` stays, whatever an update has made of its file: another
    choice of the person must not fail because of it.
    """
    result, linux = {}, sys.platform.startswith('linux')
    for path in paths:
        path = path.strip()
        if not path or ',' in path or not path.isprintable() or not os.path.isabs(path):
            raise UnblockError('invalid_app')
        # /bin is a link itself on most Linux systems, so the last part alone does not tell.
        path = path.rstrip('/') if path.endswith('.app/') else os.path.realpath(path) if linux or os.path.islink(path) else path
        if linux and path not in saved and _starter(path):
            raise UnblockError('app_only_starts')
        result.setdefault(os.path.normcase(path), path)
    if len(result) > MOST:
        raise UnblockError('too_many_entries')
    return list(result.values())


APPS_MODES = ('direct', 'only')
APPS = ('apps_mode', 'direct_apps')


def clean_apps_mode(value):
    if value not in APPS_MODES:
        raise UnblockError('invalid_option', 'apps_mode')
    return value


def waits(options):
    """Why the listed programs do not take effect right now, or None."""
    if not told_apart():
        return 'system'
    if options.get('shield', 'one') != 'one':   # Two servers or Tor on purpose: nothing may weaken that in silence.
        return 'shield'
    if options['hide_address']:
        return 'hide'
    if options['chain']:
        return 'chain'
    if options.get('apps_mode', 'direct') == 'only':
        if not options.get('direct_apps'):
            return 'empty'
        if not options.get('device'):
            return 'device'
    return None


def _wishes(service, settings, *, unsaved=False):
    """The saved options. They win over what a connection has begun with, because the person can change them while it runs.

    A connection for one time (`once`) keeps its stricter wishes, and the programs that were named for it alone, see
    `apps_once`. With `unsaved` the settings are a start whose choices are not saved yet.
    """
    options, settings = service.options(), settings or {}
    wishes = dict(options)
    if 'device' in settings:
        wishes['device'] = settings['device']
    pair = () if settings.get('ladder') else settings.get('chain')      # The search takes one without being asked.
    hides = not settings.get('country_only') and bool(settings.get('hide_address'))
    if settings.get('once'):
        wishes.update(hide_address=options['hide_address'] or hides, chain=options['chain'] or pair or [])
        if settings.get('shield', 'one') != 'one':
            wishes['shield'] = settings['shield']
        wishes.update({name: settings[name] for name in settings.get('apps_once', APPS) if name in settings})
    elif unsaved:
        wishes.update(hide_address=hides, chain=pair or [])
        wishes.update({name: settings[name] for name in ('shield', *APPS) if name in settings})
    if (settings.get('once') or unsaved) and 'site_countries' in settings:
        wishes['site_countries'] = dict(settings['site_countries'])
    # A rule can change live, but only within the route and consent of this connection.
    for name in ('strategy', 'without_server', 'only', 'pairs', 'strict_network'):
        if name in settings:
            wishes[name] = settings[name]
    if 'allow_public' in settings:
        wishes['allow_public'] = settings['allow_public'] and (settings.get('once') or options['allow_public'])
    if settings.get('checked_only'):
        wishes['checked_only'] = True
    return wishes


def programs(options):
    return [dict(path=path, name=re.split(r'[\\/]', path)[-1].removesuffix('.app'), found=os.path.exists(path))
            for path in options['direct_apps']]


# Countries that the automatic choice leaves out ----------------------------------

def clean_countries(codes):
    from .countries import clean
    return sorted({code for code in map(clean, codes) if code})


def clean_site_countries(values):
    """Normalize per-site country rules using the same limits and checks as the core profile."""
    from ..nodes.profile import site_countries
    return site_countries(values)


def site_countries_waits(service, options):
    """Why per-site country rules wait right now, or None."""
    if options.get('shield') == 'tor' or options.get('only') == 'tor':
        return 'tor'
    if options.get('shield', 'one') != 'one' or options.get('only') in ('double', 'sealed'):
        return 'shield'
    tor = service.tools.get('tor')
    session = service.connection.session
    if tor is not None and tor.node is not None and session is not None:
        current = session.state().get('current')
        if current and current['id'] == tor.node.key[:16]:
            return 'tor'
    if options.get('hide_address') or service.promise.hidden():
        return 'hide'
    if options.get('chain') or options.get('pairs'):
        return 'chain'
    if options.get('strategy') == 'manual' or service.private.get('selected'):
        return 'pinned'
    if options.get('without_server'):
        return 'without_server'
    if options.get('apps_mode') == 'only' and waits(options) is None and options.get('direct_apps'):
        return 'apps'
    if service.extra.get('gateway'):
        return 'gateway'
    return None


def _covered_site_countries(service, settings):
    from ..nodes.profile import Options, country_sites
    raw = settings.get('site_countries') or {}
    if not raw:
        return {}
    direct_countries = tuple(service.guard.options().get('direct_countries', ()))
    return country_sites(Options(
        mode=settings.get('mode', 'all'),
        domains=tuple(settings.get('domains') or ()),
        direct_domains=tuple(settings.get('direct_domains') or ()),
        direct_countries=direct_countries,
        site_countries=dict(raw),
    ))


def country_candidates(service, settings, code, *, exclude=(), sites=()):
    """Verified working servers for one country under the same checks as the main connection."""
    from ..nodes.profile import is_local, proven
    from . import countries as service_countries
    from .connection import is_warp
    only_group = settings.get('only') if settings.get('only') in ('found', 'own', 'public', 'keys', 'reserve') else None
    raw = service.usable(settings['allow_public'], ordered=settings['strategy'] == 'fallback',
                         only=only_group, country=code)
    # Game NAT requirements apply to the main route, not to an explicit website exit.
    nodes = allowed(service, raw, {**settings, 'country': '', 'game_mode': False})
    excluded = set(exclude)
    seen = service.private.get('seen', {})
    health = service.connection.health()
    checks = {entry.node.key: entry.check for entry, _ in service.entries()}
    stars = service.private.get('stars', {})
    declined = service.sites.declined(list(sites)) if sites else frozenset()
    ranked = []
    for node in nodes:
        ident = node.key[:16]
        if ident in excluded or node.key in excluded or node.key in declined:
            continue
        if is_local(node.server) or is_warp(node) or not service.connection._fits(node, settings):
            continue
        live = health.get(ident)
        check = checks.get(node.key)
        if live is not None and live.get('code') is not None:
            continue
        if node.source != 'personal':
            if seen.get(ident) != code:
                continue
            live_ok = live is not None and live.get('code') is None
            check_ok = check is not None and check.get('ok') is True
            if not (live_ok or check_ok):
                continue
        else:
            if service_countries.of(service, node) != code:
                continue
            if live is None and check is not None and check.get('ok') is False:
                continue
        live_ok = live is not None and live.get('code') is None
        check_ok = check is not None and check.get('ok') is True
        delay = (live.get('delay') if live_ok else check.get('delay') if check_ok else None)
        ranked.append((node.source != 'personal', ident not in stars, not live_ok, not check_ok,
                       not proven(node), delay if type(delay) is int else 10**9, node))
    ranked.sort(key=lambda item: item[:-1])
    return [item[-1] for item in ranked]


def resolve_country_exits(service, settings, main_nodes, *, exclude=()):
    """Pick at most one verified working exit per active country. Returns (extra_nodes, exits)."""
    if not settings.get('site_countries') or site_countries_waits(service, settings) is not None:
        return (), ()
    covered = _covered_site_countries(service, settings)
    if not covered:
        return (), ()
    main_by_key = {node.key: node for node in main_nodes}
    by_code = {}
    for name, code in covered.items():
        by_code.setdefault(code, []).append(name)
    used_keys, extra_nodes, exits = set(), [], []
    for code, sites in by_code.items():
        chosen = next((node for node in country_candidates(service, settings, code, exclude=exclude, sites=sites)
                       if node.key not in used_keys), None)
        if chosen is None:
            continue
        used_keys.add(chosen.key)
        if chosen.key in main_by_key:
            exits.append(f'{code}>{chosen.key}')
        else:
            extra_nodes.append(chosen)
            exits.append(f'{code}>!{chosen.key}')
    return tuple(extra_nodes), tuple(exits)


def one_wish(options, changes):
    """A country cannot be chosen and left out at once: the last word of the person counts."""
    country, away = ({**options, **changes}[name] for name in ('country', 'avoid_countries'))
    if not country or country not in away:
        return changes
    return dict(changes, avoid_countries=[code for code in away if code != country]) if changes.get('country') else dict(
        changes, country='')


def _away(service, settings):
    return {*service.options()['avoid_countries']} - {(settings or {}).get('country')}


def web_like(node):
    """Only web transports on fixed web ports. A separate download may use another host or port."""
    from ..nodes.profile import is_local
    if node.kind not in ('vless', 'vmess', 'trojan', 'anytls', 'http', 'socks5'):
        return False
    if node.port not in (443, 80) or is_local(node.server) or node.transport not in (
            'tcp', 'ws', 'http', 'h2', 'grpc', 'httpupgrade', 'xhttp'):
        return False
    options = node.options
    alpn = options.get('alpn', [])
    if (options.get('ports') or options.get('port-range') or type(options.get('tls', False)) is not bool
            or type(options.get('reality-opts', {})) is not dict or type(alpn) is not list
            or any(item not in ('h2', 'http/1.1') for item in alpn)):
        return False
    if node.transport == 'xhttp':
        xhttp = options.get('xhttp-opts', {})
        if type(xhttp) is not dict or xhttp.get('download-settings'):
            return False
    # Merely attaching reality-opts to a raw connection does not enable TLS.
    return (node.kind in ('trojan', 'anytls') or options.get('tls') is True
            or node.transport in ('ws', 'http', 'httpupgrade', 'xhttp'))


def allowed(service, nodes, settings=None, *, web_filter=True):
    """Without the servers of the countries to avoid, and unchecked ones when `checked_only` is on.

    One with an unknown place may be tried, and what the person has picked by hand stays: a country, a server, or two in a row.
    """
    from ..nodes.profile import proven
    opts = settings or service.options()
    if web_filter and opts.get('strict_network') and opts.get('shield', 'one') == 'one' and not opts.get('chain'):
        nodes = [node for node in nodes if web_like(node)]
    if web_filter and opts.get('game_mode') and opts.get('shield', 'one') == 'one' and not opts.get('chain'):
        from . import game as service_game
        nodes = [node for node in nodes if service_game.suitable(service, node)]
    if opts.get('checked_only'):
        local_tools = {tool.node.key for tool in list(service.tools.values()) if tool.node is not None}
        nodes = [node for node in nodes if proven(node) or node.key in local_tools]
    away = _away(service, settings)
    if not away or settings and settings.get('chain'):
        return nodes
    from .countries import of
    chosen = service.private.get('selected')
    return [node for node in nodes if node.key[:16] == chosen or of(service, node) not in away]


def avoided(service, ident, country, settings=None):
    """Whether sites see this server in a country that the person does not want."""
    return country in _away(service, settings) and ident != service.private.get('selected')


class Exit:
    """Where sites see a connection that has begun without a search. The search looks by itself, and with a key of the
    person nobody else would find out. Nobody is asked unless there are countries to avoid."""

    def __init__(self):
        self._ident, self._due = None, []

    def tick(self, service):
        from .auto import LEARN
        connection, now = service.connection, time.monotonic()
        if not service.options()['avoid_countries'] or service.auto.active or not connection.steady():
            return
        view = connection.view()
        if view['way'] not in ('key', 'public') or view['current'] is None:
            return
        if view['current']['id'] != self._ident:
            self._ident, self._due = view['current']['id'], [now + pause for pause in LEARN]
        if self._due and now >= self._due[0]:
            del self._due[0]                    # One lost answer must not leave a server without its country.
            service.loop.submit(self._look(service, self._ident))

    async def _look(self, service, ident):
        country = await service.auto.place(ident)
        if country is None or ident != self._ident:
            return
        self._due = []
        if avoided(service, ident, country, service.connection.settings) and not service.auto.active:
            service.connection.look_again()     # The country is remembered now, so this one is not taken again.


def left_out(service, public):
    """Whether servers were not even tried because of these countries. Then the person can do something about it."""
    nodes = service.usable(public, country='')
    return len(allowed(service, nodes, web_filter=False)) < len(nodes)


# Ads and trackers ---------------------------------------------------------------

#: Sites for adults, one of the lists that Steven Black puts together and renews (MIT).
KIDS = 'https://raw.githubusercontent.com/StevenBlack/hosts/master/alternates/porn-only/hosts'


class Names:
    """A downloaded list in the folder of the service: patterns of the core, one a line.

    `below`: whoever is on the list is meant with every name below his own.
    """

    def __init__(self, folder, name='ads', url=None, below=False):
        self.path, self._url, self.below = Path(folder) / f'{name}.txt', url, below
        self._seen, self._rows, self.retry = None, (), 0.0

    @property
    def url(self):
        from proxy_workbench.proxies.sources.filter_presets import catalog
        return self._url or catalog()['unified']['url']

    def _stamp(self):
        try:
            info = self.path.stat()
            return info.st_mtime_ns, info.st_size
        except OSError:
            return None

    def rows(self):
        """Empty without a list, and also when somebody has damaged it."""
        if self._seen != (stamp := self._stamp()):
            rows = ()
            if stamp is not None and stamp[1] <= _LARGEST:
                try:
                    data = self.path.read_bytes()
                except OSError:                 # Windows refuses it while it is replaced. The next look reads.
                    return self._rows
                with suppress(ValueError, UnblockError):
                    rows = checked(data.decode('ascii').split())
            self._seen, self._rows = stamp, rows
        return self._rows

    def age(self):
        stamp = self._stamp()
        return None if stamp is None else time.time() - stamp[0] / 1e9

    def save(self, rows):
        """Whole or not at all."""
        name = None
        try:
            self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            fd, name = tempfile.mkstemp(dir=self.path.parent, prefix='.' + self.path.stem)
            with os.fdopen(fd, 'w', encoding='ascii', newline='\n') as stream:
                stream.write('\n'.join(rows) + '\n')
            patiently(lambda: os.replace(name, self.path))
        except OSError:
            with suppress(OSError, TypeError):
                patiently(lambda: os.unlink(name))
            raise UnblockError('storage_failed') from None


def checked(rows):
    """The same check as for a connection, before a list is used or saved."""
    from ..nodes.profile import Options
    if type(rows) is not list or not rows:
        raise UnblockError('source_empty')
    return Options(refused_domains=rows).refused_domains


def compiled(raw, below=False):
    """Patterns of the core for a published list. `*.name` there does not cover the name itself."""
    from proxy_workbench.proxies.sources import domain_blocklist as lists
    try:
        found, _ = lists.compile_texts([raw.decode('utf-8-sig')])
    except (ValueError, RecursionError):
        raise UnblockError('source_invalid') from None
    rows = found.patterns()
    alone = {row for row in rows if not row.startswith('*.')}
    wide = {row[2:] for row in rows if row.startswith('*.')}
    if below:
        names = alone | wide
        above = {name for name in names if not any(name[place + 1:] in names for place, sign in enumerate(name) if sign == '.')}
        return checked(['+.' + name for name in sorted(above)])
    return checked([('+.' + name if name in wide else name) for name in sorted(alone)]
                   + ['.' + name for name in sorted(wide - alone)])


async def load(service, names=None):
    """Download the list, never past a connection that is on. The old one stays until the new one is whole."""
    names = names or service.names
    raw = await service.fetch(strict=True)(names.url)
    rows = await blocking(compiled, raw, names.below)
    await blocking(names.save, rows)
    return len(rows)


@job('ads.block', key='ads', enabled=bool)
async def ads_block(service, job, enabled):
    """The switch. It is on only when there is a list, because "on" without one would be a lie."""
    if enabled and not (await blocking(service.names.rows) and service.names.age() < FRESH):
        try:
            await load(service)
        except UnblockError:
            if not await blocking(service.names.rows):
                raise
    await blocking(service.save_options, dict(block_ads=enabled))
    return dict(names=len(await blocking(service.names.rows)) if enabled else 0)


# The connection -----------------------------------------------------------------

def _no_ads(service):
    """The gateway of a home is told so from outside, everybody else by the switch."""
    return service.home.ads if service.home is not None else service.options()['block_ads']


def given(service, settings=None):
    """The part of `profile.Options` that comes from here, for a connection with these settings."""
    from proxy_workbench.proxies.checks.ai_services import services
    options, result = _wishes(service, settings), {}
    if options['direct_apps'] and waits(options) is None:
        if options.get('apps_mode', 'direct') == 'only':
            direct = tuple(options['direct_domains']) if options['mode'] == 'except' else ()
            result.update(mode='blocked', apps=tuple(options['direct_apps']), domains=(), direct_domains=direct)
        else:
            result['direct_apps'] = tuple(options['direct_apps'])
    if _no_ads(service) and (rows := service.names.rows()):
        names = ('must_open', 'domains', 'direct_domains')
        listed = [*(site for source in (options, settings or {}) for name in names for site in source.get(name) or ()),
                  *(site for source in (options, settings or {}) for site in (source.get('site_countries') or ())),
                  *(preset.access.site for preset in services())]
        result.update(refused_domains=rows, needed_domains=_names([*NEEDED, *listed]))
    if service.home is not None and service.home.kids:
        result['kid_domains'] = service.home.names.rows()       # Without any the devices of the children stay closed.
    sc = options.get('site_countries') or {}
    if sc and site_countries_waits(service, options) is None:
        result['site_countries'] = dict(sc)
        session = service.connection.session
        if session is not None:
            extra_nodes, exits = resolve_country_exits(service, options, service.connection.live_main())
            live_keys = {node.key for node in service.connection._session_nodes()}
            if not extra_nodes or all(node.key in live_keys for node in extra_nodes):
                result['country_exits'] = exits
    if options.get('minecraft_direct'):
        from . import game as service_game
        mc = service_game.minecraft_rules(service, options)
        if 'direct_apps' in mc and options.get('apps_mode', 'direct') != 'only':
            result['direct_apps'] = mc['direct_apps']
        if 'direct_domains' in mc:
            if 'mode' in mc:
                result['mode'] = mc['mode']
            result['direct_domains'] = mc['direct_domains']
    return result


def _names(values):
    from ..nodes.profile import targets
    return targets(tuple(values))[0]


async def follow(service):
    """Once a second: a changed choice reaches a running connection, and an old list is renewed."""
    from ..connection import nearby
    await nearby.watch(service)
    connection, wanted = service.connection, [service.names] if _no_ads(service) else []
    await connection.follow(given)              # First: it reads the lists in a thread of its own.
    if service.home is not None and service.home.kids:
        wanted.append(service.home.names)
    for names in wanted:
        if time.monotonic() >= names.retry and connection.view()['phase'] == 'connected':
            age = names.age() if names.rows() else None     # A damaged list is none.
            if age is None or age >= FRESH:
                names.retry = time.monotonic() + (SOON if age is None else LATER)
                service.loop.submit(_renew(service, names))
    service.exit.tick(service)


async def _renew(service, names):
    """In silence: with the old list everything goes on as before."""
    try:
        await load(service, names)
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        code_of(exc, 'ads.renew')


def _site_country_rows(service, options, sc_waits):
    raw = options.get('site_countries') or {}
    if not raw:
        return []
    covered = _covered_site_countries(service, options)
    connection = service.connection
    session = connection.session
    active_exits = {}
    if session is not None:
        if hasattr(session, 'country_exits'):
            active_exits = session.country_exits()
        else:
            opts = getattr(session, 'loaded', None) or getattr(session, 'options', None)
            health = connection.health()
            for item in getattr(opts, 'country_exits', ()) or ():
                code, _, raw_key = item.partition('>')
                ident = raw_key.lstrip('!')[:16]
                row = health.get(ident)
                if row is None or row.get('code') is None:
                    active_exits[code] = ident
    rows = []
    for name, code in raw.items():
        server = None
        if sc_waits is not None:
            state = 'paused'
        elif name not in covered:
            state = 'ignored'
        elif session is None:
            state = 'saved'
        elif code in active_exits:
            ident = active_exits[code]
            state = 'active'
            with suppress(UnblockError):
                node = service.find(ident)
                server = dict(id=ident, name=node.name if node.source == 'personal' else None,
                              own=node.source == 'personal')
        else:
            state = 'missing'
        rows.append(dict(site=name, country=code, state=state, server=server))
    return rows


def view(service):
    """For the page. A path belongs to the person, and only this computer sees the page."""
    connection = service.connection
    options = _wishes(service, connection.settings if connection.session is not None else None)
    # Exceptions among the sites wait as long as the address is to stay hidden, see `service_connection.everywhere`.
    wait = options['mode'] == 'except' and (
        'shield' if options.get('shield', 'one') != 'one' else 'hide' if options['hide_address'] else None) or None
    sc_opts = dict(options)
    if connection.session is not None:
        for name in ('without_server', 'only', 'pairs'):
            if name in connection.settings:
                sc_opts[name] = connection.settings[name]
    sc_waits = site_countries_waits(service, sc_opts) if options.get('site_countries') else None
    return dict(programs=programs(options), apps_mode=options['apps_mode'], waits=waits(options), sites_wait=wait,
                names=len(service.names.rows()) if options['block_ads'] else 0,
                site_countries=_site_country_rows(service, sc_opts, sc_waits),
                site_countries_waits=sc_waits)

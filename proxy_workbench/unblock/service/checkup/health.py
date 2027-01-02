"""Is everything all right? One press looks at the computer and the network and names what to repair first.

Eight rows in a fixed order, three levels, and one button for the first thing that is wrong. `HealthScreen.java` does the
same on Android. `evaluate` is pure, `collect` brings the facts. Most of them are on this computer already.

The network itself is asked only after a press, and only while nothing is connected. Then a few public sites see the address
of the person, so while that is to stay hidden he has to say yes first, see `truth.ask_first`.

The report to copy is made of fixed words, a version and the number of the week. No address, name of a network, site, path
or server can get into it.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime, timezone
import re
import shutil
import sys
import tempfile
import time

from proxy_workbench.base.branding import PRODUCT_VERSION
from ...nodes.model import UnblockError
from ..jobs import blocking, job


ITEMS = 'internet', 'clock', 'network', 'other_vpn', 'lists', 'core', 'disk_space', 'version'
LEVELS = 'ok', 'attention', 'problem'
TITLE = 'Workbench self-check 1'
AFTER, BEFORE = 1735689600, 4102444800      # No clock that is right shows a time outside of these years.
OLD = 3 * 86400                             # Free servers change every few hours.
FULL, TIGHT = 20 << 20, 100 << 20           # Free bytes: nothing can be saved, and an update does not fit.
_VERSION = re.compile(r'\d{1,6}(?:\.\d{1,6}){1,3}')
_SOURCES = frozenset({'github', 'github_raw', 'jsdelivr', 'proxyworkbench', 'custom', 'mirror'})
_SYSTEMS = {'win32': 'windows', 'darwin': 'macos', 'linux': 'linux'}


@dataclass
class Facts:
    """What is known before anybody judges it. None means that it could not be read."""

    now: float = 0.0
    has_network: bool = True
    connected: bool = False
    phase: str = 'stopped'
    card: bool = False                      # All programs go through our card, so nothing can be asked past it.
    asked: bool = False                     # The network was asked directly, and the next three are its answers.
    answered: bool = False
    portal: bool = False
    clock: bool | None = None               # Whether it is right.
    hidden: bool = False                    # Not asked, because that would show the address.
    limited: bool = False
    left: str = ''                          # Settings of an earlier run that are still there: `proxy` or `dns`.
    other_vpn: bool | None = False
    other_proxy: bool | None = False
    readable: bool = True                   # The saved servers.
    public: bool = True                     # The person lets free servers in.
    own: int = 0
    free: int = 0
    updated: float = 0.0
    source: str = ''
    core: bool = True
    core_fault: str = ''
    failed: bool = False                    # The last attempt to connect.
    forged: bool = False
    plain: bool = False
    space: int | None = None
    writable: bool = True
    newer: str = ''
    watched: bool = True                    # The application looks for new versions.
    version: str = PRODUCT_VERSION


@dataclass(frozen=True)
class Row:
    item: str
    level: str
    code: str
    action: str = ''
    extra: dict | None = None

    def public(self):
        return dict(item=self.item, level=self.level, code=self.code, action=self.action, extra=self.extra or {})


def _version(text):
    return text if type(text) is str and _VERSION.fullmatch(text) else ''


def _internet(now):
    if not now.has_network:
        return 'problem', 'no_network', 'again'
    if now.connected:
        return 'ok', 'connected'
    if now.portal:
        return 'problem', 'sign_in', 'open_sign_in'
    if now.limited and not now.answered:
        return 'attention', 'approved_only', 'open_closed_net'
    if now.hidden:
        return 'attention', 'skipped_hidden', 'check_network_consent'
    if now.card or not now.asked:
        return 'attention', 'unasked', ''
    return ('ok', 'ok') if now.answered else ('problem', 'no_internet', 'open_repair')


def _clock(now):
    if not AFTER < now.now < BEFORE or now.clock is False:
        return 'problem', 'wrong', 'open_clock'
    if now.clock:
        return 'ok', 'ok'
    if now.connected:
        return 'ok', 'connected'
    return ('attention', 'skipped_hidden', 'check_network_consent') if now.hidden else ('attention', 'unverified', 'open_clock')


def _network(now):
    if now.left:
        return 'problem', 'recovery_' + now.left, 'recover_settings'
    if not now.has_network:
        return 'problem', 'no_network', 'again'
    if now.portal and not now.connected:
        return 'problem', 'sign_in', 'open_sign_in'
    if now.limited:
        return 'attention', 'approved_only', 'open_closed_net'
    if now.connected or now.asked and now.answered:
        return 'ok', 'ordinary'
    return ('attention', 'skipped_hidden', 'check_network_consent') if now.hidden else ('attention', 'unknown', '')


def _other_vpn(now):
    if now.other_vpn:
        return 'problem', 'active', 'open_repair'
    if now.other_proxy:
        return 'attention', 'other_proxy', 'open_repair'
    if now.other_vpn is None and now.has_network:
        return 'attention', 'unknown', 'open_repair'
    return 'ok', 'proxy_unread' if now.other_proxy is None else 'ok'        # Many a Linux desktop has no such setting.


def _lists(now):
    if not now.readable:
        return 'problem', 'store_unreadable', 'open_keys'
    if not now.public:
        return ('ok', 'own_only') if now.own else ('attention', 'none', 'start_connection')
    if not now.free:
        return 'attention', 'not_loaded', 'refresh_lists'
    if not now.updated:
        return 'attention', 'age_unknown', 'refresh_lists'
    if now.updated > now.now + 86400:
        return 'attention', 'future_date', 'open_clock'
    return ('attention', 'stale', 'refresh_lists') if now.now - now.updated > OLD else ('ok', 'fresh')


def _core(now):
    if not now.core:
        return 'problem', 'invalid' if now.core_fault else 'missing', 'start_connection'
    if now.connected:
        if now.forged or now.plain:
            return 'attention', 'forged' if now.forged else 'plain', 'open_guard'
        return 'ok', 'running'
    if now.phase == 'reconnecting':             # The server was there and is silent now.
        return 'problem', 'silent', 'open_keys' if now.own else 'start_connection'
    if now.phase in ('starting', 'checking'):
        return 'attention', 'busy', ''
    if now.phase == 'blocked':
        return 'problem', 'blocked', 'start_connection'
    return ('problem', 'stopped', 'start_connection') if now.failed else ('ok', 'ready')


def _disk_space(now):
    if not now.writable:
        return 'problem', 'critical' if now.space is not None and now.space < FULL else 'unwritable', 'open_storage'
    if now.space is None:
        return 'attention', 'unknown', 'open_storage'
    return ('problem', 'critical', 'open_storage') if now.space < FULL else (
        'attention', 'low', 'open_storage') if now.space < TIGHT else ('ok', 'ok')


def _newest(now):
    if now.newer:
        return 'attention', 'available', 'open_updates'
    return 'ok', 'ok' if now.watched else 'unwatched'           # To look for new versions is a choice, and not a fault.


_JUDGES = dict(internet=_internet, clock=_clock, network=_network, other_vpn=_other_vpn, lists=_lists, core=_core,
               disk_space=_disk_space, version=_newest)


def evaluate(now, system=None):
    """The answer for the page: the rows, the worst level, the row to begin with and the report to copy."""
    extras = dict(disk_space=dict(free=int(now.space >> 20)) if now.space is not None else {},
                  version=dict(version=_version(now.newer) or _version(now.version)))
    rows = []
    for item in ITEMS:
        level, code, *action = _JUDGES[item](now)
        rows.append(Row(item, level, code, *(action or ['']), extras.get(item)))
    worst = max((row.level for row in rows), key=LEVELS.index)
    first = None if worst == 'ok' else next(row for row in rows if row.level == worst)
    try:
        year, week, _ = datetime.fromtimestamp(now.now, tz=timezone.utc).isocalendar()
    except (OSError, OverflowError, ValueError):
        year = week = 0
    lines = [TITLE, f'version = {_version(now.version) or "unknown"}', f'os = {_SYSTEMS.get(system or sys.platform, "other")}',
             f'week = {year}-W{week:02d}', *(f'{row.item} = {row.level} ({row.code})' for row in rows)]
    if now.source in _SOURCES:
        lines.append(f'lists_source = {now.source}')
    lines.append(f'summary = {worst}' + (f' ({first.item})' if first else ''))
    return dict(rows=[row.public() for row in rows], level=worst, first=first.public() if first else None,
                report='\n'.join(lines) + '\n', hidden=now.hidden)


# -- the facts --------------------------------------------------------------------

def _space(folder):
    """(free bytes or None, whether something can be written). Looks at the next folder above while there is none yet."""
    while not folder.exists() and folder.parent != folder:
        folder = folder.parent
    free = None
    with suppress(OSError):
        free = shutil.disk_usage(folder).free
    try:
        with tempfile.TemporaryFile(dir=folder) as probe:
            probe.write(b'1' * 4096)
            probe.flush()
        return free, True
    except OSError:
        return free, False


def _conflicts(service):
    """(another VPN, another proxy) as `network.conflicts` finds them, and our own ones do not count."""
    from ...connection import elevated
    from .. import truth
    vpn = proxy = None
    with suppress(Exception):                   # Some desktops have no adapter, or will not disclose their settings.
        if service.connection.captured():
            vpn = bool(service.truth.other_vpn)
        else:
            name = elevated.tunnel_name()
            vpn = None if name == '' else bool(name)
    with suppress(Exception):
        manager, gateway = service.manager, getattr(service.application, 'system_proxy', None)
        if manager is None and gateway is not None and gateway.status()['state'] == 'active':
            manager = gateway
        proxy = not _looks_by_itself() and truth._foreign_proxy(manager)
    return vpn, proxy


def _looks_by_itself():
    """Windows is delivered with "Automatically detect settings". Nobody has set a proxy then."""
    if sys.platform != 'win32':
        return False
    from proxy_workbench.network import system_proxy_windows as windows
    flags, _ = windows._Native().lan()
    return type(flags) is int and bool(flags & windows._TYPE_DETECT) and not flags & (windows._TYPE_PROXY | windows._TYPE_SCRIPT)


def _servers(service):
    """{readable, own, free, updated, source} of the saved servers and lists."""
    from proxy_workbench.delivery import fallback_sources
    try:
        sources = [entry.node.source for entry, _ in service.entries()]
    except (UnblockError, OSError):
        return dict(readable=False)
    found = dict(own=sources.count('personal'), free=len(sources) - sources.count('personal'))
    with suppress(Exception):
        lists = fallback_sources.diagnostic_snapshot(service.data)['lists'] or {}
        found.update(updated=float(lists.get('at') or 0), source=str(lists.get('source') or ''))
    return found


def _newer(service):
    """(a newer version that is known already, whether somebody looks for one). Asks nobody."""
    from proxy_workbench.delivery import fallback_sources, rollout
    from proxy_workbench.desktop import artifacts
    from proxy_workbench.desktop.updates import version_notice
    known, skipped, watched = [], '', True
    with suppress(Exception):
        saved = version_notice._load(service.data / version_notice.STATE_NAME)
        watched, skipped = saved['enabled'], saved['skipped_version']
        known.append(saved['version'])
    with suppress(Exception):
        known.append((fallback_sources.diagnostic_snapshot(service.data)['updates'] or {}).get('version'))
    for version in filter(_version, known):
        with suppress(Exception):
            if all(not other or artifacts.compare_versions(version, other) > 0 for other in (PRODUCT_VERSION, skipped)) and (
                    not rollout.stopped(service.data, version)):
                return version, watched
    return '', watched


def _core_fault(service):
    with suppress(Exception):
        from proxy_workbench.vpn import distribution
        code = distribution.status(service.data).get('code')
        return code if code not in (None, 'ok', 'not_installed') else ''
    return ''


async def ask(service):
    """The network itself: whether it wants a sign-in, whether names lead into the world, and the time of several sites."""
    from ...diagnosis import diagnose
    from .. import truth
    direct = service.sites.direct()

    async def quiet(question, seconds):
        with suppress(Exception):
            async with asyncio.timeout(seconds):
                return await question
    portal, names, *times = await asyncio.gather(
        quiet(diagnose.portal(direct, timeout=4.0), 6), quiet(diagnose.names_answer(direct, timeout=4.0), 6),
        *(quiet(truth._time(host, 4.0), 6) for host in truth._CLOCKS))
    times = [row for row in times if row is not None]
    right = any(type(row) is not str and abs(row) < 3600 for row in times)
    return dict(asked=True, portal=bool(portal), answered=bool(portal or names or times),
                clock=True if right else False if len(times) >= 2 else None)     # One site alone may be wrong itself.


async def collect(service, agree=False):
    connection, auto, guard = service.connection, service.auto.view(), service.guard.view()
    session, options, core = connection.view(), service.options(), service.core()
    on, card = session['phase'] == 'connected', connection.captured()
    network = bool(await blocking(service.network))
    space, writable = await blocking(_space, service.data)
    vpn, proxy = await blocking(_conflicts, service)
    newer, watched = await blocking(_newer, service)
    seen = guard.get('seen') or {}
    hides = agree is not True and (service.promise.closed_wish() or service.guard.holds)
    now = Facts(
        now=time.time(), has_network=network, connected=on, phase=session['phase'], card=card,
        portal=session['reason'] == 'sign_in_first', clock=False if session['reason'] == 'clock_wrong' else None,
        limited=auto['network'] == 'limited' or auto['code'] == 'entry_needed',
        left='dns' if service.dns_recovery else 'proxy' if (
            service.marks.get('system_proxy') and connection.unsettled() and not service.restoring) else '',
        other_vpn=vpn, other_proxy=proxy, public=options['allow_public'], core=core['installed'],
        core_fault='' if core['installed'] else await blocking(_core_fault, service),
        failed=auto['code'] not in (None, 'cancelled', 'connected') or session['code'] is not None,
        forged=(seen.get('sites') or {}).get('ok') is False, plain=(seen.get('plain') or {}).get('ok') is False,
        space=space, writable=writable, newer=newer, watched=watched, **await blocking(_servers, service))
    if network and not on and not card and not vpn:         # Behind another VPN the answers would be about that one.
        if hides:
            now.hidden = True
        else:
            for name, value in (await ask(service)).items():
                setattr(now, name, value)
    return now


@job('health.check', key='health', wait=True, agree=(bool, False))
async def health_check(service, job, agree):
    """Look at everything once. `agree`: the network may be asked although the address is to stay hidden."""
    return evaluate(await collect(service, agree))

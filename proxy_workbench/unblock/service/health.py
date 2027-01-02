"""One-button self-check for the desktop app, modelled on Android's HealthScreen.java.

Collects local state from the service, disk, core, foreign VPN/proxy detection,
saved server lists and cached update notices into one ordered list of eight rows
with three levels (``ok``, ``attention``, ``problem``) and ONE first button.

Privacy rules:
* Nothing starts by itself; only the explicit ``health.check`` job runs probes.
* Direct network probes (portal / names / clock) are skipped while the address is
  to stay hidden unless the person explicitly passes ``agree=True``.
* The copyable ``plain_text`` report contains ONLY allowlisted ASCII tokens:
  never IP addresses, domains, Wi-Fi/network names, file paths, usernames or secrets.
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
from ..nodes.model import UnblockError
from .jobs import blocking, job


ITEMS = (
    'internet',
    'clock',
    'network',
    'other_vpn',
    'lists',
    'core',
    'disk_space',
    'version',
)

LEVELS = ('ok', 'attention', 'problem')

REPORT_HEADER = 'Workbench self-check 1'
MIN_VALID_CLOCK_S = 1735689600      # 2025-01-01 00:00:00 UTC
MAX_VALID_CLOCK_S = 4102444800      # 2100-01-01 00:00:00 UTC
LISTS_STALE_S = 3 * 86400
SPACE_PROBLEM_BYTES = 20 << 20      # 20 MiB
SPACE_ATTENTION_BYTES = 100 << 20   # 100 MiB
_VERSION_TOKEN = re.compile(r'(?:0|[1-9][0-9]{0,5})\.(?:0|[1-9][0-9]{0,5})(?:\.(?:0|[1-9][0-9]{0,5}))?')
_ALLOWED_SOURCES = frozenset({'github', 'github_raw', 'jsdelivr', 'proxyworkbench', 'custom', 'mirror'})
_ALLOWED_OS = frozenset({'windows', 'macos', 'linux', 'other'})


@dataclass
class HealthInput:
    """Raw facts collected before evaluation. Pure data: no I/O."""

    now_s: float = 0.0
    app_version: str = PRODUCT_VERSION
    os_name: str = 'other'
    # Network & internet
    has_network: bool = True
    portal: bool = False
    direct_probed: bool = False
    direct_has_answer: bool = False
    direct_skipped_for_privacy: bool = False
    whitelist_active: bool = False
    # Recovery / pending state
    recovery_pending: bool = False
    dns_recovery_pending: bool = False
    # Clock
    clock_wrong: bool = False
    clock_verified: bool = False
    # Other VPN / proxy
    other_vpn: bool = False
    foreign_proxy: bool | None = False
    conflicts_unknown: bool = False
    # Lists & keys
    store_readable: bool = True
    allow_public: bool = True
    own_servers: int = 0
    lists_count: int = 0
    lists_updated_s: float = 0.0
    lists_source: str = ''
    # Core & connection
    core_installed: bool = True
    core_error: str = ''
    session_phase: str = 'stopped'
    session_code: str = ''
    last_failed: bool = False
    guard_forged_seen: bool = False
    guard_plain_failed: bool = False
    # Disk space
    free_bytes: int = -1
    data_writable: bool = True
    # Version / updates (from local cache only)
    update_ready: str = ''
    update_known: str = ''
    auto_update_on: bool = True
    update_source: str = ''


@dataclass(frozen=True)
class HealthRow:
    """One evaluated row in the health list."""

    item: str
    level: str
    code: str
    action: str
    extra: dict | None = None

    def public(self):
        result = dict(item=self.item, level=self.level, code=self.code, action=self.action)
        if self.extra:
            result['extra'] = dict(self.extra)
        return result


@dataclass(frozen=True)
class HealthReport:
    """Complete result returned to the UI and sanitized text report."""

    rows: tuple[HealthRow, ...]
    overall: str
    first_issue: HealthRow | None
    first_action: dict | None
    plain_text: str
    direct_skipped: bool

    def public(self):
        return dict(
            rows=[row.public() for row in self.rows],
            overall=self.overall,
            first_issue=self.first_issue.public() if self.first_issue is not None else None,
            first_action=dict(self.first_action) if self.first_action is not None else None,
            plain_text=self.plain_text,
            direct_skipped=self.direct_skipped,
        )


def _os_label(platform: str | None = None) -> str:
    value = platform or sys.platform
    if value == 'win32':
        return 'windows'
    if value == 'darwin':
        return 'macos'
    if value.startswith('linux'):
        return 'linux'
    return 'other'


def _sanitize_version(raw: str | None) -> str:
    if type(raw) is not str:
        return 'unknown'
    clean = raw.strip()
    return clean if _VERSION_TOKEN.fullmatch(clean) else 'unknown'


def _safe_source(raw: str | None) -> str:
    if type(raw) is not str:
        return ''
    clean = raw.strip().lower()
    return clean if clean in _ALLOWED_SOURCES else ''


def _week_code(now_s: float) -> str:
    try:
        iso = datetime.fromtimestamp(now_s, tz=timezone.utc).isocalendar()
        return f'{iso.year}-W{iso.week:02d}'
    except (OSError, OverflowError, ValueError):
        return 'unknown'


def _eval_internet(data: HealthInput) -> HealthRow:
    if not data.has_network:
        return HealthRow('internet', 'problem', 'no_network', 'open_networks')
    if data.portal:
        return HealthRow('internet', 'problem', 'sign_in', 'open_sign_in')
    if data.other_vpn:
        return HealthRow('internet', 'attention', 'other_vpn', 'open_vpn_settings')
    if data.direct_probed and not data.direct_has_answer:
        return HealthRow('internet', 'problem', 'no_internet', 'open_networks')
    if data.session_phase == 'connected':
        return HealthRow('internet', 'ok', 'ok', 'none')
    if data.direct_skipped_for_privacy:
        return HealthRow('internet', 'attention', 'skipped_hidden', 'check_network_consent')
    if not data.direct_probed:
        return HealthRow('internet', 'attention', 'unconfirmed', 'check_network_consent')
    return HealthRow('internet', 'ok', 'ok', 'none')


def _eval_clock(data: HealthInput) -> HealthRow:
    if data.now_s < MIN_VALID_CLOCK_S or data.now_s > MAX_VALID_CLOCK_S or data.clock_wrong:
        return HealthRow('clock', 'problem', 'wrong', 'open_clock')
    if data.clock_verified or data.session_phase == 'connected':
        return HealthRow('clock', 'ok', 'ok', 'none')
    if data.direct_skipped_for_privacy:
        return HealthRow('clock', 'attention', 'skipped_hidden', 'check_network_consent')
    return HealthRow('clock', 'attention', 'unverified', 'open_clock')


def _eval_network(data: HealthInput) -> HealthRow:
    if data.recovery_pending or data.dns_recovery_pending:
        code = 'dns_recovery' if data.dns_recovery_pending and not data.recovery_pending else 'recovery_pending'
        return HealthRow('network', 'problem', code, 'recover_settings')
    if data.portal:
        return HealthRow('network', 'problem', 'sign_in', 'open_sign_in')
    if not data.has_network:
        return HealthRow('network', 'problem', 'no_network', 'open_networks')
    if data.whitelist_active:
        return HealthRow('network', 'attention', 'approved_only', 'open_closed_net')
    if data.other_vpn:
        return HealthRow('network', 'attention', 'other_vpn', 'open_vpn_settings')
    if data.session_phase == 'connected' or (data.direct_probed and data.direct_has_answer):
        return HealthRow('network', 'ok', 'ordinary', 'none')
    if data.direct_skipped_for_privacy:
        return HealthRow('network', 'attention', 'skipped_hidden', 'check_network_consent')
    return HealthRow('network', 'attention', 'unknown', 'check_network_consent')


def _eval_other_vpn(data: HealthInput) -> HealthRow:
    if data.other_vpn:
        return HealthRow('other_vpn', 'problem', 'active', 'open_vpn_settings')
    if data.foreign_proxy is True:
        return HealthRow('other_vpn', 'attention', 'other_proxy', 'open_repair')
    if data.conflicts_unknown or data.foreign_proxy is None:
        return HealthRow('other_vpn', 'attention', 'unknown', 'open_repair')
    return HealthRow('other_vpn', 'ok', 'ok', 'none')


def _eval_lists(data: HealthInput) -> HealthRow:
    if not data.store_readable:
        return HealthRow('lists', 'problem', 'store_unreadable', 'open_keys')
    if not data.allow_public and data.own_servers > 0:
        return HealthRow('lists', 'ok', 'own_only', 'none', {'count': data.own_servers})
    if not data.allow_public:
        return HealthRow('lists', 'attention', 'none_enabled', 'open_keys')
    if data.lists_count <= 0:
        return HealthRow('lists', 'attention', 'not_loaded', 'refresh_lists')
    if data.lists_updated_s <= 0:
        return HealthRow('lists', 'attention', 'age_unknown', 'refresh_lists')
    if data.now_s < data.lists_updated_s:
        return HealthRow('lists', 'attention', 'future_date', 'open_clock')
    age_s = max(0, int(data.now_s - data.lists_updated_s))
    source = _safe_source(data.lists_source)
    extra = {'age_days': age_s // 86400, 'count': data.lists_count}
    if source:
        extra['source'] = source
    if age_s > LISTS_STALE_S:
        return HealthRow('lists', 'attention', 'stale', 'refresh_lists', extra)
    return HealthRow('lists', 'ok', 'fresh', 'none', extra)


def _eval_core(data: HealthInput) -> HealthRow:
    if not data.core_installed:
        code = 'missing' if not data.core_error else 'invalid'
        return HealthRow('core', 'problem', code, 'install_core')
    if data.session_phase in ('starting', 'checking', 'reconnecting'):
        return HealthRow('core', 'attention', 'busy', 'none')
    if data.session_phase == 'blocked':
        return HealthRow('core', 'problem', 'blocked', 'start_connection')
    if data.last_failed and data.session_phase != 'connected':
        return HealthRow('core', 'problem', 'stopped', 'start_connection')
    if data.guard_forged_seen:
        return HealthRow('core', 'attention', 'forged_seen', 'open_guard')
    if data.guard_plain_failed:
        return HealthRow('core', 'attention', 'plain_warning', 'open_guard')
    if data.session_phase == 'connected':
        return HealthRow('core', 'ok', 'running', 'none')
    return HealthRow('core', 'ok', 'ready', 'none')


def _eval_disk_space(data: HealthInput) -> HealthRow:
    if not data.data_writable:
        return HealthRow('disk_space', 'problem', 'unwritable', 'open_storage')
    if data.free_bytes < 0:
        return HealthRow('disk_space', 'attention', 'unknown', 'open_storage')
    mib = round(data.free_bytes / (1 << 20), 1)
    if data.free_bytes < SPACE_PROBLEM_BYTES:
        return HealthRow('disk_space', 'problem', 'critical', 'open_storage', {'free_mib': mib})
    if data.free_bytes < SPACE_ATTENTION_BYTES:
        return HealthRow('disk_space', 'attention', 'low', 'open_storage', {'free_mib': mib})
    return HealthRow('disk_space', 'ok', 'ok', 'none', {'free_mib': mib})


def _eval_version(data: HealthInput) -> HealthRow:
    source = _safe_source(data.update_source)
    if data.update_ready:
        extra = {'version': _sanitize_version(data.update_ready)}
        if source:
            extra['source'] = source
        return HealthRow('version', 'attention', 'ready', 'open_updates', extra)
    if data.update_known:
        extra = {'version': _sanitize_version(data.update_known)}
        if source:
            extra['source'] = source
        return HealthRow('version', 'attention', 'available', 'open_updates', extra)
    if not data.auto_update_on:
        return HealthRow('version', 'attention', 'auto_off', 'open_updates')
    extra = {'source': source} if source else None
    return HealthRow('version', 'ok', 'ok', 'none', extra)


_EVALUATORS = {
    'internet': _eval_internet,
    'clock': _eval_clock,
    'network': _eval_network,
    'other_vpn': _eval_other_vpn,
    'lists': _eval_lists,
    'core': _eval_core,
    'disk_space': _eval_disk_space,
    'version': _eval_version,
}


def _plain_text(data: HealthInput, rows: tuple[HealthRow, ...], overall: str, first: HealthRow | None) -> str:
    """Build a strictly sanitized report with no addresses, domains, paths or network names."""
    os_name = data.os_name if data.os_name in _ALLOWED_OS else 'other'
    lines = [
        REPORT_HEADER,
        f'version = {_sanitize_version(data.app_version)}',
        f'os = {os_name}',
        f'week = {_week_code(data.now_s)}',
    ]
    for row in rows:
        suffix = f' ({row.code})' if row.code != row.level else ''
        lines.append(f'{row.item} = {row.level}{suffix}')
    lists_source = _safe_source(data.lists_source)
    if lists_source:
        lines.append(f'lists_source = {lists_source}')
    update_source = _safe_source(data.update_source)
    if update_source:
        lines.append(f'update_source = {update_source}')
    summary_suffix = f' ({first.item})' if first is not None else ''
    lines.append(f'summary = {overall}{summary_suffix}')
    return '\n'.join(lines) + '\n'


def evaluate(data: HealthInput) -> HealthReport:
    """Pure evaluation returning rows, overall status, ONE first button and safe plain text."""
    rows = tuple(_EVALUATORS[name](data) for name in ITEMS)
    first_problem = next((row for row in rows if row.level == 'problem'), None)
    first_attention = next((row for row in rows if row.level == 'attention'), None)
    first = first_problem or first_attention
    overall = 'problem' if first_problem else 'attention' if first_attention else 'ok'
    first_action = (
        dict(action=first.action, item=first.item, code=first.code)
        if first is not None and first.action != 'none'
        else None
    )
    text = _plain_text(data, rows, overall, first)
    return HealthReport(
        rows=rows,
        overall=overall,
        first_issue=first,
        first_action=first_action,
        plain_text=text,
        direct_skipped=data.direct_skipped_for_privacy,
    )


def _storage_state(folder) -> tuple[int, bool]:
    """Return ``(free_bytes, writable)`` without modifying existing files."""
    target = folder
    try:
        while not target.exists() and target.parent != target:
            target = target.parent
        free = int(shutil.disk_usage(target).free)
    except OSError:
        free = -1
    writable = False
    try:
        with tempfile.TemporaryFile(dir=target) as probe:
            probe.write(b'1')
            probe.flush()
        writable = True
    except OSError:
        writable = False
    return free, writable


def _local_conflicts(service) -> tuple[bool, bool | None, bool]:
    """Read local VPN adapter and foreign proxy state safely without raising."""
    from ..connection import elevated
    from . import truth as service_truth

    other_vpn = False
    vpn_unknown = False
    with suppress(Exception):
        if service.connection.captured():
            # Our own TUN adapter is active; elevated.tunnel_name() would report it as 'VPN'.
            other_vpn = bool(getattr(service.truth, 'other_vpn', False))
        else:
            name = elevated.tunnel_name()
            if name == '':
                vpn_unknown = True
            else:
                other_vpn = bool(name)
    foreign_proxy: bool | None = None
    with suppress(Exception):
        manager = service.manager
        gateway = getattr(service.application, 'system_proxy', None)
        if manager is None and gateway is not None and gateway.status().get('state') == 'active':
            manager = gateway
        foreign_proxy = service_truth._foreign_proxy(manager)
    return other_vpn, foreign_proxy, vpn_unknown


def _lists_state(service) -> tuple[bool, int, int, float, str]:
    """Return ``(store_readable, own_count, public_count, updated_s, source_code)``."""
    own_count = 0
    public_count = 0
    updated_s = 0.0
    source_code = ''
    try:
        entries = list(service.entries())
    except UnblockError:
        return False, 0, 0, 0.0, ''
    except Exception:
        return False, 0, 0, 0.0, ''
    for entry, _ in entries:
        if entry.node.source == 'personal':
            own_count += 1
        else:
            public_count += 1
    with suppress(Exception):
        for sub in service.store.subscriptions():
            at = sub.get('updated')
            if type(at) in (int, float) and at > updated_s:
                updated_s = float(at)
    with suppress(Exception):
        from proxy_workbench.delivery import fallback_sources
        status = fallback_sources.diagnostic_snapshot(service.data)
        lists_info = status.get('lists') if isinstance(status, dict) else None
        if isinstance(lists_info, dict):
            checked_at = lists_info.get('at') or lists_info.get('updated_at')
            if type(checked_at) in (int, float) and checked_at > updated_s:
                updated_s = float(checked_at)
            source_code = _safe_source(lists_info.get('source') or lists_info.get('kind'))
    return True, own_count, public_count, updated_s, source_code


def _is_newer_version(candidate: str, reference: str) -> bool:
    if not candidate or not reference:
        return False
    try:
        from proxy_workbench.desktop import artifacts
        return artifacts.compare_versions(candidate, reference) > 0
    except Exception:
        return False


def _version_state(service) -> tuple[str, str, bool, str]:
    """Read local cached update metadata only. Never makes network requests."""
    update_ready = ''
    update_known = ''
    auto_on = True
    source_code = ''
    skipped = ''
    with suppress(Exception):
        from proxy_workbench.delivery import rollout
        from proxy_workbench.desktop.updates import version_notice
        cached = version_notice._load(service.data / version_notice.STATE_NAME)
        auto_on = bool(cached.get('enabled', False))
        candidate = cached.get('version') or ''
        skipped = cached.get('skipped_version') or ''
        if (
            candidate
            and _is_newer_version(candidate, PRODUCT_VERSION)
            and (not skipped or _is_newer_version(candidate, skipped))
            and not rollout.stopped(service.data, candidate)
        ):
            update_known = candidate
    with suppress(Exception):
        from proxy_workbench.delivery import fallback_sources, rollout
        status = fallback_sources.diagnostic_snapshot(service.data)
        upd = status.get('updates') if isinstance(status, dict) else None
        if isinstance(upd, dict):
            ver = upd.get('version') or ''
            if (
                type(ver) is str
                and ver
                and not update_known
                and _is_newer_version(ver, PRODUCT_VERSION)
                and (not skipped or _is_newer_version(ver, skipped))
                and not rollout.stopped(service.data, ver)
            ):
                update_known = ver
            source_code = _safe_source(upd.get('source') or upd.get('kind'))
    return update_ready, update_known, auto_on, source_code


def _is_hidden(service) -> bool:
    opts = service.options()
    return bool(
        service.promise.closed_wish()
        or service.guard.holds
        or opts.get('hide_address')
        or opts.get('shield', 'one') != 'one'
    )


async def _default_direct_probe(service) -> dict:
    """Ask portal, names and clock directly with short timeouts."""
    from ..diagnosis import diagnose
    from . import truth as service_truth

    direct = service.sites.direct()
    portal_ok = False
    names_ok = False
    clock_bad = False
    clock_ok = False
    with suppress(Exception):
        async with asyncio.timeout(5.0):
            portal_ok, names_ok = await asyncio.gather(
                diagnose.portal(direct, timeout=4.0),
                diagnose.names_answer(direct, timeout=4.0),
            )
    with suppress(Exception):
        async with asyncio.timeout(6.0):
            hosts = getattr(service_truth, '_CLOCKS', None)
            time_fn = getattr(service_truth, '_time', None)
            if hosts and callable(time_fn):
                rows = await asyncio.gather(*(time_fn(host, 4.0) for host in hosts))
                valid_clock = any(type(r) is not str and r is not None and abs(r) < 3600 for r in rows)
                clock_bad = (not valid_clock) and sum(r is not None for r in rows) >= 2
                clock_ok = valid_clock
            else:
                clock_bad = bool(await service_truth.clock_wrong(timeout=4.0))
                clock_ok = False
    return dict(
        portal=bool(portal_ok),
        answered=bool(portal_ok or names_ok),
        clock_wrong=clock_bad,
        clock_verified=clock_ok,
    )


def _core_error(service, core: dict) -> str:
    if core.get('installed'):
        return ''
    with suppress(Exception):
        from proxy_workbench.vpn import distribution as vpn_distribution
        code = str(vpn_distribution.status(service.data).get('code') or '')
        if code and code not in ('ok', 'not_installed'):
            return code
    return ''


async def collect(service, *, agree: bool = False, direct_probe=None, now_s: float | None = None) -> HealthReport:
    """Gather all facts for ``service`` and evaluate them.

    Never asks the network directly while the address is hidden unless ``agree=True``.
    """
    from . import check as service_check

    now_value = time.time() if now_s is None else float(now_s)
    opts = service.options()
    session = service.connection.view()
    auto_view = service.auto.view()
    guard_view = service.guard.view()
    core = service.core()
    core_error = await blocking(_core_error, service, core)

    has_network = bool(await blocking(service.network))
    free_bytes, writable = await blocking(_storage_state, service.data)
    other_vpn, foreign_proxy, vpn_unknown = await blocking(_local_conflicts, service)
    store_ok, own_count, public_count, lists_updated_s, lists_source = await blocking(_lists_state, service)
    update_ready, update_known, auto_on, update_source = await blocking(_version_state, service)

    hidden = _is_hidden(service)
    portal = session.get('reason') == 'sign_in_first'
    clock_wrong = session.get('reason') == 'clock_wrong'
    clock_verified = False
    direct_probed = False
    direct_has_answer = False
    direct_skipped = False
    auto_whitelist = False
    already_connected = session.get('phase') == 'connected'

    if has_network and not other_vpn and not (already_connected and not portal and not clock_wrong and not agree):
        if hidden and not agree:
            direct_skipped = True
        else:
            probe = direct_probe or (lambda: _default_direct_probe(service))
            try:
                result = await probe()
            except Exception:
                result = None
            if isinstance(result, dict):
                direct_probed = True
                portal = portal or bool(result.get('portal'))
                direct_has_answer = bool(result.get('answered'))
                clock_wrong = clock_wrong or bool(result.get('clock_wrong'))
                clock_verified = bool(result.get('clock_verified'))
                auto_whitelist = bool(result.get('whitelist_active', False))
            else:
                direct_probed = True
                direct_has_answer = False

    seen = guard_view.get('seen') or {}
    guard_forged_seen = bool(seen.get('sites', {}).get('ok') is False)
    guard_plain_failed = bool(seen.get('plain', {}).get('ok') is False)
    break_pending = (service.folder / service_check.BREAK_MARKER).exists()
    recovery_pending = bool(
        (service.marks.get('system_proxy') and service.connection.unsettled() and not service.restoring)
        or break_pending
    )
    last_failed = bool(
        (auto_view.get('code') and auto_view.get('code') not in ('cancelled', 'connected'))
        or session.get('code') in ('no_working_node', 'node_unavailable', 'core_crashed', 'invalid_core_config')
    )
    whitelist_active = auto_whitelist or auto_view.get('network') == 'limited' or auto_view.get('code') == 'entry_needed'

    data = HealthInput(
        now_s=now_value,
        app_version=PRODUCT_VERSION,
        os_name=_os_label(),
        has_network=has_network,
        portal=portal,
        direct_probed=direct_probed,
        direct_has_answer=direct_has_answer,
        direct_skipped_for_privacy=direct_skipped,
        whitelist_active=whitelist_active,
        recovery_pending=recovery_pending,
        dns_recovery_pending=bool(service.dns_recovery),
        clock_wrong=clock_wrong,
        clock_verified=clock_verified,
        other_vpn=other_vpn,
        foreign_proxy=foreign_proxy,
        conflicts_unknown=vpn_unknown,
        store_readable=store_ok,
        allow_public=bool(opts.get('allow_public', True)),
        own_servers=own_count,
        lists_count=public_count,
        lists_updated_s=lists_updated_s,
        lists_source=lists_source,
        core_installed=bool(core.get('installed')),
        core_error=core_error,
        session_phase=str(session.get('phase') or 'stopped'),
        session_code=str(session.get('code') or ''),
        last_failed=last_failed,
        guard_forged_seen=guard_forged_seen,
        guard_plain_failed=guard_plain_failed,
        free_bytes=free_bytes,
        data_writable=writable,
        update_ready=update_ready,
        update_known=update_known,
        auto_update_on=auto_on,
        update_source=update_source,
    )
    return evaluate(data)


@job('health.check', key='health', wait=True, agree=(bool, False))
async def health_check(service, job, agree):
    """Run the one-button self-check on explicit user request."""
    report = await collect(service, agree=agree)
    return report.public()

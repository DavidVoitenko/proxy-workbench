"""Purpose-aware server selection mirroring native/android-vpn/engine/task.go.

Supported purposes:
- 'everything' (default): zero extra probes, identical to existing behaviour.
- 'video': bounded download speed check (<= 1 MB per candidate, skipped on metered networks).
- 'calls': UDP delay, spread and packet loss (spread weight 2).
- 'games': UDP delay, spread and packet loss (spread weight 1, tighter delay/spread caps).
- 'ai': uses the existing AI service selection and steady-address rule, falling back cleanly.

Protections (hide_address, country, avoid_countries, checked_only, shield) always win.
"""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
import time
from urllib.parse import quote

from ..nodes.model import UnblockError
from . import loss as service_loss
from .jobs import action, blocking, job


PURPOSES = ('everything', 'video', 'calls', 'games', 'ai')
DEFAULT = 'everything'

# Exact constants from native/android-vpn/engine/task.go and loss.go.
TASK_BUDGET = 6.0
TASK_CANDIDATES = 5
TASK_VIDEO_BYTES = 1_000_000
TASK_VIDEO_MIN_BYTES = 64 << 10
TASK_VIDEO_WAIT = 4.0
TASK_VIDEO_MIN_KBPS = 2000

TASK_UDP_PROBES = 10
TASK_UDP_WINDOW = 1.2
TASK_UDP_STEP = 0.06
TASK_UDP_TAIL = 0.45

TASK_CALLS_MAX_MS = 250
TASK_CALLS_MAX_SPREAD = 80
TASK_CALLS_MAX_LOSS = service_loss.FAIR_MAX  # 5

TASK_GAMES_MAX_MS = 180
TASK_GAMES_MAX_SPREAD = 60
TASK_GAMES_MAX_LOSS = service_loss.FAIR_MAX  # 5

LOSS_PENALTY_PER_PCT = service_loss.PENALTY_MS_PER_PCT  # 15
UNVERIFIED_VIDEO_NUM = 85
UNVERIFIED_VIDEO_DEN = 100
UNVERIFIED_UDP_PENALTY = 120

SPEED_SOURCES = (
    ('https://speed.cloudflare.com/__down?bytes={bytes}', False),
    ('https://cachefly.cachefly.net/50mb.test', True),
)


def clean(value):
    """Validate a purpose string. Empty or None normalizes to 'everything'."""
    if value is None or value == '':
        return DEFAULT
    if type(value) is not str:
        raise UnblockError('invalid_request')
    key = value.strip().lower()
    if not key:
        return DEFAULT
    if key not in PURPOSES:
        raise UnblockError('invalid_request')
    return key


def current(service):
    """Saved purpose for `service`, defaulting safely to 'everything'."""
    private = getattr(service, 'private', None)
    if private is None:
        return DEFAULT
    raw = private.get('purpose', DEFAULT)
    return raw if type(raw) is str and raw in PURPOSES else DEFAULT


def loss_penalty(loss_pct):
    """Exact match with lossScorePenalty in native/android-vpn/engine/loss.go."""
    if loss_pct is None or loss_pct <= 0:
        return 0
    return min(100, int(loss_pct)) * LOSS_PENALTY_PER_PCT


def kilobits(got_bytes, took_seconds):
    """Exact match with Go kilobits(got, took): integer kbps or 0."""
    if got_bytes <= 0 or took_seconds <= 0:
        return 0
    return int((int(got_bytes) * 8) / (float(took_seconds) * 1000.0))


def fits(purpose, *, kbps=0, udp_ms=0, spread_ms=0, loss_pct=0):
    """Exact match with taskFits in native/android-vpn/engine/task.go."""
    loss_val = 0 if loss_pct is None else int(loss_pct)
    kbps_val = 0 if kbps is None else int(kbps)
    udp_val = 0 if udp_ms is None else int(udp_ms)
    spread_val = -1 if spread_ms is None else int(spread_ms)
    if purpose == 'video':
        return kbps_val >= TASK_VIDEO_MIN_KBPS
    if purpose == 'calls':
        return (0 < udp_val <= TASK_CALLS_MAX_MS
                and 0 <= spread_val <= TASK_CALLS_MAX_SPREAD
                and loss_val <= TASK_CALLS_MAX_LOSS)
    if purpose == 'games':
        return (0 < udp_val <= TASK_GAMES_MAX_MS
                and 0 <= spread_val <= TASK_GAMES_MAX_SPREAD
                and loss_val <= TASK_GAMES_MAX_LOSS)
    return False


def _metric(metrics, item):
    entry = metrics.get(item)
    if not isinstance(entry, dict):
        return 0, 0, 0, 0
    kbps = int(entry.get('kbps') or 0)
    udp_ms = int(entry.get('udp_ms') or 0)
    raw_spread = entry.get('spread_ms')
    spread_ms = -1 if raw_spread is None else int(raw_spread)
    raw_loss = entry.get('loss_pct')
    loss_pct = -1 if raw_loss is None else int(raw_loss)
    return kbps, udp_ms, spread_ms, loss_pct


def rank_candidates(purpose, candidates, metrics, unverified_fn=None):
    """Rank candidates matching native/android-vpn/engine/task.go evaluateTask.

    Never drops candidates. Returns `(ordered, matched)`.
    """
    items = list(candidates)
    if purpose not in ('video', 'calls', 'games') or not items:
        return items, True
    fit, rest = [], []
    for item in items:
        kbps, udp_ms, spread_ms, loss_pct = _metric(metrics, item)
        if fits(purpose, kbps=kbps, udp_ms=udp_ms, spread_ms=spread_ms, loss_pct=loss_pct):
            fit.append(item)
        else:
            rest.append(item)
    if not fit:
        return items, False

    def key_video(item):
        kbps, _, _, _ = _metric(metrics, item)
        unv = bool(unverified_fn(item)) if unverified_fn is not None else False
        eff = (kbps * UNVERIFIED_VIDEO_NUM) // UNVERIFIED_VIDEO_DEN if unv else kbps
        return (-eff, unv, -kbps)

    weight = 2 if purpose == 'calls' else 1

    def key_udp(item):
        _, udp_ms, spread_ms, loss_pct = _metric(metrics, item)
        unv = bool(unverified_fn(item)) if unverified_fn is not None else False
        sa = max(0, spread_ms)
        la = max(0, loss_pct)
        score = udp_ms + weight * sa + loss_penalty(loss_pct) + (UNVERIFIED_UDP_PENALTY if unv else 0)
        if purpose == 'calls':
            return (score, la, sa, udp_ms)
        return (score, la, udp_ms, sa)

    fit.sort(key=key_video if purpose == 'video' else key_udp)
    return fit + rest, True


def ranks_from(purpose, ordered, metrics):
    """Map fitting IDs to 1-based rank, mirroring openRequest.ranks in task.go."""
    out = {}
    for item in ordered:
        kbps, udp_ms, spread_ms, loss_pct = _metric(metrics, item)
        if fits(purpose, kbps=kbps, udp_ms=udp_ms, spread_ms=spread_ms, loss_pct=loss_pct):
            out[item] = len(out) + 1
    return out


def measure_video(proxy_url, *, sources=SPEED_SOURCES, limit_bytes=TASK_VIDEO_BYTES,
                  min_bytes=TASK_VIDEO_MIN_BYTES, timeout=TASK_VIDEO_WAIT, verify=None,
                  allow_loopback_http=False):
    """Bounded download through `proxy_url`, returning kbps or 0.

    Hard-capped at `TASK_VIDEO_BYTES` (1 MB) per call.
    """
    import httpx
    if limit_bytes <= 0 or timeout <= 0:
        return 0
    limit = min(int(limit_bytes), TASK_VIDEO_BYTES)
    if verify is None:
        from proxy_workbench.base import tls
        verify = tls.default_context()
    deadline = time.monotonic() + float(timeout)
    client_kwargs = dict(
        verify=verify,
        trust_env=False,
        timeout=httpx.Timeout(float(timeout), connect=min(float(timeout), 3.0)),
        follow_redirects=False,
    )
    if proxy_url:
        client_kwargs['proxy'] = proxy_url
    try:
        with httpx.Client(**client_kwargs) as client:
            for template, is_range in sources:
                left = deadline - time.monotonic()
                if left <= 0:
                    return 0
                url = template if is_range else template.format(bytes=limit)
                if not allow_loopback_http and url.startswith('http://'):
                    continue
                headers = {'User-Agent': 'WorkbenchVPN'}
                if is_range:
                    headers['Range'] = f'bytes=0-{max(limit, 1) - 1}'
                try:
                    with client.stream('GET', url, headers=headers, timeout=left) as reply:
                        if reply.status_code not in (200, 206):
                            continue
                        began = time.monotonic()
                        got = 0
                        read_err = None
                        try:
                            for chunk in reply.iter_bytes(chunk_size=32 << 10):
                                if not chunk:
                                    continue
                                take = min(len(chunk), limit - got)
                                got += take
                                if got >= limit or time.monotonic() >= deadline:
                                    break
                        except Exception as exc:
                            read_err = exc
                        took = time.monotonic() - began
                        if got < min_bytes:
                            return 0
                        if got < limit and read_err is not None and took < 0.5:
                            return 0
                        return kilobits(got, took)
                except (httpx.HTTPError, OSError, ValueError):
                    continue
    except (httpx.HTTPError, OSError, ValueError):
        return 0
    return 0


def measure_udp(port, *, login=None, echoes=None, probes=TASK_UDP_PROBES,
                window=TASK_UDP_WINDOW, interval=TASK_UDP_STEP, tail=TASK_UDP_TAIL):
    """Run bounded STUN UDP loss/delay probe matching Android measureTaskUDPLoss."""
    use_echoes = service_loss.ECHOES if echoes is None else echoes
    stats = service_loss.probe_loss(
        port,
        echoes=use_echoes,
        probes=probes,
        window=window,
        interval=interval,
        tail=tail,
        login=login,
        drop_outlier=True,
    )
    if not isinstance(stats, dict) or not stats.get('ok'):
        return dict(udp_ms=0, spread_ms=-1, loss_pct=100 if isinstance(stats, dict) else -1)
    return dict(
        udp_ms=int(stats.get('delay_ms') or 0),
        spread_ms=int(stats['spread_ms']) if stats.get('spread_ms') is not None else -1,
        loss_pct=int(stats['loss_pct']) if stats.get('loss_pct') is not None else -1,
    )


def _proxy_url(port, user, password):
    return f'http://{quote(str(user), safe="")}:{quote(str(password), safe="")}@127.0.0.1:{int(port)}'


def _shield_active(service):
    if service.options().get('shield', 'one') != 'one':
        return True
    promise = getattr(service, 'promise', None)
    if promise is not None and callable(getattr(promise, 'options', None)):
        if promise.options().get('shield', 'one') != 'one':
            return True
    settings = getattr(getattr(service, 'connection', None), 'settings', None) or {}
    if settings.get('shield', 'one') != 'one':
        return True
    return False


def _can_switch_purpose(service):
    connection = service.connection
    settings = connection.settings or {}
    if connection.session is None or settings.get('chain') or settings.get('without_server'):
        return False
    if settings.get('pairs') or settings.get('game_mode'):
        return False
    if _shield_active(service):
        return False
    if service.private.get('selected') or settings.get('strategy') == 'manual':
        return False
    return True


def _filter_exits(service, nodes):
    """Keep only nodes passing exit/country/avoided protections when exit proof is required."""
    connection = service.connection
    settings = connection.settings or {}
    exits = getattr(service, 'exits', None)
    if exits is None or not callable(getattr(exits, 'needed', None)) or not exits.needed(settings):
        return list(nodes)
    if not hasattr(connection, '_proven'):
        return list(nodes)
    from .rules import avoided
    options = connection.options(settings, connection.bypass_port(), nodes)
    try:
        proven_nodes = list(connection._proven(nodes, options, cached_address=True))
    except UnblockError:
        return []
    check_country = bool(settings.get('country') or service.options().get('avoid_countries')
                         or settings.get('avoid_countries'))
    if not check_country:
        return proven_nodes
    kept = []
    for node in proven_nodes:
        seen = exits.lately(node)
        place = getattr(seen, 'country', None)
        if settings.get('country') and place != settings['country'] and (place is not None or node.source == 'public'):
            continue
        if avoided(service, node.key[:16], place, settings):
            continue
        kept.append(node)
    return kept


def evaluate_session(service, purpose_name, *, budget=TASK_BUDGET, video_sources=None,
                     udp_echoes=None, verify=None, allow_loopback_http=False):
    """Measure up to TASK_CANDIDATES nodes on the running session without disturbing traffic."""
    from ..nodes.profile import carries_udp, proven

    purpose_name = clean(purpose_name)
    if purpose_name in ('everything', 'ai'):
        return dict(purpose=purpose_name, matched=True, note=None, best_id=None, ordered=[], ranks={}, metrics={})

    connection = service.connection
    session = connection.session
    if session is None:
        return dict(purpose=purpose_name, matched=False, note='not_running', best_id=None, ordered=[], ranks={}, metrics={})

    state = session.state()
    if purpose_name == 'video' and state.get('metered') is True:
        return dict(purpose='video', matched=True, note='metered_skipped', best_id=None, ordered=[], ranks={}, metrics={})

    if not _can_switch_purpose(service):
        return dict(purpose=purpose_name, matched=True, note='held', best_id=None, ordered=[], ranks={}, metrics={})

    checked_only = bool(service.options().get('checked_only'))
    working = sorted(
        (row for row in state.get('nodes', ()) if row.get('code') is None),
        key=lambda row: row.get('delay') or 9999,
    )
    candidates = []
    node_by_id = {}
    for row in working:
        ident = row['id']
        with suppress(UnblockError):
            node = service.find(ident)
            if checked_only and not proven(node):
                continue
            if purpose_name in ('calls', 'games') and not carries_udp(node):
                continue
            candidates.append(ident)
            node_by_id[ident] = node

    if not candidates:
        return dict(purpose=purpose_name, matched=False, note='fallback', best_id=None, ordered=[], ranks={}, metrics={})

    sample_nodes = _filter_exits(service, [node_by_id[ident] for ident in candidates[:TASK_CANDIDATES * 4]])[:TASK_CANDIDATES]
    if not sample_nodes:
        return dict(purpose=purpose_name, matched=False, note='fallback', best_id=None, ordered=candidates, ranks={}, metrics={})
    candidates = [node.key[:16] for node in sample_nodes] + [
        ident for ident in candidates if ident not in {node.key[:16] for node in sample_nodes}
    ]
    sources = SPEED_SOURCES if video_sources is None else video_sources
    deadline = time.monotonic() + float(budget)
    metrics = {}

    def ask_all(rows):
        if not rows:
            return {}
        found = {}

        def probe_one(item):
            way, port, user, password = item
            node = way[0]
            ident = node.key[:16]
            left = deadline - time.monotonic()
            if left <= 0:
                return ident, None
            if purpose_name == 'video':
                rate = measure_video(
                    _proxy_url(port, user, password),
                    sources=sources,
                    limit_bytes=TASK_VIDEO_BYTES,
                    timeout=min(TASK_VIDEO_WAIT, left),
                    verify=verify,
                    allow_loopback_http=allow_loopback_http,
                )
                return ident, dict(kbps=rate, udp_ms=0, spread_ms=-1, loss_pct=-1)
            udp = measure_udp(
                port,
                login=(user, password),
                echoes=udp_echoes,
                window=min(TASK_UDP_WINDOW, max(0.3, left)),
            )
            return ident, dict(kbps=0, **udp)

        with ThreadPoolExecutor(max_workers=len(rows)) as pool:
            for ident, data in pool.map(probe_one, rows):
                if data is not None:
                    found[ident] = data
        return found

    if hasattr(session, 'beside'):
        res = session.beside([(node,) for node in sample_nodes], ask_all)
        if isinstance(res, dict):
            metrics = res
    else:
        return dict(purpose=purpose_name, matched=False, note='fallback', best_id=None, ordered=candidates, ranks={}, metrics={})

    ordered, matched = rank_candidates(
        purpose_name,
        candidates,
        metrics,
        unverified_fn=lambda ident: not proven(node_by_id[ident]),
    )
    ranks = ranks_from(purpose_name, ordered, metrics) if matched else {}
    best_id = ordered[0] if (matched and ordered) else None
    note = None if matched else 'fallback'
    return dict(
        purpose=purpose_name,
        matched=matched,
        note=note,
        best_id=best_id,
        ordered=ordered,
        ranks=ranks,
        metrics=metrics,
    )


async def _switch_checked(service, target_id, *, expected_current=None):
    """Switch to `target_id` while enforcing existing address/country/shield protections.

    Prefers switching in-place via `session._route_to` so spare servers stay in the pool
    and `service.private['selected']` is never permanently pinned.
    """
    connection, auto = service.connection, service.auto
    session = connection.session
    if session is None or not _can_switch_purpose(service):
        return False
    state = session.state()
    before_id = (state.get('current') or {}).get('id')
    if expected_current is not None and before_id != expected_current:
        return False
    if before_id == target_id:
        return True
    try:
        node = service.find(target_id)
    except UnblockError:
        return False
    settings = connection.settings or {}
    if not await blocking(_filter_exits, service, [node]):
        return False
    # Preferred path on a live runtime.Session: switch active route without pinning or dropping spares.
    if (all(hasattr(session, attr) for attr in ('_op', '_route_to', '_live', '_members', 'permitted'))
            and hasattr(session, '_options') and hasattr(session, '_core')):
        def route_live():
            with session._op:
                if (connection.session is not session or not _can_switch_purpose(service)
                        or getattr(session, '_state', None) != 'on' or session._core is None
                        or getattr(session._options, 'game_mode', False)):
                    return False
                live_node = next((item for item in session._live if item.key == node.key), None)
                if live_node is None or live_node.name not in session._members():
                    return None
                if not session.permitted(live_node, session._options):
                    return False
                session._route_to(live_node.name)
                return True

        routed = await blocking(route_live)
        if routed is not None:
            return bool(routed)
    if settings.get('hide_address') or settings.get('country') or service.options().get('avoid_countries'):
        if hasattr(connection, 'swap'):
            def unchanged(restoring=False):
                if connection.session is not session or (not restoring and not _can_switch_purpose(service)):
                    raise UnblockError('cancelled')
            try:
                await connection.swap([node], dict(settings), unchanged)
                return True
            except UnblockError:
                return False
    was_selected = service.private.get('selected')
    with suppress(UnblockError):
        await blocking(connection.select, target_id)
        while connection.starting or connection._turn.locked():
            await asyncio.sleep(0.05)
        if settings.get('hide_address'):
            hidden = await auto._measure()
            if auto._refused(hidden):
                if before_id:
                    await blocking(connection.select, before_id)
                service.private.set(selected=was_selected)
                return False
        service.private.set(selected=was_selected)
        return True
    return False


async def switch_to_faster(service, offer):
    """Switch to a previously offered faster server if still valid and permitted."""
    if not isinstance(offer, dict) or not offer.get('id'):
        return False
    session = service.connection.session
    if session is None or not _can_switch_purpose(service):
        return False
    current_offer = session.faster_offer() if hasattr(session, 'faster_offer') else None
    if current_offer is None or current_offer.get('id') != offer.get('id'):
        return False
    ok = await _switch_checked(service, offer['id'], expected_current=offer.get('for_id'))
    if hasattr(session, 'clear_faster'):
        session.clear_faster()
    return ok


async def apply_after_connect(service, purpose_name=None):
    """Evaluate and apply purpose right after a connection opens. Safe no-op for 'everything'."""
    name = clean(purpose_name if purpose_name is not None else current(service))
    if name in ('everything', 'ai'):
        return None
    if not _can_switch_purpose(service):
        return None
    result = await blocking(evaluate_session, service, name)
    service.truth.set_purpose_note(
        name,
        matched=result['matched'],
        note=result['note'],
        ranks=result['ranks'],
    )
    if result['matched'] and result['best_id']:
        current_id = (service.connection.session.state().get('current') or {}).get('id') if service.connection.session else None
        if current_id and result['best_id'] != current_id:
            switched = await _switch_checked(service, result['best_id'], expected_current=current_id)
            result['switched'] = switched
    return result


def view(service):
    return service.truth._purpose_view()


@action('purpose.get')
def purpose_get(service):
    return view(service)


@action('purpose.set', purpose=str)
def purpose_set(service, purpose):
    value = clean(purpose)
    service.private.set(purpose=value)
    service.truth.clear_purpose_note(value)
    return view(service)


@job('purpose.apply', key='purpose', purpose=(str, None))
async def purpose_apply(service, job, purpose):
    value = clean(purpose if purpose is not None else current(service))
    service.private.set(purpose=value)
    service.truth.clear_purpose_note(value)
    if value == 'everything':
        return view(service)
    if service.connection.session is None:
        return view(service)
    if value == 'ai':
        if not _can_switch_purpose(service):
            service.truth.set_purpose_note('ai', matched=True, note='held', ranks={})
            return {**view(service), 'matched': True}
        from ..nodes.profile import proven
        from proxy_workbench.proxies.checks import ai_services
        from . import sites as service_sites
        session = service.connection.session
        settings = service.connection.settings or {}
        ai_hosts = list(ai_services.expand(ai_services.ALL))
        ok = False
        if settings.get('mode') != 'blocked':
            port = session.port
            creds = session.credentials() if hasattr(session, 'credentials') else None
            found = await service_sites.visits(service.sites.network(port, login=creds), ai_hosts, 6.0)
            ok = bool(found) and not any(found.values())
            if ok:
                service.truth.set_purpose_note('ai', matched=True, note=None, ranks={})
                return {**view(service), 'matched': True, 'switched': False}
        switched = False
        best_id = None
        if hasattr(session, 'beside'):
            state = session.state()
            current_id = (state.get('current') or {}).get('id')
            checked_only = bool(service.options().get('checked_only'))
            working = sorted(
                (row for row in state.get('nodes', ()) if row.get('code') is None and row.get('id') != current_id),
                key=lambda row: row.get('delay') or 9999,
            )
            others = []
            for row in working:
                with suppress(UnblockError):
                    node = service.find(row['id'])
                    if checked_only and not proven(node):
                        continue
                    others.append(node)
            sample_nodes = await blocking(_filter_exits, service, others) if others else []
            sample_nodes = sample_nodes[:TASK_CANDIDATES]
            if sample_nodes:
                def ask_ai(rows):
                    if not rows:
                        return []
                    async def check_all():
                        async def check_one(item):
                            way, g_port, g_user, g_pass = item
                            node = way[0]
                            net = service.sites.network(g_port, login=(g_user, g_pass))
                            res = await service_sites.visits(net, ai_hosts, 6.0)
                            return node.key[:16], bool(res) and not any(res.values())
                        return await asyncio.gather(*(check_one(item) for item in rows))
                    return asyncio.run(check_all())
                answers = await blocking(session.beside, [(node,) for node in sample_nodes], ask_ai)
                for ident, passed in (answers or ()):
                    if passed:
                        best_id = ident
                        break
                if best_id and current_id:
                    switched = await _switch_checked(service, best_id, expected_current=current_id)
                    ok = switched
        service.truth.set_purpose_note('ai', matched=ok, note=None if ok else 'fallback', ranks={})
        return {**view(service), 'matched': ok, 'best_id': best_id, 'switched': switched}
    result = await blocking(evaluate_session, service, value)
    service.truth.set_purpose_note(value, matched=result['matched'], note=result['note'], ranks=result['ranks'])
    switched = False
    if result['matched'] and result['best_id']:
        current_id = (service.connection.session.state().get('current') or {}).get('id') if service.connection.session else None
        if current_id and result['best_id'] != current_id:
            switched = await _switch_checked(service, result['best_id'], expected_current=current_id)
    return {**view(service), 'matched': result['matched'], 'best_id': result['best_id'], 'switched': switched}


@job('faster.switch', key='faster')
async def faster_switch(service, job):
    offer = service.truth._faster_view()
    if offer is None:
        raise UnblockError('not_running')
    ok = await switch_to_faster(service, offer)
    if not ok:
        raise UnblockError('no_working_node')
    return dict(switched=True, id=offer['id'], name=offer['name'])


@action('faster.dismiss')
def faster_dismiss(service):
    session = service.connection.session
    if session is not None and hasattr(session, 'dismiss_faster'):
        session.dismiss_faster()
    return dict(ok=True)


@action('faster.auto', enabled=bool)
def faster_auto(service, enabled):
    service.private.set(faster_auto=bool(enabled))
    return view(service)

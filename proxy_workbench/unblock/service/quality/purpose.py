"""What the VPN is for: everything, video, calls, games or AI. The server that suits it carries the traffic.

Without a choice nothing here asks anybody. With one the servers of the connection, which all work already, are compared
beside it: the speed of a short download for video, the answers of a STUN server for calls and games, the services
themselves for AI. The limits and the order are those of `native/android-vpn/engine/task.go`, so the phone and the computer
choose alike. When nobody fits the connection stays as it is, and the page says so.

A choice never weakens a protection: only servers that may carry the traffic anyway are compared, and where the person
has fixed the server, two of them or an order, nothing is changed.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
import time
from urllib.parse import quote

from ...nodes.model import UnblockError
from . import loss as service_loss
from ..jobs import action, blocking, job


PURPOSES = ('everything', 'video', 'calls', 'games', 'ai')
DEFAULT = 'everything'

# The numbers of native/android-vpn/engine/task.go and loss.go.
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

#: Milliseconds of unevenness after which a server is asked once more. A busy computer makes answers late as well.
UNEVEN = 30
#: Seconds for all downloads together. One after the other: at the same time they would share the line of the person.
VIDEO_BUDGET = 12.0
AI_TIMEOUT = 8.0
#: Seconds until the servers are compared again when the one in use does not fit: for small questions, and for downloads.
AGAIN, AGAIN_VIDEO = 15 * 60.0, 2 * 3600.0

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
    """What the person has chosen."""
    saved = service.private.get('purpose', DEFAULT)
    return saved if saved in PURPOSES else DEFAULT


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
                  min_bytes=TASK_VIDEO_MIN_BYTES, timeout=TASK_VIDEO_WAIT, verify=None):
    """kbit/s of one download of at most `limit_bytes` through `proxy_url`, or 0. Blocks."""
    import httpx
    from proxy_workbench.base import tls
    limit, end = min(int(limit_bytes), TASK_VIDEO_BYTES), time.monotonic() + timeout
    if limit <= 0 or timeout <= 0:
        return 0
    with suppress(httpx.HTTPError, OSError, ValueError), httpx.Client(
            verify=verify or tls.default_context(), trust_env=False, proxy=proxy_url, follow_redirects=False) as client:
        for template, in_parts in sources:
            if (left := end - time.monotonic()) <= 0:
                return 0
            headers = {'User-Agent': 'WorkbenchVPN', **({'Range': f'bytes=0-{limit - 1}'} if in_parts else {})}
            try:
                with client.stream('GET', template if in_parts else template.format(bytes=limit), headers=headers,
                                   timeout=httpx.Timeout(left)) as reply:
                    if reply.status_code not in (200, 206):
                        continue
                    return _rate(reply, limit, min_bytes, end)
            except (httpx.HTTPError, OSError, ValueError):
                continue
    return 0


def _rate(reply, limit, least, end):
    got, began, broken = 0, time.perf_counter(), False      # The other clock of Windows moves in steps of 16 ms.
    try:
        for chunk in reply.iter_raw(chunk_size=32 << 10):
            got = min(limit, got + len(chunk))
            if got >= limit or time.monotonic() >= end:
                break
    except Exception:                       # The time is over, or the server has gone. What has come counts.
        broken = True
    took = time.perf_counter() - began
    if got < least or broken and got < limit and took < .5:
        return 0
    return kilobits(got, took)


def measure_udp(port, *, login=None, line=None, echoes=None):
    """Delay, spread and loss of ten questions to STUN servers, as the phone asks them. Blocks."""
    stats = service_loss.probe_loss(
        port, echoes=echoes or service_loss.ECHOES, probes=TASK_UDP_PROBES, window=TASK_UDP_WINDOW, interval=TASK_UDP_STEP,
        tail=TASK_UDP_TAIL, login=login, line=line, warm=TASK_UDP_WINDOW, drop_outlier=True)
    if stats is None:
        return dict(udp_ms=0, spread_ms=-1, loss_pct=-1)
    return dict(udp_ms=stats['delay_ms'] or 0, spread_ms=stats['spread_ms'], loss_pct=stats['loss_pct'])


def proxy_url(port, user, password):
    return f'http://{quote(user, safe="")}:{quote(password, safe="")}@127.0.0.1:{int(port)}'


# -- who may be compared ---------------------------------------------------------

def may_choose(service):
    """Whether the server is ours to choose. Not when the person has fixed one, an order, two servers or Tor."""
    connection = service.connection
    settings = connection.settings
    return not (connection.session is None or settings.get('chain') or settings.get('pairs') or settings.get('without_server')
                or settings.get('game_mode') or settings.get('two_paths') or settings.get('strategy') == 'manual' or service._chosen_order(settings)
                or settings.get('shield', 'one') != 'one' or service.options()['shield'] != 'one'
                or service.promise.options()['shield'] != 'one' or service.private.get('selected'))


def working(service, session):
    """The servers of the session that answer, the one in use first and then the quickest. A stranger only helps out where
    the person has servers of his own."""
    from ...nodes.profile import proven
    state = session.state()
    here = (state['current'] or {}).get('id')
    found = []
    for row in sorted((row for row in state['nodes'] if row['code'] is None), key=lambda row: (
            row['id'] != here, row['delay'] or 9999)):
        with suppress(UnblockError):
            node = service.find(row['id'])
            if proven(node) or not service.options().get('checked_only'):
                found.append(node)
    own = [node for node in found if node.source == 'personal']
    return own if own and service.connection.settings.get('strategy') == 'fallback' else found


def talks(service, node):
    """Whether datagrams can pass through this server, as far as anybody knows."""
    from ...nodes.profile import carries_udp
    return carries_udp(node) and service.truth._known((node.key[:16], service.network())) is not False


async def permitted(service, nodes):
    """Those that may carry the traffic under the promises and the countries of this connection."""
    from ..rules import avoided
    connection, exits = service.connection, service.exits
    session, settings = connection.session, connection.settings
    if session is None:
        return []
    nodes = [node for node in nodes if session.permitted(node, session.options)]
    if nodes and exits.needed(settings):
        try:
            options = connection.options(settings, connection.bypass_port(), nodes)
            nodes = list(await connection._proven(nodes, options, cached_address=True))
        except UnblockError:
            return []
    found = []
    for node in nodes:
        place = getattr(exits.lately(node), 'country', None)
        if settings.get('country') and place != settings['country'] and (place is not None or node.source == 'public'):
            continue
        if not avoided(service, node.key[:16], place, settings):
            found.append(node)
    return found


# -- the comparison --------------------------------------------------------------

def _compare(session, name, nodes):
    """{id: numbers} of the servers, asked beside the connection. None when it was changed meanwhile. Blocks."""
    from concurrent.futures import ThreadPoolExecutor
    from .test_call import own_line
    if name == 'video':
        def ask(rows):
            end, found = time.monotonic() + VIDEO_BUDGET, {}
            for way, port, user, password in rows:
                left = end - time.monotonic()
                found[way[0].key[:16]] = dict(kbps=measure_video(
                    proxy_url(port, user, password), timeout=min(TASK_VIDEO_WAIT, left)) if left > 1 else 0)
            return found
        return session.beside([(node,) for node in nodes], ask)
    lines = {node.key: own_line() for node in nodes}

    def one(row):
        way, port, user, password = row

        def ask():
            return measure_udp(port, login=(user, password), line=lines[way[0].key])
        found = ask()
        if found['spread_ms'] > UNEVEN and (again := ask())['udp_ms']:
            # Nothing makes an answer come too early, so the better time is the true one. Losses are losses.
            found = dict(udp_ms=min(found['udp_ms'], again['udp_ms']), spread_ms=min(found['spread_ms'], again['spread_ms']),
                         loss_pct=(found['loss_pct'] + again['loss_pct'] + 1) // 2)
        return way[0].key[:16], found

    def ask_all(rows):
        if not rows:
            return {}
        with ThreadPoolExecutor(len(rows)) as pool:
            return dict(pool.map(one, rows))
    try:
        return session.beside([(node,) for node in nodes], ask_all, lines)
    finally:
        for line in lines.values():
            line.close()


async def _opens(service, session, nodes):
    """{id: how many AI services open} beside the connection, and how many were asked. None when it was changed meanwhile."""
    from proxy_workbench.proxies.checks import ai_services
    from .. import sites as service_sites
    wanted = [site for site in service.sites.wanted(service.connection.settings) if ai_services.service(site)]
    wanted = wanted or ai_services.expand(ai_services.ALL)

    def ask(rows):
        async def one(way, port, user, password):
            found = await service_sites.visits(service.sites.network(port, login=(user, password)), wanted, AI_TIMEOUT)
            return way[0].key[:16], dict(opened=sum(code is None for code in found.values()), asked=len(wanted))

        async def everybody():
            return dict(await asyncio.gather(*(one(*row) for row in rows)))
        return asyncio.run(everybody())
    return await blocking(session.beside, [(node,) for node in nodes], ask)


async def evaluate(service, name):
    """Which servers of the connection suit `name`: dict(matched, note, ranks, metrics, best). Changes nothing."""
    from ...nodes.profile import proven
    nothing = dict(matched=None, note=None, ranks={}, metrics={}, best=None)
    session = service.connection.session
    if name == DEFAULT or session is None:
        return nothing
    if not may_choose(service):
        return dict(nothing, note='held')
    if not service.truth._asks(service.connection.settings):
        return dict(nothing, note='listed')         # Only listed sites go through the server, so a question would go past it.
    if name == 'video' and session.state().get('metered') is True:
        return dict(nothing, note='metered')
    nodes = working(service, session)
    if name in ('calls', 'games'):
        nodes = [node for node in nodes if talks(service, node)]
    nodes = (await permitted(service, nodes[:4 * TASK_CANDIDATES]))[:TASK_CANDIDATES]
    if not nodes:
        return dict(nothing, matched=False, note='fallback')
    metrics = await _opens(service, session, nodes) if name == 'ai' else await blocking(_compare, session, name, nodes)
    if metrics is None:
        return dict(nothing, note='changed')
    known, idents = {node.key[:16]: node for node in nodes}, [node.key[:16] for node in nodes]
    if name == 'ai':
        ordered = sorted((ident for ident in idents if metrics.get(ident, {}).get('opened')),
                         key=lambda ident: -metrics[ident]['opened'])
        matched, ranks = bool(ordered), {ident: place for place, ident in enumerate(ordered, 1)}
    else:
        ordered, matched = rank_candidates(name, idents, metrics, lambda ident: not proven(known[ident]))
        ranks = ranks_from(name, ordered, metrics) if matched else {}
    return dict(matched=matched, note=None if matched else 'fallback', ranks=ranks, metrics=metrics,
                best=ordered[0] if matched else None)


class Chosen:
    """What is known about the choice of the person for the running connection. The page shows it, see `view`."""

    def __init__(self):
        self.task = None
        self.forget()

    def forget(self):
        self.name = self.session = self.found = None
        self.at, self.busy, self.vain = float('-inf'), None, 0      # `busy` is the comparison that runs, if any.

    def old(self, name, session):
        return self.name != name or self.session is not session

    def tick(self, service):
        """Once a second while a server works, from `Truth.tick`. One thing at a time."""
        if (self.task is None or self.task.done()) and (work := due(service)) is not None:
            async def quiet():
                with suppress(UnblockError):        # Nobody has pressed anything, so nobody waits for an answer.
                    await work
            self.task = asyncio.ensure_future(quiet())

    def next(self, service, session, name):
        """What the choice needs now: `compare`, `move` or None. The servers are compared once for each connection, and
        later only when the one in use does not fit."""
        if name == DEFAULT or self.busy or service.auto.active or not service.connection.steady() or session.state()['current'] is None:
            return None
        if self.old(name, session):
            return 'compare'
        waited, note = time.monotonic() - self.at, self.found['note'] if self.found else 'changed'
        if note == 'talking':
            return 'move' if waited > 30 else None      # The servers are known. Only the talk has to end.
        if note in ('held', 'listed', 'metered'):       # To look whether that is still so costs nothing.
            return 'compare' if waited > 5 else None
        long = AGAIN_VIDEO if name == 'video' else AGAIN
        if note == 'changed':                           # It may have loaded something already, so the pauses grow.
            return 'compare' if waited > min(5 * 4 ** max(0, self.vain - 1), long) else None
        return 'compare' if session.state()['current']['id'] not in self.found['ranks'] and waited > long else None


async def apply(service, name, *, pressed=False):
    """Compare the servers for `name` and let the best one carry the traffic. Nobody who talks or plays is cut off."""
    chosen, session = service.truth.chosen, service.connection.session
    if chosen.old(name, session):
        chosen.forget()
    mine = chosen.busy = object()
    chosen.name, chosen.session, chosen.at = name, session, time.monotonic()
    found = None
    try:
        found = await evaluate(service, name)
        if service.connection.session is not session or chosen.busy is not mine or session is None:
            return None                             # The person has done something else meanwhile.
        if found['best'] and not pressed and await service.truth.talking():
            found = dict(found, note='talking')
        return dict(found, moved=await _move(service, session, found))
    finally:
        if chosen.busy is mine:
            chosen.busy, chosen.at = None, time.monotonic()
            chosen.vain = chosen.vain + 1 if found is None or found['note'] == 'changed' else 0
            if found is not None:
                chosen.found = found


async def _move(service, session, found):
    """Whether another server carries the traffic now."""
    if found['note'] in ('held', 'changed', 'talking') or not may_choose(service):
        return False
    return await blocking(session.prefer, found['ranks'])


async def _after_the_talk(service):
    chosen, session = service.truth.chosen, service.connection.session
    found, chosen.at = chosen.found, time.monotonic()
    if not await service.truth.talking() and chosen.found is found and chosen.session is session:
        chosen.found = found = dict(found, note=None)
        await _move(service, session, found)


def view(service, chosen):
    """For the page: the choice, whether the server in use fits it, and its numbers."""
    session, name = service.connection.session, current(service)
    row = dict(purpose=name, busy=False, matched=None, note=None, numbers=None, faster_auto=service.private.get('faster_auto') is True)
    if session is None or name == DEFAULT or chosen.old(name, session):
        return row
    row['busy'] = chosen.busy is not None
    if chosen.found is not None:
        here = (session.state()['current'] or {}).get('id')
        row.update(note=chosen.found['note'], numbers=chosen.found['metrics'].get(here),
                   matched=None if chosen.found['matched'] is None else here in chosen.found['ranks'])
        if row['matched'] is False and row['note'] is None:
            # Either the one that fitted does not work any more, or the person has taken another one himself.
            row.update(dict(note='another') if may_choose(service) else dict(note='held', matched=None))
    return row


def _save(service, name):
    service.private.set(purpose=None if name == DEFAULT else name)
    service.truth.chosen.forget()


def _let_go(service):
    """The automatic choice goes on from the server in use, and nothing is cut off."""
    if (session := service.connection.session) is not None:
        with suppress(UnblockError):                # It has ended meanwhile.
            session.prefer({})


@action('purpose.set', purpose=str)
def purpose_set(service, purpose):
    """Save the choice. Without a connection that is all, and the next one follows it."""
    name = clean(purpose)
    _save(service, name)
    if name == DEFAULT:
        _let_go(service)
    return dict(purpose=view(service, service.truth.chosen))


@job('purpose.apply', key='purpose', purpose=(str, None))
async def purpose_apply(service, job, purpose):
    """Save the choice and look for a server that fits it among those of the connection, at once."""
    name = clean(purpose if purpose is not None else current(service))
    _save(service, name)                            # Nothing waits between this and `apply`, or the watch would begin one too.
    if name == DEFAULT:
        await blocking(_let_go, service)
    if name == DEFAULT or service.connection.session is None:
        return dict(purpose=name, matched=None, moved=False)
    found = await apply(service, name, pressed=True)
    if found is None:
        raise UnblockError('cancelled')
    return dict(purpose=name, **{key: found[key] for key in ('matched', 'note', 'moved', 'best', 'metrics')})


# -- a faster server ---------------------------------------------------------------

def faster_view(service):
    """The one line of the page, or None. See `runtime_faster`."""
    ask = getattr(service.connection.session, 'faster_offer', None)
    offer = ask() if ask is not None and may_choose(service) else None
    return offer and {name: offer[name] for name in ('id', 'name', 'current_kbps', 'spare_kbps')}


async def take_faster(service, *, pressed):
    """Whether the offered server carries the traffic now."""
    session, offer = service.connection.session, faster_view(service)
    if offer is None or not pressed and await service.truth.talking():
        return False
    allowed = await permitted(service, [service.find(offer['id'])])
    if not allowed or service.connection.session is not session or faster_view(service) != offer:
        session.dismiss_faster()
        return False
    return (await blocking(session.take_faster, offer['id'])) is True


@job('faster.switch', key='faster')
async def faster_switch(service, job):
    if not await take_faster(service, pressed=True):
        raise UnblockError('no_working_node')
    return dict(switched=True)


@action('faster.dismiss')
def faster_dismiss(service):
    if (session := service.connection.session) is not None:
        session.dismiss_faster()


@action('faster.auto', enabled=bool)
def faster_auto(service, enabled):
    """Take a faster server without a question from now on. Off until the person turns it on."""
    service.private.set(faster_auto=enabled or None)


def due(service):
    """The work of this second as a coroutine, or None. `Truth.tick` runs one at a time."""
    session, name = service.connection.session, current(service)
    if session is None:
        return None
    if (wanted := service.truth.chosen.next(service, session, name)) is not None:
        return apply(service, name) if wanted == 'compare' else _after_the_talk(service)
    if service.private.get('faster_auto') is True and faster_view(service) is not None:
        return take_faster(service, pressed=False)
    return None

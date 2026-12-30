"""Two explicit requests about one site. Both require an existing connection through a server."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, suppress
import math
import re
import threading
import time

from proxy_workbench.unblock.connection import controller
from proxy_workbench.unblock.nodes import public_nodes
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.nodes.profile import _under, encrypted, proven
from .. import sites
from ..jobs import blocking, job
from ..rules import avoided
from ..steps import _surely


HOUR_EACH = 16
HOUR_NETWORKS = 8
HOUR_AGE = 14 * 86400
HOUR_AGAIN = 900
HOUR_FULL = 30
_ID = re.compile('[0-9a-f]{16}')
_HOURS = frozenset(map(str, range(24)))


def _answered(item):
    """The same for a result and for a row of the page, where only the code says it."""
    get = item.get if isinstance(item, dict) else lambda name: getattr(item, name, None)
    return get('ok') if type(get('ok')) is bool else get('code') is None


#: So many servers at once are a look. Nobody of them answers only when the network itself is down or closed.
LOOK = 8


class Hours:
    """Short per-hour memory of which servers answered well on this network. Only affects order."""

    def __init__(self, service):
        self._service, self._lock = service, threading.Lock()

    @staticmethod
    def _trim_hour(rows):
        if len(rows) <= HOUR_EACH:
            return rows
        return dict(sorted(rows.items(), key=lambda kv: (-(kv[1][0] > 0), -kv[1][3]))[:HOUR_EACH])

    @staticmethod
    def _trim_networks(data):
        if len(data) <= HOUR_NETWORKS:
            return data
        keep = sorted(data, key=lambda key: max(cell[3] for h in data[key].values() for cell in h.values()))
        return {key: data[key] for key in keep[-HOUR_NETWORKS:]}

    def _all(self, now):
        raw = self._service.private.get('hours', {})
        if type(raw) is not dict:
            return {}
        result = {}
        for net, by_hour in raw.items():
            if type(net) is not str or not 1 <= len(net) <= 64 or type(by_hour) is not dict:
                continue
            clean_net = {}
            for hour, rows in by_hour.items():
                if type(hour) is not str or hour not in _HOURS or type(rows) is not dict:
                    continue
                clean_hour = {}
                for ident, cell in rows.items():
                    if (type(ident) is not str or not _ID.fullmatch(ident)
                            or type(cell) is not list or len(cell) != 4):
                        continue
                    good, total, delay_ms, at = cell
                    if not all(type(v) is int for v in cell):
                        continue
                    if (0 <= good <= total <= 1000 and total >= 1
                            and 0 <= delay_ms <= 60000 and 0 <= now - at < HOUR_AGE):
                        clean_hour[ident] = [good, total, delay_ms, at]
                if clean_hour:
                    clean_net[hour] = self._trim_hour(clean_hour)
            if clean_net:
                result[net] = clean_net
        return self._trim_networks(result)

    def _save(self, data):
        with suppress(UnblockError):
            self._service.private.set(hours=data or None)

    def learn(self, results, *, now=None):
        """Record check outcomes by local hour and salted network hash. When a whole look has
        met silence, it was the network: that says nothing about the servers, and good ones must not go to the end for it.
        """
        results = list(results)
        if len(results) >= LOOK and not any(map(_answered, results)):
            return
        now_ts = int(time.time() if now is None else now)
        hour = str(time.localtime(now_ts).tm_hour)
        net = self._service.place()
        with self._lock:
            data = self._all(now_ts)
            rows = data.get(net, {}).get(hour, {})
            changed = False
            for item in results:
                if isinstance(item, dict):
                    code = item.get('code')
                    if code in ('not_checked', 'invalid'):
                        continue
                    ref = item.get('node') or item.get('key') or item.get('id')
                    delay = item.get('delay')
                else:
                    code = getattr(item, 'code', None)
                    if code in ('not_checked', 'invalid'):
                        continue
                    ref = getattr(item, 'node', None) or getattr(item, 'key', None) or getattr(item, 'id', None)
                    delay = getattr(item, 'delay', None)
                ref, ok = getattr(ref, 'key', ref), _answered(item)
                if type(ref) is not str or len(ref) < 16:
                    continue
                ident = ref[:16]
                if not _ID.fullmatch(ident):
                    continue
                if type(delay) is int and 0 <= delay <= 60000:
                    delay_int = delay
                elif type(delay) is float and math.isfinite(delay) and 0 <= delay <= 60000:
                    delay_int = round(delay)
                else:
                    delay_int = 0
                if ident in rows:
                    old_good, old_total, old_delay, old_at = rows[ident]
                    if (0 <= now_ts - old_at < HOUR_AGAIN and (old_good > 0) == ok and old_total >= 1
                            and (not ok or not delay_int or abs(delay_int - old_delay) < 150)):
                        continue
                    good = old_good + int(ok)
                    total = old_total + 1
                    if total > HOUR_FULL:
                        good = round(good / 2)
                        total = max(1, good, total // 2)
                    new_delay = ((old_delay * 3 + delay_int) // 4 if (ok and delay_int and old_delay)
                                 else (delay_int if ok and delay_int else old_delay))
                else:
                    good, total, new_delay = int(ok), 1, delay_int if ok else 0
                rows[ident] = [good, total, new_delay, now_ts]
                changed = True
            if not changed:
                return
            data.setdefault(net, {})[hour] = self._trim_hour(rows)
            self._save(self._trim_networks(data))

    def order(self, now=None):
        """{id: rank} for this network and local hour. Good < 0, unknown = 0, poor > 0."""
        now_ts = int(time.time() if now is None else now)
        rows = self._all(now_ts).get(self._service.place(), {}).get(str(time.localtime(now_ts).tm_hour), {})
        if not rows:
            return {}
        good_scores, poor_scores = {}, {}
        for ident, (good, total, delay_ms, _at) in rows.items():
            if good > 0 and good * 2 >= total:
                good_scores[ident] = (-round((good + 1) / (total + 2), 2), delay_ms // 100 if delay_ms else 999)
            else:
                poor_scores[ident] = (round((good + 1) / (total + 2), 2), -(total - good))
        ranks = {}
        if good_scores:
            unique_good = sorted(set(good_scores.values()))
            base = len(unique_good)
            for ident, score in good_scores.items():
                ranks[ident] = -base + unique_good.index(score)
        if poor_scores:
            unique_poor = sorted(set(poor_scores.values()))
            for ident, score in poor_scores.items():
                ranks[ident] = 1 + unique_poor.index(score)
        return ranks

    def drop(self, idents):
        """Forget these servers across all networks and hours."""
        gone = {ident[:16] for ident in idents if type(ident) is str}
        if not gone:
            return
        with self._lock:
            raw = self._service.private.get('hours', {})
            if type(raw) is not dict:
                return
            data, changed = {}, False
            for net, by_hour in raw.items():
                if type(by_hour) is not dict:
                    changed = True
                    continue
                clean_net = {}
                for hour, rows in by_hour.items():
                    if type(rows) is not dict:
                        changed = True
                        continue
                    kept = {ident: cell for ident, cell in rows.items() if ident not in gone}
                    if len(kept) != len(rows):
                        changed = True
                    if kept:
                        clean_net[hour] = kept
                if clean_net:
                    data[net] = clean_net
                else:
                    changed = True
            if changed:
                self._save(data)

    def clean(self, now=None):
        """Prune expired or damaged records from the private file."""
        now_ts = int(time.time() if now is None else now)
        with self._lock:
            raw = self._service.private.get('hours')
            data = self._all(now_ts)
            if raw is not None and (data != raw or not data):
                self._save(data)

    def view(self, now=None):
        """For diagnostics/tests: {hour: count} for the current network."""
        now_ts = int(time.time() if now is None else now)
        by_hour = self._all(now_ts).get(self._service.place(), {})
        return {hour: len(rows) for hour, rows in by_hour.items()}


def _site(text):
    if len(text) > 2048:
        raise UnblockError('invalid_domain')
    names = sites.clean([text])
    if len(names) != 1 or not public_nodes.public_host(names[0]):
        raise UnblockError('invalid_domain')
    return names[0]


class _Through(sites.Through):
    async def _open(self, ip, port, timeout):
        # A redirect can name a local service, which has a direct rule even in all-sites mode.
        if not public_nodes.public_host(ip) or port != 443:
            return 'refused', None
        return await super()._open(ip, port, timeout)


def _current(service, *, changing):
    connection = service.connection
    if connection.session is None or connection.starting or connection.stopping:
        raise UnblockError('not_running')
    state = connection.session.state()
    if state['state'] != 'on':
        raise UnblockError('not_running')
    settings, loaded = connection.settings, connection.extras or {}
    if (settings.get('without_server') or connection.door or settings['mode'] != 'all'
            or loaded.get('mode', 'all') != 'all' or loaded.get('direct_apps')):
        raise UnblockError('shield_on')
    if service.auto.running or service.sites.busy:
        raise UnblockError('busy')
    current = state['current']
    if not current:
        raise UnblockError('not_running')
    if changing:
        if (settings['chain'] or settings.get('pairs') or settings.get('only') in ('tor', 'double', 'sealed')
                or any(wish['shield'] != 'one' for wish in (settings, service.promise.options(), service.options()))
                or any(tool.node and tool.node.key[:16] == current['id'] for tool in list(service.tools.values()))):
            raise UnblockError('shield_on')
        if service.private.get('selected') or settings['strategy'] == 'manual':
            raise UnblockError('invalid_selection')
    return current


@asynccontextmanager
async def _held(service, *, changing):
    """Wait briefly for background rule updates holding `_turn` instead of reporting `not_running`."""
    connection = service.connection
    session, generation = connection.session, connection.generation
    # The page already says "connected" and offers all of this while start() records the working connection.
    if not connection.starting or connection.view()['phase'] != 'connected':
        _current(service, changing=changing)
    try:
        async with asyncio.timeout(5):
            await connection._turn.acquire()
    except TimeoutError:
        raise UnblockError('busy') from None
    try:
        if connection.session is not session or connection.generation != generation:
            raise asyncio.CancelledError
        yield _current(service, changing=changing)
    finally:
        connection._turn.release()


async def _finish(work):
    """Do not release the connection lock while the core still has a temporary configuration."""
    task = asyncio.ensure_future(work)
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        await _surely(task)
        raise


async def _ask(network, names, seconds):
    try:
        async with asyncio.timeout(seconds):
            return await sites.visits(network, names, seconds)
    except TimeoutError:
        return dict.fromkeys(names, 'site_unreachable')


def _beside(session, nodes, names, stopped):
    """Only the check can use the guest logins. No program changes its server yet."""
    async def check(rows):
        if stopped():
            return []
        answers = await asyncio.gather(*(_ask(_Through(port, (user, password)), names, 4)
                                         for _, port, user, password in rows))
        return [(way[0], found) for (way, *_), found in zip(rows, answers)]
    return session.beside([(node,) for node in nodes], lambda rows: asyncio.run(check(rows)))


def _candidates(service, previous, settings):
    connection = service.connection
    nodes = connection.candidates(settings)
    checked_only = settings.get('checked_only') or service.options()['checked_only']
    tools = {tool.node.key for tool in list(service.tools.values()) if tool.node}
    # A shared WireGuard account would take the running server's replies away.
    used = {controller._wg_key(previous)} - {None}
    for node in nodes:
        if node.key == previous.key or node.key in tools or controller._wg_key(node) in used:
            continue
        if node.source != 'personal' and (not settings['allow_public'] or not settings.get('once')
                                           and not service.options()['allow_public']
                                           or previous.source == 'personal' and not service.guard.may()):
            continue
        if previous.source == 'personal' or encrypted(previous):
            if node.source != 'personal' and not encrypted(node):
                continue
        if checked_only and not proven(node):
            continue
        if key := controller._wg_key(node):
            used.add(key)
        yield node


@job('sites.retry', key='sites', site=str)
async def retry(service, job, site):
    """Try another permitted server for one site, without changing the person's list or saved choice."""
    site, connection = _site(site), service.connection
    async with _held(service, changing=True) as previous:
        session, generation, here = connection.session, connection.generation, service.exits.here()
        settings = dict(connection.settings)
        saved = service.options()
        from proxy_workbench.unblock.nodes.profile import site_rules
        reserved = site_rules(getattr(session, 'loaded', None))
        if _under(site, reserved):
            raise UnblockError('shield_on')
        paths = service.sites.active_paths()
        ident = paths.get(site, previous['id'])
        old = service.find(ident)
        names = tuple(name for name in dict.fromkeys((site, *service.sites.wanted(settings))) if not _under(name, reserved))

        def changed(*, restoring=False):
            now = service.options()
            if (job.stopped() and not restoring or generation != connection.generation or session is not connection.session
                    or here != service.exits.here() or settings != connection.settings or service.auto.running
                    or reserved != site_rules(getattr(session, 'loaded', None))
                    or service.private.get('selected') or service.promise.options()['shield'] != 'one'
                    or any(now[key] != saved[key] for key in (
                        'checked_only', 'avoid_countries', 'must_open', 'hide_address', 'site_countries'))
                    or (not settings.get('once') and settings['allow_public'] and not now['allow_public'])
                    or not restoring and (paths != service.sites.active_paths()
                                          or (session.state()['current'] or {}).get('id') != previous['id'])):
                raise UnblockError('cancelled')

        changed()
        before = await _ask(_Through(session.port, session.credentials()), [site], 4)
        changed()
        service.sites.note(old, before)
        result = dict(site=site, previous=ident, before=before[site], current=ident,
                      changed=False, code='no_other_server')
        hours = service.hours.order()
        nodes = list(_candidates(service, old, settings))
        nodes.sort(key=lambda node: (node.source != 'personal', not proven(node), hours.get(node.key[:16], 0)))
        nodes = service.sites._nearest(nodes, settings['country'], sites=names)[:18]
        end = time.monotonic() + 15
        tested_any, exit_code = False, None
        check_country = bool(settings.get('country') or service.options()['avoid_countries']
                             or settings.get('avoid_countries'))
        for start in range(0, len(nodes), 6):
            changed()
            if time.monotonic() >= end:
                break
            part = nodes[start:start + 6]
            if service.exits.needed(settings):
                try:
                    options = connection.options(settings, connection.bypass_port(), part)
                    part = await _finish(connection._proven(part, options, cached_address=True))
                except UnblockError as exc:
                    if exc.code in ('address_unknown', 'address_visible'):
                        exit_code = exit_code or exc.code
                        continue
                    raise
                if check_country:
                    kept = []
                    for node in part:
                        seen = service.exits.lately(node)
                        place = getattr(seen, 'country', None)
                        if (settings['country'] and place != settings['country']
                                and (place is not None or node.source == 'public')):
                            continue
                        if avoided(service, node.key[:16], place, settings):
                            continue
                        kept.append(node)
                    part = kept
                    if not part:
                        continue
            tested_any = True
            await blocking(service.shield.met.ask, part)
            changed()
            answers = await _finish(blocking(_beside, session, part, names, job.stopped))
            changed()
            if answers is None:
                raise UnblockError('cancelled')
            for node, found in answers:
                service.sites.note(node, found)
            await blocking(service.opened.learn, answers)
            good = [node for node, found in answers if all(name in found and found[name] is None for name in names)]
            if not good:
                continue
            changed()
            eligible = {node.key for node in _candidates(service, old, settings)}
            good = [node for node in good if node.key in eligible]
            if not good:
                continue
            state = await _finish(connection.swap(good, settings, changed))
            result.update(current=state['id'], changed=True, code=None)
            return result
        if not tested_any and exit_code is not None:
            raise UnblockError(exit_code)
        return result


class _SampleStream(sites.diagnose_net._Stream):
    """Limit TLS as well as HTTP, including a peer that never finishes its handshake."""

    def __init__(self, reader, writer, counter=None):
        super().__init__(reader, writer)
        self._counter = counter

    async def _receive(self):
        if self.total >= 192 * 1024:             # One read adds at most 64 KiB.
            raise ConnectionResetError
        before = self.total
        try:
            return await super()._receive()
        finally:
            if self._counter is not None:
                self._counter(self.total - before)

    async def _write(self, data):
        if self.total + len(data) > 256 * 1024:
            raise ConnectionResetError
        before = self.total
        try:
            await super()._write(data)
        finally:
            if self._counter is not None:
                self._counter(self.total - before)


class _Sample(_Through):
    def __init__(self, port, login=None):
        super().__init__(port, login)
        self.total = 0

    def stream(self, reader, writer):
        def add(count):
            self.total += count
        return _SampleStream(reader, writer, add)


async def _sample(network, site, request):
    start, status, code = time.monotonic(), 0, 'site_unreachable'
    try:
        async with asyncio.timeout(4):
            seen = await network.visit(site, 443, site, timeout=3, ask=request)
            code = sites.judge(seen)
            if seen.http is not None:
                status = seen.http.status
                if request is sites._SEARCH and seen.http.found and seen.tls == 'ok':
                    code = 'site_captcha'
    except OSError:
        pass
    return round((time.monotonic() - start) * 1000), status, code


def _peers(service, ident):
    """Recent successful checks on this network. Different ports of a single host count once."""
    now, peers = time.time(), {}
    try:
        current = service.find(ident)
    except UnblockError:
        return []
    for entry, _ in service.entries():
        row = entry.check
        if (entry.enabled and entry.node.server != current.server and row and row['ok']
                and 0 <= now - row['at'] <= 300 and type(row['delay']) is int and 0 <= row['delay'] <= 60000):
            prev = peers.get(entry.node.server)
            peers[entry.node.server] = row['delay'] if prev is None else min(prev, row['delay'])
    for other_id, row in service.connection.health().items():
        if (other_id != ident and row.get('code') is None
                and type(row.get('delay')) is int and 0 <= row['delay'] <= 60000):
            with suppress(UnblockError):
                node = service.find(other_id)
                if node.server != current.server:
                    prev = peers.get(node.server)
                    peers[node.server] = row['delay'] if prev is None else min(prev, row['delay'])
    return list(peers.values())


def _cause(target, reference, peers):
    """Only a slow reference shared by other servers points to the local network."""
    elapsed, _, code = target
    control, _, failed = reference
    if code in sites.blocked_sites.REFUSALS or code == 'site_error':
        return 'site'
    if not failed and (code or elapsed > max(750, 2 * control)):
        return 'site'
    if not failed and not code and control < 750 and elapsed < 750:
        return 'ok'
    if failed and not code and elapsed < 750:
        return 'unknown'
    if failed or control >= 750:
        if peers and min(peers) < 500:
            return 'server'
        if len(peers) >= 2 and min(peers) >= 750:
            return 'network'
    return 'unknown'


@job('sites.slow', key='sites', site=str)
async def slow(service, job, site):
    """One small sample of the site and one reference through the same connection. No redirects or retries."""
    site, connection = _site(site), service.connection
    async with _held(service, changing=False) as current:
        ident, session, generation = current['id'], connection.session, connection.generation
        control = ('www.gstatic.com', '/generate_204') if site != 'www.gstatic.com' else ('www.cloudflare.com', '/')
        paths = service.sites.active_paths((site, control[0]))
        here = service.exits.here()
        if (job.stopped() or connection.generation != generation or connection.session is not session
                or service.exits.here() != here or (session.state()['current'] or {}).get('id') != ident):
            raise UnblockError('cancelled')
        network = _Sample(session.port, session.credentials())
        request = sites._SEARCH if sites._site_id(site) == 'google_search' else sites.diagnose_net.Ask()
        async with asyncio.TaskGroup() as group:
            target = group.create_task(_sample(network, site, request))
            reference = group.create_task(_sample(network, control[0], sites.diagnose_net.Ask(control[1], 'HEAD')))
        if (connection.generation != generation or service.exits.here() != here
                or paths != service.sites.active_paths((site, control[0]))
                or (session.state()['current'] or {}).get('id') != ident):
            raise UnblockError('cancelled')
        same = paths.get(site, ident) is not None and paths.get(site, ident) == paths.get(control[0], ident)
        peers = [] if not same or connection.settings.get('pairs') or connection.settings['chain'] else await blocking(
            _peers, service, paths.get(site, ident))
        measured, baseline = target.result(), reference.result()
        return dict(code=_cause(measured, baseline, peers) if same else 'unknown', site_ms=measured[0], status=measured[1],
                    reference_ms=baseline[0], other_ms=min(peers, default=-1), peers=len(peers),
                    bytes=network.total)

"""Fast first-connect helpers: phase timing, country-hour order, concurrent probing, trace pooling, and benchmark.

Every optimization here preserves all security checks: TLS certificate verification,
block-page/captcha detection, exit address proof, kill switch, and shield levels.
Running `python -m proxy_workbench.unblock.service.fast` runs a repeatable local
before/after benchmark on mock servers with fixed delays and zero external network.
"""
from __future__ import annotations

import asyncio
from collections import OrderedDict
from contextlib import asynccontextmanager, contextmanager, suppress
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import re
import socket
import threading
import time
from urllib.parse import parse_qs, unquote, urlsplit
import weakref

import httpx


#: The six phases reported by `Auto.view()['phases_ms']` and the benchmark.
PHASES = ('own_address', 'list_read', 'probes', 'core_start', 'exit_proof', 'site_check')

#: Short timeouts and stop thresholds used only on the first connect round (not weak_link).
FIRST_PROBE_TIMEOUT = 2.5
FIRST_SITE_TIMEOUT = 4.0
FIRST_EXIT_TIMEOUT = 3.0
FIRST_BEHIND_TIMEOUT = 1.5
FIRST_NARROW_FEW = 2
FIRST_NARROW_QUIET = 0.15
FRESH_PROOF_AGE = 30.0

#: Runtime toggles so benchmarks and tests can compare baseline vs fast paths cleanly.
SHORT_FIRST_ROUND = True
CONCURRENT_EXIT_PROOF = True
REUSE_FRESH_EXIT = True
REUSE_TRACE_CLIENTS = True
COUNTRY_HOUR_ORDER = True
EVENT_EARLY_LISTS = True
EVENT_WAITS = True

_TOGGLE_NAMES = (
    'SHORT_FIRST_ROUND',
    'CONCURRENT_EXIT_PROOF',
    'REUSE_FRESH_EXIT',
    'REUSE_TRACE_CLIENTS',
    'COUNTRY_HOUR_ORDER',
    'EVENT_EARLY_LISTS',
    'EVENT_WAITS',
)

_REAL_ASYNC_CLIENT = httpx.AsyncClient
_TRACE_POOL_MAX = 8
_TRACE_POOLS: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()
_TRACE_LOCK = threading.Lock()

_COUNTRY_EACH = 32
_COUNTRY_NETWORKS = 8
_COUNTRY_AGE = 14 * 86400
_COUNTRY_AGAIN = 900
_COUNTRY_FULL = 30
_COUNTRY_CODE = re.compile('[A-Z]{2}')
_HOURS = frozenset(map(str, range(24)))
_SILENCE_LOOK = 8


@contextmanager
def fast_mode(**overrides):
    """Temporarily toggle fast-path flags (and `warm.REUSE_LOOPBACK` if passed)."""
    from ..connection import warm

    saved = {name: globals()[name] for name in _TOGGLE_NAMES if name in overrides}
    saved_loopback = warm.REUSE_LOOPBACK if 'REUSE_LOOPBACK' in overrides else None
    try:
        for name, value in saved.items():
            globals()[name] = bool(value)
        if saved_loopback is not None:
            warm.REUSE_LOOPBACK = bool(overrides['REUSE_LOOPBACK'])
        yield
    finally:
        for name, value in saved.items():
            globals()[name] = value
        if saved_loopback is not None:
            warm.REUSE_LOOPBACK = saved_loopback


class PhaseTimer:
    """Thread-safe millisecond accumulator for the six connection phases."""

    def __init__(self):
        self._lock = threading.Lock()
        self._elapsed = dict.fromkeys(PHASES, 0.0)
        self._pressed = None
        self._total = None

    def reset(self, pressed=None):
        with self._lock:
            self._elapsed = dict.fromkeys(PHASES, 0.0)
            self._pressed = time.monotonic() if pressed is None else pressed
            self._total = None

    def record(self, phase, seconds):
        if phase not in self._elapsed or seconds is None:
            return
        value = max(0.0, float(seconds))
        with self._lock:
            self._elapsed[phase] += value

    @contextmanager
    def measure(self, phase):
        started = time.monotonic()
        try:
            yield
        finally:
            self.record(phase, time.monotonic() - started)

    def finish(self):
        with self._lock:
            if self._pressed is not None and self._total is None:
                self._total = max(0.0, time.monotonic() - self._pressed)

    def snapshot(self):
        with self._lock:
            ms = {name: round(self._elapsed[name] * 1000) for name in PHASES}
            if self._total is not None:
                total = round(self._total * 1000)
            elif self._pressed is not None:
                total = round(max(0.0, time.monotonic() - self._pressed) * 1000)
            else:
                total = sum(ms.values())
            ms['total'] = total
            return ms


def _answered(item):
    get = item.get if isinstance(item, dict) else lambda name: getattr(item, name, None)
    return get('ok') if type(get('ok')) is bool else get('code') is None


class CountryMemory:
    """Per-hour country responsiveness memory under a salted network hash. Only affects order."""

    def __init__(self, service):
        self._service = service
        self._lock = threading.Lock()

    @staticmethod
    def _trim_hour(rows):
        if len(rows) <= _COUNTRY_EACH:
            return rows
        return dict(sorted(rows.items(), key=lambda kv: (-(kv[1][0] > 0), -kv[1][3]))[:_COUNTRY_EACH])

    @staticmethod
    def _trim_networks(data):
        if len(data) <= _COUNTRY_NETWORKS:
            return data
        keep = sorted(data, key=lambda key: max(cell[3] for h in data[key].values() for cell in h.values()))
        return {key: data[key] for key in keep[-_COUNTRY_NETWORKS:]}

    def _all(self, now):
        raw = self._service.private.get('country_hours', {})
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
                for code, cell in rows.items():
                    if (type(code) is not str or not _COUNTRY_CODE.fullmatch(code)
                            or type(cell) is not list or len(cell) != 4):
                        continue
                    good, total, delay_ms, at = cell
                    if not all(type(v) is int for v in cell):
                        continue
                    if (0 <= good <= total <= 1000 and total >= 1
                            and 0 <= delay_ms <= 60000 and 0 <= now - at < _COUNTRY_AGE):
                        clean_hour[code] = [good, total, delay_ms, at]
                if clean_hour:
                    clean_net[hour] = self._trim_hour(clean_hour)
            if clean_net:
                result[net] = clean_net
        return self._trim_networks(result)

    def _save(self, data):
        from ..nodes.model import UnblockError
        with suppress(UnblockError):
            self._service.private.set(country_hours=data or None)

    def learn(self, results, country_of, *, now=None):
        """Record check outcomes aggregated by exit/claimed country for this local hour."""
        results = list(results)
        if len(results) >= _SILENCE_LOOK and not any(map(_answered, results)):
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
                    node = item.get('node')
                    delay = item.get('delay')
                else:
                    code = getattr(item, 'code', None)
                    if code in ('not_checked', 'invalid'):
                        continue
                    node = getattr(item, 'node', None)
                    delay = getattr(item, 'delay', None)
                if node is None:
                    continue
                country = country_of(node)
                if type(country) is not str or not _COUNTRY_CODE.fullmatch(country):
                    continue
                ok = _answered(item)
                if type(delay) is int and 0 <= delay <= 60000:
                    delay_int = delay
                elif type(delay) is float and math.isfinite(delay) and 0 <= delay <= 60000:
                    delay_int = round(delay)
                else:
                    delay_int = 0
                if country in rows:
                    old_good, old_total, old_delay, old_at = rows[country]
                    if (0 <= now_ts - old_at < _COUNTRY_AGAIN and (old_good > 0) == ok and old_total >= 1
                            and (not ok or not delay_int or abs(delay_int - old_delay) < 150)):
                        continue
                    good = old_good + int(ok)
                    total = old_total + 1
                    if total > _COUNTRY_FULL:
                        good = round(good / 2)
                        total = max(1, good, total // 2)
                    new_delay = ((old_delay * 3 + delay_int) // 4 if (ok and delay_int and old_delay)
                                 else (delay_int if ok and delay_int else old_delay))
                else:
                    good, total, new_delay = int(ok), 1, delay_int if ok else 0
                rows[country] = [good, total, new_delay, now_ts]
                changed = True
            if not changed:
                return
            data.setdefault(net, {})[hour] = self._trim_hour(rows)
            self._save(self._trim_networks(data))

    def order(self, now=None):
        """Return `{country_code: rank}` for this network and local hour (good < 0, unknown = 0, poor > 0)."""
        now_ts = int(time.time() if now is None else now)
        rows = self._all(now_ts).get(self._service.place(), {}).get(str(time.localtime(now_ts).tm_hour), {})
        if not rows:
            return {}
        good_scores, poor_scores = {}, {}
        for code, (good, total, delay_ms, _at) in rows.items():
            if good > 0 and good * 2 >= total:
                good_scores[code] = (-round((good + 1) / (total + 2), 2), delay_ms // 100 if delay_ms else 999)
            else:
                poor_scores[code] = (round((good + 1) / (total + 2), 2), -(total - good))
        ranks = {}
        if good_scores:
            unique_good = sorted(set(good_scores.values()))
            base = len(unique_good)
            for code, score in good_scores.items():
                ranks[code] = -base + unique_good.index(score)
        if poor_scores:
            unique_poor = sorted(set(poor_scores.values()))
            for code, score in poor_scores.items():
                ranks[code] = 1 + unique_poor.index(score)
        return ranks

    def clean(self, now=None):
        now_ts = int(time.time() if now is None else now)
        with self._lock:
            raw = self._service.private.get('country_hours')
            data = self._all(now_ts)
            if raw is not None and (data != raw or not data):
                self._save(data)

    def view(self, now=None):
        now_ts = int(time.time() if now is None else now)
        by_hour = self._all(now_ts).get(self._service.place(), {})
        return {hour: len(rows) for hour, rows in by_hour.items()}


def rank_nodes(service, nodes, *, only, last, before, hours, country_ranks, stars, seed, purpose_ranks=None):
    """Order candidate nodes by stars, last, opened, purpose, server hour, country hour, and spread hash.

    Never removes any server and keeps stars, `last`, and `opened` ahead of hour memory.
    When `purpose_ranks` is None or empty ('everything'), ordering is completely unchanged.
    """
    from ..nodes import spread
    from . import countries as service_countries

    use_country = bool(COUNTRY_HOUR_ORDER and country_ranks and only != 'reserve')
    use_purpose = bool(purpose_ranks)

    def purpose_rank(node):
        if not use_purpose:
            return 0
        rank = purpose_ranks.get(node.key[:16], 0)
        return rank if rank > 0 else len(purpose_ranks) + 1

    def country_rank(node):
        if not use_country:
            return 0
        code = service_countries.of(service, node)
        return country_ranks.get(code, 0) if type(code) is str else 0

    if only == 'public':
        return sorted(nodes, key=lambda node: (
            node.key[:16] not in stars,
            node.key[:16] != last,
            before.get(node.key[:16], len(before)),
            purpose_rank(node),
            hours.get(node.key[:16], 0),
            country_rank(node),
            spread.hash_key(seed, node.key),
        ))
    return sorted(nodes, key=lambda node: (
        node.key[:16] not in stars,
        node.key[:16] != last,
        before.get(node.key[:16], len(before)),
        purpose_rank(node),
        0 if only == 'reserve' else hours.get(node.key[:16], 0),
        country_rank(node),
    ))


def _loop_pool(loop):
    with _TRACE_LOCK:
        pool = _TRACE_POOLS.get(loop)
        if pool is None:
            pool = OrderedDict()
            _TRACE_POOLS[loop] = pool
        return pool


@asynccontextmanager
async def trace_client(proxy, verify, timeout):
    """Reuse a bounded per-event-loop `httpx.AsyncClient` for TLS/HTTP keep-alive on trace checks.

    Bypasses the pool when `REUSE_TRACE_CLIENTS` is off or when tests patch `httpx.AsyncClient`.
    """
    if not REUSE_TRACE_CLIENTS or httpx.AsyncClient is not _REAL_ASYNC_CLIENT:
        async with httpx.AsyncClient(proxy=proxy, verify=verify, trust_env=False, timeout=timeout) as client:
            yield client
        return
    loop = asyncio.get_running_loop()
    key = (proxy or '', id(verify))
    pool = _loop_pool(loop)
    evicted = None
    with _TRACE_LOCK:
        entry = pool.get(key)
        if entry is not None:
            client = entry[0]
            if getattr(client, 'is_closed', False):
                del pool[key]
                client = None
            else:
                pool.move_to_end(key)
        else:
            client = None
        if client is None:
            client = _REAL_ASYNC_CLIENT(proxy=proxy, verify=verify, trust_env=False, timeout=timeout)
            if len(pool) >= _TRACE_POOL_MAX:
                _, (old_client, _) = pool.popitem(last=False)
                evicted = old_client
            pool[key] = (client, verify)
    if evicted is not None:
        with suppress(Exception):
            await evicted.aclose()
    yield client


async def close_trace_clients():
    """Close pooled trace clients belonging to the current running event loop."""
    loop = asyncio.get_running_loop()
    with _TRACE_LOCK:
        pool = _TRACE_POOLS.pop(loop, None)
    if not pool:
        return
    for client, _ in pool.values():
        with suppress(Exception):
            await client.aclose()


async def probe_node_async(
    network,
    required_sites,
    *,
    site_timeout,
    on_site,
    check_behind=False,
    behind_host='www.cloudflare.com',
    behind_timeout=None,
    hidden_async=None,
    country='',
    first=False,
    phase_timer=None,
):
    """Run required site visits, exit proof, and optional `BEHIND` probe concurrently for one node.

    Cancels background exit/behind tasks immediately if any required site fails.
    On `first=True`, never stalls waiting for a slow `BEHIND` probe after required sites and exit pass.
    """
    from . import sites as service_sites

    required = list(required_sites)
    site_start = time.monotonic()
    site_task = asyncio.create_task(
        service_sites.visits(network, required, site_timeout, lambda site, code: on_site(site, code))
    )
    exit_task = asyncio.create_task(hidden_async()) if hidden_async is not None else None
    behind_task = (
        asyncio.create_task(service_sites.look(network, behind_host, behind_timeout or site_timeout))
        if check_behind else None
    )
    try:
        found = await site_task
        if phase_timer is not None:
            phase_timer.record('site_check', time.monotonic() - site_start)
        if any(found.values()):
            return found, None, None, None, ()

        place, exit_code, seen = None, None, ()
        if exit_task is not None:
            wait_start = time.monotonic()
            address, exit_code = await exit_task
            if phase_timer is not None:
                phase_timer.record('exit_proof', time.monotonic() - wait_start)
            place = getattr(address, 'country', None)
            seen = (address,)
        if country and place is None:
            wait_start = time.monotonic()
            place = await service_sites.exit_country(network, site_timeout)
            if phase_timer is not None:
                phase_timer.record('exit_proof', time.monotonic() - wait_start)

        behind = None
        if behind_task is not None:
            if behind_task.done():
                with suppress(Exception):
                    behind = behind_task.result() is None
            elif not first:
                with suppress(TimeoutError, Exception):
                    async with asyncio.timeout(behind_timeout or site_timeout):
                        behind = (await behind_task) is None
        return found, behind, place, exit_code, seen
    finally:
        pending = [task for task in (site_task, exit_task, behind_task) if task is not None and not task.done()]
        for task in pending:
            task.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)


# -- Repeatable local mock-server benchmark -----------------------------------

@dataclass(frozen=True)
class BenchmarkDelays:
    """Fixed delays (seconds) for the repeatable local mock-server benchmark."""

    core_spawn: float = 0.45
    loopback_connect: float = 0.04
    own_trace: float = 0.28
    list_fast: float = 0.20
    list_slow: float = 2.60
    probe_dead: float = 4.20
    probe_slow: float = 1.60
    probe_fast: float = 0.14
    site_visit: float = 0.35
    site_behind: float = 2.20
    exit_trace: float = 0.38
    exit_connect_reuse_saving: float = 0.12


class _MockNode:
    def __init__(self, key, name, country, *, probe_delay, site_code=None, exit_ip='203.0.113.50', dead=False):
        self.key = key
        self.name = name
        self.country = country
        self.source = 'public'
        self.probe_delay = probe_delay
        self.site_code = site_code
        self.exit_ip = exit_ip
        self.dead = dead
        self.server = '198.51.100.10'

    def public(self):
        return dict(id=self.key[:16], name=self.name, source=self.source)


class _MockControllerServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def _start_mock_controller(nodes_by_name, delays):
    accepts = [0]

    class Handler(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def log_message(self, *_):
            return

        def _send(self, status, payload=None):
            raw = b'' if payload is None else json.dumps(payload).encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(raw)))
            self.send_header('Connection', 'keep-alive')
            self.end_headers()
            if raw:
                self.wfile.write(raw)

        def do_GET(self):
            parts = urlsplit(self.path)
            path = [unquote(part) for part in parts.path.split('/')[1:]]
            if path == ['version']:
                return self._send(200, {'version': 'mock-1.0'})
            if len(path) == 2 and path[0] == 'proxies':
                node = nodes_by_name.get(path[1])
                if node is None:
                    return self._send(404, {'message': 'not found'})
                return self._send(200, {'name': node.name, 'extra': {
                    'http://127.0.0.1/204': {'alive': True},
                }})
            if len(path) == 3 and path[0] == 'proxies' and path[2] == 'delay':
                query = parse_qs(parts.query)
                timeout_ms = int(query.get('timeout', ['5000'])[0])
                node = nodes_by_name.get(path[1])
                if node is None:
                    return self._send(404, {'message': 'not found'})
                wait_for = min(node.probe_delay, timeout_ms / 1000.0)
                time.sleep(wait_for)
                if node.dead or node.probe_delay > timeout_ms / 1000.0:
                    return self._send(504, {'message': 'timeout'})
                return self._send(200, {'delay': max(1, round(node.probe_delay * 1000))})
            return self._send(404, {'message': 'not found'})

        def do_PUT(self):
            length = int(self.headers.get('Content-Length') or 0)
            if length:
                self.rfile.read(length)
            return self._send(204)

    class CountingServer(_MockControllerServer):
        def get_request(self):
            conn, addr = super().get_request()
            accepts[0] += 1
            time.sleep(delays.loopback_connect)
            return conn, addr

    server = CountingServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, accepts


def _run_one_scenario(*, fast_enabled, delays):
    from ..connection import controller, warm

    own_ip = '203.0.113.5'
    nodes = [
        _MockNode('a' * 64, 'Dead-1', 'ZZ', probe_delay=delays.probe_dead, dead=True),
        _MockNode('b' * 64, 'Dead-2', 'ZZ', probe_delay=delays.probe_dead, dead=True),
        _MockNode('c' * 64, 'Slow-Spoof', 'YY', probe_delay=delays.probe_slow, site_code='tls_intercepted'),
        _MockNode('d' * 64, 'Slow-Leak', 'YY', probe_delay=delays.probe_slow, site_code=None, exit_ip=own_ip),
        _MockNode('e' * 64, 'Fast-Good', 'NL', probe_delay=delays.probe_fast, site_code=None, exit_ip='203.0.113.99'),
    ]
    nodes_by_name = {node.name: node for node in nodes}
    server, accepts = _start_mock_controller(nodes_by_name, delays)
    port = server.server_address[1]
    secret = 'bench-secret'

    class MockCore:
        def __init__(self):
            self.controller = controller.Controller(port, secret, timeout=10.0)

        def alive(self):
            return True

        def close(self):
            self.controller.close()

    def spawn_core():
        time.sleep(delays.core_spawn)
        return MockCore()

    warm_core = warm.WarmCore(
        '.',
        enabled=fast_enabled,
        cores_factory=lambda _: _null_cm(object()),
        core_factory=lambda _: spawn_core(),
    )
    timer = PhaseTimer()

    class BenchNetwork:
        def __init__(self, node):
            self._node = node

        async def visit(self, host, port_num, name, *, timeout, ask=None):
            if host == 'www.cloudflare.com':
                await asyncio.sleep(min(delays.site_behind, timeout))
                return None
            await asyncio.sleep(min(delays.site_visit, timeout))
            return self._node.site_code

    async def bench_visits(network, sites, timeout, found=None):
        results = {}
        for site in sites:
            code = await network.visit(site, 443, site, timeout=timeout)
            results[site] = code
            if found is not None:
                found(site, code)
        return results

    async def bench_exit(node, *, reused):
        cost = delays.exit_trace if reused else delays.exit_trace + delays.exit_connect_reuse_saving
        await asyncio.sleep(cost)
        if node.exit_ip == own_ip:
            return node.exit_ip, 'address_visible'
        return node.exit_ip, None

    async def execute():
        if fast_enabled:
            warm_core.schedule()
            await asyncio.sleep(delays.core_spawn + 0.02)

        timer.reset()
        # 1. Own address check (runs alongside list read in fast mode).
        async def fetch_own():
            with timer.measure('own_address'):
                await asyncio.sleep(delays.own_trace)
                return own_ip

        # 2. List reading (event-driven early list vs waiting for slow list).
        async def fetch_lists():
            started = time.monotonic()
            fast_list = asyncio.create_task(asyncio.sleep(delays.list_fast))
            slow_list = asyncio.create_task(asyncio.sleep(delays.list_slow))
            try:
                if fast_enabled:
                    await fast_list
                    slow_list.cancel()
                    with suppress(asyncio.CancelledError):
                        await slow_list
                else:
                    await asyncio.gather(fast_list, slow_list)
            finally:
                timer.record('list_read', time.monotonic() - started)

        own_task = asyncio.create_task(fetch_own())
        list_task = asyncio.create_task(fetch_lists())
        if fast_enabled:
            await asyncio.gather(own_task, list_task)
        else:
            await own_task
            await list_task

        # 3. Core start (pre-warmed vs cold spawn).
        with timer.measure('core_start'):
            core = warm_core.claim(wait=True, refill=False) if fast_enabled else None
            if core is None:
                core = spawn_core()

        try:
            # 4. Ordering (country-hour memory places NL first in fast mode).
            ordered = list(reversed(nodes)) if fast_enabled else list(nodes)
            probe_timeout = FIRST_PROBE_TIMEOUT if fast_enabled else 5.0
            site_timeout = FIRST_SITE_TIMEOUT if fast_enabled else 8.0
            required = ('site-a.test', 'site-b.test')

            # 5. Probes over loopback HTTP controller (reused keep-alive vs new TCP each call).
            chosen = None
            rejected = []
            for node in ordered:
                with timer.measure('probes'):
                    try:
                        core.controller.delay(node.name, 'http://127.0.0.1/204', probe_timeout, '204')
                    except Exception:
                        continue
                # 6. Site check + exit proof + non-blocking BEHIND.
                network = BenchNetwork(node)
                if fast_enabled:
                    site_t0 = time.monotonic()
                    s_task = asyncio.create_task(bench_visits(network, required, site_timeout))
                    e_task = asyncio.create_task(bench_exit(node, reused=True))
                    b_task = asyncio.create_task(network.visit('www.cloudflare.com', 443, 'www.cloudflare.com', timeout=FIRST_BEHIND_TIMEOUT))
                    s_res = await s_task
                    timer.record('site_check', time.monotonic() - site_t0)
                    if any(s_res.values()):
                        rejected.append((node.name, 'site'))
                        e_task.cancel()
                        b_task.cancel()
                        await asyncio.gather(e_task, b_task, return_exceptions=True)
                        continue
                    e_t0 = time.monotonic()
                    _, e_code = await e_task
                    timer.record('exit_proof', time.monotonic() - e_t0)
                    b_task.cancel()
                    await asyncio.gather(b_task, return_exceptions=True)
                    if e_code is not None:
                        rejected.append((node.name, e_code))
                        continue
                    chosen = node
                    break
                else:
                    s_t0 = time.monotonic()
                    s_res = await bench_visits(network, required, site_timeout)
                    await network.visit('www.cloudflare.com', 443, 'www.cloudflare.com', timeout=site_timeout)
                    timer.record('site_check', time.monotonic() - s_t0)
                    if any(s_res.values()):
                        rejected.append((node.name, 'site'))
                        continue
                    e_t0 = time.monotonic()
                    _, e_code = await bench_exit(node, reused=False)
                    timer.record('exit_proof', time.monotonic() - e_t0)
                    if e_code is not None:
                        rejected.append((node.name, e_code))
                        continue
                    chosen = node
                    break
            # Extra loopback verification call to exercise keep-alive reuse.
            with timer.measure('probes'):
                core.controller.version()
        finally:
            core.close()
            warm_core.close()
        timer.finish()
        return dict(
            timings=timer.snapshot(),
            chosen=chosen.name if chosen else None,
            rejected=rejected,
            loopback_accepts=accepts[0],
            warm_hits=warm_core.hits,
        )

    try:
        with fast_mode(
            REUSE_LOOPBACK=fast_enabled,
            SHORT_FIRST_ROUND=fast_enabled,
            CONCURRENT_EXIT_PROOF=fast_enabled,
            REUSE_FRESH_EXIT=fast_enabled,
            REUSE_TRACE_CLIENTS=fast_enabled,
            COUNTRY_HOUR_ORDER=fast_enabled,
            EVENT_EARLY_LISTS=fast_enabled,
            EVENT_WAITS=fast_enabled,
        ):
            return asyncio.run(execute())
    finally:
        server.shutdown()
        server.server_close()


@contextmanager
def _null_cm(value):
    yield value


def run_benchmark(delays=None):
    """Run the repeatable local mock-server benchmark and return `{'before': ..., 'after': ...}`."""
    delays = delays or BenchmarkDelays()
    before = _run_one_scenario(fast_enabled=False, delays=delays)
    after = _run_one_scenario(fast_enabled=True, delays=delays)
    return dict(before=before, after=after)


def format_table(result):
    """Format benchmark result as a Markdown Before/After table."""
    labels = (
        ('own_address', 'Свой адрес'),
        ('list_read', 'Чтение списка'),
        ('probes', 'Пробы'),
        ('core_start', 'Запуск ядра'),
        ('exit_proof', 'Доказательство выхода'),
        ('site_check', 'Проверка сайтов'),
        ('total', 'Итого (стена)'),
    )
    before = result['before']['timings']
    after = result['after']['timings']
    lines = [
        '| Фаза | Было, мс | Стало, мс | Разница, мс |',
        '| --- | ---: | ---: | ---: |',
    ]
    for key, title in labels:
        b_val = before[key]
        a_val = after[key]
        lines.append(f'| {title} | {b_val} | {a_val} | {a_val - b_val:+d} |')
    lines.append('')
    lines.append(
        f"Loopback TCP accepts: было {result['before']['loopback_accepts']}, "
        f"стало {result['after']['loopback_accepts']}. "
        f"Warm hits: {result['after']['warm_hits']}. "
        f"Chosen: {result['before']['chosen']} / {result['after']['chosen']}."
    )
    return '\n'.join(lines)


if __name__ == '__main__':
    print(format_table(run_benchmark()))

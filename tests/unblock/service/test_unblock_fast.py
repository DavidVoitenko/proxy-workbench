"""Event-driven tests for fast first-connect optimizations (`fast` / `warm`).

Every accelerated phase is verified with events, ordering, and call counts
rather than wall-clock timing thresholds.
"""
from __future__ import annotations

import asyncio
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import socket
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest import mock

import httpx

from proxy_workbench.unblock.connection import controller, runtime, warm
from proxy_workbench.unblock.nodes import public_nodes
from proxy_workbench.unblock.nodes.model import Node, UnblockError
from proxy_workbench.unblock.service import actions, auto, exit as service_exit, fast, service as service_mod, sites
from tests.unblock.service import test_unblock_auto as ladder
from tests.unblock.service.test_unblock_service import link


def _make_node(name, port=443, host='198.51.100.10', source='public'):
    return ladder.stranger(name, port=port, host=host) if source == 'public' else Node(
        name, ladder.parse_link(link(name, port, host=host)).options, 'personal'
    )


class _KeepAliveServer:
    """Local HTTP/1.1 keep-alive server counting accepted TCP connections."""

    def __init__(self, *, drop_after=None):
        self.accepts = 0
        self.requests = 0
        self._lock = threading.Lock()
        self.drop_after = drop_after
        parent = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, *_):
                return

            def do_GET(self):
                with parent._lock:
                    parent.requests += 1
                    count = parent.requests
                if parent.drop_after is not None and count == parent.drop_after:
                    self.close_connection = True
                    self.connection.shutdown(socket.SHUT_RDWR)      # Only close() would leave the line open and silent.
                    return
                body = json.dumps({'version': f'v{count}'}).encode('utf-8')
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Connection', 'keep-alive')
                self.end_headers()
                self.wfile.write(body)

        class Server(ThreadingHTTPServer):
            allow_reuse_address = True
            daemon_threads = True

            def get_request(self):
                conn, addr = super().get_request()
                with parent._lock:
                    parent.accepts += 1
                return conn, addr

        self.server = Server(('127.0.0.1', 0), Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)


class WarmCoreTests(unittest.TestCase):
    def _fake_factory(self, spawns, alive_flag=None, closed_list=None):
        @contextmanager
        def cores_factory(_data):
            cleaned = False
            try:
                yield SimpleNamespace(version='mock')
            finally:
                cleaned = True
                if closed_list is not None:
                    closed_list.append('stack')

        def core_factory(_cores):
            spawns.append(1)

            class FakeCore:
                def __init__(self):
                    self.closed = False

                def alive(self):
                    return alive_flag[0] if alive_flag is not None else not self.closed

                def close(self):
                    self.closed = True
                    if closed_list is not None:
                        closed_list.append('core')

            return FakeCore()

        return cores_factory, core_factory

    def test_idle_config_has_no_routes_or_traffic(self):
        idle = controller._idle(12345, 'secret')
        self.assertEqual(idle['rules'], ['MATCH,REJECT'])
        self.assertEqual(idle['tun'], {'enable': False})
        self.assertEqual(idle['dns'], {'enable': False})
        self.assertFalse(idle['geo-auto-update'])

    def test_schedule_and_claim_reuse_single_warm_core_and_clean_up(self):
        spawns, closed = [], []
        cores_f, core_f = self._fake_factory(spawns, closed_list=closed)
        wc = warm.WarmCore('.', enabled=True, cores_factory=cores_f, core_factory=core_f)
        self.assertTrue(wc.schedule())
        self.assertFalse(wc.schedule())  # idempotent while warming/ready
        claimed = wc.claim(wait=True, refill=False)
        self.assertIsNotNone(claimed)
        self.assertEqual((len(spawns), wc.hits, wc.misses), (1, 1, 0))
        self.assertIsNone(wc.claim(wait=False))
        self.assertEqual(wc.misses, 1)
        claimed.close()
        self.assertEqual(closed, ['core', 'stack'])
        wc.close()

    def test_disabled_warm_core_does_nothing(self):
        spawns = []
        cores_f, core_f = self._fake_factory(spawns)
        wc = warm.WarmCore('.', enabled=False, cores_factory=cores_f, core_factory=core_f)
        self.assertFalse(wc.schedule())
        self.assertIsNone(wc.claim(wait=True))
        self.assertEqual((len(spawns), wc.hits, wc.misses), (0, 0, 1))
        wc.close()

    def test_dead_warm_core_is_discarded_and_close_joins_thread(self):
        spawns, alive, closed = [], [True], []
        cores_f, core_f = self._fake_factory(spawns, alive_flag=alive, closed_list=closed)
        wc = warm.WarmCore('.', enabled=True, cores_factory=cores_f, core_factory=core_f)
        self.assertTrue(wc.schedule())
        wc._ready.wait(5)
        alive[0] = False
        self.assertIsNone(wc.claim(wait=False))
        self.assertEqual(wc.misses, 1)
        self.assertIn('core', closed)
        self.assertIn('stack', closed)
        wc.close()

    def test_session_claims_warm_core_only_for_non_tun(self):
        warm_core = mock.Mock()
        sentinel = object()
        warm_core.claim.return_value = sentinel
        session = runtime.Session('.', warm=warm_core, device=False)
        with mock.patch.object(runtime, 'Core', side_effect=AssertionError('cold core')):
            got = session._new_core(SimpleNamespace(tun=False))
        self.assertIs(got, sentinel)
        warm_core.claim.assert_called_once_with(wait=True, refill=False)

        warm_core.claim.reset_mock()
        fake_device = mock.Mock()
        fake_device.core.return_value = 'tun-core'
        session._device = fake_device
        self.assertEqual(session._new_core(SimpleNamespace(tun=True)), 'tun-core')
        warm_core.claim.assert_not_called()

    def test_state_action_triggers_warm_up_for_desktop_application(self):
        with tempfile.TemporaryDirectory() as folder:
            svc = service_mod.Service(Path(folder))
            self.addCleanup(svc.close)
            svc.application = SimpleNamespace()
            with mock.patch.object(svc, 'warm_up') as warm_up:
                actions.state(svc)
            warm_up.assert_called_once()

    def test_warm_core_skips_when_core_dir_missing(self):
        with tempfile.TemporaryDirectory() as folder:
            wc = warm.WarmCore(Path(folder), enabled=True)
            self.addCleanup(wc.close)
            self.assertFalse(wc.schedule())
            self.assertIsNone(wc._thread)


class LoopbackAndTraceReuseTests(unittest.TestCase):
    def test_controller_reuses_single_tcp_connection_and_recovers_after_drop(self):
        server = _KeepAliveServer(drop_after=3)
        self.addCleanup(server.close)
        ctrl = controller.Controller(server.port, 'secret', timeout=5.0)
        self.addCleanup(ctrl.close)
        versions = [ctrl.version() for _ in range(5)]
        self.assertEqual(versions[0], 'v1')
        self.assertEqual(versions[1], 'v2')
        self.assertEqual(server.accepts, 2)  # 1 initial + 1 reconnect after drop_after=3
        ctrl.close()

    def test_controller_respects_monkeypatched_open(self):
        ctrl = controller.Controller(1, 'secret', timeout=1.0)
        self.addCleanup(ctrl.close)
        with mock.patch.object(ctrl, '_open', side_effect=OSError('patched')):
            with self.assertRaises(UnblockError) as ctx:
                ctrl.version()
        self.assertEqual(ctx.exception.code, 'controller_unavailable')

    def test_trace_client_reuses_instance_and_respects_monkeypatch(self):
        async def run():
            with fast.fast_mode(REUSE_TRACE_CLIENTS=True):
                async with fast.trace_client(None, True, 5.0) as c1:
                    pass
                async with fast.trace_client(None, True, 5.0) as c2:
                    self.assertIs(c1, c2)
                await fast.close_trace_clients()
                self.assertTrue(c1.is_closed)

            created = []

            class FakeClient:
                def __init__(self, **kwargs):
                    created.append(kwargs)

                async def __aenter__(self):
                    return self

                async def __aexit__(self, *_):
                    return False

            with mock.patch.object(httpx, 'AsyncClient', FakeClient):
                async with fast.trace_client('http://127.0.0.1:9', False, 5.0) as c:
                    self.assertIsInstance(c, FakeClient)
            self.assertEqual(len(created), 1)
            self.assertFalse(created[0]['trust_env'])

        asyncio.run(run())

    def test_public_nodes_collect_reuses_shared_client_and_closes_it(self):
        created = []

        class FakeResponse:
            status_code = 200
            headers = {}

            async def __aenter__(self):
                return self

            async def __aexit__(self, *_):
                return False

            async def aiter_raw(self):
                yield (link('A', host='198.51.100.1') + '\n').encode('utf-8')

        class FakeClient:
            def __init__(self, **kwargs):
                self.closed = False
                self.kwargs = kwargs
                created.append(self)

            def stream(self, method, url, **kwargs):
                assert not self.closed
                return FakeResponse()

            async def aclose(self):
                self.closed = True

        src1 = public_nodes.Source('aa', 'https://a.example/list', 'links', 'https://a.example/', '2026-12-26')
        src2 = public_nodes.Source('bb', 'https://b.example/list', 'links', 'https://b.example/', '2026-12-26')

        async def resolve(host, port, allow_private):
            return ['198.51.100.20']

        with (mock.patch.object(httpx, 'AsyncClient', FakeClient),
              mock.patch.object(public_nodes, '_resolve', resolve),
              mock.patch.object(public_nodes, 'public_host', lambda _host: True)):
            result = asyncio.run(public_nodes.collect(
                public_nodes.fetcher(partial=True), consent=True, sources=(src1, src2)
            ))
        self.assertTrue(result.complete)
        self.assertEqual(len(created), 1)
        self.assertTrue(created[0].closed)


class EventDrivenEarlyListAndWaitsTests(unittest.TestCase):
    def test_early_lists_fire_immediately_without_waiting_for_early_sleep(self):
        release_slow = asyncio.Event()
        early_seen = []

        async def fetch(url):
            if 'slow.example' in url:
                await release_slow.wait()
                return (link('Slow', host='198.51.100.2') + '\n').encode('utf-8')
            return (link('Fast', host='198.51.100.1') + '\n').encode('utf-8')

        async def on_early(nodes):
            early_seen.append([node.name for node in nodes])
            release_slow.set()

        s_fast = public_nodes.Source('fast-src', 'https://fast.example/l', 'links', 'https://fast.example/', '2026-12-26')
        s_slow = public_nodes.Source('slow-src', 'https://slow.example/l', 'links', 'https://slow.example/', '2026-12-26')

        with (mock.patch.object(public_nodes, 'EARLY', 30.0),
              mock.patch.object(public_nodes, 'public_host', lambda _host: True),
              fast.fast_mode(EVENT_EARLY_LISTS=True)):
            result = asyncio.run(public_nodes.collect(fetch, consent=True, sources=(s_fast, s_slow), early=on_early))

        self.assertEqual(early_seen[0], ['Fast'])
        self.assertTrue(release_slow.is_set())
        self.assertEqual({node.name for node in result.nodes}, {'Fast', 'Slow'})

    def test_measure_wakes_immediately_on_stop_signal(self):
        stop_event = warm.StopSignal()
        worker_started = threading.Event()
        release_worker = threading.Event()
        found_items = []

        def work(name):
            if name == 'fast':
                worker_started.wait(5)
                stop_event.set()
                return name
            worker_started.set()
            release_worker.wait(5)
            return name

        # If measure polled with timeout=30s instead of waking on StopSignal, this would stall.
        orig_wait = warm.FutureWaiter.wait

        def long_fallback_wait(self, waiting, stopped, poll_fallback=0.1):
            return orig_wait(self, waiting, stopped, poll_fallback=30.0)

        with mock.patch.object(warm.FutureWaiter, 'wait', long_fallback_wait):
            controller.measure(
                ['slow', 'fast'], work, parallel=2,
                stopped=stop_event.is_set, found=found_items.append, stop_event=stop_event,
            )
        release_worker.set()
        self.assertTrue(stop_event.is_set())

    def test_system_proxy_manager_wait_started_is_event_driven(self):
        mgr = object.__new__(runtime.SystemProxy.__mro__[0].__init__.__globals__.get('_Manager') or object)
        from proxy_workbench.unblock.connection import system_switch
        adapter = mock.Mock()
        mgr = system_switch._Manager(None, Path(tempfile.mkdtemp()), adapter, SimpleNamespace(write_supported=True))
        mgr._state = 'starting'
        threading.Timer(0.02, mgr._active).start()
        with mock.patch.object(system_switch.time, 'sleep', side_effect=AssertionError('must not sleep')):
            status = mgr.wait_started(5.0)
        self.assertEqual(status['state'], 'active')


class ConcurrentSiteExitAndEarlyStopTests(unittest.TestCase):
    def test_probe_node_async_runs_sites_and_exit_concurrently(self):
        site_entered = asyncio.Event()
        exit_entered = asyncio.Event()
        both_met = []

        class Net:
            async def visit(self, host, port, name, *, timeout, ask=None):
                site_entered.set()
                await asyncio.wait_for(exit_entered.wait(), timeout=5.0)
                both_met.append('site')
                return None

        async def fake_visits(network, req_sites, timeout, found=None):
            for s in req_sites:
                await network.visit(s, 443, s, timeout=timeout)
                if found is not None:
                    found(s, None)
            return dict.fromkeys(req_sites, None)

        async def hidden_async():
            exit_entered.set()
            await asyncio.wait_for(site_entered.wait(), timeout=5.0)
            both_met.append('exit')
            return auto.Address('203.0.113.77'), None

        with mock.patch.object(sites, 'visits', fake_visits):
            found, behind, place, code, seen = asyncio.run(fast.probe_node_async(
                Net(), ['a.test'], site_timeout=4.0, on_site=lambda *_: None,
                check_behind=False, hidden_async=hidden_async, first=True,
            ))
        self.assertEqual(found, {'a.test': None})
        self.assertEqual(seen, ('203.0.113.77',))
        self.assertIsNone(code)
        self.assertEqual(set(both_met), {'site', 'exit'})

    def test_slow_behind_does_not_block_first_proven_node(self):
        behind_started = asyncio.Event()
        behind_cancelled = asyncio.Event()

        class Net:
            pass

        async def fake_visits(network, req_sites, timeout, found=None):
            return dict.fromkeys(req_sites, None)

        async def fake_look(network, host, timeout):
            behind_started.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                behind_cancelled.set()
                raise

        with (mock.patch.object(sites, 'visits', fake_visits),
              mock.patch.object(sites, 'look', fake_look)):
            found, behind, _, code, _ = asyncio.run(fast.probe_node_async(
                Net(), ['a.test'], site_timeout=4.0, on_site=lambda *_: None,
                check_behind=True, behind_host='www.cloudflare.com', behind_timeout=30.0,
                first=True,
            ))
        self.assertEqual(found, {'a.test': None})
        self.assertIsNone(behind)
        self.assertIsNone(code)
        self.assertTrue(behind_cancelled.is_set())

    def test_site_failure_cancels_inflight_exit_proof(self):
        exit_cancelled = asyncio.Event()

        async def fake_visits(network, req_sites, timeout, found=None):
            return dict.fromkeys(req_sites, 'tls_intercepted')

        async def hidden_async():
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                exit_cancelled.set()
                raise

        with mock.patch.object(sites, 'visits', fake_visits):
            found, behind, place, code, seen = asyncio.run(fast.probe_node_async(
                object(), ['a.test'], site_timeout=4.0, on_site=lambda *_: None,
                hidden_async=hidden_async, first=True,
            ))
        self.assertEqual(found, {'a.test': 'tls_intercepted'})
        self.assertIsNone(code)
        self.assertEqual(seen, ())
        self.assertTrue(exit_cancelled.is_set())

    def test_scan_stops_immediately_when_few_is_reached_with_quiet_zero(self):
        n1, n2 = _make_node('Good', 441), _make_node('Silent', 442)
        scan = sites._Scan(
            cores=object(), sites=['a.test'], timeout=4.0, want=5,
            dns=None, cancelled=lambda: False, on_result=None, on_site=lambda *_: None,
            network=lambda *_: None, first=True,
        )
        scan.few = 1
        scan.quiet = 0.0
        scan.found(sites.Seen(n1, {'a.test': None}, behind=True))
        self.assertTrue(scan.ended)
        self.assertTrue(scan._stop_event.is_set())
        scan.found(sites.Seen(n2, {'a.test': None}, behind=True))
        self.assertEqual(list(scan.results), [n1.key])


class CountryHourOrderTests(ladder.Case):
    def test_country_memory_learns_validates_ignores_silence_and_ranks(self):
        mem = self.service.country_hours
        now = 1_700_000_000
        # All-silent batch (>=8) must be ignored.
        silent = [{'node': _make_node(f'S{i}', 400 + i), 'code': 'timeout', 'delay': None} for i in range(8)]
        mem.learn(silent, lambda _n: 'ZZ', now=now)
        self.assertEqual(mem.order(now=now), {})

        # Good fast NL, slow failing YY.
        mem.learn([
            {'node': _make_node('NL1', 441), 'code': None, 'delay': 80},
            {'node': _make_node('YY1', 442), 'code': 'timeout', 'delay': None},
        ], lambda n: 'NL' if n.name.startswith('NL') else 'YY', now=now)
        ranks = mem.order(now=now)
        self.assertLess(ranks['NL'], 0)
        self.assertGreater(ranks['YY'], 0)

        # Corrupt entries are dropped on clean/read.
        self.service.private.set(country_hours={'badnet': {'99': {'NL': [1, 1, 10, now]}, '0': {'bad': [1, 1, 10, now]}}})
        mem.clean(now=now)
        self.assertIsNone(self.service.private.get('country_hours'))

    def test_rank_nodes_orders_by_country_hour_without_overriding_stars_or_dropping(self):
        n_star = _make_node('Star', 441)
        n_last = _make_node('Last', 442)
        n_slow = _make_node('Slow', 443)
        n_fast = _make_node('Fast', 444)
        self.service.private.set(countries={
            n_star.key[:16]: 'YY',
            n_last.key[:16]: 'YY',
            n_slow.key[:16]: 'YY',
            n_fast.key[:16]: 'NL',
        })
        ordered = fast.rank_nodes(
            self.service, [n_slow, n_fast, n_last, n_star],
            only='public', last=n_last.key[:16], before={}, hours={},
            country_ranks={'NL': -1, 'YY': 1}, stars={n_star.key[:16]: True}, seed=1,
        )
        self.assertEqual([n.name for n in ordered], ['Star', 'Last', 'Fast', 'Slow'])


class SecurityAndViewTests(ladder.Case):
    def test_auto_view_keeps_timings_ms_keys_and_exposes_phases_ms(self):
        self.ok('add', text=link('Mine'))
        self.opens.add('Mine')
        self.assertEqual(self.start(hide_address=True)['result'], dict(way='own'))
        auto_view = self.ok('state')['auto']
        self.assertEqual(set(auto_view['timings_ms']), {'total', 'prepare', 'search', 'connect', 'verify', 'finish'})
        self.assertEqual(set(auto_view['phases_ms']), {*fast.PHASES, 'total'})
        self.assertTrue(all(type(v) is int and v >= 0 for v in auto_view['phases_ms'].values()))

    def test_measure_does_not_reuse_fresh_exit_for_again_or_after_network_change(self):
        self.ok('add', text=link('Mine'))
        self.opens.add('Mine')
        self.assertEqual(self.start(hide_address=True)['result'], dict(way='own'))
        node = self.service.find(self.view()['current']['id'])
        self.service.exits.keep((node,), auto.Address('203.0.113.88'))
        self.asked.clear()
        self.assertTrue(asyncio.run(self.service.auto._measure(again=False)))
        self.assertNotIn('address', self.asked)

        # Explicit re-measure (`again=True`) must ask anew.
        self.assertTrue(asyncio.run(self.service.auto._measure(again=True)))
        self.assertIn('address', self.asked)

        # After network change, fresh proof is invalidated.
        self.service.exits.moved()
        self.assertIsNone(self.service.exits.lately_fresh(node))

    def test_leaky_exit_never_enters_session_under_fast_mode(self):
        self.exits[None] = '203.0.113.5'
        self.exits['Leaky'] = '203.0.113.5'
        self.lists = [_make_node('Leaky', 441)]
        self.opens.add('Leaky')
        with fast.fast_mode(CONCURRENT_EXIT_PROOF=True, SHORT_FIRST_ROUND=True, REUSE_FRESH_EXIT=True):
            reply = self.start(allow_public=True, hide_address=True)
        self.assertEqual(reply['code'], 'nothing_worked')
        self.assertEqual(self.steps()['public'], ('failed', 'address_visible'))


class BenchmarkTests(unittest.TestCase):
    def test_local_mock_benchmark_runs_and_preserves_security(self):
        delays = fast.BenchmarkDelays(
            core_spawn=0.05, loopback_connect=0.005, own_trace=0.02,
            list_fast=0.02, list_slow=0.25, probe_dead=0.25, probe_slow=0.08,
            probe_fast=0.02, site_visit=0.02, site_behind=0.20,
            exit_trace=0.03, exit_connect_reuse_saving=0.02,
        )
        result = fast.run_benchmark(delays=delays)
        for key in ('before', 'after'):
            self.assertEqual(result[key]['chosen'], 'Fast-Good')
            self.assertEqual(set(result[key]['timings']), {*fast.PHASES, 'total'})
        self.assertLess(result['after']['timings']['total'], result['before']['timings']['total'])
        self.assertLess(result['after']['loopback_accepts'], result['before']['loopback_accepts'])
        self.assertEqual(result['after']['warm_hits'], 1)
        table = fast.format_table(result)
        self.assertIn('| Фаза | Было, мс | Стало, мс | Разница, мс |', table)
        self.assertIn('Итого (стена)', table)


if __name__ == '__main__':
    unittest.main()

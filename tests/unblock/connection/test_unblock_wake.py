"""Deterministic fake-clock tests for immediate wake/network recovery in unblock Session."""
from __future__ import annotations

from dataclasses import replace
import os
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.unblock.connection import controller, runtime
from proxy_workbench.unblock.connection.runtime import AUTO, OPEN, REJECT
from proxy_workbench.unblock.nodes.model import Node, UnblockError
from proxy_workbench.unblock.nodes.profile import Options


class FakeClock:
    """Manual monotonic + wall clock for speed-independent tests."""

    def __init__(self, mono=1000.0, wall=1_700_000_000.0):
        self.mono = float(mono)
        self.wall = float(wall)

    def monotonic(self):
        return self.mono

    def time(self):
        return self.wall

    def advance(self, seconds, *, wall_extra=0.0):
        self.mono += seconds
        self.wall += seconds + wall_extra


class FakeController:
    """In-memory Mihomo controller recording delay checks, selections and flushes."""

    def __init__(self, health, groups, *, initial_open=None):
        self.health = dict(health)
        self.group_map = dict(groups)
        self.selected = {OPEN: initial_open or groups[OPEN].now}
        self.tested = {
            name: val for name, val in health.items() if isinstance(val, int)
        }
        self.delay_calls = []
        self.delay_in_flight = 0
        self.max_in_flight = 0
        self.closed_all = 0
        self.flushed_dns = 0
        self.select_history = []
        self._lock = threading.Lock()
        self.delay_hook = None
        self.port = 12345

    def _resolve(self, name):
        seen = set()
        cur = name
        while cur in self.group_map and cur not in seen:
            seen.add(cur)
            group = self.group_map[cur]
            if group.kind == 'select':
                cur = self.selected.get(cur, group.members[0])
            else:
                alive = [m for m in group.members if self.tested.get(m)]
                cur = min(alive, key=self.tested.get) if alive else group.members[0]
        return cur

    def delay(self, name, url, timeout, expected):
        with self._lock:
            self.delay_calls.append(name)
            self.delay_in_flight += 1
            self.max_in_flight = max(self.max_in_flight, self.delay_in_flight)
        try:
            if self.delay_hook is not None:
                self.delay_hook(name)
            target = self._resolve(name)
            value = self.health.get(target, 'timeout')
            if value == 'controller_unavailable':
                raise UnblockError('controller_unavailable')
            if value is None or value == 'timeout':
                self.tested.pop(target, None)
                raise UnblockError('timeout')
            if isinstance(value, str):
                self.tested.pop(target, None)
                raise UnblockError(value)
            self.tested[target] = int(value)
            return int(value)
        finally:
            with self._lock:
                self.delay_in_flight -= 1

    def select(self, group, target):
        with self._lock:
            self.selected[group] = target
            self.select_history.append((group, target))

    def current(self, group):
        return self._resolve(group)

    def release(self, group):
        return None

    def proxy(self, name):
        return {'now': self.selected.get(name), 'alive': isinstance(self.health.get(name), int)}

    def groups(self):
        return dict(self.group_map)

    def close_all(self):
        with self._lock:
            self.closed_all += 1

    def flush_dns(self):
        with self._lock:
            self.flushed_dns += 1

    def close_connections(self, group, keep=None, only=None):
        return None

    def others(self, group, keep):
        return []

    def close_rows(self, rows):
        return None

    def close_direct(self, ways):
        return None


class FakeCore:
    def __init__(self, ctrl, started=0.0):
        self.controller = ctrl
        self.started = started
        self.closed = False
        self._alive = True

    def alive(self):
        return self._alive

    def close(self):
        self.closed = True
        self._alive = False


def make_node(name, *, server='203.0.113.10', port=443, kind='shadowsocks', source='personal', key='pw'):
    if kind == 'wireguard':
        return Node.build(
            dict(type='wireguard', server=server, port=port, ip='10.0.0.2',
                 **{'public-key': 'pub', 'private-key': key}),
            name, source,
        )
    return Node.build(
        dict(type='ss', server=server, port=port, cipher='aes-128-gcm', password=key),
        name, source,
    )


def make_session(folder, nodes, health, *, clock=None, options=None, rule=None, timing=None,
                 initial='node-a', state='on', on_event=None, strategy='auto', chosen=None):
    options = options or Options(strategy=strategy)
    members = tuple(node.name for node in nodes) + (REJECT,)
    groups = {
        OPEN: controller.Group(OPEN, 'select', members, initial),
        AUTO: controller.Group(AUTO, 'url-test', tuple(node.name for node in nodes), initial),
    }
    ctrl = FakeController(health, groups, initial_open=initial)
    core = FakeCore(ctrl, started=clock.monotonic() if clock else 0.0)
    session = runtime.Session(folder, timing=timing or runtime.Timing(), on_event=on_event,
                              cores=lambda: None, device=False)
    session.rule = rule
    session._core = core
    session._pool = tuple(nodes)
    session._live = tuple(nodes)
    session._named = {node.name: node for node in nodes}
    session._groups = groups
    session._options = options
    session._loaded = options
    session._state = state
    session._current = initial if state == 'on' else None
    session._last_good = initial if initial in session._named else None
    session._target = initial
    session._chosen = chosen
    session._health = {
        node.key: controller.Result(node, value)
        for node in nodes
        if isinstance((value := health.get(node.name)), int)
    }
    return session, core, ctrl


class UnblockSessionWakeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.clock = FakeClock()
        self.enterContext(mock.patch.object(time, 'monotonic', self.clock.monotonic))
        self.enterContext(mock.patch.object(time, 'time', self.clock.time))
        self.a = make_node('node-a', server='203.0.113.1', key='pw-a')
        self.b = make_node('node-b', server='203.0.113.2', key='pw-b')
        self.c = make_node('node-c', server='203.0.113.3', key='pw-c')

    def test_tun_dns_and_both_first_probes_share_one_deadline(self):
        for game in (False, True):
            with self.subTest(game=game):
                opts = Options(tun=True, game_mode=game, two_paths=not game, dns_guard=True)
                session, core, ctrl = make_session(self.tmp.name, [self.a, self.b], {'node-a': 12, 'node-b': 15},
                                                   options=opts, state='starting')
                session._device = SimpleNamespace(lost=False)
                session._device_range, session._dns_pending = '198.18.0.1/16', True
                start = self.clock.monotonic()
                with mock.patch.object(runtime.device_dns, 'confirm', side_effect=lambda *a, **k: self.clock.advance(2)) as ask:
                    session._confirm_dns()
                self.assertEqual(ask.call_args.kwargs['deadline'], start + session.timing.timeout)
                with mock.patch.object(ctrl, 'delay', wraps=ctrl.delay) as probe:
                    session._sweep()
                    self.assertEqual([call.args[2] for call in probe.call_args_list], [3, 3])
                    self.assertEqual(session._state, 'on')
                    # An in-place settings change has no pending sweep. Its timeout must not affect a later choice.
                    session._thread = threading.current_thread()
                    with mock.patch.object(session, '_apply', side_effect=lambda *a: session._confirm_dns()), \
                            mock.patch.object(runtime.device_dns, 'confirm'):
                        session.adjust()
                    self.clock.advance(30)
                    probe.reset_mock()
                    session._sweep()
                    self.assertEqual([call.args[2] for call in probe.call_args_list], [5, 5])

    def test_waking_game_keeps_the_exit_and_gives_dns_no_second_timeout(self):
        opts = Options(tun=True, game_mode=True, dns_guard=True)
        session, core, ctrl = make_session(self.tmp.name, [self.a, self.b], {'node-a': 40, 'node-b': 10}, options=opts)
        session._device = SimpleNamespace(lost=False)
        session._device_range = '198.18.0.1/16'
        session._game_locked = self.a.key
        session.notify('wake')
        with mock.patch.object(session, '_accept', return_value=opts), \
                mock.patch.object(runtime.device_dns, 'confirm', side_effect=lambda *a, **k: self.clock.advance(2)), \
                mock.patch.object(ctrl, 'delay', wraps=ctrl.delay) as probe:
            session._step(True)
        self.assertEqual(ctrl.delay_calls, ['node-a'])
        self.assertEqual(probe.call_args.args[2], 3)
        self.assertEqual(session._game_locked, self.a.key)
        self.assertIsNone(session._dns_deadline)

    def test_two_paths_and_dns_proof_must_be_current_even_on_the_same_router(self):
        from proxy_workbench.network.dns import guard_check

        opts = Options(tun=True, two_paths=True, dns_guard=True)
        session, _, ctrl = make_session(self.tmp.name, [self.a, self.b], {'node-a': 12, 'node-b': 15},
                                         options=opts)
        session._device = SimpleNamespace(lost=False)
        session._device_range = '198.18.0.1/16'
        before = guard_check._Check(session)
        self.assertIs(before.current(), ctrl)
        self.assertTrue(session.state()['two_paths'])
        session.notify('wake')
        with self.subTest(stage='waiting'):
            self.assertEqual(session.state()['state'], 'starting')
            self.assertFalse(session.state()['two_paths'])
        with mock.patch.object(session, '_accept', return_value=opts), mock.patch.object(runtime.device_dns, 'confirm'):
            session._step(True)
        self.assertTrue(session.state()['two_paths'])
        self.assertIs(guard_check._Check(session).current(), ctrl)
        with self.assertRaises(OSError):
            before.current()

    def test_wake_checks_current_server_first_and_skips_spares_when_alive(self):
        session, core, ctrl = make_session(
            self.tmp.name, [self.a, self.b, self.c],
            {'node-a': 40, 'node-b': 20, 'node-c': 30},
            clock=self.clock,
        )
        session._scans = 4
        session._next = self.clock.monotonic() + 60.0
        session._vains = 5
        session._failed = 2

        session.notify('wake')
        reason, session._signal = session._signal, None
        session._on_signal(core, reason)

        self.assertEqual(ctrl.delay_calls, ['node-a'])
        self.assertEqual(ctrl.current(OPEN), 'node-a')
        self.assertEqual(session._state, 'on')
        self.assertEqual((session._scans, session._failed, session._vains), (0, 0, 0))
        self.assertEqual(ctrl.closed_all, 1)
        self.assertEqual(ctrl.flushed_dns, 1)

    def test_wake_checks_current_server_first_then_switches_to_best_spare(self):
        session, core, ctrl = make_session(
            self.tmp.name, [self.a, self.b, self.c],
            {'node-a': 'timeout', 'node-b': 25, 'node-c': 80},
            clock=self.clock,
        )
        # node-b has better known delay than node-c, so it must be tried right after node-a.
        session.notify('network')
        reason, session._signal = session._signal, None
        session._on_signal(core, reason)

        self.assertEqual(ctrl.delay_calls[0], 'node-a')
        self.assertIn('node-b', ctrl.delay_calls[1:])
        self.assertEqual(ctrl.current(OPEN), 'node-b')
        self.assertEqual(session._state, 'on')
        self.assertEqual(session._current, 'node-b')
        self.assertEqual(session._last_good, 'node-b')

    def test_outage_recovery_checks_last_good_first_and_resets_rescan_backoff(self):
        session, core, ctrl = make_session(
            self.tmp.name, [self.a, self.b],
            {'node-a': 'timeout', 'node-b': 'timeout'},
            clock=self.clock, initial=REJECT, state='no_node',
        )
        session._last_good = 'node-a'
        session._scans = 5  # rescan capped at 60s
        session._next = self.clock.monotonic() + 60.0

        # Network returns while both servers still fail transiently.
        session.notify('network')
        session._step(True)

        self.assertEqual(ctrl.delay_calls, ['node-a', 'node-b'])
        self.assertEqual(ctrl.current(OPEN), REJECT)
        self.assertEqual(session._state, 'no_node')
        # Backoff was reset from 60s to rescan[0] (5s), not kept at 60s.
        self.assertEqual(session._next - self.clock.monotonic(), session.timing.rescan[0])
        self.assertEqual(session._scans, 1)

        # Next recovery finds last_good alive and switches straight back to it without probing node-b.
        ctrl.delay_calls.clear()
        ctrl.health['node-a'] = 35
        ctrl.health['node-b'] = 15
        session.notify('network')
        session._step(True)
        self.assertEqual(ctrl.delay_calls, ['node-a'])
        self.assertEqual(ctrl.current(OPEN), 'node-a')
        self.assertEqual(session._state, 'on')
        self.assertEqual(session._scans, 0)

    def test_restart_backoff_interrupted_by_wake_and_network(self):
        for signal_name in ('wake', 'network'):
            with self.subTest(signal=signal_name):
                session, core, ctrl = make_session(
                    self.tmp.name, [self.a], {'node-a': 30}, clock=self.clock,
                )
                session._crashes = 7  # restart pause is 30s
                result = []

                def waiter():
                    result.append(session._wait_restart(session.timing.restart[-1]))

                worker = threading.Thread(target=waiter, daemon=True)
                worker.start()
                started = time.perf_counter()
                session.notify(signal_name)
                worker.join(timeout=2.0)
                elapsed = time.perf_counter() - started

                self.assertFalse(worker.is_alive())
                self.assertEqual(result, [False])
                self.assertEqual(session._crashes, 0)
                self.assertLess(elapsed, 0.5)

    def test_doubt_vains_backoff_reset_on_network_change(self):
        session, core, ctrl = make_session(
            self.tmp.name, [self.a, self.b], {'node-a': 30, 'node-b': 40}, clock=self.clock,
        )
        session._vain = self.clock.monotonic()
        session._vains = 7  # max 300s doubt backoff
        session._hinted = self.clock.monotonic()
        session._doubt(core, sure=True)
        self.assertFalse(session._hurry)

        session.notify('network')
        reason, session._signal = session._signal, None
        session._on_signal(core, reason)

        self.assertEqual(session._vains, 0)
        self.assertEqual(session._vain, float('-inf'))
        self.assertEqual(session._hinted, float('-inf'))
        session._doubt(core, sure=True)
        self.assertTrue(session._hurry)

    def test_kill_switch_and_hide_address_protection_never_drops(self):
        # 1) kill_switch=True stays on REJECT during offline, wake, Wi-Fi switch, IP change and failed recovery.
        session, core, ctrl = make_session(
            self.tmp.name, [self.a, self.b], {'node-a': 'timeout', 'node-b': 'timeout'},
            clock=self.clock, initial=REJECT, state='no_node',
        )
        session.kill_switch = True
        session._last_good = 'node-a'
        session._step(False)
        self.assertEqual(ctrl.current(OPEN), REJECT)
        self.assertTrue(session.serving())
        for sig in ('wake', 'network', 'network'):
            session.notify(sig)
            session._step(True)
            self.assertEqual(ctrl.current(OPEN), REJECT)
            self.assertTrue(session.serving())
            self.assertFalse(any(target == 'DIRECT' for _, target in ctrl.select_history))

        # 2) hide_address=True rule invalidates exit proof on wake/network: OPEN stays REJECT until re-proved.
        permitted_keys = {self.a.key, self.b.key}

        class HideRule:
            def back(self):
                return False

            def past(self):
                return False

            def server(self, node, route=(), pairs=False):
                return node.key in permitted_keys

        events = []

        def on_event(row):
            events.append(row['event'])
            if row['event'] in ('woke', 'network_changed'):
                permitted_keys.clear()

        session, core, ctrl = make_session(
            self.tmp.name, [self.a, self.b], {'node-a': 30, 'node-b': 25},
            clock=self.clock, rule=HideRule(), on_event=on_event,
        )
        session.notify('wake')
        session._step(True)

        self.assertIn('woke', events)
        self.assertEqual(ctrl.current(OPEN), REJECT)
        self.assertEqual(session._code, 'exit_unproven')
        self.assertTrue(session.serving())
        self.assertFalse(any(target == 'DIRECT' for _, target in ctrl.select_history))

        # Current fails and spares are unproven: spares are still probed to populate alive delays while OPEN stays REJECT.
        ctrl.delay_calls.clear()
        ctrl.health['node-a'] = 'timeout'
        session.notify('network')
        session._step(True)
        self.assertEqual(ctrl.delay_calls[0], 'node-a')
        self.assertIn('node-b', ctrl.delay_calls[1:])
        self.assertEqual(ctrl.current(OPEN), REJECT)
        self.assertEqual(session._code, 'exit_unproven')

    def test_manual_and_sealed_wireguard_respected_on_wake(self):
        # Manual mode never switches away from the pinned server.
        session, core, ctrl = make_session(
            self.tmp.name, [self.a, self.b], {'node-a': 'timeout', 'node-b': 20},
            clock=self.clock, strategy='manual', chosen=self.a.key,
        )
        session.notify('wake')
        session._step(True)
        self.assertEqual(ctrl.delay_calls, ['node-a'])
        self.assertNotEqual(ctrl.current(OPEN), 'node-b')

        # Sealed WireGuard keys probe sequentially (never concurrently).
        wg1 = make_node('wg-1', server='203.0.113.11', kind='wireguard', key='c2FtZS1rZXk=')
        wg2 = make_node('wg-2', server='203.0.113.12', kind='wireguard', key='c2FtZS1rZXk=')
        wg3 = make_node('wg-3', server='203.0.113.13', kind='wireguard', key='c2FtZS1rZXk=')
        session, core, ctrl = make_session(
            self.tmp.name, [wg1, wg2, wg3], {'wg-1': 'timeout', 'wg-2': 20, 'wg-3': 10},
            clock=self.clock, initial='wg-1',
        )
        session.notify('wake')
        session._step(True)
        self.assertEqual(ctrl.delay_calls, ['wg-1', 'wg-3'])
        self.assertEqual(ctrl.max_in_flight, 1)
        self.assertEqual(ctrl.current(OPEN), 'wg-3')

    def test_no_faster_polling_constants_or_steady_state_probes(self):
        timing = runtime.Timing()
        self.assertEqual(timing.tick, 1.0)
        self.assertEqual(timing.probe, 20.0)
        self.assertEqual(timing.retry, 1.0)
        self.assertEqual(timing.timeout, 5.0)
        self.assertEqual(timing.failures, 3)
        self.assertEqual(timing.rescan, (5, 10, 20, 40, 60))
        self.assertEqual(timing.restart, (0.5, 1, 2, 4, 8, 15, 30))
        self.assertEqual(timing.stable, 60.0)
        self.assertEqual(timing.wake, 15.0)

        # Steady-state 100s simulation: exactly 5 probes (at 20, 40, 60, 80, 100).
        session, core, ctrl = make_session(
            self.tmp.name, [self.a, self.b], {'node-a': 30, 'node-b': 40}, clock=self.clock,
        )
        session._next = self.clock.monotonic() + timing.probe
        session._warm_at = self.clock.monotonic() + 1000.0  # isolate probe cadence
        for _ in range(100):
            self.clock.advance(1.0)
            session._step(True)
        self.assertEqual(ctrl.delay_calls, [OPEN] * 5)

    def test_handover_ignores_wake_and_adopt_preserves_last_good(self):
        from proxy_workbench.unblock.service import wake as service_wake

        session, core, ctrl = make_session(
            self.tmp.name, [self.a, self.b], {'node-a': 30, 'node-b': 40}, clock=self.clock,
        )
        session._handed_over = True
        session._kick.clear()
        session.notify('wake')
        self.assertIsNone(session._signal)
        self.assertFalse(session._kick.is_set())

        fake_service = SimpleNamespace(
            _closed=False, _network=(0.0, ''), _shield=None, _lists=None, _guard=None, _auto=None,
            exits=SimpleNamespace(moved=mock.Mock()),
            connection=SimpleNamespace(session=session, _later=0.0, _retry=0.0, _ask_again=0.0),
            finding=None,
        )
        self.assertTrue(service_wake.on_platform_event(fake_service, 'wake'))
        fake_service.exits.moved.assert_not_called()
        self.assertIsNone(session._signal)
        self.assertFalse(session._kick.is_set())
        ctrl.close = mock.Mock()
        session.stop()
        ctrl.close.assert_called_once_with()
        self.assertTrue(core.alive())

        # Adopted session preserves _last_good from adoption.current for Step A recovery.
        adopted_core = FakeCore(ctrl)
        adoption = SimpleNamespace(
            core=adopted_core, port=12345, password=None, kill_switch=False,
            pool=(self.a, self.b), live=(self.a, self.b), options=Options(),
            groups=dict(ctrl.group_map), current='node-a', chosen=None,
            target='node-a', state='on', started_at=self.clock.time(),
            instance='inst-1', closes=False,
        )
        fresh = runtime.Session(self.tmp.name, cores=lambda: None, device=False)
        with mock.patch.object(fresh, '_watch', lambda: None), \
             mock.patch.object(fresh, '_meter', lambda *a: None), \
             mock.patch.object(fresh, '_overhear', lambda *a: None):
            fresh.adopt(adoption)
            try:
                self.assertEqual(fresh._last_good, 'node-a')
            finally:
                fresh._stop.set()
                fresh._closer.set()
                fresh._thread.join(2)

    def test_adopted_site_selector_goes_back_to_open_when_its_path_dies(self):
        group = 'Site-' + self.b.key[:16]
        opts = Options(two_paths=True, site_paths=('site.test>' + self.b.key[:16],))
        _, core, ctrl = make_session(self.tmp.name, [self.a, self.b], {'node-a': 30, 'node-b': 'timeout'})
        ctrl.group_map[group] = controller.Group(group, 'select', (OPEN, 'node-b'), 'node-b')
        ctrl.selected[group] = 'node-b'
        adoption = SimpleNamespace(
            core=core, port=12345, password=None, kill_switch=True,
            pool=(self.a, self.b), live=(self.a, self.b), options=opts,
            groups=ctrl.group_map, current='node-a', chosen=None, target='node-a',
            state='on', started_at=self.clock.time(), instance='fixture', closes=True,
        )
        fresh = runtime.Session(self.tmp.name, cores=lambda: None, device=False)
        self.addCleanup(fresh.stop)
        with mock.patch.object(fresh, '_watch'), mock.patch.object(fresh, '_meter'), \
                mock.patch.object(fresh, '_overhear'):
            fresh.adopt(adoption)
            self.assertEqual(fresh.site_paths(), {'site.test': self.b.key[:16]})
            fresh.notify('network')
            fresh._step(True)
        self.assertEqual(ctrl.selected[group], OPEN)
        self.assertEqual(fresh.site_paths(), {})
        self.assertEqual(ctrl.current(OPEN), 'node-a')

    @unittest.skipUnless(os.name == 'posix', 'handover uses POSIX process ownership')
    def test_handover_preserves_a_silent_game_lock_and_rejects_an_unknown_server(self):
        from proxy_workbench.unblock.connection import handover
        session, core, ctrl = make_session(
            self.tmp.name, [self.a, self.b], {'node-b': 20}, initial=REJECT, state='no_node',
            options=Options(game_mode=True),
        )
        session._game_locked = self.a.key
        session.port = 12346
        core.pid, core.core_started, core.directory, core.secret = 1234, 'test', self.tmp.name, 'fixture'
        offer = handover.serialize_session(session)
        ctrl.settings = lambda: {'mixed-port': session.port}
        ctrl.version = lambda: 'fixture'
        ctrl.close = mock.Mock()

        def verify():
            return handover.verify_and_adopt_core(
                offer, None, require_keepalive=False, require_closes=True,
                verify_process=lambda pid: dict(uid=os.getuid(), started=core.core_started),
                verify_ports=lambda *args, **kwargs: True,
            )

        with mock.patch.object(controller, 'Controller', return_value=ctrl), mock.patch.object(handover, 'AdoptedCore'):
            self.assertEqual(verify().game_locked, self.a.key)
            offer['session']['game_locked'] = self.c.key
            with self.assertRaises(handover.HandoverError) as caught:
                verify()
            self.assertEqual(caught.exception.code, 'invalid_ticket')
            self.assertEqual(ctrl.close.call_count, 2)

    @unittest.skipUnless(os.name == 'posix', 'handover uses POSIX process ownership')
    def test_handover_cannot_adopt_an_adapter_without_its_dns_check(self):
        from proxy_workbench.unblock.connection import handover

        session, core, ctrl = make_session(self.tmp.name, [self.a], {'node-a': 20}, options=Options(dns_guard=True))
        session.port = 12346
        core.pid, core.core_started, core.directory, core.secret = 1234, 'test', self.tmp.name, 'fixture'
        offer = handover.serialize_session(session)
        ctrl.close = mock.Mock()
        ctrl.version = lambda: 'fixture'
        with mock.patch.object(controller, 'Controller', return_value=ctrl), mock.patch.object(handover, 'AdoptedCore') as adopt:
            for ticket, active in ((False, True), (True, False)):
                offer['session']['options']['tun'] = ticket
                ctrl.settings = lambda: {'mixed-port': session.port, 'tun': {'enable': active}}
                with self.subTest(ticket=ticket):
                    with self.assertRaises(handover.HandoverError) as caught:
                        handover.verify_and_adopt_core(
                            offer, None, require_keepalive=False,
                            verify_process=lambda pid: dict(uid=os.getuid(), started=core.core_started),
                            verify_ports=lambda *args, **kwargs: True,
                        )
                    self.assertEqual(caught.exception.code, 'core_unverified')
            adopt.assert_not_called()
            self.assertEqual(ctrl.close.call_count, 2)

    def test_aborting_a_second_update_releases_each_resource_once(self):
        from proxy_workbench.unblock.connection import handover

        with mock.patch.object(controller, 'Controller') as control, mock.patch.object(handover, '_pid_alive', return_value=False):
            core = handover.AdoptedCore(pid=0, control_port=12345, secret='fixture', directory=self.tmp.name,
                                        keepalive_fd=123456)
            lease = handover.HandoverLease(snapshot={}, keepalive_fd=core.detach(), core=core)
            with mock.patch.object(os, 'close') as close:
                lease.abort()
                lease.abort()
                close.assert_called_once_with(123456)
            control.return_value.close.assert_called_once_with()

    def test_game_mode_locked_server_failure_on_wake_stays_rejected(self):
        session, core, ctrl = make_session(
            self.tmp.name, [self.a, self.b], {'node-a': 'timeout', 'node-b': 20},
            clock=self.clock, initial='node-a', options=Options(game_mode=True),
        )
        session._game_locked = self.a.key
        session.notify('wake')
        session._step(True)

        self.assertEqual(ctrl.delay_calls, ['node-a'])
        self.assertEqual(ctrl.current(OPEN), REJECT)
        self.assertEqual(session._state, 'no_node')
        self.assertEqual(session._code, 'no_working_node')

    def test_game_holds_a_selected_server_through_wake_until_switch(self):
        session, core, ctrl = make_session(
            self.tmp.name, [self.a, self.b], {'node-a': 'timeout', 'node-b': 20},
            clock=self.clock, chosen=self.a.key, options=Options(game_mode=True),
        )
        session._game_locked = self.a.key
        session._pool += (self.c,)
        with mock.patch.object(runtime, 'check', return_value=[]) as refill:
            session.notify('network')
            session._step(True)
            self.assertEqual(ctrl.current(OPEN), REJECT)
            self.assertEqual(ctrl.delay_calls, ['node-a'])
            refill.assert_not_called()
        session.release_game_lock()
        session._step(True)
        self.assertEqual(ctrl.current(OPEN), 'node-b')

    def test_adopted_game_keeps_server_and_weak_timing_on_network_change(self):
        from proxy_workbench.desktop.updates.handover import PendingAdoption
        from proxy_workbench.unblock.service.service import Service
        opts = Options(game_mode=True, weak_link=True)
        _, core, ctrl = make_session(self.tmp.name, [self.a, self.b], {'node-a': 'timeout', 'node-b': 20})
        adoption = SimpleNamespace(
            core=core, port=12345, password=None, kill_switch=True,
            pool=(self.a, self.b), live=(self.a, self.b), options=opts,
            groups=ctrl.group_map, current='node-a', chosen=None, target='node-a',
            state='on', started_at=self.clock.time(), instance='fixture', closes=True,
        )
        service = Service(self.tmp.name)
        self.addCleanup(service.close)
        service.private.set(options=dict(system_proxy=False, strict_network=True))
        fresh = runtime.Session(self.tmp.name, cores=lambda: None, device=False)
        with mock.patch.object(fresh, '_watch'), mock.patch.object(fresh, '_meter'), \
                mock.patch.object(fresh, '_overhear'), mock.patch.object(service, 'wake'):
            fresh.adopt(adoption)
            PendingAdoption(None, fresh, adoption).attach_to_service(service)
            fresh.notify('wake')
            fresh._step(True)
            self.assertEqual(ctrl.current(OPEN), REJECT)
            self.assertEqual(ctrl.delay_calls, ['node-a'])
            self.assertEqual(fresh.timing, runtime.Timing().for_link(True))
            self.assertTrue(service.connection.settings['strict_network'])
            self.assertTrue(service.connection.settings['weak_link'])
            self.assertTrue(service.connection.settings['game_mode'])
            service.game.tick()
            self.assertTrue(service.game.holds)
            self.assertEqual(service.game.silent['id'], self.a.key[:16])

    def test_adopted_country_and_pin_on_current_server_survive_until_rechecked(self):
        ident = self.a.key[:16]
        opts = Options(game_mode=True, site_countries={'a.test': 'DE'}, site_pins={'b.test': ident},
                       country_exits=('DE>' + self.a.key,), pin_exits=(f'{ident}>{self.a.key}',))
        _, core, ctrl = make_session(self.tmp.name, [self.a], {'node-a': 30}, clock=self.clock)
        selectors = ('From-DE', 'Pin-' + ident)
        for group in selectors:
            ctrl.group_map[group] = controller.Group(group, 'select', (REJECT, 'node-a'), 'node-a')
            ctrl.selected[group] = 'node-a'
        adoption = SimpleNamespace(
            core=core, port=ctrl.port, password=None, kill_switch=True, pool=(self.a,), live=(self.a,),
            options=opts, groups=ctrl.group_map, current='node-a', chosen=None, target='node-a',
            state='on', started_at=self.clock.time(), instance='fixture', closes=True,
        )
        fresh = runtime.Session(self.tmp.name, cores=lambda: None, device=False)
        self.addCleanup(fresh.stop)
        with mock.patch.object(fresh, '_watch'), mock.patch.object(fresh, '_meter'), mock.patch.object(fresh, '_overhear'):
            fresh.adopt(adoption)
            fresh._next = self.clock.monotonic() + fresh.timing.probe
            fresh._step(True)
            self.assertEqual(fresh.country_exits(), {'DE': ident})
            self.assertEqual(fresh.pin_exits(), {ident})
            self.assertEqual(ctrl.delay_calls, ['node-a'])
            self.assertFalse(any(name in selectors for name, target in ctrl.select_history))
            ctrl.health['node-a'] = 'timeout'
            fresh.notify('wake')
            fresh._step(True)
            self.assertEqual([ctrl.selected[group] for group in selectors], [REJECT, REJECT])

    def test_update_notice_on_an_adopted_game_uses_its_port_or_waits(self):
        from proxy_workbench.desktop.updates import desktop, handover, self_install, self_update, version_notice
        from proxy_workbench.unblock.service.service import Service

        session, core, ctrl = make_session(self.tmp.name, [self.a], {'node-a': 30}, clock=self.clock,
                                          options=Options(game_mode=True))
        session._game_locked = self.a.key
        session.port = ctrl.port
        adopted = SimpleNamespace(port=session.port, options=session.loaded, live=session.live())
        service = Service(self.tmp.name)
        self.addCleanup(service.close)
        service.private.set(options={'system_proxy': False})
        with mock.patch.object(service, 'wake'):
            handover.PendingAdoption(None, session, adopted).attach_to_service(service)
        host = SimpleNamespace(_unblock=SimpleNamespace(service=service))
        updater = self_update.SelfUpdate(self.tmp.name, self.tmp.name, place=self_install.Installation('pipx'),
                                         port=lambda: self_update.connection_port(host))
        notices = desktop.DesktopUpdates(self.tmp.name)
        self.addCleanup(notices.close)
        with mock.patch.object(updater, 'run'), mock.patch.object(version_notice, '_latest', return_value=(None, '')) as read:
            notices.bind(updater)
            notices.action({'action': 'refresh'})
            read.assert_called_once_with(None, proxy=f'http://127.0.0.1:{session.port}')
            session._state = 'offline'
            notices.action({'action': 'refresh'})
            self.assertEqual(read.call_count, 1)

    def test_network_change_checks_pins_beyond_the_four_country_slots(self):
        extras = [make_node(f'exit-{i}', server=f'203.0.113.{10+i}') for i in range(6)]
        codes = ('DE', 'PL', 'FR', 'IT')
        opts = Options(
            game_mode=True,
            site_countries={f'site{i}.test': code for i, code in enumerate(codes)},
            country_exits=tuple(f'{code}>!{node.key}' for code, node in zip(codes, extras)),
            site_pins={f'ai{i}.test': node.key[:16] for i, node in enumerate(extras[4:])},
            pin_exits=tuple(f'{node.key[:16]}>!{node.key}' for node in extras[4:]),
        )
        session, core, ctrl = make_session(
            self.tmp.name, [self.a, *extras], {node.name: 30 for node in [self.a, *extras]},
            clock=self.clock, options=opts,
        )
        session._game_locked = self.a.key
        session.notify('network')
        session._step(True)
        self.assertEqual(ctrl.delay_calls, ['node-a'])
        session._step(True)
        session._step(True)
        self.assertCountEqual(ctrl.delay_calls[1:], [node.name for node in extras])
        self.assertEqual(ctrl.current(OPEN), 'node-a')

    def test_wake_rechecks_a_failed_pin_without_switching_the_game(self):
        session, core, ctrl = make_session(
            self.tmp.name, [self.a, self.b], {'node-a': 30, 'node-b': 20},
            clock=self.clock, options=Options(game_mode=True, site_pins={'ai.test': self.b.key[:16]}),
        )
        session._game_locked = self.a.key
        session._remember([controller.Result(self.b, code='timeout')])
        session._country_probe_at = self.clock.monotonic() + 300
        session.notify('wake')
        session._step(True)
        session._step(True)
        self.assertEqual(ctrl.delay_calls, ['node-a', 'node-b'])
        self.assertTrue(session._health[self.b.key].ok)
        self.assertEqual(ctrl.current(OPEN), 'node-a')

    def test_country_and_pin_exits_reprobed_promptly_after_wake_step_a(self):
        node_c = make_node('node-c', server='203.0.113.13')
        node_d = make_node('node-d', server='203.0.113.14')
        session, core, ctrl = make_session(
            self.tmp.name, [self.a, self.b, node_c, node_d],
            {'node-a': 30, 'node-b': 40, 'node-c': 25, 'node-d': 35},
            clock=self.clock, initial='node-a',
            options=Options(
                site_countries={'example.org': 'DE'},
                country_exits=(f'DE>{node_c.key}',),
                site_pins={'ai.example.org': node_d.key[:16]},
                pin_exits=(f'{node_d.key[:16]}>{node_d.key}',),
            ),
        )
        # Transition from no_node -> on via Step A (_choose normally bumps _country_probe_at by timing.spare).
        session._state = 'no_node'
        session._current = None
        session._last_good = 'node-a'
        session.notify('wake')
        session._step(True)

        self.assertEqual(ctrl.delay_calls, ['node-a'])
        self.assertEqual(session._state, 'on')
        self.assertEqual(session._country_probe_at, 0.0)
        self.assertTrue(session._kick.is_set())


if __name__ == '__main__':
    unittest.main()

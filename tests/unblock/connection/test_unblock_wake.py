"""Deterministic fake-clock tests for immediate wake/network recovery in unblock Session."""
from __future__ import annotations

from dataclasses import replace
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
            exits=SimpleNamespace(moved=lambda: None),
            connection=SimpleNamespace(session=session, _later=0.0, _retry=0.0, _ask_again=0.0),
            finding=None,
        )
        self.assertTrue(service_wake.on_platform_event(fake_service, 'wake'))
        self.assertIsNone(session._signal)
        self.assertFalse(session._kick.is_set())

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

"""Deterministic fake-clock tests and before/after measurements for desktop wake/network recovery."""
from __future__ import annotations

import asyncio
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.desktop import host as desktop, linux_events, wake as desktop_wake, windows_events
from proxy_workbench.unblock.connection import runtime
from proxy_workbench.unblock.service import auto as service_auto, connection as service_connection
from proxy_workbench.unblock.service import service as service_mod, strange as service_strange
from proxy_workbench.unblock.service import wake as service_wake
from tests.unblock.connection.test_unblock_wake import FakeClock, make_node, make_session


def _make_fake_service(folder, clock, *, routes=('192.168.1.5',), session=None):
    svc = service_mod.Service(Path(folder))
    svc.connection.session = session
    svc._network = (clock.monotonic(), ' '.join(routes))
    svc.finding = (clock.monotonic(), SimpleNamespace(active=False), ' '.join(routes))
    svc._auto = service_auto.Auto(svc)
    svc._guard = SimpleNamespace(seen={'address': True}, _due=clock.monotonic() + 420.0, over=lambda: None)
    svc._shield = SimpleNamespace(invalidate=mock.Mock())
    svc._lists = SimpleNamespace(_found={'DE': [1]})
    return svc


def _advance_baseline_wait(session, ctrl, clock, *, route_after=None, network_state=None, max_s=300.0):
    """Step the session tick-by-tick WITHOUT a wake/platform event until recovered."""
    start = clock.monotonic()
    network = seen = None
    if route_after is not None and network_state is not None:
        network, seen = network_state
    while clock.monotonic() - start < max_s:
        clock.advance(1.0)
        if route_after is not None and network is not None:
            session._route = lambda: route_after
            network, seen = session._moved(network, seen)
        session._step(True)
        if session._state == 'on' and ctrl.current('Open') not in (None, 'REJECT'):
            # For state='on' scenarios, ensure we actually switched off a dead node.
            target = ctrl.current('Open')
            if isinstance(ctrl.health.get(target), int):
                return clock.monotonic() - start
    return clock.monotonic() - start


def measure_scenarios():
    """Measure (event_label, before_s, after_s) by stepping the real state machine on a fake clock."""
    rows = []
    a = make_node('node-a', server='203.0.113.1', key='pw-a')
    b = make_node('node-b', server='203.0.113.2', key='pw-b')

    def run_case(label, *, setup, event_fn, route_before=('192.168.1.5',), route_after=('192.168.1.5',),
                 health_after=None, initial='REJECT', state='no_node', expect_target=None):
        def build(tmp, clock):
            session, core, ctrl = make_session(
                tmp, [a, b], dict(health_after or {'node-a': 30, 'node-b': 25}),
                clock=clock, initial=initial, state=state,
            )
            session._last_good = 'node-a'
            session._route = lambda: route_before
            svc = _make_fake_service(tmp, clock, routes=route_before, session=session)
            net_before = session._network()
            setup(svc, session, ctrl, clock)
            return svc, session, ctrl, (net_before, net_before)

        # Baseline: no desktop wake/network event; step tick-by-tick until recovered.
        with tempfile.TemporaryDirectory() as tmp:
            clock = FakeClock()
            with mock.patch.object(time, 'monotonic', clock.monotonic), mock.patch.object(time, 'time', clock.time):
                svc, session, ctrl, net_state = build(tmp, clock)
                before_s = _advance_baseline_wait(
                    session, ctrl, clock,
                    route_after=route_after, network_state=net_state,
                )
                assert session._state == 'on', f'{label}: baseline did not recover ({session._state})'

        # With wake/platform handler: resets pauses and checks immediately.
        with tempfile.TemporaryDirectory() as tmp:
            clock = FakeClock()
            with mock.patch.object(time, 'monotonic', clock.monotonic), mock.patch.object(time, 'time', clock.time):
                svc, session, ctrl, _ = build(tmp, clock)
                session._route = lambda: route_after
                ctrl.delay_calls.clear()
                t0 = clock.monotonic()
                event_fn(svc, session, route_after)
                if session._signal:
                    session._step(True)
                after_s = clock.monotonic() - t0
                assert session._state == 'on', f'{label}: expected on, got {session._state}'
                assert ctrl.current('Open') in ('node-a', 'node-b'), label
                assert ctrl.delay_calls[0] == 'node-a', f'{label}: must probe current/last_good first'
                if expect_target is not None:
                    assert ctrl.current('Open') == expect_target, (label, ctrl.current('Open'))

        rows.append((label, before_s, after_s))

    # 1. Крышку открыли (короткий сон < 15 с, таймер сна Session._wake не срабатывает)
    def setup_lid(svc, session, ctrl, clock):
        session._scans = 5
        session._next = clock.monotonic() + 60.0
        svc._auto._again = clock.monotonic() + 60.0

    run_case(
        'Крышку открыли (сон < 15 с)',
        setup=setup_lid,
        event_fn=lambda svc, session, route: service_wake.on_platform_event(svc, 'wake', source='system', slept_s=8.0),
        expect_target='node-a',
    )

    # 2. Wi-Fi сменился (тот же локальный IP, старый сервер перестал отвечать)
    def setup_wifi(svc, session, ctrl, clock):
        session._next = clock.monotonic() + 20.0
        svc.connection._later = clock.monotonic() + 60.0

    run_case(
        'Wi-Fi сменился (тот же IP)',
        setup=setup_wifi,
        event_fn=lambda svc, session, route: service_wake.on_platform_event(svc, 'network', source='path', online=True),
        health_after={'node-a': 'timeout', 'node-b': 25},
        initial='node-a',
        state='on',
        expect_target='node-b',
    )

    # 3. Кабель вынули (переход с двойного маршрута на Wi-Fi, node-a недоступен)
    def setup_cable(svc, session, ctrl, clock):
        session._next = clock.monotonic() + 20.0

    run_case(
        'Кабель вынули (переход на Wi-Fi)',
        setup=setup_cable,
        event_fn=lambda svc, session, route: service_wake.on_platform_event(svc, 'network', source='address', online=True),
        route_before=('10.0.0.2', '192.168.1.5'),
        route_after=('192.168.1.5',),
        health_after={'node-a': 'timeout', 'node-b': 25},
        initial='node-a',
        state='on',
        expect_target='node-b',
    )

    # 4. Сеть пропала на минуту (проходим реальные 60 с неудачных rescan, затем сеть возвращается)
    def setup_outage(svc, session, ctrl, clock):
        saved_health = dict(ctrl.health)
        ctrl.health['node-a'] = 'timeout'
        ctrl.health['node-b'] = 'timeout'
        session._scans = 0
        session._next = clock.monotonic()
        session._step(True)
        for _ in range(60):
            clock.advance(1.0)
            session._step(True)
        ctrl.health.update(saved_health)
        svc.connection._later = clock.monotonic() + 60.0
        svc._auto._again = clock.monotonic() + 60.0
        svc._auto._vain = SimpleNamespace(place='192.168.1.5', new=None, ask=clock.monotonic() + 10.0,
                                          probe=clock.monotonic() + 120.0, probes=1)

    run_case(
        'Сеть пропала на минуту',
        setup=setup_outage,
        event_fn=lambda svc, session, route: service_wake.on_platform_event(
            svc, 'network', status='satisfied', source='system', online=True,
        ),
        expect_target='node-a',
    )

    # 5. Адрес компьютера сменился (DHCP, старый сервер недоступен)
    def setup_ip(svc, session, ctrl, clock):
        session._next = clock.monotonic() + 20.0

    run_case(
        'Адрес компьютера сменился',
        setup=setup_ip,
        event_fn=lambda svc, session, route: service_wake.on_platform_event(svc, 'network', source='address', online=True),
        route_before=('192.168.1.5',),
        route_after=('10.20.0.8',),
        health_after={'node-a': 'timeout', 'node-b': 22},
        initial='node-a',
        state='on',
        expect_target='node-b',
    )

    # 6. Страница входа гостиницы (вход завершён, тот же IP)
    def setup_portal(svc, session, ctrl, clock):
        session._scans = 5
        session._next = clock.monotonic() + 60.0
        svc.connection._later = clock.monotonic() + 60.0
        svc._auto._again = clock.monotonic() + 60.0
        svc._auto._vain = SimpleNamespace(place='192.168.1.5', new=None, ask=clock.monotonic() + 10.0,
                                          probe=clock.monotonic() + 120.0, probes=1)

    run_case(
        'Страница входа гостиницы (вход завершён)',
        setup=setup_portal,
        event_fn=lambda svc, session, route: service_wake.on_platform_event(
            svc, 'network', status='internet_access', source='system', online=True,
        ),
        expect_target='node-a',
    )

    return rows


class UnblockServiceWakeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.clock = FakeClock()
        self.enterContext(mock.patch.object(time, 'monotonic', self.clock.monotonic))
        self.enterContext(mock.patch.object(time, 'time', self.clock.time))
        self.a = make_node('node-a', server='203.0.113.1', key='pw-a')
        self.b = make_node('node-b', server='203.0.113.2', key='pw-b')

    def test_six_scenarios_measurements(self):
        rows = measure_scenarios()
        self.assertEqual(len(rows), 6)
        by_label = {label: (before_s, after_s) for label, before_s, after_s in rows}
        self.assertEqual(by_label['Крышку открыли (сон < 15 с)'], (60.0, 0.0))
        self.assertEqual(by_label['Wi-Fi сменился (тот же IP)'], (22.0, 0.0))
        self.assertEqual(by_label['Кабель вынули (переход на Wi-Fi)'], (2.0, 0.0))
        self.assertEqual(by_label['Сеть пропала на минуту'], (15.0, 0.0))
        self.assertEqual(by_label['Адрес компьютера сменился'], (2.0, 0.0))
        self.assertEqual(by_label['Страница входа гостиницы (вход завершён)'], (60.0, 0.0))

    def test_lid_opened_wake_measurement(self):
        session, core, ctrl = make_session(
            self.tmp.name, [self.a, self.b], {'node-a': 30, 'node-b': 25},
            clock=self.clock, initial='REJECT', state='no_node',
        )
        svc = _make_fake_service(self.tmp.name, self.clock, session=session)
        session._last_good = 'node-a'
        session._scans = 5
        session._next = self.clock.monotonic() + 60.0
        svc._auto._again = self.clock.monotonic() + 60.0
        svc.connection._later = self.clock.monotonic() + 60.0
        svc.connection._retry = self.clock.monotonic() + 5.0
        svc.connection._ask_again = self.clock.monotonic() + 30.0

        self.assertTrue(service_wake.on_platform_event(svc, 'wake', source='system', slept_s=6.0))
        self.assertEqual(svc.connection._later, 0.0)
        self.assertEqual(svc.connection._retry, 0.0)
        self.assertEqual(svc.connection._ask_again, 0.0)
        self.assertEqual(svc._auto._again, self.clock.monotonic())
        session._step(True)
        self.assertEqual(ctrl.delay_calls, ['node-a'])
        self.assertEqual(ctrl.current('Open'), 'node-a')

    def test_wifi_switched_same_ip_measurement(self):
        session, core, ctrl = make_session(
            self.tmp.name, [self.a, self.b], {'node-a': 'timeout', 'node-b': 20},
            clock=self.clock, initial='node-a', state='on',
        )
        svc = _make_fake_service(self.tmp.name, self.clock, routes=('192.168.1.2',), session=session)
        session._next = self.clock.monotonic() + 20.0
        svc.connection._later = self.clock.monotonic() + 60.0

        self.assertTrue(service_wake.on_platform_event(svc, 'network', source='path', online=True))
        session._step(True)
        self.assertEqual(ctrl.delay_calls, ['node-a', 'node-b'])
        self.assertEqual(ctrl.current('Open'), 'node-b')

    def test_cable_unplugged_measurement(self):
        session, core, ctrl = make_session(
            self.tmp.name, [self.a, self.b], {'node-a': 30, 'node-b': 40},
            clock=self.clock, initial='node-a', state='on',
        )
        session.kill_switch = True
        svc = _make_fake_service(self.tmp.name, self.clock, routes=('10.0.0.2', '192.168.1.5'), session=session)

        # Unplug Ethernet -> lose all routes briefly; protection stays closed.
        self.assertTrue(service_wake.on_platform_event(svc, 'network', source='address', online=False))
        session._step(False)
        self.assertEqual(session._state, 'offline')
        self.assertTrue(session.serving())

        # Wi-Fi comes up -> immediate check current server first.
        session._scans = 4
        session._next = self.clock.monotonic() + 40.0
        self.assertTrue(service_wake.on_platform_event(svc, 'network', source='address', online=True))
        session._step(True)
        self.assertEqual(ctrl.delay_calls, ['node-a'])
        self.assertEqual(ctrl.current('Open'), 'node-a')

    def test_minute_outage_measurement(self):
        session, core, ctrl = make_session(
            self.tmp.name, [self.a, self.b], {'node-a': 25, 'node-b': 30},
            clock=self.clock, initial='REJECT', state='no_node',
        )
        svc = _make_fake_service(self.tmp.name, self.clock, session=session)
        session._last_good = 'node-a'
        session._scans = 5
        session._next = self.clock.monotonic() + 60.0
        svc.connection._later = self.clock.monotonic() + 60.0
        svc._auto._again = self.clock.monotonic() + 60.0
        svc._auto._vain = SimpleNamespace(
            place='192.168.1.5', new=None, ask=self.clock.monotonic() + 10.0,
            probe=self.clock.monotonic() + 120.0, probes=2,
        )

        self.assertTrue(service_wake.on_platform_event(svc, 'network', status='satisfied', online=True))
        self.assertEqual(svc._auto._vain.probes, 0)
        self.assertEqual(svc._auto._vain.probe, self.clock.monotonic())
        self.assertEqual(svc._auto._again, self.clock.monotonic())
        self.assertEqual(svc.connection._later, 0.0)
        session._step(True)
        self.assertEqual(ctrl.delay_calls, ['node-a'])
        self.assertEqual(ctrl.current('Open'), 'node-a')

    def test_ip_address_changed_measurement(self):
        session, core, ctrl = make_session(
            self.tmp.name, [self.a, self.b], {'node-a': 'timeout', 'node-b': 18},
            clock=self.clock, initial='node-a', state='on',
        )
        svc = _make_fake_service(self.tmp.name, self.clock, routes=('192.168.1.5',), session=session)
        svc._auto._vain = SimpleNamespace(
            place='192.168.1.5', new=None, ask=self.clock.monotonic() + 10.0,
            probe=self.clock.monotonic() + 120.0, probes=1,
        )
        with mock.patch('proxy_workbench.base.local_network.route_addresses', return_value=('10.20.0.8',)):
            self.assertTrue(service_wake.on_platform_event(svc, 'network', source='address', online=True))
        self.assertEqual(svc._network, (self.clock.monotonic(), '10.20.0.8'))
        self.assertEqual(svc._auto._vain.new, ('10.20.0.8', self.clock.monotonic()))
        session._step(True)
        self.assertEqual(ctrl.delay_calls, ['node-a', 'node-b'])
        self.assertEqual(ctrl.current('Open'), 'node-b')

    def test_hotel_captive_portal_measurement(self):
        session, core, ctrl = make_session(
            self.tmp.name, [self.a, self.b], {'node-a': 30, 'node-b': 25},
            clock=self.clock, initial='node-a', state='on',
        )
        session.kill_switch = True
        svc = _make_fake_service(self.tmp.name, self.clock, routes=('192.168.1.5',), session=session)
        svc.strange._running = True
        svc.strange._due = self.clock.monotonic() + 30.0
        svc.strange._after = self.clock.monotonic() + 10.0
        svc.strange._tries = 2

        # Entering captive portal must NOT drop kill switch or protection.
        self.assertTrue(service_wake.on_platform_event(svc, 'network', status='captive_portal', source='system'))
        self.assertEqual(svc.strange._due, 0.0)
        self.assertEqual(session._signal, 'network')
        self.assertTrue(session.serving())
        ctrl.health['node-a'] = 'timeout'
        ctrl.health['node-b'] = 'timeout'
        session._step(True)
        self.assertEqual(ctrl.current('Open'), 'REJECT')
        self.assertEqual(session._state, 'no_node')
        self.assertTrue(session.serving())

        # Sign-in completes on the same IP: pauses reset and current/last_good is checked immediately.
        ctrl.delay_calls.clear()
        ctrl.health['node-a'] = 30
        session._scans = 5
        session._next = self.clock.monotonic() + 60.0
        svc.connection._later = self.clock.monotonic() + 60.0
        svc._auto._again = self.clock.monotonic() + 60.0
        svc._auto._vain = SimpleNamespace(
            place='192.168.1.5', new=None, ask=self.clock.monotonic() + 10.0,
            probe=self.clock.monotonic() + 120.0, probes=1,
        )
        for status in ('satisfied', 'internet_access'):
            self.assertTrue(service_wake.on_platform_event(svc, 'network', status=status, source='system', online=True))
            self.assertEqual(svc.connection._later, 0.0)
            self.assertEqual(svc._auto._again, self.clock.monotonic())
            self.assertEqual(svc._auto._vain.ask, self.clock.monotonic())
            self.assertEqual(svc.strange._after, 0.0)
            self.assertEqual(svc.strange._tries, 0)
        session._step(True)
        self.assertEqual(ctrl.delay_calls, ['node-a'])
        self.assertEqual(ctrl.current('Open'), 'node-a')

    def test_macos_windows_linux_events_reach_unblock(self):
        for plat in ('darwin', 'win32', 'linux'):
            with self.subTest(platform=plat):
                layout = SimpleNamespace(data=Path(self.tmp.name), portable=False)
                route = self.enterContext(mock.patch.object(desktop, 'network_fingerprint', return_value=('192.0.2.9',)))
                host = desktop.DesktopHost(layout, platform=plat, tray=False)
                host.tick_after_wake = mock.Mock(return_value={})
                host.status = mock.Mock(return_value={'ok': True})
                with mock.patch.object(desktop_wake.PlatformObserver, 'start'):
                    host.start_platform()
                svc = _make_fake_service(self.tmp.name, self.clock, routes=('192.0.2.9',))
                host.app = SimpleNamespace(_unblock=SimpleNamespace(closed=False, service=svc))

                with mock.patch.object(service_wake, 'on_desktop_event', wraps=service_wake.on_desktop_event) as hook:
                    # Initial baseline system report must be ignored (no alarm on startup).
                    if plat == 'darwin':
                        host.tray_event('network', {'status': 'satisfied'})
                    else:
                        host.observer._platform_event('network', {'status': 'satisfied'})
                    self.assertEqual(hook.call_count, 0)

                    # Sleep must NEVER weaken or stop unblock.
                    if plat == 'darwin':
                        host.tray_event('sleep', {})
                    else:
                        host.observer._platform_event('sleep', {})
                    self.assertEqual(hook.call_count, 0)

                    # Wake reaches unblock.
                    if plat == 'darwin':
                        host.tray_event('wake', {'slept_s': 4.0})
                    else:
                        host.observer._platform_event('wake', {'slept_s': 4.0})
                    self.assertEqual(hook.call_args.args[1], 'wake')

                    # Captive portal reaches unblock.
                    if plat == 'darwin':
                        host.tray_event('network', {'status': 'requires_connection'})
                    else:
                        host.observer._platform_event('network', {'status': 'captive_portal'})
                    self.assertEqual(hook.call_args.args[1], 'network')

                    # Sign-in cleared reaches unblock.
                    cleared = 'internet_access' if plat == 'win32' else 'satisfied'
                    if plat == 'darwin':
                        host.tray_event('network', {'status': cleared})
                    else:
                        host.observer._platform_event('network', {'status': cleared})
                    self.assertEqual(hook.call_args.args[1], 'network')
                    self.assertEqual(hook.call_args.kwargs['status'], cleared)

                    # Same-IP path change reaches unblock.
                    if plat == 'darwin':
                        host.tray_event('path', {})
                    else:
                        host.observer._platform_event('path', {})
                    self.assertEqual(hook.call_args.kwargs['source'], 'path')

                    # Address change reaches unblock.
                    route.return_value = ('198.51.100.4',)
                    host.observer._poll()
                    self.assertEqual(hook.call_args.kwargs['source'], 'address')

    def test_exits_and_come_back_and_strange_wake_immediately(self):
        svc = _make_fake_service(self.tmp.name, self.clock)
        # 1) Exits._again, _soon, _mute reset on moved().
        svc.exits._again = self.clock.monotonic() + 20.0
        svc.exits._soon = self.clock.monotonic() + 60.0
        svc.exits._mute = ('192.168.1.5', self.clock.monotonic())
        svc.exits.moved()
        self.assertEqual(svc.exits._again, 0.0)
        self.assertEqual(svc.exits._soon, 0.0)
        self.assertIsNone(svc.exits._mute)

        # 2) Service._come_back style wait wakes immediately on nudge().
        woke = []

        async def waiter():
            woke.append(await service_wake.wait(svc, 300.0))

        loop = asyncio.new_event_loop()
        ready = threading.Event()

        def runner():
            asyncio.set_event_loop(loop)
            task = loop.create_task(waiter())
            loop.call_soon(ready.set)
            loop.run_until_complete(task)
            loop.close()

        thread = threading.Thread(target=runner, daemon=True)
        thread.start()
        self.assertTrue(ready.wait(2.0))
        # Ensure waiter is registered before nudging.
        deadline = time.perf_counter() + 2.0
        while not getattr(svc, '_wake_waiters', None) and time.perf_counter() < deadline:
            time.sleep(0.005)
        service_wake.nudge(svc)
        thread.join(timeout=2.0)
        self.assertFalse(thread.is_alive())
        self.assertEqual(woke, [True])

        # 3) Strange pauses reset while strange_off is never cleared.
        svc.strange._running = True
        svc.strange._due = self.clock.monotonic() + 30.0
        svc.strange._after = self.clock.monotonic() + 10.0
        svc.strange._tries = 2
        svc.strange._name = '192.168.1.5'
        svc.private.set(strange_off='cafe-sign')
        service_wake.reset_pauses(svc, reason='network')
        self.assertEqual(svc.strange._due, 0.0)
        self.assertEqual(svc.strange._after, 0.0)
        self.assertEqual(svc.strange._tries, 0)
        self.assertIsNone(svc.strange._name)
        self.assertEqual(svc.private.get('strange_off'), 'cafe-sign')

        # 4) Session event fallback resets service pauses without DesktopHost.
        svc.connection._later = self.clock.monotonic() + 60.0
        svc._auto._again = self.clock.monotonic() + 60.0
        svc._session_event({'event': 'woke', 'name': None})
        self.assertEqual(svc.connection._later, 0.0)
        self.assertEqual(svc._auto._again, self.clock.monotonic())

    def test_no_polling_intervals_shortened(self):
        self.assertEqual(desktop_wake.PLATFORM_POLL_S, 5.0)
        self.assertEqual(runtime.Timing().tick, 1.0)
        self.assertEqual(runtime.Timing().probe, 20.0)
        self.assertEqual(runtime.Timing().rescan, (5, 10, 20, 40, 60))
        self.assertEqual(runtime.Timing().restart, (0.5, 1, 2, 4, 8, 15, 30))
        self.assertEqual(service_connection.AGAIN, 60.0)
        self.assertEqual(service_auto.PAUSE, (60.0, 180.0, 600.0, 600.0, 900.0, 1800.0))
        self.assertEqual(service_auto.SIGNED_IN, 10.0)
        self.assertEqual(service_auto.SHUTDOWN_RETRY, (120.0, 300.0, 600.0, 900.0))
        self.assertEqual(service_strange.LOOK, 3.0)
        self.assertEqual(service_strange.AGAIN, 30.0)
        self.assertEqual(linux_events._RETRY_S, 5.0)
        self.assertEqual(windows_events._HINT_INTERVAL_S, 5.0)


if __name__ == '__main__':
    unittest.main()

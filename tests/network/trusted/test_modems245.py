"""Opt-in recovery of a reviewed USB port. Synthetic devices and loopback TLS only."""
import asyncio
from http.client import HTTPException
import json
import signal
import socket
import subprocess
import sys
import threading
import unittest
from unittest.mock import Mock, patch

from proxy_workbench import __main__
from proxy_workbench.network.trusted import modems_port as port
from proxy_workbench.vpn.exits import VpnError
from tests.network.trusted import test_modems236 as group


class Recovery(unittest.TestCase):
    def setUp(self):
        self.case = case = group.Group()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.specs['1']['resume_seconds'] = 3

    def event(self, state, number):
        event = self.case.events.get(timeout=6)
        self.case.private(event)
        self.assertEqual((event['state'], event['selected'], event['port']), (state, 1, number))
        return event

    def trigger(self, first):
        with self.assertRaises((OSError, HTTPException)):
            self.case.fetch(self.case.session(*first))
        return self.event('paused', first[0])

    def finish(self, second):
        c = self.case
        c.devices[2]['Apn'] = 'changed.invalid'
        with self.assertRaises((OSError, HTTPException)):
            c.fetch(c.session(*second))
        c.stopped(2, 'mobile_path_mismatch', second[0])
        self.assertEqual(c.events.get(timeout=4), 3)

    def test_window_only_per_reviewed_slot_and_within_lifetime(self):
        c = self.case
        with patch.object(port, '_route', side_effect=AssertionError):
            for value in (0, -1, True, 1.0, '2', None, 16):
                c.specs['1']['resume_seconds'] = value
                self.assertEqual(c.rejected(c.data), 'invalid_mobile_service')
            self.assertEqual(c.rejected(dict(c.data, resume_seconds=2)), 'invalid_mobile_service')
            args = group.fixture.arguments(1) + ['--require-review']
            data = dict(c.service, review=c.specs['1']['review'], resume_seconds=2)
            self.assertEqual(c.rejected(data, args), 'invalid_mobile_service')

    def test_same_activation_rebinds_without_retargeting_or_replenishing(self):
        c = self.case
        c.specs['1']['max_bytes'] = 16384
        first, second = c.run_group()
        left = c.session(*first)
        c.fetch(left)
        original = c.active.pop(0)
        c.primary = c.active[0]
        paused = self.trigger(first)
        self.assertEqual((paused['reason'], paused['resume_seconds']), ('mobile_path_mismatch', 3))
        self.assertGreater(paused['used_bytes'], 0)
        self.assertFalse(left.sock.recv(1))
        with socket.create_connection((group.LOCAL, first[0]), timeout=1) as refused:
            self.assertFalse(refused.recv(1))
        c.fetch(c.session(*second))
        self.assertEqual([iface for iface, _ in c.dials], ['wwan1', 'wwan2'])
        port._bound.reset_mock()
        c.active.append(original)
        resumed = self.event('resumed', first[0])
        self.assertEqual(resumed['used_bytes'], paused['used_bytes'])
        port._bound.assert_called_once()
        self.assertEqual(port._bound.call_args.args[0].interface, 'wwan1')
        with self.assertRaisesRegex(OSError, '407'):
            c.fetch(c.session(first[0], second[1]))
        c.fetch(c.session(*first))
        self.assertEqual(c.dials[-1][0], 'wwan1')
        # Close each completed tunnel before the next connection. The test
        # must hit the byte ceiling, not the four-client admission limit.
        for _ in range(24):
            try:
                client = c.session(*first)
                try:
                    c.fetch(client)
                finally:
                    client.close()
            except (OSError, HTTPException):
                break
        self.assertEqual(c.stopped(1, 'traffic_limit', first[0]), 16384)
        c.fetch(c.session(*second))
        self.finish(second)

    def test_replacement_device_cannot_reuse_review(self):
        c = self.case
        c.specs['1']['resume_seconds'] = 2
        first, second = c.run_group()
        c.devices[1].update(DeviceId='3' * 40, DeviceIdentifier='3' * 40)
        self.assertEqual(self.trigger(first)['reason'], 'mobile_path_mismatch')
        port._bound.reset_mock()
        self.assertEqual(c.stopped(1, 'mobile_resume_timeout', first[0]), 0)
        port._bound.assert_not_called()
        self.assertFalse(c.dials)
        self.finish(second)

    def test_late_success_cannot_reopen_expired_window(self):
        c = self.case
        c.specs['1']['resume_seconds'] = 2
        first, second = c.run_group()
        c.devices[1]['Ip4Connectivity'] = 1
        self.trigger(first)
        c.devices[1]['Ip4Connectivity'] = 4
        started, release = threading.Event(), threading.Event()
        original = port._route

        def delayed(slot, address, previous=None):
            route = original(slot, address, previous)
            if slot == 1:
                started.set()
                release.wait(5)
            return route

        with patch.object(port, '_route', delayed):
            try:
                self.assertTrue(started.wait(3))
                c.fetch(c.session(*second))
                c.stopped(1, 'mobile_resume_timeout', first[0])
            finally:
                release.set()
        self.finish(second)

    def test_binding_failure_never_resumes(self):
        c = self.case
        first, second = c.run_group()
        c.devices[1]['Ip4Connectivity'] = 1
        self.assertEqual(self.trigger(first)['reason'], 'network_ambiguous')
        port._bound.side_effect = VpnError('mobile_bind_unavailable')
        c.devices[1]['Ip4Connectivity'] = 4
        c.stopped(1, 'mobile_bind_unavailable', first[0])
        self.assertFalse(c.dials)
        self.finish(second)

    def test_pause_cannot_extend_original_lifetime(self):
        c = self.case
        c.specs['1'].update(seconds=2, resume_seconds=2)
        first, second = c.run_group()
        c.devices[1]['Apn'] = 'different.invalid'
        self.trigger(first)
        c.stopped(1, 'expired', first[0])
        self.finish(second)

    def test_early_timeout_waits_for_nearest_deadline_without_resuming(self):
        class Timeout:
            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc, tb):
                return False

        cases = [
            ('equal_both', (102.0, 202.0), (102.0, 202.0), (102.0, 202.0),
             port.TrafficLimit, 0.01, False, False),
            ('monotonic_equal_wall_pause_first', (102.0, 202.0), (102.0, 201.995), (101.995, 201.995),
             VpnError, 0.005, False, False),
            ('wall_equal_monotonic_pause_first', (103.0, 202.0), (101.995, 202.0), (101.995, 201.995),
             VpnError, 0.005, False, False),
            ('wall_expires_before_monotonic', (103.0, 202.0), (102.5, 202.0), (102.0, 202.0),
             port.TrafficLimit, 0.01, False, False),
            ('monotonic_expires_before_wall', (102.0, 203.0), (102.0, 202.5), (102.0, 202.0),
             port.TrafficLimit, 0.01, False, False),
            ('stop_during_wait', (102.0, 202.0), (102.0, 202.0), (101.99, 201.99),
             port.TrafficLimit, 0.01, True, False),
            ('budget_during_wait', (102.0, 202.0), (102.0, 202.0), (101.99, 201.99),
             port.TrafficLimit, 0.01, False, True),
            ('pause_strictly_shorter_both', (103.0, 203.0), (102.0, 202.0), (101.99, 201.99),
             VpnError, None, False, False),
        ]

        for name, lifetime, window, after, expected, expected_wait, stop_now, exhaust in cases:
            with self.subTest(name=name):
                spec = dict(token='a' * 43, port=0, seconds=2, max_bytes=16, resume_seconds=2)
                p = port._Port(1, 'example.test', '198.51.100.1', spec)
                p.route = object()
                p.budget = Mock(exhausted=False)
                p.budget.snapshot.return_value = {'used_bytes': 0}
                p.deadline, p.wall = lifetime
                p.pause_deadline, p.pause_wall = window
                p.pause_reason = 'mobile_path_mismatch'
                p.paused.set()
                now = [101.99, 201.99]
                waits = []
                events = []

                async def fake_sleep(_):
                    raise TimeoutError

                async def fake_wait_for(awaitable, timeout):
                    awaitable.close()
                    waits.append(timeout)
                    now[0], now[1] = after
                    if stop_now:
                        p.stop.set()
                        return True
                    if exhaust:
                        p.budget.exhausted = True
                    raise TimeoutError

                with (patch.object(port.time, 'monotonic', side_effect=lambda: now[0]),
                      patch.object(port.time, 'time', side_effect=lambda: now[1]),
                      patch.object(port.asyncio, 'timeout', return_value=Timeout()),
                      patch.object(port.asyncio, 'sleep', fake_sleep),
                      patch.object(port.asyncio, 'wait_for', fake_wait_for),
                      patch.object(port, '_route', side_effect=AssertionError),
                      patch.object(port, '_bound', side_effect=AssertionError)):
                    with self.assertRaises(expected) as caught:
                        asyncio.run(p.recover(lambda **event: events.append(event)))
                if expected is VpnError:
                    self.assertEqual(caught.exception.code, 'mobile_resume_timeout')
                if expected_wait is None:
                    self.assertEqual(waits, [])
                else:
                    self.assertEqual(len(waits), 1)
                    self.assertAlmostEqual(waits[0], expected_wait, places=6)
                self.assertTrue(p.paused.is_set())
                self.assertEqual([event['state'] for event in events], ['paused'])

    @unittest.skipIf(sys.platform == 'win32', 'POSIX signals')
    def test_signal_while_paused_stops_both_ports(self):
        with subprocess.Popen([sys.executable, '-B', '-m', 'tests.network.trusted.test_modems245'],
                              text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE) as proc:
            try:
                with proc.stdin:
                    json.dump(self.case.data, proc.stdin)
                ready = json.loads(proc.stdout.readline())
                self.assertEqual(ready['slots'][0]['resume_seconds'], 3)
                self.assertNotIn('resume_seconds', ready['slots'][1])
                self.assertEqual(json.loads(proc.stdout.readline())['state'], 'paused')
                proc.send_signal(signal.SIGTERM)
                self.assertEqual(proc.wait(timeout=5), 143)
                events = [json.loads(line) for line in proc.stdout]
                self.assertEqual(sorted(e['selected'] for e in events), [1, 2])
                for event in events:
                    self.case.private(event)
                    self.assertEqual((event['state'], event['reason']), ('stopped', 'signal'))
            finally:
                if proc.poll() is None:
                    proc.kill()


if __name__ == '__main__':
    case = group.fixture.Modems()
    route = port._route

    def unplug(slot, address, previous=None):
        if slot == 1 and previous:
            raise VpnError('mobile_path_mismatch')
        return route(slot, address, previous)

    try:
        case.setUp()
        with (patch.object(port, '_bound', side_effect=lambda route: socket.socket()),
              patch.object(port, '_route', unplug)):
            raise SystemExit(__main__.main(['trusted-networks', *group.START]))
    finally:
        case.doCleanups()

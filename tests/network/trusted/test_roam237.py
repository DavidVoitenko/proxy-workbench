"""Synthetic NetworkManager events, Desktop actions and metered loopback traffic only."""
from concurrent.futures import ThreadPoolExecutor
import socket
import threading
import time
import unittest
from unittest.mock import patch

from proxy_workbench.network.trusted import networks as tn
from tests.project import test_trust_routes175 as routes
from tests.network.test_network_trust_panel162 import snapshot
from tests.desktop.test_trust_resume185 import DesktopSignals
from tests.project import test_trust_selection169 as selection
from tests.project.test_trust_selection169 import OFFICE


class DelayedGrant(DesktopSignals):
    def test_manual_switch_during_grant_check_restarts_wifi_verification(self):
        view = selection.PortSelection.trust(self, OFFICE)
        limited = selection.PortSelection.choose(self, view, [0, 1])
        selection.PortSelection.choose(self, limited, [0, 1], resume=True)
        limit = self.desk.listener.gateway.network_limit
        pending, release = threading.Event(), threading.Event()
        allowed = limit.allowed

        def slow():
            result = allowed()
            if result and not pending.is_set():
                pending.set()
                release.wait(5)
            return result

        with patch.object(limit, 'allowed', side_effect=slow):
            try:
                self.signal('wake')
                self.assertTrue(pending.wait(4))
                self.assertTrue(self.observe()['paused'])
                self.assertFalse(allowed())
                with socket.create_connection(('127.0.0.1', self.desk.listener.port), timeout=2) as client:
                    self.assert_closed(client)
            finally:
                release.set()
            self.wait_for(lambda: not limit.paused)
        self.assertEqual(self.action('status')['port']['rule'], 0)
        self.transfer()


class WifiRecovery(DesktopSignals):
    def setUp(self):
        super().setUp()
        self.approved = self.limit()['port']
        self.listener = self.desk.listener
        self.restriction = self.listener.gateway.network_limit

    def rejected(self):
        self.assertTrue(self.restriction.paused)
        self.assertFalse(self.restriction.allowed())
        with socket.create_connection(('127.0.0.1', self.listener.port), timeout=2) as client:
            self.assert_closed(client)

    def test_changed_access_point_closes_both_ends_before_slow_delivery_shutdown(self):
        closing, release = threading.Event(), threading.Event()
        close = self.panel.preview.close

        def slow(**kwargs):
            closing.set()
            release.wait(6)
            close(**kwargs)

        with socket.create_connection(('127.0.0.1', self.listener.port), timeout=3) as client:
            client.sendall(b'GET http://service.invalid/marker HTTP/1.1\r\nHost: service.invalid\r\n\r\n')
            with self.upstream.accept()[0] as upstream:
                upstream.settimeout(2)
                with upstream.makefile('rb') as request:
                    self.assertIn(b'/marker ', request.readline())
                    while (header := request.readline()) != b'\r\n':
                        self.assertTrue(header)
                    with patch.object(self.panel.preview, 'close', side_effect=slow):
                        try:
                            self.link = dict(anchors=OFFICE['anchors'])
                            self.panel.refresh.set()
                            self.assertTrue(closing.wait(3))
                            self.assert_closed(client)
                            self.assertEqual(request.read(), b'')
                            self.rejected()
                        finally:
                            release.set()
        self.assertEqual(self.action('status')['reason'], 'name_only_match')
        self.rejected()

    def test_owner_reads_after_a_portal_cannot_skip_the_wait_or_reuse_a_timestamp(self):
        used = sum(self.transfer())
        self.assertTrue(self.observe(captive='yes')['paused'])
        captured = time.time()
        with patch.object(tn, 'current_network', side_effect=lambda seq, with_path:
                          (snapshot(seq, captured), None)):
            self.observe()
            self.rejected()
            # A cached positive result with a new sequence must not clear
            # the hold even after the first independent poll is due.
            time.sleep(1.05)
            self.observe()
            self.rejected()
        self.wait_for(lambda: not self.restriction.paused)
        self.assertIs(self.listener, self.desk.listener)
        self.assertLess(self.restriction.remaining(), self.approved['remaining'])
        self.assertEqual(self.listener.info()['device_budget']['remaining_bytes'], 8192 - used)
        self.transfer()

    def interrupt_read(self, action):
        started, release = threading.Event(), threading.Event()
        reads = []

        def current(seq, with_path):
            reads.append(seq)
            if len(reads) == 2:
                started.set()
                release.wait(6)
            return snapshot(seq, time.time()), None

        with patch.object(tn, 'current_network', side_effect=current), ThreadPoolExecutor(1) as pool:
            self.signal('sleep')
            self.signal('wake')
            try:
                self.assertTrue(started.wait(4))
                request = pool.submit(self.action, action, confirm=True, revocation=self.approved['revocation'])
                self.wait_for(lambda: not self.restriction.auto)
                self.rejected()
            finally:
                release.set()
            port = request.result(timeout=3)['port']
        self.assertIsNone(self.restriction.recheck_at)
        self.assertIsNone(self.restriction.route_sample)
        self.assertFalse(port['auto'])
        self.rejected()
        return port

    def test_pause_during_slow_reread_requires_new_evidence_after_continue(self):
        self.assertTrue(self.interrupt_read('suspend-port')['suspended'])
        view = self.action('status')
        self.action('continue-port', confirm=True, revision=view['revision'])
        self.rejected()
        self.wait_for(lambda: not self.restriction.paused)
        self.transfer()

    def test_withdraw_during_slow_reread_cancels_the_attempt_permanently(self):
        self.assertEqual(self.interrupt_read('revoke-port')['remaining'], 0)
        self.signal('wake')
        for _ in range(3):
            self.assertFalse(self.observe()['auto'])
        self.rejected()

    def test_forgetting_a_rule_during_verification_discards_the_candidate(self):
        seq = self.panel.seen
        self.signal('wake')
        self.wait_for(lambda: self.panel.seen > seq)
        view = self.action('status')
        self.action('forget', index=0, confirm=True, revision=view['revision'])
        self.assertIsNone(self.restriction.recheck_at)
        self.assertIsNone(self.restriction.route_sample)
        self.assertFalse(self.observe()['auto'])
        self.rejected()


@unittest.skipIf(getattr(DesktopSignals, '__unittest_skip__', False), 'requires private grant storage')
class WifiExitRecovery(unittest.TestCase):
    def test_only_last_of_several_wifi_candidates_can_take_the_meter(self):
        case = routes.NetworkExits()
        self.addCleanup(lambda: self.assertTrue(case.doCleanups()))
        case.setUp()
        case.action('route-port', **case.body)
        panel = case.server.app._network_trust
        limit = case.listener.gateway.network_limit
        initial = case.listener.info()['device_budget']['remaining_bytes']

        def change(link):
            with panel.lock:
                seq = panel.seen
                case.link = link
                panel.refresh.set()
            case.wait_for(lambda: panel.seen > seq)
            self.assertTrue(case.action('status')['port']['paused'])
            self.assertFalse(limit.allowed())
            self.assertIs(case.listener, case.desk.listener)

        for link in ({}, OFFICE, dict(online=False), {}, dict(captive='yes'), OFFICE):
            change(link)
        final = {}
        readings = []

        def current(seq, with_path):
            link = case.link
            if link is final:
                readings.append(time.monotonic())
            return snapshot(seq, time.time(), **link), None

        with patch.object(tn, 'current_network', side_effect=current):
            change(final)
            case.wait_for(lambda: len(readings) >= 2)
            self.assertTrue(case.action('status')['port']['paused'])
            self.assertFalse(limit.allowed())
            self.assertIs(case.listener, case.desk.listener)
            self.assertEqual(len(case.store.sessions(state='settled')), 1)
            with socket.create_connection(('127.0.0.1', case.port), timeout=2) as client:
                case.assert_closed(client)
            case.wait_for(lambda: not limit.paused)
        self.assertEqual(len(readings), 3)
        self.assertTrue(all(b - a >= 1 for a, b in zip(readings, readings[1:])))
        self.assertEqual(case.desk.listener.port, case.port)
        self.assertEqual(case.desk.listener.access_id, case.ids[0])
        self.assertEqual(case.desk.listener.info()['device_budget']['remaining_bytes'], initial)
        self.assertEqual(len(case.store.sessions(state='settled')), 2)
        case.transfer()

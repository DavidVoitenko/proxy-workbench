"""Desktop watcher and metered loopback clients with synthetic NetworkManager readings."""
import socket
import unittest
from unittest.mock import patch

from proxy_workbench.network.trusted import networks as trusted_networks
from proxy_workbench.vpn import wake as vpn_wake
from tests.project import test_trust_routes175 as routes
from tests.desktop.test_trust_resume185 import DesktopSignals
from tests.project.test_trust_selection169 import OFFICE


class WakeVerification(DesktopSignals):
    def test_one_positive_read_after_wake_or_route_loss_is_not_enough(self):
        initial = self.limit()['port']
        listener = self.desk.listener
        limit = listener.gateway.network_limit
        used = sum(self.transfer())
        self.wait_for(lambda: not listener.gateway.tasks)

        def rejected():
            self.assertTrue(self.action('status')['port']['paused'])
            self.assertFalse(limit.allowed())
            with socket.create_connection(('127.0.0.1', initial['number']), timeout=2) as client:
                self.assert_closed(client)

        with self.panel.lock:
            seq = self.panel.seen
            self.signal('sleep')
            self.assertTrue(limit.paused)
            self.signal('wake')
        self.wait_for(lambda: self.panel.seen > seq)
        rejected()
        # A forced early reread and a status refresh cannot shorten the delay.
        self.assertTrue(self.observe()['paused'])
        rejected()
        with patch.object(trusted_networks, 'current_network', side_effect=OSError):
            self.assertTrue(self.action('observe-live', confirm=True)['failed'])
        with self.panel.lock:
            seq = self.panel.seen
            self.signal('network', dict(status='satisfied'))
            self.panel.refresh.set()
        self.wait_for(lambda: self.panel.seen > seq)
        rejected()
        self.wait_for(lambda: not limit.paused)
        self.assertGreaterEqual(self.panel.seen, seq + 2)
        self.assertIs(listener, self.desk.listener)
        self.assertEqual(listener.info()['device_budget']['remaining_bytes'], 8192 - used)
        self.assertLess(limit.remaining(), initial['remaining'])
        self.transfer()

    def test_withdrawal_between_readings_is_final(self):
        initial = self.limit()['port']
        listener = self.desk.listener
        seq = self.panel.seen
        self.signal('wake')
        self.wait_for(lambda: self.panel.seen > seq)
        self.assertFalse(listener.gateway.network_limit.allowed())
        self.action('revoke-port', confirm=True, revocation=initial['revocation'])
        self.signal('wake')
        for _ in range(2):
            port = self.observe()
            self.assertTrue(port['paused'])
            self.assertFalse(port['auto'])
            self.assertEqual(port['remaining'], 0)


@unittest.skipIf(getattr(DesktopSignals, '__unittest_skip__', False), 'requires private grant storage')
class WifiExits(unittest.TestCase):
    def test_wifi_flapping_closes_clients_without_moving_the_meter(self):
        case = routes.NetworkExits()
        self.addCleanup(lambda: self.assertTrue(case.doCleanups()))
        case.setUp()
        case.action('route-port', **case.body)
        panel = case.server.app._network_trust
        limit = case.listener.gateway.network_limit

        def poll(link):
            with panel.lock:
                seq = panel.seen
                case.link = link
                panel.refresh.set()
            case.wait_for(lambda: panel.seen > seq)
            port = case.action('status')['port']
            self.assertTrue(port['paused'])
            self.assertEqual(port['exit'], 2)
            self.assertIs(case.listener, case.desk.listener)
            self.assertFalse(limit.allowed())

        with socket.create_connection(('127.0.0.1', case.port), timeout=3) as client:
            client.sendall(b'GET http://service.invalid/marker HTTP/1.1\r\nHost: service.invalid\r\n\r\n')
            with case.second.accept()[0] as upstream:
                upstream.settimeout(3)
                with upstream.makefile('rb') as request:
                    self.assertIn(b'/marker ', request.readline())
                    while (header := request.readline()) != b'\r\n':
                        self.assertTrue(header)
                    poll({})
                    case.assert_closed(client)
                    self.assertEqual(request.read(), b'')
        case.wait_for(lambda: not case.listener.gateway.tasks)
        left = case.listener.info()['device_budget']['remaining_bytes']
        self.assertLess(left, 4096)
        for link in (OFFICE, {}, dict(captive='yes'), {}, OFFICE, {}):
            poll(link)
        self.assertEqual(len(case.store.sessions(state='settled')), 1)
        seq = panel.seen
        vpn_wake.interrupt(case.server.app, 'network', route_available=True)
        case.wait_for(lambda: panel.seen > seq)
        self.assertIs(case.listener, case.desk.listener)
        self.assertTrue(limit.paused)
        case.wait_for(lambda: not limit.paused)
        self.assertGreaterEqual(panel.seen, seq + 2)
        self.assertEqual(case.desk.listener.access_id, case.ids[0])
        self.assertEqual(case.desk.listener.port, case.port)
        self.assertEqual(case.desk.listener.info()['device_budget']['remaining_bytes'], left)
        case.transfer()

"""Simulated interface changes with all actual TCP listeners on 127.0.0.1."""
import asyncio
import json
from pathlib import Path
import socket
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.gateway import server as gateway, recovery as gateway_recovery
from proxy_workbench.vpn.wake import DeliveryGuard
from tests.support.offline_guard import offline_network
from tests.network.trusted.test_trusted_networks import Base, event
from tests.support.web_support import ServerFixture


class TrustTransitions(Base):
    def test_unrepresentable_observations_invalidate_previous_trust(self):
        for field, value, reason in [('name', '\ud800', 'invalid_name'),
                                     ('observed_at', 10**400, 'invalid_time')]:
            with self.subTest(field=field):
                tracker = self.tracker()
                tracker.observe(event(1, self.clock.wall))
                self.assertTrue(tracker.may_disable())
                record = event(2, self.clock.wall, medium='ethernet')
                record[field] = value
                result = tracker.observe(json.dumps(record))
                self.assertEqual((result.state, result.reason), ('hold', reason))
                self.assertFalse(tracker.may_disable())
                self.assertNoIdentifiers([tracker.status(), tracker.journal()])

    def test_sleep_rejects_deliveries_until_wake_and_excludes_queued_snapshot(self):
        tracker = self.tracker()
        tracker.note_sleep()
        queued = event(1, self.clock.wall)
        self.assertEqual(tracker.observe(queued).state, 'hold')
        self.assertFalse(tracker.may_disable())
        self.clock.advance(1)
        tracker.note_wake()
        self.assertEqual(tracker.observe(queued).reason, 'stale_event')
        tracker.observe(event(2, self.clock.wall))
        self.assertTrue(tracker.may_disable())

    def test_clock_gap_excludes_observations_before_detected_wake(self):
        tracker = self.tracker()
        self.clock.wall += 120
        self.assertEqual(tracker.observe(event(1, self.clock.wall - 5)).reason, 'stale_event')
        self.assertFalse(tracker.may_disable())


class LanTransition(unittest.TestCase):
    def test_preview_close_failure_cannot_keep_lan_open(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        host = '127.0.0.1'
        address = '192.168.11.7'
        addresses = self.enterContext(patch.object(gateway, 'local_interface_addresses', return_value={address}))
        listen = asyncio.start_server

        async def loopback(handler, interface, port, **options):
            self.assertIn(interface, (host, address))
            return await listen(handler, host, port, **options)

        self.enterContext(patch.object(gateway.asyncio, 'start_server', loopback))
        self.enterContext(patch.object(gateway_recovery, 'CHECK_INTERVAL', 0.1))
        gui = ServerFixture(home)
        self.addCleanup(gui.close)
        app = gui.app
        app.gateway_bind = dict(host=host, port=0)
        app.start_gateway()
        route = '/api/gateway/lan'
        confirmation = gui.client.post(route + '/preview', json={}).json()['confirmation']
        grant = dict(enabled=True, confirmation=confirmation)
        self.assertEqual(gui.client.post(route, json=grant).status_code, 200)
        lan = app.gateway
        self.assertTrue(lan.lan)
        self.assertNotIn(lan.token, json.dumps(lan.state()))
        # Emulate a remote peer only for the authentication decision.
        with patch.object(lan.gateway, 'local_client', return_value=False):
            with socket.create_connection((host, lan.port), timeout=3) as client:
                client.sendall(b'GET /status HTTP/1.1\r\nAuthorization: Basic \r\n\r\n')
                self.assertIn(b' 407 ', client.recv(1024))
            with socket.create_connection((host, lan.port), timeout=3) as client:
                client.sendall(b'\x05\x01\x02')
                self.assertEqual(client.recv(2), b'\x05\x02')
                client.sendall(b'\x01\x01u\x12partial')
                preview = SimpleNamespace(delivery=DeliveryGuard(),
                                          close=Mock(side_effect=OSError('private-fixture')))
                watcher = app._gateway_watch
                with patch.object(app, 'vpn_preview', preview, create=True), \
                        self.assertLogs('proxy_workbench.gui', level='ERROR') as logs:
                    addresses.return_value = {'10.0.0.8'}
                    self.assertTrue(watcher.wait(6), 'the interface change did not revoke LAN')
                    with app.mutex:
                        self.assertFalse(app.gateway.lan)
                try:
                    self.assertEqual(client.recv(1), b'')
                except ConnectionResetError:
                    pass  # The shutdown may abort an incomplete handshake.
                self.assertIn('vpn_interrupt_failed', str(logs.output))
                self.assertNotIn('private-fixture', str(logs.output))
                self.assertFalse(preview.delivery.permits_delivery())
                self.assertTrue(lan._closed)
                self.assertTrue(app.gateway_state()['lan_reset'])
                self.assertNotIn(lan.token, json.dumps(app.gateway_state()))
                self.assertEqual(gui.client.post(route, json=grant).status_code, 400)

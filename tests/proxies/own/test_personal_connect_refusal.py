"""A rejected CONNECT is not an HTTP reply from the requested service."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

import httpcore
from httpcore._backends.auto import AutoBackend
import httpx

from proxy_workbench.proxies.own import desk as personal, check as personal_check
from tests.support.offline_guard import offline_network


class PrivateConnectRefusal(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desk = personal.PersonalDesk(home, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)
        ticket = self.desk.handle('preview', dict(text='http://proxy.invalid:8123'))['ticket']
        row, = self.desk.handle('import', dict(ticket=ticket, storage='session'))['items']
        self.key = row['id']
        self.enterContext(patch.object(personal_check, 'resolve_address', return_value='192.0.2.1'))

    def check(self):
        self.desk.handle('check', dict(ids=[self.key], target='https://service.invalid/health'))
        self.desk.worker.join(5)
        view = self.desk.handle('list', {})
        self.assertFalse(view['running'])
        self.assertNotIn('private-marker', json.dumps(view))
        return view['progress'], view['items'][0]

    def test_refused_tunnel_does_not_report_a_target_outage_or_charge_a_proxy_failure(self):
        for status in (429, 503):
            with self.subTest(status=status):
                # Exercise the actual HTTPX CONNECT parser without opening a socket.
                stream = AsyncMock(spec=httpcore.AsyncNetworkStream)
                stream.get_extra_info.return_value = None
                stream.read.return_value = f'HTTP/1.1 {status} private-marker\r\n\r\n'.encode()
                with patch.object(AutoBackend, 'connect_tcp', return_value=stream) as dial:
                    progress, row = self.check()
                dial.assert_awaited_once()
                stream.start_tls.assert_not_awaited()
                self.assertNotIn('error', progress)
                self.assertEqual((progress['checked'], row['status']), (1, 'failed'))
                history = row['history']
                self.assertEqual(history['sites'][0]['status'], 'unknown')
                self.assertIsNone(history['https_connect'])
                self.assertIsNone(history['score'])
                self.assertEqual(history['failure_streak'], 0)
                site, = history['sites']
                self.assertTrue(site['has_lesson'])
                identity = dict(ids=[self.key], expected_accesses=[[row['storage'], row['revision']]],
                                profile_id=site['profile_id'], checked_at=site['checked_at'])
                report = self.desk.handle('attempt-report', identity)
                self.assertNotIn('private-marker', json.dumps(report))
                attempt, = report['lesson']['attempts']
                self.assertEqual(attempt['wire'], dict(connect=True, status=status, version='HTTP/1.1'))
                self.assertEqual((attempt['proxy_status'], attempt['handshake']['proxy_status']), (status, status))
                self.assertIsNone(attempt['status'])
                self.assertEqual(attempt['sent'], 'sendStopped')

    def test_target_cooldown_still_stops_the_check(self):
        for status in (429, 503):
            with self.subTest(status=status):
                client = httpx.AsyncClient(transport=httpx.MockTransport(
                    lambda request: httpx.Response(status, headers={'Retry-After': '60'})), trust_env=False)
                with patch.object(personal_check, 'private_client', return_value=client) as factory:
                    progress, _ = self.check()
                factory.assert_called_once()
                self.assertEqual((progress['error'], progress['checked']), ('target_unavailable', 0))

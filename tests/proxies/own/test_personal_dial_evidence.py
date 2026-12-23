"""Private desk checks over HTTPcore streams, with no socket or resolver calls."""
import errno
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

import httpcore
from httpcore._backends.auto import AutoBackend

from proxy_workbench.proxies.own import desk as personal, check as personal_check, history as personal_history
from proxy_workbench.base import secrets
from tests.support.offline_guard import offline_network


TARGET = 'https://service.invalid/ready'


def response(status):
    return f'HTTP/1.1 {status} private-marker\r\nContent-Length: 0\r\n\r\n'.encode()


def stream(*replies):
    channel = AsyncMock(spec=httpcore.AsyncNetworkStream)
    channel.get_extra_info.return_value = None
    channel.start_tls.return_value = channel
    channel.read.side_effect = replies
    return channel


class PersonalDialEvidence(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desk = personal.PersonalDesk(home, system_vault_factory=secrets.MemoryVault)
        self.addCleanup(self.desk.close)
        self.enterContext(patch.object(personal_check, 'resolve_address', return_value='192.0.2.1'))

    def add(self, url='http://login:private-marker@proxy.invalid:8123'):
        ticket = self.desk.handle('preview', dict(text=url))['ticket']
        row, = self.desk.handle('import', dict(ticket=ticket, storage='session'))['items']
        self.key = row['id']

    def check(self, reply, *, target=TARGET, retry=False):
        with patch.object(AutoBackend, 'connect_tcp', side_effect=[reply]) as dial:
            self.desk.handle('check', dict(ids=[self.key], target=target, retry_quarantined=retry))
            self.desk.worker.join(5)
        dial.assert_awaited_once()
        data = self.desk.handle('list', {})
        self.assertFalse(data['running'])
        self.assertEqual(data['progress']['checked'], 1)
        self.assertIsNone(data['remaining'])
        self.assertNotIn('private-marker', repr(data))
        row, = data['items']
        return row

    def lesson(self, row):
        site = row['history']['sites'][0]
        request = dict(ids=[self.key], expected_accesses=[[row['storage'], row['revision']]],
                       profile_id=site['profile_id'], checked_at=site['checked_at'])
        report = self.desk.handle('attempt-report', request)
        self.assertNotIn('private-marker', repr(report))
        return report['lesson']

    def test_timeout_wrapping_an_earlier_refusal_cannot_confirm_a_failure(self):
        self.add()
        failure = httpcore.ConnectTimeout()
        failure.__context__ = ConnectionRefusedError(errno.ECONNREFUSED, 'fixture')
        row = self.check(failure)
        self.assertEqual(row['status'], 'timeout')
        history = row['history']
        self.assertEqual((history['failure_streak'], history['unknown_7d']), (0, 1))
        self.assertIsNone(history['score'])
        self.assertIsNone(history['sites'][0]['success_rate'])

    def test_isolated_dial_timeouts_leave_prior_success_and_site_rates_intact(self):
        self.add()
        prior = self.check(stream(response(200), response(200)))['history']
        for _ in range(3):
            row = self.check(httpcore.ConnectTimeout())
        history = row['history']
        self.assertEqual(row['status'], 'timeout')
        self.assertEqual(history['sites'][0]['status'], 'timeout')
        self.assertEqual(self.lesson(row)['code'], 'TCP_TIMEOUT')
        self.assertEqual(history['last_ok'], prior['last_ok'])
        self.assertEqual((history['score'], history['recent_checks'], history['unknown_7d']), (100, 1, 3))
        self.assertEqual(history['stability_7d']['inconclusive'], 3)
        self.assertEqual(history['stability_7d']['failure_period_count'], 0)
        self.assertFalse(history['quarantined'])
        provider, = personal_history.compare(self.desk._db['session'])
        self.assertEqual((provider['checks'], provider['unknown'], provider['success_rate']), (1, 3, 1))

    def test_target_407_after_successful_connect_only_affects_site(self):
        self.add()
        self.check(stream(response(200), response(200)))
        for _ in range(3):
            channel = stream(response(200), response(407))
            row = self.check(channel)
            channel.start_tls.assert_awaited_once()
        history = row['history']
        self.assertEqual((row['status'], history['sites'][0]['status']), ('failed', 'service_error'))
        self.assertIs(history['https_connect'], True)
        self.assertNotEqual(self.lesson(row)['kind'], 'proxy_auth')
        self.assertEqual(history['sites'][0]['success_rate'], .25)
        self.assertEqual(history['stability_7d']['site_failures'], 3)
        self.assertEqual((history['score'], history['failure_streak'], history['quarantined']), (100, 0, False))

    def test_inconclusive_results_neither_complete_nor_clear_a_real_failure_streak(self):
        self.add()
        refused = httpcore.ConnectError()
        refused.__cause__ = ConnectionRefusedError(errno.ECONNREFUSED, 'fixture')
        self.check(refused)
        self.assertEqual(self.check(stream(response(407)))['status'], 'auth_failed')
        row = self.check(httpcore.ConnectTimeout())
        self.assertEqual(row['history']['failure_streak'], 2)
        row = self.check(stream(response(407)), target='http://service.invalid/ready')
        self.assertEqual(row['status'], 'auth_failed')
        self.assertTrue(row['history']['quarantined'])
        for reply in (httpcore.ConnectTimeout(), stream(response(200), response(407))):
            history = self.check(reply, retry=True)['history']
            self.assertEqual((history['failure_streak'], history['quarantined']), (3, True))
        history = self.check(stream(response(200), response(200)), retry=True)['history']
        self.assertEqual((history['score'], history['failure_streak'], history['quarantined']), (25, 0, False))

    def test_socks_password_and_post_handshake_http_error_are_distinct(self):
        self.add('socks5://login:private-marker@proxy.invalid:8123')
        selection = b'\x05\x02'
        row = self.check(stream(selection, b'\x01\x01'))
        self.assertEqual(row['status'], 'auth_failed')
        established = b'\x05\x00\x00\x01\xc0\x00\x02\x01\x00\x50'
        for target in (TARGET, 'http://service.invalid/ready'):
            row = self.check(stream(selection, b'\x01\x00', established, response(407)), target=target)
            self.assertEqual(row['history']['sites'][0]['status'], 'service_error')
            self.assertEqual(row['history']['failure_streak'], 1)

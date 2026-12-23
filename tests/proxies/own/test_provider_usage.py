"""One real private listener, synthetic credentials and a non-forwarding loopback peer."""
from contextlib import closing
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.base import file_vault, secrets
from proxy_workbench.gateway import stats as gateway_stats
from proxy_workbench.proxies.own import (
    desk as personal, check as personal_check, gateway as personal_gateway, usage as personal_usage,
)
from proxy_workbench.proxies.providers import audit as provider_audit
from tests.proxies.own import test_personal_gateway_limits as fixture
from tests.proxies.providers import test_provider_audit as audit
from tests.proxies.own.test_provider_limits import PASSED


START = audit.BOUGHT
LABEL = 'alpha west'


class ProviderUsage(unittest.TestCase):
    add = fixture.ListenerLimits.add
    check = fixture.ListenerLimits.check
    client = fixture.ListenerLimits.client
    wait = fixture.ListenerLimits.wait

    def setUp(self):
        fixture.ListenerLimits.setUp(self)
        self.now = START
        self.enterContext(patch.object(personal_usage, 'time', SimpleNamespace(time=lambda: self.now)))

    def connect(self, key=None):
        self.desk.handle('connect', dict(ids=[key or self.access], confirm=True))
        self.listener = self.desk.listener

    def disconnect(self):
        self.now += 4
        self.desk.handle('disconnect', {})
        self.now += 1

    def saved(self, storage):
        key = self.add('Alpha West', 'second', storage)
        with patch.object(personal_check, 'check_one', return_value=PASSED):
            self.check(key)
            self.desk.worker.join(3)
        return key

    def report(self, **fields):
        body = dict(provider=LABEL, storage='session', start=START, end=self.now)
        body.update(fields)
        result = self.desk.handle('provider-usage', body)
        for marker in ('alpha', 'service.invalid', 'private.invalid', 'private-password', '127.0.0.1',
                       self.access, 'sec_', 'visited-path', 'Authorization'):
            self.assertNotIn(marker, json.dumps(result))
        return result

    def relay(self, status=200):
        client = self.client('visited-path')
        with self.upstream.accept()[0] as upstream:
            upstream.settimeout(3)
            request = b''
            while not request.endswith(b'\r\n\r\n'):
                part = upstream.recv(4096)
                self.assertTrue(part)
                request += part
            upstream.sendall(b'HTTP/1.1 %d test\r\nContent-Length: 3\r\nConnection: close\r\n\r\nabc' % status)
        response = b''
        while part := client.recv(4096):
            response += part
        self.assertIn(b' %d ' % status, response)
        self.wait(active=0)
        return len(request), len(response)

    def test_exact_directional_counts_failed_subset_and_audit_integration(self):
        self.connect()
        up, down = self.relay()
        bad_up, bad_down = self.relay(403)
        self.disconnect()
        report = self.report()
        self.assertEqual(report, dict(schema='provider-usage/1', start=START, end=self.now, storage='session',
                                     observed_from=START, state='complete', reasons=[], sessions=1,
                                     requests=2, errors=1, uploaded_bytes=up + bad_up, downloaded_bytes=down + bad_down,
                                     gateway_bytes=up + down + bad_up + bad_down, failed_bytes=bad_up + bad_down))
        usage = {k: report[k] for k in ('start', 'end', 'uploaded_bytes', 'downloaded_bytes', 'failed_bytes')}
        usage['billed_bytes'] = report['gateway_bytes'] + 7
        spec = dict(provider=audit.A, ordered=1, purchased_at=START, usage=usage)
        result = provider_audit.build(audit.sample(), dict(schema='provider-terms/1', providers=[spec]), now=audit.NOW)
        self.assertEqual(result['providers'][0]['usage']['billed_minus_gateway_bytes'], 7)
        self.assertEqual(self.report(), report)

    def test_interval_boundaries_active_session_and_no_split_or_duplicate(self):
        self.connect()
        first = sum(self.relay())
        self.now += 1
        self.assertIn('unfinished_session', self.report()['reasons'])
        self.disconnect()
        boundary = self.now
        self.connect()
        second = sum(self.relay(500))
        self.disconnect()
        self.assertEqual(self.report(end=boundary)['gateway_bytes'], first)
        self.assertEqual(self.report(start=boundary)['gateway_bytes'], second)
        self.assertEqual(self.report()['gateway_bytes'], first + second)
        for partial in (self.report(start=START + 1), self.report(end=self.now - 1)):
            self.assertEqual(partial['state'], 'partial')
            self.assertIn('session_overlap', partial['reasons'])
            self.assertEqual(partial['sessions'], 1)
        self.assertIn('history_start', self.report(start=START - 10)['reasons'])
        self.assertEqual(self.report(start=START - 20, end=START)['state'], 'no_data')

    def test_rename_and_deletion_cannot_reassign_or_erase_completed_usage(self):
        self.connect()
        spent = sum(self.relay())
        self.disconnect()
        self.desk.handle('update', dict(ids=[self.access], provider='Beta'))
        self.assertEqual(self.report(provider='Beta')['state'], 'no_data')
        self.desk.handle('delete', dict(ids=[self.access]))
        self.assertEqual(self.report(provider='  Ａlpha   West ')['gateway_bytes'], spent)
        self.assertEqual(self.report(storage='system')['state'], 'no_data')
        self.assertFalse(self.desk.path.exists())

    def test_interrupted_disconnect_and_retries_do_not_add_usage_twice(self):
        self.desk.handle('update', dict(ids=[self.access], provider=LABEL, limit_mb=1))
        self.connect()
        spent = sum(self.relay(404))
        self.now += 1
        with patch.object(self.listener, 'close'):
            for _ in range(2):
                with self.assertRaisesRegex(personal.PersonalError, 'busy'):
                    self.desk.handle('disconnect', {})
                self.assertEqual(self.report()['gateway_bytes'], 0)
                self.assertIn('unfinished_session', self.report()['reasons'])
        self.disconnect()
        self.desk.handle('disconnect', {})
        self.assertEqual(self.report()['failed_bytes'], spent)
        self.assertEqual(self.desk.handle('list', {})['items'][0]['traffic_bytes'], spent)

    def test_system_metadata_survives_restart_without_a_keychain_read(self):
        self.desk._factory = secrets.MemoryVault
        key = self.saved('system')
        self.connect(key)
        spent = sum(self.relay())
        self.disconnect()
        self.desk.close()
        self.desk = self.enterContext(closing(personal.PersonalDesk(
            self.home, system_vault_factory=lambda: self.fail('unexpected vault lookup'))))
        self.assertEqual(self.report(storage='system')['gateway_bytes'], spent)
        self.assertEqual(self.report()['state'], 'no_data')
        self.assertNotIn(b'visited-path', self.desk.path.read_bytes())

    def test_authenticated_desktop_route_reads_the_same_private_summary(self):
        from proxy_workbench.desktop.updates import version_notice
        from tests.support.web_support import ServerFixture

        self.desk._factory = secrets.MemoryVault
        self.connect(self.saved('system'))
        self.relay(403)
        self.disconnect()
        expected = self.report(storage='system')
        self.desk.close()
        with patch.object(version_notice.VersionNotice, 'start'):
            server = self.enterContext(closing(ServerFixture(self.home)))
        route = '/api/personal/provider-usage'
        body = dict(storage='system', start=START, end=self.now, provider=LABEL)
        self.assertEqual(server.client.post(route, json=body, headers={'X-Workbench-Token': ''}).status_code, 403)
        response = server.client.post(route, json=body)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['cache-control'], 'no-store')
        self.assertEqual(response.json(), expected)

    @unittest.skipUnless(file_vault.supported(), 'encrypted file unavailable on this build')
    def test_encrypted_state_reopens_and_interrupted_copy_never_reports_reserved_or_unknown_bytes(self):
        password = fixture.PASSWORD
        self.desk.handle('vault-create', dict(password=password, confirm=True))
        key = self.saved('file')
        self.connect(key)
        spent = sum(self.relay(403))
        self.now += 1
        path = self.home / file_vault.FILENAME
        with tempfile.TemporaryDirectory() as restored:
            Path(restored, path.name).write_bytes(path.read_bytes())
            with closing(personal.PersonalDesk(restored, system_vault_factory=lambda: None)) as other:
                other.handle('vault-unlock', dict(password=password))
                result = other.handle('provider-usage', dict(storage='file', start=START, end=self.now, provider=LABEL))
                self.assertEqual((result['state'], result['gateway_bytes']), ('partial', 0))
                self.assertIn('unfinished_session', result['reasons'])
        self.disconnect()
        self.desk.handle('vault-lock', {})
        with self.assertRaisesRegex(personal.PersonalError, 'vault_locked'):
            self.report(storage='file')
        self.assertEqual(list(self.home.iterdir()), [path])
        for marker in (b'private_gateway_usage', b'Alpha West', b'service.invalid', b'private-password'):
            self.assertNotIn(marker, path.read_bytes())
        self.desk.handle('vault-unlock', dict(password=password))
        self.assertEqual(self.report(storage='file')['failed_bytes'], spent)

    def test_failed_listener_launch_leaves_no_spurious_history(self):
        with patch.object(personal_gateway, 'PersonalListener', side_effect=OSError):
            with self.assertRaises(OSError):
                self.connect()
        self.now += 1
        self.assertEqual(self.report()['state'], 'no_data')

    @unittest.skipUnless(file_vault.supported(), 'encrypted file unavailable on this build')
    def test_failed_encrypted_settlement_preserves_the_unfinished_marker(self):
        self.desk.handle('vault-create', dict(password=fixture.PASSWORD, confirm=True))
        key = self.saved('file')
        self.connect(key)
        self.relay(500)
        with patch.object(self.desk._file, 'save', side_effect=OSError('private-password')):
            with self.assertRaisesRegex(personal.PersonalError, '^vault_write$'):
                self.disconnect()
        self.desk.handle('vault-unlock', dict(password=fixture.PASSWORD))
        usage = self.report(storage='file')
        self.assertIn('unfinished_session', usage['reasons'])
        self.assertEqual((usage['state'], usage['gateway_bytes']), ('partial', 0))

    def test_retention_and_damaged_counts_do_not_imply_coverage(self):
        with patch.object(personal_usage, 'MAX_SESSIONS', 2):
            for _ in range(3):
                self.connect()
                self.relay()
                self.disconnect()
            usage = self.report()
            self.assertEqual((usage['state'], usage['sessions'], usage['reasons']), ('partial', 2, ['history_start']))
            self.assertEqual(self.report(start=usage['observed_from'])['state'], 'complete')
            self.connect()
            self.now += 1
            live = self.report()
            self.assertIn('unfinished_session', live['reasons'])
            self.assertEqual(live['gateway_bytes'], usage['gateway_bytes'])
            self.disconnect()
        self.desk._db['session'].execute('UPDATE private_gateway_usage SET failed=uploaded+downloaded+1')
        damaged = self.report()
        self.assertEqual((damaged['state'], damaged['gateway_bytes']), ('partial', 0))
        self.assertIn('unverified_session', damaged['reasons'])

    def test_clock_rollback_never_converts_an_invalid_range_to_a_complete_report(self):
        self.now += 20
        self.connect()
        self.relay()
        self.now -= 10
        self.disconnect()
        self.now += 30
        result = self.report()
        self.assertIn('unverified_session', result['reasons'])
        self.assertEqual((result['state'], result['sessions']), ('partial', 0))

    def test_invalid_input_and_preexisting_lifetime_totals_do_not_generate_session_evidence(self):
        conn = self.desk._db['session']
        conn.execute('CREATE TABLE private_traffic(id TEXT PRIMARY KEY,bytes INTEGER)')
        conn.execute('INSERT INTO private_traffic VALUES(?,123456)', (self.access,))
        self.now += 2
        self.assertEqual(self.report()['state'], 'no_data')
        self.assertFalse(conn.execute("SELECT 1 FROM sqlite_master WHERE name='private_gateway_usage'").fetchone())
        for data in (dict(provider='http://secret.invalid'), dict(provider=''), dict(start=True), dict(end=START),
                     dict(end=self.now + 1), dict(storage='other'), dict(secret='private-password')):
            with self.subTest(data=data), self.assertRaises(personal.PersonalError):
                self.report(**data)

    def test_all_failures_count_even_after_recent_activity_is_cleared(self):
        stats = gateway_stats.GatewayStats(private=True)
        for _ in range(205):
            exchange = stats.begin('forward')
            exchange.transfer('bytes_up', 10)
            exchange.finish('error')
        stats.clear_recent()
        self.assertEqual(stats.snapshot()['recent'], [])
        self.assertEqual(stats.billing_counts()['failed_bytes'], 2050)
        self.assertTrue(stats.billing_counts()['verified'])
        exchange = stats.begin('forward')
        self.assertFalse(stats.billing_counts()['verified'])
        exchange.finish('stopped')
        self.assertTrue(stats.billing_counts()['verified'])
        self.assertEqual(stats.billing_counts()['failed_bytes'], 2050)

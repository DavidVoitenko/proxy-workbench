"""Private per-provider byte limits with real loopback listeners and synthetic stores."""
from contextlib import closing
from datetime import datetime, timezone
import asyncio
from concurrent.futures import ThreadPoolExecutor
import io
import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.base import file_vault, secrets
from proxy_workbench.proxies.own import desk as personal, gateway as personal_gateway
from proxy_workbench.proxies.providers import budget as provider_budget
from proxy_workbench.desktop.updates import version_notice
from proxy_workbench.base.traffic_budget import TrafficBudget, TrafficLimit
from tests.proxies.own import test_personal_gateway_limits as fixture
from tests.proxies.own import test_provider_usage as usage
from tests.support.web_support import ServerFixture


LABEL = 'alpha west'
MARCH = int(datetime(2028, 3, 1, tzinfo=timezone.utc).timestamp())
DAY = 86400
CAP = 10000


class ProviderBudget(unittest.TestCase):
    add = fixture.ListenerLimits.add
    check = fixture.ListenerLimits.check
    client = fixture.ListenerLimits.client
    wait = fixture.ListenerLimits.wait
    relay = usage.ProviderUsage.relay
    saved = usage.ProviderUsage.saved

    def setUp(self):
        fixture.ListenerLimits.setUp(self)
        self.now = MARCH - 1
        self.enterContext(patch.object(provider_budget, 'time', SimpleNamespace(time=lambda: self.now)))

    def action(self, storage='session', **fields):
        body = dict(provider=LABEL, storage=storage)
        body.update(fields)
        result = self.desk.handle('provider-budget', body)
        for marker in ('alpha', self.access, 'private.invalid', 'private-password', 'sec_', '127.0.0.1'):
            self.assertNotIn(marker, json.dumps(result))
        return result

    def set_limit(self, cap=CAP, period='day', storage='session'):
        return self.action(storage, limit_bytes=cap, period=period, confirm=True)['budget']

    def connect(self, key=None, **options):
        info = self.desk.handle('connect', dict(ids=[key or self.access], confirm=True, **options))['listener']
        self.listener = self.desk.listener
        return info

    def disconnect(self):
        self.desk.handle('disconnect', {})

    def test_only_active_provider_names_in_one_store(self):
        def labels(storage):
            return self.desk.handle('provider-budget', dict(storage=storage))
        self.assertEqual(labels('session'), dict(storage='session', providers=['Alpha West']))
        self.assertEqual(labels('system'), dict(storage='system', providers=[]))
        with self.assertRaisesRegex(personal.PersonalError, 'vault_locked'):
            labels('file')
        self.assertFalse(list(self.home.iterdir()))
        self.add('alpha west', 'other')
        self.add('Beta', 'third')
        self.assertEqual(labels('session')['providers'], ['Alpha West', 'Beta'])

    def test_live_status_is_limited_to_the_running_listener(self):
        def read():
            with patch.object(self.desk, 'listing', side_effect=AssertionError('unexpected full list')):
                return self.desk.handle('listener-status', {})
        self.assertEqual(read(), dict(listener=None))
        with self.assertRaisesRegex(personal.PersonalError, 'invalid_request'):
            self.desk.handle('listener-status', dict(provider=LABEL))
        self.set_limit()
        self.connect()
        self.assertEqual(read(), dict(listener=self.listener.info()))
        for marker in ('Alpha', 'private-password', 'private.invalid', 'items', 'media_domains'):
            self.assertNotIn(marker, json.dumps(read()))
        self.disconnect()
        self.assertEqual(read(), dict(listener=None))

    def test_explicit_settings_only_and_no_read_side_effects(self):
        self.assertEqual(self.action(), dict(storage='session', enabled=False, running=False, budget=None))
        self.assertNotIn('provider_budget', self.connect())
        self.disconnect()
        for wrong in (dict(limit_bytes=4, period='day'), dict(limit_bytes=4, period='day', confirm=1),
                      dict(limit_bytes=None, confirm=False), dict(limit_bytes=1, period='hour', confirm=True),
                      dict(provider='other', limit_bytes=1, period='month', confirm=True), dict(unknown=1),
                      *(dict(limit_bytes=n, period='day', confirm=True) for n in (False, 1.5, '1', -1, 2**53))):
            with self.subTest(wrong=wrong), self.assertRaises(personal.PersonalError):
                self.action(**wrong)
        self.assertIsNone(self.desk._db['session'].execute(
            "SELECT name FROM sqlite_master WHERE name='private_provider_budget'").fetchone())
        self.assertFalse(list(self.home.iterdir()))
        self.assertFalse(self.action('system')['enabled'])
        self.assertFalse(self.desk.path.exists())
        with self.assertRaisesRegex(personal.PersonalError, 'vault_locked'):
            self.action('file')

    def test_switching_accounts_renaming_and_reenabling_preserves_charge(self):
        second = self.saved('session')
        self.assertEqual(self.set_limit()['remaining_bytes'], CAP)
        self.assertEqual(self.connect()['provider_budget']['limit_bytes'], CAP)
        sent = sum(self.relay(403))
        self.assertEqual(self.action()['budget']['used_bytes'], sent)
        with self.assertRaisesRegex(personal.PersonalError, 'disconnect_first'):
            self.action(limit_bytes=None, confirm=True)
        self.disconnect()
        self.desk.handle('delete', dict(ids=[self.access]))
        self.assertEqual(self.connect(second)['provider_budget']['remaining_bytes'], CAP - sent)
        sent += sum(self.relay())
        self.disconnect()
        self.assertFalse(self.action(limit_bytes=None, confirm=True)['enabled'])
        self.assertNotIn('provider_budget', self.connect(second))
        self.relay()
        self.disconnect()
        self.assertEqual(self.set_limit(CAP + 1)['remaining_bytes'], CAP + 1 - sent)
        self.assertEqual(self.set_limit(CAP, 'month')['used_bytes'], sent)
        self.assertTrue(self.set_limit(0)['exhausted'])
        with self.assertRaisesRegex(personal.PersonalError, 'budget_exhausted'):
            self.connect(second, hard_limit=False)
        self.assertFalse(list(self.home.iterdir()))

    def test_smaller_ceiling_stops_exactly_at_forwarded_byte_limit_and_never_resets_account(self):
        self.desk.handle('update', dict(ids=[self.access], provider='Alpha West', limit_mb=1))
        self.set_limit(300)
        self.connect()
        client = self.client(1)
        with self.upstream.accept()[0] as upstream:
            upstream.settimeout(3)
            request = b''
            while not request.endswith(b'\r\n\r\n'):
                part = upstream.recv(4096)
                self.assertTrue(part)
                request += part
            upstream.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 10000\r\n\r\n' + b'x' * 10000)
        response = b''
        while part := client.recv(4096):
            response += part
        self.assertEqual(len(request) + len(response), 300)
        self.wait(active=0)
        self.assertIn(b' 429 ', self.client(2).recv(4096))
        self.assertEqual(self.resolve.await_count, 1)
        info = self.listener.info()
        self.assertEqual(info['budget']['used_bytes'], 300)
        self.assertTrue(info['provider_budget']['exhausted'])
        self.now = MARCH
        self.assertEqual(self.action()['budget']['remaining_bytes'], 300)
        amount = sum(self.relay())
        self.assertEqual(self.listener.info()['budget']['used_bytes'], 300 + amount)
        self.disconnect()
        self.assertEqual(self.desk.handle('list', {})['items'][0]['traffic_bytes'], 300 + amount)
        self.assertEqual(self.action()['budget']['used_bytes'], amount)
        self.desk._db['session'].execute('UPDATE private_traffic SET bytes=999990')
        self.set_limit()
        self.connect()
        with self.client(3) as client:
            with self.upstream.accept()[0] as upstream:
                upstream.settimeout(3)
                self.assertEqual(len(upstream.recv(500)), 10)
                self.assertEqual(upstream.recv(500), b'')
        self.wait(active=0)
        self.assertTrue(self.listener.info()['budget']['exhausted'])
        self.assertEqual(self.action()['budget']['used_bytes'], amount + 10)
        self.disconnect()
        self.assertEqual(self.desk.handle('list', {})['items'][0]['traffic_bytes'], 1000000)

    def test_calendar_boundary_clock_rollback_and_unrelated_storage(self):
        self.desk._factory = secrets.MemoryVault
        key = self.saved('system')
        self.set_limit(period='month', storage='system')
        self.assertFalse(self.action()['enabled'])
        self.connect(key)
        self.relay()
        self.now = MARCH
        spent = sum(self.relay())
        self.disconnect()
        self.desk.close()
        self.desk = self.enterContext(closing(personal.PersonalDesk(self.home, system_vault_factory=secrets.MemoryVault)))
        self.assertEqual(self.action('system')['budget']['remaining_bytes'], CAP - spent)
        self.now = MARCH - 1
        self.assertTrue(self.action('system')['budget']['exhausted'])
        self.assertTrue(self.set_limit(CAP + 1, 'day', 'system')['exhausted'])
        self.now = MARCH
        self.assertEqual(self.action('system')['budget']['remaining_bytes'], CAP + 1 - spent)
        self.now += DAY
        self.assertEqual(self.action('system')['budget']['remaining_bytes'], CAP + 1)

    def test_refused_or_interrupted_shutdown_keeps_the_hold_until_settlement(self):
        self.set_limit()
        with patch.object(personal_gateway, 'PersonalListener', side_effect=OSError):
            with self.assertRaises(OSError):
                self.connect()
        self.assertEqual(self.action()['budget']['remaining_bytes'], CAP)
        self.connect()
        spent = sum(self.relay())
        with patch.object(self.listener, 'close'):
            for _ in range(2):
                with self.assertRaisesRegex(personal.PersonalError, 'busy'):
                    self.disconnect()
                self.assertEqual(self.action()['budget']['used_bytes'], spent)
        self.disconnect()
        self.assertEqual(self.action()['budget']['remaining_bytes'], CAP - spent)

    def test_concurrent_writes_share_both_allowances_across_window_reset(self):
        budget = TrafficBudget(100, period='day', clock=lambda: self.now,
                               total_budget=TrafficBudget(170, used_bytes=20))
        barrier = threading.Barrier(4)

        async def send():
            sink = io.BytesIO()
            transfer = budget.attach()
            try:
                barrier.wait(timeout=3)
                try:
                    transfer.write(sink, b'x' * 40)
                except TrafficLimit:
                    pass
                return sink.tell()
            finally:
                transfer.close()

        with ThreadPoolExecutor(max_workers=4) as threads:
            for now, expected in ((MARCH - 1, 100), (MARCH, 50), (MARCH + DAY, 0)):
                self.now = now
                self.assertEqual(sum(threads.map(lambda _: asyncio.run(send()), range(4))), expected)
        self.assertTrue(budget.exhausted)
        self.assertEqual(budget.total_snapshot()['used_bytes'], 170)
        self.assertEqual(budget.snapshot(period_only=True)['remaining_bytes'], 100)

    @unittest.skipUnless(file_vault.supported(), 'encrypted file unavailable on this build')
    def test_failed_rollover_forwards_no_bytes_then_retries_on_next_transfer(self):
        self.desk.handle('vault-create', dict(password=fixture.PASSWORD, confirm=True))
        key = self.saved('file')
        self.set_limit(storage='file')
        self.connect(key)
        self.relay()
        path = self.home / file_vault.FILENAME
        before = path.read_bytes()
        self.now = MARCH
        with patch.object(self.desk._file, 'save', side_effect=OSError('private-password')) as save:
            client = self.client(1)
            with self.upstream.accept()[0] as upstream:
                upstream.settimeout(3)
                self.assertEqual(upstream.recv(500), b'')
            self.assertEqual(client.recv(500), b'')
            self.wait(active=0)
            self.assertEqual(save.call_count, 1)
        self.assertEqual(before, path.read_bytes())
        self.assertEqual(self.action('file')['budget']['used_bytes'], 0)
        spent = sum(self.relay())
        self.assertNotEqual(before, path.read_bytes())
        self.disconnect()
        self.assertEqual(self.action('file')['budget']['used_bytes'], spent)

    @unittest.skipUnless(file_vault.supported(), 'encrypted file unavailable on this build')
    def test_failed_settlement_restores_only_the_unconfirmed_reservation(self):
        self.desk.handle('vault-create', dict(password=fixture.PASSWORD, confirm=True))
        key = self.saved('file')
        self.set_limit(storage='file')
        self.connect(key)
        self.relay()
        with patch.object(self.desk._file, 'save', side_effect=OSError('private-password')):
            with self.assertRaisesRegex(personal.PersonalError, '^vault_write$'):
                self.disconnect()
        self.desk.handle('vault-unlock', dict(password=fixture.PASSWORD))
        held = self.action('file')['budget']
        self.assertTrue(held['unconfirmed'] and held['exhausted'])
        self.now = MARCH
        self.assertEqual(self.action('file')['budget']['remaining_bytes'], CAP)

    @unittest.skipUnless(file_vault.supported(), 'encrypted file unavailable on this build')
    def test_encrypted_crash_snapshot_holds_new_period_and_no_other_store_is_affected(self):
        password = fixture.PASSWORD
        self.desk.handle('vault-create', dict(password=password, confirm=True))
        key = self.saved('file')
        self.set_limit(period='month', storage='file')
        self.connect(key)
        self.relay()
        self.now = MARCH
        spent = sum(self.relay())
        path = self.home / file_vault.FILENAME
        self.assertEqual(list(self.home.iterdir()), [path])
        for marker in (b'private_provider_budget', b'Alpha West', b'private.invalid', b'private-password'):
            self.assertNotIn(marker, path.read_bytes())
        with tempfile.TemporaryDirectory() as restored:
            Path(restored, path.name).write_bytes(path.read_bytes())
            with closing(personal.PersonalDesk(restored, system_vault_factory=lambda: None)) as other:
                other.handle('vault-unlock', dict(password=password))
                payload = dict(provider=LABEL, storage='file')
                held = other.handle('provider-budget', payload)['budget']
                self.assertTrue(held['unconfirmed'] and held['exhausted'])
                with self.assertRaisesRegex(personal.PersonalError, 'budget_exhausted'):
                    other.handle('connect', dict(ids=[key], confirm=True))
                edited = other.handle('provider-budget', dict(payload, limit_bytes=CAP + 20,
                                                             period='month', confirm=True))
                self.assertEqual(edited['budget']['remaining_bytes'], 20)
        self.disconnect()
        self.desk.handle('vault-lock', {})
        self.desk.handle('vault-unlock', dict(password=password))
        self.assertEqual(self.action('file')['budget']['remaining_bytes'], CAP - spent)
        self.assertFalse(self.action('file')['budget']['unconfirmed'])

    def test_authenticated_desktop_read_write_and_disable(self):
        self.desk._factory = secrets.MemoryVault
        self.saved('system')
        self.desk.close()
        with patch.object(version_notice.VersionNotice, 'start'):
            server = self.enterContext(closing(ServerFixture(self.home)))
        status = '/api/personal/listener-status'
        self.assertEqual(server.client.post(status, json={}, headers={'X-Workbench-Token': ''}).status_code, 403)
        snapshot = server.client.post(status, json={})
        self.assertEqual(snapshot.headers['cache-control'], 'no-store')
        self.assertEqual(snapshot.json(), dict(listener=None))
        endpoint = '/api/personal/provider-budget'
        body = dict(provider=LABEL, storage='system')
        self.assertEqual(server.client.post(endpoint, json=body, headers={'X-Workbench-Token': ''}).status_code, 403)
        update = dict(body, limit_bytes=CAP, period='day', confirm=True)
        for payload, enabled in ((body, False), (update, True), (body, True),
                                 (dict(body, limit_bytes=None, confirm=True), False)):
            response = server.client.post(endpoint, json=payload)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.headers['cache-control'], 'no-store')
            self.assertIs(response.json()['enabled'], enabled)
            self.assertNotIn(LABEL, response.text.lower())

    def test_malformed_limits_do_not_start_the_gateway(self):
        self.set_limit()
        self.desk._db['session'].execute('UPDATE private_provider_budget SET period_start=42')
        with self.assertRaisesRegex(personal.PersonalError, 'invalid_limits'):
            self.connect()
        self.assertIsNone(self.desk.listener)

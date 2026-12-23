"""Real PersonalDesk, synthetic credentials and a non-forwarding loopback upstream."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.sharing import usage as device_usage, grant_hours
from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import desk as personal, check as personal_check, gateway as personal_gateway
from proxy_workbench.proxies.jobs import schedule as scheduler
from proxy_workbench.vpn.exits import VpnError
from proxy_workbench.vpn.sharing.grants import GrantStore
from proxy_workbench.vpn.personal import PersonalPool
from tests.support.offline_guard import offline_network


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'requires private grant storage')
class ListenerDeviceUsage(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.upstream = self.enterContext(socket.socket())
        self.upstream.bind(('127.0.0.1', 0))
        self.upstream.listen()
        self.upstream.settimeout(3)
        self.enterContext(patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'))
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)
        port = self.upstream.getsockname()[1]
        text = '\n'.join(f'http://{name}:private-pass@private.invalid:{port}' for name in ('alice', 'bob'))
        ticket = self.desk.handle('preview', dict(text=text))['ticket']
        data = self.desk.handle('import', dict(ticket=ticket, storage='session', provider='Synthetic', limit_mb=1))
        self.ids = [row['id'] for row in data['items']]
        self.check(self.ids)
        self.grants = GrantStore(self.home)
        self.device = self.issue(self.ids[:1])

    def check(self, ids):
        with patch.object(personal_check, 'check_one', return_value=('passed', 4, None, 'passed', 12, None)):
            self.desk.handle('check', dict(ids=ids, target='https://service.invalid/ready'))
            self.desk.worker.join(3)
        self.assertFalse(self.desk.running)

    def issue(self, ids, *, bound=True, **options):
        candidates = PersonalPool(self.desk).candidates()
        selection = [{k: row[k] for k in ('id', 'revision', 'storage')} for row in candidates if row['id'] in ids]
        grant = self.grants.issue(selection, available=candidates if bound else list(candidates), confirm=True, **options)
        return grant.grant['id']

    def policy(self, limit=None, **options):
        self.store = device_usage.DeviceUsageStore(self.home)
        self.store.set_policy(self.device, limit_bytes=limit, confirm=True, **options)

    def connect(self, **options):
        body = dict(ids=self.ids[:1], confirm=True, device_id=self.device)
        return self.desk.handle('connect', {**body, **options})

    def denied(self, code, **options):
        with patch.object(personal_gateway, 'PersonalListener') as listener:
            with self.assertRaises(personal.PersonalError) as caught:
                self.connect(**options)
            self.assertEqual(str(caught.exception), code)
            listener.assert_not_called()
        self.assertIsNone(self.desk.listener)

    def transfer(self, status=200):
        with socket.create_connection(('127.0.0.1', self.desk.listener.port), timeout=3) as client:
            client.sendall(b'GET http://service.invalid/marker HTTP/1.1\r\nHost: service.invalid\r\n\r\n')
            with self.upstream.accept()[0] as upstream:
                upstream.settimeout(3)
                with upstream.makefile('rb') as request:
                    first = request.readline()
                    self.assertIn(b'/marker ', first)
                    sent = len(first)
                    while True:
                        line = request.readline()
                        self.assertTrue(line)
                        sent += len(line)
                        if line == b'\r\n':
                            break
                upstream.sendall(b'HTTP/1.1 %d test\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok' % status)
            with client.makefile('rb') as response:
                data = response.read()
                self.assertTrue(data.endswith(b'\r\n\r\nok'))
            return sent, len(data)

    def test_ordinary_connect_creates_no_usage_store(self):
        reply = self.desk.handle('connect', dict(ids=self.ids[:1], confirm=True))
        self.assertNotIn('device_budget', reply['listener'])
        self.transfer()
        self.desk.handle('disconnect', {})
        self.assertFalse((self.home / 'vpn-device-usage').exists())

    def test_scheduled_grant_and_reconnect_after_clearing_keep_the_traffic_balance(self):
        # Center the window on the current UTC hour, including across midnight.
        hour = time.gmtime().tm_hour
        hours = dict(timezone='UTC', days=scheduler.ALL_WEEKDAYS, minutes=2,
                     window=f'{(hour - 6) % 24:02d}:00-{(hour + 6) % 24:02d}:00')
        policy = dict(schema=1, rules=[dict(match='service.invalid', action='allow')])
        self.device = self.issue(self.ids[:1], destination_policy=policy, listener_hours=hours)
        self.policy(4096)
        selection = dict(id=self.ids[0], revision=1, storage='session')
        option, = self.desk.handle('device-options', selection)['grants']
        self.assertEqual(option['id'], self.device)
        self.assertTrue(0 < option['expires_at'] - time.time() <= 120)
        self.connect()
        guard = self.desk.listener.gateway._grant_guard
        self.assertEqual(guard.destination_policy.document(), policy)
        self.assertTrue(0 < guard.time_remaining() <= 120)
        used = sum(self.transfer())
        self.desk.handle('disconnect', {})

        self.assertEqual(self.connect()['listener']['device_budget']['remaining_bytes'], 4096 - used)
        guard = self.desk.listener.gateway._grant_guard
        self.assertTrue(0 < guard.time_remaining() <= 119)
        preview = grant_hours.revise(self.grants, self.device, None)
        grant_hours.revise(self.grants, self.device, None, confirm=preview['confirmation'])
        self.assertFalse(guard.verify_sync())
        self.desk.handle('disconnect', {})

        self.assertEqual(self.connect()['listener']['device_budget']['remaining_bytes'], 4096 - used)
        guard = self.desk.listener.gateway._grant_guard
        self.assertIsNone(guard.time_remaining())
        self.assertEqual(guard.destination_policy.document(), policy)
        self.transfer()

    def test_outside_hours_and_damaged_schedule_never_claim_a_session(self):
        hour = time.gmtime().tm_hour
        hours = dict(timezone='UTC', days=scheduler.ALL_WEEKDAYS, minutes=2,
                     window=f'{(hour + 6) % 24:02d}:00-{(hour + 7) % 24:02d}:00')
        self.device = self.issue(self.ids[:1], listener_hours=hours)
        self.policy(4096)
        selection = dict(id=self.ids[0], revision=1, storage='session')
        self.assertEqual(self.desk.handle('device-options', selection)['grants'], [])
        self.denied('device_denied')
        with self.grants._transaction() as conn:
            conn.execute('UPDATE grants SET hours_policy=NULL WHERE id=?', (self.device,))
        self.denied('device_denied')
        self.assertEqual(self.store.sessions(), [])

    def test_actual_bytes_once_after_stop_and_quota_on_next_start(self):
        self.policy(4096)
        before = self.grants.status()
        reply = self.connect()
        listener = self.desk.listener
        self.assertEqual(reply['listener'], listener.info())
        self.assertIsNone(listener.gateway._grant_guard.time_remaining())
        up, down = self.transfer()
        failed_up, failed_down = self.transfer(403)
        for _ in range(2):
            self.desk.handle('listener-status', {})
        self.assertEqual(len(self.store.sessions(state='open')), 1)
        result = self.desk.handle('disconnect', {})
        self.assertFalse(listener.thread.is_alive())
        self.desk.handle('disconnect', {})
        row, = self.store.sessions()
        self.assertEqual((row['state'], row['source_kind'], row['device_id']), ('settled', 'local_gateway', self.device))
        self.assertTrue(row['verified'])
        for key, value in listener.final_usage().items():
            self.assertEqual(row[key], value)
        self.assertEqual((row['bytes_up'], row['bytes_down']), (up + failed_up, down + failed_down))
        self.assertEqual((row['failed_bytes'], row['requests'], row['errors']), (failed_up + failed_down, 2, 1))
        self.assertEqual(row['total_bytes'], sum(item['traffic_bytes'] for item in result['items']))
        self.assertEqual(self.store.check_access(self.device)['accounted_bytes'], row['total_bytes'])
        self.assertEqual(before, self.grants.status())
        self.policy(row['total_bytes'])
        self.denied('budget_exhausted')
        self.assertEqual(self.store.sessions(), [row])
        public = json.dumps([row, self.store.journal(), self.store.summary()])
        for marker in ('private.invalid', 'service.invalid', 'alice', 'private-pass', 'Synthetic', '127.0.0.1',
                       self.ids[0], str(self.home)):
            self.assertNotIn(marker, public)

    def client(self):
        client = self.enterContext(socket.create_connection(('127.0.0.1', self.desk.listener.port), timeout=3))
        client.sendall(b'GET http://service.invalid/marker HTTP/1.1\r\nHost: service.invalid\r\n\r\n')
        return client

    def test_device_only_one_byte_stops_upload_and_blocks_further_dials(self):
        self.desk.handle('update', dict(ids=self.ids[:1], provider='Synthetic', limit_mb=0))
        self.policy(1)
        info = self.connect()['listener']
        self.assertNotIn('budget', info)
        self.assertEqual(info['device_budget']['remaining_bytes'], 1)
        self.client()
        with self.upstream.accept()[0] as upstream:
            upstream.settimeout(3)
            self.assertEqual(upstream.recv(4096), b'G')
            self.assertEqual(upstream.recv(4096), b'')
        self.assertIn(b' 429 ', self.client().recv(4096))
        self.assertTrue(self.desk.listener.info()['device_budget']['exhausted'])
        self.desk.handle('disconnect', {})
        self.assertEqual(self.store.sessions()[0]['total_bytes'], 1)
        self.denied('budget_exhausted')

    def test_parallel_clients_share_starting_remainder_with_account_and_provider(self):
        self.policy(1200)
        self.store.start_session(self.device, 'ses_prior')
        self.store.end_session('ses_prior', bytes_up=80, bytes_down=120, requests=1)
        self.desk.handle('provider-budget', dict(storage='session', provider='Synthetic', period='day',
                                                 limit_bytes=3000, confirm=True))
        info = self.connect()['listener']
        self.assertEqual(info['device_budget']['limit_bytes'], 1000)
        self.policy(5000)  # A newer allowance cannot relax the live ceiling.
        clients = [self.client(), self.client()]
        peers = [self.enterContext(self.upstream.accept()[0]) for _ in clients]
        sent = 0
        for peer in peers:
            peer.settimeout(3)
            request = b''
            while not request.endswith(b'\r\n\r\n'):
                data = peer.recv(4096)
                self.assertTrue(data)
                request += data
            sent += len(request)
        # Both live exchanges have spent upload bytes before either download.
        reply = b'HTTP/1.1 200 OK\r\nContent-Length: 8192\r\n\r\n'
        for peer in peers:
            peer.sendall(reply + b'a' * 64)
        for client in clients:
            with client.makefile('rb', buffering=0) as response:
                self.assertEqual(response.readline(), b'HTTP/1.1 200 OK\r\n')
        peers[0].sendall(b'b' * 4096)
        received = 2 * len(b'HTTP/1.1 200 OK\r\n')
        for client in clients:
            with client.makefile('rb') as response:
                received += len(response.read())
        self.assertEqual(sent + received, 1000)
        self.assertIn(b' 429 ', self.client().recv(4096))
        info = self.desk.handle('listener-status', {})['listener']
        self.assertEqual(info['device_budget'], dict(limit_bytes=1000, remaining_bytes=0,
                                                     used_bytes=1000, exhausted=True))
        self.assertEqual(info['budget']['remaining_bytes'], 999000)
        self.assertEqual(info['provider_budget']['remaining_bytes'], 2000)
        self.desk.handle('disconnect', {})
        self.assertEqual(self.store.check_access(self.device)['accounted_bytes'], 1200)
        self.assertEqual(self.connect()['listener']['device_budget']['limit_bytes'], 3800)

    def test_missing_ambiguous_stale_or_unconfirmed_binding(self):
        for alias in (None, '', True, 'dev_laptop', '127.0.0.1', 'https://private.invalid/', 'grt_' + '0' * 24):
            self.denied('device_denied', device_id=alias)
        self.denied('confirmation_required', confirm=1)
        self.denied('invalid_request', hard_limit=False)
        self.denied('invalid_request', by_ip=True)
        self.denied('invalid_request', session_id='ses_fake')
        self.denied('device_denied')  # no policy
        self.policy()
        self.denied('device_denied', ids=self.ids[1:])
        for alias in (self.issue(self.ids), self.issue(self.ids[:1], bound=False)):
            self.store.set_policy(alias, limit_bytes=None, confirm=True)
            self.denied('device_denied', device_id=alias)
        self.grants.revoke(self.device)
        self.denied('device_denied')
        self.assertEqual(self.store.sessions(), [])

    def test_duplicate_access_id_across_stores_fails_before_opening(self):
        self.policy()
        shadow = self.desk._db['system'] = personal._connect(':memory:')
        self.desk._db['session'].backup(shadow)
        self.denied('invalid_selection')
        self.assertEqual(self.store.sessions(), [])

    @unittest.skipUnless(file_vault.supported(), 'encrypted file unavailable on this build')
    def test_reopened_vault_same_id_revision_and_storage_requires_new_grant(self):
        phrase = 'synthetic-only-passphrase'
        self.desk.handle('vault-create', dict(password=phrase, confirm=True))
        entry = f'http://alice:private-pass@private.invalid:{self.upstream.getsockname()[1]}'
        ticket = self.desk.handle('preview', dict(text=entry))['ticket']
        data = self.desk.handle('import', dict(ticket=ticket, storage='file'))
        ids = [row['id'] for row in data['items'] if row['storage'] == 'file']
        self.check(ids)
        self.device = self.issue(ids)
        self.policy()
        self.desk.handle('vault-lock', {})
        self.desk.handle('vault-unlock', dict(password=phrase))
        self.denied('device_denied', ids=ids)
        self.assertEqual(self.store.sessions(), [])
        self.device = self.issue(ids)
        self.policy()
        self.connect(ids=ids)
        self.transfer()
        self.grants.revoke(self.device)
        self.desk.handle('disconnect', {})
        row, = self.store.sessions()
        self.assertEqual(row['state'], 'settled')
        self.assertGreater(row['total_bytes'], 0)
        self.denied('device_denied', ids=ids)

    def test_guest_suspended_and_existing_provider_limits(self):
        self.policy(limit_source='guest_lab_telemetry')
        self.denied('device_denied')
        self.policy()
        self.store.revoke_device(self.device, suspend=True, confirm=True)
        self.denied('device_denied')
        self.policy()
        self.desk.handle('provider-budget', dict(storage='session', provider='Synthetic', period='day',
                                                 limit_bytes=0, confirm=True))
        self.denied('budget_exhausted')
        self.assertEqual(self.store.sessions(), [])

    def test_conflict_and_bind_failure_release_private_holds(self):
        self.policy()
        self.store.start_session(self.device, 'ses_existing')
        self.denied('busy')
        self.store.end_session('ses_existing')
        with patch.object(personal_gateway, 'PersonalListener', side_effect=OSError):
            with self.assertRaises(OSError):
                self.connect()
        self.assertEqual(self.store.sessions(state='open'), [])
        self.assertEqual(len(self.store.sessions(state='incomplete')), 1)
        self.assertFalse(any('reserved_bytes' in row for row in self.desk.handle('list', {})['items']))
        self.connect()
        self.transfer()
        self.desk.close()
        self.assertGreater(self.store.check_access(self.device)['accounted_bytes'], 0)

    def test_atomic_claim_across_independent_stores(self):
        self.policy()
        barrier = threading.Barrier(2)

        def claim(number):
            store = device_usage.DeviceUsageStore(self.home)
            barrier.wait(timeout=5)
            try:
                store.start_session(self.device, f'ses_parallel{number}', source_kind='local_gateway',
                                    require_access=True)
            except VpnError as exc:
                return exc.code
            return 'claimed'

        with ThreadPoolExecutor(max_workers=2) as workers:
            self.assertCountEqual(workers.map(claim, (1, 2)), ['claimed', 'session_already_open'])
        self.assertEqual(len(self.store.sessions(state='open')), 1)
        self.denied('busy')

    def test_shutdown_retry_does_not_duplicate_either_ledger(self):
        self.policy()
        self.connect()
        self.transfer()
        listener = self.desk.listener
        with patch.object(listener, 'close'):
            with self.assertRaisesRegex(personal.PersonalError, '^busy$'):
                self.desk.handle('disconnect', {})
        self.assertEqual(len(self.store.sessions(state='open')), 1)
        with patch.object(device_usage.DeviceUsageStore, 'end_session', side_effect=OSError('private-pass')):
            with self.assertRaisesRegex(personal.PersonalError, '^device_usage_unavailable$'):
                self.desk.handle('disconnect', {})
        self.assertFalse(listener.thread.is_alive())
        self.denied('device_usage_unavailable')
        result = self.desk.handle('disconnect', {})
        row, = self.store.sessions()
        self.assertEqual(row['state'], 'settled')
        self.assertEqual(row['total_bytes'], listener.total_bytes())
        self.assertEqual(row['total_bytes'], sum(item['traffic_bytes'] for item in result['items']))

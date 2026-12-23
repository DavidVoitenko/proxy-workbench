"""Unit and HTTP route tests for provider-trial cost calculation and anonymized JSON export."""
import asyncio
from decimal import Decimal
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base import file_vault, secrets
from proxy_workbench.proxies.own import desk as personal, check as personal_check, history as personal_history
from proxy_workbench.proxies.providers import report as provider_report, trial as provider_trial
from proxy_workbench.desktop.updates import version_notice
from proxy_workbench.proxies.own.desk import PersonalError
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture


HTTPS_TARGET = 'https://qa.invalid/ready'
LOGIN = 'synthetic-login'
PASSWORD = 'non-secret-marker'
PROXY_HOST = 'owned.invalid'
NO_LEAK_MARKERS = (HTTPS_TARGET, 'qa.invalid', PROXY_HOST, LOGIN, PASSWORD, 'private-note', '192.0.2.1')

EXPORT_KEYS = {
    'schema', 'state', 'sample', 'provider_count', 'comparable', 'incomplete',
    'insufficient_cells', 'cost_basis', 'has_rates', 'progress', 'providers', 'reliability',
}
PROVIDER_EXPORT_KEYS = {
    'alias', 'order', 'accesses', 'observations', 'shortfall', 'insufficient', 'truncated',
    'checks', 'passed', 'unknown', 'success_rate', 'errors', 'latency_ms', 'traffic_bytes',
    'rate_usd_per_gb', 'cost_usd', 'cost_per_success_usd',
}
RELIABILITY_EXPORT_KEYS = {
    'schema', 'method', 'confidence', 'metric', 'denominator', 'independence', 'rows', 'comparisons',
}
RELIABILITY_ROW_KEYS = {'alias', 'order', 'checks', 'passed', 'interval', 'warnings'}
RELIABILITY_COMP_KEYS = {'a', 'b', 'status', 'higher', 'reasons', 'cautions'}


class Clock:
    def __init__(self, now=None):
        self.now = time.time() if now is None else now

    def __call__(self):
        return self.now


class TrialCostTest(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=secrets.MemoryVault)
        self.addCleanup(self.desk.close)
        self.clock = Clock()
        self.desk.trial.clock = self.clock
        self.desk.trial.monotonic = self.clock
        self.requests = []
        self.port_replies = {}
        self.default_reply = (200, b'ok')
        self.enterContext(patch.object(personal_check, 'resolve_address', return_value='192.0.2.1'))

        def client(endpoint, address, auth, config):
            port = endpoint.port

            def respond(request):
                self.requests.append((port, str(request.url)))
                queue = self.port_replies.get(port)
                if queue:
                    code, body = queue.pop(0)
                else:
                    code, body = self.default_reply
                headers = {}
                if isinstance(code, tuple):
                    code, headers = code
                return httpx.Response(code, content=body, headers=headers)

            return httpx.AsyncClient(transport=httpx.MockTransport(respond), trust_env=False)

        self.enterContext(patch.object(personal_check, 'private_client', side_effect=client))

    def _assert_no_leaks(self, payload, *, extra_markers=()):
        text = json.dumps(payload)
        for marker in (*NO_LEAK_MARKERS, *extra_markers):
            self.assertNotIn(marker, text)
        for item in self.desk.handle('list', {})['items']:
            self.assertNotIn(item['id'], text)

    def add_accounts(self, provider, count, storage='session', *, offset=0):
        ports = [8400 + offset + i for i in range(count)]
        lines = [f'{PROXY_HOST}:{port}:{LOGIN}{offset + i}:{PASSWORD}' for i, port in enumerate(ports)]
        ticket = self.desk.handle('preview', dict(text='\n'.join(lines)))['ticket']
        before = {row['id'] for row in self.desk.handle('list', {})['items']}
        result = self.desk.handle('import', dict(
            ticket=ticket,
            storage=storage,
            provider=provider,
            note='private-note',
        ))
        ids = [row['id'] for row in result['items'] if row['id'] not in before]
        return ids, ports

    def save_profile(self, storage='session', *, target=HTTPS_TARGET, name='trial-profile', contains=None):
        body = dict(
            storage=storage,
            name=name,
            target=target,
            expected_status=200,
            interval_min=0,
        )
        if contains is not None:
            body['contains'] = contains
        result = self.desk.handle('profile-save', body)
        return next(p['id'] for p in result['profiles'] if p['storage'] == storage and p['name'] == name)

    def trial(self, **body):
        res = self.desk.handle('provider-trial', body)
        self._assert_no_leaks(res)
        return res

    def run_trial(self, providers, *, storage='session', profile_id=None, sample=2):
        if profile_id is None:
            profile_id = self.save_profile(storage)
        preview = self.trial(
            action='preview',
            storage=storage,
            providers=providers,
            profile_id=profile_id,
            sample=sample,
        )
        self.assertTrue(preview['ready'])
        started = self.trial(
            action='start',
            ticket=preview['ticket'],
            selection_digest=preview['selection_digest'],
            confirm=True,
        )
        if self.desk.worker is not None:
            self.desk.worker.join(5)
        self.assertFalse(self.desk.running)
        return profile_id, started['trial_id'], self.trial(action='status')

    def test_snapshot_is_immutable_and_old_trimmed_history_does_not_affect_trial(self):
        ids, _ = self.add_accounts('Alpha', 1)
        self.add_accounts('Beta', 1, offset=10)
        conn = self.desk._db['session']
        with conn:
            for i in range(personal_history.MAX_HISTORY + 1):
                personal_history.record(conn, ids[0], 1, HTTPS_TARGET, 'passed', 1,
                                        self.clock() - 7200 + i, traffic_bytes=99999)
        self.assertIsNotNone(conn.execute('SELECT trimmed_at FROM personal_history').fetchone()[0])
        _, trial_id, done = self.run_trial(['Alpha', 'Beta'], sample=1)
        # A local API consumer may format or augment its own response.
        done['results']['rows'][0]['traffic_bytes'] = 99999
        done['results']['reliability']['rows'][0]['warnings'].clear()
        for action in ('cost', 'export'):
            result = self.trial(action=action, trial_id=trial_id, rates={'Alpha': 5})
            output = result if action == 'cost' else result['export']
            row = output['rows' if action == 'cost' else 'providers'][0]
            self.assertEqual(row['traffic_bytes'], 2)
            self.assertEqual(row['cost_usd'], 0.00000001)
            self.assertFalse(output['incomplete'])
        self.assertIn('few_checks', output['reliability']['rows'][0]['warnings'])

    def _assert_closed_snapshot_unavailable(self, close_connection):
        self.add_accounts('Alpha', 1)
        self.add_accounts('Beta', 1, offset=10)
        _, trial_id, _ = self.run_trial(['Alpha', 'Beta'], sample=1)
        store = self.desk._db['session'] if close_connection else self.desk._session
        store.close()
        for action in ('cost', 'export'):
            with self.assertRaisesRegex(PersonalError, 'stale_trial'):
                self.desk.handle('provider-trial', dict(action=action, trial_id=trial_id))
        self.assertIsNone(self.desk.handle('provider-trial', {})['results'])

    def test_closed_session_rejects_snapshot_reads(self):
        self._assert_closed_snapshot_unavailable(close_connection=False)

    def test_closed_connection_rejects_snapshot_reads(self):
        self._assert_closed_snapshot_unavailable(close_connection=True)

    def test_partial_and_failed_backoff_only_charge_committed_bodies(self):
        _, a_ports = self.add_accounts('Alpha', 1)
        self.add_accounts('Beta', 1, offset=10)
        self.default_reply = ((429, {'Retry-After': '60'}), b'unread-body')
        self.port_replies = {a_ports[0]: [(200, b'123456789')]}
        for first_ok in (True, False):
            with self.subTest(first_ok=first_ok):
                self.clock.now = time.time() + (1 if first_ok else 3600)
                _, trial_id, done = self.run_trial(['Alpha', 'Beta'], sample=1)
                self.assertEqual(done['state'], 'partial' if first_ok else 'failed')
                for action in ('cost', 'export'):
                    res = self.trial(action=action, trial_id=trial_id, rates={'Alpha': 5, 'Beta': 5})
                    output = res if action == 'cost' else res['export']
                    rows = output['rows' if action == 'cost' else 'providers']
                    self.assertTrue(output['incomplete'])
                    self.assertEqual([r['traffic_bytes'] for r in rows], [9 if first_ok else 0, 0])
                    self.assertEqual([r['cost_usd'] for r in rows], [0.000000045 if first_ok else None, None])

    def test_exact_cost_mixed_errors_zero_successes_and_no_persistence(self):
        a_ids, a_ports = self.add_accounts('Alpha', 2, offset=0)
        b_ids, b_ports = self.add_accounts('Beta', 2, offset=10)
        c_ids, c_ports = self.add_accounts('Gamma', 2, offset=20)
        profile_id = self.save_profile('session', contains='OK-BODY')

        # Seed huge older history in session store to prove zero cross-contamination.
        old_stamp = self.clock() - 7200
        conn = self.desk._db['session']
        with conn:
            for item in self.desk.handle('list', {})['items']:
                personal_history.record(conn, item['id'], item['revision'],
                                        dict(url=HTTPS_TARGET, statuses=[200], contains='OK-BODY'),
                                        'passed', 5.0, old_stamp, traffic_bytes=200000)

        self.port_replies = {
            a_ports[0]: [(200, b'OK-BODY' + b'a' * 93)],
            a_ports[1]: [(200, b'b' * 50)],
            b_ports[0]: [(200, b'c' * 40)],
            b_ports[1]: [(403, b'd' * 60)],
            c_ports[0]: [(200, b'OK-BODY' + b'e' * 93)],
            c_ports[1]: [(200, b'OK-BODY' + b'f' * 93)],
        }

        _, trial_id, done = self.run_trial(['Alpha', 'Beta', 'Gamma'], profile_id=profile_id, sample=2)
        self.assertEqual(done['state'], 'completed')
        self.assertEqual(len(self.requests), 6)

        # Confirm the trial results contain only this run's traffic, not the 200000-byte history.
        by_name = {row['provider']: row for row in done['results']['rows']}
        self.assertEqual(by_name['Alpha']['traffic_bytes'], 150)
        self.assertEqual(by_name['Alpha']['passed'], 1)
        self.assertEqual(by_name['Beta']['traffic_bytes'], 40)
        self.assertEqual(by_name['Beta']['passed'], 0)
        self.assertEqual(by_name['Gamma']['traffic_bytes'], 200)
        self.assertEqual(by_name['Gamma']['passed'], 2)

        # Later manual checks and rotate/delete must not alter cost calculation.
        self.clock.now += 60
        self.default_reply = (200, b'z' * 50000)
        self.desk.handle('check', dict(ids=[a_ids[0], b_ids[0]], target=HTTPS_TARGET, expected_status=200))
        self.desk.worker.join(5)
        self.desk.handle('rotate', dict(ids=[a_ids[1]], password='new-password'))
        self.desk.handle('delete', dict(ids=[c_ids[1]]))

        calls_before = len(self.requests)
        cost = self.trial(
            action='cost',
            trial_id=trial_id,
            storage='session',
            rates={'Alpha': '12.3456789', 'Beta': 10, 'Gamma': '0'},
        )
        # Zero new proxy requests and zero persistence of rates into status/results.
        self.assertEqual(len(self.requests), calls_before)
        self.assertEqual(cost['schema'], 'provider-trial/1')
        self.assertEqual(cost['action'], 'cost')
        self.assertEqual(cost['trial_id'], trial_id)
        self.assertEqual(cost['state'], 'completed')
        self.assertEqual(cost['cost_basis'], 'response_bodies_only')
        self.assertFalse(cost['incomplete'])

        expected_alpha_rate = Decimal('12.345679')
        rows = {row['provider']: row for row in cost['rows']}
        self.assertEqual(rows['Alpha']['rate_usd_per_gb'], float(expected_alpha_rate))
        self.assertEqual(rows['Alpha']['cost_usd'], provider_report._cost(150, expected_alpha_rate, 1))
        self.assertEqual(rows['Alpha']['cost_per_success_usd'], provider_report._cost(150, expected_alpha_rate, 1))

        self.assertEqual(rows['Beta']['rate_usd_per_gb'], 10.0)
        self.assertEqual(rows['Beta']['cost_usd'], provider_report._cost(40, Decimal(10), 1))
        self.assertIsNone(rows['Beta']['cost_per_success_usd'])

        self.assertEqual(rows['Gamma']['rate_usd_per_gb'], 0.0)
        self.assertEqual(rows['Gamma']['cost_usd'], 0.0)
        self.assertEqual(rows['Gamma']['cost_per_success_usd'], 0.0)

        # Partial rates (only Alpha supplied) leave Beta/Gamma null.
        partial_cost = self.trial(action='cost', trial_id=trial_id, rates={'Alpha': '5'})
        prows = {row['provider']: row for row in partial_cost['rows']}
        self.assertEqual(prows['Alpha']['rate_usd_per_gb'], 5.0)
        self.assertIsNone(prows['Beta']['rate_usd_per_gb'])
        self.assertIsNone(prows['Beta']['cost_usd'])

        # Status snapshot remains unmutated and has no rates persisted.
        status_after = self.trial(action='status')
        for row in status_after['results']['rows']:
            self.assertNotIn('rate_usd_per_gb', row)
            self.assertNotIn('cost_usd', row)
            self.assertNotIn('cost_per_success_usd', row)

        # Zero-byte responses yield None costs even when a positive rate is provided.
        plain_profile = self.save_profile('session', target='https://qa.invalid/empty', name='empty-profile')
        self.default_reply = (200, b'')
        self.port_replies.clear()
        self.clock.now = time.time() + 1
        _, zero_id, zero_done = self.run_trial(['Alpha', 'Beta'], profile_id=plain_profile, sample=1)
        self.assertEqual(zero_done['state'], 'completed')
        zero_cost = self.trial(action='cost', trial_id=zero_id, rates={'Alpha': '5', 'Beta': '10'})
        for row in zero_cost['rows']:
            self.assertEqual(row['traffic_bytes'], 0)
            self.assertEqual(row['passed'], 1)
            self.assertIsNone(row['cost_usd'])
            self.assertIsNone(row['cost_per_success_usd'])

        # No rates file created in data directory.
        files = {p.name for p in self.home.iterdir()}
        self.assertFalse(any('rate' in name or 'trial' in name for name in files))

    def test_validation_and_state_rejections(self):
        # Idle state -> stale_trial
        with self.assertRaisesRegex(PersonalError, 'stale_trial'):
            self.trial(action='cost', trial_id='missing')
        with self.assertRaisesRegex(PersonalError, 'stale_trial'):
            self.trial(action='export', trial_id='missing')

        a_ids, _ = self.add_accounts('Alpha', 2, offset=0)
        self.add_accounts('Beta', 2, offset=10)
        profile_id = self.save_profile('session')

        # While trial is running -> busy
        entered = threading.Event()
        release = threading.Event()

        async def slow_check(store, access, endpoint, config, limiter, rules):
            entered.set()
            while not release.is_set():
                await asyncio.sleep(0.005)
            return 'passed', 5.0, None, 'passed', 64, None

        preview = self.trial(action='preview', storage='session', providers=['Alpha', 'Beta'],
                             profile_id=profile_id, sample=1)
        with patch.object(personal_check, 'check_one', slow_check):
            started = self.trial(action='start', ticket=preview['ticket'], confirm=True)
            self.assertTrue(entered.wait(3))
            with self.assertRaisesRegex(PersonalError, 'busy'):
                self.trial(action='cost', trial_id=started['trial_id'], rates={'Alpha': 1})
            with self.assertRaisesRegex(PersonalError, 'busy'):
                self.trial(action='export', trial_id=started['trial_id'])
            release.set()
            self.desk.worker.join(5)

        first_id = started['trial_id']

        # Input validations
        bad_bodies = [
            (dict(action='cost'), 'invalid_request'),
            (dict(action='cost', trial_id=None), 'invalid_request'),
            (dict(action='cost', trial_id=''), 'invalid_request'),
            (dict(action='cost', trial_id=first_id, extra=1), 'invalid_request'),
            (dict(action='cost', trial_id=first_id, storage='system'), 'select_storage'),
            (dict(action='cost', trial_id=first_id, storage='file'), 'vault_locked'),
            (dict(action='cost', trial_id=first_id, rates='bad'), 'invalid_rates'),
            (dict(action='cost', trial_id=first_id, rates=['1']), 'invalid_rates'),
            (dict(action='cost', trial_id=first_id, rates={'Unknown': 1}), 'invalid_rates'),
            (dict(action='cost', trial_id=first_id, rates={'Alpha': -1}), 'invalid_rates'),
            (dict(action='cost', trial_id=first_id, rates={'Alpha': 100001}), 'invalid_rates'),
            (dict(action='cost', trial_id=first_id, rates={'Alpha': '0.00000001'}), 'invalid_rates'),
            (dict(action='cost', trial_id=first_id, rates={'Alpha': float('nan')}), 'invalid_rates'),
            (dict(action='cost', trial_id=first_id, rates={'Alpha': True}), 'invalid_rates'),
            (dict(action='cost', trial_id=first_id, rates={'Alpha': 1, ' Alpha': 2}), 'invalid_rates'),
            (dict(action='export', trial_id=first_id, rates={'Alpha': 'bad'}), 'invalid_rates'),
        ]
        for body, code in bad_bodies:
            with self.subTest(body=body):
                with self.assertRaisesRegex(PersonalError, code):
                    self.desk.handle('provider-trial', body)

        # Unrelated manual check running -> busy
        m_entered = threading.Event()
        m_release = threading.Event()

        async def slow_manual(store, access, endpoint, config, limiter, rules):
            m_entered.set()
            while not m_release.is_set():
                await asyncio.sleep(0.005)
            return 'passed', 5.0, None, 'passed', 64, None

        with patch.object(personal_check, 'check_one', slow_manual):
            self.desk.handle('check', dict(ids=[a_ids[0]], target=HTTPS_TARGET))
            self.assertTrue(m_entered.wait(3))
            with self.assertRaisesRegex(PersonalError, 'busy'):
                self.trial(action='cost', trial_id=first_id, rates={'Alpha': 1})
            with self.assertRaisesRegex(PersonalError, 'busy'):
                self.trial(action='export', trial_id=first_id)
            m_release.set()
            self.desk.worker.join(5)

        # Second trial invalidates first trial_id
        self.clock.now = time.time() + 1
        _, second_id, _ = self.run_trial(['Alpha', 'Beta'], profile_id=profile_id, sample=1)
        self.assertNotEqual(first_id, second_id)
        with self.assertRaisesRegex(PersonalError, 'stale_trial'):
            self.trial(action='cost', trial_id=first_id, rates={'Alpha': 1})
        with self.assertRaisesRegex(PersonalError, 'stale_trial'):
            self.trial(action='export', trial_id=first_id)

        # Swapping session store invalidates session trial
        self.desk._db['session'].close()
        self.desk._db['session'] = personal._connect(':memory:')
        with self.assertRaisesRegex(PersonalError, 'stale_trial'):
            self.trial(action='cost', trial_id=second_id, rates={'Alpha': 1})
        with self.assertRaisesRegex(PersonalError, 'stale_trial'):
            self.trial(action='export', trial_id=second_id)

    @unittest.skipUnless(file_vault.supported(), 'encrypted file vault is unavailable')
    def test_file_vault_lock_and_storage_mismatch_reject_cost_and_export(self):
        phrase = 'synthetic file passphrase'
        self.desk.handle('vault-create', dict(password=phrase, confirm=True))
        self.add_accounts('Alpha', 1, storage='file', offset=0)
        self.add_accounts('Beta', 1, storage='file', offset=10)
        profile_id, trial_id, done = self.run_trial(['Alpha', 'Beta'], storage='file', sample=1)
        self.assertEqual(done['state'], 'completed')

        # Mismatched storage ('session') against 'file' run -> stale_trial
        with self.assertRaisesRegex(PersonalError, 'stale_trial'):
            self.trial(action='cost', trial_id=trial_id, storage='session', rates={'Alpha': 1})

        # Valid cost while unlocked
        ok = self.trial(action='cost', trial_id=trial_id, storage='file', rates={'Alpha': 2})
        self.assertEqual(ok['rows'][0]['rate_usd_per_gb'], 2.0)

        # Lock -> vault_locked, and remains vault_locked after re-unlock
        self.desk.handle('vault-lock', {})
        with self.assertRaisesRegex(PersonalError, 'vault_locked'):
            self.trial(action='cost', trial_id=trial_id, rates={'Alpha': 2})
        with self.assertRaisesRegex(PersonalError, 'vault_locked'):
            self.trial(action='export', trial_id=trial_id)

        self.desk.handle('vault-unlock', dict(password=phrase))
        with self.assertRaisesRegex(PersonalError, 'vault_locked'):
            self.trial(action='cost', trial_id=trial_id, rates={'Alpha': 2})
        with self.assertRaisesRegex(PersonalError, 'vault_locked'):
            self.trial(action='export', trial_id=trial_id)

    def test_anonymized_export_allowlist_without_and_with_rates_and_incomplete_flag(self):
        _, a_ports = self.add_accounts('VendorOneSecret', 2, offset=0)
        _, b_ports = self.add_accounts('VendorTwoSecret', 2, offset=10)
        self.port_replies = {
            a_ports[0]: [(200, b'OK-BODY' + b'x' * 193)],
            a_ports[1]: [(200, b'OK-BODY' + b'y' * 293)],
            b_ports[0]: [(200, b'z' * 100)],
            b_ports[1]: [(200, b'w' * 100)],
        }
        profile_id = self.save_profile('session', contains='OK-BODY')
        _, trial_id, done = self.run_trial(['VendorOneSecret', 'VendorTwoSecret'], profile_id=profile_id, sample=2)
        self.assertEqual(done['state'], 'completed')

        # Export without rates
        res_no_rates = self.trial(action='export', trial_id=trial_id)
        self.assertEqual(res_no_rates['filename'], 'provider-trial-anonymized.json')
        exp = res_no_rates['export']
        self.assertEqual(set(exp), EXPORT_KEYS)
        self.assertEqual(exp['schema'], 'provider-trial-export/1')
        self.assertEqual(exp['state'], 'completed')
        self.assertFalse(exp['incomplete'])
        self.assertFalse(exp['has_rates'])
        self.assertEqual(exp['cost_basis'], 'response_bodies_only')
        self.assertEqual(exp['provider_count'], 2)
        self.assertEqual([p['alias'] for p in exp['providers']], ['provider-1', 'provider-2'])
        self.assertEqual([p['order'] for p in exp['providers']], [1, 2])
        for entry in exp['providers']:
            self.assertEqual(set(entry), PROVIDER_EXPORT_KEYS)
            self.assertIsNone(entry['rate_usd_per_gb'])
            self.assertIsNone(entry['cost_usd'])
            self.assertIsNone(entry['cost_per_success_usd'])

        rel = exp['reliability']
        self.assertEqual(set(rel), RELIABILITY_EXPORT_KEYS)
        self.assertEqual([r['alias'] for r in rel['rows']], ['provider-1', 'provider-2'])
        for r in rel['rows']:
            self.assertEqual(set(r), RELIABILITY_ROW_KEYS)
        for comp in rel['comparisons']:
            self.assertEqual(set(comp), RELIABILITY_COMP_KEYS)
            self.assertIn(comp['a'], ('provider-1', 'provider-2'))
            self.assertIn(comp['b'], ('provider-1', 'provider-2'))

        # Strictly no provider names, profile_id, trial_id, storage, or sensitive markers in export payload
        self._assert_no_leaks(
            exp,
            extra_markers=('VendorOneSecret', 'VendorTwoSecret', profile_id, trial_id, 'session'),
        )

        # Export with rates
        res_with_rates = self.trial(
            action='export',
            trial_id=trial_id,
            rates={'VendorOneSecret': '4', 'VendorTwoSecret': '8'},
        )
        exp_r = res_with_rates['export']
        self.assertTrue(exp_r['has_rates'])
        p1, p2 = exp_r['providers']
        self.assertEqual(p1['traffic_bytes'], 500)
        self.assertEqual(p1['rate_usd_per_gb'], 4.0)
        self.assertEqual(p1['cost_usd'], provider_report._cost(500, Decimal(4), 1))
        self.assertEqual(p1['cost_per_success_usd'], provider_report._cost(500, Decimal(4), 2))
        self.assertEqual(p2['traffic_bytes'], 200)
        self.assertEqual(p2['passed'], 0)
        self.assertEqual(p2['cost_usd'], provider_report._cost(200, Decimal(8), 1))
        self.assertIsNone(p2['cost_per_success_usd'])
        self._assert_no_leaks(
            exp_r,
            extra_markers=('VendorOneSecret', 'VendorTwoSecret', profile_id, trial_id, 'session'),
        )

        # Incomplete (stopped) trial sets incomplete=True in both cost and export
        entered = threading.Event()
        release = threading.Event()

        async def slow_check(store, access, endpoint, config, limiter, rules):
            entered.set()
            while not release.is_set():
                await asyncio.sleep(0.005)
            return 'passed', 5.0, None, 'passed', 64, None

        self.clock.now = time.time() + 1
        preview2 = self.trial(action='preview', storage='session',
                              providers=['VendorOneSecret', 'VendorTwoSecret'],
                              profile_id=profile_id, sample=2)
        self.assertTrue(preview2['ready'])
        with patch.object(personal_check, 'check_one', slow_check):
            s2 = self.trial(action='start', ticket=preview2['ticket'], confirm=True)
            self.assertTrue(entered.wait(3))
            self.trial(action='stop', trial_id=s2['trial_id'])
            release.set()
            self.desk.worker.join(5)
        stopped_cost = self.trial(action='cost', trial_id=s2['trial_id'], rates={'VendorOneSecret': 1})
        self.assertTrue(stopped_cost['incomplete'])
        stopped_export = self.trial(action='export', trial_id=s2['trial_id'])
        self.assertEqual(stopped_export['export']['state'], 'stopped')
        self.assertTrue(stopped_export['export']['incomplete'])
        self._assert_no_leaks(
            stopped_export['export'],
            extra_markers=('VendorOneSecret', 'VendorTwoSecret', profile_id, s2['trial_id'], 'session'),
        )

    def test_authenticated_local_http_route_cost_and_export(self):
        with patch.object(version_notice.VersionNotice, 'start'):
            server = ServerFixture(self.home)
        self.addCleanup(server.close)
        desk = server.app.personal
        desk._factory = lambda: None
        for idx, name in enumerate(('Alpha', 'Beta')):
            text = '\n'.join(f'{PROXY_HOST}:{8500 + idx * 10 + i}:{LOGIN}{idx}{i}:{PASSWORD}' for i in range(1))
            ticket = desk.handle('preview', {'text': text})['ticket']
            desk.handle('import', dict(ticket=ticket, storage='session', provider=name, note='private-note'))
        pid = desk.handle('profile-save', dict(
            storage='session', name='route-https', target=HTTPS_TARGET, expected_status=200, interval_min=0,
        ))['profiles'][0]['id']

        url = '/api/personal/provider-trial'
        preview = server.client.post(url, json=dict(
            action='preview', storage='session', providers=['Alpha', 'Beta'], profile_id=pid, sample=1,
        )).json()
        started = server.client.post(url, json=dict(
            action='start', ticket=preview['ticket'], selection_digest=preview['selection_digest'], confirm=True,
        )).json()
        if desk.worker is not None:
            desk.worker.join(5)

        tid = started['trial_id']
        cost_resp = server.client.post(url, json=dict(action='cost', trial_id=tid, rates={'Alpha': '5', 'Beta': '10'}))
        self.assertEqual(cost_resp.status_code, 200)
        self.assertEqual(cost_resp.json()['action'], 'cost')

        export_resp = server.client.post(url, json=dict(action='export', trial_id=tid))
        self.assertEqual(export_resp.status_code, 200)
        exp = export_resp.json()['export']
        self.assertEqual(exp['schema'], 'provider-trial-export/1')
        self.assertNotIn('Alpha', json.dumps(exp))
        self.assertNotIn(pid, json.dumps(exp))

        bad_rate = server.client.post(url, json=dict(action='cost', trial_id=tid, rates={'Alpha': -5}))
        self.assertEqual((bad_rate.status_code, bad_rate.json()['code']), (400, 'invalid_rates'))

        stale = server.client.post(url, json=dict(action='cost', trial_id='stale-id'))
        self.assertEqual((stale.status_code, stale.json()['code']), (409, 'stale_trial'))


if __name__ == '__main__':
    unittest.main()

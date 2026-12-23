"""Real desk.handle('check') launch cost, admission semantics, and limit-change tests for provider_trial."""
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
from proxy_workbench.proxies.own.desk import PersonalError
from tests.support.offline_guard import offline_network


from tests.proxies.providers.test_provider_trial_scaling import (
    HTTPS_TARGET, _Clock, _seed_accounts, _seed_budgets, _seed_history,
)


class ProviderTrialLaunchCostTest(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=secrets.MemoryVault)
        self.addCleanup(self.desk.close)
        self.clock = _Clock()
        self.desk.trial.clock = self.clock
        self.desk.trial.monotonic = self.clock

    def _save_profiles(self, storage='session', count=3, interval_min=0):
        pids = []
        for k in range(count):
            res = self.desk.handle('profile-save', dict(
                storage=storage,
                name=f'prof-{k:02d}',
                target=f'https://qa.invalid/p{k}',
                expected_status=200,
                interval_min=interval_min,
            ))
            pids.append(next(p['id'] for p in res['profiles'] if p['name'] == f'prof-{k:02d}'))
        return pids

    def _measure_launch(self, fn):
        sess_conn = self.desk._db['session']
        sys_conn = self.desk._db.get('system')
        counts = dict(
            summary=0,
            event=0,
            loads=0,
            public=0,
            sess_sql=0,
            sys_sql=0,
            worker_starts=0,
        )
        orig_summary = personal_history.summary
        orig_event = personal_history._event
        orig_loads = json.loads
        orig_public = personal._public

        def count_summary(*args, **kwargs):
            # Count full-store summaries separately. Targeted history
            # reads must scale only with the chosen IDs, checked below.
            if kwargs.get('access_ids') is None:
                counts['summary'] += 1
            return orig_summary(*args, **kwargs)

        def count_event(*args, **kwargs):
            counts['event'] += 1
            return orig_event(*args, **kwargs)

        def count_loads(*args, **kwargs):
            counts['loads'] += 1
            return orig_loads(*args, **kwargs)

        def count_public(*args, **kwargs):
            counts['public'] += 1
            return orig_public(*args, **kwargs)

        def record_thread_start(thread_self):
            counts['worker_starts'] += 1

        sess_conn.set_trace_callback(lambda _sql: counts.__setitem__('sess_sql', counts['sess_sql'] + 1))
        if sys_conn is not None:
            sys_conn.set_trace_callback(lambda _sql: counts.__setitem__('sys_sql', counts['sys_sql'] + 1))
        try:
            with patch.object(personal_history, 'summary', side_effect=count_summary), \
                 patch.object(personal_history, '_event', side_effect=count_event), \
                 patch.object(json, 'loads', side_effect=count_loads), \
                 patch.object(personal, '_public', side_effect=count_public), \
                 patch.object(threading.Thread, 'start', autospec=True, side_effect=record_thread_start):
                result = fn()
        finally:
            sess_conn.set_trace_callback(None)
            if sys_conn is not None:
                sys_conn.set_trace_callback(None)
        return result, counts

    def test_start_launch_work_does_not_scale_with_unrelated_records(self):
        providers = [f'Prov{p}' for p in range(5)]
        _seed_accounts(self.desk, 'session', [(p, 20) for p in providers], offset_start=0)
        _seed_accounts(self.desk, 'session', [(f'Other{p}', 100) for p in range(2)], offset_start=500)
        _seed_accounts(self.desk, 'system', [(f'SysProv{p}', 100) for p in range(5)], offset_start=2000)

        pids = self._save_profiles('session', count=3, interval_min=0)
        target_pid = pids[0]
        now = self.clock()
        sess_conn = self.desk._db['session']
        sys_conn = self.desk._db['system']
        _seed_history(sess_conn, pids, now, events_per_row=32)
        _seed_history(sys_conn, pids, now, events_per_row=32)
        _seed_budgets(sess_conn, 50, now)

        preview_small = self.desk.handle('provider-trial', dict(
            action='preview', storage='session', providers=providers, profile_id=target_pid, sample=10,
        ))
        self.assertTrue(preview_small['ready'])
        selected_small = list(self.desk.trial._pending['selected_ids'])

        res_small, counts_small = self._measure_launch(
            lambda: self.desk.handle('provider-trial', dict(
                action='start',
                ticket=preview_small['ticket'],
                selection_digest=preview_small['selection_digest'],
                confirm=True,
            ))
        )
        self.assertEqual(res_small['progress']['total'], 50)
        self.assertEqual(counts_small['worker_starts'], 1)
        self.assertEqual(list(self.desk._check_queue.pending['prov0'])[-1]['id'], selected_small[-5])

        # Reset run state without intercepting handle/SQL and grow unrelated entries in both stores.
        self.desk.worker = None
        self.desk._check_queue = None
        self.desk.trial._run = None

        _seed_accounts(self.desk, 'session', [(f'Other{p}', 100) for p in range(2, 12)], offset_start=700)
        _seed_accounts(self.desk, 'system', [(f'SysProv{p}', 100) for p in range(5, 10)], offset_start=3000)
        _seed_history(sess_conn, pids, now, events_per_row=32, only_missing=True)
        _seed_history(sys_conn, pids, now, events_per_row=32, only_missing=True)

        preview_large = self.desk.handle('provider-trial', dict(
            action='preview', storage='session', providers=providers, profile_id=target_pid, sample=10,
        ))
        self.assertTrue(preview_large['ready'])

        res_large, counts_large = self._measure_launch(
            lambda: self.desk.handle('provider-trial', dict(
                action='start',
                ticket=preview_large['ticket'],
                selection_digest=preview_large['selection_digest'],
                confirm=True,
            ))
        )
        self.assertEqual(res_large['progress']['total'], 50)
        self.assertEqual(counts_large['worker_starts'], 1)

        # desk.handle('check') must not rescan full-store history or unrelated records.
        detail = f'small={counts_small} large={counts_large}'
        self.assertEqual(counts_small['summary'], 0, detail)
        # Both preview confirmation and the ordinary desk check independently
        # validate the selected rows. Neither may read unrelated histories.
        self.assertEqual(counts_small['public'], 2 * len(selected_small), detail)
        self.assertEqual(counts_small['event'], 2 * 32 * len(selected_small), detail)
        self.assertEqual(counts_large, counts_small, detail)

    def test_direct_check_launch_work_does_not_scale_with_unrelated_records(self):
        selected_map = _seed_accounts(self.desk, 'session', [('Alpha', 5), ('Beta', 5)], offset_start=0)
        _seed_accounts(self.desk, 'session', [(f'Other{p}', 100) for p in range(2)], offset_start=500)
        _seed_accounts(self.desk, 'system', [(f'SysProv{p}', 100) for p in range(2)], offset_start=2000)

        pids = self._save_profiles('session', count=2, interval_min=0)
        now = self.clock()
        sess_conn = self.desk._db['session']
        sys_conn = self.desk._db['system']
        _seed_history(sess_conn, pids, now, events_per_row=32)
        _seed_history(sys_conn, pids, now, events_per_row=32)

        selected_ids = selected_map['Alpha'] + selected_map['Beta']
        check_body = dict(ids=selected_ids, target=f'https://qa.invalid/p0', expected_status=200, interval_min=0)

        started_small, counts_small = self._measure_launch(
            lambda: self.desk.handle('check', dict(check_body))
        )
        self.assertEqual(started_small, dict(started=True))
        self.assertEqual(counts_small['worker_starts'], 1)

        self.desk.worker = None
        self.desk._check_queue = None

        _seed_accounts(self.desk, 'session', [(f'Other{p}', 100) for p in range(2, 10)], offset_start=700)
        _seed_accounts(self.desk, 'system', [(f'SysProv{p}', 100) for p in range(2, 6)], offset_start=3000)
        _seed_history(sess_conn, pids, now, events_per_row=32, only_missing=True)
        _seed_history(sys_conn, pids, now, events_per_row=32, only_missing=True)

        started_large, counts_large = self._measure_launch(
            lambda: self.desk.handle('check', dict(check_body))
        )
        self.assertEqual(started_large, dict(started=True))
        self.assertEqual(counts_large['worker_starts'], 1)

        detail = f'small={counts_small} large={counts_large}'
        self.assertEqual(counts_small['summary'], 0, detail)
        self.assertLessEqual(counts_small['public'], len(selected_ids), detail)
        self.assertEqual(counts_small['event'], 32 * len(selected_ids), detail)
        self.assertEqual(counts_large, counts_small, detail)

    def test_real_check_admission_semantics_and_lowest_level_execution(self):
        ids_map = _seed_accounts(self.desk, 'session', [('Alpha', 3), ('Beta', 3)], offset_start=0)
        pid = self._save_profiles('session', count=1, interval_min=60)[0]
        sess_conn = self.desk._db['session']

        # Put Alpha[0] in cooldown and Beta[0] in quarantine; neither should be selected by trial preview,
        # and direct desk.handle('check') must filter them out via real admission eligibility.
        real_now = time.time()
        with sess_conn:
            personal_history.record(
                sess_conn, ids_map['Alpha'][0], 1,
                dict(url='https://qa.invalid/p0', statuses=[200]),
                'passed', 5.0, real_now - 30,
            )
            for step in range(3):
                personal_history.record(
                    sess_conn, ids_map['Beta'][0], 1,
                    dict(url='https://qa.invalid/p0', statuses=[200]),
                    'proxy_error', None, real_now - 20 + step,
                )

        # Direct check on all 6 accounts skips the 2 ineligible accounts and queues only the 4 eligible ones.
        with patch.object(threading.Thread, 'start', autospec=True) as start_mock:
            res = self.desk.handle('check', dict(
                ids=ids_map['Alpha'] + ids_map['Beta'],
                target='https://qa.invalid/p0',
                expected_status=200,
                interval_min=60,
            ))
        self.assertEqual(res, dict(started=True))
        self.assertEqual(start_mock.call_count, 1)
        self.assertEqual(self.desk.progress, dict(checked=0, total=4, skipped=2))
        queued_ids = [
            item['id']
            for key in ('alpha', 'beta')
            for item in self.desk._check_queue.pending[key]
        ]
        self.assertEqual(queued_ids, ids_map['Alpha'][1:] + ids_map['Beta'][1:])

        # Direct check on only ineligible accounts raises interval_active without starting a thread.
        self.desk.worker = None
        self.desk._check_queue = None
        with patch.object(threading.Thread, 'start', autospec=True) as start_mock:
            with self.assertRaisesRegex(PersonalError, 'interval_active'):
                self.desk.handle('check', dict(
                    ids=[ids_map['Alpha'][0], ids_map['Beta'][0]],
                    target='https://qa.invalid/p0',
                    expected_status=200,
                    interval_min=60,
                ))
        self.assertEqual(start_mock.call_count, 0)

        # Listener occupying a selected account blocks direct check with disconnect_first.
        self.desk.listener = type('StubListener', (), dict(
            access_id=ids_map['Alpha'][1],
            storage='session',
            slots=type('Slots', (), dict(
                key='alpha',
                limit=None,
                set_limit=lambda self, lim: setattr(self, 'limit', lim),
            ))(),
            provider_budget=None,
            info=lambda self: None,
            total_bytes=lambda self: 0,
            accounted_bytes=0,
        ))()
        self.addCleanup(setattr, self.desk, 'listener', None)

        with patch.object(threading.Thread, 'start', autospec=True) as start_mock:
            with self.assertRaisesRegex(PersonalError, 'disconnect_first'):
                self.desk.handle('check', dict(
                    ids=[ids_map['Alpha'][1]],
                    target='https://qa.invalid/p0',
                    expected_status=200,
                    interval_min=60,
                ))
        self.assertEqual(start_mock.call_count, 0)

        # Listener on Alpha[0] (unselected) allows Alpha[1..2] + Beta[1..2] trial and refreshes listener slot limit.
        self.desk.listener.access_id = ids_map['Alpha'][0]
        self.desk.handle('provider-limits', dict(limits={'Alpha': 2}))
        preview = self.desk.handle('provider-trial', dict(
            action='preview', storage='session', providers=['Alpha', 'Beta'], profile_id=pid, sample=2,
        ))
        self.assertTrue(preview['ready'])
        self.assertEqual(preview['per_provider'][0]['concurrency_limit'], 2)

        # Update concurrency limit between preview and start: real desk.handle('check') must receive limit=1.
        self.desk.handle('provider-limits', dict(limits={'Alpha': 1}))
        with patch.object(threading.Thread, 'start', autospec=True) as start_mock:
            started = self.desk.handle('provider-trial', dict(
                action='start',
                ticket=preview['ticket'],
                selection_digest=preview['selection_digest'],
                confirm=True,
            ))
        self.assertEqual(start_mock.call_count, 1)
        self.assertEqual(started['progress'], dict(checked=0, total=4, skipped=0, error=None))
        self.assertEqual(self.desk._check_queue.limits, {'alpha': 1})
        self.assertTrue(self.desk._check_queue.fair)
        self.assertIs(self.desk._check_queue.slots, self.desk.listener.slots)
        self.assertEqual(self.desk.listener.slots.limit, 1)
        self.assertEqual(self.desk.worker.name, 'personal-check')
        self.assertIs(self.desk.trial._run['worker'], self.desk.worker)

        # Now run a full trial end-to-end through real desk.handle('check') with only lowest-level network mocks.
        self.desk.worker = None
        self.desk._check_queue = None
        self.desk.trial._run = None
        self.desk.listener = None
        self.desk.handle('provider-limits', dict(limits={}))
        pid_zero = self._save_profiles('session', count=2, interval_min=0)[1]
        # Clear history cooldown on Alpha[1..2] and Beta[1..2] is not needed since pid_zero has interval_min=0;
        # keep only non-quarantined accounts (Alpha[1..2], Beta[1..2]).
        preview2 = self.desk.handle('provider-trial', dict(
            action='preview', storage='session', providers=['Alpha', 'Beta'], profile_id=pid_zero, sample=2,
        ))
        self.assertTrue(preview2['ready'])

        seen_urls = []

        def respond(request):
            seen_urls.append(str(request.url))
            return httpx.Response(200, content=b'ok-body')

        def fake_client(endpoint, address, auth, config):
            return httpx.AsyncClient(transport=httpx.MockTransport(respond), trust_env=False)

        with patch.object(personal_check, 'resolve_address', return_value='192.0.2.1'), \
             patch.object(personal_check, 'private_client', side_effect=fake_client):
            self.desk.handle('provider-trial', dict(
                action='start',
                ticket=preview2['ticket'],
                selection_digest=preview2['selection_digest'],
                confirm=True,
            ))
            self.desk.worker.join(5)

        self.assertFalse(self.desk.running)
        status = self.desk.handle('provider-trial', dict(action='status'))
        self.assertEqual(status['state'], 'completed')
        self.assertEqual(status['progress'], dict(checked=4, total=4, skipped=0, error=None))
        self.assertEqual(len(seen_urls), 4)
        self.assertEqual(set(seen_urls), {'https://qa.invalid/p1'})
        self.assertTrue(status['results']['comparable'])
        self.assertEqual([r['passed'] for r in status['results']['rows']], [2, 2])

    def test_start_rejects_when_limits_change_after_preview(self):
        ids_map = _seed_accounts(self.desk, 'session', [('Alpha', 2), ('Beta', 2)], offset_start=0)
        pid = self._save_profiles('session', count=1, interval_min=0)[0]
        sess_conn = self.desk._db['session']

        # 1. Provider budget lowered after preview -> budget_exhausted, zero worker launches.
        p1 = self.desk.handle('provider-trial', dict(
            action='preview', storage='session', providers=['Alpha', 'Beta'], profile_id=pid, sample=2,
        ))
        self.assertTrue(p1['ready'])
        self.desk.handle('provider-budget', dict(
            storage='session', provider='Alpha', period='day',
            limit_bytes=2 * personal_check.check_config(HTTPS_TARGET)['max_bytes'] - 1,
            confirm=True,
        ))
        with patch.object(threading.Thread, 'start', autospec=True) as start_mock:
            with self.assertRaisesRegex(PersonalError, 'budget_exhausted'):
                self.desk.handle('provider-trial', dict(action='start', ticket=p1['ticket'], confirm=True))
        self.assertEqual(start_mock.call_count, 0)
        self.desk.handle('provider-budget', dict(storage='session', provider='Alpha', limit_bytes=None, confirm=True))

        # 2. Per-account limit_mb + traffic increased after preview -> budget_exhausted, zero worker launches.
        with sess_conn:
            sess_conn.execute('UPDATE personal SET limit_mb=1 WHERE id=?', (ids_map['Alpha'][0],))
        p2 = self.desk.handle('provider-trial', dict(
            action='preview', storage='session', providers=['Alpha', 'Beta'], profile_id=pid, sample=2,
        ))
        self.assertTrue(p2['ready'])
        with sess_conn:
            sess_conn.execute(
                'CREATE TABLE IF NOT EXISTS private_traffic('
                'id TEXT PRIMARY KEY REFERENCES personal(id) ON DELETE CASCADE, bytes INTEGER NOT NULL)'
            )
            sess_conn.execute('INSERT OR REPLACE INTO private_traffic VALUES(?,?)', (ids_map['Alpha'][0], 900_000))
        with patch.object(threading.Thread, 'start', autospec=True) as start_mock:
            with self.assertRaisesRegex(PersonalError, 'budget_exhausted'):
                self.desk.handle('provider-trial', dict(action='start', ticket=p2['ticket'], confirm=True))
        self.assertEqual(start_mock.call_count, 0)
        with sess_conn:
            sess_conn.execute('DELETE FROM private_traffic WHERE id=?', (ids_map['Alpha'][0],))
            sess_conn.execute('UPDATE personal SET limit_mb=0 WHERE id=?', (ids_map['Alpha'][0],))

        # 3. Unexpired private hold raised after preview -> budget_exhausted, zero worker launches.
        with sess_conn:
            sess_conn.execute('UPDATE personal SET limit_mb=1 WHERE id=?', (ids_map['Beta'][0],))
        p3 = self.desk.handle('provider-trial', dict(
            action='preview', storage='session', providers=['Alpha', 'Beta'], profile_id=pid, sample=2,
        ))
        self.assertTrue(p3['ready'])
        with sess_conn:
            sess_conn.execute(
                'CREATE TABLE IF NOT EXISTS private_holds('
                'id TEXT PRIMARY KEY REFERENCES personal(id) ON DELETE CASCADE, ceiling INTEGER NOT NULL)'
            )
            sess_conn.execute('INSERT OR REPLACE INTO private_holds VALUES(?,?)', (ids_map['Beta'][0], 900_000))
        with patch.object(threading.Thread, 'start', autospec=True) as start_mock:
            with self.assertRaisesRegex(PersonalError, 'budget_exhausted'):
                self.desk.handle('provider-trial', dict(action='start', ticket=p3['ticket'], confirm=True))
        self.assertEqual(start_mock.call_count, 0)
        with sess_conn:
            sess_conn.execute('DELETE FROM private_holds WHERE id=?', (ids_map['Beta'][0],))
            sess_conn.execute('UPDATE personal SET limit_mb=0 WHERE id=?', (ids_map['Beta'][0],))

        # 4. Active listener spending provider budget after preview -> budget_exhausted, zero worker launches.
        self.desk.handle('provider-budget', dict(
            storage='session', provider='Alpha', period='day', limit_bytes=600_000, confirm=True,
        ))
        p4 = self.desk.handle('provider-trial', dict(
            action='preview', storage='session', providers=['Alpha', 'Beta'], profile_id=pid, sample=2,
        ))
        self.assertTrue(p4['ready'])
        self.desk.listener = type('StubListener', (), dict(
            access_id='other-id',
            storage='session',
            slots=type('Slots', (), dict(
                key='alpha',
                set_limit=lambda self, lim: None,
            ))(),
            provider_budget=type('Budget', (), dict(
                snapshot=lambda self: dict(exhausted=False, remaining_bytes=200_000),
            ))(),
            info=lambda self: None,
            total_bytes=lambda self: 0,
            accounted_bytes=0,
        ))()
        with patch.object(threading.Thread, 'start', autospec=True) as start_mock:
            with self.assertRaisesRegex(PersonalError, 'budget_exhausted'):
                self.desk.handle('provider-trial', dict(action='start', ticket=p4['ticket'], confirm=True))
        self.assertEqual(start_mock.call_count, 0)
        self.desk.listener = None

    @unittest.skipUnless(file_vault.supported(), 'encrypted file vault is unavailable')
    def test_file_vault_limit_change_and_corruption_rejected_at_launch(self):
        self.desk.handle('vault-create', dict(password='synthetic-vault-pass', confirm=True))
        ids_map = _seed_accounts(self.desk, 'file', [('Alpha', 2), ('Beta', 2)], offset_start=0)
        pid = self._save_profiles('file', count=1, interval_min=0)[0]

        # Effective limit combines session and file ceilings (min of both).
        self.desk.handle('provider-limits', dict(storage='file', limits={'Alpha': 3}))
        self.desk.handle('provider-limits', dict(storage='session', limits={'Alpha': 2}))
        p1 = self.desk.handle('provider-trial', dict(
            action='preview', storage='file', providers=['Alpha', 'Beta'], profile_id=pid, sample=2,
        ))
        self.assertTrue(p1['ready'])
        self.assertEqual(p1['per_provider'][0]['concurrency_limit'], 2)

        # Lowering file limit after preview updates real check queue limit to 1.
        self.desk.handle('provider-limits', dict(storage='file', limits={'Alpha': 1}))
        with patch.object(threading.Thread, 'start', autospec=True) as start_mock:
            self.desk.handle('provider-trial', dict(action='start', ticket=p1['ticket'], confirm=True))
        self.assertEqual(start_mock.call_count, 1)
        self.assertEqual(self.desk._check_queue.limits, {'alpha': 1})

        # Corrupted private_provider_limits in unlocked file vault rejects both trial start and direct check.
        self.desk.worker = None
        self.desk._check_queue = None
        self.desk.trial._run = None
        p2 = self.desk.handle('provider-trial', dict(
            action='preview', storage='file', providers=['Alpha', 'Beta'], profile_id=pid, sample=2,
        ))
        self.assertTrue(p2['ready'])
        file_conn = self.desk._db['file']
        with file_conn:
            file_conn.execute(
                'INSERT OR REPLACE INTO private_provider_limits(digest, ceiling) VALUES(?,?)',
                (personal._limit_digest('alpha'), personal.CHECK_WORKERS + 1),
            )
        with patch.object(threading.Thread, 'start', autospec=True) as start_mock:
            with self.assertRaisesRegex(PersonalError, 'invalid_limits'):
                self.desk.handle('provider-trial', dict(action='start', ticket=p2['ticket'], confirm=True))
            with self.assertRaisesRegex(PersonalError, 'invalid_limits'):
                self.desk.handle('check', dict(
                    ids=ids_map['Alpha'] + ids_map['Beta'],
                    target='https://qa.invalid/p0',
                    expected_status=200,
                    interval_min=0,
                ))
        self.assertEqual(start_mock.call_count, 0)


if __name__ == '__main__':
    unittest.main()

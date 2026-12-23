"""Scaling, work-counter, and non-caching regressions for proxy_workbench.proxies.providers.trial."""
import copy
from datetime import date, timedelta
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from collections import Counter

from proxy_workbench.base.storage import db
from proxy_workbench.base import file_vault, secrets
from proxy_workbench.proxies.own import desk as personal, history as personal_history
from proxy_workbench.proxies.providers import (
    budget as provider_budget, report as provider_report, trial as provider_trial,
)
from proxy_workbench.proxies.own.desk import PersonalError
from tests.support.offline_guard import offline_network


HTTPS_TARGET = 'https://qa.invalid/ready'


class _Clock:
    def __init__(self, now=None):
        self.now = time.time() if now is None else now

    def __call__(self):
        return self.now


def _seed_accounts(desk, storage, providers_counts, offset_start=0):
    store = desk._store(storage)
    conn = store.conn
    batch = secrets.AccessStore(conn, store.vault, commit=False)
    created = {}
    idx = offset_start
    with conn:
        conn.execute('BEGIN IMMEDIATE')
        for provider, count in providers_counts:
            ids = []
            for _ in range(count):
                canon = f'http://owned.invalid:{10000 + idx}'
                ep = db.upsert_endpoint(conn, canon)
                acc = batch.create(ep, 'http', username=None, password=None)
                conn.execute(
                    'INSERT INTO personal(id, revision, provider, note, expires, limit_mb) VALUES(?,?,?,?,?,?)',
                    (acc.id, acc.access_revision, provider, 'private-note', '', 0),
                )
                ids.append(acc.id)
                idx += 1
            created[provider] = ids
        batch.finish_pending()
    return created


def _seed_history(conn, profile_ids, now, *, events_per_row=64, status='passed', only_missing=False):
    rows = list(conn.execute('SELECT id, revision FROM personal'))
    if only_missing and conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='personal_history'"
    ).fetchone():
        existing = {r[0] for r in conn.execute('SELECT id FROM personal_history')}
        rows = [(aid, rev) for aid, rev in rows if aid not in existing]
    template = [
        [now - 7200 - (events_per_row - j) * 60, 'https://qa.invalid',
         profile_ids[j % len(profile_ids)], status, 12.5, 'US', 128, 4]
        for j in range(events_per_row)
    ]
    raw = json.dumps(template, separators=(',', ':'))
    with conn:
        conn.execute(personal_history._HISTORY)
        conn.execute(personal_history._EVIDENCE)
        conn.executemany(
            'INSERT OR REPLACE INTO personal_history VALUES(?,?,?,?,?,?,?)',
            [(aid, rev, now - 86400, now - 7200, 0, None, raw) for aid, rev in rows],
        )


def _seed_budgets(conn, count, now):
    with conn:
        conn.execute(provider_budget._SCHEMA)
        start, _ = provider_budget._window(now, 'day')
        for b in range(count):
            digest = personal._limit_digest(f'budgetprov{b}')
            conn.execute(
                'INSERT OR IGNORE INTO private_provider_budget VALUES(?,?,?,?,?,?,NULL)',
                (digest, 'day', 100_000_000, start, start, 1000),
            )


def _collect_container_ids(obj):
    ids = set()
    stack = [obj]
    while stack:
        cur = stack.pop()
        if isinstance(cur, dict):
            ids.add(id(cur))
            stack.extend(cur.values())
        elif isinstance(cur, list):
            ids.add(id(cur))
            stack.extend(cur)
    return ids


class ProviderTrialScalingTest(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=secrets.MemoryVault)
        self.addCleanup(self.desk.close)
        self.clock = _Clock()
        self.desk.trial.clock = self.clock
        self.desk.trial.monotonic = self.clock

    def _save_profiles(self, storage='session', count=10, interval_min=10):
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

    def test_preview_work_counters_scale_with_selected_providers_only(self):
        providers = [f'Prov{p}' for p in range(5)]
        selected_map = _seed_accounts(self.desk, 'session', [(p, 50) for p in providers], offset_start=0)
        _seed_accounts(self.desk, 'session', [(f'Other{p}', 100) for p in range(2)], offset_start=500)
        _seed_accounts(self.desk, 'system', [(f'SysProv{p}', 100) for p in range(5)], offset_start=2000)

        pids = self._save_profiles('session', count=10, interval_min=10)
        target_pid = pids[0]
        now = self.clock()
        for st in ('session', 'system'):
            _seed_history(self.desk._db[st], pids, now, events_per_row=64)

        sess_conn = self.desk._db['session']
        sys_conn = self.desk._db['system']
        _seed_budgets(sess_conn, 100, now)
        for p in providers:
            self.desk.handle('provider-budget', dict(
                storage='session', provider=p, period='day', limit_bytes=50_000_000, confirm=True,
            ))

        # Add one of every skip reason in Prov0 to verify exact parity.
        p0 = selected_map['Prov0']
        with sess_conn:
            sess_conn.execute("UPDATE personal SET status='auth_failed' WHERE id=?", (p0[0],))
            sess_conn.execute("UPDATE personal SET limit_mb=1 WHERE id=?", (p0[1],))
            sess_conn.execute(
                'CREATE TABLE IF NOT EXISTS private_traffic('
                'id TEXT PRIMARY KEY REFERENCES personal(id) ON DELETE CASCADE, bytes INTEGER NOT NULL)'
            )
            sess_conn.execute('INSERT INTO private_traffic VALUES(?,?)', (p0[1], 950_000))
            # Quarantine p0[2] via 3 proxy failures
            for step in range(3):
                personal_history.record(
                    sess_conn, p0[2], 1, f'https://qa.invalid/p0', 'proxy_error', None, now - 300 + step,
                )
            # Cooldown p0[3] on target_pid within interval_min=10
            personal_history.record(
                sess_conn, p0[3], 1, dict(url='https://qa.invalid/p0', statuses=[200]), 'passed', 10.0, now - 60,
            )
        # Deny p0[4] via denylist
        (self.home / 'denylist.txt').write_text('http://owned.invalid:10004\n', encoding='utf-8')
        # Occupy p0[5] via stub listener
        self.desk.listener = type('StubListener', (), dict(
            access_id=p0[5], storage='session',
            slots=type('Slots', (), dict(key='prov0'))(),
            provider_budget=None, info=lambda self: None,
            total_bytes=lambda self: 0, accounted_bytes=0,
        ))()
        self.addCleanup(setattr, self.desk, 'listener', None)

        def measure_preview():
            counts = dict(
                items=0, summary=0, event=0, loads=0, sys_sql=0,
                budget_scans=0, read_calls=0, read_many_calls=0,
            )
            orig_loads = json.loads
            orig_event = personal_history._event
            orig_read = provider_budget._read
            orig_read_many = provider_budget._read_many
            sys_conn.set_trace_callback(lambda _sql: counts.__setitem__('sys_sql', counts['sys_sql'] + 1))

            def trace_sess(sql):
                if 'private_provider_budget' in sql and 'SELECT digest' in sql:
                    counts['budget_scans'] += 1

            sess_conn.set_trace_callback(trace_sess)
            try:
                with patch.object(self.desk, '_items', side_effect=lambda: counts.__setitem__('items', counts['items'] + 1) or []), \
                     patch.object(personal_history, 'summary', side_effect=lambda *a, **kw: counts.__setitem__('summary', counts['summary'] + 1) or {}), \
                     patch.object(personal_history, '_event', side_effect=lambda *a, **kw: (counts.__setitem__('event', counts['event'] + 1), orig_event(*a, **kw))[1]), \
                     patch.object(provider_budget, '_read', side_effect=lambda *a, **kw: (counts.__setitem__('read_calls', counts['read_calls'] + 1), orig_read(*a, **kw))[1]), \
                     patch.object(provider_budget, '_read_many', side_effect=lambda *a, **kw: (counts.__setitem__('read_many_calls', counts['read_many_calls'] + 1), orig_read_many(*a, **kw))[1]), \
                     patch.object(json, 'loads', side_effect=lambda *a, **kw: (counts.__setitem__('loads', counts['loads'] + 1), orig_loads(*a, **kw))[1]):
                    res = self.desk.handle('provider-trial', dict(
                        action='preview', storage='session', providers=providers, profile_id=target_pid, sample=40,
                    ))
            finally:
                sess_conn.set_trace_callback(None)
                sys_conn.set_trace_callback(None)
            return res, counts

        res_small, counts_small = measure_preview()
        self.assertTrue(res_small['ready'])
        self.assertEqual(counts_small['items'], 0)
        self.assertEqual(counts_small['summary'], 0)
        self.assertGreater(counts_small['event'], 0)
        self.assertEqual(counts_small['sys_sql'], 0)
        self.assertEqual(counts_small['budget_scans'], 1)
        self.assertEqual(counts_small['read_calls'], 0)
        self.assertEqual(counts_small['read_many_calls'], 1)
        # 250 selected-provider history blobs + 10 saved profiles
        self.assertLessEqual(counts_small['loads'], 260)

        p0_row = res_small['per_provider'][0]
        self.assertEqual(p0_row['total'], 50)
        self.assertEqual(p0_row['eligible'], 44)
        self.assertEqual(p0_row['skipped'], dict(
            unusable=1, quarantined=1, busy=1, cooldown=1, budget=1, denied=1,
        ))
        selected_set = set(self.desk.trial._pending['selected_ids'])
        for skipped_id in p0[:6]:
            self.assertNotIn(skipped_id, selected_set)

        # Grow unrelated providers from 200 to 1,500 entries: work counters must stay invariant.
        _seed_accounts(self.desk, 'session', [(f'Other{p}', 100) for p in range(2, 15)], offset_start=700)
        _seed_history(sess_conn, pids, now, events_per_row=64, only_missing=True)
        res_large, counts_large = measure_preview()
        self.assertTrue(res_large['ready'])
        self.assertEqual(counts_large, counts_small)
        self.assertEqual(res_large['selection_digest'], res_small['selection_digest'])

    def test_collect_results_work_counters_and_exact_metrics(self):
        providers = [f'Prov{p}' for p in range(5)]
        selected_map = _seed_accounts(self.desk, 'session', [(p, 40) for p in providers], offset_start=0)
        _seed_accounts(self.desk, 'session', [(f'Unrelated{p}', 100) for p in range(10)], offset_start=500)
        pids = self._save_profiles('session', count=5, interval_min=0)
        target_pid = pids[0]
        now = self.clock()
        sess_conn = self.desk._db['session']

        selected_ids = tuple(selected_map[p][i] for i in range(40) for p in providers)
        provider_of = {aid: p for p in providers for aid in selected_map[p]}
        recorded = {}
        with sess_conn:
            sess_conn.execute(personal_history._HISTORY)
            sess_conn.execute(personal_history._EVIDENCE)
            # Unrelated rows have 128 events
            unrelated_evs = json.dumps([
                [now - 7200 - (128 - j) * 60, 'https://qa.invalid', pids[j % len(pids)], 'passed', 12.5, 'US', 128, 4]
                for j in range(128)
            ], separators=(',', ':'))
            for (aid, rev) in sess_conn.execute('SELECT id, revision FROM personal'):
                if aid not in provider_of:
                    sess_conn.execute(
                        'INSERT INTO personal_history VALUES(?,?,?,?,?,?,?)',
                        (aid, rev, now - 86400, now - 7200, 0, None, unrelated_evs),
                    )
            for i, aid in enumerate(selected_ids):
                stamp = now - 20 + i * 0.001
                recorded[aid] = stamp
                evs = [
                    [now - 7200 - (127 - j) * 60, 'https://qa.invalid', pids[j % len(pids)], 'passed', 99.0, 'US', 99999, 4]
                    for j in range(127)
                ]
                status = 'blocked' if i % 10 == 0 else 'passed'
                latency = None if status != 'passed' else 10.0 + (i % 15)
                traffic = 500 if status == 'passed' else 120
                evs.append([stamp, 'https://qa.invalid', target_pid, status, latency, 'US', traffic, 4])
                sess_conn.execute(
                    'INSERT INTO personal_history VALUES(?,?,?,?,?,?,?)',
                    (aid, 1, now - 86400, now - 7200, 0, None, json.dumps(evs, separators=(',', ':'))),
                )

        run = dict(
            id='0123456789abcdef',
            storage='session',
            profile_id=target_pid,
            providers=tuple(providers),
            sample=40,
            selected_ids=selected_ids,
            provider_of=provider_of,
            estimates=dict(),
            started_at=now - 20,
            finished_at=now,
            stopped=False,
            vault_ref=None,
            session_ref=lambda: self.desk._session,
            connection=sess_conn,
            worker=None,
            progress=dict(checked=200, total=200, skipped=0),
            outcomes={'passed': 180, 'blocked': 20},
            recorded=recorded,
            results=None,
        )

        # Reference results via personal_history._rows
        ref_by_provider = {label: [] for label in providers}
        for key, _, _, _, _, _, _, events in personal_history._rows(sess_conn, max(recorded.values()), access_ids=recorded):
            ev = next(e for e in events if e.task == target_pid and e.at == recorded[key])
            ref_by_provider[provider_of[key]].append((ev, (0, key), False))
        ref_rows = []
        ref_shares = []
        for label in providers:
            picked = sorted(ref_by_provider[label], key=lambda item: item[0].at, reverse=True)
            cell = provider_report._cell(picked, 40, None)
            for ck in ('rate_usd_per_gb', 'cost_usd', 'cost_per_success_usd'):
                cell.pop(ck, None)
            ref_rows.append(dict(profile_id=target_pid, provider=label, **cell))
            ref_shares.append(provider_report._largest_share(picked))
        ref_rel = provider_report.reliability(
            ref_rows, [dict(r) for r in ref_rows], ref_shares, list(ref_shares), providers, [target_pid],
        )

        event_calls = 0
        rows_calls = 0
        loads_calls = 0
        rows_access_ids = None
        orig_event = personal_history._event
        orig_rows = personal_history._rows
        orig_loads = json.loads

        def count_event(*args, **kwargs):
            nonlocal event_calls
            event_calls += 1
            return orig_event(*args, **kwargs)

        def count_rows(*args, **kwargs):
            nonlocal rows_calls, rows_access_ids
            rows_calls += 1
            rows_access_ids = set(kwargs.get('access_ids') or ())
            return orig_rows(*args, **kwargs)

        def count_loads(*args, **kwargs):
            nonlocal loads_calls
            loads_calls += 1
            return orig_loads(*args, **kwargs)

        with patch.object(personal_history, '_event', side_effect=count_event), \
             patch.object(personal_history, '_rows', side_effect=count_rows), \
             patch.object(json, 'loads', side_effect=count_loads):
            results = self.desk.trial._collect_results(run)

        self.assertEqual(rows_calls, 1)
        self.assertEqual(rows_access_ids, set(recorded))
        self.assertEqual(loads_calls, 200)
        self.assertEqual(event_calls, 200 * 128)
        self.assertEqual(results['rows'], ref_rows)
        self.assertEqual(results['reliability'], ref_rel)

        # Empty recorded dict must execute 0 SQL statements.
        sql_log = []
        sess_conn.set_trace_callback(sql_log.append)
        try:
            empty_run = dict(run, recorded={})
            empty_res = self.desk.trial._collect_results(empty_run)
        finally:
            sess_conn.set_trace_callback(None)
        self.assertEqual(sql_log, [])
        self.assertEqual(empty_res['insufficient_cells'], 5)

    def test_status_polling_zero_sql_zero_deepcopy_and_full_isolation(self):
        providers = [f'Prov{p}' for p in range(5)]
        selected_map = _seed_accounts(self.desk, 'session', [(p, 40) for p in providers], offset_start=0)
        pids = self._save_profiles('session', count=2, interval_min=0)
        target_pid = pids[0]
        now = self.clock()
        sess_conn = self.desk._db['session']
        selected_ids = tuple(selected_map[p][i] for i in range(40) for p in providers)
        provider_of = {aid: p for p in providers for aid in selected_map[p]}
        recorded = {}
        with sess_conn:
            for i, aid in enumerate(selected_ids):
                stamp = now - 10 + i * 0.001
                recorded[aid] = stamp
                personal_history.record(
                    sess_conn, aid, 1, f'https://qa.invalid/p0', 'passed', 10.0 + (i % 5), stamp, traffic_bytes=64,
                )

        run = dict(
            id='fedcba9876543210',
            storage='session',
            profile_id=target_pid,
            providers=tuple(providers),
            sample=40,
            selected_ids=selected_ids,
            provider_of=provider_of,
            estimates=provider_trial._estimates(40, 5, None),
            started_at=now - 10,
            finished_at=now,
            stopped=False,
            vault_ref=None,
            session_ref=lambda: self.desk._session,
            connection=sess_conn,
            worker=None,
            progress=dict(checked=200, total=200, skipped=0),
            outcomes={'passed': 200},
            recorded=recorded,
            results=None,
        )
        run['results'] = self.desk.trial._collect_results(run)
        self.desk.trial._run = run
        expected = copy.deepcopy(run['results'])
        frozen_ids = _collect_container_ids(run['results'])

        sql_log = []
        sess_conn.set_trace_callback(sql_log.append)
        try:
            with patch.object(copy, 'deepcopy', side_effect=AssertionError('unexpected deepcopy')):
                for idx in range(200):
                    action = 'status' if idx % 2 == 0 else 'result'
                    res = self.desk.handle('provider-trial', dict(action=action))
                    self.assertEqual(res['results'], expected)
                    self.assertTrue(frozen_ids.isdisjoint(_collect_container_ids(res['results'])))
                    # Mutating caller copy must never leak into run['results']
                    res['results']['providers'].append('MUTATED')
                    res['results']['rows'][0]['traffic_bytes'] = -1
                    res['results']['rows'][0]['errors']['proxy'] = -1
                    res['results']['reliability']['rows'][0]['warnings'].append('MUTATED')
                    res['results']['reliability']['comparisons'][0]['cautions'].append('MUTATED')
        finally:
            sess_conn.set_trace_callback(None)
        self.assertEqual(sql_log, [])
        self.assertEqual(run['results'], expected)

    def test_options_and_start_work_counters(self):
        providers = [f'Prov{p}' for p in range(5)]
        _seed_accounts(self.desk, 'session', [(p, 20) for p in providers], offset_start=0)
        _seed_accounts(self.desk, 'system', [('SysProv', 50)], offset_start=500)
        pids = self._save_profiles('session', count=3, interval_min=0)
        now = self.clock()
        _seed_history(self.desk._db['session'], pids, now, events_per_row=32)
        _seed_history(self.desk._db['system'], pids, now, events_per_row=32)
        sess_conn = self.desk._db['session']
        sys_conn = self.desk._db['system']
        _seed_budgets(sess_conn, 50, now)

        sys_sql = []
        sys_conn.set_trace_callback(sys_sql.append)
        try:
            with patch.object(personal_history, 'summary', side_effect=AssertionError('unexpected summary')):
                opts = self.desk.handle('provider-trial', dict(action='options', storage='session'))
        finally:
            sys_conn.set_trace_callback(None)
        self.assertEqual(sys_sql, [])
        self.assertEqual(len(opts['providers']), 5)
        self.assertTrue(all(p['total'] == 20 and p['eligible_base'] == 20 for p in opts['providers']))

        preview = self.desk.handle('provider-trial', dict(
            action='preview', storage='session', providers=providers, profile_id=pids[0], sample=10,
        ))
        self.assertTrue(preview['ready'])

        budget_scans = 0
        read_calls = 0
        items_calls = 0
        orig_read = provider_budget._read
        orig_read_many = provider_budget._read_many

        def count_read(*a, **kw):
            nonlocal read_calls
            read_calls += 1
            return orig_read(*a, **kw)

        def count_items():
            nonlocal items_calls
            items_calls += 1
            return []

        def trace_sess(sql):
            nonlocal budget_scans
            if 'private_provider_budget' in sql and 'SELECT digest' in sql:
                budget_scans += 1

        sess_conn.set_trace_callback(trace_sess)
        try:
            with patch.object(personal_history, 'summary', side_effect=AssertionError('unexpected summary')), \
                 patch.object(self.desk, '_items', side_effect=count_items), \
                 patch.object(provider_budget, '_read', side_effect=count_read), \
                 patch.object(provider_budget, '_read_many', side_effect=lambda *a, **kw: orig_read_many(*a, **kw)) as read_many_mock, \
                 patch.object(self.desk, 'handle', wraps=self.desk.handle) as desk_handle:
                # Avoid launching real worker thread by intercepting desk.handle('check', ...)
                def intercept(action, body, **kw):
                    if action == 'check':
                        self.desk.progress = dict(checked=0, total=len(body.get('ids', ())), skipped=0)
                        self.desk.outcomes = Counter()
                        return dict(started=True)
                    return personal.PersonalDesk.handle(self.desk, action, body, **kw)
                desk_handle.side_effect = intercept
                started = self.desk.trial.action(dict(
                    action='start', ticket=preview['ticket'],
                    selection_digest=preview['selection_digest'], confirm=True,
                ))
        finally:
            sess_conn.set_trace_callback(None)
        self.assertEqual(budget_scans, 1)
        self.assertEqual(read_calls, 0)
        self.assertEqual(read_many_mock.call_count, 1)
        self.assertEqual(items_calls, 0)
        self.assertEqual(started['sample'], 10)

        # Duplicate ID in system store must still reject start with selection_changed
        preview2 = self.desk.handle('provider-trial', dict(
            action='preview', storage='session', providers=providers, profile_id=pids[0], sample=2,
        ))
        dup_id = self.desk.trial._pending['selected_ids'][0]
        original_create = secrets.AccessStore.create

        def dup_create(store, *args, **kwargs):
            return original_create(store, *args, **kwargs, access_id=dup_id)

        with patch.object(secrets.AccessStore, 'create', dup_create):
            _seed_accounts(self.desk, 'system', [('DupProv', 1)], offset_start=900)
        with self.assertRaisesRegex(PersonalError, 'selection_changed'):
            self.desk.handle('provider-trial', dict(
                action='start', ticket=preview2['ticket'], confirm=True,
            ))

    def test_no_cross_call_caching_preserves_limits_denials_and_revocation(self):
        providers = ['Alpha', 'Beta']
        ids_map = _seed_accounts(self.desk, 'session', [('Alpha', 2), ('Beta', 2)], offset_start=0)
        pid = self._save_profiles('session', count=1, interval_min=60)[0]
        sess_conn = self.desk._db['session']

        # 1. Concurrency limit change takes effect on immediate next preview
        p1 = self.desk.handle('provider-trial', dict(
            action='preview', storage='session', providers=providers, profile_id=pid, sample=2,
        ))
        self.assertTrue(p1['ready'])
        self.desk.handle('provider-limits', dict(limits={'Alpha': 1}))
        p2 = self.desk.handle('provider-trial', dict(
            action='preview', storage='session', providers=providers, profile_id=pid, sample=2,
        ))
        self.assertEqual(p2['per_provider'][0]['concurrency_limit'], 1)

        # 2. Denylist addition immediately blocks start of existing preview and next preview
        (self.home / 'denylist.txt').write_text('http://owned.invalid:10000\n', encoding='utf-8')
        with self.assertRaisesRegex(PersonalError, 'selection_changed'):
            self.desk.handle('provider-trial', dict(action='start', ticket=p2['ticket'], confirm=True))
        p3 = self.desk.handle('provider-trial', dict(
            action='preview', storage='session', providers=providers, profile_id=pid, sample=2,
        ))
        self.assertFalse(p3['ready'])
        self.assertEqual(p3['per_provider'][0]['skipped']['denied'], 1)
        (self.home / 'denylist.txt').unlink()

        # 3. Provider budget cut immediately blocks both start and next preview
        p4 = self.desk.handle('provider-trial', dict(
            action='preview', storage='session', providers=providers, profile_id=pid, sample=2,
        ))
        self.assertTrue(p4['ready'])
        self.desk.handle('provider-budget', dict(
            storage='session', provider='Alpha', period='day', limit_bytes=100, confirm=True,
        ))
        with self.assertRaisesRegex(PersonalError, 'budget_exhausted'):
            self.desk.handle('provider-trial', dict(action='start', ticket=p4['ticket'], confirm=True))
        with self.assertRaisesRegex(PersonalError, 'budget_exhausted'):
            self.desk.handle('provider-trial', dict(
                action='preview', storage='session', providers=providers, profile_id=pid, sample=2,
            ))
        self.desk.handle('provider-budget', dict(storage='session', provider='Alpha', limit_bytes=None, confirm=True))

        # 4. Cooldown & quarantine recorded between calls take effect immediately
        p5 = self.desk.handle('provider-trial', dict(
            action='preview', storage='session', providers=providers, profile_id=pid, sample=2,
        ))
        with sess_conn:
            personal_history.record(
                sess_conn, ids_map['Alpha'][0], 1, dict(url='https://qa.invalid/p0', statuses=[200]),
                'passed', 5.0, self.clock() - 30,
            )
        with self.assertRaisesRegex(PersonalError, 'interval_active'):
            self.desk.handle('provider-trial', dict(action='start', ticket=p5['ticket'], confirm=True))
        p6 = self.desk.handle('provider-trial', dict(
            action='preview', storage='session', providers=providers, profile_id=pid, sample=2,
        ))
        self.assertFalse(p6['ready'])
        self.assertEqual(p6['reason'], 'interval_active')

        with sess_conn:
            for step in range(3):
                personal_history.record(
                    sess_conn, ids_map['Alpha'][1], 1, dict(url='https://qa.invalid/p0', statuses=[200]),
                    'proxy_error', None, self.clock() - 10 + step,
                )
        p7 = self.desk.handle('provider-trial', dict(
            action='preview', storage='session', providers=providers, profile_id=pid, sample=2,
        ))
        self.assertEqual(p7['per_provider'][0]['skipped']['quarantined'], 1)
        self.assertEqual(p7['per_provider'][0]['skipped']['cooldown'], 1)

        # 5. Session revocation immediately invalidates status/result
        self.desk.trial._run = dict(
            id='1111222233334444', storage='session', profile_id=pid,
            providers=('Alpha', 'Beta'), sample=1, selected_ids=(ids_map['Alpha'][0], ids_map['Beta'][0]),
            provider_of={ids_map['Alpha'][0]: 'Alpha', ids_map['Beta'][0]: 'Beta'},
            estimates=provider_trial._estimates(1, 2, None),
            started_at=self.clock() - 5, finished_at=self.clock(), stopped=False,
            vault_ref=None, session_ref=lambda: self.desk._session, connection=sess_conn,
            worker=None, progress=dict(checked=2, total=2, skipped=0),
            outcomes={'passed': 2}, recorded={}, results=dict(
                schema=provider_trial.RESULT_SCHEMA, profile_id=pid, storage='session',
                sample=1, providers=['Alpha', 'Beta'], comparable=False, insufficient_cells=2,
                rows=[], reliability=None,
            ),
        )
        self.desk._session.close()
        self.assertEqual(self.desk.handle('provider-trial', dict(action='status'))['state'], 'vault_locked')
        with self.assertRaisesRegex(PersonalError, 'stale_trial'):
            self.desk.handle('provider-trial', dict(action='cost', trial_id='1111222233334444'))

    @unittest.skipUnless(file_vault.supported(), 'encrypted file vault is unavailable')
    def test_file_vault_lock_revocation_not_cached(self):
        phrase = 'synthetic-vault-pass'
        self.desk.handle('vault-create', dict(password=phrase, confirm=True))
        _seed_accounts(self.desk, 'file', [('Alpha', 2), ('Beta', 2)], offset_start=0)
        pid = self._save_profiles('file', count=1, interval_min=0)[0]
        p = self.desk.handle('provider-trial', dict(
            action='preview', storage='file', providers=['Alpha', 'Beta'], profile_id=pid, sample=2,
        ))
        self.assertTrue(p['ready'])
        self.desk.handle('vault-lock', {})
        self.assertFalse(self.desk.handle('provider-trial', dict(action='status'))['has_preview'])
        with self.assertRaisesRegex(PersonalError, 'vault_locked'):
            self.desk.handle('provider-trial', dict(action='start', ticket=p['ticket'], confirm=True))

    def test_provider_budget_read_many_single_scan_and_validates_unrequested_rows(self):
        providers = [f'Prov{p}' for p in range(5)]
        _seed_accounts(self.desk, 'session', [(p, 2) for p in providers], offset_start=0)
        pid = self._save_profiles('session', count=1, interval_min=0)[0]
        sess_conn = self.desk._db['session']
        now = self.clock()
        _seed_budgets(sess_conn, 20, now)
        for idx, p in enumerate(providers):
            self.desk.handle('provider-budget', dict(
                storage='session', provider=p, period='day', limit_bytes=10_000_000 + idx * 1000, confirm=True,
            ))

        digests = [personal._limit_digest(p.casefold()) for p in providers]
        scans = 0

        def trace_budget(sql):
            nonlocal scans
            if 'private_provider_budget' in sql and 'SELECT digest' in sql:
                scans += 1

        sess_conn.set_trace_callback(trace_budget)
        try:
            many = provider_budget._read_many(sess_conn, digests)
        finally:
            sess_conn.set_trace_callback(None)
        self.assertEqual(scans, 1)
        self.assertEqual(set(many), set(digests))
        for d in digests:
            self.assertEqual(many[d], provider_budget._read(sess_conn, d))

        preview = self.desk.handle('provider-trial', dict(
            action='preview', storage='session', providers=providers[:2], profile_id=pid, sample=2,
        ))
        self.assertTrue(preview['ready'])

        # 1. Corrupted unrequested row (bad period_start) must fail even when requesting valid/empty digests.
        unrequested = personal._limit_digest('budgetprov0')
        orig_start = sess_conn.execute(
            'SELECT period_start FROM private_provider_budget WHERE digest=?', (unrequested,),
        ).fetchone()[0]
        with sess_conn:
            sess_conn.execute('UPDATE private_provider_budget SET period_start=42 WHERE digest=?', (unrequested,))
        try:
            for call in (
                lambda: provider_budget._read_many(sess_conn, digests[:1]),
                lambda: provider_budget._read_many(sess_conn, ()),
                lambda: provider_budget._read(sess_conn, digests[0]),
                lambda: self.desk.handle('provider-trial', dict(
                    action='preview', storage='session', providers=providers[:2], profile_id=pid, sample=2,
                )),
                lambda: self.desk.handle('provider-trial', dict(
                    action='start', ticket=preview['ticket'], confirm=True,
                )),
            ):
                with self.assertRaisesRegex(PersonalError, 'invalid_limits'):
                    call()
        finally:
            with sess_conn:
                sess_conn.execute('UPDATE private_provider_budget SET period_start=? WHERE digest=?',
                                  (orig_start, unrequested))

        # 2. Corrupted unrequested hold must fail closed.
        with sess_conn:
            sess_conn.execute("UPDATE private_provider_budget SET hold=X'0102' WHERE digest=?", (unrequested,))
        try:
            with self.assertRaisesRegex(PersonalError, 'invalid_limits'):
                provider_budget._read_many(sess_conn, digests[:1])
            with self.assertRaisesRegex(PersonalError, 'invalid_limits'):
                provider_budget._read(sess_conn, digests[0])
        finally:
            with sess_conn:
                sess_conn.execute('UPDATE private_provider_budget SET hold=NULL WHERE digest=?', (unrequested,))

        # 3. Exceeding MAX_ROWS in private_provider_budget must fail closed.
        extra_digests = [personal._limit_digest(f'overflow{i}') for i in range(personal.MAX_ROWS + 1)]
        with sess_conn:
            for d in extra_digests:
                sess_conn.execute(
                    'INSERT OR IGNORE INTO private_provider_budget VALUES(?,?,?,?,?,?,NULL)',
                    (d, 'day', 1000, orig_start, orig_start, 0),
                )
        try:
            with self.assertRaisesRegex(PersonalError, 'invalid_limits'):
                provider_budget._read_many(sess_conn, digests[:1])
            with self.assertRaisesRegex(PersonalError, 'invalid_limits'):
                provider_budget._read(sess_conn, digests[0])
        finally:
            with sess_conn:
                sess_conn.execute('DELETE FROM private_provider_budget')

        # 4. Replacing table with a view must fail closed.
        with sess_conn:
            sess_conn.execute('DROP TABLE private_provider_budget')
            sess_conn.execute(
                'CREATE VIEW private_provider_budget AS SELECT X\'00\' AS digest, \'day\' AS period, '
                'NULL AS limit_bytes, 0 AS period_start, 0 AS spent_until, 0 AS used_bytes, NULL AS hold'
            )
        with self.assertRaisesRegex(PersonalError, 'invalid_limits'):
            provider_budget._read_many(sess_conn, digests[:1])
        with self.assertRaisesRegex(PersonalError, 'invalid_limits'):
            provider_budget._read(sess_conn, digests[0])
        with self.assertRaisesRegex(PersonalError, 'invalid_limits'):
            self.desk.handle('provider-trial', dict(
                action='preview', storage='session', providers=providers[:2], profile_id=pid, sample=2,
            ))

    def test_corrupt_history_and_records_fail_closed_across_options_preview_start_and_collect(self):
        ids_map = _seed_accounts(self.desk, 'session', [('Alpha', 2), ('Beta', 2)], offset_start=0)
        pid = self._save_profiles('session', count=1, interval_min=0)[0]
        now = self.clock()
        sess_conn = self.desk._db['session']
        _seed_history(sess_conn, [pid], now, events_per_row=2)

        # Preview first while history is valid so we can test _start corruption later.
        preview = self.desk.handle('provider-trial', dict(
            action='preview', storage='session', providers=['Alpha', 'Beta'], profile_id=pid, sample=2,
        ))
        self.assertTrue(preview['ready'])

        # Corrupt one event's origin inside a multi-event JSON blob while keeping another valid event.
        target_aid = ids_map['Alpha'][0]
        stamp_valid = now - 5
        mixed_events = json.dumps([
            [now - 60, 'javascript:bad', pid, 'passed', 5.0, 'US', 64, 4],
            [stamp_valid, 'https://qa.invalid', pid, 'passed', 10.0, 'US', 128, 4],
        ], separators=(',', ':'))
        with sess_conn:
            sess_conn.execute('UPDATE personal_history SET events=? WHERE id=?', (mixed_events, target_aid))

        with self.assertRaisesRegex(ValueError, 'invalid_history'):
            self.desk.handle('provider-trial', dict(action='options', storage='session'))
        with self.assertRaisesRegex(ValueError, 'invalid_history'):
            self.desk.handle('provider-trial', dict(
                action='preview', storage='session', providers=['Alpha', 'Beta'], profile_id=pid, sample=2,
            ))
        with self.assertRaisesRegex(ValueError, 'invalid_history'):
            self.desk.handle('provider-trial', dict(action='start', ticket=preview['ticket'], confirm=True))

        run = dict(
            id='0011223344556677', storage='session', profile_id=pid,
            providers=('Alpha', 'Beta'), sample=1,
            selected_ids=(target_aid, ids_map['Beta'][0]),
            provider_of={target_aid: 'Alpha', ids_map['Beta'][0]: 'Beta'},
            estimates=provider_trial._estimates(1, 2, None),
            started_at=now - 10, finished_at=None, stopped=False,
            vault_ref=None, session_ref=lambda: self.desk._session, connection=sess_conn,
            worker=threading.current_thread(),
            progress=dict(checked=2, total=2, skipped=0),
            outcomes={'passed': 2},
            recorded={target_aid: stamp_valid, ids_map['Beta'][0]: now - 7260},
            results=None,
        )
        with self.assertRaisesRegex(ValueError, 'invalid_history'):
            self.desk.trial._collect_results(run)

        self.desk.trial._run = run
        with self.desk.lock:
            self.desk.trial.on_finished()
        self.assertIsNone(run['results'])
        self.assertEqual(run['progress']['error'], 'unavailable')

        # Restore valid history and test invalid endpoint/canonical record detection.
        _seed_history(sess_conn, [pid], now, events_per_row=1)
        empty_prov_id = _seed_accounts(self.desk, 'session', [('', 1)], offset_start=900)[''][0]
        # Corrupt endpoints.canonical for empty-provider row first -> _options must still fail closed.
        empty_ep_id, empty_canon = sess_conn.execute(
            'SELECT e.id, e.canonical FROM accesses a JOIN endpoints e ON e.id=a.endpoint_id WHERE a.id=?',
            (empty_prov_id,),
        ).fetchone()
        with sess_conn:
            sess_conn.execute("UPDATE endpoints SET canonical='http://tampered.invalid:9999' WHERE id=?", (empty_ep_id,))
        with self.assertRaisesRegex(PersonalError, 'invalid_record'):
            self.desk.handle('provider-trial', dict(action='options', storage='session'))
        with sess_conn:
            sess_conn.execute('UPDATE endpoints SET canonical=? WHERE id=?', (empty_canon, empty_ep_id))

        # Corrupt Alpha row's endpoints.canonical -> _options, _preview, and _start must all raise invalid_record.
        preview2 = self.desk.handle('provider-trial', dict(
            action='preview', storage='session', providers=['Alpha', 'Beta'], profile_id=pid, sample=2,
        ))
        target_ep_id = sess_conn.execute('SELECT endpoint_id FROM accesses WHERE id=?', (target_aid,)).fetchone()[0]
        with sess_conn:
            sess_conn.execute("UPDATE endpoints SET canonical='http://tampered.invalid:9999' WHERE id=?", (target_ep_id,))
        with self.assertRaisesRegex(PersonalError, 'invalid_record'):
            self.desk.handle('provider-trial', dict(action='options', storage='session'))
        with self.assertRaisesRegex(PersonalError, 'invalid_record'):
            self.desk.handle('provider-trial', dict(
                action='preview', storage='session', providers=['Alpha', 'Beta'], profile_id=pid, sample=2,
            ))
        with self.assertRaisesRegex(PersonalError, 'invalid_record'):
            self.desk.handle('provider-trial', dict(action='start', ticket=preview2['ticket'], confirm=True))

    def test_behavior_parity_with_reference_desk_items_and_real_boundaries(self):
        providers = ['Alpha', 'Beta']
        # Alpha has 13 accounts testing every boundary; Beta has 2 clean accounts.
        a_ids = _seed_accounts(self.desk, 'session', [('  Alpha  ', 13), ('Beta', 2)], offset_start=0)['  Alpha  ']
        pid = self._save_profiles('session', count=1, interval_min=10)[0]
        now = self.clock()
        today = date.today()
        sess_conn = self.desk._db['session']

        with sess_conn:
            sess_conn.execute(personal_history._HISTORY)
            sess_conn.execute(personal_history._EVIDENCE)
            sess_conn.execute(
                'CREATE TABLE IF NOT EXISTS private_traffic('
                'id TEXT PRIMARY KEY REFERENCES personal(id) ON DELETE CASCADE, bytes INTEGER NOT NULL)'
            )
            sess_conn.execute(
                'CREATE TABLE IF NOT EXISTS private_holds('
                'id TEXT PRIMARY KEY REFERENCES personal(id) ON DELETE CASCADE, ceiling INTEGER NOT NULL)'
            )
            # 0: expires == today (eligible)
            sess_conn.execute('UPDATE personal SET expires=? WHERE id=?', (today.isoformat(), a_ids[0]))
            # 1: expires == yesterday (unusable)
            sess_conn.execute('UPDATE personal SET expires=? WHERE id=?',
                              ((today - timedelta(days=1)).isoformat(), a_ids[1]))
            # 2: access_revision != revision (unusable)
            sess_conn.execute('UPDATE accesses SET access_revision=2 WHERE id=?', (a_ids[2],))
            # 3: delete_pending (unusable)
            sess_conn.execute("UPDATE personal SET status='delete_pending' WHERE id=?", (a_ids[3],))
            # 4: limit_mb == 1, traffic == 1_000_000 - MAX_CHECK_BYTES (eligible)
            sess_conn.execute('UPDATE personal SET limit_mb=1 WHERE id=?', (a_ids[4],))
            sess_conn.execute('INSERT INTO private_traffic VALUES(?,?)',
                              (a_ids[4], 1_000_000 - provider_trial.MAX_CHECK_BYTES))
            # 5: limit_mb == 1, traffic == 1_000_000 - MAX_CHECK_BYTES + 1 (budget)
            sess_conn.execute('UPDATE personal SET limit_mb=1 WHERE id=?', (a_ids[5],))
            sess_conn.execute('INSERT INTO private_traffic VALUES(?,?)',
                              (a_ids[5], 1_000_000 - provider_trial.MAX_CHECK_BYTES + 1))
            # 6: limit_mb == 1, hold ceiling over limit (budget)
            sess_conn.execute('UPDATE personal SET limit_mb=1 WHERE id=?', (a_ids[6],))
            sess_conn.execute('INSERT INTO private_holds VALUES(?,?)',
                              (a_ids[6], 1_000_000 - provider_trial.MAX_CHECK_BYTES + 1))
            # 7: profile check at exact boundary now - 600 (eligible)
            sess_conn.execute(
                'INSERT INTO personal_history VALUES(?,?,?,?,?,?,?)',
                (a_ids[7], 1, now - 3600, None, 0, None, json.dumps(
                    [[now - 600, 'https://qa.invalid', pid, 'passed', 5.0, 'US', 64, 4]], separators=(',', ':'),
                )),
            )
            # 8: profile check at now - 600 + 0.001 (cooldown)
            sess_conn.execute(
                'INSERT INTO personal_history VALUES(?,?,?,?,?,?,?)',
                (a_ids[8], 1, now - 3600, None, 0, None, json.dumps(
                    [[now - 599.999, 'https://qa.invalid', pid, 'passed', 5.0, 'US', 64, 4]], separators=(',', ':'),
                )),
            )
            # 9: trimmed_at at exact boundary now - 600 (eligible) vs 10: trimmed_at inside cooldown (cooldown)
            sess_conn.execute(
                'INSERT INTO personal_history VALUES(?,?,?,?,?,?,?)',
                (a_ids[9], 1, now - 3600, None, 0, now - 600, '[]'),
            )
            sess_conn.execute(
                'INSERT INTO personal_history VALUES(?,?,?,?,?,?,?)',
                (a_ids[10], 1, now - 3600, None, 0, now - 599.999, '[]'),
            )
            # 11: prior_streak == 2 + proxy_error (quarantined)
            sess_conn.execute(
                'INSERT INTO personal_history VALUES(?,?,?,?,?,?,?)',
                (a_ids[11], 1, now - 3600, None, 2, None, json.dumps(
                    [[now - 1200, 'https://qa.invalid', pid, 'proxy_error', None, None, 0, None]], separators=(',', ':'),
                )),
            )
            # 12: prior_streak == 2 + passed (eligible), plus legacy pre-history failure on a_ids[0] is NOT quarantined
            sess_conn.execute(
                'INSERT INTO personal_history VALUES(?,?,?,?,?,?,?)',
                (a_ids[12], 1, now - 3600, None, 2, None, json.dumps(
                    [[now - 1200, 'https://qa.invalid', pid, 'passed', 8.0, 'US', 64, 4]], separators=(',', ':'),
                )),
            )
            sess_conn.execute("UPDATE personal SET status='proxy_error', checked_at=? WHERE id=?",
                              (now - 1500, a_ids[0]))

        # Compare _storage_items against reference desk._items()
        ref_items = list(self.desk._items())
        trial_items = provider_trial._storage_items(
            self.desk, 'session', providers=providers, profile_id=pid,
        )
        rules = provider_trial._load_denylist(self.home)
        ref_alpha = [it for it in ref_items if it['provider'].strip() == 'Alpha']
        trial_alpha = [it for it in trial_items if it['provider'].strip() == 'Alpha']
        self.assertEqual(len(trial_alpha), len(ref_alpha))
        for ref_it, tr_it in zip(ref_alpha, trial_alpha):
            self.assertEqual(
                provider_trial._item_skip_reason(self.desk, tr_it, pid, 10, rules, now),
                provider_trial._item_skip_reason(self.desk, ref_it, pid, 10, rules, now),
            )
            self.assertEqual(
                provider_trial._sort_key(tr_it, pid),
                provider_trial._sort_key(ref_it, pid),
            )

        # Provider budget boundary: sample=2 requires 2 * MAX_CHECK_BYTES
        exact_cap = 2 * provider_trial.MAX_CHECK_BYTES
        self.desk.handle('provider-budget', dict(
            storage='session', provider='Alpha', period='day', limit_bytes=exact_cap - 1, confirm=True,
        ))
        with self.assertRaisesRegex(PersonalError, 'budget_exhausted'):
            self.desk.handle('provider-trial', dict(
                action='preview', storage='session', providers=providers, profile_id=pid, sample=2,
            ))
        self.desk.handle('provider-budget', dict(
            storage='session', provider='Alpha', period='day', limit_bytes=exact_cap, confirm=True,
        ))

        preview = self.desk.handle('provider-trial', dict(
            action='preview', storage='session', providers=providers, profile_id=pid, sample=2,
        ))
        self.assertTrue(preview['ready'])
        alpha_row = preview['per_provider'][0]
        self.assertEqual(alpha_row['total'], 13)
        self.assertEqual(alpha_row['eligible'], 5)
        self.assertEqual(alpha_row['skipped'], dict(
            unusable=3, quarantined=1, busy=0, cooldown=2, budget=2, denied=0,
        ))
        # Also verify _options eligible_base parity (interval_min=0 ignores profile/trimmed_at cooldown)
        opts = self.desk.handle('provider-trial', dict(action='options', storage='session'))
        opt_alpha = next(p for p in opts['providers'] if p['provider'] == 'Alpha')
        ref_base_elig = sum(
            1 for it in ref_alpha
            if provider_trial._item_skip_reason(self.desk, it, '', 0, rules, now) is None
        )
        self.assertEqual(opt_alpha['total'], 13)
        self.assertEqual(opt_alpha['eligible_base'], ref_base_elig)


def run_scaling_benchmark():
    """Run reproducible synthetic scaling benchmark for _options, _preview, _collect_results, and _status."""
    with tempfile.TemporaryDirectory() as tmp:
        desk = personal.PersonalDesk(Path(tmp), system_vault_factory=secrets.MemoryVault)
        try:
            _seed_accounts(
                desk, 'session',
                [(f'Prov{p}', 100) for p in range(5)] + [(f'Other{p}', 100) for p in range(15)],
                offset_start=0,
            )
            _seed_accounts(desk, 'system', [(f'SysProv{p}', 100) for p in range(5)], offset_start=2000)

            pids = []
            for k in range(10):
                res = desk.handle('profile-save', dict(
                    storage='session', name=f'prof-{k}', target=f'https://qa.invalid/p{k}',
                    expected_status=200, interval_min=10,
                ))
                pids.append(res['profiles'][-1]['id'])
            target_pid = pids[0]
            now = time.time()
            _seed_history(desk._db['session'], pids, now, events_per_row=64)
            _seed_history(desk._db['system'], pids, now, events_per_row=64)
            conn = desk._db['session']
            _seed_budgets(conn, 200, now)
            providers = [f'Prov{p}' for p in range(5)]
            for p in providers:
                desk.handle('provider-budget', dict(
                    storage='session', provider=p, period='day', limit_bytes=50_000_000, confirm=True,
                ))

            opts_times = []
            for _ in range(3):
                t0 = time.perf_counter()
                desk.handle('provider-trial', dict(action='options', storage='session'))
                opts_times.append((time.perf_counter() - t0) * 1000)

            prev_times = []
            for _ in range(3):
                t0 = time.perf_counter()
                prev = desk.handle('provider-trial', dict(
                    action='preview', storage='session', providers=providers, profile_id=target_pid, sample=40,
                ))
                prev_times.append((time.perf_counter() - t0) * 1000)

            pending = desk.trial._pending
            selected_ids = pending['selected_ids']
            recorded = {}
            with conn:
                for i, aid in enumerate(selected_ids):
                    stamp = now - 10 + i * 0.001
                    recorded[aid] = stamp
                    evs = [
                        [now - 7200 - (127 - j) * 60, 'https://qa.invalid', pids[j % len(pids)], 'passed', 12.5, 'US', 128, 4]
                        for j in range(127)
                    ]
                    evs.append([stamp, 'https://qa.invalid', target_pid, 'passed', 15.0 + (i % 20), 'US', 256, 4])
                    conn.execute('UPDATE personal_history SET events=? WHERE id=?', (json.dumps(evs, separators=(',', ':')), aid))

            fake_run = dict(
                id='abcdef0123456789', storage='session', profile_id=target_pid,
                providers=tuple(providers), sample=40, selected_ids=selected_ids,
                provider_of=pending['provider_of'], estimates=dict(pending['estimates']),
                started_at=now - 10, finished_at=now, stopped=False,
                vault_ref=None, session_ref=lambda: desk._session, connection=conn,
                worker=None, progress=dict(checked=200, total=200, skipped=0),
                outcomes={'passed': 200}, recorded=recorded, results=None,
            )
            collect_times = []
            for _ in range(5):
                t0 = time.perf_counter()
                results = desk.trial._collect_results(fake_run)
                collect_times.append((time.perf_counter() - t0) * 1000)

            fake_run['results'] = results
            desk.trial._run = fake_run
            status_times = []
            for _ in range(3):
                t0 = time.perf_counter()
                for _ in range(1000):
                    desk.handle('provider-trial', dict(action='status'))
                status_times.append((time.perf_counter() - t0) * 1000)

            return dict(
                options_ms=round(sorted(opts_times)[1], 2),
                preview_ms=round(sorted(prev_times)[1], 2),
                collect_results_ms=round(sorted(collect_times)[2], 2),
                status_1000_ms=round(sorted(status_times)[1], 2),
            )
        finally:
            desk.close()


if __name__ == '__main__':
    print(json.dumps(run_scaling_benchmark(), indent=2))
    unittest.main()

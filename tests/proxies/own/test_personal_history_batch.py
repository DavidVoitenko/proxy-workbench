"""Private history work counts and compatibility for saved checks, offline."""
import json
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import desk as personal, check as personal_check, history
from tests.support.offline_guard import offline_network
from tests.proxies.providers.test_provider_trial_scaling import HTTPS_TARGET, _seed_accounts, _seed_history


class HistoryBatchTests(unittest.TestCase):
    @unittest.skipUnless(file_vault.supported(), 'requires an encrypted SQLite vault')
    def test_save_reopen_and_continue_full_histories(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        desk = personal.PersonalDesk(home, system_vault_factory=lambda: None)
        self.addCleanup(desk.close)
        password = 'offline-synthetic-password'
        desk.handle('vault-create', dict(password=password, confirm=True))
        ids = _seed_accounts(desk, 'file', [('Owner', 100)])['Owner']
        tasks = [history.profile_id(HTTPS_TARGET + path) for path in ('', '/other')]
        _seed_history(desk._db['file'], tasks, int(time.time()), events_per_row=history.MAX_HISTORY)
        raw, = desk._db['file'].execute('SELECT events FROM personal_history LIMIT 1').fetchone()
        before = json.loads(raw)
        sent = []

        async def simulate(store, access, *args, **kwargs):
            if not sent:
                desk.stop.set()  # Stop before recording the first reply.
            sent.append(access.id)
            return 'passed', 10, None, 'passed', 0, None

        def run(action, **fields):
            desk.handle(action, dict(target=HTTPS_TARGET, **fields), launch_limits=dict(workers=1, rate=10))
            desk.worker.join(10)
            self.assertFalse(desk.running)
            self.assertNotIn('error', desk.progress)

        def reopen():
            desk.handle('vault-lock', {})
            desk.handle('vault-unlock', dict(password=password))
            return desk.handle('list', {})

        self.enterContext(patch.object(personal_check, 'check_one', simulate))
        with patch.object(history, '_history_origin', wraps=history._history_origin) as redact:
            run('check', ids=ids)
            self.assertEqual(redact.call_count, len(tasks) * len(ids))
        token = desk.handle('list', {})['remaining']['token']
        desk.handle('check-save', dict(token=token, confirm=True))
        plan, = reopen()['saved_checks']
        self.assertEqual(plan['pending'], len(ids))

        # A corrupt last observation must still block a fresh admission, even
        # when its origin and task were valid earlier in the very same row.
        conn = desk._db['file']
        broken = [*before[:-1], [True, *before[-1][1:]]]
        conn.execute('UPDATE personal_history SET events=? WHERE id=?', (json.dumps(broken), ids[-1]))
        with self.assertRaisesRegex(ValueError, 'invalid_history'):
            run('check-resume', token=plan['token'], confirm=True)
        conn.execute('UPDATE personal_history SET events=? WHERE id=?', (raw, ids[-1]))

        writes = []

        def encode(value, **options):
            if isinstance(value, history._Event):
                writes.append(1)
            elif isinstance(value, list) and value and isinstance(value[0], history._Event):
                writes.append(len(value))
            return json.dumps(value, **options)

        with patch.object(history, 'json', SimpleNamespace(loads=json.loads, dumps=encode)):
            run('check-resume', token=plan['token'], confirm=True)
        self.assertEqual(sent, [ids[0], *ids])
        self.assertEqual(writes, [history.MAX_HISTORY] * len(ids))
        done = reopen()
        self.assertEqual(done['saved_checks'], [])
        self.assertEqual(done['progress']['checked'], len(ids))
        for cut, raw in desk._db['file'].execute('SELECT trimmed_at,events FROM personal_history'):
            self.assertEqual(cut, before[0][0])
            self.assertEqual(json.loads(raw)[:-1], before[1:])

    def test_exact_byte_boundary_and_multiple_oldest_rows_removed(self):
        events = [history._event(i, 'https://qa.invalid', 'f' * 24, 'passed', 10, 'US', 1, 4)
                  for i in range(10)]
        for dropped in (0, 1, 4):
            expected = json.dumps(events[dropped:], separators=(',', ':'))
            with self.subTest(dropped=dropped), patch.object(history, 'MAX_HISTORY_BYTES', len(expected)):
                self.assertEqual(history._pack_events(events), (events[dropped:], expected))
            with self.subTest(dropped=dropped), patch.object(history, 'MAX_HISTORY_BYTES', len(expected) - 1):
                kept, raw = history._pack_events(events)
                self.assertEqual(kept, events[dropped + 1:])
                self.assertEqual(raw, json.dumps(kept, separators=(',', ':')))

    def test_repeated_profiles_still_validate_both_fields_and_each_result(self):
        row = [1, 'https://192.0.2.1', 'a' * 24, 'passed', 10, 'us', 100, 4]
        failed = [2, *row[1:3], 'unknown', *row[4:]]
        first, second = history._events(json.dumps([row, failed]))
        self.assertNotIn('192.0.2.1', first.stored_origin)
        self.assertEqual(first.stored_origin, second.stored_origin)
        self.assertEqual((first.country, first.family, second.country, second.family), ('US', 4, None, None))
        for index, value in ((1, 'invalid'), (2, 'invalid'), (1, []), (2, {})):
            bad = row.copy()
            bad[index] = value
            with self.subTest(index=index, value=value), self.assertRaisesRegex(ValueError, 'invalid_history'):
                history._events(json.dumps([row, bad]))

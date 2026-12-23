"""Admission through the ordinary private desk, offline with an encrypted file."""
import asyncio
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import (
    desk as personal, check as personal_check, history as personal_history, profiles as personal_profiles,
)
from tests.support.offline_guard import offline_network
from tests.proxies.providers.test_provider_trial_scaling import HTTPS_TARGET, _seed_accounts, _seed_history


@unittest.skipUnless(file_vault.supported(), 'requires an encrypted SQLite vault')
class ManualAdmission(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desk = personal.PersonalDesk(home, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)
        self.password = 'offline-fixture-passphrase'
        self.desk.handle('vault-create', dict(password=self.password, confirm=True))
        self.enterContext(patch.object(personal_check, 'resolve_address', return_value='192.0.2.1'))
        self.sent = []

        def client(endpoint, address, auth, settings):
            async def reply(request):
                self.sent.append(endpoint.port)
                return httpx.Response(next(self.replies))
            return httpx.AsyncClient(transport=httpx.MockTransport(reply), trust_env=False)

        self.enterContext(patch.object(personal_check, 'private_client', client))

    def launch(self, body, replies=(), *, workers=1):
        self.replies = iter(replies)
        owner = threading.current_thread()
        reads = 0
        original = personal_history._events

        def count(raw):
            nonlocal reads
            if threading.current_thread() is owner:
                reads += 1
            return original(raw)

        with patch.object(personal_history, '_events', count), \
                patch.object(personal_history, '_stability_window', side_effect=AssertionError):
            self.desk.handle('check-resume' if 'token' in body else 'check', body,
                             launch_limits=dict(workers=workers, rate=10))
            self.desk.worker.join(10)
            self.assertFalse(self.desk.running)
        return reads

    def test_large_saved_tail_reads_only_pending_histories_and_commits_once(self):
        ids = _seed_accounts(self.desk, 'file', [('Owner', 900)])['Owner']
        chosen = ids[505::-1]
        conn = self.desk._db['file']
        spec = dict(target=HTTPS_TARGET, interval_min=30)
        task, config, minutes = personal_profiles.validate(spec)
        now = time.time()
        _seed_history(conn, [task], now, events_per_row=8)
        # Recent measurement, quarantined credentials and incomplete interval.
        for index, status in enumerate(['passed', 'auth_failed', 'auth_failed', 'auth_failed']):
            key = chosen[0 if index == 0 else 1]
            self.assertTrue(personal_history.record(conn, key, 1, config['targets'][0], status, 10, now - 60 + index))
        conn.execute('UPDATE personal_history SET trimmed_at=? WHERE id=?', (now - 90, chosen[2]))
        self.desk.handle('provider-limits', dict(limits={'Owner': 1}))
        body = dict(spec, ids=chosen, keep_remaining=True)
        # The original full listing path is the reference for admission and work.
        with patch.object(personal_history, '_events', wraps=personal_history._events) as decode:
            full = self.desk._selected(body)
            self.assertEqual(decode.call_count, 900)
        eligible = [i['id'] for i in personal_profiles.eligible(full, task, minutes, False, now)]
        self.assertEqual(eligible, chosen[3:])
        self.assertEqual(self.launch(body, [200, 407, 503]), 506)
        self.assertEqual(self.sent, [10502, 10501, 10500])
        paused = self.desk.handle('list', {})
        self.assertEqual(paused['progress']['skipped'], 3)
        self.assertEqual(paused['progress']['checked'], 2)
        plan, = paused['saved_checks']
        self.assertEqual(plan['pending'], 501)
        self.desk.handle('vault-lock', {})
        self.desk.handle('vault-unlock', dict(password=self.password))
        self.desk.handle('provider-limits', dict(limits={'Owner': 4}))
        ticket = self.desk.handle('preview', dict(text='late.invalid:8999'))['ticket']
        add = self.desk.handle('import', dict(storage='file', provider='Owner', ticket=ticket))
        fresh, = add['saved_checks']
        with self.assertRaisesRegex(personal.PersonalError, 'check_selection_changed'):
            self.launch(dict(spec, confirm=True, token=plan['token']))
        resume = dict(spec, confirm=True, token=fresh['token'])
        with self.assertRaisesRegex(personal.PersonalError, 'check_profile_changed'):
            self.launch(dict(resume, target=HTTPS_TARGET + '/changed'))
        attempted = []
        active = peak = 0

        async def passed(store, access, *args, **kwargs):
            nonlocal active, peak
            active += 1
            peak = max(active, peak)
            attempted.append(access.id)
            await asyncio.sleep(0)
            active -= 1
            return 'passed', 10, None, 'passed', 0, None

        with patch.object(personal_check, 'check_one', passed):
            self.assertEqual(self.launch(resume, workers=4), 501)
        self.assertEqual(peak, 1)
        self.assertEqual(attempted, eligible[2:])
        done = self.desk.handle('list', {})
        self.assertEqual(done['saved_checks'], [])
        self.assertEqual(done['progress']['checked'], 501)
        before = {row['id']: row for row in add['items']}
        for item in done['items']:
            prior = before[item['id']]
            if item['id'] in attempted:
                self.assertEqual(item['history']['checks_7d'], prior['history']['checks_7d'] + 1)
                self.assertEqual(item['status'], 'passed')
            else:
                self.assertEqual(item, prior)

    def test_ephemeral_resume_and_recent_success_use_current_selected_history(self):
        ids = _seed_accounts(self.desk, 'file', [('Owner', 720)])['Owner']
        spec = dict(target=HTTPS_TARGET)
        task, _, _ = personal_profiles.validate(spec)
        _seed_history(self.desk._db['file'], [task], time.time(), events_per_row=1)
        with patch.object(personal_check, 'resolve_address', side_effect=TimeoutError):
            # Distinct hosts are required for silence to pause a check.
            for i in range(3):
                ticket = self.desk.handle('preview', dict(text=f'edge{i}.invalid:8900'))['ticket']
                self.desk.handle('import', dict(storage='file', ticket=ticket))
            edges = [i['id'] for i in self.desk.handle('list', {})['items'] if 'edge' in i['proxy']]
            self.assertEqual(self.launch(dict(spec, ids=edges + ids[:500])), 503)
        paused = self.desk.handle('list', {})
        self.assertEqual(paused['progress']['error'], 'network_uncertain')
        self.assertEqual(paused['remaining']['pending'], 503)
        resume = dict(spec, confirm=True, token=paused['remaining']['token'])
        self.assertEqual(self.launch(resume, [503]), 503)
        self.assertEqual(self.sent, [8900])

    def test_saved_credential_change_or_missing_approval_blocks_resume(self):
        ticket = self.desk.handle('preview', dict(text='owner.invalid:8765:example:fixture-marker'))['ticket']
        row, = self.desk.handle('import', dict(storage='file', ticket=ticket))['items']
        spec = dict(target=HTTPS_TARGET, retry_quarantined=True)
        self.launch(dict(spec, ids=[row['id']], keep_remaining=True), [503])
        plan, = self.desk.handle('list', {})['saved_checks']
        resume = dict(spec, confirm=True, token=plan['token'])
        with self.assertRaisesRegex(personal.PersonalError, 'invalid_request'):
            self.launch(dict(resume, retry_quarantined=False))
        with patch.object(self.desk._file, 'state', return_value='missing'):
            with self.assertRaisesRegex(personal.PersonalError, 'vault_unavailable'):
                self.launch(resume)
        self.desk.handle('rotate', dict(ids=[row['id']], password='rotated-marker'))
        with self.assertRaisesRegex(personal.PersonalError, 'check_selection_changed'):
            self.launch(resume)
        self.assertEqual(self.sent, [8765])
        self.assertNotIn('marker', repr(self.desk.handle('list', {})))

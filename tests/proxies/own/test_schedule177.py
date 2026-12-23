"""Private schedule recovery through the local desktop API and an offline transport."""
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

# personal_schedule is imported here and not at the first use: its default clock would keep the patched time for all later tests.
from proxy_workbench.base import file_vault  # noqa: F401
from proxy_workbench.proxies.own import check as personal_check, schedule as personal_schedule  # noqa: F401
from proxy_workbench.desktop.updates import version_notice  # noqa: F401
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture


SITE = 'https://test.invalid/health'
PHRASE = 'synthetic-only-test-passphrase'


class ScheduleRecovery(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.now = 1800000000
        self.elapsed = 100000
        self.calls = []
        self.replies = []
        self.enterContext(patch.object(time, 'time', lambda: self.now))
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        self.enterContext(patch.object(personal_check, 'resolve_address', return_value='192.0.2.1'))
        self.enterContext(patch.object(personal_check, 'private_client', side_effect=self.client))
        self.open()
        self.addCleanup(lambda: self.server.close())

    def open(self):
        self.server = ServerFixture(self.home)
        self.desk = self.server.app.personal
        self.desk._factory = lambda: None
        self.schedule = self.desk.schedule
        self.schedule.background = False
        self.schedule.clock = lambda: self.now
        self.schedule.monotonic = lambda: self.elapsed

    def restart(self, snapshot=None):
        self.server.close()
        if snapshot is not None:
            # Discard all shutdown writes, as if the process had died at the snapshot.
            (self.home / file_vault.FILENAME).write_bytes(snapshot)
        self.open()
        self.api('vault-unlock', password=PHRASE)
        self.assertEqual(self.api('schedule', action='list')['plans'], [])
        self.assertIsNone(self.desk.worker)

    def api(self, operation, status=200, **body):
        response = self.server.client.post('/api/personal/' + operation, json=body)
        self.assertEqual(response.status_code, status, response.text[:128])
        if operation == 'schedule':
            self.assertNotIn('invalid/health', response.text)
            self.assertNotIn('fixture-login', response.text)
        return response.json()

    def client(self, endpoint, address, auth, settings):
        def answer(request):
            self.calls.append((endpoint.port - 8100, self.desk._check_queue.limits.get('mine')))
            reply = self.replies.pop(0)
            if callable(reply):
                reply = reply()
            if isinstance(reply, tuple):
                return httpx.Response(reply[0], headers={'Retry-After': str(reply[1])})
            return httpx.Response(reply)
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    def prepare(self, storage='session'):
        self.storage = storage
        if storage == 'file':
            self.api('vault-create', password=PHRASE, confirm=True)
        text = '\n'.join(f'host-{i}.invalid:{8100+i}:fixture-login:fixture-password' for i in range(5))
        ticket = self.api('preview', text=text)['ticket']
        rows = self.api('import', storage=storage, ticket=ticket, provider='Mine', limit_mb=1)['items']
        self.ids = [row['id'] for row in sorted(rows, key=lambda row: row['proxy'])]
        self.api('provider-limits', limits={'Mine': 1})
        self.profile = self.api('profile-save', storage=storage, name='fixture', target=SITE)['profiles'][0]['id']
        return self.create()

    def create(self):
        view = self.api('schedule', action='create', confirm=True, storage=self.storage,
                        ids=self.ids, profile_id=self.profile, interval_min=15)
        self.plan = view['created']
        return view['plans'][0]

    def tick(self, seconds, replies=None, *, finish=True):
        self.now += seconds
        self.elapsed += seconds
        self.replies = list(replies or ())
        event = self.schedule.action(dict(action='run-due'))
        if replies is None:
            self.assertIsNone(event['started'], event)
        else:
            self.assertEqual(event['started'], self.plan, event)
            self.desk.worker.join(5)
            self.assertFalse(self.desk.running)
            self.assertEqual(self.replies, [])
            if finish:
                event = self.schedule.action(dict(action='run-due'))
                self.assertEqual(event['finished'], self.plan)
        return event['plans'][0]

    def test_two_pauses_then_only_the_eligible_remainder_and_normal_cadence(self):
        self.prepare()
        self.replies = [503]
        self.api('check', ids=self.ids[:1], target=SITE)
        self.desk.worker.join(5)
        token = self.api('list')['remaining']['token']
        self.calls.clear()
        first = self.tick(900, [200, 502, 502, 502])
        self.assertEqual((first['pending'], first['last']['passed'], first['failures']), (4, 1, 1))
        self.assertEqual(first['backoff_until'], self.now + 1800)
        self.assertEqual(self.api('list')['remaining']['token'], token)
        self.tick(1799)
        second = self.tick(1, [200, (429, 4800)])
        self.assertEqual((second['pending'], second['last']['passed'], second['failures']), (3, 2, 2))
        self.assertEqual(second['backoff_until'], self.now + 4800)
        self.now += 5000  # calendar correction cannot consume elapsed time
        self.tick(4799)
        conn = self.desk._db['session']
        conn.execute('CREATE TABLE private_holds(id TEXT PRIMARY KEY, ceiling INTEGER NOT NULL)')
        conn.execute('INSERT INTO private_holds VALUES(?,1000000)', (self.ids[3],))
        final = self.tick(1, [200, 200])
        self.assertNotIn('pending', final)
        self.assertEqual((final['last']['checked'], final['last']['skipped'], final['failures']), (4, 1, 0))
        self.assertEqual([i for i, cap in self.calls], [0, 1, 2, 3, 1, 2, 2, 4])
        self.tick(900, [200] * 4)
        self.assertEqual([i for i, cap in self.calls[-4:]], [0, 1, 2, 4])

    @unittest.skipUnless(file_vault.supported(), 'encrypted file unavailable')
    def test_worker_saves_before_collection_and_restart_needs_new_network_grant(self):
        self.prepare('file')
        self.schedule.plans[self.plan]['network_limit'] = SimpleNamespace(allowed=lambda: True)
        self.tick(900, [200, (504, 7200)], finish=False)
        self.assertEqual(self.api('list')['saved_checks'], [])
        self.restart()
        self.ids.reverse()
        self.assertTrue(self.create()['network_paused'])
        self.api('check', 400, target=SITE, ids=self.ids)
        pending = self.tick(7199)
        self.assertEqual(pending['pending'], 4)
        self.assertTrue(pending['network_paused'])
        allowed = False
        self.schedule.plans[self.plan]['network_limit'] = SimpleNamespace(allowed=lambda: allowed)
        self.tick(1)
        allowed = True
        final = self.tick(0, [200] * 4)
        self.assertEqual(self.calls, [(i, 1) for i in (0, 1, 1, 2, 3, 4)])
        self.assertEqual(final['last']['passed'], 5)
        self.restart()
        self.assertNotIn('pending', self.create())

    @unittest.skipUnless(file_vault.supported(), 'encrypted file unavailable')
    def test_plain_maintenance_backoff_saved_and_rotation_blocks_entire_remainder(self):
        self.prepare('file')
        self.tick(900, [200, 504, 504, 504])
        self.restart()
        restored = self.create()
        self.assertEqual(restored['backoff_until'], self.now + 1800)
        self.tick(1799)
        self.api('rotate', ids=self.ids[:1], password='fixture-replacement')
        self.assertEqual(self.tick(1)['reason'], 'revision_changed')
        self.assertEqual(len(self.calls), 4)

    @unittest.skipUnless(file_vault.supported(), 'encrypted file unavailable')
    def test_delete_discards_tail_but_does_not_clear_site_retry_after(self):
        self.prepare('file')
        self.tick(900, [200, (503, 3600)])
        self.api('schedule', action='delete', id=self.plan)
        self.restart()
        self.assertNotIn('pending', self.create())
        delayed = self.tick(900)
        self.assertEqual(delayed['state'], 'active')
        self.assertEqual(delayed['backoff_until'], self.now + 2700)
        self.tick(2699)
        self.api('provider-limits', limits={'Mine': 1})
        self.tick(1, [200] * 5)
        self.assertEqual([i for i, cap in self.calls], [0, 1, 0, 1, 2, 3, 4])

    def stalled_run(self):
        entered, release = threading.Event(), threading.Event()

        def stall():
            entered.set()
            release.wait(5)
            return 200

        self.addCleanup(release.set)
        self.replies = [200, stall, 200, 200, 200]
        self.now += 900
        self.elapsed += 900
        self.assertEqual(self.schedule.action(dict(action='run-due'))['started'], self.plan)
        self.assertTrue(entered.wait(5))
        self.assertEqual(self.desk.progress['checked'], 1)
        return release

    @unittest.skipUnless(file_vault.supported(), 'encrypted file unavailable')
    def test_restart_from_live_poll_keeps_results_order_and_original_provider_ceiling(self):
        self.prepare('file')
        release = self.stalled_run()
        self.tick(2)
        snapshot = self.desk._file.path.read_bytes()
        with patch.object(self.desk._file, 'save', wraps=self.desk._file.save) as save:
            self.tick(2)
            save.assert_not_called()
        self.api('stop')
        release.set()
        self.restart(snapshot)
        self.ids.reverse()
        self.api('provider-limits', limits={'Mine': 3})
        row = self.create()
        self.assertEqual((row.get('pending'), (row['last'] or {}).get('passed')), (4, 1))
        self.assertEqual(sum(r['status'] == 'passed' for r in self.api('list')['items']), 1)
        self.tick(899)
        final = self.tick(1, [200] * 4)
        self.assertEqual(self.calls, [(i, 1) for i in (0, 1, 1, 2, 3, 4)])
        self.assertEqual(final['last']['passed'], 5)
        self.assertNotIn('pending', final)

    @unittest.skipUnless(file_vault.supported(), 'encrypted file unavailable')
    def test_initial_save_failure_prevents_dispatch(self):
        self.prepare('file')
        with patch.object(self.desk._file, 'save', side_effect=OSError):
            row = self.tick(900)
        self.assertEqual(row['reason'], 'vault_locked')
        self.assertNotIn('ids', row)
        if self.desk.worker:
            self.desk.worker.join(5)
        self.assertEqual(self.calls, [])
        self.restart()
        self.assertNotIn('pending', self.create())

    @unittest.skipUnless(file_vault.supported(), 'encrypted file unavailable')
    def test_failed_live_save_stops_dispatch_and_leaves_prior_checkpoint(self):
        self.prepare('file')
        release = self.stalled_run()
        with patch.object(self.desk._file, 'save', side_effect=OSError):
            row = self.tick(2)
        self.assertEqual(row['reason'], 'vault_locked')
        self.assertNotIn('ids', row)
        release.set()
        self.desk.worker.join(5)
        self.assertFalse(self.desk.running)
        self.assertEqual(self.calls, [(0, 1), (1, 1)])
        self.restart()
        restored = self.create()
        self.assertEqual((restored['pending'], restored['last']['checked']), (5, 0))
        self.api('rotate', ids=self.ids[:1], password='fixture-replacement')
        self.assertEqual(self.tick(900)['reason'], 'revision_changed')
        self.assertEqual(len(self.calls), 2)

    @unittest.skipUnless(file_vault.supported(), 'encrypted file unavailable')
    def test_deleted_live_checkpoint_does_not_return_after_worker_finishes(self):
        self.prepare('file')
        release = self.stalled_run()
        self.tick(2)
        self.api('schedule', action='delete', id=self.plan)
        release.set()
        self.desk.worker.join(5)
        self.assertFalse(self.desk.running)
        self.restart()
        self.assertNotIn('pending', self.create())
        self.assertEqual(sum(r['status'] == 'passed' for r in self.api('list')['items']), 1)
        self.assertEqual(self.calls, [(0, 1), (1, 1)])

    @unittest.skipUnless(file_vault.supported(), 'encrypted file unavailable')
    def test_restored_backoff_survives_forward_clock_step(self):
        self.prepare('file')
        self.tick(900, [200, 503])
        self.restart()
        self.create()
        self.now += 86400
        self.tick(1799)
        self.tick(1, [200] * 4)
        self.assertEqual(self.calls, [(i, 1) for i in (0, 1, 1, 2, 3, 4)])

    def test_profile_removed_during_pause_does_not_dispatch(self):
        self.prepare()
        self.tick(900, [200, 503])
        self.api('profile-delete', storage=self.storage, id=self.profile, confirm=True)
        self.assertEqual(self.tick(1800)['reason'], 'profile_changed')
        self.assertEqual(len(self.calls), 2)

    def test_revocation_stops_dispatch_and_keeps_confirmed_results(self):
        self.prepare()
        self.schedule.plans[self.plan]['network_limit'] = SimpleNamespace(
            allowed=lambda: not self.desk.progress.get('checked'))
        paused = self.tick(900, [200])
        self.assertEqual(paused['pending'], 4)
        self.assertTrue(paused['network_paused'])
        self.tick(3600)
        self.schedule.plans[self.plan]['network_limit'] = SimpleNamespace(allowed=lambda: True)
        self.assertEqual(self.tick(0, [200] * 4)['last']['passed'], 5)
        self.assertEqual([i for i, cap in self.calls], list(range(5)))

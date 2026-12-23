"""Read a frozen private run through Jobs and service-evidence, with simulated HTTPS."""
from contextlib import nullcontext
import json
import subprocess
import sys
import time
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import keys as apikeys
from proxy_workbench.proxies.sources import collection_find
from proxy_workbench.base.storage import db
from proxy_workbench.desktop.updates import desktop as desktop_updates, version_notice
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.proxies.health import outage_retry, history as target_health_history
from tests.proxies.health import test_digest_desktop165 as desktop
from tests.integrations import test_health_digest164 as cli
from tests.proxies.health import test_private_pause163 as search
from tests.proxies.checks import test_stored_pause161 as stored
from tests.support.offline_guard import offline_network
from tests.desktop.updates.test_inspection_browser import chrome


class PrivateRuns(cli._Digest):
    client = search.SearchInterruption.client
    segment = search.SearchInterruption.segment
    send = search.SearchInterruption.send
    start = search.SearchInterruption.start
    sweep = stored.StoredInterruption.start

    def setUp(self):
        search.SearchInterruption.setUp(self)
        self.enterContext(patch.object(desktop_updates.DesktopUpdates, 'start'))
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))

    def module(self, key):
        before = list(self.conn.iterdump())
        with offline_network() as guard:
            result = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', 'service-evidence',
                                     '--data', str(self.home), '--digest', '--job-id', key],
                                    check=True, capture_output=True, text=True, timeout=30)
            guard.collect_children()
            self.assertEqual(guard, [])
        self.assertEqual(result.stderr, '')
        self.assertEqual(before, list(self.conn.iterdump()))
        for marker in ('job-', 'fixture', '192.0.2.', '.invalid', self.group, 'requests"', 'resume_seq'):
            self.assertNotIn(marker, result.stdout)
        return json.loads(result.stdout)

    def test_reuse_is_coverage_only_and_stops_before_new_requests(self):
        self.start(want=1)
        self.segment(lambda i, s: 200, 'partial')
        key = self.start(want=1)
        self.segment(lambda i, s: 200, 'partial')
        self.assertEqual(self.calls, [])
        result = self.module(key)
        self.assertEqual(result['finding'], 'goal_reached')
        self.assertEqual(result['search'], dict(goal=1, found=1, successor=False, stopped_at_goal=True,
                                                 reused=1, reused_confirmed=1))
        queue = result['queue']
        self.assertEqual((queue['pending'], queue['complete'], queue['confirmed_percent']), (4, 1, 20))
        for service in result['services']:
            self.assertEqual((service['attempts'], service['confirmed'], service['repeats']), ({}, 1, 0))
        expires, = self.conn.execute('SELECT valid_until FROM results').fetchone()
        old = self.digest(key, expires)
        self.assertEqual(old['search']['found'], 1)
        self.assertEqual((old['queue']['confirmed'], old['search']['reused_confirmed']), (0, 0))
        self.assertFalse(old['fresh'])

    def test_search_paused_with_reuse_and_interruption_then_goal(self):
        self.start(want=1)
        self.segment(lambda i, s: 200, 'partial')
        key = self.start()
        self.segment(lambda i, s: 200 if i == 1 else httpx.ConnectTimeout('PRIVATE'), 'paused')
        paused = self.digest(key)
        self.assertEqual((paused['finding'], paused['queue']['confirmed'], paused['search']['found']),
                         ('timeout', 2, 2))
        self.assertEqual(paused['services'][0]['attempts'], {'passed': 1})
        self.assertEqual(paused['services'][0]['runs']['last_attempts']['silence'], 3)
        time.sleep(.025)
        self.store.resume(key)
        self.segment(lambda i, s: 200, 'partial')
        done = self.digest(key)
        self.assertEqual((done['finding'], done['runs'], done['queue']['pending']), ('goal_reached', 2, 2))
        self.assertEqual(done['services'][0]['attempts'], {'passed': 2})
        self.assertEqual(done['search']['reused_confirmed'], 1)
        self.assertEqual((done['queue']['confirmed'], done['queue']['unavailable']), (3, 0))

    def test_reuse_requires_the_original_queue_profile_and_network(self):
        self.start(want=1)
        self.segment(lambda i, s: 200, 'partial')
        key = self.start(want=1)
        self.segment(lambda i, s: 200, 'partial')
        self.reject_changes(key, (
            "UPDATE observations SET profile_id='other' WHERE job_id<>?",
            "UPDATE observations SET verdict=json_set(verdict,'$.network_id','other') WHERE job_id<>?",
            "UPDATE results SET job_id='other' WHERE job_id<>?",
            "UPDATE job_item SET observation_id=NULL WHERE job_id<>?",
            "UPDATE job SET profile_revision=2 WHERE id<>?"))

    def test_unprotected_run_types_and_429(self):
        def listed(identifier):
            page = gui.App.jobs_view(self.app, {'timeline':['recent']})
            return next(row for row in page['jobs'] if row['id'] == identifier)

        key = self.sweep(protect=False, want=2)
        self.segment(lambda i, s: 200, 'partial')
        self.assertNotIn('stored_run', listed(key))
        self.cli('--data', self.home, '--digest', '--job-id', key, error='history_unavailable')
        key = self.start(items=6, want=5)
        self.segment(lambda i, s: 429, 'partial')
        self.assertTrue(listed(key)['stored_run'])
        report = self.digest(key)
        self.assertEqual((report['finding'], report['search']['reused'], report['queue']['pending']),
                         ('rate_limit', 2, 4))
        self.assertEqual(report['services'][0]['attempts'], {})

    def test_confirmed_api_successor_keeps_only_its_reduced_goal_and_positions(self):
        outage_retry.handler(self.app, dict(action='protection', enabled=True))
        body = dict(profile_id='fixture', profile_revision=1, collection_id=self.group, workers=1, rate=100,
                    private_find=True, no_sources=True, want=2,
                    budget=dict(max_items=3, max_requests=18, max_bytes=32768, max_seconds=15))

        def approve(key):
            preview = self.send('checks/plan', body, 'preview-' + key)
            self.job = self.send('checks/run', dict(body, confirm_plan=True, plan_id=preview['plan_id']),
                                 key, 202)['job_id']
            return self.job

        root = approve('first')
        self.segment(lambda i, s: 200 if not i else 400, 'succeeded')
        body['advance_from'] = root
        key = approve('second')
        self.segment(lambda i, s: 503, 'paused')
        self.assertEqual(self.digest(root)['search']['found'], 1)
        child = self.digest(key)
        self.assertEqual(child['queue']['total'], 3)
        self.assertEqual((child['search']['goal'], child['search']['found']), (1, 0))
        self.assertTrue(child['search']['successor'])
        time.sleep(.025)
        self.store.resume(key)
        self.segment(lambda i, s: 200, 'partial')
        done = self.digest(key)
        self.assertEqual(done['services'][1]['runs']['event'], 'recovery')
        self.assertEqual(done['services'][0]['attempts'], {'passed': 1})
        self.assertEqual((done['queue']['pending'], done['search']['found']), (2, 1))
        self.conn.execute("DELETE FROM checkpoint WHERE job_id=? AND name='find_plan'", (root,))
        self.conn.commit()
        self.cli('--data', self.home, '--digest', '--job-id', key, error='history_unavailable')

    def test_sweep_own_wait_only_then_recovery(self):
        key = self.sweep()
        saved = self.segment(lambda i, s: httpx.Response(503, headers={'Retry-After': '60'}), 'paused')
        other = db.create_collection(self.conn, 'Different')
        self.conn.commit()
        extra = self.store.submit('check', jobs.Scope(other, 'fixture', 1))
        self.store.save_checkpoint(extra.id, 'execution', dict(next_attempt_at=time.time() + 180))
        paused = self.module(key)
        self.assertNotIn('search', paused)
        self.assertEqual((paused['finding'], paused['queue']['pending']), ('service_pause', 6))
        self.assertTrue(0 < paused['wait_s'] <= 60)
        self.assertNotIn('wait_s', self.digest(key, saved['next_attempt_at'] + 1))
        self.store.cancel(extra.id)
        with patch.object(time, 'time', return_value=saved['next_attempt_at'] + 200):
            self.store.resume(key)
            self.segment(lambda i, s: 200, 'succeeded')
            done = self.digest(key)
        # Retry-After stopped dispatch before the second service was contacted.
        self.assertEqual([s['runs']['event'] for s in done['services']], ['recovery', None])
        self.assertEqual(done['queue']['confirmed'], 6)

    def reject_changes(self, key, mutations):
        for command in mutations:
            with self.subTest(sql=command), patch.object(target_health_history, 'journal',
                                                       return_value=nullcontext(self.conn)):
                self.conn.execute('BEGIN')
                try:
                    self.conn.execute(command, (key,))
                    self.cli('--data', self.home, '--digest', '--job-id', key, error='history_unavailable')
                finally:
                    self.conn.rollback()

    def test_scope_and_progress_fail_closed(self):
        key = self.start()
        self.segment(lambda i, s: 503, 'paused')
        self.reject_changes(key, (
            "DELETE FROM checkpoint WHERE name='find_pause' AND job_id=?",
            "DELETE FROM checkpoint WHERE name='execution' AND job_id=?",
            "UPDATE job SET scope_json=json_set(scope_json,'$.filters.want',2) WHERE id=?",
            "UPDATE checkpoint SET state_json=json_set(state_json,'$.raw_rows',1) WHERE name='collection' AND job_id=?",
            "UPDATE job_item SET access_revision=2 WHERE job_id=?",
            "UPDATE job_item SET endpoint_id=(SELECT endpoint_id FROM job_item LIMIT 1) WHERE job_id=?",
            "UPDATE membership SET origin='public' WHERE collection_id=(SELECT collection_id FROM job WHERE id=?)",
            "UPDATE profiles SET config=json_set(config,'$.request_profile_digest','PRIVATE') "
            "WHERE id=(SELECT profile_id FROM job WHERE id=?)"))
        self.cli('--data', self.home, '--digest', error='history_unavailable')
        self.cli('--data', self.home, '--batch', '--job-id', key, error='history_unavailable')

    def test_sweep_needs_seal_and_current_private_access(self):
        key = self.sweep(protect=False)
        self.segment(lambda i, s: 200, 'succeeded')
        self.assertEqual(self.digest(key)['queue']['complete'], 6)
        self.reject_changes(key, (
            "UPDATE checkpoint SET state_json=json_remove(state_json,'$.queue_digest') "
            "WHERE name='collection' AND job_id=?",
            "UPDATE job SET scope_json=json_set(scope_json,'$.filters.no_sources',0) WHERE id=?",
            "DELETE FROM membership WHERE collection_id=(SELECT collection_id FROM job WHERE id=?)",
            "UPDATE accesses SET access_revision=2 WHERE endpoint_id IN (SELECT endpoint_id FROM job_item WHERE job_id=?)"))

    @desktop.browser
    def test_reused_results_are_separate_from_attempts_in_jobs(self):
        from playwright.sync_api import expect

        self.start(want=1)
        self.segment(lambda i, s: 200, 'partial')
        key = self.start(want=2)
        self.segment(lambda i, s: 200, 'partial')
        page = chrome(self, 'pools')
        page.evaluate("setLang('ru')")
        page.locator(f'[data-job-digest="{key}"]').click()
        panel = page.locator('#https-digest-dialog')
        expect(panel).to_contain_text('Цель поиска достигнута')
        expect(panel).to_contain_text('Использовано прежних результатов · 1')
        expect(panel).to_contain_text('2 из 5 (40%)')
        expect(panel.locator('[data-digest-service="2"]')).to_contain_text('× 1')
        self.conn.execute("UPDATE membership SET origin='public'")
        self.conn.commit()
        panel.get_by_role('button', name='Обновить').click()
        expect(panel).to_contain_text('Очередь недоступна')
        expect(panel.locator('[data-digest-service]')).to_have_count(0)

    def desktop_successor(self):
        first = collection_find.handler(self.app, dict(action='start', collection_id=self.group,
            profile_id='fixture', profile_revision=1, workers=1, rate=100, want=2, max_items=3, confirm=True))
        self.job = first['job_id']
        self.segment(lambda i, s: 200 if i == 0 else 400, 'succeeded')
        state = collection_find.handler(self.app, dict(action='result', job_id=self.job))
        next_job = collection_find.handler(self.app, dict(action='advance', job_id=self.job,
                                            last_seq=state['last_seq'], confirm=True))
        self.job = next_job['job_id']
        return self.job

    def test_desktop_successor_without_saved_goal_does_not_borrow_the_parent_goal(self):
        key = self.desktop_successor()
        self.segment(lambda i, s: 200, 'partial')
        result = self.digest(key)
        self.assertEqual((result['search']['goal'], result['search']['found']), (None, 1))
        self.assertEqual((result['finding'], result['queue']['pending']), ('goal_reached', 2))
        self.assertNotIn('runs', result)

    @desktop.browser
    def test_desktop_search_successor_and_sweep_in_jobs(self):
        from playwright.sync_api import expect

        apikeys.ensure_schema(self.conn)
        self.conn.commit()
        sweep = self.sweep()
        self.segment(lambda i, s: 400, 'succeeded')
        # Age the earlier sweep so the search measures its own approved addresses.
        expires, = self.conn.execute('SELECT max(valid_until) FROM results').fetchone()
        with patch.object(time, 'time', return_value=expires + 5):
            key = self.desktop_successor()
            self.segment(lambda i, s: 503, 'paused')
        with patch.object(time, 'time', return_value=expires + 10):
            page = chrome(self, 'pools')
            panel = page.locator('#https-digest-dialog')
            sent = []
            page.on('request', lambda r: sent.append(r.post_data_json) if r.url.endswith(desktop.PATH) else None)
            page.locator(f'[data-job-digest="{key}"]').click()
            expect(panel).to_contain_text('matches in this queue 0 · queue goal 1')
            expect(panel).to_contain_text('HTTP 503')
            self.assertEqual(sent, [dict(digest=True, job_id=key, collection_id=self.group)])
            self.store.resume(key)
            self.segment(lambda i, s: 200, 'partial')
            before = list(self.conn.iterdump())
            panel.get_by_role('button', name='Refresh').click()
            expect(panel).to_contain_text('The search reached its goal')
            expect(panel).to_contain_text('Pending without a verdict · 2')
            expect(panel).to_contain_text('Successful check after a failure')
            expect(panel).to_contain_text('Unexpired passes · 1 of 3')
            self.assertEqual(before, list(self.conn.iterdump()))
            page.keyboard.press('Escape')
            page.locator(f'[data-job-digest="{sweep}"]').click()
            expect(panel).to_contain_text('Unexpired passes · 0 of 6')
            for marker in ('queue goal', '192.0.2.', '.invalid', 'workspace.', 'undefined', 'job-', '{'):
                self.assertNotIn(marker, panel.inner_text())

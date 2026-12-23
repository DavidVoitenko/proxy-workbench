"""Private service history through the CLI and Desktop, with simulated checks only."""
from contextlib import closing, nullcontext
import time
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.proxies.health import history as target_health_history
from tests.proxies.health import test_digest_desktop165 as desktop
from tests.integrations import test_health_digest164 as cli
from tests.proxies.sources import test_private_digest167 as runs
from tests.desktop.updates.test_inspection_browser import chrome
from tests.support.web_support import ServerFixture
from tests.support.workbench_support import add_candidate


def _wait_next_tick(case):
    last = getattr(case, '_last_tick', None)
    if last is not None:
        deadline = time.monotonic() + 2.0
        while time.time() <= last:
            case.assertLess(time.monotonic(), deadline, 'wall clock did not advance')
            time.sleep(0.005)

class History(cli._Digest):
    client = desktop.Private.client
    start = desktop.Private.start
    setUp = desktop.Private.setUp
    module = runs.PrivateRuns.module
    send = runs.PrivateRuns.send

    def segment(self, *args, **kwargs):
        _wait_next_tick(self)
        try:
            return desktop.Private.segment(self, *args, **kwargs)
        finally:
            self._last_tick = time.time()

    def check(self, answer, *, reverse=False):
        _wait_next_tick(self)
        if reverse:
            scope = jobs.Scope(self.group, 'fixture', 1, profile_digest='fixture',
                               budgets={'workers': 1, 'rate': 100})
            self.job = self.store.submit('check', scope, [
                jobs.QueueItem(endpoint_id=k, access_id=db.PUBLIC_ACCESS_ID, access_revision=1)
                for k in reversed(self.keys)]).id
        else:
            self.start(protect=False)
        self.segment(answer, 'succeeded')
        return self.job

    def test_module_and_desktop_follow_the_endpoint_not_the_position(self):
        def timeout(i, s):
            return 200 if i != 3 else httpx.ConnectTimeout('PRIVATE')

        first = self.check(timeout)
        second = self.check(timeout, reverse=True)
        self.assertEqual(self.digest(first)['history']['jobs'], 1)
        result = self.module(second)
        self.assertEqual((result['history']['jobs'], result['history']['paths']), (2, 6))
        self.assertFalse(result['history']['direct_confirmed'])
        for service in result['services']:
            trend = service['history']
            self.assertEqual((trend['finding'], trend['failed_item'], trend['consecutive']), ('repeated_path', 3, 2))
            self.assertEqual(service['attempts'], {'timeout': 1, 'passed': 5})
        calls = self.calls[:]
        client = self.enterContext(closing(ServerFixture(self.home))).client
        body = dict(digest=True, job_id=second, collection_id=self.group)
        before = list(self.conn.iterdump())
        reply = client.post(desktop.PATH, json=body)
        self.assertEqual(reply.status_code, 200, reply.text)
        self.assertEqual(reply.json()['services'][0]['history'],
                         dict(finding='repeated_path', failed_item=3, consecutive=2, failed_paths=[1, 1]))
        self.assertEqual(before, list(self.conn.iterdump()))
        self.assertEqual(calls, self.calls)
        for marker in ('summary', 'job-', self.group, 'fixture', 'PRIVATE', '192.0.2.', *self.keys):
            self.assertNotIn(marker, reply.text)

    def test_service_recovery_shared_failure_and_age(self):
        for _ in range(2):
            key = self.check(lambda i, s: 500 if i < 4 and s == 2 else 200)
        result = self.digest(key, time.time() + 8000)
        history = result['history']
        self.assertEqual((history['fresh_jobs'], history['jobs']), (0, 2))
        self.assertGreaterEqual(history['oldest_age_s'], history['newest_age_s'])
        self.assertGreaterEqual(history['newest_age_s'], 8000)
        first, second = [s['history'] for s in result['services']]
        self.assertEqual(first['finding'], 'passed')
        self.assertEqual((second['finding'], second['http_status'], second['failed_paths']),
                         ('repeated_service', 500, [4, 4]))
        key = self.check(lambda i, s: 200)
        trend = self.digest(key)['services'][1]['history']
        self.assertEqual((trend['finding'], trend['failed_paths']), ('paths_recovered', [4, 4, 0]))
        for _ in range(2):
            key = self.check(lambda i, s: httpx.ConnectTimeout('PRIVATE'))
        result = self.digest(key)
        self.assertEqual(result['finding'], 'timeout')
        for service in result['services']:
            trend = service['history']
            self.assertEqual((trend['finding'], trend['consecutive']), ('repeated_shared', 2))
            self.assertNotIn('failed_item', trend)
        self.assertFalse(result['history']['direct_confirmed'])

    def test_different_paths_or_responses_and_changed_queue(self):
        self.check(lambda i, s: 500 if i == 2 else 200)
        key = self.check(lambda i, s: 500 if i == 1 else 200)
        self.assertEqual(self.digest(key)['services'][0]['history']['finding'], 'unknown')
        key = self.check(lambda i, s: 400 if i == 1 else 200)
        self.assertEqual(self.digest(key)['services'][0]['history']['finding'], 'unknown')
        self.proxies.append('http://192.0.2.19:8080')
        add_candidate(self.conn, self.proxies[-1], collection_id=self.group, origin='manual')
        self.conn.commit()
        key = self.check(lambda i, s: 400 if i == 1 else 200)
        self.assertEqual(self.digest(key)['history']['jobs'], 1)

    def test_no_bridging_malformed_or_foreign_evidence(self):
        self.check(lambda i, s: 500)
        middle = self.check(lambda i, s: 500)
        current = self.check(lambda i, s: 500)
        self.assertEqual(self.digest(current)['history']['jobs'], 3)
        for command in (
                "UPDATE observations SET verdict=json_set(verdict,'$.network_id','other') WHERE job_id=?",
                "UPDATE observations SET verdict=json_set(verdict,'$.samples[0].attempt',2) WHERE job_id=?",
                "UPDATE observations SET verdict=json_set(verdict,'$.probe_targets[0].code','OTHER') WHERE job_id=?",
                "UPDATE observations SET profile_revision=2 WHERE job_id=?",
                "UPDATE observations SET finished_at=(SELECT max(finished_at) FROM job) WHERE job_id=?",
                "UPDATE job_item SET access_revision=2 WHERE job_id=?",
                "UPDATE job_item SET observation_id=NULL WHERE job_id=?",
                "UPDATE job SET input_digest='OTHER' WHERE id=?",
                "UPDATE membership SET added_at=(SELECT finished_at FROM job WHERE id=?)"):
            with self.subTest(sql=command), patch.object(target_health_history, 'journal',
                                                       return_value=nullcontext(self.conn)):
                self.conn.execute('BEGIN')
                try:
                    self.conn.execute(command, (middle,))
                    result = self.digest(current)
                    self.assertEqual(result['history']['jobs'], 1)
                    self.assertEqual(result['services'][0]['history']['finding'], 'unknown')
                finally:
                    self.conn.rollback()

    def test_other_collection_and_different_anonymous_access_are_excluded(self):
        first = self.check(lambda i, s: 500)
        original = self.group
        self.group = db.create_collection(self.conn, 'Other')
        for endpoint in self.keys:
            db.add_member(self.conn, self.group, endpoint, origin='manual')
        self.conn.commit()
        other = self.check(lambda i, s: 200)
        self.assertEqual(self.digest(other)['history']['jobs'], 1)
        self.group = original
        current = self.check(lambda i, s: 500)
        self.assertEqual(self.digest(current)['history']['jobs'], 2)
        self.conn.execute("""INSERT INTO accesses(id,endpoint_id,mode,access_revision)
                             VALUES ('separate',?,'none',1)""", (self.keys[0],))
        self.conn.execute("UPDATE observations SET access_id='separate' WHERE job_id=? AND endpoint_id=?",
                          (first, self.keys[0]))
        self.conn.commit()
        self.assertEqual(self.digest(current)['history']['jobs'], 1)

    def test_a_full_queue_of_reused_passes_is_not_a_second_measurement(self):
        self.check(lambda i, s: 200)
        key = runs.PrivateRuns.start(self, items=6, want=6)
        self.segment(lambda i, s: 200, 'succeeded')
        self.assertFalse(self.calls)
        result = self.digest(key)
        self.assertEqual((result['search']['reused'], result['queue']['confirmed']), (6, 6))
        self.assertEqual(result['history']['jobs'], 0)
        self.assertEqual(result['services'][0]['history']['finding'], 'unknown')

    def test_pause_resume_has_only_one_vote(self):
        self.check(lambda i, s: 200)
        _wait_next_tick(self)
        key = self.start()
        self.segment(lambda i, s: 503 if s == 2 else 200, 'paused')
        self.assertEqual(self.digest(key)['history']['jobs'], 0)
        time.sleep(.025)
        _wait_next_tick(self)
        self.store.resume(key)
        self.segment(lambda i, s: 200, 'succeeded')
        result = self.digest(key)
        service = result['services'][1]
        self.assertEqual((result['runs'], result['history']['jobs']), (2, 2))
        self.assertEqual(service['attempts'], {'passed': 6})
        self.assertEqual((service['runs']['event'], service['history']['finding']), ('recovery', 'passed'))

    @desktop.browser
    def test_jobs_show_history_and_refresh_after_a_gap(self):
        from playwright.sync_api import expect

        first = self.check(lambda i, s: 500 if s == 2 else 200)
        key = self.check(lambda i, s: 500 if s == 2 else 200)
        page = chrome(self, 'pools')
        action = page.locator(f'[data-job-digest="{key}"]')
        action.click()
        panel = page.locator('#https-digest-dialog')
        trend = panel.locator('[data-digest-history="repeated_service"]')
        expect(trend).to_contain_text('HTTP 500')
        expect(trend).to_contain_text('6 → 6')
        expect(panel).to_contain_text('Comparable jobs · 2')
        page.evaluate("setLang('ru')")
        action.click()
        expect(panel).to_contain_text('Сопоставимых заданий · 2')
        expect(trend).to_contain_text('Только этот сервис')
        for marker in ('workspace.', 'undefined', '{', self.group, 'job-', '192.0.2.'):
            self.assertNotIn(marker, panel.inner_text())
        self.conn.execute("UPDATE job_item SET observation_id=NULL WHERE job_id=?", (first,))
        self.conn.commit()
        panel.get_by_role('button', name='Обновить').click()
        expect(panel).to_contain_text('Показано только выбранное задание')
        expect(trend).to_have_count(0)

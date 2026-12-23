"""Owner-only history with synthetic job measurements and pre-existing receipts."""
from contextlib import closing
import json
import time
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own.search import service_control as control
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.health import history
from tests.proxies.own.search import test_desktop_private_control184 as direct
from tests.proxies.health import test_digest_desktop165 as desktop
from tests.integrations import test_health_digest164 as cli
from tests.proxies.jobs import test_service_history169 as source
from tests.web.api.test_apiv1_service import ADMIN, get
from tests.proxies.jobs.test_history228 import _reply
from tests.desktop.updates.test_inspection_browser import chrome
from tests.support.web_support import ServerFixture


class SavedControls(cli._Digest):
    client = source.History.client
    start = source.History.start
    segment = source.History.segment
    check = source.History.check
    module = source.History.module
    tab = direct.DesktopControl.tab

    def setUp(self):
        source.History.setUp(self)
        self.conn.execute("UPDATE profiles SET config=json_set(config,'$.attempts',2) WHERE id='fixture'")
        self.conn.commit()
        self.enterContext(patch.object(control, '_compare', side_effect=AssertionError))
        self.enterContext(patch.object(history, '_lookup', side_effect=AssertionError))

    def saved(self, status, *, service=2, path=500, indices=(3,), reverse=False):
        def answer(i, target):
            if target != service or i not in indices:
                return 200
            return httpx.ConnectTimeout('PRIVATE') if path == 'timeout' else _reply(path)

        key = self.check(answer, reverse=reverse)
        if status != 'missing':
            # Ask only for the offline identity. Never approve or dispatch a control.
            preview = self.cli('--data', self.home, '--job-id', key, '--private-control', self.group,
                               '--service', service)
            self.identity = preview['comparison_sha256']
            at = time.time()
            failure = status if status in ('timeout', 'certificate_verification') else None
            self.receipt(key, control._fact(self.identity, service, at, None if status == 'reserved' else at,
                                            status if type(status) is int else None, failure=failure))
            # Advance past Windows' coarse time.time() tick so the next job cannot overlap this receipt.
            deadline = time.monotonic() + .05
            while time.time() <= at and time.monotonic() < deadline:
                time.sleep(.001)
        return key

    def receipt(self, key, saved):
        self.conn.execute('INSERT OR REPLACE INTO checkpoint(job_id,name,at,state_json) VALUES(?,?,?,?)',
                          (key, control._NAME, saved['started'], json.dumps(saved)))
        self.conn.commit()

    def passed(self):
        return self.check(lambda i, s: 200)

    def series(self):
        first = self.saved(200)
        self.saved(500)
        self.passed()
        self.saved(200)
        return first, self.saved('missing', reverse=True)

    def test_module_counts_jobs_across_a_pass_and_keeps_the_selection_separate(self):
        first, key = self.series()
        self.saved(429)
        self.calls.clear()
        report = self.module(key)
        self.assertNotIn('private_comparison', report)
        self.assertNotIn('direct_checks', self.digest(first)['services'][1]['history'])
        self.assertFalse(report['history']['direct_confirmed'])
        self.assertEqual(report['queue']['confirmed'], 5)
        other, failed = report['services']
        self.assertNotIn('direct_checks', other['history'])
        self.assertEqual(failed['history']['failed_paths'], [1, 1, 0, 1, 1])
        self.assertEqual(failed['history']['recurrence']['finding'], 'recurrence')
        group, = failed['history']['direct_checks']
        self.assertEqual(group, dict(stage='http', path_result='http_error', path_status=500, failed_items=[3], jobs=4, historical=False,
                                     outcomes=[
                                         dict(direct_result='passed', direct_status=200, finding='direct_passed',
                                              count=2, jobs=[1, 4]),
                                         dict(direct_result='http_error', direct_status=500, finding='same_response',
                                              count=1, jobs=[2]),
                                         dict(direct_result='unconfirmed', direct_status=None, finding='unconfirmed',
                                              count=1, jobs=[5])]))
        start, = self.conn.execute('SELECT min(started_at) FROM observations WHERE job_id=?', (first,)).fetchone()
        early = self.digest(key, start + 59.99)
        self.assertFalse(early['services'][1]['history']['direct_checks'][0]['historical'])
        boundary = self.digest(key, start + 60)
        self.assertEqual(boundary['queue']['fresh'], 6)
        self.assertTrue(boundary['services'][1]['history']['direct_checks'][0]['historical'])
        old = self.digest(key, time.time() + 8000)
        self.assertFalse(old['fresh'])
        self.assertTrue(old['services'][1]['history']['direct_checks'][0]['historical'])
        self.assertEqual(old['services'][1]['history']['direct_checks'][0]['outcomes'], group['outcomes'])
        self.assertEqual(self.calls, [])

    def test_independent_services_paths_and_connection_stages(self):
        self.saved(200, service=1, path='timeout')
        self.saved('timeout', service=1, path='timeout')
        self.saved('certificate_verification', path='cert')
        self.saved(429, path='cert')
        self.saved(200, service=1, path='timeout', indices=(1,))
        self.saved(None, indices=(1, 3))
        self.saved('certificate_verification', indices=(1, 3))
        self.saved('reserved', indices=(1, 3))
        key = self.saved(302, indices=(1, 3))
        report = self.digest(key)
        first, second = [s['history']['direct_checks'] for s in report['services']]
        self.assertEqual([(g['stage'], g['failed_items']) for g in first], [('tcp', [4]), ('tcp', [2])])
        self.assertEqual([(g['stage'], g['failed_items']) for g in second],
                         [('tls', [4]), ('http', [2, 4])])
        self.assertEqual(first[0]['path_result'], 'timeout')
        self.assertEqual(second[0]['path_result'], 'certificate_verification')
        self.assertEqual([(o['direct_result'], o['jobs']) for o in first[0]['outcomes']],
                         [('passed', [1]), ('timeout', [2])])
        self.assertEqual([o['finding'] for o in second[0]['outcomes']], ['same_certificate_failure', 'direct_limited'])
        self.assertEqual([o['finding'] for o in second[1]['outcomes']],
                         ['no_response', 'direct_certificate_failure', 'unconfirmed', 'different_response'])
        self.assertEqual(report['private_comparison']['direct_status'], 302)
        for marker in ('PRIVATE', 'ConnectTimeout', 'TCP_TIMEOUT', 'TLS_CERT_INVALID', 'binding', 'started',
                       'job-', self.group, self.identity, *self.keys):
            self.assertNotIn(marker, json.dumps(report))

    def test_mixed_intervals_cannot_join_identical_checks(self):
        self.saved(200)
        self.passed()
        self.saved(200)
        self.saved(500, indices=(1,))
        self.passed()
        key = self.saved(500)
        details = self.digest(key)['services'][1]['history']
        self.assertEqual(details['recurrence']['episodes'][1]['scope'], 'mixed')
        self.assertEqual([group['outcomes'][0]['jobs'] for group in details['direct_checks']], [[1], [6]])

    def test_invalid_or_overlapping_receipts_do_not_supply_a_direct_status(self):
        first = self.saved(200)
        identity = self.identity
        key = self.saved(500)
        old, new = self.store.job(first), self.store.job(key)
        at = old.finished_at
        for saved in (dict(control._fact(identity, 2, at, at, 200), status=500),
                      control._fact(identity, 2, at - 1, at, 200),
                      control._fact(identity, 2, at, new.created_at, 200),
                      control._fact(identity, 2, at, at + 60, 200),
                      control._fact(identity, 2, at, at, True),
                      control._fact(identity, 1, at, at, 200),
                      control._fact(self.identity, 2, at, at, 200)):
            with self.subTest(saved=saved):
                self.receipt(first, saved)
                group, = self.digest(key, time.time() + 100)['services'][1]['history']['direct_checks']
                self.assertEqual([o['direct_result'] for o in group['outcomes']], ['unconfirmed', 'http_error'])
                self.assertIsNone(group['outcomes'][0]['direct_status'])
        self.receipt(first, control._fact(identity, 2, at, at, 200))
        self.conn.execute("UPDATE observations SET verdict=json_set(verdict,'$.network_id','other') WHERE job_id=?",
                          (first,))
        self.conn.commit()
        result = self.digest(key)
        self.assertEqual(result['history']['jobs'], 1)
        self.assertNotIn('direct_checks', result['services'][1]['history'])

    def test_restricted_to_local_owner_no_api_or_token_reads_even_with_recurrence(self):
        _, key = self.series()
        self.server = self.enterContext(closing(ServerFixture(self.home)))
        owner = self.tab()
        payload = dict(digest=True, job_id=key, collection_id=self.group, recurrence=True)
        before = list(self.conn.iterdump())
        reply = owner.post(desktop.PATH, json=payload)
        self.assertEqual(reply.status_code, 200, reply.text)
        self.assertEqual(reply.headers['cache-control'], 'no-store')
        group, = reply.json()['services'][1]['history']['direct_checks']
        self.assertTrue(0 < group['fresh_ms'] <= 60000)
        for marker in ('summary', 'binding', 'PRIVATE', 'job-', '192.0.2.', 'fixture', '://', self.group, *self.keys):
            self.assertNotIn(marker, reply.text)
        with patch.object(control, '_receipt', side_effect=AssertionError):
            for client in (self.server.client, owner):
                with patch.object(self.server.app, '_gui_port', 0 if client is owner else self.server.server.server_port):
                    public = client.post(desktop.PATH, json=payload)
                    self.assertEqual(public.status_code, 200)
                    self.assertNotIn('direct_checks', public.text)
                    self.assertNotIn('private_comparison', public.text)
            for path, query in (('/v1/jobs/' + key, ''), ('/v1/jobs/progress', 'ids=' + key + '&')):
                api = get(self.api, path, key=ADMIN.key_id, query=query + 'digest=true&recurrence=true')
                self.assertEqual(api.status_code, 200, api.json())
                for marker in ('direct_checks', 'private_comparison', control._NAME):
                    self.assertNotIn(marker, json.dumps(api.json()))
        self.assertEqual(before, list(self.conn.iterdump()))

    def test_missing_checks_and_standard_export(self):
        self.saved('missing')
        key = self.saved('missing')
        group, = self.digest(key)['services'][1]['history']['direct_checks']
        self.assertEqual(group['outcomes'], [dict(direct_result='unconfirmed', direct_status=None,
                                                  finding='unconfirmed', count=2, jobs=[1, 2])])
        key = self.saved(200)
        reply = self.digest(key)
        self.assertEqual(reply['private_comparison']['finding'], 'direct_passed')
        root = self.home / 'exports'
        with patch.object(control, '_receipt', side_effect=AssertionError):
            proxytool.export(self.conn, 'fixture', root, collection_id=self.group, min_success=1)
        contents = b''.join(path.read_bytes() for path in root.rglob('*') if path.is_file())
        self.assertIn(b'192.0.2.', contents)
        for marker in ('private_comparison', 'direct_checks', 'direct_result', 'direct_passed', self.identity,
                       control._NAME, self.store.checkpoint(key, control._NAME)['state']['binding']):
            self.assertNotIn(marker.encode(), contents)

    @desktop.browser
    def test_chrome_distinguishes_prior_timeout_and_certificate_after_recovery(self):
        from playwright.sync_api import expect

        self.saved('timeout', service=1, path='timeout')
        self.saved('certificate_verification', path='cert', indices=(1, 3))
        key = self.passed()
        page = chrome(self, 'pools')
        page.locator(f'[data-job-digest="{key}"]').click()
        panel = page.locator('#https-digest-dialog')
        first = panel.locator('[data-digest-service="1"] [data-direct-checks]')
        second = panel.locator('[data-digest-service="2"] [data-direct-checks]')
        expect(first).to_contain_text('Connection · Timeout')
        expect(first).to_contain_text('Timeout × 1 · Jobs · 1')
        expect(second).to_contain_text('Certificate verification failed × 1 · Jobs · 2')
        second.locator('summary').click()
        expect(second.locator('details')).to_contain_text('2, 4')
        expect(panel).not_to_contain_text('No direct checks.')
        expect(panel.locator('[data-private-comparison]')).to_have_count(0)

    @desktop.browser
    def test_chrome_refresh_expiry_and_language(self):
        from playwright.sync_api import expect

        first, key = self.series()
        page = chrome(self, 'pools')
        page.clock.install()
        requests = []
        page.on('request', lambda r: requests.append(r.url) if r.method == 'POST' else None)
        self.calls.clear()
        panel = page.locator('#https-digest-dialog')
        action = page.locator(f'[data-job-digest="{key}"]')
        action.click()
        block = panel.locator('[data-digest-service="2"] [data-direct-checks]')
        expect(block).to_contain_text('HTTP 200 × 2')
        expect(block).to_contain_text('Jobs · 1, 4')
        expect(block).to_contain_text('HTTP 500 × 1')
        expect(block).to_contain_text('No confirmed result × 1')
        expect(panel.locator('[data-digest-service="1"] [data-direct-checks]')).to_have_count(0)
        page.clock.fast_forward(61000)
        expect(block).to_contain_text('This comparison describes the past only')
        page.evaluate("setLang('ru')")
        action.click()
        panel.get_by_role('button', name='Сбои после восстановления').click()
        expect(panel.locator('[data-digest-recurrence="recurrence"]')).to_be_visible()
        expect(block).to_contain_text('Задания · 1, 4')
        expect(block).to_contain_text('Нет подтверждения × 1')
        self.conn.execute("UPDATE checkpoint SET state_json='{}' WHERE name=? AND job_id=?", (control._NAME, first))
        self.conn.commit()
        panel.get_by_role('button', name='Обновить').click()
        expect(block).to_contain_text('Нет подтверждения × 2')
        expect(block).to_contain_text('HTTP 200 × 1')
        for marker in ('workspace.', 'undefined', '{', self.group, '192.0.2.', 'job-'):
            self.assertNotIn(marker, panel.inner_text())
        self.conn.execute('DELETE FROM membership WHERE collection_id=?', (self.group,))
        self.conn.commit()
        panel.get_by_role('button', name='Обновить').click()
        expect(block).to_have_count(0)
        self.assertFalse(any('/direct-control' in url for url in requests))
        self.assertEqual(self.calls, [])

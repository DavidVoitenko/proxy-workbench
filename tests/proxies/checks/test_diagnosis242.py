"""Two owner documents and a saved job through the authenticated Desktop interface."""
from contextlib import closing
import json
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.health import combined
from proxy_workbench.desktop.updates import version_notice
from proxy_workbench.vpn import conflicts as vpn_conflicts
from tests.proxies.health import test_diag241 as original
from tests.proxies.jobs import test_history207 as saved
from tests.support import web_support


ROUTE = '/api/results/service-evidence'


class DesktopEvidence(unittest.TestCase):
    evidence = original.Combined.evidence
    job = original.Combined.job
    cli = original.Combined.cli
    read = original.Combined.read

    def setUp(self):
        original.Combined.setUp(self)
        self.now = self.start + 7
        self.enterContext(patch.object(combined, 'time', SimpleNamespace(time=lambda: self.now)))
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))

    def server(self):
        server = self.enterContext(closing(web_support.ServerFixture(self.home)))
        server.app.personal._factory = lambda: None
        server.app.personal.schedule.background = False
        self.http = server.client
        self.enterContext(patch.object(proxytool, 'request_once', side_effect=AssertionError('live probe')))

    def body(self):
        return dict(job_id=self.key, dns_history=json.dumps(self.document), dns_approved=json.dumps(self.owner))

    def private(self, response, status):
        self.assertEqual(response.status_code, status)
        self.assertEqual(response.headers['cache-control'], 'no-store')
        for marker in ('PRIVATE', '.invalid', '://', '192.0.2.', '2001:', 'job-', self.network,
                       str(self.start)[:8], str(self.home), 'Traceback'):
            self.assertNotIn(marker, response.text)
        return response.json()

    def compare(self):
        before = list(self.conn.iterdump())
        result = self.private(self.http.post(ROUTE, json=self.body()), 200)
        self.assertEqual(before, list(self.conn.iterdump()))
        return result

    def test_matches_cli_and_reveals_no_raw_data(self):
        self.evidence()
        self.server()
        for age in (7, 61, 121):
            self.now = self.start + age
            expected = self.read(age=age)
            expected.pop('summary')
            expected.pop('recommendation', None)
            self.assertEqual(self.compare(), dict(combined_diagnosis=expected))
        self.now = self.start + 7
        self.entry['job_id'] = 'job-' + ('a' if self.key[4] != 'a' else 'b') + self.key[5:]
        result = self.compare()['combined_diagnosis']
        self.assertEqual(result, dict(finding='unknown', target=0, dns_rows=[],
                                      reasons=['event_conflict', 'event_unconfirmed']))
        self.entry.update(job_id=self.key, network_id='PRIVATE')
        self.assertIn('network_mismatch', self.compare()['combined_diagnosis']['reasons'])

    def test_conflicting_jobs_do_not_produce_service_advice(self):
        self.job([200] * 3, 200)
        self.at = self.start = self.start + 20
        self.now = self.start + 7
        self.evidence()
        self.server()
        result = self.compare()['combined_diagnosis']
        self.assertEqual(result, dict(finding='unknown', target=0, dns_rows=[1],
                                      reasons=['inconsistent_observations']))

    def test_separate_network_signal_requires_repetition_and_freshness(self):
        key = saved.SavedDNS.job(self, 0)
        following = saved.SavedDNS.job(self, 20)
        self.key = key
        self.document = dict(version=1, history=[dict(job_id=key, network_id=self.network,
                                                     checked_at=self.start + 2)])
        self.server()
        self.assertNotIn('network_finding', self.compare())
        self.key = following
        self.now = self.start + 27
        self.document['history'][0].update(job_id=self.key, checked_at=self.start + 22)
        reply = self.compare()
        self.assertEqual(reply.get('network_finding'), 'dns_failure', reply)
        self.assertEqual(reply['combined_diagnosis']['finding'], 'unknown')
        self.assertNotIn('stage', reply['combined_diagnosis'])
        self.now = self.start + 61
        self.assertNotIn('network_finding', self.compare())

    def test_repeated_shared_connection_loss_does_not_identify_a_service(self):
        saved.SavedDNS.job(self, 0, tcp=False)
        self.key = saved.SavedDNS.job(self, 20, tcp=False)
        self.now = self.start + 27
        self.document = dict(version=1, history=[dict(job_id=self.key, network_id=self.network,
                                                     checked_at=self.start + 22)])
        self.server()
        reply = self.compare()
        self.assertEqual(reply.get('network_finding'), 'internet_connection', reply)
        self.assertEqual(reply['combined_diagnosis']['finding'], 'unknown')
        self.assertNotIn('failed_item', reply['combined_diagnosis'])

    def test_strict_owner_route_never_reads_paths(self):
        self.evidence()
        self.server()
        post = self.http.post
        body = self.body()
        self.private(post(ROUTE, json=body, headers={'X-Workbench-Token': ''}), 403)
        self.private(post(ROUTE + '?PRIVATE', json=body), 400)
        self.private(post(ROUTE, content='{"job_id":"PRIVATE",' + json.dumps(body)[1:],
                          headers={'Content-Type': 'application/json'}), 400)
        self.private(post(ROUTE, json={'job_id': self.key}), 400)
        for extra in (dict(path='PRIVATE'), dict(direct=True), dict(job_id=self.key[-8:]),
                      dict(job_id=self.key + ' '), dict(job_id=True), dict(dns_history=self.document),
                      dict(dns_history='{"version":1,' + body['dns_history'][1:]),
                      dict(dns_history='https://PRIVATE.invalid/'), dict(dns_approved='é' * 1048577)):
            self.private(post(ROUTE, json=dict(body, **extra)), 400)
        with patch.object(vpn_conflicts, 'read_export', side_effect=AssertionError) as reader:
            self.private(post(ROUTE, json=dict(body, dns_history=str(self.file))), 400)
            reader.assert_not_called()
        self.private(post(ROUTE, json=dict(body, job_id='job-0000000000000000')), 409)
        self.conn.execute("UPDATE job SET state='paused' WHERE id=?", (self.key,))
        self.conn.commit()
        self.private(post(ROUTE, json=body), 409)

    @unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_CHROME') == '1', 'optional Chrome check')
    def test_local_files_chrome_path_unknown_and_selection_reset(self):
        from playwright.sync_api import expect
        from tests.desktop.updates.test_inspection_browser import chrome

        self.evidence([200, 'cert', 200], 200)
        later = self.job([500] * 3, 500)
        page = chrome(self, 'results')
        page.locator('#open-local-failures').click()
        dialog = page.locator('#local-failures-dialog')
        jobs = dialog.locator('select').first
        jobs.select_option(self.key)
        dialog.locator('#compare-local-dns').click()
        area = dialog.locator('#local-attempt-detail')
        run = area.get_by_role('button', name='Compare saved data')

        def choose(kind, document):
            area.locator('#local-dns-' + kind).set_input_files(dict(
                name='PRIVATE-' + kind + '.json', mimeType='application/json', buffer=json.dumps(document).encode()))

        choose('history', self.document)
        expect(run).to_be_disabled()
        choose('approved', self.owner)
        with page.expect_response(lambda response: response.url.endswith(ROUTE)) as sent:
            run.click()
        self.assertEqual(sent.value.request.post_data_json, self.body())
        result = area.locator('[data-combined-diagnosis="path"]')
        expect(result).to_contain_text('Only proxy path')
        expect(result).to_contain_text('Keep verification enabled')
        for marker in ('workspace.', 'PRIVATE', '192.0.2.', 'job-', '.invalid', self.network):
            expect(area).not_to_contain_text(marker)
        self.entry['AAAA'] = None
        choose('history', self.document)
        expect(result).to_have_count(0)
        run.click()
        unknown = area.locator('[data-combined-diagnosis="unknown"]')
        expect(unknown).to_contain_text('AAAA · The DNS reply is missing')
        expect(unknown).not_to_contain_text('Keep verification enabled')
        # Release an actual HTTP reply only after a different job has opened.
        pending = []
        page.route('**' + ROUTE, lambda route: pending.append(route), times=1)
        with page.expect_request('**' + ROUTE):
            run.click()
        jobs.select_option(later)
        expect(area).to_be_hidden()
        expect(unknown).to_have_count(0)
        dialog.locator('#compare-local-dns').click()
        expect(run).to_be_disabled()
        expect(area.locator('input[type=file]')).to_have_count(2)
        self.assertTrue(area.evaluate('(e) => [...e.querySelectorAll("input")].every(i => !i.files.length)'))

        with page.expect_response('**' + ROUTE):
            pending[0].continue_()
        page.evaluate('() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')
        expect(unknown).to_have_count(0)
        expect(run).to_be_disabled()

        page.keyboard.press('Escape')
        page.locator('#lang-toggle').click()
        page.locator('#lang-menu [data-code=ru]').click()
        page.locator('#open-local-failures').click()
        jobs.select_option(later)
        dialog.get_by_role('button', name='Сопоставить DNS и HTTPS').click()
        self.now = self.start + 97
        self.entry.update(job_id=later, checked_at=self.start + 92, AAAA=original.reply('2001:db8::42'))
        choose('approved', self.owner)
        choose('history', self.document)
        area.get_by_role('button', name='Сопоставить сохранённые данные').click()
        service = area.locator('[data-combined-diagnosis="shared"]')
        expect(service).to_contain_text('HTTP 500')
        expect(service).to_contain_text('Проверьте журналы сервиса и шлюза')
        expect(area).not_to_contain_text('workspace.')

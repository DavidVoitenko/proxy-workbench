"""Review synthetic, redacted owner-har captures through a loopback Desktop."""
import json
import os
from pathlib import Path
import tempfile
import unittest

from proxy_workbench.sites import owner_fetch_har as har
from tests.proxies.checks import test_personal_browser as browser
from tests.support import web_support
from tests.support.offline_guard import offline_network
from tests.sites.test_owner_har_timeline import recording, SCOPE


URL = '/api/owner-archive'


def diagnostic(offset, status=200, *, proxy=False, duration=9, scope=SCOPE):
    capture = har.Capture(scope)
    capture.diagnostics = True
    capture.proxy_refused = proxy
    capture.request_size = -1 if proxy else 800
    capture.status = status
    capture.version = 'HTTP/1.1'
    phases = dict(dns=-1, blocked=-1, connect=3, ssl=-1 if proxy else 2, send=1, wait=duration - 4, receive=0)
    return capture._document(har.result_for_status(status), duration, phases, observed=1765432100 + offset,
                             retry_after=60 if status == 503 else None)


def journal(*samples):
    rows = [doc['log']['entries'][0] for doc in samples]
    return json.dumps(dict(log=dict(samples[0]['log'], comment=har.MONITOR_COMMENT, entries=rows)))


def timeline(start, *samples):
    rows = [dict(doc['log']['entries'][0], startedDateTime=f'2026-04-01T10:00:00.{i:03d}Z')
            for i, doc in enumerate(samples, start)]
    return json.dumps(dict(log=dict(samples[0]['log'], comment=har.TIMELINE_COMMENT, entries=rows)))


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.server = web_support.ServerFixture(Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.addCleanup(self.server.close)
        self.client = self.server.client

    def test_mixed_diagnostic_sources_and_no_timing_pair(self):
        before = [json.dumps(diagnostic(1, 503, proxy=True)), json.dumps(diagnostic(2))]
        after = [journal(diagnostic(4, 503))]
        reply = self.client.post(URL, json=dict(before=before, after=after))
        self.assertEqual(reply.status_code, 200)
        report = reply.json()
        self.assertEqual(report['success_delta_pp'], -50)
        self.assertIsNone(report['median_delta_ms'])
        self.assertEqual([item['source'] for item in report['failure_types']], ['proxy', 'service'])
        self.assertEqual(report['after_entries'], [dict(source='service', status=503, result='http_error', time_ms=9)])
        for marker in ('176543210', 'Retry-After', 'headers', 'owner.invalid', SCOPE, 'content', 'path'):
            self.assertNotIn(marker, reply.text)

    def test_timelines_and_bounds(self):
        left = timeline(1, *(recording(duration=i + 5) for i in range(100)))
        right = timeline(101, recording(0, 'timeout'), recording(duration=77))
        report = self.client.post(URL, json=dict(before=[left], after=[right])).json()
        self.assertEqual(report['mode'], 'timeline')
        self.assertEqual(report['before']['p95_ms'], 99)
        self.assertEqual(report['median_delta_ms'], 22.5)
        self.assertEqual(report['after_entries'][0]['source'], 'unknown')
        standalone = self.client.post(URL, json=dict(before=[left])).json()
        self.assertEqual(standalone['before'], report['before'])
        self.assertNotIn('after', standalone)
        self.assertNotIn('2026-04-01', json.dumps(standalone))

    def test_auth_size_order_scope_and_privacy(self):
        sample = json.dumps(diagnostic(0))
        request = dict(before=[sample])
        self.assertEqual(self.client.post(URL, json=request, headers={'X-Workbench-Token': ''}).status_code, 403)
        self.assertEqual(self.client.post(URL + '?file=PRIVATE', json=request).status_code, 400)
        self.assertEqual(self.client.post(URL, json=dict(before=['x' * 2097152])).status_code, 413)
        self.assertEqual(self.client.post(URL, content=b'{"before":[],"before":[]}',
                                          headers={'Content-Type': 'application/json'}).status_code, 400)
        bad = diagnostic(2)
        bad['log']['entries'][0]['response']['content']['text'] = 'PRIVATE'
        for body in (None, {}, dict(before=['/tmp/PRIVATE.har']), dict(before=[{'path': '/tmp/PRIVATE'}]),
                     dict(before=[sample] * 101), dict(before=[sample + ' ' * 4096]),
                     dict(before=[sample] * 2), dict(before=[sample], path='PRIVATE'),
                     dict(before=[sample], after=[]), dict(before=[sample], after=[sample]),
                     dict(before=[sample], after=[timeline(1, recording())]),
                     dict(before=[sample], after=[json.dumps(diagnostic(1, scope='a' * 64))]),
                     dict(before=[journal(diagnostic(2), diagnostic(1))]),
                     dict(before=[sample.replace('"time":', '"time":"PRIVATE","time":')]),
                     dict(before=[journal(diagnostic(1), bad)]),
                     dict(before=['{"log":"PRIVATE"']), dict(before=[sample + ' ' * 409600])):
            reply = self.client.post(URL, content=json.dumps(body), headers={'Content-Type': 'application/json'})
            self.assertEqual(reply.status_code, 400)
            self.assertEqual(reply.json(), dict(code='invalid_archive'))


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class ArchiveBrowser(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp

    def test_view_compare_clear_and_leave(self):
        from playwright.sync_api import expect
        page = self.page
        requests = []
        page.on('request', lambda r: requests.append(r) if r.url.endswith((URL, '/api/fetch')) else None)
        page.locator('button.nav[data-tab=results]').click()
        panel = page.locator('#owner-archive-panel')
        panel.locator('summary').click()
        first, later = panel.locator('input[type=file]').all()
        summary = panel.get_by_role('table', name='Series summary')

        def upload(field, text):
            field.set_input_files(dict(name='PRIVATE.har', mimeType='application/json', buffer=text.encode()))
            self.assertEqual(field.input_value(), '')

        upload(first, journal(diagnostic(1, 503, proxy=True), diagnostic(2)))
        panel.get_by_role('button', name='View journal').click()
        expect(summary).to_contain_text('50%')
        expect(panel.get_by_role('table', name='Earlier entries')).to_contain_text('Proxy (CONNECT)')
        upload(later, journal(diagnostic(3, 503), diagnostic(4, duration=14), diagnostic(5, duration=16)))
        expect(summary).to_have_count(0)
        panel.get_by_role('button', name='Compare series').click()
        expect(summary).to_contain_text('+16.6667 pp')
        expect(summary.locator('tr').filter(has_text='Median')).to_contain_text('+6')
        failures = panel.get_by_role('table', name='Failures by source')
        expect(failures).to_contain_text('Proxy (CONNECT)')
        expect(failures).to_contain_text('Service')
        expect(failures).to_contain_text('503')
        for marker in ('PRIVATE', 'owner.invalid', SCOPE, '176543210'):
            self.assertNotIn(marker, panel.inner_html())
        upload(later, 'x' * 409601)
        expect(panel.get_by_role('status')).to_contain_text('400 KiB')
        expect(summary).to_have_count(0)
        panel.get_by_role('button', name='Clear').click()
        expect(panel.get_by_role('button', name='View journal')).to_be_disabled()
        upload(first, journal(diagnostic(1)))
        page.locator('button.nav[data-tab=sources]').click()
        page.locator('button.nav[data-tab=results]').click()
        expect(panel.get_by_role('button', name='View journal')).to_be_disabled()
        self.assertEqual(len(requests), 2)
        for request in requests:
            self.assertTrue(request.url.endswith(URL))
            self.assertEqual(request.method, 'POST')
            self.assertNotIn('PRIVATE', request.post_data)

    def test_invalid_utf8_and_clear_during_analysis(self):
        from playwright.sync_api import expect
        page = self.page
        page.locator('button.nav[data-tab=results]').click()
        panel = page.locator('#owner-archive-panel')
        panel.locator('summary').click()
        first = panel.locator('input[type=file]').first
        view = panel.get_by_role('button', name='View journal')
        pending = []
        page.route('**' + URL, lambda route: pending.append(route))
        first.set_input_files(dict(name='PRIVATE.har', mimeType='application/json', buffer=b'PRIVATE\xff'))
        view.click()
        expect(panel.get_by_role('status')).to_contain_text('Cannot read')
        self.assertNotIn('PRIVATE', panel.inner_html())
        self.assertEqual(pending, [])
        with page.expect_request('**' + URL):
            first.set_input_files(dict(name='PRIVATE.har', mimeType='application/json',
                                       buffer=journal(diagnostic(1)).encode()))
            view.click()
        panel.get_by_role('button', name='Clear').click()
        with page.expect_response('**' + URL):
            pending[0].continue_()
        page.evaluate('() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')
        expect(view).to_be_disabled()
        expect(panel.get_by_role('status')).to_be_empty()
        expect(panel.locator('table')).to_have_count(0)

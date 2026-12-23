"""Private HAR comparisons through the authenticated loopback Desktop."""
import json
import os
from pathlib import Path
import tempfile
import unittest

from proxy_workbench.sites.regions import har_report_compare, har_report_export, redirect_report
from proxy_workbench.sites import owner_fetch_har
from tests.proxies.checks import test_personal_browser as browser
from tests.support import web_support
from tests.support.offline_guard import offline_network
from tests.sites.test_archive232 import diagnostic, timeline
from tests.sites.regions.test_har_report_export import saved_run
from tests.sites.test_owner_har_timeline import SCOPE, recording


URL = '/api/redirect-review'


def pair(mode, before, after, **options):
    return dict(mode=mode, before=json.dumps(before), after=json.dumps(after), **options)


def series():
    return dict(mode='timeline', max_rows=1,
                before=timeline(1, recording(), recording(), recording(503, 'http_error')),
                after=timeline(5, recording(duration=47), recording(200, 'incomplete_body', 17), recording()))


def regional():
    return har_report_export.build_hars([saved_run(1), saved_run(2, '/other')])


class DesktopHAR(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.server = web_support.ServerFixture(self.home)
        self.addCleanup(self.server.close)
        self.client = self.server.client

    def post(self, payload, error=None):
        response = self.client.post(URL, json=payload)
        for marker in ('PRIVATE', 'owner.invalid', 'trace.invalid', SCOPE, '2026-04-01', '176543210',
                       'customer', '_workbench', 'startedDateTime', 'Retry-After', 'cookies'):
            self.assertNotIn(marker, response.text)
        if error:
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.json(), dict(code=error, error='Cannot compare these files.'))
            self.assertIn(error, redirect_report.DESKTOP_ERRORS)
        else:
            self.assertEqual(response.status_code, 200, response.text)
            return response.json()

    def test_all_recorders_use_the_cli_diagnostics_and_export_only_the_private_report(self):
        for payload in [
                pair('signed', recording(), recording()),
                pair('diagnostics', diagnostic(1), diagnostic(2, 503)),
                pair('diagnostics', diagnostic(1, 503, proxy=True), diagnostic(2)),
                series(), pair('regional', *regional(), max_steps=1)]:
            with self.subTest(mode=payload['mode']):
                report = self.post(payload)
                for side in ('before', 'after'):
                    (self.home / side).write_text(payload[side], encoding='utf8')
                domain = 'trace.invalid' if payload['mode'] == 'regional' else 'owner.invalid'
                expected = har_report_compare.compare(self.home / 'before', self.home / 'after', [domain],
                                                      max_rows=payload.get('max_rows', 200),
                                                      max_steps=payload.get('max_steps', 10))
                self.assertEqual(report, expected)
                if payload['mode'] == 'signed':
                    self.assertFalse(report['review_required'])
                if payload['mode'] == 'regional':
                    self.assertEqual(report['diagnostics']['timings']['total']['measured'], 0)
                    self.assertTrue(report['changes'][0]['redirect_target_changed'])
                    self.assertNotIn(json.loads(payload['before'])['log']['_workbenchAliasSet'], json.dumps(report))

    def test_both_files_checked_in_full_even_past_the_detail_limit(self):
        original = series()
        for side in ('before', 'after'):
            doc = json.loads(original[side])
            entry = doc['log']['entries'][-1]
            for section, key, wrong in [('response', 'status', True), ('request', 'url', 'https://PRIVATE/'),
                                        ('response', 'headers', [dict(name='Cookie', value='PRIVATE')]),
                                        ('request', 'headers', [dict(name='X-Private', value='PRIVATE')]),
                                        ('response', 'content', dict(text='PRIVATE'))]:
                with self.subTest(side=side, key=key):
                    field = entry[section]
                    save = field[key]
                    field[key] = wrong
                    self.post({**original, side: json.dumps(doc)}, 'invalid_' + side)
                    field[key] = save
            for value in (None, {}, '/tmp/PRIVATE.har', '["PRIVATE"]', original[side] + ' ' * 409600,
                          original[side].replace('"time":', '"time":"PRIVATE","time":'),
                          original[side].replace('"time": 7', '"time": NaN'),
                          json.dumps(recording()), json.dumps(diagnostic(1))):
                self.post({**original, side: value}, 'invalid_' + side)
        for mode, sample in [('signed', recording()), ('diagnostics', diagnostic(1, 503))]:
            self.post(pair(mode, sample, recording(scope='a' * 64) if mode == 'signed'
                           else diagnostic(2, scope='a' * 64)), 'incompatible_hars')
            self.post(dict(pair(mode, sample, sample), before=json.dumps(sample) + ' ' * 4096), 'invalid_before')
            self.post(pair(mode, sample, dict(sample, debug='PRIVATE')), 'invalid_after')
        invalid = recording()
        del invalid['log'][owner_fetch_har.SCOPE_FIELD]
        self.post(pair('signed', recording(), invalid), 'invalid_after')

    def test_regional_aliases_and_placeholder_layout_are_mandatory(self):
        before, after = regional()
        self.post(pair('regional', before, regional()[1]), 'incompatible_hars')
        self.post(pair('regional', recording(), after), 'invalid_before')
        for side, doc in [('before', before), ('after', after)]:
            entry = doc['log']['entries'][0]
            for field, key, wrong in [(entry['response'], 'redirectURL', 'https://PRIVATE/'),
                                      (entry, '_timingsUnavailable', False), (entry, 'time', False),
                                      (entry['request'], 'headers', ['PRIVATE']), (entry['response'], 'status', 600),
                                      (doc['log'], '_workbenchAliasSet', 'x' * 32)]:
                saved = field[key]
                field[key] = wrong
                self.post(pair('regional', before, after), 'invalid_' + side)
                field[key] = saved

    def test_strict_envelope_and_limits(self):
        valid = pair('signed', recording(), recording(duration=17))
        self.assertEqual(self.client.post(URL, json=valid, headers={'X-Workbench-Token': ''}).status_code, 403)
        self.assertEqual(self.client.post(URL + '?path=PRIVATE', json=valid).status_code, 400)
        for options in [dict(mode='other'), dict(mode=[]), dict(path='PRIVATE'), dict(url='PRIVATE'),
                        dict(domains=['owner.invalid']), dict(headers={}), dict(show_hosts=True), dict(regions=[])]:
            self.post({**valid, **options}, 'invalid_request')
        for key, upper in [('max_rows', 5000), ('max_steps', 50)]:
            for invalid in (False, True, 0, upper + 1, None, '1', 1.0):
                self.post({**valid, key: invalid}, 'invalid_' + key)
            self.post({**valid, key: upper})


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class DesktopHARBrowser(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp
    button = staticmethod(browser.PersonalBrowser.button)

    def open_pair(self):
        self.page.locator('#workspace-mode').click()
        self.page.locator('button.nav[data-tab=results]').click()
        self.page.locator('#redirect-review-panel > summary').click()
        area = self.page.locator('#redirect-review')
        self.button(area, 'Compare two Workbench HARs').click()
        return area

    def upload(self, area, payload):
        area.locator('select').select_option(payload['mode'])
        for side, field in zip(('before', 'after'), area.locator('input[type=file]').all()):
            field.set_input_files(dict(name='PRIVATE.har', mimeType='application/json', buffer=payload[side].encode()))

    def test_phases_failures_download_and_reset(self):
        from playwright.sync_api import expect
        calls = []
        self.page.on('request', lambda r: calls.append(r) if r.url.endswith((URL, '/api/fetch')) else None)
        area = self.open_pair()
        compare = self.button(area, 'Compare HAR files')
        download = self.button(area, 'Download private JSON')
        self.upload(area, series())
        rows = area.get_by_label('Maximum change rows')
        rows.fill('1')
        compare.click()
        expect(area).to_contain_text('Changes omitted 2')
        expect(area).to_contain_text('Incomplete response')
        phases = area.get_by_role('region', name='Transfer phases, ms')
        expect(phases).to_contain_text('Δ #1 → #1')
        expect(phases).to_contain_text('+40')
        expect(phases).to_contain_text('Connection excluding TLS')
        expect(area.get_by_role('region', name='Changes by request, ms')).to_contain_text('3 → 13')
        self.assertNotIn('PRIVATE', area.inner_html())
        with self.page.expect_download() as downloading:
            download.click()
        self.assertEqual(downloading.value.suggested_filename, 'har-compare.json')
        result = downloading.value.path().read_text()
        self.assertEqual(json.loads(result), redirect_report.desktop(series()))
        for secret in ('PRIVATE', SCOPE, 'owner.invalid', '2026-04-01'):
            self.assertNotIn(secret, result)

        rows.fill('0')
        expect(download).to_have_count(0)
        compare.click()
        expect(area.get_by_role('status')).to_contain_text('1 to 5,000')
        rows.fill('200')
        self.upload(area, pair('regional', *regional()))
        area.get_by_label('Max redirect steps').fill('1')
        compare.click()
        expect(area).to_contain_text('Redirect target changed')
        expect(area).to_contain_text('No matched requests with two measured durations')
        area.get_by_label('Max redirect steps').fill('2')
        expect(download).to_have_count(0)
        self.upload(area, pair('diagnostics', diagnostic(1, 503, proxy=True), diagnostic(2)))
        compare.click()
        expect(area).to_contain_text('Proxy (CONNECT)')
        expect(area).to_contain_text('Retry-After 60')
        area.locator('select').select_option('signed')
        expect(download).to_have_count(0)
        self.upload(area, pair('signed', recording(), recording()))
        compare.click()
        expect(area).to_contain_text('No changes or warnings')
        self.button(area, 'Clear').click()
        expect(download).to_have_count(0)
        expect(area.locator('input[type=file]').first).to_have_value('')
        self.assertEqual(len(calls), 4)
        for call in calls:
            self.assertTrue(call.url.endswith(URL))
            self.assertEqual(call.method, 'POST')
            self.assertNotIn('PRIVATE', call.post_data)

    def test_no_upload_on_bad_utf8_and_no_late_result_after_leaving(self):
        from playwright.sync_api import expect
        area = self.open_pair()
        pending = []
        self.page.route('**' + URL, lambda route: pending.append(route))
        self.upload(area, series())
        first = area.locator('input[type=file]').first
        first.set_input_files(dict(name='PRIVATE.har', mimeType='application/json', buffer=b'\xff'))
        compare = self.button(area, 'Compare HAR files')
        compare.click()
        expect(area.get_by_role('status')).to_contain_text('Check the earlier HAR file')
        self.assertEqual(pending, [])
        self.upload(area, series())
        with self.page.expect_request('**' + URL):
            compare.click()
        expect(compare).to_be_disabled()
        expect(first).to_be_disabled()
        self.page.locator('button.nav[data-tab=sources]').click()
        with self.page.expect_response('**' + URL):
            pending[0].fulfill(json=redirect_report.desktop(series()))
        self.page.locator('button.nav[data-tab=results]').click()
        expect(self.button(area, 'Compare two Workbench HARs')).to_be_visible()
        expect(self.button(area, 'Download private JSON')).to_have_count(0)
        self.assertNotIn('PRIVATE', area.inner_html())

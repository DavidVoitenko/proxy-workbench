"""Saved, synthetic exchange HARs in Desktop. No signing or live fetch service."""
import json
import os
from pathlib import Path
import tempfile
import unittest

from proxy_workbench.sites import owner_fetch_har as har
from tests.proxies.checks import test_personal_browser as browser
from tests.support import web_support
from tests.support.offline_guard import offline_network
from tests.sites.test_archive232 import URL
from tests.sites.test_har234 import FIRST, SECOND, digest


PLAIN = 'status=ok\ncache=hit\ndatabase=up\n'


def selection(body=FIRST, language='en', *, plain=False, wait=4):
    capture = har.Capture(digest(body + language), fixture_sha256=digest(body),
                          text_role='primary' if plain else None)
    capture.fixture = body, language
    capture.exchange = har.Exchange('http', 'a' * 32, 5, 2)
    capture.status = 200
    capture.version = 'HTTP/1.1'
    capture.request_size = 800
    capture.received = len(body)
    capture._wire.headers = 176
    capture._wire.total = 176 + len(body)
    times = dict(dns=-1, blocked=-1, connect=3, ssl=2, send=1, wait=wait, receive=1)
    raw = json.dumps(capture._document('success', 5 + wait, times))
    return {'har': raw, 'har_sha256': digest(raw), 'text_sha256' if plain else 'fixture_sha256': digest(body)}


class SavedExchange(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        server = web_support.ServerFixture(Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.addCleanup(server.close)
        self.client = server.client
        self.assertIsNone(server.app.owner_fetch)

    def test_one_or_two_originals_without_scope_or_digest_disclosure(self):
        first = selection()
        request = dict(mode='exchange', before=first)
        reply = self.client.post(URL, json=request)
        self.assertEqual(reply.status_code, 200)
        item = reply.json()['before']
        self.assertEqual(item['response']['content']['text'], FIRST)
        self.assertEqual(item['request']['bodySize'], 0)
        self.assertEqual(item['timings']['ssl'], 2)
        self.assertEqual(item['redaction']['requestHeadersOmitted'], 5)
        self.assertEqual(item['route']['tag'], 'a' * 32)
        for later, same in [(selection(wait=8), True), (selection(PLAIN, plain=True), False)]:
            reply = self.client.post(URL, json=dict(request, after=later))
            self.assertEqual(reply.status_code, 200)
            self.assertEqual(reply.json()['same_scope'], same)
            self.assertEqual(reply.json()['before'], item)
            self.assertEqual(reply.json()['after']['response']['content']['text'], FIRST if same else PLAIN)
            for data in first, later:
                self.assertNotIn(json.loads(data['har'])['log'][har.SCOPE_FIELD], reply.text)
                for key in data.keys() - {'har'}:
                    self.assertNotIn(data[key], reply.text)

    def test_fail_closed_even_when_outer_digest_updated(self):
        first = selection()
        request = dict(mode='exchange', before=first)
        self.assertEqual(self.client.post(URL, json=request, headers={'X-Workbench-Token': ''}).status_code, 403)
        bad = [dict(first, har=first['har'] + ' '), dict(first, har_sha256=None),
               dict(first, fixture_sha256=digest(SECOND)), dict(first, text_sha256=digest(PLAIN)),
               dict(first, path='/PRIVATE'), selection('{"ok":true,"token":"PRIVATE"}'),
               selection(PLAIN + 'PRIVATE', plain=True), selection(FIRST, plain=True), None]
        raw = first['har']
        for altered in [raw.replace('"log":', '"log":"PRIVATE","log":'), raw + ' ' * 4096, '/PRIVATE.har',
                        raw.replace('owner.invalid', 'PRIVATE'), raw.replace('Accept-Language', 'Authorization'),
                        raw.replace('signing_fields', 'PRIVATE'), raw.replace('live_tunnel', 'PRIVATE'),
                        raw.replace('"ssl": 2', '"ssl": 5'), raw.replace('"headersSize": 800', '"headersSize": 0')]:
            bad.append(dict(first, har=altered, har_sha256=digest(altered)))
        for payload in [dict(request, confirm_get=True), *[dict(request, after=x) for x in bad]]:
            reply = self.client.post(URL, json=payload)
            self.assertEqual(reply.status_code, 400)
            self.assertEqual(reply.json(), dict(code='invalid_archive'))


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class ExchangeBrowser(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp

    def test_inspect_compare_and_forget(self):
        from playwright.sync_api import expect
        page = self.page
        requests = []
        page.on('request', lambda r: requests.append(r) if r.url.endswith((URL, '/api/fetch')) else None)
        page.locator('button.nav[data-tab=results]').click()
        panel = page.locator('#owner-exchange-panel')
        panel.locator('summary').click()
        status = panel.get_by_role('status')
        compare = panel.get_by_role('checkbox')
        view = panel.get_by_role('button', name='Verify and inspect')
        submit = panel.get_by_role('button', name='Verify and compare')
        pins = panel.locator('input[type=password]')

        def choose(index, item):
            picker = panel.locator('input[type=file]').nth(index)
            picker.set_input_files(dict(name='PRIVATE.har', mimeType='application/json', buffer=item['har'].encode()))
            expect(picker).to_have_value('')
            pins.nth(2 * index).fill(item['har_sha256'])
            panel.locator('select').nth(index).select_option('text_sha256' if 'text_sha256' in item else 'fixture_sha256')
            pins.nth(2 * index + 1).fill(item.get('text_sha256') or item['fixture_sha256'])

        choose(0, dict(selection(), har_sha256='0' * 64))
        view.click()
        expect(status).to_contain_text('Verification failed')
        self.assertEqual(requests, [])
        pins.first.fill(selection()['har_sha256'])
        view.click()
        expect(panel.locator('pre')).to_have_text(FIRST)
        expect(panel).to_contain_text('a' * 32)
        expect(panel).to_contain_text('Cache-Control')
        expect(panel).to_contain_text('TLS within connection')
        compare.check()
        expect(submit).to_be_disabled()
        expect(panel.locator('pre')).to_have_count(0)
        choose(1, selection(SECOND, 'de'))
        submit.click()
        expect(status).to_contain_text('Changed headers · 1')
        expect(panel).to_contain_text('Recording scopes differ')
        expect(panel.get_by_role('table', name='Request headers', exact=True).locator('tr').filter(
            has_text='Accept-Language').locator('td')).to_have_text(['Accept-Language', 'en', 'de', 'Changed'])
        expect(panel.get_by_role('table', name='Changed response fields').locator('tr').filter(
            has_text='database').locator('td')).to_have_text(['database', 'true', 'false', 'Changed'])
        choose(1, selection(PLAIN, plain=True))
        submit.click()
        expect(panel.locator('pre').last).to_have_text(PLAIN)
        expect(panel).to_contain_text('text-v1')
        for marker in ('PRIVATE', digest(FIRST), digest(PLAIN), selection()['har_sha256']):
            self.assertNotIn(marker, panel.inner_html())
            self.assertNotIn(marker, page.evaluate('() => JSON.stringify([localStorage,sessionStorage])'))
        compare.uncheck()
        expect(pins.last).to_have_value('')
        panel.get_by_role('button', name='Clear').click()
        expect(view).to_be_disabled()
        expect(pins.first).to_have_value('')
        choose(0, selection())
        page.locator('button.nav[data-tab=sources]').click()
        page.locator('button.nav[data-tab=results]').click()
        expect(view).to_be_disabled()
        expect(pins.first).to_have_value('')
        self.assertEqual(len(requests), 3)
        for request in requests:
            self.assertTrue(request.url.endswith(URL))
            self.assertEqual(request.method, 'POST')
            self.assertNotIn('PRIVATE', request.post_data)

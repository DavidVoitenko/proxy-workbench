"""Pinned owner-har JSON comparisons in Desktop, entirely on loopback."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest

from proxy_workbench.sites import owner_fetch_har as har
from tests.proxies.checks import test_personal_browser as browser
from tests.support import web_support
from tests.support.offline_guard import offline_network
from tests.sites.test_archive232 import URL, diagnostic


FIRST = '{"ok":true,"database":true,"cache":false}\n'
SECOND = '{"ok":true,"database":false,"queue":true}\n'
SCOPE = 'f' * 64


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def sample(body, duration=8, scope=SCOPE):
    capture = har.Capture(digest('owner' + body), fixture_sha256=digest(body), fixture_scope=scope)
    capture.fixture = body, 'en'
    capture.request_size = 800
    capture.received = len(body)
    capture.status = 200
    capture.version = 'HTTP/1.1'
    phases = dict(dns=-1, blocked=-1, connect=3, ssl=2, send=1, wait=duration - 4, receive=0)
    return capture._document('success', duration, phases)


def selection(body, *times, entry=1, scope=SCOPE):
    doc = sample(body, scope=scope)
    if times:
        doc = har.fixture_log([(sample(body, time, scope), digest(str(i) + body)) for i, time in enumerate(times)])
    return dict(har=json.dumps(doc), sha256=digest(body), entry=entry)


def request(before, after):
    return dict(mode='fixtures', before=before, after=after)


class CompareFields(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        server = web_support.ServerFixture(Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.addCleanup(server.close)
        self.client = server.client

    def test_single_and_bytes_only(self):
        before = selection(FIRST)
        for body, changed in ((SECOND, True), ('{"cache":false,"ok":true,"database":true}', False)):
            reply = self.client.post(URL, json=request(before, selection(body)))
            self.assertEqual(reply.status_code, 200)
            self.assertEqual(reply.json()['review_required'], changed)
            self.assertEqual(reply.json()['changes'], har.compare_fixtures(sample(FIRST), sample(body))['changes'])
            self.assertTrue(reply.json()['bytes_changed'])
            for marker in ('owner.invalid', 'headers', 'content', SCOPE, digest(FIRST), digest(body), 'scope'):
                self.assertNotIn(marker, reply.text)

    def test_journals_select_actual_row_and_check_all_entries(self):
        before = selection(FIRST, 5, 13, entry=2)
        after = selection(FIRST, *range(14, 46), entry=32)
        reply = self.client.post(URL, json=request(before, after))
        self.assertEqual(reply.status_code, 200)
        report = reply.json()
        self.assertFalse(report['bytes_changed'])
        self.assertEqual(report['after']['time_ms'], 45)
        self.assertEqual(report['before'], dict(entry=2, samples=2, time_ms=13, median_ms=9, p95_ms=13))
        for change in ('extra', 'pin', 'scope', 'cookie', 'seal'):
            bad = json.loads(before['har'])
            row, other = bad['log']['entries']
            if change == 'extra':
                row['private'] = 'PRIVATE'
            elif change == 'pin':
                row['response']['content']['text'] = SECOND
            elif change == 'scope':
                row[har.FIXTURE_SCOPE_FIELD] = 'b' * 64
            elif change == 'cookie':
                row['request']['cookies'] = [dict(name='PRIVATE', value='PRIVATE')]
            else:
                row['_workbenchFixtureSeal'] = other['_workbenchFixtureSeal']
            self.invalid(request(dict(before, har=json.dumps(bad)), after))
        self.invalid(request(before, selection(FIRST, 5, 14, entry=2)))

    def invalid(self, payload):
        reply = self.client.post(URL, json=payload)
        self.assertEqual(reply.status_code, 400)
        self.assertEqual(reply.json(), dict(code='invalid_archive'))

    def test_no_mixed_modes_paths_private_text_invalid_pins_or_non_owner_data(self):
        before, after = selection(FIRST), selection(SECOND)
        payload = request(before, after)
        self.assertEqual(self.client.post(URL, json=payload, headers={'X-Workbench-Token': ''}).status_code, 403)
        for data in (dict(payload, path='/PRIVATE'), dict(payload, mode='fetch'), dict(mode='fixtures', before=before)):
            self.invalid(data)
        for item in (before, selection(SECOND, 9), selection(SECOND, scope='c' * 64),
                     selection('{"ok":true,"token":"PRIVATE"}'), selection('{"ok":1}'),
                     selection('{"ok":true,"ok":false}'), dict(after, har=json.dumps(diagnostic(1))),
                     dict(after, path='/PRIVATE'), dict(after, har='/PRIVATE.har'),
                     dict(after, har=after['har'].replace('"log":', '"log":"PRIVATE","log":')),
                     dict(after, har=after['har'].ljust(4097)), dict(after, har='x' * 131073),
                     dict(after, sha256=digest(FIRST)), dict(after, sha256=digest(SECOND).upper()),
                     dict(after, sha256=None), dict(after, entry=2), dict(after, entry=0),
                     dict(after, entry=True), dict(after, entry='1')):
            self.invalid(request(before, item))


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class FieldsBrowser(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp

    def open_panel(self):
        self.page.locator('button.nav[data-tab=results]').click()
        self.panel = self.page.locator('#owner-fields-panel')
        self.panel.locator('summary').click()
        self.submit = self.panel.get_by_role('button', name='Compare JSON fields')
        self.clear = self.panel.get_by_role('button', name='Clear')
        self.status = self.panel.get_by_role('status')

    def choose(self, index, item):
        from playwright.sync_api import expect
        picker = self.panel.locator('input[type=file]').nth(index)
        picker.set_input_files(dict(name='PRIVATE.har', mimeType='application/json', buffer=item['har'].encode()))
        expect(picker).to_have_value('')
        self.panel.locator('input[type=password]').nth(index).fill(item['sha256'])
        if item['entry'] > 1:
            self.panel.locator('select').nth(index).select_option(str(item['entry']))

    def test_compare_change_entry_clear_and_leave(self):
        from playwright.sync_api import expect
        self.open_panel()
        requests = []
        self.page.on('request', lambda r: requests.append(r) if r.url.endswith((URL, '/api/fetch')) else None)
        self.choose(0, selection(FIRST, 7, 13, entry=2))
        self.choose(1, selection(SECOND, 16, 19))
        self.submit.click()
        expect(self.status).to_contain_text('Changed JSON fields · 3')
        fields = self.panel.get_by_role('table', name='Compare verified JSON fields')
        expect(fields.locator('tr').filter(has_text='cache').locator('td')).to_have_text(
            ['cache', 'false', 'Absent', 'Removed'])
        expect(fields.locator('tr').filter(has_text='database').locator('td')).to_have_text(
            ['database', 'true', 'false', 'Changed'])
        expect(fields.locator('tr').filter(has_text='queue').locator('td')).to_have_text(
            ['queue', 'Absent', 'true', 'Added'])
        times = self.panel.get_by_role('table', name='Selected entries and transfer times')
        expect(times.locator('tr').nth(2).locator('td')).to_have_text(['Duration, ms', '13', '16'])
        for marker in ('PRIVATE', SCOPE, 'owner.invalid', digest(FIRST), digest(SECOND)):
            self.assertNotIn(marker, self.panel.inner_html())
            self.assertNotIn(marker, self.page.evaluate('() => JSON.stringify([localStorage, sessionStorage])'))
        self.panel.locator('select').last.select_option('2')
        expect(fields).to_have_count(0)
        self.submit.click()
        expect(times.locator('tr').nth(2).locator('td')).to_have_text(['Duration, ms', '13', '19'])
        self.clear.click()
        expect(self.submit).to_be_disabled()
        expect(self.panel.locator('input[type=password]').first).to_have_value('')
        self.choose(0, selection(FIRST))
        self.choose(1, selection(FIRST.rstrip()))
        self.submit.click()
        expect(self.status).to_contain_text('Response bytes differ')
        self.page.locator('button.nav[data-tab=sources]').click()
        self.page.locator('button.nav[data-tab=results]').click()
        expect(self.submit).to_be_disabled()
        expect(self.panel.locator('input[type=password]').last).to_have_value('')
        expect(self.panel.locator('table')).to_have_count(0)
        self.assertEqual(len(requests), 3)
        for req in requests:
            self.assertTrue(req.url.endswith(URL))
            self.assertNotIn('PRIVATE', req.post_data)

    def test_file_limits_and_clear_while_busy(self):
        from playwright.sync_api import expect
        self.open_panel()
        pending = []
        self.page.route('**' + URL, lambda route: pending.append(route))
        for data in (b'PRIVATE\xff', b'x' * 131073, b'{"log":{"entries":[]}}'):
            self.panel.locator('input[type=file]').first.set_input_files(
                dict(name='PRIVATE.har', mimeType='application/json', buffer=data))
            expect(self.status).to_contain_text('128 KiB')
            expect(self.submit).to_be_disabled()
        self.assertEqual(pending, [])
        self.choose(0, selection(FIRST))
        self.choose(1, selection(SECOND))
        with self.page.expect_request('**' + URL):
            self.submit.click()
        self.clear.click()
        with self.page.expect_response('**' + URL):
            pending[0].continue_()
        self.page.evaluate('() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')
        expect(self.submit).to_be_disabled()
        expect(self.panel.locator('table')).to_have_count(0)
        expect(self.status).to_be_empty()

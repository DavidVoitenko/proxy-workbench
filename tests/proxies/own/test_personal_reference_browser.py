"""Private reference checks through the local Workbench and a disposable Chrome profile."""
import asyncio
import hashlib
import json
import os
import threading
import time
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import check as personal_check, history as personal_history
from tests.proxies.checks import test_personal_browser as browser
from tests.proxies.own.test_provider_limits import PASSED, TARGET


SOURCE = b'\xef\xbb\xbfconst sample = "PRIVATE-CONTENT";\r\n'
REFERENCE = dict(sha256=hashlib.sha256(SOURCE).hexdigest(), bytes=len(SOURCE))


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class ReferenceBrowser(unittest.TestCase):
    button = staticmethod(browser.PersonalBrowser.button)

    def setUp(self):
        browser.PersonalBrowser.setUp(self)
        self.desk = self.server.app.personal
        self.area = self.page.locator('#personal-proxies')
        self.payloads = []
        self.page.on('request', lambda req: self.payloads.append((req.url, req.post_data or '')))

    def imported(self, count):
        text = '\n'.join(f'http://sample-{n}.invalid:8080' for n in range(count))
        ticket = self.desk.handle('preview', dict(text=text))['ticket']
        return self.desk.handle('import', dict(ticket=ticket, storage='session'))['items']

    def open_form(self, *, expand=True):
        self.button(self.area, 'My proxies').click()
        if expand:
            self.area.get_by_text('Checks and profiles', exact=True).click()
        self.target = self.area.get_by_label('Site to check', exact=True)
        self.target.fill(TARGET)
        self.picker = self.area.get_by_label('Trusted reference file (optional)')
        self.save = self.button(self.area, 'Save check profile')
        self.check = self.button(self.area, 'Check all now')

    def choose(self, data):
        self.picker.set_input_files(dict(name='PRIVATE-FILE.js', mimeType='text/javascript', buffer=data))

    def requests_for(self, action):
        return [json.loads(body) for url, body in self.payloads if url.endswith('/api/personal/' + action)]

    def test_save_reload_and_check_send_only_the_digest_and_byte_count(self):
        from playwright.sync_api import expect

        item, = self.imported(1)
        self.open_form(expand=False)
        with self.page.expect_file_chooser() as picker:
            self.button(self.area, 'Compare with a local file').click()
        picker.value.set_files(dict(name='PRIVATE-FILE.js', mimeType='text/javascript', buffer=SOURCE))
        expect(self.area.get_by_role('paragraph').filter(has_text=REFERENCE['sha256'][:16])).to_be_visible()
        expect(self.area.get_by_text('No default is saved for this URL.', exact=True)).to_be_visible()
        self.assertEqual(self.requests_for('reference-store'), [dict(action='status', target=TARGET)])
        self.area.get_by_text('Checks and profiles', exact=True).click()
        expect(self.picker).to_have_value('')
        self.area.get_by_label('Profile name', exact=True).fill('Local sample')
        self.save.click()
        expect(self.area).to_contain_text('Save check profile ✓')
        self.assertEqual(self.requests_for('profile-save'), [
            dict(name='Local sample', storage='session', target=TARGET, reference=REFERENCE)])
        self.button(self.area, 'My proxies').click()
        self.area.get_by_text('Checks and profiles', exact=True).click()
        self.button(self.area, 'Load profile').click()
        expect(self.target).to_have_value(TARGET)
        expect(self.area).to_contain_text(REFERENCE['sha256'][:16])
        self.assertEqual(self.requests_for('check'), [])
        release = threading.Event()

        async def hold_check(*args, **kwargs):
            await asyncio.to_thread(release.wait, 10)
            return PASSED

        with patch.object(personal_check, 'check_one', side_effect=hold_check):
            try:
                self.check.click()
                expect(self.area.get_by_text('Checked 0 of 1. Skipped 0.', exact=True)).to_be_visible()
                expect(self.target).to_be_disabled()
                expect(self.check).to_be_disabled()
            finally:
                release.set()
            expect(self.area).to_contain_text('1 / 1')
        expect(self.area).to_contain_text('Comparison unavailable')
        expect(self.area).to_contain_text('Comparisons skipped1')
        expect(self.target).to_be_enabled()
        self.target.fill(TARGET + '-v2')
        expect(self.check).to_be_disabled()
        self.assertEqual(self.requests_for('check'), [dict(ids=[item['id']], target=TARGET, reference=REFERENCE)])
        for marker in ('PRIVATE-CONTENT', 'PRIVATE-FILE'):
            self.assertNotIn(marker, repr(self.payloads) + self.area.inner_html())

    def test_races_invalid_files_url_and_incompatible_options_block_checks(self):
        from playwright.sync_api import expect

        self.imported(1)
        self.open_form()
        # The first click after editing the URL must survive the default lookup on blur.
        box = self.area.locator('tbody input[type=checkbox]').first
        box.check()
        expect(box).to_be_checked()
        chosen = self.button(self.area, 'Check selected')
        expect(chosen).to_be_enabled()
        self.choose(SOURCE)
        expect(self.area).to_contain_text(REFERENCE['sha256'][:16])
        # Hold the next digest after it has finished so a stale callback can be released deterministically.
        self.page.evaluate("""() => {
            const digest = crypto.subtle.digest.bind(crypto.subtle);
            crypto.subtle.digest = async (...args) => {
                crypto.subtle.digest = digest;
                const bytes = await digest(...args);
                return new Promise(resolve => { window.release = () => resolve(bytes); });
            };
        }""")
        self.choose(b'late')
        self.page.wait_for_function('() => !!window.release')
        for action in (self.check, chosen, self.save):
            expect(action).to_be_disabled()
        self.choose(b'new')
        new = hashlib.sha256(b'new').hexdigest()[:16]
        expect(self.area).to_contain_text(new)
        self.page.evaluate('window.release()')
        expect(self.area).to_contain_text(new)
        expect(self.check).to_be_enabled()
        code = self.area.get_by_label('Accepted HTTP code', exact=False)
        code.fill('204')
        expect(chosen).to_be_disabled()
        code.fill('200')
        expect(chosen).to_be_enabled()
        echo = self.area.get_by_label('Use this HTTPS target as an IP echo', exact=False)
        echo.check()
        expect(self.save).to_be_disabled()
        echo.uncheck()
        expect(self.save).to_be_enabled()
        self.target.fill(TARGET + '-v2')
        expect(self.area).to_contain_text('The URL changed')
        expect(self.check).to_be_disabled()
        for data in (b'', b'x' * 131073):
            self.choose(data)
            expect(self.area).to_contain_text('Cannot read the reference')
            expect(self.check).to_be_disabled()
            expect(self.save).to_be_disabled()
        self.button(self.area, 'Remove reference').click()
        expect(self.check).to_be_enabled()
        expect(self.save).to_be_enabled()
        self.assertFalse(self.requests_for('check') or self.requests_for('profile-save'))

    def test_latest_per_profile_controls_badges_filters_and_downloads(self):
        from playwright.sync_api import expect

        match, diff, unknown, failed = self.imported(4)
        rule = dict(url=TARGET, reference=REFERENCE)
        other = dict(url=TARGET, reference=dict(sha256='0' * 64, bytes=1))
        key = personal_history.profile_id(rule)
        conn = self.desk._db['session']

        def record(row, spec, state, status='passed', connect=None):
            at = time.time()
            self.assertTrue(personal_history.record(conn, row['id'], row['revision'], spec, status, 5, at,
                                                    reference_status=state, https_connect=connect))
            conn.execute('UPDATE personal SET checked_at=?,status=? WHERE id=?', (at, status, row['id']))

        with conn:
            record(match, rule, 'matched', connect=True)
            record(diff, rule, 'changed', 'content_mismatch')
            record(diff, other, 'matched', connect=True)
            record(unknown, rule, 'matched', connect=True)
            record(unknown, rule, 'unverified')
            record(failed, rule, 'matched', 'failed')
        self.desk.progress = dict(checked=4, total=5, reference_skipped=1)
        self.button(self.area, 'My proxies').click()
        expect(self.area).to_contain_text('Comparisons skipped1')
        rows = self.area.locator('tbody tr')
        current = rows.filter(has_text=unknown['proxy'])
        expect(current).to_contain_text('Comparison unavailable')
        expect(current).not_to_contain_text('HTTPS via CONNECT')
        filters = self.area.get_by_label('Filter by profile and latest result')
        for state, item, label in [('matched', match, 'Matches reference'), ('changed', diff, 'Differs from reference')]:
            filters.select_option(key + ':' + state)
            expect(rows).to_have_count(1)
            expect(rows).to_contain_text(item['proxy'])
            expect(rows).to_contain_text(label)
            if state == 'matched':
                expect(rows).to_contain_text('HTTPS via CONNECT confirmed')
            else:
                expect(rows).to_contain_text('Check failed')
                expect(rows).not_to_contain_text('HTTPS via CONNECT')
            box = rows.locator('input[type=checkbox]')
            expect(box).not_to_be_checked()
            box.check()
            self.button(self.area, 'Export').click()
            with self.page.expect_download() as downloaded:
                self.button(self.area, 'Download file').click()
            self.assertEqual(downloaded.value.path().read_text(), item['proxy'] + '\n')
            self.assertEqual(self.requests_for('export')[-1], dict(
                ids=[item['id']], format='txt', include_credentials=False, confirm=False,
                profile_id=key, reference_status=state))

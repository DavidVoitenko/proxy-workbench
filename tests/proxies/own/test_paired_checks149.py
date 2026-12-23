"""Private service and paired static file checks. Synthetic local data, no network."""
import asyncio
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import desk as personal, check as personal_check
from proxy_workbench.proxies.providers import trial as provider_trial
from tests.support.offline_guard import offline_network
from tests.proxies.own.test_personal_reference import ALTERED, JS, fingerprint, response


ORIGIN = 'https://owned.invalid'
SERVICE = ORIGIN + '/health'
TEXT = b'local fixture only\n'
PAGES = {'/health': b'ok', '/control.txt': TEXT, '/release.js': JS}
PAIR = dict(text=ORIGIN + '/control.txt', js=ORIGIN + '/release.js', confirm_owner='owned.invalid')


class PairedChecks(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)
        self.desk.schedule.background = False
        self.now = time.time()
        self.desk.schedule.clock = lambda: self.now
        ticket = self.desk.handle('preview', dict(text='http://proxy.invalid:8041'))['ticket']
        row, = self.desk.handle('import', dict(ticket=ticket, storage='session'))['items']
        self.ids = [row['id']]
        self.requests = []
        self.reply = lambda path: response(PAGES[path])
        self.resolve = self.enterContext(patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'))
        self.enterContext(patch.object(personal_check, 'private_client', side_effect=self.client))
        self.install('text', TEXT)
        self.install('js', JS)

    def install(self, kind, body):
        info = dict(target=PAIR[kind])
        state = self.desk.handle('reference-store', dict(info, action='status'))
        self.desk.handle('reference-store', dict(info, action='save', confirm=True, revision=state['revision'],
                                                binding=state['binding'], reference=fingerprint(body)))

    def client(self, endpoint, address, auth, config):
        async def answer(request):
            self.requests.append((request.method, str(request.url), config['max_bytes']))
            result = self.reply(request.url.path)
            return await result if asyncio.iscoroutine(result) else result
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False, follow_redirects=False)

    def save(self, **fields):
        body = dict(dict(target=SERVICE, reference_pair=PAIR, name='Health', storage='session'), **fields)
        entries = self.desk.handle('profile-save', body)['profiles']
        return next(entry for entry in entries if entry['name'] == body['name'])

    def check(self, **fields):
        body = dict(dict(ids=self.ids, target=SERVICE, reference_pair=PAIR), **fields)
        self.desk.handle('check', body)
        return self.finish()

    def finish(self):
        self.desk.worker.join(3)
        self.assertFalse(self.desk.running)
        item, = self.desk.handle('list', {})['items']
        return item

    def assert_pair(self, item, state, text, js):
        self.assertEqual(item['status'], 'passed')
        site = item['history']['sites'][0]
        self.assertEqual(site['reference_status'], state)
        self.assertEqual(site['reference_parts'], dict(text=text, js=js))
        self.assertNotIn('reference_received_bytes', site)
        self.assertNotIn('fixture-only-marker', json.dumps(item))
        self.assertNotIn('release.js', json.dumps(item))
        self.assertEqual(self.desk.progress.get('reference_' + ('skipped' if state == 'unverified' else state)), 1)

    def test_schedule_pins_pair_and_shares_access_budget(self):
        entry = self.save(contains='ok')
        self.assertEqual(entry['spec']['reference_pair']['references']['js'], fingerprint(JS))
        self.desk.handle('schedule', dict(action='create', confirm=True, storage='session', ids=self.ids,
                                        profile_id=entry['id'], interval_min=15))
        self.install('js', ALTERED)
        self.reply = lambda path: response(ALTERED if path == '/release.js' else PAGES[path])
        self.now += 901
        self.assertTrue(self.desk.schedule.action(dict(action='run-due'))['started'])
        item = self.finish()
        self.assert_pair(item, 'changed', 'matched', 'changed')
        self.assertEqual(item['history']['sites'][0]['profile_id'], entry['id'])
        self.assertEqual(item['history']['traffic_bytes_7d'], 2 + len(TEXT) + len(ALTERED))
        self.assertEqual(self.requests, [('GET', SERVICE, 262144), ('GET', PAIR['text'], 262142),
                                         ('GET', PAIR['js'], 262142 - len(TEXT))])
        self.assertTrue(self.desk.schedule.action(dict(action='run-due'))['finished'])
        self.resolve.assert_awaited_once()
        self.assert_pair(self.check(**entry['spec']), 'changed', 'matched', 'changed')
        self.assertNotEqual(entry['id'], self.save(name='New')['id'])
        with self.assertRaisesRegex(personal.PersonalError, 'invalid_target'):
            provider_trial._load_https_profile(self.desk, 'session', entry['id'])

    def test_reuse_primary_get_and_keep_profiles_distinct(self):
        entry = self.save(target=ORIGIN + ':443/control.txt', interval_min=15)
        item = self.check(**entry['spec'])
        self.assert_pair(item, 'matched', 'matched', 'matched')
        self.assertEqual([url for _, url, _ in self.requests], [PAIR['text'], PAIR['js']])
        with self.assertRaisesRegex(personal.PersonalError, 'interval_active'):
            self.check(**entry['spec'])
        self.desk.handle('check', dict(ids=self.ids, target=PAIR['text']))
        single = self.finish()
        self.assertEqual(len(self.requests), 3)
        self.assertNotEqual(single['history']['sites'][0]['profile_id'], entry['id'])
        self.assertNotIn('reference_parts', single['history']['sites'][0])
        self.desk.handle('profile-delete', dict(storage='session', id=entry['id'], confirm=True))
        self.assertFalse(self.desk.handle('list', {})['profiles'])

    def test_partial_and_changed_are_independent_from_service_health(self):
        self.reply = lambda path: (response(b'', status=302, Location='https://other.invalid/')
                                   if path == '/control.txt' else response(PAGES[path]))
        self.assert_pair(self.check(), 'unverified', 'unverified', 'matched')
        self.assertEqual(len(self.requests), 3)
        self.reply = lambda path: (response(b'', status=404) if path == '/release.js' else
                                   response(TEXT.upper() if path == '/control.txt' else PAGES[path]))
        self.assert_pair(self.check(), 'changed', 'changed', 'unverified')
        self.reply = lambda path: response(PAGES[path], **({'Content-Range': 'bytes 1-3/10'}
                                                            if path == '/release.js' else {}))
        self.assert_pair(self.check(), 'unverified', 'matched', 'unverified')

    def test_shared_body_keyword_failure_keeps_confirmed_difference(self):
        self.reply = lambda path: response(ALTERED)
        item = self.check(target=PAIR['js'], contains='missing keyword')
        self.assertEqual(item['status'], 'failed')
        self.assertEqual(item['history']['reference_status'], 'changed')
        self.assertEqual(item['history']['sites'][0]['reference_parts'], dict(text='unverified', js='changed'))
        self.assertEqual(len(self.requests), 1)

    def test_pause_stops_js_without_blaming_proxy(self):
        self.reply = lambda path: (response(b'', status=429, **{'Retry-After': '60'})
                                   if path == '/control.txt' else response(PAGES[path]))
        self.assert_pair(self.check(), 'unverified', 'unverified', 'unverified')
        self.assertEqual(len(self.requests), 2)
        self.assertEqual(self.desk.progress.get('error'), 'target_unavailable')
        self.assertGreater(self.desk.progress.get('retry_at'), self.now)

    def test_reject_unapproved_pair_before_dns(self):
        for values in (dict(js='https://other.invalid/release.js'), dict(js=PAIR['js'] + '?foo'),
                       dict(text=ORIGIN + '/unknown.txt'), dict(js=ORIGIN + ':8443/release.js'),
                       dict(js=PAIR['text']), dict(confirm_owner='other.invalid'), dict(confirm_owner=None),
                       dict(references=dict(text=fingerprint(TEXT), js=fingerprint(ALTERED)))):
            with self.subTest(values=values), self.assertRaisesRegex(personal.PersonalError, 'invalid_target'):
                self.check(reference_pair=dict(PAIR, **values))
        for fields in (dict(target='https://other.invalid/health'), dict(target='http://owned.invalid/health'),
                       dict(expected_status=204), dict(exit_lookup=True), dict(reference=fingerprint(TEXT))):
            with self.assertRaisesRegex(personal.PersonalError, 'invalid_target'):
                self.save(**fields)
        self.assertFalse(self.requests)
        self.resolve.assert_not_called()

    def test_main_failure_or_exhausted_body_allowance_stops_extras(self):
        self.reply = lambda path: response(b'', status=404)
        self.assertEqual(self.check()['status'], 'failed')
        self.assertEqual(len(self.requests), 1)
        self.reply = lambda path: response(b'a' * 262144)
        self.assert_pair(self.check(), 'unverified', 'unverified', 'unverified')
        self.assertEqual(len(self.requests), 2)

    def test_deadline_and_stop_during_companion_do_not_issue_next_get(self):
        entered = threading.Event()

        async def slow(path):
            if path == '/control.txt':
                entered.set()
                await asyncio.sleep(10)
            return response(PAGES[path])

        self.reply = slow
        normal = personal_check.check_config
        with patch.object(personal_check, 'check_config', side_effect=lambda *a, **k: dict(normal(*a, **k), timeout=.4)):
            self.assert_pair(self.check(), 'unverified', 'unverified', 'unverified')
        self.assertTrue(entered.is_set())
        entered.clear()
        self.desk.handle('check', dict(ids=self.ids, target=SERVICE, reference_pair=PAIR))
        self.assertTrue(entered.wait(2))
        self.desk.handle('stop', {})
        self.finish()
        self.assertEqual(self.desk.progress['checked'], 0)
        self.assertEqual([url for _, url, _ in self.requests], [SERVICE, PAIR['text']] * 2)
        token = self.desk.handle('list', {})['remaining']['token']
        self.reply = lambda path: response(PAGES[path])
        self.desk.handle('check-resume', dict(token=token, target=SERVICE, reference_pair=PAIR, confirm=True))
        self.assert_pair(self.finish(), 'matched', 'matched', 'matched')


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class PairedBrowser(unittest.TestCase):
    def test_select_save_and_load_pair(self):
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser
        PersonalBrowser.setUp(self)
        self.desk = self.server.app.personal
        ticket = self.desk.handle('preview', dict(text='http://proxy.invalid:8041'))['ticket']
        self.desk.handle('import', dict(ticket=ticket, storage='session'))
        PairedChecks.install(self, 'text', TEXT)
        PairedChecks.install(self, 'js', JS)
        self.requests = []
        self.reply = lambda path: response(ALTERED if path == '/release.js' else PAGES[path])
        self.enterContext(patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'))
        self.enterContext(patch.object(personal_check, 'private_client',
                                       side_effect=lambda *args: PairedChecks.client(self, *args)))
        area = self.page.locator('#personal-proxies')
        button = PersonalBrowser.button
        button(area, 'My proxies').click()
        area.get_by_label('Site to check', exact=True).fill(SERVICE)
        paired = area.get_by_label('Check my saved text and JavaScript files')
        expect(paired).not_to_be_checked()
        paired.check()
        area.get_by_label('.txt · URL').fill(PAIR['text'])
        area.get_by_label('.js · URL').fill(PAIR['js'])
        area.get_by_label('Repeat your hostname').fill(PAIR['confirm_owner'])
        area.get_by_text('Checks and profiles', exact=True).click()
        area.get_by_label('Profile name', exact=True).fill('My files')
        button(area, 'Save check profile').click()
        expect(area).to_contain_text('Save check profile ✓')
        button(area, 'My proxies').click()
        area.get_by_text('Checks and profiles', exact=True).click()
        button(area, 'Load profile').click()
        expect(paired).to_be_checked()
        expect(area.get_by_label('.js · URL')).to_have_value(PAIR['js'])
        self.assertFalse(self.requests)
        button(area, 'Check all now').click()
        expect(area).to_contain_text('.txt · Matches reference')
        expect(area).to_contain_text('.js · Differs from reference')
        self.assertEqual([url for _, url, _ in self.requests], [SERVICE, PAIR['text'], PAIR['js']])

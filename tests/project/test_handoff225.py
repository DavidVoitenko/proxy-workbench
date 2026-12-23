"""Per-file handoff diagnostics on real owner and loopback HTTPS endpoints."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from threading import Event
import unittest
from unittest.mock import patch

import httpx

from tests.project import test_rollover211 as fixture, test_mobilehandoff213 as browser


PAGE = {'X-PWB-Invite-Check': '1'}
STARTUP = {'X-PWB-Mihomo-Profile': '1'}


class Handoff(unittest.TestCase):
    setUp = fixture.LostRefresh.setUp
    start = fixture.LostRefresh.start
    grant = fixture.LostRefresh.grant
    post = fixture.LostRefresh.post
    claim = fixture.LostRefresh.claim
    record = fixture.LostRefresh.record
    activate = fixture.LostRefresh.activate
    compose = fixture.LostRefresh.compose
    counts = fixture.LostRefresh.counts
    interrupt = browser.MobileHandoff.interrupt

    def devices(self):
        self.subs.status()  # Wait for the write after reading the body.
        return {row['grant']['id']: row for row in self.post('status')['devices']['served']}

    def report(self, key):
        return self.devices()[key]['handoff']

    def test_separate_page_and_startup_writes_with_no_inherited_results(self):
        local = self.post('issue', **self.options)
        invited = self.post('invite', **self.options, confirm_share=True)
        key, url = self.activate(include_credentials=True, confirm_credentials=True)
        other, _ = self.activate()
        devices = self.devices()
        for pending in (local, invited):
            self.assertNotIn('handoff', devices[pending['grant']['id']])
        self.assertEqual(self.report(key), {'revision': 0, 'files': {}})
        secrets = [url.split('/')[-1], fixture.REQUEST_ID, '127.0.0.1', 'https://', 'fixture-password-',
                   'fixture-login-', 'header-secret', 'grt_', 'acc_']
        for headers in (PAGE, PAGE | STARTUP, STARTUP):
            response = self.remote.get(url, headers=headers)
            self.assertEqual(response.status_code, 200)
            secrets.append(response.headers['etag'].strip('"'))
        row = self.devices()[key]
        self.assertEqual(row['delivery']['reply'], 'waiting')
        self.assertEqual(set(row['handoff']['files']), {'page_profile', 'page_startup', 'startup'})
        for file in row['handoff']['files'].values():
            self.assertTrue(file['full']['current'])
            self.assertNotIn('members', file['full'])
        response = self.remote.get(url, headers={'If-None-Match': '*', 'User-Agent': 'header-secret'})
        self.assertEqual(response.status_code, 304)
        profile = self.report(key)['files']['profile']
        self.assertEqual(profile['result'], 'not_modified')
        self.assertIsNone(profile['full'])
        self.assertEqual(self.remote.get(url, headers=fixture.START).status_code, 200)
        self.assertEqual(self.report(other)['files'], {})
        report = self.report(key)
        self.assertEqual(len(report['files']['profile']['full']['members']), 2)
        self.assertFalse(any(value in json.dumps(report) for value in secrets))
        page = self.remote.post('/invite/status', headers={'Origin': self.tls.origin},
                                json={'token': url.split('/')[-1]})
        self.assertEqual(page.status_code, 200)
        self.assertNotIn('handoff', page.json())
        self.post('revoke', id=key, confirm=True)
        fresh, _ = self.activate()
        self.assertNotIn(key, self.devices())
        self.assertEqual(self.report(fresh), {'revision': 0, 'files': {}})

    def test_in_progress_old_revision_interrupted_write_and_same_use_retry(self):
        key, url = self.activate()
        self.assertEqual(self.remote.get(url).status_code, 200)
        previous = self.report(key)['files']['profile']['full']
        self.assertTrue(previous['current'])
        ready, resume = Event(), Event()

        def pause(_):
            ready.set()
            if not resume.wait(10):
                raise TimeoutError

        with patch.object(self.subs, '_device_traffic', pause), ThreadPoolExecutor(1) as worker:
            request = worker.submit(self.remote.get, url)
            try:
                self.assertTrue(ready.wait(5))
                attempt = self.report(key)['files']['profile']
                self.assertEqual(attempt['result'], 'started')
                self.assertIsInstance(attempt['at'], int)
                self.assertEqual(attempt['full'], previous)
                saved = self.compose(key, 0, [1], 1)
            finally:
                resume.set()
            self.assertEqual(request.result(timeout=5).status_code, 503)
        stale = self.report(key)
        self.assertEqual(stale['revision'], 1)
        attempt = stale['files']['profile']
        self.assertEqual((attempt['result'], attempt['revision']), ('refused', 0))
        self.assertEqual(attempt['full'], dict(previous, current=False))
        with self.interrupt(), self.assertRaises(httpx.RemoteProtocolError):
            self.remote.get(url, headers=fixture.START)
        broken = self.report(key)['files']['profile']
        self.assertEqual((broken['result'], broken['revision']), ('write_failed', 1))
        self.assertEqual(broken['full'], attempt['full'])
        uses, sent = self.counts(key)
        self.assertEqual(self.remote.get(url, headers=fixture.RETRY).status_code, 200)
        self.assertEqual(self.counts(key), (uses, sent + 1))
        current = self.report(key)['files']['profile']['full']
        self.assertEqual(current['members'], saved['members'][:1])
        self.assertTrue(current['current'])
        self.assertEqual(current['revision'], 1)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome is opt-in')
    def test_desktop_refresh_distinguishes_unchanged_from_a_new_full_file(self):
        from playwright.sync_api import sync_playwright, expect
        key, url = self.activate()
        runtime = self.enterContext(sync_playwright())
        chrome = runtime.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(chrome.close)
        context = chrome.new_context(locale='en-US', service_workers='block')
        self.addCleanup(context.close)
        owner = str(self.owner.base_url).rstrip('/')
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(owner + '/')
                      else route.abort())
        page = context.new_page()
        page.set_default_timeout(10000)
        page.goto(owner + '/#sources')
        panel = page.locator('#vpn-preview')
        panel.get_by_role('button', name='VPN setup', exact=True).click()
        refresh = panel.get_by_role('button', name='Refresh', exact=True)
        expect(panel).to_contain_text('No full file sent yet')
        first = self.remote.get(url)
        full = self.report(key)['files']['profile']['full']
        self.compose(key, 0, [1, 2], 2)  # Only the interval changes. The body has the same ETag.
        conditional = {'If-None-Match': first.headers['etag']}
        self.assertEqual(self.remote.get(url, headers=conditional).status_code, 304)
        self.assertEqual(self.report(key)['files']['profile']['full'], dict(full, current=False))
        refresh.click()
        expect(panel).to_contain_text(key[-8:] + ' · Active settings · r1')
        expect(panel).to_contain_text('HTTP 304 · no file sent · r1')
        expect(panel).to_contain_text('Last full file used earlier settings · r0')
        self.assertEqual(self.remote.get(url).status_code, 200)
        self.assertEqual(self.remote.get(url, headers=conditional).status_code, 304)
        self.assertTrue(self.report(key)['files']['profile']['full']['current'])
        refresh.click()
        expect(panel).to_contain_text('Full file sent with the active settings · r1')
        expect(panel).to_contain_text('HTTP 304 · no file sent · r1')
        expect(panel).to_contain_text('Client receipt and import are unconfirmed')
        self.assertFalse(any(marker in panel.inner_text() for marker in ('pwg_', 'inv_', 'workspace.deviceRefresh.')))

        replacement = page.locator('#device-replacement')
        replacement.locator('summary').click()
        replacement.get_by_label('Subscription to replace').select_option(key)
        replacement.get_by_role('button', name='Review replacement').click()
        replacement.get_by_role('checkbox', name='I approve revoking').check()
        page.once('dialog', lambda dialog: dialog.accept())
        with page.expect_response(lambda response: response.url.endswith('/api/device-replacement')
                                  and response.request.post_data_json.get('action') == 'apply') as issued:
            replacement.get_by_role('button', name='Revoke and issue invitation').click()
        self.assertEqual(issued.value.status, 200)
        result = issued.value.json()
        fresh = result['id']
        check = replacement.get_by_role('button', name='Check file delivery · ' + fresh[-8:])
        check.click()
        expect(replacement).to_contain_text('Invitation pending')
        expect(replacement.get_by_role('img', name='One-time invitation')).to_be_visible()
        answer = self.claim(result['invitation'].split('#')[1])
        self.assertEqual(answer.status_code, 200)
        source = answer.json()['url']
        self.assertEqual(self.remote.get(source, headers=PAGE).status_code, 200)
        check.click()
        expect(replacement).to_contain_text('Profile outside the invitation page · No full file sent yet')
        expect(replacement).to_contain_text('Invitation page check · Full file sent with the active settings · r0')
        self.assertEqual(self.counts(fresh), (1, 1))
        self.assertEqual(self.remote.get(source).status_code, 200)
        check.click()
        expect(replacement).to_contain_text('Profile outside the invitation page · Full file sent with the active settings · r0')
        self.assertEqual(self.counts(fresh), (2, 2))
        self.assertNotIn(key, self.devices())

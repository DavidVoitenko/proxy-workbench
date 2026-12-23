"""Selective Desktop retries use disposable profiles and loopback workers only."""

import base64
import json
import os
import sys
import unittest
from unittest.mock import patch

import httpcore

from proxy_workbench.desktop import host as desktop
from proxy_workbench.vpn.ssh import (
    port_batch as ssh_port_batch, port_check as ssh_port_check, port_panel as ssh_port_panel,
    port_saved as ssh_port_saved,
)
from tests.vpn.ssh import test_desktopbatch213 as panel
from tests.vpn.ssh import test_shell228 as quotes
from tests.vpn.ssh import test_ssh223 as progress
from tests.vpn.ssh import test_ssh_port_check as https
from tests.vpn.ssh import test_sshbatch212 as tls
from tests.support import web_support


class TimeoutStage(unittest.TestCase):
    setUp = https.PrivateHttps.setUp
    measure = https.PrivateHttps.measure

    def test_only_timeout_before_get_is_eligible(self):
        before, sent = self.measure(failure=httpcore.ConnectTimeout())
        self.assertEqual(before['result'], 'connect_timeout')
        self.assertEqual(len(sent), 3)
        self.assertFalse(ssh_port_check.valid(dict(before, status=403)))
        self.assertFalse(ssh_port_check.valid(dict(before, bytes=1)))
        after, sent = self.measure(httpcore.ReadTimeout())
        self.assertEqual(after['result'], 'timeout')
        self.assertIn(b'GET / ', b''.join(sent[3:]))


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.getuid() != 0, 'ordinary POSIX login')
class SelectiveRetry(unittest.TestCase):
    request = panel.DesktopBatch.request
    approval = panel.DesktopBatch.approval

    def setUp(self):
        panel.DesktopBatch.setUp(self)
        self.preview['deadline'] = 37
        self.calls = []
        self.results = {'files': ('connect_timeout', None), 'archive': ('blocked', 403)}

    def measure(self, review, bookmarks, guard):
        row = progress.DesktopProgress.passed(review, bookmarks, guard)
        name = row['profile']
        self.calls.append(name)
        if name in self.results:
            outcome, status = self.results[name]
            row.update(result=outcome, status=status, bytes=0)
        return row

    def finish(self, approval=None):
        with patch.object(ssh_port_batch, '_measure', self.measure):
            result = self.request(approval or self.approval())
            self.assertTrue(result['ok'], result)
            self.panel.batch.join(5)
        report = self.request({'action': 'saved'})['batch']
        self.assertEqual(report['state'], 'finished')
        self.retry = {'action': 'batch-retry-preview', 'session': report['session'], 'profiles': ['files']}
        return report

    def review_retry(self):
        row = self.request(self.retry)
        self.assertTrue(row['ok'], row)
        self.assertEqual(row['retry_session'], self.retry['session'])
        self.assertEqual(row['deadline'], 37)
        self.assertEqual([p['profile'] for p in row['profiles']], self.retry['profiles'])
        self.assertEqual(row['expires_in'], 60)
        self.assertNotIn('sb1.', json.dumps(row))
        return {'action': 'batch-apply', 'confirm': True, 'confirmation': row['confirmation']}

    def test_only_confirmed_timeouts_after_clean_closure(self):
        for result, status in (('blocked', 403), ('target_unavailable', 429), ('target_unavailable', 503),
                               ('auth_failed', None), ('tls', None), ('failed', None), ('timeout', None),
                               ('size_rule', 200), ('ssh_unavailable', None), ('ssh_closed', None),
                               ('listener_unverified', None), ('review_changed', None), ('deadline', None),
                               ('cancelled', None), ('cleanup_unconfirmed', None), ('not_started', None)):
            with self.subTest(result=result):
                self.results['files'] = (result, status)
                self.assertEqual(self.finish()['retryable'], [])
                self.assertFalse(self.request(self.retry)['ok'])
        self.results['files'] = ('connect_timeout', None)
        self.results['archive'] = ('cleanup_unconfirmed', None)
        self.assertEqual(self.finish()['retryable'], [])
        self.assertFalse(self.request(self.retry)['ok'])
        self.command.assert_not_called()

    def test_exact_session_scope_expiry_and_approval(self):
        self.results['archive'] = ('connect_timeout', None)
        first = self.finish()
        self.assertEqual(first['retryable'], ['files', 'archive'])
        old = self.retry
        self.finish()
        self.assertFalse(self.request(old)['ok'])
        self.request(self.retry, token='other', status=403)
        for selection in ([], 'files', [None], ['web'], ['other'], ['files', 'files'],
                          ['files', 'other'], ['archive', 'files']):
            self.assertFalse(self.request(dict(self.retry, profiles=selection))['ok'])
        for field in ('quote_base64', 'deadline', 'result', 'resume', 'retryable'):
            self.assertFalse(self.request(dict(self.retry, **{field: 1}))['ok'])
        for change in ({'profiles': ['archive']}, {'confirm': 1}, {'confirmation': 'wrong'}, {'quote_base64': ''}):
            approval = self.review_retry()
            self.assertFalse(self.request(dict(approval, **change))['ok'])
            self.assertFalse(self.request(approval)['ok'])
        approval = self.review_retry()
        with patch('time.monotonic', return_value=self.panel.batch_review.expires):
            self.assertEqual(self.request(approval)['code'], 'stale_review')
        approval = self.review_retry()
        self.app._host_vpn_generation = 1
        self.assertFalse(self.request(approval)['ok'])
        self.assertFalse(self.request(self.retry)['ok'])
        self.command.assert_not_called()

    def test_changed_bookmark_including_unselected_blocks_entire_retry(self):
        for name in self.names:
            self.finish()
            approval = self.review_retry()
            path = self.root / name / 'profile.json'
            path.write_text(json.dumps(dict(json.loads(path.read_text()), user='newuser')))
            self.bookmarks.save(name, ssh_port_saved.binding(*ssh_port_panel._read(name)))
            self.assertEqual(self.request(approval)['code'], 'review_changed')
            self.assertEqual(self.request(self.retry)['code'], 'review_changed')
        self.command.assert_not_called()

    def test_original_order_and_selected_subset_only(self):
        self.results['archive'] = ('connect_timeout', None)
        self.finish()
        old = self.retry
        self.calls.clear()
        self.results.clear()
        approval = self.review_retry()
        report = self.finish(approval)
        self.assertEqual(self.calls, ['files'])
        self.assertEqual(report['retryable'], ['archive'])
        self.assertEqual(report['retried'], ['files'])
        self.assertEqual([row['profile'] for row in report['results']], self.names)
        self.assertEqual([row['result'] for row in report['results']],
                         ['previously_passed', 'passed', 'connect_timeout'])
        self.assertFalse(self.request(old)['ok'])
        self.assertFalse(self.request(approval)['ok'])
        self.assertFalse(self.request(self.retry)['ok'])
        self.retry['profiles'] = ['archive']
        self.assertEqual(self.finish(self.review_retry())['retryable'], [])
        self.assertEqual(self.calls, ['files', 'archive'])
        self.command.assert_not_called()

    def test_estimate_follows_only_selected_profile_and_never_passive_status(self):
        path = self.home / 'rates.json'
        quotes._save(path, quotes._item(profiles=['web', 'archive']),
                     quotes._item(profiles=['files'], currency='EUR'))
        encoded = base64.b64encode(path.read_bytes()).decode('ascii')
        self.preview['quote_base64'] = encoded
        first = self.finish(dict(self.approval(), quote_base64=encoded))
        self.assertNotIn('Example', json.dumps(first))
        preview = self.request(self.retry)
        estimate = preview['profiles'][0]['estimate']
        self.assertEqual(estimate['currency'], 'EUR')
        self.assertNotIn('USD', json.dumps(preview))
        self.results.clear()
        report = self.finish(self.review_retry())
        self.assertNotIn('Example', json.dumps(report))
        launch = self.request({'action': 'batch-connect-preview', 'session': report['session'], 'profile': 'files'})
        self.assertEqual(launch['receipt']['estimate'], estimate)
        self.command.assert_not_called()

    def test_named_retry_updates_only_selected_slot_and_rejects_checkpoint_drift(self):
        self.preview['checkpoint'] = 'morning'
        self.finish()
        path = self.home / 'ssh-batch-morning.json'
        before = path.read_bytes()
        self.calls.clear()
        del self.results['files']
        report = self.finish(self.review_retry())
        self.assertEqual(self.calls, ['files'])
        self.assertEqual(json.loads(path.read_text())['passed'], [1234567890, 1234567890, None])
        self.assertTrue(report['resumable'])
        self.assertEqual(report['connectable'], ['files'])
        self.assertFalse(self.request({'action': 'batch-connect-preview', 'profile': 'web', 'session': report['session']})['ok'])
        self.results['archive'] = ('connect_timeout', None)
        self.preview.pop('checkpoint')
        self.preview['resume'] = 'morning'
        self.finish()
        self.retry['profiles'] = ['archive']
        approval = self.review_retry()
        path.write_bytes(before)
        self.assertEqual(self.request(approval)['code'], 'review_changed')
        self.assertEqual(self.request(self.retry)['code'], 'review_changed')
        self.command.assert_not_called()

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_chrome_retry_one_timeout_then_open_only_that_profile(self):
        from playwright.sync_api import expect, sync_playwright

        ca = tls.issue('Disposable local CA')
        (self.home / 'ca.pem').write_bytes(tls.pem(ca))
        for name in self.names:
            leaf = tls._leaf_cert(ca, f'{name}.example.test')
            (self.home / f'{name}.pem').write_bytes(tls.pem(leaf))
            (self.home / f'{name}.key').write_bytes(tls.private_key(leaf))
        saved = self.bookmarks.path.read_bytes()
        self.command.side_effect = lambda *args: tls._command(self.home, *args)
        self.panel.close()
        server = web_support.ServerFixture(self.home)
        self.addCleanup(server.close)
        server.app.personal.schedule.background = False
        with patch.object(desktop, 'journal'):
            desktop.DesktopHost.adopt(self.host, server.server)
        owner = server.app._ssh_port
        self.addCleanup(owner.close)
        url = f'http://127.0.0.1:{server.server.server_port}/'
        playwright = self.enterContext(sync_playwright())
        chrome = playwright.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(chrome.close)
        context = chrome.new_context(locale='en-US', service_workers='block')
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(url) else route.abort())
        page = context.new_page()
        page.set_default_timeout(18000)
        page.goto(url + '#sources')
        card = page.locator('#page-sources #ssh-port')
        dialog = card.locator('dialog')
        start = dialog.locator('button.primary')
        report = card.locator('#ssh-batch-report')
        launched = []
        launch, measure = ssh_port_panel._Child.launch, ssh_port_batch._measure

        def observe(child, review, *args, **kwargs):
            launched.append(review.selection[0])
            return launch(child, review, *args, **kwargs)

        def timeout(review, bookmarks, guard):
            if review.selection[0] == 'files':
                return self.measure(review, bookmarks, guard)
            return measure(review, bookmarks, guard)

        self.enterContext(patch.object(ssh_port_panel._Child, 'launch', observe))
        for name in self.names:
            card.locator(f'#ssh-saved-profiles input[value="{name}"]').check()
        card.locator('#ssh-batch-deadline').fill('37')
        card.locator('#ssh-batch-review').click()
        dialog.get_by_role('checkbox').check()
        with patch.object(ssh_port_batch, '_measure', timeout):
            start.click()
            expect(report).to_contain_text('1 of 3 passed', timeout=18000)
        self.assertCountEqual(launched, ['web', 'archive'])
        page.reload()
        expect(report).to_contain_text('Connection timed out before the HTTPS request')
        expect(report).to_contain_text('HTTP 403')
        expect(report.get_by_role('checkbox')).to_have_count(1)
        retry = report.locator('#ssh-batch-retry')
        expect(retry).to_be_disabled()
        report.get_by_role('checkbox', name='Retry files').check()
        retry.click()
        expect(dialog).to_contain_text('files.example.test=')
        expect(dialog).to_contain_text('37 s')
        expect(dialog).not_to_contain_text('web.example.test=')
        expect(dialog).not_to_contain_text('archive.example.test=')
        expect(start).to_be_disabled()
        page.keyboard.press('Escape')
        retry.click()
        dialog.get_by_role('checkbox').check()
        self.assertCountEqual(launched, ['web', 'archive'])
        start.click()
        expect(report).to_contain_text('2 of 3 passed', timeout=18000)
        expect(report).to_contain_text('Passed earlier')
        expect(report).to_contain_text('HTTP 403')
        expect(retry).to_be_hidden()
        self.assertEqual(launched[2:], ['files'])
        self.assertEqual((self.home / 'files.get').read_bytes(), b'/')
        report.get_by_role('button', name='Review connection for files').click()
        expect(dialog).to_contain_text('HTTP 200')
        expect(start).to_be_disabled()
        dialog.get_by_role('checkbox').check()
        start.click()
        expect(card).to_contain_text('Delivery is unverified', timeout=18000)
        self.assertEqual(launched[2:], ['files', 'files'])
        self.assertEqual(owner.session['profile'], 'files')
        card.get_by_role('button', name='Close port').click()
        expect(card.get_by_role('button', name='Close port')).to_be_hidden()
        self.assertIsNone(owner.session)
        self.assertEqual(self.bookmarks.path.read_bytes(), saved)

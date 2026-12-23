"""Continue a closed SSH group in Desktop. Disposable profiles, TLS and loopback only."""

import base64
import json
import os
import sys
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.desktop import host as desktop
from proxy_workbench.vpn.ssh import (
    port as ssh_port, port_batch as ssh_port_batch, port_panel as ssh_port_panel, port_saved as ssh_port_saved,
)
from tests.vpn.ssh import test_desktopbatch213 as panel
from tests.vpn.ssh import test_shell228 as quotes
from tests.vpn.ssh import test_ssh223 as progress
from tests.vpn.ssh import test_sshbatch212 as tls
from tests.support import web_support


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.getuid() != 0, 'ordinary POSIX login')
class ContinueGroup(unittest.TestCase):
    setUp = panel.DesktopBatch.setUp
    request = panel.DesktopBatch.request
    approval = panel.DesktopBatch.approval

    def finish(self, outcome='blocked'):
        def measure(review, bookmarks, guard):
            row = progress.DesktopProgress.passed(review, bookmarks, guard)
            if row['profile'] == 'archive':
                row.update(result=outcome, status=403)
            return row

        with patch.object(ssh_port_batch, '_measure', measure):
            self.assertTrue(self.request(self.approval())['ok'])
            self.panel.batch.join(5)
        report = self.request({'action': 'saved'})['batch']
        self.assertEqual(report['state'], 'finished')
        self.choose = dict(action='batch-connect-preview', profile='files', session=report['session'])
        return report

    def connect_review(self):
        row = self.request(self.choose)
        self.assertTrue(row['ok'], row)
        self.assertEqual(row['receipt'], dict(result='passed', checked_at=1234567890, name=None))
        self.assertEqual({k: row[k] for k in self.spec}, self.spec)
        self.assertTrue(row['saving'])
        self.assertFalse(row['changed'])
        return dict(action='apply', confirm=True, confirmation=row['confirmation'])

    def test_only_a_closed_success_in_the_current_group_is_eligible(self):
        for result in ('cleanup_unconfirmed', 'cancelled', 'deadline', 'not_started'):
            self.assertFalse(self.finish(result)['can_connect'])
            self.assertFalse(self.request(self.choose)['ok'])
        self.assertTrue(self.finish()['can_connect'])
        previous = self.choose
        self.finish()
        self.request(self.choose, token='other', status=403)
        for forged in (previous, dict(self.choose, profile='archive'), dict(self.choose, profile='other'),
                       dict(self.choose, profile=[]), dict(self.choose, estimate=1), dict(self.choose, result='passed')):
            self.assertFalse(self.request(forged)['ok'])
        for change in ({'confirm': False}, {'check_https': True}, {'profile': 'web'}, {'receipt': {}}):
            approval = self.connect_review()
            self.assertFalse(self.request(dict(approval, **change))['ok'])
            self.assertEqual(self.request(approval)['code'], 'stale_review')
        approval = self.connect_review()
        with patch('time.monotonic', return_value=self.panel.review.expires):
            self.assertEqual(self.request(approval)['code'], 'stale_review')
        self.command.assert_not_called()

    def test_network_change_or_forgotten_bookmark_cannot_be_approved(self):
        self.finish()
        approval = self.connect_review()
        self.app._host_vpn_generation = 1
        self.assertEqual(self.request(approval)['code'], 'stale_review')
        self.assertEqual(self.request(self.choose)['code'], 'stale_review')
        self.finish()
        approval = self.connect_review()
        self.bookmarks.forget('files')
        self.assertEqual(self.request(approval)['code'], 'review_changed')
        self.assertEqual(self.request(self.choose)['code'], 'review_changed')
        self.assertNotIn('files', self.bookmarks.read())
        self.command.assert_not_called()

    def test_resaving_changed_files_cannot_inherit_a_pass(self):
        for target, data in (
            (self.identity, self.identity.read_bytes().replace(b'fixture', b'another')),
            (self.key, b'ssh-ed25519 ' + base64.b64encode(ssh_port._PREFIX + bytes([1]) * 32)),
            (self.profile, json.dumps(dict(self.spec, user='other')).encode()),
            (self.profile, json.dumps(dict(self.spec, server='93.184.216.38')).encode()),
            (self.profile, json.dumps(dict(self.spec, allow='other.example.test=93.184.216.35:443')).encode()),
        ):
            original = target.read_bytes()
            self.finish()
            approval = self.connect_review()
            target.write_bytes(data)
            self.bookmarks.save('files', ssh_port_saved.binding(*ssh_port_panel._read('files')))
            self.assertEqual(self.request(approval)['code'], 'review_changed')
            self.assertEqual(self.request(self.choose)['code'], 'review_changed')
            self.assertEqual(target.read_bytes(), data)
            target.write_bytes(original)
            self.bookmarks.save('files', ssh_port_saved.binding(*ssh_port_panel._read('files')))
        self.command.assert_not_called()

    def test_only_the_selected_record_is_read_for_an_interactive_launch(self):
        self.finish()
        saved = self.bookmarks.path.read_bytes()
        with patch.object(ssh_port_panel, '_read', wraps=ssh_port_panel._read) as read:
            approval = self.connect_review()
            self.command.assert_not_called()
            opened = self.request(approval)
            self.assertTrue(opened['bookmarked'])
            self.assertEqual(opened['profile'], 'files')
            self.assertNotIn('https', opened)
            self.assertEqual([call.args[0] for call in read.call_args_list], ['files', 'files'])
        self.assertTrue(self.request(dict(action='stop', session=opened['session']))['ok'])
        self.assertFalse(self.request(approval)['ok'])
        self.assertFalse(self.request(self.choose)['ok'])
        self.assertEqual(saved, self.bookmarks.path.read_bytes())

    def test_no_replacement_during_launch(self):
        self.finish()
        approval = self.connect_review()
        launch = ssh_port_panel._Child.launch

        def remove(child, *args):
            port = launch(child, *args)
            self.bookmarks.forget('files')
            return port

        with patch.object(ssh_port_panel._Child, 'launch', remove):
            self.assertEqual(self.request(approval)['code'], 'review_changed')
        self.assertNotIn('files', self.bookmarks.read())
        self.assertEqual(self.request({'action': 'status'})['state'], 'closed')
        self.assertFalse(self.request(self.choose)['ok'])

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_stop_resume_and_open_only_the_selected_profile(self):
        from playwright.sync_api import expect, sync_playwright

        names = self.names[:2]
        ca = tls.issue('Temporary group CA')
        (self.home / 'ca.pem').write_bytes(tls.pem(ca))
        for name in names:
            leaf = tls._leaf_cert(ca, f'{name}.example.test')
            (self.home / f'{name}.pem').write_bytes(tls.pem(leaf))
            (self.home / f'{name}.key').write_bytes(tls.private_key(leaf))
        quote = self.home / 'providers.json'
        quotes._save(quote, quotes._item(profiles=['web']), quotes._item(profiles=['files'], currency='EUR'))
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

        started = threading.Event()

        def pause(review, bookmarks, guard):
            if review.selection[0] == 'files':
                started.wait(25)
                owner.batch.cancel.wait(25)
                return dict(profile='files', result='cancelled')
            return measure(review, bookmarks, guard)

        self.enterContext(patch.object(ssh_port_panel._Child, 'launch', observe))
        for mode in ('checkpoint', 'resume'):
            card.locator('#ssh-batch-mode').select_option(mode)
            card.locator('#ssh-batch-name').fill('morning')
            for name in names:
                card.locator(f'#ssh-saved-profiles input[value="{name}"]').check()
            card.locator('#ssh-batch-quote').set_input_files(quote)
            card.locator('#ssh-batch-review').click()
            dialog.get_by_role('checkbox').check()
            if mode == 'checkpoint':
                with patch.object(ssh_port_batch, '_measure', pause):
                    start.click()
                    expect(report).to_contain_text('HTTP 200', timeout=18000)
                    expect(report.locator('button')).to_have_count(0)
                    started.set()
                    card.locator('#ssh-batch-stop').click()
                    expect(report).to_contain_text('You can resume this batch', timeout=18000)
                    expect(report.locator('button')).to_have_count(0)
            else:
                expect(dialog).to_contain_text('Passed earlier')
                start.click()
                expect(report).to_contain_text('2 of 2 passed', timeout=18000)
        self.assertEqual(launched, names)
        for name in names:
            self.assertEqual((self.home / f'{name}.get').read_bytes(), b'/')
        page.reload()
        expect(report.locator('button')).to_have_count(2)
        expect(report).not_to_contain_text('USD')
        report.get_by_role('button', name='Review connection for web').click()
        expect(dialog).to_contain_text('Passed earlier')
        expect(dialog).to_contain_text('11.885 USD for 2 VPS')
        expect(dialog).not_to_contain_text('EUR')
        expect(start).to_be_disabled()
        page.keyboard.press('Escape')
        report.get_by_role('button', name='Review connection for files').click()
        for text in ('morning', 'test@93.184.216.34:22', 'files.example.test=', 'SHA256:', 'HTTP 200',
                     '11.885 EUR for 2 VPS'):
            expect(dialog).to_contain_text(text)
        expect(dialog).not_to_contain_text('USD')
        expect(start).to_be_disabled()
        dialog.get_by_role('checkbox').check()
        self.assertEqual(launched, names)
        start.click()
        expect(card).to_contain_text('Delivery is unverified')
        expect(report).to_be_hidden()
        self.assertEqual(launched, [*names, 'files'])
        self.assertEqual(owner.session['profile'], 'files')
        card.get_by_role('button', name='Close port').click()
        expect(card.get_by_role('button', name='Close port')).to_be_hidden()
        self.assertIsNone(owner.session)
        self.assertEqual(self.bookmarks.path.read_bytes(), saved)
        self.assertNotIn('Example', (self.home / 'ssh-batch-morning.json').read_text())

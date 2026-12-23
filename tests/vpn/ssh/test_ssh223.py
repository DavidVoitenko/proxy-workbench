"""Named SSH batches through authenticated Desktop, local workers and disposable profiles."""

import json
import os
import sys
import threading
import unittest
from contextlib import closing
from unittest.mock import Mock, patch

from proxy_workbench.desktop import host as desktop
from proxy_workbench.base import maintenance
from proxy_workbench.vpn.ssh import (
    port_batch as ssh_port_batch, port_panel as ssh_port_panel, port_saved as ssh_port_saved,
)
from proxy_workbench.vpn.exits import VpnError
from tests.vpn.ssh import test_desktopbatch213 as panel
from tests.vpn.ssh import test_sshbatch212 as fixtures
from tests.support import web_support


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.getuid() != 0, 'ordinary POSIX login')
class DesktopProgress(unittest.TestCase):
    request = panel.DesktopBatch.request
    approval = panel.DesktopBatch.approval

    def setUp(self):
        panel.DesktopBatch.setUp(self)
        self.resume = dict(self.preview, resume='morning')
        self.preview['checkpoint'] = 'morning'
        self.path = self.home / 'ssh-batch-morning.json'

    @staticmethod
    def passed(review, bookmarks, guard):
        guard()
        return {'profile': review.selection[0], 'result': 'passed', 'checked_at': 1234567890,
                'status': 200, 'bytes': 7, 'ms': 1}

    def finish(self, measure):
        with patch.object(ssh_port_batch, '_measure', measure):
            self.assertTrue(self.request(self.approval())['ok'])
            self.panel.batch.join(5)
            report = self.request({'action': 'status'})['batch']
            self.assertEqual(report['state'], 'finished')
            return report

    def test_shutdown_unlocks_and_only_remaining_profiles_run_after_fresh_approval(self):
        saved = self.bookmarks.path.read_bytes()
        paused = threading.Event()
        launched = threading.Event()
        write = ssh_port_saved.write_private

        def persist(path, data):
            write(path, data)
            if data['passed'][0]:
                paused.set()

        def measure(review, bookmarks, guard):
            if review.selection[0] == self.names[0]:
                return self.passed(review, bookmarks, guard)
            launched.wait(5)
            self.panel.batch.cancel.wait(5)
            return {'profile': review.selection[0], 'result': 'cancelled'}

        first = self.approval()
        self.assertFalse(self.path.exists())
        with (patch.object(ssh_port_batch, '_measure', measure),
              patch.object(ssh_port_saved, 'write_private', persist)):
            self.assertTrue(self.request(first)['ok'])
            launched.set()
            self.assertTrue(paused.wait(5))
            with self.assertRaises(RuntimeError), maintenance.exclusive_lock(self.path.with_suffix('.lock')):
                self.fail('worker lost the file lock')
            self.panel.close()
        self.assertTrue(self.panel.batch.status()['resumable'])
        state = json.loads(self.path.read_text())
        self.assertEqual(set(state), {'passed', 'clean', 'revision', 'seal'})
        self.assertEqual(state['passed'], [1234567890, None, None])
        self.assertTrue(state['clean'])
        with patch.object(desktop, 'journal'):
            desktop.DesktopHost.adopt(self.host, self.server)
        self.panel = self.app._ssh_port
        self.addCleanup(self.panel.close)
        self.assertEqual(self.request(first)['code'], 'stale_review')
        self.assertEqual(self.request(self.preview)['code'], 'checkpoint_exists')
        self.preview = dict(self.resume, deadline=90)
        self.assertEqual(self.request(dict(self.resume, profiles=self.names[::-1]))['code'], 'checkpoint_changed')
        preview = self.request(self.preview)
        self.assertEqual([r['action'] for r in preview['profiles']], ['previously_passed', 'check', 'check'])
        self.assertEqual(preview['profiles'][0]['checked_at'], 1234567890)
        self.assertEqual(preview['resume'], 'morning')
        calls = Mock(wraps=self.passed)
        report = self.finish(calls)
        self.assertCountEqual([call.args[0].selection[0] for call in calls.call_args_list], self.names[1:])
        self.assertFalse(report['resumable'])
        self.assertEqual(report['results'][0], {'profile': 'web', 'result': 'previously_passed',
                                                'checked_at': 1234567890})
        self.assertEqual(self.request(self.resume)['code'], 'checkpoint_complete')
        self.assertEqual(self.bookmarks.path.read_bytes(), saved)
        self.command.assert_not_called()

    def test_scope_drift_and_lock_contention_consume_approval(self):
        self.request(self.preview, token='other', status=403)
        for change in ({'checkpoint': '../bad'}, {'checkpoint': ''}, {'checkpoint': None}, {'checkpoint': []},
                       {'resume': 'morning'}, {'passed': [1]}, {'action': 'batch-preview', 'confirm': True}):
            self.assertEqual(self.request(dict(self.preview, **change))['code'], 'invalid_request')
        self.assertEqual(self.request(self.resume)['code'], 'checkpoint_missing')
        for change in ({'resume': 'other'}, {'confirm': False}, {'checkpoint': 'morning'}):
            approval = self.approval()
            self.assertEqual(self.request(dict(approval, **change))['code'], 'stale_review')
            self.assertEqual(self.request(approval)['code'], 'stale_review')
        approval = self.approval()
        with maintenance.exclusive_lock(self.path.with_suffix('.lock')):
            self.assertEqual(self.request(approval)['code'], 'checkpoint_busy')
        self.assertFalse(self.path.exists())
        self.assertEqual(self.request(approval)['code'], 'stale_review')

        def partial(review, bookmarks, guard):
            if review.selection[0] == 'files':
                return self.passed(review, bookmarks, guard)
            return {'profile': review.selection[0], 'result': 'deadline'}

        self.assertTrue(self.finish(partial)['resumable'])
        self.preview = self.resume
        approval = self.approval()
        clean = self.path.read_bytes()
        changed = json.loads(clean)
        changed['passed'][0] = 123
        self.path.write_text(json.dumps(changed))
        self.assertEqual(self.request(approval)['code'], 'checkpoint_changed')
        self.path.write_bytes(clean)
        self.assertEqual(self.request(approval)['code'], 'stale_review')
        approval = self.approval()
        self.identity.write_bytes(self.identity.read_bytes() + b'\n')
        self.bookmarks.save('files', ssh_port_saved.binding(*ssh_port_panel._read('files')))
        self.assertEqual(self.request(approval)['code'], 'checkpoint_changed')
        self.assertEqual(self.request(self.resume)['code'], 'checkpoint_changed')
        self.command.assert_not_called()

    def test_ambiguous_cleanup_and_write_failures(self):
        with patch.object(ssh_port_saved, 'write_private', side_effect=VpnError('ssh_storage')):
            report = self.finish(self.passed)
        self.assertEqual(report['code'], 'ssh_storage')
        self.assertFalse(report['resumable'])
        self.assertEqual([r['result'] for r in report['results']], ['not_started'] * 3)

        def failed(review, bookmarks, guard):
            return {'profile': review.selection[0], 'result': 'cleanup_unconfirmed', 'cause': 'passed'}

        report = self.finish(failed)
        self.assertFalse(report['resumable'])
        self.assertEqual(report['code'], 'cleanup_unconfirmed')
        self.assertEqual(self.request(self.resume)['code'], 'cleanup_unconfirmed')
        self.command.assert_not_called()

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_resume_from_my_servers_after_desktop_restart(self):
        from playwright.sync_api import expect, sync_playwright

        ca = fixtures.issue('Temporary batch CA')
        (self.home / 'ca.pem').write_bytes(fixtures.pem(ca))
        for name in self.names:
            leaf = fixtures._leaf_cert(ca, f'{name}.example.test')
            (self.home / f'{name}.pem').write_bytes(fixtures.pem(leaf))
            (self.home / f'{name}.key').write_bytes(fixtures.private_key(leaf))
        self.command.side_effect = lambda *args: fixtures._command(self.home, *args)
        saved = self.bookmarks.path.read_bytes()
        self.panel.close()
        playwright = self.enterContext(sync_playwright())
        chrome = playwright.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(chrome.close)
        previous = None
        for mode in ('checkpoint', 'resume'):
            with closing(web_support.ServerFixture(self.home)) as server:
                server.app.personal.schedule.background = False
                with patch.object(desktop, 'journal'):
                    desktop.DesktopHost.adopt(self.host, server.server)
                url = f'http://127.0.0.1:{server.server.server_port}/'
                context = chrome.new_context(locale='en-US', service_workers='block')
                context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(url) else route.abort())
                page = context.new_page()
                page.set_default_timeout(12000)
                page.goto(url + '#sources')
                card = page.locator('#page-sources #ssh-port')
                choice = card.locator('#ssh-batch-mode')
                expect(choice).to_have_value('')
                choice.select_option(mode)
                for name in self.names:
                    card.locator(f'#ssh-saved-profiles input[value="{name}"]').check()
                review = card.locator('#ssh-batch-review')
                name_field = card.locator('#ssh-batch-name')
                name_field.fill('../bad')
                expect(review).to_be_disabled()
                name_field.fill('morning')
                expect(card).to_contain_text('web → files → archive')
                review.click()
                dialog = card.locator('dialog')
                expect(dialog).to_contain_text('morning')
                for name in self.names:
                    expect(dialog).to_contain_text(f'{name}.example.test=')
                start = dialog.locator('button.primary')
                expect(start).to_be_disabled()
                if mode == 'resume':
                    expect(dialog).to_contain_text('archive · Check this time')
                    self.assertIsNotNone(previous)
                    expect(dialog).to_contain_text(previous)
                else:
                    self.assertFalse(self.path.exists())
                dialog.get_by_role('checkbox').check()
                self.assertEqual(list(self.home.glob('*.get')), [])
                start.click()
                report = card.locator('#ssh-batch-report')
                expect(report).to_contain_text('You can resume this batch', timeout=20000)
                expect(report).to_contain_text('2 of 3 passed')
                expect(report).to_contain_text('HTTP 403')
                if mode == 'checkpoint':
                    hits = self.names
                    at = json.loads(self.path.read_text())['passed'][0]
                    previous = page.evaluate('t => new Date(t * 1000).toLocaleString(document.documentElement.lang)', at)
                else:
                    hits = ['archive']
                    expect(report).to_contain_text('web · Passed earlier at ' + previous)
                    expect(report).not_to_contain_text('undefined')
                self.assertCountEqual([p.stem for p in self.home.glob('*.get')], hits)
                for name in hits:
                    (self.home / f'{name}.get').unlink()
                context.close()
        self.assertEqual(self.bookmarks.path.read_bytes(), saved)

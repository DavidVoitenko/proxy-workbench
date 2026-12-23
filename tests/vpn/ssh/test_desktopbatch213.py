"""Saved SSH checks through the authenticated Desktop and isolated worker fixtures."""

import json
import os
import shutil
import socket
import sys
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.desktop import host as desktop
from proxy_workbench.vpn.ssh import port_panel as ssh_port_panel, port_saved as ssh_port_saved
from tests.desktop import test_ssh_panel183 as panel
from tests.vpn.ssh import test_sshbatch212 as fixtures
from tests.support import web_support


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.getuid() != 0, 'ordinary POSIX login')
class DesktopBatch(unittest.TestCase):
    request = panel.Desktop.request

    def setUp(self):
        panel.Desktop.setUp(self)
        self.names = ['web', 'files', 'archive']
        self.bookmarks = ssh_port_saved.Bookmarks(self.home)
        for name in self.names:
            if name != 'files':
                shutil.copytree(self.folder, self.root / name)
                (self.root / name / 'profile.json').write_text(json.dumps(
                    dict(self.spec, allow=f'{name}.example.test=93.184.216.35:443')))
            self.bookmarks.save(name, ssh_port_saved.binding(*ssh_port_panel._read(name)))
        self.preview = {'action': 'batch-preview', 'profiles': self.names, 'deadline': 60}

    def approval(self):
        row = self.request(self.preview)
        self.assertEqual([r['profile'] for r in row['profiles']], self.names)
        self.assertNotIn('sb1.', json.dumps(row))
        return {'action': 'batch-apply', 'confirmation': row['confirmation'], 'confirm': True}

    def test_owner_only_exact_selection_expiry_and_drift(self):
        self.request(self.preview, status=403, token='other')
        for change in ({'profiles': ['files']}, {'profiles': ['files', 'files']}, {'profiles': [{}, 'files']},
                       {'profiles': [f'x{i}' for i in range(9)]}, {'profiles': ['../web', 'files']},
                       {'deadline': True}, {'deadline': 181}, {'url': 'https://other.invalid/'}):
            self.assertEqual(self.request(dict(self.preview, **change))['code'], 'invalid_request')
        for extra in ({'confirm': 1}, {'action': 'apply'}, {'deadline': 1}, {'confirmation': 'wrong'}):
            approval = self.approval()
            self.assertFalse(self.request(dict(approval, **extra))['ok'])
            self.assertFalse(self.request(approval)['ok'])
        approval = self.approval()
        self.app._host_vpn_generation = 3
        self.assertEqual(self.request(approval)['code'], 'stale_review')
        approval = self.approval()
        with patch('time.monotonic', return_value=self.panel.batch_review.expires):
            self.assertEqual(self.request(approval)['code'], 'stale_review')
        approval = self.approval()
        self.key.write_bytes(self.key.read_bytes() + b'\n')
        self.bookmarks.forget('archive')
        row = self.request(approval)
        self.assertFalse(row['ok'])
        self.assertEqual([r['result'] for r in row['results']], ['not_started', 'review_changed', 'profile_not_saved'])
        self.command.assert_not_called()

    def test_stop_and_shutdown_cancel_queued_checks(self):
        for shutdown in (False, True):
            self._cancel_batch(shutdown)
        self.command.assert_not_called()

    def _cancel_batch(self, shutdown):
        barrier = threading.Barrier(3, timeout=5)
        closed = []

        class Worker:
            def launch(worker, review, password, guard, *, monitor):
                worker.name = review.selection[0]
                barrier.wait()
                self.panel.batch.cancel.wait(5)
                guard()

            def close(worker):
                closed.append(worker.name)
                return worker.name != 'web'

        with patch.object(ssh_port_panel, '_Child', Worker):
            approval = self.approval()
            batch = self.request(approval)['batch']
            self.assertEqual(batch['state'], 'running')
            barrier.wait()
            self.assertEqual(self.request(self.preview)['code'], 'busy')
            self.assertEqual(self.request({'action': 'preview', 'profile': 'files'})['code'], 'busy')
            self.assertFalse(self.request({'action': 'batch-stop', 'session': 'wrong'})['ok'])
            if shutdown:
                self.panel.close()
            else:
                self.assertTrue(self.request({'action': 'batch-stop', 'session': batch['session']})['ok'])
                self.panel.batch.join(5)
                self.assertFalse(self.request(approval)['ok'])
            self.assertFalse(self.panel.batch.is_alive())
            self.assertCountEqual(closed, ['files', 'web'])
            rows = self.panel.batch.status()['results']
            self.assertEqual([r['result'] for r in rows], ['cleanup_unconfirmed', 'cancelled', 'cancelled'])
            self.assertEqual(rows[0]['cause'], 'cancelled')

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_my_servers_review_https_results_and_closure(self):
        from playwright.sync_api import expect, sync_playwright

        from tests.network.corporate.test_corporate_ca import issue, pem, private_key
        from tests.proxies.providers.test_exit_sample_tls import _leaf_cert

        root = issue('Temporary SSH test CA')
        (self.home / 'ca.pem').write_bytes(pem(root))
        for name in self.names:
            leaf = _leaf_cert(root, f'{name}.example.test')
            (self.home / f'{name}.pem').write_bytes(pem(leaf))
            (self.home / f'{name}.key').write_bytes(private_key(leaf))
        self.command.side_effect = lambda *args: fixtures._command(self.home, *args)
        saved = self.bookmarks.path.read_bytes()
        self.panel.close()
        server = web_support.ServerFixture(self.home)
        self.addCleanup(server.close)
        server.app.personal.schedule.background = False
        with patch.object(desktop, 'journal'):
            desktop.DesktopHost.adopt(self.host, server.server)
        self.addCleanup(server.app._ssh_port.close)
        url = f'http://127.0.0.1:{server.server.server_port}/'
        playwright = self.enterContext(sync_playwright())
        chrome = playwright.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(chrome.close)
        context = chrome.new_context(locale='en-US', service_workers='block')
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(url) else route.abort())
        page = context.new_page()
        page.set_default_timeout(10000)
        page.goto(url + '#sources')
        card = page.locator('#page-sources #ssh-port')
        review = card.locator('#ssh-batch-review')
        for name in self.names:
            card.locator(f'#ssh-saved-profiles input[value="{name}"]').check()
            if name == 'web':
                expect(review).to_be_disabled()
        card.locator('#ssh-batch-deadline').fill('181')
        expect(review).to_be_disabled()
        card.locator('#ssh-batch-deadline').fill('45')
        review.click()
        dialog = card.locator('dialog')
        for name in self.names:
            expect(dialog).to_contain_text(f'{name}.example.test=')
        expect(dialog).to_contain_text('SHA256:')
        expect(dialog).to_contain_text('45 s')
        expect(dialog).to_contain_text('HTTPS GET /')
        start = dialog.locator('button.primary')
        expect(start).to_be_disabled()
        dialog.get_by_role('checkbox').check()
        self.command.assert_not_called()
        ports, launch = [], ssh_port_panel._Child.launch

        def observe(child, *args, **kwargs):
            port = launch(child, *args, **kwargs)
            ports.append(port)
            return port

        with patch.object(ssh_port_panel._Child, 'launch', observe):
            start.click()
            report = card.locator('#ssh-batch-report')
            expect(report.locator('p')).to_have_count(4, timeout=15000)
            for index, name in enumerate(self.names, 1):
                line = report.locator('p').nth(index)
                expect(line).to_contain_text(name)
                expect(line).to_contain_text('HTTP 403' if name == 'archive' else 'HTTP 200')
                self.assertEqual((self.home / f'{name}.get').read_bytes(), b'/')
        expect(report).to_contain_text('2 of 3 passed')
        page.reload()
        expect(report).to_contain_text('2 of 3 passed')
        self.assertEqual(len(ports), 3)
        for port in ports:
            with self.assertRaises(ConnectionRefusedError):
                socket.create_connection(('127.0.0.1', port), timeout=1).close()
        self.assertEqual(saved, self.bookmarks.path.read_bytes())
        payload = json.dumps(server.app._ssh_port.batch.status())
        for secret in ('sb1.', 'sp1.', 'password', 'example.test', '127.0.0.1', 'private', str(self.home)):
            self.assertNotIn(secret, payload)

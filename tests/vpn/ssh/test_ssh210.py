"""Desktop one-shot HTTPS checks with an isolated home and a local TLS service."""

import asyncio
import os
import ssl
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from proxy_workbench.desktop import host as desktop
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.vpn.ssh import port as ssh_port
from tests.desktop import test_ssh_panel183 as posix
from tests.vpn.ssh import test_sshdesktop198 as windows
from tests.support import web_support
from tests.support.offline_guard import offline_network


def _worker(home, argv):
    from proxy_workbench import __main__

    # Replace only the SSH channel. Use the actual authenticated loopback
    # listener and a verified TLS handshake with a disposable trust root.
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(home / 'leaf.pem', home / 'key.pem')

    async def service(reader, writer):
        request = await reader.readuntil(b'\r\n\r\n')
        assert request.startswith(b'GET / HTTP/1.1\r\nHost: files.example.test\r\n')
        assert b'authorization' not in request.lower() and b'cookie' not in request.lower()
        count = home / 'requests'
        status = b'403 Forbidden' if count.exists() else b'200 OK'
        with count.open('ab') as stream:
            stream.write(b'/')
        writer.write(b'HTTP/1.1 ' + status + b'\r\nContent-Length: 7\r\n\r\nprivate')
        await writer.drain()
        writer.close()

    async def channel(args, plan, password, stop, alive):
        endpoint = {'path': str(home / f'channel-{os.getpid()}'), 'pid': os.getpid()}
        async with await asyncio.start_unix_server(service, endpoint['path'], ssl=tls):
            await ssh_port._listen(args, plan, password, SimpleNamespace(poll=lambda: None), endpoint, stop, alive)

    with (
        offline_network(),
        patch('pwd.getpwuid', return_value=SimpleNamespace(pw_dir=str(home))),
        patch.object(os, 'access', return_value=True),
        patch.object(proxytool, 'TLS', ssl.create_default_context(cafile=home / 'ca.pem')),
        patch.object(ssh_port, '_start_unix', lambda *args: asyncio.run(channel(*args))),
    ):
        return __main__.main(argv)


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.getuid() != 0, 'ordinary POSIX login')
class Desktop(unittest.TestCase):
    setUp = posix.Desktop.setUp
    request = posix.Desktop.request
    review = posix.Desktop.review

    def test_check_bound_to_review_and_not_replayable(self):
        for action in ('preview', 'save-preview'):
            self.preview = {'action': action, 'profile': 'files'}
            for invalid in (1, 'true', [], None):
                self.assertEqual(self.request(dict(self.preview, check_https=invalid))['code'], 'invalid_request')
            approval = self.review()
            self.assertEqual(self.request(dict(approval, check_https=True))['code'], 'stale_review')
            self.assertFalse(self.request(approval)['ok'])
            self.preview['check_https'] = True
            for extra in ({}, {'check_https': 1}, {'check_https': True, 'url': 'https://other.invalid/'}):
                approval = self.review()
                self.assertIs(self.transcript[-1][1]['check_https'], True)
                self.assertFalse(self.request(dict(approval, **extra))['ok'])
                self.assertFalse(self.request(dict(approval, check_https=True))['ok'])
        self.command.assert_not_called()
        self.assertFalse((self.home / 'ssh-profiles.json').exists())

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_browser_one_get_per_opt_in_and_no_old_pass_on_reconnect(self):
        from playwright.sync_api import expect, sync_playwright

        from tests.network.corporate.test_corporate_ca import issue, pem, private_key
        from tests.proxies.providers.test_exit_sample_tls import _leaf_cert

        root = issue('Temporary SSH test CA')
        leaf = _leaf_cert(root, 'files.example.test')
        (self.home / 'ca.pem').write_bytes(pem(root))
        (self.home / 'leaf.pem').write_bytes(pem(leaf))
        (self.home / 'key.pem').write_bytes(private_key(leaf))
        self.command.side_effect = lambda *args: [sys.executable, '-B', '-m', 'tests.vpn.ssh.test_ssh210',
                                                  str(self.home), *args]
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
        panel = page.locator('#page-sources #ssh-port')
        saved = panel.locator('#ssh-saved-profiles')
        dialog = panel.locator('dialog')
        option = panel.locator('#ssh-check-on-open')
        panel.get_by_role('button', name='Load profiles').click()
        for index, expected in enumerate((200, None, 403)):
            expect(option).not_to_be_checked()
            if expected:
                option.check()
            (saved if index else panel).get_by_role('button', name='Review SSH connection').click()
            expect(dialog).to_be_visible()
            self.assertEqual(option.locator('..').text_content() in dialog.inner_text(), bool(expected))
            self.assertEqual(self.command.call_count, index)
            dialog.get_by_role('checkbox').check()
            dialog.locator('button.primary').click()
            expect(saved).to_contain_text('127.0.0.1:')
            if expected:
                expect(saved).to_contain_text(f'HTTP {expected}')
            if index:
                expect(panel).not_to_contain_text('HTTP 200')
                expect(panel).to_contain_text('Delivery is unverified')
            panel.get_by_role('button', name='Close port').click()
            expect(saved).to_contain_text('Disconnected')
            expect(saved).to_contain_text(f'HTTP {expected or 200}')
            self.assertEqual((self.home / 'requests').read_bytes(), b'//' if index == 2 else b'/')
        self.assertNotIn('check_https', (self.home / 'ssh-profiles.json').read_text())


class WindowsGateway(unittest.TestCase):
    setUp = windows.WindowsDesktop.setUp
    request = posix.Desktop.request
    review = posix.Desktop.review

    def test_gateway_worker_checks_after_approval_without_bookmark(self):
        self.preview['check_https'] = True
        row = self.request(dict(self.review(), check_https=True))
        self.assertEqual(row['https'], {'result': 'checking'})
        deadline = time.monotonic() + 8
        while row['https']['result'] == 'checking' and time.monotonic() < deadline:
            time.sleep(.1)
            row = self.request({'action': 'status'})
        self.assertEqual(row['https']['result'], 'passed')
        self.assertEqual(self.request({'action': 'saved'})['saved'], [])
        self.assertEqual(self.request({'action': 'stop', 'session': row['session']})['state'], 'closed')


if __name__ == '__main__':
    raise SystemExit(_worker(Path(sys.argv[1]), sys.argv[2:]))

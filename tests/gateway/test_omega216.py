"""Opt-in round trip through the unmodified ZeroOmega UI in Chrome for Testing."""
from contextlib import closing
import hashlib
from http.server import ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import queue
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
import zipfile

from proxy_workbench.gateway import server as gateway
from tests.support.gateway_support import write_export
from tests.support.offline_guard import offline_network
from tests.gateway.test_browser_extension_live import ECHO_HOST, LoopbackHandler, echo_certificate, listener
from tests.gateway.test_omega_profile139 import ARCHIVE, SHA256


class IPv6Server(ThreadingHTTPServer):
    address_family = socket.AF_INET6


@unittest.skipUnless(os.getenv(ARCHIVE) and os.getenv('PWB_EXTENSION_CHROMIUM'),
                     'requires pinned ZeroOmega ZIP and Chrome for Testing')
class ZeroOmegaBrowser(unittest.TestCase):
    def setUp(self):
        from playwright.sync_api import sync_playwright

        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        raw = Path(os.environ[ARCHIVE]).read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), SHA256)
        extension = self.root / 'extension'
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            archive.extractall(extension)

        # The only upstream answers locally and never forwards any request.
        self.http, self.https = queue.Queue(), queue.Queue()
        tls, pin = echo_certificate(self.root)
        self.upstream = self.enterContext(listener(self.http, tls=tls, reply=b'local TLS', echo_requests=self.https))
        write_export(self.root, [f'http://127.0.0.1:{self.upstream}'])
        self.port = self.enterContext(closing(gateway.Background(self.root, port=0))).port
        self.origin = self.enterContext(listener())
        ipv6 = self.enterContext(IPv6Server(('::1', 0), LoopbackHandler))
        ipv6.requests = None
        self.ipv6 = ipv6.server_port
        worker = threading.Thread(target=ipv6.serve_forever, args=(.05,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 2)
        self.addCleanup(ipv6.shutdown)

        playwright = self.enterContext(sync_playwright())
        self.context = playwright.chromium.launch_persistent_context(
            self.root / 'profile', executable_path=os.environ['PWB_EXTENSION_CHROMIUM'],
            env=dict(os.environ, HOME=str(self.root)), headless=True, chromium_sandbox=True, args=[
                f'--load-extension={extension}', f'--disable-extensions-except={extension}',
                '--disable-background-networking', '--disable-component-update', '--disable-sync',
                f'--ignore-certificate-errors-spki-list={pin}',
                '--host-resolver-rules=MAP route.test 127.0.0.1, MAP * ~NOTFOUND, '
                'EXCLUDE localhost, EXCLUDE 127.0.0.1, EXCLUDE ::1'])
        self.addCleanup(self.context.close)
        self.context.set_default_timeout(10000)
        service = next(iter(self.context.service_workers), None) or self.context.wait_for_event('serviceworker')
        self.url = service.url.rsplit('/', 1)[0]
        self.options = self.context.new_page()
        self.options.goto(self.url + '/options.html')
        version = self.options.evaluate('chrome.runtime.getManifest().version')
        self.assertEqual(version, '3.5.2')
        print('Chrome', self.context.browser.version, 'ZeroOmega', version, 'SHA-256', SHA256)
        self.options.locator('[role=dialog] .modal-footer .btn-default').click()  # Skip the first-run guide.
        self.options.locator('[ui-sref="io"]').click()

    def backup(self, name):
        path = self.root / name
        with self.options.expect_download() as downloaded:
            self.options.locator('[ng-click="exportOptions()"]').click()
        downloaded.value.save_as(path)
        return path

    def restore(self, path, *, workbench):
        from playwright.sync_api import expect

        self.options.locator('#restore-local-file').set_input_files(path)
        expect(self.options.locator('.nav-profile').filter(has_text='Workbench')).to_have_count(int(workbench))

    def select(self, mode):
        popup = self.context.new_page()
        popup.goto(self.url + '/popup/index.html')
        popup.locator('#js-profile-1').wait_for()
        if mode == 'direct':
            popup.locator('#js-direct').click()
        else:
            popup.get_by_text('Workbench', exact=True).click()
        self.options.wait_for_function(
            'async mode => (await chrome.proxy.settings.get({})).value.mode === mode', arg=mode)
        if not popup.is_closed():
            popup.close()
        settings = self.options.evaluate('chrome.proxy.settings.get({})')
        self.assertEqual(settings['levelOfControl'], 'controlled_by_this_extension')
        return settings['value']

    def visit(self, url, expected):
        page = self.context.new_page()
        try:
            self.assertEqual(page.goto(url).status, 200)
            self.assertEqual(page.locator('body').inner_text(), expected)
        finally:
            page.close()

    def test_merge_and_rollback(self):
        self.round_trip('merge')

    def test_standalone_and_rollback(self):
        self.round_trip('standalone')

    def round_trip(self, mode):
        self.select('direct')
        before = self.backup('before.bak')
        original = json.loads(before.read_bytes())
        self.assertTrue({'+proxy', '+auto switch'} <= original.keys())
        url = f'http://route.test:{self.origin}/pwb-route'
        self.visit(url, f'{self.origin} /pwb-route')
        output = self.root / f'{mode}.bak'
        args = ['--base-backup', before] if mode == 'merge' else []
        subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', 'omega-profile',
                        '--port', str(self.port), '--confirm-local', '--output', output, *args],
                       check=True, timeout=15, capture_output=True)
        self.restore(output, workbench=True)
        saved = json.loads(self.backup('restored.bak').read_bytes())
        profile = saved.pop('+Workbench')
        self.assertEqual(profile, json.loads(output.read_bytes())['+Workbench'])
        if mode == 'merge':
            self.assertEqual(saved, original)
        else:
            self.assertFalse(any(key.startswith('+') for key in saved))

        rules = self.select('fixed_servers')['rules']
        self.assertEqual(rules['singleProxy'], dict(host='127.0.0.1', port=self.port, scheme='http'))
        self.assertCountEqual(rules['bypassList'], ['127.0.0.1', '[::1]', 'localhost'])
        self.visit(url, f'{self.upstream} {url}')
        self.assertEqual(self.http.get(timeout=2), (self.upstream, f'route.test:{self.origin}', url))
        self.visit(f'https://{ECHO_HOST}/ip', 'local TLS')
        self.assertEqual(self.https.get(timeout=2), (self.upstream, None, None, None))
        for host, port in [('127.0.0.1', self.origin), ('localhost', self.origin), ('[::1]', self.ipv6)]:
            self.visit(f'http://{host}:{port}/pwb-local', f'{port} /pwb-local')

        self.restore(before, workbench=False)
        self.options.wait_for_function(
            "async () => (await chrome.proxy.settings.get({})).value.mode !== 'fixed_servers'")
        self.assertEqual(json.loads(self.backup('rollback.bak').read_bytes()), original)
        self.assertEqual(json.loads(before.read_bytes()), original)
        # The active selection is not part of a ZeroOmega snapshot.
        self.select('direct')
        self.visit(url, f'{self.origin} /pwb-route')
        self.assertTrue(self.http.empty() and self.https.empty())
        print(mode, 'HTTP + HTTPS via Workbench port', self.port,
              'loopback direct, original snapshot and direct route restored')

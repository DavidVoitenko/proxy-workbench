"""Loopback Desktop with a disposable signed catalog, inert PE and stubbed Windows tools."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import PureWindowsPath
from subprocess import CompletedProcess, TimeoutExpired
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.desktop import host as desktop
from proxy_workbench.desktop.updates import desktop as desktop_updates, desktop_windows as win
from tests.desktop.updates import test_desktop_updates as common
from tests.delivery.test_sign_update import VERSION, pe
from tests.support.web_support import ServerFixture


CERT = 'AB' * 32
SIGN = 'catalog-verify-windows'
ROUTE = '/api/version-notice'


class WindowsCheck(unittest.TestCase):
    # Reuse the catalog, offline guards and fake GitHub transport without
    # inheriting (and running again) the existing Mac-specific test cases.
    issue = common.SignedUpdates.issue
    result = common.SignedUpdates.result
    fake_release = common.SignedUpdates.fake_release

    def setUp(self):
        common.SignedUpdates.setUp(self)
        self.image = self.package
        self.package = self.other
        self.target.return_value = self.package.name
        self.host = self.home.resolve() / 'proxy-workbench-gui.exe'
        self.host.write_bytes(pe() + b'gui')
        self.enterContext(patch.object(win, 'sys', SimpleNamespace(platform='win32', executable=str(self.host))))
        self.desktop = self.enterContext(patch.object(win, 'desktop', wraps=desktop))
        self.desktop.frozen.return_value = True
        self.system = PureWindowsPath(r'C:\Windows\System32')
        self.tool = PureWindowsPath(r'C:\Program Files (x86)\Windows Kits\10\bin\10.0.1.0\x64\signtool.exe')
        self.tools = self.enterContext(patch.object(win, '_tools', return_value=(self.system, self.tool)))
        self.report = [CERT, CERT, hashlib.sha256(pe()).hexdigest().upper(), 'Proxy Workbench', VERSION]
        self.commands = []
        self.failure = None
        self.run = self.enterContext(patch.object(win, 'run', side_effect=self.probe))
        self.server = self.enterContext(closing(ServerFixture(self.home)))
        self.service = self.server.app.version_notice
        self.service.catalog._clock = lambda: self.now

    def probe(self, argv, **kwargs):
        self.commands.append(argv)
        data = ('\r\n'.join(self.report) + '\r\n').encode() if '-Command' in argv else b''
        return CompletedProcess(argv, int(len(self.commands) == self.failure), data, b'')

    def post(self, payload, expected=200):
        response = self.server.client.post(ROUTE, json=payload)
        self.assertEqual(response.status_code, expected)

    def select(self, *, download=False):
        if download:
            self.fake_release()
        self.post(dict(action='catalog-check'))
        request = common.SignedUpdates.confirmation(self.result(self.service))
        native = dict(request, action=SIGN)
        self.post(native, 400)
        self.post(request if download else dict(action='catalog-preview', version=VERSION, sha256=request['sha256']))
        self.result(self.service, code='downloaded' if download else 'package_verified')
        return native

    def test_explicit_download_then_confirmed_check_only(self):
        native = self.select(download=True)
        for bad in (dict(action='catalog-verify-macos'), dict(artifact='custom.exe'), dict(confirm=1),
                    dict(size=float(len(pe()))), dict(confirm=False), dict(key_id='a'*64), dict(size=1),
                    dict(sha256='a'*64), dict(version='0.1.1'), dict(certificate_sha256=CERT),
                    dict(path=str(self.package)), dict(action='catalog-install')):
            self.post(dict(native, **bad), 400)
        self.run.assert_not_called()
        self.post(native)
        status = self.result(self.service, code='windows_signature_verified')
        self.assertTrue(status['package_verified'] and status['windows_verified'])
        self.assertEqual(status['certificate_sha256'], CERT.lower())
        self.assertNotIn(str(self.home), json.dumps(status))
        self.assertNotIn('windows_verified', (self.home / desktop_updates.STATE_NAME).read_text())
        self.assertEqual(self.commands[:2], [[str(self.tool), 'verify', '/pa', str(file)]
                                             for file in (self.host, self.package.resolve())])
        self.assertEqual(len(self.commands), 3)
        shell, options = self.run.call_args.args[0], self.run.call_args.kwargs
        self.assertEqual(shell[:4], [str(self.system / 'WindowsPowerShell' / 'v1.0' / 'powershell.exe'),
                                     '-NoProfile', '-NonInteractive', '-Command'])
        self.assertIn('Get-AuthenticodeSignature -LiteralPath', shell[-1])
        self.assertIn("SignatureType.ToString() -cne 'Authenticode'", shell[-1])
        self.assertIn('GetVersionInfo', shell[-1])
        self.assertNotIn(str(self.home), shell[-1])
        self.assertEqual(options['env']['PWB_SETUP'], str(self.package.resolve()))
        self.assertEqual(options['env']['PWB_APP'], str(self.host))
        self.assertEqual(options['env']['PWB_PID'], str(os.getpid()))
        self.assertEqual(options['cwd'], str(self.system))
        self.assertEqual(self.package.read_bytes(), pe())
        self.post(dict(action='catalog-check'))
        self.assertNotIn('windows_verified', self.result(self.service))

    def test_source_missing_tools_bad_signatures_and_ambiguous_reports(self):
        native = self.select()

        def refused(code):
            self.commands.clear()
            self.post(native)
            status = self.result(self.service)
            self.assertEqual(status['code'], code)
            self.assertIs(status.get('windows_verified'), False)
            self.assertNotIn('certificate_sha256', status)

        self.desktop.frozen.return_value = False
        refused('windows_signed_app_required')
        self.desktop.frozen.return_value = True
        with patch.object(win.sys, 'executable', str(self.package)):
            refused('windows_signed_app_required')
        with patch.object(win, '_tools', side_effect=OSError('private')):
            refused('windows_tool_unavailable')
        self.run.assert_not_called()
        for self.failure, error in enumerate(('windows_signed_app_required', 'windows_signature_failed',
                                              'windows_signature_failed'), 1):
            refused(error)
            self.assertEqual(len(self.commands), self.failure)
        self.failure = None
        for fields in ([], self.report + ['extra'], ['invalid'] * 2 + self.report[2:],
                       ['AB' * 20] * 2 + self.report[2:], ['00' * 32] + self.report[1:]):
            with patch.object(self, 'report', fields):
                refused('windows_signature_failed')
        for fields in (['Other product', VERSION], ['Proxy Workbench', '0.1.0']):
            with patch.object(self, 'report', self.report[:3] + fields):
                refused('windows_product_mismatch')
        self.run.side_effect = TimeoutExpired('private', 60)
        refused('windows_tool_unavailable')

    def test_other_target_or_cancelled_selection_does_not_verify(self):
        native = self.select()
        self.target.return_value = self.image.name
        self.post(native)
        self.result(self.service, code='changed_during_check')
        self.run.assert_not_called()
        self.target.return_value = self.package.name
        native = self.select()

        def cancel(*args, **kwargs):
            self.service.action(dict(action='catalog-configure', enabled=False))
            return self.probe(*args, **kwargs)

        self.run.side_effect = cancel
        self.post(native)
        with self.service.catalog._condition:
            self.assertTrue(self.service.catalog._condition.wait_for(
                lambda: not self.service.catalog.status()['checking'], timeout=3))
        self.assertEqual(self.service.catalog.status()['code'], 'unchecked')
        self.assertEqual(len(self.commands), 1)
        self.post(native, 400)

    def test_recheck_before_and_during_probes(self):
        native = self.select()
        self.package.write_bytes(pe() + b'changed')
        self.post(native)
        self.result(self.service, code='artifact_mismatch')
        self.run.assert_not_called()
        self.package.write_bytes(pe())
        for path in (self.anchor, self.path, self.package, self.host):
            with self.subTest(path=path.name):
                original = path.read_bytes()
                native = self.select()

                def change(*args, **kwargs):
                    path.write_bytes(b'changed')
                    return self.probe(*args, **kwargs)

                self.run.side_effect = change
                self.commands.clear()
                self.post(native)
                status = self.result(self.service, code='changed_during_check')
                self.assertFalse(status['package_verified'] or status.get('windows_verified'))
                self.assertEqual(len(self.commands), 1)
                path.write_bytes(original)
        self.run.side_effect = self.probe
        native = self.select()
        self.report[2] = '00' * 32
        self.post(native)
        self.result(self.service, code='changed_during_check')

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_help_confirmation(self):
        from playwright.sync_api import expect, sync_playwright
        base = f'http://127.0.0.1:{self.server.server.server_port}/'
        pw = self.enterContext(sync_playwright())
        chrome = self.enterContext(closing(pw.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])))
        context = self.enterContext(closing(chrome.new_context(locale='en-US', service_workers='block')))
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(base) else route.abort())
        page = context.new_page()
        page.goto(base + '#help')
        settings = page.locator('#version-settings')
        settings.get_by_role('button', name='Check catalog').click()
        verify = settings.get_by_role('button', name='Verify Windows signature')
        expect(settings).to_contain_text(self.package.name)
        expect(verify).to_have_count(0)
        settings.get_by_role('button', name='Verify local package').click()
        page.once('dialog', lambda dialog: dialog.dismiss())
        verify.click()
        self.run.assert_not_called()
        prompts = []
        page.once('dialog', lambda dialog: (prompts.append(dialog.message), dialog.accept()))
        verify.click()
        expect(settings).to_contain_text(CERT.lower())
        for value in (VERSION, self.package.name, hashlib.sha256(pe()).hexdigest(), str(len(pe()))):
            self.assertIn(value, prompts[0])
        self.assertEqual(len(self.commands), 3)

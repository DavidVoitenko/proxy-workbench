"""Desktop shutdown and next startup with temporary data, inert OS tools and loopback only."""
from contextlib import closing
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench.desktop import host as desktop
from proxy_workbench.desktop.updates import desktop as updates, desktop_receipt as receipt
from proxy_workbench.desktop.updates import desktop_macos as mac
from tests.desktop.updates import test_installer171 as windows
from tests.desktop import test_macos_install177 as apple
from tests.delivery.test_sign_update import VERSION
from tests.support.web_support import ServerFixture, node_ok, APP_JS


class Installation(unittest.TestCase):
    def prepare(self, platform='win32'):
        self.platform = platform
        case = windows.Installer() if platform == 'win32' else apple.MacHandoff()
        self.addCleanup(lambda: self.assertTrue(case.doCleanups()))
        case.setUp()
        self.case = case
        self.path = case.home / receipt.DIRECTORY / receipt.FILE
        self.finish = case.shutdown()
        self.assertFalse(self.path.exists())
        return case

    def restart(self, current, expected, *, panel=None):
        case = self.case
        # The receipt is self-contained even after a user clears the daily cache.
        cache = case.home / updates.STATE_NAME
        if cache.exists():
            cache.rename(case.home / 'discarded-cache.json')
        layout = desktop.Layout(case.home, case.home, case.home, 'per-user', case.home, '')
        with closing(ServerFixture(case.home)) as server, patch.object(desktop, 'journal'), \
                patch.object(desktop, 'network_fingerprint', return_value=[]), \
                patch.object(desktop, 'sys', platform=self.platform), patch.object(desktop, 'frozen', return_value=True), \
                patch.object(desktop, 'macos_bundle', return_value=case.home / 'Proxy Workbench.app'), \
                patch.object(receipt, 'PRODUCT_VERSION', current), patch.object(mac, 'PRODUCT_VERSION', current):
            catalog = server.app.version_notice.catalog
            self.assertNotIn('installation', catalog.status())
            host = desktop.DesktopHost(layout, platform=self.platform, tray=False)
            host.adopt(server.server)
            with catalog._condition:
                # The check reads every saved row, 265,001 in the largest test. The limit only catches one that never ends.
                self.assertTrue(catalog._condition.wait_for(lambda: not catalog.status()['checking'], timeout=40),
                                'the check of the installation did not end')
            result = server.client.get('/api/version-notice').json()['catalog']
            count = len(case.commands)
            self.assertEqual(result, server.client.get('/api/version-notice').json()['catalog'])
            self.assertEqual(len(case.commands), count)
            self.assertNotIn('install_token', result)
            self.assertFalse(result['package_verified'] or result['publisher_verified'] or result['available'])
            self.assertFalse(hasattr(host, '_finish_update'))
            self.assertEqual((result.get('installation') or {}).get('code'), expected, result)
            self.assertNotIn(str(case.home), json.dumps(result))
            if panel:
                panel(server)
            return result.get('installation')

    def test_windows_approval_and_restart(self):
        case = self.prepare()
        seen = []

        def observe(package):
            seen.append(self.path.read_text())
            self.assertIn(self.path, case.held)
            return True

        case.launch.side_effect = observe
        self.assertEqual(self.finish(), 0, case.prompt.call_args_list)
        raw, = seen
        for secret in (case.password, 'install_token', str(case.home), case.point().name, case.public):
            self.assertNotIn(secret, raw)
        if os.name == 'posix':
            self.assertFalse(self.path.stat().st_mode & 0o077)
        case.package.rename(case.folder / 'unused')
        case.report = [windows.native.CERT]
        previous = receipt.PRODUCT_VERSION
        self.restart(previous, 'previous')
        self.restart('1.0.1', 'version_mismatch')
        result = self.restart(VERSION, 'installed')
        self.assertEqual(result, dict(code='installed', database='ready', previous=previous, expected=VERSION, current=VERSION,
                                      recovery_sha256=desktop.sha256_file(case.point())))
        self.assertEqual(case.commands[-2], [str(case.tool), 'verify', '/pa', str(case.host)])
        self.assertFalse(case.run.call_args.kwargs['env']['PWB_SETUP'])
        case.report = ['CD' * 32]
        self.restart(VERSION, 'publisher_mismatch')
        case.tools.side_effect = OSError('private operating system detail')
        self.restart(VERSION, 'unverified')
        case.launch.assert_called_once_with(case.package)
        self.assertEqual(self.path.read_text(), raw)

    def test_refuse_tampering_without_native_probe(self):
        case = self.prepare()
        self.assertEqual(self.finish(), 0)
        raw = self.path.read_text()
        case.run.reset_mock()
        doc = json.loads(raw)
        doc['pointer']['size'] += 1
        for changed in (json.dumps(doc), '{"previous":"1.0.0",' + raw[1:], '{"path":"private"}'):
            self.path.write_text(changed)
            self.assertEqual(self.restart(VERSION, 'invalid_receipt'), dict(code='invalid_receipt'))
        self.path.write_text(raw)
        case.anchor.write_text('00' * 32)
        self.restart(VERSION, 'invalid_receipt')
        case.run.assert_not_called()
        case.launch.assert_called_once()

    def test_cancel_or_failed_save_never_dispatch(self):
        case = self.prepare()
        case.prompt.return_value = False
        self.assertEqual(self.finish(), 0)
        self.assertFalse(self.path.exists())
        case.launch.assert_not_called()
        self.restart(receipt.PRODUCT_VERSION, None)

    def test_unsafe_receipt_blocks_handoff(self):
        case = self.prepare()
        self.path.parent.mkdir(mode=0o700)
        os.link(case.anchor, self.path)
        self.assertEqual(self.finish(), 1)
        self.assertEqual(case.anchor.read_text().strip(), case.public)
        case.launch.assert_not_called()

    @unittest.skipIf(os.name == 'nt', 'POSIX disk image staging')
    def test_mac_rechecks_live_pid_and_team_without_disk_image(self):
        case = self.prepare('darwin')
        self.assertEqual(self.finish(), 0, case.prompt.call_args_list)
        before = len(case.commands)
        self.restart(VERSION, 'installed')
        self.assertEqual(len(case.commands) - before, 2)
        self.assertEqual(case.commands[-1][-1], str(os.getpid()))
        self.assertIn(f'info[CFBundleVersion] = "{VERSION}"', case.commands[-1][-2])
        case.report = b'TeamIdentifier=ABC123DE46\n'
        self.restart(VERSION, 'publisher_mismatch')
        self.assertEqual(len(case.opened()), 1)
        self.assertEqual(len(case.requests), 1)

    def test_panel_exposes_results_and_recovery_with_catalog_off(self):
        node_ok((APP_JS.parent / 'desktop-updates.js').read_text() + r"""
const assert = require('node:assert/strict');
const uiLabel = key => key;
for (const [code, label] of Object.entries({
  installed:'installSuccess', previous:'installPrevious', publisher_mismatch:'installPublisherMismatch',
  version_mismatch:'installVersionMismatch', invalid_receipt:'installInvalid', unverified:'installUnverified'
})) {
  const node = (tag, text) => ({tag, text, children:[], append(...items){this.children.push(...items)},
    setAttribute(){}, addEventListener(){}});
  const settings = node('div');
  const header = node('div');
  pwbDesktopUpdates({data:{code:'unchecked', installation:{code, database:'ready'}}, settings, header,
    button:text => node('button', text), node, update:() => assert.fail()});
  assert.ok(settings.children.some(n => n.text === 'signedUpdate.' + label));
  assert.ok(JSON.stringify(settings).includes('signedUpdate.installRecoveryHint'));
  assert.equal(header.children.length, code === 'installed' ? 0 : 1);
}
""")

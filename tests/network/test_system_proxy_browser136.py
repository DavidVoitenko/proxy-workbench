"""Opt-in loopback UI tests with temporary recovery records and in-memory OS fields."""
from dataclasses import replace
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.network import system_proxy as sp, system_proxy_runtime as runtime
from proxy_workbench.desktop.updates import version_notice
from tests.proxies.checks import test_personal_browser as browser
from tests.network.test_system_proxy import FakeOperations, HEALTHY, PORT, PREVIOUS


URL = '/api/system-proxy'


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class SystemProxyBrowser(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_SYSTEM_PROXY='1'))
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve() / 'simulated'
        self.ops = FakeOperations(sp.MacOS)
        self.enterContext(patch.object(runtime, 'default_dir', return_value=self.directory))
        self.enterContext(patch.object(runtime, 'native', return_value=(sp.MacOS, self.ops)))
        self.select = self.enterContext(patch.object(runtime, 'select', return_value=SimpleNamespace(
            port=PORT, personal=True, probe=lambda p: HEALTHY)))
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        browser.PersonalBrowser.setUp(self)
        self.panel = self.page.locator('#system-proxy')
        self.banner = self.page.locator('#system-proxy-recovery')
        self.start = self.panel.locator('#system-proxy-start')
        self.stop = self.panel.locator('#system-proxy-stop')
        self.public = self.panel.locator('#system-proxy-public')
        self.requests = []
        self.page.on('request', lambda req: self.requests.append(req.post_data_json) if req.url.endswith(URL) else None)

    def visit_gateway(self):
        from playwright.sync_api import expect
        self.page.locator('.nav[data-tab="gateway"]').click()
        expect(self.panel).to_be_visible()
        expect(self.start).to_be_enabled()

    def test_prepare_cancel_and_confirm_then_stop_only_the_simulated_proxy(self):
        from playwright.sync_api import expect
        self.visit_gateway()
        expect(self.public).not_to_be_checked()
        dialogs = []

        def dismiss(dialog):
            dialogs.append(dialog.message)
            dialog.dismiss()

        self.page.once('dialog', dismiss)
        self.start.click()
        expect(self.start).to_be_enabled()
        self.assertIn(f'127.0.0.1:{PORT}', dialogs[0])
        self.assertEqual(self.ops.writes, [])
        self.assertEqual([r for r in self.requests if r['action'] != 'status'],
                         [dict(action='prepare', allow_public=False)])

        self.page.once('dialog', lambda dialog: dialog.accept())
        self.start.click()
        expect(self.stop).to_be_enabled()
        expect(self.panel).to_contain_text(f'Connected on port {PORT}')
        self.assertEqual(self.ops.writes, [sp.MacOS.target(PORT)])
        submitted, = [r for r in self.requests if r['action'] == 'start']
        self.assertEqual(set(submitted), {'action', 'confirm', 'allow_public', 'review'})
        self.assertIs(submitted['confirm'], True)
        self.assertIs(submitted['allow_public'], False)
        self.assertTrue(submitted['review'])
        self.assertNotIn(submitted['review'], self.panel.inner_html())
        self.stop.click()
        expect(self.start).to_be_enabled()
        self.assertEqual(self.ops.writes, [sp.MacOS.target(PORT), PREVIOUS[sp.MacOS]])
        self.assertEqual([r for r in self.requests if r['action'] == 'stop'], [dict(action='stop')])

    def test_public_pool_needs_explicit_consent_and_the_choice_resets(self):
        from playwright.sync_api import expect
        self.visit_gateway()
        self.select.return_value = SimpleNamespace(port=PORT, personal=False,
                                                   probe=lambda p: replace(HEALTHY, personal=False))
        self.public.check()
        self.page.once('dialog', lambda dialog: dialog.accept())
        self.start.click()
        expect(self.stop).to_be_enabled()
        actions = [r for r in self.requests if r['action'] in ('prepare', 'start')]
        self.assertEqual([r['action'] for r in actions], ['prepare', 'start'])
        self.assertTrue(all(r['allow_public'] is True for r in actions))
        self.stop.click()
        expect(self.start).to_be_enabled()
        expect(self.public).not_to_be_checked()
        self.assertEqual(self.ops.state.fields, PREVIOUS[sp.MacOS])

    def test_recovery_banner_on_another_tab_requires_confirmation_and_follows_language(self):
        from playwright.sync_api import expect
        # Simulate the durable record of an interrupted switch before a fresh page load.
        switch = sp.Switch(self.directory, sp.MacOS, self.ops)
        self.directory.mkdir(mode=0o700, exist_ok=True)
        switch._save(switch._record(self.ops.read(), PORT))
        self.ops.state = replace(self.ops.state, fields=sp.MacOS.target(PORT))
        self.page.reload()
        expect(self.panel).not_to_be_visible()
        expect(self.banner).to_be_visible()
        self.page.wait_for_function("() => state.system_proxy?.state === 'recovery'")
        recover = self.banner.locator('#system-proxy-recover')
        expect(recover).to_be_hidden()
        self.banner.locator('#system-proxy-inspect').click()
        expect(recover).to_be_enabled()
        expect(self.banner).to_contain_text(f'127.0.0.1:{PORT}')
        self.assertNotIn('office.invalid', self.banner.inner_html())
        self.assertEqual(self.ops.writes, [])
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        recover.click()
        self.assertEqual(self.ops.writes, [])
        self.assertTrue(switch.journal.is_file())
        self.page.evaluate("() => setLang('ru')")
        expect(recover).to_have_text('Восстановить прежние настройки')
        self.page.once('dialog', lambda dialog: dialog.accept())
        recover.click()
        expect(self.banner).to_be_hidden()
        self.page.wait_for_function("() => state.system_proxy?.state === 'off'")
        self.assertEqual(self.ops.writes, [PREVIOUS[sp.MacOS]])
        self.assertFalse(switch.journal.exists())
        inspect, submitted = [r for r in self.requests if r['action'] != 'status']
        self.assertEqual(inspect, dict(action='inspect'))
        self.assertEqual(set(submitted), {'action', 'confirm', 'review'})
        self.assertEqual(submitted['action'], 'recover')
        self.assertIs(submitted['confirm'], True)
        self.assertTrue(submitted['review'])

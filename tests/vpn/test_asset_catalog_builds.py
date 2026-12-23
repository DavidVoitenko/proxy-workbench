"""Owner Desktop CPU choices. Only test signatures, inert programs and simulated mirrors."""
from contextlib import closing
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.vpn import distribution as dist
from tests.vpn import test_asset_catalog_cpu as cpu
from tests.delivery.catalog import test_resumeproxy213 as desktop
from tests.support import web_support
from tests.support.offline_guard import offline_network
from tests.delivery.catalog.test_asset_catalog149 import Response


class Builds(desktop.Fixture):
    host = 'linux-amd64'
    post = desktop.DesktopCore.post

    def release(self):
        self.target.return_value = self.host
        self.config = cpu.release(self, 'v1.0.0')
        return self.config

    def reply(self, host, path, deadline, **options):
        if '/mihomo/' not in path:
            return super().reply(host, path, deadline, **options)
        self.assertEqual(host, 'storage.googleapis.com')
        name = path.split('/')[-1]
        self.assertEqual(path, f"/first-bucket/mihomo/{self.config['version']}/" + name)
        self.assertIn(name, [self.row(build)['archive'] for build in ('standard', 'compatible')])
        return Response((self.home / name).read_bytes())

    def row(self, build):
        if build == 'compatible':
            return self.config['compatible'][self.host + '-compatible']
        return self.config['targets'][self.host]

    def choose(self, build=None):
        request = dict(action='core-builds')
        if build:
            request['cpu'] = build
        return self.post(request, 'core_mirrors')

    def confirm(self, action, plan, code):
        return self.post(dict(action='core-' + action, confirm=True, ticket=plan['ticket']), code)

    def metadata(self):
        plan = self.choose()
        self.assertTrue(plan['catalog_required'])
        self.assertNotIn('choices', plan)
        self.http.assert_not_called()
        result = self.confirm('catalog', plan, 'core_mirrors')
        self.assertEqual(self.http.call_count, 3)
        self.http.reset_mock()
        self.assertFalse((self.home / 'signed-core').exists())
        return result


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class DesktopBuilds(Builds, unittest.TestCase):
    start = desktop.DesktopCore.setUp

    def test_signed_build_only_after_catalog_with_separate_permissions(self):
        self.start()
        for bad in (None, '', True, [], 'linux-amd64', 'auto', '../file'):
            self.post(dict(action='core-builds', cpu=bad), 'invalid_request')
        for action in ('core-builds', 'core-cache'):
            self.post(dict(action=action, cpu='compatible'), 'platform_mismatch')
        plan = self.choose()
        self.confirm('download', plan, 'install_plan_mismatch')
        self.confirm('catalog', plan, 'install_plan_mismatch')
        initial = self.metadata()
        self.assertEqual(initial['choices'], ['standard', 'compatible'])
        self.assertEqual(initial['cpu'], 'standard')
        alt = self.choose('compatible')
        self.confirm('download', initial, 'install_plan_mismatch')
        for key in ('cpu', 'target', 'archive', 'mirror', 'confirm_sha256', 'version'):
            self.post(dict(action='core-download', confirm=True, ticket=alt['ticket'], **{key:'standard'}),
                      'invalid_request')
        self.http.assert_not_called()
        ready = self.confirm('download', alt, 'core_planned')
        self.assertEqual(ready['core'], alt['core'])
        self.assertEqual(self.http.call_count, 1)
        self.assertFalse(self.live.exists())
        self.http.reset_mock()
        self.post(dict(action='core-install', confirm=True, ticket=ready['ticket'], cpu='standard'), 'invalid_request')
        cache = self.post(dict(action='core-cache', cpu='compatible'), 'core_planned')
        self.confirm('install', ready, 'install_plan_mismatch')
        done = self.confirm('install', cache, 'core_installed')
        self.confirm('install', cache, 'install_plan_mismatch')
        self.assertEqual(done['current']['cpu'], 'compatible')
        self.assertEqual(self.choose()['cpu'], 'compatible')
        self.assertEqual(dist.resolve(self.home).read_bytes(), b'linux-amd64-compatible v1.0.0')
        self.http.assert_not_called()

    def test_bad_signed_alternative_is_never_offered_or_fetched(self):
        def altered():
            doc = Builds.release(self)
            row = dict(self.row('compatible'), sha256='0' * 64)
            return dict(doc, compatible={self.host + '-compatible': row})

        self.release = altered
        self.start()
        self.assertEqual(self.metadata()['choices'], ['standard'])
        for action in ('core-builds', 'core-cache'):
            self.post(dict(action=action, cpu='compatible'), 'core_pin_mismatch')
        self.http.assert_not_called()
        self.assertFalse(self.live.exists())

    def test_no_fallback_to_another_build_if_selected_target_is_absent(self):
        def absent():
            doc = Builds.release(self)
            other = 'windows-amd64-compatible'
            return dict(doc, compatible={other: doc['compatible'][other]})

        self.release = absent
        self.start()
        dist.install(self.home, archive=self.home / self.row('compatible')['archive'], cpu='compatible')
        report = self.metadata()
        self.assertEqual(report['choices'], ['standard'])
        self.assertIsNone(report['cpu'])
        self.assertIsNone(report['core'])
        self.assertNotIn('ticket', report)
        self.assertEqual(self.choose('standard')['core']['target'], self.host)
        self.assertEqual(dist.status(self.home)['cpu'], 'compatible')
        self.http.assert_not_called()

    def test_same_family_upgrade_keeps_rollback_switch_clears_it(self):
        def upgrade():
            previous = Builds.release(self)
            dist.install(self.home, archive=self.home / self.row('compatible')['archive'], cpu='compatible')
            self.config = cpu.release(self, 'v2.0.0', previous)
            return self.config

        self.release = upgrade
        self.start()
        plan = self.metadata()
        self.assertEqual(plan['cpu'], 'compatible')
        ready = self.confirm('download', plan, 'core_planned')
        current = self.confirm('install', ready, 'core_installed')['current']
        self.assertTrue(current['rollback_available'])
        self.assertEqual(current['previous'], 'v1.0.0')
        ready = self.confirm('download', self.choose('standard'), 'core_planned')
        self.assertTrue(ready['current']['rollback_available'])
        current = self.confirm('install', ready, 'core_installed')['current']
        self.assertIsNone(current['previous'])
        self.assertFalse(current['rollback_available'])
        self.assertEqual(dist.resolve(self.home).read_bytes(), b'linux-amd64 v2.0.0')

    def test_changed_package_and_damaged_current_cannot_switch(self):
        self.start()
        self.metadata()
        dist.install(self.home, archive=self.home / self.row('standard')['archive'])
        plan = self.choose('compatible')
        original = self.manifest.read_bytes()
        self.row('compatible')['archive_sha256'] = '0' * 64
        self.manifest.write_text(json.dumps(self.config))
        self.confirm('download', plan, 'install_plan_mismatch')
        self.manifest.write_bytes(original)
        active = self.live / 'active.json'
        before = active.read_bytes()
        dist.resolve(self.home).rename(self.home / 'retired')
        report = self.choose()
        self.assertEqual(report['choices'], ['standard'])
        self.assertEqual(report['current']['code'], 'binary_mismatch')
        self.post(dict(action='core-builds', cpu='compatible'), 'binary_mismatch')
        self.assertEqual(before, active.read_bytes())
        self.http.assert_not_called()

    def test_guard_rechecks_source_key_revision_selection_and_program(self):
        self.start()
        self.metadata()
        dist.install(self.home, archive=self.home / self.row('standard')['archive'])
        active = self.live / 'active.json'
        binary = dist.resolve(self.home)
        for path in (self.source, self.home / 'asset-publisher.pub', active, binary):
            with self.subTest(path=path.name):
                plan = self.choose('compatible')
                copy = self.home / 'copy'
                copy.write_bytes(path.read_bytes())
                copy.chmod(path.stat().st_mode & 0o777)
                copy.replace(path)
                self.confirm('download', plan, 'install_plan_mismatch')
        self.http.assert_not_called()
        ready = self.confirm('download', self.choose('compatible'), 'core_planned')
        self.http.reset_mock()
        original = dist.install

        def race(data, **options):
            self.assertEqual(options['cpu'], 'compatible')
            self.source.write_bytes(self.source.read_bytes() + b' ')
            return original(data, **options)

        with patch.object(dist, 'install', race):
            self.confirm('install', ready, 'changed_file')
        self.assertFalse((self.live / self.row('compatible')['archive'][:-3]).exists())
        retry = self.post(dict(action='core-cache', cpu='compatible'), 'core_planned')
        before = active.read_bytes()
        verify = dist._binary

        def changed(root, pin):
            result = verify(root, pin)
            if pin.target.endswith('-compatible'):
                (self.home / 'signed-assets/v7/mihomo.json').write_bytes(b'{}')
            return result

        with patch.object(dist, '_binary', changed):
            self.confirm('install', retry, 'changed_file')
        self.assertEqual(active.read_bytes(), before)
        self.assertEqual(dist.resolve(self.home).read_bytes(), b'linux-amd64 v1.0.0')
        self.http.assert_not_called()

    def test_archive_replacement_inside_installer_blocks_activation(self):
        self.start()
        self.metadata()
        ready = self.confirm('download', self.choose('compatible'), 'core_planned')
        archive, = (self.home / 'signed-core').glob('*.archive')
        verify = dist._binary

        def changed(root, pin):
            result = verify(root, pin)
            archive.rename(self.home / 'retired')
            return result

        self.http.reset_mock()
        with patch.object(dist, '_binary', changed):
            self.confirm('install', ready, 'changed_file')
        self.assertFalse((self.live / 'active.json').exists())
        self.http.assert_not_called()

    def test_native_target_of_translated_mac_never_offers_x86_choices(self):
        # Even with signed x86 alternatives the native machine determines the only permitted target.
        native = dist._target

        def arm():
            doc = Builds.release(self)
            row = self.row('standard')
            name = 'mihomo-darwin-arm64-v1.0.0.gz'
            doc['targets']['darwin-arm64'] = dict(row, archive=name)
            self.manifest.write_text(json.dumps(doc))
            return doc

        self.release = arm
        self.start()
        # Restrict the emulation to CPU selection. Darwin path aliases would
        # otherwise turn a Linux temporary directory into /private/tmp/...
        with (patch.object(dist, 'sys', SimpleNamespace(platform='darwin')),
              patch.object(dist.platform, 'machine', return_value='x86_64'),
              patch.object(dist, '_translated_mac', return_value=True) as translated):
            self.target.return_value = native()
        translated.assert_called_once_with()
        self.target.reset_mock()
        plan = self.choose()
        self.target.assert_called()
        self.assertEqual(plan['core']['target'], 'darwin-arm64')
        self.assertNotIn('choices', plan)
        for build in ('standard', 'compatible'):
            self.post(dict(action='core-builds', cpu=build), 'platform_mismatch')
            self.post(dict(action='core-cache', cpu=build), 'platform_mismatch')
        self.http.assert_not_called()


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Desktop browser test')
class Browser(Builds, unittest.TestCase):
    host = 'windows-amd64'

    def test_first_compatible_switch_to_standard_and_back_offline_in_ordinary_desktop(self):
        from playwright.sync_api import expect, sync_playwright

        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        with patch.dict(os.environ, PROXY_WORKBENCH_VPN_PREVIEW='0'):
            self.server = web_support.ServerFixture(self.home)
        self.addCleanup(self.server.close)
        self.assertIsNone(self.server.app.vpn_preview)
        url = f'http://127.0.0.1:{self.server.server.server_port}/'
        runner = self.enterContext(sync_playwright())
        chrome = self.enterContext(closing(runner.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])))
        context = self.enterContext(closing(chrome.new_context(locale='en-US', service_workers='block')))
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(url) else route.abort())
        page = context.new_page()
        page.set_default_timeout(10000)
        failures = []
        page.on('pageerror', lambda error: failures.append(type(error).__name__))
        self.addCleanup(self.assertEqual, failures, [])
        page.goto(url + '#sources')
        self.prepare()
        area = page.locator('#asset-review')
        status = area.get_by_role('status')
        button = lambda name: area.get_by_role('button', name=name, exact=True)
        button('Signed Mihomo core').click()
        plan = button('Review approved mirrors')
        catalog = button('Download signed release to check builds')
        select = area.get_by_role('combobox', name='Mihomo build for this computer')
        download = button('Download or resume and verify')
        install = button('Install verified Mihomo core')
        messages = []

        def confirm(control, accept=True):
            def respond(dialog):
                messages.append(dialog.message)
                dialog.accept() if accept else dialog.dismiss()
            page.once('dialog', respond)
            control.click()

        plan.click()
        expect(catalog).to_be_visible()
        expect(select).to_have_count(0)
        expect(download).to_have_count(0)
        confirm(catalog, False)
        self.http.assert_not_called()
        confirm(catalog)
        expect(select).to_have_value('standard')
        self.assertEqual(self.http.call_count, 3)
        self.http.reset_mock()
        select.select_option('compatible')
        expect(area).to_contain_text(self.row('compatible')['archive'])
        confirm(download, False)
        self.assertIn(self.row('compatible')['archive_sha256'], messages[-1])
        self.assertIn('gcs:first-bucket', messages[-1])
        self.http.assert_not_called()
        confirm(download)
        expect(install).to_be_visible()
        self.assertEqual(self.http.call_count, 1)
        self.http.reset_mock()
        confirm(install, False)
        self.assertFalse(self.live.exists())
        confirm(install)
        expect(status).to_contain_text('windows-amd64-compatible')
        self.assertEqual(dist.resolve(self.home).read_bytes(), b'windows-amd64-compatible v1.0.0')
        plan.click()
        expect(select).to_have_value('compatible')
        select.select_option('standard')
        warning = 'Changing builds clears version rollback'
        expect(area).to_contain_text(warning)
        self.http.assert_not_called()
        confirm(download)
        expect(install).to_be_visible()
        self.assertIn(warning, messages[-1])
        self.assertIn(self.row('standard')['archive'], messages[-1])
        self.assertEqual(self.http.call_count, 1)
        self.http.reset_mock()
        confirm(install)
        self.assertIn(warning, messages[-1])
        expect(status).to_contain_text('installed and selected')
        self.assertEqual(dist.resolve(self.home).read_bytes(), b'windows-amd64 v1.0.0')
        self.assertFalse(dist.status(self.home)['rollback_available'])
        plan.click()
        expect(select).to_have_value('standard')
        select.select_option('compatible')
        expect(area).to_contain_text(warning)
        button('Verify cached core offline').click()
        expect(install).to_be_visible()
        confirm(install)
        expect(status).to_contain_text('windows-amd64-compatible')
        self.assertEqual(dist.resolve(self.home).read_bytes(), b'windows-amd64-compatible v1.0.0')
        self.http.assert_not_called()

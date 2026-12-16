"""One loopback-only update flow with ephemeral publisher keys and inert containers."""
from contextlib import closing
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench import db, desktop, desktop_updates as local, update_preflight as check, version_notice
from tests.offline_guard import offline_network
from tests.test_sign_update import VERSION, dmg, pe, signer
from tests.web_support import ServerFixture


class SignedUpdates(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.enterContext(patch.object(desktop, 'apply_update', side_effect=AssertionError('unexpected install')))
        self.enterContext(patch.object(version_notice, '_latest', side_effect=AssertionError('unexpected network')))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder = self.home / local.DIRECTORY
        self.folder.mkdir()
        self.key = Ed25519PrivateKey.generate()
        self.public = self.key.public_key().public_bytes_raw().hex()
        self.anchor = self.home / local.PUBLIC_KEY
        self.anchor.write_text(self.public + '\n', encoding='ascii')
        self.path = self.folder / local.CATALOG
        self.package = self.folder / f'proxy-workbench-{VERSION}-macos-arm64.dmg'
        self.other = self.folder / f'proxy-workbench-{VERSION}-windows-x64-setup.exe'
        self.package.write_bytes(dmg())
        self.other.write_bytes(pe())
        self.enterContext(patch.object(check, '_target', return_value=self.package.name))
        self.issue()
        self.now = 1800000000

    def issue(self):
        fields = {p.name: signer.describe(p, min_data_schema=1, max_data_schema=db.SCHEMA_VERSION,
                                          target_data_schema=db.SCHEMA_VERSION, public_key=self.public)[0]
                  for p in (self.package, self.other)}
        catalog = dict(format=check.CATALOG, version=VERSION, entries=fields,
                       key_id=fields[self.package.name]['key_id'])
        signed = signer.sign(catalog, self.key.private_bytes_raw().hex(), self.public)
        self.path.write_bytes(signer.encode(signed, self.public, catalog=True))

    def service(self, current='1.0.0'):
        service = local.DesktopUpdates(self.home, clock=lambda: self.now, current_version=current)
        self.addCleanup(service.close)
        service.start()
        return service

    def result(self, service, *, code=None, checked_at=None):
        checked_at = self.now if checked_at is None else checked_at
        with service.catalog._condition:
            self.assertTrue(service.catalog._condition.wait_for(
                lambda: (not service.catalog.status()['checking'] and service.catalog.status()['checked_at'] == checked_at
                         and (code is None or service.catalog.status()['code'] == code)), timeout=3),
                service.catalog.status())
        status = service.status()
        self.assertFalse(status['enabled'] or status['available'])
        return status['catalog']

    def test_api_checks_catalog_then_local_bytes_only_on_request(self):
        server = self.enterContext(closing(ServerFixture(self.home)))
        service = server.app.version_notice
        service.catalog._clock = lambda: self.now
        path = '/api/version-notice'
        self.assertFalse(server.client.get(path).json()['catalog']['enabled'])
        for payload in ({'action': 'catalog-check', 'url': 'https://test.invalid/'},
                        {'action': 'catalog-configure', 'enabled': 1},
                        {'action': 'catalog-preview', 'path': str(self.package)}):
            self.assertEqual(server.client.post(path, json=payload).status_code, 400)
        with patch.object(check, '_artifact_digest', side_effect=AssertionError('premature file read')):
            self.assertEqual(server.client.post(path, json={'action': 'catalog-check'}).status_code, 200)
            result = self.result(service)
        self.assertTrue(result['available'] and result['publisher_verified'])
        self.assertFalse(result['enabled'] or result['package_verified'])
        self.assertEqual(result['version'], VERSION)
        preview = dict(action='catalog-preview', version=VERSION, sha256=result['sha256'])
        self.assertEqual(server.client.post(path, json=dict(preview, sha256='0'*64)).status_code, 400)
        self.assertEqual(server.client.post(path, json=preview).status_code, 200)
        result = self.result(service)
        self.assertTrue(result['package_verified'])
        self.assertEqual(result['artifact'], self.package.name)
        self.assertNotIn(str(self.home), json.dumps(result))
        self.assertNotIn(self.public, json.dumps(result))
        self.package.write_bytes(b'X' + dmg()[1:])
        self.assertEqual(server.client.post(path, json=preview).status_code, 200)
        result = self.result(service)
        self.assertEqual(result['code'], 'artifact_mismatch')
        self.assertFalse(result['available'] or result['package_verified'])

    def test_daily_check_including_failed_attempt_and_cache_reauthentication(self):
        with patch.object(check, '_read_pointer', wraps=check._read_pointer) as read:
            service = self.service()
            self.assertIsNone(service.catalog._worker)
            service.action(dict(action='catalog-configure', enabled=True))
            self.result(service, code='available')
            service.close()
            cache = self.home / local.STATE_NAME
            state = json.loads(cache.read_text())
            state['catalog']['entries'][self.other.name]['size'] += 1
            cache.write_text(json.dumps(state))
            previous = self.now
            self.now += version_notice.DAY - 1
            service = self.service()
            result = self.result(service, code='invalid_publisher_signature', checked_at=previous)
            self.assertFalse(result['available'])
            self.assertEqual(service.catalog._remaining(), 1)
            self.path.write_text('{}')
            self.now += 1
            service.start()
            self.assertFalse(self.result(service, code='invalid_catalog')['available'])
            service.close()
            service = self.service()
            self.assertEqual(service.catalog._remaining(), version_notice.DAY)
            self.assertEqual(sum(call.args[0] == self.path for call in read.call_args_list), 2)

    def test_refuse_wrong_anchor_duplicate_keys_and_changed_signed_release(self):
        original = self.path.read_text()
        service = self.service()

        def run():
            service.action(dict(action='catalog-check'))
            return self.result(service)

        self.anchor.write_text('00' * 32)
        self.assertEqual(run()['code'], 'publisher_key_mismatch')
        self.anchor.write_text(self.public)
        self.path.write_text('{"entries":{},' + original[1:])
        self.assertEqual(run()['code'], 'duplicate_manifest_key')
        self.path.write_text(original)
        digest = run()['sha256']
        self.other.write_bytes(pe() + b'new')
        self.issue()
        service.action(dict(action='catalog-preview', version=VERSION, sha256=digest))
        self.assertEqual(self.result(service)['code'], 'changed_during_check')
        service.close()
        service = self.service(VERSION)
        self.assertEqual(run()['code'], 'current')
        self.assertFalse(service.catalog.status()['available'])

    def test_linked_inputs_and_missing_preconfiguration_are_refused(self):
        service = self.service()

        def run():
            service.action(dict(action='catalog-check'))
            return self.result(service)['code']

        saved = self.anchor.rename(self.home / 'separate.pub')
        self.assertEqual(run(), 'trusted_public_key_required')
        try:
            self.anchor.symlink_to(saved)
        except OSError:
            self.skipTest('symbolic links unavailable')
        self.assertEqual(run(), 'trusted_public_key_required')
        self.anchor.unlink()
        saved.rename(self.anchor)
        moved = self.folder.rename(self.home / 'other')
        self.folder.symlink_to(moved, target_is_directory=True)
        self.assertEqual(run(), 'local_release_directory_required')

    def test_disable_and_shutdown_ignore_inflight_attempt(self):
        service = self.service()
        entered, finish = threading.Event(), threading.Event()
        real = local._inspect

        def slow(*args, **kwargs):
            entered.set()
            finish.wait(3)
            return real(*args, **kwargs)

        with patch.object(local, '_inspect', side_effect=slow) as inspect:
            service.action(dict(action='catalog-configure', enabled=True))
            self.assertTrue(entered.wait(2))
            self.assertTrue(service.action(dict(action='catalog-check'))['catalog']['checking'])
            service.action(dict(action='catalog-configure', enabled=False))
            finish.set()
            service.close()
            self.assertEqual(inspect.call_count, 1)
        self.assertFalse(service.status()['catalog']['available'])
        self.assertIsNone(self.service().catalog._worker)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_help_panel_in_isolated_chrome(self):
        from playwright.sync_api import expect, sync_playwright
        server = self.enterContext(closing(ServerFixture(self.home)))
        base = f'http://127.0.0.1:{server.server.server_port}/'
        pw = self.enterContext(sync_playwright())
        chrome = self.enterContext(closing(pw.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])))
        context = self.enterContext(closing(chrome.new_context(locale='en-US', service_workers='block')))
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(base) else route.abort())
        page = context.new_page()
        downloads = []
        page.on('download', downloads.append)
        page.goto(base + '#help')
        settings = page.locator('#version-settings')
        consent = settings.get_by_role('checkbox', name='Check the local catalog daily')
        expect(consent).not_to_be_checked()
        consent.check()
        notice = page.locator('#version-notice').get_by_role('button')
        expect(notice).to_contain_text(VERSION)
        notice.click()
        expect(settings).to_contain_text(self.package.name)
        preview = settings.get_by_role('button', name='Verify local package')
        preview.click()
        expect(settings).to_contain_text('Package size, SHA-256 and header matched')
        self.package.write_bytes(b'damaged')
        preview.click()
        expect(settings).to_contain_text('artifact_mismatch')
        expect(notice).to_have_count(0)
        consent.uncheck()
        expect(consent).not_to_be_checked()
        self.assertFalse(downloads)

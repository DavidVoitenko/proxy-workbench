"""One loopback-only update flow with ephemeral publisher keys and inert containers."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
from subprocess import CompletedProcess, TimeoutExpired
import tempfile
import threading
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.base.storage import db
from proxy_workbench.desktop import host as desktop
from proxy_workbench.desktop.updates import desktop as local, version_notice
from proxy_workbench.delivery import update_preflight as check
from proxy_workbench.desktop.updates import desktop_macos as mac
from proxy_workbench.delivery import release_provenance as origin
from proxy_workbench.vpn import distribution as https
from tests.support.offline_guard import offline_network
from tests.delivery.test_sign_update import VERSION, dmg, pe, signer
from tests.vpn.test_vpn_distribution import CDN, Response
from tests.support.web_support import ServerFixture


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
        self.target = self.enterContext(patch.object(check, '_target', return_value=self.package.name))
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

    def fake_release(self):
        tag = 'v' + VERSION
        self.commit = 'f' * 40
        self.assets = {name: b'other' for name in origin.asset_names(tag)}
        self.assets[self.package.name] = self.package.read_bytes()
        self.package.unlink()

        def sha(data):
            return hashlib.sha256(data).hexdigest()

        self.assets[origin.INDEX] = origin.checksum_bytes({k: sha(v) for k, v in self.assets.items()})
        self.release = dict(tag_name=tag, draft=False, prerelease=False, published_at='2026-01-01T00:00:00Z',
                            assets=[dict(name=k, state='uploaded', digest='sha256:' + sha(v),
                                         uploader=dict(login='github-actions[bot]')) for k, v in self.assets.items()])
        self.attested = []

        def github(*args, **kwargs):
            if args[0] == 'api':
                if args[-1] == f'repos/{origin.REPOSITORY}/releases/tags/{tag}':
                    return json.dumps(self.release).encode()
                self.assertEqual(args[-1], f'repos/{origin.REPOSITORY}/git/ref/tags/{tag}')
                return json.dumps(dict(ref='refs/tags/' + tag, object=dict(type='commit', sha=self.commit))).encode()
            self.assertEqual(args[:2], ('attestation', 'verify'))
            self.assertEqual(args[3:], ('--repo', origin.REPOSITORY, '--signer-workflow', origin.WORKFLOW,
                                        '--source-digest', self.commit))
            self.attested.append(Path(args[2]).name)
            return b''

        def request(host, resource, deadline):
            if host == 'release-assets.githubusercontent.com':
                self.assertEqual('https://' + host + resource, CDN)
                return Response(self.assets[self.package.name])
            self.assertEqual(host, 'github.com')
            prefix = f'/{origin.REPOSITORY}/releases/download/{tag}/'
            if resource == prefix + origin.INDEX:
                return Response(self.assets[origin.INDEX])
            self.assertEqual(resource, prefix + self.package.name)
            return Response(status=302, Location=CDN)

        self.gh = self.enterContext(patch.object(origin, 'gh', side_effect=github))
        self.https = self.enterContext(patch.object(https, '_response', side_effect=request))

    @staticmethod
    def confirmation(result):
        fields = ('version', 'artifact', 'size', 'key_id', 'sha256')
        return dict(action='catalog-download', confirm=True, **{key: result[key] for key in fields})

    def test_api_download_requires_exact_confirmation_and_never_blocks_or_replaces(self):
        self.fake_release()
        server = self.enterContext(closing(ServerFixture(self.home)))
        service = server.app.version_notice
        service.catalog._clock = lambda: self.now
        path = '/api/version-notice'

        def post(payload):
            return server.client.post(path, json=payload)

        self.assertEqual(post(dict(action='catalog-check')).status_code, 200)
        request = self.confirmation(self.result(service))
        for bad in (dict(url=CDN), dict(confirm=1), dict(confirm=False), dict(size=1), dict(size=float(len(dmg()))),
                    dict(version='0.1.0'), dict(artifact=self.other.name), dict(sha256='a'*64), dict(key_id='a'*64)):
            self.assertEqual(post(dict(request, **bad)).status_code, 400)
        self.gh.assert_not_called()
        self.https.assert_not_called()
        entered, finish = threading.Event(), threading.Event()
        real = self.https.side_effect

        def slow(*args):
            entered.set()
            finish.wait(3)
            return real(*args)

        self.https.side_effect = slow
        try:
            self.assertTrue(post(request).json()['catalog']['downloading'])
            self.assertTrue(entered.wait(2))
            self.assertTrue(server.client.get(path).json()['catalog']['checking'])
            self.assertEqual(post(request).status_code, 400)
            self.assertFalse(self.package.exists())
        finally:
            finish.set()
        result = self.result(service)
        self.assertEqual(result['code'], 'downloaded')
        self.assertTrue(result['package_verified'])
        self.assertEqual(self.attested, [origin.INDEX, self.package.name])
        self.assertEqual(self.package.read_bytes(), dmg())
        self.assertNotIn('PRIVATE', json.dumps(result))
        self.assertNotIn(str(self.home), json.dumps(result))
        self.package.write_bytes(b'owner')
        self.gh.reset_mock()
        self.assertEqual(post(request).status_code, 200)
        self.assertEqual(self.result(service)['code'], 'output_exists')
        self.gh.assert_not_called()
        self.assertEqual(self.package.read_bytes(), b'owner')
        self.assertCountEqual(self.folder.iterdir(), [self.path, self.package, self.other])

    def test_matching_windows_installer_and_linked_destination(self):
        self.target.return_value = self.other.name
        self.package = self.other
        self.fake_release()
        service = self.service()
        service.action(dict(action='catalog-check'))
        request = self.confirmation(self.result(service))
        try:
            self.package.symlink_to(self.home / 'missing')
        except OSError:
            pass  # Some Windows installations do not allow symlink creation.
        else:
            service.action(request)
            self.assertEqual(self.result(service)['code'], 'output_exists')
            self.gh.assert_not_called()
            self.assertTrue(self.package.is_symlink())
            self.package.unlink()
        service.action(request)
        self.assertEqual(self.result(service)['code'], 'downloaded')
        self.assertEqual(self.package.read_bytes(), pe())

    def test_refuse_unpublished_unattested_corrupt_or_interrupted_download(self):
        self.fake_release()
        service = self.service()
        service.action(dict(action='catalog-check'))
        request = self.confirmation(self.result(service))

        def refused(code):
            service.action(request)
            result = self.result(service)
            self.assertEqual(result['code'], code)
            self.assertFalse(result['package_verified'])
            self.assertCountEqual(self.folder.iterdir(), [self.path, self.other])

        for changes in (dict(draft=True), dict(prerelease=True), dict(published_at=None)):
            with patch.dict(self.release, changes):
                refused('incomplete' if changes.get('draft') else 'unpublished_release')
        with patch.dict(self.release['assets'][0], uploader=dict(login='other')):
            refused('uploader')
        self.https.assert_not_called()
        for bad in (dmg()[:-1], dmg() + b'x', b'x' + dmg()[1:]):
            with patch.dict(self.assets, {self.package.name: bad}):
                refused('artifact_mismatch')
        with patch.dict(self.assets, {origin.INDEX: b'x' * len(self.assets[origin.INDEX])}):
            refused('mismatch')
        with patch.object(origin, 'verify_files', side_effect=origin.VerificationError('attestation')):
            refused('attestation')
        for location in ('https://test.invalid/', CDN.replace('https:', 'http:'), CDN.replace('42', '..')):
            self.https.side_effect = [Response(status=302, Location=location)]
            refused('download_refused')
        self.https.side_effect = [Response(status=302, Location=CDN), Response(status=302, Location=CDN)]
        refused('download_refused')
        self.https.side_effect = [Response(self.assets[origin.INDEX]), TimeoutError()]
        refused('download_failed')

    def test_no_publication_after_key_change_cancellation_or_competing_writer(self):
        self.fake_release()
        service = self.service()
        service.action(dict(action='catalog-check'))
        request = self.confirmation(self.result(service))
        verified = origin.verify_files

        def transfer(change):
            def race(*args):
                verified(*args)
                change()

            with patch.object(origin, 'verify_files', side_effect=race):
                service.action(request)
                with service.catalog._condition:
                    self.assertTrue(service.catalog._condition.wait_for(
                        lambda: not service.catalog.status()['checking'], timeout=3))
            return service.catalog.status()['code']

        self.assertEqual(transfer(lambda: self.package.write_bytes(b'other')), 'output_exists')
        self.assertEqual(self.package.read_bytes(), b'other')
        self.package.unlink()
        self.assertEqual(transfer(lambda: service.action(dict(action='catalog-configure', enabled=False))), 'unchecked')
        service.action(dict(action='catalog-check'))
        self.result(service)
        self.assertEqual(transfer(lambda: self.anchor.write_text('00' * 32)), 'changed_during_check')
        self.assertCountEqual(self.folder.iterdir(), [self.path, self.other])

    def mac_probes(self):
        self.enterContext(patch.object(mac, 'sys', platform='darwin'))
        self.host = self.enterContext(patch.object(mac, 'desktop', wraps=desktop))
        self.host.frozen.return_value = True
        self.host.macos_bundle.return_value = self.home / 'Proxy Workbench.app'
        self.report = b'TeamIdentifier=ABC123DE45\n'
        self.policy = b'source=Notarized Developer ID\n'
        self.failing = None
        self.commands = []

        def probe(argv, **kwargs):
            self.commands.append(argv)
            report = self.report if '--display' in argv else self.policy if '--assess' in argv else b''
            return CompletedProcess(argv, int(len(self.commands) == self.failing), b'', report)

        self.run = self.enterContext(patch.object(mac, 'run', side_effect=probe))

    def test_api_macos_requires_exact_consent_and_stops_before_install(self):
        server = self.enterContext(closing(ServerFixture(self.home)))
        service = server.app.version_notice
        service.catalog._clock = lambda: self.now
        self.mac_probes()
        self.fake_release()

        def post(payload):
            return server.client.post('/api/version-notice', json=payload).status_code

        self.assertEqual(post(dict(action='catalog-check')), 200)
        request = self.confirmation(self.result(service))
        native = dict(request, action='catalog-verify-macos')
        self.assertEqual(post(native), 400)
        self.assertEqual(post(request), 200)
        self.assertEqual(self.result(service)['code'], 'downloaded')
        for bad in (dict(path=str(self.package)), dict(confirm=False), dict(confirm=1), dict(action='catalog-install'),
                    dict(team='ABC123DE45'), dict(artifact=self.other.name), dict(sha256='a'*64), dict(size=1),
                    dict(version='0.1.0'), dict(key_id='a'*64)):
            self.assertEqual(post(dict(native, **bad)), 400)
        self.run.assert_not_called()
        self.assertEqual(post(native), 200)
        result = self.result(service)
        self.assertEqual(result['code'], 'macos_installer_required')
        self.assertTrue(result['package_verified'] and result['macos_verified'])
        self.assertEqual(result['developer_team'], 'ABC123DE45')
        self.assertNotIn(str(self.home), json.dumps(result))
        self.assertNotIn('macos_verified', (self.home / local.STATE_NAME).read_text())
        self.assertEqual([cmd[0] for cmd in self.commands],
                         ['/usr/bin/codesign'] * 3 + ['/usr/bin/xcrun', '/usr/sbin/spctl'])
        _, host, dmg_check, ticket, policy = self.commands
        self.assertEqual(host[-1], str(os.getpid()))
        self.assertIn('identifier "org.proxyworkbench.app"', host[-2])
        self.assertIn(f'info[CFBundleVersion] = "{mac.PRODUCT_VERSION}"', host[-2])
        self.assertIn(f'identifier "{self.package.name}"', dmg_check[-2])
        for cmd in (host, dmg_check):
            self.assertIn('--strict', cmd)
            self.assertIn('--verify', cmd)
            self.assertIn('anchor apple generic', cmd[-2])
            self.assertIn('certificate leaf[field.1.2.840.113635.100.6.1.13] exists', cmd[-2])
            self.assertIn('certificate leaf[subject.OU] = "ABC123DE45"', cmd[-2])
        self.assertEqual(ticket[1:3], ['stapler', 'validate'])
        self.assertIn('context:primary-signature', policy)
        self.assertIn('--assess', policy)
        for cmd in (dmg_check, ticket, policy):
            self.assertEqual(Path(cmd[-1]), self.package.resolve())   # /var is a link to /private/var on a Mac.
        self.package.write_bytes(b'changed')
        self.run.reset_mock()
        self.assertEqual(post(native), 200)
        result = self.result(service)
        self.assertEqual(result['code'], 'artifact_mismatch')
        self.assertFalse(result['package_verified'] or result.get('macos_verified'))
        self.run.assert_not_called()

    def mac_request(self):
        service = self.service()
        self.mac_probes()
        service.action(dict(action='catalog-check'))
        request = dict(self.confirmation(self.result(service)), action='catalog-verify-macos')
        service.action(dict(action='catalog-preview', version=VERSION, sha256=request['sha256']))
        self.result(service, code='package_verified')
        return service, request

    def test_macos_rejects_source_adhoc_wrong_team_missing_ticket_and_policy_override(self):
        service, request = self.mac_request()

        def refused(code, count):
            self.commands.clear()
            service.action(request)
            result = self.result(service)
            self.assertEqual(result['code'], code)
            self.assertIs(result.get('macos_verified'), False)
            self.assertNotIn('developer_team', result)
            self.assertEqual(len(self.commands), count)

        self.host.frozen.return_value = False
        refused('macos_signed_app_required', 0)
        self.host.frozen.return_value = True
        for report in (b'Signature=adhoc\nTeamIdentifier=not set', self.report * 2, b'TeamIdentifier=AAAAAAAAA"'):
            with patch.object(self, 'report', report):
                refused('macos_signed_app_required', 1)
        for self.failing, code in enumerate(('macos_signed_app_required', 'macos_signed_app_required',
                                          'macos_signature_failed', 'macos_ticket_failed', 'macos_policy_failed'), 1):
            refused(code, self.failing)
        self.failing = None
        for policy in (b'', b'source=Developer ID', b'source=User Override', self.policy + b'source=Other'):
            self.policy = policy
            refused('macos_policy_failed', 5)
        self.run.side_effect = TimeoutExpired('private', 60)
        refused('macos_tool_unavailable', 0)

    def test_macos_rechecks_catalog_key_and_package_between_probes(self):
        for target in (self.anchor, self.package, self.path):
            with self.subTest(target=target.name):
                original = target.read_bytes()
                service, request = self.mac_request()
                probe = self.run.side_effect

                def change(*args, **kwargs):
                    result = probe(*args, **kwargs)
                    if len(self.commands) == 3:
                        target.write_bytes(b'changed')
                    return result

                self.run.side_effect = change
                service.action(request)
                result = self.result(service)
                self.assertEqual(result['code'], 'changed_during_check')
                self.assertFalse(result['package_verified'] or result.get('macos_verified'))
                self.assertEqual(len(self.commands), 3)
                target.write_bytes(original)
                service.close()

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
        page.on('download', lambda item: downloads.append(item))
        page.goto(base + '#help')
        settings = page.locator('#version-settings')
        consent = settings.get_by_role('checkbox', name='Check the local catalog daily')
        expect(consent).not_to_be_checked()
        consent.check()
        notice = page.locator('#version-notice').get_by_role('button')
        expect(notice).to_contain_text(VERSION)
        notice.click()
        expect(settings).to_contain_text(self.package.name)
        self.fake_release()
        download = settings.get_by_role('button', name='Download and verify')
        page.once('dialog', lambda dialog: dialog.dismiss())
        download.click()
        self.gh.assert_not_called()
        prompts = []
        page.once('dialog', lambda dialog: (prompts.append(dialog.message), dialog.accept()))
        download.click()
        expect(settings).to_contain_text('Installer saved in updates/', timeout=10000)
        self.assertIn(VERSION, prompts[0])
        self.assertIn(str(len(dmg())), prompts[0])
        self.assertEqual(self.package.read_bytes(), dmg())
        self.mac_probes()
        mac_button = settings.get_by_role('button', name='Verify macOS signature')
        page.once('dialog', lambda dialog: dialog.dismiss())
        mac_button.click()
        self.run.assert_not_called()
        page.once('dialog', lambda dialog: (prompts.append(dialog.message), dialog.accept()))
        mac_button.click()
        expect(settings).to_contain_text('The app inside has not been checked.')
        expect(settings).to_contain_text('verify the published release in the installed app')
        expect(settings.get_by_role('button', name='Back up and open DMG')).to_have_count(0)
        expect(settings).to_contain_text('ABC123DE45')
        self.assertIn(self.package.name, prompts[-1])
        self.assertIn(hashlib.sha256(dmg()).hexdigest(), prompts[-1])
        self.assertEqual(self.run.call_count, 5)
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

"""Authenticated local Desktop route with synthetic releases and inert macOS adapters."""
from contextlib import closing, contextmanager
import ctypes
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.desktop import host as desktop
from proxy_workbench.desktop.updates import desktop as desktop_updates, desktop_install as install
from proxy_workbench.desktop.updates import desktop_macos as mac
from proxy_workbench.delivery import update_preflight_recovery as recovery
from tests.desktop.updates import test_catalog175 as daily, test_desktop_updates as common
from tests.delivery.test_sign_update import VERSION
from tests.support.web_support import ServerFixture


@unittest.skipIf(os.name == 'nt', 'POSIX disk image staging')
class MacHandoff(unittest.TestCase):
    issue = common.SignedUpdates.issue
    result = common.SignedUpdates.result
    metadata = daily.DailyCatalog.metadata
    asset = daily.DailyCatalog.asset
    password = 'example recovery phrase'

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        with patch.object(tempfile, 'tempdir', str(self.root)):
            daily.DailyCatalog.setUp(self)
        self.package.write_bytes(self.assets[self.package.name])
        common.SignedUpdates.mac_probes(self)
        self.enterContext(patch.object(mac, '_TEMP', self.root))
        self.prompt = self.enterContext(patch.object(mac, 'dialog', return_value=True))
        self.protected = False

        @contextmanager
        def protect(folder, image):
            self.protected = True
            try:
                yield
            finally:
                self.protected = False

        self.seal = self.enterContext(patch.object(mac, '_protect', side_effect=protect))
        self.server = self.enterContext(closing(ServerFixture(self.home)))
        self.service = self.server.app.version_notice
        self.service.catalog._clock = lambda: self.now
        self.service.catalog._transport = httpx.MockTransport(self.metadata)
        layout = desktop.Layout(self.home, self.home, self.home, 'per-user', self.home, '')
        with patch.object(desktop, 'network_fingerprint', return_value=[]), patch.object(desktop, 'journal'), \
                patch.object(desktop, 'frozen', return_value=True), patch.object(desktop, 'sys', platform='darwin'), \
                patch.object(desktop, 'macos_bundle', return_value=self.host.macos_bundle.return_value):
            self.machine = desktop.DesktopHost(layout, platform='darwin', tray=False)
            self.machine.adopt(self.server.server)
        self.machine.quit = Mock(return_value=True)
        self.assertIs(self.service.catalog._host, self.machine)

    def post(self, payload, expected=200):
        self.assertEqual(self.server.client.post(daily.ROUTE, json=payload).status_code, expected)

    def select(self, remote=True):
        if remote:
            self.post(daily.ENABLE)
        else:
            self.path.write_bytes(self.raw)
            self.post(dict(action='catalog-check'))
        request = common.SignedUpdates.confirmation(self.result(self.service, code='available'))
        self.post(dict(action='catalog-preview', version=VERSION, sha256=request['sha256']))
        self.result(self.service, code='package_verified')
        self.post(dict(request, action='catalog-verify-macos'))
        state = self.result(self.service)
        self.assertTrue(state['macos_verified'])
        if not remote:
            self.assertNotIn('install_token', state)
            return
        self.assertEqual(state['code'], 'macos_image_ready')
        return dict(request, action='catalog-open-macos', developer_team=state['developer_team'],
                    install_token=state['install_token'], passphrase=self.password)

    def shutdown(self):
        request = self.select()
        self.post(request)
        self.machine.quit.assert_called_once_with(reason='update')
        self.assertTrue(self.service.status()['catalog']['closing_mac'])
        self.post(request, 400)
        for value in (self.password, request['install_token']):
            self.assertNotIn(value, json.dumps(self.service.status()))
            self.assertNotIn(value, self.cache.read_text())
        self.server.close()
        self.server.close = lambda: None
        db.migrate(self.home / db.DB_FILENAME)
        (self.home / 'gui-settings.json').write_text('{"language":"en"}')
        (self.home / desktop.INSTANCE_LOCK_NAME).touch()
        self.assertFalse(self.opened())
        return self.machine._finish_update

    def opened(self):
        return [cmd for cmd in self.commands if cmd[0] == '/usr/bin/open']

    def point(self):
        point, = self.root.glob('pre-update-*.pwr')
        return point

    def test_published_release_and_one_confirmed_private_copy(self):
        finish = self.shutdown()
        probe = self.run.side_effect
        seen = []

        def observe(argv, **kwargs):
            if argv[0] == '/usr/bin/open':
                image = Path(argv[-1])
                seen.append((image, image.read_bytes(), self.protected, kwargs))
            return probe(argv, **kwargs)

        self.run.side_effect = observe
        self.assertEqual(finish(), 0, self.prompt.call_args_list)
        self.assertEqual(finish(), 1)
        image, contents, protected, options = seen[0]
        self.assertEqual(self.opened(), [['/usr/bin/open', '-n', '-W', '-a',
                                         '/System/Library/CoreServices/DiskImageMounter.app', str(image)]])
        self.assertEqual(self.commands[-2][-1], str(image))
        self.assertEqual(self.commands[-3][-1], str(image))
        self.assertEqual(self.commands[-4][-1], str(image))
        self.assertNotEqual(image, self.package)
        self.assertEqual(image.name, self.package.name)
        self.assertEqual(contents, self.package.read_bytes())
        self.assertTrue(protected)
        self.assertFalse(image.exists() or self.protected or options.get('shell'))
        self.assertEqual(len(self.requests), 1)
        self.prompt.assert_called_once()
        text = self.prompt.call_args.args[0]
        self.assertTrue(self.prompt.call_args.kwargs['confirm'])
        for value in (VERSION, self.package.name, 'ABC123DE45', desktop.sha256_file(self.package),
                      str(self.point()), desktop.sha256_file(self.point())):
            self.assertIn(value, text)
        self.assertNotIn(self.password, text)
        files, schema, version = recovery._open(self.point().read_bytes(), self.password, self.public)
        self.assertEqual((schema, version), (db.SCHEMA_VERSION, VERSION))
        self.assertEqual(files['gui-settings.json'], b'{"language":"en"}')

    def test_local_and_restarted_catalog_cannot_grant_handoff(self):
        self.select(remote=False)
        request = self.select()
        self.service.close()
        restarted = desktop_updates.DesktopUpdates(self.home, clock=lambda: self.now)
        self.addCleanup(restarted.close)
        restarted.catalog.bind_installer(self.machine)
        restarted.start()
        self.result(restarted, code='available')
        restarted.action(dict(action='catalog-preview', version=VERSION, sha256=request['sha256']))
        restarted.action(dict(common.SignedUpdates.confirmation(self.result(restarted, code='package_verified')),
                              action='catalog-verify-macos'))
        self.assertNotIn('install_token', self.result(restarted, code='macos_installer_required'))
        with self.assertRaises(ValueError):
            restarted.action(request)
        self.machine.quit.assert_not_called()

    def test_exact_consent_and_expiry(self):
        request = self.select()
        for delta in (dict(confirm=1), dict(action='catalog-install-windows'), dict(version='0.1.0'),
                      dict(path='/tmp/foo'), dict(install_token=''), dict(developer_team='ABC123DE46'),
                      dict(size=float(request['size'])), dict(sha256='0'*64), dict(passphrase='')):
            self.post(dict(request, **delta), 400)
        self.now += 86400
        self.post(request, 400)
        self.machine.quit.assert_not_called()

    def test_native_cancel_keeps_verified_point(self):
        self.prompt.return_value = False
        self.assertEqual(self.shutdown()(), 0)
        self.assertTrue(self.point().is_file())
        self.seal.assert_not_called()
        self.assertFalse(self.opened())

    def test_rehearsal_failure_blocks_prompt(self):
        finish = self.shutdown()
        with patch.object(install.rehearsal, 'rehearse_open', return_value={'ready': False}):
            self.assertEqual(finish(), 1)
        self.assertIn('rehearsal_open_failed', self.prompt.call_args.args[0])
        self.assertFalse(self.opened())

    def test_busy_database(self):
        finish = self.shutdown()
        (self.home / (db.DB_FILENAME + '-wal')).touch()
        self.assertEqual(finish(), 1)
        self.assertFalse(self.opened())

    def test_another_desktop_blocks_open(self):
        finish = self.shutdown()
        (self.home / desktop.INSTANCE_LOCK_NAME).write_bytes(b'busy')
        self.assertEqual(finish(), 1)
        self.assertIn('instance_running', self.prompt.call_args.args[0])
        self.assertFalse(self.opened())

    def test_changed_dmg_during_prompt(self):
        finish = self.shutdown()

        def swap(text, *, confirm=False):
            if confirm:
                self.package.rename(self.folder / 'old')
                self.package.write_bytes(self.assets[self.package.name])
            return True

        self.prompt.side_effect = swap
        self.assertEqual(finish(), 1)
        self.assertFalse(self.opened())

    def test_modified_recovery_during_prompt(self):
        finish = self.shutdown()

        def damage(text, *, confirm=False):
            if confirm:
                self.point().write_bytes(b'damaged')
            return True

        self.prompt.side_effect = damage
        self.assertEqual(finish(), 1)
        self.assertFalse(self.opened())

    def test_unprotected_copy_refused(self):
        finish = self.shutdown()
        self.seal.side_effect = OSError('private details')
        self.assertEqual(finish(), 1)
        self.assertFalse(self.opened())
        self.assertNotIn('private details', self.prompt.call_args.args[0])

    def test_staged_signature_failure(self):
        finish = self.shutdown()
        self.failing = 18
        self.assertEqual(finish(), 1)
        self.assertIn('macos_signature_failed', self.prompt.call_args.args[0])
        self.assertFalse(self.opened())

    def test_changed_team(self):
        finish = self.shutdown()
        self.report = b'TeamIdentifier=ABC123DE46\n'
        self.assertEqual(finish(), 1)
        self.assertIn('macos_signature_failed', self.prompt.call_args.args[0])
        self.assertFalse(self.opened())


@unittest.skipIf(os.name == 'nt', 'POSIX disk image staging')
class HandoffIsolation(unittest.TestCase):
    def test_worker_launched_during_consent_blocks_open(self):
        def start_worker():
            stop = threading.Event()
            worker = threading.Thread(target=stop.wait)
            worker.start()
            self.addCleanup(worker.join)
            self.addCleanup(stop.set)

        case = MacHandoff()
        self.addCleanup(lambda: self.assertTrue(case.doCleanups()))
        case.setUp()
        finish = case.shutdown()

        def consent(text, *, confirm=False):
            if confirm:
                start_worker()  # A Desktop worker appeared during consent.
            return True

        case.prompt.side_effect = consent
        self.assertEqual(finish(), 1)
        self.assertTrue(case.prompt.call_args_list[0].kwargs['confirm'])
        self.assertIn('instance_running', case.prompt.call_args.args[0])
        self.assertFalse(case.opened())


class NativeConsent(unittest.TestCase):
    def test_only_alternate_response_can_authorize(self):
        cf = Mock()
        cf.CFStringCreateWithCString.side_effect = lambda _, text, encoding: text
        with patch.object(ctypes, 'CDLL', return_value=cf):
            for result, action in ((0, 0), (0, 2), (0, 3), (1, 1), (0, 1)):
                def alert(*args):
                    self.assertIn(b'DMG', args[-3])
                    args[-1]._obj.value = action
                    return result

                cf.CFUserNotificationDisplayAlert.side_effect = alert
                self.assertEqual(mac.dialog('confirm', confirm=True), (result, action) == (0, 1))

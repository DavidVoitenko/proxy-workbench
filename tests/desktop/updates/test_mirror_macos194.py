"""One-time metadata lookup from the signed Desktop using temporary files and fake OS tools."""
from contextlib import closing
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.desktop import host as desktop
from proxy_workbench.desktop.updates import desktop as updates, desktop_receipt as receipt
from proxy_workbench.desktop.updates import desktop_macos as mac, version_notice
from proxy_workbench.delivery import update_preflight_mirrors as mirrors
from proxy_workbench.delivery import release_provenance as origin
from tests.desktop import test_macos_install177 as apple
from tests.desktop.updates import test_catalog175 as daily, test_desktop_updates as common
from tests.delivery.test_rollout import metadata
from tests.delivery.test_sign_update import VERSION
from tests.support.web_support import ServerFixture


@unittest.skipIf(os.name == 'nt', 'POSIX disk image staging')
class MirrorMac(unittest.TestCase):
    def setUp(self):
        c = self.case = apple.MacHandoff()
        self.addCleanup(lambda: self.assertTrue(c.doCleanups()))
        c.setUp()
        self.enterContext(patch.object(Path, 'home', return_value=c.root))
        cache = mirrors._desktop_cache()
        cache.mkdir(mode=0o700)
        source = c.folder.rename(cache / ('v' + VERSION))
        source.chmod(0o700)
        (source / updates.CATALOG).write_bytes(c.raw)
        self.pin = source / 'updates.json.sha256'
        self.pin.write_text(daily.sha(c.raw))
        for path in source.iterdir():
            path.chmod(0o600)
        c.server.close()
        c.server.close = lambda: None
        db.migrate(c.home / db.DB_FILENAME)
        selected = mirrors.inspect_cache(c.home)
        self.assertTrue(selected.get('package_verified'), selected)
        report = mirrors.stage_desktop(c.home, selected)
        self.assertEqual(report['code'], 'update_staged')
        self.assertFalse(c.package.samefile(source / c.package.name))
        self.start()

    def start(self):
        c = self.case
        c.server = self.enterContext(closing(ServerFixture(c.home)))
        c.service = c.server.app.version_notice
        c.service.catalog._clock = lambda: c.now
        c.service.catalog._transport = httpx.MockTransport(c.metadata)
        c.machine.adopt(c.server.server)
        c.service.catalog.bind_installer(c.machine)

    def verify(self, code, *, checked_at=None):
        c = self.case
        c.post(dict(action='catalog-check'))
        request = common.SignedUpdates.confirmation(c.result(c.service, code='available'))
        c.post(dict(action='catalog-preview', version=VERSION, sha256=request['sha256']))
        c.result(c.service, code='package_verified')
        c.post(dict(request, action='catalog-verify-macos'))
        state = c.result(c.service, code=code, checked_at=checked_at)
        self.assertFalse(state['enabled'] or state['remote'])
        c.gh.assert_not_called()
        c.https.assert_not_called()
        if code != 'macos_image_ready':
            self.assertNotIn('install_token', state)
            return
        return dict(request, action='catalog-open-macos', developer_team=state['developer_team'],
                    install_token=state['install_token'], passphrase=c.password)

    def shutdown(self):
        c = self.case
        request = self.verify('macos_image_ready')
        c.post(request)
        c.post(request, 400)
        c.server.close()
        c.server.close = lambda: None
        return c.machine._finish_update

    def test_exact_release_through_handoff_and_restarted_signature(self):
        c = self.case
        finish = self.shutdown()
        c.prompt.assert_called_once()
        self.assertIn(daily.sha(c.raw), c.prompt.call_args.args[0])
        self.assertIn('GitHub', c.prompt.call_args.kwargs['action'])
        self.assertFalse(c.opened())
        self.assertEqual(finish(), 0, c.prompt.call_args_list)
        self.assertEqual(finish(), 1)
        self.assertEqual(len(c.opened()), 1)
        self.assertEqual(len(c.requests), 1)
        self.assertEqual(str(c.requests[0].url), version_notice.LATEST_URL)
        self.assertEqual(c.package.read_bytes(), c.assets[c.package.name])
        self.assertEqual(c.prompt.call_count, 2)
        self.assertIn(desktop.sha256_file(c.point()), c.prompt.call_args.args[0])
        history = json.loads(c.cache.read_text())
        self.assertFalse(history['remote'] or history['enabled'])
        self.assertEqual(history['highest'], VERSION)
        self.assertNotIn('install_token', history)
        with patch.object(receipt, 'PRODUCT_VERSION', VERSION), patch.object(mac, 'PRODUCT_VERSION', VERSION):
            result, restore = receipt.inspect(c.home)
        self.assertEqual(result['code'], 'installed')
        self.assertIsNone(restore)
        self.assertIn(f'info[CFBundleVersion] = "{VERSION}"', c.commands[-1][-2])

    def test_wrong_mirror_pin_or_decline_keeps_native_check_offline(self):
        c = self.case
        self.pin.write_text('0' * 64)
        self.verify('macos_installer_required')
        c.prompt.assert_not_called()
        self.pin.write_text(daily.sha(c.raw))
        c.prompt.return_value = False
        self.verify('macos_installer_required')
        c.prompt.assert_called_once()
        self.assertIsNone(json.loads(c.cache.read_text())['remote_at'])
        self.assertFalse(c.requests or c.opened())

    def test_stop_after_publication_blocks_opening_a_verified_image(self):
        c = self.case
        request = self.verify('macos_image_ready')
        (c.home / 'update-rollout.json').write_text(json.dumps(dict(restricted='', stopped=[VERSION])))
        c.post(request, 400)
        c.machine.quit.assert_not_called()
        self.assertFalse(c.opened())
        self.assertEqual(len(c.requests), 1)
        self.assertNotIn('install_token', c.service.catalog.status())

    def test_stop_during_publication_check_blocks_macos_verification_and_cache(self):
        c = self.case
        c.release.update(metadata('stop'))
        self.verify('catalog_unpublished')
        self.assertFalse(c.opened())
        self.assertNotIn('install_token', c.service.catalog.status())
        c.post(dict(action='catalog-check'))
        self.assertFalse(c.result(c.service, code='catalog_unpublished')['available'])

    def test_mismatch_consumes_daily_slot_without_granting_action(self):
        c = self.case
        with patch.dict(c.sidecar, digest='sha256:' + '0' * 64):
            self.verify('catalog_mismatch')
        self.verify('macos_installer_required')
        c.post(daily.ENABLE)
        self.assertEqual(c.service.catalog._remaining(), version_notice.DAY)
        self.assertEqual(len(c.requests), 1)
        c.machine.quit.assert_not_called()

    def test_reverify_does_not_extend_and_restart_does_not_restore_authority(self):
        c = self.case
        initial = c.now
        self.verify('macos_image_ready')
        c.now += 60
        request = self.verify('macos_image_ready', checked_at=initial)
        c.server.close()
        c.server.close = lambda: None
        self.start()
        self.verify('macos_installer_required')
        c.post(request, 400)
        self.assertEqual(len(c.requests), 1)
        c.machine.quit.assert_not_called()

    def test_changed_staged_catalog_blocks_backup_even_with_same_json(self):
        c = self.case
        finish = self.shutdown()
        c.path.write_bytes(c.raw + b' ')
        self.assertEqual(finish(), 1)
        self.assertFalse(c.opened() or list(c.root.glob('pre-update-*.pwr')))

    def test_change_during_confirmation_sends_nothing(self):
        c = self.case

        def replace_pin(*args, **kwargs):
            self.pin.write_text('0' * 64)
            return True

        c.prompt.side_effect = replace_pin
        self.verify('changed_during_check')
        self.assertFalse(c.requests or c.opened())
        self.assertIsNone(json.loads(c.cache.read_text())['remote_at'])

    def test_slot_reserved_before_lookup_and_expired_before_shutdown(self):
        c = self.case
        observed = []

        def observe(request):
            observed.append(json.loads(c.cache.read_text())['remote_at'])
            return c.metadata(request)

        c.service.catalog._transport = httpx.MockTransport(observe)
        request = self.verify('macos_image_ready')
        self.assertEqual(observed, [c.now])
        c.now += version_notice.DAY
        c.post(request, 400)
        c.machine.quit.assert_not_called()

    def test_pin_changed_after_shutdown_blocks_handoff(self):
        c = self.case
        finish = self.shutdown()
        self.pin.write_text('0' * 64)
        self.assertEqual(finish(), 1)
        self.assertFalse(c.opened() or list(c.root.glob('pre-update-*.pwr')))

    def test_inventory_must_match_even_the_other_signed_package(self):
        c = self.case
        assets = {item['name']: item for item in c.release['assets']}
        assets[c.other.name]['digest'] = 'sha256:' + '0' * 64
        digests = {name: item['digest'][7:] for name, item in assets.items() if name != origin.CATALOG}
        assets[origin.INDEX]['digest'] = 'sha256:' + daily.sha(origin.checksum_bytes(digests))
        self.verify('artifact_mismatch')
        self.assertEqual(len(c.requests), 1)
        self.assertFalse(c.opened())

    def test_no_lookup_if_attempt_cannot_be_saved(self):
        c = self.case
        write = desktop._write_json

        def fail_reservation(path, state):
            if path == c.cache and state['remote_at'] is not None:
                raise OSError('private operating system detail')
            write(path, state)

        with (patch.object(desktop, '_write_json', side_effect=fail_reservation),
              patch.object(updates.profile, '_write_json', side_effect=fail_reservation)):
            self.verify('file_unavailable')
        self.assertFalse(c.requests or c.opened())

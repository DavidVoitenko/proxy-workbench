"""Four-file releases via the public CLI and Desktop, with private fixtures and fake HTTPS."""
import os
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.checks.geography import geoip
from tests.delivery.catalog import test_catalog230 as sets, test_mirror231 as desktop, test_mirrors209 as mirrors
from tests.delivery.catalog.test_asset_catalog149 import Response


_PAIR = ['check_bundle', 'source_bundle']
_METADATA = ['catalog.json', 'catalog.sig']


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class SetReuse(unittest.TestCase):
    def setUp(self):
        self.fx = sets.FilterSet()
        self.addCleanup(self.fx.doCleanups)
        self.fx.setUp()
        self.app = self.fx.app
        self.fx.install(7)
        self.fx.publish(8, mirror=True)
        self.old = self.app.cache / 'v7'
        self.new = self.app.cache / 'v8'
        self.pending = self.app.cache / ('.pwb-resume-' + self.app.pins[8])
        self.served = self.app.home / 'v8'
        self.requested = []
        self.offline = {kind + '.json' for kind in _PAIR}

        def reply(host, path, deadline):
            name = path.split('/')[-1]
            self.requested.append(name)
            if name in self.offline:
                return Response(status=503)
            return Response((self.served / name).read_bytes())

        self.app.http.side_effect = reply

    def preview(self):
        return self.fx.update(8, *mirrors._PREVIEW)

    def test_preview_without_resume_then_offline_approval_and_rollback(self):
        plan = self.fx.update(8, '--preview', *mirrors._MIRRORS)
        self.assertEqual(plan['code'], 'set_planned')
        self.assertEqual(plan['reused_assets'], _PAIR)
        self.assertEqual(self.requested, [*_METADATA, 'filter.json', geoip.DB_NAME])
        self.assertFalse(self.pending.exists())
        self.fx.read(7)
        self.requested.clear()
        for kind in _PAIR:
            path = self.new / (kind + '.json')
            self.assertFalse(path.samefile(self.old / path.name))
            self.assertEqual(path.stat().st_nlink, 1)
        original = plan['set_sha256']
        self.assertEqual(self.fx.update(8)['set_sha256'], original)
        self.assertEqual(self.fx.update(8, '--apply-set', original)['code'], 'set_applied')
        self.fx.read(8)
        undo = self.fx.restore(original)['restore_sha256']
        self.assertEqual(self.fx.restore(original, '--restore-sha256', undo)['code'], 'set_restored')
        self.fx.read(7)
        self.assertEqual(self.preview()['code'], 'set_selection_changed')
        self.assertEqual(self.requested, [])

    def test_newest_cache_can_fill_a_gap_in_the_active_set(self):
        self.assertEqual(self.preview()['code'], 'set_planned')
        self.fx.read(7)
        self.fx.publish(9, mirror=True)
        self.served = self.app.home / 'v9'
        self.offline.add(geoip.DB_NAME)
        self.requested.clear()
        plan = self.fx.update(9, *mirrors._PREVIEW)
        self.assertEqual(plan['reused_assets'], ['check_bundle', 'geoip', 'source_bundle'])
        self.assertEqual(self.requested, [*_METADATA, 'filter.json'])
        self.assertEqual(self.fx.update(9, '--apply-set', plan['set_sha256'])['code'], 'set_applied')
        self.fx.read(9)

    def test_resume_keeps_even_local_files_after_first_unavailable_object(self):
        self.offline.add(geoip.DB_NAME)
        self.assertEqual(self.preview()['code'], 'download_failed')
        self.assertEqual(self.requested, [*_METADATA, 'filter.json', geoip.DB_NAME, geoip.DB_NAME])
        self.assertFalse(self.new.exists())
        self.fx.read(7)
        self.assertTrue((self.pending / 'source_bundle.json').is_file())
        self.requested.clear()
        self.offline.remove(geoip.DB_NAME)
        self.assertEqual(self.preview()['reused_assets'], ['check_bundle', 'filter', 'source_bundle'])
        self.assertEqual(self.requested, [geoip.DB_NAME])
        self.assertFalse(self.pending.exists())

    def test_damaged_and_missing_old_objects_are_requested_individually(self):
        path = self.old / 'check_bundle.json'
        original = path.read_bytes()
        damaged = b'!' + original[1:]
        path.write_bytes(damaged)
        self.assertEqual(self.preview()['code'], 'download_failed')
        self.assertEqual(self.requested, [*_METADATA, path.name, path.name])
        self.assertEqual(path.read_bytes(), damaged)
        self.requested.clear()
        path.unlink()
        self.offline.remove(path.name)
        self.assertEqual(self.preview()['reused_assets'], ['source_bundle'])
        self.assertEqual(self.requested, [path.name, 'filter.json', geoip.DB_NAME])
        self.assertFalse(path.exists())
        self.assertEqual((self.new / path.name).read_bytes(), original)

    def test_resume_replaces_only_bad_private_data_and_rechecks_metadata(self):
        self.offline.add(geoip.DB_NAME)
        self.assertEqual(self.preview()['code'], 'download_failed')
        self.requested.clear()
        self.offline.remove(geoip.DB_NAME)
        local = self.pending / 'source_bundle.json'
        local.write_bytes(b'corrupt')
        changed = self.pending / 'filter.json'
        changed.write_bytes(changed.read_bytes() + b'!')
        signature = self.pending / 'catalog.sig'
        raw = signature.read_bytes()
        signature.write_bytes(bytes(64))
        self.assertEqual(self.preview()['code'], 'invalid_catalog_signature')
        self.assertEqual(self.requested, [])
        signature.write_bytes(raw)
        self.assertEqual(self.preview()['reused_assets'], _PAIR)
        self.assertEqual(self.requested, ['filter.json', geoip.DB_NAME])
        self.assertEqual((self.new / local.name).read_bytes(), (self.old / local.name).read_bytes())
        self.assertEqual((self.new / changed.name).read_bytes(), (self.served / changed.name).read_bytes())

    def test_concurrent_replacement_of_damaged_stage_is_preserved(self):
        self.offline.add(geoip.DB_NAME)
        self.assertEqual(self.preview()['code'], 'download_failed')
        self.offline.remove(geoip.DB_NAME)
        path = self.pending / 'filter.json'
        path.write_bytes(b'damaged')
        reply = self.app.http.side_effect

        def change(host, url, deadline):
            path.write_bytes(b'changed during transfer')
            return reply(host, url, deadline)

        self.app.http.side_effect = change
        self.assertEqual(self.preview()['code'], 'changed_file')
        self.assertEqual(path.read_bytes(), b'changed during transfer')
        self.assertFalse(self.new.exists())
        self.fx.read(7)

    def test_renewed_release_only_fetches_signed_metadata(self):
        args = []
        for kind in (*_PAIR, 'geoip', 'filter'):
            path = self.old / (geoip.DB_NAME if kind == 'geoip' else kind + '.json')
            args.extend(['--asset', kind, path])
        release = self.app.asset('create', 9, '--output', self.served.parent / 'v9', '--key-stdin', *args)
        self.app.pins[9] = release['catalog_sha256']
        self.served = self.served.parent / 'v9'
        self.offline.update(['filter.json', geoip.DB_NAME])
        plan = self.fx.update(9, *mirrors._PREVIEW)
        self.assertEqual(plan['reused_assets'], sorted(release['assets']))
        self.assertEqual(self.fx.update(9, '--apply-set', plan['set_sha256'])['code'], 'set_applied')
        self.assertEqual(self.fx.update(9)['code'], 'set_current')
        self.assertEqual(self.requested, _METADATA)

    def test_pin_signature_and_unsafe_file_stop_before_data(self):
        with patch.dict(self.app.pins, {8: '0' * 64}):
            self.assertEqual(self.preview()['code'], 'catalog_mismatch')
        self.assertEqual(self.requested, _METADATA)
        self.requested.clear()
        sig = self.served / 'catalog.sig'
        raw = sig.read_bytes()
        sig.write_bytes(bytes(64))
        self.assertEqual(self.preview()['code'], 'invalid_catalog_signature')
        self.assertEqual(self.requested, _METADATA)
        self.assertFalse(self.pending.exists())
        sig.write_bytes(raw)
        self.requested.clear()
        path = self.old / 'source_bundle.json'
        os.link(path, self.app.home / 'other')
        self.assertEqual(self.preview()['code'], 'unsafe_path')
        self.assertEqual(self.requested, _METADATA)
        self.assertFalse(self.new.exists())


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class DesktopReuse(desktop.Release, unittest.TestCase):
    setUp = desktop.DesktopSet.setUp
    post = desktop.DesktopSet.post
    preview = desktop.DesktopSet.preview
    install = desktop.DesktopSet.install

    def test_mirrors_missing_unchanged_files_and_offline_recheck(self):
        self.install(7)
        self.configure(8, mirror=True)
        for kind in _PAIR:
            (self.app.home / 'v8' / (kind + '.json')).unlink()
        plan = self.post(dict(action='set-plan'), 'set_mirrors')
        review = self.post(desktop.approval('set-download', plan), 'set_planned')
        self.assertEqual(review['reused'], 2)
        self.assertEqual([c.args[1].split('/')[-1] for c in self.app.http.call_args_list],
                         ['catalog.json', *_METADATA, 'filter.json', geoip.DB_NAME])
        self.app.http.reset_mock()
        path = self.app.cache / 'v8' / 'source_bundle.json'
        path.write_bytes(path.read_bytes()[:-1])
        self.post(desktop.approval('set-install', review), 'asset_mismatch')
        self.read(7)
        self.app.http.assert_not_called()

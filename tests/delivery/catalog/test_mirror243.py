"""Restart an owner Desktop against disposable signed caches with simulated mirrors."""
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.delivery.catalog import releases as asset_catalog

from tests.desktop.updates import test_update241 as desktop
from tests.support import web_support
from tests.support.offline_guard import offline_network
from tests.delivery.catalog.test_asset_catalog149 import Response
from tests.delivery.catalog.test_asset_ui169 import ROUTE


PLAN = dict(desktop.ALL, desktop=False, parallel=False)


def interrupted(fx):
    def reply(host, path, deadline, **options):
        if path.endswith('/source_bundle.json'):
            return Response(status=503)
        return fx.reply(host, path, deadline, **options)
    return reply


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class Restart(desktop.Fixture, unittest.TestCase):
    post = desktop.Preparation.post
    approval = desktop.Preparation.approval

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.server = web_support.ServerFixture(self.home)
        self.addCleanup(lambda: self.server.close())
        self.prepare()
        self.cache = self.home / 'signed-assets'
        self.pending = self.cache / ('.pwb-resume-' + self.fx.assets['catalog_sha256'])
        self.scratch = self.pending / ('.pwb-write-' + 'a' * 32)
        self.addCleanup(self.unchanged)

    def restart(self):
        old = self.approval(PLAN)
        self.server.close()
        self.server = web_support.ServerFixture(self.home)
        self.app = self.server.app
        self.host = SimpleNamespace(app=self.app, server=self.server.server, _quitting=False, quit=Mock())
        self.app.version_notice.catalog.bind_installer(self.host)
        self.post(old, 'download_plan_mismatch')
        self.assertEqual(self.server.client.post(ROUTE, json=PLAN,
                         headers={'X-Workbench-Token': 'bad'}).status_code, 403)
        self.http.assert_not_called()

    def stop(self):
        self.http.side_effect = interrupted(self.fx)
        self.post(self.approval(PLAN), 'download_failed')
        self.http.reset_mock()
        self.http.side_effect = self.fx.reply
        self.assertFalse((self.cache / 'v7').exists())

    def test_restart_after_fsync_fetches_only_missing_bundle_and_core_archive(self):
        self.stop()
        (self.pending / 'filter.json').rename(self.scratch)
        self.restart()
        before = set(self.pending.iterdir())
        result = self.post(PLAN, 'preparation_planned')
        self.assertEqual(result['asset_progress'], dict(saved=['check_bundle', 'filter', 'geoip', 'mihomo'],
                                                       remaining=['source_bundle']))
        self.assertEqual(set(self.pending.iterdir()), before)
        self.http.assert_not_called()
        self.post(self.approval(PLAN), 'updates_cached')
        self.assertEqual([call.args[1].split('/')[-1] for call in self.http.call_args_list],
                         ['source_bundle.json', result['plan']['core']['archive']])
        self.assertFalse(self.pending.exists())
        self.assertEqual({p.name for p in (self.cache / 'v7').iterdir()},
                         {p.name for p in (self.fx.home / 'v7').iterdir()})

    def test_truncated_private_temp_needs_only_missing_objects(self):
        self.stop()
        self.scratch.touch(mode=0o600)
        self.scratch.write_bytes(b'partial')
        self.restart()
        self.post(self.approval(PLAN), 'updates_cached')
        self.assertEqual(self.http.call_count, 2)
        self.assertTrue(self.http.call_args_list[0].args[1].endswith('/source_bundle.json'))

    def test_recheck_version_signature_and_unsafe_residue_before_requests(self):
        self.stop()
        self.restart()
        path = self.home / 'asset-mirrors.json'
        path.write_text(json.dumps(dict(self.fx.assets, version=8)))
        self.post(PLAN, 'version_mismatch')
        path.write_text(json.dumps(self.fx.assets))
        approval = self.approval(PLAN)
        signature = self.pending / 'catalog.sig'
        raw = signature.read_bytes()
        signature.write_bytes(bytes(64))
        self.post(approval, 'invalid_catalog_signature')
        self.post(PLAN, 'invalid_catalog_signature')
        signature.write_bytes(raw)
        os.link(self.pending / 'filter.json', self.scratch)
        self.post(PLAN, 'unsafe_path')
        self.assertTrue(self.scratch.exists())
        self.http.assert_not_called()

    def test_recheck_saved_data_and_request_only_damaged_or_missing_objects(self):
        self.stop()
        self.restart()
        approval = self.approval(PLAN)
        path = self.pending / 'filter.json'
        path.write_bytes(bytes(path.stat().st_size))
        self.post(approval, 'updates_cached')
        self.assertEqual([c.args[1].split('/')[-1] for c in self.http.call_args_list[:-1]],
                         ['filter.json', 'source_bundle.json'])

    def test_replaced_temporary_file_survives_failed_recovery(self):
        self.stop()
        self.scratch.touch(mode=0o600)
        approval = self.approval(PLAN)
        scan = asset_catalog._saved_assets

        def change(*args, **kwargs):
            state = scan(*args, **kwargs)
            self.scratch.write_bytes(b'changed during recovery')
            return state

        with patch.object(asset_catalog, '_saved_assets', change):
            self.post(approval, 'changed_file')
        self.assertEqual(self.scratch.read_bytes(), b'changed during recovery')
        self.http.assert_not_called()

    def test_crash_before_core_publish_reverifies_whole_archive_without_download(self):
        self.post(self.approval(PLAN), 'updates_cached')
        self.http.reset_mock()
        archive, = (self.home / 'signed-core').glob('*.archive')
        part = archive.rename(archive.with_suffix('.part'))
        self.restart()
        self.post(self.approval(PLAN), 'updates_cached')
        self.assertFalse(part.exists())
        self.assertEqual(archive.read_bytes(), self.fx.fx.archive.read_bytes())
        archive.rename(part)
        part.write_bytes(bytes(part.stat().st_size))
        self.post(self.approval(PLAN), 'archive_mismatch')
        self.assertFalse(archive.exists())
        self.http.assert_not_called()


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Desktop browser test')
class Browser(desktop.Fixture, unittest.TestCase):
    def test_new_window_reports_saved_assets_before_fresh_approval(self):
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser

        PersonalBrowser.setUp(self)
        self.prepare()
        self.http.side_effect = interrupted(self.fx)
        area = self.page.locator('#asset-review')
        button = lambda label: PersonalBrowser.button(area, label)
        self.page.on('dialog', lambda dialog: dialog.accept())

        def review():
            button('Prepare updates').click()
            for label in ('Mihomo archive', 'Sources, checks and GeoIP', 'Include the domain filter'):
                area.get_by_label(label).check()
            button('Review download plan').click()

        review()
        button('Download or resume and verify').click()
        expect(area.get_by_role('status')).to_contain_text('Download interrupted')
        self.page.reload()
        self.http.reset_mock()
        self.http.side_effect = self.fx.reply
        review()
        expect(area).to_contain_text('Verified in the unfinished release · check_bundle · filter · geoip · mihomo')
        expect(area).to_contain_text('Still needed for this release · source_bundle')
        self.http.assert_not_called()
        button('Download or resume and verify').click()
        expect(area.get_by_role('status')).to_contain_text('All selected files passed offline verification')
        self.assertEqual(self.http.call_count, 2)
        self.unchanged()

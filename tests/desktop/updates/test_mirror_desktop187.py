"""Authenticated loopback checks with a synthetic CLI cache and inert shutdown adapters."""
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.base.storage import db
from proxy_workbench.desktop import host as desktop
from proxy_workbench.desktop.updates import desktop as updates, desktop_install as install
from proxy_workbench.desktop.updates import desktop_macos as mac, version_notice
from proxy_workbench.delivery import update_preflight as check
from tests.delivery import test_mirror_update185 as cli, test_update_mirrors170 as fixtures
from tests.support.web_support import APP_JS, ServerFixture, node_ok

ROUTE = '/api/version-notice'
CHECK = dict(action='catalog-mirror-check')


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class MirrorDesktop(unittest.TestCase):
    def setUp(self):
        self.case = cli.MirrorHandoff()
        self.addCleanup(lambda: self.assertTrue(self.case.doCleanups()))
        self.case.setUp()
        self.fx = self.case.fx
        self.enterContext(patch.object(Path, 'home', return_value=self.fx.home))
        self.fx.cache = self.fx.home / '.proxy-workbench-desktop-updates'
        self.fx.prepare()
        self.mac = self.enterContext(patch.object(mac, 'dialog'))
        self.win = self.enterContext(patch.object(install, '_dialog'))
        self.enterContext(patch.object(install, '_launch', side_effect=AssertionError('unexpected setup')))
        self.enterContext(patch.object(mac, 'open_image', side_effect=AssertionError('unexpected mount')))
        self.now = 1800000000

    def start(self):
        self.server = self.enterContext(closing(ServerFixture(self.case.data)))
        self.catalog = self.server.app.version_notice.catalog
        self.catalog._clock = lambda: self.now
        self.host = SimpleNamespace(app=self.server.app, server=self.server.server, _quitting=False)

        def quit_host(reason):
            self.assertEqual(reason, 'update')
            self.host._quitting = True
            return True

        self.host.quit = Mock(side_effect=quit_host)
        self.catalog.bind_installer(self.host)

    def post(self, payload, expected=200):
        response = self.server.client.post(ROUTE, json=payload)
        self.assertEqual(response.status_code, expected, response.text)
        if expected == 200:
            return response.json()['catalog']

    def status(self):
        with self.catalog._condition:
            self.assertTrue(self.catalog._condition.wait_for(lambda: not self.catalog.status()['checking'], timeout=5))
        result = self.server.client.get(ROUTE).json()['catalog']
        for secret in (self.fx.public, str(self.fx.home)):
            self.assertNotIn(secret, json.dumps(result))
        return result

    def inspect(self):
        with patch.object(check, '_database', side_effect=AssertionError('live database')):
            self.post(CHECK)
            result = self.status()
        self.assertNotIn('install_token', result)
        self.assertFalse(result['package_verified'] or result['available'])
        return result['mirror']

    def select(self):
        mirror = self.inspect()
        self.assertTrue(mirror['publisher_verified'] and mirror['package_verified'])
        self.assertEqual((mirror['artifact'], mirror['version']), (self.fx.name, self.fx.version))
        self.assertEqual(mirror['catalog_sha256'], fixtures.digest(self.fx.catalog))
        self.assertEqual(mirror['sha256'], fixtures.digest(self.fx.assets[self.fx.name]))
        self.assertEqual(mirror['key_id'], self.fx.fields['key_id'])
        return dict(action='catalog-mirror-stage', confirm=True, stage_token=mirror['stage_token'])

    def quit(self):
        payload = self.select()
        self.assertTrue(self.post(payload)['closing_mirror'])
        self.post(payload, 400)
        self.assertFalse(self.case.folder.exists())
        self.host.quit.assert_called_once_with(reason='update')
        self.server.close()
        self.server.close = lambda: None
        self.assertFalse(self.case.folder.exists())
        return self.host._finish_update

    def test_cli_cache_then_shutdown_and_fresh_local_verification(self):
        self.case.fetch()
        self.start()
        self.assertNotIn('mirror', self.status())
        finish = self.quit()
        self.assertEqual(finish(), 0, self.mac.call_args_list)
        self.assertEqual(finish(), 1)
        self.assertIn('update_staged', self.mac.call_args.args[0])
        self.assertFalse(self.case.package.samefile(self.fx.target / self.fx.name))
        self.start()
        self.assertNotIn('mirror', self.status())
        self.post(dict(action='catalog-check'))
        result = self.status()
        self.assertTrue(result['available'])
        self.assertFalse(result['package_verified'])
        self.post(dict(action='catalog-preview', version=self.fx.version, sha256=result['sha256']))
        verified = self.status()
        self.assertEqual(verified['code'], 'package_verified')
        self.assertNotIn('install_token', verified)
        self.assertNotIn('macos_verified', verified)
        self.assertNotIn('windows_verified', verified)

    def test_windows_package_requires_separate_signature_verification(self):
        check.sys.platform = 'win32'
        self.fx.machine.return_value = 'AMD64'
        self.fx.prepare()
        self.case.fetch()
        self.start()
        self.assertEqual(self.quit()(), 0, self.win.call_args_list)
        self.assertIn('update_staged', self.win.call_args.args[0])
        self.case.verify_desktop()

    def test_stop_after_selection_revokes_stage_and_blocks_offline_copy(self):
        self.case.fetch()
        self.start()
        request = self.select()
        marker = self.case.data / 'update-rollout.json'
        marker.write_text(json.dumps(dict(restricted='', stopped=[self.fx.version])))
        self.post(request, 400)
        self.assertEqual(self.status()['mirror'], dict(code='catalog_unpublished'))
        self.assertEqual(self.inspect(), dict(code='catalog_unpublished'))
        self.host.quit.assert_not_called()
        self.server.close()
        self.server.close = lambda: None
        self.assertEqual(self.case.stage()['code'], 'catalog_unpublished')
        self.assertFalse(self.case.folder.exists())

    def test_only_exact_fresh_confirmation_no_browser_paths_sources_or_keys(self):
        self.case.fetch()
        self.start()
        request = self.select()
        for change in (dict(path='private'), dict(url='https://invalid.invalid'), dict(publisher_key=self.fx.public),
                       dict(cache=str(self.fx.cache)), dict(mirror='s3:test-bucket')):
            self.post(dict(CHECK, **change), 400)
            self.post(dict(request, **change), 400)
        for change in (dict(confirm=1), dict(confirm=False), dict(stage_token=''), dict(version=self.fx.version)):
            self.post(dict(request, **change), 400)
        fresh = self.select()
        self.post(request, 400)
        self.now += version_notice.DAY
        self.post(fresh, 400)
        self.assertEqual(self.status()['mirror'], dict(code='expired'))
        with patch.object(self.catalog, '_schedule'):
            self.post(dict(action='catalog-remote', enabled=True))
        self.post(CHECK, 400)
        self.post(fresh, 400)
        self.host.quit.assert_not_called()
        self.assertFalse(self.case.folder.exists())

    def test_refuses_wrong_key_pin_rollback_and_changed_package(self):
        self.case.fetch()
        self.start()
        self.case.key.write_text('00' * 32)
        self.assertEqual(self.inspect(), dict(code='publisher_key_mismatch'))
        self.case.key.write_text(self.fx.public)
        pin = self.fx.target / 'updates.json.sha256'
        pin.write_text('0' * 64)
        self.assertEqual(self.inspect(), dict(code='catalog_mismatch'))
        pin.write_text(fixtures.digest(self.fx.catalog))
        state = updates._load(self.case.state)
        self.case.state.write_text(json.dumps(dict(state, highest=fixtures.release(1))))
        self.assertEqual(self.inspect(), dict(code='catalog_rollback'))
        self.case.state.write_text(json.dumps(state))
        finish = self.quit()
        (self.fx.target / self.fx.name).write_bytes(b'changed')
        self.assertEqual(finish(), 1)
        self.assertIn('artifact_mismatch', self.mac.call_args.args[0])
        self.assertFalse(self.case.folder.exists())

    def test_stopped_database_and_lock_remain_mandatory(self):
        self.case.fetch()
        self.start()
        finish = self.quit()
        (self.case.data / desktop.INSTANCE_LOCK_NAME).write_bytes(b'busy')
        self.assertEqual(finish(), 1)
        self.assertIn('instance_running', self.mac.call_args.args[0])
        self.assertFalse(self.case.folder.exists())

    def test_rejects_later_schema_after_shutdown(self):
        self.case.fetch()
        self.start()
        finish = self.quit()
        with closing(sqlite3.connect(self.case.database)) as conn:
            conn.execute(f'PRAGMA user_version={db.SCHEMA_VERSION + 1}')
        self.assertEqual(finish(), 1)
        self.assertIn('database_not_verified', self.mac.call_args.args[0])
        self.assertFalse(self.case.folder.exists())


class MirrorControls(unittest.TestCase):
    def test_render_review_cancel_then_confirm_without_client_paths(self):
        node_ok((APP_JS.parent / 'desktop-updates.js').read_text(encoding='utf-8') + r"""
const assert = require('node:assert/strict');
const uiLabel = (k, v) => k + (v?.platform || '');
const controls = {}, requests = [], dialogs = [];
let allow = false;
const window = {confirm(text) {dialogs.push(text); return allow;}};
const node = () => ({style:{}, append(){}, setAttribute(){}, addEventListener(){}});
const button = (key, click) => (controls[key] = {click});
const data = {mirror_supported:true, mirror:{artifact:'proxy-workbench-3.0.0-macos-arm64.dmg',
  version:'3.0.0', sha256:'package-digest', catalog_sha256:'catalog-digest', key_id:'publisher-id',
  publisher_verified:true, package_verified:true, size:999, stage_token:'once'}};
pwbDesktopUpdates({data, settings:node(), header:node(), node, button, update:v=>requests.push(v)});
controls['signedUpdate.mirrorCheck'].click();
controls['signedUpdate.mirrorStage'].click();
assert.deepEqual(requests,[{action:'catalog-mirror-check'}]);
for (const value of ['macOS ARM64','package-digest','catalog-digest','publisher-id','3.0.0']) {
  assert.ok(dialogs[0].includes(value));
}
allow = true;
controls['signedUpdate.mirrorStage'].click();
assert.deepEqual(requests[1], {action:'catalog-mirror-stage',confirm:true,stage_token:'once'});
""")

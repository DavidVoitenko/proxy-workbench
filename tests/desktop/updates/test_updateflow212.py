"""A signed release from the Desktop notice to a confirmed, encrypted recovery point."""
from contextlib import closing
import json
import os
import sqlite3
import sys
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.desktop import host as desktop
from proxy_workbench.desktop.updates import desktop as desktop_updates
from proxy_workbench.delivery import update_preflight_recovery as recovery
from tests.desktop.updates import test_catalog175 as daily, test_installer171 as windows, test_macupdate212 as mac
from tests.delivery.test_sign_update import VERSION


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'optional Chrome check')
class GuidedUpdate(unittest.TestCase):
    def approve(self, c, macos):
        from playwright.sync_api import expect, sync_playwright
        # The server is a local Desktop. All release and OS operations use
        # inert fixtures, including approvals after the Desktop has closed.
        c.release['body'] = 'Release notes <img id=unsafe> \u202eText'
        with closing(db.open_db(c.home / db.DB_FILENAME)[0]) as conn:
            self.collection = db.create_collection(conn, 'Preserved test collection', kind='private')
            conn.commit()
        (c.home / 'gui-settings.json').write_text('{"language":"en"}')
        (c.home / desktop.INSTANCE_LOCK_NAME).touch()
        c.server.app.personal._factory = lambda: None
        c.server.app.personal.schedule.background = False
        c.post(daily.ENABLE)
        state = c.result(c.service, code='available')
        self.assertTrue(state['guided_update'])
        self.assertEqual(state['release_notes'], 'Release notes <img id=unsafe> Text')
        self.assertNotIn('unsafe', (c.home / desktop_updates.STATE_NAME).read_text())
        self.assertFalse(c.package.exists())
        c.https.side_effect = c.package_request
        url = f'http://127.0.0.1:{c.server.server.server_port}/'
        with sync_playwright() as pw, closing(pw.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])) as browser:
            context = browser.new_context(locale='en-US', service_workers='block', accept_downloads=False)
            context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(url) else route.abort())
            page = context.new_page()
            page.set_default_timeout(10000)
            errors = []
            page.on('pageerror', lambda error: errors.append(type(error).__name__))
            page.goto(url + '#help')
            panel = page.locator('#version-settings')
            start = panel.get_by_role('button', name=f'Update to {VERSION}…', exact=True)
            expect(start).to_be_enabled()
            expect(panel).to_contain_text('Release notes <img id=unsafe> Text')
            expect(page.locator('#unsafe')).to_have_count(0)
            page.once('dialog', lambda dialog: dialog.dismiss())
            start.click()
            c.gh.assert_not_called()
            self.assertFalse(c.package.exists())
            prompts = []

            def accept(dialog):
                prompts.append(dialog.message)
                dialog.accept()

            page.once('dialog', accept)
            start.click()
            box = page.locator('dialog[open]').filter(has=page.locator('input[type=password]'))
            expect(box).to_be_visible(timeout=12000)
            self.assertEqual(len(prompts), 1)
            for detail in (state['sha256'], state['key_id'], state['artifact'], str(state['size'])):
                self.assertIn(detail, prompts[0])
            expect(box).to_contain_text('ABC123DE45' if macos else windows.native.CERT.lower())
            self.assertEqual(c.package.read_bytes(), c.assets[c.package.name])
            c.machine.quit.assert_not_called()
            inputs = box.locator('input[type=password]')
            inputs.first.fill(c.password)
            close = box.get_by_role('button', name='Stop work, close and back up')
            close.click()
            expect(box.get_by_role('alert')).not_to_be_empty()
            c.machine.quit.assert_not_called()
            inputs.last.fill(c.password)
            with page.expect_response(lambda response: response.url == url.rstrip('/') + daily.ROUTE
                                      and response.request.method == 'POST') as handoff:
                close.click()
            self.assertEqual(handoff.value.status, 200)
            self.assertTrue(handoff.value.json()['catalog']['closing'])
            c.machine.quit.assert_called_once_with(reason='update')
            self.assertNotIn(c.password, json.dumps(c.service.status()))
            self.assertNotIn(c.password, (c.home / desktop_updates.STATE_NAME).read_text())
            self.assertFalse(errors)
        c.server.close()
        c.server.close = lambda: None
        self.original = (c.home / db.DB_FILENAME).read_bytes()
        self.preferences = (c.home / 'gui-settings.json').read_bytes()
        self.assertTrue(self.original.startswith(b'SQLite format 3'))
        return c.machine._finish_update

    def assert_recovery(self, c):
        files, schema, version = recovery._open(c.point().read_bytes(), c.password, c.public)
        self.assertEqual((schema, version), (db.SCHEMA_VERSION, VERSION))
        self.assertEqual(files['gui-settings.json'], self.preferences)
        # The recovery writer rebuilds the DB in memory to drop deleted
        # material and WAL headers. Compare logical data against the source.
        uri = (c.home / db.DB_FILENAME).as_uri() + '?mode=ro&immutable=1'
        with closing(sqlite3.connect(':memory:')) as restore, closing(sqlite3.connect(uri, uri=True)) as source:
            restore.deserialize(files[db.DB_FILENAME])
            self.assertEqual(restore.execute('PRAGMA integrity_check').fetchone(), ('ok',))
            self.assertEqual(set(db.tables(restore)), set(db.tables(source)))
            original = source.execute('SELECT * FROM collections WHERE id=?', (self.collection,)).fetchone()
            self.assertIsNotNone(original)
            self.assertEqual(restore.execute('SELECT * FROM collections WHERE id=?', (self.collection,)).fetchone(),
                             original)
            for table in sorted(db.tables(source)):
                name = '"' + table.replace('"', '""') + '"'
                query = f'SELECT * FROM {name}'
                self.assertCountEqual(restore.execute(query).fetchall(), source.execute(query).fetchall(), table)
        self.assertEqual((c.home / db.DB_FILENAME).read_bytes(), self.original)
        self.assertEqual((c.home / 'gui-settings.json').read_bytes(), self.preferences)

    @unittest.skipUnless(sys.platform == 'darwin' and os.getuid() != 0, 'unprivileged Mac exchange')
    def test_mac_from_signed_notice_to_atomic_exchange_and_restart(self):
        swap = mac.MacUpdate()
        self.addCleanup(lambda: self.assertTrue(swap.doCleanups()))

        def download(c):
            c.package.rename(c.home / 'saved-mac-fixture')
            return self.approve(c, True)

        with patch.object(mac.apple.MacHandoff, 'shutdown', download):
            swap.setUp()
        previous = swap.app.stat()
        self.assertEqual(swap.finish(), 0, swap.case.prompt.call_args_list)
        self.assertTrue(os.path.samestat(previous, swap.backup().stat()))
        self.assertEqual(swap.binary(swap.app).read_text(), VERSION)
        self.assertEqual(swap.case.opened()[-1], ['/usr/bin/open', '-n', str(swap.app),
                                                 '--args', '--data', str(swap.case.home)])
        self.assert_recovery(swap.case)

    def test_windows_from_signed_notice_to_setup_after_rehearsal(self):
        c = windows.Installer()
        self.addCleanup(lambda: self.assertTrue(c.doCleanups()))
        c.setUp()
        c.machine.server = c.server.server
        c.machine._quitting = False
        c.raw = c.path.read_bytes()
        daily.common.SignedUpdates.fake_release(c)
        c.assets[c.image.name] = c.image.read_bytes()
        c.assets[daily.origin.INDEX] = daily.origin.checksum_bytes({k: daily.sha(v) for k, v in c.assets.items()})
        for asset in c.release['assets']:
            asset['digest'] = 'sha256:' + daily.sha(c.assets[asset['name']])
        c.release['assets'].append(dict(name='updates.json', state='uploaded', digest='sha256:' + daily.sha(c.raw),
                                        uploader=dict(login='github-actions[bot]')))
        c.requests, c.redirect = [], daily.CDN
        c.package_request = c.https.side_effect
        c.https.side_effect = lambda *a: daily.DailyCatalog.asset(c, *a)
        c.service.catalog._transport = httpx.MockTransport(lambda req: daily.DailyCatalog.metadata(c, req))
        finish = self.approve(c, False)
        c.launch.assert_not_called()
        self.assertEqual(finish(), 0, c.prompt.call_args_list)
        c.launch.assert_called_once_with(c.package)
        self.assert_recovery(c)

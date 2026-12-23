"""Approved handoff and the next loopback Desktop session. OS launch and signatures are inert."""
from contextlib import closing
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.desktop import host as desktop
from proxy_workbench.desktop.updates import desktop_database as database
from proxy_workbench.delivery import update_preflight as check
from tests.desktop.updates import test_installed182 as installed
from tests.delivery.test_sign_update import VERSION
from tests.support.web_support import APP_JS, node_ok


class WorkspaceRestart(unittest.TestCase):
    prepare = installed.Installation.prepare
    restart = installed.Installation.restart
    secrets = ('sensitive-profile@1', 'sensitive-collection', '192.0.2.225:8100',
               'private-profile-name', 'private-collection-name', 'private-config')

    def approve(self, *, platform='win32', migrate=False, many=False):
        c = self.prepare(platform)
        self.db = c.home / db.DB_FILENAME
        if migrate:
            self.db.rename(c.home / 'unused.sqlite3')
            with patch.object(db, 'MIGRATIONS', db.MIGRATIONS[:21]), patch.object(db, 'SCHEMA_VERSION', 20):
                db.migrate(self.db)
        with closing(db.connect(self.db)) as conn:
            profile, collection, address, name, title, config = self.secrets
            conn.execute("INSERT INTO profiles(id, name, config) VALUES (?,?,?)",
                         (profile, name, json.dumps({'label': config})))
            db.create_collection(conn, title, collection_id=collection)
            db.create_collection(conn, 'Empty', collection_id='empty')
            db.add_member(conn, collection, db.upsert_endpoint(conn, address))
            if many:
                conn.executemany("INSERT INTO profiles(id,config) VALUES (?, '{}')",
                                 ((f'profile-{i}',) for i in range(1000)))
        self.assertEqual(self.finish(), 0, c.prompt.call_args_list)
        if platform == 'win32':
            c.report = [installed.windows.native.CERT]
        raw = self.path.read_text()
        for text in (*self.secrets, c.password, str(c.home), db.endpoint_id(address)):
            self.assertNotIn(text, raw)
        self.original = json.loads(raw)
        self.assertEqual(self.original['recovery_sha256'], desktop.sha256_file(c.point()))
        self.assertEqual(len(self.original['database_v1']['rows']), 1003 if many else 3)

    def status(self, expected):
        result = self.restart(VERSION, 'installed')
        self.assertEqual(result['database'], expected, result)
        self.assertNotIn('restore_token', result)
        for text in (*self.secrets, *self.original['database_v1']['rows']):
            self.assertNotIn(text, json.dumps(result))

    def test_additive_migration_and_more_data_then_replaced_profile(self):
        self.approve(migrate=True, many=True)
        self.assertGreater(self.path.stat().st_size, check.MAX_MANIFEST)
        self.assertEqual(self.original['database_v1']['schema'], 20)
        self.assertEqual(db.migrate(self.db).status, 'migrated')
        with closing(db.connect(self.db)) as conn:
            db.create_collection(conn, 'Additional')
            db.add_member(conn, self.secrets[1], db.upsert_endpoint(conn, '192.0.2.226:8100'))
            conn.execute("INSERT INTO profiles(id,config) VALUES ('new@1','{}')")
        self.status('ready')
        with closing(db.connect(self.db)) as conn:
            conn.execute("UPDATE profiles SET id='replacement@1' WHERE id=?", (self.secrets[0],))
            # The committed change still lives in WAL during the startup check.
            self.status('changed')

    @unittest.skipIf(os.name == 'nt', 'POSIX disk image staging')
    def test_mac_collection_loss_and_reduced_membership(self):
        self.approve(platform='darwin')
        self.status('ready')
        with closing(db.connect(self.db)) as conn:
            conn.execute("UPDATE collections SET id='other' WHERE id='empty'")
        self.status('changed')
        with closing(db.connect(self.db)) as conn:
            conn.execute("UPDATE collections SET id='empty' WHERE id='other'")
            conn.execute("UPDATE membership SET collection_id='empty'")
        self.status('changed')

    def test_unavailable_missing_and_corrupt_never_recreated(self):
        self.approve()
        saved = self.db.with_name('saved.sqlite3')
        self.db.rename(saved)
        self.status('missing')
        self.assertFalse(self.db.exists())
        self.db.write_bytes(b'damaged')
        self.status('unavailable')
        aside, = self.db.parent.glob('proxies.damaged-*.sqlite3')      # The start of the application keeps it.
        self.assertEqual((aside.read_bytes(), self.db.exists()), (b'damaged', False))
        saved.replace(self.db)
        with closing(db.connect(self.db)) as conn:
            conn.execute('DROP TABLE results')
        self.status('unavailable')

    def test_legacy_receipt_and_untrusted_baselines(self):
        self.approve()
        source = self.original.copy()
        baseline = source.pop('database_v1')
        self.path.write_text(json.dumps(source))
        self.status('legacy')
        for malformed in (None, {}, dict(baseline, rows={}), dict(baseline, schema=True)):
            self.path.write_text(json.dumps(dict(source, database_v1=malformed)))
            self.status('unavailable')
        self.path.write_text(json.dumps(dict(self.original, recovery_sha256='0'*64)))
        self.status('unavailable')

    def test_recheck_receipt_after_database_probe(self):
        self.approve()
        inspect = database.inspect

        def edited(*args):
            outcome = inspect(*args)
            self.path.write_text(json.dumps(dict(self.original, recovery_sha256='1'*64)))
            return outcome

        with patch.object(database, 'inspect', side_effect=edited):
            self.restart(VERSION, 'invalid_receipt')

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'optional Chrome check')
    def test_open_warning_and_recovery_in_desktop(self):
        from playwright.sync_api import expect, sync_playwright

        self.approve()
        with closing(db.connect(self.db)) as conn:
            conn.execute("DELETE FROM profiles")

        def panel(server):
            server.app.personal._factory = lambda: None
            server.app.personal.schedule.background = False
            url = f'http://127.0.0.1:{server.server.server_port}/'
            with sync_playwright() as pw, closing(pw.chromium.launch(channel='chrome', headless=True, args=[
                    '--disable-background-networking', '--disable-sync', '--disable-component-update',
                    '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])) as browser:
                context = browser.new_context(locale='en-US', service_workers='block', accept_downloads=False)
                context.route('**/*', lambda r: r.continue_() if r.request.url.startswith(url) else r.abort())
                page = context.new_page()
                page.set_default_timeout(10000)
                page.goto(url)
                page.get_by_role('button', name='Review update result').click()
                settings = page.locator('#version-settings')
                expect(settings).to_be_visible()
                expect(settings).to_contain_text(f'Version {VERSION} is running with the expected publisher.')
                expect(settings).to_contain_text('A saved profile or private collection is missing')
                expect(settings).not_to_contain_text('The database passed')
                settings.get_by_text('How to recover data', exact=True).click()
                expect(settings).to_contain_text(self.original['recovery_sha256'])

        self.restart(VERSION, 'installed', panel=panel)

    def test_database_feedback_with_catalog_off(self):
        node_ok((APP_JS.parent / 'desktop-updates.js').read_text() + r"""
const assert = require('node:assert/strict');
const uiLabel = key => key;
for (const [database, label] of [
    ['ready', 'Ready'], ['changed', 'Changed'], ['missing', 'Missing'],
    ['legacy', 'Legacy'], ['unavailable', 'Unavailable'], [undefined, 'Unavailable']]) {
  const node = (tag, text) => ({tag, text, children:[], append(...items){this.children.push(...items)},
    setAttribute(){}, addEventListener(){}});
  const settings = node('div');
  const header = node('div');
  header.hidden = true;
  pwbDesktopUpdates({data:{code:'unchecked', installation:{code:'installed', database}}, settings, header,
    button:text => node('button', text), node, update:() => assert.fail()});
  assert.ok(settings.children.some(n => n.text === 'signedUpdate.installSuccess'));
  assert.ok(settings.children.some(n => n.text === 'signedUpdate.installData' + label));
  assert.equal(header.hidden, database === 'ready');
  assert.ok(JSON.stringify(settings).includes('signedUpdate.installRecoveryHint'));
}
""")

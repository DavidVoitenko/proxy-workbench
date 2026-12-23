"""One real loopback Desktop restart and recovery, with synthetic points and inert OS tools."""
from contextlib import closing
import os
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.desktop import host as desktop
from proxy_workbench.desktop.updates import desktop as updates
from proxy_workbench.delivery import update_preflight_recovery as recovery
from tests.desktop.updates import test_installed182 as installed
from tests.support.web_support import APP_JS, ServerFixture, node_ok

ROUTE = '/api/version-notice'


class DesktopRecovery(unittest.TestCase):
    prepare = installed.Installation.prepare

    def start(self, platform='win32', *, wrong_publisher=False):
        case = self.prepare(platform)
        self.assertEqual(self.finish(), 0, case.prompt.call_args_list)
        if platform == 'win32':
            case.report = ['CD' * 32 if wrong_publisher else installed.windows.native.CERT]
        (case.home / updates.STATE_NAME).rename(case.home / 'discarded-cache.json')
        self.point = case.point()
        self.settings = case.home / 'gui-settings.json'
        self.settings.write_text('{"language":"ru"}')
        server = self.enterContext(closing(ServerFixture(case.home)))
        self.client = server.client
        self.catalog = server.app.version_notice.catalog
        self.request = dict(action='catalog-restore', confirm=True, point_id=self.point.stem.split('-')[-1],
                            sha256=desktop.sha256_file(self.point), passphrase=case.password, restore_token='unused')
        self.post(self.request, 400)  # Standalone server before Desktop adoption.
        layout = desktop.Layout(case.home, case.home, case.home, 'per-user', case.home, '')
        with patch.object(desktop, 'journal'), patch.object(desktop, 'network_fingerprint', return_value=[]), \
                patch.object(desktop, 'sys', platform=platform), patch.object(desktop, 'frozen', return_value=True), \
                patch.object(desktop, 'macos_bundle', return_value=case.home / 'Proxy Workbench.app'):
            host = desktop.DesktopHost(layout, platform=platform, tray=False)
            host.adopt(server.server)
            state = self.status()
        self.assertEqual(state['code'], 'publisher_mismatch' if wrong_publisher else 'previous')
        if not wrong_publisher:
            self.request['restore_token'] = state['restore_token']
        case.run.reset_mock()
        return state

    def status(self):
        with self.catalog._condition:
            self.assertTrue(self.catalog._condition.wait_for(lambda: not self.catalog.status()['checking'], timeout=5))
        response = self.client.get(ROUTE)
        for private in (self.case.password, str(self.case.home), self.point.name, self.case.public):
            self.assertNotIn(private, response.text)
        return response.json()['catalog']['installation']

    def post(self, payload, expected=200):
        result = self.client.post(ROUTE, json=payload)
        self.assertEqual(result.status_code, expected, result.text)
        self.assertNotIn(payload['passphrase'], result.text)

    def test_explicit_private_copy_without_launch_or_replay(self):
        self.start()
        self.assertEqual(self.client.post(ROUTE, headers={'X-Workbench-Token': 'bad'}, json=self.request).status_code, 403)
        for extra in (dict(confirm=1), dict(confirm=False), dict(point_id='../untrusted'), dict(point_id=1),
                      dict(path='file'), dict(restore_to='/tmp'), dict(sha256='0' * 64), dict(restore_token='bad'),
                      dict(passphrase='too short')):
            self.post(dict(self.request, **extra), 400)
        database = self.case.home / db.DB_FILENAME
        before = desktop.sha256_file(database)
        self.post(self.request)
        self.post(self.request, 400)
        state = self.status()
        self.assertEqual(state['restore_state'], 'done')
        self.assertNotIn('restore_token', state)
        folder, = self.case.root.glob('recovered-*')
        self.assertEqual(folder.name, state['folder'])
        self.assertFalse(folder.is_symlink())
        files = recovery._open(self.point.read_bytes(), self.case.password, self.case.public)[0]
        self.assertEqual({p.name: p.read_bytes() for p in folder.iterdir()}, files)
        self.assertEqual(self.settings.read_text(), '{"language":"ru"}')
        self.assertEqual(desktop.sha256_file(database), before)
        if os.name == 'posix':
            for entry in (folder, *folder.iterdir()):
                self.assertFalse(entry.stat().st_mode & 0o077)
        self.assertFalse((self.case.home / updates.STATE_NAME).exists())
        self.case.run.assert_not_called()
        self.case.launch.assert_called_once()  # Original synthetic handoff only.

    def test_bad_password_links_changes_and_existing_target(self):
        self.start()

        def refused(**changes):
            self.post(dict(self.request, **changes))
            state = self.status()
            self.assertEqual(state['restore_state'], 'failed')
            self.assertNotEqual(state['restore_token'], self.request['restore_token'])
            self.request['restore_token'] = state['restore_token']
            self.assertNotIn('folder', state)
            self.assertFalse(list(self.case.root.glob('.pwb-recovery-*')))

        refused(passphrase='different test password')
        other = self.case.root / 'other.pwr'
        os.link(self.point, other)
        refused()
        other.unlink()
        original = self.point.read_bytes()
        self.point.write_bytes(original + b'!')
        refused()
        self.point.write_bytes(original)
        if os.name == 'posix':
            self.point.rename(other)
            self.point.symlink_to(other)
            refused()
            self.point.unlink()
            other.rename(self.point)
        self.assertFalse(list(self.case.root.glob('recovered-*')))
        existing = self.case.root / f'recovered-{updates.PRODUCT_VERSION}-{"a" * 16}'
        existing.mkdir()
        with patch.object(updates.secrets, 'token_hex', side_effect=lambda n: 'a' * (2 * n)):
            refused()
        self.assertFalse(list(existing.iterdir()))
        self.case.anchor.write_text('00' * 32)
        refused()
        self.assertEqual(list(self.case.root.glob('recovered-*')), [existing])
        self.case.run.assert_not_called()

    def test_wrong_publisher_never_accepts_password(self):
        state = self.start(wrong_publisher=True)
        self.assertNotIn('restore_token', state)
        self.post(self.request, 400)
        self.assertFalse(list(self.case.root.glob('recovered-*')))

    @unittest.skipIf(os.name == 'nt', 'POSIX disk image staging')
    def test_mac_receipt_changed_before_publication(self):
        self.start('darwin')
        publish = recovery._publish

        def replaced(*args, **kwargs):
            self.path.write_text('{}')
            return publish(*args, **kwargs)

        with patch.object(recovery, '_publish', side_effect=replaced) as attempt:
            self.post(self.request)
            self.assertEqual(self.status()['restore_state'], 'failed')
            attempt.assert_called_once()
        self.assertFalse(list(self.case.root.glob('recovered-*')))
        self.assertFalse(list(self.case.root.glob('.pwb-recovery-*')))
        self.case.run.assert_not_called()

    def test_panel_cancel_check_and_confirm(self):
        node_ok((APP_JS.parent / 'desktop-updates.js').read_text() + r"""
const assert = require('node:assert/strict');
const uiLabel = key => key;
const node = (tag, text) => ({tag, text, children:[], style:{}, append(...items){this.children.push(...items)},
  setAttribute(){}, addEventListener(name, callback){this['on'+name] = callback},
  showModal(){}, close(){this.onclose()}, remove(){this.removed=true}});
const document = {body:node('body')};
const button = (text, click) => ({tag:'button', text, click});
const settings = node('div');
const installation = {code:'previous', restore_token:'once', recovery_sha256:'a'.repeat(64)};
let sent;
pwbDesktopUpdates({data:{installation}, settings, header:node('div'), node, button, update:v=>sent=v});
const details = settings.children.find(n => n.tag === 'details');
for (const cancel of [true,false]) {
  details.children.find(n => n.tag === 'button').click();
  const dialog = document.body.children.at(-1);
  const [code,digest,password] = dialog.children.filter(n=>n.tag==='label').map(n=>n.children[0]);
  assert.equal(password.type, 'password');
  const [stop,confirm] = dialog.children.at(-1).children;
  password.value='example secret phrase';
  code.value='b'.repeat(16);
  digest.value='0'.repeat(64);
  confirm.click();
  assert.equal(sent,undefined);
  digest.value=installation.recovery_sha256;
  if (cancel) stop.click(); else confirm.click();
  assert.equal(password.value,'');
  assert.ok(dialog.removed);
}
assert.deepEqual(sent, {action:'catalog-restore', confirm:true, point_id:'b'.repeat(16),
  sha256:'a'.repeat(64), passphrase:'example secret phrase', restore_token:'once'});
""")

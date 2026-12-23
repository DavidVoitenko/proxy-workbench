"""Desktop migration and rollback with synthetic files and a disposable GUI."""
import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base import local_files as corporate_bundle
from proxy_workbench.desktop.updates import version_notice
from tests.project import test_group_keyboard as keyboard
from tests.support import web_support
from tests.support.offline_guard import offline_network


SOURCE = (b'\xef\xbb\xbffunction FindProxyForURL(url, host) {\r\n'
          b' if (dnsDomainIs(host, "news.example")) return "PROXY corp.example:8080";\r\n'
          b'}')
URLS = b'https://news.example/secret-path\n\nhttps://old.example/\nhttps://other.example/\n'
PREVIOUS = dict(schema=1, rules=[dict(match='old.example', action='allow')])
POLICY = dict(schema=1, rules=[dict(match=name, action='allow') for name in ('news.example', '*.news.example')])


def encode(value):
    return base64.b64encode(value).decode()


def inputs(source=SOURCE):
    return dict(pac_base64=encode(source), urls_base64=encode(URLS),
                approved_proxy='http://corp.example:8080', confirm_sha256=hashlib.sha256(source).hexdigest())


class DesktopMigration(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.gui = web_support.ServerFixture(self.home)
        self.addCleanup(self.gui.close)
        self.key = self.post('save', name='Lab', port=8981)['groups'][0]['id']
        self.post('policy-set', policy=PREVIOUS)
        self.config = self.home / 'group-ports.json'

    def post(self, action, error=None, **data):
        if action != 'save':
            data.setdefault('id', self.key)
        reply = self.gui.client.post('/api/group-ports', json=dict(action=action, **data))
        self.assertEqual(reply.status_code, 400 if error else 200, reply.text[:200])
        if error:
            self.assertEqual(reply.json()['code'], error)
            self.assertNotIn('example', reply.text)
        if action.startswith('corp-pac-'):
            for hidden in ('corp.example', 'secret-path', 'other.example', 'FindProxyForURL', str(self.home)):
                self.assertNotIn(hidden, reply.text)
        return reply.json()

    def plan(self):
        preview = self.post('corp-pac-preview', **inputs())
        return dict(inputs(), expect_revision=preview['current_revision'], confirm=preview['confirm'])

    def test_compare_backup_restore(self):
        before = self.config.read_bytes()
        preview = self.post('corp-pac-preview', **inputs())
        self.assertEqual(preview['summary'], dict(newly_allowed=1, newly_blocked=1, unchanged=1))
        self.assertEqual([row['input_line'] for row in preview['rows']], [1, 3, 4])
        self.assertEqual(preview['policy'], POLICY)
        self.assertFalse(preview['applied'] or preview['upstream_pinned'])
        self.assertEqual(self.config.read_bytes(), before)
        self.assertFalse(list(self.home.glob('pac-*.json')))
        for previous in (PREVIOUS, None, dict(schema=1, rules=[]), PREVIOUS):
            if previous is None:
                self.post('policy-clear')
            else:
                self.post('policy-set', policy=previous)
            result = self.post('corp-pac-import', **self.plan())
            self.assertFalse(result['groups'][0]['running'])
            self.assertEqual(self.post('policy-get')['policy'], POLICY)
            pin = result['pac_result']['backup_sha256']
            backup = self.home / f'pac-{pin}.json'
            self.assertEqual(hashlib.sha256(backup.read_bytes()).hexdigest(), pin)
            if os.name == 'posix':
                self.assertFalse(backup.stat().st_mode & 0o077)
            self.assertEqual(json.loads(backup.read_bytes())['previous'], previous)
            result = self.post('corp-pac-restore', confirm_backup_sha256=pin)
            self.assertFalse(result['groups'][0]['running'])
            self.assertEqual(self.post('policy-get')['policy'], previous)

    def test_no_remote_or_unsupported_inputs(self):
        before = self.config.read_bytes()
        for change in (dict(pac_url='https://invalid.test/a'), dict(pac_base64='not base64'),
                       dict(pac_base64=encode(b'x' * 65537)), dict(confirm_sha256='0' * 64),
                       dict(approved_proxy='http://user:pass@corp.example:8080'),
                       dict(approved_proxy='http://other.example:8080'),
                       dict(urls_base64=encode(b'https://news.example/?token=hidden')),
                       inputs(SOURCE.replace(b'PROXY corp.example:8080', b'DIRECT')),
                       inputs(SOURCE.replace(b'dnsDomainIs', b'eval'))):
            self.post('corp-pac-preview', 'invalid_corporate_pac', **dict(inputs(), **change))
        self.assertEqual(self.config.read_bytes(), before)

    def test_stopped_and_confirmed_only(self):
        plan = self.plan()
        before = self.config.read_bytes()
        with patch.dict(self.gui.app.groups()._listeners, {self.key: object()}):
            for operation in ('preview', 'import', 'restore'):
                self.post('corp-pac-' + operation, 'stop_first', **plan)
        for override in (dict(confirm=''), dict(expect_revision=''), dict(urls_base64=encode(URLS + b'\n'))):
            self.post('corp-pac-import', 'pac_review_changed', **dict(plan, **override))
        with patch.object(corporate_bundle, 'publish_private_file', side_effect=OSError):
            self.post('corp-pac-import', 'pac_backup_failed', **plan)
        self.assertEqual(self.config.read_bytes(), before)
        self.post('policy-clear')
        self.post('corp-pac-import', 'pac_review_changed', **plan)
        self.assertFalse(list(self.home.glob('pac-*.json')))
        self.assertIsNone(self.post('policy-get')['policy'])

    def test_foreign_stale_or_damaged_backup(self):
        pin = self.post('corp-pac-import', **self.plan())['pac_result']['backup_sha256']
        other = self.post('save', name='Other', port=8982)['groups'][1]['id']
        self.post('policy-set', id=other, policy=POLICY)
        self.post('corp-pac-restore', 'pac_backup_failed', id=other, confirm_backup_sha256=pin)
        self.post('policy-clear')
        self.post('corp-pac-restore', 'pac_backup_failed', confirm_backup_sha256=pin)
        self.post('policy-set', policy=POLICY)
        (self.home / f'pac-{pin}.json').write_bytes(b'changed')
        self.post('corp-pac-restore', 'pac_backup_failed', confirm_backup_sha256=pin)
        self.assertEqual(self.post('policy-get')['policy'], POLICY)

    @unittest.skipUnless(shutil.which('node'), 'node is required')
    def test_panel_file_selection_confirmation_and_undo(self):
        # Replay the actual endpoint responses and verify the corresponding
        # DOM events produce byte-for-byte identical requests, without a browser.
        state = self.gui.app.groups().status()
        preview = self.post('corp-pac-preview', **inputs())
        plan = self.plan()
        applied = self.post('corp-pac-import', **plan)
        pin = applied['pac_result']['backup_sha256']
        restored = self.post('corp-pac-restore', confirm_backup_sha256=pin)
        steps = [[None, state], [dict(action='policy-get', id=self.key), dict(policy=PREVIOUS)],
                 [dict(action='corp-pac-preview', id=self.key, **inputs()), preview],
                 [dict(action='corp-pac-import', id=self.key, **plan), applied],
                 [dict(action='policy-get', id=self.key), dict(policy=POLICY)],
                 [dict(action='corp-pac-restore', id=self.key, confirm_backup_sha256=pin), restored],
                 [dict(action='policy-get', id=self.key), dict(policy=PREVIOUS)]]
        fixture = 'const steps = ' + json.dumps(steps) + ';\n' + r"""
let currentTab = 'gateway', lang = 'en', approved = false;
const t = key => key, confirm = () => approved, publicPauseText = () => '';
const expected = steps[2][0], id = expected.id, pin = steps[3][1].pac_result.backup_sha256;
const received = [];
async function api(path, body) {
  const [request, result] = steps.shift();
  received.push([path, body ?? null, request]);
  return result;
}
"""
        web_support.node_ok(keyboard.NODE + fixture + web_support.panel_script(
            web_support.APP_JS.parent / 'group-ports.js') + r"""
(async () => {
  await tick();
  await action('policy:' + id).click();
  const panel = root.tree.find(el=>el.tag==='details' && el.tree.some(x=>x.text==='Import destinations from a corporate PAC'));
  panel.open = true;
  const [source, urls, hash, proxy] = panel.tree.filter(el=>el.tag==='input');
  for (const [input, text] of [[source, expected.pac_base64], [urls, expected.urls_base64]]) {
    const bytes = Buffer.from(text, 'base64');
    input.files = [{size:bytes.length, arrayBuffer:async()=>bytes}];
    input.events.change();
  }
  hash.value = expected.confirm_sha256;
  proxy.value = expected.approved_proxy;
  await button('Compare with saved rules').click();
  const apply = button('Back up and replace rules');
  await apply.click();
  assert.equal(steps.length, 4);
  approved = true;
  await apply.click();
  assert.equal(active().value, pin);
  await button('Restore previous rules').click();
  assert.equal(steps.length, 0);
  for (const [path, body, request] of received) {
    assert.equal(path, '/api/group-ports');
    assert.deepEqual(body, request);
  }
})().catch(err=>{console.error(err);process.exitCode=1;});
""")

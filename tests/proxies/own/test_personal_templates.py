"""Private export templates with a disposable session vault and synthetic records."""
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import desk as personal
from tests.web import test_personal_ui
from tests.support.web_support import node_ok, panel_script


class ExportTemplateTest(unittest.TestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desk = personal.PersonalDesk(home, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)
        text = 'https://demo:demo%40123@proxy.example:8443\nsocks5://[2001:db8::1]:1080'
        ticket = self.desk.handle('preview', {'text': text})['ticket']
        rows = self.desk.handle('import', dict(ticket=ticket, storage='session', note='test note'))['items']
        self.ids = [row['id'] for row in sorted(rows, key=lambda row: not row['auth'])]

    def export(self, template, **params):
        return self.desk.handle('export', dict(ids=self.ids, format='template', template=template, **params))

    def test_public_fields_do_not_read_vault_and_skip_expired(self):
        self.desk.handle('update', dict(ids=self.ids[1:], expires='2000-01-01'))
        with patch.object(self.desk._session, 'get', side_effect=AssertionError):
            for options in ({}, dict(include_credentials=True, confirm=True)):
                result = self.export('{scheme}://{host}:{port} | {country} | {note}', **options)
                self.assertEqual(result, dict(content='https://proxy.example:8443 |  | test%20note\n',
                                              filename='my-proxies.txt', skipped=1))

    def test_either_credential_requires_both_flags_and_only_requested_fields_appear(self):
        with patch.object(self.desk._session, 'get', side_effect=AssertionError):
            for key in ('{username}', '{password}'):
                for options in ({}, dict(confirm=True), dict(include_credentials=True),
                                dict(include_credentials=1, confirm=True), dict(include_credentials=True, confirm=1)):
                    with self.assertRaisesRegex(personal.PersonalError, '^confirmation_required$'):
                        self.export('{host}:' + key, **options)
        flags = dict(include_credentials=True, confirm=True)
        self.assertEqual(self.export('{username}@{host}:{port}', **flags)['content'],
                         'demo@proxy.example:8443\n@[2001:db8::1]:1080\n')
        self.assertEqual(self.export('{scheme}://{username}:{password}@{host}:{port}', **flags)['content'],
                         'https://demo:demo%40123@proxy.example:8443\nsocks5://:@[2001:db8::1]:1080\n')

    def test_data_cannot_inject_separators_or_fields(self):
        self.desk.handle('update', dict(ids=self.ids, note='-x|{password}, @é;/=%'))
        self.desk.handle('rotate', dict(ids=self.ids[:1], password='=x;:,|/@%'))
        result = self.export('{host}|{password}|{note}', include_credentials=True, confirm=True)
        self.assertEqual(result['content'].splitlines()[0],
                         'proxy.example|%3Dx%3B%3A%2C%7C%2F%40%25|%2Dx%7C%7Bpassword%7D%2C%20%40%C3%A9%3B%2F%3D%25')

    def test_reject_controls_in_exported_values_without_echo(self):
        for char in ('\x7f', '\x85', '\u2028', '\u2029', '\u202e'):
            self.desk.handle('update', dict(ids=self.ids, note='canary' + char + 'hidden'))
            with self.assertRaisesRegex(personal.PersonalError, '^invalid_record$'):
                self.export('{note}')

    def test_ipv6_zone_cannot_inject_fields_after_endpoint_normalization(self):
        item = dict(status='unchecked', auth=False, proxy='http://[fe80::1%25a|b]:80')
        with self.assertRaisesRegex(personal.PersonalError, '^invalid_record$'):
            self.desk.export([item], dict(format='template', template='{host}|{port}'))

    def test_invalid_templates_fail_before_resolving_credentials(self):
        with patch.object(self.desk._session, 'get', side_effect=AssertionError):
            for template in (None, [], {}, '', ' ', '{password!r}', '{host.__class__}', '{password[0]}',
                             '{scheme}://secret@{host}', '{host}{port}', '{host}:' * 2, '{host}|{host}',
                             '{url}', '{secret_ref}', '{password}\0', '{host}\r\n', '{port}\u202e',
                             '{host}' + ' ' * 128 + '{port}', '<script>', 'https://{host}', '={host}'):
                with self.assertRaisesRegex(personal.PersonalError, '^invalid_template$'):
                    self.export(template, include_credentials=True, confirm=True)


@unittest.skipUnless(shutil.which('node'), 'node is required')
class ExportTemplateBrowserTest(unittest.TestCase):
    def test_template_files_preview_and_confirmation(self):
        node_ok(test_personal_ui.HARNESS + panel_script(test_personal_ui.SCRIPT) + r"""
(async () => {
  answer(data);
  await click('My proxies');
  select(accountBox(1));
  await click('Export');
  const format = byTag('select').find(el => el.children.some(opt => opt.value === 'template'));
  format.value = 'template';
  format.events.change();
  const pattern = byType('text').find(el => el.value.includes('{host}'));
  const file = byType('file')[0];
  const include = byTag('label').find(el => el.textContent === 'Include passwords').children[0];
  const preview = byTag('code').find(el => el.textContent === 'https://proxy.example:8443');
  assert.ok(preview && include.disabled);
  pattern.selectionStart = pattern.selectionEnd = pattern.value.length;
  pattern.setRangeText = (text, start, end) => {
    pattern.value = pattern.value.slice(0, start) + text + pattern.value.slice(end);
  };
  await click('{country}');
  assert.equal(preview.textContent, 'https://proxy.example:8443:DE');
  const source = '{scheme}://{username}:{password}@{host}:{port}|{country}|{note}';
  pattern.value = source;
  pattern.events.input();
  assert.equal(preview.textContent, 'https://demo:demo%40123@proxy.example:8443|DE|test%20note');
  assert.ok(!include.checked && !include.disabled);
  await click(uiLabel('personal.templateSave'));
  assert.equal(await downloads[0].text(), source);
  include.checked = true;
  async function load(text) {
    file.files = [{size:text.length, text:async () => text}];
    file.events.change();
    await tick();
  }
  for (const invalid of [hidden, 'https://{host}', '{password}\n', '{host}|{host}', ' '.repeat(129)]) {
    await load(invalid);
    assert.equal(pattern.value, '');
    assert.ok(!include.checked && !root.textContent.includes(hidden));
    await click(uiLabel('personal.templateSave'));
    await click('Download file');
    assert.equal(downloads.length, 1);
  }
  await load(await downloads[0].text());
  assert.equal(pattern.value, source);
  await click('Download file');
  include.checked = true;
  await click('Download file');
  assert.ok(!include.checked);
  assert.equal(calls.length, 1);
  include.checked = accepted = true;
  answer({content:hidden,filename:'my-proxies.txt',skipped:0});
  await click('Download file');
  assert.deepEqual(calls.at(-1), ['/api/personal/export',
    {ids:['b'], format:'template', template:source, include_credentials:true, confirm:true}]);
  assert.equal(await downloads[1].text(), hidden);
  assert.ok(!include.checked && !root.textContent.includes(hidden));
})().catch(err => { console.error(err); process.exitCode = 1; });
""")

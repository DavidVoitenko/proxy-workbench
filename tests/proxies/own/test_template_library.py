"""Public template definitions, local persistence and the credential boundary."""
import json
import os
from pathlib import Path
import shutil
import stat
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import desk as personal
from tests.web import test_personal_ui
from tests.support.web_support import node_ok, panel_script


STORAGE = r"""
let storageCalls = 0;
const localStorage = {setItem(){ storageCalls++; }, getItem(){ storageCalls++; }};
"""

SETUP = r"""
const add = uiLabel('personal.templateAdd'), remove = uiLabel('personal.templateRemove');
const share = uiLabel('personal.templateShare'), list = uiLabel('personal.templateLibrary');
const endpoint = '/api/personal/export-templates';
const patternText = '{username}:{password}@{host}:{port} | {note}';
const definition = JSON.stringify({version:1, template:patternText});
let include, pattern, library, file;
async function openBuilder() {
  await click('Export');
  const format = byTag('select').find(el => el.children.some(opt => opt.value === 'template'));
  format.value = 'template';
  format.events.change();
  library = byTag('label').find(el => el.textContent === uiLabel('personal.templateChoose')).children[1];
  pattern = byType('text').find(el => el.value.includes('{host}'));
  file = byType('file')[0];
  include = byTag('label').find(el => el.textContent === 'Include passwords').children[0];
}
async function load(text, name='file.json') {
  file.files = [{name, size:text.length, text:async () => text}];
  file.events.change();
  await tick();
}
answer(data);
await click('My proxies');
select(accountBox(1));
await openBuilder();
"""


@unittest.skipUnless(shutil.which('node'), 'node is required')
class TemplateLibraryTest(unittest.TestCase):
    def run_js(self, checks):
        node_ok(test_personal_ui.HARNESS + STORAGE + panel_script(test_personal_ui.SCRIPT) +
                '\n(async()=>{\n' + SETUP + checks +
                '\nassert.equal(storageCalls, 0);\n})().catch(err=>{console.error(err);process.exitCode=1;});')

    def test_share_and_reopen_require_fresh_confirmation(self):
        self.run_js(r"""
await load(' { "template": "' + patternText + '",\n "version": 1 } ');
assert.equal(pattern.value, patternText);
assert.equal(calls.length, 1);
assert.ok(!include.checked && !include.disabled);
include.checked = true;
answer({version:1, templates:[patternText]});
await click(add);
assert.deepEqual(calls.at(-1), [endpoint, {action:'add', template:patternText}]);
assert.ok(button(add).disabled && !include.checked);
await click(share);
assert.equal(await downloads[0].text(), definition);
await openBuilder();
answer({version:1, templates:[patternText]});
await click(list);
assert.deepEqual(calls.at(-1), [endpoint, {}]);
assert.equal(library.children.length, 2);
assert.equal(library.children[1].textContent, patternText);
include.checked = true;
library.value = patternText;
library.events.change();
assert.equal(pattern.value, patternText);
assert.ok(!include.checked && !include.disabled);
await click('Download file');
include.checked = true;
await click('Download file');
assert.ok(!include.checked);
assert.equal(calls.length, 3);
accepted = include.checked = true;
answer({content:hidden, filename:'my-proxies.txt', skipped:0});
await click('Download file');
assert.deepEqual(calls.at(-1), ['/api/personal/export',
  {ids:['b'], format:'template', template:patternText, include_credentials:true, confirm:true}]);
assert.equal(await downloads[1].text(), hidden);
answer({version:1, templates:[]});
await click(remove);
assert.deepEqual(calls.at(-1), [endpoint, {action:'remove', template:patternText}]);
assert.ok(library.disabled);
assert.equal(pattern.value, patternText);
await openBuilder();
await load(await downloads[0].text());
assert.equal(pattern.value, patternText);
assert.equal(calls.length, 5);
""")

    def test_bad_file_never_enters_editor_storage_or_export(self):
        self.run_js(r"""
const invalid = [hidden, 'https://{host}', '{scheme}://user:' + hidden + '@{host}',
  '{host}|{host}', '{host}\r\n', '{port}\u202e', '{host.__class__}', '{password!r}',
  '{password[0]}', '{secret_ref}', '$' + '{host}', '={host}', '{port}' + ' '.repeat(129) + '{host}'];
for (const value of invalid) {
  pattern.value = value;
  pattern.events.input();
  assert.ok(button(share).disabled && button(add).disabled);
}
for (const raw of [patternText, 'null', '[1]', '{', ' '.repeat(1024) + definition,
    '{"version":2,"version":1,"template":"{host}"}',
    '{"version":1,"template":"private-test-marker","template":"{host}"}',
    '{"version":1,"template":"{host}","__proto__":{}}',
    JSON.stringify({version:1, template:patternText, username:hidden}),
    JSON.stringify({version:1, template:patternText, confirm:true}),
    ...['1', true, null, 2, undefined].map(version => JSON.stringify({version,template:patternText})),
    ...[...invalid, 42, [patternText], {}, null].map(template => JSON.stringify({version:1,template}))]) {
  include.checked = true;
  await load(raw);
  assert.equal(pattern.value, '');
  assert.ok(!include.checked && include.disabled);
  assert.ok(root.textContent.includes(uiLabel('personal.templateFileError')));
  assert.ok(!root.textContent.includes(hidden));
  await click(add);
  await click(share);
  await click('Download file');
}
assert.equal(downloads.length, 0);
assert.equal(calls.length, 1);
""")

    def test_library_errors_do_not_block_sharing(self):
        self.run_js(r"""
const full = Array.from({length:32}, (_, i) => '{host}' + ':'.repeat(i + 1) + '{port}');
for (const templates of [{}, [hidden], [patternText, patternText], [...full, patternText]]) {
  answer({version:1, templates});
  await click(list);
  assert.ok(root.textContent.includes(uiLabel('personal.templateStorageError')));
  assert.ok(!root.textContent.includes(hidden));
}
answer({version:1, templates:full});
await click(list);
assert.ok(button(add).disabled && root.textContent.includes(uiLabel('personal.templateLibraryFull')));
library.value = full[0];
library.events.change();
responses.push(async () => { throw Error(hidden); });
await click(remove);
assert.equal(library.value, full[0]);
assert.ok(root.textContent.includes(uiLabel('personal.templateStorageError')));
await load(definition);
await click(share);
assert.equal(await downloads[0].text(), definition);
assert.ok(!root.textContent.includes(hidden));
""")


class TemplateLibraryStorageTest(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.home / 'export-templates.json'
        self.desk = self.open_desk()

    def open_desk(self):
        desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: None)
        self.addCleanup(desk.close)
        return desk

    def request(self, **body):
        return self.desk.handle('export-templates', body)

    def test_persistence_limit_updates_and_no_private_data_access(self):
        entries = ['{host}' + ':' * i + '{password}' for i in range(1, 33)]
        with patch.object(self.desk, '_selected', side_effect=AssertionError), \
                patch.object(self.desk, '_vault', side_effect=AssertionError):
            self.assertEqual(self.request(), dict(version=1, templates=[]))
            self.assertFalse(self.path.exists())
            for pattern in entries:
                self.request(action='add', template=pattern)
            self.assertEqual(self.request(action='add', template=entries[0])['templates'], entries)
            with self.assertRaisesRegex(personal.PersonalError, '^template_limit$'):
                self.request(action='add', template='{note}')
        self.assertEqual(list(self.home.iterdir()), [self.path])
        self.assertEqual(json.loads(self.path.read_text()), dict(version=1, templates=entries))
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        self.desk.close()
        self.desk = self.open_desk()
        self.assertEqual(self.request()['templates'], entries)
        self.assertEqual(self.request(action='remove', template=entries[0])['templates'], entries[1:])
        self.assertEqual(self.request()['templates'], entries[1:])

    def test_reject_values_unknown_fields_and_invalid_actions(self):
        for malformed in (dict(ids=['private']), dict(action='add', template='{host}', confirm=True),
                          dict(action='remove', template='{host}', password='private'),
                          dict(action='edit', template='{port}'), dict(action='add')):
            with self.assertRaisesRegex(personal.PersonalError, '^invalid_request$'):
                self.request(**malformed)
        for pattern in (None, {}, '{host}:private', '{password}\n', 'https://{host}', '{host.__class__}'):
            with self.assertRaisesRegex(personal.PersonalError, '^invalid_template$'):
                self.request(action='add', template=pattern)
        self.assertFalse(self.path.exists())

    def test_invalid_or_unwritable_file_is_never_replaced(self):
        for raw in [b'\xff', b'x' * 8193, b'{}', b'{"version":1,"version":1,"templates":[]}',
                    b'{"version":true,"templates":[]}', b'{"version":2,"templates":[]}',
                    b'{"version":1,"templates":["private"]}', b'{"version":1,"templates":["{host}","{host}"]}',
                    b'{"version":1,"templates":[],"secret":"private"}']:
            self.path.write_bytes(raw)
            with self.assertRaisesRegex(personal.PersonalError, '^template_storage$'):
                self.request(action='add', template='{port}')
            self.assertEqual(self.path.read_bytes(), raw)
        raw = b'{"version":1,"templates":["{host}"]}'
        self.path.write_bytes(raw)
        with patch('proxy_workbench.proxies.own.export_templates.os.replace', side_effect=OSError('private')):
            with self.assertRaisesRegex(personal.PersonalError, '^template_storage$'):
                self.request(action='add', template='{port}')
        self.assertEqual(self.path.read_bytes(), raw)
        self.assertEqual(list(self.home.iterdir()), [self.path])

    @unittest.skipUnless(os.name == 'posix', 'symlink test')
    def test_refuse_symlinked_library(self):
        target = self.home / 'other.json'
        target.write_text('{"version":1,"templates":[]}')
        self.path.symlink_to(target)
        with self.assertRaisesRegex(personal.PersonalError, '^template_storage$'):
            self.request(action='add', template='{country}')
        self.assertTrue(self.path.is_symlink())
        self.assertEqual(target.read_text(), '{"version":1,"templates":[]}')

"""One-way view merge on two temporary workspaces, with genuine encrypted input."""
from contextlib import closing, redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import select
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench.web import app as gui
from proxy_workbench.workspace import settings_transfer as transfer
from tests.support.offline_guard import offline_network


PASSWORD = 'Synthetic phrase 2026!'
PRIVATE = 'PRIVATE-canary'


def view(name, country='NL'):
    return dict(name=name, query=dict(view='fresh', country=country), columns=['proxy', 'country'])


class SettingsMerge(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch('sqlite3.connect', side_effect=AssertionError('unexpected database')))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.enterContext(closing(gui.App(self.home / 'source')))
        self.app = self.enterContext(closing(gui.App(self.home / 'destination')))
        for item in (view('Office', 'DE'), view('Existing'), view('For later'), view('New')):
            self.source.store_view(item)
        self.app.store_view(view('Office'))
        self.app.store_view(view('Existing'))
        self.old = self.app.saved_views()
        self.path = self.app.views.path
        self.settings = self.app.data / 'gui-settings.json'
        self.settings.write_text(json.dumps({'local': PRIVATE}), encoding='utf-8')
        self.original = self.settings.read_bytes()
        self.enterContext(patch.object(self.app, 'start', side_effect=AssertionError('unexpected job')))
        self.local = self.home / 'local.json'
        self.local.write_text(json.dumps(self.app.export_views()), encoding='utf-8')
        self.bundle = self.home / 'incoming.pwsettings'
        self.output = self.home / 'merged.json'
        self.bundle.write_bytes(self.encrypt(self.source.export_views()))

    def tearDown(self):
        self.assertEqual(self.settings.read_bytes(), self.original)

    def encrypt(self, doc):
        with patch.object(transfer.getpass, 'getpass', return_value=PASSWORD):
            return transfer._encrypt(json.dumps(doc).encode())

    def preview(self, **options):
        return transfer.merge_views(self.app, self.bundle.read_bytes(), PASSWORD, **options)

    def test_exact_diff_sorted_selection_and_repeat_are_non_destructive(self):
        before = self.path.read_bytes()
        selected = [4, 1, 2]
        plan = self.preview(selected=selected)
        self.assertEqual(plan['total'], 4)
        self.assertEqual(plan['entries'], [
            dict(index=1, name='Office', final_name='Office (2)', action='add'),
            dict(index=2, name='Existing', final_name='Existing', action='skip'),
            dict(index=4, name='New', final_name='New', action='add')])
        self.assertEqual(self.path.read_bytes(), before)
        for marker in ('country', 'query', 'columns', 'NL', 'DE', PRIVATE, PASSWORD):
            self.assertNotIn(marker, json.dumps(plan))
        result = self.preview(selected=selected, confirm=True, preview_token=plan['preview_token'])
        self.assertEqual(result, dict(added=['Office (2)', 'New'], skipped=['Existing']))
        self.assertEqual(self.app.saved_views()[:2], self.old)
        self.assertEqual(self.app.export_views()['views'], [
            view('Office'), view('Existing'), view('Office (2)', 'DE'), view('New')])
        again = self.preview(selected=selected)
        self.assertFalse(again['added'])
        with patch.object(self.app.views, 'write', side_effect=AssertionError('unexpected rewrite')):
            self.preview(selected=selected, confirm=True, preview_token=again['preview_token'])

    def test_confirmation_is_bound_to_ciphertext_selection_destination_and_state(self):
        token = self.preview(selected=[1])['preview_token']
        other = self.encrypt(self.source.export_views())
        self.assertNotEqual(other, self.bundle.read_bytes())
        with self.assertRaises(gui.ViewsImportChanged):
            transfer.merge_views(self.app, other, PASSWORD, selected=[1], confirm=True, preview_token=token)
        with self.assertRaises(gui.ViewsImportChanged):
            self.preview(selected=[2], confirm=True, preview_token=token)
        with self.assertRaises(gui.ViewsImportChanged):
            self.preview(confirm=True)
        self.app.store_view(view('Local change'))
        updated = self.path.read_bytes()
        with self.assertRaises(gui.ViewsImportChanged):
            self.preview(selected=[1], confirm=True, preview_token=token)
        self.assertEqual(self.path.read_bytes(), updated)
        self.assertIn('Local change', [row['name'] for row in self.app.saved_views()])

    def test_corrupt_storage_pending_write_and_failed_atomic_update_preserve_original(self):
        token = self.preview()['preview_token']
        before = self.path.read_bytes()
        pending = self.path.with_name(self.path.name + '.tmp')
        pending.write_bytes(b'other writer')
        with self.assertRaises(transfer.TransferError):
            self.preview(confirm=True, preview_token=token)
        self.assertEqual(pending.read_bytes(), b'other writer')
        pending.unlink()
        with patch.object(os, 'replace', side_effect=OSError(PRIVATE)), self.assertRaises(OSError):
            self.preview(confirm=True, preview_token=token)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertFalse(pending.exists())
        self.assertFalse(list(self.path.parent.glob('.pwb-tmp-*')))
        self.path.write_bytes(b'{"views":[],"views":[]}')
        with self.assertRaises(transfer.TransferError):
            self.preview()
        self.assertEqual(self.path.read_bytes(), b'{"views":[],"views":[]}')

    def test_merge_into_empty_workspace_and_conflicting_selection(self):
        app = self.enterContext(closing(gui.App(self.home / 'new')))
        encrypted = self.bundle.read_bytes()
        plan = transfer.merge_views(app, encrypted, PASSWORD, selected=[1, 3])
        self.assertFalse(app.views.path.exists())
        with self.assertRaises(gui.ViewsImportChanged):
            transfer.merge_views(app, encrypted, PASSWORD, selected=[1, 2],
                                 confirm=True, preview_token=plan['preview_token'])
        self.assertFalse(app.views.path.exists())
        transfer.merge_views(app, encrypted, PASSWORD, selected=[1, 3],
                             confirm=True, preview_token=plan['preview_token'])
        self.assertEqual(app.export_views()['views'], [view('Office', 'DE'), view('For later')])
        self.assertFalse((app.data / 'gui-settings.json').exists())

    def test_refuses_bad_choice_secret_fields_and_wrong_password_without_echo(self):
        original = self.path.read_bytes()
        for bad in ([], [True], [0], [1,1], [5], '1', [1.0]):
            with self.subTest(bad=bad), self.assertRaises(transfer.TransferError):
                self.preview(selected=bad)
        with self.assertRaises(transfer.TransferError):
            self.preview(confirm=1)
        for raw, password in [(self.bundle.read_bytes(), PASSWORD+'!'), (b'invalid', PASSWORD)]:
            with self.assertRaises(transfer.TransferError):
                transfer.merge_views(self.app, raw, password)
        for change in (dict(name='192.0.2.7'), dict(name='example.invalid:8000'),
                       dict(name='http://example.invalid/path'), dict(query={'q':'192.0.2.7:8080'}),
                       dict(query={'tag':PRIVATE}), dict(query={'collection':'personal'})):
            doc = self.source.export_views()
            doc['views'][0].update(change)
            blob = self.encrypt(doc)
            with self.assertRaises(transfer.TransferError) as error:
                transfer.merge_views(self.app, blob, PASSWORD)
            self.assertNotIn(PRIVATE, str(error.exception))
        self.assertEqual(self.path.read_bytes(), original)

    def test_literal_names_survive_preview_apply_and_cli_on_both_computers(self):
        labels = ['<b>Omitted</b>', 'Европа / Азия [QA] (2)', 'Week 1.2: NL, DE & FR!', '«Office» — 95%']
        incoming = self.source.export_views()
        incoming['views'] = [view(label, 'DE') for label in labels]
        self.bundle.write_bytes(self.encrypt(incoming))
        self.app.store_view(view(labels[0]))
        self.local.write_text(json.dumps(self.app.export_views()))
        before = self.path.read_bytes()
        preview = self.preview()
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual([entry['name'] for entry in preview['entries']], labels)
        proposed = [labels[0] + ' (2)', *labels[1:]]
        self.assertEqual(preview['added'], proposed)
        result = self.preview(confirm=True, preview_token=preview['preview_token'])
        self.assertEqual(result['added'], proposed)
        self.cli(['MERGE'], expected=0)
        self.assertEqual(json.loads(self.output.read_bytes()), self.app.export_views())

    def test_punctuation_never_admits_links_addresses_secret_text_or_controls(self):
        original = self.path.read_bytes()
        for label in ('Address [2001:db8::1]', 'server:8000', 'Host 192.0.2.1', 'user:pass@fixture',
                      'Host 192%2e0%2e2%2e1', 'https%3A%2F%2Fexample.invalid%2F', '//example.invalid/a',
                      'www.example.invalid', 'URL https：／／host', 'item\x1b[31m', 'bidi\u202e', 'one%0Atwo',
                      'Authorization: Basic synthetic', 'Token=demo', 'secret: demo', 'name ' + PASSWORD):
            with self.subTest(label=label), self.assertRaises(transfer.TransferError):
                transfer._mergeable(dict(kind=gui.VIEWS_KIND, views=[view(label)]), PASSWORD)
        self.assertEqual(self.path.read_bytes(), original)

    def cli(self, response, *args, expected=1):
        output = io.StringIO()
        with patch.object(transfer.getpass, 'getpass', return_value=PASSWORD), \
                patch('builtins.input', side_effect=response), redirect_stdout(output), redirect_stderr(output):
            code = transfer.main(['merge-views', str(self.bundle), str(self.output),
                                  '--local', str(self.local), *args])
        self.assertEqual(code, expected, output.getvalue())
        for marker in (PASSWORD, PRIVATE, 'preview_token', str(self.home), 'country'):
            self.assertNotIn(marker, output.getvalue())
        return output.getvalue()

    def test_cli_previews_before_confirmation_and_publishes_only_a_new_valid_file(self):
        original = self.local.read_bytes()
        before = self.path.read_bytes()
        args = ('--select', '1,2,4')
        text = self.cli(['no'], *args)
        self.assertFalse(self.output.exists())
        self.assertIn('1 add Office -> Office (2)', text)
        self.assertIn('2 skip Existing -> Existing', text)
        self.assertNotIn('For later', text)
        self.cli(['MERGE'], *args, expected=0)
        self.assertEqual(self.local.read_bytes(), original)
        self.assertEqual(self.path.read_bytes(), before)
        merged = json.loads(self.output.read_bytes())
        self.assertEqual(merged['views'], [view('Office'), view('Existing'), view('Office (2)', 'DE'), view('New')])
        plan = self.app.views_import({'document':merged})
        self.assertEqual(plan['added'], ['Office (2)', 'New'])
        self.cli(AssertionError('existing output must not prompt'))
        self.assertEqual(json.loads(self.output.read_bytes()), merged)

    def test_cli_refuses_changed_local_export_and_concurrent_creator(self):
        def changed(_):
            self.local.write_text(PRIVATE)
            return 'MERGE'

        self.cli(changed)
        self.assertFalse(self.output.exists())
        self.assertEqual(self.local.read_text(), PRIVATE)
        self.local.write_text(json.dumps(self.app.export_views()))

        def claimed(_):
            self.output.write_text(PRIVATE)
            return 'MERGE'

        self.cli(claimed)
        self.assertEqual(self.output.read_text(), PRIVATE)
        self.assertEqual(list(self.home.glob('.pwb-transfer-*')), [])

    @unittest.skipUnless(hasattr(os, 'openpty'), 'requires an isolated pseudo-terminal')
    def test_module_prompt_never_echoes_the_passphrase_and_waits_for_confirmation(self):
        master, slave = os.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        argv = [sys.executable, '-m', 'proxy_workbench.settings_transfer', 'merge-views',
                str(self.bundle), str(self.output), '--local', str(self.local), '--select', '1,4']
        transcript = bytearray()

        def wait_for(marker):
            deadline = time.monotonic() + 30
            while marker not in transcript:
                remaining = deadline - time.monotonic()
                self.assertGreater(remaining, 0, f'terminal prompt timed out (rc={process.poll()})')
                if select.select([master], [], [], min(remaining, 0.5))[0]:
                    chunk = os.read(master, 2048)
                    if chunk:
                        transcript.extend(chunk)
                        continue
                if process.poll() is not None:
                    self.fail(f'process exited early with rc={process.returncode}')

        with subprocess.Popen(argv, stdin=slave, stdout=slave, stderr=slave, start_new_session=True) as process:
            try:
                wait_for(b'Passphrase: ')
                os.write(master, PASSWORD.encode() + b'\n')
                wait_for(b'Type MERGE')
                self.assertFalse(self.output.exists())
                self.assertIn(b'Office -> Office (2)', transcript)
                self.assertNotIn(PASSWORD.encode(), transcript)
                os.write(master, b'MERGE\n')
                self.assertEqual(process.wait(timeout=30), 0)
            finally:
                if process.poll() is None:
                    process.kill()
        self.assertEqual(len(json.loads(self.output.read_bytes())['views']), 4)

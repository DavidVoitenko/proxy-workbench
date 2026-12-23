"""Moving saved export templates between installations: patterns only."""
import contextlib
import io
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import export_templates as transfer
from proxy_workbench.proxies.own.desk import PersonalError
from tests.support.offline_guard import offline_network


URL = '{scheme}://{username}:{password}@{host}:{port}'
PLAIN = '{scheme}://{host}:{port}'
CSV = '{host},{port},{country},{note}'


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = transfer.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class TemplateTransferTests(unittest.TestCase):
    def setUp(self):
        self.guard = self.enterContext(offline_network())
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source, self.target, self.files = root / 'a', root / 'b', root / 'files'
        for folder in (self.source, self.target, self.files):
            folder.mkdir()

    def library(self, folder):
        path = folder / 'export-templates.json'
        return json.loads(path.read_text(encoding='utf-8'))['templates'] if path.exists() else None

    def save(self, folder, *templates):
        for template in templates:
            transfer.library(folder, dict(action='add', template=template))

    def leftovers(self, folder):
        return sorted(p.name for p in folder.iterdir() if p.name.startswith('.templates-'))

    def test_round_trip_between_installations(self):
        self.save(self.source, URL, PLAIN)
        self.save(self.target, PLAIN)
        bundle = self.files / 'templates.json'
        code, out, err = run('export', '--data', str(self.source), '--output', str(bundle))
        self.assertEqual((code, err), (0, ''))
        self.assertEqual(json.loads(out)['templates'], [URL, PLAIN])
        # The library format itself, private to the owner, nothing else inside.
        self.assertEqual(json.loads(bundle.read_text()), {'version': 1, 'templates': [URL, PLAIN]})
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(bundle.stat().st_mode), 0o600)

        code, out, err = run('import', '--data', str(self.target), '--input', str(bundle))
        result = json.loads(out)
        self.assertEqual((code, err), (0, ''))
        self.assertEqual((result['added'], result['duplicates'], result['written']), ([URL], [PLAIN], True))
        self.assertEqual(self.library(self.target), [PLAIN, URL])
        # Imported patterns are usable by the existing library operations.
        self.assertEqual(transfer.library(self.target, {})['templates'], [PLAIN, URL])
        self.assertEqual(self.leftovers(self.target) + self.leftovers(self.files), [])

        # A second import is a no-op: duplicates are refused, nothing written.
        before = (self.target / 'export-templates.json').read_bytes()
        result = transfer.import_templates(self.target, bundle)
        self.assertEqual((result['added'], result['written']), ([], False))
        self.assertEqual((self.target / 'export-templates.json').read_bytes(), before)
        self.assertEqual(list(self.guard), [])

    def test_preview_never_writes(self):
        self.save(self.source, URL, CSV)
        bundle = self.files / 'templates.json'
        code, out, _ = run('export', '--data', str(self.source), '--output', str(bundle), '--dry-run')
        self.assertEqual((code, json.loads(out)['written']), (0, False))
        self.assertFalse(bundle.exists())

        transfer.export_templates(self.source, bundle)
        code, out, _ = run('import', '--data', str(self.target), '--input', str(bundle), '--dry-run')
        result = json.loads(out)
        self.assertEqual((code, result['added'], result['dry_run'], result['written']), (0, [URL, CSV], True, False))
        self.assertIsNone(self.library(self.target))
        self.assertEqual(sorted(p.name for p in self.target.iterdir()), [])

    def test_limit_conflict_is_all_or_nothing(self):
        existing = [f'{{host}}{sep}{{port}}' for sep in (':', '/', '@', ',', ';', '|', ' ', '::', '//', '@@',
                                                          ',,', ';;', '||', ':/', '/:', ':@', '@:', ':,', ',:',
                                                          ':;', ';:', ':|', '|:', '/@', '@/', '/,', ',/', '/;',
                                                          ';/', '/|', '|/')]
        self.save(self.target, *existing)
        self.assertEqual(len(self.library(self.target)), 31)
        bundle = self.files / 'more.json'
        bundle.write_text(json.dumps({'version': 1, 'templates': [URL, PLAIN]}))
        before = (self.target / 'export-templates.json').read_bytes()
        for argv in (('--dry-run',), ()):
            code, out, err = run('import', '--data', str(self.target), '--input', str(bundle), *argv)
            result = json.loads(out)
            self.assertEqual((code, err, result['conflict'], result['written']), (3, '', 'template_limit', False))
        self.assertEqual((self.target / 'export-templates.json').read_bytes(), before)

    def test_secrets_records_and_literals_are_refused(self):
        cases = {
            'unexpected_fields': {'version': 1, 'templates': [PLAIN], 'password': 'hunter2-secret'},
            'invalid_transfer': {'version': 1, 'templates': ['user:hunter2-secret@{host}:{port}']},
        }
        for code_name, document in cases.items():
            bundle = self.files / f'{code_name}.json'
            bundle.write_text(json.dumps(document))
            code, out, err = run('import', '--data', str(self.target), '--input', str(bundle))
            self.assertEqual((code, out, json.loads(err)), (2, '', {'error': code_name}))
            self.assertNotIn('hunter2', err)
        bad = {
            'duplicate.json': json.dumps({'version': 1, 'templates': [PLAIN, PLAIN]}),
            'keys.json': '{"version":1,"templates":[],"templates":["{host}"]}',
            'version.json': json.dumps({'version': 2, 'templates': [PLAIN]}),
            'record.json': json.dumps([{'host': '192.0.2.1', 'port': 8080}]),
            'address.json': json.dumps({'version': 1, 'templates': ['{scheme}://192.0.2.1:{port}']}),
            'field.json': json.dumps({'version': 1, 'templates': ['{host.__class__}']}),
            'text.txt': PLAIN,
            'big.json': json.dumps({'version': 1, 'templates': [PLAIN], 'pad': 'x' * 9000}),
        }
        for name, text in bad.items():
            bundle = self.files / name
            bundle.write_text(text)
            with self.subTest(name), self.assertRaises(PersonalError) as caught:
                transfer.import_templates(self.target, bundle)
            self.assertIn(caught.exception.code, ('invalid_transfer', 'unexpected_fields'))
        self.assertIsNone(self.library(self.target))

    def test_single_share_file_is_accepted_strictly(self):
        share = self.files / 'proxy-template.json'
        share.write_text(json.dumps({'version': 1, 'template': URL}, separators=(',', ':')))
        self.assertEqual(transfer.import_templates(self.target, share)['added'], [URL])
        share.write_text('{"version":1,"template":"{host}\\u003a{port}"}')
        with self.assertRaises(PersonalError) as caught:
            transfer.import_templates(self.target, share)
        self.assertEqual(caught.exception.code, 'invalid_transfer')

    def test_no_symlinks_or_silent_overwrites(self):
        self.save(self.source, PLAIN)
        bundle = self.files / 'templates.json'
        bundle.write_text('keep me')
        code, _, err = run('export', '--data', str(self.source), '--output', str(bundle))
        self.assertEqual((code, json.loads(err)), (2, {'error': 'destination_exists'}))
        self.assertEqual(bundle.read_text(), 'keep me')
        self.assertEqual(run('export', '--data', str(self.source), '--output', str(bundle), '--replace')[0], 0)
        self.assertEqual(json.loads(bundle.read_text())['templates'], [PLAIN])
        self.assertEqual(self.leftovers(self.files), [])
        if hasattr(os, 'symlink'):
            link = self.files / 'link.json'
            os.symlink(bundle, link)
            with self.assertRaises(PersonalError) as caught:
                transfer.import_templates(self.target, link)
            self.assertEqual(caught.exception.code, 'invalid_transfer')
            for replace in (False, True):
                with self.assertRaises(PersonalError) as caught:
                    transfer.export_templates(self.source, link, replace=replace)
                self.assertEqual(caught.exception.code, 'destination_exists')
            self.assertTrue(link.is_symlink())

    def test_damaged_library_and_concurrent_change_are_left_alone(self):
        bundle = self.files / 'templates.json'
        bundle.write_text(json.dumps({'version': 1, 'templates': [URL]}))
        damaged = self.target / 'export-templates.json'
        damaged.write_text('{not json')
        code, _, err = run('import', '--data', str(self.target), '--input', str(bundle))
        self.assertEqual((code, json.loads(err)), (1, {'error': 'template_storage'}))
        self.assertEqual(damaged.read_text(), '{not json')
        damaged.write_text(json.dumps({'version': 1, 'templates': [PLAIN]}))

        real = transfer._load
        calls = []

        def racing(path):
            calls.append(path)
            if len(calls) == 2:  # Another session saves a pattern meanwhile.
                transfer.library(self.target, dict(action='add', template=CSV))
            return real(path)

        with patch.object(transfer, '_load', racing), self.assertRaises(PersonalError) as caught:
            transfer.import_templates(self.target, bundle)
        self.assertEqual(caught.exception.code, 'library_changed')
        self.assertEqual(self.library(self.target), [PLAIN, CSV])

    def test_missing_inputs_and_bad_arguments(self):
        missing = self.files / 'absent.json'
        self.assertEqual(json.loads(run('import', '--data', str(self.target), '--input', str(missing))[2]),
                         {'error': 'source_missing'})
        self.assertEqual(json.loads(run('export', '--data', str(self.files / 'nope'), '--output',
                                        str(self.files / 'x.json'))[2]), {'error': 'data_missing'})
        self.assertEqual(json.loads(run('export', '--data', str(self.source), '--output',
                                        str(self.files / 'nope' / 'x.json'))[2]), {'error': 'destination_missing'})
        code, out, err = run('import', '--data', str(self.target), '--input', 'x', '--password', 'hunter2')
        self.assertEqual((code, out, err), (2, '', '{"error": "invalid_arguments"}\n'))
        self.assertEqual(run()[0], 2)
        # An empty library exports an empty but valid transfer file.
        empty = self.files / 'empty.json'
        self.assertEqual(transfer.export_templates(self.source, empty)['templates'], [])
        self.assertEqual(json.loads(empty.read_text()), {'version': 1, 'templates': []})


if __name__ == '__main__':
    unittest.main()

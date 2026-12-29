"""Require all shipped locale keys, without duplicates or broken placeholders."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from runpy import run_path
import shutil
import tempfile
import unittest


TOOL = run_path(str(Path(__file__).resolve().parents[2] / 'packaging' / 'locale_coverage.py'))
SPLIT = run_path(str(Path(__file__).resolve().parents[2] / 'packaging' / 'i18n_split.py'))
LANGUAGES = set('en ru uk de es fr pt it pl tr zh ja fa ar hi id vi ko ur bn uz kk az my'.split())


def regressions(row):
    return set().union(row['missing'], row['placeholder_mismatches'], row['extra'], row['duplicates'])


class LocaleCoverageTests(unittest.TestCase):
    def test_all_shipped_languages_keep_existing_keys_and_placeholders(self):
        report = TOOL['audit']()
        self.assertEqual(set(report['locales']), LANGUAGES)
        self.assertGreaterEqual(report['total'], 2519)
        for code, row in report['locales'].items():
            with self.subTest(language=code):
                self.assertEqual(row['status'], 'complete')
                self.assertGreaterEqual(row['present'], 1)
                self.assertEqual(regressions(row), set(), f'Run python packaging/locale_coverage.py --language {code}')
                self.assertEqual(row['present'], report['total'])

    def test_removed_blank_and_mismatched_pack_entries_are_not_hidden_by_english_fallback(self):
        ui = TOOL['UI']
        with tempfile.TemporaryDirectory() as folder:
            copy = Path(folder)
            shutil.copyfile(ui / 'app.js', copy / 'app.js')
            shutil.copytree(ui / 'i18n', copy / 'i18n')
            path = copy / 'i18n' / 'de.js'
            lines = path.read_text(encoding='utf-8').splitlines()
            changes = {'finder.title': '', 'finder.shortcut': "    'finder.shortcut': 'Open {wrong}',",
                       'cat.support.needs-auth': "    'cat.support.needs-auth': '  ',"}
            updated = [changes.get(line.strip().split("'")[1], line) if line.strip().startswith("'") else line
                       for line in lines]
            path.write_text('\n'.join(updated), encoding='utf-8')
            report = TOOL['audit'](copy)
        german = report['locales']['de']
        self.assertEqual(regressions(german), set(changes))
        self.assertIn('finder.title', german['missing'])
        self.assertIn('cat.support.needs-auth', german['missing'])
        self.assertIn('finder.shortcut', german['placeholder_mismatches'])
        self.assertEqual(german['present'] + len(german['missing']), report['total'])

    def test_compressed_pack_is_audited_offline_for_missing_and_placeholder_defects(self):
        ui = TOOL['UI']
        with tempfile.TemporaryDirectory() as folder:
            copy = Path(folder)
            # Only the two-entry test fixture is registered as partial.
            script = (ui / 'app.js').read_text(encoding='utf-8')
            (copy / 'app.js').write_text(script.replace("code: 'fa',", "code: 'fa', partial: true,", 1), encoding='utf-8')
            shutil.copytree(ui / 'i18n', copy / 'i18n')
            packed = SPLIT['render_compressed']('fa', {
                'lang.currentName': 'فارسی',
                'finder.shortcut': 'باز کردن {wrong}',
            })
            (copy / 'i18n' / 'fa.js').write_text(packed, encoding='utf-8')
            report = TOOL['audit'](copy)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(TOOL['main'](['--language', 'fa', '--strict', '--summary'], ui=copy), 1)
        farsi = report['locales']['fa']
        self.assertEqual(farsi['status'], 'partial')
        self.assertEqual(farsi['present'], 2)
        self.assertIn('finder.title', farsi['missing'])
        self.assertEqual(farsi['placeholder_mismatches'], ['finder.shortcut'])
        self.assertEqual(farsi['extra'], [])
        self.assertEqual(farsi['duplicates'], [])

    def test_column_packs_preserve_names_and_reject_unmatched_values(self):
        import base64
        import json
        import zlib

        def parse(data, fmt='columns'):
            raw = zlib.compress(json.dumps(data).encode())[2:-4]
            block = f"v: 1,\nenc: 'deflate-raw+base64',\nformat: '{fmt}',\ndata: '{base64.b64encode(raw).decode()}',"
            return TOOL['_decode_packed'](block, 'fa', 'fa.js')

        expected = {'x': '1', 'a.b.c': '2', 'a.b.d': '3'}
        self.assertEqual(parse([[' x', 'a.b c d'], list(expected.values())]), (expected, []))
        self.assertEqual(parse({'': {'x': '1'}, 'a.b': {'c': '2', 'd': '3'}}, 'grouped'), (expected, []))
        self.assertEqual(parse([['a b b'], ['1', '2']])[1], ['a.b'])
        joined = '\x7f'.join
        self.assertEqual(parse([joined([' x', 'a.b c d']), joined(expected.values())], 'joined'), (expected, []))
        for bad in (['a b', joined('12')], ['a', '1'], ['a b', 2], [['a b'], ['1']]):
            with self.assertRaises(ValueError):
                parse(bad, 'joined')
        with self.assertRaisesRegex(ValueError, 'separator'):
            SPLIT['render_compressed']('fa', {'nav.scan': joined('ab')})
        for bad in ([['a b'], []], [['a b'], ['1', '2']], [['a b'], [2]], [['a'], ['1']]):
            with self.assertRaises(ValueError):
                parse(bad)

    def test_last_declaration_wins_and_unknown_syntax_is_an_error(self):
        values, duplicates = TOOL['dictionary'](r"""
    'button.label': 'Can\'t run',
    'button.label': 'Updated',
    'error.help': "Quoted 'help'",
""", 'demo')
        self.assertEqual(values, {'button.label': 'Updated', 'error.help': "Quoted 'help'"})
        self.assertEqual(duplicates, ['button.label'])
        with self.assertRaisesRegex(ValueError, 'demo'):
            TOOL['dictionary']("'button.label': buildLabel(),", 'demo')

    def test_strict_cli_returns_success_for_complete_locales_and_fails_for_missing_keys(self):
        output = io.StringIO()
        with redirect_stdout(output):
            status = TOOL['main'](['--language', 'uk', '--strict', '--json'])
        report = json.loads(output.getvalue())
        self.assertEqual(list(report['locales']), ['uk'])
        row = report['locales']['uk']
        self.assertEqual(status, 0)
        self.assertEqual(regressions(row), set())
        self.assertEqual(row['percent'], round(100 * row['present'] / report['total'], 2))
        plain = '\n'.join(TOOL['report_text'](report))
        self.assertIn(f"{row['percent']:.2f}%", plain)
        for key in row['missing']:
            self.assertIn(key, plain)
        global_out = io.StringIO()
        with redirect_stdout(global_out):
            global_status = TOOL['main'](['--strict', '--summary'])
        self.assertEqual(global_status, 0)
        with redirect_stdout(io.StringIO()):
            self.assertEqual(TOOL['main'](['--language', 'fa', '--strict', '--summary']), 0)
        # A partial pack is now a fixture, never one of the shipped languages.
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()):
            copy = Path(folder)
            shutil.copyfile(TOOL['UI'] / 'app.js', copy / 'app.js')
            shutil.copytree(TOOL['UI'] / 'i18n', copy / 'i18n')
            (copy / 'i18n' / 'fa.js').write_text(
                SPLIT['render_compressed']('fa', {'lang.currentName': 'فارسی'}), encoding='utf-8')
            self.assertEqual(TOOL['main'](['--language', 'fa', '--strict', '--summary'], ui=copy), 1)
            self.assertEqual(TOOL['main'](['--strict', '--summary'], ui=copy), 1)

"""Portable JSON only, genuine scrypt/AES-GCM, no live data or network."""
from contextlib import closing, redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import warnings

from proxy_workbench.base import file_vault
from proxy_workbench.web import app as gui
from proxy_workbench.workspace import settings_transfer as transfer


PASSWORD = 'synthetic-only phrase ➜'
MARKER = 'synthetic-marker'


class TransferTest(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.home / 'export.json'
        self.bundle = self.home / 'transfer.pwsettings'
        self.result = self.home / 'restored.json'
        self.enterContext(patch('socket.getaddrinfo', side_effect=AssertionError('unexpected DNS')))
        self.enterContext(patch('socket.socket.connect', side_effect=AssertionError('unexpected network')))
        self.enterContext(patch('sqlite3.connect', side_effect=AssertionError('unexpected database')))
        self.app = self.enterContext(closing(gui.App(self.home / 'synthetic')))
        self.settings = self.app.export_settings(dict(
            gui.defaults(), attempts=7, sources_edited=True, sources=['https https://lists.invalid/example']))
        self.app.store_view(dict(name=MARKER, query={'view': 'fresh', 'country': 'NL'}, columns=['proxy']))
        self.views = self.app.export_views()

    def run_cli(self, action, source, output, *answers):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(transfer.getpass, 'getpass', side_effect=answers) as prompt, \
                redirect_stdout(out), redirect_stderr(err):
            code = transfer.main([action, str(source), str(output)])
        self.assertNotIn(MARKER, out.getvalue() + err.getvalue())
        self.assertNotIn(PASSWORD, out.getvalue() + err.getvalue())
        self.assertEqual(prompt.call_count, len(answers))
        return code, err.getvalue()

    def encrypt(self, doc):
        self.source.write_text(json.dumps(doc, indent=2), encoding='utf-8')
        code, error = self.run_cli('encrypt', self.source, self.bundle, PASSWORD, PASSWORD)
        self.assertEqual((code, error), (0, ''))
        return self.bundle.read_bytes()

    def test_roundtrip_through_normal_previews_without_applying(self):
        for doc in (self.settings, self.views):
            with self.subTest(kind=doc.get('kind', 'settings')):
                ciphertext = self.encrypt(doc)
                self.assertTrue(ciphertext.startswith(transfer.MAGIC))
                for marker in (MARKER, PASSWORD, 'lists.invalid', 'preview_token', 'settings_version'):
                    self.assertNotIn(marker.encode(), ciphertext)
                self.assertEqual(self.run_cli('decrypt', self.bundle, self.result, PASSWORD), (0, ''))
                restored = json.loads(self.result.read_bytes())
                self.assertEqual(restored, doc)
                if doc is self.settings:
                    preview = self.app.settings_import({'settings': restored})
                    self.assertTrue(preview['changes'])
                    self.assertFalse((self.app.data / 'gui-settings.json').exists())
                else:
                    preview = self.app.views_import({'document': restored})
                    self.assertEqual(preview['skipped'], [MARKER])
                if os.name == 'posix':
                    for path in (self.result, self.bundle):
                        self.assertEqual(path.stat().st_mode & 0o077, 0)
                self.result.unlink()
                self.bundle.unlink()

    def test_randomness_wrong_passphrase_and_modified_ciphertext_leave_no_output(self):
        first = self.encrypt(self.views)
        self.bundle.unlink()
        second = self.encrypt(self.views)
        self.assertNotEqual(first, second)
        for offset in (len(transfer.MAGIC), transfer.HEADER, len(second) - 1):
            damaged = bytearray(second)
            damaged[offset] ^= 1
            self.bundle.write_bytes(damaged)
            self.assertEqual(self.run_cli('decrypt', self.bundle, self.result, PASSWORD),
                             (1, transfer.DAMAGED + '\n'))
            self.assertFalse(self.result.exists())
        self.bundle.write_bytes(second)
        self.assertEqual(self.run_cli('decrypt', self.bundle, self.result, PASSWORD + '!'),
                         (1, transfer.DAMAGED + '\n'))
        self.assertFalse(self.result.exists())

    def test_reject_foreign_versions_and_malformed_input_before_prompt(self):
        for blob in (file_vault.MAGIC + bytes(80), transfer.MAGIC, transfer.MAGIC[:-1] + b'\x02' + bytes(80),
                     b'SQLite format 3\0', b'{}', b''):
            self.bundle.write_bytes(blob)
            self.assertEqual(self.run_cli('decrypt', self.bundle, self.result), (1, transfer.FORMAT + '\n'))
        for blob in (b'SQLite format 3\0', b'{"a":1,"a":2}', b'{"a":NaN}', b'\xff', b'[' * 2000, b'{}'):
            self.source.write_bytes(blob)
            self.assertEqual(self.run_cli('encrypt', self.source, self.result), (1, transfer.INVALID + '\n'))
        with patch.object(transfer, 'MAX_JSON', 12):
            self.source.write_bytes(bytes(13))
            self.assertEqual(self.run_cli('encrypt', self.source, self.result)[0], 1)
            self.bundle.write_bytes(transfer.MAGIC + bytes(transfer.OVERHEAD + 13))
            self.assertEqual(self.run_cli('decrypt', self.bundle, self.result)[0], 1)
        self.assertFalse(self.result.exists())

    def test_reject_local_data_secrets_unknown_fields_and_unportable_views(self):
        data = self.settings
        selection = data['source_selection']
        target = data['targets'][0]
        view = self.views['views'][0]
        bad = [
            {'attempts': 5}, dict(data, settings_version=2), dict(data, settings_version=3.0),
            dict(data, raw_config=MARKER), dict(data, preview_token=MARKER),
            dict(data, sources=['https://lists.invalid/?%74oken=' + MARKER]),
            dict(data, targets=[dict(target, headers={'Cookie': MARKER})]),
            dict(data, targets=[dict(target, extra=MARKER)]),
            dict(data, targets=[dict(target, url='https://test.invalid/?key=' + MARKER)]),
            dict(data, targets=[dict(target, contains=self.app.token)]),
            dict(data, proxies='http://user:' + MARKER + '@example.invalid:8000'),
            dict(data, source_selection=dict(selection, custom_sources=[dict(
                selection['custom_sources'][0], adapter={'kind':'line','config':{'hidden':MARKER}})])),
            dict(data, source_selection=dict(selection, sets=[{'id':'one', 'members':[], 'extra':MARKER}])),
            dict(self.views, version=True), dict(self.views, version=2), dict(self.views, views=[view, view]),
            dict(self.views, views=[dict(view, id='sidecar')]),
            dict(self.views, views=[dict(view, name='pwk_' + MARKER)]),
            dict(self.views, views=[dict(view, name=self.app.gateway_token)]),
            dict(self.views, views=[dict(view, query={'q':'user:' + MARKER + '@host'})]),
            dict(self.views, views=[dict(view, query={'filter_chip':'bad'})]),
        ]
        for number, doc in enumerate(bad):
            with self.subTest(number=number):
                self.source.write_text(json.dumps(doc), encoding='utf-8')
                self.assertEqual(self.run_cli('encrypt', self.source, self.bundle), (1, transfer.INVALID + '\n'))
                self.assertFalse(self.bundle.exists())

    def test_authenticated_contents_still_require_valid_portable_schema(self):
        with patch.object(transfer, '_validated', return_value=b'{"database": "synthetic-marker"}'):
            self.encrypt(self.views)
        self.assertEqual(self.run_cli('decrypt', self.bundle, self.result, PASSWORD), (1, transfer.INVALID + '\n'))
        self.assertFalse(self.result.exists())

    def test_no_overwrite_symlink_or_partial_files(self):
        self.source.write_text(json.dumps(self.views))
        self.result.write_bytes(b'original')
        self.assertEqual(self.run_cli('encrypt', self.source, self.result)[0], 1)
        self.assertEqual(self.result.read_bytes(), b'original')
        self.assertEqual(self.run_cli('encrypt', self.home / 'gui-settings.json', self.bundle)[0], 1)
        link = os.link

        def concurrent_writer(source, destination):
            destination.write_bytes(b'new owner')
            link(source, destination)

        with patch.object(transfer.os, 'link', side_effect=concurrent_writer):
            self.assertEqual(self.run_cli('encrypt', self.source, self.bundle, PASSWORD, PASSWORD)[0], 1)
        self.assertEqual(self.bundle.read_bytes(), b'new owner')
        self.assertEqual(list(self.home.glob('.pwb-transfer-*')), [])
        if os.name != 'nt':
            another = self.home / 'another'
            another.symlink_to(self.source)
            self.assertEqual(self.run_cli('encrypt', another, self.home / 'new')[0], 1)
            self.assertFalse((self.home / 'new').exists())

    def test_invalid_confirmation_and_echo_fallback_never_create_a_file(self):
        self.source.write_text(json.dumps(self.views))
        for answers in (('short',), (' ' * 14,), (PASSWORD, 'different entry'), (EOFError(),)):
            self.assertEqual(self.run_cli('encrypt', self.source, self.bundle, *answers)[0], 1)

        def fallback(prompt):
            warnings.warn('terminal unavailable', transfer.getpass.GetPassWarning)
            self.fail('echo fallback was allowed')

        with patch.object(transfer.getpass, 'getpass', side_effect=fallback), redirect_stderr(io.StringIO()):
            self.assertEqual(transfer.main(['encrypt', str(self.source), str(self.bundle)]), 1)
        self.assertFalse(self.bundle.exists())

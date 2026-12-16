"""Offline byte comparison on temporary, inert files."""
from contextlib import redirect_stdout
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tests.offline_guard import offline_network


spec = importlib.util.spec_from_file_location(
    'check_download', Path(__file__).resolve().parents[1] / 'packaging' / 'check_download.py')
checker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)


class CheckDownloadTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.file = self.root / 'Proxy Workbench.exe'
        self.file.write_bytes(b'local sample')
        self.sha = hashlib.sha256(b'local sample').hexdigest()
        self.sidecar = self.file.with_name(self.file.name + '.sha256')
        self.sidecar.write_bytes(f'{self.sha}  {self.file.name}\r\n'.encode())

    def run_json(self, *args):
        with redirect_stdout(io.StringIO()) as output:
            code = checker.main([str(self.file), *map(str, args), '--json'])
        self.assertNotIn(str(self.root), output.getvalue())
        body = json.loads(output.getvalue())
        self.assertEqual(code, 0 if body['ok'] else 1)
        self.assertFalse(body['publisher_verified'])
        self.assertFalse(body['malware_scan_performed'])
        return body

    def test_adjacent_checksum_and_changed_bytes(self):
        report = self.run_json()
        self.assertEqual(report['code'], 'match')
        self.assertEqual(report['actual_sha256'], self.sha)
        self.file.write_bytes(b'local samplE')
        report = self.run_json()
        self.assertEqual(report['code'], 'mismatch')
        self.assertNotEqual(report['actual_sha256'], report['expected_sha256'])

    def test_checksum_list_reads_only_the_requested_file(self):
        listing = self.root / 'SHA256SUMS-macos-arm64'
        listing.write_text(f'{"0" * 64}  absent.zip\n{self.sha.upper()} *{self.file.name}\n', encoding='utf-8')
        with patch.object(checker, 'sha256_file', wraps=checker.sha256_file) as digest:
            self.assertTrue(self.run_json(listing)['ok'])
            digest.assert_called_once_with(self.file)

    def test_exact_filename_and_unambiguous_records_required(self):
        row = f'{self.sha}  {self.file.name}'
        for text, expected in (
                (row.lower(), 'name_missing'), (row + '.zip', 'name_missing'),
                (row + '\n' + row, 'duplicate'), (row + '\n' + row.lower(), 'duplicate'),
                (self.sha, 'invalid_list'), (row[1:], 'invalid_list'), ('z' + row[1:], 'invalid_list'),
                (row + '\nmalformed', 'invalid_list'), (self.sha + '  ../item', 'invalid_list'),
                (self.sha + '  C:\\item', 'invalid_list'), (row + '\x00', 'invalid_list')):
            with self.subTest(expected=expected), patch.object(checker, 'sha256_file') as digest:
                self.sidecar.write_bytes(text.encode())
                self.assertEqual(self.run_json()['code'], expected)
                digest.assert_not_called()

    def test_invalid_or_unavailable_input_fails_without_modifying_it(self):
        for raw in (b'\xff', b'x' * (checker.MAX_LIST_BYTES + 1)):
            self.sidecar.write_bytes(raw)
            self.assertEqual(self.run_json()['code'], 'invalid_list')
            self.assertEqual(self.sidecar.read_bytes(), raw)
        self.assertEqual(self.run_json(self.root / 'absent')['code'], 'checksums_unavailable')
        self.assertEqual(checker.check_download(self.root)['code'], 'download_unavailable')
        self.file.write_bytes(b'')
        self.assertEqual(self.run_json()['code'], 'download_unavailable')

    def test_changed_reference_during_hash_never_passes(self):
        def replace_reference(path):
            self.sidecar.write_bytes(b'changed')
            return self.sha
        with patch.object(checker, 'sha256_file', side_effect=replace_reference):
            self.assertEqual(self.run_json()['code'], 'changed')

    def test_plain_output_includes_actual_hash_and_scope_warning(self):
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(checker.main([str(self.file)]), 0)
        self.assertIn(self.sha, output.getvalue())
        self.assertIn(checker.MESSAGES['match'], output.getvalue())

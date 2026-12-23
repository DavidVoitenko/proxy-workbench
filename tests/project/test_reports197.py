"""Private Windows alert review using only inert local packages and synthetic reports."""
import hashlib
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from tests.support.offline_guard import offline_network

ROOT = Path(__file__).resolve().parents[2]
with patch.object(sys, 'path', [str(ROOT / 'packaging'), *sys.path]):
    import review_release_reports as vt


class ReviewPacket(unittest.TestCase):
    def setUp(self):
        connections = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, connections, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.packet = self.home / 'private-test.json'
        self.reports = self.home / 'reports'
        self.reports.mkdir()
        self.artifact = self.home / 'proxy-workbench-3.2.0b6-windows-x64-setup.exe'
        self.data = b'synthetic-inert-content'
        self.artifact.write_bytes(self.data)
        self.sha = hashlib.sha256(self.data).hexdigest()
        self.listing = self.home / 'SHA256SUMS'
        self.entry = f'{self.sha}  {self.artifact.name}\n'
        self.listing.write_text(self.entry)
        self.report = self.reports / (self.sha + '.json')
        self.commit = 'a0' * 20
        self.secret = 'private-test-token-123456'
        self.enterContext(patch.dict(os.environ, {'PWB_VT_API_KEY': self.secret}))
        self.attrs = {
            'sha256': self.sha, 'size': len(self.data), 'last_analysis_date': 1700000000,
            'last_analysis_stats': {'malicious': 1, 'suspicious': 1, 'harmless': 0, 'undetected': 1, 'timeout': 0},
            'last_analysis_results': {
                'Microsoft': {'engine_name': 'Microsoft', 'category': 'malicious',
                              'result': self.secret, 'vendor_url': 'https://invalid.example'},
                'Avast': {'category': 'suspicious', 'result': str(self.home)},
                'AVG': {'category': 'undetected'},
            },
            'names': [self.secret, str(self.home)],
        }
        self.save()
        self.options = ['--review-packet', self.packet, '--tag', 'v3.2.0b6', '--commit', self.commit]
        self.args = ['--reports', self.reports, *self.options, '--checksums', self.listing, self.artifact]

    def save(self):
        self.report.write_text(json.dumps({'data': {'type': 'file', 'id': self.sha, 'attributes': self.attrs}}))

    def cli(self, args, expected):
        with redirect_stdout(io.StringIO()) as output:
            result = vt.main(list(map(str, args)))
        self.assertEqual(result, expected, output.getvalue())
        for marker in (self.secret, str(self.home), 'Microsoft', self.commit, 'invalid.example'):
            self.assertNotIn(marker, output.getvalue())
        return json.loads(output.getvalue())

    def test_real_command_emits_only_release_evidence_and_keeps_hold(self):
        script = ROOT / 'packaging/review_release_reports.py'
        result = subprocess.run([sys.executable, '-B', str(script), *map(str, self.args)], cwd=ROOT,
                                text=True, capture_output=True, timeout=20, check=False)
        self.assertEqual((result.returncode, result.stderr), (1, ''), result.stdout)
        output = json.loads(result.stdout)
        self.assertTrue(output['packet_written'])
        self.assertFalse(output['accepted'])
        self.assertNotIn('Microsoft', result.stdout)
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(self.packet.stat().st_mode), 0o600)
        raw = self.packet.read_text()
        for marker in (self.secret, self.home.name, self.data.decode(), 'invalid.example', 'AVG'):
            self.assertNotIn(marker, raw + result.stdout)
        packet = json.loads(raw)
        self.assertFalse(packet['safety_guaranteed'] or packet['files_uploaded'])
        origin = packet['declared_origin']
        self.assertTrue(origin['checksums_matched'])
        self.assertFalse(origin['attestation_verified'] or origin['publisher_verified'])
        self.assertEqual(origin['commit'], self.commit)
        self.assertEqual(origin['release_url'], 'https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.2.0b6')
        row, = packet['files']
        self.assertEqual((row['name'], row['sha256'], row['size']), (self.artifact.name, self.sha, len(self.data)))
        self.assertTrue(row['stale'])
        self.assertEqual(row['alerts'], [
            {'engine': 'Avast', 'category': 'suspicious', 'vendor_url': 'https://www.avast.com/report-false-positive'},
            {'engine': 'Microsoft', 'category': 'malicious', 'vendor_url': 'https://www.microsoft.com/en-us/wdsi/filesubmission'},
        ])

    def test_unknown_engine_and_untrusted_fields_stay_private_even_for_multiple_assets(self):
        rows = self.attrs['last_analysis_results']
        rows[self.secret] = rows.pop('Avast')
        self.save()
        second = self.home / 'proxy-workbench-3.2.0b6-windows-x64-embedded.zip'
        second.write_bytes(self.data)
        for path in (self.artifact, second):
            path.with_name(path.name + '.sha256').write_text(f'{self.sha} *{path.name}\n')
        args = ['--reports', self.reports, *self.options, self.artifact, second]
        with patch.object(vt, '_load', wraps=vt._load) as read:
            self.assertTrue(self.cli(args, 1)['packet_written'])
            read.assert_called_once()
        raw = self.packet.read_text()
        self.assertNotIn(self.secret, raw)
        records = json.loads(raw)['files']
        self.assertEqual([x['name'] for x in records], [self.artifact.name, second.name])
        self.assertIn({'category': 'suspicious', 'engine': None, 'vendor_url': None}, records[0]['alerts'])

    def test_packet_never_uses_lookup_or_accepts_freeform_origin(self):
        with patch.object(vt, '_lookup') as lookup:
            self.cli(['--lookup-hashes', *self.options, self.artifact], 2)
            self.cli(['--lookup-hashes', '--tag', 'v3.2.0', self.artifact], 2)
            lookup.assert_not_called()
        for index, value in ((3, self.home / 'bad.zip'), (5, 'v3.1.0'), (5, self.secret), (7, self.secret)):
            args = self.args.copy()
            args[index] = value
            self.cli(args, 2)
        renamed = self.home / (self.secret + '.exe')
        renamed.write_bytes(self.data)
        self.cli([*self.args[:-1], renamed], 2)
        self.assertFalse(self.packet.exists())

    def test_bad_checksums_and_changed_sources_leave_no_packet(self):
        for text in (self.entry.replace(self.sha, '0' * 64), self.entry * 2, self.entry.upper()):
            self.listing.write_text(text)
            self.cli(self.args, 2)
        for target in (self.artifact, self.listing):
            self.listing.write_text(self.entry)
            self.artifact.write_bytes(self.data)

            def change(*_, target=target):
                target.write_bytes(b'changed')
                return self.report.read_bytes()

            with patch.object(vt, '_load', side_effect=change):
                self.cli(self.args, 2)
        self.assertFalse(self.packet.exists())

    def test_incomplete_or_contradictory_attribution_refused(self):
        rows = self.attrs.pop('last_analysis_results')
        self.save()
        self.cli(self.args, 2)
        for row in (None, {}, {'category': 'harmless'}, {'category': 'malicious', 'engine_name': 'AVG'}):
            self.attrs['last_analysis_results'] = dict(rows, Microsoft=row)
            self.save()
            self.cli(self.args, 2)
        self.assertFalse(self.packet.exists())

    def test_no_packet_for_missing_or_clear_reports(self):
        self.report.unlink()
        self.assertFalse(self.cli(self.args, 1)['packet_written'])
        self.attrs.update(last_analysis_stats={'malicious': 0, 'suspicious': 0, 'harmless': 0, 'undetected': 1},
                          last_analysis_results={'AVG': {'category': 'undetected'}})
        self.save()
        with patch.object(vt.time, 'time', return_value=1700000001):
            self.assertFalse(self.cli(self.args, 0)['packet_written'])
        self.assertFalse(self.packet.exists())

    def test_existing_packet_and_link_not_replaced(self):
        self.packet.write_text('keep')
        self.cli(self.args, 2)
        self.assertEqual(self.packet.read_text(), 'keep')
        self.packet.unlink()
        try:
            self.packet.symlink_to(self.artifact)
        except OSError:
            self.skipTest('No permission to create symlinks')
        self.cli(self.args, 2)
        self.assertTrue(self.packet.is_symlink())
        self.assertEqual(self.artifact.read_bytes(), self.data)

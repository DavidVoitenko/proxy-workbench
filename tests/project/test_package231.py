"""Exercise private vendor drafts against inert Windows files and local reports."""
from collections import Counter
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from tests.support.offline_guard import offline_network

ROOT = Path(__file__).resolve().parents[2]
with patch.object(sys, 'path', [str(ROOT / 'packaging'), *sys.path]):
    import review_release_reports as vt


class VendorDraft(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.before, self.after, private = (self.home / d for d in ('reports', 'later', 'private'))
        for directory in (self.before, self.after, private):
            directory.mkdir()
        self.draft = private / 'review.txt'
        self.artifact = self.home / 'proxy-workbench-3.2.0b6-windows-x64-setup.exe'
        self.body = b'inert fixture, no executable content'
        self.artifact.write_bytes(self.body)
        self.digest = hashlib.sha256(self.body).hexdigest()
        self.index = self.home / 'SHA256SUMS'
        self.index.write_text(f'{self.digest}  {self.artifact.name}\n')
        self.commit = 'f1' * 20
        self.when = int(time.time()) - 3600
        self.private = 'private-marker.example'
        self.original = self.save(self.before, self.when, Microsoft='malicious', Avast='suspicious', AVG='harmless')
        self.base = ['--reports', self.before, '--tag', 'v3.2.0b6', '--commit', self.commit,
                     '--checksums', self.index, '--vendor', 'Microsoft']
        self.create = [*self.base, '--vendor-draft', self.draft, self.artifact]
        self.check = [*self.base, '--check-draft', self.draft, self.artifact]
        self.compare = ['--follow-up-reports', self.after, *self.check]

    def save(self, directory, when, **categories):
        stats = Counter(malicious=0, suspicious=0, harmless=0, undetected=0)
        stats.update(categories.values())
        rows = {name: dict(category=value, engine_name=name, result=self.private, vendor_url=self.private)
                for name, value in categories.items()}
        attrs = dict(sha256=self.digest, size=len(self.body), last_analysis_date=when,
                     last_analysis_stats=stats, last_analysis_results=rows, names=[str(self.home)])
        target = directory / (self.digest + '.json')
        target.write_text(json.dumps(dict(data=dict(type='file', id=self.digest, attributes=attrs))))
        return target

    def cli(self, args, code=1, *, process=False):
        values = list(map(str, args))
        if process:
            command = [sys.executable, '-B', 'packaging/review_release_reports.py', *values]
            result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=20)
            self.assertEqual(result.stderr, '')
            actual, output = result.returncode, result.stdout
        else:
            with redirect_stdout(io.StringIO()) as stream:
                actual = vt.main(values)
            output = stream.getvalue()
        self.assertEqual(actual, code, output)
        for forbidden in ('Microsoft', self.home.name, self.private, self.commit):
            self.assertNotIn(forbidden, output)
        reply = json.loads(output)
        self.assertFalse(reply['accepted'])
        if code == 1:
            self.assertTrue(reply['manual_review_required'])
            self.assertFalse(reply['new_scan'] or reply['files_uploaded'] or reply['safety_guaranteed'])
            self.assertEqual(reply['files'][0]['sha256'], self.digest)
        return reply

    def test_cli_writes_one_private_request_and_matches_later_report(self):
        self.assertTrue(self.cli(self.create, process=True)['draft_written'])
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(self.draft.stat().st_mode), 0o600)
        text = self.draft.read_text()
        header, request = text.split('----- Request text -----')
        self.assertIn('https://www.microsoft.com/en-us/wdsi/filesubmission', header)
        self.assertIn(hashlib.sha256(self.original.read_bytes()).hexdigest(), header)
        for marker in ('manual review', 'Microsoft', 'malicious', 'Proxy Workbench 3.2.0b6', self.artifact.name,
                       str(len(self.body)) + ' bytes', 'SHA-256: ' + self.digest, self.commit, 'UTC', 'Inno Setup'):
            self.assertIn(marker, request)
        for marker in ('Avast', 'AVG', 'suspicious', self.body.decode(), self.home.name, self.private):
            self.assertNotIn(marker, text)
        self.assertTrue(self.cli(self.check)['draft_matched'])
        self.save(self.after, self.when + 1, Microsoft='undetected', Avast='malicious')
        reply = self.cli(self.compare, process=True)
        self.assertEqual(reply['files'][0]['vendor_category'], 'malicious')
        self.assertEqual(reply['follow_up']['status'], 'vendor_no_alert')
        self.assertEqual(reply['follow_up']['counts']['malicious'], 1)
        self.assertEqual(self.draft.read_text(), text)
        self.assertEqual(self.artifact.read_bytes(), self.body)

    def test_supported_vendors_and_recipes_with_sidecars(self):
        guide = (ROOT / 'docs/program/download-warnings.md').read_text(encoding='utf-8')
        for vendor, filename, recipe in (
                ('Microsoft', 'proxy-workbench-cli.exe', 'command-line'),
                ('Avast', 'proxy-workbench-gui.exe', 'desktop'),
                ('AVG', 'proxy-workbench-3.2.0b6-windows-x64-portable.zip', 'portable ZIP'),
                ('ESET-NOD32', 'proxy-workbench-3.2.0b6-windows-x64-embedded.zip', 'CPython')):
            with self.subTest(vendor=vendor):
                path = self.home / filename
                path.write_bytes(self.body)
                path.with_name(filename + '.sha256').write_text(f'{self.digest} *{filename}\n')
                self.save(self.before, self.when, **{vendor: 'suspicious'})
                draft = self.draft.with_name(vendor + '.txt')
                self.cli([*self.base[:6], '--vendor', vendor, '--vendor-draft', draft, path])
                for marker in (vendor, recipe, vt._CHANNELS[vendor], 'suspicious'):
                    self.assertIn(marker, draft.read_text())
                self.assertIn(vt._CHANNELS[vendor], guide)

    def test_no_automatic_clearance_or_missing_engine_as_a_negative(self):
        self.cli(self.create)
        self.assertEqual(self.cli(self.compare)['follow_up']['status'], 'no_report')
        for category, status in ((None, 'engine_missing'), ('timeout', 'inconclusive'),
                                 (self.private, 'inconclusive'), ('suspicious', 'alert_persists'),
                                 ('malicious', 'alert_persists'), ('harmless', 'vendor_no_alert')):
            rows = {'AVG': 'undetected'}
            if category:
                rows['Microsoft'] = category
            self.save(self.after, self.when + 1, **rows)
            self.assertEqual(self.cli(self.compare)['follow_up']['status'], status)
        with patch.object(vt.time, 'time', return_value=self.when + 9 * 86400):
            self.assertEqual(self.cli(self.compare)['follow_up']['status'], 'stale_report')
            self.save(self.after, self.when + 8 * 86400, Microsoft='undetected')
            self.assertEqual(self.cli(self.compare)['follow_up']['status'], 'vendor_no_alert')

    def test_require_fresh_attributable_alert_exactly_one_file_and_local_mode(self):
        with patch.object(vt, '_lookup') as lookup, patch.object(vt, '_verify_staged') as stage:
            for args in (['--lookup-hashes', *self.create[2:]], ['--verify-staged', *self.create[2:]],
                         ['--release-group', 'windows', *self.create], ['--follow-up-reports', self.after, *self.create],
                         [*self.create, self.artifact], [*self.base, self.artifact],
                         ['--review-packet', self.home / 'a.json', *self.create]):
                self.cli(args, 2)
            lookup.assert_not_called()
            stage.assert_not_called()
        for engine in ('AVG', 'ESET-NOD32', self.private, 'microsoft'):
            self.cli([*self.base[:-1], engine, *self.create[-3:]], 2)
        self.save(self.before, self.when - 8 * 86400, Microsoft='suspicious')
        self.assertEqual(self.cli(self.create, 2)['code'], 'recent_analysis_required')
        self.assertFalse(self.draft.exists())

    def test_reject_modified_draft_original_evidence_commit_and_checksum(self):
        self.cli(self.create)
        text = self.draft.read_bytes()
        self.cli(self.create, 2)
        self.assertEqual(self.draft.read_bytes(), text)
        self.draft.write_bytes(text + b' ')
        self.assertEqual(self.cli(self.compare, 2)['code'], 'draft_mismatch')
        self.draft.write_bytes(text)
        self.cli([*self.check[:5], '0' * 40, *self.check[6:]], 2)
        self.cli([*self.check[:9], 'Avast', *self.check[10:]], 2)
        self.original.write_bytes(self.original.read_bytes() + b' ')
        self.assertEqual(self.cli(self.check, 2)['code'], 'draft_mismatch')
        self.index.write_text(f'{"a"*64}  {self.artifact.name}\n')
        self.assertEqual(self.cli(self.check, 2)['code'], 'checksum_mismatch')

    def test_replayed_wrong_file_or_inconsistent_follow_up_refused(self):
        self.cli(self.create)
        for offset in (-1, 0, 99999):
            self.save(self.after, self.when + offset, Microsoft='harmless')
            self.cli(self.compare, 2)
        later = self.save(self.after, self.when + 1, Microsoft='harmless')
        raw = later.read_text()
        for edit in (raw.replace(self.digest, '0' * 64), raw.replace('"harmless": 1', '"harmless": 0'),
                     raw.replace('"engine_name": "Microsoft"', '"engine_name": "AVG"'),
                     raw.replace('"type":', '"type":"file", "type":')):
            later.write_text(edit)
            self.cli(self.compare, 2)

    def test_linked_draft_and_changed_release_bytes_never_match(self):
        self.cli(self.create)
        self.artifact.write_bytes(b'x' * len(self.body))
        self.assertEqual(self.cli(self.check, 2)['code'], 'checksum_mismatch')
        self.artifact.write_bytes(self.body)
        saved = self.draft.rename(self.draft.with_name('saved.txt'))
        try:
            self.draft.symlink_to(saved)
        except OSError:
            self.skipTest('Cannot create symlinks')
        self.cli(self.check, 2)
        self.cli(self.create, 2)
        self.assertTrue(self.draft.is_symlink())

    def test_input_change_during_comparison_fails_closed(self):
        self.cli(self.create)
        self.save(self.after, self.when + 2, Microsoft='undetected')
        classify = vt._classify

        def change(*args, **kwargs):
            report = classify(*args, **kwargs)
            if report['last_analysis_date'] > self.when:
                self.original.write_bytes(b'changed during comparison')
            return report

        with patch.object(vt, '_classify', side_effect=change):
            self.cli(self.compare, 2)

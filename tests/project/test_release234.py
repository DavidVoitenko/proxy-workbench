"""Exercise the offline follow-up CLI with all release groups and inert inputs."""
import hashlib
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from collections import Counter
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from tests.support.offline_guard import offline_network

ROOT = Path(__file__).resolve().parents[2]
with patch.object(sys, 'path', [str(ROOT / 'packaging'), *sys.path]):
    import review_release_reports as vt

TAG = 'v3.2.0b6'
COMMIT = 'abc1' * 10
PRIVATE = 'sensitive-report-text'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class ReleaseFollowUp(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root, self.old, self.new, private = (self.home / n for n in ('dist', 'reports', 'later', 'private'))
        for folder in (self.root, self.old, self.new, private):
            folder.mkdir()
        self.target = private / 'follow-up.json'
        self.args = ['--reports', self.old, '--follow-up-reports', self.new, '--follow-up-packet',
                     self.target, '--tag', TAG, '--commit', COMMIT, self.root]
        self.now = int(time.time()) - 60
        self.packages = []
        for name in sorted(vt.origin.asset_names(TAG)):
            if not (name.startswith('SHA256SUMS') or name.endswith('.sha256')):
                path = self.root / name
                path.write_bytes(('inert:' + name).encode())
                if not name.endswith('.manifest.json'):
                    self.packages.append(path)
                    self.report(path, self.old, Microsoft='undetected')
                    self.report(path, self.new, Microsoft='undetected')
                if '-macos-' not in name:
                    (self.root / (name + '.sha256')).write_bytes(f'{digest(path)}  {name}\r\n'.encode())
        for arch in ('arm64', 'x86_64'):
            files = {p.name: digest(p) for p in self.root.glob(f'*-macos-{arch}.*')}
            (self.root / ('SHA256SUMS-macos-' + arch)).write_bytes(vt.origin.checksum_bytes(files))
        self.assertEqual(len(self.packages), 10)
        self.assertEqual(len(list(self.root.iterdir())), 22)

    def report(self, package, directory, when=None, **categories):
        sha = digest(package)
        counts = Counter(malicious=0, suspicious=0, undetected=0, harmless=0)
        counts.update(categories.values())
        rows = {name: {'category': category, 'engine_name': name, 'result': PRIVATE}
                for name, category in categories.items()}
        attrs = {'sha256': sha, 'size': package.stat().st_size, 'last_analysis_stats': counts,
                 'last_analysis_results': rows, 'names': [str(self.home)],
                 'last_analysis_date': when or self.now - (3600 if directory == self.old else 0)}
        target = directory / (sha + '.json')
        target.write_text(json.dumps({'data': {'type': 'file', 'id': sha, 'attributes': attrs}}))
        return target

    def cli(self, code=1, args=None, process=False):
        argv = list(map(str, args or self.args))
        if process:
            result = subprocess.run([sys.executable, '-B', 'packaging/review_release_reports.py', *argv],
                                    cwd=ROOT, capture_output=True, text=True, timeout=20, check=False)
            self.assertEqual(result.stderr, '')
            actual, output = result.returncode, result.stdout
        else:
            with redirect_stdout(io.StringIO()) as stream:
                actual = vt.main(argv)
            output = stream.getvalue()
        self.assertEqual(actual, code, output)
        for marker in (self.home.name, PRIVATE, 'Microsoft', COMMIT, self.packages[0].name):
            self.assertNotIn(marker, output)
        outcome = json.loads(output)
        self.assertFalse(outcome['accepted'])
        if actual == 2:
            return outcome['code']
        self.assertTrue(outcome['packet_written'] and outcome['manual_review_required'])
        packet = self.target.read_text()
        for marker in (self.home.name, PRIVATE, 'inert:'):
            self.assertNotIn(marker, packet)
        data = json.loads(packet)
        for item in (outcome, data):
            self.assertFalse(any(item[key] for key in ('accepted', 'files_uploaded', 'new_scan', 'safety_guaranteed')))
            self.assertEqual([row['sha256'] for row in item['files']], [digest(p) for p in self.packages])
        self.assertEqual(data['sha256'], {p.name: digest(p) for p in self.root.iterdir()})
        self.assertEqual(data['declared_origin']['commit'], COMMIT)
        self.assertEqual([row['name'] for row in data['files']], [p.name for p in self.packages])
        return data['files']

    def test_real_cli_reconciles_each_engine_and_keeps_private_evidence(self):
        package = self.packages[0]
        old = self.report(package, self.old, Microsoft='malicious', Avast='suspicious',
                          AVG='malicious', **{PRIVATE: 'malicious'})
        new = self.report(package, self.new, Microsoft='harmless', Avast='malicious', AVG='timeout',
                          **{PRIVATE + '2': 'suspicious'})
        self.report(self.packages[-1], self.new, ESET='suspicious')
        index = {p.name: digest(p) for p in self.root.iterdir()}
        (self.root / 'SHA256SUMS').write_bytes(vt.origin.checksum_bytes(index))
        results = self.cli(process=True)
        self.assertEqual(results[0]['original']['report_sha256'], digest(old))
        self.assertEqual(results[0]['follow_up']['report_sha256'], digest(new))
        self.assertEqual(results[0]['unresolved'], 4)
        self.assertEqual(results[0]['new_alerts'], 1)
        self.assertEqual(results[-1]['new_alerts'], 1)
        self.assertCountEqual([(r['engine'], r['status']) for r in results[0]['alerts']], [
            ('Microsoft', 'vendor_no_alert'), ('Avast', 'alert_persists'), ('AVG', 'inconclusive'),
            (None, 'engine_missing'), (None, 'new_alert')])
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(self.target.stat().st_mode), 0o600)
        saved = self.target.read_bytes()
        self.cli(2)
        self.assertEqual(self.target.read_bytes(), saved)

    def test_missing_and_stale_reports_never_clear_old_alerts(self):
        a, b, c, d = self.packages[:4]
        for path in (a, b, c):
            self.report(path, self.old, self.now - 10 * 86400, Microsoft='malicious')
        self.report(a, self.new, self.now - 8 * 86400, Microsoft='undetected', Avast='malicious')
        (self.new / (digest(b) + '.json')).unlink()
        self.report(c, self.new, Microsoft='harmless')
        (self.old / (digest(d) + '.json')).unlink()
        self.report(d, self.new, Microsoft='malicious')
        rows = self.cli()
        self.assertTrue(rows[0]['follow_up']['stale'])
        self.assertCountEqual([r['status'] for r in rows[0]['alerts']], ['stale_report', 'new_alert'])
        self.assertEqual([row['unresolved'] for row in rows[:4]], [2, 1, 0, 1])
        self.assertEqual(rows[1]['alerts'][0]['status'], 'no_report')
        self.assertEqual(rows[2]['alerts'][0]['status'], 'vendor_no_alert')
        self.assertEqual(rows[3]['alerts'][0]['status'], 'no_baseline')

    def test_no_alerts_still_require_review_and_embedded_zip_is_included(self):
        extra = self.root / f'proxy-workbench-{TAG[1:]}-windows-x64-embedded.zip'
        extra.write_bytes(self.packages[0].read_bytes())
        self.packages.append(extra)
        self.packages.sort()
        (self.root / (extra.name + '.sha256')).write_text(f'{digest(extra)} *{extra.name}\n')
        with patch.object(vt, '_load', wraps=vt._load) as load:
            results = self.cli()
        self.assertEqual(load.call_count, 20)
        self.assertTrue(all(row['unresolved'] == 0 for row in results))

    def test_bad_reports_and_non_increasing_analysis_dates_do_not_publish(self):
        p = self.packages[-1]
        for when in (self.now - 3600, self.now - 3601, self.now + 9999):
            self.report(p, self.new, when, Microsoft='harmless')
            self.cli(2)
        later = self.report(p, self.new, Microsoft='suspicious')
        raw = later.read_text()
        for edit in (raw.replace(digest(p), '0' * 64), raw.replace('"suspicious": 1', '"suspicious": 0'),
                     raw.replace('"type":', '"type":"file", "type":'), raw.replace('last_analysis_results', 'x')):
            later.write_text(edit)
            self.cli(2)
        self.assertFalse(self.target.exists())

    def test_incomplete_or_changed_release_fails_before_output(self):
        extra = self.root / 'unexpected.zip'
        extra.write_bytes(b'extra')
        self.assertEqual(self.cli(2), 'incomplete_release')
        extra.unlink()
        for path in (self.packages[0], next(self.root.glob('*.manifest.json')),
                     next(self.root.glob('SHA256SUMS-macos-*')), next(self.root.glob('*.sha256'))):
            data = path.read_bytes()
            path.write_bytes(b'changed')
            self.cli(2)
            path.unlink()
            self.assertEqual(self.cli(2), 'incomplete_release')
            path.write_bytes(data)
        (self.root / 'SHA256SUMS').write_text(f'{"0" * 64}  {self.packages[0].name}\n')
        self.assertEqual(self.cli(2), 'checksum_mismatch')
        self.assertFalse(self.target.exists())

    def test_mixed_modes_and_wrong_release_are_refused(self):
        args = self.args
        with patch.object(vt, '_lookup') as lookup, patch.object(vt, '_verify_staged') as stage:
            for command in (['--lookup-hashes', *args[2:]], ['--verify-staged', *args[2:]],
                            ['--vendor', 'Avast', *args], ['--check-draft', 'a.txt', *args],
                            ['--review-packet', self.home / 'other.json', *args],
                            [*args[:2], *args[4:]], [*args[:3], self.old, *args[4:]],
                            [*args[:7], 'v9.9.9', *args[8:]], [*args[:9], 'bad', self.root],
                            [*args, self.root], [*args[:5], self.root / 'new.json', *args[6:]]):
                self.cli(2, command)
            lookup.assert_not_called()
            stage.assert_not_called()
        self.assertFalse(self.target.exists())

    def test_mutation_and_linked_evidence_are_refused(self):
        old = self.old / (digest(self.packages[0]) + '.json')
        load = vt._load
        mutated = False

        def mutate(directory, sha, **kwargs):
            nonlocal mutated
            raw = load(directory, sha, **kwargs)
            if directory == self.new and sha == digest(self.packages[-1]):
                old.write_bytes(b'changed')
                mutated = True
            return raw

        with patch.object(vt, '_load', side_effect=mutate):
            self.cli(2)
        self.assertTrue(mutated)
        self.assertFalse(self.target.exists())
        old.unlink()
        try:
            old.symlink_to(self.new / old.name)
        except OSError:
            self.skipTest('Cannot create symbolic links')
        self.cli(2)
        self.assertFalse(self.target.exists())

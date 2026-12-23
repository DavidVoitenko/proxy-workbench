"""Recompute a report from synthetic records without trusting the supplied output."""
from contextlib import closing, redirect_stderr, redirect_stdout
import io
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.reports import research_report as rr
from tests.reports import test_research_dataset as dataset
from tests.reports import test_research_report as fixtures


ALL = ('--measurements', '--sqlite')
CUTOFF = '2024-03-01'


class ResearchVerify(unittest.TestCase):
    save = fixtures.ResearchReportTests.save
    cohort = fixtures.ResearchReportTests.cohort
    private = fixtures.ResearchReportTests.private

    def setUp(self):
        fixtures.ResearchReportTests.setUp(self)
        with closing(db.connect(self.path)) as conn:
            self.cohort(conn, fields={'requests': 3, 'latency_ms': 123.4})
            self.save(conn, 1, passed=False, protocol='https')  # suppressed in aggregates
            self.save(conn, 1, mode='manual')

    def args(self, output=None, cutoff=CUTOFF):
        return ['--db', str(self.path), '--output', str(output or self.out), '--before', cutoff]

    def verify(self, *flags, output=None, cutoff=CUTOFF, code=0):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err), patch.object(rr, '_write', side_effect=AssertionError):
            rc = rr.main(['--verify', *self.args(output, cutoff), *flags])
        self.private(out.getvalue() + err.getvalue())
        self.assertEqual(rc, code, err.getvalue())
        if code == 0:
            self.assertEqual((out.getvalue(), err.getvalue()), ('Verified. All report files match.\n', ''))
        else:
            self.assertEqual(out.getvalue(), '')
            self.assertTrue(err.getvalue())
        return err.getvalue()

    def create(self, *flags, output=None):
        with redirect_stdout(io.StringIO()):
            self.assertEqual(rr.main([*self.args(output), *flags]), 0)

    def stamps(self):
        return {p.name: (p.stat().st_ino, p.stat().st_mtime_ns, p.read_bytes())
                for p in (self.path, *self.out.iterdir())}

    def test_exact_set_for_all_four_modes_and_no_rewrite(self):
        for index, flags in enumerate([(), ('--measurements',), ('--sqlite',), ALL]):
            with self.subTest(flags=flags):
                self.out = self.root / str(index)
                self.create(*flags)
                before = self.stamps()
                self.verify(*flags)
                self.verify(*flags, cutoff='2024-04-01', code=1)
                self.verify(*flags, cutoff='2024-03-02', code=2)
                self.verify(*(ALL if not flags else ()), code=1)
                self.assertEqual(before, self.stamps())

    def test_every_artifact_compared_as_bytes_including_same_size_change_and_missing_measurement(self):
        self.create(*ALL)
        for file in sorted(self.out.iterdir()):
            original = file.read_bytes()
            for replacement in (original[:-1], original + b'\x00', bytes([original[0] ^ 1]) + original[1:],
                                fixtures.PRIVATE.encode()):
                with self.subTest(file=file.name):
                    file.write_bytes(replacement)
                    before = self.stamps()
                    self.verify(*ALL, code=1)
                    self.assertEqual(before, self.stamps())
            file.write_bytes(original)
        rows = self.out / rr.MEASUREMENTS
        lines = rows.read_bytes().splitlines(keepends=True)
        self.assertEqual(len(lines), 12)
        rows.write_bytes(b''.join(lines[:-1]))
        self.verify(*ALL, code=1)

    def test_removed_rare_observation_changes_only_the_measurement_export(self):
        self.create(*ALL)
        summary = self.root / 'summary'
        self.create('--sqlite', output=summary)
        with closing(db.connect(self.path)) as conn:
            conn.execute("DELETE FROM observations WHERE id='11'")
        self.verify(*ALL, code=1)
        self.verify('--sqlite', output=summary)

    def test_missing_extra_or_nonregular_files_are_never_opened(self):
        self.verify(code=2)
        self.assertFalse(self.out.exists())
        self.create(*ALL)
        extra = self.out / fixtures.PRIVATE
        extra.write_text(fixtures.PRIVATE)
        with patch.object(rr, '_compare_file', side_effect=AssertionError):
            self.verify(*ALL, code=1)
            extra.unlink()
            target = self.out / rr.MEASUREMENTS
            target.unlink()
            self.verify(*ALL, code=1)
            target.mkdir()
            self.verify(*ALL, code=2)
            target.rmdir()
            if hasattr(os, 'mkfifo'):
                os.mkfifo(target)
                self.verify(*ALL, code=2)

    def test_links_to_authentic_data_are_refused_before_comparison(self):
        self.create(*ALL)
        target = self.out / rr.MEASUREMENTS
        original = self.root / 'original'
        target.rename(original)
        try:
            target.symlink_to(original)
        except OSError:
            self.skipTest('links unavailable')
        with patch.object(rr, '_compare_file', side_effect=AssertionError):
            self.verify(*ALL, code=2)
            target.unlink()
            os.link(original, target)
            self.verify(*ALL, code=2)
            target.unlink()
            original.rename(target)
            alias = self.root / 'alias'
            alias.symlink_to(self.out, target_is_directory=True)
            self.verify(*ALL, code=2, output=alias)

    def test_concurrent_replacement_and_database_journal_never_report_success(self):
        self.create(*ALL)
        compare = rr._compare_file

        def change(path, stamp, expected):
            compare(path, stamp, expected)
            if path.name == 'observations.csv':
                tmp = self.root / 'copy'
                tmp.write_bytes(path.read_bytes())
                tmp.replace(path)

        with patch.object(rr, '_compare_file', change):
            self.verify(*ALL, code=2)
        Path(str(self.path) + '-wal').touch()
        self.verify(*ALL, code=2)

    def test_both_entry_points_match_and_refuse_invalid_options_without_echo(self):
        self.create(*ALL)
        before = self.stamps()
        for module in (['proxy_workbench', 'research-report'], ['proxy_workbench.reports.research_report']):
            for flags, code in ((['--verify', *ALL], 0), (['--verify'], 1),
                                (['--verify=' + fixtures.PRIVATE], 2), (['--ver'], 2)):
                result = subprocess.run([sys.executable, '-m', *module, *self.args(), *flags],
                                        capture_output=True, timeout=20, text=True)
                self.private(result.stdout + result.stderr)
                self.assertEqual(result.returncode, code, result.stderr)
        self.assertEqual(before, self.stamps())

    def test_multiple_read_blocks_and_late_byte_difference(self):
        with closing(db.connect(self.path)) as conn:
            dataset.ResearchDatasetTests.rows(self, conn, range(10), repeat=500, latency=13)
        self.create('--measurements')
        path = self.out / rr.MEASUREMENTS
        self.assertGreater(path.stat().st_size, 2 * rr.VERIFY_BLOCK)
        with patch.object(Path, 'read_bytes', side_effect=AssertionError):
            self.verify('--measurements')
            with path.open('r+b') as handle:
                handle.seek(-1, os.SEEK_END)
                handle.write(b'X')
            self.verify('--measurements', code=1)

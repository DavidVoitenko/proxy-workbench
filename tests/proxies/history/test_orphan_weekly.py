"""Weekly review through the installed CLI entry point, on a disposable offline copy."""
from contextlib import closing, redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.base.storage import db
from proxy_workbench.base import maintenance
from proxy_workbench.proxies.history import orphans
from tests.proxies.history import test_orphan_archive as fixture


class WeeklyReview(unittest.TestCase):
    def setUp(self):
        self.copy = fixture.ArchiveTests()
        self.addCleanup(self.copy.doCleanups)
        self.copy.setUp()  # Synthetic history and offline_network.
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.state = self.root / 'orphan-weekly-v1.json'
        self.args = ['--offline-copy', '--weekly-review', str(self.root)]

    def run_review(self, *args, after=0, expected=0):
        out, err = io.StringIO(), io.StringIO()
        clock = patch.object(orphans.time, 'time', return_value=fixture.NOW + after)
        with clock, redirect_stdout(out), redirect_stderr(err):
            try:
                status = __main__.main(['orphans', '--data', str(self.copy.home), *(args or self.args)])
            except SystemExit as exc:
                status = exc.code
        self.assertEqual(status, expected, out.getvalue() + err.getvalue())
        for marker in (fixture.PROXY, self.copy.key, self.copy.plan.url, str(self.root), str(self.copy.home)):
            self.assertNotIn(marker, out.getvalue() + err.getvalue())
        if expected:
            self.assertEqual(out.getvalue(), '')
            return err.getvalue()
        return json.loads(out.getvalue())

    def test_week_boundary_no_writes_to_copy_and_explicit_reversible_confirmation(self):
        before = {p.name: p.read_bytes() for p in self.copy.home.iterdir()}
        first = self.run_review()
        self.assertEqual((first['due'], first['eligible'], first['moved'], first['deleted']), (True, 1, 0, 0))
        token = first['archive_preview']
        record = self.state.read_text()
        self.assertNotIn(token, record)
        self.assertEqual(set(json.loads(record)), {'reviewed_at', 'snapshot', 'public', 'eligible'})
        soon = self.run_review(after=7 * fixture.DAY - 1)
        self.assertFalse(soon['due'])
        self.assertNotIn('archive_preview', soon)
        self.assertEqual(record, self.state.read_text())
        later = self.run_review(after=7 * fixture.DAY)
        self.assertTrue(later['due'])
        self.assertEqual(later['archive_preview'], token)
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.copy.home.iterdir()})
        self.assertEqual(self.copy.move('archive', token)['moved'], 1)
        self.assertEqual(self.copy.move('restore', self.copy.cli()['restore_preview'])['moved'], 1)

    def test_changed_database_and_annotations_force_new_review(self):
        first = self.run_review()
        with closing(db.connect(self.copy.path)) as conn:
            db.upsert_endpoint(conn, 'http://fixture.invalid:8123')
        fresh = self.run_review(after=1)
        self.assertTrue(fresh['due'])
        self.assertNotEqual(first['archive_preview'], fresh['archive_preview'])
        self.copy.move('archive', first['archive_preview'], expected=2)
        (self.copy.home / orphans.ANNOTATIONS).write_text(json.dumps({'entries': {fixture.PROXY: {}}}))
        protected = self.run_review(after=2)
        self.assertEqual((protected['due'], protected['eligible'], protected['archive_preview']), (True, 0, None))

    def test_refuse_even_early_when_verified_scan_expires_or_copy_is_busy(self):
        self.run_review(after=28 * fixture.DAY)
        saved = self.state.read_bytes()
        with maintenance.exclusive_lock(self.copy.home / 'workbench.lock'):
            self.run_review(after=28 * fixture.DAY, expected=2)
        err = self.run_review(after=29 * fixture.DAY + 1, expected=2)
        self.assertIn('no_verified_scan_in_last_30_days', err)
        self.assertEqual(saved, self.state.read_bytes())

    def test_recent_unverified_observations_cannot_authorize_review(self):
        with closing(db.connect(self.copy.path)) as conn:
            conn.execute("UPDATE job SET state='cancelled'")
        err = self.run_review(expected=2)
        self.assertIn('no_verified_scan_in_last_30_days', err)
        self.assertNotIn('no_recorded_check_in_last_30_days', err)
        self.assertFalse(self.state.exists())

    def test_review_lock_and_linked_state_cannot_overwrite_other_files(self):
        with maintenance.exclusive_lock(self.root / 'orphan-weekly.lock'):
            self.run_review(expected=2)
        self.assertFalse(self.state.exists())
        self.state.hardlink_to(self.copy.settings)
        before = self.copy.settings.read_bytes()
        self.run_review(expected=2)
        self.assertEqual(self.state.read_bytes(), before)
        self.assertTrue(self.state.samefile(self.copy.settings))

    def test_explicit_mode_and_private_state_required(self):
        for args in (self.args[1:], self.args + ['--confirm', 'anything'], self.args + ['--archive'],
                     self.args[:-1] + [str(self.copy.home)]):
            self.run_review(*args, expected=2)
        self.assertFalse(self.state.exists())
        self.state.write_text('{"foreign":1}')
        self.run_review(expected=2)
        self.assertEqual(self.state.read_text(), '{"foreign":1}')

    def test_failed_publication_does_not_consume_a_week(self):
        self.run_review()
        saved = self.state.read_bytes()
        with patch.object(orphans.os, 'replace', side_effect=OSError):
            self.run_review(after=7 * fixture.DAY, expected=2)
        self.assertEqual(saved, self.state.read_bytes())
        self.assertTrue(self.run_review(after=7 * fixture.DAY)['due'])

    def test_intermediate_link_must_not_redirect_publication_to_data(self):
        target = self.root / 'safe'
        (target / self.copy.home.name).mkdir(parents=True)
        alias = self.root / 'alias'
        alias.symlink_to(target, target_is_directory=True)
        before = {p.name: p.read_bytes() for p in self.copy.home.iterdir()}
        report = orphans.report

        def redirected(*args, **kwargs):
            result = report(*args, **kwargs)
            alias.rename(self.root / 'old-alias')
            alias.symlink_to(self.copy.home.parent, target_is_directory=True)
            return result

        with patch.object(orphans, 'report', redirected):
            self.run_review(*self.args[:-1], str(alias / self.copy.home.name), expected=2)
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.copy.home.iterdir()})

    def test_replaced_state_during_review_is_never_overwritten(self):
        self.run_review()
        old = self.state.read_bytes()
        report = orphans.report

        def replaced(*args, **kwargs):
            result = report(*args, **kwargs)
            self.state.rename(self.root / 'old-state')
            self.state.symlink_to(self.copy.settings)
            return result

        with patch.object(orphans, 'report', replaced):
            self.run_review(after=7 * fixture.DAY, expected=2)
        self.assertTrue(self.state.is_symlink())
        self.assertEqual((self.root / 'old-state').read_bytes(), old)

    def test_broken_json_never_prints_its_contents_or_a_preview(self):
        self.state.write_text('{"address": "' + fixture.PROXY)
        before = self.state.read_bytes()
        self.run_review(expected=2)
        self.assertEqual(self.state.read_bytes(), before)

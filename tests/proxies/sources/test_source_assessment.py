"""Offline assessment of a synthetic list and a closed SQLite fixture."""
from contextlib import closing, redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.base import maintenance
from proxy_workbench.proxies.sources import assessment
from tests.support.offline_guard import offline_network
from tests.support.workbench_support import add_candidate, store_profile, store_result


NOW = 2_000_000_000
# Generated literals pass the public-source normalizer. No traffic is allowed.
HOST = '[2001:db9:ffff:ffff::1]'
A, B, C, D, E, F, G = [f'http://{HOST}:{port}' for port in range(61001, 61008)]


class Assessment(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.data = self.home / 'data'
        self.data.mkdir()
        self.path = self.data / db.DB_FILENAME
        self.source = self.home / 'private-list.txt'
        self.output = self.home / 'report.json'
        db.migrate(self.path, now=NOW)
        with closing(db.connect(self.path)) as conn:
            db.create_collection(conn, 'Private', collection_id='selected')
            store_profile(conn, 'fixture', dict(request_profile_digest='network', fail_fast={'min_success': .8}))
            for address in (A, B, C, D, E, F):
                add_candidate(conn, address, collection_id='selected')
            add_candidate(conn, G)
            self.save(conn, A, 1)
            self.save(conn, B, 0)
            self.save(conn, C, .78)
            self.save(conn, D, 1, valid_until=NOW)
            self.save(conn, E, 0, error_code='TARGET_UNAVAILABLE')
            self.save(conn, G, 1, collection_id=db.PUBLIC_COLLECTION_ID)
        self.source.write_text('\n'.join((A, B, C, D, E, F, G)), encoding='utf-8')
        for name in ('_source_stream', 'check_proxy', 'collect', 'scan'):
            self.enterContext(patch.object(assessment.proxytool, name, side_effect=AssertionError(name)))

    @staticmethod
    def save(conn, address, score, *, profile='fixture', error_code=None, **kwargs):
        options = dict(collection_id='selected', network_id='network', checked_at=NOW - 30)
        payload = dict(min_target_reliability=score, error_code=error_code)
        store_result(conn, (profile, address, payload), **{**options, **kwargs})

    def cli(self, *args, error=False):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err), patch.object(assessment.time, 'time', return_value=NOW):
            status = assessment.main(['--data', str(self.data), '--input', str(self.source),
                                      '--profile', 'fixture', '--collection', 'selected', *args])
        self.assertEqual(status, 2 if error else 0, (out.getvalue(), err.getvalue()))
        for hidden in (HOST, '://', 'private-list', 'selected', 'fixture', 'secret', str(self.home)):
            self.assertNotIn(hidden, out.getvalue() + err.getvalue())
        if error:
            self.assertEqual(out.getvalue(), '')
            return json.loads(err.getvalue())['error']
        self.assertEqual(err.getvalue(), '')
        return json.loads(out.getvalue()) if out.getvalue() else None

    def snapshot(self):
        return {f.name: (f.stat().st_mtime_ns, f.read_bytes()) for f in self.data.iterdir()}

    def test_scoped_report_counts_canonical_duplicates_and_never_opens_a_writer(self):
        with self.source.open('a') as handle:
            handle.write(f'\n{HOST}:61001 # same\nhttp://secret:secret@{HOST}:61001\n127.0.0.1:8080\n')
        before = self.snapshot()
        expected = dict(schema_version=1, mode='saved_results', source_format='line', profile_revision=1,
                        records=10, rejected_records=2, duplicates=1, unique=7, known=6, new=1,
                        passed=1, failed=2, expired=1, inconclusive=1, no_result=2, unknown=4, pass_rate=.3333)
        self.assertEqual(self.cli(), expected)
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(self.output.exists())

    def test_membership_and_measurement_must_match_collection_access_network_and_revision(self):
        with closing(db.connect(self.path)) as conn:
            self.save(conn, A, 1, collection_id=db.PUBLIC_COLLECTION_ID)
            self.save(conn, B, 1, network_id='unrelated')
            self.save(conn, C, 1, profile_revision=2)
            self.save(conn, D, 1, access_id='private')
            self.save(conn, E, 1, access_revision=2)
            self.save(conn, F, 1, profile='different')
            conn.execute('DELETE FROM results WHERE proxy IN (?,?,?) AND profile_revision=1 '
                         'AND access_id=? AND access_revision=1', (C, D, E, db.PUBLIC_ACCESS_ID))
        report = self.cli()
        self.assertEqual((report['known'], report['new'], report['no_result']), (6, 1, 7))
        self.assertIsNone(report['pass_rate'])

    def test_future_and_malformed_measurements_and_local_errors_are_unknown(self):
        with closing(db.connect(self.path)) as conn:
            self.save(conn, A, 1, checked_at=NOW + 1)
            self.save(conn, B, 2)
            self.save(conn, C, 0, error_code='E_LIMIT_BUDGET')
            self.save(conn, D, 0, error_code='UNREACHABLE')
            self.save(conn, E, 1, error_code='LOCAL_NETWORK_UNAVAILABLE')
            self.save(conn, F, 1)
            conn.execute("UPDATE results SET payload=json_remove(payload,'$.valid_until') WHERE proxy=?", (F,))
        report = self.cli()
        self.assertEqual((report['passed'], report['failed'], report['inconclusive']), (0, 1, 5))
        self.assertEqual(report['pass_rate'], 0)

    def test_wrong_profile_or_collection_never_falls_back_to_public_results(self):
        self.assertEqual(self.cli('--collection', 'missing', error=True), 'unknown_collection')
        self.assertEqual(self.cli('--profile-revision', '2', error=True), 'unknown_profile_revision')
        with closing(db.connect(self.path)) as conn:
            store_profile(conn, 'fixture@2', dict(request_profile_digest='network'), revision=2)
            self.save(conn, A, 1, profile_revision=2)
        report = self.cli('--profile-revision', '2')
        self.assertEqual((report['passed'], report['unknown'], report['profile_revision']), (1, 6, 2))

    def test_page_and_csv_adapters_do_not_follow_links_or_trust_declared_success(self):
        self.source.write_text(json.dumps(dict(data=[
            dict(ip=HOST, port=61001, protocols=['http', 'socks5']),
            dict(proxy=G, uptime=100, last_checked=NOW),
            dict(proxy=A, username='secret')], next='https://secret.invalid', has_more=True)))
        report = self.cli('--source-format', 'page-json')
        self.assertEqual((report['records'], report['rejected_records'], report['unique']), (3, 1, 3))
        self.assertEqual((report['passed'], report['new'], report['unknown']), (1, 2, 2))
        self.source.write_text(f'ip,port,protocol\n{HOST},61002,http\n{HOST},61002,socks5')
        result = self.cli('--source-format', 'fields')
        self.assertEqual((result['failed'], result['new'], result['duplicates']), (1, 1, 0))

    def test_empty_list_and_strict_bounds_do_not_report_a_partial_success(self):
        self.source.write_text('# nothing to measure')
        self.assertIsNone(self.cli()['pass_rate'])
        self.source.write_bytes(b' ' * (assessment.MAX_BYTES + 1))
        self.assertEqual(self.cli(error=True), 'input_limit')
        self.source.write_text((A + '\n') * assessment.MAX_RECORDS)
        self.assertEqual(self.cli()['duplicates'], assessment.MAX_RECORDS - 1)
        with self.source.open('a') as handle:
            handle.write(B)
        self.assertEqual(self.cli('--output', str(self.output), error=True), 'input_limit')
        self.assertFalse(self.output.exists())

    def test_output_is_opt_in_exclusive_and_outside_the_data_folder(self):
        result = self.cli()
        self.assertIsNone(self.cli('--output', str(self.output)))
        self.assertEqual(json.loads(self.output.read_text()), result)
        self.assertEqual(self.cli('--output', str(self.output), error=True), 'output_exists')
        self.assertEqual(self.cli('--output', str(self.data / 'new'), error=True), 'output_inside_data')
        self.assertFalse((self.data / 'new').exists())

    def test_invalid_or_remote_inputs_are_refused_without_echoing_arguments(self):
        self.source.write_bytes(b'\xffsecret')
        self.assertEqual(self.cli(error=True), 'invalid_source')
        self.assertEqual(self.cli('--source-format', 'secret', error=True), 'invalid_arguments')
        for path in ('https://secret.invalid/signed', '//secret/share', r'\\secret\share'):
            self.assertEqual(self.cli('--input', path, error=True), 'local_path_required')
        self.assertEqual(self.cli('--input', str(self.home), error=True), 'regular_file_required')

    def test_busy_or_foreign_database_is_not_modified_or_migrated(self):
        with maintenance.exclusive_lock(self.data / 'workbench.lock'):
            self.assertEqual(self.cli(error=True), 'closed_database_required')
        for suffix in ('-shm', '-wal', '-journal'):
            path = Path(str(self.path) + suffix)
            path.touch()
            self.assertEqual(self.cli(error=True), 'closed_database_required')
            path.unlink()
        with closing(sqlite3.connect(self.path)) as conn:
            conn.execute('PRAGMA application_id=0')
        before = self.snapshot()
        self.assertEqual(self.cli(error=True), 'unsupported_database')
        self.assertEqual(self.snapshot(), before)

    def test_module_entry_point_outputs_only_aggregate_json(self):
        before = self.snapshot()
        result = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench.source_assessment',
                                 '--data', str(self.data), '--input', str(self.source),
                                 '--collection', 'selected', '--profile', 'fixture'],
                                cwd=Path(__file__).resolve().parents[3], text=True, capture_output=True, timeout=15)
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertEqual(json.loads(result.stdout)['known'], 6)
        self.assertNotIn(HOST, result.stdout)
        self.assertEqual(self.snapshot(), before)

    def test_aggregate_measurement_limit_and_snapshot_change_abort_the_report(self):
        with patch.object(assessment.quality, 'BYTE_LIMIT', 1):
            self.assertEqual(self.cli(error=True), 'measurement_limit')
        with patch.object(assessment.orphans, '_snapshot', side_effect=[[1], [2]]):
            self.assertEqual(self.cli('--output', str(self.output), error=True), 'database_changed')
        self.assertFalse(self.output.exists())

    def test_multiple_sql_batches_and_protocol_expansion_are_counted_once(self):
        self.source.write_text(f'{HOST}:61001\n{A}\n{HOST}:61002\n')
        with patch.object(assessment, 'BATCH', 2):
            report = self.cli('--source-format', 'auto')
        # SOCKS4 cannot address IPv6, so each bare entry gives two candidates.
        self.assertEqual((report['records'], report['unique'], report['duplicates']), (3, 4, 1))
        self.assertEqual((report['passed'], report['failed'], report['unknown']), (1, 1, 2))

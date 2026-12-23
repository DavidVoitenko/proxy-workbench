"""Offline multi-list comparison tests for source_assessment."""
from contextlib import closing, redirect_stderr, redirect_stdout
import io
import json
import math
from pathlib import Path
import re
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
# Synthetic IPv6 documentation literals for offline normalizer checks only.
HOST = '[2001:db9:ffff:ffff::3]'
ADDR = [f'http://{HOST}:{port}' for port in range(63001, 63015)]
(A1, A2, A3, A4, A5, A6, A7, A8, A9, A10, A11, A12, A13, A14) = ADDR
RANKING_KEYS = {'rank', 'score', 'winner', 'best', 'recommended', 'priority'}


class _TracingConnection:
    """Read-only sqlite3.Connection wrapper counting SQL queries and endpoint lookups."""

    def __init__(self, inner):
        self._inner = inner
        self.membership_queries = 0
        self.membership_endpoint_ids = []
        self.result_queries = 0
        self.result_endpoint_ids = []

    def execute(self, sql, params=()):
        normalized = ' '.join(sql.split())
        if 'FROM membership m JOIN endpoints e' in normalized:
            self.membership_queries += 1
            # Params: (profile_id, profile_revision, access_id, access_revision, profile, collection_id, *batch)
            self.membership_endpoint_ids.extend(params[6:])
        elif 'FROM results r JOIN endpoints e' in normalized:
            self.result_queries += 1
            # Params: (profile, profile_id, profile_revision, access_id, access_revision, collection_id, *batch)
            self.result_endpoint_ids.extend(params[6:])
        return self._inner.execute(sql, params)

    def __getattr__(self, name):
        return getattr(self._inner, name)


def _walk_keys(node):
    if isinstance(node, dict):
        for key, value in node.items():
            yield key
            yield from _walk_keys(value)
    elif isinstance(node, list):
        for item in node:
            yield from _walk_keys(item)


class SourceAssessmentCompareTest(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.data = self.home / 'data'
        self.data.mkdir()
        self.path = self.data / db.DB_FILENAME
        self.output = self.home / 'compare-report.json'
        self.list1 = self.home / 'secret-alpha-1.txt'
        self.list2 = self.home / 'secret-beta-2.txt'
        self.list3 = self.home / 'token999-3.txt'
        self.list4 = self.home / 'private-pass-4.txt'
        self.list5 = self.home / 'fifth-list-5.txt'
        db.migrate(self.path, now=NOW)
        with closing(db.connect(self.path)) as conn:
            db.create_collection(conn, 'Selected', collection_id='selected')
            store_profile(conn, 'fixture', dict(request_profile_digest='network', fail_fast={'min_success': .8}))
            for address in (A1, A2, A3, A4, A5, A6, A7, A8, A9, A10, A11, A12):
                add_candidate(conn, address, collection_id='selected')
            add_candidate(conn, A13)  # only in public collection -> new in selected
            # A14 is not in the database at all -> new in selected
            self.save(conn, A1, 1.0)
            self.save(conn, A2, 1.0)
            self.save(conn, A3, 0.0)
            self.save(conn, A4, 0.75)  # below min_success 0.8 -> failed
            self.save(conn, A5, 0.0, error_code='UNREACHABLE')
            self.save(conn, A6, 0.0, error_code='CONNECT_TIMEOUT')
            self.save(conn, A7, 1.0, valid_until=NOW)  # expired
            self.save(conn, A8, 0.0, error_code='TARGET_UNAVAILABLE')  # inconclusive
            self.save(conn, A9, 1.0, error_code='LOCAL_NETWORK_UNAVAILABLE')  # inconclusive
            self.save(conn, A10, 0.0, error_code='E_LIMIT_BUDGET')  # inconclusive
            self.save(conn, A11, 1.0, checked_at=NOW + 1)  # future -> inconclusive
            # A12 is known in selected with no result row -> no_result
            self.save(conn, A13, 1.0, collection_id=db.PUBLIC_COLLECTION_ID)

        for name in ('_source_stream', 'check_proxy', 'collect', 'scan'):
            self.enterContext(patch.object(assessment.proxytool, name, side_effect=AssertionError(name)))

    @staticmethod
    def save(conn, address, score, *, profile='fixture', error_code=None, **kwargs):
        options = dict(collection_id='selected', network_id='network', checked_at=NOW - 30)
        payload = dict(min_target_reliability=score, error_code=error_code)
        store_result(conn, (profile, address, payload), **{**options, **kwargs})

    def snapshot(self):
        return {f.name: (f.stat().st_mtime_ns, f.read_bytes()) for f in self.data.iterdir()}

    def cli(self, *args, error=False, input_path=None):
        out, err = io.StringIO(), io.StringIO()
        primary = self.list1 if input_path is None else input_path
        with redirect_stdout(out), redirect_stderr(err), patch.object(assessment.time, 'time', return_value=NOW):
            status = assessment.main(['--data', str(self.data), '--input', str(primary),
                                      '--profile', 'fixture', '--collection', 'selected', *args])
        self.assertEqual(status, 2 if error else 0, (out.getvalue(), err.getvalue()))
        combined = out.getvalue() + err.getvalue()
        for hidden in (HOST, '://', 'secret-alpha', 'secret-beta', 'token999', 'private-pass',
                       'selected', 'fixture', 'secret', str(self.home)):
            self.assertNotIn(hidden, combined)
        for addr in ADDR:
            self.assertNotIn(db.endpoint_id(addr), combined)
        self.assertIsNone(re.search(r'[0-9a-f]{64}', combined))
        if error:
            self.assertEqual(out.getvalue(), '')
            return json.loads(err.getvalue())['error']
        self.assertEqual(err.getvalue(), '')
        return json.loads(out.getvalue()) if out.getvalue() else None

    def test_three_overlapping_lists_exact_counts_matrices_and_exclusives(self):
        # Input 1: A1(pass), A2(pass), A3(fail), A7(expired), A8(target unavailable), A12(no_result),
        #          intra-file dup A1, rejected credentialed entry, rejected 127.0.0.1
        #   unique={A1,A2,A3,A7,A8,A12} (6), records=9, rejected=2, dups=1
        #   known=6, new=0, passed=2, failed=1, expired=1, inconclusive=1, no_result=1, unknown=3, pass_rate=2/3
        #   exclusive to input 1: A3(fail), A7(expired), A12(no_result) -> exclusive_unique=3, exclusive_passed=0
        self.list1.write_text('\n'.join([
            A1, A2, A3, A7, A8, A12,
            f'{HOST}:63001',
            f'http://secret:token999@{HOST}:63001',
            '127.0.0.1:8080',
        ]), encoding='utf-8')
        # Input 2: A1(pass), A4(fail), A5(fail), A9(local err), A13(new, public only), A14(new)
        #   unique={A1,A4,A5,A9,A13,A14} (6), records=6, rejected=0, dups=0
        #   known=4, new=2, passed=1, failed=2, expired=0, inconclusive=1, no_result=2, unknown=3, pass_rate=1/3
        #   exclusive to input 2: A4, A5, A9, A14 -> exclusive_unique=4, exclusive_passed=0
        self.list2.write_text('\n'.join([A1, A4, A5, A9, A13, A14]), encoding='utf-8')
        # Input 3: A2(pass), A6(fail), A8(target unavailable), A10(budget), A11(future), A13(new),
        #          plus A13 duplicate and unparseable line
        #   unique={A2,A6,A8,A10,A11,A13} (6), records=8, rejected=1, dups=1
        #   known=5, new=1, passed=1, failed=1, expired=0, inconclusive=3, no_result=1, unknown=4, pass_rate=1/2
        #   exclusive to input 3: A6, A10, A11 -> exclusive_unique=3, exclusive_passed=0
        self.list3.write_text('\n'.join([A2, A6, A8, A10, A11, A13, A13, 'not a proxy']), encoding='utf-8')

        before = self.snapshot()
        report = self.cli('--compare-input', str(self.list2), '--compare-input', str(self.list3))
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(RANKING_KEYS & set(_walk_keys(report)))

        expected = dict(
            schema_version=1,
            mode='saved_results_compare',
            source_format='line',
            profile_revision=1,
            input_count=3,
            inputs=[
                dict(input=1, records=9, rejected_records=2, unique=6, duplicates=1,
                     known=6, new=0, passed=2, failed=1, expired=1, inconclusive=1,
                     no_result=1, unknown=3, pass_rate=0.6667,
                     exclusive_unique=3, exclusive_passed=0),
                dict(input=2, records=6, rejected_records=0, unique=6, duplicates=0,
                     known=4, new=2, passed=1, failed=2, expired=0, inconclusive=1,
                     no_result=2, unknown=3, pass_rate=0.3333,
                     exclusive_unique=4, exclusive_passed=0),
                dict(input=3, records=8, rejected_records=1, unique=6, duplicates=1,
                     known=5, new=1, passed=1, failed=1, expired=0, inconclusive=3,
                     no_result=1, unknown=4, pass_rate=0.5,
                     exclusive_unique=3, exclusive_passed=0),
            ],
            # Union unique = {A1..A14} (14): known=12, new=2, passed=2, failed=4,
            # expired=1, inconclusive=4, no_result=3, unknown=8, pass_rate=2/6=0.3333
            # Total occurrences across files = (6+1)+(6+0)+(6+1) = 20 -> duplicates = 20 - 14 = 6
            union=dict(records=23, rejected_records=3, unique=14, duplicates=6,
                       known=12, new=2, passed=2, failed=4, expired=1, inconclusive=4,
                       no_result=3, unknown=8, pass_rate=0.3333),
            # Overlaps: (1,2)={A1}, (1,3)={A2,A8}, (2,3)={A13}
            overlap_matrix=[
                [6, 1, 2],
                [1, 6, 1],
                [2, 1, 6],
            ],
            # Passed overlaps: 1={A1,A2}, 2={A1}, 3={A2}
            passed_overlap_matrix=[
                [2, 1, 1],
                [1, 1, 0],
                [1, 0, 1],
            ],
        )
        self.assertEqual(report, expected)

    def test_two_identical_lists_and_five_lists_preserve_order_and_exclusive_counts(self):
        # Two identical lists: 0 exclusive_unique and 0 exclusive_passed.
        self.list1.write_text('\n'.join([A1, A2, A3]), encoding='utf-8')
        self.list2.write_text('\n'.join([A1, A2, A3]), encoding='utf-8')
        identical = self.cli('--compare-input', str(self.list2))
        self.assertEqual(identical['input_count'], 2)
        for item in identical['inputs']:
            self.assertEqual((item['exclusive_unique'], item['exclusive_passed']), (0, 0))
        self.assertEqual(identical['overlap_matrix'], [[3, 3], [3, 3]])
        self.assertEqual(identical['passed_overlap_matrix'], [[2, 2], [2, 2]])
        self.assertEqual(identical['union']['unique'], 3)
        self.assertEqual(identical['union']['duplicates'], 3)

        # Five lists (maximum allowed): verify CLI order 1..5 even when list 1 is worst and list 5 is best.
        self.list1.write_text(A3, encoding='utf-8')  # failed
        self.list2.write_text('\n'.join([A1, A3]), encoding='utf-8')  # 1 pass, 1 fail
        self.list3.write_text(A14, encoding='utf-8')  # new
        self.list4.write_text('\n'.join([A1, A2]), encoding='utf-8')  # 2 pass (shared)
        self.list5.write_text('\n'.join([A1, A2]), encoding='utf-8')  # 2 pass (shared)
        with closing(db.connect(self.path)) as conn:
            add_candidate(conn, A14, collection_id='selected')
            self.save(conn, A14, 1.0)
        # Put an exclusive pass in list 5 instead to test exclusive_passed > 0.
        add_candidate_addr = f'http://{HOST}:63099'
        with closing(db.connect(self.path)) as conn:
            add_candidate(conn, add_candidate_addr, collection_id='selected')
            self.save(conn, add_candidate_addr, 1.0)
        self.list5.write_text('\n'.join([A1, A2, add_candidate_addr]), encoding='utf-8')

        five = self.cli('--compare-input', str(self.list2), '--compare-input', str(self.list3),
                        '--compare-input', str(self.list4), '--compare-input', str(self.list5))
        self.assertEqual(five['input_count'], 5)
        self.assertEqual([item['input'] for item in five['inputs']], [1, 2, 3, 4, 5])
        self.assertEqual(five['inputs'][0]['pass_rate'], 0.0)
        self.assertEqual(five['inputs'][2]['exclusive_unique'], 1)
        self.assertEqual(five['inputs'][2]['exclusive_passed'], 1)
        self.assertEqual(five['inputs'][4]['exclusive_unique'], 1)
        self.assertEqual(five['inputs'][4]['exclusive_passed'], 1)
        self.assertEqual(len(five['overlap_matrix']), 5)
        self.assertEqual(len(five['passed_overlap_matrix']), 5)

    def test_empty_and_non_line_formats_work_consistently_across_inputs(self):
        # All empty/comment-only lists -> zero DB lookups, pass_rate=None.
        self.list1.write_text('# comment only\n', encoding='utf-8')
        self.list2.write_text('\n   \n', encoding='utf-8')
        real_connect = assessment.sqlite3.connect
        tracers = []

        def tracing_connect(*args, **kwargs):
            wrapped = _TracingConnection(real_connect(*args, **kwargs))
            tracers.append(wrapped)
            return wrapped

        with patch.object(assessment.sqlite3, 'connect', side_effect=tracing_connect):
            empty_report = self.cli('--compare-input', str(self.list2))
        self.assertEqual(len(tracers), 1)
        self.assertEqual((tracers[0].membership_queries, tracers[0].result_queries), (0, 0))
        self.assertIsNone(empty_report['union']['pass_rate'])
        self.assertEqual(empty_report['overlap_matrix'], [[0, 0], [0, 0]])

        # One empty + one populated list.
        self.list2.write_text(A1, encoding='utf-8')
        mixed = self.cli('--compare-input', str(self.list2))
        self.assertIsNone(mixed['inputs'][0]['pass_rate'])
        self.assertEqual(mixed['inputs'][1]['pass_rate'], 1.0)
        self.assertEqual(mixed['union']['pass_rate'], 1.0)
        self.assertEqual(mixed['overlap_matrix'], [[0, 0], [0, 1]])

        # page-json format across two files: ignores uptime/last_checked and pagination links.
        self.list1.write_text(json.dumps(dict(
            data=[dict(proxy=A1, uptime=0), dict(proxy=A13, uptime=100, last_checked=NOW)],
            next='https://secret.invalid/page2', has_more=True,
        )), encoding='utf-8')
        self.list2.write_text(json.dumps(dict(
            data=[dict(proxy=A1, uptime=100), dict(proxy=A3, uptime=100)],
            next='https://secret.invalid/page3',
        )), encoding='utf-8')
        pj = self.cli('--source-format', 'page-json', '--compare-input', str(self.list2))
        self.assertEqual((pj['source_format'], pj['union']['passed'], pj['union']['failed'], pj['union']['new']),
                         ('page-json', 1, 1, 1))

        # fields format across two files.
        self.list1.write_text(f'ip,port,protocol\n{HOST},63001,http\n{HOST},63003,http\n', encoding='utf-8')
        self.list2.write_text(f'ip,port,protocol\n{HOST},63001,http\n{HOST},63001,socks5\n', encoding='utf-8')
        fld = self.cli('--source-format', 'fields', '--compare-input', str(self.list2))
        self.assertEqual((fld['source_format'], fld['union']['unique'], fld['union']['passed'],
                          fld['union']['failed'], fld['union']['new']),
                         ('fields', 3, 1, 1, 1))

        # https bare-address format across two files.
        with closing(db.connect(self.path)) as conn:
            https_a = f'https://{HOST}:63050'
            add_candidate(conn, https_a, collection_id='selected')
            self.save(conn, https_a, 1.0)
        self.list1.write_text(f'{HOST}:63050\n', encoding='utf-8')
        self.list2.write_text(f'{HOST}:63050\n{HOST}:63051\n', encoding='utf-8')
        ht = self.cli('--source-format', 'https', '--compare-input', str(self.list2))
        self.assertEqual((ht['source_format'], ht['union']['unique'], ht['union']['passed'], ht['union']['new']),
                         ('https', 2, 1, 1))

    def test_shared_addresses_are_queried_once_with_single_timestamp_and_snapshot(self):
        # 4 heavily overlapping lists: union = {A1, A2, A3, A4, A7} (5 addresses).
        # With BATCH=2, union queries take ceil(5 / 2) = 3 batches total instead of repeating per list.
        shared = [A1, A2, A3, A4]
        self.list1.write_text('\n'.join(shared), encoding='utf-8')
        self.list2.write_text('\n'.join(shared), encoding='utf-8')
        self.list3.write_text('\n'.join([*shared, A7]), encoding='utf-8')
        self.list4.write_text('\n'.join([A1, A2, A7]), encoding='utf-8')

        real_connect = assessment.sqlite3.connect
        tracers = []

        def tracing_connect(*args, **kwargs):
            wrapped = _TracingConnection(real_connect(*args, **kwargs))
            tracers.append(wrapped)
            return wrapped

        real_scoped = assessment.proxytool._scoped_measurements
        scoped_calls = []

        def spy_scoped(*args, **kwargs):
            scoped_calls.append(kwargs.get('window'))
            return real_scoped(*args, **kwargs)

        real_snapshot = assessment.orphans._snapshot
        snapshot_calls = []

        def spy_snapshot(*args, **kwargs):
            result = real_snapshot(*args, **kwargs)
            snapshot_calls.append(result)
            return result

        out, err = io.StringIO(), io.StringIO()
        with (patch.object(assessment, 'BATCH', 2),
              patch.object(assessment.sqlite3, 'connect', side_effect=tracing_connect),
              patch.object(assessment.proxytool, '_scoped_measurements', side_effect=spy_scoped),
              patch.object(assessment.orphans, '_snapshot', side_effect=spy_snapshot),
              patch.object(assessment.time, 'time', side_effect=[NOW, NOW + 10_000]) as mock_time,
              redirect_stdout(out), redirect_stderr(err)):
            status = assessment.main([
                '--data', str(self.data),
                '--input', str(self.list1),
                '--compare-input', str(self.list2),
                '--compare-input', str(self.list3),
                '--compare-input', str(self.list4),
                '--profile', 'fixture',
                '--collection', 'selected',
            ])
        self.assertEqual((status, err.getvalue()), (0, ''))
        report = json.loads(out.getvalue())

        expected_union_ids = sorted(db.endpoint_id(a) for a in (A1, A2, A3, A4, A7))
        expected_batches = math.ceil(len(expected_union_ids) / 2)

        self.assertEqual(len(tracers), 1)
        tracer = tracers[0]
        self.assertEqual(tracer.membership_queries, expected_batches)
        self.assertEqual(tracer.result_queries, expected_batches)
        self.assertEqual(len(scoped_calls), expected_batches)
        # No shared address endpoint_id may be queried more than once.
        self.assertEqual(len(tracer.membership_endpoint_ids), len(set(tracer.membership_endpoint_ids)))
        self.assertEqual(sorted(tracer.membership_endpoint_ids), expected_union_ids)
        self.assertEqual(len(tracer.result_endpoint_ids), len(set(tracer.result_endpoint_ids)))
        self.assertEqual(sorted(tracer.result_endpoint_ids), expected_union_ids)
        # Single timestamp and two snapshots (before + after read).
        self.assertEqual(mock_time.call_count, 1)
        self.assertEqual(len(snapshot_calls), 2)
        # A7 has valid_until == NOW, so it is expired at NOW (and would stay expired, while fresh items stay fresh).
        self.assertEqual(report['union']['expired'], 1)
        self.assertEqual(report['union']['passed'], 2)

    def test_refusals_and_aggregate_limits_abort_cleanly(self):
        self.list1.write_text(A1, encoding='utf-8')
        self.list2.write_text(A2, encoding='utf-8')
        self.list3.write_text(A3, encoding='utf-8')
        self.list4.write_text(A4, encoding='utf-8')
        self.list5.write_text(A5, encoding='utf-8')

        # Incompatible with --baseline.
        baseline = self.home / 'baseline.json'
        baseline.write_text(json.dumps(self.cli()), encoding='utf-8')
        self.assertEqual(self.cli('--compare-input', str(self.list2), '--baseline', str(baseline),
                                  '--output', str(self.output), error=True), 'baseline_incompatible')
        self.assertFalse(self.output.exists())

        # Saved compare report passed as --baseline to single-list mode -> unknown methodology.
        compare_report = self.cli('--compare-input', str(self.list2))
        baseline.write_text(json.dumps(compare_report), encoding='utf-8')
        single_with_compare_baseline = self.cli('--baseline', str(baseline))
        self.assertEqual(single_with_compare_baseline['baseline_comparison']['status'], 'unknown')
        self.assertEqual(single_with_compare_baseline['baseline_comparison']['reasons'], ['baseline_mode_unknown'])

        # More than 4 --compare-input flags (> 5 total lists).
        list6 = self.home / 'sixth.txt'
        list6.write_text(A6, encoding='utf-8')
        self.assertEqual(self.cli('--compare-input', str(self.list2), '--compare-input', str(self.list3),
                                  '--compare-input', str(self.list4), '--compare-input', str(self.list5),
                                  '--compare-input', str(list6), '--output', str(self.output),
                                  error=True), 'too_many_inputs')
        self.assertFalse(self.output.exists())

        # Invalid/remote/symlink/directory/missing --compare-input.
        for bad in ('https://secret.invalid/list', '//secret/share', r'\\secret\share'):
            self.assertEqual(self.cli('--compare-input', bad, error=True), 'local_path_required')
        link = self.home / 'link.txt'
        link.symlink_to(self.list2)
        self.assertEqual(self.cli('--compare-input', str(link), error=True), 'local_path_required')
        self.assertEqual(self.cli('--compare-input', str(self.home), error=True), 'regular_file_required')
        self.assertEqual(self.cli('--compare-input', str(self.home / 'missing.txt'), error=True),
                         'regular_file_required')
        self.list2.write_bytes(b'\xffsecret')
        self.assertEqual(self.cli('--compare-input', str(self.list2), error=True), 'invalid_source')

        # Aggregate byte limit: each file under MAX_BYTES, combined > MAX_BYTES.
        half_plus = b'#' + b' ' * (assessment.MAX_BYTES // 2)
        self.list1.write_bytes(half_plus)
        self.list2.write_bytes(half_plus)
        self.assertEqual(self.cli('--compare-input', str(self.list2), error=True), 'input_limit')

        # Aggregate record limit: exactly MAX_RECORDS across 2 files succeeds; +1 fails.
        half_records = assessment.MAX_RECORDS // 2
        self.list1.write_text((A1 + '\n') * half_records, encoding='utf-8')
        self.list2.write_text((A2 + '\n') * half_records, encoding='utf-8')
        exact = self.cli('--compare-input', str(self.list2))
        self.assertEqual(exact['union']['records'], assessment.MAX_RECORDS)
        with self.list2.open('a', encoding='utf-8') as handle:
            handle.write(A3 + '\n')
        self.assertEqual(self.cli('--compare-input', str(self.list2), '--output', str(self.output),
                                  error=True), 'input_limit')
        self.assertFalse(self.output.exists())

        # Aggregate newline limit: 2 files each with MAX_RECORDS + 1 newlines (total 2 * MAX_RECORDS + 2).
        self.list1.write_text('\n' * (assessment.MAX_RECORDS + 1), encoding='utf-8')
        self.list2.write_text('\n' * (assessment.MAX_RECORDS + 1), encoding='utf-8')
        self.assertEqual(self.cli('--compare-input', str(self.list2), error=True), 'input_limit')

        # Aggregate candidate limit across files (with smaller patched MAX_CANDIDATES).
        self.list1.write_text(f'{HOST}:63001\n', encoding='utf-8')  # auto expands to 2 IPv6 candidates
        self.list2.write_text(f'{HOST}:63002\n', encoding='utf-8')  # +2 = 4 candidates
        with patch.object(assessment, 'MAX_CANDIDATES', 3):
            self.assertEqual(self.cli('--source-format', 'auto', '--compare-input', str(self.list2),
                                      error=True), 'input_limit')

        # Aggregate measurement payload limit across union.
        self.list1.write_text(A1, encoding='utf-8')
        self.list2.write_text(A2, encoding='utf-8')
        with patch.object(assessment.quality, 'BYTE_LIMIT', 1):
            self.assertEqual(self.cli('--compare-input', str(self.list2), error=True), 'measurement_limit')

        # DB lock and snapshot change.
        with maintenance.exclusive_lock(self.data / 'workbench.lock'):
            self.assertEqual(self.cli('--compare-input', str(self.list2), error=True), 'closed_database_required')
        with patch.object(assessment.orphans, '_snapshot', side_effect=[[1], [2]]):
            self.assertEqual(self.cli('--compare-input', str(self.list2), '--output', str(self.output),
                                      error=True), 'database_changed')
        self.assertFalse(self.output.exists())

        # Scope isolation: wrong collection / profile revision.
        self.assertEqual(self.cli('--collection', 'missing', '--compare-input', str(self.list2),
                                  error=True), 'unknown_collection')
        self.assertEqual(self.cli('--profile-revision', '2', '--compare-input', str(self.list2),
                                  error=True), 'unknown_profile_revision')

        # Output handling: exclusive new file outside data directory.
        result = self.cli('--compare-input', str(self.list2))
        self.assertIsNone(self.cli('--compare-input', str(self.list2), '--output', str(self.output)))
        self.assertEqual(json.loads(self.output.read_text(encoding='utf-8')), result)
        self.assertEqual(self.cli('--compare-input', str(self.list2), '--output', str(self.output),
                                  error=True), 'output_exists')
        self.assertEqual(self.cli('--compare-input', str(self.list2), '--output', str(self.data / 'out.json'),
                                  error=True), 'output_inside_data')

    def test_cli_entry_points_and_single_input_backward_compatibility(self):
        self.list1.write_text('\n'.join([A1, A3, A14]), encoding='utf-8')
        self.list2.write_text('\n'.join([A1, A2, A14]), encoding='utf-8')
        before = self.snapshot()

        # Backward compatibility: single list without --compare-input keeps mode='saved_results'.
        single = self.cli()
        self.assertEqual(single['mode'], 'saved_results')
        self.assertNotIn('inputs', single)
        self.assertNotIn('overlap_matrix', single)

        # Standard CLI invocation via both `python -m proxy_workbench.source_assessment` and
        # `python -m proxy_workbench source-assessment`.
        root = Path(__file__).resolve().parents[3]
        for entry in (['-m', 'proxy_workbench.source_assessment'], ['-m', 'proxy_workbench', 'source-assessment']):
            with self.subTest(entry=entry):
                proc = subprocess.run(
                    [sys.executable, '-B', *entry,
                     '--data', str(self.data),
                     '--input', str(self.list1),
                     '--compare-input', str(self.list2),
                     '--collection', 'selected',
                     '--profile', 'fixture'],
                    cwd=root, text=True, capture_output=True, timeout=15,
                )
                self.assertEqual((proc.returncode, proc.stderr), (0, ''))
                payload = json.loads(proc.stdout)
                self.assertEqual(payload['mode'], 'saved_results_compare')
                self.assertEqual(payload['input_count'], 2)
                self.assertEqual(payload['overlap_matrix'], [[3, 2], [2, 3]])
                self.assertNotIn(HOST, proc.stdout)
                self.assertNotIn('secret-alpha', proc.stdout)
        self.assertEqual(self.snapshot(), before)


if __name__ == '__main__':
    unittest.main()

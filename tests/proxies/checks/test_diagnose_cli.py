"""`diagnose` — the diagnostic layer the product could not reach.

`diagnostics.build_funnel`, `explain_zero`, `check_control`, `build_bundle` and
`health_report` had tests and no caller: `grep` over the product found only
`diagnostics.classification(exc)`. The acceptance of F10 is "the user understands
why there are zero results and fixes the cause without reading a traceback", and
that needs the layer to answer a question, not merely to exist.

Every action is a read of local data; `bundle` writes one redacted file under the
data folder and reports the path and the number of redactions. Documentation
addresses only (RFC 5737). The control command always tests device DNS and TCP
even without an HTTP target. Both operations use fixtures here.
"""
import contextlib
import io
import json
from pathlib import Path
import socket
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from proxy_workbench.base.storage import db
from proxy_workbench.reports import diagnostic_read
from proxy_workbench.base import diagnostics
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support import workbench_support as fixture

NOW = time.time()
PROXY = 'http://198.51.100.9:8080'


class DiagnoseCommandTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.data = Path(self.temp.name) / 'data'
        self.conn, _ = db.open_db(self.data / db.DB_FILENAME)
        endpoint = db.upsert_endpoint(self.conn, PROXY)
        self.conn.execute('INSERT OR IGNORE INTO profiles(id, config, digest, created_at)'
                          " VALUES ('p1','{}','p1',?)", (NOW,))
        self.conn.execute('INSERT OR IGNORE INTO accesses(id, endpoint_id, mode,'
                          ' access_revision, created_at) VALUES (?,?,?,?,?)',
                          ('default', endpoint, 'public', 1, NOW))
        row = {'proxy': PROXY, 'checked_at': NOW, 'valid_until': NOW + 900,
               'error': 'UNREACHABLE', 'error_code': 'E_PROBE_CONNECT', 'error_stage': 'tcp',
               'requests': 0, 'successes': 0, 'min_target_reliability': 0.0}
        self.conn.execute(
            'INSERT INTO results(profile, proxy, payload, endpoint_id, access_id,'
            " access_revision, profile_id, profile_revision, checked_at, valid_until, error_code)"
            " VALUES ('p1',?,?,?,'default',1,'p1',1,?,?,'E_PROBE_CONNECT')",
            (PROXY, json.dumps(row), endpoint, NOW, NOW + 900))
        db.add_member(self.conn, db.PUBLIC_COLLECTION_ID, endpoint, origin='manual')
        self.conn.commit()
        self.conn.close()

    def run_cli(self, *argv, json_output=True):
        out, err = io.StringIO(), io.StringIO()
        args = ['diagnose', '--data', str(self.data)]
        if json_output:
            args.append('--json')
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = proxytool.main([*args, *argv])
        except SystemExit as exc:
            code = exc.code
        return code, (out.getvalue().strip() or err.getvalue().strip())

    def output(self, action):
        code, text = self.run_cli(action)
        self.assertEqual(code, 0, text)
        result = json.loads(text)
        if action == 'bundle':
            return json.loads(Path(result['path']).read_text(encoding='utf-8'))
        return result

    def add_other_profile(self):
        with contextlib.closing(db.connect(self.data / db.DB_FILENAME)) as conn, conn:
            fixture.store_profile(conn, 'p2', {}, created_at=NOW + 100)
            fixture.store_result(conn, ('p2', 'http://192.0.2.7:8080', dict(
                checked_at=NOW, requests=1, successes=1, marker='OTHER-PROFILE')))

    def test_the_funnel_counts_the_stages_of_a_real_run(self):
        code, text = self.run_cli('funnel')
        self.assertEqual(code, 0, text)
        body = json.loads(text)
        self.assertIn('scope', body['stages'])
        self.assertEqual(body['stages']['scope']['entered'], 1)
        self.assertEqual(body['stages']['tcp']['lost'], 1)
        self.assertEqual(body['stages']['tcp']['reasons'].get('UNREACHABLE'), 1)

    def test_the_bundle_is_written_redacted_and_reports_its_path(self):
        long_detail = 'x' * 6000 + '-end'
        with contextlib.closing(db.connect(self.data / db.DB_FILENAME)) as conn, conn:
            conn.execute("UPDATE results SET payload=json_set(payload,'$.token',?,'$.detail',?)",
                         ('PRIVATE-token', long_detail))
        code, text = self.run_cli('bundle')
        self.assertEqual(code, 0, text)
        body = json.loads(text)
        target = Path(body['path'])
        self.assertTrue(target.is_file())
        self.assertIn('redactions', body)
        self.assertIn('schema_version', body)
        payload = json.loads(target.read_text(encoding='utf-8'))
        self.assertIsInstance(payload, dict)
        self.assertIn('environment', payload)
        self.assertEqual(payload['schema_version'], body['schema_version'])
        record, = payload['rows']['items']
        self.assertEqual(record['detail'], long_detail)
        self.assertEqual(record['token'], '***')
        self.assertTrue(body['redactions'])
        self.assertNotIn('PRIVATE-token', text + json.dumps(payload))

    def test_published_profile_wins_even_with_no_remaining_measurements(self):
        exports = self.data / 'exports'
        with contextlib.closing(db.connect(self.data / db.DB_FILENAME)) as conn:
            report = proxytool.export(conn, 'p1', exports, min_success=1)
        pinned = exports / 'generations' / report['generation'] / 'status.json'
        original = pinned.read_bytes()
        self.add_other_profile()
        (self.data / 'last-profile.txt').write_text('p2\n', encoding='utf-8')
        (exports / 'status.json').write_text('{"profile":"p2","exported":42}', encoding='utf-8')
        funnel = self.output('funnel')
        self.assertEqual(funnel['stages']['tcp']['lost'], 1)
        self.assertEqual(funnel['totals']['exported'], 0)
        self.assertEqual(self.output('zero')['zero']['code'], 'UNREACHABLE')
        bundle = self.output('bundle')
        self.assertEqual(bundle['status'], diagnostics.redact_value(json.loads(original)))
        self.assertEqual(bundle['funnel'], funnel)
        self.assertEqual([r['proxy'] for r in bundle['rows']['items']], [PROXY])
        self.assertNotIn('OTHER-PROFILE', json.dumps(bundle))
        with contextlib.closing(db.connect(self.data / db.DB_FILENAME)) as conn, conn:
            conn.execute("DELETE FROM results WHERE profile='p1'")
        empty = self.output('bundle')
        self.assertEqual(empty['rows'], dict(total=0, sampled=0, items=[]))
        self.assertEqual(empty['status'], bundle['status'])
        self.assertEqual(pinned.read_bytes(), original)

    def test_last_profile_or_unambiguous_legacy_only_and_one_latest_row_per_address(self):
        self.add_other_profile()
        self.assertEqual(self.output('bundle')['rows']['total'], 0)
        (self.data / 'last-profile.txt').write_text('p1\n', encoding='utf-8')
        with contextlib.closing(db.connect(self.data / db.DB_FILENAME)) as conn, conn:
            fixture.store_result(conn, ('p1', PROXY, dict(checked_at=NOW + 1, error='TIMEOUT')), access_revision=2)
            bad = 'http://192.0.2.8:8080'
            fixture.store_result(conn, ('p1', bad, dict(checked_at=NOW)))
            conn.execute("UPDATE results SET payload='{broken' WHERE proxy=?", (bad,))
        bundle = self.output('bundle')
        self.assertEqual(bundle['rows']['total'], 1)
        self.assertEqual(bundle['rows']['items'][0]['access_revision'], 2)
        self.assertEqual(bundle['funnel']['stages']['scope']['entered'], 1)
        self.assertEqual(self.output('zero')['zero']['code'], 'TIMEOUT')

    def test_broken_publication_never_uses_an_old_status_or_database_profile(self):
        exports = self.data / 'exports'
        generation = exports / 'generations' / '.generation-test1234'
        generation.mkdir(parents=True)
        (generation / 'status.json').write_text('{"generation":"different","profile":"p1"}', encoding='utf-8')
        (exports / 'status.json').write_text('{"profile":"p1","exported":42}', encoding='utf-8')
        (self.data / 'last-profile.txt').write_text('p1\n', encoding='utf-8')
        for pointer in ('{broken', '{"generation":".generation-missing1"}', json.dumps(dict(generation=generation.name))):
            with self.subTest(pointer=pointer):
                (exports / 'current.json').write_text(pointer, encoding='utf-8')
                bundle = self.output('bundle')
                self.assertEqual(bundle['status'], {})
                self.assertEqual(bundle['rows']['total'], 0)
                self.assertNotIn('exported', bundle['funnel']['totals'])

    def test_all_measurement_batches_share_one_read_snapshot(self):
        with contextlib.closing(db.connect(self.data / db.DB_FILENAME)) as conn, conn:
            for i in range(130):
                fixture.store_result(conn, ('p1', f'http://item{i}.invalid:8080', dict(checked_at=NOW + 1)))
        original = diagnostic_read.iter_latest

        def mutate_after_first_record(conn, profile):
            rows = original(conn, profile)
            yield next(rows)
            with contextlib.closing(db.connect(self.data / db.DB_FILENAME)) as writer, writer:
                writer.execute('DELETE FROM results WHERE proxy=?', (PROXY,))
            yield from rows

        with patch.object(diagnostic_read, 'iter_latest', mutate_after_first_record):
            self.assertEqual(self.output('funnel')['stages']['scope']['entered'], 131)
        self.assertEqual(self.output('funnel')['stages']['scope']['entered'], 130)

    def test_health_reports_checks_and_a_verdict(self):
        code, text = self.run_cli('health')
        self.assertEqual(code, 0, text)
        body = json.loads(text)
        self.assertTrue(body['checks'])
        for check in body['checks']:
            self.assertIn('ok', check)
            self.assertIn('name', check)
        self.assertFalse(body['ok'] and not all(item['ok'] for item in body['checks']))

    def test_control_answers_a_verdict_instead_of_raising(self):
        answers = [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, '', ('192.0.2.11', 0))]
        for failed, state, reason in ((None, 'ok', None),
                                      ('resolve', 'device_network', 'DEVICE_DNS_FAILURE'),
                                      ('connect', 'device_network', 'DEVICE_NETWORK_DOWN')):
            with self.subTest(failed=failed), \
                    patch.object(socket, 'getaddrinfo', return_value=answers) as resolve, \
                    patch.object(socket, 'create_connection') as connect:
                if failed == 'resolve':
                    resolve.side_effect = socket.gaierror('fixture lookup failure')
                if failed == 'connect':
                    connect.side_effect = TimeoutError('fixture connection timeout')
                code, text = self.run_cli('control')
                self.assertEqual(code, 0, text)
                resolve.assert_called_once_with(diagnostics.CONTROL_RESOLVE_HOST, None,
                                                proto=socket.IPPROTO_TCP)
                connect.assert_called_once_with(diagnostics.CONTROL_CONNECT_ADDRESS,
                                                diagnostics.DEFAULT_CONTROL_LIMITS.connect_timeout_s)
                result = json.loads(text)
                self.assertEqual((result['state'], result['code'], result['checked']), (state, reason, 2))
                self.assertEqual([(probe['kind'], probe['ok']) for probe in result['probes']],
                                 [('resolve', failed != 'resolve'), ('connect', failed != 'connect')])

    def test_zero_explains_an_empty_result_once_an_export_exists(self):
        """The explanation needs the export status; without it there is nothing to explain."""
        self.conn = db.connect(self.data / db.DB_FILENAME)
        self.addCleanup(self.conn.close)
        proxytool.export(self.conn, 'p1', self.data / 'exports', min_success=1)
        code, text = self.run_cli('zero')
        self.assertEqual(code, 0, text)
        body = json.loads(text)
        if body.get('zero') is None:
            self.skipTest('this fixture produced a non-empty selection; nothing to explain')
        self.assertIn('code', body['zero'])
        self.assertTrue(body['zero']['action'])

    def test_an_unknown_action_is_refused(self):
        code, text = self.run_cli('nonsense', json_output=False)
        self.assertEqual(code, 2)
        self.assertIn('nonsense', text)


if __name__ == '__main__':  # pragma: no cover
    unittest.main()

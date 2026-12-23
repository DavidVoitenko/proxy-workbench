"""Saved public job and synthetic evidence only. No live control or HTTP transport."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.base.storage import db
from proxy_workbench.base import diagnostics
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.health import summary as target_health
from tests.support.offline_guard import offline_network
from tests.proxies.health.test_target_health_regression import NOW, URL, control, row
from tests.support.workbench_support import add_candidate, store_profile

PROFILE = 'PRIVATE-service'
CONFIG = dict(attempts=2, max_bytes=1024, targets=[dict(url=URL, statuses=[200], max_body_bytes=512)])
CUT = dict(status=200, error='CONTENT_TRUNCATED', bytes=101, tls_verified=True)


class BrokenStream(httpx.AsyncByteStream):
    async def __aiter__(self):
        yield b'x' * 101
        raise httpx.RemoteProtocolError('PRIVATE partial response')


class HealthHistory(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(diagnostics, 'check_control', side_effect=AssertionError('live control')))

    def cli(self, *args, error=None):
        out, err = StringIO(), StringIO()
        with (redirect_stdout(out), redirect_stderr(err),
              patch.object(proxytool, 'request_once', side_effect=AssertionError('new request'))):
            code = __main__.main(['service-evidence', *map(str, args)])
        for marker in ('PRIVATE', '.invalid', '://', '192.0.2.', 'RemoteProtocolError', str(self.home),
                       str(NOW), 'Traceback', 'job-'):
            self.assertNotIn(marker, out.getvalue()+err.getvalue())
        if error:
            self.assertEqual((code, out.getvalue(), json.loads(err.getvalue())), (2, '', {'error': error}))
            return
        self.assertEqual((code, err.getvalue()), (0, ''))
        return json.loads(out.getvalue())

    def seed(self, *replies):
        """Populate a disposable journal using the real job writer with a fake transport."""
        workbench = self.enterContext(proxytool.Workbench(self.home))
        self.conn = workbench.conn
        config = proxytool.validate_targets([dict(url=URL, max_body_bytes=512)],
                                           SimpleNamespace(attempts=2, timeout=2, max_bytes=1024))
        store_profile(self.conn, PROFILE, config)
        responses = {f'http://192.0.2.{i}:8080': mode for i, mode in enumerate(replies, 1)}
        for address in responses:
            add_candidate(self.conn, address)
        self.conn.commit()

        def client(proxy, config):
            def reply(request):
                self.assertEqual(request.url, httpx.URL(URL))
                mode = responses[proxy]
                if mode == 'cut':
                    return httpx.Response(200, stream=BrokenStream())
                if mode == 'limit':
                    return httpx.Response(200, content=b'x' * 513)
                return httpx.Response(mode)
            return httpx.AsyncClient(transport=httpx.MockTransport(reply), trust_env=False)

        scope = jobs.Scope(db.PUBLIC_COLLECTION_ID, PROFILE, 1, budgets={'workers': 1})
        items = jobrunner.queue_items(workbench, db.PUBLIC_COLLECTION_ID)
        job = workbench.jobs().submit('check', scope, items)
        with patch.object(proxytool, 'proxy_client', client):
            report, = jobrunner.JobRunner(self.home).run_pending()
        self.assertEqual(report['state'], 'succeeded', report)
        return job.id

    def test_native_https_client_cap_and_service_control(self):
        key = self.seed('cut', 'limit', 503)
        self.conn.execute('DELETE FROM results')
        self.conn.commit()
        before = list(self.conn.iterdump())
        report = self.cli('--data', self.home)
        self.assertEqual((report['total'], report['sampled'], report['unavailable']), (3, 3, 0))
        reports = [r for (r,) in report['measurements']]
        self.assertCountEqual([r['transfer']['finding'] for r in reports],
                              ['repeated_interruption', 'client_limit', 'unknown'])
        for index, result in enumerate(reports, 1):
            transfer = result['transfer']
            self.assertEqual(result['attribution'], 'unknown')
            if transfer['finding'] == 'repeated_interruption':
                self.assertEqual(transfer, dict(finding='repeated_interruption', received_bytes=101,
                                                limit_bytes=512, verification='engine_policy'))
            elif transfer['finding'] == 'client_limit':
                self.assertEqual(transfer, dict(finding='client_limit', reason='body_limit', limit_bytes=512))
            else:
                self.assertEqual(result['finding'], 'http_503')
                args = ('--data', self.home, '--job-id', key, '--item', index)
        at, = self.conn.execute("SELECT started_at FROM observations WHERE verdict LIKE '%HTTP_503%'").fetchone()
        path = self.home / 'PRIVATE.json'
        with patch.object(target_health.time, 'time', return_value=at+86400):
            for status, delta, finding in ((503, 0, 'service_response'), (503, 61, 'unknown'), (200, 0, 'unknown')):
                path.write_text(json.dumps(control(status).to_dict()))
                paired = self.cli(*args, '--control', path, '--control-at', at+delta)
                self.assertEqual(paired['measurements'][0][0]['transfer']['finding'], finding)
                self.assertEqual((paired['sampled'], paired['first_item']), (1, args[-1]))
        self.assertEqual(before, list(self.conn.iterdump()))

    def test_malformed_and_foreign_observations_keep_their_positions(self):
        self.seed('cut', 'limit', 'cut')
        ids = [r[0] for r in self.conn.execute('SELECT observation_id FROM job_item ORDER BY rowid')]
        self.conn.execute('UPDATE observations SET profile_revision=2 WHERE id=?', (ids[0],))
        self.conn.execute('UPDATE observations SET verdict=? WHERE id=?', ('{"PRIVATE":', ids[1]))
        self.conn.commit()
        report = self.cli('--data', self.home)
        self.assertEqual((report['unavailable'], report['measurements'][:2]), (2, [[], []]))
        self.assertEqual(len(report['measurements'][2]), 1)
        self.conn.execute("UPDATE job_item SET access_revision=2")
        self.conn.commit()
        self.cli('--data', self.home, error='history_unavailable')

    def test_bounded_queue_and_single_observation_selection(self):
        key = self.seed(*(['cut']*26))
        args = ('--data', self.home, '--job-id', key)
        report = self.cli(*args)
        self.assertEqual((report['total'], report['sampled'], report['first_item']), (26, 25, 1))
        late = self.cli(*args, '--item', 26)
        self.assertEqual((late['sampled'], late['first_item'], late['unavailable']), (1, 26, 0))
        self.cli(*args, '--item', 27, error='history_unavailable')
        self.conn.execute('UPDATE profiles SET revision=2')
        self.conn.commit()
        self.cli(*args, error='history_unavailable')

    def test_duplicates_and_nonfinite_observation_values_are_unavailable(self):
        self.seed('cut')
        raw, = self.conn.execute('SELECT verdict FROM observations').fetchone()
        for field in ('"requests":2', '"extra":1e500'):
            self.conn.execute('UPDATE observations SET verdict=?', ('{' + field + ',' + raw[1:],))
            self.conn.commit()
            self.assertEqual(self.cli('--data', self.home)['measurements'], [[]])

    def test_bad_arguments_and_absent_database_are_private(self):
        for args in (('--file', 'PRIVATE', '--data', self.home), ('--file', 'PRIVATE', '--item', 1),
                     ('--data', self.home, '--item', 0), ('--data', self.home, '--control', 'PRIVATE'),
                     ('--data', self.home, '--control-at', 12, '--control', 'PRIVATE'),
                     ('--data', self.home, '--job-id', 'PRIVATE', '--job-id', 'PRIVATE')):
            self.cli(*args, error='invalid_arguments')
        self.cli('--data', self.home, error='history_unavailable')
        self.assertFalse((self.home/db.DB_FILENAME).exists())

    def transfer(self, *samples, config=CONFIG, **changes):
        path = self.home / 'PRIVATE.json'
        saved = dict(row(*samples), **changes)
        path.write_text(json.dumps(dict(version=1, config=config, row=saved)))
        with patch.object(target_health.time, 'time', return_value=NOW):
            return self.cli('--file', path)['measurements'][0][0]['transfer']

    def test_only_complete_verified_identical_partial_reads_count(self):
        result = self.transfer(CUT, CUT)
        self.assertEqual(result, dict(finding='repeated_interruption', received_bytes=101,
                                      limit_bytes=512, verification='recorded'))
        for changes in (dict(tls_verified=False), dict(tls_verified=1), dict(bytes=0), dict(bytes=True),
                        dict(bytes=512), dict(bytes=102), dict(error='ReadTimeout'), dict(error='DecodingError'),
                        dict(error_code='TIMEOUT'), dict(outcome='passed'), dict(proxy_status=502),
                        dict(status=429), dict(error_stage='tls'), dict(ok=True), dict(attempt=1),
                        dict(wire=dict(connect=True, status=503)), dict(wire=dict(reply=[5, 4])),
                        dict(budget_limited=True), dict(reference='matched'), dict(method='HEAD')):
            with self.subTest(changes=changes):
                self.assertEqual(self.transfer(CUT, dict(CUT, **changes))['finding'], 'unknown')
        for changes in (dict(requests=3), dict(aborted=True), dict(last_observation_state='preserved'),
                        dict(probe_targets=[dict(url=URL, status=200, bytes=20)])):
            self.assertEqual(self.transfer(CUT, CUT, **changes)['finding'], 'unknown')
        for profile in (dict(url=URL.replace('https:', 'http:')), dict(url=URL, method='HEAD'),
                        dict(url=URL, statuses=[201])):
            result = self.transfer(CUT, CUT, config=dict(CONFIG, targets=[profile]))
            self.assertEqual(result['finding'], 'unknown')
        self.assertEqual(self.transfer(CUT)['reason'], 'incomplete')
        self.assertEqual(self.transfer(CUT, config=dict(CONFIG, attempts=1))['reason'], 'insufficient_attempts')
        no_tls = dict(CUT)
        del no_tls['tls_verified']
        self.assertEqual(self.transfer(no_tls, no_tls)['reason'], 'unverified_response')

    def test_history_does_not_infer_recovery_from_a_direct_status_and_partial_body(self):
        interrupted = dict(row=row(CUT, CUT), control=control(200).to_dict(), control_at=NOW-1)
        failure = dict(status=503, error='HTTP_503')
        refused = dict(row=dict(row(failure, failure), checked_at=NOW-150),
                       control=control(503).to_dict(), control_at=NOW-149)
        path = self.home / 'history.json'
        path.write_text(json.dumps(dict(version=2, config=CONFIG, history=[refused, interrupted])))
        with patch.object(target_health.time, 'time', return_value=NOW):
            report = self.cli('--file', path)
        self.assertEqual([r[0]['transfer']['finding'] for r in report['measurements']],
                         ['service_response', 'repeated_interruption'])
        target, = report['targets']
        self.assertEqual((target['incidents'], target['recoveries']), (1, 0))

    def test_conflicting_controls_do_not_confirm_service_failure(self):
        path = self.home / 'PRIVATE.json'
        failure = dict(status=503, error='HTTP_503')
        for change in (dict(tls_verified=False), dict(socks5_rep=4), dict(wire=dict(status=503)),
                       dict(budget_limited=True)):
            direct = control(503).to_dict()
            direct['probes'][-1].update(change)
            path.write_text(json.dumps(dict(version=1, config=CONFIG, row=row(failure, failure),
                                            control=direct, control_at=NOW)))
            with patch.object(target_health.time, 'time', return_value=NOW):
                report = self.cli('--file', path)['measurements'][0][0]
            self.assertEqual((report['attribution'], report['transfer']['finding']), ('unknown', 'unknown'))

    def test_run_budget_vs_body_limit(self):
        sample = dict(status=200, bytes=100, error='BODY_TOO_LARGE', budget_limited=True)
        self.assertEqual(self.transfer(sample, sample)['reason'], 'run_budget')
        sample['budget_limited'] = False
        self.assertEqual(self.transfer(sample, sample)['finding'], 'unknown')
        sample['bytes'] = 512
        self.assertEqual(self.transfer(sample, sample)['reason'], 'body_limit')

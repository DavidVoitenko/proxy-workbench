"""Family-specific connectivity evidence from complete jobs through the offline CLI."""
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.health import history
from proxy_workbench.base.diagnostics import check_control
from tests.proxies.jobs import test_outages200 as jobs_fixture
from tests.support.workbench_support import add_candidate, store_profile

_V4 = ('http://192.0.2.1:8080', 'http://192.0.2.2:8080')
_V6 = ('http://[2001:db8::1]:8080', 'http://[2001:db8::2]:8080')
_BOTH = _V4 + _V6


class EndpointFamilies(unittest.TestCase):
    cli = jobs_fixture.Outages.cli
    batch = jobs_fixture.Outages.batch

    def setUp(self):
        jobs_fixture.Outages.setUp(self)
        self.workbench = self.enterContext(proxytool.Workbench(self.home))
        self.conn = self.workbench.conn
        self.config = proxytool.validate_targets(
            [dict(url=f'https://{host}.invalid/') for host in ('service', 'comparison')],
            SimpleNamespace(attempts=2, timeout=2, max_bytes=1024))
        self.profile = store_profile(self.conn, 'PRIVATE-service', self.config)
        self.scope = jobs.Scope(db.PUBLIC_COLLECTION_ID, self.profile, 1, budgets={'workers': 1})
        self.at = jobs_fixture._START

    def job(self, failed, addresses=_BOTH, *, direct=True, error=httpx.ConnectTimeout, advance=100):
        def client(proxy, config):
            def reply(request):
                if proxy in failed:
                    raise error('PRIVATE')
                return httpx.Response(200, content=b'ok')
            return httpx.AsyncClient(transport=httpx.MockTransport(reply), trust_env=False)

        endpoints = {add_candidate(self.conn, address) for address in addresses}
        self.conn.commit()
        items = [item for item in jobrunner.queue_items(self.workbench, db.PUBLIC_COLLECTION_ID)
                 if item.endpoint_id in endpoints]
        at = self.at
        self.at += advance
        with (patch('time.time', return_value=at), patch.object(jobs.JobStore, '_now', return_value=at),
              patch.object(proxytool, 'proxy_client', client)):
            job = self.workbench.jobs().submit('check', self.scope, items)
            result, = jobrunner.JobRunner(self.home).run_pending()
        self.assertEqual(result['state'], 'succeeded', result)
        if direct:
            control = check_control(targets=self.config['targets'], checker=lambda item, limits:
                                    dict(ok=True, status=200) if item.kind == 'http' else dict(ok=True))
            history.save_control(self.conn, self.config, self.profile, 1, control.to_dict(), at+3, at+5)
        return job.id

    def test_connections_split_by_family_and_return_on_the_same_hosts(self):
        first = self.job(_V6)
        second = self.job(())
        third = self.job(_V4)
        for key, failed, passed in ((first, 6, 4), (third, 4, 6)):
            report = self.batch(key)
            self.assertNotIn('2001:db8', json.dumps(report))
            self.assertEqual(report['diagnosis']['finding'], 'unknown')
            pattern = report['endpoint_families']
            self.assertEqual((pattern['finding'], pattern['failed_family'], pattern['passed_family']),
                             ('asymmetry', failed, passed))
            self.assertEqual((pattern['ipv4_hosts'], pattern['ipv6_hosts']), (2, 2))
            self.assertFalse(pattern['latest_window_fresh'])
            self.assertIn(f'IPv{failed}', pattern['summary'])
        report = self.batch(second)
        recovery = report['endpoint_families']
        self.assertEqual((recovery['finding'], recovery['recovered_family']), ('recovery', 6))
        self.assertEqual(report['connectivity']['recoveries'], 0)

    def test_different_hosts_overlapping_checks_and_gaps_cannot_confirm_recovery(self):
        self.job(_V6)
        self.job((), _V4 + (_V6[0], 'http://[2001:db8::3]:8080'))
        self.assertNotIn('endpoint_families', self.batch())
        self.job(_V4, advance=4)
        self.job(())
        self.assertNotIn('endpoint_families', self.batch())
        self.job(_V6)
        self.job((), direct=False)
        self.job(())
        self.assertNotIn('endpoint_families', self.batch())

    def test_exclude_mixed_results_missing_controls_and_incomparable_hosts(self):
        for failed, addresses, kwargs in [
            (_V6, _BOTH, dict(direct=False)),
            (_V6, _BOTH, dict(error=httpx.ReadTimeout)),
            (_BOTH, _BOTH, {}),
            ((_V4[0], _V6[0]), _BOTH, {}),
            (_V6, _V4[:1] + _V6, {}),
            (_V6, _BOTH + ('http://private.invalid:8080',), {}),
            (_V6, _BOTH + ('http://192.0.2.3:8000',), {}),
        ]:
            with self.subTest(failed=failed, addresses=addresses, kwargs=kwargs):
                self.job(failed, addresses, **kwargs)
                self.assertNotIn('endpoint_families', self.batch())

    def test_time_boundary_unreliable_summary_and_incomplete_queue(self):
        key = self.job(_V6)
        with patch('time.time', return_value=jobs_fixture._START + 60):
            self.assertTrue(self.batch()['endpoint_families']['latest_window_fresh'])
        with patch('time.time', return_value=jobs_fixture._START + 61):
            self.assertFalse(self.batch()['endpoint_families']['latest_window_fresh'])
        oid, raw = self.conn.execute('SELECT id,verdict FROM observations WHERE job_id=? AND endpoint_id=?',
                                     (key, db.endpoint_id(_V6[0]))).fetchone()
        for change in (lambda r: r.update(code='DNS_ERROR', stage=None),
                       lambda r: r['samples'][0].update(bytes=1),
                       lambda r: r['probe_targets'][0].update(tls_verified=False)):
            row = json.loads(raw)
            change(row)
            self.conn.execute('UPDATE observations SET verdict=? WHERE id=?', (json.dumps(row), oid))
            self.conn.commit()
            self.assertNotIn('endpoint_families', self.batch())
        self.conn.execute('UPDATE job_item SET observation_id=NULL WHERE observation_id=?', (oid,))
        self.conn.commit()
        self.assertNotIn('endpoint_families', self.batch())

    def test_two_successive_groups_in_one_minute_do_not_show_a_family_split(self):
        key = self.job(_V4)
        for oid, raw in self.conn.execute('SELECT id,verdict FROM observations WHERE job_id=?', (key,)).fetchall():
            row = json.loads(raw)
            if row['proxy'] in _V4:
                row['checked_at'] -= 2
                self.conn.execute('UPDATE observations SET started_at=?,verdict=? WHERE id=?',
                                  (row['checked_at'], json.dumps(row), oid))
        self.conn.commit()
        report = self.batch()
        self.assertEqual(report['windows'][0]['first_target_pairs'], {'connection': 2, 'passed': 2})
        self.assertNotIn('endpoint_families', report)

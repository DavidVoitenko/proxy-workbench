"""Offline DNS review of native jobs via service-evidence --data --batch."""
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
from tests.proxies.jobs import test_outages200 as saved
from tests.support.workbench_support import add_candidate, store_profile

_START = saved._START


class SavedDNS(unittest.TestCase):
    setUp = saved.Outages.setUp
    cli = saved.Outages.cli
    batch = saved.Outages.batch

    def prepare(self):
        self.workbench = self.enterContext(proxytool.Workbench(self.home))
        self.conn = self.workbench.conn
        self.config = proxytool.validate_targets(
            [dict(url=f'https://{host}.invalid/') for host in ('one', 'two')],
            SimpleNamespace(attempts=2, timeout=2, max_bytes=1024))
        self.profile = store_profile(self.conn, 'PRIVATE-service', self.config)
        for i in range(1, 4):
            add_candidate(self.conn, f'http://192.0.2.{i}:8080')
        self.conn.commit()

    def job(self, offset, *, delay=5, direct='DNS_ERROR', tcp=True):
        at = _START + offset
        scope = jobs.Scope(db.PUBLIC_COLLECTION_ID, self.profile, 1, budgets={'workers': 1})
        items = jobrunner.queue_items(self.workbench, db.PUBLIC_COLLECTION_ID)

        def reply(request):
            raise httpx.ConnectError('PRIVATE temporary failure in name resolution')

        def client(proxy, config):
            return httpx.AsyncClient(transport=httpx.MockTransport(reply), trust_env=False)

        with (patch('time.time', return_value=at), patch.object(jobs.JobStore, '_now', return_value=at),
              patch.object(proxytool, 'proxy_client', client)):
            job = self.workbench.jobs().submit('check', scope, items)
            result, = jobrunner.JobRunner(self.home).run_pending()
        self.assertEqual(result['state'], 'succeeded', result)
        if delay is None:
            return job.id

        def probe(item, limits):
            if item.kind == 'connect' and tcp:
                return dict(ok=True)
            codes = dict(resolve='DEVICE_DNS_FAILURE', connect='DEVICE_NETWORK_DOWN', http=direct)
            return dict(ok=False, code=codes[item.kind])

        control = check_control(targets=self.config['targets'], checker=probe).to_dict()
        history.save_control(self.conn, self.config, self.profile, 1, control, at+2, at+delay)
        return job.id

    def edit(self, key, change):
        oid, payload = self.conn.execute(
            'SELECT id,verdict FROM observations WHERE job_id=? ORDER BY rowid LIMIT 1', (key,)).fetchone()
        row = json.loads(payload)
        change(row)
        self.conn.execute('UPDATE observations SET verdict=? WHERE id=?', (json.dumps(row), oid))
        self.conn.commit()

    def test_native_control_times_and_age_of_the_combined_window(self):
        self.prepare()
        first = self.job(0)
        second = self.job(20, direct='DNS_TIMEOUT')
        with patch('time.time', return_value=_START+60):
            one = self.batch(first)['diagnosis']
            self.assertEqual((one['finding'], one['reason'], one['control_times']),
                             ('unknown', 'insufficient_control_times', 1))
            report = self.batch(second)
        d = report['diagnosis']
        self.assertEqual((d['finding'], d['reason'], d['control_times']),
                         ('dns_failure', 'dns_failed_tcp_passed', 2))
        self.assertTrue(d['latest_window_fresh'])
        self.assertIn('DNS', d['recommendation'])
        w, = report['connectivity']['windows']
        self.assertEqual((w['finding'], w['event'], report['connectivity']['incidents']),
                         ('dns_failure', None, 0))
        with patch('time.time', return_value=_START+61):
            old = self.batch()['diagnosis']
        self.assertEqual(old, dict(d, latest_window_fresh=False))
        self.edit(first, lambda row: row.update(valid_until=_START+45))
        with patch('time.time', return_value=_START+45):
            self.assertEqual(self.batch()['diagnosis'], old)
        self.edit(first, lambda row: row.update(valid_until=_START+5))
        self.assertEqual(self.batch()['diagnosis']['finding'], 'unknown')

    def test_mixed_direct_evidence_missing_controls_and_contradictions(self):
        self.prepare()
        self.job(0)
        self.job(10, direct='TCP_TIMEOUT')
        self.job(20)
        self.assertEqual(self.batch()['diagnosis']['finding'], 'unknown')
        self.job(100)
        self.job(110, delay=None)
        with patch('time.time', return_value=_START+120):
            missing = self.batch()['diagnosis']
        self.assertFalse(missing['latest_window_fresh'])
        self.assertEqual(missing['finding'], 'unknown')
        self.job(200)
        key = self.job(210)
        self.edit(key, lambda row: row['samples'][0].update(headers_sent=True))
        self.assertEqual(self.batch()['diagnosis']['finding'], 'unknown')
        self.job(300)
        self.job(310, tcp=False)
        self.assertEqual(self.batch()['diagnosis']['finding'], 'unknown')

    def test_duplicate_times_and_separate_or_overlong_windows_cannot_confirm_dns(self):
        self.prepare()
        self.job(0, delay=15)
        self.job(10)
        report = self.batch()
        self.assertEqual(report['connectivity']['windows'][0]['control_times'], 1)
        self.assertEqual(report['diagnosis']['finding'], 'unknown')
        self.job(100)
        self.assertEqual(self.batch()['diagnosis']['finding'], 'unknown')
        self.job(156)
        report = self.batch()
        self.assertEqual(report['diagnosis']['finding'], 'unknown')
        self.assertEqual(report['connectivity']['windows'][-1]['reasons'], ['extended_window'])

    def test_partial_control_only_corroborates_the_covered_interval(self):
        self.prepare()
        add_candidate(self.conn, 'http://192.0.2.4:8080')
        self.conn.commit()
        key = self.job(100)
        # One earlier row lies outside the first direct control's coverage.
        self.conn.execute('UPDATE job SET created_at=?,started_at=? WHERE id=?', (_START, _START, key))
        self.conn.execute("""UPDATE observations SET started_at=?,finished_at=?,
            verdict=json_set(verdict, '$.checked_at', ?) WHERE rowid=(
            SELECT min(rowid) FROM observations WHERE job_id=?)""", (_START, _START+1, _START, key))
        self.conn.commit()
        self.job(120)
        report = self.batch()
        self.assertEqual(report['diagnosis']['finding'], 'unknown')
        self.assertEqual(report['control_history']['partial_jobs'], [1])
        self.assertEqual(report['control_history']['diagnosis']['finding'], 'dns_failure')

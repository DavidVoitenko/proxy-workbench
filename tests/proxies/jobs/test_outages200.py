"""Read-only, whole-job connectivity through the ordinary service-evidence CLI."""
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
from tests.proxies.health import test_control_outages196 as controls
from tests.base.storage import test_target_health_peers as peers
from tests.support.workbench_support import add_candidate, store_profile

_START = peers.batch._START


class Outages(unittest.TestCase):
    setUp = controls.SavedJobs.setUp
    cli = controls.SavedJobs.cli
    seed = controls.SavedJobs.seed
    journal = controls.SavedJobs.journal
    series = controls.SavedJobs.series
    add = controls.SavedJobs.add
    insert = controls.SavedJobs.insert
    fill = controls.SavedJobs.fill
    direct = controls.SavedJobs.direct

    def batch(self, key=None):
        before = list(self.conn.iterdump())
        args = ('--job-id', key) if key else ()
        report = self.cli('--data', self.home, '--batch', *args)
        self.assertEqual(before, list(self.conn.iterdump()))
        self.assertNotIn(str(_START)[:8], json.dumps(report))
        return report

    def test_native_jobs_disjoint_queues_and_independent_saved_controls(self):
        workbench = self.enterContext(proxytool.Workbench(self.home))
        self.conn = workbench.conn
        config = proxytool.validate_targets(
            [dict(url=f'https://{host}.invalid/') for host in ('one', 'two')],
            SimpleNamespace(attempts=2, timeout=2, max_bytes=1024))
        profile = store_profile(self.conn, 'PRIVATE-service', config)
        scope = jobs.Scope(db.PUBLIC_COLLECTION_ID, profile, 1, budgets={'workers': 1})
        keys = []

        def client(proxy, config):
            def reply(request):
                if down:
                    raise httpx.ConnectTimeout('PRIVATE')
                return httpx.Response(200, content=b'ok')
            return httpx.AsyncClient(transport=httpx.MockTransport(reply), trust_env=False)

        def probe(item, limits):
            errors = dict(resolve='DEVICE_DNS_FAILURE', connect='DEVICE_NETWORK_DOWN', http='TCP_TIMEOUT')
            if down:
                return dict(ok=False, code=errors[item.kind])
            return dict(ok=True, status=200) if item.kind == 'http' else dict(ok=True)

        for i, down in enumerate((True, True, False)):
            at = _START + 100*i
            endpoints = {add_candidate(self.conn, f'http://192.0.2.{3*i+j}:8080') for j in (1, 2, 3)}
            self.conn.commit()
            items = [item for item in jobrunner.queue_items(workbench, db.PUBLIC_COLLECTION_ID)
                     if item.endpoint_id in endpoints]
            with (patch('time.time', return_value=at), patch.object(jobs.JobStore, '_now', return_value=at),
                  patch.object(proxytool, 'proxy_client', client)):
                job = workbench.jobs().submit('check', scope, items)
                result, = jobrunner.JobRunner(self.home).run_pending()
            self.assertEqual(result['state'], 'succeeded', result)
            keys.append(job.id)
            control = check_control(targets=config['targets'], checker=probe).to_dict()
            history.save_control(self.conn, config, profile, 1, control, at+3, at+5)
        saved, = self.conn.execute('SELECT COUNT(*) FROM checkpoint WHERE name=?', (history._CONTROL,)).fetchone()
        self.assertEqual(saved, 3)
        self.assertEqual(self.batch(keys[0])['diagnosis']['finding'], 'possible_internet_connection')
        confirmed = self.batch(keys[1])['diagnosis']
        self.assertEqual((confirmed['finding'], confirmed['control_times']), ('internet_connection', 2))
        report = self.batch()
        self.assertEqual(report['diagnosis']['event'], 'recovery')
        self.assertEqual(report['diagnosis']['finding'], 'passed')
        self.assertEqual(report['connectivity']['episodes'],
                         [dict(first_failure_s=0, failure_span_s=100, time_to_recovery_s=200)])

    def test_no_confirmation_across_a_gap_conflict_or_long_delay(self):
        self.series()
        self.add(0, peers._NETWORK, 'offline')
        self.add(121, peers._NETWORK, 'offline')
        self.add(200, peers._NETWORK, 'offline', delay=None)
        self.add(235, peers._NETWORK, 'offline')
        self.add(310, peers._NETWORK, 'offline', delay=61)
        self.add(395, peers._NETWORK, 'offline')
        self.add(410, peers._OK, 200)
        report = self.batch()
        self.assertEqual(report['diagnosis']['finding'], 'unstable')
        health = report['connectivity']
        self.assertEqual(health['incidents'], 0)
        self.assertIn('control_missing', health['windows'][2]['reasons'])
        self.assertIn('control_unusable', health['windows'][3]['reasons'])

    def test_duplicate_times_profile_revisions_and_record_binding(self):
        self.series()
        self.add(0, peers._NETWORK, 'offline', delay=30)
        previous = self.add(10, peers._NETWORK, 'offline', delay=20)
        report = self.batch()
        self.assertEqual(report['diagnosis']['finding'], 'possible_internet_connection')
        self.assertEqual(report['connectivity']['windows'][0]['control_times'], 1)
        self.conn.execute('UPDATE job SET profile_revision=2')
        first = self.add(40, peers._NETWORK, 'offline')
        self.assertEqual(self.batch()['diagnosis']['finding'], 'possible_internet_connection')
        self.conn.execute('UPDATE checkpoint SET state_json=(SELECT state_json FROM checkpoint WHERE job_id=? '
                          'AND name=?) WHERE job_id=? AND name=?',
                          (previous, history._CONTROL, first, history._CONTROL))
        self.add(120, peers._NETWORK, 'offline')
        report = self.batch()
        self.assertEqual(report['connectivity']['jobs'], 2)
        self.assertEqual(report['connectivity']['incidents'], 0)

    def test_network_mismatch_missing_rows_and_recurrence(self):
        self.series()
        self.add(0, peers._NETWORK, 'offline')
        self.add(100, peers._NETWORK, 'offline')
        self.conn.execute('UPDATE job_item SET observation_id=NULL WHERE observation_id=?', (self.ids[1],))
        self.add(120, peers._NETWORK, 'offline')
        result = self.batch()['connectivity']
        self.assertEqual((result['incidents'], result['stopped_at']), (0, 'untimed_items'))
        self.add(240, peers._NETWORK, 'offline')
        self.add(340, peers._OK, 200, change=lambda i, r: r.update(network_id='PRIVATE') if i == 2 else None)
        self.add(440, peers._PATH, 200)
        self.add(540, peers._SERVICE, 503)
        self.add(640, peers._OK, 200)
        self.add(740, peers._NETWORK, 'offline')
        self.add(760, peers._NETWORK, 'offline', reverse=True)
        report = self.batch()
        self.assertEqual(report['diagnosis']['event'], 'recurrence')
        result = report['connectivity']
        self.assertEqual([w['finding'] for w in result['windows']],
                         ['internet_connection', 'internet_connection', 'unknown', 'path', 'target',
                          'passed', 'internet_connection'])
        self.assertEqual(result['episodes'][0]['time_to_recovery_s'], 520)
        self.assertEqual((result['incidents'], result['recoveries']), (2, 1))

    def test_merged_window_limit_and_control_time_limit(self):
        self.series()
        self.add(0, peers._NETWORK, 'offline')
        self.add(60, peers._NETWORK, 'offline')
        self.add(180, peers._NETWORK, 'offline')
        self.add(280, peers._NETWORK, 'offline', delay=60)
        result = self.batch()['connectivity']
        self.assertEqual(result['incidents'], 0)
        self.assertEqual(result['windows'][0]['reasons'], ['extended_window'])

    def test_limit_is_applied_before_profile_filter_and_an_old_anchor_excludes_newer_jobs(self):
        self.series()
        old = self.add(0, peers._NETWORK, 'offline')
        for index in range(19):
            key = self.add(10 + index, peers._OK, 200, delay=None)
            self.conn.execute('UPDATE job SET profile_revision=2 WHERE id=?', (key,))
        anchor = self.add(100, peers._NETWORK, 'offline')
        self.assertEqual(self.batch()['diagnosis']['finding'], 'possible_internet_connection')
        self.cli('--data', self.home, '--batch', '--job-id', old, error='history_unavailable')
        self.add(120, peers._NETWORK, 'offline')
        self.assertEqual(self.batch()['diagnosis']['finding'], 'internet_connection')
        self.assertEqual(self.batch(anchor)['diagnosis']['finding'], 'possible_internet_connection')

    def test_duplicate_or_expired_control_never_closes_an_episode(self):
        self.series()
        self.add(0, peers._NETWORK, 'offline')
        self.add(120, peers._NETWORK, 'offline')
        self.add(240, peers._OK, 200)
        self.direct(200, 251)
        self.add(360, peers._OK, 200, change=lambda i, r: r.update(valid_until=_START + 370))
        result = self.batch()['connectivity']
        self.assertEqual((result['incidents'], result['recoveries']), (1, 0))
        self.assertIsNone(result['episodes'][0]['time_to_recovery_s'])

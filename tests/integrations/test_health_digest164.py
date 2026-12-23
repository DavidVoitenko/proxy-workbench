"""One-command offline review against disposable journals and simulated HTTPS."""
import json
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

import httpx

from tests.proxies.checks import test_health_history171 as native
from tests.proxies.jobs import test_history207 as dns
from tests.proxies.jobs import test_history228 as https
from tests.web.api import test_outage323 as private
from tests.proxies.jobs import test_outages200 as jobs
from tests.base.storage import test_target_health_peers as peers
from tests.support.offline_guard import offline_network


class _Digest(unittest.TestCase):
    cli = native.HealthHistory.cli

    def digest(self, key=None, at=None):
        before = list(self.conn.iterdump())
        options = ('--job-id', key) if key else ()
        with patch('time.time', return_value=at or time.time()):
            result = self.cli('--data', self.home, '--digest', *options)
        self.assertEqual(before, list(self.conn.iterdump()))
        q = result['queue']
        self.assertEqual(q['total'], sum(q[k] for k in ('complete', 'incomplete', 'unavailable', 'pending')))
        self.assertLessEqual(q['confirmed'], q['complete'])
        self.assertTrue(result['summary'])
        self.assertTrue(result['recommendation'])
        for marker in ('Owners', 'fixture', 'owner1.', 'owner2.', str(dns._START)):
            self.assertNotIn(marker, json.dumps(result))
        return result


class Private(_Digest):
    client = private.Recovery.client
    start = private.Recovery.start
    segment = private.Recovery.segment

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        private.Recovery.setUp(self)

    def test_unprotected_queue_through_module_entry(self):
        key = self.start(protect=False)
        self.segment(lambda i, s: 200, 'succeeded')
        before = list(self.conn.iterdump())
        command = [sys.executable, '-B', '-m', 'proxy_workbench', 'service-evidence',
                   '--data', str(self.home), '--digest', '--job-id', key]
        with offline_network() as guard:
            run = subprocess.run(command, capture_output=True, check=True, text=True, timeout=30)
            guard.collect_children()
            self.assertEqual(guard, [])
        self.assertEqual(before, list(self.conn.iterdump()))
        self.assertEqual(run.stderr, '')
        result = json.loads(run.stdout)
        self.assertEqual((result['scope'], result['queue']['confirmed']), ('private', 6))
        self.assertNotIn('runs', result)
        self.assertNotIn(key, run.stdout)
        self.assertNotIn('192.0.2.', run.stdout)
        self.assertNotIn('owner1.', run.stdout)

    def test_isolated_observation_needs_peers_and_exact_item(self):
        key = self.start()
        self.segment(lambda i, s: 200 if i != 3 else httpx.ConnectTimeout('private'), 'succeeded')
        result = self.digest(key)
        self.assertEqual((result['finding'], result['failed_item']), ('isolated_observation', 4))
        self.assertEqual((result['queue']['confirmed'], result['queue']['confirmed_percent']), (5, 83.33))
        self.assertIn('No direct comparison', result['summary'])
        self.conn.execute("""UPDATE checkpoint SET state_json=json_set(state_json,
                          '$.interruption.windows[0].failed_item',1) WHERE name='execution'""")
        self.conn.commit()
        self.assertNotIn('failed_item', self.digest(key))

    def test_pending_attempts_and_recovery_do_not_double_count(self):
        key = self.start()
        self.segment(lambda i, s: 503 if s == 2 else 200, 'paused')
        first = self.digest(key)
        self.assertEqual(first['finding'], 'service_pause')
        self.assertEqual(first['queue']['pending'], 6)
        self.assertEqual(first['queue']['confirmed'], 0)
        self.assertEqual(first['services'][0]['attempts'], {})
        self.assertEqual(first['services'][1]['runs']['last_refusals'], {'503': 3})
        time.sleep(.025)
        self.store.resume(key)
        self.segment(lambda i, s: 200, 'succeeded')
        result = self.digest(key)
        self.assertEqual((result['runs'], result['queue']['complete'], result['queue']['confirmed']), (2, 6, 6))
        self.assertEqual(result['services'][1]['runs']['event'], 'recovery')
        self.assertEqual(result['services'][1]['attempts'], {'passed': 6})
        self.assertEqual(result['services'][1]['repeats'], 0)
        self.assertNotIn('event', result)

    def test_rate_limit_and_pending_have_distinct_scopes(self):
        key = self.start()
        self.segment(lambda i, s: 429, 'partial')
        result = self.digest(key)
        self.assertEqual((result['finding'], result['queue']['pending']), ('rate_limit', 6))
        self.assertEqual([s['runs']['latest'] for s in result['services']], ['rate_limit', 'pending'])
        self.assertEqual(self.calls, [(0, 1)])

    def test_timeout_and_explicit_private_selection(self):
        key = self.start()
        self.segment(lambda i, s: 200 if i == 0 else httpx.ConnectTimeout('private'), 'paused')
        result = self.digest(key)
        self.assertEqual((result['finding'], result['queue']['pending']), ('timeout', 5))
        self.assertEqual((result['queue']['confirmed'], result['queue']['confirmed_percent']), (1, 16.67))
        self.assertEqual(result['services'][0]['runs']['last_attempts']['silence'], 3)
        self.cli('--data', self.home, '--digest', error='history_unavailable')
        self.cli('--data', self.home, '--job-id', key, '--batch', error='history_unavailable')
        self.conn.execute('UPDATE job_item SET access_revision=2')
        self.conn.commit()
        self.cli('--data', self.home, '--job-id', key, '--digest', error='history_unavailable')


class SavedControls(_Digest):
    setUp = https.HttpsComparison.setUp
    job = https.HttpsComparison.job
    edit = https.HttpsComparison.edit

    def test_one_control_cannot_establish_dns_or_connection_loss(self):
        first = dns.SavedDNS.job(self, 0)
        second = dns.SavedDNS.job(self, 20)
        result = self.digest(first, self.at + 60)
        self.assertEqual((result['finding'], result['control_times']), ('unknown', 1))
        self.assertEqual(result['services'][0]['attempts'], {'dns': 6})
        result = self.digest(second, self.at + 60)
        self.assertEqual((result['finding'], result['control_times'], result['fresh']), ('dns_failure', 2, True))
        self.assertFalse(self.digest(second, self.at + 61)['fresh'])
        first = dns.SavedDNS.job(self, 200, tcp=False)
        second = dns.SavedDNS.job(self, 220, tcp=False)
        self.assertEqual(self.digest(first, self.at + 230)['finding'], 'possible_internet_connection')
        self.assertEqual(self.digest(second, self.at + 230)['finding'], 'internet_connection')

    def test_service_recovery_and_gaps(self):
        first = self.job([500] * 3, 500)
        second = self.job([200] * 3, 200)
        result = self.digest(first, self.at)
        self.assertEqual((result['finding'], result['service'], result['http_status']), ('shared', 1, 500))
        self.assertFalse(result['fresh'])
        self.assertIn('Historical', result['summary'])
        current = self.digest(second, self.at - 80)
        self.assertEqual((current['event'], current['elapsed_s']), ('recovery', 90))
        self.assertEqual((current['queue']['confirmed'], current['services'][1]['repeats']), (3, 3))
        self.edit(second, lambda row: row['samples'][0].update(attempt=2))
        result = self.digest(second, self.at - 80)
        self.assertEqual((result['finding'], result['queue']['confirmed']), ('incomplete', 2))
        self.assertNotIn('event', result)

    def test_certificate_failure_requires_its_own_comparison(self):
        first = self.job([200, 'cert', 200], 200)
        second = self.job([200, 'cert', 200], None)
        result = self.digest(first, self.at)
        self.assertEqual((result['finding'], result['stage']), ('path', 'certificate_verification'))
        self.assertIn('verification enabled', result['recommendation'])
        self.assertNotIn('failed_item', self.digest(second, self.at))


class Queue(_Digest):
    setUp = jobs.Outages.setUp
    seed = jobs.Outages.seed
    journal = jobs.Outages.journal
    series = jobs.Outages.series
    add = jobs.Outages.add
    insert = jobs.Outages.insert
    fill = jobs.Outages.fill
    direct = jobs.Outages.direct

    def test_conflicting_path_and_pending_gaps(self):
        self.series()
        key = self.add(0, peers._PATH, 200)
        self.assertEqual(self.digest(key, dns._START + 15)['failed_item'], 1)
        self.add(20, peers._PATH[::-1], 200, reverse=True)
        result = self.digest(at=dns._START + 35)
        self.assertEqual(result['finding'], 'unstable')
        self.assertNotIn('failed_item', result)
        self.conn.execute('UPDATE job_item SET observation_id=NULL WHERE observation_id=?', (self.ids[1],))
        self.conn.commit()
        gap = self.digest(at=dns._START + 35)
        self.assertEqual((gap['finding'], gap['queue']['unavailable'], gap['queue']['pending']), ('incomplete', 1, 0))

    def test_unconfirmed_gateway_and_expired_success(self):
        self.series()
        key = self.add(0, peers._SERVICE, 503, delay=None)
        result = self.digest(key, dns._START + 10)
        self.assertEqual((result['finding'], result['http_status'], result['service']), ('gateway_observed', 503, 1))
        self.assertNotIn('failed_item', result)
        key = self.add(100, peers._OK, 200, delay=None)
        self.assertEqual(self.digest(key, dns._START + 110)['queue']['confirmed'], 3)
        old = self.digest(key, dns._START + 220)
        self.assertEqual((old['queue']['confirmed'], old['queue']['fresh'], old['fresh']), (2, 0, False))
        self.assertNotIn('event', old)

    def test_repeated_observation_and_future_end_time(self):
        self.series()
        key = self.add(0, peers._OK, 200)
        self.conn.execute('UPDATE observations SET finished_at=? WHERE id=?', (dns._START + 30, self.ids[0]))
        self.conn.execute('''UPDATE job_item SET endpoint_id=(SELECT endpoint_id FROM observations WHERE id=?),
                             observation_id=? WHERE observation_id=?''', (self.ids[1], self.ids[1], self.ids[2]))
        self.conn.commit()
        result = self.digest(key, dns._START + 20)
        self.assertEqual((result['queue']['unavailable'], result['queue']['confirmed']), (3, 0))
        self.assertEqual(result['services'][0]['attempts'], {})
        self.assertEqual(result['finding'], 'incomplete')

    def test_client_limit_and_partial_transfer(self):
        self.seed('cut', 'limit', 200)
        result = self.digest()
        self.assertEqual(result['finding'], 'mixed_transfers')
        service, = result['services']
        self.assertCountEqual([e['reason'] for e in service['read_examples']], ['client_limit', 'repeated_interruption'])
        self.assertEqual((service['min_bytes'], service['max_bytes'], service['limit_bytes']), (101, 101, 512))
        self.assertEqual(service['observations'], {'client_limit': 1, 'repeated_interruption': 1, 'valid': 1})
        self.assertEqual(result['queue']['confirmed_percent'], 33.33)

    def test_incompatible_arguments(self):
        for args in (('--file', 'PRIVATE'), ('--data', self.home, '--batch'), ('--data', self.home, '--item', 1),
                     ('--data', self.home, '--digest'), ('--data', self.home, '--confirm-direct'),
                     ('--data', self.home, '--dns-history', 'PRIVATE', '--dns-approved', 'PRIVATE')):
            self.cli('--digest', *args, error='invalid_arguments')

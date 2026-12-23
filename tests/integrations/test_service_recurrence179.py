"""Private service episode links from the offline CLI, with simulated checks only."""
import json
import time

import httpx

from tests.integrations import test_health_digest164 as cli
from tests.proxies.jobs import test_service_history169 as history


class PrivateEpisodes(cli._Digest):
    setUp = history.History.setUp
    client = history.History.client
    start = history.History.start
    segment = history.History.segment
    check = history.History.check
    module = history.History.module

    def passed(self):
        return self.check(lambda i, s: 200)

    def test_one_service_timeout_preserves_its_peer_and_history_in_both_orders(self):
        for failed in (1, 2):
            def timeout(i, s):
                return httpx.ConnectTimeout('PRIVATE') if i == 3 and s == failed else 200

            first = self.check(timeout)
            key = self.check(timeout, reverse=True)
            verdict, = self.conn.execute('SELECT verdict FROM observations WHERE job_id=? AND endpoint_id=?',
                                         (key, self.keys[3])).fetchone()
            row = json.loads(verdict)
            self.assertEqual((row['successes'], row['http_responses'], row['requests']), (1, 1, 2))
            self.assertEqual(row['probe_targets'][failed - 1]['code'], 'TCP_TIMEOUT')
            self.assertEqual(row['probe_targets'][2 - failed]['status'], 200)

            result = self.module(key)
            self.assertEqual((result['finding'], result['queue']['confirmed']), ('timeout', 5))
            self.assertEqual(result['service'], failed)
            self.assertNotIn('failed_item', result)
            for marker in ('PRIVATE', 'TCP_TIMEOUT', 'ConnectTimeout', self.group, *self.keys):
                self.assertNotIn(marker, json.dumps(result))
            self.assertFalse(result['history']['direct_confirmed'])
            good, bad = result['services'][2 - failed], result['services'][failed - 1]
            self.assertEqual((good['observations'], good['confirmed']), ({'valid': 6}, 6))
            self.assertEqual(good['history']['failed_paths'][-2:], [0, 0])
            self.assertEqual((bad['attempts'], bad['confirmed']), ({'passed': 5, 'timeout': 1}, 5))
            self.assertEqual((bad['history']['finding'], bad['history']['failed_item']), ('repeated_path', 3))
            self.assertEqual(bad['history']['failed_paths'][-2:], [1, 1])
            past = self.digest(first, time.time() + 8000)
            self.assertEqual(past['services'][2 - failed]['observations'], {'expired': 6})
            self.assertEqual(past['queue']['confirmed'], 0)

    def test_repeated_attempts_only_count_as_one_job_and_mixed_retries_cannot_confirm_it(self):
        self.conn.execute("UPDATE profiles SET config=json_set(config,'$.attempts',2) WHERE id='fixture'")
        self.conn.commit()

        def timeout(i, s):
            return httpx.ConnectTimeout('PRIVATE') if i < 2 and s == 2 else 200

        self.check(timeout)
        key = self.check(timeout)
        result = self.digest(key)
        self.assertEqual((result['finding'], result['service'], result['history']['jobs']), ('timeout', 2, 2))
        good, bad = result['services']
        self.assertEqual((good['observations'], good['attempts']), ({'valid': 6}, {'passed': 12}))
        self.assertEqual((bad['confirmed'], bad['history']['finding']), (4, 'repeated_service'))
        self.assertEqual(bad['history']['failed_paths'], [2, 2])
        self.assertEqual(bad['attempts'], {'timeout': 4, 'passed': 8})

        self.passed()
        key = self.check(timeout)
        episode = self.digest(key)['services'][1]['history']['recurrence']
        self.assertEqual((episode['finding'], episode['episodes'][-1]['returned_from']), ('recurrence', 1))

        key = self.check(lambda i, s: timeout(i, s) if self.calls.count((i, s)) == 1 else 200)
        result = self.digest(key)
        self.assertEqual(result['history']['jobs'], 0)
        self.assertEqual(result['services'][1]['confirmed'], 4)
        self.assertNotIn('service', result)

    def test_incomplete_or_conflicting_mixed_entry_breaks_the_comparison(self):
        def timeout(i, s):
            return httpx.ConnectTimeout('PRIVATE') if i == 3 and s == 2 else 200

        self.check(timeout)
        key = self.check(timeout)
        raw, = self.conn.execute('SELECT verdict FROM observations WHERE job_id=? AND endpoint_id=?',
                                 (key, self.keys[3])).fetchone()
        for case, change in enumerate((
                lambda row: row.update(code='DNS_TIMEOUT'),
                lambda row: row.update(http_responses=2),
                lambda row: row['outcomes'].update(passed=True),
                lambda row: row['probe_targets'][1].pop('stage'),
                lambda row: row['probe_targets'][1].update(successes=False),
                lambda row: row['probe_targets'][0].update(status=204),
                lambda row: row['probe_targets'][1].update(http_responses=1),
                lambda row: row['probe_targets'][1].update(code='TCP_REFUSED'),
                lambda row: row['samples'][1].pop('error_code'),
                lambda row: row['samples'][1].update(error='ConnectionRefusedError'),
                lambda row: row['samples'][1].update(headers_sent=True),
                lambda row: row['samples'][1].update(bytes=1),
                lambda row: row['samples'][1].update(wire={'status': 200}),
                lambda row: row['samples'][1].update(attempt=2),
                lambda row: row['samples'].pop())):
            row = json.loads(raw)
            change(row)
            with self.subTest(case=case):
                self.conn.execute('UPDATE observations SET verdict=? WHERE job_id=? AND endpoint_id=?',
                                  (json.dumps(row), key, self.keys[3]))
                self.conn.commit()
                result = self.digest(key)
                self.assertEqual(result['history']['jobs'], 0)
                for service in result['services']:
                    self.assertEqual(service['confirmed'], 5)
                    self.assertEqual(service['history']['finding'], 'unknown')

    def test_module_links_reordered_timeout_after_complete_passes(self):
        def timeout(i, s):
            return httpx.ConnectTimeout('PRIVATE') if i == 3 else 200

        self.check(timeout)
        self.check(timeout, reverse=True)
        recovered = self.passed()
        self.passed()
        selected = self.check(timeout, reverse=True)
        self.passed()
        calls = self.calls[:]
        report = self.module(selected)
        self.assertEqual(self.calls, calls)
        self.assertFalse(report['history']['direct_confirmed'])
        for marker in ('PRIVATE', 'TCP_TIMEOUT', 'ConnectTimeout', self.group, *self.keys):
            self.assertNotIn(marker, json.dumps(report))
        for service in report['services']:
            trend = service['history']
            self.assertEqual(trend['failed_paths'], [1, 1, 0, 0, 1])
            result = trend['recurrence']
            self.assertEqual((result['finding'], result['recoveries'], result['recurrences']),
                             ('recurrence', 1, 1))
            self.assertEqual(result['evidence'], 'proxy_paths')
            details = dict(scope='path', stage='connection', failed_paths=1, failed_item=3)
            self.assertEqual(result['episodes'], [
                dict(details, first_job=1, last_job=2, recovered_job=3),
                dict(details, first_job=5, last_job=5, returned_from=1)])
        past = self.digest(recovered, time.time() + 8000)['services'][0]['history']['recurrence']
        self.assertEqual((past['finding'], past['evidence'], past['recurrences']), ('recovered', 'historical', 0))
        self.assertEqual(past['episodes'][0]['failed_item'], 4)

    def test_paths_responses_and_other_services_keep_distinct_links(self):
        def failure(paths, status=500, service=2, reverse=False):
            return self.check(lambda i, s: status if i in paths and s == service else 200, reverse=reverse)

        failure([0, 1])
        self.passed()
        moved = failure([4, 5], reverse=True)
        self.passed()
        changed = failure([0, 1], 400)
        self.passed()
        other = failure([0, 1], service=1)
        self.passed()
        returned = failure([0, 1], reverse=True)
        self.passed()
        again = failure([0, 1])
        for key, changes in ((moved, ['paths']), (changed, ['paths', 'result'])):
            result = self.digest(key)['services'][1]['history']['recurrence']
            self.assertEqual((result['finding'], result['recurrences']), ('different_failure', 0))
            self.assertNotIn('returned_from', result['episodes'][-1])
            self.assertEqual(result['episodes'][-1]['changes'], changes)
        first, second = [s['history']['recurrence'] for s in self.digest(other)['services']]
        self.assertEqual((first['finding'], second['finding']), ('first_failure', 'recovered'))
        result = self.digest(returned)['services'][1]['history']['recurrence']
        self.assertEqual(result['episodes'][-1], dict(first_job=9, last_job=9, returned_from=1,
                                                     scope='service', stage='http', http_status=500, failed_paths=2))
        result = self.digest(again)['services'][1]['history']['recurrence']
        self.assertEqual((result['recurrences'], result['episodes'][-1]['returned_from']), (2, 9))

    def test_transport_code_and_shared_scope_must_match(self):
        self.check(lambda i, s: httpx.ConnectTimeout('PRIVATE'))
        self.passed()
        changed = self.check(lambda i, s: httpx.ConnectError('PRIVATE'))
        self.passed()
        self.check(lambda i, s: 500)
        self.passed()
        narrower = self.check(lambda i, s: 500 if s == 2 else 200)
        for key, change in ((changed, 'result'), (narrower, 'scope')):
            result = self.digest(key)['services'][1]['history']['recurrence']
            self.assertEqual((result['finding'], result['recurrences']), ('different_failure', 0))
            self.assertEqual(result['episodes'][0]['scope'], 'shared')
            self.assertEqual(result['episodes'][-1]['changes'], [change])

    def test_mixed_failure_interval_cannot_bridge_two_matching_episodes(self):
        def failure(i, s):
            return 500 if i == 1 else 200

        self.check(failure)
        self.passed()
        self.check(failure)
        self.check(lambda i, s: 500 if i == 2 else 200)
        mixed = self.passed()
        key = self.check(failure)
        result = self.digest(mixed)['services'][0]['history']['recurrence']
        self.assertEqual((result['finding'], result['recoveries']), ('unknown', 1))
        self.assertEqual(result['episodes'][-1], dict(scope='mixed', first_job=3, last_job=4))
        result = self.digest(key)['services'][0]['history']['recurrence']
        self.assertEqual((result['finding'], result['recurrences']), ('first_failure', 0))

    def test_incomplete_pass_is_a_boundary_even_if_only_a_peer_is_missing(self):
        def failure(i, s):
            return 500 if i == 0 else 200

        self.check(failure)
        gap = self.passed()
        key = self.check(failure)
        self.conn.execute('UPDATE job_item SET observation_id=NULL WHERE job_id=? AND endpoint_id=?',
                          (gap, self.keys[4]))
        self.conn.commit()
        for selected, jobs in ((gap, 0), (key, 1)):
            result = self.digest(selected)
            self.assertEqual(result['history']['jobs'], jobs)
            for service in result['services']:
                detail = service['history']['recurrence']
                self.assertEqual((detail['finding'], detail['evidence']), ('unknown', 'insufficient_jobs'))
                self.assertNotIn('episodes', detail)

"""Private service episode links from the offline CLI, with simulated checks only."""
import json
import time

import httpx

from tests import test_health_digest164 as cli, test_service_history169 as history


class PrivateEpisodes(cli._Digest):
    setUp = history.History.setUp
    client = history.History.client
    start = history.History.start
    segment = history.History.segment
    check = history.History.check
    module = history.History.module

    def passed(self):
        return self.check(lambda i, s: 200)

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

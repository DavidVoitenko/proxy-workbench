"""Recovery polling reuses only facts from the caller's current read transaction."""
from collections import Counter
import json
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.health import outage_retry
from tests.web.api import test_outage323 as check
from tests.proxies.jobs import test_watch_recovery166 as watch
from tests.support.workbench_support import add_candidates


class RecoverySnapshot(unittest.TestCase):
    # This fixture uses temporary data, a scoped jobs.read key, a real HTTP
    # listener and the loopback guard. Worker replies use MockTransport.
    setUp = watch.WatchRecovery.setUp
    client = watch.WatchRecovery.client
    segment = watch.WatchRecovery.segment

    def batch(self, count=10, size=100):
        more = [f'http://192.0.2.{i % 250 + 1}:{9000 + i // 250}' for i in range(size - len(self.proxies))]
        self.proxies.extend(more)
        add_candidates(self.conn, more, collection_id=self.group, origin='manual')
        first = check.Recovery.start(self)
        state = self.segment(lambda i, s: httpx.Response(503, headers={'Retry-After': '60'}), 'paused')
        job = self.store.job(first)
        items = [jobs.QueueItem(item.endpoint_id, item.item_id, item.access_id, item.access_revision)
                 for item in self.store.items(first)]
        self.assertEqual(len(items), size)
        ids = [first]
        for _ in range(count - 1):
            key = self.store.submit(job.kind, job.scope, items).id
            self.store.pause(key)
            self.store.save_checkpoint(key, 'execution', state)
            ids.append(key)
        self.path = 'jobs/progress?recovery=true&ids=' + ','.join(reversed(ids))
        return ids, state

    def test_scoped_report_and_validator_match_individual_reads_with_linear_decoding(self):
        ids, state = self.batch()
        self.store.resume(ids[-1])
        self.store.start(ids[-1])
        self.store.finish(ids[-1], state='partial')
        self.enterContext(patch('proxy_workbench.web.api.job_reads.time', monotonic=time.monotonic,
                                time=lambda: state['next_attempt_at'] - 1))
        summary = outage_retry.recovery_summary

        def separate(*args, **kwargs):
            kwargs.pop('snapshot')
            return summary(*args, **kwargs)

        with patch.object(outage_retry, 'recovery_summary', separate):
            expected = self.web.get(self.path)
        self.assertEqual(expected.status_code, 200)
        with (patch.object(jobs.JobStore, 'queue_progress', side_effect=AssertionError('second queue count')),
              patch.object(outage_retry, '_execution', wraps=outage_retry._execution) as read,
              patch.object(jobrunner, '_sample_profile_digest', wraps=jobrunner._sample_profile_digest) as digest):
            result = self.web.get(self.path)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.content, expected.content)
        self.assertEqual(result.headers['etag'], expected.headers['etag'])
        self.assertEqual([row['recovery']['status'] for row in result.json()['items']], ['history'] + ['wait'] * 9)
        self.assertEqual(digest.call_count, 1)
        # A visible record can be visited as a peer before its own turn.
        # We retain only its scalar deadline, never its entire JSON payload.
        calls = Counter(call.args[1] for call in read.call_args_list)
        self.assertEqual(set(calls), set(ids))
        self.assertLessEqual(max(calls.values()), 2)
        conditional = self.web.get(self.path, headers={'If-None-Match': expected.headers['etag']})
        self.assertEqual((conditional.status_code, conditional.content), (304, b''))

    def test_foreign_delay_hidden_and_rechecked_with_policy_and_job_evidence(self):
        ids, state = self.batch(3, 6)
        other = self.store.submit('check', jobs.Scope('other', 'fixture', 1)).id
        now = state['next_attempt_at'] + 10
        self.enterContext(patch('proxy_workbench.web.api.job_reads.time', monotonic=time.monotonic, time=lambda: now))
        self.store.save_checkpoint(other, 'execution', dict(next_attempt_at=now + 100))
        with patch.object(outage_retry, '_execution', wraps=outage_retry._execution) as read:
            reply = self.web.get(self.path)
        self.assertEqual(sum(call.args[1] == other for call in read.call_args_list), 1)
        self.assertNotIn(other, reply.text)
        self.assertNotIn(str(now + 100), reply.text)
        for row in reply.json()['items']:
            self.assertEqual(row['recovery']['status'], 'wait')
            self.assertNotIn('until', row['recovery'])

        def poll(previous, statuses):
            result = self.web.get(self.path, headers={'If-None-Match': previous.headers['etag']})
            self.assertEqual(result.status_code, 200)
            self.assertEqual([row['recovery']['status'] for row in result.json()['items']], statuses)
            return result

        self.store.save_checkpoint(other, 'execution', dict(next_attempt_at=False))
        invalid = poll(reply, ['changed'] * 3)
        self.store.save_checkpoint(other, 'execution', dict(next_attempt_at=now - 1))
        ready = poll(invalid, ['eligible'] * 3)
        # A local rule edit alone must defeat an old validator.
        (self.home / 'denylist.txt').write_text(self.proxies[0], encoding='utf-8')
        denied = poll(ready, ['changed'] * 3)
        (self.home / 'denylist.txt').write_text('', encoding='utf-8')
        # A profile digest mismatch in one scope must stay local even
        # when another member has already validated the same profile.
        key = sorted(ids)[1]
        self.store.resume(key)
        self.store.start(key)
        self.store.finish(key, state='partial')
        scope = json.loads(self.store.job(key).scope.to_json())
        scope['profile_digest'] = 'mismatch'
        self.conn.execute('UPDATE job SET scope_json=? WHERE id=?', (json.dumps(scope), key))
        self.conn.commit()
        poll(denied, ['changed' if job == key else 'eligible' for job in reversed(ids)])

    def test_shared_checkpoint_limit_is_still_counted_per_job(self):
        ids, state = self.batch(2, 6)
        # Keep distinct dates even with a coarse filesystem or system clock.
        self.conn.execute("UPDATE checkpoint SET at=? WHERE job_id=? AND name='execution'",
                          (self.store.job(ids[1]).created_at - 1, ids[0]))
        self.conn.commit()
        for _ in range(100):
            key = self.store.submit('check', jobs.Scope('other', 'fixture', 1)).id
            self.store.save_checkpoint(key, 'execution', dict(next_attempt_at=state['next_attempt_at']))
        # Both encounter the 100 foreign checkpoints. Only the first
        # must also count the second job, created after the first pause.
        result = self.web.get(self.path)
        self.assertEqual([(row['id'], row['recovery']['status']) for row in result.json()['items']],
                         [(ids[1], 'wait'), (ids[0], 'changed')])

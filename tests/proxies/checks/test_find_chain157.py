"""Small private queues use one snapshot without sharing goals or authorization."""
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.proxies.checks import engine as proxytool
from tests.web.api import test_api_advance187 as api
from tests.proxies.checks import test_search_advance185 as search
from tests.web.api.test_apiv1_service import get
from tests.support.workbench_support import add_candidates


class SavedQueueHistory(unittest.TestCase):
    setUp = search.AdvanceSearch.setUp
    client = search.AdvanceSearch.client
    cli = search.AdvanceSearch.cli
    first = search.AdvanceSearch.first
    resume = search.AdvanceSearch.resume

    def test_one_profile_read_but_every_address_and_scope_are_still_verified(self):
        self.good.clear()
        add_candidates(self.conn, [f'http://127.0.0.1:{port}' for port in range(11000, 11020)],
                       collection_id=self.group, origin='import')
        self.conn.commit()
        job = self.first()
        ids = [job['job_id']]
        for _ in range(8):
            job = self.resume(1, '--advance', ids[-1])
            ids.append(job['job_id'])
        self.assertEqual((job['requests'], job['budget_remaining']['requests']), (18, 82))

        # Legacy formatting is valid. A different scope or a revoked,
        # unsuccessful address in the middle must still block the next job.
        self.conn.execute("UPDATE job SET scope_json=' '||scope_json WHERE id=?", (ids[4],))
        self.conn.execute('DROP INDEX IF EXISTS accesses_by_endpoint')
        self.conn.commit()
        with patch.object(jobrunner, 'resolve_profile', wraps=jobrunner.resolve_profile) as resolve:
            self.assertEqual(self.resume(1)['checked'], 18)
            resolve.assert_called_once()
        scope, = self.conn.execute('SELECT scope_json FROM job WHERE id=?', (ids[4],)).fetchone()
        self.conn.execute("UPDATE job SET scope_json=json_set(scope_json,'$.budgets.max_requests',200) WHERE id=?",
                          (ids[4],))
        self.conn.commit()
        self.assertEqual(self.resume(2, '--advance', ids[-1])['error'], 'plan_changed')
        self.conn.execute("UPDATE job SET scope_json=?,profile_revision=2 WHERE id=?", (scope, ids[4]))
        self.conn.commit()
        self.assertEqual(self.resume(2, '--advance', ids[-1])['error'], 'plan_scope_changed')
        self.conn.execute("UPDATE job SET profile_revision=1 WHERE id=?", (ids[4],))
        self.conn.execute("""INSERT INTO accesses(id,endpoint_id,mode,access_revision)
                             SELECT 'revoked',endpoint_id,'none',2 FROM job_item WHERE job_id=? LIMIT 1""", (ids[4],))
        self.conn.commit()
        self.assertEqual(self.resume(2, '--advance', ids[-1])['error'], 'plan_membership_or_access_changed')
        self.assertEqual(len(self.checked), 18)
        self.assertEqual(self.conn.execute('SELECT count(*) FROM job').fetchone()[0], len(ids))


@unittest.skipIf(sqlite3.sqlite_version_info < (3, 38), 'requires SQLite JSON token hints')
class FilteredQueueHistory(unittest.TestCase):
    setUp = api.PrivateAdvance.setUp
    post = api.PrivateAdvance.post
    first = api.PrivateAdvance.first
    approve = api.PrivateAdvance.approve
    finish = api.PrivateAdvance.finish

    def prepare(self):
        self.body['budget'].update(max_bytes=10000, max_requests=100)
        self.head = self.first(1)
        for index in range(9):
            plan = self.post('plan', 200, advance_from=self.head)
            self.assertEqual(plan['queue_want'], 1 if index == 0 else 2)
            self.head = self.approve(plan, str(index))['job_id']
            self.finish(3)
            self.now += 31
        # The column still claims expiry. The actual TTL and timing live
        # in the saved payload and must be checked against each observation.
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.valid_until',?,'$.latency_ms',90)",
                          (self.now + 600,))
        self.conn.commit()

    def read(self):
        answer = get(self.client, '/v1/jobs/' + self.head, key='owner',
                     query='matches=true&sort=latency&max_latency_ms=5&min_valid_seconds=60')
        self.assertEqual(answer.status_code, 200, answer.json())
        return answer.json()['matches'], dict(answer.headers)

    def test_sparse_results_keep_successor_limits_order_and_current_rights(self):
        self.prepare()
        addresses = self.addresses
        self.conn.executemany("UPDATE results SET payload=json_set(payload,'$.latency_ms',?) WHERE proxy=?",
                              [(1, addresses[5]), (2, addresses[6]), (5, addresses[31])])
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.valid_until',?) WHERE proxy=?",
                          (self.now + 60, addresses[5]))
        self.conn.execute("UPDATE results SET payload=substr(payload,1,length(payload)-1)||? WHERE proxy=?",
                          (r',"latency_\u006ds":3}', addresses[7]))
        self.conn.commit()
        with patch.object(proxytool, '_decode_measurement', wraps=proxytool._decode_measurement) as decode:
            current, _ = self.read()
        self.assertEqual(decode.call_count, 3)
        self.assertEqual([x['proxy'] for x in current['items']], [addresses[6], addresses[31]])
        with patch.object(sqlite3, 'sqlite_version_info', (3, 37, 0)):
            self.assertEqual(current, self.read()[0])
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'none',2)",
                          (db.endpoint_id(addresses[6]),))
        self.conn.execute("UPDATE job_item SET observation_id='replaced' WHERE endpoint_id=?",
                          (db.endpoint_id(addresses[31]),))
        self.conn.commit()
        after, _ = self.read()
        self.assertEqual([x['proxy'] for x in after['items']], [addresses[7]])
        self.assertEqual(after['missing'], 1)

    def test_future_observation_cannot_validate_a_shortfall(self):
        self.prepare()
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.checked_at',?) WHERE proxy=?",
                          (self.now + 1, self.addresses[5]))
        self.conn.commit()
        current, headers = self.read()
        self.assertEqual(current['found'], 0)
        self.assertNotIn('ETag', headers)
        self.now += 1
        self.assertIn('ETag', self.read()[1])

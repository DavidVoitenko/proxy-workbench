"""Only the current job's explicit stop evidence belongs in its summary."""
from contextlib import closing
import json
from pathlib import Path
import tempfile
import unittest

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.integrations.mcp import status as mcp_status
from tests.integrations.mcp import test_mcp_status as support
from tests.web.api.test_apiv1_service import FakeKeys, get
from tests.integrations.mcp.test_mcp_summary128 import EXPECTED, sample


class SummaryReasons(unittest.TestCase):
    start = support.MonitorTest.start
    stub = support.MonitorTest.stub

    def setUp(self):
        support.MonitorTest.setUp(self)
        self.server = self.stub()
        self.monitor = mcp_status.Monitor(api_port=self.server.server_port, job_summary=True)

    def poll(self, value):
        self.server.response = 200, json.dumps(value).encode()
        before = len(self.server.calls)
        answer = self.monitor.summary(value['id'])
        self.assertEqual(self.server.calls[before:], [
            (f"/v1/jobs/{value['id']}?progress=true", 'Bearer scope-fixture', None)])
        return answer

    def test_explicit_stop_codes_and_only_matching_http_evidence(self):
        for reason, status in (('RATE_LIMITED', 429), ('TARGET_UNAVAILABLE', 502),
                               ('TARGET_UNAVAILABLE', 503), ('TARGET_UNAVAILABLE', 504),
                               ('TARGET_UNAVAILABLE', None), ('RATE_LIMITED', None)):
            private = dict(target_index=2, next_attempt_at=1900000000, note='private-marker',
                           budget_remaining={'requests': 0})
            value = dict(sample(), state='partial', stop_reason=reason, target_status=status, **private)
            expected = dict(EXPECTED, state='partial', stop_reason=reason)
            if status is not None:
                expected['target_status'] = status
            self.assertEqual(self.poll(value), expected)

    def test_partial_and_search_reasons_have_a_closed_vocabulary(self):
        self.assertEqual(set(mcp_status._PARTIAL_STOPS), set(api._CHECK_STOP_REASONS) |
                         {'E_PUBLIC_QUARANTINE', 'RATE_LIMITED', 'TARGET_UNAVAILABLE'})
        self.assertEqual(set(mcp_status._SEARCH_STOPS), set(api._SEARCH_STOP_REASONS))
        for reason in (*mcp_status._PARTIAL_STOPS, *mcp_status._SEARCH_STOPS):
            with self.subTest(reason=reason):
                value = dict(sample(), state='partial', stop_reason=reason)
                self.assertEqual(self.poll(value), dict(EXPECTED, state='partial', stop_reason=reason))
        value = dict(sample(), state='succeeded', stop_reason='want_short_ip')
        self.assertEqual(self.poll(value), dict(EXPECTED, state='succeeded', stop_reason='want_short_ip'))

    def test_rejects_untrusted_inconsistent_or_stale_reasons(self):
        for change in (dict(stop_reason='private-marker'), dict(stop_reason=['RATE_LIMITED']),
                       dict(stop_reason=None), dict(target_status=429),
                       dict(stop_reason='RATE_LIMITED', target_status=503),
                       dict(stop_reason='TARGET_UNAVAILABLE', target_status=429),
                       dict(stop_reason='LOCAL_NETWORK_UNAVAILABLE', target_status=502),
                       dict(stop_reason='E_LIMIT_BUDGET', target_status=429),
                       dict(state='paused', stop_reason='RATE_LIMITED'),
                       dict(state='running', stop_reason='stopped'),
                       dict(state='cancelled', stop_reason='stopped')):
            self.assertEqual(self.poll(dict(dict(sample(), state='partial'), **change)), {'error': 'invalid_response'})
        for status in (True, '503', 503.0, 407, 500, 999, ['private-marker']):
            self.assertEqual(self.poll(dict(sample(), state='partial', stop_reason='TARGET_UNAVAILABLE',
                                           target_status=status)), {'error': 'invalid_response'})

    def test_real_api_suppresses_old_stop_metadata_on_pause_and_cancel(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        conn, _ = db.open_db(home / db.DB_FILENAME)
        self.enterContext(closing(conn))
        store = jobs.JobStore(conn)
        reader = apiv1.Principal('fixture', collections=('mine',), permissions=frozenset({'jobs.read'}))
        service = apiv1.ApiV1(api.WorkbenchService(home), FakeKeys([reader]))
        job = store.submit('check', jobs.Scope('mine', 'private-marker', 1), [jobs.QueueItem('item')])
        store.start(job.id)
        store.pause(job.id, reason_code='paused_by_user')
        store.save_checkpoint(job.id, 'execution', dict(stop_reason='TARGET_UNAVAILABLE',
                                                       target_status=503, budget_remaining={'requests': 0}))
        for state in ('paused', 'cancelled'):
            if state == 'cancelled':
                store.cancel(job.id)
            reply = get(service, '/v1/jobs/' + job.id, key=reader.key_id, query='progress=true')
            self.assertEqual(reply.status_code, 200)
            expected = dict(state=state, paused=state == 'paused', total=1, finished=0, unfinished=1, issues=[])
            if state == 'paused':
                expected['pause_reason'] = 'paused_by_user'
            self.assertEqual(self.poll(reply.json()), expected)

    def test_recovery_then_manual_pause_then_unconfirmed_pause(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        conn, _ = db.open_db(home / db.DB_FILENAME)
        self.enterContext(closing(conn))
        store = jobs.JobStore(conn, clock=lambda: 100.)
        reader = apiv1.Principal('fixture', collections=('mine',), permissions=frozenset({'jobs.read'}))
        service = apiv1.ApiV1(api.WorkbenchService(home), FakeKeys([reader]))
        job = store.submit('check', jobs.Scope('mine', 'private-marker', 1), [jobs.QueueItem('item')])

        def read(reason):
            url = '/v1/jobs/' + job.id
            self.assertNotIn('pause_reason', get(service, url, key=reader.key_id).json())
            value = get(service, url, key=reader.key_id, query='progress=true').json()
            self.assertEqual(value.get('pause_reason'), reason)
            summary = self.poll(value)
            self.assertNotIn('error', summary)
            self.assertEqual(summary.get('pause_reason'), reason)
            self.assertNotIn('private-marker', json.dumps(summary))

        store.start(job.id)
        store.recover(now=1000., heartbeat_timeout_s=20)
        read('heartbeat_timeout')
        store.resume(job.id)
        read(None)
        store.pause(job.id, reason_code='paused_by_user')
        read('paused_by_user')
        store.resume(job.id)
        store.pause(job.id, reason_code='private-marker')
        read(None)
        with conn:
            conn.execute("UPDATE job_event SET code='paused_by_user',data_json=? WHERE job_id=? AND seq=?",
                         ('{"action":"pause","from":"running","to":"queued","to":"paused"}', job.id,
                          store.last_seq(job.id)))
        read(None)
        for state, reason in [('running','paused_by_user'), ('paused','private-marker'), ('paused', None)]:
            self.assertEqual(self.poll(dict(sample(), state=state, pause_reason=reason)), {'error':'invalid_response'})

    def test_missing_reason_never_comes_from_unrelated_fields(self):
        value = dict(sample(), state='partial', budget_remaining={'requests': 0}, next_attempt_at=1900000000,
                     local_denied=9, notes='LOCAL_NETWORK_UNAVAILABLE', target_index=0)
        self.assertEqual(self.poll(value), dict(EXPECTED, state='partial'))

"""Private results via the Node execute entry point and real local API, with no worker."""
from dataclasses import replace
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.proxies.checks import engine as proxytool
from tests.web.api import test_n8n_checks136 as checks
from tests.web.api.test_apiv1_service import FakeKeys
from tests.support.workbench_support import add_candidate, store_profile


@unittest.skipUnless(checks.node.NODE, 'Node.js required')
class PrivateResults(unittest.TestCase):
    start = checks.Checks.start
    stub = checks.Checks.stub
    reply = staticmethod(checks.Checks.reply)
    run_checks = checks.Checks.run_checks

    def setUp(self):
        checks.Checks.setUp(self)
        self.enterContext(patch.object(proxytool, 'proxy_client', side_effect=AssertionError('unexpected check')))
        self.enterContext(patch.object(proxytool, 'resolve_collect_sources', side_effect=AssertionError('unexpected feed')))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.work = self.enterContext(proxytool.Workbench(self.home))
        self.conn = self.work.conn
        self.group = db.create_collection(self.conn, 'private-marker', collection_id='col-mine')
        store_profile(self.conn, 'fixture', dict(targets=[]))
        add_candidate(self.conn, 'http://192.0.2.100:80')
        self.rows = []
        now = int(time.time())
        for i, (passed, age, ttl) in enumerate([(False, 1, 900), (True, 20, -1), (True, 10, 600),
                                                (True, -1000, 1500), (True, 1, 700)], 1):
            address = f'http://192.0.2.{i}:8080'
            endpoint = add_candidate(self.conn, address, collection_id=self.group, origin='manual')
            self.rows.append(dict(proxy=address, endpoint_id=endpoint, collection_id=self.group, checked_at=now-age,
                                  valid_until=now+ttl, check_passed=passed, extra='private-marker'))
        self.conn.commit()
        self.identity = apiv1.Principal('key-marker', collections=(self.group,),
                                        permissions=frozenset({'collections.read', 'jobs.read', 'read.results',
                                                               'read.results.detail'}))
        self.keys = FakeKeys([self.identity])
        with patch.object(api, 'LegacyKeyStore', return_value=self.keys):
            self.server = self.start(api.make_api_server(self.home, host='127.0.0.1', port=0, execute_jobs=False))
        self.job = self.record()

    def record(self, *, saved=True, profile='fixture', finish=True):
        store = self.work.jobs()
        scope = jobs.Scope(self.group, profile, 1, filters={'no_sources': saved, 'reuse_fresh': False})
        queue = [jobs.QueueItem(r['endpoint_id']) for r in self.rows]
        job = store.submit('run', scope, queue).id
        if not finish:
            return job
        store.start(job)
        batch = []
        for row in self.rows:
            ep = row['endpoint_id']
            oid = proxytool.record_observation(self.conn, dict(row, job_id=job), job_id=job, endpoint_id=ep,
                                               access=proxytool.PUBLIC_ACCESS, profile=profile, profile_revision=1)
            batch.append((ep, 'done', oid, None))
        store.finish_scan_batch(job, batch)
        store.record_execution(job, dict(state='complete', checked=len(batch), pending=0))
        self.conn.commit()
        return job

    def read(self, **changes):
        settings = dict(operation='getList', allowResults=True, resultLimit=10, jobId=self.job)
        return self.run_checks(self.server.server_port, **(settings | changes))

    def test_only_fresh_new_successes_are_returned_with_no_credentials(self):
        expected = [{k: row[k] for k in ('proxy', 'checked_at', 'valid_until')} for row in self.rows[2::2]]
        self.assertEqual(self.read().get('result'), dict(count=2, items=expected))
        self.assertEqual(self.read(operation='takeOne')['result'], expected[0])
        self.assertEqual(self.read(resultLimit=1)['result'], dict(count=1, items=expected[:1]))
        self.assertEqual(len(self.work.jobs().jobs()), 1)
        self.assertFalse((self.home / 'exports' / 'current.json').exists())

    def test_opt_in_profile_and_job_type(self):
        for changes in (dict(allowResults=False), dict(allowResults='true'), dict(resultLimit=101),
                        dict(jobId='../api/results'), dict(resultLimit=0)):
            self.assertEqual(self.read(**changes)['asked'], [])
        self.assertEqual(self.read(jobId=self.record(saved=False))['error'], 'invalid_scope')
        self.assertEqual(self.read(jobId=self.record(profile='other'))['error'], 'invalid_scope')
        self.assertEqual(self.read(jobId=self.record(finish=False))['error'], 'run_not_succeeded')

    def test_revocation_removal_and_scope_changes_stop_delivery(self):
        self.assertIn('result', self.read())
        for right in self.identity.permissions:
            self.keys.principals[self.identity.key_id] = replace(
                self.identity, permissions=self.identity.permissions - {right})
            self.assertEqual(self.read()['error'], 'access_denied')
        self.keys.principals[self.identity.key_id] = replace(self.identity, revoked_at=1)
        self.assertEqual(self.read(operation='takeOne')['error'], 'access_denied')
        self.keys.principals[self.identity.key_id] = replace(self.identity, collections=('another',))
        self.assertIn('error', self.read())
        self.keys.principals[self.identity.key_id] = self.identity
        self.conn.execute('DELETE FROM membership WHERE collection_id=? AND endpoint_id=?',
                          (self.group, self.rows[2]['endpoint_id']))
        self.conn.commit()
        self.assertEqual(self.read()['error'], 'incomplete_results')

    def test_bad_tail_rejects_even_take_one_and_expiry_is_not_a_pass(self):
        service = self.server.workbench_service
        read = service._op_jobs_results

        def altered(call):
            name, events = read(call)
            rows = list(events)
            rows[-1]['data'].update(proxy='http://user:private-marker@fixture.invalid:80')
            return name, rows

        with patch.object(service, '_op_jobs_results', altered):
            self.assertEqual(self.read(operation='takeOne')['error'], 'invalid_response')
        self.conn.execute("UPDATE observations SET verdict=json_set(verdict, '$.valid_until', 1) WHERE job_id=?",
                          (self.job,))
        self.conn.commit()
        self.assertEqual(self.read()['result'], dict(count=0, items=[]))
        self.assertEqual(self.read(operation='takeOne')['error'], 'no_fresh_results')

    def test_revocation_during_stream_does_not_release_buffered_rows(self):
        service = self.server.workbench_service
        read = service._op_jobs_results

        def revoked(call):
            name, events = read(call)

            def rows():
                yield from events
                self.keys.principals[self.identity.key_id] = replace(self.identity, revoked_at=1)
            return name, rows()

        with patch.object(service, '_op_jobs_results', revoked):
            self.assertEqual(self.read(soft=True)['result'], {'error': 'access_denied'})

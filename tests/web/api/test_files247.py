"""Private staged input through the real request handlers and durable job worker."""
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import v1 as apiv1
from proxy_workbench.base.storage import db
from tests.proxies.checks import test_api_combined_run as fixture
from tests.web.api.test_apiv1_service import ADMIN, get


@unittest.skipUnless(os.name == 'posix', 'needs descriptor-relative no-follow opens')
class LocalFiles(unittest.TestCase):
    def setUp(self):
        self.case = fixture.CombinedRun()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.case.sources.side_effect = AssertionError('external feeds forbidden')
        self.addCleanup(self.case.sources.assert_not_called)
        self.imports = '/v1/collections/' + self.case.group + '/imports'
        self.body = dict(stage_for_run=True, allow_private_endpoints=True, content=fixture.A + '\n')
        self.count = 0

    def post(self, path, status, **body):
        self.count += 1
        response = self.case.post(path, str(self.count), **body)
        self.assertEqual(response.status_code, status, response.json())
        return response.json()

    def stage(self, *addresses):
        body = dict(self.body, content='\n'.join(addresses) + '\n')
        plan = self.post(self.imports + '/preview', 200, **body)
        receipt = self.post(self.imports, 202, **body, preview_digest=plan['preview_digest'])
        self.assertNotIn('192.0.2', json.dumps([receipt, plan]))
        self.assertEqual(receipt['state'], 'staged')
        return receipt['local_input_id']

    def run_body(self, *ids):
        return dict(collection_id=self.case.group, profile_id='fixture', profile_revision=1,
                    local_input_ids=list(ids), workers=1, max_seconds=10)

    def test_scoped_review_and_history(self):
        case = self.case
        first = self.stage(fixture.A, fixture.A)
        second = self.stage(fixture.B)
        self.assertEqual(list(fixture.p.collection_candidates(case.conn, case.group)), [])
        opts = self.run_body(first, second)
        opts['check_as_collected'] = True
        opts['collect_budget'] = dict(max_bytes=len(fixture.BODY[fixture.FIRST]), max_items=2)
        original = case.submit(**opts)
        case.restart_api()
        self.assertEqual(case.submit(**opts), original)
        result = case.execute('succeeded')
        self.assertCountEqual(case.checks, [fixture.A, fixture.B])
        self.assertEqual(result['collect']['inputs_done'], 2)
        self.assertEqual(result['collect']['bytes'], opts['collect_budget']['max_bytes'])
        self.assertEqual(result['collect']['requests'], 0)
        self.assertNotIn(first, json.dumps(result))
        self.assertNotIn('completed_inputs', json.dumps(result))
        self.assertFalse((case.home / 'last-profile.txt').exists())
        self.assertFalse((case.home / 'exports').exists())
        rows = case.conn.execute('SELECT origin FROM membership WHERE collection_id=?', (case.group,))
        self.assertEqual([row[0] for row in rows], ['import', 'import'])
        stage = get(case.api, '/v1/jobs/' + first, key=ADMIN.key_id).json()
        self.assertNotIn('input_sha256', json.dumps(stage))
        self.assertNotIn('input_owner', json.dumps(stage))

    def test_no_path_foreign_key_or_unreviewed_content(self):
        self.post(self.imports, 409, **self.body)
        plan = self.post(self.imports + '/preview', 200, **self.body)
        self.post(self.imports, 409, **dict(self.body, content=fixture.B), preview_digest=plan['preview_digest'])
        refused = self.post(self.imports + '/preview', 400,
                            **dict(self.body, content='http://user:hidden@192.0.2.1:8080'))
        self.assertNotIn('hidden', json.dumps(refused))
        first = self.stage(fixture.A)
        path = '/v1/checks/run'
        for ids in ([], [first, first], [None], [{'path': 'secret'}], ['../../secrets'], ['/tmp/input']):
            self.post(path, 400, **self.run_body(*ids))
        self.post(path, 404, **self.run_body(first), principal='peer')
        self.post(path, 404, **self.run_body(first), principal='other')
        self.post(path, 404, **dict(self.run_body(first), collection_id=db.PUBLIC_COLLECTION_ID))
        self.post(path, 400, **self.run_body(first), no_sources=True)
        self.post(path, 400, **self.run_body(first), prioritize_sources=True)
        self.post(path, 400, **self.run_body(first), private_find=True)
        self.case.keys.principals['submit'] = apiv1.Principal('submit', permissions=frozenset({'jobs.submit'}))
        self.post(path, 403, **self.run_body(first), principal='submit')
        self.assertEqual(len(self.case.store.jobs()), 1)

    def test_same_size_replacement_is_never_measured(self):
        case = self.case
        first = self.stage(fixture.A)
        case.submit(**self.run_body(first))
        path = case.home / 'run-inputs' / (first + '.txt')
        path.chmod(0o600)
        path.write_text(fixture.B + '\n')
        path.chmod(0o400)
        case.execute('failed')
        self.assertEqual(case.checks, [])
        self.assertEqual(list(fixture.p.collection_candidates(case.conn, case.group)), [])

    def test_interrupted_handoff_keeps_budget_and_completed_fingerprints(self):
        case = self.case
        first, second = self.stage(fixture.A), self.stage(fixture.B)
        case.submit(**self.run_body(first, second), collect_budget={'max_items': 2})
        case.conn.execute("""CREATE TRIGGER lose_seal BEFORE INSERT ON checkpoint
            WHEN NEW.name='collection' AND json_extract(NEW.state_json, '$.queue_ready')=1
            BEGIN SELECT RAISE(ROLLBACK, 'lost seal'); END""")
        paused = case.execute('paused')
        self.assertEqual(paused['collect']['inputs_done'], 2)
        case.conn.execute('DROP TRIGGER lose_seal')
        case.restart_api()
        self.post(case.path + '/resume', 200)
        result = case.execute('succeeded')
        self.assertEqual(result['collect']['bytes'], paused['collect']['bytes'])
        self.assertEqual(result['collect']['added'], 2)
        self.assertCountEqual(case.checks, [fixture.A, fixture.B])

    def test_large_chunk_starts_before_eof_and_stops_at_the_goal(self):
        case = self.case
        # Check what an independent connection sees when the first probe
        # reaches its transport while the staged file is still being parsed.
        rows = [f'http://192.0.2.1:{port}' for port in range(1024, 42024)]
        first = self.stage(*rows)
        observed = []

        def observe(proxy, config):
            observed.append(case.store.checkpoint(case.job_id, 'collection')['state'])
            return case.client(proxy, config)

        self.enterContext(patch.object(fixture.p, 'proxy_client', observe))
        case.submit(**self.run_body(first), check_as_collected=True, want=1,
                    cancel_on_goal=True, budget=dict(max_items=1))
        final = case.execute('succeeded')
        self.assertEqual(len(case.checks), 1)
        self.assertEqual(observed[0]['inputs_done'], 0)
        self.assertLess(observed[0]['added'], len(rows))
        self.assertEqual(final['collect']['inputs_done'], 0)
        self.assertLess(final['collect']['added'], len(rows))

    def test_profile_change_after_submission_refuses_dispatch(self):
        case = self.case
        first = self.stage(fixture.A)
        case.submit(**self.run_body(first))
        case.conn.execute("UPDATE profiles SET config=json_set(config,'$.timeout',1) WHERE id='fixture'")
        case.conn.commit()
        case.execute('failed')
        self.assertFalse(case.checks)

    def test_links_are_refused_even_when_the_bytes_match(self):
        case = self.case
        first = self.stage(fixture.A)
        path = case.home / 'run-inputs' / (first + '.txt')
        target = path.rename(case.home / 'other.txt')
        path.symlink_to(target)
        case.submit(**self.run_body(first))
        case.execute('failed')
        self.assertFalse(case.checks)
        path.unlink()
        os.link(target, path)
        case.submit('hard', **self.run_body(first))
        case.execute('failed')
        self.assertFalse(case.checks)

    def test_no_reread_charge_after_rollback_on_the_second_list(self):
        case = self.case
        first, second = self.stage(fixture.A), self.stage(fixture.B)
        case.submit(**self.run_body(first, second), check_as_collected=True)
        case.conn.execute("""CREATE TRIGGER lose_second BEFORE INSERT ON checkpoint
            WHEN NEW.name='collection' AND json_extract(NEW.state_json, '$.inputs_done')=2
            BEGIN SELECT RAISE(ROLLBACK, 'lost batch'); END""")
        paused = case.execute('paused')
        self.assertEqual(paused['collect']['inputs_done'], 1)
        case.conn.execute('DROP TRIGGER lose_second')
        case.restart_api()
        self.post(case.path + '/resume', 200)
        result = case.execute('succeeded')
        self.assertEqual(result['collect']['bytes'], paused['collect']['bytes'] + len(fixture.B) + 1)
        self.assertEqual(result['collect']['inputs_done'], 2)
        self.assertEqual(result['collect']['added'], 2)
        # A probe in the rolled-back transaction has no durable verdict.
        self.assertEqual(case.checks.count(fixture.A), 1 if paused['progress']['finished'] else 2)
        self.assertEqual(case.checks.count(fixture.B), 1)
        self.assertEqual(result['requests'], len(case.checks))
        self.assertEqual(result['progress']['finished'], 2)

    def test_denylist_change_invalidates_the_completed_input_proof(self):
        case = self.case
        first = self.stage(fixture.A)
        case.submit(**self.run_body(first))
        case.conn.execute("""CREATE TRIGGER lose_seal BEFORE INSERT ON checkpoint
            WHEN NEW.name='collection' AND json_extract(NEW.state_json, '$.queue_ready')=1
            BEGIN SELECT RAISE(ROLLBACK, 'lost seal'); END""")
        paused = case.execute('paused')
        case.conn.execute('DROP TRIGGER lose_seal')
        (case.home / 'denylist.txt').write_text(fixture.A + '\n')
        self.post(case.path + '/resume', 200)
        result = case.execute('succeeded')
        self.assertEqual(result['collect']['bytes'], 2 * paused['collect']['bytes'])
        self.assertEqual(result['collect']['blocked'], 1)
        self.assertFalse(case.checks)

    def test_only_loopback_and_an_identical_review_can_stage_a_chunk(self):
        case = self.case
        remote = case.api.handle(apiv1.Request(
            'POST', self.imports + '/preview', body=json.dumps(self.body).encode(),
            headers={'Host': '127.0.0.1', 'Content-Type': 'application/json',
                     'Authorization': 'Bearer ' + ADMIN.key_id}, client_host='192.0.2.5'))
        self.assertEqual(remote.status_code, 403)
        proof = self.post(self.imports + '/preview', 200, **self.body)['preview_digest']
        body = dict(self.body, preview_digest=proof)
        staged = case.post(self.imports, 'stage-identical', **body)
        self.assertEqual(staged.status_code, 202)
        case.restart_api()
        self.assertEqual(case.post(self.imports, 'stage-identical', **body).json(), staged.json())
        self.post(self.imports, 409, **body)
        self.assertEqual(len(case.store.jobs()), 1)

    def test_resume_rechecks_key_and_scope(self):
        case = self.case
        first = self.stage(fixture.A)
        case.submit(**self.run_body(first))
        self.post(case.path + '/pause', 200)
        self.post(case.path + '/resume', 404, principal='peer')
        self.assertEqual(case.store.job(case.job_id).state, 'paused')
        self.post(case.path + '/resume', 200)
        case.execute('succeeded')

    def test_byte_budget_only_admits_a_complete_prefix(self):
        case = self.case
        first = self.stage(fixture.A, fixture.B)
        limit = len(fixture.A) + 2
        case.submit(**self.run_body(first), collect_budget={'max_bytes': limit})
        final = case.execute('succeeded')
        self.assertEqual(case.checks, [fixture.A])
        self.assertEqual(final['collect']['bytes'], limit)
        self.assertEqual(final['collect']['inputs_done'], 0)
        self.assertEqual(final['collect']['stop_reason'], 'E_LIMIT_BUDGET')


@unittest.skipUnless(os.name == 'posix', 'needs descriptor-relative no-follow opens')
class LoopbackImport(unittest.TestCase):
    def test_from_http_upload_to_the_saved_verdict(self):
        from pathlib import Path
        import tempfile
        import threading
        from types import SimpleNamespace
        import httpx

        from proxy_workbench.web.api import server as api
        from proxy_workbench.proxies.jobs import runner as jobrunner
        from tests.support.offline_guard import offline_network
        from tests.web.api.test_apiv1_service import FakeKeys
        from tests.support.workbench_support import store_profile

        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with fixture.p.Workbench(data) as wb:
            group = db.create_collection(wb.conn, 'Local')
            config = fixture.p.validate_targets([dict(url='https://service.invalid/test', contains='ok')],
                                                SimpleNamespace(attempts=1, timeout=2, max_bytes=128))
            store_profile(wb.conn, 'fixture', config)
            wb.conn.commit()
        key = apiv1.Principal('fixture', collections=(group,),
                              permissions=frozenset({'import.read', 'import.commit', 'jobs.submit', 'jobs.read'}))
        service = api.WorkbenchService(data)
        self.addCleanup(service._progress_version.close)
        server = self.enterContext(apiv1.make_server(service=service, keys=FakeKeys([key]), port=0))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        client = self.enterContext(httpx.Client(base_url=f'http://127.0.0.1:{server.server_port}/v1/',
                                               headers={'Authorization': 'Bearer fixture'}, trust_env=False))

        def post(path, name, **body):
            reply = client.post(path, headers={'Idempotency-Key': name}, json=body)
            reply.raise_for_status()
            return reply.json()

        path = 'collections/' + group + '/imports'
        body = dict(content=fixture.A, allow_private_endpoints=True, stage_for_run=True)
        review = post(path + '/preview', 'preview', **body)
        uploaded = post(path, 'stage', **body, preview_digest=review['preview_digest'])
        run = post('checks/run', 'check', collection_id=group, profile_id='fixture', profile_revision=1,
                   local_input_ids=[uploaded['local_input_id']], check_as_collected=True)
        checked = []

        def probe(proxy, config):
            checked.append(proxy)
            return httpx.AsyncClient(transport=httpx.MockTransport(lambda req: httpx.Response(200, content=b'ok')),
                                     trust_env=False)

        with patch.object(fixture.p, 'proxy_client', probe), patch.object(fixture.p, 'resolve_collect_sources') as feeds:
            jobrunner.JobRunner(data).run_pending()
            feeds.assert_not_called()
        result = client.get('jobs/' + run['job_id'] + '?progress=true').json()
        self.assertEqual((checked, result['state'], result['passed']), ([fixture.A], 'succeeded', 1))

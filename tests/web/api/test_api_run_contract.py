"""Public contract for checking committed batches during a combined API run."""
import json
import unittest

from proxy_workbench.web.api import v1 as apiv1
from proxy_workbench.proxies.jobs import store as jobs
from tests.proxies.checks import test_api_combined_run as fixture
from tests.support.offline_guard import offline_network
from tests.web.api.test_apiv1_service import ADMIN, get
from tests.support.workbench_support import add_candidate


class RunContract(unittest.TestCase):
    def test_domain_errors_never_replay_untrusted_text_or_a_malformed_code(self):
        from proxy_workbench.web.api import v1 as apiv1
        failure = ValueError('https://user:do-not-echo@example.invalid/private')
        failure.code = 'E_STATE_PRIVATE_CHECK'
        refusal = apiv1._domain_refusal(failure)
        self.assertEqual(refusal.status,409)
        self.assertEqual(refusal.code,failure.code)
        self.assertNotIn('do-not-echo',str(refusal.body()))
        failure.code = 'E_STATE_PRIVATE_CHECK: do-not-echo'
        self.assertIsNone(apiv1._domain_refusal(failure))

    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.case = fixture.CombinedRun()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.options = dict(collection_id=self.case.group, profile_id='fixture', max_seconds=15,
                            collect_budget={'max_requests': 3}, budget={'max_requests': 8})

    def submit(self, key, **options):
        return self.case.post('/v1/checks/run', key, **(self.options | options))

    def test_default_and_false_preserve_legacy_scope_and_durable_replay(self):
        first = self.submit('same')
        self.assertEqual(first.status_code, 202, first.json())
        job = self.case.store.job(first.json()['job_id'])
        legacy = jobs.Scope(self.case.group, 'fixture', 1, 'fixture',
                            filters=dict(protocol='all', want=0, collect_budget={'max_requests': 3}),
                            budgets=dict(max_requests=8, max_seconds=15))
        self.assertEqual(job.input_digest, jobs._input_digest('run', legacy, []))
        self.assertEqual(job.scope, legacy)
        self.assertNotIn('check_as_collected', first.json())
        self.case.restart_api()
        replay = self.submit('same', check_as_collected=False)
        self.assertEqual(replay.status_code, 202, replay.json())
        self.assertEqual(replay.json(), first.json())
        self.case.restart_api()
        self.assertEqual(self.submit('same', check_as_collected=True).status_code, 409)
        self.assertEqual(len(self.case.store.jobs()), 1)

    def test_enabled_mode_is_pinned_before_checks_and_replays_under_one_id(self):
        response = self.submit('overlap', check_as_collected=True, prioritize_sources=True)
        self.assertEqual(response.status_code, 202, response.json())
        data = response.json()
        self.assertIs(data['check_as_collected'], True)
        self.assertEqual((data['items'], data['kind']), (0, 'run'))
        self.assertEqual(data['collect_budget'], self.options['collect_budget'])
        job = self.case.store.job(data['job_id'])
        self.assertIs(job.scope.filters['check_as_collected'], True)
        self.assertIs(job.scope.filters['prioritize_sources'], True)
        self.case.restart_api()
        replay = self.submit('overlap', check_as_collected=True, prioritize_sources=True)
        self.assertEqual(replay.json(), data)
        self.assertEqual(len(self.case.store.jobs()), 1)
        self.assertEqual((self.case.reads, self.case.checks), ([], []))

    def test_sequential_run_timings_include_collection_once_and_preserve_legacy_check_time(self):
        case = self.case
        job_id = self.submit('timing').json()['job_id']
        case.store.start(job_id)
        case.store.save_checkpoint(job_id, 'collection', dict(seconds=1.5,queue_ready=True), emit=False)
        case.store.save_checkpoint(job_id, 'execution', dict(
            time_to_first_pass_s=0, time_to_n_s=.5, seconds=.5, queue_seq=case.store.last_seq(job_id)), emit=False)
        view = get(case.api, '/v1/jobs/'+job_id, key=ADMIN.key_id,query='progress=true').json()
        self.assertEqual((view['time_to_first_pass_s'],view['time_to_n_s']), (0,.5))
        self.assertEqual((view['run_time_to_first_pass_s'],view['run_time_to_n_s']), (1.5,2))

    def test_live_progress_keeps_costs_separate_and_reports_the_shared_deadline_once(self):
        case = self.case
        add_candidate(case.conn, fixture.A, collection_id=case.group)
        case.conn.commit()
        job_id = self.submit('live', check_as_collected=True).json()['job_id']
        path = '/v1/jobs/' + job_id
        queued = get(case.api, path, key=ADMIN.key_id).json()
        self.assertIs(queued['check_as_collected'], True)
        self.assertEqual((queued['phase'], queued['collect']), ('collect', {}))
        self.assertEqual(get(case.api, path, key='other', query='progress=true').status_code, 404)
        case.store.start(job_id)
        costs = dict(requests=2, bytes=42, added=1, sources_done=1, sources_total=2, seconds=5,
                     budget_remaining=dict(requests=1, seconds=10), completed_feeds=['private-digest'])
        case.store.save_checkpoint(job_id, 'collection', costs, emit=False)
        for sealed in (False, True):
            if sealed:
                add_candidate(case.conn, fixture.B, collection_id=case.group)
                case.conn.commit()
            queue = fixture.p.collection_queue(case.conn, case.group)
            case.store.append_run_batch(job_id, queue, seal=sealed)
            if not sealed:
                case.store.finish_scan_batch(job_id, [(queue[0].item_id, 'done', 'sample', None)])
            case.store.save_checkpoint(job_id, 'execution', dict(
                requests=4, bytes=28, checked=1, passed=1, seconds=5, queue_seq=case.store.last_seq(job_id),
                time_to_first_pass_s=2.5, time_to_n_s=4.5,
                budget_remaining=dict(requests=4, seconds=10)), emit=False)
            live = get(case.api, path, key=ADMIN.key_id, query='progress=true').json()
            self.assertIs(live['check_as_collected'], True)
            self.assertEqual(live['phase'], 'check' if sealed else 'collect')
            self.assertEqual((live['progress']['total'], live['progress']['finished']), (2 if sealed else 1, 1))
            self.assertEqual((live['collect']['requests'], live['collect']['bytes']), (2, 42))
            self.assertEqual((live['requests'], live['bytes'], live['checked']), (4, 28, 1))
            self.assertEqual(live['collect']['budget_remaining'], {'requests': 1})
            self.assertEqual(live['budget_remaining'], {'requests': 4, 'seconds': 10})
            self.assertEqual((live['run_time_to_first_pass_s'],live['run_time_to_n_s']), (2.5,4.5))
            self.assertNotIn('private-digest', json.dumps(live))
        case.store.finish(job_id)
        retry = case.post(path + '/retry', 'retry')
        self.assertEqual(retry.status_code, 202, retry.json())
        self.assertEqual(retry.json()['kind'], 'recheck')
        details = get(case.api, '/v1/jobs/' + retry.json()['job_id'], key=ADMIN.key_id, query='progress=true').json()
        self.assertNotIn('check_as_collected', details)
        self.assertNotIn('collect', details)

    def test_invalid_values_and_all_other_check_routes_reject_the_field(self):
        for i, value in enumerate((None, 0, 1, 'true', 'false', 'yes', [], {})):
            with self.subTest(value=value):
                reply = self.submit('invalid-' + str(i), check_as_collected=value)
                self.assertEqual(reply.status_code, 400, reply.json())
                self.assertEqual(reply.json()['error']['code'], 'E_VALIDATION_FIELD')
        for action in ('collect', 'check', 'recheck', 'quick-test'):
            with self.subTest(action=action):
                reply = self.case.post('/v1/checks/' + action, action, collection_id=self.case.group,
                                       check_as_collected=True)
                self.assertEqual(reply.status_code, 400, reply.json())
                self.assertEqual(reply.json()['error']['code'], 'E_VALIDATION_UNKNOWN_FIELD')
        self.assertEqual(self.case.store.jobs(), [])

    def test_openapi_only_advertises_the_option_on_run(self):
        paths = apiv1.openapi_document()['paths']
        options = {}
        for path, methods in paths.items():
            body = methods.get('post', {}).get('requestBody', {}).get('content', {}).get('application/json', {})
            fields = body.get('schema', {}).get('properties', {})
            if 'check_as_collected' in fields:
                options[path] = fields['check_as_collected']['type']
        self.assertEqual(options, {'/v1/checks/run': 'boolean'})

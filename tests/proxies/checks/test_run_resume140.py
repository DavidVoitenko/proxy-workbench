"""Final seal failure and a spent check allowance on one incremental API run."""
from unittest.mock import patch
import unittest

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.checks import test_api_run_overlap as fixture
from tests.support.workbench_support import add_candidate


class LastCheckResume(unittest.TestCase):
    def interrupted(self, *, check_budget=None, collect_limit=2):
        case = fixture.ApiRunOverlapTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.submit(budget=check_budget or {'max_requests': 2}, collect_budget={'max_requests': collect_limit})
        case.conn.execute("""CREATE TRIGGER lose_seal BEFORE INSERT ON checkpoint
            WHEN NEW.name='collection' AND json_extract(NEW.state_json, '$.queue_ready')=1
            BEGIN SELECT RAISE(ROLLBACK, 'lost final seal'); END""")
        paused = case.execute('paused')
        self.assertEqual((paused['checked'], paused['pending'], paused['requests']), (2, 0, 2))
        self.assertEqual(paused['collect']['sources_done'], 2)
        self.assertFalse(case.store.checkpoint(case.job, 'collection')['state'].get('queue_ready'))
        case.conn.execute('DROP TRIGGER lose_seal')
        case.api = apiv1.ApiV1(api.WorkbenchService(case.home), fixture.FakeKeys([fixture.ADMIN]))
        case.addCleanup(case.api.service._progress_version.close)
        return case, paused

    def resume(self, case, expected):
        before = [item.observation_id for item in case.store.items(case.job) if item.observation_id]
        case.post(case.path + '/resume')
        with patch.object(proxytool, '_source_stream', side_effect=AssertionError('unexpected feed')) as source, \
                patch.object(proxytool, 'proxy_client', side_effect=AssertionError('unexpected check')) as check:
            detail = case.execute(expected)
            source.assert_not_called()
            check.assert_not_called()
        self.assertEqual([item.observation_id for item in case.store.items(case.job) if item.observation_id], before)
        self.assertEqual(detail['phase'], 'check')
        self.assertCountEqual(case.reads, [fixture.FAST, fixture.SLOW])
        self.assertCountEqual(case.checks, [fixture.A, fixture.B])
        return detail

    def test_exact_limit_can_publish_after_an_interrupted_final_seal(self):
        for unit, cap in (('requests', 2), ('bytes', 4)):
            with self.subTest(unit=unit):
                case, paused = self.interrupted(check_budget={'max_' + unit: cap})
                done = self.resume(case, 'succeeded')
                self.assertEqual((done['pending'], done['checked'], done['passed']), (0, 2, 2))
                self.assertEqual(done['budget_remaining'][unit], 0)
                for key in ('requests', 'bytes'):
                    self.assertEqual(done[key], paused[key])
                    self.assertEqual(done['collect'][key], paused['collect'][key])
                self.assertEqual(done['collect']['budget_remaining']['requests'], 0)
                self.assertTrue((case.home / 'exports' / 'current.json').is_file())
                case.assert_checked(done, fixture.A, fixture.B)

    def test_unspent_collection_balance_does_not_trigger_a_fetch(self):
        case, _ = self.interrupted(collect_limit=5)
        done = self.resume(case, 'succeeded')
        self.assertEqual(done['collect']['budget_remaining']['requests'], 3)
        self.assertEqual(done['budget_remaining']['requests'], 0)

    def test_changed_plan_remains_partial_without_new_network_work(self):
        case, _ = self.interrupted()
        with patch.object(proxytool, 'resolve_collect_sources',
                          return_value=[fixture.FAST, fixture.SLOW, 'https://list.invalid/new']):
            done = self.resume(case, 'partial')
        self.assertEqual(done['stop_reason'], 'E_LIMIT_BUDGET')
        self.assertFalse((case.home / 'exports' / 'current.json').exists())

    def test_late_member_remains_pending_when_no_probe_is_left(self):
        case, _ = self.interrupted()
        add_candidate(case.conn, fixture.C, collection_id=case.group)
        case.conn.commit()
        done = self.resume(case, 'partial')
        self.assertEqual((done['stop_reason'], done['pending'], done['requests']), ('E_LIMIT_BUDGET', 1, 2))
        self.assertFalse((case.home / 'exports' / 'current.json').exists())

    def test_missing_observation_cannot_turn_into_success(self):
        case, _ = self.interrupted()
        case.conn.execute('UPDATE job_item SET observation_id=NULL WHERE job_id=?', (case.job,))
        case.conn.commit()
        done = self.resume(case, 'partial')
        self.assertEqual(done['stop_reason'], 'E_LIMIT_BUDGET')
        self.assertFalse((case.home / 'exports' / 'current.json').exists())

"""A pause or failed response cleanup cannot turn Retry-After into a proxy verdict."""
from contextlib import contextmanager
import asyncio
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.checks import test_run_stream_resilience as streams, test_gateway_outage_jobs as jobs
from tests.web.api.test_apiv1_service import ADMIN, get
from tests.support.workbench_support import add_candidates


class CloseError(httpx.AsyncByteStream):
    async def __aiter__(self):
        yield b''

    async def aclose(self):
        raise httpx.ReadError('fixture cleanup failed')


@contextmanager
def fixture(case):
    try:
        case.setUp()
        yield case
    finally:
        if not case.doCleanups():
            raise AssertionError('cleanup failed')


class ResumeServiceDelay(unittest.TestCase):
    def begin(self, case, status, operation):
        case.addresses = [f'http://192.0.2.{i}:8080' for i in (1, 2, 3)]
        add_candidates(case.conn, case.addresses, collection_id=case.group)
        case.conn.commit()
        case.gates = []
        def client(proxy, config):
            prepared = case.client(proxy, config)
            if proxy == case.addresses[1]:
                async def wait_for_commit(request):
                    # The callback uses an in-process synchronous control call.
                    # Let the worker commit the first row and release SQLite
                    # before pausing this request from the same event loop.
                    async with asyncio.timeout(3):
                        while not case.store.progress(case.job).finished:
                            await asyncio.sleep(.01)
                prepared.event_hooks['request'].append(wait_for_commit)
            return prepared
        case.enterContext(patch.object(proxytool, 'proxy_client', client))
        case.statuses = [200, status, 200]
        case.pause_on = 1
        case.retry_after = True
        case.job = case.post('/v1/checks/' + operation, collection_id=case.group,
                             profile_id='fixture', workers=1, max_seconds=15,
                             budget={'max_requests': 5})['job_id']
        case.path = '/v1/jobs/' + case.job
        first, = jobrunner.JobRunner(case.home).run_pending()
        self.assertEqual((first['state'], case.calls), ('paused', [0,1]))
        saved = case.store.checkpoint(case.job, 'execution')['state']
        self.assertGreater(saved['next_attempt_at'],time.time())
        self.assertEqual(saved['target_status'],status)
        return saved

    def test_check_and_recheck_retain_cost_and_pending_items_when_resumed_too_soon(self):
        for status in (429, 502, 503, 504):
            for operation in ('check','recheck'):
                with self.subTest(status=status, operation=operation), fixture(streams.StreamResilience()) as case:
                    saved = self.begin(case, status, operation)
                    case.resume()
                    second, = jobrunner.JobRunner(case.home).run_pending()
                    self.assertEqual(case.calls, [0,1])
                    self.assertEqual(second['state'],'partial')
                    after = case.store.checkpoint(case.job, 'execution')['state']
                    detail = get(case.api, case.path, key=ADMIN.key_id,query='progress=true').json()
                    for view in (after,second['result'],detail):
                        self.assertEqual((view['target_status'],view['next_attempt_at']),
                                         (status,saved['next_attempt_at']))
                        self.assertEqual(view['stop_reason'],'RATE_LIMITED' if status==429 else 'TARGET_UNAVAILABLE')
                        self.assertEqual((view['checked'],view['pending'],view['passed']), (1,2,1))
                        self.assertEqual((view['requests'],view['bytes']), (saved['requests'],saved['bytes']))
                        self.assertEqual(view['budget_remaining']['requests'],3)
                    self.assertEqual(detail['progress']['finished'],1)

    def test_expired_cooldown_does_not_prevent_a_real_resume(self):
        with fixture(streams.StreamResilience()) as case:
            saved = self.begin(case,504,'check')
            case.resume()
            case.statuses = [200]*3
            with patch.object(proxytool,'time',wraps=time) as clock:
                clock.time.return_value = saved['next_attempt_at'] + 1
                second, = jobrunner.JobRunner(case.home).run_pending()
            self.assertEqual((second['state'], case.calls), ('succeeded',[0,1,1,2]))
            self.assertEqual(second['result']['requests'],4)

    def test_stream_close_cannot_replace_the_actual_service_pause(self):
        for status in (429,502,503,504):
            with self.subTest(status=status):
                case = jobs.GatewayOutageJobs()
                def client(proxy, config):
                    def answer(request):
                        case.calls.append(proxy)
                        return httpx.Response(status,stream=CloseError(),headers={'Retry-After':'120'})
                    return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)
                case.client = client
                with fixture(case):
                    case.prepare(status)
                    detail, saved, report = case.execute()
                    self.assertEqual(len(case.calls),1)
                    self.assertEqual(detail['state'],'partial')
                    self.assertEqual(len(case.measurements()[1]),0)
                    for view in (detail,saved,report):
                        self.assertEqual(view['target_status'],status)
                        self.assertEqual((view['checked'], view['pending'],view['requests']),(0,6,1))

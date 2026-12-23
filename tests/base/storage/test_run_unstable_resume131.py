"""Compare continuous and twice-resumed streaming runs through the job API."""
import asyncio
from contextlib import asynccontextmanager
import unittest

import httpx

from proxy_workbench.base.storage import db
from tests.proxies.checks import test_run_stream_recovery as fixture


SCHEMES = ('http', 'socks5', 'https', 'socks4', 'socks5h', 'http')
ADDRESSES = [f'{scheme}://192.0.2.{i+1}:8080' for i, scheme in enumerate(SCHEMES)]
FEEDS = [f'https://list.invalid/private-{i}' for i in range(len(ADDRESSES))]


class UnstableRun(unittest.TestCase):
    def exercise(self, pauses):
        case = fixture.RunStreamRecovery()
        delivered, starts = [], []
        dropped = False
        received = 0

        @asynccontextmanager
        async def feed(client, url, *args, **kwargs):
            nonlocal dropped, received
            index = FEEDS.index(url)
            case.reads.append(index)
            await case.gates[index].wait()
            request = httpx.Request('GET', url)
            body = (ADDRESSES[0] + '\n' + ADDRESSES[index] + '\n').encode()
            if index == 2 and not dropped:
                dropped = True

                async def interrupted():
                    nonlocal received
                    received += len(body) - 4
                    yield body[:-4]
                    raise httpx.ReadError('synthetic outage', request=request)

                yield httpx.Response(200, request=request, content=interrupted())
                return
            received += len(body)
            yield httpx.Response(200, request=request, content=body)
            delivered.append(index)

        def client(proxy, config):
            async def answer(request):
                index = ADDRESSES.index(proxy)
                case.calls.append(index)
                starts.append(len(delivered))
                if index == case.stall_on:
                    case.post(case.path + '/pause')
                    await asyncio.Future()
                # List i+1 cannot finish until the real checker reaches i.
                if index + 1 < len(FEEDS):
                    case.gates[index + 1].set()
                return httpx.Response(200, content=b'ok')
            return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

        case.feed, case.client = feed, client
        try:
            case.setUp()  # Offline guard, temporary database and mock transports.
            case.urls = FEEDS
            case.submit(want=6, budget={'max_requests': 10},
                        collect_budget={'max_requests': 16, 'max_bytes': 2048})
            observations = {}
            for segment, stop in enumerate((*pauses, None)):
                case.gates = [asyncio.Event() for _ in FEEDS]
                if segment:
                    case.restart()
                    case.post(case.path + '/resume')
                else:
                    case.gates[0].set()
                case.stall_on = stop
                before = len(case.reads)
                committed = set(delivered)
                detail = case.execute('paused' if stop is not None else 'succeeded')
                self.assertFalse(committed.intersection(case.reads[before:]))
                self.assertEqual(detail['collect']['bytes'], received)
                self.assertEqual(detail['collect']['budget_remaining']['bytes'], 2048 - received)
                self.assertEqual(detail['collect']['budget_remaining']['requests'], 16 - len(case.reads))
                self.assertEqual(detail['budget_remaining']['requests'], 10 - len(case.calls))
                rows = list(case.conn.execute('SELECT endpoint_id, id FROM observations WHERE job_id=?', (case.job,)))
                self.assertEqual(len(rows), len(dict(rows)))
                self.assertEqual(len(rows), detail['checked'])
                self.assertTrue(observations.items() <= dict(rows).items())
                observations = dict(rows)
                if stop is not None:
                    self.assertEqual((detail['checked'], detail['pending']), (stop, 1))
            self.assertTrue(dropped)
            self.assertEqual(delivered, list(range(6)))
            self.assertEqual(starts[0], 1)
            self.assertCountEqual(case.calls, [*range(6), *pauses])
            self.assertEqual(set(observations), {db.endpoint_id(address) for address in ADDRESSES})
            self.assertEqual((detail['goal_met'], detail['found'], detail['pending']), (True, 6, 0))
            return detail
        finally:
            self.assertTrue(case.doCleanups())

    def test_interrupted_and_uninterrupted_jobs_reach_the_same_goal(self):
        continuous = self.exercise(())
        resumed = self.exercise((1, 3))
        for key in ('checked', 'passed', 'found', 'bytes'):
            self.assertEqual(resumed[key], continuous[key])
        self.assertEqual((continuous['requests'], continuous['collect']['requests']), (6, 7))
        self.assertEqual((resumed['sources_reused'], resumed['collect']['added']), (4, 6))
        self.assertEqual(resumed['collect']['bytes'], continuous['collect']['bytes'])
        self.assertEqual(resumed['requests'], continuous['requests'] + 2)
        # Each pause interrupts all remaining reads, before they deliver data.
        self.assertEqual(resumed['collect']['requests'], continuous['collect']['requests'] + 4 + 2)

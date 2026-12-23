"""Private manual remainders with a simulated resolver and transport."""
import asyncio
import errno
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

import httpcore
from httpcore._backends.auto import AutoBackend
import httpx

from proxy_workbench.proxies.own import desk as personal, check as personal_check
from proxy_workbench.base import secrets
from tests.support.offline_guard import offline_network


TARGET = 'https://service.invalid/check'


class PersonalOutage(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.open_desk()
        self.resolver = self.enterContext(patch.object(personal_check, 'resolve_address', return_value='192.0.2.1'))

    def open_desk(self):
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=secrets.MemoryVault)
        self.addCleanup(self.desk.close)

    def add(self, hosts='abcdef', storage='session'):
        text = '\n'.join(f'http://{host}.invalid:{8100+i}' for i, host in enumerate(hosts))
        ticket = self.desk.handle('preview', dict(text=text))['ticket']
        rows = self.desk.handle('import', dict(ticket=ticket, storage=storage))['items']
        self.ids = [row['id'] for row in rows]
        self.assertEqual(len(self.ids), len(hosts))

    def check(self, results, *, token=None, keep=False, workers=1, **fields):
        self.calls = []

        def client(endpoint, address, auth, settings):
            async def handle(request):
                self.calls.append(endpoint.port - 8100)
                result = results[endpoint.port - 8100]
                if isinstance(result, Exception):
                    raise result
                if callable(result):
                    return await result()
                return httpx.Response(result)
            return httpx.AsyncClient(transport=httpx.MockTransport(handle), trust_env=False)

        body = dict(target=TARGET, **fields)
        if token:
            body.update(token=token, confirm=True)
        else:
            body.update(ids=self.ids, keep_remaining=keep)
        with patch.object(personal_check, 'private_client', side_effect=client):
            self.desk.handle('check-resume' if token else 'check', body,
                             launch_limits=dict(workers=workers, rate=10))
            self.desk.worker.join(5)
        view = self.desk.handle('list', {})
        self.assertFalse(view['running'])
        return view

    def test_interruption_preserves_all_suspects_and_only_resumes_uncommitted_rows(self):
        self.add()
        before = self.check([200] * 6)
        stopped = self.check([200, 407, *[httpx.ConnectTimeout('fixture') for _ in range(4)]])
        self.assertEqual(self.calls, [0, 1, 2, 3, 4])
        self.assertEqual(stopped['progress']['error'], 'network_uncertain')
        self.assertEqual(stopped['progress']['checked'], 2)
        self.assertEqual(stopped['remaining']['pending'], 4)
        self.assertEqual(stopped['items'][1]['status'], 'auth_required')
        self.assertEqual(stopped['items'][2:], before['items'][2:])
        token = stopped['remaining']['token']
        with self.assertRaisesRegex(personal.PersonalError, 'check_profile_changed'):
            self.check([], token=token, expected_status=201)
        self.assertFalse(self.calls)
        finished = self.check([200] * 6, token=token)
        self.assertEqual(self.calls, [2, 3, 4, 5])
        self.assertIsNone(finished['remaining'])
        self.assertEqual(finished['items'][:2], stopped['items'][:2])

    def test_recent_pass_and_durable_remainder_survive_another_failed_resume(self):
        self.add(storage='system')
        before = self.check([200] * 6)
        self.resolver.side_effect = socket.gaierror(socket.EAI_AGAIN, 'temporary')
        stopped = self.check([], keep=True)
        self.assertFalse(self.calls)
        self.assertEqual(stopped['progress']['error'], 'network_uncertain')
        self.assertEqual(stopped['items'], before['items'])
        plan, = stopped['saved_checks']
        self.assertEqual(plan['pending'], 6)
        self.resolver.side_effect = None
        stopped = self.check([200] + [httpx.ReadTimeout('fixture') for _ in range(5)], token=plan['token'])
        self.assertEqual(self.calls, [0, 1, 2, 3])
        self.desk.close()
        self.open_desk()
        plan, = self.desk.handle('list', {})['saved_checks']
        self.assertEqual(plan['pending'], 5)
        self.assertIsNone(self.desk.worker)
        finished = self.check([200] * 6, token=plan['token'])
        self.assertEqual(self.calls, [1, 2, 3, 4, 5])
        self.assertEqual(finished['items'][0], stopped['items'][0])
        self.assertEqual(finished['saved_checks'], [])

    def test_same_host_and_real_http_answers_break_or_limit_the_streak(self):
        self.add('abbbcde')
        result = self.check([200, httpx.ConnectTimeout('fixture'), httpx.ConnectTimeout('fixture'), httpx.ConnectTimeout('fixture'),
                             502, httpx.ConnectTimeout('fixture'), httpx.ConnectTimeout('fixture')])
        self.assertEqual(result['progress']['checked'], 7)
        self.assertEqual(result['items'][4]['history']['sites'][0]['status'], 'service_error')
        self.assertIsNone(result['remaining'])

    def test_only_real_tcp_refusals_count_and_dial_timeouts_stay_pending(self):
        self.add()
        self.check([200] * 6)

        async def dial(**kwargs):
            if kwargs['port'] < 8103:
                raise httpcore.ConnectError() from ConnectionRefusedError(errno.ECONNREFUSED, 'fixture')
            raise httpcore.ConnectTimeout()

        with patch.object(AutoBackend, 'connect_tcp', side_effect=dial):
            self.desk.handle('check', dict(ids=self.ids, target=TARGET), launch_limits=dict(workers=1, rate=10))
            self.desk.worker.join(5)
        result = self.desk.handle('list', {})
        self.assertEqual(result['progress']['error'], 'network_uncertain')
        self.assertEqual(result['remaining']['pending'], 3)
        self.assertEqual([r['history']['failure_streak'] for r in result['items']], [1, 1, 1, 0, 0, 0])

    def test_inflight_success_is_kept_and_waiting_clients_do_not_dispatch(self):
        self.add('abcdefgh')
        signal = asyncio.Event()

        async def success():
            await asyncio.wait_for(signal.wait(), 2)
            return httpx.Response(200)

        async def last():
            signal.set()
            raise httpx.ReadTimeout('fixture')

        result = self.check([200, success, httpx.ReadTimeout('fixture'), httpx.ReadTimeout('fixture'), last, 200, 200, 200],
                            workers=4)
        self.assertEqual(self.calls, [0, 1, 2, 3, 4])
        self.assertEqual(result['progress']['error'], 'network_uncertain')
        self.assertEqual(result['progress']['checked'], 2)
        self.assertEqual(result['remaining']['pending'], 6)

    def test_no_prior_success_or_permanent_dns_failure_does_not_infer_outage(self):
        self.add()
        cold = self.check([httpx.ConnectTimeout('fixture') for _ in self.ids])
        self.assertEqual(cold['progress']['checked'], len(self.ids))
        self.check([200] * len(self.ids))
        self.resolver.side_effect = socket.gaierror(socket.EAI_NONAME, 'unknown hostname')
        result = self.check([])
        self.assertFalse(self.calls)
        self.assertEqual(result['progress']['checked'], len(self.ids))
        self.assertIsNone(result['remaining'])

    def test_reference_pause_distinguishes_proxy_refusal_and_target_status(self):
        self.add('a')
        reference = dict(sha256='a' * 64, bytes=42)
        result = self.check([httpx.ProxyError('503 refused')], reference=reference)
        self.assertEqual(result['progress']['proxy_pause'], 503)
        self.assertEqual(result['remaining']['pending'], 1)
        result = self.check([503], reference=reference, token=result['remaining']['token'])
        self.assertNotIn('proxy_pause', result['progress'])
        self.assertEqual(result['progress']['error'], 'target_unavailable')
        self.assertEqual(result['remaining']['pending'], 1)

    def test_device_failure_discards_held_timeouts_and_service_delay_still_blocks(self):
        self.add()
        failure = httpx.ConnectError('fixture')
        failure.__cause__ = OSError(errno.ENETDOWN, 'offline')
        result = self.check([200, httpx.ConnectTimeout('fixture'), failure, 200, 200, 200])
        self.assertEqual(result['progress']['error'], 'network_down')
        self.assertEqual(result['remaining']['pending'], 5)

        async def pause():
            return httpx.Response(429, headers={'Retry-After': '60'})

        paused = self.check([200, pause], token=result['remaining']['token'])
        self.assertEqual(self.calls, [1])
        self.assertEqual(paused['progress']['error'], 'target_unavailable')
        self.assertEqual(paused['remaining']['pending'], 5)
        with self.assertRaisesRegex(personal.PersonalError, 'check_cooldown'):
            self.check([], token=paused['remaining']['token'])
        self.assertFalse(self.calls)

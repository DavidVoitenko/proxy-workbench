"""Only overlapping private lookups may share work. No DNS or HTTP leaves the test."""
import asyncio
from pathlib import Path
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import desk as personal, check as personal_check
from tests.support.offline_guard import offline_network


HOST = 'proxy.invalid'
TARGET = 'https://service.invalid/check'


class PersonalDNS(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desk = personal.PersonalDesk(home, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)
        self.calls, self.clients = [], []
        self.answers = ('11.0.0.1',)

        async def lookup(host, port, **kwargs):
            self.calls.append((host, port))
            await asyncio.sleep(0)
            if isinstance(self.answers, Exception):
                raise self.answers
            return [(socket.AF_INET, socket.SOCK_STREAM, 0, '', (ip, port)) for ip in self.answers]

        def client(endpoint, address, auth, settings):
            self.clients.append((endpoint.port, address, auth[0]))
            status = 407 if auth[0] == 'user0' else 200
            return httpx.AsyncClient(transport=httpx.MockTransport(lambda req: httpx.Response(status)),
                                     trust_env=False)

        self.enterContext(patch.object(personal_check, '_manual_lookup', side_effect=lookup))
        self.enterContext(patch.object(personal_check, 'private_client', side_effect=client))

    def add(self, ports):
        text = '\n'.join(f'{HOST}:{port}:user{i}:fixture' for i, port in enumerate(ports))
        ticket = self.desk.handle('preview', dict(text=text))['ticket']
        rows = self.desk.handle('import', dict(ticket=ticket, storage='session'))['items']
        self.ids = [row['id'] for row in rows]
        self.assertEqual(len(self.ids), len(ports))

    def check(self):
        self.desk.handle('check', dict(ids=self.ids, target=TARGET))
        self.desk.worker.join(5)
        self.assertFalse(self.desk.running)
        view = self.desk.handle('list', {})
        self.assertEqual(view['progress']['checked'], len(self.ids))
        return [row['status'] for row in view['items']]

    def test_eight_logins_share_one_pending_lookup_but_not_credentials_or_results(self):
        self.add([8123] * 8)
        self.assertCountEqual(self.check(), ['auth_failed'] + ['passed'] * 7)
        self.assertCountEqual(self.clients, [(8123, '11.0.0.1', f'user{i}') for i in range(8)])
        self.assertEqual(self.calls, [(HOST, 8123)])

    def test_mixed_answers_and_dns_failure_do_not_survive_the_operation(self):
        self.add([8123, 8123, 8124, 8124])
        for answers, expected in ((('11.0.0.1', '127.0.0.1'), 'blocked'), (socket.gaierror(), 'dns_error')):
            self.calls.clear()
            self.answers = answers
            self.assertEqual(self.check(), [expected] * 4)
            self.assertCountEqual(self.calls, [(HOST, 8123), (HOST, 8124)])
            self.assertEqual(self.clients, [])
        self.answers = ('11.0.0.2',)
        self.assertCountEqual(self.check(), ['auth_failed'] + ['passed'] * 3)
        self.assertEqual([address for _, address, _ in self.clients], ['11.0.0.2'] * 4)

    def test_completed_lookup_is_never_reused_by_later_workers_in_same_run(self):
        self.add([8123] * 3)
        answers = iter([('11.0.0.1',), ('11.0.0.1', '127.0.0.1'), ('11.0.0.2',)])

        async def changing(host, port, **kwargs):
            return [(socket.AF_INET, socket.SOCK_STREAM, 0, '', (ip, port)) for ip in next(answers)]

        with patch.object(personal, 'CHECK_WORKERS', 1), \
                patch.object(personal_check, '_manual_lookup', side_effect=changing):
            self.assertCountEqual(self.check(), ['auth_failed', 'blocked', 'passed'])
        self.assertEqual([address for _, address, _ in self.clients], ['11.0.0.1', '11.0.0.2'])

    def test_stop_cancels_last_waiter_and_next_run_resolves_again(self):
        self.add([8123, 8123])
        started = threading.Event()
        cancelled = threading.Event()

        async def hold(host, port, **kwargs):
            started.set()
            try:
                await asyncio.Event().wait()
            finally:
                cancelled.set()

        with patch.object(personal_check, '_manual_lookup', side_effect=hold) as lookup:
            self.desk.handle('check', dict(ids=self.ids, target=TARGET))
            self.assertTrue(started.wait(2))
            self.desk.handle('stop', {})
            self.desk.worker.join(5)
            self.assertTrue(cancelled.is_set())
            lookup.assert_awaited_once()
            self.assertFalse(self.clients)
        self.assertCountEqual(self.check(), ['auth_failed', 'passed'])
        self.assertEqual(self.calls, [(HOST, 8123)])

    def test_one_cancelled_waiter_does_not_cancel_its_neighbour(self):
        async def scenario():
            endpoint = personal.parse_entry(f'http://{HOST}:8123').endpoint
            items = [dict(proxy=endpoint.canonical)] * 2
            run = personal._PrivateCheckRun(10, personal_check.check_config(TARGET), threading.Event(), items)
            started, release = asyncio.Event(), asyncio.Event()

            async def hold(host, port, **kwargs):
                started.set()
                await release.wait()
                return [(socket.AF_INET, socket.SOCK_STREAM, 0, '', ('11.0.0.1', port))]

            with patch.object(asyncio.get_running_loop(), 'getaddrinfo', side_effect=hold) as lookup:
                first, second = [asyncio.create_task(personal_check._check_address(endpoint, run)) for _ in items]
                await asyncio.wait_for(started.wait(), 2)
                first.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await first
                release.set()
                self.assertEqual(await asyncio.wait_for(second, 2), '11.0.0.1')
                lookup.assert_awaited_once()

        asyncio.run(scenario())

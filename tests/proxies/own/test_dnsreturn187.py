"""A stuck system resolver must not own a manual check, even during shutdown."""
import asyncio
import errno
import gc
import socket
import tempfile
import threading
import unittest
import weakref
from pathlib import Path
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import desk as personal, check as personal_check
from proxy_workbench.base import secrets
from tests.support.offline_guard import offline_network

TARGET = 'https://own.invalid/health'


def answers(port, *ips):
    return [(socket.AF_INET, socket.SOCK_STREAM, 0, '', (ip, port)) for ip in ips]


class ManualDNS(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.open()
        self.requests = []
        self.entered, self.release = threading.Event(), threading.Event()
        self.blocked = []
        self.enterContext(patch.object(personal_check, 'private_client', self.client))
        self.addCleanup(self.unblock)

    def open(self):
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=secrets.MemoryVault)
        self.addCleanup(self.desk.close)

    def add(self, *rows):
        ticket = self.desk.handle('preview', {'text': '\n'.join(rows)})['ticket']
        data = self.desk.handle('import', {'ticket': ticket, 'storage': 'system', 'provider': 'Own'})
        self.assertEqual(len(data['items']), len(rows))
        self.ids = [row['id'] for row in data['items']]
        return data['items']

    def start(self, token=None, *, save=False):
        if token:
            self.desk.handle('check-resume', {'token': token, 'target': TARGET, 'confirm': True})
        else:
            self.desk.handle('check', {'ids': self.ids, 'target': TARGET, 'keep_remaining': save})

    def finish(self, timeout=2):
        self.desk.worker.join(timeout)
        self.assertFalse(self.desk.running, 'manual check still waiting for the OS resolver')
        return self.desk.handle('list', {})

    def stall(self, host, port, *args, **kwargs):
        self.assertFalse(personal_check.manual_dns.get())
        self.blocked.append(threading.current_thread())
        self.entered.set()
        if not self.release.wait(15):
            raise AssertionError('stalled DNS fixture was never released')
        return answers(port, '11.0.0.9')

    def unblock(self):
        self.release.set()
        for worker in self.blocked:
            worker.join(2)
            self.assertFalse(worker.is_alive())
        self.blocked.clear()

    def client(self, endpoint, address, auth, settings):
        async def service(request):
            self.requests.append((endpoint.port, address))
            if self.reply:
                return await self.reply(settings['_private_rate'])
            return httpx.Response(200)

        return httpx.AsyncClient(transport=httpx.MockTransport(service), trust_env=False)

    reply = None

    def test_disconnect_saves_connected_reply_and_resumes_before_old_dns_returns(self):
        before = self.add('11.0.0.1:8100', 'stall.invalid:8111', 'down.invalid:8122')
        connected = threading.Event()

        async def reply(rate):
            connected.set()
            await asyncio.wait_for(rate._interrupted.wait(), 2)
            return httpx.Response(200, content=b'completed')

        def resolve(host, port, *args, **kwargs):
            if host == 'stall.invalid':
                return self.stall(host, port)
            self.assertTrue(self.entered.wait(2) and connected.wait(2))
            raise OSError(errno.ENETDOWN, 'fixture')

        self.reply = reply
        with patch.object(socket, 'getaddrinfo', resolve):
            self.start(save=True)
            paused = self.finish()
        self.assertEqual(paused['progress']['error'], 'network_down')
        self.assertEqual(paused['progress']['checked'], 1)
        self.assertEqual(paused['items'][0]['status'], 'passed')
        self.assertEqual(paused['items'][1:], before[1:])
        self.assertEqual(self.requests, [(8100, '11.0.0.1')])
        self.assertTrue(self.blocked[0].is_alive())

        self.desk.close()
        self.open()
        plan, = self.desk.handle('list', {})['saved_checks']
        self.assertEqual(plan['pending'], 2)
        self.reply = None

        def fresh(host, port, *args, **kwargs):
            if host == 'down.invalid':
                return answers(port, '11.0.0.2', '127.0.0.1')
            return answers(port, '11.0.0.3')

        with patch.object(socket, 'getaddrinfo', fresh):
            self.start(plan['token'])
            done = self.finish()
        self.assertEqual(done['saved_checks'], [])
        self.assertEqual(done['items'][0], paused['items'][0])
        self.assertEqual([row['status'] for row in done['items']], ['passed', 'passed', 'blocked'])
        self.unblock()
        self.assertEqual(self.requests, [(8100, '11.0.0.1'), (8111, '11.0.0.3')])
        self.assertEqual(self.desk.handle('list', {})['items'], done['items'])

    def test_429_keeps_cooldown_and_shared_waiters_without_a_late_request(self):
        before = self.add('stall.invalid:8111:one:fixture', 'stall.invalid:8111:two:fixture', '11.0.0.1:8100')

        async def reply(rate):
            self.assertTrue(await asyncio.to_thread(self.entered.wait, 1))
            return httpx.Response(429, headers={'Retry-After': '60'})

        self.reply = reply
        with patch.object(socket, 'getaddrinfo', self.stall):
            self.start()
            paused = self.finish()
        self.assertEqual(len(self.blocked), 1)
        self.assertEqual(paused['progress']['target_pause'], 429)
        self.assertEqual(paused['items'], before)
        self.assertEqual(paused['remaining']['pending'], 3)
        with self.assertRaisesRegex(personal.PersonalError, 'check_cooldown'):
            self.start(paused['remaining']['token'])
        self.unblock()
        self.assertEqual(self.requests, [(8100, '11.0.0.1')])

    def test_repeated_stops_bound_system_calls_without_pinning_loops_or_queuing_work(self):
        before = self.add('stall.invalid:8111:first:fixture', 'stall.invalid:8122:second:fixture')
        self.desk.handle('provider-limits', {'limits': {'Own': 1}})
        loops = []
        original = personal_check.check_one

        async def track(*args, **kwargs):
            loops.append(weakref.ref(asyncio.get_running_loop()))
            return await original(*args, **kwargs)

        token = None
        with (patch.object(socket, 'getaddrinfo', self.stall),
              patch.object(personal_check, 'check_one', track),
              patch.object(personal_check, '_DNS_SLOTS', threading.BoundedSemaphore(2))):
            for _ in range(2):
                self.entered.clear()
                self.start(token)
                self.assertTrue(self.entered.wait(2))
                limits = self.desk.handle('provider-limits', {})
                self.assertEqual(limits['active'], {'Own': 1})
                self.assertEqual(limits['queued'], {'Own': 1})
                self.assertEqual(limits['limited'], ['Own'])
                self.desk.handle('stop', {})
                stopped = self.finish()
                self.assertEqual(stopped['items'], before)
                self.assertEqual(stopped['remaining']['pending'], 2)
                token = stopped['remaining']['token']
                # Raising the current provider limit cannot relax the original ceiling.
                self.desk.handle('provider-limits', {'limits': {'Own': 2}})
            gc.collect()
            self.assertTrue(all(loop() is None for loop in loops))
            for _ in range(4):
                self.start(token)
                paused = self.finish()
                self.assertEqual(paused['progress']['error'], 'unavailable')
                self.assertEqual(paused['items'], before)
                self.assertEqual(paused['remaining']['pending'], 2)
                token = paused['remaining']['token']
            self.assertEqual(len(self.blocked), 2)
            self.assertTrue(all(worker.daemon for worker in self.blocked))
            self.unblock()
            self.assertFalse(self.requests)
            with patch.object(socket, 'getaddrinfo', return_value=answers(8111, '11.0.0.2')):
                self.start(token)
                done = self.finish()
        self.assertIsNone(done['remaining'])
        self.assertEqual(self.requests, [(8111, '11.0.0.2'), (8122, '11.0.0.2')])

    def test_cancelled_shared_waiters_do_not_log_a_simultaneous_resolver_error(self):
        before = self.add('stall.invalid:8111:first:fixture', 'stall.invalid:8111:second:fixture')
        warnings, waiters = [], []
        original = personal_check.check_one

        async def track(*args, **kwargs):
            waiters.append(asyncio.current_task())
            return await original(*args, **kwargs)

        async def fail(host, port):
            loop = asyncio.get_running_loop()
            loop.set_exception_handler(lambda loop, info: warnings.append(info['message']))
            for task in waiters:
                task.cancel()
            waiters.clear()
            raise socket.gaierror('private-marker')

        with (patch.object(personal_check, '_manual_lookup', fail),
              patch.object(personal_check, 'check_one', track)):
            self.start()
            stopped = self.finish()
        gc.collect()
        self.assertFalse(warnings)
        self.assertEqual(stopped['items'], before)
        self.assertEqual(stopped['remaining']['pending'], 2)

    def test_thread_start_failure_leaves_slot_and_entry_available(self):
        before = self.add('stall.invalid:8111')
        start = threading.Thread.start

        def fail_dns(thread):
            if thread.name == 'personal-dns':
                raise RuntimeError('fixture')
            start(thread)

        with (patch.object(personal_check, '_DNS_SLOTS', threading.BoundedSemaphore(1)),
              patch.object(socket, 'getaddrinfo', return_value=answers(8111, '11.0.0.2')) as dns):
            with patch.object(threading.Thread, 'start', fail_dns):
                self.start()
                paused = self.finish()
            dns.assert_not_called()
            self.assertEqual(paused['progress']['error'], 'unavailable')
            self.assertEqual(paused['items'], before)
            self.start(paused['remaining']['token'])
            done = self.finish()
        dns.assert_called_once_with('stall.invalid', 8111, type=socket.SOCK_STREAM)
        self.assertIsNone(done['remaining'])
        self.assertEqual(self.requests, [(8111, '11.0.0.2')])

    def test_uninterrupted_lookup_still_uses_normal_deadline_and_history(self):
        self.add('stall.invalid:8111')
        with patch.object(socket, 'getaddrinfo', self.stall):
            self.start()
            self.assertTrue(self.entered.wait(2))
            self.desk.worker.join(1)
            self.assertTrue(self.desk.running)
            done = self.finish(timeout=6)
        self.assertTrue(self.blocked[0].is_alive())
        self.assertEqual(done['items'][0]['status'], 'dns_error')
        self.assertEqual(done['progress']['checked'], 1)
        self.assertEqual(done['items'][0]['history']['unknown_7d'], 1)
        self.assertEqual(done['items'][0]['history']['failure_streak'], 0)
        self.assertIsNone(done['remaining'])
        self.assertFalse(self.requests)

"""Private desk recovery after local network resource failures. No sockets or DNS."""
import asyncio
import errno
import os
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


TARGET = 'https://service.invalid/ready'


class LocalRecovery(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.open_desk()
        text = '\n'.join(f'http://host{i}.invalid:{8100+i}' for i in range(5))
        ticket = self.desk.handle('preview', dict(text=text))['ticket']
        rows = self.desk.handle('import', dict(ticket=ticket, storage='system'))['items']
        self.ids = [row['id'] for row in rows]
        self.resolver = self.enterContext(patch.object(personal_check, 'resolve_address', return_value='192.0.2.1'))

    def open_desk(self):
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=secrets.MemoryVault)
        self.addCleanup(self.desk.close)

    def check(self, reply, *, workers=1, token=None, keep=False):
        self.sent = []

        def client(endpoint, address, auth, settings):
            async def handle(request):
                index = endpoint.port - 8100
                self.sent.append(index)
                return await reply(index)
            return httpx.AsyncClient(transport=httpx.MockTransport(handle), trust_env=False)

        body = dict(target=TARGET)
        if token:
            body.update(token=token, confirm=True)
        else:
            body.update(ids=self.ids, keep_remaining=keep)
        with patch.object(personal_check, 'private_client', client):
            self.desk.handle('check-resume' if token else 'check', body,
                             launch_limits=dict(workers=workers, rate=10))
            self.desk.worker.join(5)
            view = self.desk.handle('list', {})
        self.assertFalse(view['running'])
        self.assertNotIn('private-marker', repr(view))
        return view

    async def passed(self, index):
        return httpx.Response(200)

    def test_resolver_resource_failure_keeps_prior_streak_and_held_timeout(self):
        async def seed(index):
            return httpx.Response(407 if index == 1 else 200)

        self.check(seed)
        before = self.check(seed)
        self.assertEqual(before['items'][1]['history']['failure_streak'], 2)
        failures = [OSError(errno.EMFILE, 'private-marker')]
        if hasattr(socket, 'EAI_MEMORY'):
            failures.append(socket.gaierror(socket.EAI_MEMORY, 'private-marker'))
        for failure in failures:
            with self.subTest(failure=failure.errno):
                self.resolver.reset_mock()
                self.resolver.side_effect = [TimeoutError(), failure] + ['192.0.2.1'] * 3
                paused = self.check(self.passed)
                self.assertEqual(paused['progress']['error'], 'network_down')
                self.assertEqual(self.resolver.await_count, 2)
                self.assertEqual(self.sent, [])
                self.assertEqual(paused['items'], before['items'])
                self.assertEqual(paused['remaining']['pending'], 5)
        self.resolver.side_effect = None
        finished = self.check(self.passed, token=paused['remaining']['token'])
        self.assertEqual(self.sent, list(range(5)))
        self.assertIsNone(finished['remaining'])
        self.assertEqual(finished['items'][1]['history']['failure_streak'], 0)

    def test_winsock_exhaustion_and_interface_down_stay_distinct(self):
        for number, expected in ((10024, 'handles'), (10049, 'address'), (10055, 'memory'), (10050, None)):
            for field in ('errno', 'winerror'):
                with self.subTest(number=number, field=field):
                    failure = OSError(1, 'private-marker')
                    setattr(failure, field, number)
                    self.resolver.side_effect = failure
                    view = self.check(self.passed)
                    self.assertEqual(view['progress']['error'], 'network_down')
                    self.assertEqual(view['progress'].get('local_resource'), expected)
                    self.assertEqual(view['remaining']['pending'], 5)
                    self.assertNotIn('private-marker', repr(view))
                    self.assertFalse(self.sent)

    def test_dial_failure_stops_dispatch_and_keeps_real_refusal(self):
        async def dial(**kwargs):
            if kwargs['port'] == 8100:
                raise httpcore.ConnectError() from ConnectionRefusedError(errno.ECONNREFUSED, 'private-marker')
            raise httpcore.ConnectError() from OSError(errno.EADDRNOTAVAIL, 'private-marker')

        with patch.object(AutoBackend, 'connect_tcp', side_effect=dial) as calls:
            self.desk.handle('check', dict(ids=self.ids, target=TARGET), launch_limits=dict(workers=1, rate=10))
            self.desk.worker.join(5)
        view = self.desk.handle('list', {})
        self.assertFalse(view['running'])
        self.assertEqual(view['progress']['error'], 'network_down')
        self.assertEqual(view['progress']['local_resource'], 'address')
        self.assertEqual([call.kwargs['port'] for call in calls.await_args_list], [8100, 8101])
        self.assertEqual(view['remaining']['pending'], 4)
        self.assertEqual(view['items'][0]['history']['failure_streak'], 1)
        self.assertNotIn('private-marker', repr(view))

    def test_saved_tail_excludes_late_success_and_resumes_once_after_restart(self):
        release = asyncio.Event()

        async def mixed(index):
            if index == 0:
                await asyncio.wait_for(release.wait(), 2)
                await asyncio.sleep(0)
                return httpx.Response(200)
            release.set()
            raise httpx.ReadError('private-marker') from OSError(errno.ENOBUFS, 'private-marker')

        paused = self.check(mixed, workers=4, keep=True)
        self.assertEqual(self.sent, [0, 1])
        self.assertEqual(paused['progress']['error'], 'network_down')
        self.assertEqual(paused['progress']['checked'], 1)
        self.assertEqual(paused['progress']['local_resource'], 'memory')
        self.assertEqual(paused['items'][0]['status'], 'passed')
        self.desk.close()
        self.open_desk()
        plan, = self.desk.handle('list', {})['saved_checks']
        self.assertEqual(plan['pending'], 4)
        self.assertIsNone(self.desk.worker)
        done = self.check(self.passed, token=plan['token'])
        self.assertEqual(self.sent, [1, 2, 3, 4])
        self.assertEqual(done['saved_checks'], [])
        self.assertEqual(done['items'][0], paused['items'][0])

    def test_late_local_failure_preserves_service_pause_and_delay(self):
        release = asyncio.Event()

        async def mixed(index):
            if index == 0:
                await asyncio.wait_for(release.wait(), 2)
                raise OSError(errno.ENFILE, 'private-marker')
            release.set()
            return httpx.Response(429, headers={'Retry-After': '60'})

        paused = self.check(mixed, workers=3)
        self.assertEqual(self.sent, [0, 1])
        self.assertEqual(paused['progress']['error'], 'target_unavailable')
        self.assertEqual(paused['progress']['target_pause'], 429)
        self.assertEqual(paused['remaining']['pending'], 5)
        with self.assertRaisesRegex(personal.PersonalError, 'check_cooldown'):
            self.check(self.passed, token=paused['remaining']['token'])
        self.assertEqual(self.sent, [])


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class CapacityDesktop(unittest.TestCase):
    def setUp(self):
        from tests.proxies.checks.test_personal_browser import PersonalBrowser
        PersonalBrowser.setUp(self)

    def test_my_proxies_explains_local_limits_without_marking_the_proxy_dead(self):
        from playwright.sync_api import expect
        desk = self.server.app.personal
        ticket = desk.handle('preview', dict(text='http://workbench.invalid:8101'))['ticket']
        row, = desk.handle('import', dict(ticket=ticket, storage='session'))['items']
        with patch.object(personal_check, 'resolve_address', side_effect=OSError(10055, 'private-marker')):
            desk.handle('check', dict(ids=[row['id']], target=TARGET), launch_limits=dict(workers=1, rate=1))
            desk.worker.join(5)
        view = self.page.locator('#personal-proxies')
        view.get_by_role('button', name='My proxies', exact=True).click()
        expect(view).to_contain_text('This device ran out of memory or network buffers.')
        expect(view).not_to_contain_text('Network down')
        expect(view).not_to_contain_text('private-marker')
        self.assertEqual(desk.handle('list', {})['remaining']['pending'], 1)

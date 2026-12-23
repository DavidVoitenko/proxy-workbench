"""Private desktop entry point with controlled DNS and HTTPcore streams."""
import asyncio
import errno
from pathlib import Path
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch

from httpcore._backends.auto import AutoBackend

from proxy_workbench.proxies.own import desk as personal, check as personal_check
from tests.support.offline_guard import offline_network
from tests.proxies.own.test_personal_dial_evidence import TARGET, response, stream


class PauseDuringSetup(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desk = personal.PersonalDesk(home, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)

    def add(self, *addresses):
        ticket = self.desk.handle('preview', dict(text='\n'.join(addresses)))['ticket']
        rows = self.desk.handle('import', dict(ticket=ticket, storage='session'))['items']
        self.ids = [row['id'] for row in rows]
        self.assertEqual(len(self.ids), len(addresses))

    def start(self, token=None):
        body = dict(token=token, confirm=True) if token else dict(ids=self.ids)
        self.desk.handle('check-resume' if token else 'check', dict(body, target=TARGET),
                         launch_limits=dict(workers=6, rate=10))

    def finish(self):
        # A guard against a hung fixture, well before the normal 4 s DNS deadline.
        self.desk.worker.join(2)
        if self.desk.running:
            self.desk.handle('stop', {})
            self.desk.worker.join(3)
            self.fail('pending connection setup did not stop on pause')
        return self.desk.handle('list', {})

    def test_target_pause_releases_dns_and_dial_but_finishes_connected_reply(self):
        self.add('shared.invalid:8111:first:fixture', 'shared.invalid:8111:second:fixture',
                 '11.0.0.1:8122', 'connected.invalid:8133', 'busy.invalid:8144')
        cancelled = []
        released = asyncio.Event()
        dials = []
        lookups = []

        async def hold(stage):
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                cancelled.append(stage)
                if len(cancelled) == 2:
                    released.set()
                raise

        async def lookup(host, port, **kwargs):
            lookups.append((host, port))
            if port == 8111:
                await hold('dns')
            return [(socket.AF_INET, socket.SOCK_STREAM, 0, '', ('11.0.0.2', port))]

        async def dial(host, port, **kwargs):
            dials.append((host, port))
            if port == 8122:
                await hold('tcp')
            if port == 8133:
                channel = stream()

                async def read(*args, **kwargs):
                    if channel.read.await_count > 1:
                        await released.wait()
                    return response(200)

                channel.read.side_effect = read
                return channel
            return stream(response(200), response(503))

        with patch.object(personal_check, '_manual_lookup', side_effect=lookup), \
                patch.object(AutoBackend, 'connect_tcp', side_effect=dial):
            self.start()
            paused = self.finish()
        self.assertCountEqual(cancelled, ['dns', 'tcp'])
        self.assertEqual(lookups.count(('shared.invalid', 8111)), 1)
        self.assertEqual(dials, [('11.0.0.1', 8122), ('11.0.0.2', 8133), ('11.0.0.2', 8144)])
        self.assertEqual(paused['progress']['target_pause'], 503)
        self.assertEqual(paused['progress']['checked'], 1)
        self.assertEqual(paused['remaining']['pending'], 4)
        self.assertEqual(paused['items'][3]['status'], 'passed')

        async def recovered(host, port, **kwargs):
            return [(socket.AF_INET, socket.SOCK_STREAM, 0, '', ('11.0.0.3', port))]

        with patch.object(personal_check, '_manual_lookup', side_effect=recovered), \
                patch.object(AutoBackend, 'connect_tcp', side_effect=lambda **kw: stream(response(200), response(200))) as calls:
            self.start(paused['remaining']['token'])
            done = self.finish()
        self.assertIsNone(done['remaining'])
        self.assertEqual(done['items'][3], paused['items'][3])
        self.assertCountEqual([(call.kwargs['host'], call.kwargs['port']) for call in calls.await_args_list],
                              [('11.0.0.3', 8111)] * 2 + [('11.0.0.1', 8122), ('11.0.0.3', 8144)])
        self.assertTrue(all(row['status'] == 'passed' for row in done['items']))

    def test_local_failure_interrupts_sibling_without_recording_a_failure(self):
        self.add('stall.invalid:8111', 'down.invalid:8122')
        before = self.desk.handle('list', {})['items']
        stopped = threading.Event()

        async def lookup(host, port, **kwargs):
            if port == 8122:
                raise OSError(errno.ENETDOWN, 'fixture')
            try:
                await asyncio.Event().wait()
            finally:
                stopped.set()

        with patch.object(personal_check, '_manual_lookup', side_effect=lookup), \
                patch.object(AutoBackend, 'connect_tcp') as dial:
            self.start()
            paused = self.finish()
        self.assertTrue(stopped.is_set())
        dial.assert_not_called()
        self.assertEqual(paused['progress']['error'], 'network_down')
        self.assertEqual(paused['remaining']['pending'], 2)
        self.assertEqual(paused['items'], before)

    def test_dial_ready_in_same_turn_as_pause_is_closed_before_authentication(self):
        self.add('11.0.0.1:8111:first:fixture', '11.0.0.2:8122:second:fixture')
        ready = asyncio.Event()
        peer = stream(response(200), response(200))

        async def dial(host, port, **kwargs):
            if port == 8122:
                ready.set()
                raise OSError(errno.ENETDOWN, 'fixture')
            await ready.wait()
            return peer

        with patch.object(AutoBackend, 'connect_tcp', side_effect=dial):
            self.start()
            paused = self.finish()
        peer.aclose.assert_awaited_once()
        peer.write.assert_not_awaited()
        self.assertEqual(paused['progress']['error'], 'network_down')
        self.assertEqual(paused['remaining']['pending'], 2)

"""Private checks stop dispatching before a pending worker can send another GET."""
import asyncio
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import desk as personal, check as personal_check
from tests.support.offline_guard import offline_network


class PrivateDispatch(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desk = personal.PersonalDesk(home, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)
        text = '\n'.join(f'http://proxy.invalid:{port}' for port in range(8120, 8124))
        ticket = self.desk.handle('preview', dict(text=text))['ticket']
        listing = self.desk.handle('import', dict(ticket=ticket, storage='session'))
        self.ids = [row['id'] for row in listing['items']]
        self.resolve = self.enterContext(patch.object(personal_check, 'resolve_address', return_value='192.0.2.1'))

    def check(self, handler):
        transport = httpx.MockTransport(handler)

        def client(*args):
            return httpx.AsyncClient(transport=transport, trust_env=False)

        with patch.object(personal_check, 'private_client', side_effect=client):
            self.desk.handle('check', dict(ids=self.ids, target='https://service.invalid/health'))
            self.desk.worker.join(5)
            self.assertFalse(self.desk.running)
        return self.desk.handle('list', {})

    def test_503_without_retry_after_preserves_previous_checks_and_finishes_inflight(self):
        before = self.check(lambda request: httpx.Response(200, content=b'ok'))
        calls = []
        refused = asyncio.Event()

        async def service(request):
            calls.append(request)
            if len(calls) == 1:
                await asyncio.wait_for(refused.wait(), timeout=2)
                return httpx.Response(200, content=b'new answer')
            refused.set()
            return httpx.Response(503)

        after = self.check(service)
        self.assertEqual(len(calls), 2)
        self.assertEqual(after['progress']['error'], 'target_unavailable')
        self.assertEqual(after['progress']['checked'], 1)
        self.assertNotIn('retry_at', after['progress'])
        self.assertEqual([row['history']['checks_7d'] for row in after['items']], [2, 1, 1, 1])
        self.assertEqual(after['items'][1:], before['items'][1:])

    def test_stop_during_resolution_prevents_the_pending_request(self):
        calls = []

        async def stop_when_resolved(endpoint, *, dual=False):
            self.desk.handle('stop', {})
            return '192.0.2.1'

        self.resolve.side_effect = stop_when_resolved
        result = self.check(lambda request: calls.append(request) or httpx.Response(200))
        self.assertFalse(calls)
        self.assertEqual(result['progress']['checked'], 0)
        self.assertNotIn('error', result['progress'])

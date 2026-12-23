"""Private checks across uneven providers, with no external DNS or HTTP."""
import asyncio
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import desk as personal, check as personal_check
from tests.support.offline_guard import offline_network


class MixedProviders(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desk = personal.PersonalDesk(home, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)
        for provider in ('slow', 'fast'):
            text = '\n'.join(f'{provider}-{n}.invalid:8123' for n in range(10))
            ticket = self.desk.handle('preview', dict(text=text))['ticket']
            self.desk.handle('import', dict(ticket=ticket, storage='session', provider=provider))
        items = self.desk.handle('list', {})['items']
        self.ids = [row['id'] for row in items]
        self.hosts = [row['proxy'].split('/')[2].split(':')[0] for row in items]

    def check(self, reply, *, workers=8):
        gate = asyncio.Event()
        self.sent = []
        self.snapshot = None

        async def resolve(endpoint, *, dual=False):
            if endpoint.host.startswith('slow-'):
                await asyncio.wait_for(gate.wait(), 4)
            return '192.0.2.1'

        def client(endpoint, address, auth, settings):
            async def handle(request):
                self.sent.append(endpoint.host)
                if len(self.sent) == 10 or reply != 200:
                    self.snapshot = self.desk.handle('list', {})
                    gate.set()
                return httpx.Response(reply)
            return httpx.AsyncClient(transport=httpx.MockTransport(handle), trust_env=False)

        with patch.object(personal_check, 'resolve_address', resolve), \
                patch.object(personal_check, 'private_client', client):
            self.desk.handle('check', dict(ids=self.ids, target='https://service.invalid/ready'),
                             launch_limits=dict(workers=workers, rate=10))
            self.desk.worker.join(7)
            self.assertFalse(self.desk.running)
        return self.desk.handle('list', {})

    def test_fast_checks_keep_advancing_without_reordering_the_table(self):
        result = self.check(200)
        self.assertEqual(self.sent[:10], self.hosts[10:])
        self.assertCountEqual(self.sent, self.hosts)
        self.assertEqual(self.snapshot['progress']['checked'], 9)
        for view in (self.snapshot, result):
            self.assertEqual([row['id'] for row in view['items']], self.ids)
        self.assertEqual(result['progress']['checked'], 20)
        self.assertIsNone(result['remaining'])

    def test_first_refusal_halts_dispatch_even_when_slow_dns_finishes(self):
        self.desk.handle('provider-limits', dict(limits={'slow': 2}))
        result = self.check(429, workers=2)
        self.assertEqual(self.sent, self.hosts[10:11])
        self.assertEqual(result['progress']['error'], 'target_unavailable')
        self.assertEqual(result['progress']['checked'], 0)
        self.assertEqual(result['remaining']['pending'], 20)

"""Loopback GUI restarts with a synthetic signed transport and a controlled clock."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from email.utils import formatdate
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

import httpx
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.gateway import client_adapters as clients
from proxy_workbench.sites import owner_fetch, owner_fetch_pause, web_bot_keys
from proxy_workbench.desktop.updates import version_notice
from tests.support.offline_guard import offline_network
from tests.proxies.providers.test_exit_sample_tls import FakeClock
from tests.sites.test_owner_fetch_gui import AGENT, GROUP, ORIGIN, REQUEST, ROUTE, URL
from tests.support.web_support import ServerFixture


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX key storage')
class OwnerPause(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.clock = self.enterContext(patch.object(owner_fetch, 'time', FakeClock(1_800_000_000.25)))
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        self.enterContext(patch.object(web_bot_keys, 'load', return_value=Ed25519PrivateKey.generate()))
        self.ready = self.enterContext(patch.object(clients._Gateway, 'available'))
        self.send = self.enterContext(patch.object(httpx.AsyncClient, 'send'))

    @contextmanager
    def desktop(self, *, home=None, url=URL, group=GROUP):
        with patch.dict(os.environ, PROXY_WORKBENCH_FETCH_URL=url, PROXY_WORKBENCH_FETCH_GROUP=group,
                        PROXY_WORKBENCH_FETCH_AGENT=AGENT, PROXY_WORKBENCH_FETCH_MAX_RETRIES='2',
                        PROXY_WORKBENCH_FETCH_KEY=str(self.home / 'secret-marker.pem')), \
                closing(ServerFixture(home or self.home)) as server:
            manager = Mock()
            manager.fetch_binding.return_value = Mock(host='127.0.0.1', port=18346, group_id=group)
            manager.verify_listener_binding.return_value = True
            with patch.object(server.app, 'groups', return_value=manager):
                yield server.client

    def paused(self, client, seconds, **fields):
        response = client.post(ROUTE, json={**REQUEST, **fields})
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.json(), {'code': 'service_pause'})
        self.assertEqual(response.headers.get_list('Retry-After'), [str(seconds)])
        self.assertEqual(response.headers['cache-control'], 'no-store')

    def test_seconds_and_fractional_expiry_across_restart(self):
        self.send.side_effect = [
            httpx.Response(429, headers={'Retry-After': 'private-marker, 125, 67'}, content=b'private'),
            httpx.Response(403),
        ]
        with self.desktop() as client:
            response = client.post(ROUTE, json={**REQUEST, 'retries': 2})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), dict(status=429, bytes=0, headers={}, body_base64='', attempts=1))
            self.assertEqual(response.headers.get_list('Retry-After'), ['125'])
        folder = self.home / '.owner-fetch'
        record, = folder.iterdir()
        self.assertEqual(record.stat().st_mode & 0o777, 0o600)
        self.assertRegex(record.name, r'^[0-9a-f]{64}$')
        self.assertEqual(record.read_bytes(), b'1800000125.25\n')
        self.clock.sleep(124.875)
        with self.desktop() as client:
            self.paused(client, 1)
            self.ready.assert_called_once()
            self.send.assert_awaited_once()
            self.clock.sleep(.125)
            recovered = client.post(ROUTE, json=REQUEST)
            self.assertEqual(recovered.json()['status'], 403)
            self.assertNotIn('Retry-After', recovered.headers)
            self.assertEqual(self.send.await_count, 2)

    def test_http_date_follows_service_even_when_route_and_page_change(self):
        date = formatdate(1_800_000_180, usegmt=True)
        self.send.return_value = httpx.Response(503, headers=[('Retry-After', f'65, {date}'),
                                                              ('Retry-After', 'private-marker')])
        with self.desktop() as client:
            reply = client.post(ROUTE, json=REQUEST)
            self.assertEqual(reply.json()['status'], 503)
            self.assertEqual(reply.headers.get_list('Retry-After'), ['180'])
        self.clock.sleep(60)
        new_scope = dict(url=ORIGIN + '/different', group='b' * 16)
        with self.desktop(**new_scope) as client:
            wrong = client.post(ROUTE, json=REQUEST)
            self.assertEqual(wrong.status_code, 403)
            self.assertNotIn('Retry-After', wrong.headers)
            self.paused(client, 120, **new_scope)
            self.clock.now += 3600  # Wall clock jumps cannot cancel the restored monotonic floor.
            self.paused(client, 120, **new_scope)
        self.ready.assert_called_once()
        self.send.assert_awaited_once()

    def test_another_service_and_another_workspace_are_independent(self):
        self.send.return_value = httpx.Response(429, headers={'Retry-After': 'private-marker'})
        with self.desktop() as client:
            self.assertEqual(client.post(ROUTE, json=REQUEST).headers['Retry-After'], '60')
        self.send.return_value = httpx.Response(403)
        other = dict(REQUEST, url='https://other.example.test/status')
        with self.desktop(**other) as client:
            self.assertEqual(client.post(ROUTE, json=other).json()['status'], 403)
        with self.desktop(home=self.home / 'other') as client:
            self.assertEqual(client.post(ROUTE, json=REQUEST).json()['status'], 403)
        with self.desktop() as client:
            self.paused(client, 60)
        self.assertEqual(self.send.await_count, 3)

    def test_parallel_publications_choose_latest_and_never_shorten_it(self):
        gate = threading.Barrier(8)

        def extend(delay):
            gate.wait(timeout=5)
            return owner_fetch_pause.deadline(self.home, ORIGIN, extend_to=self.clock.now + delay)

        with ThreadPoolExecutor(8) as pool:
            list(pool.map(extend, (200, 70, 300, 240, 60, 110, 150, 100)))
        owner_fetch_pause.deadline(self.home, ORIGIN, extend_to=self.clock.now + 90)
        with self.desktop() as client:
            self.paused(client, 300)
        self.ready.assert_not_called()
        self.send.assert_not_awaited()

    def test_disk_failure_keeps_memory_guard_and_reports_safe_delay(self):
        self.send.return_value = httpx.Response(503, headers={'Retry-After': '95'})
        with self.desktop() as client:
            with patch.object(owner_fetch_pause, '_publish', side_effect=OSError('private-marker')):
                refusal = client.post(ROUTE, json=REQUEST)
            self.assertEqual(refusal.status_code, 503)
            self.assertEqual(refusal.json(), {'code': 'pause_unavailable'})
            self.assertEqual(refusal.headers.get_list('Retry-After'), ['95'])
            self.paused(client, 95)
        self.send.assert_awaited_once()

    def test_new_pause_prevents_pre_connect_retry(self):
        async def fail_connect(request, **kwargs):
            trace = request.extensions['trace']
            await trace('connection.connect_tcp.started', {'host': '127.0.0.1', 'port': 18346})
            owner_fetch_pause.deadline(self.home, ORIGIN, extend_to=self.clock.now + 75)
            await trace('connection.connect_tcp.failed', {})
            raise httpx.ConnectError('private-marker')

        self.send.side_effect = fail_connect
        with self.desktop() as client:
            reply = client.post(ROUTE, json={**REQUEST, 'retries': 2})
            self.assertEqual(reply.status_code, 429)
            self.assertEqual(reply.json(), {'code': 'service_pause', 'attempts': 1})
            self.assertEqual(reply.headers.get_list('Retry-After'), ['75'])
        self.send.assert_awaited_once()

    def test_unsafe_or_malformed_record_never_allows_traffic(self):
        owner_fetch_pause.deadline(self.home, ORIGIN, extend_to=self.clock.now + 180)
        record, = (self.home / '.owner-fetch').iterdir()
        target = self.home / 'private-marker'
        record.rename(target)
        record.symlink_to(target)
        with self.desktop() as client:
            for bad in (None, b'', b'nan\n', b'private-marker' * 100):
                if bad is not None:
                    record.unlink()
                    record.write_bytes(bad)
                    record.chmod(0o600)
                reply = client.post(ROUTE, json=REQUEST)
                self.assertEqual(reply.status_code, 503)
                self.assertEqual(reply.json(), {'code': 'pause_unavailable'})
                self.assertNotIn('Retry-After', reply.headers)
        self.ready.assert_not_called()
        self.send.assert_not_awaited()

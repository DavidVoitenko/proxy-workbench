"""Strict, shared relay ceilings over paired streams and loopback listeners."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import io
from pathlib import Path
import socket
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import server as gateway
from proxy_workbench.proxies.own import gateway as personal_gateway
from proxy_workbench.gateway.stats import CountedWriter, GatewayStats
from proxy_workbench.base.traffic_budget import TrafficBudget, TrafficLimit
from tests.gateway.test_gateway_regressions import WireCase


CONNECT = b'CONNECT fixture.invalid:443 HTTP/1.1\r\n\r\n'
GRANT = b'HTTP/1.1 200 Connection established\r\n\r\n'
GET = b'GET http://fixture.invalid/data HTTP/1.1\r\nHost: fixture.invalid\r\n\r\n'


class SharedLimits(unittest.TestCase):
    def test_calendar_periods_restore_and_roll_over_at_utc_midnight(self):
        now = datetime(2028, 2, 28, 23, 59, 59, tzinfo=timezone.utc).timestamp()
        day = TrafficBudget(25, used_bytes=25, period='day', clock=lambda: now)
        month = TrafficBudget(25, used_bytes=27, period='month', clock=lambda: now)
        saved = month.snapshot()
        self.assertTrue(day.exhausted and month.exhausted)
        self.assertEqual((day.snapshot()['reset_at'], saved['reset_at']), (now+1, now+86401))
        now += 1
        self.assertEqual(day.remaining_bytes, 25)
        self.assertEqual(month.remaining_bytes, 0)
        now += 86400
        restored = TrafficBudget(25, used_bytes=saved['used_bytes'], period='month',
                                 period_start=saved['period_start'], clock=lambda: now)
        self.assertEqual(month.snapshot(), restored.snapshot())
        self.assertEqual(month.remaining_bytes, 25)
        self.assertEqual(month.snapshot()['period_start'], now)

    def test_invalid_budget_values_never_silently_disable_the_ceiling(self):
        for value in (True, -1, 0.1, '1', None):
            with self.assertRaises(ValueError):
                TrafficBudget(value)
        with self.assertRaises(ValueError):
            TrafficBudget(1, period='unknown')

    def test_atomic_grants_across_separate_event_loop_threads(self):
        barrier = threading.Barrier(6)
        budget = TrafficBudget(12345, used_bytes=7)

        async def send():
            sink = io.BytesIO()
            transfer = budget.attach()
            try:
                barrier.wait(timeout=5)
                try:
                    transfer.write(sink, b'x' * 4000)
                except TrafficLimit:
                    pass
                return sink.tell()
            finally:
                transfer.close()

        with ThreadPoolExecutor(max_workers=6) as pool:
            sent = list(pool.map(lambda _: asyncio.run(send()), range(6)))
        self.assertEqual(sum(sent), 12345 - 7)
        self.assertEqual(budget.remaining_bytes, 0)
        self.assertFalse(budget._active)

    def test_group_pool_factory_and_budget_survive_background_start(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        budget = TrafficBudget(44)

        class Group(gateway.Pool):
            pass

        listener = gateway.Background(home, port=0, pool_factory=Group, traffic_budget=budget)
        self.addCleanup(listener.close)
        self.assertIsInstance(listener.gateway.pool, Group)
        self.assertIs(listener.gateway.traffic_budget, budget)
        self.assertEqual(listener.gateway.traffic_snapshot()['budget'], budget.snapshot())

    def test_private_listener_refuses_before_vault_or_dns_on_real_loopback(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        budget = TrafficBudget(80, used_bytes=80)
        endpoint = SimpleNamespace(canonical='http://private.invalid:8000')
        access = SimpleNamespace(id='fixture-access')
        listener = personal_gateway.PersonalListener(home, endpoint, access, object(), None,
                                                     traffic_budget=budget)
        self.addCleanup(listener.close)
        with patch.object(personal_gateway.personal_check, 'resolve_address') as resolve, \
                patch.object(listener.gateway, '_read_access') as vault:
            with socket.create_connection(('127.0.0.1', listener.port), timeout=3) as client:
                client.sendall(GET)
                self.assertIn(b' 429 ', client.recv(4096))
            resolve.assert_not_called()
            vault.assert_not_called()
        self.assertEqual(listener.total_bytes(), 0)
        self.assertEqual(listener.info()['budget'], budget.snapshot())
        self.assertFalse(budget._active)


class RelayBudget(WireCase):
    async def test_failed_write_does_not_spend_quota_or_inflate_counters(self):
        stats = GatewayStats()
        budget = TrafficBudget(3)
        transfer = budget.attach()
        self.addCleanup(transfer.close)
        sink = io.BytesIO()
        sink.close()
        writer = CountedWriter(sink, stats.begin('forward'), 'bytes_up', transfer)
        with self.assertRaises(ValueError):
            writer.write(b'will not fit')
        self.assertEqual(budget.remaining_bytes, 3)
        self.assertEqual(stats.snapshot()['total']['bytes_up'], 0)

    async def test_exhausted_listener_refuses_before_dial_and_still_serves_local_controls(self):
        async def unexpected(reader, writer):
            self.fail('unexpected upstream')

        running, _ = await self.start_forwarder(unexpected, traffic_budget=TrafficBudget(0), private=True)
        socks = b'\x05\x01\x00\x05\x01\x00\x01\xc0\x00\x02\x01\x01\xbb'
        for payload, expected in ((GET, b' 429 '), (CONNECT, b' 429 '), (socks, b'\x05\x00\x05\x02'),
                                  (b'GET /status HTTP/1.1\r\n\r\n', b' 200 '),
                                  (b'GET /metrics HTTP/1.1\r\n\r\n', b' 200 ')):
            reader, _ = await self.client(running, payload)
            self.assertIn(expected, await asyncio.wait_for(reader.read(), 2))
        await self.assert_released(running)
        self.assertFalse(self.mock_tasks)
        self.assertEqual(running.traffic_snapshot()['total']['bytes_up'], 0)

    async def test_http_download_stops_mid_body_and_charges_the_actual_forwarded_head(self):
        head = GET[:-2] + b'Connection: close\r\n\r\n'
        reply = b'HTTP/1.1 200 OK\r\nContent-Length: 100\r\n\r\n'
        budget = TrafficBudget(len(head) + len(reply) + 7)

        async def upstream(reader, writer):
            self.assertEqual(await reader.readuntil(b'\r\n\r\n'), head)
            writer.write(reply + b'Z' * 100)
            await writer.drain()

        running, _ = await self.start_forwarder(upstream, traffic_budget=budget)
        client, _ = await self.client(running, GET)
        self.assertEqual(await asyncio.wait_for(client.read(), 2), reply + b'Z' * 7)
        await self.assert_released(running)
        report = running.traffic_snapshot()
        self.assertEqual(report['recent'][0]['outcome'], 'stopped')
        self.assertEqual((report['total']['bytes_up'], report['total']['bytes_down']), (len(head), len(reply)+7))
        self.assertTrue(report['budget']['exhausted'])
        self.assertFalse(budget._active)

    async def test_upload_exhaustion_interrupts_wait_for_the_first_response(self):
        received = asyncio.Future()

        async def upstream(reader, writer):
            received.set_result(await reader.read())

        budget = TrafficBudget(273)
        running, proxy = await self.start_forwarder(upstream, traffic_budget=budget, response_timeout=60)
        reader, _ = await self.request(running, headers=b'Content-Length: 1000', body=b'A' * 1000)
        self.assertEqual(await asyncio.wait_for(reader.read(), 2), b'')
        self.assertEqual(len(await asyncio.wait_for(received, 2)), 273)
        await self.assert_released(running)
        self.assertEqual(running.traffic_snapshot()['total']['bytes_up'], 273)
        self.assertEqual(running.pool.report(proxy)['failed'], 0)
        self.assertFalse(budget._active)

    async def test_last_bytes_close_idle_tunnels_and_a_pending_handshake_without_retry(self):
        budget = TrafficBudget(21, used_bytes=3)
        opened = []
        pending = asyncio.Event()

        async def upstream(reader, writer):
            await reader.readuntil(b'\r\n\r\n')
            opened.append(reader)
            if len(opened) == 3:
                pending.set()
            else:
                writer.write(GRANT + b'DOWN')
                await writer.drain()
            return await reader.read()

        running, _ = await self.start_forwarder(upstream, traffic_budget=budget, connect_timeout=30)
        first, sender = await self.client(running, CONNECT)
        second, _ = await self.client(running, CONNECT)
        for reader in (first, second):
            self.assertEqual(await asyncio.wait_for(reader.readexactly(len(GRANT)+4), 2), GRANT + b'DOWN')
        waiting, _ = await self.client(running, CONNECT)
        await asyncio.wait_for(pending.wait(), 2)
        sender.write(b'U' * 5000)
        await sender.drain()
        for reader in (first, second):
            self.assertEqual(await asyncio.wait_for(reader.read(), 2), b'')
        self.assertIn(b' 429 ', await asyncio.wait_for(waiting.read(), 2))
        await self.assert_released(running)
        self.assertEqual(len(opened), 3)
        self.assertEqual(running.pool.stats['retries'], 0)
        self.assertEqual(running.traffic_snapshot()['total'], dict(requests=3, errors=0, bytes_up=10, bytes_down=8))
        self.assertTrue(budget.exhausted)
        self.assertFalse(budget._active)

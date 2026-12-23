"""Relay teardown ordering with deterministic duplex streams."""
import asyncio
from unittest.mock import Mock, patch

from proxy_workbench.gateway import server as gateway
from proxy_workbench.base.traffic_budget import TrafficBudget, TrafficLimit
from tests.support.gateway_support import write_export
from tests.gateway.test_gateway_regressions import WireCase


CONNECT = b'CONNECT test.invalid:443 HTTP/1.1\r\n\r\n'
GRANT = b'HTTP/1.1 200 Connection established\r\n\r\n'


class RelayTeardown(WireCase):
    async def test_final_client_eof_follows_slot_release_and_traffic_accounting(self):
        async def upstream(reader, writer):
            await reader.readuntil(b'\r\n\r\n')
            writer.write(GRANT)
            self.assertEqual(await reader.read(), b'ping')
            writer.write(b'pong')

        budget = TrafficBudget(100)
        running, proxy = await self.start_forwarder(upstream, traffic_budget=budget)
        reader, writer = await self.client(running, CONNECT)
        self.assertEqual(await asyncio.wait_for(reader.readuntil(b'\r\n\r\n'), 2), GRANT)
        observed = []

        def observe_eof():
            stats = running.traffic_snapshot()
            observed.append((running.live_connections(), running.pool.active_for(proxy),
                             len(budget._active), stats['total'], [row['outcome'] for row in stats['recent']]))
            feed_eof()

        # Sample on the listener loop at the instant EOF becomes observable.
        feed_eof = reader.feed_eof
        with patch.object(reader, 'feed_eof', observe_eof):
            writer.write(b'ping')
            writer.write_eof()
            self.assertEqual(await asyncio.wait_for(reader.read(), 2), b'pong')
            await self.assert_released(running)
        self.assertEqual(observed[0], ([], 0, 0, dict(requests=1, errors=0, bytes_up=4, bytes_down=4), ['ok']))

    async def test_budget_error_between_handshake_and_relay_returns_the_slot(self):
        async def upstream(reader, writer):
            await reader.readuntil(b'\r\n\r\n')
            writer.write(GRANT)
            await reader.read()

        budget = TrafficBudget(100)
        running, _ = await self.start_forwarder(upstream, traffic_budget=budget)
        with patch.object(budget, 'attach', side_effect=[budget.attach(), TrafficLimit]):
            reader, _ = await self.client(running, CONNECT)
            self.assertEqual(await asyncio.wait_for(reader.read(), 2), GRANT)
            await self.assert_released(running)
        self.assertFalse(budget._active)
        self.assertEqual(running.traffic_snapshot()['recent'][0]['outcome'], 'stopped')

    async def test_upstream_close_error_cannot_strand_a_slot_on_shutdown(self):
        async def upstream(reader, writer):
            await reader.readuntil(b'\r\n\r\n')
            writer.peer.close = Mock(side_effect=ConnectionResetError())
            writer.write(GRANT)
            writer.write(await reader.readexactly(4))
            await reader.read()

        budget = TrafficBudget(100)
        running, _ = await self.start_forwarder(upstream, traffic_budget=budget)
        reader, writer = await self.client(running, CONNECT)
        self.assertEqual(await asyncio.wait_for(reader.readuntil(b'\r\n\r\n'), 2), GRANT)
        writer.write(b'ping')
        self.assertEqual(await asyncio.wait_for(reader.readexactly(4), 2), b'ping')
        self.assertEqual(len(running.live_connections()), 1)
        report = await asyncio.wait_for(running.shutdown(0), 2)
        self.assertFalse(running.pool.active)
        self.assertFalse(running._live)
        self.assertFalse(running.streams)
        self.assertFalse(budget._active)
        self.assertEqual(report, dict(drained=0, forced=1, closed_sessions=1))

    async def test_cancel_during_racing_dial_cleanup_releases_the_winning_tunnel(self):
        write_export(self.home, ['http://127.0.0.1:10000', 'http://127.0.0.1:10001'])
        pool = gateway.Pool(self.home, max_per_proxy=1)
        pool.refresh()
        running = gateway.Gateway(pool)
        running.stagger = 0
        started = asyncio.Event()
        closing = asyncio.Event()
        winner = Mock()

        async def dial(*args):
            if started.is_set():
                return (None, winner), None
            started.set()
            try:
                await asyncio.Future()
            finally:
                closing.set()
                await asyncio.Future()

        running._tunnel = dial
        connection = asyncio.create_task(running.connect('test.invalid', 443))
        await asyncio.wait_for(closing.wait(), 2)
        self.assertEqual(len(pool.active), 2)
        connection.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await asyncio.wait_for(connection, 2)
        self.assertFalse(pool.active)
        winner.close.assert_called_once_with()

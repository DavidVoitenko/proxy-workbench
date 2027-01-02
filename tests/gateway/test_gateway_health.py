"""Defect 17 / F16: a healthy TCP connection is not a successful request, and a sent
request is never sent again.

The old code called ``pool.ok(proxy)`` as soon as ``open_tunnel`` returned, so a
proxy that accepted a connection and never carried a byte was counted as
working, and a target that was down rested healthy proxies.  The second half of
the defect is the mirror image: a request that already reached one upstream must
never be written to another one, whatever its method.
"""
import asyncio
import contextlib
import errno
import socket
import unittest
from unittest import mock

from proxy_workbench.gateway import server as gateway
from tests.support.gateway_support import GatewayCase, shutdown


class HealthTests(GatewayCase):
    async def test_upstream_that_answers_502_is_not_rested(self):
        # A real proxy answers 502 when the target is unreachable.  The proxy is
        # working; the target is not.  Resting it would punish a good address
        # for somebody else's outage.
        up = await self.http_upstream('gateway502')
        self.publish([up.url])
        server, address = await self.start(max_failures=2, cooldown=300)
        pool = server.gateway.pool
        for _ in range(4):
            self.assertEqual((await self.get(address, '/x')).status_code, 502)
        report = pool.report(up.url)
        self.assertEqual(report['target_failed'], 4, report)
        self.assertEqual(report['failed'], 0, 'a target failure is not a proxy fault')
        self.assertNotIn(up.url, pool.resting, 'a working proxy must not rest because a target was down')
        self.assertEqual(pool.available(), [up.url])

    async def test_upstream_that_closes_without_answers_is_rested(self):
        # TCP open, handshake never happened: the old health check called this
        # "working" because the socket connected.
        up = await self.http_upstream('silent')
        self.publish([up.url])
        server, address = await self.start(max_failures=2, cooldown=300)
        pool = server.gateway.pool
        self.assertEqual((await self.get(address, '/x')).status_code, 502)
        self.assertEqual((await self.get(address, '/x')).status_code, 502)
        self.assertIn(up.url, pool.resting, 'an upstream that eats requests must rest')
        self.assertEqual(pool.report(up.url)['failed'], 2)
        self.assertEqual(pool.available(), [])

    async def test_upstream_answering_407_is_rested(self):
        # The upstream wants its own credentials: through this gateway it is
        # unusable, so it is a fault and it rests.
        up = await self.http_upstream('auth')
        self.publish([up.url])
        server, address = await self.start(max_failures=2, cooldown=300)
        pool = server.gateway.pool
        self.assertEqual((await self.get(address, '/x')).status_code, 407)
        self.assertEqual((await self.get(address, '/x')).status_code, 407)
        self.assertIn(up.url, pool.resting)
        self.assertEqual(pool.report(up.url)['failed'], 2)

    async def test_upstream_answering_non_http_is_rested(self):
        up = await self.http_upstream('garbage')
        self.publish([up.url])
        server, address = await self.start(max_failures=1, cooldown=300)
        pool = server.gateway.pool
        self.assertEqual((await self.get(address, '/x')).status_code, 502)
        self.assertIn(up.url, pool.resting, 'bytes that are not an HTTP answer are not a working proxy')

    async def test_working_upstream_is_counted_by_what_it_carried(self):
        up = await self.http_upstream('relay')
        self.publish([up.url])
        server, address = await self.start(max_failures=2, cooldown=300)
        pool = server.gateway.pool
        for _ in range(3):
            self.assertEqual((await self.get(address, '/x')).status_code, 200)
        self.assertEqual(pool.report(up.url)['ok'], 3)
        self.assertEqual(pool.report(up.url)['target_failed'], 0)
        self.assertNotIn(up.url, pool.resting)
        self.assertGreater(pool.health_score(up.url), 0.5)

    async def test_health_score_starts_neutral_and_ignores_target_failures(self):
        pool = gateway.Pool(self.home)
        self.assertEqual(pool.health_score('http://11.0.0.1:80'), 0.5, 'an unmeasured proxy is neither good nor bad')
        for _ in range(5):
            pool.outcome('http://11.0.0.2:80', 'upstream_unavailable')
        self.assertEqual(pool.health_score('http://11.0.0.2:80'), 0.5,
                         'a target that keeps refusing says nothing about the proxy')
        for _ in range(3):
            pool.outcome('http://11.0.0.3:80', 'upstream_refused')
        self.assertLess(pool.health_score('http://11.0.0.3:80'), 0.5)

    async def test_unknown_health_outcome_is_rejected(self):
        pool = gateway.Pool(self.home)
        with self.assertRaises(ValueError):
            pool.outcome('http://11.0.0.1:80', 'felt-fine')

    async def test_tunnel_evidence_only_counts_when_bytes_arrive(self):
        # A client that opens a socket and leaves is not evidence against the
        # proxy; a client that speaks and gets silence is.
        silent = await self.socks_upstream('socks5')
        self.publish([silent.url])
        server, address = await self.start(max_failures=1, cooldown=300)
        pool = server.gateway.pool
        granted, _reader, writer = await self.socks_client(address)
        self.assertTrue(granted)
        await shutdown(writer)
        await asyncio.sleep(0.2)
        self.assertEqual(pool.report(silent.url).get('failed', 0), 0, 'an abandoned socket is not a fault')
        self.assertNotIn(silent.url, pool.resting)

        granted, reader, writer = await self.socks_client(address)
        self.assertTrue(granted)
        writer.write(b'GET / HTTP/1.1\r\n\r\n')
        await writer.drain()
        self.assertTrue(await self.wait_for(lambda: pool.report(silent.url).get('ok') == 1))
        await shutdown(writer)

    async def test_a_capped_long_connection_is_counted_apart_from_an_idle_one(self):
        # F16 asks for a legible policy on long connections.  A session cap and
        # an idle timeout are both timeouts, but they mean different things, so
        # they must not be reported as the same event: one is a deliberate
        # bound, the other is a connection that went quiet.
        up = await self.socks_upstream('socks5')
        self.publish([up.url])
        server, address = await self.start(max_session=0.3, idle_timeout=30)
        pool = server.gateway.pool
        granted, _reader, writer = await self.socks_client(address)
        self.assertTrue(granted)
        # The tunnel is up and both sides then stay quiet: only the session cap
        # can end it, because the idle timeout is far away.
        self.assertTrue(await self.wait_for(lambda: pool.stats['capped'] == 1),
                        f'expected one capped session, stats={pool.stats}')
        self.assertEqual(pool.stats['closed_idle'], 0, 'a capped session is not an idle close')
        self.assertTrue(await self.wait_for(lambda: not pool.active), f'active={pool.active}')
        self.assertEqual(pool.snapshot()['capped'], 1, 'the cap is visible to the GUI and the API')
        await shutdown(writer)

    async def test_a_long_download_is_not_idle_because_its_client_is_silent(self):
        # The client sends its request once and then only reads. That side of the
        # tunnel stays quiet for longer than the idle time, the connection does not.
        async def slow(reader, writer):
            for _ in range(25 if await reader.read(4) else 0):
                writer.write(b'part')
                await writer.drain()
                await asyncio.sleep(0.1)
            await shutdown(writer)

        target = await self.listen(slow)
        up = await self.socks_upstream('socks5')
        self.publish([up.url])
        server, address = await self.start(idle_timeout=1.5)
        granted, reader, writer = await self.socks_client(address, target_port=target)
        self.assertTrue(granted)
        writer.write(b'file')
        self.assertEqual(await asyncio.wait_for(reader.read(-1), 20), b'part' * 25)
        self.assertEqual(server.gateway.pool.stats['closed_idle'], 0)
        await shutdown(writer)

        # With both sides quiet the same time still ends the connection.
        granted, reader, writer = await self.socks_client(address, target_port=target)
        self.assertTrue(granted)
        self.assertEqual(await asyncio.wait_for(reader.read(-1), 20), b'')
        self.assertTrue(await self.wait_for(lambda: server.gateway.pool.stats['closed_idle'] == 1))
        await shutdown(writer)

    async def test_a_connection_that_the_system_gives_up_ends_at_once(self):
        # A lost network ends a socket with the same class of error as a wait that is over.
        loop = asyncio.get_running_loop()
        reader = asyncio.StreamReader()
        reader.set_exception(TimeoutError(errno.ETIMEDOUT, 'Operation timed out'))
        begun = loop.time()
        with self.assertRaises(ConnectionError):
            await gateway.pipe(reader, mock.Mock(), 3, state={'moved': begun})
        self.assertLess(loop.time() - begun, 2)

    async def test_a_slow_upload_outlasts_the_wait_for_an_answer(self):
        # The proxy answers after the whole body. While the body is on its way, the silence is no fault.
        up = await self.http_upstream('relay')

        async def swallow(reader, writer):
            with contextlib.suppress(asyncio.IncompleteReadError):
                await reader.readuntil(b'\r\n\r\n')
                body = await reader.readexactly(10)
                writer.write(b'HTTP/1.1 200 OK\r\nContent-Length: 10\r\n\r\n' + body)
                await writer.drain()
            await shutdown(writer)

        up.port = await self.listen(swallow)
        self.publish([up.url])
        server, address = await self.start(response_timeout=1)
        reader, writer = await self.http_client(
            address, b'POST http://example.test/up HTTP/1.1\r\nHost: example.test\r\nContent-Length: 10\r\n\r\n')
        for _ in range(10):
            writer.write(b'x')
            await writer.drain()
            await asyncio.sleep(0.2)
        self.assertIn(b'200 OK', await asyncio.wait_for(reader.read(-1), 20))
        self.assertEqual(server.gateway.pool.report(up.url)['ok'], 1)
        await shutdown(writer)

        # A body that has stopped moving still gets the plain refusal.
        reader, writer = await self.http_client(
            address, b'POST http://example.test/up HTTP/1.1\r\nHost: example.test\r\nContent-Length: 10\r\n\r\nx')
        self.assertIn(b'504 Gateway Timeout', await asyncio.wait_for(reader.read(-1), 20))
        await shutdown(writer)

    async def test_a_name_that_does_not_exist_rests_no_proxy(self):
        # socks5 and socks4 ask for the address on this computer. A typo in it says nothing about them.
        ups = [await self.socks_upstream('socks5'), await self.socks_upstream('socks4')]
        self.publish([up.url for up in ups])
        server, address = await self.start(max_failures=2, cooldown=300)
        pool = server.gateway.pool
        unknown = mock.AsyncMock(side_effect=socket.gaierror(socket.EAI_NONAME, 'unknown'))
        with mock.patch.object(asyncio.get_running_loop(), 'getaddrinfo', unknown):
            for _ in range(3):
                granted, _reader, writer = await self.socks_client(address, target_host='no-such-name.invalid')
                self.assertFalse(granted)
                await shutdown(writer)
        self.assertEqual([pool.report(up.url)['failed'] for up in ups], [0, 0])
        self.assertEqual(sorted(pool.available()), sorted(up.url for up in ups))

    async def test_a_proxy_that_works_again_stops_resting(self):
        # After a break of the network every proxy rests. The one that carries
        # traffic again must not wait behind the dead ones for five minutes.
        pool = gateway.Pool(self.home)
        dead, alive = 'http://11.0.0.1:80', 'http://11.0.0.2:80'
        self.publish([dead, alive])
        pool.refresh()
        for proxy in (dead, alive):
            for _ in range(2):
                pool.outcome(proxy, 'handshake_failed')
        self.assertEqual(pool.available(), [])
        pool.outcome(alive, 'response')
        self.assertEqual(pool.available(), [alive])
        self.assertEqual(pool.pick(), alive)

    async def test_a_fractional_session_cap_is_not_truncated_into_no_cap(self):
        # Rounded to whole seconds, every sub-second cap became zero, and zero
        # is the documented "no limit": a limit the user did set silently turned
        # into the absence of one.
        server, _ = await self.start(max_session=0.5)
        self.assertEqual(server.gateway.max_session, 0.5)
        self.assertEqual(server.gateway.state()['max_session'], 0.5,
                         'the cap in force is the one the user set')
        server, _ = await self.start(max_session=0)
        self.assertEqual(server.gateway.max_session, 0.0, 'zero still means "no cap"')
        server, _ = await self.start(max_session=90)
        self.assertEqual(server.gateway.max_session, 90.0)


class ReplayTests(GatewayCase):
    async def test_a_request_that_reached_an_upstream_is_never_sent_again(self):
        silent = await self.http_upstream('silent')   # takes the request, answers nothing
        other = await self.http_upstream('relay')
        # Round-robin starts on the second candidate, so the silent upstream is
        # the one that receives the POST.
        self.publish([other.url, silent.url])
        server, address = await self.start()
        request = (b'POST http://127.0.0.1:%d/pay HTTP/1.1\r\nHost: x\r\n'
                   b'Content-Length: 4\r\n\r\nBODY' % self.target)
        reader, writer = await self.http_client(address, request)
        try:
            await asyncio.wait_for(reader.read(64), 10)
        except (asyncio.TimeoutError, ConnectionError, OSError):
            pass
        delivered = len(silent.requests) + len(other.requests)
        self.assertEqual(delivered, 1, 'the POST must be delivered exactly once, '
                                       f'saw {len(silent.requests)}+{len(other.requests)}')
        self.assertEqual(server.gateway.pool.stats['replay_refused'], 0)
        await shutdown(writer)

    async def test_replay_guard_refuses_a_second_write_structurally(self):
        guard = gateway.ReplayGuard()
        lease = gateway.Lease(gateway.Pool(self.home), 'http://11.0.0.1:80')

        class Writer:
            def __init__(self):
                self.data = b''

            def write(self, payload):
                self.data += payload

        writer = Writer()
        guard.write_once(lease, writer, b'POST /pay HTTP/1.1\r\n\r\n')
        self.assertEqual(guard.sent_to, lease.proxy)
        with self.assertRaises(gateway.UpstreamError) as caught:
            guard.write_once(lease, writer, b'POST /pay HTTP/1.1\r\n\r\n')
        self.assertEqual(str(caught.exception), 'REPLAY_REFUSED')
        self.assertEqual(writer.data.count(b'POST /pay'), 1)

    async def test_a_tunnel_failure_before_anything_is_sent_may_move_on(self):
        # The rule is about bytes on the wire, not about the method name: while
        # the request is still unsent, trying the next upstream is not a replay.
        dead = await self.dead_upstream('http')
        alive = await self.http_upstream('relay')
        self.publish([dead.url, alive.url])
        server, address = await self.start()
        for index in range(2):
            self.assertEqual((await self.get(address, f'/moved{index}')).status_code, 200)
        # The dead address is taken at least once and the request is served
        # after the tunnel moved, not by replaying a written request.
        self.assertGreaterEqual(server.gateway.pool.stats['retries'], 1)
        self.assertEqual(len(alive.requests), 2)

    async def test_an_open_tunnel_is_never_moved_to_another_upstream(self):
        # Once a CONNECT tunnel exists, the bytes on it belong to the client and
        # to that upstream.  The gateway has no code path that re-sends them.
        first = await self.http_upstream('relay')
        second = await self.http_upstream('relay')
        self.publish([first.url, second.url])
        server, address = await self.start()
        reader, writer = await self.http_client(
            address, b'CONNECT 127.0.0.1:%d HTTP/1.1\r\n\r\n' % self.target)
        self.assertIn(b' 200 ', await reader.readuntil(b'\r\n\r\n'))
        owner, other = (first, second) if first.connections else (second, first)
        before = (len(owner.requests), len(other.requests))
        writer.write(b'GET /t HTTP/1.1\r\n\r\n')
        await writer.drain()
        await asyncio.sleep(0.3)
        self.assertEqual((len(owner.requests), len(other.requests)), before,
                         'no second tunnel may be opened for bytes already in flight')
        self.assertEqual(server.gateway.pool.stats['replay_refused'], 0)
        self.assertIn(owner.targets[-1], (('connect', '127.0.0.1', self.target),))
        await shutdown(writer)


class RestingFallbackTests(GatewayCase):
    async def test_a_pool_where_every_proxy_rests_still_serves(self):
        # With a small pool of flaky public proxies every proxy reached two
        # failures within a minute, and the gateway then answered 502 instantly
        # for five minutes although some of them worked most of the time.
        up = await self.http_upstream('relay')
        self.publish([up.url])
        server, address = await self.start(max_failures=1, cooldown=300)
        pool = server.gateway.pool
        pool.outcome(up.url, 'handshake_failed')
        self.assertIn(up.url, pool.resting)
        self.assertEqual(pool.available(), [])
        self.assertEqual((await self.get(address, '/x')).status_code, 200)


class RacingConnectTests(GatewayCase):
    async def test_a_slow_loser_rests_instead_of_delaying_every_request(self):
        fast = 'http://11.0.0.1:80'
        slow = 'http://11.0.0.2:80'
        # Windows refuses about two seconds after the dial, when the second exit has just won: the
        # refusal and the cancellation can then meet, and it is still one failure.
        for refused in (False, True):
            with self.subTest(refused=refused):
                self.publish([fast, slow])
                server, _ = await self.start(max_failures=1)
                running = server.gateway
                running.stagger = 0.01

                async def tunnel(proxy, *_args):
                    if proxy == slow:
                        try:
                            await asyncio.Future()
                        except asyncio.CancelledError:
                            if refused:
                                raise ConnectionRefusedError from None
                            raise
                    return (None, None), None

                running._tunnel = tunnel
                with mock.patch.object(running.pool, '_choose', side_effect=lambda items, *_: max(items)):
                    lease, _stream = await running.connect('127.0.0.1', self.target)
                try:
                    self.assertEqual(lease.proxy, fast)
                    self.assertIn(slow, running.pool.resting)
                    self.assertEqual(running.pool.report(slow)['failed'], 1)
                finally:
                    lease.release()
                self.assertFalse(running.pool.active)

    async def test_simultaneous_failure_is_recorded_before_the_winner_returns(self):
        alive = 'http://11.0.0.1:80'
        dead = 'http://11.0.0.2:80'
        self.publish([alive, dead])
        server, _ = await self.start(max_failures=1)
        running = server.gateway
        running.stagger = 0
        ready = asyncio.Event()
        started = set()

        class Writer:
            def close(self):
                pass

        async def tunnel(proxy, *_args):
            started.add(proxy)
            if len(started) == 2:
                ready.set()
            await ready.wait()
            if proxy == dead:
                raise gateway.UpstreamError('closed')
            return (None, Writer()), None

        running._tunnel = tunnel
        real_wait = asyncio.wait

        async def wait_for_both(tasks, **options):
            # Deliver both finished tasks in one batch, the interleaving that
            # used to leave a failed proxy unrecorded on Windows.
            if len(tasks) == 2:
                options.update(timeout=None, return_when=asyncio.ALL_COMPLETED)
            return await real_wait(tasks, **options)

        with mock.patch.object(gateway.asyncio, 'wait', side_effect=wait_for_both):
            lease, _stream = await running.connect('127.0.0.1', self.target)
        try:
            self.assertEqual(lease.proxy, alive)
            self.assertIn(dead, running.pool.resting)
            self.assertEqual(running.pool.report(dead)['failed'], 1)
        finally:
            lease.release()


    async def test_failover_session_is_pinned_to_the_winning_tunnel(self):
        fast = 'http://11.0.0.1:80'
        slow = 'http://11.0.0.2:80'
        self.publish([fast, slow])
        server, _ = await self.start(sticky='failover')
        running = server.gateway
        running.stagger = 0

        async def tunnel(proxy, *_args):
            if proxy == slow:
                await asyncio.Future()
            return (None, None), None

        running._tunnel = tunnel
        lease, _stream = await running.connect('127.0.0.1', self.target, session='one')
        try:
            self.assertEqual(lease.proxy, fast)
            self.assertEqual(running.pool.sessions['one'][0], fast)
        finally:
            lease.release()
        self.assertFalse(running.pool.active)

    async def test_configured_strict_session_dials_only_one_proxy(self):
        proxies = ['http://11.0.0.1:80', 'http://11.0.0.2:80']
        self.publish(proxies)
        server, _ = await self.start(sticky='strict')
        running = server.gateway
        running.stagger = 0
        dialed = []

        async def tunnel(proxy, *_args):
            dialed.append(proxy)
            await asyncio.sleep(0.01)
            return (None, None), None

        running._tunnel = tunnel
        lease, _stream = await running.connect('127.0.0.1', self.target, session='strict')
        try:
            self.assertEqual(dialed, [lease.proxy])
            self.assertEqual(running.pool.sessions['strict'][0], lease.proxy)
        finally:
            lease.release()


if __name__ == '__main__':
    unittest.main()

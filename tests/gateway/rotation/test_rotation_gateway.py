"""Automatic exit change in the real gateway, over loopback exits only.

The live test needs an installed Mihomo core: set PROXY_WORKBENCH_TEST_CORE_DATA
to the data folder that holds it.
"""
import asyncio
import base64
import contextlib
import gzip
import json
import os
from pathlib import Path
import signal
import socket
import ssl
import struct
import subprocess
import unittest
from unittest import mock

from proxy_workbench.gateway import server as gateway
from proxy_workbench.gateway.rotation import automatic as rotation
from proxy_workbench.gateway.rotation.automatic import FixedPool, Policy, Rotation
from proxy_workbench.gateway.rotation.mobile import Result
from proxy_workbench.unblock.nodes.model import UnblockError
from tests.support.gateway_support import GatewayCase, shutdown

CORE = os.environ.get('PROXY_WORKBENCH_TEST_CORE_DATA')


def reply(status, body=b'', *headers):
    lines = [b'HTTP/1.1 %d X' % status, b'Content-Length: %d' % len(body), *headers, b'Connection: close']
    return b'\r\n'.join(lines) + b'\r\n\r\n' + body


class Exit:
    """One HTTP proxy with a scripted answer. It records every byte it was sent."""

    def __init__(self, answer):
        self.answer = answer
        self.requests, self.bodies, self.hellos = [], [], []
        self.port = None

    @property
    def url(self):
        return f'http://127.0.0.1:{self.port}'


def reset(writer):
    """End a connection with RST.

    The Windows loop shuts a socket down before it closes it, also in abort(), and then the other side
    reads an ordinary end. So the socket itself goes first, and the transport finds it closed.
    """
    link = writer.get_extra_info('socket')
    link.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('ii', 1, 0))
    link._sock.close()
    writer.transport.abort()


class RotationCase(GatewayCase):
    async def exit(self, answer=reply(200, b'fine')):
        up = Exit(answer)

        async def handler(reader, writer):
            try:
                head = await reader.readuntil(b'\r\n\r\n')
                up.requests.append(head)
                if head.startswith(b'CONNECT '):
                    writer.write(b'HTTP/1.1 200 OK\r\n\r\n')
                    await up.answer(up, reader, writer)
                else:
                    size = next((int(line.split(b':')[1]) for line in head.split(b'\r\n')
                                 if line.lower().startswith(b'content-length:')), 0)
                    up.bodies.append(await reader.readexactly(size))
                    if callable(up.answer):
                        await up.answer(up, reader, writer)
                    else:
                        writer.write(up.answer)
                        await writer.drain()
            except (OSError, asyncio.IncompleteReadError):
                pass
            finally:
                await shutdown(writer)

        up.port = await self.listen(handler)
        return up

    async def gate(self, exits, policy=None, *, pools=None, rotators=None, clock=None, **options):
        self.publish([up.url for up in exits])
        if policy is not None:
            options['rotation'] = Rotation(policy if isinstance(policy, Policy) else Policy(**policy), pools=pools,
                                           rotators=rotators, **({'clock': clock} if clock else {}))
        self.server, self.address = await self.start(**options)
        self.gateway = self.server.gateway
        self.pool = self.gateway.pool
        return self.gateway

    async def ask(self, method=b'GET', host=b'site.example', body=b'', user=None, extra=b''):
        auth = b'Proxy-Authorization: Basic %s\r\n' % base64.b64encode(user) if user else b''
        size = b'Content-Length: %d\r\n' % len(body) if body else b''
        return await self.raw(b'%s http://%s/page HTTP/1.1\r\nHost: %s\r\n%s%s%s\r\n%s'
                              % (method, host, host, auth, size, extra, body))

    async def raw(self, data):
        name, _, port = self.address.rpartition(':')
        reader, writer = await asyncio.open_connection(name, int(port))
        writer.write(data)
        try:
            return await asyncio.wait_for(reader.read(), 5)
        finally:
            await shutdown(writer)

    def prefer(self, up):
        return mock.patch.object(self.pool, '_choose', side_effect=lambda items, *_: (
            up.url if up.url in items else items[0]))

    async def settled(self):
        """Every slot is free and every exchange has ended exactly once."""
        self.assertTrue(await self.wait_for(lambda: not self.gateway.tasks))
        self.assertEqual(self.pool.active, {})
        counts = self.gateway._traffic.billing_counts()
        self.assertTrue(counts['verified'], counts)

    def used(self, *exits):
        return [len(up.requests) for up in exits]


class HttpTests(RotationCase):
    async def test_a_refused_get_reaches_the_client_only_from_the_next_exit(self):
        bad, good = await self.exit(reply(403, b'blocked')), await self.exit()
        gate = await self.gate([bad, good], {})
        with mock.patch.object(self.pool, '_choose', side_effect=lambda items, *_: sorted(
                items, key=lambda proxy: proxy != bad.url)[0]):
            self.assertEqual(await self.ask(), reply(200, b'fine'))
            self.assertEqual(self.used(bad, good), [1, 1])
            self.assertEqual(bad.requests[0].split(b'\r\n')[0], good.requests[0].split(b'\r\n')[0])
            # The pair rests, although the pool itself would choose the same exit again.
            self.assertEqual(await self.ask(), reply(200, b'fine'))
            self.assertEqual(self.used(bad, good), [1, 2])
            # Another site has not refused it.
            self.assertIn(b' 200 ', await self.ask(host=b'other.example'))
            self.assertEqual(self.used(bad, good), [2, 3])
        state = gate.rotation.snapshot()
        self.assertEqual((state['switches'], state['causes'], state['refusals']),
                         (2, {'status_403': 2}, {'status_403': 2}))
        self.assertEqual(state['tiers'], {'public': dict(state='ready', connections=5, refused=2)})
        self.assertEqual(state['resting'], 2)
        self.assertNotIn('example', json.dumps(state))
        self.assertEqual(self.pool.resting, {}, 'a site refusal must not rest the exit for everybody')
        rows = {row['proxy']: row for row in gate.traffic_snapshot(include_proxies=True)['proxies']}
        self.assertEqual((rows[bad.url]['requests'], rows[bad.url]['errors']), (2, 2))
        self.assertEqual((rows[good.url]['requests'], rows[good.url]['errors']), (3, 0))
        self.assertEqual(gate.traffic_snapshot()['total']['requests'], 3)
        await self.settled()

    async def test_a_post_is_never_repeated_but_the_next_request_moves(self):
        exits = [await self.exit(reply(403, b'no')) for _ in range(2)]
        await self.gate(exits, {})
        self.assertTrue((await self.ask(b'POST', body=b'pay=1')).endswith(b'no'))
        self.assertEqual(sorted(self.used(*exits)), [0, 1])
        used = max(exits, key=lambda up: len(up.requests))
        self.assertEqual(used.bodies, [b'pay=1'])
        other = min(exits, key=lambda up: len(up.requests))
        with mock.patch.object(self.pool, '_choose', side_effect=lambda items, *_: (
                used.url if used.url in items else items[0])):
            await self.ask(b'POST', body=b'pay=2')
        self.assertEqual((used.bodies, other.bodies), ([b'pay=1'], [b'pay=2']))
        await self.settled()

    async def test_a_get_with_a_body_is_not_repeated(self):
        exits = [await self.exit(reply(403)) for _ in range(2)]
        await self.gate(exits, {})
        self.assertIn(b' 403 ', await self.ask(body=b'query'))
        self.assertEqual(sorted(self.used(*exits)), [0, 1])

    async def test_the_number_of_switches_is_bounded_and_the_last_answer_is_whole(self):
        exits = [await self.exit(reply(429, b'n%d' % index * 5000)) for index in range(4)]
        gate = await self.gate(exits, dict(max_switches=2))
        answer = await self.ask()
        self.assertEqual(sum(self.used(*exits)), 3)
        self.assertIn(answer, [up.answer for up in exits])
        self.assertEqual(gate.rotation.snapshot()['switches'], 2)
        await self.settled()

    async def test_without_another_exit_the_refusal_is_delivered(self):
        up = await self.exit(reply(403, b'only one'))
        gate = await self.gate([up], {})
        for _ in range(2):  # A cooled pair is still better than no answer at all.
            self.assertEqual(await self.ask(), reply(403, b'only one'))
        self.assertEqual((self.used(up), gate.rotation.snapshot()['switches']), ([2], 0))
        await self.settled()

    async def test_retry_after_keeps_every_exit_away_from_the_site(self):
        up = await self.exit(reply(429, b'slow', b'Retry-After: 120'))
        now = [1000.0]
        await self.gate([up], dict(cooldown=5), clock=lambda: now[0])
        self.assertTrue((await self.ask()).endswith(b'slow'))
        now[0] += 60  # Past the policy pause, inside the one the site asked for.
        answer = await self.ask()
        self.assertTrue(answer.startswith(b'HTTP/1.1 429 '))
        self.assertIn(b'\r\nRetry-After: 60\r\n', answer)
        self.assertEqual(self.used(up), [1])
        granted, _, writer = await self.socks_client(self.address, target_host='site.example', target_port=80)
        self.assertFalse(granted)
        self.assertIn(b' 429 ', await self.ask(host=b'site.example.'))
        self.assertEqual(self.used(up), [1])
        now[0] += 61
        self.assertTrue((await self.ask()).endswith(b'slow'))
        self.assertEqual(self.used(up), [2])
        await self.settled()

    async def test_retry_after_can_be_ignored_on_request(self):
        up = await self.exit(reply(429, b'slow', b'Retry-After: 120'))
        await self.gate([up], dict(respect_retry_after=False))
        for _ in range(2):
            self.assertTrue((await self.ask()).endswith(b'slow'))
        self.assertEqual(self.used(up), [2])

    async def test_an_exit_that_closes_without_an_answer_is_replaced(self):
        for method, switched in ((b'GET', True), (b'POST', False)):
            with self.subTest(method):
                bad, good = await self.exit(b''), await self.exit()
                await self.gate([bad, good], {})
                with mock.patch.object(self.pool, '_choose', side_effect=lambda items, *_: (
                        bad.url if bad.url in items else items[0])):
                    answer = await self.ask(method)
                self.assertEqual(answer.startswith(b'HTTP/1.1 200' if switched else b'HTTP/1.1 502'), True, answer)
                self.assertEqual(self.used(bad, good), [1, int(switched)])
                await self.settled()

    async def test_an_empty_502_of_a_local_core_is_a_dead_route(self):
        for answer, policy, method, moved in (
                (reply(502), {}, b'GET', True), (reply(504), {}, b'HEAD', True), (reply(502), {}, b'POST', False),
                (reply(502), dict(on_connect_error=False), b'GET', False), (reply(502, b'down'), {}, b'GET', False),
                (reply(502, b'', b'Date: Tue, 22 Dec 2026 12:00:00 GMT'), {}, b'GET', False)):
            with self.subTest(answer=answer[:12], policy=policy, method=method):
                core, good = await self.exit(answer), await self.exit()
                gate = await self.gate([core, good], policy)
                with self.prefer(core):
                    self.assertEqual((await self.ask(method)).split(b' ')[1], b'200' if moved else answer.split(b' ')[1])
                refused = answer in (reply(502), reply(504)) and not policy     # A POST is not repeated, but it counts.
                self.assertEqual(gate.rotation.snapshot()['refusals'], {'connect_error': 1} if refused else {})
                await self.settled()

    async def test_connect_errors_can_be_left_alone(self):
        bad, good = await self.exit(b''), await self.exit()
        gate = await self.gate([bad, good], dict(on_connect_error=False))
        with mock.patch.object(self.pool, '_choose', return_value=bad.url):
            self.assertIn(b' 502 ', await self.ask())
        self.assertEqual(self.used(bad, good), [1, 0])
        self.assertEqual(gate.rotation.snapshot()['refusals'], {})

    async def test_interim_answers_seal_the_request(self):
        async def early(up, reader, writer):
            writer.write(b'HTTP/1.1 103 Early Hints\r\nLink: </a.css>\r\n\r\n')
            await writer.drain()
            writer.write(reply(403, b'late'))

        bad, good = await self.exit(early), await self.exit()
        await self.gate([bad, good], {})
        with mock.patch.object(self.pool, '_choose', return_value=bad.url):
            answer = await self.ask()
        self.assertTrue(answer.startswith(b'HTTP/1.1 103 ') and answer.endswith(b'late'), answer)
        self.assertEqual(self.used(bad, good), [1, 0])

    async def test_a_marked_page_is_a_refusal_in_any_encoding(self):
        page = 'Доступ ограничен. Введите символы с картинки'
        packed = gzip.compress(page.encode('cp1251'))
        chunks = b''.join(b'%x\r\n%s\r\n' % (len(packed[at:at + 9]), packed[at:at + 9])
                          for at in range(0, len(packed), 9)) + b'0\r\n\r\n'
        for name, answer in {
            'plain': reply(200, page.encode()),
            'cp1251': reply(200, page.encode('cp1251'), b'Content-Type: text/html; charset=windows-1251'),
            'undeclared': reply(200, page.encode('cp1251')),
            'chunked gzip': b'HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\nContent-Encoding: gzip\r\n\r\n' + chunks,
        }.items():
            with self.subTest(name):
                bad, good = await self.exit(answer), await self.exit()
                gate = await self.gate([bad, good], dict(on_text=('ДОСТУП ограничен',)))
                with mock.patch.object(self.pool, '_choose', side_effect=lambda items, *_: (
                        bad.url if bad.url in items else items[0])):
                    self.assertEqual(await self.ask(), reply(200, b'fine'))
                self.assertEqual(gate.rotation.snapshot()['causes'], {'text': 1})

    async def test_a_clean_page_is_delivered_byte_for_byte(self):
        body = os.urandom(200_000)
        up = await self.exit(reply(200, body, b'Content-Type: text/plain'))
        await self.gate([up], dict(on_text=('captcha',)))
        self.assertEqual(await self.ask(), up.answer)
        # The mark lies beyond the part that a policy may read.
        up.answer = reply(200, b'x' * 70_000 + b'captcha')
        self.assertEqual(await self.ask(), up.answer)

    async def test_a_hostile_page_reaches_the_client_as_it_is(self):
        up = await self.exit()
        await self.gate([up], dict(on_text=('captcha',)))
        for headers in ((b'Content-Type: text/html; charset=idna',), (b'Retry-After: Mon, 1 Jan %s 00:00 GMT' % (b'9' * 20),)):
            up.answer = reply(200, b'text', *headers)
            self.assertEqual(await self.ask(), up.answer)
        up.answer = b'HTTP/1.1 200 X\r\nContent-Length: %s\r\nConnection: close\r\n\r\ntext' % (b'9' * 5000)
        self.assertEqual(await self.ask(), up.answer)

    async def test_a_slow_page_is_not_held_back(self):
        release = asyncio.Event()

        async def slow(up, reader, writer):
            writer.write(b'HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\n\r\nfirst ')
            await release.wait()
            writer.write(b'second')

        up = await self.exit(slow)
        await self.gate([up], dict(on_text=('captcha',)))
        with mock.patch('proxy_workbench.gateway.relay.TEXT_SECONDS', 0.05):
            asking = asyncio.ensure_future(self.ask())
            await asyncio.sleep(0.15)
            release.set()
            self.assertTrue((await asking).endswith(b'\r\n\r\nfirst second'))

    async def test_only_named_sites_are_covered(self):
        bad, good = await self.exit(reply(403, b'no')), await self.exit()
        gate = await self.gate([bad, good], dict(hosts=('*.site.example', 'exact.example')))
        with mock.patch.object(self.pool, '_choose', side_effect=lambda items, *_: (
                bad.url if bad.url in items else items[0])):
            self.assertIn(b' 403 ', await self.ask(host=b'site.example'))
            self.assertIn(b' 200 ', await self.ask(host=b'www.site.example'))
            self.assertIn(b' 200 ', await self.ask(host=b'exact.example'))
        self.assertEqual(gate.rotation.snapshot()['tiers']['public']['connections'], 4)

    async def test_a_dead_exit_rests_for_the_site(self):
        dead, good = await self.dead_upstream('http'), await self.exit()
        gate = await self.gate([dead, good], {})
        with mock.patch.object(self.pool, '_choose', side_effect=lambda items, *_: (
                dead.url if dead.url in items else items[0])):
            self.assertIn(b' 200 ', await self.ask())
        state = gate.rotation.snapshot()
        self.assertEqual((state['causes'], state['refusals']), ({'connect_error': 1}, {'connect_error': 1}))

    async def test_an_exit_that_connects_too_slowly_rests_for_the_site(self):
        # The same dead exit on Windows, where a refused connection is repeated for two seconds.
        for policy, dials in (({}, 1), (dict(on_connect_error=False), 1)):
            with self.subTest(policy=policy):
                dead, good, dialled = await self.dead_upstream('http'), await self.exit(), []
                gate = await self.gate([dead, good], policy)
                real, gate.stagger = gate._tunnel, .05

                async def tunnel(proxy, *args, **options):
                    if proxy == dead.url:
                        dialled.append(proxy)
                        await asyncio.sleep(30)
                    return await real(proxy, *args, **options)

                with self.prefer(dead), mock.patch.object(gate, '_tunnel', tunnel):
                    for _ in range(2):
                        self.assertIn(b' 200 ', await self.ask())
                self.assertEqual(len(dialled), dials, 'only the first request waits for it')
                state, counted = gate.rotation.snapshot(), {} if policy else {'connect_error': 1}
                self.assertEqual(state['refusals'], counted)
                self.assertEqual(self.pool.report(dead.url)['failed'], dials)
                await self.settled()

    async def test_a_client_that_leaves_during_a_switch_releases_everything(self):
        entered = asyncio.Event()

        bad, hung = await self.exit(reply(403)), await self.exit()
        gate = await self.gate([bad, hung], {})
        with mock.patch.object(self.pool, '_choose', side_effect=lambda items, *_: (
                bad.url if bad.url in items else items[0])):
            real = gate._tunnel

            async def slow(proxy, *args, **options):
                if proxy == hung.url:
                    entered.set()
                    await asyncio.sleep(30)
                return await real(proxy, *args, **options)

            with mock.patch.object(gate, '_tunnel', slow):
                asking = asyncio.ensure_future(self.ask())
                await asyncio.wait_for(entered.wait(), 5)
                self.assertEqual(sum(self.pool.active.values()), 2)
                for task in list(gate.tasks):
                    task.cancel()
                self.assertEqual(await asking, b'')
        await self.settled()

    async def test_a_secured_exit_is_released_when_the_relay_is_cancelled(self):
        bad, good = await self.exit(reply(403)), await self.exit()
        gate = await self.gate([bad, good], {})
        real = gate._replace_exit

        async def cancelled(*args):
            self.assertTrue(await real(*args))
            self.assertEqual(sum(self.pool.active.values()), 2)
            raise asyncio.CancelledError

        with (mock.patch.object(gate, '_replace_exit', cancelled),
              mock.patch.object(self.pool, '_choose', side_effect=lambda items, *_: (
                  bad.url if bad.url in items else items[0]))):
            self.assertEqual(await self.ask(), b'')
        self.assertEqual(self.used(bad, good), [1, 0])
        await self.settled()


class TierTests(RotationCase):
    LOGIN = b'Proxy-Authorization: Basic ' + base64.b64encode(b'me:s3cret-word')

    async def test_a_personal_exit_answers_when_public_ones_are_refused(self):
        public = [await self.exit(reply(403)) for _ in range(3)]
        personal = await self.exit()
        pool = FixedPool(self.home, [f'http://me:s3cret-word@127.0.0.1:{personal.port}'])
        gate = await self.gate(public, dict(tiers=('public', 'personal')), pools={'personal': pool})
        self.assertEqual(await self.ask(), reply(200, b'fine'))
        self.assertEqual((sum(self.used(*public)), self.used(personal)), (2, [1]))
        self.assertIn(self.LOGIN, personal.requests[0])
        self.assertFalse(any(b'Authorization' in head for up in public for head in up.requests))
        # The site has shown that public exits do not work, so they are not tried again at once.
        self.assertIn(b' 200 ', await self.ask())
        self.assertEqual((sum(self.used(*public)), self.used(personal)), (2, [2]))
        state = json.dumps([gate.state(), gate.traffic_snapshot(include_proxies=True), repr(pool.source_rows)])
        self.assertNotIn('s3cret-word', state)
        self.assertNotIn(str(personal.port), json.dumps(gate.traffic_snapshot(include_proxies=True)))
        self.assertEqual(gate.rotation.snapshot()['tiers'], {
            'public': dict(state='ready', connections=2, refused=2),
            'personal': dict(state='ready', connections=2, refused=0)})
        self.assertEqual(pool.active, {})
        await self.settled()

    async def test_an_empty_public_pool_falls_through_and_uncovered_sites_do_not(self):
        dead, personal = await self.dead_upstream('http'), await self.exit()
        pool = FixedPool(self.home, [personal.url])
        await self.gate([dead], dict(hosts=('site.example',), tiers=('public', 'personal')), pools={'personal': pool})
        self.assertIn(b' 200 ', await self.ask())
        self.assertIn(b' 502 ', await self.ask(host=b'other.example'))
        self.assertEqual(self.used(personal), [1])

    async def test_a_session_does_not_return_to_a_lower_tier(self):
        public, personal = await self.exit(reply(403)), await self.exit()
        pool = FixedPool(self.home, [personal.url])
        await self.gate([public], dict(tiers=('public', 'personal')), pools={'personal': pool})
        self.assertIn(b' 200 ', await self.ask(user=b'session-c3:'))
        public.answer = reply(200, b'public')
        self.assertTrue((await self.ask(host=b'other.example', user=b'session-c3:')).endswith(b'fine'))
        self.assertTrue((await self.ask(host=b'other.example')).endswith(b'public'))

    async def test_a_client_filter_also_limits_other_tiers(self):
        public, personal = await self.exit(reply(403)), await self.exit()
        pool = FixedPool(self.home, [dict(proxy=personal.url, country='nl')])
        self.publish([public.url], country='DE')
        await self.gate([], dict(tiers=('personal',)), pools={'personal': pool})
        self.assertIn(b' 200 ', await self.ask(user=b'country-nl:'))
        self.assertIn(b' 502 ', await self.ask(user=b'country-de:'))
        self.assertIn(b' 502 ', await self.ask(user=b'anonymity-elite:'))
        self.assertEqual(self.used(personal), [1])

    async def test_the_paid_tier_needs_a_budget(self):
        public, paid = await self.exit(reply(403)), await self.exit()
        pool = FixedPool(self.home, [paid.url])
        gate = await self.gate([public], dict(tiers=('public', 'paid')), pools={'paid': pool})
        self.assertIn(b' 403 ', await self.ask())
        self.assertEqual(self.used(paid), [0])
        self.assertEqual(gate.rotation.snapshot()['tiers']['paid']['state'], 'no_budget')

    async def test_a_request_budget_survives_a_restart(self):
        public, paid = await self.exit(reply(403, b'public')), await self.exit()
        policy = Policy(tiers=('public', 'paid'), budget=rotation.Budget(requests=2))
        for expected in (b'fine', b'fine', b'public'):
            gate = await self.gate([public], policy, pools={'paid': FixedPool(self.home, [paid.url])})
            self.assertTrue((await self.ask()).endswith(expected))
            await self.settled()
            state = gate.rotation.snapshot()
            await gate.shutdown(0)
            rotation._usages.clear()  # The next process has only the file.
        self.assertEqual(self.used(paid), [2])
        self.assertEqual((state['tiers']['paid']['state'], state['budget']['used_requests']), ('spent', 2))
        path = self.home / rotation.LEDGER_FILE
        if os.name == 'posix':
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual([item.name for item in self.home.glob('.*budget*')], [])

    async def test_two_listeners_share_one_paid_allowance(self):
        paid = await self.exit()
        policy = Policy(tiers=('paid',), budget=rotation.Budget(requests=3))
        addresses = []
        for _ in range(2):
            await self.gate([], policy, pools={'paid': FixedPool(self.home, [paid.url])})
            addresses.append(self.address)
        answers = []
        for self.address in addresses * 3:
            answers.append(b' 200 ' in await self.ask())
        self.assertEqual((answers, self.used(paid)), ([True, True, True, False, False, False], [3]))

    async def test_an_old_paid_connection_counts_after_the_policy_is_replaced(self):
        finish = asyncio.Event()

        async def slow(up, reader, writer):
            writer.write(b'HTTP/1.1 200 OK\r\n\r\n')
            await finish.wait()
            writer.write(bytes(300_000))

        paid = await self.exit(slow)
        policy = Policy(tiers=('paid',), budget=rotation.Budget(megabytes=1))

        def fresh():
            return Rotation(policy, pools={'paid': FixedPool(self.home, [paid.url])})

        gate = await self.gate([])
        gate.set_rotation(fresh())
        asking = asyncio.ensure_future(self.ask())
        self.assertTrue(await self.wait_for(lambda: gate.streams))
        gate.set_rotation(None)
        gate.set_rotation(fresh())
        finish.set()
        self.assertGreater(len(await asking), 300_000)
        self.assertGreater(gate.rotation.snapshot()['budget']['used_bytes'], 300_000)

    async def test_another_login_of_the_same_address_is_the_next_exit(self):
        async def by_login(up, reader, writer):
            refused = base64.b64encode(b'sess-1:word') in up.requests[-1]
            writer.write(reply(403) if refused else reply(200, b'second login'))

        up = await self.exit(by_login)
        pool = FixedPool(self.home, [f'http://sess-{index}:word@127.0.0.1:{up.port}' for index in (1, 2)])
        gate = await self.gate([], dict(tiers=('personal',)), pools={'personal': pool})
        with mock.patch.object(pool, '_choose', side_effect=lambda items, *_: items[0]):
            for _ in range(2):
                self.assertTrue((await self.ask()).endswith(b'second login'))
        self.assertEqual((self.used(up), gate.rotation.snapshot()['switches']), ([3], 1))
        await self.settled()

    async def test_a_traffic_budget_stops_an_open_paid_download(self):
        async def endless(up, reader, writer):
            writer.write(b'HTTP/1.1 200 OK\r\n\r\n')
            while True:
                writer.write(bytes(65536))
                await writer.drain()

        paid = await self.exit(endless)
        gate = await self.gate([], dict(tiers=('paid',), budget=rotation.Budget(megabytes=1)),
                               pools={'paid': FixedPool(self.home, [paid.url])})
        size = len(await self.ask())
        self.assertGreater(size, 900_000)
        self.assertLess(size, 1_000_000 + 2 * 65536)
        self.assertTrue(gate.rotation.snapshot()['budget']['exhausted'])
        self.assertIn(b' 502 ', await self.ask())
        self.assertEqual(self.used(paid), [1])
        await self.settled()

    async def test_a_mobile_exit_gets_a_new_address_and_returns(self):
        up = await self.exit(reply(403, b'old address'))
        calls = []

        class Rotator:
            async def rotate(self):
                calls.append(1)
                up.answer = reply(200, b'new address')
                return Result('changed', '192.0.2.1', '192.0.2.2')

        spare = await self.exit(reply(403, b'spare'))
        gate = await self.gate([up, spare], dict(max_switches=1), rotators={up.url: Rotator()})
        self.assertIn(b' 403 ', await self.ask())
        self.assertTrue(await self.wait_for(lambda: gate.rotation.snapshot()['renewals'] == {'changed': 1}))
        self.assertTrue((await self.ask()).endswith(b'new address'))
        self.assertEqual(calls, [1])
        # A change made by a button or a schedule clears the same rests.
        up.answer = reply(403)
        gate.rotation.rotators.clear()
        await self.ask()
        key = gate.rotation._digest('site.example')
        self.assertIn(up.url, gate.rotation.held(key))
        gate.rotation.renewed(up.url.replace('http://', 'HTTP://me:word@'))
        self.assertNotIn(up.url, gate.rotation.held(key))
        with self.assertRaises(UnblockError):
            gate.rotation.renewed('no address')

    async def test_a_removed_policy_does_not_use_the_mobile_link(self):
        finish = asyncio.Event()

        async def slow(up, reader, writer):
            await finish.wait()
            writer.write(reply(403))

        up, rotator = await self.exit(slow), mock.Mock()
        gate = await self.gate([up], {}, rotators={up.url.replace('//', '//me:word@'): rotator})
        self.assertEqual(list(gate.rotation.rotators), [up.url])
        asking = asyncio.ensure_future(self.ask())
        self.assertTrue(await self.wait_for(lambda: up.requests))
        gate.set_rotation(None)
        finish.set()
        self.assertIn(b' 403 ', await asking)
        rotator.rotate.assert_not_called()


class TunnelTests(RotationCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.certificate = self.home / 'site.pem'
        make_certificate(self.certificate)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(self.certificate)

        async def serve(reader, writer):
            with contextlib.suppress(OSError, asyncio.IncompleteReadError, ssl.SSLError):
                await reader.readuntil(b'\r\n\r\n')
                writer.write(reply(200, b'over tls'))
                await writer.drain()
            await shutdown(writer)

        self.tls_port = await self.listen(serve, ssl=context)
        self.trust = ssl.create_default_context(cafile=str(self.certificate))

    async def cut(self, up, reader, writer):
        up.hellos.append(await reader.read(65536))

    async def reset(self, up, reader, writer):
        up.hellos.append(await reader.read(65536))
        reset(writer)

    async def hole(self, up, reader, writer):
        up.hellos.append(await reader.read(65536))
        await reader.read()

    async def serve(self, up, reader, writer):
        hello = await reader.read(65536)
        up.hellos.append(hello)
        site = await asyncio.open_connection('127.0.0.1', self.tls_port)
        try:
            site[1].write(hello)
            await asyncio.gather(gateway.pipe(reader, site[1], 5), gateway.pipe(site[0], writer, 5),
                                 return_exceptions=True)
        finally:
            await shutdown(site[1])

    async def browse(self, user=None):
        """A real TLS client over CONNECT. It knows nothing about a changed exit."""
        name, _, port = self.address.rpartition(':')
        reader, writer = await asyncio.open_connection(name, int(port))
        try:
            writer.write(b'CONNECT site.example:443 HTTP/1.1\r\n\r\n')
            self.assertIn(b' 200 ', await reader.readuntil(b'\r\n\r\n'))
            await writer.start_tls(self.trust, server_hostname='site.example')
            writer.write(b'GET / HTTP/1.1\r\n\r\n')
            return await asyncio.wait_for(reader.read(), 5)
        finally:
            writer.transport.abort()

    async def test_a_cut_reset_or_silent_hello_goes_to_the_next_exit(self):
        for behaviour in (self.cut, self.reset, self.hole):
            with self.subTest(behaviour.__name__):
                bad, good = await self.exit(behaviour), await self.exit(self.serve)
                # The good exit has the same time for its handshake, also on a busy computer.
                gate = await self.gate([bad, good], {}, response_timeout=0.8)
                with self.prefer(bad):
                    self.assertTrue((await self.browse()).endswith(b'over tls'))
                    self.assertEqual(bad.hellos, good.hellos, 'the very same hello, once per exit')
                    self.assertEqual(gate.rotation.snapshot()['causes'], {'tls_error': 1})
                    self.assertTrue((await self.browse()).endswith(b'over tls'))
                self.assertEqual(self.used(bad, good), [1, 2])
                await self.settled()

    async def early(self, up, reader, writer):
        """A local core accepts every tunnel and closes it when the route turns out to be dead."""

    async def early_reset(self, up, reader, writer):
        await writer.drain()
        await asyncio.sleep(.05)        # A reset may overtake the answer to CONNECT.
        reset(writer)

    async def test_a_tunnel_closed_before_the_client_spoke_is_replaced(self):
        for behaviour in (self.early, self.early_reset):
            for policy, moved in (({}, True), (dict(on_connect_error=False), False)):
                with self.subTest(behaviour.__name__, moved=moved):
                    bad, good = await self.exit(behaviour), await self.exit(self.serve)
                    gate = await self.gate([bad, good], policy)
                    name, _, port = self.address.rpartition(':')
                    with self.prefer(bad):
                        reader, writer = await asyncio.open_connection(name, int(port))
                        writer.write(b'CONNECT site.example:443 HTTP/1.1\r\n\r\n')
                        await reader.readuntil(b'\r\n\r\n')
                        if moved:
                            self.assertTrue(await self.wait_for(lambda: good.requests))
                            await writer.start_tls(self.trust, server_hostname='site.example')
                            writer.write(b'GET / HTTP/1.1\r\n\r\n')
                            self.assertTrue((await asyncio.wait_for(reader.read(), 5)).endswith(b'over tls'))
                            self.assertTrue((await self.browse()).endswith(b'over tls'), 'the pair rests now')
                        else:
                            self.assertEqual(await asyncio.wait_for(reader.read(), 5), b'')
                            self.assertEqual(self.pool.stats['closed_idle'], behaviour == self.early_reset)
                        writer.transport.abort()
                    self.assertEqual(self.used(bad, good), [1, 2 * moved])
                    self.assertEqual(gate.rotation.snapshot()['causes'], {'tls_error': 1} if moved else {})
                    self.assertEqual(self.pool.report(bad.url)['failed'], 0, 'only the pair rests')
                    await self.settled()

    async def test_an_idle_tunnel_closed_later_is_not_a_refusal(self):
        up, spare = await self.exit(self.early), await self.exit(self.early)
        gate = await self.gate([up, spare], {})
        with mock.patch.object(rotation, 'EARLY_CLOSE', 0):
            self.assertEqual(await self.raw(b'CONNECT site.example:443 HTTP/1.1\r\n\r\n'),
                             b'HTTP/1.1 200 Connection established\r\n\r\n')
        self.assertEqual((sorted(self.used(up, spare)), gate.rotation.snapshot()['refusals']), ([0, 1], {}))

    async def test_rotate_can_end_the_tunnels_that_a_browser_would_go_on_using(self):
        async def echo(up, reader, writer):
            await gateway.pipe(reader, writer, 5)

        gate = await self.gate([await self.exit(echo) for _ in range(3)], {})
        name, _, port = self.address.rpartition(':')
        clients = {}
        for host, user in ((b'site.example', b''), (b'other.example', b''), (b'other.example', b'session-a1:')):
            reader, writer = await asyncio.open_connection(name, int(port))
            writer.write(b'CONNECT %s:443 HTTP/1.1\r\nProxy-Authorization: Basic %s\r\n\r\nping'
                         % (host, base64.b64encode(user)))
            await reader.readuntil(b'\r\n\r\n')
            self.assertEqual(await reader.readexactly(4), b'ping')
            clients[host, user] = reader, writer

        async def alive():
            result = []
            for reader, writer in clients.values():
                with contextlib.suppress(OSError, asyncio.IncompleteReadError):
                    writer.write(b'ping')
                    result.append(await asyncio.wait_for(reader.readexactly(4), 5))
                    continue
                result.append(None)
            return [value == b'ping' for value in result]

        self.assertEqual(gate.rotate('site.example'), dict(rotated=True, sessions=0, sites=1))
        self.assertEqual(await alive(), [True, True, True], 'nothing is closed without a request')
        self.assertEqual(gate.rotate('SITE.example.', close=True)['closed'], 1)
        self.assertEqual(await alive(), [False, True, True])
        answer = await self.raw(b'POST /rotate HTTP/1.1\r\nContent-Length: 29\r\n\r\n{"session":"a1","close":true}')
        self.assertEqual(json.loads(answer.partition(b'\r\n\r\n')[2]),
                         dict(rotated=True, sessions=1, sites=0, closed=1))
        self.assertEqual(await alive(), [False, True, False])
        self.assertEqual(gate.rotate(close=True)['closed'], 1)
        self.assertEqual(await alive(), [False] * 3)
        for _, writer in clients.values():
            await shutdown(writer)
        await self.settled()

    async def test_a_tunnel_opened_early_can_still_move(self):
        bad, good = await self.exit(self.cut), await self.exit(self.serve)
        gate = await self.gate([bad, good], {})
        name, _, port = self.address.rpartition(':')
        reader, writer = await asyncio.open_connection(name, int(port))
        with self.prefer(bad):
            writer.write(b'CONNECT site.example:443 HTTP/1.1\r\n\r\n')
            await reader.readuntil(b'\r\n\r\n')
            self.assertTrue(await self.wait_for(lambda: gate.streams))
            for lease in gate.streams.values():
                lease.attempt.deadline = 0  # The time allowed for the first connection is long over.
            await writer.start_tls(self.trust, server_hostname='site.example')
        writer.write(b'GET / HTTP/1.1\r\n\r\n')
        self.assertTrue((await asyncio.wait_for(reader.read(), 5)).endswith(b'over tls'))
        writer.transport.abort()

    async def test_cancelled_test_tunnel_closes_both_ends(self):
        started = asyncio.Event()

        async def pending(*args):
            started.set()
            await asyncio.Event().wait()

        with mock.patch.object(self, 'listen', return_value=1234) as listen:
            await self.exit(self.serve)
        handler = listen.call_args.args[0]
        reader = mock.AsyncMock()
        reader.readuntil.return_value = b'CONNECT site.example:443 HTTP/1.1\r\n\r\n'
        reader.read.return_value = b'hello'
        client, site = (mock.Mock(wait_closed=mock.AsyncMock()) for _ in range(2))
        with (mock.patch.object(asyncio, 'open_connection', return_value=(reader, site)),
              mock.patch.object(gateway, 'pipe', pending)):
            task = asyncio.create_task(handler(reader, client))
            await asyncio.wait_for(started.wait(), 5)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
        site.close.assert_called_once()
        client.close.assert_called_once()

    async def test_a_socks_client_gets_the_same_switch(self):
        bad, good = await self.exit(self.cut), await self.exit(self.serve)
        await self.gate([bad, good], {})
        with self.prefer(bad):
            granted, reader, writer = await self.socks_client(self.address, target_host='site.example', target_port=443)
            self.assertTrue(granted)
            await writer.start_tls(self.trust, server_hostname='site.example')
        writer.write(b'GET / HTTP/1.1\r\n\r\n')
        self.assertTrue((await asyncio.wait_for(reader.read(), 5)).endswith(b'over tls'))
        self.assertEqual(self.used(bad, good), [1, 1])

    async def test_a_client_that_hangs_up_does_not_blame_the_exit(self):
        up, spare = await self.exit(self.hole), await self.exit(self.hole)
        gate = await self.gate([up, spare], {}, response_timeout=0.1)
        name, _, port = self.address.rpartition(':')
        _, writer = await asyncio.open_connection(name, int(port))
        writer.write(b'CONNECT site.example:443 HTTP/1.1\r\n\r\nabc')
        await self.wait_for(lambda: up.hellos or spare.hellos)
        writer.transport.abort()
        await self.settled()
        self.assertEqual(gate.rotation.snapshot()['refusals'], {})
        self.assertEqual(sorted(self.used(up, spare)), [0, 1])

    async def test_a_hello_of_a_client_that_left_is_not_repeated(self):
        async def after(up, reader, writer):
            up.hellos.append(await reader.read())
            await self.reset(up, reader, writer)

        up, spare = await self.exit(after), await self.exit(after)
        gate = await self.gate([up, spare], {})
        outgoing = ssl.MemoryBIO()
        with self.assertRaises(ssl.SSLWantReadError):
            self.trust.wrap_bio(ssl.MemoryBIO(), outgoing, server_hostname='site.example').do_handshake()
        name, _, port = self.address.rpartition(':')
        reader, writer = await asyncio.open_connection(name, int(port))
        writer.write(b'CONNECT site.example:443 HTTP/1.1\r\n\r\n' + outgoing.read())
        writer.write_eof()
        with contextlib.suppress(OSError):
            await asyncio.wait_for(reader.read(), 5)
        await shutdown(writer)
        self.assertEqual(sorted(self.used(up, spare)), [0, 1])
        self.assertEqual(gate.rotation.snapshot()['refusals'], {})
        await self.settled()

    async def test_every_exit_cut_ends_the_tunnel_after_the_allowed_switches(self):
        exits = [await self.exit(self.cut) for _ in range(4)]
        await self.gate(exits, dict(max_switches=2))
        with self.assertRaises((OSError, ssl.SSLError)):
            await self.browse()
        self.assertEqual(sum(self.used(*exits)), 3)
        await self.settled()

    async def test_an_unknown_first_message_is_never_repeated(self):
        bad, good = await self.exit(self.cut), await self.exit(self.cut)
        gate = await self.gate([bad, good], {})
        with self.prefer(bad):
            answer = await self.raw(b'CONNECT site.example:443 HTTP/1.1\r\n\r\nGET /transfer?to=1 HTTP/1.1\r\n\r\n')
        self.assertEqual(answer, b'HTTP/1.1 200 Connection established\r\n\r\n')
        self.assertEqual((len(bad.hellos), len(good.hellos)), (1, 0))
        # The silence still counts against the pair, so the next connection moves.
        with self.prefer(bad):
            await self.raw(b'CONNECT site.example:443 HTTP/1.1\r\n\r\nagain')
        self.assertEqual((len(bad.hellos), len(good.hellos)), (1, 1))
        self.assertEqual(gate.rotation.snapshot()['refusals'], {'tls_error': 2})

    async def test_a_server_that_speaks_first_is_not_disturbed(self):
        async def banner(up, reader, writer):
            writer.write(b'SSH-2.0-x\r\n')
            await writer.drain()
            up.hellos.append(await reader.read(65536))
            writer.write(b'done')

        up = await self.exit(banner)
        await self.gate([up], {}, response_timeout=0.1)
        name, _, port = self.address.rpartition(':')
        reader, writer = await asyncio.open_connection(name, int(port))
        writer.write(b'CONNECT site.example:22 HTTP/1.1\r\n\r\n')
        await reader.readuntil(b'\r\n\r\n')
        self.assertEqual(await asyncio.wait_for(reader.readexactly(11), 5), b'SSH-2.0-x\r\n')
        writer.write(b'SSH-2.0-client\r\n')
        self.assertEqual(await asyncio.wait_for(reader.read(), 5), b'done')
        self.assertEqual(up.hellos, [b'SSH-2.0-client\r\n'])
        await shutdown(writer)

    async def core(self, **options):
        """A real Mihomo with a password on a loopback port, or a skipped test."""
        if not CORE:
            self.skipTest('PROXY_WORKBENCH_TEST_CORE_DATA is not set')
        from proxy_workbench.vpn.distribution import resolve_pinned
        with socket.socket() as free:
            free.bind(('127.0.0.1', 0))
            port = free.getsockname()[1]
        folder = self.home / 'core'
        folder.mkdir()
        # The core resolves the name through its own hosts table, so clients ask for the real TLS port.
        (folder / 'config.yaml').write_text(json.dumps({
            'mixed-port': port, 'bind-address': '127.0.0.1', 'allow-lan': False, 'mode': 'rule',
            'skip-auth-prefixes': [], 'log-level': 'silent', 'hosts': {'site.example': '127.0.0.1'},
            'dns': {'enable': False}, **options}))
        core = subprocess.Popen([str(resolve_pinned(Path(CORE))[0]), '-d', str(folder)],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(core.wait, 5)
        self.addCleanup(core.send_signal, signal.SIGTERM)
        for _ in range(80):
            with contextlib.suppress(OSError):
                _, writer = await asyncio.open_connection('127.0.0.1', port)
                await shutdown(writer)
                return port
            await asyncio.sleep(0.1)
        self.fail('the core did not start')

    async def through_core(self, pause=0):
        name, _, own = self.address.rpartition(':')
        reader, writer = await asyncio.open_connection(name, int(own))
        writer.write(b'CONNECT site.example:%d HTTP/1.1\r\n\r\n' % self.tls_port)
        self.assertIn(b' 200 ', await reader.readuntil(b'\r\n\r\n'))
        await asyncio.sleep(pause)
        await writer.start_tls(self.trust, server_hostname='site.example')
        writer.write(b'GET / HTTP/1.1\r\n\r\n')
        self.assertTrue((await asyncio.wait_for(reader.read(), 5)).endswith(b'over tls'))
        writer.transport.abort()

    async def test_live_a_hello_moves_to_a_real_core_with_a_login(self):
        port = await self.core(authentication=['me:s3cret-word'], rules=['MATCH,DIRECT'])
        for scheme in ('http', 'socks5h'):
            with self.subTest(scheme):
                bad = await self.exit(self.cut)
                pool = FixedPool(self.home, [f'{scheme}://me:s3cret-word@127.0.0.1:{port}'])
                gate = await self.gate([bad], dict(tiers=('public', 'personal')), pools={'personal': pool})
                await self.through_core()
                self.assertEqual(len(bad.hellos), 1)
                self.assertEqual(gate.rotation.snapshot()['causes'], {'tls_error': 1})
                await self.settled()

    async def test_live_plain_http_leaves_the_dead_route_of_a_real_core(self):
        site = await self.exit()
        dead = dict(name='dead', type='ss', server='127.0.0.1', port=1, cipher='aes-128-gcm', password='x')
        port = await self.core(authentication=['sess-1:word', 'sess-2:word', 'sess-3:word'], proxies=[dead],
                               rules=['IN-USER,sess-1,REJECT', 'IN-USER,sess-3,dead', 'MATCH,DIRECT'])
        for user in (1, 3):
            pool = FixedPool(self.home, [f'http://sess-{index}:word@127.0.0.1:{port}' for index in (user, 2)])
            gate = await self.gate([], dict(tiers=('personal',)), pools={'personal': pool})
            with mock.patch.object(pool, '_choose', side_effect=lambda items, *_: items[0]):
                self.assertIn(b' 200 ', await self.ask(host=b'site.example:%d' % site.port), user)
            self.assertEqual(gate.rotation.snapshot()['causes'], {'connect_error': 1})
            await self.settled()

    async def test_live_a_dead_route_of_a_real_core_is_left_before_the_client_speaks(self):
        # The core says 200 first and closes the tunnel afterwards. The next login has a working route.
        port = await self.core(authentication=['sess-1:word', 'sess-2:word'],
                               rules=['IN-USER,sess-1,REJECT', 'MATCH,DIRECT'])
        for scheme in ('http', 'socks5h'):
            for pause in (0, 0.1):
                with self.subTest(scheme, pause=pause):
                    pool = FixedPool(self.home, [f'{scheme}://sess-{index}:word@127.0.0.1:{port}' for index in (1, 2)])
                    gate = await self.gate([], dict(tiers=('personal',)), pools={'personal': pool})
                    with mock.patch.object(pool, '_choose', side_effect=lambda items, *_: items[0]):
                        await self.through_core(pause)
                        self.assertEqual(gate.rotation.snapshot()['causes'], {'tls_error': 1})
                        await self.through_core(pause)
                    self.assertEqual(gate.rotation.snapshot()['tiers']['personal'],
                                     dict(state='ready', connections=3, refused=1))
                    await self.settled()


def make_certificate(path):
    from datetime import datetime, timedelta, timezone
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, 'site.example')])
    now = datetime.now(timezone.utc)
    certificate = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
                   .serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(days=1))
                   .not_valid_after(now + timedelta(days=1))
                   .add_extension(x509.SubjectAlternativeName([x509.DNSName('site.example')]), False)
                   .add_extension(x509.BasicConstraints(ca=True, path_length=None), True)
                   .sign(key, hashes.SHA256()))
    path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                       serialization.NoEncryption())
                     + certificate.public_bytes(serialization.Encoding.PEM))


if __name__ == '__main__':
    unittest.main()

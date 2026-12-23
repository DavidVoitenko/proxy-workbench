"""Policy, answer reading, the paid allowance, own exits, the mobile link, sessions and control. Loopback only."""
import asyncio
import base64
from email.utils import formatdate
import gzip
import json
import logging
import os
from pathlib import Path
import ssl
import tempfile
import time
import unittest
from unittest import mock
import zlib

from proxy_workbench.gateway import server as gateway
from proxy_workbench.gateway.rotation import automatic as rotation, mobile as rotation_mobile
from proxy_workbench.gateway.relay import lone_hello, page_text, retry_after
from proxy_workbench.gateway.rotation.automatic import Budget, FixedPool, Ledger, Policy, Rotation
from proxy_workbench.gateway.rotation.mobile import MobileRotator, Reply, Result, read_reply
from proxy_workbench.base.traffic_budget import TrafficLimit
from proxy_workbench.unblock.nodes.model import UnblockError
from tests.support.gateway_support import shutdown
from tests.gateway.rotation.test_rotation_gateway import RotationCase, reply


def hello(**options):
    """The first flight of a real TLS client."""
    context = ssl.create_default_context()
    context.set_alpn_protocols(['h2', 'http/1.1'])
    incoming, outgoing = ssl.MemoryBIO(), ssl.MemoryBIO()
    client = context.wrap_bio(incoming, outgoing, server_hostname='site.example')
    try:
        client.do_handshake()
    except ssl.SSLWantReadError:
        pass
    return outgoing.read()


class PolicyTests(unittest.TestCase):
    def test_defaults(self):
        policy = Policy()
        self.assertEqual(policy.on_status, {403, 429, 503})
        self.assertEqual((policy.tiers, policy.respect_retry_after, policy.scheduled), (('public',), True, False))

    def test_json_round_trip(self):
        document = {
            'hosts': ['site.example', '*.shop.example', '192.0.2.0/24'], 'on_status': [403, 407, 451],
            'on_connect_error': False, 'on_text': ['captcha'], 'max_switches': 10, 'cooldown': 60,
            'respect_retry_after': False, 'interval': {'seconds': 600, 'requests': 5},
            'tiers': ['personal', 'paid'], 'budget': {'megabytes': 500, 'requests': 1000}}
        policy = Policy.from_json(json.dumps(document))
        self.assertEqual(policy.document(), document)
        self.assertEqual(Policy.from_json(policy.document()), policy)
        self.assertEqual((policy.interval_seconds, policy.budget), (600, Budget(500, 1000)))

    def test_hosts(self):
        policy = Policy(hosts=('site.example', '*.shop.example', '192.0.2.0/24'))
        for host, covered in {'site.example': True, 'www.site.example': False, 'a.shop.example': True,
                              'shop.example': False, '192.0.2.7': True, '198.51.100.1': False}.items():
            self.assertIs(policy.covers(rotation._site(host)), covered, host)
        self.assertEqual(rotation._site('САЙТ.рф.'), rotation._site('xn--80aswg.xn--p1ai'))
        self.assertFalse(Policy().covers(rotation._site('bad host')))

    def test_invalid_values_name_the_field_and_nothing_else(self):
        for field, value in {
            'hosts': [], 'on_status': [200], 'on_text': ['ab'], 'max_switches': 11, 'cooldown': 0,
            'interval': {'days': 1}, 'tiers': ['free'], 'budget': {}, 'on_connect_error': 1,
            'respect_retry_after': None,
        }.items():
            with self.subTest(field), self.assertRaises(UnblockError) as caught:
                Policy.from_json({field: value})
            self.assertEqual((caught.exception.code, caught.exception.detail), ('rotation_invalid', field))
        for value in ('{', '[]', '{"hosts":["a.example"],"hosts":["*"]}', {'secret-name': 1}, {'hosts': 'a.example'},
                      {'hosts': ['a b']}, {'max_switches': True}, {'max_switches': '3'}, {'tiers': ['public'] * 2},
                      {'budget': {'megabytes': 0}}, {'interval': {}}, {'on_status': [403.0]}):
            with self.subTest(value), self.assertRaises(UnblockError) as caught:
                Policy.from_json(value)
            self.assertNotIn('secret-name', str(caught.exception.detail))

    def test_attempts_are_split_between_tiers(self):
        self.assertEqual(rotation._shares(4, 3), [2, 1, 1])
        self.assertEqual(rotation._shares(2, 3), [1, 1, 1])
        self.assertEqual(rotation._shares(11, 2), [6, 5])


class AnswerTests(unittest.TestCase):
    def test_retry_after(self):
        now = 1_800_000_000
        self.assertEqual(retry_after('120'), 120)
        self.assertEqual(retry_after(formatdate(now + 90, usegmt=True), now), 90)
        self.assertEqual(retry_after(formatdate(now - 90, usegmt=True), now), 0)
        self.assertEqual(retry_after('9' * 40), 86400)
        for value in (None, '', '-5', 'soon', '1.5', 'Mon, 1 Jan 99999999999999999999 00:00:00 GMT',
                      'Mon, 1 Jan 2026 00:00:00 +999999999999999999'):
            self.assertEqual(retry_after(value), 0, value)

    def test_pages(self):
        raw = zlib.compressobj(wbits=-15)
        for coding, data in (('gzip', gzip.compress(b'Are you a ROBOT')), ('deflate', zlib.compress(b'Are you a ROBOT')),
                             ('deflate', raw.compress(b'Are you a ROBOT') + raw.flush())):
            self.assertIn('are you a robot', page_text({'content-encoding': coding}, data)[0])
        cut = gzip.compress(b'Are you a ROBOT' + os.urandom(5000))[:2000]
        self.assertIn('are you a robot', page_text({'content-encoding': 'gzip'}, cut)[0])
        self.assertEqual(page_text({'content-encoding': 'br'}, b'robot'), ())
        self.assertEqual(page_text({'content-encoding': 'gzip'}, b'robot'), ())
        self.assertIn('robot', page_text({'content-type': 'text/html; charset=no-such'}, b'robot')[0])
        split = b'3\r\nrob\r\n2;x=1\r\not\r\nzz'
        self.assertEqual(page_text({'transfer-encoding': 'chunked'}, split)[0], 'robot')
        bomb = gzip.compress(bytes(50_000_000))
        self.assertLessEqual(len(page_text({'content-encoding': 'gzip'}, bomb)[0]), 256 * 1024)

    def test_a_hostile_charset_neither_fails_nor_stalls(self):
        page = b'Robot?-' * 9000
        for charset in ('idna', 'undefined', 'punycode', 'hex'):
            began = time.perf_counter()
            self.assertEqual(page_text({'content-type': f'text/html; charset={charset}'}, page)[0],
                             page.decode().lower(), charset)
            self.assertLess(time.perf_counter() - began, 3, charset)      # Room for a slow computer.

    def test_an_empty_502_is_blamed_only_on_a_core_of_this_computer(self):
        head = b'HTTP/1.1 502 Bad Gateway\r\nConnection: close\r\nContent-Length: 0\r\n\r\n'
        rules = Rotation(Policy())

        async def cause(proxy):
            attempt = rotation.Attempt(rules, dict(host='site.example', port=80, method=b'GET', body_size=0), key=b'site',
                                       pin=None, sticky=None, tiers=(rotation.Tier('public', None),), index=0,
                                       avoid=set(), passive=False, patience=1)
            rules.connected(attempt, proxy)
            return (await attempt.inspect(502, head, None, None, 1))[0]

        for proxy, expected in (('http://127.0.0.1:7890#2', 'connect_error'), ('http://[::1]:7890', 'connect_error'),
                                ('http://192.0.2.7:8080', None)):       # The site may have said it through a stranger.
            self.assertEqual(asyncio.run(cause(proxy)), expected, proxy)

    def test_only_one_whole_hello_may_be_repeated(self):
        real = hello()
        self.assertIs(lone_hello(real), True)
        for size in (0, 1, 5, 9, len(real) - 1):
            self.assertIsNone(lone_hello(real[:size]), size)
        self.assertIs(lone_hello(real + b'\x17\x03\x03\x00\x01x'), False, 'early application data')
        message = real[5:]
        records = b''.join(b'\x16\x03\x01' + len(part).to_bytes(2, 'big') + part
                           for part in (message[:7], message[7:200], message[200:]))
        self.assertIs(lone_hello(records), True, 'a hello may be split into records')
        self.assertIsNone(lone_hello(records[:220]))
        for data in (b'GET / HTTP/1.1\r\n', b'SSH-2.0-x', b'\x16\x02\x01\x00\x05', b'\x16\x03\x01\x00\x00',
                     b'\x16\x03\x01\x00\x04\x02\x00\x00\x00', b'\x16\x03\x01\x00\x04\x01\xff\xff\xff'):
            self.assertIs(lone_hello(data), False, data)

    def test_a_hello_with_early_data_is_a_request(self):
        message = hello()[5:]
        # Put an empty early_data extension in front of the others.
        at = 4 + 2 + 32
        at += 1 + message[at]
        at += 2 + int.from_bytes(message[at:at + 2], 'big')
        at += 1 + message[at]
        extensions = b'\x00\x2a\x00\x00' + message[at + 2:]
        body = message[4:at] + len(extensions).to_bytes(2, 'big') + extensions
        message = b'\x01' + len(body).to_bytes(3, 'big') + body
        self.assertIs(lone_hello(b'\x16\x03\x01' + len(message).to_bytes(2, 'big') + message), False)


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.home / 'budget.json'
        self.now = [100 * 86400 + 5.0]

    def ledger(self, *, restart=True, **limits):
        if restart:
            rotation._usages.clear()  # A new process has only the file.
        return Ledger(Budget(**limits), self.path, lambda: self.now[0])

    def test_two_listeners_spend_one_allowance(self):
        first = self.ledger(megabytes=2, requests=10)
        second = self.ledger(restart=False, megabytes=1)
        for ledger in (first, second):
            self.assertTrue(ledger.take())
            ledger.charge(600_000)
        self.assertEqual(first.snapshot()['used_bytes'], 1_200_000)
        self.assertEqual((first.take(), second.take()), (True, False), 'each policy keeps its own limit')
        second.close()
        first.close()
        self.assertEqual(json.loads(self.path.read_text()), dict(day=100, bytes=1_200_000, requests=3))
        other = Ledger(Budget(megabytes=1), self.home / 'other.json', lambda: self.now[0])
        self.assertEqual(other.snapshot()['used_bytes'], 0)
        self.assertEqual(Ledger(Budget(megabytes=1)).snapshot()['used_requests'], 0)

    def test_a_crash_counts_the_reserved_part_and_a_clean_stop_does_not(self):
        ledger = self.ledger(megabytes=100)
        self.assertTrue(ledger.take())
        ledger.charge(1000)
        self.assertEqual(self.ledger(megabytes=100).snapshot()['used_bytes'], rotation.LEDGER_STEP)
        ledger.close()
        self.assertEqual(self.ledger(megabytes=100).snapshot()['used_bytes'], 1000)
        self.assertEqual(json.loads(self.path.read_text()), dict(day=100, bytes=1000, requests=1))
        self.assertEqual(list(self.home.iterdir()), [self.path])

    def test_the_day_is_renewed_forward_only(self):
        ledger = self.ledger(requests=1)
        self.assertTrue(ledger.take())
        self.assertFalse(ledger.take())
        self.now[0] -= 86400
        self.assertFalse(ledger.take())
        self.assertFalse(self.ledger(requests=1).take(), 'a clock moved back must not renew the allowance')
        self.now[0] += 2 * 86400
        self.assertTrue(ledger.take())

    def test_the_chunk_that_crosses_the_limit_is_the_last(self):
        ledger = self.ledger(megabytes=1)
        ledger.charge(999_999)
        ledger.charge(10)
        with self.assertRaises(TrafficLimit):
            ledger.charge(1)
        self.assertTrue(ledger.snapshot()['exhausted'])
        ledger.charge(0)

    def test_an_unreadable_file_closes_the_tier_for_the_day(self):
        self.path.write_text('{"day": 100')
        ledger = self.ledger(requests=5)
        self.assertFalse(ledger.take())
        ledger.close()
        self.assertEqual(self.path.read_text(), '{"day": 100', 'evidence stays until the next day')
        self.now[0] += 86400
        self.assertTrue(ledger.take())

    def test_usage_that_cannot_be_saved_is_not_spent(self):
        ledger = self.ledger(requests=5)
        with mock.patch('proxy_workbench.gateway.rotation.automatic.os.replace', side_effect=OSError):
            self.assertFalse(ledger.take())
        self.assertEqual(list(self.home.iterdir()), [])
        self.assertEqual(ledger.snapshot()['used_requests'], 0)

    def test_a_request_budget_does_not_write_on_every_chunk(self):
        ledger = self.ledger(requests=5)
        ledger.take()
        with mock.patch.object(ledger, '_save') as save:
            for _ in range(50):
                ledger.charge(65536)
        save.assert_not_called()


class FixedPoolTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_logins_stay_out_of_the_rows(self):
        pool = FixedPool(self.home, ['socks5h://me:p%40ss@Exit.example:1080', dict(proxy='http://[::1]:8080', country='nl')])
        pool.refresh()
        self.assertEqual(pool.matching(), ['socks5h://exit.example:1080', 'http://[::1]:8080'])
        self.assertNotIn('ss', repr(pool.source_rows).replace('socks', '').replace('address', ''))
        auth = pool.credentials_for(pool.row_for('socks5h://exit.example:1080'), 'socks5h')
        self.assertEqual(auth.socks5_auth, b'\x01\x02me\x04p@ss')
        self.assertNotIn('p@ss', repr(auth))
        self.assertIsNone(pool.credentials_for(pool.row_for('http://[::1]:8080'), 'http'))
        self.assertEqual(pool.matching(dict(countries=('NL',))), ['http://[::1]:8080'])
        self.assertEqual(pool.matching(dict(protocol='socks5h')), ['socks5h://exit.example:1080'])
        self.assertEqual(pool.matching(dict(max_latency=100.0)), [])

    def test_each_login_of_one_address_is_an_exit(self):
        pool = FixedPool(self.home, ['http://sess-1:one@gate.example:7000', 'http://sess-2:two@gate.example:7000',
                                     'http://sess-1:one@GATE.example:7000', 'http://gate.example:7001'])
        names = pool.matching()
        self.assertEqual(names, ['http://gate.example:7000', 'http://gate.example:7000#2', 'http://gate.example:7001'])
        logins = [pool.credentials_for(pool.row_for(name), 'http') for name in names]
        self.assertEqual([base64.b64decode(auth.proxy_authorization.split()[1]) for auth in logins[:2]],
                         [b'sess-1:one', b'sess-2:two'])
        self.assertIsNone(logins[2])
        self.assertNotIn('sess', repr(pool.source_rows))
        (self.home / 'denylist.txt').write_text('http://gate.example:7000\n')
        self.assertEqual(pool.refresh(), ['http://gate.example:7001'])
        self.assertFalse(pool.allowed(names[1]))

    def test_the_local_denylist_applies(self):
        pool = FixedPool(self.home, ['http://exit.example:80', 'http://other.example:80'])
        (self.home / 'denylist.txt').write_text('http://exit.example:80\n')
        self.assertEqual(pool.refresh(), ['http://other.example:80'])
        pool = FixedPool(self.home, ['http://exit.example:80', 'http://other.example:80'])
        self.assertEqual(pool.matching(), ['http://other.example:80'], 'before the first refresh too')

    def test_bad_exits(self):
        for value in ([], ['exit.example'], ['ftp://a:1'], ['http://me@a.example:1'], ['socks4://a:b@c.example:1'],
                      ['http://a.example:1/path'], [None], [dict(proxy='http://a.example:1', country='NLD')],
                      ['http://sec:ret@a.example:0']):
            with self.subTest(value), self.assertRaises(UnblockError) as caught:
                FixedPool(self.home, value)
            self.assertEqual((caught.exception.code, caught.exception.detail), ('rotation_exit', None))
            self.assertIsNone(caught.exception.__cause__)


class ReplyTests(unittest.TestCase):
    def test_providers_answer_in_many_shapes(self):
        wait = 'wait'
        for status, headers, body, expected in (
            (200, {}, b'', Reply('accepted')),
            (200, {}, b'true', Reply('accepted')),
            (200, {}, b'false', Reply('refused')),
            (200, {}, b'OK', Reply('accepted')),
            (302, {}, b'', Reply('accepted')),
            (200, {}, b'<html><b>No error, wait</b></html>', Reply('accepted')),
            (200, {}, b'{"status":"ok","code":200,"new_ip":"192.0.2.9","rt":"5.1","message":"IP changed"}',
             Reply('accepted', 0, '192.0.2.9')),
            (200, {}, b'{"Status":"Success","Message":"Success"}', Reply('accepted')),
            (200, {}, b'{"error":false,"is_locked":false,"data":{"ip":"192.0.2.9"}}', Reply('accepted', 0, '192.0.2.9')),
            (200, {}, b'{"Status":"Error","Message":"Please wait 120 seconds"}', Reply(wait, 120)),
            (200, {}, '{"status":"err","message":"Подождите 2 мин"}'.encode(), Reply(wait, 120)),
            (429, {'retry-after': '41'}, b'{"error":"rotation_too_soon"}', Reply(wait, 41)),
            (429, {}, b'{"message":"Too early","retry_after_seconds":40.2}', Reply(wait, 41)),
            (429, {}, b'', Reply(wait)),
            (502, {}, b'{"error":"rotation_failed","ip":"192.0.2.9"}', Reply('refused', 0, '192.0.2.9')),
            (200, {}, b'{"success":false,"message":"unknown key"}', Reply('refused')),
            (200, {}, b'{"code":401,"message":"token"}', Reply('refused')),
            (404, {}, b'<html>', Reply('refused')),
            (200, {}, b'[' * 50_000, Reply('accepted')),
            # A stated success is not undone by the words beside it, but an error field is.
            (200, {}, b'{"status":"ok","message":"IP change started. Please wait 30 seconds"}', Reply('accepted')),
            (200, {}, b'{"success":true,"message":"Limit: 60 per hour"}', Reply('accepted')),
            (200, {}, b'OK. Wait 10 seconds', Reply('accepted')),
            (200, {}, b'{"success":true,"error":"Too early, wait 7 s"}', Reply(wait, 7)),
            (200, {}, b'"IP Renew done."', Reply('accepted')),
            (200, {}, b'192.0.2.9', Reply('accepted', 0, '192.0.2.9')),
            # Flags may be numbers.
            (200, {}, b'{"success":0,"message":"unknown key"}', Reply('refused')),
            (200, {}, b'{"error":1}', Reply('refused')),
            (200, {}, b'{"error":0,"ok":1}', Reply('accepted')),
            # The pause is the number next to the request to wait, in its own unit.
            (200, {}, b'Error 429: wait 60 seconds', Reply(wait, 60)),
            (200, {}, b'Proxy 12345: too early, wait 40 sec', Reply(wait, 40)),
            (200, {}, b'Error 17. Too early, 25 left', Reply(wait, 25)),
            (200, {}, b'Modem 12345 is busy, too early', Reply(wait)),
            (200, {}, b'{"error":"Too early. Try again in 1 hour"}', Reply(wait, 3600)),
            (200, {}, '{"status":"err","message":"Рано, повторите через 2 ч"}'.encode(), Reply(wait, 7200)),
            (200, {}, b'{"status":"err","message":"Too many lonely requests. Timeout 5 second."}', Reply(wait, 5)),
            (429, {}, b'{"error":"early","retry_after":"33"}', Reply(wait, 33)),
        ):
            with self.subTest(body[:60]):
                self.assertEqual(read_reply(status, headers, body), expected)


    def test_a_moment_of_the_next_change_is_not_a_duration(self):
        for scale in (1, 1000):
            body = json.dumps(dict(error='too early', next_rotation=int((time.time() + 50) * scale))).encode()
            reply = read_reply(200, {}, body)
            self.assertEqual(reply.state, 'wait')
            self.assertIn(reply.wait, range(45, 53))


class MobileTests(unittest.IsolatedAsyncioTestCase):
    SECRET = 'k3y-0f-the-modem'

    async def asyncSetUp(self):
        self.requests, self.now = [], [500.0]
        self.answer, self.ip = b'HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nOK', '192.0.2.1'
        self.after = '192.0.2.2'

        async def provider(reader, writer):
            self.requests.append(await reader.readuntil(b'\r\n\r\n'))
            self.ip = self.after
            writer.write(self.answer)
            await writer.drain()
            await shutdown(writer)

        server = await asyncio.start_server(provider, '127.0.0.1', 0)
        self.addAsyncCleanup(server.wait_closed)
        self.addCleanup(server.close)
        self.port = server.sockets[0].getsockname()[1]
        self.url = f'http://127.0.0.1:{self.port}/change?key={self.SECRET}'

    def rotator(self, check='ip', **options):
        options = {'min_interval': 60, 'allow_http': True, 'poll': 0.01, 'change_timeout': 5,
                   'clock': lambda: self.now[0], **options}
        return MobileRotator(self.url, check=(lambda: self.ip) if check == 'ip' else check, **options)

    async def test_the_new_address_is_proved_by_the_check(self):
        rotator = self.rotator(method='POST')
        self.assertEqual(await rotator.rotate(), Result('changed', '192.0.2.1', '192.0.2.2'))
        self.assertTrue(self.requests[0].startswith(f'POST /change?key={self.SECRET} HTTP/1.1\r\n'.encode()))
        self.assertIn(b'mozilla/5.0', self.requests[0].lower())
        # The provider's pause holds without another call.
        self.now[0] += 20
        self.assertEqual(await rotator.rotate(), Result('wait', retry_after=40))
        self.assertEqual(len(self.requests), 1)
        self.now[0] += 40
        self.after = '192.0.2.3'
        self.assertTrue((await rotator.rotate()).changed)
        self.assertEqual(rotator.public()['last'],
                         dict(state='changed', changed=True, old='192.0.2.2', new='192.0.2.3', retry_after=0))

    async def test_success_without_a_new_address_is_not_success(self):
        self.after = '::ffff:192.0.2.1'

        async def check():
            self.now[0] += 1
            return self.ip

        result = await self.rotator(check).rotate()
        self.assertEqual((result.state, result.changed), ('unchanged', False))

    async def test_an_offline_modem_is_waited_for(self):
        answers = iter(['192.0.2.1', OSError(), TimeoutError(), 'offline', '192.0.2.1', '192.0.2.8'])

        def check():
            value = next(answers)
            if isinstance(value, Exception):
                raise value
            return value

        self.assertEqual(await self.rotator(check).rotate(), Result('changed', '192.0.2.1', '192.0.2.8'))

    async def test_without_a_known_old_address_nothing_is_claimed(self):
        answers = iter([OSError(), '192.0.2.8'])

        def check():
            value = next(answers)
            if isinstance(value, Exception):
                raise value
            return value

        self.assertEqual(await self.rotator(check).rotate(), Result('unverified', None, '192.0.2.8'))
        self.answer = b'HTTP/1.1 200 OK\r\nConnection: close\r\n\r\n{"new_ip":"192.0.2.7"}'
        self.assertEqual(await self.rotator(None).rotate(), Result('unverified', None, '192.0.2.7'))

    async def test_a_provider_pause_moves_the_next_call(self):
        self.after = self.ip
        self.answer = b'HTTP/1.1 429 X\r\nRetry-After: 300\r\nContent-Length: 0\r\n\r\n'
        rotator = self.rotator(min_interval=5)
        self.assertEqual(await rotator.rotate(), Result('wait', '192.0.2.1', '192.0.2.1', 300))
        self.now[0] += 299
        self.assertEqual((await rotator.rotate()).state, 'wait')
        self.assertEqual(len(self.requests), 1)
        self.now[0] += 1
        self.answer = b'HTTP/1.1 403 X\r\nContent-Length: 0\r\n\r\n'
        self.assertEqual((await rotator.rotate()).state, 'refused')
        self.assertEqual(len(self.requests), 2)

    async def test_a_pause_of_unknown_length_is_still_a_pause(self):
        self.after = self.ip
        self.answer = b'HTTP/1.1 429 X\r\nContent-Length: 0\r\n\r\n'
        for min_interval, pause in ((90, 90), (0, 60)):
            with self.subTest(min_interval):
                self.requests.clear()
                rotator = self.rotator(min_interval=min_interval)
                self.assertEqual((await rotator.rotate()).retry_after, pause)
                self.now[0] += pause - 1
                self.assertEqual((await rotator.rotate()).state, 'wait')
                self.assertEqual(len(self.requests), 1)

    async def test_two_requests_never_run_together(self):
        entered, release = asyncio.Event(), asyncio.Event()

        async def check():
            entered.set()
            await release.wait()
            return self.ip

        rotator = self.rotator(check)
        first = asyncio.ensure_future(rotator.rotate())
        await entered.wait()
        self.assertEqual((await rotator.rotate()).state, 'busy')
        release.set()
        self.assertEqual((await first).state, 'changed')
        self.assertEqual(len(self.requests), 1)

    async def test_a_cancelled_call_still_starts_the_pause(self):
        rotator = self.rotator()
        with mock.patch.object(rotator, '_call', side_effect=asyncio.CancelledError):
            with self.assertRaises(asyncio.CancelledError):
                await rotator.rotate()
        self.assertEqual(rotator.wait, 60)
        self.assertEqual((await rotator.rotate()).state, 'wait')

    async def test_a_redirect_does_not_take_the_link_elsewhere(self):
        self.answer = (b'HTTP/1.1 302 X\r\nLocation: http://127.0.0.1:%d/other\r\nContent-Length: 0\r\n\r\n' % self.port)
        self.assertEqual((await self.rotator().rotate()).state, 'changed')
        self.assertEqual(len(self.requests), 1)

    async def test_the_link_is_never_shown_or_logged(self):
        records = []
        handler = logging.Handler()
        handler.emit = lambda record: records.append(record.getMessage())
        root = logging.getLogger()
        level = root.level
        root.addHandler(handler)
        root.setLevel(logging.DEBUG)
        self.addCleanup(root.setLevel, level)
        self.addCleanup(root.removeHandler, handler)
        self.url = self.url.replace('http://', 'http://user:pa55@')
        # A redirect to the same link over HTTPS is common, and the transport logs reply headers.
        self.answer = b'HTTP/1.1 302 X\r\nLocation: /change?key=%s\r\nContent-Length: 0\r\n\r\n' % self.SECRET.encode()
        rotator = self.rotator()
        shown = [repr(rotator), str(rotator.public()), repr(await rotator.rotate())]
        self.port, self.url = 9, f'http://127.0.0.1:9/{self.SECRET}'
        shown.append(repr(await self.rotator().rotate()))
        self.assertIn('unreachable', shown[-1])
        self.assertIn(b'authorization: basic dxnlcjpwytu1', self.requests[0].lower())
        for secret in (self.SECRET, 'pa55'):
            self.assertNotIn(secret, '\n'.join(shown + records))
        logging.getLogger('httpcore.http11').debug('other requests are still logged')
        self.assertIn('other requests are still logged', records)

    async def test_links_are_https_unless_the_owner_agrees(self):
        for url, code in ((self.url, 'rotation_link_http'), ('ftp://a.example/x', 'rotation_link'),
                          ('https://', 'rotation_link'), ('https://a.example/\nx', 'rotation_link'),
                          ('https://a.example/x y', 'rotation_link'), (None, 'rotation_link'), (5, 'rotation_link')):
            with self.subTest(url), self.assertRaises(UnblockError) as caught:
                MobileRotator(url)
            self.assertEqual((caught.exception.code, caught.exception.detail), (code, None))
        self.assertEqual(MobileRotator('https://a.example/x').method, 'GET')
        for options, code in ((dict(method='TRACE'), 'rotation_method'), (dict(min_interval=-1), 'rotation_interval'),
                              (dict(check='ip'), 'rotation_check')):
            with self.assertRaises(UnblockError) as caught:
                MobileRotator('https://a.example/x', **options)
            self.assertEqual(caught.exception.code, code)

    async def test_a_schedule_survives_a_failure_and_stops_on_cancel(self):
        results, slept = [], []
        rotator = self.rotator(min_interval=30)
        real = asyncio.sleep

        async def sleep(seconds):
            slept.append(seconds)
            self.now[0] += seconds
            await real(0)

        outcomes = iter([Result('unreachable'), Result('changed', '192.0.2.1', '192.0.2.2')])

        def report(result):
            results.append(result.state)
            if len(results) == 2:
                task.cancel()

        with (mock.patch.object(rotation_mobile.asyncio, 'sleep', sleep),
              mock.patch.object(rotator, 'rotate', side_effect=lambda: next(outcomes))):
            async def once():
                return next(outcomes)
            rotator.rotate.side_effect = once
            task = asyncio.ensure_future(rotator.every(45, report))
            with self.assertRaises(asyncio.CancelledError):
                await task
        self.assertEqual((results, slept[:2]), (['unreachable', 'changed'], [45, 45]))
        with self.assertRaises(UnblockError):
            await rotator.every(29)


# --- in the real gateway: off by default, sessions, schedules and the service request ---

class OffTests(RotationCase):
    async def test_nothing_changes_without_a_policy(self):
        first, second = await self.exit(reply(403, b'no')), await self.exit()
        gate = await self.gate([first, second], strategy='random')
        with mock.patch.object(self.pool, '_choose', return_value=first.url):
            self.assertTrue((await self.ask()).endswith(b'no'))
            self.assertTrue((await self.ask()).endswith(b'no'))
        self.assertEqual(self.used(first, second), [2, 0])
        self.assertEqual(gate.state()['rotation'], {'enabled': False})
        self.assertNotIn(b'"rotation"', await self.raw(b'GET /status HTTP/1.1\r\n\r\n'))
        self.assertTrue((await self.raw(b'POST /rotate HTTP/1.1\r\n\r\n')).startswith(b'HTTP/1.1 400 '))
        with self.assertRaises(UnblockError) as caught:
            gate.rotate()
        self.assertEqual(caught.exception.code, 'rotation_off')
        await self.settled()

    async def test_an_exit_that_leads_back_is_refused(self):
        gate = await self.gate([await self.exit()])
        port = self.address.rpartition(':')[2]
        for own in (f'http://{self.address}', f'socks5://localhost:{port}', f'http://[::1]:{port}'):
            with self.subTest(own), self.assertRaises(UnblockError) as caught:
                gate.set_rotation(Rotation(Policy(tiers=('personal',)), pools={
                    'personal': FixedPool(self.home, [own])}))
            self.assertEqual(caught.exception.code, 'rotation_loop')
        self.assertIsNone(gate.rotation)

    async def test_a_cache_and_a_policy_do_not_mix(self):
        from proxy_workbench.gateway.http_asset_cache import HttpAssetCache
        up = await self.exit()
        cache = HttpAssetCache(enabled=True, allowed_origins=['http://site.example'], pinned_upstream=up.url)
        gate = await self.gate([up], asset_cache=cache)
        with self.assertRaises(UnblockError) as caught:
            gate.set_rotation(Rotation(Policy()))
        self.assertEqual(caught.exception.code, 'rotation_with_cache')
        self.assertIsNone(gate.rotation)


class SessionTests(RotationCase):
    async def test_a_strict_session_changes_only_on_request(self):
        exits = [await self.exit(reply(403, b'%d' % index)) for index in range(3)]
        gate = await self.gate(exits, {}, sticky='strict')
        first = {await self.ask(user=b'session-a1:') for _ in range(3)}
        self.assertEqual(len(first), 1, 'a strict session must keep its exit after a refusal')
        self.assertEqual(sorted(self.used(*exits)), [0, 0, 3])
        for _ in range(4):
            self.assertEqual(gate.rotate(session='a1'), dict(rotated=True, sessions=1, sites=0))
            after = {await self.ask(user=b'session-a1:') for _ in range(2)}
            self.assertEqual(len(after), 1)
            self.assertNotEqual(after, first)
            first = after
        self.assertEqual(gate.rotate(session='unknown'), dict(rotated=False, sessions=0, sites=0))
        self.assertEqual(gate.rotation.snapshot()['refusals'], {}, 'other clients must not inherit its refusals')
        await self.settled()

    async def test_a_strict_session_never_falls_through_to_another_tier(self):
        public, personal = await self.exit(reply(429, b'slow', b'Retry-After: 60')), await self.exit()
        await self.gate([public], dict(tiers=('public', 'personal')), sticky='strict',
                        pools={'personal': FixedPool(self.home, [personal.url])})
        for _ in range(3):
            self.assertTrue((await self.ask(user=b'session-a1:')).endswith(b'slow'))
        self.assertEqual(self.used(public, personal), [3, 0])
        self.assertTrue((await self.ask()).endswith(b'fine'), 'a client without a session may move')

    async def test_a_strict_session_with_one_exit_survives_a_rotation(self):
        up = await self.exit()
        gate = await self.gate([up], {}, sticky='strict')
        await self.ask(user=b'session-a1:')
        gate.rotate(session='a1')
        self.assertIn(b' 200 ', await self.ask(user=b'session-a1:'))

    async def test_a_failover_session_moves_once_and_stays(self):
        bad, good, spare = await self.exit(reply(403)), await self.exit(), await self.exit()
        await self.gate([bad, good, spare], {})
        self.pool.bind_session('b2', bad.url)
        for _ in range(3):
            self.assertIn(b' 200 ', await self.ask(user=b'session-b2:'))
        self.assertEqual(self.used(bad)[0], 1)
        self.assertEqual(sorted(self.used(good, spare)), [0, 3])

    async def test_a_schedule_by_requests_holds_and_then_changes_the_exit(self):
        exits = [await self.exit(reply(200, b'%d' % index)) for index in range(3)]
        gate = await self.gate(exits, dict(interval_requests=2))
        seen = [(await self.ask())[-1:] for _ in range(6)]
        self.assertEqual([seen[at] == seen[at + 1] for at in range(5)], [True, False, True, False, True], seen)
        self.assertEqual(gate.rotation.snapshot()['causes'], {'interval': 2})

    async def test_a_schedule_by_time_belongs_to_one_site(self):
        exits = [await self.exit(reply(200, b'%d' % index)) for index in range(3)]
        now = [50.0]
        await self.gate(exits, dict(interval_seconds=60), clock=lambda: now[0])
        first = (await self.ask())[-1:]
        await self.ask(host=b'other.example')
        now[0] += 59
        self.assertEqual((await self.ask())[-1:], first)
        now[0] += 1
        self.assertNotEqual((await self.ask())[-1:], first)

    async def test_a_long_schedule_outlives_the_session_time(self):
        exits = [await self.exit(reply(200, b'%d' % index)) for index in range(3)]
        now = [50.0]
        await self.gate(exits, dict(interval_seconds=3600), clock=lambda: now[0], session_ttl=0.05)
        first = (await self.ask())[-1:]
        await asyncio.sleep(0.1)
        now[0] += 1800
        self.assertEqual((await self.ask())[-1:], first, 'an idle site changed its exit before time')
        now[0] += 1800
        self.pool.sessions.clear()  # The pin is gone, but the schedule still knows what to leave.
        with mock.patch.object(self.pool, '_choose', side_effect=lambda items, *_: (
                exits[int(first)].url if exits[int(first)].url in items else items[0])):
            self.assertNotEqual((await self.ask())[-1:], first)

    async def test_rotate_leaves_the_exit_of_a_site(self):
        exits = [await self.exit(reply(200, b'%d' % index)) for index in range(3)]
        gate = await self.gate(exits, dict(interval_requests=100))
        first = (await self.ask())[-1:]
        other = (await self.ask(host=b'other.example'))[-1:]
        self.assertEqual(gate.rotate('SITE.example.'), dict(rotated=True, sessions=0, sites=1))
        second = (await self.ask())[-1:]
        self.assertNotEqual(second, first)
        self.assertEqual((await self.ask(host=b'other.example'))[-1:], other)
        self.assertEqual(gate.rotate(), dict(rotated=True, sessions=0, sites=2))
        self.assertNotIn((await self.ask())[-1:], (first, second))
        self.assertEqual(gate.rotation.snapshot()['causes'], {'manual': 2})
        with self.assertRaises(UnblockError):
            gate.rotate('bad host/..')

    async def test_paused_services_keep_their_rule_until_the_site_is_covered(self):
        exits = [await self.exit() for _ in range(2)]
        blocked = exits[0].url
        holds = mock.Mock()
        holds.blocked.side_effect = lambda proxy, host, port: proxy == blocked
        for policy, status in ((None, b' 403 '), (dict(hosts=('other.example',)), b' 403 '), ({}, b' 200 ')):
            with self.subTest(policy=policy):
                await self.gate(exits, policy)
                self.pool.service_holds = holds
                with mock.patch.object(self.pool, '_choose', side_effect=lambda items, *_: (
                        blocked if blocked in items else items[0])):
                    self.assertIn(status, await self.ask())
                await self.settled()
        holds.blocked.side_effect = lambda *_: True
        self.assertIn(b' 403 ', await self.ask())
        self.assertEqual(self.used(*exits), [0, 1])

    async def test_a_rotated_session_does_not_bypass_a_paused_service(self):
        left, paused = await self.exit(), await self.exit()
        gate = await self.gate([left, paused], dict(hosts=('other.example',)))
        self.pool.bind_session('a1', left.url)
        gate.rotate(session='a1')
        self.pool.service_holds = holds = mock.Mock()
        holds.blocked.side_effect = lambda proxy, host, port: proxy == paused.url
        with mock.patch.object(self.pool, '_choose', side_effect=lambda items, *_: (
                left.url if left.url in items else items[0])):
            self.assertIn(b' 403 ', await self.ask(user=b'session-a1:'))
        self.assertEqual(self.used(left, paused), [0, 0])
        await self.settled()


class ControlTests(RotationCase):
    def post(self, body=b'', *headers):
        lines = [b'POST /rotate HTTP/1.1', b'Content-Length: %d' % len(body), *headers]
        return self.raw(b'\r\n'.join(lines) + b'\r\n\r\n' + body)

    async def test_the_service_request_needs_the_same_password(self):
        exits = [await self.exit(reply(200, b'%d' % index)) for index in range(2)]
        gate = await self.gate(exits, dict(interval_requests=100), token='pass-word')
        login = base64.b64encode(b'workbench:pass-word')
        first = (await self.ask(user=b'workbench:pass-word'))[-1:]
        self.assertIn(b' 407 ', await self.post(b'{"host":"site.example"}'))
        self.assertEqual((await self.ask(user=b'workbench:pass-word'))[-1:], first)
        for header in (b'Proxy-Authorization: Basic ' + login, b'Authorization: Basic ' + login):
            answer = await self.post(b'{"host":"site.example"}', header)
            self.assertTrue(answer.startswith(b'HTTP/1.1 200 '), answer)
            self.assertEqual(json.loads(answer.partition(b'\r\n\r\n')[2]), dict(rotated=True, sessions=0, sites=1))
        self.assertNotEqual((await self.ask(user=b'workbench:pass-word'))[-1:], first)
        status = await self.raw(b'GET /status HTTP/1.1\r\nProxy-Authorization: Basic ' + login + b'\r\n\r\n')
        shown = json.loads(status.partition(b'\r\n\r\n')[2])['rotation']
        self.assertEqual((shown['enabled'], shown['causes']), (True, {'manual': 1}))
        self.assertNotIn(b'example', status)
        self.assertIs(gate.state()['rotation']['enabled'], True)

    async def test_the_session_of_the_login_is_the_default(self):
        exits = [await self.exit(reply(200, b'%d' % index)) for index in range(2)]
        await self.gate(exits, {}, sticky='strict')
        first = await self.ask(user=b'session-d4:')
        header = b'Proxy-Authorization: Basic ' + base64.b64encode(b'session-d4:')
        self.assertIn(b'"sessions": 1', await self.post(b'', header))
        self.assertNotEqual(await self.ask(user=b'session-d4:'), first)

    async def test_web_pages_and_malformed_bodies_are_refused(self):
        gate = await self.gate([await self.exit()], {})
        with mock.patch.object(gate.rotation, 'rotate', wraps=gate.rotation.rotate) as rotate:
            for origin in (b'http://evil.example', b'https://evil.example', b'null'):
                self.assertIn(b' 403 ', await self.post(b'', b'Origin: ' + origin))
            for body in (b'[]', b'{"url":"x"}', b'{"host":5}', b'{"session":"a b"}', b'{"close":1}', b'{', b' ' * 5000):
                self.assertIn(b' 400 ', await self.post(body), body[:20])
            self.assertIn(b' 400 ', await self.raw(
                b'POST /rotate HTTP/1.1\r\nTransfer-Encoding: chunked\r\n\r\n0\r\n\r\n'))
            rotate.assert_not_called()
            self.assertIn(b' 400 ', await self.post(b'{"host":"a b"}'))

    async def test_another_thread_can_install_ask_and_remove(self):
        up = await self.exit()
        self.publish([up.url])
        runner = await asyncio.to_thread(gateway.Background, self.home, port=0)
        try:
            with self.assertRaises(UnblockError):
                await asyncio.to_thread(runner.rotate)
            await asyncio.to_thread(runner.set_rotation, Rotation(Policy()))
            self.assertTrue(runner.state()['rotation']['enabled'])
            self.address = f'127.0.0.1:{runner.port}'
            self.assertIn(b' 200 ', await self.ask())
            self.assertEqual(await asyncio.to_thread(runner.rotate, 'site.example'),
                             dict(rotated=True, sessions=0, sites=1))
            await asyncio.to_thread(runner.set_rotation, None)
            self.assertEqual(runner.state()['rotation'], {'enabled': False})
        finally:
            await asyncio.to_thread(runner.close)

    async def test_a_policy_belongs_to_one_listener(self):
        shared = Rotation(Policy())
        gate = await self.gate([await self.exit()])
        gate.set_rotation(shared)
        other = await self.gate([await self.exit()])
        with self.assertRaises(UnblockError) as caught:
            other.set_rotation(shared)
        self.assertEqual(caught.exception.code, 'rotation_in_use')


if __name__ == '__main__':
    unittest.main()

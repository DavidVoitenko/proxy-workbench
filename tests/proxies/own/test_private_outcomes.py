"""Private checks and their ratings with simulated, single-attempt transports."""
import errno
import json
import socket
import ssl
from contextlib import closing, nullcontext
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

import httpcore
from httpcore._backends.auto import AutoBackend
import httpx

from proxy_workbench.base import local_network
from proxy_workbench.proxies.own import desk as personal, check, history
from proxy_workbench.proxies.checks import engine as proxytool


TARGET = 'https://service.invalid/fixture'
MARKER = 'private-test-marker'
NOW = 1_800_000_000


class PrivateOutcomes(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        for obj, func in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(obj, func, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.endpoint = personal.parse_entry('http://proxy.invalid:8123').endpoint
        self.store = SimpleNamespace(resolve=lambda *a, **k: nullcontext(SimpleNamespace(auth=('fake', MARKER))))
        self.rules = proxytool.Denylist.empty()
        self.access = SimpleNamespace(id='a', access_revision=1, mode='http_basic')
        self.config = check.check_config(TARGET)
        self.resolver = self.enterContext(patch.object(check, 'resolve_address', return_value='192.0.2.1'))
        self.conn = self.enterContext(closing(personal._connect(':memory:')))
        self.conn.execute("INSERT INTO endpoints VALUES('p','http://proxy.invalid:8123')")
        self.conn.execute("INSERT INTO accesses VALUES('a','p','none',NULL,1,?,NULL)", (NOW - 100,))
        self.conn.execute("INSERT INTO personal(id,revision,provider,note,expires,limit_mb) VALUES('a',1,'Example','','',0)")
        self.stamp = NOW - 50

    async def once(self, limiter=None):
        answer = await check.check_one(self.store, self.access, self.endpoint, self.config,
                                        limiter or proxytool.Rate(0), self.rules)
        self.assertNotIn(MARKER, repr(answer))
        return answer

    async def mock(self, reply, limiter=None):
        def answer(request):
            if isinstance(reply, Exception):
                raise reply
            return reply
        with patch.object(check, 'private_client', return_value=httpx.AsyncClient(
                transport=httpx.MockTransport(answer), trust_env=False)) as client:
            response = await self.once(limiter)
            self.assertLessEqual(client.call_count, 1)
        return response

    def remember(self, answer):
        status, latency, country, observation, traffic, family = answer
        self.stamp += 1
        self.assertTrue(history.record(self.conn, 'a', 1, TARGET, observation, latency, self.stamp,
                                       country=country, traffic_bytes=traffic, family=family))
        self.assertNotIn(MARKER, '\n'.join(self.conn.iterdump()))
        return history.summary(self.conn, NOW)['a']

    async def test_real_transport_distinguishes_pinned_dial_and_post_connect_tls(self):
        async def refused(**kwargs):
            raise httpcore.ConnectError(MARKER) from ConnectionRefusedError(errno.ECONNREFUSED, MARKER)

        async def unreachable(**kwargs):
            raise httpcore.ConnectError(MARKER) from OSError(errno.ENETUNREACH, MARKER)

        async def not_resolved(**kwargs):
            raise httpcore.ConnectError(MARKER) from socket.gaierror(MARKER)

        for failure, expected in ((refused, 'proxy_error'), (unreachable, 'unknown'), (not_resolved, 'dns_error'),
                                  (httpcore.ConnectTimeout(MARKER), 'proxy_timeout')):
            with self.subTest(expected=expected), patch.object(AutoBackend, 'connect_tcp', side_effect=failure) as dial:
                # One address without a route, on a network that works.
                with patch.object(local_network, 'route_addresses', return_value=('192.0.2.5',)):
                    answer = await self.once()
                self.assertEqual(answer[3], expected)
                dial.assert_awaited_once()
                self.assertEqual((dial.await_args.kwargs['host'], dial.await_args.kwargs['port']), ('192.0.2.1', 8123))
        with (patch.object(AutoBackend, 'connect_tcp', side_effect=unreachable),
              patch.object(local_network, 'route_addresses', return_value=())):
            self.assertEqual((await self.once())[3], 'network_down')       # The Wi-Fi is switched off.
        for failure in (httpcore.ConnectError(MARKER), httpcore.ConnectTimeout(MARKER)):
            # Use HTTPcore's real CONNECT and TLS flow. The only substituted
            # object is the in-memory TCP stream, with no listener or socket.
            stream = AsyncMock(spec=httpcore.AsyncNetworkStream)
            stream.get_extra_info.return_value = None
            stream.read.return_value = b'HTTP/1.1 200 Connection established\r\n\r\n'
            stream.start_tls.side_effect = failure
            with self.subTest(tls=type(failure)), patch.object(AutoBackend, 'connect_tcp', return_value=stream):
                answer = await self.once()
                stream.start_tls.assert_awaited_once()
                self.assertEqual(answer[3], 'unknown')
                self.assertNotEqual(answer[0], 'passed')

    async def test_proxy_challenge_and_target_authentication_are_different(self):
        for mode, expected in (('none', 'auth_required'), ('http_basic', 'auth_failed')):
            self.access.mode = mode
            for reply in (httpx.Response(407), httpx.ProxyError('407 ' + MARKER)):
                result = await self.mock(reply)
                self.assertEqual((result[0], result[3]), (expected, expected))
        for code in (401, 403, 429, 500, 502, 503, 504):
            answer = await self.mock(httpx.Response(code))
            self.assertNotEqual(answer[0], 'passed')
            self.assertEqual(answer[3], 'target_unavailable' if code in (429, 503) else
                             'blocked' if code == 403 else 'service_error')
            self.remember(answer)
        for reply in (httpx.ProxyError('CONNECT refused 407'), httpx.ProxyError('502 ' + MARKER),
                      httpx.ConnectError(MARKER), httpx.ConnectTimeout(MARKER), ssl.SSLError(MARKER)):
            answer = await self.mock(reply)
            self.assertEqual(answer[3], 'unknown')
            current = self.remember(answer)
        self.assertEqual(current['failure_streak'], 0)
        self.assertIsNone(current['score'])
        self.assertIsNone(current['last_ok'])

    async def test_partial_body_is_unknown_even_after_http_200_and_matching_prefix(self):
        self.config = check.check_config(TARGET, contains='ok')
        for exc in (httpx.ReadError(MARKER), httpx.ReadTimeout(MARKER), httpx.RemoteProtocolError(MARKER)):
            async def interrupted():
                yield b'ok'
                raise exc
            answer = await self.mock(httpx.Response(200, content=interrupted()))
            self.assertNotEqual(answer[0], 'passed')
            self.assertEqual((answer[3], answer[4]), ('unknown', 2))
            current = self.remember(answer)
        self.assertIsNone(current['score'])
        self.assertEqual(current['sites'][0]['unknown'], 3)
        self.assertIsNone(current['sites'][0]['success_rate'])
        mismatch = await self.mock(httpx.Response(200, content=b'missing'))
        self.assertEqual(mismatch[3], 'content_mismatch')
        self.config = check.check_config(TARGET)
        blocked = await self.mock(httpx.Response(200, content=b'<form id="captcha"></form>'))
        self.assertEqual((blocked[0], blocked[3]), ('blocked', 'verification_required'))

    async def test_actual_network_outage_and_dns_failure_do_not_mark_the_access_bad(self):
        self.resolver.side_effect = socket.gaierror(MARKER)
        with patch.object(check, 'private_client') as client:
            self.assertEqual((await self.once())[3], 'dns_error')
            limiter = proxytool._CheckRun(0, self.config)
            self.resolver.side_effect = OSError(errno.ENETDOWN, MARKER)
            self.assertEqual((await self.once(limiter))[3], 'network_down')
            self.assertEqual(limiter.backoff['stop_reason'], 'LOCAL_NETWORK_UNAVAILABLE')
            client.assert_not_called()
        self.resolver.side_effect = None
        exc = httpx.ConnectError(MARKER)
        exc.__cause__ = OSError(errno.ENETDOWN, MARKER)
        self.assertEqual((await self.mock(exc))[3], 'network_down')

    async def test_pause_makes_no_retry_and_neutral_evidence_cannot_release_quarantine(self):
        for _ in range(3):
            current = self.remember(await self.mock(httpx.ProxyError('407 ' + MARKER)))
        self.assertTrue(current['quarantined'])
        for status in (429, 503):
            limiter = proxytool._CheckRun(0, self.config)
            original = httpx.Response(status, headers={'Retry-After':'60'})
            result = await self.mock(original, limiter)
            self.assertEqual(limiter.backoff['target_status'], status)
            self.assertEqual(result[0], 'target_unavailable')
            current = self.remember(result)
            self.assertEqual((current['failure_streak'], current['score']), (3, 0))
            with patch.object(check, 'private_client') as client:
                self.assertEqual((await self.once(limiter))[3], 'target_unavailable')
                client.assert_not_called()
        for error in (httpx.ConnectTimeout(MARKER), httpx.ReadTimeout(MARKER), httpx.Response(500)):
            current = self.remember(await self.mock(error))
            self.assertEqual(current['failure_streak'], 3)
        current = self.remember(await self.mock(httpx.Response(200)))
        self.assertFalse(current['quarantined'])
        self.assertEqual((current['score'], current['recent_checks']), (25, 4))

    async def test_inconsistent_success_and_failed_echo_never_create_exit_evidence(self):
        # Even a corrupted saved rule accepting an authentication response
        # must not turn a response body into trusted exit data.
        self.config['exit_lookup'] = True
        self.config['targets'][0]['statuses'] = [407, 429, 500]
        for status in self.config['targets'][0]['statuses']:
            answer = await self.mock(httpx.Response(status, content=b'11.0.0.1'))
            self.assertNotEqual(answer[0], 'passed')
            self.assertIsNone(answer[5])
        self.assertTrue(history.record(self.conn, 'a', 1, TARGET, 'passed', 4, NOW, country='DE', family=4))
        self.assertTrue(history.record(self.conn, 'a', 1, TARGET + '/other', 'unknown', 5, NOW, country='FR', family=6))
        current = history.summary(self.conn, NOW)['a']
        self.assertIsNone(current['exit_family'])
        groups = history.compare(self.conn, NOW)
        self.assertNotIn('FR', json.dumps(groups))

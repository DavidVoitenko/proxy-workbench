"""Desktop POST through a live loopback group, with faults before or after CONNECT."""
import asyncio
import os
import ssl
import unittest
from unittest.mock import Mock, patch

import httpcore
import httpx

from proxy_workbench.sites import owner_fetch, web_bot_auth, web_bot_keys
from tests.sites import test_owner_fetch_integrated as integrated, test_web_bot_https as wire


SETTING = 'PROXY_WORKBENCH_FETCH_MAX_RETRIES'


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX key storage')
class FetchRecovery(unittest.TestCase):
    post = integrated.LiveGroupFetch.post

    def start(self, setting='2'):
        self.enterContext(patch.dict(os.environ, {SETTING: setting}))
        integrated.LiveGroupFetch.setUp(self)
        self.manager = self.desktop.app.groups()
        self.bound = self.manager.fetch_binding(self.body['group'], country='DE')

    def fail_connect(self, failures=1, *, error=httpcore.ConnectError, on_failure=None):
        # Keep the real HTTPX trace, proxy handling and TLS verification.
        original = httpcore.AnyIOBackend.connect_tcp
        calls = []

        async def connect(backend, host, port, **kwargs):
            calls.append((host, port))
            if len(calls) <= failures:
                if on_failure:
                    await asyncio.to_thread(on_failure)
                raise error('synthetic-private')
            return await original(backend, host, port, **kwargs)

        self.enterContext(patch.object(httpcore.AnyIOBackend, 'connect_tcp', connect))
        return calls

    def test_budget_requires_owner_and_caller(self):
        self.start('1')
        os.environ[SETTING] = '2'
        for value in (True, False, '1', 1.0, -1, 2, None, {}):
            with self.subTest(value=value):
                self.assertEqual(self.post(retries=value).status_code, 400)
        for setting in ('', '0', '01', '-1', '3', 'true', ' 1'):
            os.environ[SETTING] = setting
            with self.assertRaisesRegex(owner_fetch.OwnerFetchError, 'invalid_request'):
                owner_fetch.OwnerFetch.configured().submit(dict(self.body, retries=1), self.desktop.app.groups)
        self.assertEqual(self.post(retries=1, url=self.target + '/other').status_code, 403)
        self.assertEqual(self.post(retries=1, country='FR').status_code, 409)
        self.assertFalse(self.server.tunnels)
        calls = self.fail_connect()
        self.assertEqual(self.post().json(), {'code': 'fetch_failed'})
        self.assertEqual(len(calls), 1)
        self.assertFalse(self.server.requests)

    def test_two_failures_one_tunnel_one_signed_get(self):
        self.start()
        calls = self.fail_connect(2)
        with patch.object(self.manager, 'fetch_binding', wraps=self.manager.fetch_binding) as lookup:
            reply = self.post(retries=2)
        self.assertEqual(reply.status_code, 200, reply.text)
        self.assertEqual(reply.json()['attempts'], 3)
        self.assertEqual(lookup.call_count, 3)
        lookup.assert_called_with(self.body['group'], country='DE')
        self.assertEqual(calls, [('127.0.0.1', self.bound.port)] * 3)
        self.assertEqual([path for path, _ in self.server.tunnels], ['echo.example.test:443'])
        (path, fields), = self.server.requests
        self.assertEqual(path, '/ready')
        verifier = web_bot_auth.Verifier(self.directory, agent=wire.AGENT, origin=wire.ORIGIN)
        self.assertEqual(verifier.verify('GET', self.target, fields), self.directory['keys'][0]['kid'])

    def test_connect_timeout_budget_exhausted(self):
        self.start()
        calls = self.fail_connect(3, error=httpcore.ConnectTimeout)
        reply = self.post(retries=1)
        self.assertEqual(reply.status_code, 504)
        self.assertEqual(reply.json(), {'code': 'timeout', 'attempts': 2})
        self.assertEqual(len(calls), 2)
        self.assertFalse(self.server.tunnels)

    def test_replaced_listener_is_not_reacquired(self):
        self.start()

        def replace_listener():
            for action in ('stop', 'start'):
                self.manager.action(dict(action=action, id=self.body['group']))

        calls = self.fail_connect(on_failure=replace_listener)
        reply = self.post(retries=2)
        self.assertEqual(reply.status_code, 409)
        self.assertEqual(reply.json(), {'code': 'group_changed', 'attempts': 1})
        self.assertEqual(len(calls), 1)
        self.assertFalse(self.server.tunnels)

    def test_changed_key_cancels_retry(self):
        self.start()
        calls = self.fail_connect()
        with patch.object(web_bot_keys, 'load', side_effect=[web_bot_keys.load(self.home / 'owner.pem'), self.private]):
            reply = self.post(retries=1)
        self.assertEqual(reply.status_code, 503)
        self.assertEqual(reply.json(), {'code': 'signer_unavailable', 'attempts': 1})
        self.assertEqual(len(calls), 1)
        self.assertFalse(self.server.tunnels)

    def test_consent_revoked_before_retry(self):
        self.start()
        owner = self.desktop.app.owner_fetch
        calls = self.fail_connect(on_failure=lambda: setattr(owner, '_max_retries', 0))
        self.assertEqual(self.post(retries=1).json(), {'code': 'scope_refused', 'attempts': 1})
        self.assertEqual(len(calls), 1)
        self.assertFalse(self.server.tunnels)

    def test_tls_failure_and_missing_trace_are_terminal(self):
        self.start()
        calls = self.fail_connect(0)
        with patch.object(ssl, 'create_default_context', return_value=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)):
            self.assertEqual(self.post(retries=2).json(), {'code': 'fetch_failed', 'attempts': 1})
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(self.server.tunnels), 1)
        self.assertFalse(self.server.requests)
        with patch.object(httpx.AsyncClient, 'send', side_effect=httpx.ConnectError('ambiguous')) as send:
            self.assertEqual(self.post(retries=2).json(), {'code': 'fetch_failed', 'attempts': 1})
        send.assert_awaited_once()

    def test_signing_failure_prevents_first_transport_attempt(self):
        self.start()
        with patch.object(web_bot_auth.Signer, 'headers', side_effect=web_bot_auth.AuthError('invalid_clock')):
            self.assertEqual(self.post(retries=2).json(), {'code': 'signer_unavailable', 'attempts': 0})
        self.assertFalse(self.server.tunnels)

    def test_uncertain_send_after_get_is_never_retried(self):
        self.start()
        original = httpx.AsyncClient.send

        async def disconnect(client, request, **kwargs):
            response = await original(client, request, **kwargs)
            await response.aclose()
            raise httpx.ConnectError('ambiguous after GET')

        with patch.object(httpx.AsyncClient, 'send', disconnect):
            self.assertEqual(self.post(retries=2).json(), {'code': 'fetch_failed', 'attempts': 1})
        self.assertEqual(len(self.server.tunnels), 1)
        self.assertEqual(len(self.server.requests), 1)

    def test_refusals_do_not_trigger_recovery(self):
        self.start()
        statuses = (302, 403, 500, 503)
        self.server.answers = [(s, b'private') for s in statuses]
        for status in statuses:
            self.assertEqual(self.post(retries=2).json(), dict(status=status, headers={}, body_base64='',
                                                               bytes=0, attempts=1))
        self.assertEqual(self.post(retries=2).json()['code'], 'service_pause')
        self.assertEqual(len(self.server.requests), len(statuses))
        self.assertEqual(len(self.server.tunnels), len(statuses))

    def test_scoped_script_recovers_once_then_observes_pause(self):
        self.start()
        self.server.answers = [(429, b'private')]
        calls = self.fail_connect()
        with httpx.Client(base_url=self.desktop.client.base_url, trust_env=False) as client:
            headers = {'X-Workbench-Fetch-Token': self.capability}
            body = dict(self.body, retries=2)
            result = client.post('/api/fetch', headers=headers, json=body)
            self.assertEqual(result.json(), dict(status=429, headers={}, body_base64='', bytes=0, attempts=2))
            paused = client.post('/api/fetch', headers=headers, json=body)
            self.assertEqual(paused.status_code, 429)
            self.assertEqual(paused.json()['code'], 'service_pause')
        self.assertEqual(len(calls), 2)
        self.assertEqual(len(self.server.tunnels), 1)
        self.assertEqual(len(self.server.requests), 1)
        self.assertNotIn(self.capability, repr(self.server.requests))

    def test_body_limit_after_connection_recovery(self):
        self.start()
        self.server.answers = [(200, b'x' * (owner_fetch.MAX_BODY + 1))]
        calls = self.fail_connect()
        self.assertEqual(self.post(retries=2).json(), {'code': 'too_large', 'attempts': 2})
        self.assertEqual(len(calls), 2)
        self.assertEqual(len(self.server.requests), 1)

    def test_backoff_shares_transfer_deadline(self):
        self.start()
        calls = self.fail_connect()
        signer = web_bot_auth.Signer(self.private, agent=wire.AGENT, origin=wire.ORIGIN)
        # Stretch just the retry wait beyond the deadline, leaving ample
        # time to create the first transport even on a busy test machine.
        clock = Mock(wraps=asyncio)
        clock.sleep = lambda delay: asyncio.sleep(2)
        with patch.object(owner_fetch, 'asyncio', clock), self.assertRaises(owner_fetch.OwnerFetchError) as caught:
            owner_fetch.fetch(self.target, port=self.bound.port, signer=signer, timeout=.5,
                              binding=lambda: self.manager.verify_listener_binding(self.bound),
                              retries=2, reauthorize=lambda: self.fail('expired'))
        self.assertEqual((caught.exception.code, caught.exception.attempts), ('timeout', 1))
        self.assertEqual(len(calls), 1)
        self.assertFalse(self.server.tunnels)

"""Remote failures stay cheap and never lock the local operator out."""
import asyncio
import base64
from concurrent.futures import ThreadPoolExecutor
import io
import json
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.gateway import server as gateway
from proxy_workbench.base.auth_backoff import AuthBackoff
from tests.web.api.test_apiv1_service import ADMIN, FakeKeys, FakeService, READER
from tests.gateway.test_gateway_regressions import stream_pair, WireCase


REMOTE = '192.0.2.14'
WRONG = 'secret-fixture-wrong'


class APIBackoffTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.keys = FakeKeys([ADMIN, READER])
        self.api = apiv1.ApiV1(FakeService(), self.keys, clock=lambda: self.now)

    def request(self, peer, secret=WRONG):
        return self.api.handle(apiv1.Request(
            'GET', '/v1/jobs', client_host=peer,
            headers={'Host': 'localhost', 'Authorization': 'Bearer ' + secret, 'X-Forwarded-For': '127.0.0.1'}))

    def test_concurrent_burst_charges_only_ten_verifications_and_does_not_log_secrets(self):
        with self.assertLogs('proxy_workbench.base.auth_backoff') as logs, \
                patch.object(self.keys, 'verify', wraps=self.keys.verify) as verify, \
                ThreadPoolExecutor(max_workers=12) as workers:
            replies = list(workers.map(self.request, [REMOTE, '::ffff:' + REMOTE] * 50))
            self.assertEqual(verify.call_count, 10)
        statuses = [r.status_code for r in replies]
        self.assertEqual((statuses.count(401), statuses.count(429)), (10, 90))
        self.assertEqual(len(self.keys.audit_log), 10)
        self.assertEqual(len(logs.output), 1)
        self.assertIn(REMOTE, logs.output[0])
        self.assertNotIn(WRONG, json.dumps([logs.output, self.keys.audit_log, [r.json() for r in replies]]))
        blocked = self.request(REMOTE, ADMIN.key_id)
        self.assertEqual((blocked.status_code, dict(blocked.headers)['Retry-After']), (429, '60'))
        for peer in ('127.0.0.1', '::1', '::ffff:127.0.0.1', '192.0.2.15'):
            self.assertEqual(self.request(peer, ADMIN.key_id).status_code, 200)

    def test_permission_denials_and_loopback_do_not_trigger_login_backoff(self):
        for _ in range(12):
            self.assertEqual(self.request(REMOTE, READER.key_id).status_code, 403)
            self.assertEqual(self.request('127.0.0.1').status_code, 401)
        self.assertEqual(self.request(REMOTE, ADMIN.key_id).status_code, 200)
        self.assertEqual(self.request('127.0.0.1', ADMIN.key_id).status_code, 200)

    def test_rolling_window_escalation_expiry_and_bounded_state(self):
        guard = AuthBackoff('test', clock=lambda: self.now, capacity=4)
        for _ in range(9):
            guard.failed(REMOTE)
        self.now += 60
        guard.failed(REMOTE)
        self.assertEqual(guard.retry_after(REMOTE), 0)
        with self.assertLogs('proxy_workbench.base.auth_backoff'):
            for delay in (60, 120, 240, 480, 900, 900):
                for _ in range(10):
                    guard.failed(REMOTE)
                self.assertEqual(guard.retry_after(REMOTE), delay)
                self.now += delay
                self.assertEqual(guard.retry_after(REMOTE), 0)
            self.now += 3600
            for _ in range(10):
                guard.failed(REMOTE)
            self.assertEqual(guard.retry_after(REMOTE), 60)
        for i in range(20):
            guard.failed(f'192.0.2.{i+1}')
        self.assertEqual(len(guard._peers), 4)

    def test_legacy_and_v1_on_the_same_listener_share_one_remote_limit(self):
        home = self.enterContext(tempfile.TemporaryDirectory())
        with patch.object(api, 'key_manager', return_value=None):
            server = self.enterContext(api.make_api_server(home, port=0, token='local-fixture'))

        def send(path, peer=REMOTE, secret=WRONG, *, upload=False):
            method = 'POST' if upload else 'GET'
            length = 'Content-Length: 1000000\r\n' if upload else ''
            data = (f'{method} {path} HTTP/1.0\r\nHost: localhost\r\n'
                    f'Authorization: Bearer {secret}\r\n{length}\r\n').encode()
            sent = bytearray()

            class Input(io.BytesIO):
                def read(self, *args):
                    raise AssertionError('blocked sender must not trigger a body read')

            class Transport:
                def makefile(self, *args):
                    return Input(data)

                def sendall(self, chunk):
                    sent.extend(chunk)

                def settimeout(self, seconds):
                    pass

            server.RequestHandlerClass(Transport(), (peer, 1234), server)
            return int(sent.split()[1])

        with self.assertLogs('proxy_workbench.base.auth_backoff'):
            for _ in range(5):
                self.assertEqual(send('/status'), 401)
                self.assertEqual(send('/v1/jobs'), 401)
        self.assertEqual(send('/status'), 429)
        self.assertEqual(send('/v1/jobs'), 429)
        self.assertEqual(send('/v1/checks/run', upload=True), 429)
        self.assertEqual(send('/status', '127.0.0.1', 'local-fixture'), 200)


class GatewayBackoffTests(WireCase):
    async def test_http_and_socks_share_a_limit_and_loopback_still_authenticates(self):
        running = gateway.Gateway(gateway.Pool(self.home), token='valid-fixture')

        async def send(payload, peer=REMOTE):
            (reader, writer), remote = stream_pair()
            writer.write(payload)
            writer.write_eof()
            with patch.object(remote[1], 'get_extra_info', return_value=(peer, 1234)):
                await asyncio.wait_for(running.handle(*remote), 1)
            return await reader.read()

        def http(secret):
            auth = base64.b64encode(('client:' + secret).encode())
            return b'GET /status HTTP/1.1\r\nProxy-Authorization: Basic ' + auth + b'\r\n\r\n'

        socks = b'\x05\x01\x02\x01\x01u' + bytes([len(WRONG)]) + WRONG.encode()
        with self.assertLogs('proxy_workbench.base.auth_backoff') as logs:
            for _ in range(5):
                self.assertIn(b' 407 ', await send(http(WRONG)))
                self.assertEqual(await send(socks), b'\x05\x02\x01\x01')
        self.assertNotIn(WRONG, str(logs.output))
        with patch.object(running, 'password_ok', side_effect=AssertionError('blocked login')):
            self.assertIn(b' 429 ', await send(http('valid-fixture')))
            self.assertEqual(await send(socks), b'\x05\xff')
        self.assertIn(b' 200 ', await send(http('valid-fixture'), '127.0.0.1'))

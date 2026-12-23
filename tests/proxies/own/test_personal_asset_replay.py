"""One-way offline replay on a real private listener with local fixtures."""
from contextlib import closing
import select
import socket
import time
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import desk as personal, check as personal_check
from proxy_workbench.desktop.updates import version_notice
from tests.proxies.own import test_personal_asset_cache as cache
from tests.proxies.own.test_provider_limits import PASSED
from tests.support.web_support import ServerFixture


class ReplayListener(unittest.TestCase):
    setUp = cache.PrivateCacheTests.setUp
    connect = cache.PrivateCacheTests.connect
    add = cache.PrivateCacheTests.add
    check = cache.PrivateCacheTests.check
    wait = cache.PrivateCacheTests.wait
    forward = cache.PrivateCacheTests.forward
    warm = cache.PrivateCacheTests.warm
    counters = cache.PrivateCacheTests.counters
    read = cache.PrivateCacheTests.read
    send = cache.PrivateCacheTests.send
    upstream_request = cache.PrivateCacheTests.upstream_request
    reply = cache.PrivateCacheTests.reply

    def idle(self):
        deadline = time.monotonic() + 2
        while self.gateway.tasks and time.monotonic() < deadline:
            time.sleep(.005)
        self.assertFalse(self.gateway.tasks)

    def test_api_confirmation_bound_to_one_listener(self):
        with patch.object(version_notice.VersionNotice, 'start'):
            server = self.enterContext(closing(ServerFixture(self.home)))
        self.desk = server.app.personal
        self.desk._factory = lambda: None
        self.access = self.add('Example', 'sample')
        with patch.object(personal_check, 'check_one', return_value=PASSED):
            self.check(self.access)
            self.desk.worker.join(3)
        info = self.connect(asset_cache_origins=[cache.ORIGIN])
        payload = dict(binding=info['asset_replay']['binding'], confirm=True)

        def post(data):
            return server.client.post('/api/personal/asset-replay', json=data)

        for body in ({}, dict(payload, confirm=1), dict(payload, confirm=False),
                     dict(payload, extra=True), dict(payload, binding=True)):
            self.assertEqual(post(body).status_code, 400)
        self.assertFalse(post(payload).json()['entered'])
        self.forward()
        self.idle()
        self.desk.handle('disconnect', {})
        self.warm()
        self.idle()
        self.assertNotEqual(post(payload).status_code, 200)
        self.assertFalse(self.gateway.asset_cache.replay_only)
        payload['binding'] = self.listener.info()['asset_replay']['binding']
        pending = self.send('/other.png')
        upstream = self.upstream_request()
        self.assertFalse(post(payload).json()['entered'])
        self.reply(upstream)
        self.read(pending)
        self.idle()
        result = post(payload)
        self.assertEqual(result.status_code, 200)
        self.assertTrue(result.json()['entered'])
        self.assertTrue(result.json()['listener']['asset_replay']['active'])
        self.assertNotIn('static.invalid', result.text)
        self.assertFalse(post(payload).json()['entered'])
        count, charged = self.resolve.await_count, self.listener.total_bytes()
        self.assertEqual(self.read(self.send()), b'public-asset')
        self.read(self.send('/not-in-cache.png'), 504)
        self.read(self.send(extra=b'Cookie: private=1\r\n'), 504)
        self.assertEqual(self.listener.info()['asset_replay']['misses'], 2)
        self.assertFalse(select.select([self.upstream], [], [], 0)[0])
        self.assertEqual((self.resolve.await_count, self.listener.total_bytes()), (count, charged))
        self.desk.handle('disconnect', {})
        self.assertFalse(self.connect(asset_cache_origins=[cache.ORIGIN])['asset_replay']['active'])
        self.forward(body=b'fresh')

    def test_admission_loss_and_stalled_handshake_do_not_enable_fallback(self):
        self.warm()
        self.idle()
        body = dict(binding=self.listener.info()['asset_replay']['binding'], confirm=True)
        with socket.create_connection(('127.0.0.1', self.listener.port), timeout=3) as sock:
            sock.sendall(b'G')
            until = time.monotonic() + 2
            while not self.gateway.tasks and time.monotonic() < until:
                time.sleep(.005)
            self.assertTrue(self.gateway.tasks)
            self.assertFalse(self.desk.handle('asset-replay', body)['entered'])
        self.idle()
        self.assertTrue(self.desk.handle('asset-replay', body)['entered'])
        with patch.object(self.gateway, '_cache_policy', side_effect=ValueError('no access')):
            self.read(self.send(), 502)
        self.read(self.send(), 504)
        self.assertTrue(self.gateway.asset_cache.replay_only)
        self.assertFalse(select.select([self.upstream], [], [], 0)[0])
        self.resolve.assert_awaited_once()

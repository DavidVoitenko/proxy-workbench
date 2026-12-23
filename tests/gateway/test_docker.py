"""Deployment probes against disposable databases and loopback listeners only."""
from contextlib import closing, redirect_stderr
import io
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api
from proxy_workbench.gateway import container_health as health, server as gateway
from proxy_workbench.base.storage import db
from proxy_workbench.gateway.rotation import pools
from tests.support.offline_guard import offline_network


class DockerHealthTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.env = {health.API_TOKEN: 'api-fixture', health.GATEWAY_TOKEN: 'gateway-fixture',
                    'PROXY_WORKBENCH_DATA': str(self.home), 'PW_WATCH_MINUTES': '30'}
        self.enterContext(patch.dict(os.environ, self.env))
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])

    def test_preflight_refuses_invalid_or_shared_passwords_without_logging_them(self):
        for api_key, password in (('', 'gateway-fixture'), ('api-fixture', ''),
                                  ('api-fixture', 'api-fixture'), ('api-fixture', ' '),
                                  ('bad\r\nheader', 'gateway-fixture'), ('api-fixture', 'x' * 256)):
            with patch.dict(os.environ, {health.API_TOKEN: api_key, health.GATEWAY_TOKEN: password}), \
                    redirect_stderr(io.StringIO()) as errors:
                self.assertEqual(health.main(['preflight']), 1)
                self.assertNotIn('fixture', errors.getvalue())
        self.assertEqual(health.main(['preflight']), 0)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_preflight_never_replaces_unwritable_data(self):
        existing = self.home / db.DB_FILENAME
        existing.write_bytes(b'preserve this')
        with patch.object(health.os, 'access', return_value=False), redirect_stderr(io.StringIO()):
            self.assertEqual(health.main(['preflight']), 1)
        self.assertEqual(existing.read_bytes(), b'preserve this')

    def test_watch_cannot_become_a_restarting_one_shot(self):
        for value in ('0', '-1', 'NaN', 'inf', 'n/a'):
            with self.assertRaisesRegex(ValueError, 'PW_WATCH_MINUTES'):
                health.preflight(self.home, dict(self.env, PW_WATCH_MINUTES=value))

    def test_probe_does_not_create_a_database_or_change_saved_pool_settings(self):
        path = self.home / db.DB_FILENAME
        self.assertEqual(health.main(['check']), 1)
        self.assertFalse(path.exists())
        with closing(pools.PoolStore.open(path, migrate=db.migrate)) as store:
            expected = store.create('test', collection_id=db.PUBLIC_COLLECTION_ID, profile_id='fixture',
                                    desired=4, minimum=2, reserve=1)
            self.assertEqual(health.main(['check']), 0)
        self.assertEqual(health.main(['preflight']), 0)
        with closing(pools.PoolStore.open(path)) as reopened:
            self.assertEqual(reopened.get('test'), expected)

    def test_authenticated_api_status_handles_an_empty_pool_and_rejects_bad_auth(self):
        server = api.make_api_server(self.home, host='127.0.0.1', port=0, token=self.env[health.API_TOKEN])
        thread = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': .02}, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)
        self.assertTrue(health.service_ready('api', self.env, port=server.server_port))
        self.assertFalse(health.service_ready('api', {health.API_TOKEN: 'wrong'}, port=server.server_port))

    def test_gateway_status_is_local_and_never_opens_an_upstream(self):
        listener = gateway.Background(self.home, host='127.0.0.1', port=0, token=self.env[health.GATEWAY_TOKEN])
        self.addCleanup(listener.close)
        with patch.object(listener.gateway, 'connect', side_effect=AssertionError('unexpected upstream')) as connect:
            self.assertTrue(health.service_ready('gateway', self.env, port=listener.port))
            self.assertFalse(health.service_ready('gateway', {health.GATEWAY_TOKEN: 'wrong'}, port=listener.port))
            connect.assert_not_called()

    def test_unhealthy_or_invalid_responses_fail_without_following_redirects(self):
        for code, body in [(302, b''), (200, b'<html>'), (200, b'{}'), (200, b'{"available":0,"reader_state":"broken"}')]:
            with patch.object(health.http.client, 'HTTPConnection') as client:
                response = client.return_value.getresponse.return_value.__enter__.return_value
                response.status = code
                response.read.return_value = body
                self.assertEqual(health.main(['api']), 1)
                client.assert_called_once_with('127.0.0.1', 8765, timeout=3)
                client.return_value.request.assert_called_once()

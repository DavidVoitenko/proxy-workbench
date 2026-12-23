"""Loopback-only owned listeners. No settings backend, upstream dials or system vault reads."""
from dataclasses import asdict
import json
import os
import select
import sys
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import server as gateway
from proxy_workbench.proxies.own import history as personal_history
from proxy_workbench.network import system_proxy, system_proxy_gateway as target
from tests.gateway import test_gateway
from tests.proxies.own import test_listener_device_usage as metered, test_personal_gateway_limits as private


class _Probe:
    def denied(self, call, *args, **kwargs):
        with self.assertRaisesRegex(system_proxy.ProxyError, '^gateway_unavailable$') as error:
            call(*args, **kwargs)
        self.assertIsNone(error.exception.__context__)


class GatewayProbe(_Probe, unittest.TestCase):
    add = private.ListenerLimits.add
    check = private.ListenerLimits.check
    connect = private.ListenerLimits.connect

    def setUp(self):
        private.ListenerLimits.setUp(self)
        self.app = SimpleNamespace(mutex=threading.RLock(), personal=self.desk, gateway=None)
        self.enterContext(patch.object(gateway, 'local_interface_addresses', side_effect=AssertionError))
        self.enterContext(patch.object(gateway, 'lan_interfaces', side_effect=AssertionError))

    def public(self, *, port=0, token=None):
        runner = gateway.Background(self.home, host='127.0.0.1', port=port, token=token)
        self.addCleanup(runner.close)
        self.app.gateway = runner
        return runner

    def publish(self):
        directory = self.home / 'exports'
        directory.mkdir(exist_ok=True)
        (directory / 'ranked.json').write_text(json.dumps([test_gateway.row('http://127.0.0.1:31000')]))

    def test_requires_exact_personal_selection_without_touching_credentials(self):
        self.denied(target.select, self.app)
        self.connect()
        with patch.object(self.desk._session, 'get', side_effect=AssertionError) as secret:
            choice = target.select(self.app)
            self.assertTrue(choice.personal)
            self.assertEqual(choice.port, self.listener.port)
            first = choice.probe(choice.port)
            self.assertEqual(first, choice.probe(choice.port))
            self.assertEqual((first.personal, first.host, first.available, first.requires_password),
                             (True, '127.0.0.1', 1, False))
            for marker in ('private.invalid', 'private-password', self.access, str(self.home)):
                self.assertNotIn(marker, json.dumps(asdict(first)) + repr(choice))
            secret.assert_not_called()
        self.assertFalse(select.select([self.upstream], [], [], 0)[0])
        self.resolve.assert_not_awaited()
        self.denied(choice.probe, choice.port + 1)
        self.denied(target.select, self.app, allow_public=True)
        with patch.object(self.listener.gateway, 'token', 'synthetic-only'):
            self.denied(choice.probe, choice.port)
        self.desk.handle('disconnect', {})
        self.denied(choice.probe, choice.port)

    def test_new_failure_unmatched_or_old_measurement_is_unavailable(self):
        self.connect()
        choice = target.select(self.app)
        conn = self.desk._db['session']
        with self.desk.lock:
            self.assertTrue(personal_history.record(conn, self.access, 1, 'https://other.invalid/', 'proxy_error',
                                                    12, time.time()))
        self.denied(choice.probe, choice.port)
        with self.desk.lock:
            conn.execute('UPDATE personal SET checked_at=?', (time.time() - 901,))
        self.denied(target.select, self.app)

    def test_quota_vault_and_denylist_changes_invalidate_personal_route(self):
        self.desk.handle('update', dict(ids=[self.access], provider='Alpha', limit_mb=1))
        self.connect()
        choice = target.select(self.app)
        with patch.object(self.listener.gateway.traffic_budget, '_used', 1_000_000):
            self.denied(choice.probe, choice.port)
        self.home.joinpath('denylist.txt').write_text(self.listener.gateway.endpoint.canonical + '\n')
        self.denied(choice.probe, choice.port)
        self.home.joinpath('denylist.txt').write_text('')
        self.assertEqual(choice.probe(choice.port).available, 1)
        self.desk._session.lock()
        self.denied(choice.probe, choice.port)

    def test_busy_desk_and_stalled_loop_are_bounded(self):
        self.connect()
        choice = target.select(self.app)
        with self.desk.lock:
            started = time.monotonic()
            self.denied(choice.probe, choice.port)
            self.assertLess(time.monotonic() - started, 1)
        ready, resume = threading.Event(), threading.Event()

        def wait():
            ready.set()
            resume.wait(3)

        self.listener.loop.call_soon_threadsafe(wait)
        try:
            self.assertTrue(ready.wait(1))
            started = time.monotonic()
            self.denied(choice.probe, choice.port)
            self.assertLess(time.monotonic() - started, 1.1)
        finally:
            resume.set()

    def test_explicit_public_choice_rejects_empty_authenticated_and_same_port_replacement(self):
        empty = self.public()
        self.denied(target.select, self.app, allow_public=True)
        empty.close()
        self.publish()
        protected = self.public(token='synthetic-only')
        self.denied(target.select, self.app, allow_public=True)
        protected.close()
        runner = self.public()
        self.denied(target.select, self.app)
        self.denied(target.select, self.app, allow_public=1)
        choice = target.select(self.app, allow_public=True)
        self.assertFalse(choice.personal)
        self.assertEqual(choice.probe(choice.port).available, 1)
        with self.app.mutex:
            self.denied(choice.probe, choice.port)
        runner.close()
        self.public(port=choice.port)
        self.denied(choice.probe, choice.port)
        new = target.select(self.app, allow_public=True)
        with self.app.gateway.gateway.pool.lock:
            self.app.gateway.gateway.pool.rows.clear()
        self.denied(new.probe, new.port)


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'requires private grant storage')
class MeteredProbe(_Probe, unittest.TestCase):
    setUp = metered.ListenerDeviceUsage.setUp
    check = metered.ListenerDeviceUsage.check
    issue = metered.ListenerDeviceUsage.issue
    policy = metered.ListenerDeviceUsage.policy
    connect = metered.ListenerDeviceUsage.connect

    def test_meter_revocation_is_observed_before_the_next_tick(self):
        self.policy(1024)
        self.connect()
        app = SimpleNamespace(mutex=threading.RLock(), personal=self.desk)
        choice = target.select(app)
        self.grants.revoke(self.device)
        self.denied(choice.probe, choice.port)
        self.assertFalse(select.select([self.upstream], [], [], 0)[0])

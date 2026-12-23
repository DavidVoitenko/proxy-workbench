"""Desktop-approved Compose watches. All HTTPS requests terminate on loopback."""
from contextlib import redirect_stderr
import hashlib
import io
import json
import os
import stat
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as entry
from proxy_workbench.integrations.monitor import crawl4ai as monitor
from tests.network import test_change_monitor193 as desktop
from tests.integrations.monitor.test_monitor182 import ARGS, PAGE


SECOND = 'https://site.test/second'


@unittest.skipUnless(os.name == 'posix' and os.geteuid() != 0, 'non-root Compose preparation')
class WatchSetup(unittest.TestCase):
    def setUp(self):
        # Reuse the real Desktop HTTP handler, synthetic approval and local TLS service.
        case = self.case = desktop.DesktopTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.invoke, self.root, self.server = case.invoke, case.root, case.server
        self.pause = self.enterContext(patch.object(monitor, 'time')).sleep
        self.args = ['--compose-dir', str(self.root), '--changedetection', *ARGS[1:], '--also-page', SECOND]

    def test_prepare_private_project(self):
        result = self.invoke(self.args)
        self.assertTrue(result['identity_verified'])
        self.assertEqual(result['watches'], 2)
        self.assertEqual(self.server.requests, ['/only', '/second'])
        self.assertEqual([host for host, _ in self.server.tunnels], ['site.test:443'] * 2)
        self.assertEqual(self.server.checks, ['/status'] * 2)
        self.pause.assert_called_once_with(1)
        self.case.run_worker.assert_not_called()
        seed = self.root / 'datastore/workbench-pages.json'
        proxy = self.root / 'proxies.json'
        env = self.root / 'monitor.env'
        self.assertEqual(json.loads(seed.read_bytes()), [ARGS[1], SECOND])
        self.assertEqual(list(json.loads(proxy.read_bytes())), ['workbench-personal'])
        self.assertEqual(json.loads(proxy.read_bytes())['workbench-personal']['url'], result['url'])
        digest = hashlib.sha256(proxy.read_bytes() + seed.read_bytes()).hexdigest()
        self.assertIn('MONITOR_WATCH_SHA256=' + digest, env.read_text().splitlines())
        for path in (seed, proxy, env):
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            for value in (desktop.TOKEN, desktop.ACCESS, 'PUBLIC', 'PRIVATE'):
                self.assertNotIn(value, path.read_text())
        self.assertEqual(self.invoke(self.args, 1)['code'], 'empty_private_directory_required')
        self.assertEqual(len(self.server.requests), 2)

    def test_manual_port_cannot_seed_watches(self):
        err = io.StringIO()
        with redirect_stderr(err):
            status = entry.main(['change-monitor', '--personal-port', str(self.server.server_port),
                                 '--confirm-personal', *self.args])
        self.assertEqual(status, 1)
        self.assertEqual(json.loads(err.getvalue()), dict(ok=False, code='invalid_arguments'))
        self.assertFalse(self.server.checks)
        self.assertFalse(list(self.root.iterdir()))

    def test_validate_before_network(self):
        for args in (self.args[2:], self.args + ['--state-dir', 'PRIVATE'], self.args + ['--compose-worker', 'x'],
                     self.args + ['--also-page', ARGS[1]], self.args + ['--also-page', 'https://other.test/x'],
                     self.args + ['--also-page', SECOND + '?private'], self.args[:6],
                     self.args + ['--also-page', SECOND] * 4,
                     [*self.args[:3], 'https://changedetection.io/share/x', '--confirm-owner',
                      'changedetection.io', '--owner-meta', 'PUBLIC']):
            self.invoke(args, 1)
            self.assertEqual(self.case.reads, 0)
        self.assertFalse(self.server.checks)
        self.assertFalse(list(self.root.iterdir()))

    def test_later_refusal_or_change_leaves_no_launch_settings(self):
        for failure, code in [('revoked', 'personal_route_unavailable'), ('port', 'personal_route_changed'),
                              ('marker', 'ownership_unverified'), ('redirect', 'service_refused')]:
            self.server.body, self.server.code = PAGE, 200
            self.server.requests.clear()
            self.case.changes = {4: failure}

            def change(_):
                if failure == 'marker':
                    self.server.body = PAGE.replace(b'PUBLIC', b'wrong')
                if failure == 'redirect':
                    self.server.code = 302

            self.pause.side_effect = change
            self.assertEqual(self.invoke(self.args, 1)['code'], code)
            expected = ['/only', '/second'] if failure in ('marker', 'redirect') else ['/only']
            self.assertEqual(self.server.requests, expected)
            self.assertFalse(list(self.root.iterdir()))

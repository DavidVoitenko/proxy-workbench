"""Loopback-only acceptance of the macOS pool watch lab, with an opt-in pinned binary."""

from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from tests.offline_guard import offline_network

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'packaging'))
import vpn_core_lab as lab
from vpn_relay_fixture import local_relays


class PoolWatchLab(unittest.TestCase):
    def setUp(self):
        problems = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, problems, [])

    def test_requires_macos_and_one_mode(self):
        with patch.object(lab.subprocess, 'Popen', side_effect=AssertionError('unexpected process')):
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                lab.main(['--archive', 'unused', '--pool-watch', '--relay-test'])
            self.assertEqual(error.exception.code, 2)
            with patch.object(sys, 'platform', 'linux'):
                with self.assertRaisesRegex(lab.VpnError, 'sandbox_unavailable'):
                    lab.run(Path('unused'), pool_watch=True)

    def test_preflight_failure_releases_the_two_approvals(self):
        from vpn_pool_watch_fixture import approved

        with tempfile.TemporaryDirectory() as home, local_relays(True) as relays:
            with self.assertRaisesRegex(lab.VpnError, 'preflight_failed'):
                with approved(Path(home), relays) as watch:
                    self.assertEqual(len(watch.pool.resolve()), 2)
                    self.assertTrue(all(exit.entry.endpoint.host == '127.0.0.1' for exit in watch.exits))
                    raise lab.VpnError('preflight_failed')
            with self.assertRaisesRegex(lab.VpnError, 'approval_required'):
                watch.pool.resolve()
            for server in (relays.trap, relays.first, relays.second):
                self.assertFalse(server.tunnel or server.seen or server.invalid)

    @unittest.skipUnless(sys.platform == 'darwin' and os.environ.get('PROXY_WORKBENCH_TEST_CORE_ARCHIVE'),
                         'requires macOS and an explicitly selected local core archive')
    def test_real_provider_reload_and_stop(self):
        output = io.StringIO()
        with redirect_stdout(output):
            code = lab.main(['--archive', os.environ['PROXY_WORKBENCH_TEST_CORE_ARCHIVE'], '--pool-watch'])
        report = json.loads(output.getvalue())
        self.assertEqual(code, 0, report)
        self.assertEqual(report['approved_counts'], [2, 1, 0])
        for key in ('ok', 'pool_watch', 'same_process', 'stop_on_expiry', 'child_stopped', 'approval_revoked'):
            self.assertIs(report[key], True)
        for key in ('automatic_updates', 'continued', 'delivered_after_update', 'stopped_streams'):
            self.assertEqual(report[key], 1)
        self.assertEqual(report['direct_requests'], 0)
        self.assertIs(report['tun'], False)
        for marker in ('127.0.0.1', 'upstream-fixture', 'approved.json', 'password'):
            self.assertNotIn(marker, output.getvalue())

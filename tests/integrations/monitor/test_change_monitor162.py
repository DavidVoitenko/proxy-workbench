"""Local Compose setup, with no Docker access or monitored pages."""
from contextlib import closing, redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as entry
from proxy_workbench.integrations.monitor import pages as change_monitor
from proxy_workbench.proxies.own import gateway as personal_gateway
from tests.support.offline_guard import offline_network


@unittest.skipUnless(os.name == 'posix', 'native Linux Compose setup')
class ComposePreparationTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.workspace = self.home / 'my monitor $HOME'
        self.workspace.mkdir(mode=0o700)
        self.enterContext(patch.dict(os.environ, HOME=str(self.home), HTTP_PROXY='http://PRIVATE',
                                     MONITOR_DATA='PRIVATE', COMPOSE_PROJECT_NAME='PRIVATE'))

    def test_command_checks_live_listener_and_sets_up_one_private_project(self):
        if not os.geteuid():
            self.skipTest('the Compose example requires a non-root owner')
        endpoint = SimpleNamespace(canonical='http://unreachable.invalid:1234')
        listener = self.enterContext(closing(personal_gateway.PersonalListener(
            self.home, endpoint, SimpleNamespace(id='PRIVATE'), None, None)))
        stream = io.StringIO()
        with redirect_stdout(stream):
            code = entry.main(['change-monitor', '--personal-port', str(listener.port), '--confirm-personal',
                               '--compose-dir', str(self.workspace), '--reuse-seconds', '600'])
        self.assertEqual(code, 0)
        report = json.loads(stream.getvalue())
        self.assertNotIn(str(self.home), stream.getvalue())
        self.assertFalse(report['identity_verified'])
        self.assertEqual(report['url'], f'http://127.0.0.1:{listener.port}')
        self.assertNotEqual(report['url'], report['monitor_url'])
        env = self.workspace / 'monitor.env'
        settings = dict(line.split('=', 1) for line in env.read_text().splitlines())
        self.assertRegex(settings.pop('COMPOSE_PROJECT_NAME'), r'^pwb-monitor-[0-9a-f]{16}$')
        ui_port = int(settings.pop('MONITOR_UI_PORT'))
        self.assertTrue(1024 <= ui_port <= 65535)
        self.assertEqual(report['monitor_url'], f'http://127.0.0.1:{ui_port}')
        proxy = self.workspace / 'proxies.json'
        data = self.workspace / 'datastore'
        self.assertEqual(settings, dict(MONITOR_DATA=f"'{data}'", MONITOR_PROXIES=f"'{proxy}'",
                                        MONITOR_UID=str(os.geteuid()), MONITOR_GID=str(os.getegid())))
        self.assertEqual(json.loads(proxy.read_bytes()), {'workbench-personal': {
            'label': 'Workbench personal', 'reuse_time_minimum': 600, 'url': report['url']}})
        self.assertFalse(list(data.iterdir()))
        for path, mode in ((env, 0o600), (proxy, 0o600), (data, 0o700)):
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), mode)

    def test_no_project_after_failed_listener_check(self):
        if not os.geteuid():
            self.skipTest('the Compose example requires a non-root owner')
        with patch.object(change_monitor, '_check', side_effect=change_monitor.MonitorError('gateway_unavailable')):
            with self.assertRaisesRegex(change_monitor.MonitorError, 'gateway_unavailable'):
                change_monitor.prepare(48001, confirmed=True, compose_dir=self.workspace)
        self.assertFalse(list(self.workspace.iterdir()))

    def test_unsafe_or_reused_workspace_fails_before_network(self):
        link = self.home / 'link'
        link.symlink_to(self.workspace, target_is_directory=True)
        quote = self.home / "unsafe'path"
        quote.mkdir(mode=0o700)
        public = self.home / 'public'
        public.mkdir()
        public.chmod(0o755)
        previous = self.workspace / 'monitor.env'
        previous.write_text('PRIVATE')
        with patch.object(change_monitor, '_check') as check:
            for root in (link, quote, public, self.workspace):
                with self.assertRaises(change_monitor.MonitorError):
                    change_monitor.prepare(48001, confirmed=True, compose_dir=root)
            with self.assertRaises(change_monitor.MonitorError):
                change_monitor.prepare(48001, confirmed=True, compose_dir=self.workspace,
                                       output=self.home / 'proxies.json')
            with patch.object(os, 'geteuid', return_value=0):
                with self.assertRaisesRegex(change_monitor.MonitorError, 'non_root_user_required'):
                    change_monitor.prepare(48001, confirmed=True, compose_dir=self.workspace)
            check.assert_not_called()
        self.assertEqual(previous.read_text(), 'PRIVATE')
        err = io.StringIO()
        with self.assertRaises(SystemExit), redirect_stderr(err):
            change_monitor.main(['--personal-port', '48001', '--confirm-personal',
                                 '--output', 'PRIVATE', '--compose-dir', str(self.workspace)])
        self.assertEqual(json.loads(err.getvalue()), {'ok': False, 'code': 'invalid_arguments'})

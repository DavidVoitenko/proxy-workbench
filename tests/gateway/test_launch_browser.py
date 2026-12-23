"""No browser process, desktop UI, external traffic or real gateway."""

from contextlib import redirect_stderr, redirect_stdout
import io
import os
from pathlib import Path
import subprocess
import sys
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import launch_browser, launch_local
from proxy_workbench.base.local_network import LocalHTTPServer
from tests.support.offline_guard import offline_network
from tests.gateway.test_launch_local import Fixture


class DiscoveryTests(unittest.TestCase):
    def test_only_standard_executable_locations_are_offered(self):
        with patch.object(sys, 'platform', 'darwin'), patch.object(Path, 'is_file', return_value=True), \
                patch.object(os, 'access', side_effect=lambda path, mode: path.name == 'Google Chrome'), \
                patch('shutil.which', side_effect=AssertionError):
            found = launch_browser.installed()
            self.assertEqual(list(found), ['chrome'])
            self.assertEqual(Path(found['chrome']).parts[-4:],
                             ('Google Chrome.app', 'Contents', 'MacOS', 'Google Chrome'))


class BrowserTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_GATEWAY_TOKEN='',
                                    PROXY_WORKBENCH_API_TOKEN='private-fixture',
                                    ALL_PROXY='private-fixture', NO_PROXY='*', no_proxy='*'))
        self.output = self.enterContext(redirect_stderr(io.StringIO()))
        self.server = LocalHTTPServer(('127.0.0.1', 0), Fixture)
        self.server.calls = []
        self.server.status = 200, b'{"available":1}'
        worker = threading.Thread(target=self.server.serve_forever, args=(.02,), daemon=True)
        worker.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(worker.join, 2)
        self.addCleanup(self.server.shutdown)
        self.port = str(self.server.server_port)
        self.flags = ['--port', self.port]
        self.found = {key: '/local/' + name for key, name in launch_browser.NAMES.items()}
        self.enterContext(patch.object(launch_browser, 'installed', return_value=self.found))
        self.run_child = self.enterContext(patch.object(subprocess, 'run'))

    def test_explicit_browser_has_fresh_profile_fixed_proxy_and_blank_page(self):
        profiles = []

        def child(command, *, env, shell, **kwargs):
            self.assertFalse(shell)
            proxy = f'http://127.0.0.1:{self.port}'
            self.assertEqual(env['HTTP_PROXY'], proxy)
            self.assertEqual(env['HTTPS_PROXY'], proxy)
            self.assertFalse({'NO_PROXY', 'no_proxy', 'PROXY_WORKBENCH_API_TOKEN', 'ALL_PROXY'} & env.keys())
            self.assertNotIn('private-fixture', str(env))
            self.assertEqual(command[0], self.found[key])
            self.assertEqual(command[1], '--proxy-server=' + proxy)
            self.assertTrue(command[2].startswith('--user-data-dir='))
            profile = Path(command[2].split('=', 1)[1])
            self.assertEqual(list(profile.iterdir()), [])
            self.assertNotIn(profile, profiles)
            profiles.append(profile)
            (profile / 'test').touch()
            self.assertEqual(command[3:], ['--no-first-run', '--no-default-browser-check',
                                           '--disable-background-networking', '--disable-sync', 'about:blank'])
            return subprocess.CompletedProcess(command, 17)

        self.run_child.side_effect = child
        for key in self.found:
            self.assertEqual(launch_local.main([*self.flags, '--browser', key]), 17)
            self.assertFalse(profiles[-1].exists())
        self.assertEqual(self.server.calls, [('/status', None, None)] * 3)
        self.assertIn(launch_browser.NOTICE, self.output.getvalue())

    def test_completed_equals_syntax_accepts_only_one_value_per_option(self):
        self.run_child.return_value = subprocess.CompletedProcess([], 0)
        flags = ['--browser=chrome', '--port=' + self.port]
        self.assertEqual(launch_local.main(flags), 0)
        self.assertEqual(self.run_child.call_args.args[0][0], self.found['chrome'])
        self.assertEqual(launch_local.main(flags + ['--browser', 'edge']), 2)
        self.assertEqual(launch_local.main(['--port', self.port, *flags]), 2)
        self.assertEqual(self.run_child.call_count, 1)
        self.assertEqual(self.server.calls, [('/status', None, None)])

    def test_macos_choice_is_data_and_selected_port_is_checked(self):
        self.run_child.side_effect = [
            subprocess.CompletedProcess([], 0, stdout='Microsoft Edge\n' + self.port + '\n'),
            subprocess.CompletedProcess([], 0)]
        with patch.object(sys, 'platform', 'darwin'):
            self.assertEqual(launch_local.main(['--choose-browser']), 0)
        dialog, launch = self.run_child.call_args_list
        self.assertEqual(dialog.args[0][0], '/usr/bin/osascript')
        self.assertFalse(dialog.kwargs['shell'])
        self.assertEqual(dialog.kwargs['env'], {})
        self.assertEqual(dialog.args[0][-3:], list(launch_browser.NAMES.values()))
        self.assertEqual(launch.args[0][:2], [self.found['edge'], '--proxy-server=http://127.0.0.1:' + self.port])
        self.assertEqual(self.server.calls, [('/status', None, None)])

    def test_cancel_invalid_choice_missing_gui_and_token_fail_closed(self):
        with patch.object(launch_browser, 'choose') as choose:
            with patch.dict(os.environ, PROXY_WORKBENCH_GATEWAY_TOKEN='private-fixture'):
                self.assertEqual(launch_local.main(['--choose-browser']), 2)
                choose.assert_not_called()
            for choice, code in [(None, 0), (('other', self.port), 2), (('chrome', 'private-fixture'), 2)]:
                choose.return_value = choice
                self.assertEqual(launch_local.main(['--choose-browser', *self.flags]), code)
                choose.assert_called_with(self.found, self.port)
            choose.side_effect = ImportError('private-fixture')
            self.assertEqual(launch_local.main(['--choose-browser']), 1)
        self.assertNotIn('private-fixture', self.output.getvalue())
        self.assertEqual(self.server.calls, [])
        self.run_child.assert_not_called()

    def test_no_extra_options_paths_urls_or_missing_browser(self):
        for args in (['--browser', 'chrome', '--', 'program'], ['--browser', 'chrome', '--no-proxy-server'],
                     ['--browser', 'edge', 'http://private-fixture.invalid'], ['--browser', '/private-fixture'],
                     ['--browser', 'chrome', '--browser', 'edge'], ['--choose-browser', '--browser', 'chrome'],
                     ['--browser', 'chrome', '--port', '2'], ['--choose-browser', '--']):
            self.assertEqual(launch_local.main([*self.flags, *args]), 2)
        del self.found['edge']
        self.assertEqual(launch_local.main(['--browser', 'edge', *self.flags]), 127)
        self.assertNotIn('private-fixture', self.output.getvalue())
        self.assertEqual(self.server.calls, [])
        self.run_child.assert_not_called()

    def test_protected_gateway_and_failed_process(self):
        args = ['--browser', 'chrome', *self.flags]
        self.server.status = 407, b'private-fixture'
        self.assertEqual(launch_local.main(args), 1)
        self.run_child.assert_not_called()
        self.server.status = 200, b'{"available":1}'
        self.run_child.side_effect = OSError('private-fixture')
        self.assertEqual(launch_local.main(args), 126)
        self.assertFalse(Path(self.run_child.call_args.args[0][2].split('=', 1)[1]).exists())
        self.assertNotIn('private-fixture', self.output.getvalue())

    def test_help_requires_no_probe(self):
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(launch_local.main(['--help']), 0)
        for option in ('--browser', '--choose-browser', '-- PROGRAM'):
            self.assertIn(option, output.getvalue())
        self.assertEqual(self.server.calls, [])
        self.run_child.assert_not_called()

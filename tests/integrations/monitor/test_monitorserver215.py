"""Full pinned application servers, with a Workbench personal port and two TLS targets."""
from contextlib import contextmanager, redirect_stdout, redirect_stderr
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.integrations.monitor import servers as services, pages as change_monitor
from tests.integrations.monitor import test_changemonitor209 as ports


class ServerPlan(unittest.TestCase):
    def test_inventory_and_no_external_network(self):
        for arch in ('amd64', 'arm64'):
            for engine in ('firecrawl', 'crawl4ai'):
                out = io.StringIO()
                with redirect_stdout(out), patch.object(subprocess, 'run', side_effect=AssertionError):
                    self.assertEqual(__main__.main(['change-monitor', 'server-images', engine, '--arch', arch]), 0)
                pins = json.loads(out.getvalue())
                spec = services._spec(engine, pins)
                self.assertEqual(set(spec), {'services'})
                self.assertEqual(len(spec['services']), 5 if engine == 'firecrawl' else 1)
                for pin in pins.values():
                    self.assertRegex(pin['ref'], r'^(docker.io|ghcr.io)/[\w/-]+@sha256:[0-9a-f]{64}$')
                    self.assertRegex(pin['image'], r'^sha256:[0-9a-f]{64}$')
                for row in spec['services'].values():
                    self.assertIn(row['network_mode'], ('none', 'service:redis'))
                    self.assertIn(row['image'], {pin['image'] for pin in pins.values()})
                    self.assertEqual(row['pull_policy'], 'never')
                    self.assertEqual(row['logging']['driver'], 'none')
                    self.assertFalse({'volumes', 'ports', 'privileged', 'devices', 'networks', 'build'} & row.keys())

    def test_fail_closed_before_fetch_and_always_tear_down(self):
        class Result:
            stdout = b''

        def invoke(cmd, **kwargs):
            self.assertNotIn('DOCKER_HOST', kwargs['env'])
            self.assertNotIn('PRIVATE', str(cmd))
            if 'inspect' in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout=(cmd[-1] + '\n').encode())
            if 'exec' in cmd:
                self.assertEqual(kwargs['input'], services._CHECK)
                raise subprocess.TimeoutExpired(cmd, 1)
            return Result()

        # This fixture represents a Linux Docker host even on Windows.
        if os.name == 'nt':
            fchmod = self.enterContext(patch.object(services, 'os')).fchmod
        with patch.object(services.platform, 'machine', return_value='x86_64'), \
                patch.object(services, '_docker', return_value='/usr/bin/docker'), \
                patch.object(subprocess, 'run', side_effect=invoke) as calls:
            with self.assertRaisesRegex(change_monitor.MonitorError, 'compose_server_unavailable'):
                with services.worker('firecrawl'):
                    self.fail('server refused readiness')
            if os.name == 'nt':
                self.assertEqual(fchmod.call_args.args[1], 0o600)
            self.assertIn('down', calls.call_args.args[0])
            self.assertIn('--volumes', calls.call_args.args[0])
            self.assertFalse(Path(calls.call_args.kwargs['cwd']).exists())

    def test_ordinary_or_unapproved_clients_cannot_launch_a_server(self):
        for args in (['--personal-port', '8902', '--firecrawl', *ports.PAGE_ARGS],
                     ['--desktop-stdin', '--client-settings', 'firecrawl'],
                     ['--desktop-stdin', '--crawl4ai', *ports.PAGE_ARGS, '--compose-worker', 'fake']):
            with redirect_stderr(io.StringIO()), patch.object(subprocess, 'run', side_effect=AssertionError):
                self.assertEqual(__main__.main(['change-monitor', '--confirm-personal', '--compose-server',
                                               *args]), 1)


@unittest.skipUnless(os.name == 'posix' and os.geteuid() != 0, 'non-root personal gateway')
class CommitAfterShutdown(ports.Fixture, unittest.TestCase):
    def test_failed_cleanup_and_reassigned_exit_do_not_replace_the_baseline(self):
        state = self.project('history')
        command = ['--firecrawl', *ports.PAGE_ARGS, '--state-dir', state, '--compose-server']
        attempt = 'ok'

        @contextmanager
        def server(engine):
            self.assertEqual(engine, 'firecrawl')
            yield lambda body: ('1' if attempt == 'ok' else '2') * 64
            if attempt == 'cleanup':
                raise change_monitor.MonitorError('compose_server_cleanup_failed')
            if attempt == 'move':
                self.move()

        with patch.object(ports.monitor, 'sys', SimpleNamespace(platform='linux')), \
                patch.object(services, 'worker', server), patch.object(services, '_arch', return_value='arm64'):
            first = self.cli(*command)
            self.assertIsNone(first['changed'])
            saved = (state / 'markdown.sha256').read_bytes()
            attempt = 'cleanup'
            self.assertEqual(self.cli(*command, expected=1)['code'], 'compose_server_cleanup_failed')
            self.assertEqual((state / 'markdown.sha256').read_bytes(), saved)
            attempt = 'move'
            self.cli(*command, expected=1)
            self.assertEqual((state / 'markdown.sha256').read_bytes(), saved)
        self.assert_paths(3, 0)


@unittest.skipUnless(sys.platform == 'linux' and os.geteuid() != 0 and
                     os.environ.get('PWB_MONITOR_SERVER_TEST') in ('firecrawl', 'crawl4ai'),
                     'opt-in offline Linux test with pinned Docker images')
class Installed(ports.Fixture, unittest.TestCase):
    def test_real_api_reassign_and_revoke(self):
        engine = os.environ['PWB_MONITOR_SERVER_TEST']
        state = self.project(engine)
        command = ['--' + engine, *ports.PAGE_ARGS, '--state-dir', state, '--compose-server']
        proxy = 'http://127.0.0.1:' + str(self.fixture.port)
        expected = {'PROXY_SERVER': proxy} if engine == 'firecrawl' else {'proxy_config': {'server': proxy}}
        self.assertEqual(self.cli('--client-settings', engine)['settings'], expected)
        first = self.cli(*command)
        self.assertIsNone(first['changed'])
        self.assertEqual(first['limit_bytes'], 49152)
        self.move()
        self.cli(*command, expected=1, access_id=self.fixture.office)
        second = self.cli(*command, expected=3)
        self.assertTrue(second['changed'])
        self.assertNotEqual(first['markdown_sha256'], second['markdown_sha256'])
        self.assertEqual(second['limit_bytes'], first['remaining_bytes'])
        self.assertEqual(second['remaining_bytes'], 49152 - first['measured_bytes'] - second['measured_bytes'])
        self.assertEqual(self.cli('--client-settings', engine)['settings'], expected)
        self.assert_paths(1, 1)
        self.fixture.post('personal/disconnect')
        self.cli(*command, expected=1)
        self.assert_paths(1, 1)
        self.assertEqual(sum(r['total_bytes'] for r in self.fixture.usage.sessions(state='settled')),
                         49152 - second['remaining_bytes'])
        for path in state.iterdir():
            self.assertNotIn(b'PRIVATE', path.read_bytes())
            self.assertNotIn(b'revised', path.read_bytes())


@unittest.skipUnless(sys.platform == 'linux' and os.geteuid() != 0 and ports.IMAGE and
                     os.environ.get('PWB_MONITOR_REAL_WAIT') == '1', 'opt-in five-minute Compose acceptance')
class RealInterval(ports.Fixture, unittest.TestCase):
    def test_change_after_full_reuse_interval(self):
        import time

        folder = self.project('observed')
        self.office.answers = [(200, ports.PAGE), (200, ports.UPDATED)]
        started = time.monotonic()
        result = self.cli('--compose-dir', folder, '--changedetection', *ports.PAGE_ARGS,
                          '--checks', '2', '--confirm-periodic', '--compose-worker', ports.IMAGE)
        self.assertGreaterEqual(time.monotonic() - started, 300)
        self.assertEqual((result['checks'], result['changes'], result['paused']), (2, 1, True))
        self.assert_paths(2, 0)
        config = json.loads((folder / 'proxies.json').read_bytes())['workbench-personal']
        self.assertEqual(config['url'], 'http://127.0.0.1:' + str(self.fixture.port))
        self.assertEqual(config['reuse_time_minimum'], 300)
        self.assertTrue((folder / 'datastore/changedetection.json').is_file())

"""Bounded Desktop-approved checks and an optional offline changedetection.io installation."""
from contextlib import closing
import hashlib
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import call, patch

from proxy_workbench.integrations.monitor import pages as monitor, compose
from tests.network import test_change_monitor193 as desktop
from tests.integrations.monitor.test_monitor182 import ARGS, PAGE
from tests.proxies.own.test_monitor_compose197 import live_route


_RUN = subprocess.run
_PIN = 'sha256:' + '7' * 64
_ENV = 'PROXY_WORKBENCH_TEST_CHANGEDETECTION_IMAGE'


class Session:
    def setUp(self):
        case = self.case = desktop.DesktopTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.invoke, self.root, self.server = case.invoke, case.root, case.server
        self.pause = self.enterContext(patch.object(monitor, 'time')).sleep
        self.args = ['--compose-dir', str(self.root), '--changedetection', *ARGS[1:],
                     '--checks', '3', '--confirm-periodic', '--compose-worker', _PIN]


@unittest.skipUnless(os.name == 'posix' and os.geteuid() != 0, 'non-root Compose preparation')
class Periodic(Session, unittest.TestCase):
    def setUp(self):
        super().setUp()
        class Linux:
            platform = 'linux'

            @property
            def stderr(self):
                return sys.stderr

        self.enterContext(patch.object(monitor, 'sys', Linux()))
        self.enterContext(patch.object(compose, '_docker', return_value='/usr/bin/docker'))
        self.bodies = []
        self.case.run_worker.side_effect = self.worker

    def worker(self, command, **options):
        for hidden in ('PRIVATE', desktop.TOKEN, desktop.ACCESS, 'site.test'):
            self.assertNotIn(hidden, str(command) + str(options['env']))
        if command[3] == 'image':
            self.assertEqual(command[-1], 'dgtlmoon/changedetection.io:0.71.3')
            return SimpleNamespace(stdout=(_PIN + '\n').encode())
        plan = Path(command[command.index('--file') + 1])
        service = json.loads(plan.read_text())['services']['changedetection']
        self.assertEqual(service['image'], _PIN)
        self.assertEqual(service['network_mode'], 'none')
        self.assertEqual(service['environment']['ENABLE_NO_PROXY_OPTION'], 'false')
        self.assertEqual(service['pull_policy'], 'never')
        self.assertEqual([v['read_only'] for v in service['volumes']], [False, True])
        if 'run' not in command:
            return SimpleNamespace(stdout=b'')
        header, body = options['input'].split(b'\n', 1)
        digest, previous = json.loads(header)
        self.assertEqual(previous, hashlib.sha256(self.bodies[-1]).hexdigest() if self.bodies else None)
        self.assertIn(digest, (self.root / 'monitor.env').read_text())
        self.bodies.append(body)
        return SimpleNamespace(stdout=hashlib.sha256(body).hexdigest().encode() + b'\n')

    def test_exact_budget_and_interval(self):
        self.pause.side_effect = lambda _: setattr(self.server, 'body', PAGE.replace(b'PRIVATE', b'revised'))
        result = self.invoke(self.args + ['--reuse-seconds', '600'])
        self.assertTrue(result['paused'])
        self.assertEqual((result['checks'], result['changes']), (3, 1))
        self.assertEqual(self.pause.call_args_list, [call(600), call(600)])
        self.assertEqual(self.server.requests, ['/only'] * 3)
        self.assertEqual(self.bodies, [PAGE, self.server.body, self.server.body])

    def test_invalid_or_missing_approval_before_any_contact(self):
        for args in (self.args[:-3], self.args[:-2], self.args[:-5] + self.args[-3:],
                     self.args + ['--also-page', 'https://site.test/two'],
                     self.args + ['--reuse-seconds', '299'], self.args + ['--reuse-seconds', '3601'],
                     self.args[:-1] + ['latest'], ['--confirm-periodic']):
            self.invoke(args, 1)
        for count in ('1', '13'):
            self.invoke([*self.args[:-4], count, *self.args[-3:]], 1)
        self.invoke([*self.args, '--checks', '2'], 2)
        self.assertFalse(self.server.checks)
        self.assertFalse(self.case.reads)
        self.case.run_worker.assert_not_called()

    def test_route_change_during_pause_stops_before_next_status(self):
        self.pause.side_effect = lambda _: setattr(self.case, 'access', 'acc_' + 'f' * 24)
        self.assertEqual(self.invoke(self.args, 1)['code'], 'personal_route_unavailable')
        self.assertEqual(self.server.checks, ['/status'])
        self.assertEqual(self.bodies, [PAGE])
        self.assertEqual(len(self.server.tunnels), 1)

    def test_blocked_export_stops_before_status(self):
        (self.root / 'mcp-browser.blocked').touch()
        self.args[1] = str(self.root / 'other')
        (self.root / 'other').mkdir(mode=0o700)
        self.assertEqual(self.invoke(self.args, 1)['code'], 'desktop_unavailable')
        self.assertFalse(self.server.checks)
        self.assertFalse(self.server.tunnels)
        self.pause.assert_not_called()

    def test_marker_loss_prevents_import_and_retry(self):
        self.pause.side_effect = lambda _: setattr(self.server, 'body', PAGE.replace(b'PUBLIC', b'lost'))
        self.assertEqual(self.invoke(self.args, 1)['code'], 'ownership_unverified')
        self.pause.assert_called_once_with(300)
        self.assertEqual(self.bodies, [PAGE])
        self.assertEqual(self.server.requests, ['/only'] * 2)

    def test_lost_port_stops_without_another_tunnel(self):
        self.pause.side_effect = lambda _: self.server.status.update(available=0)
        self.assertEqual(self.invoke(self.args, 1)['code'], 'personal_listener_required')
        self.assertEqual(self.bodies, [PAGE])
        self.assertEqual(len(self.server.tunnels), 1)
        self.pause.assert_called_once_with(300)

    def test_refusal_stops_before_another_wait_or_write(self):
        self.pause.side_effect = lambda _: setattr(self.server, 'code', 429)
        self.assertEqual(self.invoke(self.args, 1)['code'], 'rate_limited')
        self.pause.assert_called_once_with(300)
        self.assertEqual(self.bodies, [PAGE])
        self.assertEqual(self.server.requests, ['/only'] * 2)


@unittest.skipUnless(sys.platform == 'linux' and os.geteuid() != 0 and os.environ.get(_ENV),
                     'explicit isolated Linux Compose check with a reviewed changedetection.io image')
class Installed(Session, unittest.TestCase):
    def test_paused_history_through_real_personal_listener(self):
        self.enterContext(patch.object(subprocess, 'run', _RUN))
        desk, _ = live_route(self)
        self.case.server = SimpleNamespace(server_port=desk.listener.port)
        self.args[-1] = os.environ[_ENV]
        self.pause.side_effect = lambda _: setattr(self.server, 'body', PAGE.replace(b'PRIVATE', b'revised'))
        result = self.invoke(self.args)
        self.assertEqual((result['checks'], result['changes']), (3, 1))
        self.assertEqual(self.pause.call_args_list, [call(300), call(300)])
        self.assertEqual(len(self.server.tunnels), 4)  # admission and three checks
        self.assertTrue(all(host == 'site.test:443' and 'Proxy-Authorization' in headers
                            for host, headers in self.server.tunnels))
        ui = int(result['monitor_url'].split(':')[-1])
        stack = [compose._docker(), '--host', 'unix:///var/run/docker.sock', 'compose',
                 '--env-file', str(self.root / 'monitor.env'), '-f', 'integrations/changedetection/compose.yaml']
        env = dict(PATH='/usr/local/bin:/usr/bin:/bin', HOME=os.environ['HOME'], COMPOSE_DISABLE_ENV_FILE='1')
        try:
            _RUN([*stack, 'up', '--wait', '--wait-timeout', '50', 'monitor'], env=env, check=True, timeout=60)
            cfg = json.loads((self.root / 'datastore/changedetection.json').read_bytes())

            def get(path):
                with closing(HTTPConnection('127.0.0.1', ui, timeout=5)) as conn:
                    conn.request('GET', '/api/v1/' + path,
                                 headers={'x-api-key': cfg['settings']['application']['api_access_token']})
                    response = conn.getresponse()
                    self.assertEqual(response.status, 200)
                    return response.read()

            self.assertTrue(json.loads(get('systeminfo'))['all_paused'])
            uid, = json.loads(get('watch'))
            self.assertTrue(json.loads(get(f'watch/{uid}'))['paused'])
            history = sorted(json.loads(get(f'watch/{uid}/history')))
            self.assertEqual(len(history), 2)
            for stamp, value in zip(history, (b'PRIVATE', b'revised')):
                self.assertIn(value, get(f'watch/{uid}/history/{stamp}'))
            self.assertEqual(len(self.server.tunnels), 4)
        finally:
            _RUN([*stack, 'down'], env=env, check=True, timeout=30)

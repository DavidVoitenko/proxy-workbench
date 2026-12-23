"""Compose rendering and two generations of the headless services, offline."""
from contextlib import closing, ExitStack
import http.client
import json
import os
from pathlib import Path
import runpy
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import container_health as health
from tests.support.offline_guard import offline_network


ROOT = Path(__file__).resolve().parents[2]
SECRETS = {health.API_TOKEN: 'fixture-api-150', health.GATEWAY_TOKEN: 'fixture-gateway-150'}
COMMANDS = {'api': ['-m', 'proxy_workbench', 'serve', '--host', '0.0.0.0'],
            'gateway': ['-m', 'proxy_workbench.container_gateway']}


def launch():
    """Run the actual entry point. Redirect only its bind to an ephemeral local port."""
    from proxy_workbench.base import local_network
    role, port_file = sys.argv[1:]
    expected = 8765 if role == 'api' else 8899
    bind = socket.socket.bind

    def redirect(sock, address):
        if sock.family == socket.AF_INET:
            if address != ('0.0.0.0', expected):
                raise AssertionError(address)
            bind(sock, ('127.0.0.1', 0))
            Path(port_file).write_text(str(sock.getsockname()[1]))
        else:
            bind(sock, address)

    # Disable the wildcard API's local route discovery just like offline_network.
    with patch.object(socket.socket, 'bind', redirect), patch.object(local_network, 'route_addresses', return_value=()):
        command = COMMANDS[role]
        if command[0] == '-m':
            sys.argv = command[1:]
            runpy.run_module(sys.argv[0], run_name='__main__', alter_sys=True)
        else:
            sys.argv = command.copy()
            runpy.run_path(sys.argv[0], run_name='__main__')


@unittest.skipUnless(os.name == 'posix', 'Unix container entry points and signals')
class DockerAcceptance(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data = self.home / 'data'
        self.attempts = self.enterContext(offline_network())
        self.env = dict(HOME=str(self.home), TMPDIR=str(self.home), PATH=os.defpath,
                        PROXY_WORKBENCH_DATA=str(self.data), PYTHONDONTWRITEBYTECODE='1',
                        PYTHON_KEYRING_BACKEND='keyring.backends.null.Keyring',
                        PYTHONPATH=str(ROOT / 'tests/fixtures/offline'),
                        WORKBENCH_TEST_OFFLINE_LOG=str(self.attempts.log))

    def tearDown(self):
        self.attempts.collect_children()
        self.assertEqual(self.attempts, [])

    def test_compose_profiles(self):
        # Use a blank env file and fresh Docker home even in a configured checkout.
        compose = shutil.which('docker-compose')
        docker = shutil.which('docker')
        if not compose and not docker:
            self.skipTest('Docker Compose unavailable')
        cmd = [docker, 'compose'] if docker else [compose]
        env = dict(self.env, **SECRETS, DOCKER_CONFIG=str(self.home),
                   DOCKER_HOST='unix://' + str(self.home / 'unused.sock'))
        if compose and docker:
            (self.home / 'config.json').write_text(json.dumps({'cliPluginsExtraDirs': [str(Path(compose).parent)]}))
        if sys.platform == 'darwin' and Path('/usr/bin/sandbox-exec').exists():
            cmd[:0] = ['/usr/bin/sandbox-exec', '-p', '(version 1)(allow default)(deny network*)']
        if subprocess.run([*cmd, 'version'], env=env, capture_output=True, timeout=20).returncode:
            self.skipTest('Docker Compose plugin unavailable in isolated home')
        blank = self.home / 'blank.env'
        blank.touch()

        def render(file, *options):
            return json.loads(subprocess.check_output(
                [*cmd, '--env-file', str(blank), '-f', file, *options, 'config', '--format', 'json'],
                cwd=ROOT, env=env, timeout=20))['services']

        services = render('compose.yml')
        self.assertEqual(set(services), {'preflight', 'check', 'api', 'gateway'})
        self.assertEqual(services['preflight']['network_mode'], 'none')
        self.assertEqual(services['api']['command'], COMMANDS['api'][2:])
        self.assertEqual(services['gateway']['entrypoint'], ['python', *COMMANDS['gateway']])
        for role, service in services.items():
            self.assertEqual(service['user'], '10001:10001')
            self.assertTrue(service['read_only'])
            self.assertEqual([(v['source'], v['target']) for v in service['volumes']],
                             [('workbench-data', '/app/data')])
            for key, value in SECRETS.items():
                target = 'api' if key == health.API_TOKEN else 'gateway'
                self.assertEqual(service.get('environment', {}).get(key),
                                 value if role in ('preflight', target) else None)
            if role != 'preflight':
                self.assertEqual(service['depends_on']['preflight']['condition'], 'service_completed_successfully')
                self.assertEqual(service['restart'], 'unless-stopped')
                self.assertEqual(service['healthcheck']['test'], ['CMD', 'python', '-m',
                                                                 'proxy_workbench.container_health', role])
            if role in COMMANDS:
                self.assertEqual([p['host_ip'] for p in service['ports']], ['127.0.0.1'])
        workspace = ['compose.workspace.yml', '-p', 'workbench-plan']
        self.assertEqual(set(render(*workspace)), {'workspace'})
        for profile in ('yaml', 'api', 'api-yaml'):
            setup = render(*workspace, '--profile', profile)
            other = 'workspace-yaml' if profile == 'yaml' else profile
            self.assertEqual(set(setup), {'workspace', other})
            for name, service in setup.items():
                if name.startswith('workspace'):
                    self.assertEqual(service['network_mode'], 'none')
                else:
                    self.assertEqual([p['host_ip'] for p in service['ports']], ['127.0.0.1'])
                for volume in service['volumes']:
                    if volume['type'] == 'bind':
                        self.assertTrue(volume['read_only'])
                        self.assertTrue(Path(volume['source']).is_file())
                    else:
                        self.assertEqual(volume['source'], 'workspace-data')

    def test_restart_with_saved_pool_settings_and_export(self):
        from proxy_workbench.base.storage import db
        from proxy_workbench.gateway.rotation import pools
        from proxy_workbench.workspace import plan as workspace_plan
        from tests.gateway.test_gateway import row

        plan = ROOT / 'examples/workspace-plan.json'
        preview = workspace_plan.plan(self.data, plan)
        workspace_plan.apply(self.data, plan, preview['plan_id'], approve_policy=preview['policy_id'])
        settings = self.data / 'gui-settings.json'
        original = settings.read_bytes()
        with closing(pools.PoolStore.open(self.data / db.DB_FILENAME)) as store:
            saved = [store.get(name) for name in ('eu-basic', 'qa-demo')]
            self.assertEqual([pool.desired for pool in saved], [5, 2])
        exports = self.data / 'exports'
        exports.mkdir()
        (exports / 'ranked.json').write_text(json.dumps([row('http://11.0.0.1:8080')]))
        for generation in range(2):
            with self.subTest(generation=generation):
                subprocess.run([sys.executable, '-m', 'proxy_workbench.container_health', 'preflight'],
                               env={**self.env, **SECRETS}, cwd=ROOT, check=True, timeout=15)
                with ExitStack() as stack:
                    for role in COMMANDS:
                        token = health.API_TOKEN if role == 'api' else health.GATEWAY_TOKEN
                        port = self.home / f'{role}-{generation}.port'
                        child = subprocess.Popen(
                            [sys.executable, '-c', 'from tests.gateway.test_docker_acceptance150 import launch; launch()',
                             role, str(port)], cwd=ROOT, env={**self.env, token: SECRETS[token]},
                            stdout=subprocess.DEVNULL)
                        stack.callback(self.stop, child, role)
                        self.check_listener(child, role, port)
                self.assertTrue(health.database_ready(self.data))
                with closing(pools.PoolStore.open(self.data / db.DB_FILENAME)) as store:
                    self.assertEqual([store.get(name) for name in ('eu-basic', 'qa-demo')], saved)
                self.assertEqual(settings.read_bytes(), original)

    def check_listener(self, child, role, port_file):
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            self.assertIsNone(child.poll(), role)
            if port_file.exists() and (text := port_file.read_text()):
                port = int(text)
                try:
                    if health.service_ready(role, SECRETS, port=port):
                        break
                except ConnectionRefusedError:
                    pass
            time.sleep(.05)
        else:
            self.fail(f'{role} did not become ready')
        headers = ({'Authorization': 'Bearer ' + SECRETS[health.API_TOKEN]} if role == 'api' else
                   {'Proxy-Authorization': health.proxy_authorization('workbench', SECRETS[health.GATEWAY_TOKEN])})
        with closing(http.client.HTTPConnection('127.0.0.1', port, timeout=3)) as client:
            client.request('GET', '/status', headers=headers)
            self.assertEqual(json.load(client.getresponse())['available'], 1)
        with closing(http.client.HTTPConnection('127.0.0.1', port, timeout=3)) as client:
            client.request('GET', '/status')
            self.assertEqual(client.getresponse().status, 401 if role == 'api' else 407)

    def stop(self, child, role):
        child.terminate()
        try:
            code = child.wait(timeout=10)
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()
        self.assertEqual(code, 0 if role == 'gateway' else -signal.SIGTERM)

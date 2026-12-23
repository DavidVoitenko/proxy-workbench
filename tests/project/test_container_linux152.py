"""Opt-in acceptance in a disposable Linux VM with only loopback and local Docker."""
import base64
import http.client
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
PROBE = ROOT / 'packaging/verify_container_linux.py'
PORTS = {'api': 8765, 'gateway': 8899}
MACHINES = {'linux/amd64': ('x86_64', 62), 'linux/arm64': ('aarch64', 183)}


@unittest.skipUnless(sys.platform == 'linux' and os.environ.get('PWB_DISPOSABLE_DOCKER') == '1',
                     'requires an explicitly selected disposable offline Linux VM')
class ContainerLinux(unittest.TestCase):
    def check_published(self, role, env):
        if role == 'api':
            headers = {'Authorization': 'Bearer ' + env['PROXY_WORKBENCH_API_TOKEN']}
        else:
            password = env['PROXY_WORKBENCH_GATEWAY_TOKEN']
            basic = base64.b64encode(f'workbench:{password}'.encode()).decode()
            headers = {'Proxy-Authorization': 'Basic ' + basic}
        denied = 401 if role == 'api' else 407
        for request_headers, status in (({}, denied), (headers, 200)):
            client = http.client.HTTPConnection('127.0.0.1', PORTS[role], timeout=5)
            try:
                client.request('GET', '/status', headers=request_headers)
                with client.getresponse() as response:
                    self.assertEqual(response.status, status)
                    if status == 200:
                        self.assertEqual(json.load(response)['available'], 1)
            finally:
                client.close()
        print(f'{role} 127.0.0.1:{PORTS[role]} status={denied},200', flush=True)

    def test_build_and_recreate(self):
        self.assertEqual([name for _, name in socket.if_nameindex()], ['lo'])
        publish = os.getenv('PWB_TEST_LOOPBACK') == '1'
        target = os.getenv('PWB_TEST_PLATFORM')
        if target:
            self.assertIn(target, MACHINES)
        emulated = target and MACHINES[target][0] != os.uname().machine
        platform_args = ['--platform', target] if target else []
        project = 'workbench-test-' + secrets.token_hex(8)
        image = project + ':local'
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        blank = home / 'blank.env'
        blank.touch()
        env = dict(PATH=os.environ['PATH'], HOME=str(home), DOCKER_CONFIG=str(home),
                   DOCKER_HOST='unix:///var/run/docker.sock',
                   PROXY_WORKBENCH_API_TOKEN='fixture-api', PROXY_WORKBENCH_GATEWAY_TOKEN='fixture-gateway')
        if os.environ.get('DOCKER_BUILDKIT') == '0':
            env['DOCKER_BUILDKIT'] = '0'

        def docker(*args, stdin=None, capture=False, timeout=30):
            result = subprocess.run(['docker', *args], cwd=ROOT, env=env, text=True, input=stdin,
                                    stdout=subprocess.PIPE if capture else None,
                                    timeout=max(timeout * 3, 240) if emulated else timeout,
                                    check=True)
            return result.stdout.strip() if capture else None

        docker('build', *platform_args, '--network=none', '--pull=false', '-t', image, '.', timeout=180)
        actual = docker('image', 'inspect', '-f', '{{.Os}}/{{.Architecture}}', image, capture=True)
        if target:
            self.assertEqual(actual, target)
        self.assertIn(actual, MACHINES)
        docker('run', *platform_args, '--rm', '--pull=never', '--network=none', image, '--help', capture=True)
        override = home / 'offline.yml'
        offline = '    network_mode: none\n    ports: !reset []\n'
        platform = f'    platform: {target}\n' if target else ''
        services_yaml = ['services:\n']
        for role in ('preflight', 'check', 'api', 'gateway'):
            services_yaml.append(f'  {role}:\n    image: {image}\n{platform}')
            if not publish or role not in PORTS:
                services_yaml.append(offline)
            if emulated and role in PORTS:
                # The guest emulates a new Python interpreter for each health probe.
                services_yaml.append('    healthcheck: {timeout: 120s, start_period: 180s}\n')
        override.write_text(''.join(services_yaml), encoding='utf-8')

        def compose(*args, **options):
            return docker('compose', '--progress', 'plain', '--env-file', str(blank), '-p', project, '-f', 'compose.yml',
                          '-f', str(override), *args, **options)

        services = json.loads(compose('config', '--format', 'json', capture=True))['services']
        self.assertEqual(set(services), {'preflight', 'check', 'api', 'gateway'})
        for role, service in services.items():
            if publish and role in PORTS:
                port, = service['ports']
                self.assertEqual((port['host_ip'], int(port['published']), port['target'], port['protocol']),
                                 ('127.0.0.1', PORTS[role], PORTS[role], 'tcp'))
            else:
                self.assertEqual(service['network_mode'], 'none')
                self.assertFalse(service.get('ports'))
        script = PROBE.read_text(encoding='utf-8')

        def volume(action):
            return json.loads(compose('run', '--rm', '-T', '--no-deps', '--entrypoint', 'python',
                                      'preflight', '-', action, stdin=script, capture=True))

        original = volume('seed')
        self.assertEqual(tuple(original['runtime']), MACHINES[actual])
        print(f"image={actual} machine={original['runtime'][0]} ELF={original['runtime'][1]}", flush=True)
        seen = set()
        for generation in (1, 2):
            compose('up', '-d', '--no-build', '--pull', 'never', '--wait', '--wait-timeout', '480' if emulated else '50',
                    'api', 'gateway', timeout=200 if emulated else 60)
            for role in ('api', 'gateway'):
                cid = compose('ps', '-q', role, capture=True)
                self.assertTrue(cid)
                self.assertNotIn(cid, seen)
                seen.add(cid)
                if publish:
                    address = compose('port', role, str(PORTS[role]), capture=True)
                    self.assertEqual(address, f'127.0.0.1:{PORTS[role]}')
                    self.check_published(role, env)
                mode = 'bridge' if publish else 'none'
                current = compose('exec', '-T', role, 'python', '-', role, mode, stdin=script, capture=True)
                self.assertEqual(json.loads(current), original)
                print(f'generation={generation} {role}={cid[:12]} healthy, auth and saved data OK', flush=True)
            compose('down')
            self.assertEqual(volume('saved'), original)
        self.assertEqual([name for _, name in socket.if_nameindex()], ['lo'])


if __name__ == '__main__':
    unittest.main(verbosity=2)

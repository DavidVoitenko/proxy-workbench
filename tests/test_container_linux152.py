"""Opt-in acceptance in a disposable Linux VM with only loopback and local Docker."""
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
PROBE = ROOT / 'packaging/verify_container_linux.py'


@unittest.skipUnless(sys.platform == 'linux' and os.environ.get('PWB_DISPOSABLE_DOCKER') == '1',
                     'requires an explicitly selected disposable offline Linux VM')
class ContainerLinux(unittest.TestCase):
    def test_build_and_recreate(self):
        self.assertEqual([name for _, name in socket.if_nameindex()], ['lo'])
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
                                    stdout=subprocess.PIPE if capture else None, timeout=timeout, check=True)
            return result.stdout.strip() if capture else None

        docker('build', '--network=none', '--pull=false', '-t', image, '.', timeout=180)
        docker('run', '--rm', '--network=none', image, '--help', capture=True)
        override = home / 'offline.yml'
        override.write_text('services:\n' + ''.join(
            f'  {role}:\n    image: {image}\n    network_mode: none\n    ports: !reset []\n'
            for role in ('preflight', 'check', 'api', 'gateway')), encoding='utf-8')

        def compose(*args, **options):
            return docker('compose', '--progress', 'plain', '--env-file', str(blank), '-p', project, '-f', 'compose.yml',
                          '-f', str(override), *args, **options)

        services = json.loads(compose('config', '--format', 'json', capture=True))['services']
        for service in services.values():
            self.assertEqual(service['network_mode'], 'none')
            self.assertFalse(service.get('ports'))
        script = PROBE.read_text(encoding='utf-8')

        def volume(action):
            return json.loads(compose('run', '--rm', '-T', '--no-deps', '--entrypoint', 'python',
                                      'preflight', '-', action, stdin=script, capture=True))

        original = volume('seed')
        seen = set()
        for generation in (1, 2):
            compose('up', '-d', '--no-build', '--pull', 'never', '--wait', '--wait-timeout', '50',
                    'api', 'gateway', timeout=60)
            for role in ('api', 'gateway'):
                cid = compose('ps', '-q', role, capture=True)
                self.assertTrue(cid)
                self.assertNotIn(cid, seen)
                seen.add(cid)
                current = compose('exec', '-T', role, 'python', '-', role, stdin=script, capture=True)
                self.assertEqual(json.loads(current), original)
                print(f'generation={generation} {role}={cid[:12]} healthy, auth and saved data OK', flush=True)
            compose('down')
            self.assertEqual(volume('saved'), original)
        self.assertEqual([name for _, name in socket.if_nameindex()], ['lo'])


if __name__ == '__main__':
    unittest.main(verbosity=2)

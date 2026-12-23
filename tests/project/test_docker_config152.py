"""Opt-in Docker CLI user setup test in a disposable, offline Linux VM."""
import json
import os
from pathlib import Path
import socket
import stat
import subprocess
import sys
import tempfile
import unittest


@unittest.skipUnless(sys.platform == 'linux' and os.getenv('PWB_DOCKER_CONFIG_LAB') == '1',
                     'requires a disposable Linux guest with a local Docker daemon')
class DockerUserSetup(unittest.TestCase):
    def setUp(self):
        self.assertNotEqual(os.getuid(), 0)
        self.assertEqual([name for _, name in socket.if_nameindex()], ['lo'])
        self.assertTrue(Path('/var/run/docker.sock').is_socket())
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.home = self.root / 'user home'
        self.home.mkdir(mode=0o700)
        self.env = dict(PATH='/usr/local/bin:/usr/bin:/bin', HOME=str(self.home),
                        TMPDIR=str(self.root), PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1',
                        PYTHONPATH=str(Path(__file__).resolve().parents[2]),
                        DOCKER_HOST='unix:///var/run/docker.sock', ALL_PROXY='http://ambient.invalid:8000')

    def command(self, *args):
        # Each invocation reads the temporary startup file afresh, with no inherited DOCKER_CONFIG.
        result = subprocess.run(['/bin/sh', '-ec', '. "$HOME/.profile"; exec "$@"', 'sh', *args],
                                env=self.env, cwd=self.root, stdin=subprocess.DEVNULL,
                                capture_output=True, timeout=30, text=True)
        self.assertEqual(result.returncode, 0, (args, result.stderr, result.stdout))
        return json.loads(result.stdout)

    def cli(self, action, *options):
        return self.command(sys.executable, '-m', 'proxy_workbench', 'dev-clients', 'setup',
                            action, '--scope', 'user', '--json', *options)

    def observe(self, stage, expected):
        observed = self.command('docker', 'run', '--rm', '--pull=never', '--network=none',
                                'python:3.12-slim', 'python', '-I', '-c',
                                'import json, os; print(json.dumps({k:v for k,v in os.environ.items() '
                                'if k.lower().endswith("_proxy")}))')
        self.assertEqual(observed, {**expected, **{k.lower(): v for k, v in expected.items()}})
        print(stage, 'container proxy variables verified', observed, flush=True)

    def test_setup_container_and_restore(self):
        compose = self.root / 'compose.json'
        compose.write_text(json.dumps({
            'services': {'egress': {'image': 'proxy:local', 'networks': ['isolated'], 'expose': [8899],
                                    'labels': {'proxy-workbench.local/docker-proxy': 'enabled'}}},
            'networks': {'isolated': {'internal': True}},
        }))
        old = dict(HTTP_PROXY='http://old.invalid:8001', HTTPS_PROXY='http://old.invalid:8002',
                   FTP_PROXY='http://old.invalid:8003', NO_PROXY='old.invalid')
        original = self.home / '.docker/config.json'
        original.parent.mkdir(mode=0o700)
        profile = self.home / '.profile'
        files = {
            profile: b'# Original startup file without a final newline',
            original: json.dumps({'proxies': {'default': dict(
                httpProxy=old['HTTP_PROXY'], httpsProxy=old['HTTPS_PROXY'],
                ftpProxy=old['FTP_PROXY'], noProxy=old['NO_PROXY'])}}).encode(),
        }
        for path, data in files.items():
            path.write_bytes(data)
            path.chmod(0o640)
        self.observe('before', old)

        project = ['--project', str(self.root)]
        selection = ['--tool', 'docker', '--port', '8899', *project, '--base-compose', str(compose),
                     '--service', 'egress', '--network', 'isolated', '--shell-profile', 'profile']
        plan = self.cli('plan', *selection)
        self.assertEqual(plan['state'], 'planned')
        applied = self.cli('apply', *selection, '--revision', plan['revision'], '--confirm')
        self.assertEqual(applied['state'], 'applied')
        config = self.home / '.proxy-workbench-docker/config.json'
        marker = self.home / '.proxy-workbench-dev.json'
        proxy = 'http://egress:8899'
        bypass = 'localhost,127.0.0.1,::1,egress'
        self.assertEqual(json.loads(config.read_bytes()), {
            'proxies': {'default': dict(httpProxy=proxy, httpsProxy=proxy, noProxy=bypass)}})
        self.assertEqual(original.read_bytes(), files[original])
        self.assertNotIn(b'old.invalid', marker.read_bytes())
        check = self.cli('check', *project, '--tool', 'docker', '--confirm')
        self.assertEqual(check['checks'], [dict(tool='docker', result='version', ok=True)])
        self.assertFalse(check['connectivity_verified'])
        self.observe('active', dict(HTTP_PROXY=proxy, HTTPS_PROXY=proxy, NO_PROXY=bypass))
        status = self.cli('status', *project)
        self.assertEqual(status['state'], 'verified')
        self.assertEqual(status['preview'][0]['session'], 'active')

        self.assertEqual(self.cli('restore', '--confirm')['state'], 'restored')
        self.assertEqual(self.cli('status')['state'], 'absent')
        self.assertFalse(config.exists())
        self.assertFalse(marker.exists())
        self.observe('restored', old)
        for path, data in files.items():
            self.assertEqual(path.read_bytes(), data)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o640)

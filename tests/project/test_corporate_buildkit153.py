"""Opt-in in a disposable Linux VM with no network adapter, registry or host mounts."""
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import unittest

from tests.base import test_corporate_setup150 as setup
from tests.network.corporate.test_corporate_ca import pem, private_key
from tests.network.corporate.test_corporate_chain import cert_sha256


PROBE = Path(__file__).resolve().parents[2] / 'packaging/verify_corporate_buildkit.py'


@unittest.skipUnless(sys.platform == 'linux' and os.environ.get('PWB_DISPOSABLE_BUILDKIT') == '1',
                     'requires explicitly selected disposable offline Linux VM')
class CorporateBuildKit(unittest.TestCase):
    def test_scoped_trust(self):
        self.assertEqual([name for _, name in socket.if_nameindex()], ['lo'])
        fixture = setup.CorporateSetupTests()
        self.addCleanup(lambda: self.assertTrue(fixture.doCleanups()))
        fixture.setUp()
        report = fixture.cli('--root-sha256', cert_sha256(fixture.root), '--confirm-sha256', fixture.pin,
                             '--expected-leaf-sha256', cert_sha256(fixture.leaf),
                             '--bundle-dir', str(fixture.target), code='bundle_created')
        self.assertEqual(report['ca_sha256'], fixture.pin)
        bundle = shutil.copytree(fixture.target, fixture.home / 'task copy')
        ca = bundle / 'company-ca.pem'
        self.assertEqual(ca.read_bytes(), pem(fixture.root))
        server = fixture.home / 'server'
        server.mkdir()
        (server / 'chain.pem').write_bytes(pem(fixture.leaf) + pem(fixture.issuer))
        (server / 'server.key').write_bytes(private_key(fixture.leaf))
        home = fixture.home / 'client'
        home.mkdir()
        config = home / 'config.json'
        original = '{"detachKeys":"ctrl-x,ctrl-y"}'
        config.write_text(original)
        env = dict(PATH=os.environ['PATH'], HOME=str(home), DOCKER_CONFIG=str(home),
                   DOCKER_HOST='unix:///var/run/docker.sock', DOCKER_BUILDKIT='1',
                   COMPOSE_BAKE='false', COMPOSE_DISABLE_ENV_FILE='1')
        project = 'workbench-ca-' + secrets.token_hex(8)
        image = project + ':local'

        def docker(*args, stdin=None, error=None):
            result = subprocess.run(['docker', *args], cwd=bundle, env=env, input=stdin,
                                    text=True, capture_output=True, timeout=60)
            output = result.stdout + result.stderr
            if error:
                self.assertNotEqual(result.returncode, 0, output)
                self.assertRegex(output, error)
            else:
                self.assertEqual(result.returncode, 0, output)
            return output

        compose = ['compose', '--progress', 'plain', '-p', project]
        run = [*compose, '-f', 'compose.example.yaml', 'run', '--rm', '-T', '--no-deps']

        def build(secret=True, error=None):
            # Compose's embedded BuildKit client works without a separate Buildx CLI.
            spec = {'context': '.', 'dockerfile': 'Dockerfile.example', 'network': 'none'}
            model = {'services': {'check': {'image': image, 'build': spec, 'network_mode': 'none'}}}
            if secret:
                spec['secrets'] = ['company_ca']
                model['secrets'] = {'company_ca': {'file': './company-ca.pem'}}
            output = docker(*compose, '-f', '-', 'build', '--no-cache', stdin=json.dumps(model), error=error)
            print(output, flush=True)

        def probe(mounted):
            bind = ['-v', f'{server}:/fixture:ro']
            args = ([*run, *bind, 'ca-check'] if mounted else
                    ['run', '--pull=never', '--rm', '-i', '--read-only', '--network=none', *bind, image])
            mode = 'mounted' if mounted else 'clean'
            result = docker(*args, 'python', '-', mode, fixture.pin, stdin=PROBE.read_text())
            self.assertIn('HTTP 204' if mounted else 'TLS rejected', result)
            print(mode, result, flush=True)

        build()
        probe(False)
        docker(*run, 'ca-check')
        probe(True)
        probe(False)
        build(False, error='company_ca.*not found')
        ca.write_bytes(b'bad PEM')
        build(error='ssl.SSLError')
        docker(*run, 'ca-check', error='ssl.SSLError')
        ca.unlink()
        docker(*run, 'ca-check', error='does not exist|not found')
        self.assertFalse(ca.exists())
        ca.write_bytes(pem(fixture.root))
        self.assertEqual({p.name: p.read_bytes() for p in bundle.iterdir()},
                         {p.name: p.read_bytes() for p in fixture.target.iterdir()})
        self.assertEqual(config.read_text(), original)
        self.assertEqual([name for _, name in socket.if_nameindex()], ['lo'])
        print('BUILDKIT153_VERIFIED', flush=True)

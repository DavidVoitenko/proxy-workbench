"""One corporate-setup export, real client processes and loopback origins only."""
import json
import os
from pathlib import Path
import shlex
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading

from proxy_workbench.base.local_network import LocalHTTPServer
from tests.base import test_corporate_bundle_tools as tools, test_corporate_setup150 as setup
from tests.network.corporate.test_corporate_ca import issue, pem, private_key
from tests.network.corporate.test_corporate_chain import cert_sha256


def _origin(fixture, name, ca):
    """Use a fresh port and leaf with the same IP SAN, signed by the specified root."""
    leaf = issue(name, ca, is_ca=False)
    cert, key = fixture.home / (name + '.pem'), fixture.home / (name + '.key')
    cert.write_bytes(pem(leaf))
    key.write_bytes(private_key(leaf))
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    context.num_tickets = 0
    server = fixture.enterContext(LocalHTTPServer(('127.0.0.1', 0), tools._HTTPSReceiver))
    server.paths, server.unexpected = [], []
    server.socket = context.wrap_socket(server.socket, server_side=True)
    worker = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
    worker.start()
    fixture.addCleanup(worker.join, 3)
    fixture.addCleanup(server.shutdown)
    return server


class CorporateClients(tools.CorporateBundleTools):
    """Reuse the actual curl, Git, Node, pip and optional Requests commands."""

    @classmethod
    def setUpClass(cls):
        fixture = cls.fixture = setup.CorporateSetupTests()
        # TestCase.doCleanups reports a failed offline guard via its return value.
        def cleanup():
            fixture.assertTrue(fixture.doCleanups(), 'fixture cleanup or offline guard failed')

        cls.addClassCleanup(cleanup)
        fixture.setUp()
        preview = fixture.cli()
        fixture.assertEqual(preview['system_root_count'], 2)
        fixture.assertEqual(preview['verified_chain_sha256'],
                            list(map(cert_sha256, (fixture.leaf, fixture.issuer, fixture.root))))
        report = fixture.cli('--root-sha256', cert_sha256(fixture.root), '--confirm-sha256', fixture.pin,
                             '--expected-leaf-sha256', cert_sha256(fixture.leaf),
                             '--bundle-dir', str(fixture.target), code='bundle_created')
        fixture.assertEqual(report['ca_sha256'], fixture.pin)
        cls.bundle = fixture.home / 'client bundle'
        fixture.target.rename(cls.bundle)
        fixture.assertEqual((cls.bundle / 'company-ca.pem').read_bytes(), pem(fixture.root))
        cls.snapshot = {name: (cls.bundle / name).read_bytes() for name in report['files']}
        cls.settings = dict(line.split('=', 1) for line in (cls.bundle / 'session.env').read_text().splitlines())

        # The CLI saw a TLS-only service. Enable synthetic HTTP replies at
        # that exact endpoint only once export has finished.
        cls.server = fixture.server
        cls.server.RequestHandlerClass = tools._HTTPSReceiver
        cls.server.paths, cls.server.unexpected = [], []
        cls.url = f'https://127.0.0.1:{cls.server.server_port}'
        cls.sibling = _origin(fixture, 'sibling', fixture.root)
        cls.unapproved = _origin(fixture, 'unapproved', fixture.other)

    def setUp(self):
        self.user = Path(self.enterContext(tempfile.TemporaryDirectory(dir=self.fixture.home)))
        home = str(self.user)
        self.env = dict(
            self.fixture.env, HOME=home, USERPROFILE=home, XDG_CONFIG_HOME=home, APPDATA=home,
            TMPDIR=home, TEMP=home, TMP=home, NO_PROXY='*', GIT_CONFIG_NOSYSTEM='1',
            GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT='0', GIT_ALLOW_PROTOCOL='https',
            GIT_CEILING_DIRECTORIES=str(self.fixture.home), PIP_CONFIG_FILE=os.devnull,
            PIP_DISABLE_PIP_VERSION_CHECK='1', PIP_NO_INPUT='1',
            PYTHON_KEYRING_BACKEND='keyring.backends.null.Keyring',
        )
        self.assertTrue(self.settings.keys().isdisjoint(self.env))

    def tearDown(self):
        self.assertEqual({path.name for path in self.bundle.iterdir()}, set(self.snapshot))
        for name, content in self.snapshot.items():
            self.assertEqual((self.bundle / name).read_bytes(), content)

    def exercise(self, name, args, expected=b'{}', path='/check'):
        for phase, server, scoped, success in (
            ('before', self.server, False, False),
            ('approved', self.server, True, True),
            ('other origin, same CA', self.sibling, True, True),
            ('other origin, unapproved CA', self.unapproved, True, False),
            ('after', self.server, False, False),
        ):
            with self.subTest(phase=phase):
                env = self.env.copy()
                if scoped:
                    env[name] = self.settings[name]
                origin = f'https://127.0.0.1:{server.server_port}'
                argv = [arg.replace(self.url, origin) for arg in args]
                server.paths.clear()
                response = subprocess.run(tools.scoped_command(argv, env), cwd=self.bundle,
                                          env=tools.scoped_env(argv, env),
                                          stdin=subprocess.DEVNULL,
                                          capture_output=True, timeout=20)
                output = response.stdout + response.stderr
                self.assertEqual(server.unexpected, [])
                if success:
                    self.assertEqual(response.returncode, 0, output[:600])
                    self.assertIn(expected, response.stdout)
                    self.assertEqual(server.paths.count(path), 1)
                else:
                    self.assertNotEqual(response.returncode, 0)
                    self.assertRegex(output.lower(), rb'certificat|issuer|unable_to_verify|ssl peer')
                    self.assertEqual(server.paths, [])
        for config in ('.gitconfig', '.curlrc', '.config/pip/pip.conf', 'pip.conf', '.npmrc'):
            self.assertFalse((self.user / config).exists())

    def test_python_default_context(self):
        # No explicit SSL context, cafile or TLS hook in the client process.
        script = """
import http.client, sys, urllib.parse
url = urllib.parse.urlsplit(sys.argv[1])
client = http.client.HTTPSConnection(url.hostname, url.port, timeout=5)
client.request('GET', url.path)
response = client.getresponse()
print(response.status, response.read().decode('ascii'))
client.close()
"""
        self.exercise('SSL_CERT_FILE', [sys.executable, '-B', '-c', script, self.url + '/check'], b'200 {}')

    def test_dockerfile_step(self):
        dockerfile = (self.bundle / 'Dockerfile.example').read_text().replace('\\\n', '')
        base, step = dockerfile.splitlines()
        self.assertEqual(base, 'FROM python:3.12-slim')
        run, mount, setting, *command = shlex.split(step)
        self.assertEqual((run, mount), ('RUN', '--mount=type=secret,id=company_ca,required=true'))
        self.assertEqual(setting, 'SSL_CERT_FILE=/run/secrets/company_ca')
        self.check_load_command(command)

    def check_load_command(self, command):
        # Only run the fixed Python example locally. The container paths are
        # validated separately; the host process uses the bundle's own entry.
        script = "import os, ssl; ssl.create_default_context(cafile=os.environ['SSL_CERT_FILE'])"
        self.assertEqual(command, ['python', '-c', script])
        subprocess.run([sys.executable, *command[1:]], cwd=self.bundle, timeout=10, check=True,
                       env=dict(self.env, SSL_CERT_FILE=self.settings['SSL_CERT_FILE']))

    def test_compose_config(self):
        docker, plugin = shutil.which('docker'), shutil.which('docker-compose')
        if not (docker or plugin):
            self.skipTest('Docker Compose unavailable')
        cmd = [docker, 'compose'] if docker else [plugin]
        env = dict(self.env, DOCKER_CONFIG=str(self.user), DOCKER_HOST=f'unix://{self.user}/unused.sock',
                   COMPOSE_DISABLE_ENV_FILE='1')
        if docker and plugin:
            (self.user / 'config.json').write_text(json.dumps({'cliPluginsExtraDirs': [str(Path(plugin).parent)]}))
        if sys.platform == 'darwin' and Path('/usr/bin/sandbox-exec').exists():
            cmd[:0] = ['/usr/bin/sandbox-exec', '-p', '(version 1)(allow default)(deny network*)']
        if subprocess.run([*cmd, 'version'], env=env, cwd=self.bundle, capture_output=True, timeout=20).returncode:
            self.skipTest('Docker Compose unavailable in isolated home')
        result = subprocess.check_output(
            [*cmd, '-p', 'ca-check', '-f', 'compose.example.yaml', 'config', '--format', 'json'],
            env=env, cwd=self.bundle, timeout=20)
        services = json.loads(result)['services']
        self.assertEqual(set(services), {'ca-check'})
        service = services['ca-check']
        self.assertEqual(service['image'], 'python:3.12-slim')
        self.assertEqual(service['network_mode'], 'none')
        self.assertEqual(service['pull_policy'], 'never')
        self.assertTrue(service['read_only'])
        volume, = service['volumes']
        self.assertEqual(volume['type'], 'bind')
        self.assertTrue(volume['read_only'])
        self.assertEqual(Path(volume['source']), self.bundle / 'company-ca.pem')
        self.assertEqual(volume['target'], '/run/company-ca.pem')
        self.assertEqual(service['environment'], {'SSL_CERT_FILE': volume['target']})
        self.check_load_command(service['command'])

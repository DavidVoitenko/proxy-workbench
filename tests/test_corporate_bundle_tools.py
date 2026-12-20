"""One-command TLS trust with real clients and a local, non-forwarding HTTPS service."""
from importlib.util import find_spec
import ipaddress
import os
from pathlib import Path
import shutil
import ssl
import subprocess
import sys
import threading
import unittest

from cryptography import x509

from proxy_workbench.local_network import LocalHTTPServer
from tests import test_corporate_live_bundle as live
from tests.test_corporate_ca import pem, private_key
from tests.test_corporate_chain import make_cert
from tests.test_dev_clients_132 import Receiver


def scoped_command(args, env):
    """Use only the current command's CA file with the Windows TLS backend."""
    if os.name == 'nt':
        if args[0] == 'curl' and 'SSL_CERT_FILE' in env:
            return [*args[:2], '--cacert', env['SSL_CERT_FILE'], *args[2:]]
        if args[0] == 'git' and 'GIT_SSL_CAINFO' in env:
            return ['git', '-c', 'http.schannelUseSSLCAInfo=true', *args[1:]]
    return args


class _HTTPSReceiver(Receiver):
    def do_GET(self):
        if (self.path not in ('/check', '/repo.git/info/refs?service=git-upload-pack',
                              '/repo.git/HEAD', '/simple/pwb-fixture/')
                or 'Authorization' in self.headers or 'Proxy-Authorization' in self.headers):
            self.server.unexpected.append(self.path)
            self.send_error(404)
            return
        super().do_GET()


@unittest.skipUnless(hasattr(ssl.SSLSocket, 'get_verified_chain'), 'requires Python 3.13+')
class CorporateBundleTools(unittest.TestCase):
    def setUp(self):
        # The source contains two synthetic roots and an intermediate. The live
        # operation must publish only the independently confirmed root.
        fixture = live.LiveBundleTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        cert, key = fixture.home / 'tls.pem', fixture.home / 'tls.key'
        cert.write_bytes(pem(fixture.leaf) + pem(fixture.issuer))
        key.write_bytes(private_key(fixture.leaf))
        # Keep the address and SAN identical but switch to the other, unapproved
        # CA in the original PEM. A client trusting the whole file would pass.
        other = make_cert('PrivateMarker Other Leaf', fixture.other, is_ca=False,
                          san=[x509.IPAddress(ipaddress.ip_address('127.0.0.1'))])
        other_cert, other_key = fixture.home / 'other.pem', fixture.home / 'other.key'
        other_cert.write_bytes(pem(other))
        other_key.write_bytes(private_key(other))
        self.other_identity = other_cert, other_key
        self.approved_identity = cert, key
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
        context.num_tickets = 0
        self.server = self.enterContext(LocalHTTPServer(('127.0.0.1', 0), _HTTPSReceiver))
        self.server.paths, self.server.unexpected = [], []
        self.server.socket = context.wrap_socket(self.server.socket, server_side=True)
        worker = threading.Thread(target=self.server.serve_forever, args=(.02,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 3)
        self.addCleanup(self.server.shutdown)
        self.url = f'https://127.0.0.1:{self.server.server_port}'
        report = fixture.cli(fixture.options(self.server))
        self.assertEqual(report['code'], 'bundle_created')
        self.bundle = fixture.home / 'moved CA bundle'
        fixture.target.rename(self.bundle)
        self.assertEqual((self.bundle / 'company-ca.pem').read_bytes(), pem(fixture.root))
        self.settings = dict(line.split('=', 1) for line in (self.bundle / 'session.env').read_text().splitlines())
        self.user = fixture.home / 'empty-client-home'
        self.user.mkdir()
        # Do not inherit credentials, proxy variables, TLS overrides, shell
        # startup hooks, Git configuration or package indexes.
        self.env = {name: os.environ[name] for name in (
            'PATH', 'SYSTEMROOT', 'WORKBENCH_TEST_OFFLINE_CASE', 'WORKBENCH_TEST_OFFLINE_LOG'
        ) if name in os.environ}
        home = str(self.user)
        self.env.update(
            HOME=home, USERPROFILE=home, XDG_CONFIG_HOME=home, APPDATA=home, TMPDIR=home, TEMP=home, TMP=home,
            PYTHONPATH=str(Path(__file__).parent.resolve() / 'fixtures' / 'offline'), PYTHONNOUSERSITE='1',
            NO_PROXY='*', GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT='0',
            GIT_CEILING_DIRECTORIES=str(fixture.home), GIT_ALLOW_PROTOCOL='https',
            PIP_CONFIG_FILE=os.devnull, PIP_DISABLE_PIP_VERSION_CHECK='1', PIP_NO_INPUT='1',
        )

    def exercise(self, name, args, expected=b'{}', path='/check'):
        original = os.environ.get(name)
        for phase in ('before', 'other_ca', 'scoped', 'after'):
            with self.subTest(phase=phase):
                env = self.env.copy()
                if phase in ('other_ca', 'scoped'):
                    identity = self.other_identity if phase == 'other_ca' else self.approved_identity
                    self.server.socket.context.load_cert_chain(*identity)
                    env[name] = self.settings[name]
                self.server.paths.clear()
                response = subprocess.run(scoped_command(args, env), cwd=self.bundle, env=env,
                                          stdin=subprocess.DEVNULL,
                                          capture_output=True, timeout=20)
                output = response.stdout + response.stderr
                self.assertEqual(self.server.unexpected, [])
                if phase == 'scoped':
                    self.assertEqual(response.returncode, 0, output[:600])
                    self.assertIn(expected, response.stdout)
                    self.assertEqual(self.server.paths.count(path), 1)
                else:
                    self.assertNotEqual(response.returncode, 0)
                    self.assertRegex(output.lower(), rb'certificat|issuer|unable_to_verify|ssl peer')
                    self.assertEqual(self.server.paths, [])
                self.assertEqual(os.environ.get(name), original)
        for config in ('.gitconfig', '.curlrc', '.config/pip/pip.conf', 'pip.conf', '.npmrc'):
            self.assertFalse((self.user / config).exists())

    @unittest.skipUnless(shutil.which('curl'), 'curl unavailable')
    def test_curl(self):
        self.exercise('SSL_CERT_FILE', ['curl', '-q', '--proto', '=https', '--max-time', '5',
                                        '--noproxy', '*', '-fsS', self.url + '/check'])

    @unittest.skipUnless(shutil.which('git'), 'Git unavailable')
    def test_git(self):
        self.exercise('GIT_SSL_CAINFO', ['git', '-c', 'http.followRedirects=false', '-c', 'credential.helper=',
                                         'ls-remote', '--refs', '--', self.url + '/repo.git'],
                      b'1' * 40 + b'\trefs/heads/main', '/repo.git/info/refs?service=git-upload-pack')

    @unittest.skipUnless(shutil.which('node'), 'Node.js unavailable')
    def test_node(self):
        script = """
require('node:https').get(process.argv[1], response => response.pipe(process.stdout))
  .on('error', error => { console.error(error.code, error.message); process.exitCode = 1; });
"""
        self.exercise('NODE_EXTRA_CA_CERTS', ['node', '-e', script, self.url + '/check'])

    @unittest.skipUnless(find_spec('pip'), 'pip unavailable')
    def test_pip_index_only(self):
        # No install or download. The synthetic index contains a single
        # version link. No URL pointing at an archive may reach the handler.
        self.exercise('PIP_CERT', [sys.executable, '-B', '-m', 'pip', 'index', 'versions',
                                   '--use-deprecated=legacy-certs', '--no-cache-dir', '--retries', '0',
                                   '--timeout', '5', '--index-url', self.url + '/simple/', 'pwb-fixture'],
                      b'1.0', '/simple/pwb-fixture/')

    @unittest.skipUnless(find_spec('requests'), 'optional Requests dependency')
    def test_requests(self):
        script = """
import requests, sys
response = requests.get(sys.argv[1], timeout=5, allow_redirects=False)
response.raise_for_status()
print(response.text)
"""
        self.exercise('REQUESTS_CA_BUNDLE', [sys.executable, '-B', '-c', script, self.url + '/check'])

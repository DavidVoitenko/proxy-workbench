"""One-command TLS trust with real clients and a local, non-forwarding HTTPS service."""
from functools import lru_cache
from importlib.util import find_spec
import ipaddress
import os
from pathlib import Path
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from cryptography import x509

from proxy_workbench.base.local_network import LocalHTTPServer
from tests.network.corporate import test_corporate_live_bundle as live
from tests.network.corporate.test_corporate_ca import pem, private_key
from tests.network.corporate.test_corporate_chain import make_cert
from tests.integrations.dev.test_dev_clients_132 import Receiver


def _windows_curl_candidates():
    """Return candidate curl.exe paths on Windows, preferring native OpenSSL builds over MSYS."""
    native, msys = [], []
    seen = set()

    def add(path, *, is_msys=False):
        if not path:
            return
        candidate = Path(path)
        if not candidate.is_absolute():
            return
        key = os.path.normcase(os.path.realpath(str(candidate)))
        if key in seen:
            return
        seen.add(key)
        if candidate.is_file():
            (msys if is_msys else native).append(str(candidate))

    for entry in os.environ.get('PATH', '').split(os.pathsep):
        cleaned = entry.strip().strip('"')
        if not cleaned:
            continue
        folder = Path(cleaned)
        lower_parts = tuple(part.lower() for part in folder.parts[-2:])
        add(folder / 'curl.exe', is_msys=lower_parts == ('usr', 'bin'))

    git_roots = []
    git_path = shutil.which('git')
    if git_path:
        try:
            resolved = Path(git_path).resolve()
        except OSError:
            resolved = Path(git_path)
        add(resolved.parent / 'curl.exe',
            is_msys=tuple(part.lower() for part in resolved.parent.parts[-2:]) == ('usr', 'bin'))
        if len(resolved.parents) >= 2:
            git_roots.append(resolved.parents[1])
        if (len(resolved.parents) >= 3
                and resolved.parents[1].name.lower() in ('mingw64', 'mingw32', 'clangarm64', 'usr')):
            git_roots.append(resolved.parents[2])
    for env_var in ('ProgramFiles', 'ProgramFiles(x86)'):
        base = os.environ.get(env_var)
        if base:
            git_roots.append(Path(base) / 'Git')

    for root in git_roots:
        for subdir in ('mingw64', 'clangarm64', 'mingw32'):
            add(root / subdir / 'bin' / 'curl.exe')
        add(root / 'usr' / 'bin' / 'curl.exe', is_msys=True)

    return [*native, *msys]


def _curl_supports_openssl(executable):
    """Return True when ``executable`` runs with an active OpenSSL-family backend."""
    env = {name: os.environ[name] for name in ('PATH', 'SYSTEMROOT') if name in os.environ}
    env['CURL_SSL_BACKEND'] = 'openssl'
    try:
        probe = subprocess.run([str(executable), '--version'], env=env, stdin=subprocess.DEVNULL,
                               capture_output=True, text=True, timeout=10, check=False)
    except (OSError, subprocess.SubprocessError):
        return False
    if probe.returncode != 0:
        return False
    first_line = (probe.stdout.splitlines() or [''])[0].lower()
    return any(token in first_line and '(' + token not in first_line
               for token in ('openssl/', 'libressl/', 'boringssl'))


@lru_cache(maxsize=1)
def _windows_openssl_curl():
    for candidate in _windows_curl_candidates():
        if _curl_supports_openssl(candidate):
            return candidate
    return None


def curl_executable():
    """Select an OpenSSL-capable curl on Windows without weakening certificate checks."""
    if os.name == 'nt':
        return _windows_openssl_curl()
    return shutil.which('curl')


def scoped_command(args, env):
    """Use an OpenSSL-backed client and only the current command's CA file on Windows."""
    if os.name == 'nt':
        if args[0] == 'curl':
            executable = curl_executable() or args[0]
            if 'SSL_CERT_FILE' in env:
                return [executable, *args[1:2], '--cacert', env['SSL_CERT_FILE'], *args[2:]]
            return [executable, *args[1:]]
        if args[0] == 'git':
            return ['git', '-c', 'http.sslBackend=openssl', *args[1:]]
    return args


def scoped_env(args, env):
    """Select the OpenSSL TLS backend for MultiSSL Windows curl without lowering TLS checks."""
    if os.name == 'nt' and args and args[0] == 'curl':
        return dict(env, CURL_SSL_BACKEND='openssl')
    return env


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
            PYTHONPATH=str(Path(__file__).parents[1].resolve() / 'fixtures' / 'offline'), PYTHONNOUSERSITE='1',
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
                response = subprocess.run(scoped_command(args, env), cwd=self.bundle, env=scoped_env(args, env),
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

    @unittest.skipUnless(curl_executable(),
                         'OpenSSL-capable curl unavailable on Windows' if os.name == 'nt' else 'curl unavailable')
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


class WindowsClientSelectionTests(unittest.TestCase):
    def test_windows_scoped_commands_select_openssl_without_disabling_verification(self):
        curl_args = ['curl', '-q', '--proto', '=https', '--max-time', '5', '--noproxy', '*', '-fsS',
                     'https://127.0.0.1:8443/check']
        git_args = ['git', '-c', 'http.followRedirects=false', '-c', 'credential.helper=',
                    'ls-remote', '--refs', '--', 'https://127.0.0.1:8443/repo.git']
        with patch.object(os, 'name', 'nt'), patch.object(sys.modules[__name__], 'curl_executable',
                                                          return_value=r'C:\Git\mingw64\bin\curl.exe'):
            unscoped_curl = scoped_command(curl_args, {})
            scoped_curl = scoped_command(curl_args, {'SSL_CERT_FILE': './company-ca.pem'})
            curl_env = scoped_env(curl_args, {'SSL_CERT_FILE': './company-ca.pem'})
            unscoped_git = scoped_command(git_args, {})
            scoped_git = scoped_command(git_args, {'GIT_SSL_CAINFO': './company-ca.pem'})
            git_env = scoped_env(git_args, {'GIT_SSL_CAINFO': './company-ca.pem'})

        self.assertEqual(unscoped_curl[:2], [r'C:\Git\mingw64\bin\curl.exe', '-q'])
        self.assertNotIn('--cacert', unscoped_curl)
        self.assertEqual(scoped_curl[:4], [r'C:\Git\mingw64\bin\curl.exe', '-q', '--cacert', './company-ca.pem'])
        self.assertEqual(curl_env.get('CURL_SSL_BACKEND'), 'openssl')
        self.assertEqual(unscoped_git[:3], ['git', '-c', 'http.sslBackend=openssl'])
        self.assertEqual(scoped_git[:3], ['git', '-c', 'http.sslBackend=openssl'])
        self.assertEqual(git_env, {'GIT_SSL_CAINFO': './company-ca.pem'})
        for cmd in (unscoped_curl, scoped_curl, unscoped_git, scoped_git):
            joined = ' '.join(cmd).lower()
            for forbidden in ('--insecure', ' -k ', '--ssl-no-revoke', 'sslverify=false', 'schannelcheckrevoke=false'):
                self.assertNotIn(forbidden, f' {joined} ')

    def test_curl_openssl_detection_and_candidate_order(self):
        def fake_run(argv, **kwargs):
            self.assertEqual(kwargs['env'].get('CURL_SSL_BACKEND'), 'openssl')
            outputs = {
                'schannel': 'curl 8.10.1 (Windows) libcurl/8.10.1 Schannel WinIDN\n',
                'inactive': 'curl 8.12.1 (x86_64-w64-mingw32) libcurl/8.12.1 Schannel (OpenSSL/3.4.1)\n',
                'multissl': 'curl 8.12.1 (x86_64-w64-mingw32) libcurl/8.12.1 OpenSSL/3.4.1 (Schannel)\n',
                'msys': 'curl 8.12.1 (x86_64-pc-msys) libcurl/8.12.1 OpenSSL/3.4.1\n',
            }
            return subprocess.CompletedProcess(argv, 0, stdout=outputs[argv[0]], stderr='')

        with patch.object(subprocess, 'run', side_effect=fake_run):
            self.assertFalse(_curl_supports_openssl('schannel'))
            self.assertFalse(_curl_supports_openssl('inactive'))
            self.assertTrue(_curl_supports_openssl('multissl'))
            self.assertTrue(_curl_supports_openssl('msys'))

        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        sys32 = root / 'System32'
        git_root = root / 'Git'
        for rel in (sys32 / 'curl.exe', git_root / 'cmd' / 'git.exe',
                    git_root / 'mingw64' / 'bin' / 'curl.exe', git_root / 'usr' / 'bin' / 'curl.exe'):
            rel.parent.mkdir(parents=True, exist_ok=True)
            rel.write_bytes(b'')
        env = {'PATH': os.pathsep.join([str(sys32), str(git_root / 'usr' / 'bin'), str(git_root / 'cmd')])}
        with patch.dict(os.environ, env, clear=True), patch.object(shutil, 'which',
                                                                   return_value=str(git_root / 'cmd' / 'git.exe')):
            candidates = _windows_curl_candidates()
        self.assertEqual(candidates, [
            str(sys32 / 'curl.exe'),
            str(git_root / 'mingw64' / 'bin' / 'curl.exe'),
            str(git_root / 'usr' / 'bin' / 'curl.exe'),
        ])

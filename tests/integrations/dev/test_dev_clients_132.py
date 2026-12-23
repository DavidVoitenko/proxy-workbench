"""One real command through an inert listener, followed by a direct command."""
from http.server import BaseHTTPRequestHandler
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.integrations.dev import clients as dev
from proxy_workbench.base.local_network import LocalHTTPServer


class Receiver(BaseHTTPRequestHandler):
    """Fixed synthetic replies only. There is no upstream socket."""

    def do_GET(self):
        self.server.paths.append(self.path)
        if '/info/refs' in self.path:
            mime, body = 'text/plain', b'1' * 40 + b'\trefs/heads/main\n'
        elif '/simple/pwb-fixture/' in self.path:
            mime = 'text/html'
            body = b'<a href="pwb_fixture-1.0.tar.gz">pwb_fixture-1.0.tar.gz</a>'
        else:
            mime, body = 'application/json', b'{}'
        self.send_response(200)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@unittest.skipUnless(os.name == 'posix', 'POSIX one-shot prefix')
class RealOneShotTests(unittest.TestCase):
    def listener(self):
        server = LocalHTTPServer(('127.0.0.1', 0), Receiver)
        server.paths = []
        thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)
        return server

    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.home = root / 'home'
        self.home.mkdir()
        bindir = root / 'bin'
        bindir.mkdir()
        for name in ('env', 'git', 'curl', 'pip', 'pip3', 'npm', 'node'):
            path = shutil.which(name)
            if path:
                (bindir / name).symlink_to(path)
        self.env = dict(HOME=str(self.home), TMPDIR=str(root), PATH=f'{bindir}:/usr/bin:/bin',
                        PIP_CONFIG_FILE=os.devnull, PIP_DISABLE_PIP_VERSION_CHECK='1', PIP_NO_INPUT='1',
                        GIT_CONFIG_NOSYSTEM='1', GIT_TERMINAL_PROMPT='0',
                        npm_config_globalconfig=str(root / 'empty.npmrc'), npm_config_fetch_retries='0',
                        npm_config_update_notifier='false', npm_config_fetch_timeout='3000')
        self.enterContext(patch.dict(os.environ, self.env, clear=True))
        self.origin = self.listener()
        self.gateway = self.listener()
        self.url = f'http://127.0.0.1:{self.origin.server_port}'

    def exercise(self, tool, args, expected):
        if not dev._program(tool):
            self.skipTest(f'{tool} unavailable')
        # Both endpoints must stay on loopback. Remove only the numeric test
        # origin from the normal bypass list, without editing any client files.
        with patch.object(dev, 'EXCLUSIONS', 'localhost,::1'):
            current = dev.plan(tool, self.gateway.server_port)
            prefix = dev.one_shot(tool, self.gateway.server_port)
        argv = [*current.commands[tool], *args]
        # The second invocation is in the very same shell with no prefix.
        script = prefix + ' "$@" >/dev/null\nstatus=$?\n"$@" >/dev/null || exit 99\nexit "$status"'
        for online in (True, False):
            with self.subTest(online=online):
                if not online:
                    self.gateway.shutdown()
                    self.gateway.server_close()
                self.origin.paths.clear()
                self.gateway.paths.clear()
                done = subprocess.run(['/bin/sh', '-c', script, 'test', *argv], env=self.env,
                                      cwd=self.home, capture_output=True, timeout=30)
                self.assertNotEqual(done.returncode, 99, 'unprefixed command failed')
                self.assertEqual(done.returncode == 0, online, done.stderr[:300])
                self.assertEqual(self.origin.paths.count(expected), 1, self.origin.paths)
                if online:
                    self.assertIn(self.url + expected, self.gateway.paths)
                else:
                    self.assertFalse(self.gateway.paths)
                self.assertFalse(any('.tar.gz' in path for path in self.origin.paths + self.gateway.paths))
        for filename in ('.gitconfig', '.npmrc', '.curlrc', '.config/pip/pip.conf'):
            self.assertFalse((self.home / filename).exists())

    def test_curl(self):
        self.exercise('curl', ['-sSf', '--max-time', '3', self.url + '/curl'], '/curl')

    def test_git(self):
        self.exercise('git', ['ls-remote', '--', self.url + '/repo.git'],
                      '/repo.git/info/refs?service=git-upload-pack')

    def test_pip(self):
        self.exercise('pip', ['index', 'versions', '--retries', '0', '--timeout', '3', '--no-cache-dir',
                              '--index-url', self.url + '/simple/', 'pwb-fixture'], '/simple/pwb-fixture/')

    def test_npm(self):
        self.exercise('npm', ['ping', '--registry', self.url + '/npm/'], '/npm/-/ping')


class CheckTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_GATEWAY_TOKEN=''))

    def test_numeric_hosts_rejected_before_probe(self):
        for host in ('0x7f000001', '0x7f.0.0.1', '127.0X1'):
            with self.subTest(host=host), self.assertRaises(dev.DevClientError) as caught:
                dev.check('curl', 8899, f'http://{host}/', verify_gateway=False, runner=self.fail)
            self.assertEqual(caught.exception.code, 'invalid_url')

    def test_probe_home_and_status(self):
        def run(argv, *, env, cwd, **kwargs):
            if argv[1] in ('ls-remote', 'ping') or '--max-time' in argv:
                self.assertEqual(env['HOME'], cwd)
                self.assertEqual(env['USERPROFILE'], cwd)
            if argv[1] == 'ping':
                self.assertEqual(env['npm_config_fetch_retries'], '0')
            if argv[0] == 'npm':
                self.assertEqual(Path(env['npm_config_cache']).parent, Path(cwd))
            return subprocess.CompletedProcess(argv, 0, '503 1', '')

        with patch.object(dev, '_program', side_effect=lambda name: name):
            results = dev.check(['curl', 'git', 'npm'], 8899, 'https://workbench.invalid/',
                                verify_gateway=False, runner=run)
        curl = next(item for item in results if item['tool'] == 'curl' and item['action'] == 'probe')
        self.assertEqual(curl['http_status'], 503)
        self.assertFalse(curl['ok'])

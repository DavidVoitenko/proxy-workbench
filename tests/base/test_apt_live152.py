"""Opt-in real APT user setup test for a disposable Linux guest with only lo."""
from http.server import BaseHTTPRequestHandler
import json
import os
from pathlib import Path
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import unittest

from proxy_workbench.base.local_network import LocalHTTPServer


class Index(BaseHTTPRequestHandler):
    """Serve a single package record, never connect to an upstream."""

    def do_GET(self):
        self.server.requests.append(self.path)
        if self.path != self.server.index:
            self.send_error(404)
            return
        data = (f'Package: pwb-fixture\nVersion: {self.server.version}\nArchitecture: all\n'
                'Filename: unused.deb\nSize: 1\nDescription: Synthetic index entry\n\n').encode()
        self.send_response(200)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


@unittest.skipUnless(sys.platform == 'linux' and os.getenv('PWB_APT_LAB') == '1',
                     'requires the isolated APT lab')
class AptUserSetup(unittest.TestCase):
    def listener(self, version):
        server = LocalHTTPServer(('127.0.0.1', 0), Index)
        server.requests = []
        server.version = version
        thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)
        return server

    def setUp(self):
        self.assertNotEqual(os.getuid(), 0)
        self.assertEqual([name for _, name in socket.if_nameindex()], ['lo'])
        self.assertEqual(list(Path('/etc/apt').iterdir()), [], 'requires a clean disposable guest')
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.home = self.root / 'user home'
        self.home.mkdir(mode=0o700)
        self.env = dict(PATH='/usr/bin:/bin', HOME=str(self.home), TMPDIR=str(self.root),
                        LC_ALL='C', PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1',
                        PYTHONPATH=str(Path(__file__).resolve().parents[2]))
        self.origin = self.listener('1.0')
        self.proxy = self.listener('2.0')
        self.endpoint = f'http://127.0.0.1:{self.proxy.server_port}'
        url = f'http://127.0.0.1:{self.origin.server_port}'
        self.origin.index = '/fixture/Packages'
        self.proxy.index = url + self.origin.index
        (self.root / 'sources.list').write_text(f'deb [trusted=yes] {url}/ fixture/\n')

    def command(self, *args, success=True):
        # Only the test startup file and the block written by setup are sourced.
        proc = subprocess.run(['/bin/sh', '-ec', '. "$HOME/.profile"; exec "$@"', 'sh', *args],
                              env=self.env, cwd=self.root, stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=20, text=True)
        self.assertEqual(proc.returncode, 0 if success else 100, (args, proc.stderr, proc.stdout))
        if not success:
            self.assertIn(f'127.0.0.1:{self.proxy.server_port}', proc.stderr)
        return proc.stdout

    def setup_cli(self, action, *options):
        return json.loads(self.command(sys.executable, '-m', 'proxy_workbench', 'dev-clients',
                                       'setup', action, '--scope', 'user', '--json', *options))

    def observe(self, stage, active):
        dump = self.command('apt-config', 'dump')
        settings = [line for line in dump.splitlines() if line.lower().startswith(
            ('acquire::http::proxy ', 'acquire::https::proxy '))]
        expected = [f'Acquire::{scheme}::Proxy "{self.endpoint}";' for scheme in ('http', 'https')]
        self.assertCountEqual(settings, expected if active else [])
        print(stage, 'apt-config dump', settings, flush=True)

    def update(self, stage, target):
        # Fresh lists and empty caches prevent a previous success masking a failed update.
        work = self.root / stage
        (work / 'lists' / 'partial').mkdir(parents=True)
        (work / 'status').touch()
        options = ['-o', f'Dir::State={work}', '-o', f'Dir::State::status={work}/status',
                   '-o', f'Dir::Cache={work}', '-o', f'Dir::Etc={self.root}',
                   '-o', 'Dir::Etc::sourceparts=-', '-o', 'Acquire::Languages=none',
                   '-o', 'Acquire::Retries=0', '-o', 'Acquire::http::Timeout=2']
        self.origin.requests.clear()
        self.proxy.requests.clear()
        self.command('apt-get', *options, '--error-on=any', 'update', success=target is not None)
        for server in (self.origin, self.proxy):
            if server is target:
                self.assertIn(server.index, server.requests)
            else:
                self.assertEqual(server.requests, [])
        if target:
            record = self.command('apt-cache', *options, 'show', 'pwb-fixture')
            self.assertIn('Version: ' + target.version, record.splitlines())
            print(stage, target.index, 'Version:', target.version, flush=True)
        else:
            print(stage, 'update failed without direct fallback', flush=True)

    def test_setup_route_and_restore(self):
        profile = self.home / '.profile'
        original = b'# Original profile without trailing newline'
        profile.write_bytes(original)
        profile.chmod(0o640)
        print(self.command('apt-get', '--version').splitlines()[0], flush=True)
        selection = ['--tool', 'apt', '--port', str(self.proxy.server_port), '--shell-profile', 'profile']
        self.observe('before', False)
        self.update('before', self.origin)
        plan = self.setup_cli('plan', *selection)
        applied = self.setup_cli('apply', *selection, '--revision', plan['revision'], '--confirm')
        self.assertEqual(applied['state'], 'applied')
        status = self.setup_cli('status')
        self.assertEqual(status['preview'][0]['session'], 'active')
        self.observe('applied', True)
        check = self.setup_cli('check', '--confirm')
        self.assertEqual(check['checks'], [dict(tool='apt', result='config', ok=True)])
        print('setup check', check['checks'], flush=True)
        self.update('applied', self.proxy)
        self.proxy.shutdown()
        self.proxy.server_close()
        self.update('closed', None)
        self.assertEqual(self.setup_cli('restore', '--confirm')['state'], 'restored')
        self.assertEqual(list(self.home.iterdir()), [profile])
        self.assertEqual(profile.read_bytes(), original)
        self.assertEqual(stat.S_IMODE(profile.stat().st_mode), 0o640)
        self.observe('restored', False)
        self.update('restored', self.origin)

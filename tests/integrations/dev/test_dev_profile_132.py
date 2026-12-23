"""Private project profiles with disposable homes and installed developer tools."""
import contextlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.integrations.dev import clients as dev, profile as dev_profile
from proxy_workbench.base.local_network import LocalHTTPServer
from tests.integrations.dev.test_dev_clients_132 import Receiver


class StatusReceiver(Receiver):
    def do_GET(self):
        if self.path != '/status':
            return super().do_GET()
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"available":1}')

    def do_CONNECT(self):
        self.server.paths.append(self.path)
        self.send_error(405)



@unittest.skipUnless(os.name == 'posix', 'POSIX profile')
class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.home = self.base / 'home'
        self.project = self.base / 'project with spaces'
        self.directory = self.base / 'profile'
        self.home.mkdir()
        self.project.mkdir()
        self.env = {name: os.environ[name] for name in ('PATH', 'PYTHONPATH', 'WORKBENCH_TEST_OFFLINE_LOG')
                    if name in os.environ}
        self.env.update(HOME=str(self.home), TMPDIR=str(self.base), PYTHONDONTWRITEBYTECODE='1',
                        PYTHONPATH=os.pathsep.join((str(Path(__file__).resolve().parents[3]),
                                                    self.env.get('PYTHONPATH', ''))))
        self.enterContext(patch.dict(os.environ, self.env, clear=True))

    def command(self, verb, *extra, cwd=None, confirm=True):
        args = [sys.executable, '-m', 'proxy_workbench', 'dev-clients', 'profile-' + verb,
                '--directory', str(self.directory), '--json']
        if confirm:
            args.append('--confirm')
        if verb != 'run':
            args.extend(['--project', str(self.project)])
        if verb == 'create':
            args.extend(['--port', '8899'])
        return subprocess.run([*args, *extra], cwd=cwd or self.project, capture_output=True,
                              text=True, timeout=40, env=self.env)

    def test_separate_cli_processes_and_real_tools(self):
        for name in ('.gitconfig', '.npmrc', 'pip.conf'):
            (self.home / name).write_text('invalid local fixture')
        self.assertNotEqual(self.command('create', confirm=False).returncode, 0)
        self.assertFalse(self.directory.exists())
        self.assertEqual(self.command('create').returncode, 0)
        self.assertNotEqual(self.command('run', '--tool', 'git', cwd=self.base).returncode, 0)
        for tool in ('git', 'npm', 'pip'):
            if dev._program(tool):
                with self.subTest(tool=tool):
                    result = self.command('run', '--tool', tool)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(json.loads(result.stdout)['proxy'], 'http://127.0.0.1:8899')
        self.assertNotEqual(self.command('rollback', confirm=False).returncode, 0)
        self.assertTrue(self.directory.exists())
        self.assertEqual(self.command('rollback').returncode, 0)
        self.assertFalse(self.directory.exists())
        self.assertNotEqual(self.command('run', '--tool', 'git').returncode, 0)
        self.assertEqual(list(self.project.iterdir()), [])
        self.assertEqual({p.name: p.read_text() for p in self.home.iterdir()},
                         dict.fromkeys(('.gitconfig', '.npmrc', 'pip.conf'), 'invalid local fixture'))

    def manage(self, action, confirm=True):
        return dev_profile.manage(action, self.directory, self.project, confirm=confirm, port=8899)

    def test_persistent_configuration_routes_to_inert_listener(self):
        def listen():
            server = LocalHTTPServer(('127.0.0.1', 0), StatusReceiver)
            server.paths = []
            thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
            thread.start()
            self.addCleanup(server.server_close)
            self.addCleanup(thread.join, 2)
            self.addCleanup(server.shutdown)
            return server

        gateway, direct = listen(), listen()
        dev_profile.manage('create', self.directory, self.project, confirm=True, port=gateway.server_port)
        # Production rejects local URLs. Here both destinations must be numeric
        # loopback even if a particular tool ignores its proxy settings.
        with patch.object(dev, '_url', side_effect=lambda url: url), contextlib.chdir(self.project):
            for tool in ('git', 'npm', 'pip'):
                if not dev._program(tool):
                    continue
                with self.subTest(tool=tool):
                    gateway.paths.clear()
                    scheme = 'https' if tool == 'pip' else 'http'
                    target = f'127.0.0.1:{direct.server_port}'
                    url = f'{scheme}://{target}/fixture/'
                    options = dict(command='profile-run', directory=self.directory, tool=tool,
                                   confirm=True, url=url, package='pwb-fixture' if tool == 'pip' else None)
                    if tool == 'pip':
                        # The fake listener refuses CONNECT before any TLS or download.
                        with self.assertRaises(dev.DevClientError) as caught:
                            dev._profile(options)
                        self.assertEqual(caught.exception.code, 'probe')
                        self.assertIn(target, gateway.paths)
                    else:
                        self.assertEqual(dev._profile(options)['action'], 'probe')
                        self.assertTrue(any(path.startswith(url) for path in gateway.paths))
                    self.assertFalse(direct.paths)

    def test_refuse_mutation_before_any_removal(self):
        self.manage('create')
        for name in ('gitconfig', 'profile.json', 'npmrc', 'pip.conf'):
            path = self.directory / name
            original = path.read_bytes()
            path.write_bytes(b'changed\n')
            before = {p.name: p.read_bytes() for p in self.directory.iterdir()}
            with self.subTest(name=name), self.assertRaises((ValueError, OSError)):
                self.manage('rollback')
            self.assertEqual({p.name: p.read_bytes() for p in self.directory.iterdir()}, before)
            path.write_bytes(original)
        (self.directory / 'extra').touch()
        with self.assertRaises(ValueError):
            self.manage('rollback')
        self.assertEqual(len(list(self.directory.iterdir())), 5)

    def test_links_and_existing_directories_are_never_adopted(self):
        original = self.directory
        self.directory = self.home
        with self.assertRaises((ValueError, OSError)):
            self.manage('create')
        link = self.base / 'link'
        link.symlink_to(self.home, target_is_directory=True)
        self.directory = link / 'subdir'
        with self.assertRaises((ValueError, OSError)):
            self.manage('create')
        self.assertFalse((self.home / 'subdir').exists())
        self.directory = original
        self.manage('create')
        with self.assertRaises(FileExistsError):
            self.manage('create')
        path = self.directory / 'gitconfig'
        outside = self.home / 'keep'
        path.rename(outside)
        before = outside.read_bytes()
        for create_link in (path.symlink_to, path.hardlink_to):
            create_link(outside)
            with self.assertRaises((ValueError, OSError)):
                self.manage('rollback')
            self.assertEqual(outside.read_bytes(), before)
            path.unlink()

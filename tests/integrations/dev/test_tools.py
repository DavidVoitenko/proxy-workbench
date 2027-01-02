"""Public tools entry point, isolated user files and a local listener that never forwards."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path, PureWindowsPath
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as entry
from proxy_workbench.base import i18n
from proxy_workbench.base.local_network import LocalHTTPServer
from proxy_workbench.gateway import launch_local
from proxy_workbench.integrations.dev import tool_files, tools
from tests.gateway.test_launch_local import Fixture
from tests.support.offline_guard import offline_network


class DeveloperTools(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data = self.home / 'work bench'
        self.folder = self.data / 'tools'
        env = {k: os.environ[k] for k in ('PATH', 'SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP') if k in os.environ}
        env.update(HOME=str(self.home), USERPROFILE=str(self.home), APPDATA=str(self.home / 'roaming'),
                   PROXY_WORKBENCH_DATA=str(self.data))
        self.enterContext(patch.dict(os.environ, env, clear=True))
        self.enterContext(patch.object(i18n, 'LANG', 'en'))
        # Docker is part of a plain `tools on` with Docker Desktop only; the tests choose the system.
        self.docker = self.enterContext(patch.object(tool_files, 'docker_url'))
        self.assertEqual(self.home, Path.home())
        self.files = tool_files.locations(self.home, self.folder, sys.platform, os.environ)
        self.installed = self.enterContext(patch.object(tools, 'installed', return_value=True))
        self.session = self.enterContext(patch.object(tools, '_session', return_value={}))
        self.server = LocalHTTPServer(('127.0.0.1', 0), Fixture)
        self.server.calls = []
        self.server.status = 200, b'{"available":1}'
        worker = threading.Thread(target=self.server.serve_forever, args=(.02,), daemon=True)
        worker.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(worker.join)
        self.addCleanup(self.server.shutdown)
        self.port = str(self.server.server_port)
        os.environ['PROXY_WORKBENCH_GATEWAY_PORT'] = self.port
        self.url = 'http://127.0.0.1:' + self.port
        self.docker.side_effect = lambda port: f'http://127.0.0.1:{port}'

    def cli(self, *args, code=0):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            actual = entry.main(['tools', *args])
        self.assertEqual(actual, code, out.getvalue())
        return out.getvalue()

    def put(self, name, text):
        path = self.files[name]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode())
        return path

    def test_all_twice_and_offline_restore_even_after_uninstall(self):
        self.assertIn('vscode', self.cli('list'))
        self.enterContext(patch.object(tools, 'plain', return_value=True))
        out = self.cli('on', '--yes')
        for name in tools.NAMES:
            self.assertIn(name, out)
        snapshots = {path: path.read_bytes() for path in self.files.values()}
        for name in (*tool_files.SHELLS, 'git', 'cargo', 'vscode', 'npm', 'pip', 'docker'):
            self.assertIn(self.url.encode(), snapshots[self.files[name]])
        for name, prefix in [('sh', 'export '), ('fish', 'set -gx '), ('ps1', '$env:')]:
            text = self.files[name].read_text()
            for key in ('HTTPS_PROXY', 'ALL_PROXY', 'NO_PROXY', 'http_proxy', 'YARN_HTTP_PROXY', 'MAVEN_OPTS'):
                self.assertIn(prefix + key, text)
        self.assertIn('already set', self.cli('on', '--yes'))
        self.assertEqual(snapshots, {path: path.read_bytes() for path in snapshots})
        self.assertIn(self.url, self.cli('status'))
        self.server.status = 503, b''
        self.assertIn('lose access', self.cli('status', code=1))
        self.installed.return_value = False
        with patch.object(tools, 'endpoint', side_effect=AssertionError):
            self.cli('off')
            self.cli('off')
        self.assertFalse(any(path.exists() for path in snapshots))

    def test_decline_missing_tool_and_explicit_names(self):
        self.installed.side_effect = lambda name: name == 'git'
        with patch('builtins.input', return_value='no') as ask:
            self.cli('on', 'git', code=1)
            ask.assert_called_once()
        self.assertFalse(self.files['git'].exists())
        self.assertIn('not installed', self.cli('on', 'npm', '--yes', code=1))
        with patch('builtins.input', return_value='y'):
            self.cli('on', '--tool', 'git')
        self.assertEqual([name for name, path in self.files.items() if path.exists()], ['git'])
        self.cli('off', 'git')

    def test_existing_settings_and_independent_changes(self):
        originals = {
            'git': '[http]\r\n\tproxy = http://old:8000 # old\r\n[user]\r\n\tname = before',
            'pip': '[global]\nproxy: http://old:8000\n# before\n',
            'npm': '; before\nproxy = http://old:8000\n',
            'gradle': '# before\nsystemProp.http.proxyPort=3128\n',
            'cargo': '[http]\nproxy = "http://old:8000" # before\n',
            'docker': '{"credsStore":"before","proxies":{"default":{"httpProxy":"http://old:8000","x":1}}}',
            'vscode': '\ufeff{\r\n// before\r\n"http.proxy" : "http://old:8000", /* keep */\r\n'
                      '"x": [{"http.proxy":"unrelated",}], "url":"https://host//",\r\n}',
        }
        for name, text in originals.items():
            path = self.put(name, text)
            if os.name != 'nt':
                path.chmod(0o640)
        out = self.cli('on', *originals, '--yes')
        self.assertEqual(out.count('Replaces an existing'), len(originals))
        self.assertNotIn('old:8000', out)
        self.assertNotIn('before', (self.folder / 'docker.json').read_text().replace('"before"', ''))
        self.cli('on', *originals, '--yes')
        for name in originals:
            path = self.files[name]
            path.write_bytes(path.read_bytes().replace(b'before', b'after'))
        self.cli('off', 'git')
        self.assertIn(self.url, self.files['npm'].read_text())
        self.cli('off')
        for name, text in originals.items():
            path = self.files[name]
            self.assertEqual(path.read_bytes(), text.replace('before', 'after').encode(), name)
            if os.name != 'nt':
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o640)

    def test_added_json_keys_preserve_siblings_and_comments(self):
        vs = self.put('vscode', '{// head\n  "a": [1,2,],\n}')
        docker = self.put('docker', '{"x":1}')
        self.cli('on', 'vscode', 'docker', '--yes')
        vs.write_bytes(vs.read_bytes().replace(b'1,2', b'3,4'))
        docker.write_bytes(docker.read_bytes().replace(b'"default": {', b'"default": {"extra":2,'))
        self.cli('off')
        self.assertEqual(vs.read_bytes(), b'{// head\n  "a": [3,4,],\n}')
        self.assertEqual(json.loads(docker.read_bytes()), {'x': 1, 'proxies': {'default': {'extra': 2}}})

    def test_broken_sensitive_and_unreadable_files_left_alone(self):
        originals = {'vscode': '{// missing', 'docker': '{"proxies": null}', 'git': '[broken',
                     'npm': 'proxy=http://person:do-not-copy@localhost\n', 'pip': 'no section',
                     'cargo': '[http]\nproxy=???'}
        for name, text in originals.items():
            self.put(name, text)
        out = self.cli('on', *originals, '--yes', code=1)
        self.assertNotIn('do-not-copy', out)
        for name, text in originals.items():
            self.assertEqual(self.files[name].read_bytes(), text.encode())
            self.assertFalse((self.folder / (name + '.json')).exists())
        git = self.files['git']
        git.write_bytes(b'\xff')
        self.cli('on', 'git', '--yes', code=1)
        self.assertEqual(git.read_bytes(), b'\xff')
        if os.name != 'nt':
            git.write_bytes(b'')
            git.chmod(0o400)
            self.cli('on', 'git', '--yes', code=1)
            self.assertEqual(git.read_bytes(), b'')

    def test_a_line_changed_by_the_person_stays_and_never_blocks_off(self):
        git = self.put('git', '[http]\n\tproxy = http://old:8000\n')
        self.cli('on', 'git', 'npm', 'vscode', 'docker', '--yes')
        git.write_bytes(git.read_bytes().replace(self.url.encode(), b'http://theirs:1'))
        self.assertIn('gone or you changed', self.cli('status', code=1))
        out = self.cli('off', 'git')
        self.assertIn('left as it is', out)
        self.assertIn('http://old:8000', out)
        self.assertEqual(git.read_bytes(), b'[http]\n\tproxy = http://theirs:1\n')
        self.assertFalse((self.folder / 'git.json').exists())
        self.files['npm'].unlink()
        self.files['vscode'].write_bytes(b'{"a": 1}')
        self.files['docker'].write_bytes(b'{}')
        self.cli('off')
        self.assertFalse(self.files['npm'].exists())
        self.assertEqual(self.files['vscode'].read_bytes(), b'{"a": 1}')
        self.assertFalse(self.files['docker'].exists())  # we had created it, and nothing else is in it
        self.assertEqual(list(self.folder.glob('*.json')), [])

    def test_one_of_two_keys_changed(self):
        npm = self.put('npm', 'color=true\n')
        self.cli('on', 'npm', '--yes')
        npm.write_bytes(npm.read_bytes().replace(('https-proxy=' + self.url).encode(), b'https-proxy=http://x:2'))
        self.cli('off')
        self.assertEqual(npm.read_bytes(), b'color=true\nhttps-proxy=http://x:2\n')

    def test_the_shared_file_of_one_program_is_not_taken_for_all(self):
        self.cli('on', 'curl', '--yes')
        self.assertIn('Run tools off env', self.cli('on', 'env', '--yes', code=1))
        self.cli('off', 'env')
        self.cli('on', 'env', '--yes')
        self.assertIn('already set', self.cli('on', 'env', '--yes'))

    def test_an_older_file_does_not_hide_a_folder_chosen_by_a_variable(self):
        older = {'cargo': self.home / '.cargo/config', 'pip': self.home / 'Library/Application Support/pip/pip.conf'}
        for name, variable in (('cargo', 'CARGO_HOME'), ('pip', 'PIP_CONFIG_FILE')):
            older[name].parent.mkdir(parents=True)
            older[name].write_text('')
            with self.subTest(name=name), patch.dict(os.environ, {variable: str(self.home / 'other')}):
                self.cli('on', name, '--yes', code=1)
                self.assertEqual(older[name].read_text(), '')

    def test_edited_shell_file_is_left(self):
        self.cli('on', 'env', '--yes')
        self.files['sh'].write_bytes(b'mine\n')
        self.cli('off')
        self.assertEqual(self.files['sh'].read_bytes(), b'mine\n')
        self.assertFalse(self.files['fish'].exists())

    @unittest.skipIf(os.name == 'nt', 'POSIX permission bits')
    def test_group_writable_file_keeps_its_rights(self):
        git = self.put('git', '[user]\n\tname = a\n')
        git.chmod(0o664)
        self.cli('on', 'git', '--yes')
        self.cli('off')
        self.assertEqual(stat.S_IMODE(git.stat().st_mode), 0o664)

    def test_docker_left_out_of_a_plain_on_where_it_would_cut_containers_off(self):
        with patch.object(tools, 'plain', side_effect=lambda name: name != 'docker'):
            self.assertIn('docker skipped', self.cli('on', '--yes'))
            self.assertFalse(self.files['docker'].exists())
            self.cli('on', 'docker', '--yes')
            self.assertTrue(self.files['docker'].exists())
            self.cli('off')

    def test_run_keeps_keys_and_own_git_settings(self):
        os.environ.update(OPENAI_API_KEY='made-up', NO_PROXY='corp.test', ALL_PROXY='http://other:1',
                          GIT_CONFIG_COUNT='1', GIT_CONFIG_KEY_0='user.name', GIT_CONFIG_VALUE_0='a',
                          PROXY_WORKBENCH_API_KEY='made-up-too')
        env = tools.child_environment('git', 9)
        self.assertEqual(env['OPENAI_API_KEY'], 'made-up')
        self.assertNotIn('PROXY_WORKBENCH_API_KEY', env)
        self.assertEqual(env['ALL_PROXY'], 'http://127.0.0.1:9')
        self.assertEqual(env['NO_PROXY'], 'corp.test,localhost,127.0.0.1,::1')
        self.assertEqual((env['GIT_CONFIG_COUNT'], env['GIT_CONFIG_KEY_0'], env['GIT_CONFIG_KEY_1']),
                         ('2', 'user.name', 'http.proxy'))
        with patch.object(subprocess, 'run', return_value=subprocess.CompletedProcess([], 0)) as child, \
                patch.object(tools.shutil, 'which', return_value=sys.executable):
            self.cli('run', '--', 'claude', '-p', 'explain the token parser')
            self.assertEqual(child.call_args.args[0][1:], ['-p', 'explain the token parser'])
            self.assertIn('serve', self.cli('run', '--', 'ollama', 'pull', 'x'))
            self.assertNotIn('HTTP_PROXY', child.call_args.kwargs['env'])

    def test_windows_cmd_files_run_only_with_harmless_arguments(self):
        shim = 'C:\\Program Files (x86)\\nodejs\\npm.cmd'
        with patch.object(launch_local.os, 'name', 'nt'), patch.object(launch_local.shutil, 'which', return_value=shim), \
                patch.object(launch_local.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0)) as child, \
                redirect_stderr(io.StringIO()):
            self.assertEqual(launch_local.launch(['npm', 'view', 'left pad'], {}, own=True), 0)
            self.assertEqual(launch_local.launch(['npm', 'x&calc'], {}, own=True), 127)
            self.assertEqual(launch_local.launch(['npm', 'view'], {}), 127)
        child.assert_called_once()

    def test_link_in_place_of_file_or_directory(self):
        victim = self.home / 'victim'
        victim.write_bytes(b'{}')
        try:
            self.files['docker'].parent.symlink_to(self.home, target_is_directory=True)
            self.files['git'].symlink_to(victim)
        except OSError:
            if os.name != 'nt':
                raise
            self.skipTest('Creating links is disabled for this account')
        self.cli('on', 'docker', 'git', '--yes', code=1)
        self.assertFalse((self.home / 'config.json').exists())
        self.assertEqual(victim.read_bytes(), b'{}')
        self.assertTrue(self.files['git'].is_symlink())

    def test_port_failure_and_auth(self):
        for status in (407, 503):
            self.server.status = status, b''
            out = self.cli('on', 'git', '--yes', code=1)
            self.assertIn('passwordless' if status == 407 else 'lose access', out)
            self.assertFalse(self.files['git'].exists())
            self.cli('status', code=1)
        self.assertTrue(all(call == ('/status', None, None) for call in self.server.calls))

    def test_vpn_requires_connected_session_and_passwordless_handshake(self):
        self.session.return_value = dict(running=True, phase='connected', port=9001)
        with patch.object(tools.socket, 'create_connection') as connect:
            sock = connect.return_value.__enter__.return_value
            stream = sock.makefile.return_value.__enter__.return_value
            stream.read.return_value = b'\x05\xff'
            self.cli('on', '--vpn', 'git', '--yes', code=1)
            stream.read.return_value = b'\x05\x00'
            self.cli('on', 'git', '--yes')
            self.assertIn('127.0.0.1:9001', self.files['git'].read_text())
            self.session.return_value = {}
            self.cli('status', code=1)
            self.cli('off')
        self.assertFalse(self.server.calls)

    def test_child_only_and_docker_note(self):
        original = dict(os.environ)
        with patch.object(subprocess, 'run', return_value=subprocess.CompletedProcess([], 17)) as child:
            for name in ('codex', 'claude', 'docker', 'git', 'pip', 'npm'):
                with patch.object(tools.shutil, 'which', return_value=sys.executable):
                    out = self.cli('run', '--', name, 'pull', '--help', 'one arg', code=17)
                argv, = child.call_args.args
                self.assertEqual(argv[1:], ['pull', '--help', 'one arg'])
                self.assertFalse(child.call_args.kwargs['shell'])
                env = child.call_args.kwargs['env']
                for key in ('HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY'):
                    self.assertEqual(env[key], self.url)
                self.assertIn('127.0.0.1', env['NO_PROXY'])
                if name == 'docker':
                    self.assertIn('daemon', out)
                if name in ('git', 'pip', 'npm'):
                    key = {'git': 'GIT_CONFIG_VALUE_0', 'pip': 'PIP_PROXY', 'npm': 'npm_config_proxy'}[name]
                    self.assertEqual(env[key], self.url)
        self.assertFalse(self.data.exists())
        self.assertEqual(original, dict(os.environ))

    def test_windows_roaming_paths(self):
        home = PureWindowsPath('C:/Users/Test User')
        files = tool_files.locations(home, home / 'data', 'win32', {})
        self.assertEqual(files['pip'], home / 'AppData/Roaming/pip/pip.ini')
        self.assertEqual(files['vscode'], home / 'AppData/Roaming/Code/User/settings.json')
        self.assertEqual(files['docker'], home / '.docker/config.json')

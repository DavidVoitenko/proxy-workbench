"""One-shot developer tool settings against a loopback fixture that plays the gateway.

Real curl, git, pip and npm run when they are on PATH, with HOME in a temporary
folder. Targets use the reserved .invalid domain, so only the proxy route can
reach them. Nothing is installed or downloaded and no global file is written.
"""
import contextlib
from http.server import BaseHTTPRequestHandler
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.integrations.dev import clients as dev_clients
from proxy_workbench.base.local_network import LocalHTTPServer
from tests.support.offline_guard import offline_network


SHA = '1' * 40


class Fixture(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.calls.append((self.path, self.headers.get('Proxy-Authorization'),
                                  self.headers.get('Authorization')))
        if self.path == '/status':
            code, kind, body = 200, 'application/json', json.dumps({'available': self.server.available}).encode()
        elif self.path.startswith('http://workbench.invalid/repo.git/info/refs'):
            code, kind, body = 200, 'text/plain', f'{SHA}\trefs/heads/main\n'.encode()
        elif self.path.startswith('http://workbench.invalid/'):
            code, kind, body = 200, 'application/json', b'{}'
        else:
            code, kind, body = 404, 'text/plain', b''
        self.send_response(code)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_CONNECT(self):
        self.server.calls.append((self.path, self.headers.get('Proxy-Authorization'), None))
        self.send_error(405)

    def log_message(self, *args):
        pass


def tool(name):
    return shutil.which('pip3') or shutil.which('pip') if name == 'pip' else shutil.which(name)


class DevClientTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='workbench-dev-home-')))
        server = LocalHTTPServer(('127.0.0.1', 0), Fixture)
        server.calls, server.available = [], 1
        thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)
        self.server, self.port = server, server.server_port
        self.proxy = f'http://127.0.0.1:{self.port}'
        keep = {name: os.environ[name] for name in ('PATH', 'TMPDIR', 'TEMP', 'TMP', 'SYSTEMROOT', 'LANG')
                if name in os.environ}
        # Synthetic home and hostile leftovers: none may reach a tool or the gateway.
        self.enterContext(patch.dict(os.environ, {
            **keep, 'HOME': str(self.home), 'USERPROFILE': str(self.home), 'APPDATA': str(self.home),
            'PROXY_WORKBENCH_LANG': 'en', 'ALL_PROXY': 'http://old:all-secret@127.0.0.1:1',
            'HTTPS_PROXY': 'http://old:env-secret@127.0.0.1:1', 'NO_PROXY': '*',
            'GIT_CONFIG_COUNT': '1', 'GIT_CONFIG_KEY_0': 'http.extraHeader',
            'GIT_CONFIG_VALUE_0': 'Authorization: Bearer env-git-secret',
            'NPM_TOKEN': 'npm-env-secret'}, clear=True))
        self.before = sorted(str(path.relative_to(self.home)) for path in self.home.rglob('*'))

    def secrets_absent(self, text):
        for secret in ('all-secret', 'env-secret', 'env-git-secret', 'npm-env-secret', 'git-secret',
                       'npm-secret', 'pip-secret', 'url-secret'):
            self.assertNotIn(secret, text)

    # Plan and environment

    def test_plan_routes_each_tool_without_files_or_credentials(self):
        plan = dev_clients.plan('all', self.port)
        self.assertEqual(plan.tools, dev_clients.TOOLS)
        self.assertEqual(plan.variables['HTTPS_PROXY'], self.proxy)
        self.assertEqual(plan.variables['http_proxy'], self.proxy)
        self.assertEqual(plan.variables['GIT_CONFIG_KEY_0'], 'http.proxy')
        self.assertEqual(plan.variables['PIP_PROXY'], self.proxy)
        self.assertEqual(plan.variables['npm_config_https_proxy'], self.proxy)
        self.assertEqual(plan.variables['NO_PROXY'], 'localhost,127.0.0.1,::1')
        self.assertEqual(plan.commands['curl'], ('curl', '-q'))
        self.assertTrue(all('@' not in value for value in plan.variables.values()))
        self.assertEqual(dev_clients.plan(['npm', 'curl', 'npm'], self.port).tools, ('curl', 'npm'))
        self.assertNotIn('PIP_PROXY', dev_clients.plan('git', self.port).variables)
        env = dev_clients.child_environment('git', self.port)
        self.assertEqual(env['HOME'], str(self.home))
        self.assertEqual(env['GIT_CONFIG_VALUE_0'], self.proxy)
        self.assertEqual(env['NO_PROXY'], 'localhost,127.0.0.1,::1')
        self.assertFalse({'ALL_PROXY', 'NPM_TOKEN', 'PROXY_WORKBENCH_LANG'} & set(env))
        self.secrets_absent(json.dumps(env))

    def test_refusals(self):
        for port in (0, 65536, '80a', None, True):
            with self.assertRaises(dev_clients.DevClientError) as caught:
                dev_clients.plan('git', port)
            self.assertEqual(caught.exception.code, 'invalid_port')
        for name in ('docker', 'curl;rm', '', []):
            with self.assertRaises(dev_clients.DevClientError):
                dev_clients.plan(name, self.port)
        with self.assertRaises(dev_clients.DevClientError) as caught:
            dev_clients.shell_snippets('git', self.port, 'cmd')
        self.assertEqual(caught.exception.code, 'invalid_shell')
        for url in ('http://user:url-secret@workbench.invalid/', 'http://workbench.invalid/?token=url-secret',
                    'ftp://workbench.invalid/', 'http://localhost/', 'http://127.0.0.1/', 'http://10.0.0.1/',
                    'http://workbench.invalid/a;b', 'http://workbench.invalid/$(id)', 'file:///etc/passwd',
                    'http://workbench.invalid/%0a', 'http://workbench.invalid/api/token', 'http://a.localhost/',
                    'ext::sh -c id', '-u http://x/', 'http://workbench.invalid:70000/'):
            with self.subTest(url=url), self.assertRaises(dev_clients.DevClientError) as caught:
                dev_clients.check('curl', self.port, url, runner=self.fail)
            self.assertEqual(caught.exception.code, 'invalid_url')
            self.assertNotIn('secret', str(caught.exception))

    def test_gateway_password_stops_before_any_socket_or_program(self):
        with patch.dict(os.environ, PROXY_WORKBENCH_GATEWAY_TOKEN='gateway-secret'):
            for call in (lambda: dev_clients.plan('curl', self.port),
                         lambda: dev_clients.check('all', self.port, runner=self.fail)):
                with self.assertRaises(dev_clients.DevClientError) as caught:
                    call()
                self.assertEqual(caught.exception.code, 'token')
                self.assertNotIn('gateway-secret', str(caught.exception))
        self.assertEqual(self.server.calls, [])

    def test_gateway_must_be_ready(self):
        self.server.available = 0
        with self.assertRaises(dev_clients.DevClientError) as caught:
            dev_clients.check('curl', self.port, runner=self.fail)
        self.assertEqual(caught.exception.code, 'empty')
        with socket_port() as closed, self.assertRaises(dev_clients.DevClientError) as caught:
            dev_clients.check('curl', closed, runner=self.fail)
        self.assertEqual(caught.exception.code, 'offline')

    # Shell text, executed by a real POSIX shell

    @unittest.skipUnless(shutil.which('sh') and os.name != 'nt', 'POSIX shell required')
    def test_posix_apply_refuses_overwrite_and_restore_returns_previous_state(self):
        apply, restore = dev_clients.shell_snippets('all', self.port, 'posix')
        names = list(dev_clients.plan('all', self.port).variables)
        show = 'env | grep -E "^(' + '|'.join(names) + ')=" | sort'
        clean = {'PATH': os.environ['PATH'], 'HOME': str(self.home)}

        def sh(script, env):
            return subprocess.run(['sh', '-c', script], env=env, capture_output=True, text=True, timeout=10)

        applied = sh(f'{apply}\n{show}\necho ---\n{restore}\n{show}', clean)
        shown, _, after = applied.stdout.partition('---\n')
        self.assertEqual((applied.returncode, applied.stderr), (0, ''))
        self.assertEqual(len(shown.splitlines()), len(names))
        self.assertIn(f'GIT_CONFIG_VALUE_0={self.proxy}', shown)
        self.assertEqual(after, '')
        busy = sh(f'{apply}\necho "$HTTPS_PROXY|${{PIP_PROXY-unset}}"', {**clean, 'HTTPS_PROXY': 'http://keep:1'})
        self.assertEqual(busy.stdout.strip(), 'http://keep:1|unset')
        self.assertIn('already set', busy.stderr)
        self.assertEqual(dev_clients.restore_snippet('all'), restore)
        self.assertTrue(dev_clients.one_shot('curl', self.port).startswith(f"env HTTP_PROXY='{self.proxy}'"))

    def test_powershell_text(self):
        apply, restore = dev_clients.shell_snippets(['git', 'npm'], self.port, 'powershell')
        self.assertIn("Test-Path \"Env:$_\"", apply)
        self.assertIn(f"$env:GIT_CONFIG_VALUE_0 = '{self.proxy}'", apply)
        self.assertIn('Remove-Item "Env:$_"', restore)
        self.assertIn("'npm_config_noproxy'", restore)

    # Real tools, read-only

    def test_config_checks_see_the_gateway_through_real_tools(self):
        # User files with hostile values: environment and command scope must win.
        (self.home / '.npmrc').write_text('proxy=http://user:npm-secret@127.0.0.1:2/\n', encoding='utf-8')
        pip_dir = self.home / '.config' / 'pip'
        pip_dir.mkdir(parents=True)
        (pip_dir / 'pip.conf').write_text('[global]\nproxy = http://user:pip-secret@127.0.0.1:2\n',
                                          encoding='utf-8')
        (self.home / '.gitconfig').write_text('[http]\n\tproxy = http://user:git-secret@127.0.0.1:2\n',
                                              encoding='utf-8')
        self.before = sorted(str(path.relative_to(self.home)) for path in self.home.rglob('*'))
        present = [name for name in dev_clients.TOOLS if tool(name)]
        if not present:
            self.skipTest('No developer tools on PATH')
        results = dev_clients.check(present, self.port)
        self.assertEqual({item['tool'] for item in results}, set(present))
        self.assertTrue(all(item['ok'] for item in results), results)
        if 'git' in present:
            self.assertEqual([item['scope'] for item in results if item['tool'] == 'git'], ['command'])
        self.secrets_absent(json.dumps(results))
        self.assertEqual(self.server.calls, [('/status', None, None)])
        self.assert_home_unchanged()

    @unittest.skipUnless(tool('git'), 'git required')
    def test_url_specific_git_proxy_is_reported_by_scope_without_its_value(self):
        (self.home / '.gitconfig').write_text(
            '[http "https://workbench.invalid/"]\n\tproxy = http://user:git-secret@127.0.0.1:2\n', encoding='utf-8')
        results = dev_clients.check('git', self.port, runner=subprocess.run)
        self.assertEqual(results, [{'tool': 'git', 'action': 'config', 'ok': False, 'scope': 'global',
                                    'exit_code': 0}])

    @unittest.skipUnless(tool('git'), 'git required')
    def test_synthetic_repository_config_is_overridden_but_not_edited(self):
        repo = self.home / 'synthetic'
        subprocess.run(['git', 'init', '-q', str(repo)], check=True, env=dict(os.environ), timeout=10)
        config = repo / '.git' / 'config'
        subprocess.run(['git', 'config', 'http.proxy', 'http://user:git-secret@127.0.0.1:2'], cwd=repo,
                       check=True, env=dict(os.environ), timeout=10)
        before = config.read_bytes()
        env = dev_clients.child_environment('git', self.port)
        got = subprocess.run(['git', 'config', '--show-scope', '--get', 'http.proxy'], cwd=repo, env=env,
                             capture_output=True, text=True, timeout=10)
        self.assertEqual(got.stdout.strip(), f'command\t{self.proxy}')
        self.assertEqual(config.read_bytes(), before)
        self.assertFalse((repo / '.git' / 'index').exists())  # nothing added, nothing committed

    def test_network_probes_use_the_gateway_and_send_no_stored_credentials(self):
        (self.home / '.npmrc').write_text('//workbench.invalid/:_authToken=npm-secret\n', encoding='utf-8')
        (self.home / '.gitconfig').write_text(
            '[http]\n\textraHeader = Authorization: Bearer git-secret\n'
            '[url "http://workbench.invalid/other/"]\n\tinsteadOf = http://workbench.invalid/repo.git\n',
            encoding='utf-8')
        self.before = sorted(str(path.relative_to(self.home)) for path in self.home.rglob('*'))
        cases = [(name, url) for name, url in (('curl', 'http://workbench.invalid/plain'),
                                               ('git', 'http://workbench.invalid/repo.git'),
                                               ('npm', 'http://workbench.invalid/registry/')) if tool(name)]
        if not cases:
            self.skipTest('No developer tools on PATH')
        for name, url in cases:
            with self.subTest(tool=name):
                results = dev_clients.check(name, self.port, url)
                probe = [item for item in results if item['action'] == 'probe']
                self.assertEqual(len(probe), 1, results)
                self.assertTrue(probe[0]['ok'], results)
                if name == 'curl':
                    self.assertEqual(probe[0]['http_status'], 200)
                    self.assertIn(probe[0]['proxy_used'], (True, None))  # None: curl without %{proxy_used}
                if name == 'git':
                    self.assertEqual(probe[0]['refs'], 1)
        forwarded = [path for path, _, _ in self.server.calls if path != '/status']
        self.assertTrue(forwarded and all(path.startswith('http://workbench.invalid/') for path in forwarded),
                        forwarded)
        self.assertTrue(all(proxy_auth is None and auth is None for _, proxy_auth, auth in self.server.calls),
                        self.server.calls)
        self.secrets_absent(repr(self.server.calls))
        self.assert_home_unchanged()

    # Injected runner: argv shape, redaction and failures

    def test_fixed_argv_no_shell_and_redacted_failure(self):
        seen = []

        def runner(argv, **options):
            seen.append((argv, options))
            return subprocess.CompletedProcess(
                argv, 7, '', 'fatal: unable to access https://user:url-secret@x/: Authorization: Bearer url-secret\n')

        with patch.object(dev_clients, '_program', lambda name: f'/fixed/{name}'):
            results = dev_clients.check('all', self.port, 'https://workbench.invalid/x', runner=runner)
        self.assertTrue(seen and all(options['shell'] is False and options['stdin'] == subprocess.DEVNULL
                                     for _, options in seen))
        self.assertEqual({argv[0] for argv, _ in seen}, {f'/fixed/{name}' for name in dev_clients.TOOLS})
        curl = [argv for argv, _ in seen if argv[0] == '/fixed/curl']
        self.assertTrue(all(argv[1] == '-q' and '-k' not in argv and '--insecure' not in argv for argv in curl))
        git_probe = next(options['env'] for argv, options in seen if argv[1:2] == ['ls-remote'])
        self.assertEqual(git_probe['GIT_CONFIG_VALUE_1'], '')
        self.assertEqual(git_probe['GIT_TERMINAL_PROMPT'], '0')
        self.assertEqual(git_probe['GIT_ALLOW_PROTOCOL'], 'http:https')
        self.assertFalse(any(item['ok'] for item in results))
        self.assertTrue(all('***' in item['detail'] for item in results))
        self.secrets_absent(json.dumps(results))
        self.assertFalse(any('TLS' in key or 'SSL' in key.upper() or 'CA_' in key
                             for _, options in seen for key in options['env']))

    def test_timeout_and_missing_program(self):
        def runner(argv, **options):
            raise subprocess.TimeoutExpired(argv, 1)

        with patch.object(dev_clients, '_program', lambda name: None if name == 'npm' else f'/fixed/{name}'):
            results = dev_clients.check(['curl', 'npm'], self.port, runner=runner)
        self.assertEqual([(item['tool'], item['action'], item['ok']) for item in results],
                         [('curl', 'version', False), ('npm', 'locate', False)])

    # CLI

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = dev_clients.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_cli(self):
        code, out, _ = self.run_main('plan', '--port', str(self.port), '--tool', 'git', '--tool', 'curl')
        self.assertEqual(code, 0)
        self.assertIn(f"export GIT_CONFIG_VALUE_0='{self.proxy}'", out)
        self.assertIn('unset HTTP_PROXY', out)
        code, out, _ = self.run_main('plan', '--port', str(self.port), '--tool', 'npm', '--json')
        self.assertEqual(json.loads(out)['variables']['npm_config_proxy'], self.proxy)
        code, out, _ = self.run_main('restore', '--tool', 'all', '--shell', 'powershell')
        self.assertEqual((code, out.count('Remove-Item')), (0, 1))
        for bad in (['plan', '--tool', 'git'], ['plan', '--port', '1', '--tool', 'git', '--url', 'http://x/'],
                    ['run', '--port', '1', '--tool', 'git'], ['check', '--port', '1', '--tool', 'sh'],
                    ['check', '--port', '1', '--tool', 'curl', '--url', 'http://u:url-secret@x/']):
            code, out, err = self.run_main(*bad)
            self.assertEqual(code, 2, bad)
            self.assertNotIn('url-secret', out + err)
        with patch.object(dev_clients, '_program', lambda name: None):
            code, out, _ = self.run_main('check', '--port', str(self.port), '--tool', 'curl')
        self.assertEqual(code, 1)
        self.assertIn('FAIL curl locate', out)

    def assert_home_unchanged(self):
        after = sorted(str(path.relative_to(self.home)) for path in self.home.rglob('*'))
        # npm may keep logs in its cache; no configuration file may appear.
        created = [name for name in set(after) - set(self.before) if not name.startswith('.npm')]
        self.assertEqual(created, [])
        self.assertFalse((self.home / '.curlrc').exists())


@contextlib.contextmanager
def socket_port():
    import socket
    sock = socket.socket()
    sock.bind(('127.0.0.1', 0))
    port = sock.getsockname()[1]
    sock.close()
    yield port


if __name__ == '__main__':
    unittest.main()

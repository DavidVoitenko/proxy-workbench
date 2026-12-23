"""One disposable local program and a status server that never forwards traffic."""

import contextlib
from http.server import BaseHTTPRequestHandler
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import launch_local
from proxy_workbench.base.local_network import LocalHTTPServer
from tests.support.offline_guard import offline_network


class Fixture(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.calls.append((self.path, self.headers.get('Proxy-Authorization'),
                                  self.headers.get('Authorization')))
        code, body = self.server.status if self.path == '/status' else (204, b'')
        self.send_response(code)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


# The launcher intentionally drops PYTHONPATH. Install the guard in the
# disposable program itself before its single loopback HTTP request.
PROGRAM = """
from offline_guard import guard_sockets
attempts = []
with guard_sockets(attempts.append):
    import http.client
    import json
    import os
    import sys
    from urllib.parse import urlsplit
    from urllib.request import getproxies_environment
    proxy = urlsplit(getproxies_environment()['http'])
    assert proxy.hostname == '127.0.0.1' and not proxy.username and not proxy.password
    conn = http.client.HTTPConnection(proxy.hostname, proxy.port, timeout=3)
    conn.request('GET', '/fixture')
    assert conn.getresponse().status == 204
    conn.close()
    assert not attempts
    print(json.dumps({
        'proxy': [os.environ[name] for name in ('HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy')],
        'exclusions': os.environ['NO_PROXY'],
        'args': sys.argv[1:],
        'leaks': [name for name in os.environ if name.upper().startswith('PROXY_WORKBENCH_')
                  or name.upper() in ('ALL_PROXY', 'PYTHONPATH', 'THIRD_PARTY_KEY')],
    }))
sys.exit(17)
"""


class LocalLaunchTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.addCleanup(attempts.collect_children)
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.script = home / 'local fixture.py'
        self.script.write_text(PROGRAM, encoding='utf-8')
        shutil.copyfile(Path(__file__).parents[1].joinpath('support/offline_guard.py'), home / 'offline_guard.py')
        env = {name: os.environ[name] for name in (*launch_local.KEEP, 'PYTHONPATH',
               'WORKBENCH_TEST_OFFLINE_CASE', 'WORKBENCH_TEST_OFFLINE_LOG') if name in os.environ}
        env.update(PROXY_WORKBENCH_LANG='en', PROXY_WORKBENCH_GATEWAY_PORT='0',
                   PROXY_WORKBENCH_KEY='control-fixture', PROXY_WORKBENCH_API_TOKEN='api-fixture',
                   PROXY_WORKBENCH_ADMIN_KEY='admin-fixture', THIRD_PARTY_KEY='other-fixture',
                   HTTP_PROXY='http://old:private-fixture@127.0.0.1:1', https_proxy='http://127.0.0.1:2',
                   ALL_PROXY='http://127.0.0.1:3', NO_PROXY='localhost,127.0.0.1', no_proxy='localhost,127.0.0.1')
        self.enterContext(patch.dict(os.environ, env, clear=True))
        self.server = LocalHTTPServer(('127.0.0.1', 0), Fixture)
        self.server.calls = []
        self.server.status = 200, b'{"available":1}'
        worker = threading.Thread(target=self.server.serve_forever, args=(.02,), daemon=True)
        worker.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(worker.join, 2)
        self.addCleanup(self.server.shutdown)
        self.port = str(self.server.server_port)
        self.args = ['--port', self.port, '--', sys.executable, str(self.script)]

    def test_module_runs_one_program_with_literal_arguments_and_returns_exit_status(self):
        extra = ['--mode', 'one two', ';', '$HOME', 'a&b', '--']
        proc = subprocess.run([sys.executable, '-m', 'proxy_workbench.launch_local', *self.args, *extra],
                              capture_output=True, text=True, timeout=20)
        self.assertEqual(proc.returncode, 17, proc.stderr)
        self.assertIn('not guaranteed', proc.stderr)
        self.assertNotIn('private-fixture', proc.stderr)
        self.assertEqual(json.loads(proc.stdout), {
            'proxy': [f'http://127.0.0.1:{self.port}'] * 4,
            'exclusions': 'localhost,127.0.0.1', 'args': extra, 'leaks': [],
        })
        self.assertEqual(self.server.calls, [('/status', None, None), ('/fixture', None, None)])

    def test_parent_environment_unchanged_during_preflight_and_child(self):
        before = dict(os.environ)

        def fake_child(command, *, env, shell):
            self.assertFalse(shell)
            self.assertEqual(command[1:], [str(self.script)])
            self.assertEqual(dict(os.environ), before)
            self.assertNotIn('PROXY_WORKBENCH_KEY', env)
            self.assertNotIn('PROXY_WORKBENCH_API_TOKEN', env)
            self.assertFalse(any('private-fixture' in value for value in env.values()))
            return subprocess.CompletedProcess(command, 0)

        with patch.object(subprocess, 'run', side_effect=fake_child), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(launch_local.main(self.args), 0)
        self.assertEqual(dict(os.environ), before)
        self.assertEqual(self.server.calls, [('/status', None, None)])

    def refused(self, argv, code=2):
        output = io.StringIO()
        with patch.object(subprocess, 'run') as run, contextlib.redirect_stderr(output):
            self.assertEqual(launch_local.main(argv), code)
            run.assert_not_called()
        self.assertNotIn('fixture', output.getvalue())
        return output.getvalue()

    def test_password_in_parent_stops_before_status_request(self):
        with patch.dict(os.environ, PROXY_WORKBENCH_GATEWAY_TOKEN='gateway-fixture'):
            self.assertIn('PROXY_WORKBENCH_GATEWAY_TOKEN', self.refused(self.args))
        self.assertEqual(self.server.calls, [])

    def test_unauthenticated_check_rejects_protected_empty_or_invalid_gateway(self):
        for status in [(407, b'private-fixture'), (200, b'{"available":0}'), (200, b'private-fixture')]:
            with self.subTest(status=status):
                self.server.status = status
                message = self.refused(self.args, code=1)
                if status[0] == 407:
                    self.assertNotIn('PROXY_WORKBENCH_GATEWAY_TOKEN', message)
        self.assertEqual(self.server.calls, [('/status', None, None)] * 3)

    def test_requires_an_explicit_local_program_and_numeric_port(self):
        for argv in ([], self.args[:3], self.args[:2] + self.args[3:], self.args[:3] + ['https://fixture.invalid'],
                     self.args[:3] + ['//fixture/share/program']):
            self.refused(argv)
        for port in ['0', '65536', '127.0.0.1:80', 'https://fixture.invalid', '1_000', '-1']:
            self.refused(['--port', port, *self.args[2:]])
        self.assertEqual(self.server.calls, [])

    def test_detectable_credentials_never_reach_program_or_error_output(self):
        for args in (['--password', 'private-fixture'], ['--api-key=private-fixture'],
                     ['http://name:private-fixture@127.0.0.1/'], ['--opt=api-fixture'],
                     ['control-fixture'], ['-U', 'name:private-fixture'], ['Authorization: Bearer private-fixture']):
            self.refused([*self.args, *args])
        self.assertEqual(self.server.calls, [])

    def test_start_failure_omits_process_details(self):
        output = io.StringIO()
        with patch.object(subprocess, 'run', side_effect=OSError('private-fixture')), \
                contextlib.redirect_stderr(output):
            self.assertEqual(launch_local.main(self.args), 126)
        self.assertNotIn('private-fixture', output.getvalue())
        self.assertEqual(self.server.calls, [('/status', None, None)])

"""A pinned 0.3.2 server entry script on a single CLI-owned loopback port."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import socket
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import desk as personal, check as personal_check
from proxy_workbench.integrations.proxybroker import queue as proxybroker, preflight as proxybroker_preflight
from tests.integrations.proxybroker import test_broker_preflight166 as legacy, test_proxybroker171 as filters
from tests.proxies.own import test_broker_serve168 as vault


SCRIPT = """import asyncio, sys, __main__
from proxybroker.api import Broker
assert __name__ == '__main__' and __main__.__file__ == sys.argv[0] == __file__
assert sys.argv[2:] == ['--name', 'PRIVATE value']
loop = asyncio.get_event_loop()
broker = Broker(loop=loop)
port = int(sys.argv[1])
broker.serve('127.0.0.1', port, 10, types=['HTTP'], strict=True, backlog=5, post=False)
print(port, flush=True)
"""


@unittest.skipUnless(file_vault.supported(), 'file vault required')
class ServerScript(unittest.TestCase):
    free_port = staticmethod(vault.Serve.free_port)
    options = legacy.Owner.options

    def setUp(self):
        filters.CheckedFiles.setUp(self)
        self.script = self.data / 'PRIVATE server.py'
        self.script.write_text(SCRIPT)
        self.launch = ['--script', str(self.script), '--script-arg', '{port}',
                       '--script-arg=--name', '--script-arg', 'PRIVATE value']
        self.filters.extend(['--backlog', '5'])

    def review(self, *, status=0):
        report = legacy.invoke(self, *self.options(), '--check-files', *self.launch, '--', *self.filters,
                               status=status, stdin=vault.PASSWORD + '\n')
        if status:
            self.assertNotIn('preflight_sha256', report)
            return legacy.checks(report)
        self.assertEqual(legacy.checks(report)['--script'], 'matched')
        return report['preflight_sha256']

    def serve(self, digest, *extra, error=None, seconds=15):
        confirm = ['--confirm-preflight', digest] if digest else []
        args = ['proxybroker', *self.filters, *self.options(), *self.launch, '--seconds', str(seconds),
                *confirm, *extra]
        argv, path, main = sys.argv, sys.path, sys.modules['__main__']
        with (patch.object(sys, 'stdin', io.StringIO(vault.PASSWORD + '\n')),
              redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err):
            result = __main__.main(args)
        self.assertEqual(result, 2 if error else 0, err.getvalue())
        if error:
            self.assertEqual(json.loads(err.getvalue()), dict(error=error))
        else:
            self.assertFalse(err.getvalue())
        self.assertIs(sys.argv, argv)
        self.assertIs(sys.path, path)
        self.assertIs(sys.modules['__main__'], main)
        self.assertNotIn('proxybroker', sys.modules)
        return out.getvalue()

    def closed(self, port):
        with self.assertRaises(OSError):
            socket.create_connection(('127.0.0.1', int(port)), timeout=1).close()

    def test_module_entry_uses_auto_port_without_address_filters(self):
        self.filters = ['serve', '--types', 'HTTP', '--backlog', '5']
        receipt = self.review()
        cmd = [sys.executable, '-B', '-m', 'proxy_workbench', 'proxybroker', *self.filters,
               *self.options(), *self.launch, '--confirm-preflight', receipt]
        proc = subprocess.run(cmd, input=vault.PASSWORD + '\n', text=True, capture_output=True,
                              cwd=Path(__file__).resolve().parents[3], timeout=30)
        self.assertEqual((proc.returncode, proc.stderr), (0, ''))
        self.assertRegex(proc.stdout, r'^[0-9]+\n$')
        self.closed(proc.stdout)

    def test_legacy_client_and_usage_with_reviewed_lists(self):
        self.script.write_text(SCRIPT + r"""
import socket
with socket.create_connection(('127.0.0.1', port), timeout=5) as client:
    client.sendall(b'GET http://service.invalid/owned HTTP/1.1\r\nHost: service.invalid\r\n\r\n')
    assert client.makefile('rb').read().endswith(b'\r\n\r\nOK')
broker.stop()
""")

        def peer():
            with self.upstream.accept()[0] as upstream, upstream.makefile('rb') as lines:
                upstream.settimeout(4)
                self.assertEqual(lines.readline(), b'GET http://service.invalid/owned HTTP/1.1\r\n')
                while (line := lines.readline()) != b'\r\n':
                    self.assertTrue(line)
                upstream.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nOK')

        with patch.object(sys, 'stdin', io.StringIO(vault.PASSWORD + '\n')):
            report = proxybroker.preflight(self.filters, data=self.data, account=self.select[1], revision=1,
                                           confirm_owner=True, check_files=True, passphrase_stdin=True,
                                           script=self.script, script_args=['{port}', '--name', 'PRIVATE value'])
        receipt = self.review()
        self.assertEqual(receipt, report['preflight_sha256'])
        with (asyncio.Runner() as runner, ThreadPoolExecutor(max_workers=1) as pool,
              patch.object(personal_check, 'resolve_address', return_value='127.0.0.1') as resolve):
            task = pool.submit(peer)
            self.closed(self.serve(receipt))
            task.result(timeout=6)
            resolve.assert_awaited_once()
            self.assertFalse(asyncio.all_tasks(runner.get_loop()))
        with closing(personal.PersonalDesk(self.data, file_only=True)) as desk:
            desk.handle('vault-unlock', dict(password=vault.PASSWORD))
            item, = desk._items()
            self.assertGreater(item['traffic_bytes'], 0)

    def test_arguments_settings_review_kind_and_entry_replacement_bound_before_open(self):
        receipt = self.review()
        only_lists = filters.CheckedFiles.review(self)['preflight_sha256']
        with patch.object(personal.PersonalDesk, '_open_listener', side_effect=AssertionError):
            for extra in (['--script-arg=PRIVATE'], ['--limit', '10']):
                self.assertFalse(self.serve(receipt, *extra, error='preflight_mismatch'))
            self.assertFalse(self.serve(only_lists, error='preflight_mismatch'))
            self.assertFalse(self.serve(None, error='invalid_arguments'))
            self.assertFalse(self.serve(receipt, '--json', error='invalid_arguments'))
            self.assertFalse(self.serve(receipt, '--script', str(self.script), error='invalid_arguments'))
            replacement = self.data / 'replacement.py'
            replacement.write_bytes(self.script.read_bytes())
            replacement.replace(self.script)
            self.assertFalse(self.serve(receipt, error='preflight_mismatch'))
            self.script.write_text('broken =')
            self.assertFalse(self.serve(self.review(), error='invalid_script'))

    def test_no_script_open_without_opt_in_and_no_approval_for_unsafe_path_or_post(self):
        with patch.object(proxybroker_preflight._Filters, '_read', side_effect=AssertionError):
            legacy.invoke(self, *self.options(), *self.launch, '--', *self.filters, status=2)
            legacy.invoke(self, *self.options(), '--check-files', '--script-arg=PRIVATE', '--',
                          *self.filters, status=2)
        self.filters.append('--post')
        self.assertEqual(self.review(status=1)['--post'], 'blocked')
        self.filters.pop()
        self.launch[1] = 'https://PRIVATE.invalid/server.py'
        self.assertEqual(self.review(status=1)['--script'], 'blocked')
        self.launch[1] = str(self.east)
        self.assertEqual(self.review(status=1)['--script'], 'blocked')

    def test_monitor_closes_listener_while_script_is_blocked(self):
        self.script.write_text(SCRIPT + """
from pathlib import Path
import socket, time
Path(__file__).write_text('raise RuntimeError()')
time.sleep(2)
with socket.socket() as test:
    assert test.connect_ex(('127.0.0.1', port)) != 0
print('closed')
""")
        out = self.serve(self.review(), error='filter_changed')
        port, marker = out.splitlines()
        self.assertEqual(marker, 'closed')
        self.closed(port)

    def test_fixed_listener_lifetime_outlasted_by_script(self):
        self.filters.extend(['--port', str(self.port)])
        self.launch = self.launch[:2]
        self.script.write_text(f"""
from proxybroker import Broker
import socket, time
server = Broker()
server.serve(port={self.port}, backlog=5)
server.stop()
time.sleep(2)
with socket.socket() as test:
    assert test.connect_ex(('127.0.0.1', {self.port})) != 0
print('expired')
""")
        self.assertEqual(self.serve(self.review(), seconds=1, error='listener_stopped'), 'expired\n')
        self.closed(self.port)

    def test_script_failure_releases_port_and_legacy_settings_still_apply(self):
        self.script.write_text(SCRIPT + "raise RuntimeError('PRIVATE')\n")
        self.closed(self.serve(self.review(), error='script_failed'))
        self.script.write_text(SCRIPT.replace('backlog=5', 'backlog=6'))
        self.assertFalse(self.serve(self.review(), error='unsupported_mode'))

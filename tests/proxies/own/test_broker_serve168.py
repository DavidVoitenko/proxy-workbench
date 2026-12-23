"""CLI over an encrypted synthetic file. Only loopback sockets may be used."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.base import file_vault
from proxy_workbench.gateway import group_plan
from proxy_workbench.proxies.own import desk as personal, check as personal_check
from proxy_workbench.base.maintenance import exclusive_lock
from tests.support.offline_guard import offline_network
from tests.proxies.own.test_provider_limits import PASSED, TARGET


PASSWORD = 'synthetic account test for one file'


@unittest.skipUnless(file_vault.supported(), 'file vault support required')
class Serve(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.upstream = self.enterContext(socket.socket())
        self.upstream.bind(('127.0.0.1', 0))
        self.upstream.listen()
        self.upstream.settimeout(4)
        self.desk = personal.PersonalDesk(self.data, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)
        self.desk.handle('vault-create', dict(password=PASSWORD, confirm=True))
        address = f'http://test:local-test-secret@private.invalid:{self.upstream.getsockname()[1]}'
        ticket = self.desk.handle('preview', dict(text=address))['ticket']
        item, = self.desk.handle('import', dict(ticket=ticket, storage='file', provider='Local'))['items']
        with patch.object(personal_check, 'check_one', return_value=PASSED):
            self.desk.handle('check', dict(ids=[item['id']], target=TARGET))
            self.desk.worker.join(3)
        self.assertFalse(self.desk.running)
        self.desk.close()
        self.args = ['proxybroker', 'serve', '--data', str(self.data), '--passphrase-stdin']
        self.select = ['--account', item['id'], '--revision', str(item['revision']), '--confirm-owner']
        self.port = self.free_port()

    @staticmethod
    def free_port():
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            return sock.getsockname()[1]

    def command(self, *args, error=None):
        output, errors = StringIO(), StringIO()
        with patch.object(sys, 'stdin', StringIO(PASSWORD+'\n')), redirect_stdout(output), redirect_stderr(errors):
            code = __main__.main(self.args + list(args))
        self.assertEqual(code, 2 if error else 0, errors.getvalue())
        for secret in (PASSWORD, 'local-test-secret', 'test:', str(self.data)):
            self.assertNotIn(secret, output.getvalue()+errors.getvalue())
        if error:
            self.assertEqual(output.getvalue(), '')
            self.assertEqual(json.loads(errors.getvalue()), {'error': error})
        else:
            self.assertEqual(errors.getvalue(), '')
            return json.loads(output.getvalue())

    def test_owner_lock_revision_and_no_public_bind(self):
        with exclusive_lock(self.data / group_plan.LOCK):
            self.command('--list-accounts', error='gui_or_manager_busy')
        self.command(*self.select[:-1], error='confirmation_required')
        self.command(*self.select, '--host', '0.0.0.0', error='invalid_arguments')
        self.command(*self.select, '--port', '22', error='invalid_arguments')
        self.command(*self.select[:3], '2', '--confirm-owner', error='check_selection_changed')
        self.command(*self.select, '--port', str(self.upstream.getsockname()[1]), error='listener_unavailable')
        self.assertFalse((self.data / personal.PRIVATE_DB).exists())

    def test_owner_lost_after_opening_closes_listener_before_announcement(self):
        # The wrapper is present before bind and exits before the first status.
        calls = iter((True, False))
        with patch('proxy_workbench.vpn.wireguard.port_runtime.launcher_alive',
                   return_value=lambda: next(calls, False)) as check:
            with (patch.object(sys, 'stdin', StringIO(PASSWORD+'\n')),
                  redirect_stdout(StringIO()) as output, redirect_stderr(StringIO()) as errors):
                result = __main__.main([*self.args, *self.select, '--port', str(self.port),
                                        '--seconds', '20', '--json'])
            self.assertEqual((result, output.getvalue(), errors.getvalue()), (0, '', ''))
            check.assert_called_once_with()
            with socket.socket() as test:
                self.assertNotEqual(test.connect_ex(('127.0.0.1',self.port)),0)

    def test_subprocess_automatic_port_closes_at_expiry(self):
        done = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', *self.args, *self.select,
                               '--json', '--seconds', '1'], input=PASSWORD+'\n', capture_output=True,
                              text=True, timeout=16, cwd=Path(__file__).resolve().parents[3])
        self.assertEqual((done.returncode, done.stderr), (0, ''))
        row = json.loads(done.stdout)
        self.assertRegex(row['address'], r'^http://127\.0\.0\.1:[1-9][0-9]{0,4}$')
        self.assertEqual(set(row), {'address', 'seconds'})
        with self.assertRaises(OSError):
            socket.create_connection(('127.0.0.1', int(row['address'].split(':')[-1])), timeout=1).close()

    def test_transfer_on_fixed_port_preserves_usage_and_expires(self):
        row, = self.command('--list-accounts')
        self.assertTrue(row['fresh'])
        self.assertEqual(row['id'], self.select[1])
        ready = threading.Event()
        replies = []

        def traffic():
            if not ready.wait(6):
                return
            with socket.create_connection(('127.0.0.1', self.port), timeout=3) as client:
                client.sendall(b'GET http://service.invalid/marker HTTP/1.1\r\nHost: service.invalid\r\n\r\n')
                with self.upstream.accept()[0] as upstream:
                    upstream.settimeout(2)
                    with upstream.makefile('rb') as lines:
                        replies.append(lines.readline())
                        while (line := lines.readline()) and line != b'\r\n':
                            pass
                    upstream.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nOK')
                with client.makefile('rb') as reader:
                    replies.append(reader.read())

        class Output(StringIO):
            def flush(self):
                if 'http://127.0.0.1' in self.getvalue():
                    ready.set()

        thread = threading.Thread(target=traffic, daemon=True)
        thread.start()
        output, errors = Output(), StringIO()
        with (patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'),
              patch.object(sys, 'stdin', StringIO(PASSWORD+'\n')), redirect_stdout(output), redirect_stderr(errors)):
            code = __main__.main([*self.args, *self.select, '--seconds', '2', '--port', str(self.port)])
        thread.join(6)
        self.assertEqual((code, errors.getvalue()), (0, ''))
        self.assertEqual(output.getvalue(), f'http://127.0.0.1:{self.port}\n')
        self.assertFalse(thread.is_alive())
        self.assertEqual(replies[0], b'GET http://service.invalid/marker HTTP/1.1\r\n')
        self.assertTrue(replies[1].endswith(b'\r\n\r\nOK'))
        with self.assertRaises(OSError):
            socket.create_connection(('127.0.0.1', self.port), timeout=1).close()
        desk = personal.PersonalDesk(self.data, file_only=True)
        self.addCleanup(desk.close)
        desk.handle('vault-unlock', dict(password=PASSWORD))
        restored, = desk._items()
        self.assertGreater(restored['traffic_bytes'], 0)

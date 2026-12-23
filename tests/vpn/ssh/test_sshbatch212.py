"""Saved SSH checks against isolated local TLS services and disposable keys."""

import json
import os
import socket
import ssl
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench import __main__
from proxy_workbench.base import paths
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.vpn.ssh import (
    port as ssh_port, port_batch as ssh_port_batch, port_panel as ssh_port_panel, port_saved as ssh_port_saved,
)
from tests.support.offline_guard import offline_network
from tests.network.corporate.test_corporate_ca import issue, pem, private_key
from tests.proxies.providers.test_exit_sample_tls import _leaf_cert


def _command(home, *args):
    # Workers run next to the installed package without inheriting PYTHONPATH.
    # Supply this test's own module directory for an out-of-tree wheel run.
    bootstrap = ("import runpy, sys; sys.path.insert(0, sys.argv.pop(1)); "
                 "runpy.run_module('tests.vpn.ssh.test_sshbatch212', run_name='__main__')")
    return [sys.executable, '-B', '-c', bootstrap, str(Path(__file__).resolve().parents[3]), str(home), *args]


def _worker(home, argv):
    # Keep the actual supervisor, worker pipes and PID-checked Unix channel.
    # Run a fixture TLS server in place of the OpenSSH executable only.
    original = ssh_port._command

    def local(args, plan, folder):
        cmd = original(args, plan, folder)
        name = Path(args.identity).parent.name
        assert 'StrictHostKeyChecking=yes' in cmd
        assert Path(args.server_key).read_bytes() in (folder / 'known_hosts').read_bytes()
        assert cmd[-2] == f'{folder / "channel"}:{plan["address"]}:{plan["service"]}'
        (home / f'{name}.dir').write_text(str(folder))
        return [sys.executable, '-B', '-c', r"""
import socket, ssl, sys
from pathlib import Path
home, name, channel = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
tls.load_cert_chain(home / (name + '.pem'), home / (name + '.key'))
with socket.socket(socket.AF_UNIX) as listener:
    listener.bind(channel)
    listener.listen()
    with tls.wrap_socket(listener.accept()[0], server_side=True) as peer:
        request = peer.makefile('rb')
        assert request.readline() == b'GET / HTTP/1.1\r\n'
        assert request.readline() == ('Host: ' + name + '.example.test\r\n').encode()
        while request.readline() not in (b'', b'\r\n'):
            pass
        (home / (name + '.get')).write_bytes(b'/')
        status = b'403 Forbidden' if name == 'archive' else b'200 OK'
        peer.sendall(b'HTTP/1.1 ' + status + b'\r\nContent-Length: 7\r\n\r\nprivate')
    listener.accept()  # The worker must stop the supervisor after the verdict.
""", str(home), name, str(folder / 'channel')]

    with (
        offline_network(),
        patch('pwd.getpwuid', return_value=SimpleNamespace(pw_dir=str(home))),
        patch.object(os, 'access', return_value=True),
        patch.object(proxytool, 'TLS', ssl.create_default_context(cafile=home / 'ca.pem')),
        patch.object(paths, 'worker_command', lambda *args: _command(home, *args)),
        patch.object(ssh_port, '_command', local),
    ):
        return __main__.main(argv)


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.getuid() != 0, 'ordinary POSIX login')
class Batch(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(
            dir='/private/tmp' if sys.platform == 'darwin' else '/tmp'))).resolve()
        self.enterContext(patch('pwd.getpwuid', return_value=SimpleNamespace(pw_dir=str(self.home))))
        self.enterContext(patch.object(os, 'access', return_value=True))
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_DATA=str(self.home)))
        self.command = self.enterContext(patch.object(paths, 'worker_command',
                side_effect=lambda *args: _command(self.home, *args)))
        self.root = self.home / '.proxy-workbench-ssh'
        self.root.mkdir(mode=0o700)
        self.bookmarks = ssh_port_saved.Bookmarks(self.home)
        self.names = ['files', 'archive', 'web']
        for index, name in enumerate(self.names):
            folder = self.root / name
            folder.mkdir(mode=0o700)
            spec = {'server': '93.184.216.34', 'ssh_port': 22, 'user': 'test', 'seconds': 30,
                        'allow': f'{name}.example.test=93.184.216.{35 + index}:443'}
            (folder / 'profile.json').write_text(json.dumps(spec))
            (folder / 'identity').write_bytes(Ed25519PrivateKey.generate().private_bytes(
                serialization.Encoding.PEM, serialization.PrivateFormat.OpenSSH, serialization.NoEncryption()))
            (folder / 'host.pub').write_bytes(Ed25519PrivateKey.generate().public_key().public_bytes(
                serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH))
            for path in folder.iterdir():
                path.chmod(0o600)
            self.bookmarks.save(name, ssh_port_saved.binding(*ssh_port_panel._read(name)))

    def call(self, args, expected=0):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = __main__.main(['ssh-port', 'check-saved', *args])
        output = out.getvalue() + err.getvalue()
        self.assertEqual(code, expected, output)
        for word in ('PRIVATE KEY', str(self.home), 'password', 'sp1.', 'ssh-ed25519', 'private'):
            self.assertNotIn(word, output)
        row = json.loads(output)
        if row.get('state') != 'preview':
            for word in ('sb1.', 'example.test', '93.184.', '127.0.0.1'):
                self.assertNotIn(word, output)
        return row

    def test_cli_batch_pinned_services_verified_tls_and_closed_ports(self):
        root = issue('Temporary SSH test CA')
        (self.home / 'ca.pem').write_bytes(pem(root))
        for name in self.names:
            leaf = _leaf_cert(root, f'{name}.example.test')
            (self.home / f'{name}.pem').write_bytes(pem(leaf))
            (self.home / f'{name}.key').write_bytes(private_key(leaf))
        saved = self.bookmarks.path.read_bytes()
        preview = self.call(self.names)
        self.command.assert_not_called()
        self.assertEqual([r['profile'] for r in preview['profiles']], self.names)
        self.assertEqual(len({r['fingerprint'] for r in preview['profiles']}), 3)
        for row in preview['profiles']:
            self.assertTrue(row['allow'].startswith(row['profile'] + '.example.test='))
        launch = ssh_port_panel._Child.launch
        ports = []

        def observe(child, *args, **kwargs):
            port = launch(child, *args, **kwargs)
            ports.append(port)
            return port

        with patch.object(ssh_port_panel._Child, 'launch', observe):
            row = self.call([*self.names, '--confirm-owner', '--confirm', preview['confirm']], 1)
        self.assertFalse(row['ok'])
        self.assertEqual([(r['profile'], r.get('status', r['result'])) for r in row['results']],
                         [('files', 200), ('archive', 403), ('web', 200)])
        self.assertEqual([r['result'] == 'passed' for r in row['results']], [True, False, True])
        self.assertEqual(len(ports), 3)
        for port in ports:
            with self.assertRaises(ConnectionRefusedError):
                socket.create_connection(('127.0.0.1', port), timeout=1).close()
        for name in self.names:
            self.assertEqual((self.home / f'{name}.get').read_bytes(), b'/')
            self.assertFalse(Path((self.home / f'{name}.dir').read_text()).exists())
        self.assertEqual(self.bookmarks.path.read_bytes(), saved)

    def test_refuse_before_launch_on_mismatch_or_expiry(self):
        for invalid in (['files'], ['files', 'files'], ['../files', 'archive'], [*self.names, '--deadline', '0'],
                        [*self.names, '--server', '127.0.0.1'], [f'file{i}' for i in range(9)]):
            self.assertEqual(self.call(invalid, 2)['code'], 'invalid_arguments')
        ticket = self.call(self.names)['confirm']
        approve = ['--confirm-owner', '--confirm', ticket]
        self.assertEqual(self.call([*self.names, '--confirm', ticket], 2)['code'], 'owner_confirmation_required')
        for changed in (self.names[:2], self.names[::-1], [*self.names, '--deadline', '61']):
            self.assertEqual(self.call([*changed, *approve], 2)['code'], 'review_changed')
        with patch.object(time, 'time', return_value=time.time() + 61):
            self.assertEqual(self.call([*self.names, *approve], 2)['code'], 'review_expired')
        self.bookmarks.forget('web')
        (self.root / 'archive' / 'host.pub').write_bytes((self.root / 'files' / 'host.pub').read_bytes())
        row = self.call([*self.names, *approve], 2)
        self.assertEqual([r['result'] for r in row['results']], ['not_started', 'review_changed', 'profile_not_saved'])
        self.command.assert_not_called()

    def test_unconfirmed_cleanup_overrides_a_pass(self):
        ticket = self.call(self.names)['confirm']

        class Worker:
            def launch(self, review, password, guard, *, monitor):
                self.name = review.selection[0]
                self.events = iter([None])

            def check(self):
                self.https = {'result': 'passed', 'status': 200, 'ms': 1, 'bytes': 1, 'checked_at': 1}

            def close(self):
                return self.name != 'files'

        with patch.object(ssh_port_panel, '_Child', Worker):
            row = self.call([*self.names, '--confirm-owner', '--confirm', ticket], 1)
        self.assertFalse(row['ok'])
        self.assertEqual(row['results'][0]['cause'], 'passed')
        self.assertEqual([r['result'] for r in row['results']], ['cleanup_unconfirmed', 'passed', 'passed'])
        self.command.assert_not_called()

    def test_shared_deadline_stops_both_active_and_queued_profiles(self):
        options = [*self.names, '--deadline', '5']
        ticket = self.call(options)['confirm']
        barrier, closed = threading.Barrier(2, timeout=5), []
        clock = SimpleNamespace(monotonic=lambda: 0, time=time.time)

        class Worker:
            def launch(self, review, password, guard, *, monitor):
                barrier.wait()
                clock.monotonic = lambda: 6
                guard()

            def close(self):
                closed.append(self)
                return True

        with patch.object(ssh_port_batch, 'time', clock), patch.object(ssh_port_panel, '_Child', Worker):
            row = self.call([*options, '--confirm-owner', '--confirm', ticket], 1)
        self.assertEqual(len(closed), 2)
        self.assertEqual([r['result'] for r in row['results']], ['deadline'] * 3)
        self.command.assert_not_called()


if __name__ == '__main__':
    raise SystemExit(_worker(Path(sys.argv[1]), sys.argv[2:]))

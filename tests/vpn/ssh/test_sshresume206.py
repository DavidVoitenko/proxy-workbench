"""Owner Desktop recovery with an interrupted local channel and no SSH keys."""

import base64
import os
import socket
import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from proxy_workbench.base import paths
from proxy_workbench.vpn.ssh import port as ssh_port
from tests.desktop import test_ssh_panel183 as posix
from tests.support.offline_guard import offline_network


def _command(home, *args):
    bootstrap = ("import runpy, sys; sys.path.insert(0, sys.argv.pop(1)); "
                 "runpy.run_module('tests.vpn.ssh.test_sshresume206', run_name='__main__')")
    return [sys.executable, '-B', '-c', bootstrap, str(Path(__file__).resolve().parents[3]), str(home), *args]


def _worker(home, argv):
    from proxy_workbench import __main__

    # Run the real Desktop worker and CLI supervisor. Replace only the
    # OpenSSH command with a process bound to the private Unix socket.
    def local_channel(args, plan, folder):
        (home / 'directory').write_text(str(folder))
        return [sys.executable, '-c', """
import socket, sys
with socket.socket(socket.AF_UNIX) as channel:
    channel.bind(sys.argv[1])
    channel.listen()
    with channel.accept()[0] as peer:
        peer.recv(1)
sys.exit(255)
""", str(folder / 'channel')]

    with (
        offline_network(),
        patch('pwd.getpwuid', return_value=SimpleNamespace(pw_dir=str(home))),
        patch.object(os, 'access', return_value=True),
        patch.object(paths, 'worker_command', lambda *args: _command(home, *args)),
        patch.object(ssh_port, '_command', local_channel),
    ):
        return __main__.main(argv)


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.getuid() != 0, 'ordinary POSIX login')
class Reconnect(unittest.TestCase):
    setUp = posix.Desktop.setUp
    request = posix.Desktop.request
    review = posix.Desktop.review

    def test_disconnect_refusal_then_explicit_reapproval_and_https(self):
        self.preview = {'action': 'save-preview', 'profile': 'files'}
        saved = {'action': 'saved'}
        normal = self.command.side_effect
        self.command.side_effect = lambda *args: _command(self.home, *args)
        approval = self.review()
        first = self.request(approval)
        self.assertEqual(first.get('state'), 'listening', first)
        child = self.panel.child
        endpoint = ('127.0.0.1', first['port'])
        with socket.create_connection(endpoint, timeout=5) as pending:
            pending.sendall(b'\x05\x01\x02')
            with pending.makefile('rb') as handshake:
                self.assertEqual(handshake.read(2), b'\x05\x02')
            with socket.create_connection(endpoint, timeout=5) as client:
                password = first['password'].encode()
                host = b'files.example.test'
                client.sendall(b'\x05\x01\x02\x01\x09workbench' + bytes([len(password)]) + password
                               + b'\x05\x01\x00\x03' + bytes([len(host)]) + host + (443).to_bytes(2, 'big'))
                with client.makefile('rb') as reply:
                    self.assertEqual(reply.read(4), b'\x05\x02\x01\x00')
                    self.assertEqual(reply.read(10)[1], 0)
                    client.sendall(b'!')
            child.process.wait(8)
            self.assertEqual(pending.recv(1), b'')
        self.assertFalse(Path((self.home / 'directory').read_text()).exists())
        with self.assertRaises(ConnectionRefusedError):
            socket.create_connection(endpoint, timeout=2).close()
        # The very first normal My proxies poll must retain the saved row.
        closed = self.request(saved)
        self.assertEqual(closed.get('state'), 'closed', closed)
        self.assertEqual(closed['saved'], [{'profile': 'files', 'changed': False, 'https': None}])
        self.assertIsNone(self.panel.child)
        self.assertFalse(child.monitor.is_alive())
        self.assertTrue(child.owner.closed)
        self.assertFalse(self.request(approval)['ok'])
        self.command.assert_called_once()

        self.command.side_effect = lambda *args: [sys.executable, '-c', 'import sys; sys.stdin.read(); sys.exit(2)']
        rejected = self.review()
        self.assertEqual(self.request(rejected)['code'], 'ssh_unavailable')
        self.assertIsNone(self.panel.child)
        self.assertEqual(self.request(saved), closed)
        self.assertFalse(self.request(rejected)['ok'])
        self.command.side_effect = normal
        stale = self.review()
        self.key.write_bytes(b'ssh-ed25519 ' + base64.b64encode(ssh_port._PREFIX + bytes(range(32))))
        self.assertEqual(self.request(stale)['code'], 'review_changed')
        self.assertTrue(self.request(saved)['saved'][0]['changed'])
        self.assertFalse(self.request(dict(self.review(), confirm=False))['ok'])
        retry = self.review()
        self.assertEqual(self.command.call_count, 2)
        row = self.request(retry)
        self.assertEqual(row.get('state'), 'listening', row)
        self.assertNotEqual(row['password'], first['password'])
        self.assertNotEqual(row['session'], first['session'])
        self.assertFalse(self.request({'action': 'check', 'session': first['session']})['ok'])
        self.assertNotIn('https', self.request(saved))
        child = self.panel.child
        recorded = threading.Event()
        save = child.record

        def record(result):
            save(result)
            recorded.set()

        child.record = record
        check = self.request({'action': 'check', 'session': row['session']})
        self.assertEqual(check['https'], {'result': 'checking'})
        self.assertTrue(recorded.wait(8))
        result = self.request(saved)['saved'][0]['https']
        self.assertEqual((result['result'], result['status']), ('passed', 200))
        self.assertEqual(self.request({'action': 'stop', 'session': row['session']})['state'], 'closed')
        self.assertEqual(self.command.call_count, 3)

    def test_worker_crash_still_requires_cleanup_warning(self):
        self.preview = {'action': 'save-preview', 'profile': 'files'}
        self.assertTrue(self.request(self.review())['ok'])
        child = self.panel.child
        child.process.kill()
        child.process.wait(5)
        self.assertEqual(self.request({'action': 'saved'}), {'ok': False, 'code': 'cleanup_unconfirmed'})
        self.assertIsNone(self.panel.child)
        self.command.assert_called_once()


if __name__ == '__main__':
    raise SystemExit(_worker(Path(sys.argv[1]), sys.argv[2:]))

"""Verify guest controller checks against synthetic proc files and pipe data only."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from tests.support.offline_guard import offline_network
from tests.project.test_vm_console import SHELL_FIXTURE_TIMEOUT


GUEST = Path(__file__).resolve().parents[2] / 'packaging' / 'vm_lab' / 'guest-init'
HEADER = '  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt uid timeout inode\n'
LISTENER = '0100007F:DF09'
PEER = '0100007F:DD01'


def row(local=LISTENER, remote='00000000:0000', state='0A', inode='45621'):
    return f'  0: {local} {remote} {state} 00000000:00000000 00:00000000 00000000 0 0 {inode} 1\n'


@unittest.skipUnless(os.name == 'posix', 'guest checks require a POSIX shell and symbolic links')
class GuestControllerTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.fd = self.root / 'proc/123/fd'
        self.fd.mkdir(parents=True)
        self.net = self.root / 'proc/net'
        self.net.mkdir()
        (self.fd.parent / 'exe').symlink_to('/PRIVATE/core')
        (self.fd / '7').symlink_to('socket:[45621]')
        (self.fd / '8').symlink_to('socket:[45622]')
        self.table()
        source = GUEST.read_text(encoding='ascii')
        # Run only the socket checks and API functions. Replace both guest
        # proc paths and the command that would start a network client.
        self.functions = source[source.index('socket_table() {'):source.index('sample() {')]
        self.functions += source[source.index('api() {'):source.index('# Read a single CONNECT')]
        self.functions = self.functions.replace('/proc/', './proc/')
        self.functions = self.functions.replace('timeout 4 nc -n 127.0.0.1 "$port"', 'mock_client')
        self.assertNotIn(' nc ', self.functions)
        self.assertNotIn(' /proc/', self.functions)
        self.assertNotIn('./core ', self.functions)
        self.functions += """
pid=123
HOME=/PRIVATE
auth=11111111111111111111111111111111
wrong=01111111111111111111111111111111
pinned_listener='0100007F:DF09 45621'
endpoint=0100007F:DF09
port=57097
fail() { echo "fail $1"; exit 1; }
note() { echo "$1 $2"; }
sleep() { :; }
mock_client() {
    cat >request
    if grep -q '^Authorization: Bearer 11111111111111111111111111111111' request; then
        result=${good_status:-200}
        echo good >>history
    elif grep -q '^Authorization: Bearer 01111111111111111111111111111111' request; then
        result=${wrong_status:-401}
        echo wrong >>history
    else
        result=${absent_status:-401}
        echo absent >>history
    fi
    printf 'HTTP/1.1 %s status\\r\\n\\r\\n{"version":"v1.19.35"}' "$result"
}
"""

    def table(self, v4=None, v6=''):
        if v4 is None:
            v4 = row() + row(LISTENER, PEER, '01', '45622') + row(PEER, LISTENER, '01', '45623')
        (self.net / 'tcp').write_text(HEADER + v4)
        (self.net / 'tcp6').write_text(HEADER.replace('rem_address', 'remote_address') + v6)

    def invoke(self, command, status=0):
        proc = subprocess.run(['/bin/sh', '-c', self.functions + command], cwd=self.root, timeout=SHELL_FIXTURE_TIMEOUT,
                              capture_output=True, stdin=subprocess.DEVNULL,
                              env={'PATH': '/usr/bin:/bin', 'LC_ALL': 'C'})
        self.assertEqual(proc.stderr, b'')
        self.assertEqual(proc.returncode, status)
        for marker in (b'PRIVATE', b'0100007F', b'57097', b'45621', b'45622', b'11111111'):
            self.assertNotIn(marker, proc.stdout)
        return proc.stdout

    def test_owner_binding_and_auth_challenges(self):
        os.mkfifo(self.root / 'api_input')
        self.assertEqual(self.invoke('controller_check start'), b'controller_start verified\n')
        self.assertEqual((self.root / 'history').read_text().splitlines(), ['absent', 'wrong', 'good'])

    def test_auth_failures_and_injected_status_cannot_verify_a_checkpoint(self):
        os.mkfifo(self.root / 'api_input')
        for assignment, expected in (('absent_status=200', b'auth'), ('wrong_status=200', b'bad_token'),
                                     ('good_status=401', b'good_token'),
                                     ('good_status="403 denied\nHTTP/1.1 200"', b'good_token')):
            self.assertEqual(self.invoke(assignment + '; controller_check reload', 1), b'fail ' + expected + b'\n')

    def test_wrong_owner_or_reused_inode_blocks_http(self):
        (self.fd / '7').unlink()
        (self.fd / '7').symlink_to('socket:[456210]')
        self.assertEqual(self.invoke('api GET /version 200', 1), b'fail controller_changed\n')
        self.assertFalse((self.root / 'request').exists())
        (self.fd / '7').unlink()
        (self.fd / '7').symlink_to('socket:[45621]')
        (self.fd.parent / 'exe').unlink()
        (self.fd.parent / 'exe').symlink_to('/PRIVATE/foreign')
        self.invoke('controller_owned', 1)

    def test_unowned_accepted_socket_receives_no_http_bytes(self):
        (self.fd / '8').unlink()
        os.mkfifo(self.root / 'api_input')
        self.invoke('api GET /version 200; rc=$?; wait "$client"; exit "$rc"', 1)
        self.assertEqual((self.root / 'request').read_bytes(), b'')

    def test_ambiguous_or_nonlocal_peer_cannot_authorize_a_request(self):
        accepted = row(LISTENER, PEER, '01', '45622')
        for peer in (accepted + accepted, row(LISTENER, '010000C0:DD01', '01', '45622'),
                     row(LISTENER, PEER, '01', '0')):
            self.table(row() + peer)
            self.invoke('socket_table peer "$endpoint" >/dev/null', 1)

    def test_listener_swap_wildcard_duplicate_ipv6_or_missing_table(self):
        for v4, v6 in (
            (row(inode='45622'), ''), (row(local='0100007F:DF0A'), ''),
            (row(local='00000000:DF09'), ''), (row(local='0200007F:DF09'), ''),
            (row() + row(local='0100007F:DF0A'), ''), (row() + row(), ''),
            (row(), row(local='0' * 32 + ':DF09', remote='0' * 32 + ':0000')),
            (row(inode='0'), ''), (row(inode='PRIVATE'), ''), ('', ''), ('unparseable\n', ''),
        ):
            self.table(v4, v6)
            self.invoke('controller_owned', 1)
        self.table()
        (self.net / 'tcp6').unlink()
        self.invoke('controller_owned', 1)

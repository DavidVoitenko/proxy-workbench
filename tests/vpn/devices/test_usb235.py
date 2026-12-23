"""Exercise the CLI against a fake platform-tools executable, never a real ADB server."""
from contextlib import redirect_stderr
import io
import os
from pathlib import Path
import shlex
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.vpn.devices import android_usb, android_usb_forward, mobile_install
from proxy_workbench.vpn.exits import VpnError
from tests.vpn.devices import test_usb231


_FAKE = r"""
import os, sys
from pathlib import Path
home = Path(sys.argv[1]).parent
args = sys.argv[2:]
assert not sys.stdin.buffer.read()
assert not {'ADB_SERVER_SOCKET', 'ANDROID_SERIAL', 'ADB_VENDOR_KEYS', 'SECRET'}.intersection(os.environ)
assert Path.cwd() == Path(os.environ['HOME'])
with (home / 'calls').open('a') as log:
    print(*args, file=log)
print('PRIVATE stderr', file=sys.stderr)
mode = (home / 'mode').read_text()
port = (home / 'port').read_text()
active = home / 'active'
used = home / 'used'
if args == ['version']:
    print('Android Debug Bridge version 1.0.41')
    sys.exit()
assert args[:4] == ['-H', '127.0.0.1', '-P', '5037']
cmd = ' '.join(args[4:])
if cmd == 'devices -l':
    print('List of devices attached')
    print('OTHER device usb:1-1 transport_id:3')
    state = 'unauthorized' if mode == 'locked' else 'device'
    if mode == 'missing' and used.exists():
        sys.exit()
    tid = 9 if mode == 'replug' and active.exists() else 8
    print(f'PRIVATE {state} usb:1-2 transport_id:{tid}')
    if mode == 'duplicate':
        print('PRIVATE device usb:1-3 transport_id:7')
elif cmd == '-t 8 get-devpath':
    print('unknown' if mode == 'wireless' else 'usb:1-2')
elif cmd == '-t 8 get-serialno':
    print('OTHER' if mode == 'changed' else 'PRIVATE')
elif cmd == 'forward --list':
    print('OTHER tcp:9001 tcp:9002')
    print('PRIVATE tcp:9003 tcp:42000')
    if mode == 'collision':
        print(f'OTHER tcp:{port} tcp:9004')
    elif active.exists():
        if mode == 'replace' and used.exists():
            print(f'OTHER tcp:{port} tcp:42000')
        elif mode == 'redirect':
            print(f'PRIVATE tcp:{port} tcp:42001')
        else:
            print(f'PRIVATE tcp:{port} tcp:42000')
elif cmd == '-t 8 forward --no-rebind tcp:0 tcp:42000':
    active.touch()
    print('PRIVATE failure' if mode == 'garbage' else port)
elif cmd == '-t 8 forward --remove tcp:' + port:
    if mode != 'stuck':
        active.unlink()
else:
    sys.exit(2)
"""


@unittest.skipUnless(os.name == 'posix', 'fake ADB uses a POSIX executable')
class TemporaryUSB(unittest.TestCase):
    def setUp(self):
        self.session = test_usb231.USBSession()
        self.addCleanup(self.session.doCleanups)
        self.session.setUp()
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='PRIVATE '))).resolve()
        adb = self.home / 'adb'
        adb.write_text('#!/bin/sh\nexec ' + shlex.quote(sys.executable) +
                       ' -I -S -c ' + shlex.quote(_FAKE) + ' "$0" "$@"\n')
        adb.chmod(0o700)
        self.calls = self.home / 'calls'
        self.active = self.home / 'active'
        self.port = self.session.args[3]
        (self.home / 'port').write_text(self.port)
        self.mode('')
        self.session.args[2:4] = ['--adb', str(adb), '--serial', 'PRIVATE', '--phone-port', '42000',
                                  '--confirm-forward']
        self.args = self.session.args + ['--confirm-owned-service']
        self.enterContext(patch.dict(os.environ, ADB_SERVER_SOCKET='unsafe', ANDROID_SERIAL='OTHER',
                                     ADB_VENDOR_KEYS='PRIVATE', SECRET=self.session.key))
        # Keep the mock server protocol check local to this test process.
        self.enterContext(patch.object(android_usb_forward, 'temporary', android_usb_forward._owned))
        self.ready = self.enterContext(patch.object(mobile_install, '_server_ready', autospec=True))

    def mode(self, name):
        (self.home / 'mode').write_text(name)

    def test_verified_session_and_one_approved_head(self):
        reply = self.session.exchange(204)
        self.assertEqual(reply['temporary_forward'], 'removed')
        self.assertFalse(reply['applied'])
        self.assertFalse(self.active.exists())
        calls = self.calls.read_text()
        self.assertEqual(calls.count('--no-rebind'), 1)
        self.assertEqual(calls.count('--remove'), 1)
        self.assertIn('-t 8 forward --remove tcp:' + self.port + '\n', calls)
        for private in (self.session.key, 'owned.example.com', '8.8.8.8'):
            self.assertNotIn(private, calls)
        self.assertEqual(self.ready.call_count, len(calls.splitlines()) - 1)
        self.ready.assert_called_with(41)

    def test_failed_pairing_still_removes_only_the_temporary_port(self):
        self.assertEqual(self.session.exchange(None)['reason'], 'usb_pairing_failed')
        self.assertFalse(self.active.exists())
        self.assertEqual(self.calls.read_text().count('--remove'), 1)

    def test_refuse_before_any_tool_or_listener(self):
        for arg, bad, reason in (
            ('--confirm-forward', None, 'confirmation_required'),
            ('--confirm-owned-service', None, 'confirmation_required'),
            ('--serial', 'emulator-123', 'invalid_usb_serial'),
            ('--serial', '192.168.1.3:5555', 'invalid_usb_serial'),
            ('--address', '127.0.0.1', 'invalid_mobile_service'),
            ('--address', '147.75.207.207', 'invalid_mobile_service'),
            ('--phone-port', '65536', 'invalid_mobile_service'),
            ('--adb', 'adb', 'invalid_tool_location'),
        ):
            args = list(self.args)
            i = args.index(arg)
            if bad is None:
                del args[i]
            else:
                args[i + 1] = bad
            self.assertEqual(self.session.run_cli(args, 3)['reason'], reason)
        self.session.key = 'short'
        self.assertEqual(self.session.run_cli(self.args, 3)['reason'], 'usb_password_required')
        for extra in (['--serial', 'OTHER'], ['--port', '9001'], ['--host', 'other.example.com']):
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
                __main__.main(self.args + extra)
            self.assertEqual(caught.exception.code, 2)
        self.assertFalse(self.calls.exists())

    def test_existing_local_server_required(self):
        self.ready.side_effect = VpnError('adb_server_required')
        self.assertEqual(self.session.run_cli(self.args, 3)['reason'], 'adb_server_required')
        self.assertEqual(self.calls.read_text().splitlines(), ['version'])

    def test_interrupted_check_cleans_up(self):
        async def interrupt(*args):
            raise KeyboardInterrupt
        with patch.object(android_usb, '_exchange', interrupt), self.assertRaises(KeyboardInterrupt):
            self.session.run_cli(self.args, 3)
        self.assertFalse(self.active.exists())
        self.assertEqual(self.calls.read_text().count('--remove'), 1)

    def test_unverified_phone_never_creates_or_removes_any_forward(self):
        for mode, reason in (('locked', 'device_not_authorized_or_offline'), ('changed', 'device_changed'),
                             ('duplicate', 'device_missing_or_ambiguous'), ('wireless', 'physical_usb_required')):
            self.mode(mode)
            self.assertEqual(self.session.run_cli(self.args, 3)['reason'], reason)
        self.assertNotIn('forward', self.calls.read_text())

    def test_no_guessing_or_connecting_when_ownership_uncertain(self):
        with patch.object(android_usb.asyncio, 'open_connection', side_effect=AssertionError):
            for mode, reason in (('garbage', 'usb_forward_unconfirmed'), ('collision', 'usb_forward_unconfirmed'),
                                 ('redirect', 'usb_forward_changed'), ('replug', 'device_changed')):
                self.active.unlink(missing_ok=True)
                self.mode(mode)
                self.assertEqual(self.session.run_cli(self.args, 3)['reason'], reason)
        self.assertNotIn('--remove', self.calls.read_text())
        self.assertNotIn('-t 9', self.calls.read_text())

    def test_disconnect_or_replacement_after_use_never_removes_foreign_forward(self):
        async def used(*args):
            (self.home / 'used').touch()
            return dict(outcome='passed', status=204)
        with patch.object(android_usb, '_exchange', used):
            for mode in ('missing', 'replace', 'stuck'):
                (self.home / 'used').unlink(missing_ok=True)
                self.active.unlink(missing_ok=True)
                self.mode(mode)
                result = self.session.run_cli(self.args, 3)
                self.assertEqual(result['reason'], 'usb_forward_cleanup_unconfirmed')
                self.assertTrue(self.active.exists())
                self.assertEqual(self.calls.read_text().count('--remove'), int(mode == 'stuck'))

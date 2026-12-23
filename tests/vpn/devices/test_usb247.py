"""Private ADB forward ownership across CLI exit. No connection to a host ADB server."""
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.devices import android_usb_forward as usb
from proxy_workbench.vpn.exits import VpnError
from tests.vpn.devices.test_usb235 import _FAKE


# The worker runs in a separate interpreter. Substitute only the read-only
# server protocol query so even a developer's existing daemon is never used.
_WORKER = """
import sys
from proxy_workbench.vpn.devices import android_usb_forward as usb
usb.mobile_install._server_ready = lambda protocol: None
raise SystemExit(usb.worker(sys.argv[1:]))
"""


@unittest.skipUnless(os.name == 'posix', 'fake ADB uses a POSIX executable')
class USBOwner(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        adb = self.home / 'adb'
        adb.write_text('#!/bin/sh\nexec ' + shlex.quote(sys.executable) +
                       ' -I -S -c ' + shlex.quote(_FAKE) + ' "$0" "$@"\n')
        adb.chmod(0o700)
        (self.home / 'port').write_text('34567')
        self.active = self.home / 'active'
        self.calls = self.home / 'calls'
        self.mode = self.home / 'mode'
        self.mode.write_text('')
        self.args = SimpleNamespace(adb=adb, serial='PRIVATE', phone_port=42000,
                                    confirm_forward=True, host='secret.example', address='8.8.8.8')
        original = subprocess.Popen

        def spawn(command, **options):
            self.assertEqual(command[2:4], ['-m', 'proxy_workbench.android_usb_forward'])
            self.assertEqual(command[4:], ['--confirm-forward', str(adb), 'PRIVATE', '42000'])
            self.assertTrue(options['start_new_session'])
            self.child = original(command[:2] + ['-c', _WORKER] + command[4:], **options)
            return self.child

        self.enterContext(patch.object(subprocess, 'Popen', spawn))

    def test_owner_releases_on_eof_without_parent_cleanup(self):
        with usb.temporary(self.args) as port:
            self.assertEqual(port, 34567)
            self.assertTrue(self.active.exists())
            # Closing the writer is the kernel's action on sudden parent death.
            self.child.stdin.close()
            self.assertEqual(self.child.wait(timeout=10), 0)
            self.assertFalse(self.active.exists())
        self.assertEqual(self.calls.read_text().count('--remove'), 1)

    def test_owner_leaves_replacement_and_reports_cleanup_failure(self):
        self.mode.write_text('replace')
        with self.assertRaises(VpnError) as error:
            with usb.temporary(self.args):
                (self.home / 'used').touch()
        self.assertEqual(error.exception.code, 'usb_forward_cleanup_unconfirmed')
        self.assertTrue(self.active.exists())
        self.assertNotIn('--remove', self.calls.read_text())

    def test_device_refusal_propagates_before_use(self):
        self.mode.write_text('wireless')
        with self.assertRaises(VpnError) as error:
            with usb.temporary(self.args):
                self.fail('unexpected forward')
        self.assertEqual(error.exception.code, 'physical_usb_required')
        self.assertNotIn('forward', self.calls.read_text())

    def test_no_consent_or_invalid_port_never_runs_adb(self):
        self.args.confirm_forward = False
        with self.assertRaises(VpnError) as error:
            with usb.temporary(self.args):
                self.fail('unexpected forward')
        self.assertEqual(error.exception.code, 'confirmation_required')
        self.assertFalse(hasattr(self, 'child'))
        self.assertEqual(usb.worker(['--confirm-forward', str(self.args.adb), 'PRIVATE', '65536']), 2)
        self.assertFalse(self.calls.exists())

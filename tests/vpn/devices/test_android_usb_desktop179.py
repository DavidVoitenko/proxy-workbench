"""One local Desktop approval, real guard subprocess, simulated USB and loopback TLS."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.devices import android_usb_approval as approvals, android_usb_forward as forward
from proxy_workbench.desktop import control as desktop_control
from tests.vpn.devices import test_android_usb_desktop169 as manual, test_usb231, test_usb235, test_usb247
from tests.support import web_support


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.getuid() != 0, 'unprivileged local profile')
class TemporaryDesktopUSB(unittest.TestCase):
    def setUp(self):
        self.phone = test_usb231.USBSession()
        self.addCleanup(self.phone.doCleanups)
        self.phone.setUp()
        self.cli_run = self.phone.run_cli
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data = self.home / 'data'
        self.data.mkdir(mode=0o700)
        self.enterContext(patch.dict(os.environ, HOME=str(self.home), PROXY_WORKBENCH_DATA=str(self.data)))
        os.environ.pop('PROXY_WORKBENCH_VPN_PREVIEW', None)
        self.service = dict(host='owned.example.com', address='8.8.8.8')
        self.adb = self.home / 'adb'
        # The pinned copy must run from its own private location. Keep the
        # simulated server state in the original fixture, never in the copy.
        fake = test_usb235._FAKE.replace('home = Path(sys.argv[1]).parent',
                                        f'home = Path({str(self.home)!r})\nassert Path(sys.argv[1]).parent != home')
        self.adb.write_text('#!/bin/sh\nexec ' + shlex.quote(sys.executable) +
                            ' -I -S -c ' + shlex.quote(fake) + ' "$0" "$@"\n')
        self.adb.chmod(0o700)
        self.pin = hashlib.sha256(self.adb.read_bytes()).hexdigest()
        self.mode = self.home / 'mode'
        self.mode.write_text('')
        self.calls = self.home / 'calls'
        self.active = self.home / 'active'
        (self.home / 'port').write_text(self.phone.args[3])
        self.cli = ['trusted-networks', 'android-usb', '--allow-desktop-once', str(self.data),
                    '--adb', str(self.adb), '--adb-sha256', self.pin, '--serial', 'PRIVATE', '--phone-port', '42000',
                    '--host', self.service['host'], '--address', self.service['address'],
                    '--confirm-forward', '--confirm-owned-service']
        self.grant = self.data / approvals._NAME
        self.workers = []

        def spawn(command, **options):
            self.assertEqual(command[2:], ['-m', 'proxy_workbench.android_usb_forward', '--desktop-once'])
            self.assertTrue(options['start_new_session'])
            child = subprocess.Popen(command[:2] + ['-c', test_usb247._WORKER] + command[4:], **options)
            self.workers.append(child)
            return child

        self.enterContext(patch.object(forward, 'subprocess', SimpleNamespace(
            Popen=spawn, PIPE=subprocess.PIPE, DEVNULL=subprocess.DEVNULL)))

    def launch(self):
        self.lock = desktop_control.InstanceLock(SimpleNamespace(data=self.data))
        self.assertTrue(self.lock.acquire())
        self.addCleanup(self.lock.release)
        with patch.dict(os.environ, PROXY_WORKBENCH_VPN_PREVIEW='1'):
            self.server = web_support.ServerFixture(self.data)
        self.addCleanup(self.server.close)
        self.publish()

    def publish(self):
        self.lock.publish(desktop_control.Instance(pid=os.getpid(), control='test', token='local',
                                                   url=f'http://127.0.0.1:{self.server.server.server_port}/'))

    def send(self, action, expected=200, **fields):
        response = self.server.client.post('/api/network-trust', json=dict(action=action, **fields))
        self.assertEqual(response.status_code, expected, response.text)
        for marker in (self.phone.key, str(self.home), self.pin, 'PRIVATE', *self.service.values(), fields.get('code')):
            if marker:
                self.assertNotIn(marker, response.text)
        return response.json()

    def issue(self):
        result = self.cli_run(self.cli, 0)
        code = result.pop('desktop_code')
        self.assertRegex(code, '^[a-f0-9]{32}$')
        self.assertEqual(result, dict(outcome='approved', expires_in_seconds=300, command='android-usb', applied=False))
        self.assertEqual(self.grant.stat().st_mode & 0o777, 0o600)
        for value in (self.phone.key, code, self.pin, 'PRIVATE', *self.service.values(), str(self.home)):
            self.assertNotIn(value.encode(), self.grant.read_bytes())
        return code

    def review(self, code=None):
        answer = self.send('usb-forward-review', code=code or self.issue(), **self.service)
        self.assertEqual(answer.pop('phone_port'), 42000)
        self.assertEqual(set(answer), {'revision'})
        self.assertFalse(self.grant.exists())
        return dict(revision=answer['revision'], password=self.phone.key, confirm=True, confirm_forward=True)

    def test_explicit_cli_approval_and_private_owner_profile_required(self):
        self.assertEqual(self.phone.run_cli(self.cli, 3)['reason'], 'usb_private_profile_required')
        self.launch()
        for flag, value in [('--adb', 'adb'), ('--adb-sha256', '0' * 64), ('--adb-sha256', 'short'),
                            ('--phone-port', '0'), ('--serial', 'emulator-123'), ('--address', '127.0.0.1'),
                            ('--allow-desktop-once', '.')]:
            args = list(self.cli)
            args[args.index(flag) + 1] = value
            self.phone.run_cli(args, 3)
        for flag in ('--confirm-forward', '--confirm-owned-service'):
            self.phone.run_cli([arg for arg in self.cli if arg != flag], 3)
        self.phone.run_cli(self.cli + ['--password-stdin'], 3)
        self.data.chmod(0o777)
        self.phone.run_cli(self.cli, 3)
        self.data.chmod(0o700)
        self.assertFalse(self.grant.exists())
        self.send('usb-forward-review', 409, code='0' * 32, **self.service)
        code = self.issue()
        with patch.multiple(approvals.os, getuid=lambda: 12345, geteuid=lambda: 12345):
            self.send('usb-forward-review', 409, code=code, **self.service)
        self.grant.chmod(0o644)
        self.send('usb-forward-review', 409, code=code, **self.service)
        self.grant.chmod(0o600)
        self.publish()
        self.send('usb-forward-review', 409, code=code, **self.service)
        self.assertFalse(self.workers)

    def test_bound_service_strict_fields_decline_and_replay(self):
        self.launch()
        code = self.issue()
        fields = dict(code=code, **self.service)
        for extra in ('adb', 'adb_sha256', 'port', 'phone_port', 'serial', 'command', 'password', 'data'):
            self.send('usb-forward-review', 400, **fields, **{extra:'no'})
        for change in (dict(host='other.example.com'), dict(address='127.0.0.1'), dict(code='0' * 32)):
            self.send('usb-forward-review', 409, **(fields | change))
        review = self.review(code)
        self.send('usb-forward-review', 409, **fields)
        for key in ('confirm', 'confirm_forward'):
            self.send('usb-forward-check', 400, **(review | {key:1}))
            self.send('usb-forward-check', 400, **{k:v for k, v in review.items() if k != key})
        for key in ('host', 'address', 'code', 'adb', 'serial', 'port', 'phone_port', 'command'):
            self.send('usb-forward-check', 400, **review, **{key:'no'})
        self.send('usb-cancel', revision=review['revision'])
        self.send('usb-forward-check', 409, **review)
        review = self.review()
        self.send('usb-check', 409, **{k:v for k, v in review.items() if k != 'confirm_forward'})
        self.send('usb-forward-check', 409, **review)
        self.assertFalse(self.workers)
        self.assertFalse(self.calls.exists())

    def test_expired_replaced_or_changed_binary_never_starts(self):
        self.launch()
        code = self.issue()
        with patch.object(approvals.time, 'time_ns', return_value=time.time_ns() + 301 * 10**9):
            self.send('usb-forward-review', 409, code=code, **self.service)
        review = self.review()
        with patch.object(approvals.time, 'monotonic_ns', return_value=time.monotonic_ns() + 301 * 10**9):
            self.send('usb-forward-check', 409, **review)
        review = self.review()
        self.issue()
        self.send('usb-forward-check', 409, **review)
        code = self.issue()
        self.grant.write_bytes(self.grant.read_bytes()[:-1])
        self.send('usb-forward-review', 409, code=code, **self.service)
        review = self.review()
        self.adb.write_bytes(self.adb.read_bytes() + b'# different bytes\n')
        self.send('usb-forward-check', 409, **review)
        self.send('usb-forward-check', 409, **review)
        self.assertFalse(self.workers)

    def test_guard_refuses_binary_replaced_after_desktop_recheck(self):
        self.launch()
        review = self.review()
        recheck = approvals.Approval.recheck

        def changed(approval, data):
            recheck(approval, data)
            self.adb.write_bytes(self.adb.read_bytes() + b'# changed during launch\n')

        with patch.object(approvals.Approval, 'recheck', changed):
            answer = self.send('usb-forward-check', 409, **review)
        self.assertEqual(answer, dict(code='android_tools_changed'))
        self.assertEqual(len(self.workers), 1)
        self.assertFalse(self.calls.exists())

    def test_guard_exchange_one_head_cleanup_and_failure(self):
        self.launch()

        def run(args, exit_code):
            code = self.issue()
            review = self.review(code)
            self.send('usb-forward-review', 409, code=code, **self.service)
            answer = self.send('usb-forward-check', 409 if exit_code == 3 else 200, **review)
            self.send('usb-forward-check', 409, **review)
            self.assertFalse(self.active.exists())
            return answer

        self.phone.run_cli = run
        self.assertEqual(self.phone.exchange(204)['temporary_forward'], 'removed')
        self.assertEqual(self.phone.exchange(None), dict(code='usb_pairing_failed'))
        self.assertEqual(len(self.workers), 2)
        calls = self.calls.read_text()
        self.assertEqual(calls.count('--no-rebind'), 2)
        self.assertEqual(calls.count('-t 8 forward --remove tcp:' + self.phone.args[3]), 2)
        for marker in (self.phone.key, self.pin, *self.service.values()):
            self.assertNotIn(marker, calls)
        self.assertIsNone(self.server.app._network_trust.thread)

    def test_ownership_loss_never_removes_someone_elses_forward(self):
        self.launch()
        self.mode.write_text('wireless')
        self.assertEqual(self.send('usb-forward-check', 409, **self.review())['code'], 'physical_usb_required')
        self.mode.write_text('replace')
        review = self.review()
        with ThreadPoolExecutor(1) as pool:
            result = pool.submit(self.send, 'usb-forward-check', 409, **review)
            client, _ = self.phone.listener.accept()
            with client:
                client.settimeout(4)
                self.assertIn(b'WorkbenchUSB ', client.recv(4096))
                (self.home / 'used').touch()
                self.send('usb-cancel', revision=review['revision'])
                self.assertEqual(client.recv(1), b'')
            self.assertEqual(result.result(timeout=5), dict(code='usb_forward_cleanup_unconfirmed'))
        self.assertTrue(self.active.exists())
        self.assertNotIn('--remove', self.calls.read_text())

    @unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome opt-in')
    def test_two_desktop_confirmations_in_chrome(self):
        from playwright.sync_api import expect

        area = manual.open_usb(self)
        mode = area.locator('#android-usb-temporary')
        code = area.locator('#android-usb-code')
        password = area.get_by_label('Session password')
        submit = area.get_by_role('button', name='Check once')
        status = area.get_by_role('status')
        expect(mode).not_to_be_checked()
        expect(code).to_be_hidden()
        mode.check()
        expect(area.get_by_label('Computer port')).to_be_hidden()
        expect(code).to_have_attribute('type', 'password')
        area.get_by_label('Approved HTTPS hostname').fill(self.service['host'])
        area.get_by_label('Approved public IPv4').fill(self.service['address'])
        choices = []
        dialogs = []

        def confirm(dialog):
            dialogs.append(dialog.message)
            if choices.pop(0):
                dialog.accept()
            else:
                dialog.dismiss()

        area.page.on('dialog', confirm)

        def click(*decisions):
            value = self.issue()
            code.fill(value)
            password.fill(self.phone.key)
            choices.extend(decisions)
            submit.click()
            expect(code).to_have_value('')
            expect(password).to_have_value('')
            self.assertFalse(choices)
            self.assertIn('42000', dialogs[0])
            if len(decisions) > 1:
                for address in self.service.values():
                    self.assertIn(address, dialogs[1])
            for marker in (value, self.phone.key, self.pin, 'PRIVATE', str(self.home)):
                self.assertNotIn(marker, area.inner_text() + str(dialogs))
            dialogs.clear()

        for decline in ([False], [True, False]):
            click(*decline)
            expect(status).to_have_text('Cancelled')
            self.assertFalse(self.workers)
            self.assertFalse(self.grant.exists())

        def run(args, exit_code):
            click(True, True)
            expect(status).to_contain_text('HTTPS available · HTTP 204')

        self.phone.run_cli = run
        self.phone.exchange(204)
        self.assertEqual(len(self.workers), 1)
        self.assertFalse(self.active.exists())
        self.assertEqual(self.calls.read_text().count('--remove'), 1)
        self.assertIsNone(self.gui.app._network_trust.thread)

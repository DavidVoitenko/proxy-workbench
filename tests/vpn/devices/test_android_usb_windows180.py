"""CLI → Desktop → real guard process → simulated phone, with no host ADB or external network."""
import ctypes
import hashlib
import os
import shutil
import stat
import subprocess
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PureWindowsPath
from types import SimpleNamespace
from unittest.mock import patch

from proxy_workbench.vpn.devices import android_usb_approval as approvals
from proxy_workbench.vpn.devices import android_usb_forward as forward
from proxy_workbench.vpn.devices import android_usb_windows as win
from proxy_workbench.integrations.mcp import playwright_windows as mcp_playwright_windows
from proxy_workbench.vpn.devices import mobile_install
from proxy_workbench.vpn.exits import VpnError
from tests.vpn.devices import test_android_usb_desktop169 as manual
from tests.vpn.devices import test_android_usb_desktop179 as once
from tests.vpn.sharing import test_privatewin322 as private
from tests.support import web_support
from tests.web.test_personal_ui import HARNESS


class _Model:
    """Keep actual file contents and model the kernel handles, share flags and ACLs on POSIX."""

    def __init__(self, case):
        self.api = api = private.WindowsApiTests()
        case.addCleanup(api.doCleanups)
        api.setUp()
        self.opened = {}
        self.locked = True
        self.busy = False
        self.public = None
        self.case = case
        case.addCleanup(case.assertEqual, self.opened, {})
        case.enterContext(patch.object(forward, 'WINDOWS', True))
        case.enterContext(patch.object(win.vpn_core_windows, 'supported', return_value=True))
        self.user = case.enterContext(patch.object(win.wireguard_port_windows, '_identity', return_value=api.sid))
        case.enterContext(patch.object(win.vpn_local_routes, '_windows_directory', return_value=Path('/Windows/System32')))
        local = win.storage._local
        case.enterContext(patch.object(win.storage, '_local', lambda p: local(PureWindowsPath('C:' + str(p)))))
        case.enterContext(patch.object(win.ssh_port_windows, '_descriptor', self.acl))
        api.acl.side_effect = self.acl
        kernel = api.kernel
        kernel.GetFileType.return_value = 1
        kernel.CreateFileW.side_effect = self.open
        kernel.CloseHandle.side_effect = lambda handle: self.opened.pop(handle.value)
        kernel.GetFileInformationByHandle.side_effect = self.info
        kernel.ReadFile.side_effect = self.read
        kernel.WriteFile.side_effect = self.write
        kernel.SetFileInformationByHandle.side_effect = self.delete
        kernel.LockFile.side_effect = self.lock

    def acl(self, advapi, kernel, handle):
        path = self.opened[handle.value]
        acl = self.api.directory if path.is_dir() else self.api.file
        return acl + ('(A;;FR;;;WD)' if path == self.public else '')

    def open(self, raw, access, share, attrs, disposition, flags, template):
        path = Path(raw)
        self.case.assertTrue(flags & 0x00200000)
        self.case.assertFalse(share & 4)
        if path.name == approvals._NAME:
            self.case.assertEqual(share, 0)
            self.case.assertTrue(access & 0x10000)
        elif path.name == win.INSTANCE_LOCK_NAME:
            self.case.assertEqual(share, 3)
        elif path.name in win._NAMES:
            self.case.assertEqual(share, 1)
        if disposition == 1:
            self.case.assertEqual(path.name, approvals._NAME)
            self.case.assertEqual(self.api.created[attrs._obj.descriptor - 1], self.api.file)
            path.touch(mode=0o600, exist_ok=False)
        else:
            self.case.assertEqual(disposition, 3)
            if not os.path.lexists(path):
                self.api.last.return_value = 2
                return self.api.invalid
        handle = max(self.opened, default=0) + 1
        self.opened[handle] = path
        return handle

    def info(self, handle, pointer):
        details = self.opened[handle.value].lstat()
        info = pointer._obj
        info.low = details.st_ino
        info.size_low = details.st_size
        info.links = details.st_nlink
        if stat.S_ISDIR(details.st_mode):
            info.attributes = stat.FILE_ATTRIBUTE_DIRECTORY
        if stat.S_ISLNK(details.st_mode):
            info.attributes = stat.FILE_ATTRIBUTE_REPARSE_POINT
        return True

    def lock(self, handle, offset, high, length, upper):
        self.case.assertEqual(self.opened[handle.value].name, win.INSTANCE_LOCK_NAME)
        self.case.assertEqual((high, length, upper), (0, 1, 0))
        self.api.last.return_value = 33
        if offset == 0x7fffffff:
            return not self.locked
        self.case.assertEqual(offset, 0x7ffffffe)
        return not self.busy

    def read(self, handle, data, size, count, overlapped):
        raw = self.opened[handle.value].read_bytes()[:size]
        data[:len(raw)] = raw
        count._obj.value = len(raw)
        return True

    def write(self, handle, data, size, count, overlapped):
        count._obj.value = self.opened[handle.value].write_bytes(data)
        return True

    def delete(self, handle, action, pointer, size):
        self.case.assertEqual(action, 4)
        path = self.opened[handle.value]
        self.case.assertEqual(path.name, approvals._NAME)
        path.unlink()
        return True


def _worker(home):
    """Leave native staging, process pipes and cleanup intact. Replace only ADB responses."""
    case = unittest.TestCase()
    home = Path(home)
    port = (home / 'port').read_text()
    active = home / 'active'

    def run(command, **options):
        exe, *args = command
        work = options['cwd']
        assert exe == work / 'adb.exe' and work != home and work.parent == home
        assert {p.name for p in work.iterdir() if p.suffix in ('.dll', '.exe')} == set(win._NAMES)
        for name in win._NAMES:
            assert (work / name).read_bytes() == ('PRIVATE ' + name).encode()
        assert options['stdin'] == subprocess.DEVNULL and options['close_fds'] and not options['shell']
        assert options['env']['HOME'] == str(work)
        assert not {'ANDROID_SERIAL', 'ADB_SERVER_SOCKET', 'ADB_VENDOR_KEYS', 'PATH'} & options['env'].keys()
        if args == ['version']:
            reply = 'Android Debug Bridge version 1.0.41'
        else:
            assert args[:4] == ['-H', '127.0.0.1', '-P', '5037']
            cmd = ' '.join(args[4:])
            with (home / 'calls').open('a') as log:
                print(cmd, file=log)
            if cmd == 'devices -l':
                reply = 'List of devices attached\r\nPRIVATE device usb:1-2 transport_id:8'
            elif cmd == '-t 8 get-devpath':
                reply = 'unknown' if (home / 'wireless').exists() else 'usb:1-2'
            elif cmd == '-t 8 get-serialno':
                reply = 'PRIVATE'
            elif cmd == 'forward --list':
                serial = 'OTHER' if (home / 'changed').exists() else 'PRIVATE'
                reply = 'OTHER tcp:9001 tcp:9002'
                if active.exists():
                    reply += f'\r\n{serial} tcp:{port} tcp:42000'
            elif cmd == '-t 8 forward --no-rebind tcp:0 tcp:42000':
                active.touch(exist_ok=False)
                reply = port
            elif cmd == '-t 8 forward --remove tcp:' + port:
                active.unlink()
                reply = ''
            else:
                raise AssertionError(cmd)
        options['stdout'].write((reply + '\r\n').encode())
        return SimpleNamespace(returncode=0)

    try:
        if os.name != 'nt':
            _Model(case)
        with patch.object(mcp_playwright_windows, '_folder', return_value=home), \
                patch.object(mobile_install, '_server_ready', lambda value: case.assertEqual(value, 41)), \
                patch.object(mobile_install.subprocess, 'run', run):
            return forward.worker(sys.argv[1:])
    finally:
        case.doCleanups()


class _Flow:
    launch = once.TemporaryDesktopUSB.launch
    publish = once.TemporaryDesktopUSB.publish
    send = once.TemporaryDesktopUSB.send
    review = once.TemporaryDesktopUSB.review

    def setUp(self):
        manual.DesktopUSB.setUp(self)
        (self.home / 'port').write_text(str(self.service.pop('port')))
        if os.name == 'nt':
            if ctypes.WinDLL('shell32.dll', winmode=0x800).IsUserAnAdmin():
                self.skipTest('requires a standard interactive account')
            win.account()
            win.storage._Windows(self.data)._mkdir(self.data)
        else:
            self.data.mkdir(mode=0o700)
            self.model = _Model(self)
        self.launch()
        # This fixture starts a fresh Python interpreter before it reaches
        # the simulated phone. Leave room for cold imports on shared CI CPUs
        # without changing the pairing or cancellation deadlines.
        self.phone.listener.settimeout(20)
        self.server.client.timeout = 25
        self.cli_run = self.phone.run_cli
        self.grant = self.data / approvals._NAME
        self.adb = self.home / 'adb.exe'
        self.active = self.home / 'active'
        self.calls = self.home / 'calls'
        self.cli = ['trusted-networks', 'android-usb', '--allow-desktop-once', str(self.data),
                    '--adb', str(self.adb), '--serial', 'PRIVATE', '--phone-port', '42000',
                    '--host', self.service['host'], '--address', self.service['address'],
                    '--confirm-forward', '--confirm-owned-service']
        flags = ('--adb-sha256', '--adb-winapi-sha256', '--adb-winusbapi-sha256')
        for flag, name in zip(flags, win._NAMES):
            source = self.home / name
            source.write_bytes(('PRIVATE ' + name).encode())
            self.cli.extend([flag, hashlib.sha256(source.read_bytes()).hexdigest()])
        self.pin = self.cli[-1]
        (self.home / 'unexpected.dll').write_bytes(b'unrelated')
        self.workers = []

        def spawn(command, **options):
            self.assertEqual(command[2:], ['-m', 'proxy_workbench.android_usb_forward', '--desktop-once'])
            self.assertTrue(options['creationflags'])
            if os.name != 'nt':
                options.pop('creationflags')
            bootstrap = ('from tests.vpn.devices.test_android_usb_windows180 import _worker\n'
                         f'raise SystemExit(_worker({str(self.home)!r}))')
            child = subprocess.Popen(command[:2] + ['-c', bootstrap] + command[4:], **options)
            self.workers.append(child)
            return child

        self.enterContext(patch.object(forward, 'subprocess', SimpleNamespace(
            Popen=spawn, PIPE=subprocess.PIPE, DEVNULL=subprocess.DEVNULL,
            CREATE_NO_WINDOW=0x08000000, CREATE_NEW_PROCESS_GROUP=0x200)))

    def issue(self):
        result = self.cli_run(self.cli, 0)
        code = result.pop('desktop_code')
        self.assertRegex(code, '^[a-f0-9]{32}$')
        self.assertEqual(result, {'outcome': 'approved', 'expires_in_seconds': 300, 'command': 'android-usb', 'applied': False})
        for marker in (self.phone.key, code, self.pin, str(self.home), 'PRIVATE', *self.service.values()):
            self.assertNotIn(marker.encode(), self.grant.read_bytes())
        return code

    def test_one_head_then_fresh_code_for_pairing_failure(self):
        def run(args, exit_code):
            review = self.review()
            answer = self.send('usb-forward-check', 409 if exit_code == 3 else 200, **review)
            self.send('usb-forward-check', 409, **review)
            self.assertFalse(self.active.exists())
            self.assertFalse(list(self.home.glob('pwb-usb-*')))
            return answer

        self.phone.run_cli = run
        self.assertEqual(self.phone.exchange(204)['temporary_forward'], 'removed')
        self.assertEqual(len(self.phone.sent), 3)
        self.assertEqual(self.phone.exchange(None), {'code': 'usb_pairing_failed'})
        calls = self.calls.read_text()
        self.assertEqual(calls.count('--no-rebind'), 2)
        self.assertEqual(calls.count('-t 8 forward --remove tcp:' + self.phone.args[3]), 2)
        self.assertEqual(len(self.workers), 2)
        self.assertIsNone(self.server.app._network_trust.thread)

    def test_cancel_during_pairing_and_ownership_loss(self):
        for changed in (False, True):
            review = self.review()
            with ThreadPoolExecutor(1) as pool:
                result = pool.submit(self.send, 'usb-forward-check', 409 if changed else 200, **review)
                client, _ = self.phone.listener.accept()
                with client:
                    client.settimeout(6)
                    self.assertIn(b'WorkbenchUSB ', client.recv(4096))
                    if changed:
                        (self.home / 'changed').touch()
                    self.send('usb-cancel', revision=review['revision'])
                    self.assertEqual(client.recv(1), b'')
                expected = ({'code': 'usb_forward_cleanup_unconfirmed'} if changed
                            else {'outcome': 'cancelled', 'temporary_forward': 'removed'})
                self.assertEqual(result.result(timeout=6), expected)
            self.assertEqual(self.active.exists(), changed)
            self.assertEqual(self.calls.read_text().count('--remove'), 1)

    def test_strict_code_service_pins_expiry_and_decline(self):
        self.cli_run(self.cli[:-2], 3)
        for index in (-1, -3, -5):
            args = list(self.cli)
            args[index] = '0' * 64
            self.cli_run(args, 3)
        args = list(self.cli)
        del args[2:4]
        self.cli_run(args, 3)
        self.assertFalse(self.grant.exists())
        code = self.issue()
        fields = dict(code=code, **self.service)
        for extra in ('adb', 'adb_winapi_sha256', 'dll', 'serial', 'phone_port', 'port', 'data', 'command'):
            self.send('usb-forward-review', 400, **fields, **{extra:'no'})
        for change in ({'code': '0' * 32}, {'host': 'other.example.com'}, {'address': '127.0.0.1'}):
            self.send('usb-forward-review', 409, **(fields | change))
        review = self.review(code)
        self.send('usb-forward-review', 409, **fields)
        self.send('usb-forward-check', 400, **(review | {'confirm_forward': 1}))
        self.send('usb-cancel', revision=review['revision'])
        self.send('usb-forward-check', 409, **review)
        review = self.review()
        code = self.issue()
        self.send('usb-forward-check', 409, **review)
        with patch.object(approvals.time, 'time_ns', return_value=time.time_ns() + 301 * 10**9):
            self.send('usb-forward-review', 409, code=code, **self.service)
        review = self.review()
        with patch.object(approvals.time, 'monotonic_ns', return_value=time.monotonic_ns() + 301 * 10**9):
            self.send('usb-forward-check', 409, **review)
        self.assertFalse(self.workers)

    def test_guard_rechecks_dll_and_device_before_allocating(self):
        (self.home / 'wireless').touch()
        self.assertEqual(self.send('usb-forward-check', 409, **self.review())['code'], 'physical_usb_required')
        self.assertNotIn('forward', self.calls.read_text())
        self.calls.unlink()
        original = approvals.Approval.recheck

        def changed(approval, data):
            original(approval, data)
            (self.home / 'AdbWinApi.dll').write_bytes(b'changed')

        with patch.object(approvals.Approval, 'recheck', changed):
            self.assertEqual(self.send('usb-forward-check', 409, **self.review())['code'], 'android_tools_changed')
        self.assertFalse(self.calls.exists())
        self.assertFalse(self.active.exists())

    def test_refuse_an_allocation_naming_the_adb_server(self):
        (self.home / 'port').write_text('5037')
        with patch.object(manual.android_usb.asyncio, 'open_connection', side_effect=AssertionError):
            answer = self.send('usb-forward-check', 409, **self.review())
        self.assertEqual(answer, {'code': 'usb_forward_unconfirmed'})
        self.assertNotIn('--remove', self.calls.read_text())


@unittest.skipIf(os.name == 'nt', 'uses simulated Win32 handles')
class SimulatedWindows(_Flow, unittest.TestCase):
    def test_profile_file_and_instance_binding_or_unavailable_volume(self):
        self.model.api.kernel.GetDriveTypeW.return_value = 4
        self.cli_run(self.cli, 3)
        self.model.api.kernel.CreateFileW.assert_not_called()
        self.model.api.kernel.GetDriveTypeW.return_value = 3
        code = self.issue()
        self.model.user.return_value += '-2'
        self.send('usb-forward-review', 409, code=code, **self.service)
        self.model.user.return_value = self.model.api.sid
        self.lock.publish(once.desktop_control.Instance(pid=os.getpid(), control='test', token='fresh',
                                                        url='http://127.0.0.1:45789/'))
        self.send('usb-forward-review', 409, code=code, **self.service)
        code = self.issue()
        old = self.grant.with_suffix('.copy')
        self.grant.rename(old)
        self.grant.write_bytes(old.read_bytes())
        self.send('usb-forward-review', 409, code=code, **self.service)
        code = self.issue()
        self.grant.write_bytes(self.grant.read_bytes()[:-1])
        self.send('usb-forward-review', 409, code=code, **self.service)
        self.assertFalse(self.workers)

    def test_no_elevation_no_public_acl_no_reparse_and_active_lock_required(self):
        model = self.model
        model.user.side_effect = VpnError('ordinary_user_required')
        self.cli_run(self.cli, 3)
        model.user.side_effect = None
        model.locked = False
        self.cli_run(self.cli, 3)
        model.locked = True
        model.busy = True
        self.cli_run(self.cli, 3)
        model.busy = False
        for path in (self.data, self.data / win.INSTANCE_LOCK_NAME):
            model.public = path
            self.cli_run(self.cli, 3)
        model.public = None
        self.assertFalse(self.grant.exists())
        code = self.issue()
        model.public = self.grant
        self.send('usb-forward-review', 409, code=code, **self.service)
        model.public = None
        self.review(code)
        dll = self.home / 'AdbWinApi.dll'
        dll.rename(self.home / 'original')
        dll.symlink_to(self.home / 'original')
        self.cli_run(self.cli, 3)
        self.assertFalse(self.workers)


@unittest.skipUnless(os.name == 'nt' and sys.version_info >= (3, 13), 'native Windows 3.13+')
class NativeWindows(_Flow, unittest.TestCase):
    def test_native_public_replacement_and_stopped_desktop(self):
        code = self.issue()
        private.assert_windows_private(self, self.grant)
        with private.public_replacement(self.grant, directory=False):
            self.send('usb-forward-review', 409, code=code, **self.service)
        self.review(code)
        self.lock.release()
        self.cli_run(self.cli, 3)
        self.assertFalse(self.workers)


@unittest.skipUnless(shutil.which('node'), 'node is required')
class WindowsPanel(unittest.TestCase):
    def test_command_two_prompts_and_private_request_fields(self):
        script = HARNESS + r"""
const navigator = {platform:'Win32'};
const t = key => key;
document.getElementById = id => id === 'vpn-preview' ? root : null;
root.after = element => root.append(element);
const append = Element.prototype.append;
Element.prototype.append = function(...children) {
  for (const child of children) if (child instanceof Element) child.parentElement = this;
  append.apply(this, children);
};
""" + web_support.panel_script(web_support.APP_JS.with_name('network-trust.js'))
        web_support.node_ok(script + r"""
(async () => {
  const usb = byTag('details').find(el => el.id === 'android-usb');
  usb.open = true;
  usb.events.toggle();
  const [temporary, port, code, host, address, password] = usb.tree.filter(el => el.tag === 'input');
  assert.equal(temporary.checked, false);
  select(temporary);
  assert.ok(port.parentElement.hidden);
  const command = byTag('code')[0].textContent;
  assert.ok(command.includes('adb.exe') && command.includes('--adb-winapi-sha256') &&
            command.includes('--adb-winusbapi-sha256'));
  host.value = 'owned.example.com';
  address.value = '8.8.8.8';
  const revision = 'approval', secret = 'a'.repeat(32), key = 'b'.repeat(43);
  for (const decisions of [[false], [true,false], [true,true]]) {
    const allow = decisions.every(Boolean);
    const prompts = [];
    window.confirm = text => { prompts.push(text); return decisions.shift(); };
    code.value = secret;
    password.value = key;
    answer({revision, phone_port:42000});
    answer({outcome:'passed',status:204,elapsed_ms:2,temporary_forward:'removed'});
    await click('Check once');
    assert.ok(prompts[0].includes('42000'));
    if (prompts.length > 1) assert.ok(prompts[1].includes(host.value) && prompts[1].includes(address.value));
    assert.equal(decisions.length, 0);
    assert.deepEqual(calls.at(-2)[1],{action:'usb-forward-review',host:host.value,address:address.value,code:secret});
    assert.deepEqual(calls.at(-1)[1], allow ?
      {action:'usb-forward-check',revision,confirm:true,confirm_forward:true,password:key} :
      {action:'usb-cancel',revision});
    assert.equal(code.value + password.value, '');
    assert.ok(!usb.textContent.includes(secret) && !usb.textContent.includes(key));
  }
  assert.ok(usb.textContent.includes('HTTP 204') && usb.textContent.includes('Temporary forward removed'));
})().catch(err => {console.error(err); process.exitCode = 1;});
""")

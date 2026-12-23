"""Windows CLI acceptance with only in-memory substitutes for Win32."""
from contextlib import redirect_stdout
import ctypes as c
import io
import json
import sys
import threading
import unittest
from unittest.mock import Mock, patch
from uuid import UUID

from proxy_workbench import __main__
from proxy_workbench.vpn import host_vpn
from proxy_workbench.vpn.windows import host_vpn_api as native


GUID = '00112233-4455-6677-8899-aabbccddeeff'
NAME = 'Private VPN'
BOOK = r'C:\Private\Rasphone.pbk'
CHANGE = ['--uuid', GUID, '--confirm', '--timeout', '1']


class FakeWin32:
    """Only implement the allowed API calls. Do not load even one native DLL."""

    def __init__(self):
        self.api = Mock(spec=['CloseHandle', 'CreateEventW', 'OpenEventW', 'SetEvent', 'WaitForSingleObject',
                              'OpenProcessToken', 'GetTokenInformation', 'RasEnumEntriesW',
                              'RasGetEntryPropertiesW', 'RasEnumConnectionsW', 'RasGetConnectStatusW',
                              'RasConnectionNotificationW', 'RasHangUpW', 'RasDialDlgW'])
        for name in ('CreateEventW', 'OpenEventW', 'SetEvent', 'WaitForSingleObject', 'GetTokenInformation',
                     'RasEnumEntriesW', 'RasGetEntryPropertiesW', 'RasEnumConnectionsW', 'RasGetConnectStatusW',
                     'RasConnectionNotificationW', 'RasHangUpW', 'RasDialDlgW'):
            getattr(self.api, name).side_effect = getattr(self, name)
        self.api.OpenProcessToken.return_value = True
        self.error = threading.local()
        self.events = {}
        self.watch = {}
        self.history = []
        self.elevated = self.cancel = self.replaced = self.active = self.shared = self.custom = False
        self.login, self.correlation, self.handle = 13, 57, 1234567
        # SDK literals independent of the adapter: RASET_Vpn and REN_User.
        self.count, self.kind, self.flags = 1, 2, 0
        self.owner_flags = 0x0C
        self.before_signal = lambda: None

    def GetTokenInformation(self, token, kind, value, size, written):
        written._obj.value = size
        if kind == 10:
            value._obj[2] = 13
        else:
            value._obj.value = {12: 1, 20: int(self.elevated)}[kind]
        return True

    def CreateEventW(self, security, manual, initial, name):
        event = threading.Event()
        if name:
            if name in self.events:
                self.error.code = 183
            self.events[name] = event
        return event

    def OpenEventW(self, access, inherit, name):
        self.error.code = 2
        return self.events.get(name)

    def SetEvent(self, event):
        self.before_signal()
        event.set()
        return True

    def WaitForSingleObject(self, event, ms):
        return 0 if event.wait(ms / 1000) else 258

    def RasEnumEntriesW(self, server, book, rows, size, count):
        count._obj.value = self.count
        for row in rows[:self.count]:
            row.flags, row.name, row.book = self.flags, NAME, BOOK
        return 0

    def RasGetEntryPropertiesW(self, book, name, data, size, device, device_size):
        self.history.append((book, name))
        entry = native._Entry.from_buffer(data)
        entry.kind = self.kind
        entry.custom_dial[0] = int(self.custom)
        c.memmove(entry.guid, UUID(GUID).bytes_le, 16)
        size._obj.value = c.sizeof(entry)
        return 0

    def RasEnumConnectionsW(self, rows, size, count):
        if self.active:
            count._obj.value = 1
            row = rows[0]
            row.handle, row.luid[0], row.correlation[0] = self.handle, self.login, self.correlation
            row.device_type, row.entry, row.phonebook = 'vpn', NAME, BOOK
            row.flags = self.owner_flags | int(self.shared)
            c.memmove(row.guid, UUID(GUID).bytes_le, 16)
        return 0

    def RasGetConnectStatusW(self, handle, state):
        state._obj.state = 0x2000
        return 0 if self.active else 6

    def RasConnectionNotificationW(self, handle, event, flags):
        self.watch[handle, flags] = event
        return 0

    def RasDialDlgW(self, book, name, override, dlg):
        if self.cancel:
            return False
        self.active = True
        self.watch[-1, 1].set()
        if self.replaced:
            self.watch[-1, 2].set()
        return True

    def RasHangUpW(self, handle):
        self.active = False
        return 0


class WindowsTest(unittest.TestCase):
    def setUp(self):
        self.win = win = FakeWin32()
        self.enterContext(patch.object(sys, 'platform', 'win32'))
        self.dll = self.enterContext(patch.object(c, 'WinDLL', return_value=win.api, create=True))
        self.enterContext(patch.object(c, 'set_last_error', lambda n: setattr(win.error, 'code', n), create=True))
        self.enterContext(patch.object(c, 'get_last_error', lambda: win.error.code, create=True))

    def cli(self, operation, *args):
        with redirect_stdout(io.StringIO()) as output:
            result = __main__.main(['host-vpn', operation, '--json', *args])
        raw = output.getvalue()
        for private in (NAME, 'Private', 'pbk', str(self.win.handle), 'correlation', 'luid', 'secret'):
            self.assertNotIn(private, raw)
        row = json.loads(raw)
        self.assertEqual(result, int(not row['ok']))
        return row

    def test_confirm_and_uuid_before_native_access(self):
        for op in ('connect', 'disconnect'):
            self.assertEqual(self.cli(op, '--uuid', GUID)['code'], 'confirmation_required')
            self.assertEqual(self.cli(op, '--uuid', 'secret', '--confirm')['code'], 'invalid_uuid')
        self.dll.assert_not_called()

    def test_list_reads_only_private_native_vpn(self):
        self.assertEqual(c.sizeof(native._Entry), 5680)
        self.assertEqual(native._Entry.guid.offset, 3508)
        self.assertEqual(self.cli('list')['profiles'], [
            dict(uuid=GUID, type='vpn', state='inactive', managed_by_workbench=False)])
        self.assertEqual(self.win.history, [(BOOK, NAME)])
        self.assertTrue(all(call.kwargs['winmode'] == 0x800 for call in self.dll.call_args_list))
        for flags in (1, 2, 3):
            self.win.flags = flags
            self.assertEqual(self.cli('list')['profiles'], [])
        self.assertEqual(self.win.history, [(BOOK, NAME)])
        self.win.flags, self.win.kind = 0, 1
        self.assertEqual(self.cli('list')['profiles'], [])
        self.win.kind, self.win.custom = 2, True
        self.assertEqual(self.cli('connect', *CHANGE)['code'], 'win_profile')
        self.win.api.RasDialDlgW.assert_not_called()
        self.win.api.CreateEventW.assert_not_called()

    def test_decline_before_dial(self):
        self.win.elevated = True
        self.assertEqual(self.cli('connect', *CHANGE)['code'], 'ordinary_user_required')
        self.win.elevated, self.win.count = False, 2
        self.assertEqual(self.cli('connect', *CHANGE)['code'], 'win_profile')
        self.win.count = 1
        self.win.api.RasConnectionNotificationW.side_effect = OSError('secret')
        self.assertEqual(self.cli('connect', *CHANGE)['code'], 'win_unavailable')
        self.win.api.RasDialDlgW.assert_not_called()

    def test_do_not_adopt_external_session(self):
        self.win.active = True
        self.assertFalse(self.cli('status', '--uuid', GUID)['profiles'][0]['managed_by_workbench'])
        self.assertEqual(self.cli('disconnect', *CHANGE)['code'], 'not_owned')
        self.assertEqual(self.cli('connect', *CHANGE)['code'], 'already_active')
        self.win.api.RasDialDlgW.assert_not_called()
        self.win.api.RasHangUpW.assert_not_called()

    def test_ambiguous_dial_never_hangs_up(self):
        for field, value in [('cancel', True), ('replaced', True), ('login', 12), ('shared', True),
                             ('owner_flags', 0), ('owner_flags', 4), ('owner_flags', 8), ('correlation', 0)]:
            with self.subTest(field=field), patch.object(self.win, field, value):
                self.win.active = False
                self.win.events.clear()
                self.assertEqual(self.cli('connect', *CHANGE)['code'],
                                 'win_activation' if field == 'cancel' else 'win_identity')
                self.win.api.RasHangUpW.assert_not_called()

    def owner(self):
        ready = threading.Event()
        output = []

        def capture(row, as_json):
            if threading.current_thread() is thread:
                output.append(row)
                ready.set()
            else:
                print(json.dumps(row))

        def run():
            __main__.main(['host-vpn', 'connect', '--json', *CHANGE])

        thread = threading.Thread(target=run, daemon=True)
        self.enterContext(patch.object(host_vpn, '_print', capture))
        thread.start()
        self.assertTrue(ready.wait(3))
        self.assertTrue(output[0]['managed_by_workbench'], output)
        self.assertEqual(self.win.api.RasDialDlgW.call_args.args[:3], (BOOK, NAME, None))
        self.addCleanup(thread.join, 2)
        self.addCleanup(self.win.watch[self.win.handle, 2].set)
        return thread, output

    def test_holder_and_explicit_stop(self):
        thread, output = self.owner()
        self.assertTrue(self.cli('status')['profiles'][0]['managed_by_workbench'])
        self.assertEqual(self.cli('disconnect', *CHANGE)['state'], 'deactivated')
        thread.join(2)
        self.assertFalse(thread.is_alive())
        self.assertEqual(len(output), 1)
        self.win.api.RasHangUpW.assert_called_once_with(self.win.handle)

    def test_same_handle_replacement_between_request_and_stop(self):
        thread, output = self.owner()
        self.win.before_signal = lambda: setattr(self.win, 'correlation', 58)
        self.assertEqual(self.cli('disconnect', *CHANGE)['code'], 'win_stop')
        thread.join(2)
        self.assertEqual(output[-1]['code'], 'win_identity')
        self.assertFalse(self.cli('status')['profiles'][0]['managed_by_workbench'])
        self.win.api.RasHangUpW.assert_not_called()

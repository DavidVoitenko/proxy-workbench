"""Inject at the DLL boundary. No Windows registry, WinINet or real user state."""
import ctypes as c
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.network import system_proxy as sp, system_proxy_windows as win


PORT = 8899
TARGET = sp.Windows.target(PORT)
GATEWAY = sp.Gateway('synthetic', '127.0.0.1', PORT, 1, True, False)


def encode(value):
    if type(value) is int:
        return 4, value.to_bytes(4, 'little')
    return 1, (value + '\0').encode('utf-16-le')


class SyntheticDLLs(win._Native):
    """Emulate transacted handles, exact raw registry types and a committed WinINet view."""

    def __init__(self):
        # Deliberately skip the real DLL loader on every platform.
        self.registry = self
        self.scope = 'S-1-5-21-101-102-103-104'
        self.values = {'ProxyOverride': encode('untouched.invalid')}
        self.events = []
        self.pending = None
        self.handles = {}
        self.auto = 0
        self.policy = False
        self.race = False
        self.fail_notify = False
        self.fail_second = False

    def sid(self):
        return self.scope

    def start(self, *args):
        assert self.pending is None
        self.pending = dict(self.values)
        return 7

    def close(self, handle):
        assert handle == 7 and not self.handles
        self.pending = None

    def abort(self, handle):
        assert handle == 7
        self.pending = None

    def commit(self, handle):
        assert handle == 7 and self.pending is not None
        if self.race:
            self.values['ProxyServer'] = encode('other.invalid:80')
            return 0
        self.values = self.pending
        self.pending = None
        self.events.append('commit')
        return 1

    def open(self, root, name, options, access, key, handle, reserved):
        assert handle == 7 and options == 0 and reserved is None
        assert root in (-2147483645, -2147483646)
        if root == -2147483645:
            assert name.startswith(self.scope + '\\')
            name = name[len(self.scope) + 1:]
        else:
            assert name.startswith('Software\\Policies\\')
        assert access == 0x101 or (access == 0x103 and name == win._SETTINGS)
        allowed = {win._SETTINGS, win._SETTINGS + r'\Connections', *(p for p, _ in win._POLICIES)}
        assert name in allowed
        key._obj.value = len(self.handles) + 10
        self.handles[key._obj.value] = name, access
        return 0

    def CloseKey(self, key):
        self.handles.pop(key)

    def query(self, key, name, reserved, kind, data, size):
        assert self.pending is not None and reserved is None
        path, _ = self.handles[key]
        if path.startswith('Software\\Policies\\'):
            assert data is None
            return 0 if self.policy and name == 'Proxy' else 2
        if path != win._SETTINGS:
            assert data is None and name == 'DefaultConnectionSettings'
            return 0
        if name not in self.pending:
            return 2
        if data is not None:
            assert name in ('ProxyEnable', 'ProxyServer', 'AutoDetect')
            category, raw = self.pending[name]
            assert size._obj.value >= len(raw)
            kind._obj.value = category
            size._obj.value = len(raw)
            c.memmove(data, raw, len(raw))
        return 0

    def get_option(self, handle, option, pointer, size):
        options = pointer._obj
        assert handle is None and option == 75
        assert options.connection is None and options.count == 3 and size._obj.value == options.size
        assert [options.items[i].code for i in range(3)] == [10, 1, 2]
        enabled = self.values.get('ProxyEnable') == encode(1)
        options.items[0].value.number = options.items[1].value.number = (3 if enabled else 1) | self.auto
        if enabled:
            self.text = c.create_unicode_buffer(self.values['ProxyServer'][1].decode('utf-16-le').rstrip('\0'))
            options.items[2].value.text = c.addressof(self.text)
        return 1

    def free(self, address):
        assert address == c.addressof(self.text)
        del self.text

    def set_option(self, handle, option, data, size):
        assert handle is None and data is None and size == 0 and not self.handles
        self.events.append(option)
        if self.fail_notify:
            self.fail_notify = False
            return 0
        return 1

    def SetValueEx(self, key, name, reserved, kind, value):
        assert self.handles[key] == (win._SETTINGS, 0x103)
        assert name in win._OWNED and kind == encode(value)[0] and reserved == 0
        if self.fail_second and name == 'ProxyServer':
            raise OSError('synthetic private detail')
        self.pending[name] = encode(value)

    def DeleteValue(self, key, name):
        assert self.handles[key] == (win._SETTINGS, 0x103) and name in win._OWNED
        del self.pending[name]


class WindowsRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.native = SyntheticDLLs()
        self.enterContext(patch.object(win, '_Native', return_value=self.native))
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.operations = win.Operations()
        self.switch = sp.Switch(self.directory, sp.Windows, self.operations)

    def run_session(self):
        stop = threading.Event()
        stop.wait = lambda seconds: True
        self.switch.run(PORT, confirmed=True, stop=stop, probe=lambda port: GATEWAY)

    def test_exact_restore_and_notifications(self):
        for old in ({}, {'ProxyEnable': 0}, {'ProxyServer': ''},
                    {'ProxyEnable': 1, 'ProxyServer': 'office.invalid:3128'}):
            with self.subTest(old=old):
                self.native.events.clear()
                self.native.values.update({k: encode(v) for k, v in old.items()})
                before = dict(self.native.values)
                self.run_session()
                self.assertEqual(self.native.values, before)
                self.assertEqual(self.native.events, ['commit', 39, 37] * 2)
                self.assertFalse(self.switch.journal.exists())
                self.native.values = {'ProxyOverride': encode('untouched.invalid')}

    def test_failure_after_commit_reenters_recovery_and_never_returns_false(self):
        self.native.fail_notify = True
        before = dict(self.native.values)
        with self.assertRaisesRegex(sp.ProxyError, 'write_failed'):
            self.run_session()
        self.assertEqual(self.native.events, ['commit', 39, 'commit', 39, 37])
        self.assertEqual(self.native.values, before)
        self.assertFalse(self.switch.journal.exists())

    def test_midwrite_failure_is_aborted(self):
        before = dict(self.native.values)
        self.native.fail_second = True
        with self.assertRaisesRegex(sp.ProxyError, '^write_failed$'):
            self.run_session()
        self.assertEqual(self.native.values, before)
        self.assertFalse(self.native.events)

    def test_race_at_commit_preserves_foreign_edit_and_journal(self):
        self.native.race = True
        with self.assertRaisesRegex(sp.ProxyError, 'settings_changed'):
            self.run_session()
        self.assertEqual(self.native.values['ProxyServer'], encode('other.invalid:80'))
        self.assertNotIn('ProxyEnable', self.native.values)
        self.assertFalse(self.native.events)
        self.assertTrue(self.switch.journal.exists())

    def test_changed_scope_policy_or_automatic_flags_block_exchange(self):
        expected = self.operations.read()
        for change in ({'policy': True}, {'auto': 4}, {'auto': 8}, {'scope': 'S-1-5-21-999'}):
            with self.subTest(change=change), patch.multiple(self.native, **change):
                self.assertIs(self.operations.compare_exchange(expected, TARGET), False)
        for name in ('AutoConfigURL', 'ProxyPassword', 'ProxyUser'):
            with self.subTest(name=name), patch.dict(self.native.values, {name: encode('private')}):
                self.assertIs(self.operations.compare_exchange(expected, TARGET), False)
        self.assertFalse(self.native.events)

    def test_no_unconfirmed_or_arbitrary_proxy_switch(self):
        with patch.object(win, '_Native', side_effect=AssertionError('unexpected settings access')):
            with self.assertRaisesRegex(sp.ProxyError, 'switch_requires_consent'):
                self.switch.run(PORT, probe=lambda port: GATEWAY, stop=threading.Event())
        expected = self.operations.read()
        foreign = {'ProxyEnable': 1, 'ProxyServer': 'other.invalid:8080'}
        self.assertIs(self.operations.compare_exchange(expected, foreign), False)
        self.assertFalse(self.native.events)

    def test_no_lossy_registration_or_credential_journal(self):
        for raw in ((2, b'x\0\0\0'), (1, b'\0\0\0\0'), (1, b'\0'), encode('user:secret@host:80')):
            with self.subTest(raw=raw), patch.dict(self.native.values, ProxyServer=raw):
                with self.assertRaisesRegex(sp.ProxyError, '^read_failed$'):
                    self.run_session()
        self.assertFalse(self.switch.journal.exists())
        self.assertFalse(self.native.events)

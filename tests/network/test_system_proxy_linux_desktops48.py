"""Multi-desktop Linux system proxy and one-time power-cut autostart recovery tests."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.network import system_proxy as sp
from proxy_workbench.network import system_proxy_gnome as gnome
from proxy_workbench.network import system_proxy_kde as kde
from proxy_workbench.network import system_proxy_runtime as runtime
from tests.network.test_system_proxy import HEALTHY, PORT, Stop


def _gnome_store(initial=None):
    defaults = {
        'mode': 'none', 'http.host': '', 'http.port': 8080, 'https.host': '', 'https.port': 0,
        'http.use-authentication': False, 'ftp.host': '', 'socks.host': '', 'use-same-proxy': False,
        'autoconfig-url': '',
    }

    class FakeTree:
        def __init__(self, store, child='', pending=None):
            self.store, self.pending = store, pending
            self.prefix = child + '.' if child else ''
            self.props = SimpleNamespace(
                backend=SimpleNamespace(__gtype__=SimpleNamespace(name='DConfSettingsBackend')),
                path='/system/proxy/' + self.prefix.replace('.', '/'),
                settings_schema=self, delay_apply=pending is not None)

        def list_keys(self):
            keys = set(defaults) | {'ignore-hosts', 'http.authentication-password'}
            return [k[len(self.prefix):] for k in keys if k.startswith(self.prefix) and '.' not in k[len(self.prefix):]]

        def has_key(self, name):
            return self.prefix + name in defaults

        def get_id(self):
            return gnome._SCHEMA + ('.' + self.prefix[:-1] if self.prefix else '')

        def get_path(self):
            return self.props.path

        def list_children(self):
            return ('http', 'https', 'ftp', 'socks')

        def get_child(self, name):
            return FakeTree(self.store, name, self.pending)

        def delay(self):
            self.props.delay_apply = True
            self.pending = {}

        def is_writable(self, name):
            return True

        def get_value(self, name):
            key = self.prefix + name
            value = self.store.user.get(key, defaults[key])
            return SimpleNamespace(unpack=lambda: value)

        def get_user_value(self, name):
            if self.prefix + name in self.store.user:
                return self.get_value(name)
            return None

        def stage(self, name, value):
            self.pending[self.prefix + name] = value
            return True

        set_boolean = set_int = set_string = stage

        def reset(self, name):
            self.stage(name, None)

        def get_has_unapplied(self):
            return bool(self.pending)

        def apply(self):
            values = {**self.store.user, **self.pending}
            self.store.user = {k: v for k, v in values.items() if v is not None}
            self.store.commits.append(dict(self.store.user))

        def revert(self):
            self.pending.clear()

    store = SimpleNamespace(user=dict(initial or {}), commits=[])
    source = SimpleNamespace(lookup=lambda *args: FakeTree(store))
    gio = SimpleNamespace(
        SettingsSchemaSource=SimpleNamespace(get_default=lambda: source),
        Settings=SimpleNamespace(new_full=lambda *args: FakeTree(store), sync=lambda: None),
    )
    return store, gio


@unittest.skipUnless(os.name == 'posix', 'POSIX permissions')
class LinuxDesktopsTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.config = self.home / '.config'
        self.config.mkdir(mode=0o700)
        self.folder = self.home / '.proxy-workbench' / 'system-proxy'
        self.uid = os.getuid()
        self.gid = os.getgid()
        env = {
            'HOME': str(self.home),
            'XDG_CURRENT_DESKTOP': 'ubuntu:GNOME',
            'DBUS_SESSION_BUS_ADDRESS': f'unix:path=/run/user/{self.uid}/bus',
            'XDG_CONFIG_DIRS': str(self.home / 'system'),
        }
        self.enterContext(patch.dict(os.environ, env, clear=True))
        self.enterContext(patch('pwd.getpwuid', return_value=SimpleNamespace(pw_dir=str(self.home))))
        self.enterContext(patch.object(gnome, 'sys', SimpleNamespace(platform='linux')))
        self.enterContext(patch.object(runtime, 'sys', SimpleNamespace(platform='linux')))
        self.enterContext(patch.object(runtime, 'default_dir', return_value=self.folder))
        # Ensure tests never depend on being non-zero uid if run under fakeroot, while keeping real uid checks.
        if self.uid == 0:
            self.skipTest('Must run as a non-root user')

    def test_gnome_family_desktops_use_same_adapter_and_journal(self):
        store, gio = _gnome_store({'http.host': 'office.invalid', 'http.port': 8080})
        self.enterContext(patch.object(gnome, '_bindings', return_value=gio))
        desktops = (
            'X-Cinnamon', 'Cinnamon', 'MATE', 'Pantheon', 'Unity',
            'Unity:Unity7:ubuntu', 'Budgie', 'Budgie:GNOME', 'ubuntu:GNOME', 'zorin:GNOME',
        )
        for name in desktops:
            with self.subTest(desktop=name), patch.dict(os.environ, XDG_CURRENT_DESKTOP=name):
                self.assertEqual(runtime.linux_desktop(), 'gnome')
                self.assertEqual(runtime.desktop_proxy_info(), {'supported': True, 'desktop': 'gnome', 'reason': ''})
                adapter, ops = runtime.native()
                self.assertIs(adapter, gnome.DesktopGNOME)
                self.assertTrue(ops.write_supported)
                manager = runtime.configured(None)
                self.assertIsNotNone(manager)
                manager.close()
                switch = sp.Switch(self.folder, adapter, ops)
                self.assertEqual(ops.read().scope, f'gnome-dconf:{self.uid}:{self.home}')
                store.user = {'http.host': 'office.invalid', 'http.port': 8080}
                store.commits.clear()
                switch.run(PORT, stop=Stop(), probe=lambda p: HEALTHY, confirmed=True)
                self.assertEqual(store.user, {'http.host': 'office.invalid', 'http.port': 8080})
                self.assertFalse(switch.journal.exists())
                entry = self.config / 'autostart' / runtime.LINUX_RECOVERY_DESKTOP
                self.assertFalse(entry.exists())

    def test_kde_works_without_env_var_and_respects_zero(self):
        with patch.dict(os.environ, XDG_CURRENT_DESKTOP='KDE'):
            self.assertEqual(runtime.linux_desktop(), 'kde')
            self.assertEqual(runtime.desktop_proxy_info(), {'supported': True, 'desktop': 'kde', 'reason': ''})
            adapter, ops = runtime.native()
            self.assertIs(adapter, kde.KDE)
            self.assertTrue(ops.write_supported)
            manager = runtime.configured(None)
            self.assertIsNotNone(manager)
            self.addCleanup(manager.close)
            self.assertTrue(manager.status()['available'])
            with patch.dict(os.environ, PROXY_WORKBENCH_SYSTEM_PROXY='0'):
                self.assertIsNone(runtime.configured(None))
                self.assertFalse(ops.compare_exchange(ops.read(), kde.KDE.target(PORT)))

    def test_xfce_and_lxqt_report_no_common_system_proxy(self):
        for name, expected in (('XFCE', 'xfce'), ('ubuntu:XFCE', 'xfce'), ('LXQt', 'lxqt')):
            with self.subTest(desktop=name), patch.dict(os.environ, XDG_CURRENT_DESKTOP=name):
                self.assertEqual(runtime.linux_desktop(), expected)
                self.assertEqual(runtime.desktop_proxy_info(), {
                    'supported': False, 'desktop': expected, 'reason': 'desktop_no_system_proxy',
                })
                self.assertIsNone(runtime.configured(None))
                with patch.dict(os.environ, PROXY_WORKBENCH_SYSTEM_PROXY='1'):
                    manager = runtime.configured(None)
                    self.addCleanup(manager.close)
                    status = manager.status()
                    self.assertFalse(status['available'])
                    self.assertEqual(status['code'], 'desktop_no_system_proxy')


@unittest.skipUnless(os.name == 'posix', 'POSIX permissions')
class LinuxPowerCutRecoveryTests(unittest.TestCase):
    def setUp(self):
        if os.getuid() == 0:
            self.skipTest('Must run as a non-root user')
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.config = self.home / '.config'
        self.config.mkdir(mode=0o700)
        self.folder = self.home / '.proxy-workbench' / 'system-proxy'
        self.entry = self.config / 'autostart' / runtime.LINUX_RECOVERY_DESKTOP
        self.uid = os.getuid()
        env = {
            'HOME': str(self.home),
            'XDG_CURRENT_DESKTOP': 'X-Cinnamon',
            'DBUS_SESSION_BUS_ADDRESS': f'unix:path=/run/user/{self.uid}/bus',
            'XDG_CONFIG_DIRS': str(self.home / 'system'),
        }
        self.enterContext(patch.dict(os.environ, env, clear=True))
        self.enterContext(patch('pwd.getpwuid', return_value=SimpleNamespace(pw_dir=str(self.home))))
        self.enterContext(patch.object(gnome, 'sys', SimpleNamespace(platform='linux')))
        self.enterContext(patch.object(runtime, 'sys', SimpleNamespace(platform='linux')))
        self.enterContext(patch.object(runtime, 'default_dir', return_value=self.folder))

    def test_autostart_entry_created_while_active_and_removed_on_stop(self):
        path = self.config / 'kioslaverc'
        path.write_bytes(b'[Proxy Settings]\nProxyType=0\n')
        seen = []
        with patch.dict(os.environ, XDG_CURRENT_DESKTOP='KDE'):
            switch = sp.Switch(self.folder, *runtime.native())

            def on_active():
                self.assertTrue(self.entry.is_file())
                self.assertEqual(stat.S_IMODE(self.entry.stat().st_mode), 0o600)
                text = self.entry.read_text(encoding='utf-8')
                self.assertIn(runtime.LINUX_RECOVERY_MARKER, text)
                self.assertIn('Exec=', text)
                self.assertIn('--restore-after-power-loss', text)
                seen.append(text)

            switch.run(PORT, stop=Stop(), probe=lambda p: HEALTHY, confirmed=True, on_active=on_active)
        self.assertEqual(len(seen), 1)
        self.assertFalse(self.entry.exists())
        self.assertEqual(path.read_bytes(), b'[Proxy Settings]\nProxyType=0\n')

    def test_power_cut_restores_kde_even_without_xdg_current_desktop(self):
        path = self.config / 'kioslaverc'
        original = b'[Proxy Settings]\nProxyType=0\nNoProxyFor=internal.invalid\n'
        path.write_bytes(original)
        with patch.dict(os.environ, XDG_CURRENT_DESKTOP='KDE'):
            switch = sp.Switch(self.folder, *runtime.native())
            with switch._guard():
                initial = switch.operations.read()
                record = switch._record(initial, PORT, watch=hashlib.sha256(b'k').hexdigest())
                switch._save(record)
                self.assertTrue(switch.operations.compare_exchange(initial, kde.KDE.target(PORT)))
            self.assertTrue(self.entry.is_file())
        with patch.dict(os.environ, {}, clear=True):
            os.environ['HOME'] = str(self.home)
            os.environ['XDG_CONFIG_DIRS'] = str(self.home / 'system')
            self.assertEqual(runtime.restore_after_power_loss(self.folder), 0)
        self.assertEqual(path.read_bytes(), original)
        self.assertFalse(switch.journal.exists())
        self.assertFalse(self.entry.exists())

    def test_power_cut_restores_gnome_even_without_xdg_current_desktop(self):
        store, gio = _gnome_store({'http.host': 'office.invalid', 'http.port': 8080})
        self.enterContext(patch.object(gnome, '_bindings', return_value=gio))
        switch = sp.Switch(self.folder, *runtime.native())
        with switch._guard():
            initial = switch.operations.read()
            record = switch._record(initial, PORT, watch=hashlib.sha256(b'g').hexdigest())
            switch._save(record)
            self.assertTrue(switch.operations.compare_exchange(initial, gnome.DesktopGNOME.target(PORT)))
        self.assertTrue(self.entry.is_file())
        with patch.dict(os.environ, {
            'HOME': str(self.home),
            'DBUS_SESSION_BUS_ADDRESS': f'unix:path=/run/user/{self.uid}/bus',
        }, clear=True):
            self.assertEqual(runtime.restore_after_power_loss(self.folder), 0)
        self.assertEqual(store.user, {'http.host': 'office.invalid', 'http.port': 8080})
        self.assertFalse(switch.journal.exists())
        self.assertFalse(self.entry.exists())

    def test_power_cut_leaves_foreign_proxy_untouched_and_removes_entry(self):
        path = self.config / 'kioslaverc'
        path.write_bytes(b'[Proxy Settings]\nProxyType=0\n')
        foreign = b'[Proxy Settings]\nProxyType=1\nhttpProxy=http://127.0.0.1:9999\nhttpsProxy=http://127.0.0.1:9999\n'
        with patch.dict(os.environ, XDG_CURRENT_DESKTOP='KDE'):
            switch = sp.Switch(self.folder, *runtime.native())
            with switch._guard():
                initial = switch.operations.read()
                record = switch._record(initial, PORT, watch=hashlib.sha256(b'f').hexdigest())
                switch._save(record)
                self.assertTrue(switch.operations.compare_exchange(initial, kde.KDE.target(PORT)))
            path.write_bytes(foreign)
            self.assertEqual(runtime.restore_after_power_loss(self.folder), 0)
        self.assertEqual(path.read_bytes(), foreign)
        self.assertTrue(switch.journal.exists())
        self.assertFalse(self.entry.exists())

    def test_live_lock_skips_recovery_and_keeps_autostart_entry(self):
        path = self.config / 'kioslaverc'
        path.write_bytes(b'[Proxy Settings]\nProxyType=0\n')
        with patch.dict(os.environ, XDG_CURRENT_DESKTOP='KDE'):
            switch = sp.Switch(self.folder, *runtime.native())
            with switch._guard():
                initial = switch.operations.read()
                record = switch._record(initial, PORT, watch=hashlib.sha256(b'l').hexdigest())
                switch._save(record)
                self.assertTrue(switch.operations.compare_exchange(initial, kde.KDE.target(PORT)))
                # Lock is still held by a live session.
                self.assertEqual(runtime.restore_after_power_loss(self.folder), 0)
                self.assertTrue(self.entry.exists())
                self.assertIn(b'ProxyType=1', path.read_bytes())

    def test_symlink_and_foreign_autostart_entries_are_not_touched(self):
        autostart = self.config / 'autostart'
        autostart.mkdir(mode=0o700)
        target = self.home / 'keep.txt'
        target.write_text('keep', encoding='utf-8')
        self.entry.symlink_to(target)
        self.assertIsNone(runtime.arm_linux_recovery())
        self.assertFalse(runtime.disarm_linux_recovery())
        self.assertTrue(self.entry.is_symlink())
        self.assertEqual(target.read_text(encoding='utf-8'), 'keep')

        self.entry.unlink()
        self.entry.write_text('[Desktop Entry]\nName=Foreign\nExec=/bin/true\n', encoding='utf-8')
        self.assertIsNone(runtime.arm_linux_recovery())
        self.assertFalse(runtime.disarm_linux_recovery())
        self.assertIn('Foreign', self.entry.read_text(encoding='utf-8'))

    def test_source_checkout_writes_path_and_quotes_special_chars(self):
        with patch.dict(os.environ, XDG_CURRENT_DESKTOP='X-Cinnamon'):
            entry = runtime.arm_linux_recovery()
            self.assertIsNotNone(entry)
            text = entry.read_text(encoding='utf-8')
            repo_root = str(Path(runtime.__file__).resolve().parents[2]).replace('\\', '\\\\')
            self.assertIn(f'Path={repo_root}\n', text)
        self.assertEqual(runtime._desktop_quote('/a/b"c$d`e\\f%g'), r'"/a/b\\"c\\$d\\`e\\\\f%%g"')

    def test_missing_journal_dir_is_not_created_and_disarms_entry(self):
        entry = runtime.arm_linux_recovery()
        self.assertIsNotNone(entry)
        missing = self.home / 'never-created' / 'system-proxy'
        self.assertEqual(runtime.restore_after_power_loss(missing), 0)
        self.assertFalse(missing.exists())
        self.assertFalse(entry.exists())

    def test_manager_recover_retire_removes_stale_autostart_entry(self):
        path = self.config / 'kioslaverc'
        original = b'[Proxy Settings]\nProxyType=0\n'
        path.write_bytes(original)
        with patch.dict(os.environ, XDG_CURRENT_DESKTOP='KDE'):
            switch = sp.Switch(self.folder, *runtime.native())
            with switch._guard():
                initial = switch.operations.read()
                record = switch._record(initial, PORT, watch=hashlib.sha256(b'r').hexdigest())
                switch._save(record)
            entry = runtime.arm_linux_recovery()
            self.assertTrue(entry.is_file())
            manager = runtime.Manager(None, self.folder, *runtime.native(), enabled=True)
            self.addCleanup(manager.close)
            manager._work(None, None)
        self.assertFalse(switch.journal.exists())
        self.assertFalse(entry.exists())

    def test_transient_recovery_error_preserves_autostart_entry(self):
        store, gio = _gnome_store({'http.host': 'office.invalid', 'http.port': 8080})
        self.enterContext(patch.object(gnome, '_bindings', return_value=gio))
        switch = sp.Switch(self.folder, *runtime.native())
        with switch._guard():
            initial = switch.operations.read()
            record = switch._record(initial, PORT, watch=hashlib.sha256(b't').hexdigest())
            switch._save(record)
            self.assertTrue(switch.operations.compare_exchange(initial, gnome.DesktopGNOME.target(PORT)))
        self.assertTrue(self.entry.is_file())
        # Transient read_failed must keep the one-time autostart entry for the next attempt.
        with patch.object(gnome.DesktopOperations, 'read', side_effect=sp.ProxyError('read_failed')):
            self.assertEqual(runtime.restore_after_power_loss(self.folder), 0)
        self.assertTrue(switch.journal.exists())
        self.assertTrue(self.entry.exists())
        # Transient gnome_unavailable (e.g. D-Bus not ready yet) must also keep the entry.
        with patch.dict(os.environ, {'HOME': str(self.home)}, clear=True):
            real_lstat = Path.lstat

            def no_bus_lstat(path_self):
                if str(path_self) == f'/run/user/{self.uid}/bus':
                    raise FileNotFoundError(str(path_self))
                return real_lstat(path_self)

            with patch.object(Path, 'lstat', no_bus_lstat):
                self.assertEqual(runtime.restore_after_power_loss(self.folder), 0)
        self.assertTrue(switch.journal.exists())
        self.assertTrue(self.entry.exists())
        # When /run/user/{uid}/bus exists without DBUS_SESSION_BUS_ADDRESS, recovery sets it temporarily and succeeds.
        fake_bus_stat = SimpleNamespace(st_mode=stat.S_IFSOCK | 0o600, st_uid=self.uid)
        real_lstat = Path.lstat

        def bus_lstat(path_self):
            if str(path_self) == f'/run/user/{self.uid}/bus':
                return fake_bus_stat
            return real_lstat(path_self)

        with (
            patch.dict(os.environ, {'HOME': str(self.home)}, clear=True),
            patch.object(Path, 'lstat', bus_lstat),
        ):
            self.assertEqual(runtime.restore_after_power_loss(self.folder), 0)
            self.assertNotIn('DBUS_SESSION_BUS_ADDRESS', os.environ)
        self.assertEqual(store.user, {'http.host': 'office.invalid', 'http.port': 8080})
        self.assertFalse(switch.journal.exists())
        self.assertFalse(self.entry.exists())

    def test_terminal_recovery_error_disarms_autostart_entry(self):
        path = self.config / 'kioslaverc'
        path.write_bytes(b'[Proxy Settings]\nProxyType=0\n')
        with patch.dict(os.environ, XDG_CURRENT_DESKTOP='KDE'):
            switch = sp.Switch(self.folder, *runtime.native())
            with switch._guard():
                initial = switch.operations.read()
                record = switch._record(initial, PORT, watch=hashlib.sha256(b'e').hexdigest())
                switch._save(record)
                self.assertTrue(switch.operations.compare_exchange(initial, kde.KDE.target(PORT)))
            with patch.object(switch, '_restore', side_effect=sp.ProxyError('settings_changed')):
                with patch.object(sp, 'Switch', return_value=switch):
                    self.assertEqual(runtime.restore_after_power_loss(self.folder), 0)
        self.assertTrue(switch.journal.exists())
        self.assertFalse(self.entry.exists())

    def test_manager_work_disarms_stale_entry_when_run_fails_before_commit(self):
        entry = runtime.arm_linux_recovery()
        self.assertTrue(entry.is_file())
        with patch.dict(os.environ, XDG_CURRENT_DESKTOP='KDE'):
            ops = kde.Operations()
            path = self.config / 'kioslaverc'
            path.write_bytes(b'[Proxy Settings]\nProxyType=0\n')
            manager = runtime.Manager(None, self.folder, kde.KDE, ops, enabled=True)
            self.addCleanup(manager.close)
            choice = SimpleNamespace(port=PORT, personal=True, probe=lambda p: None)
            manager._work(choice, None)
        self.assertFalse(entry.exists())

    def test_command_operations_does_not_arm_when_gdbus_missing(self):
        ops = gnome.CommandOperations()
        expected = sp.Snapshot(f'gnome-dconf:{self.uid}:{self.home}', {}, False, False, False, False)
        with (
            patch.object(ops, '_may_write', return_value=True),
            patch.object(gnome.shutil, 'which', return_value=None),
        ):
            with self.assertRaisesRegex(sp.ProxyError, 'gsettings_unavailable'):
                ops.compare_exchange(expected, gnome.DesktopGNOME.target(PORT))
        self.assertFalse(self.entry.exists())


if __name__ == '__main__':
    unittest.main()

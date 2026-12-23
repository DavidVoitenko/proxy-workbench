"""Offline GNOME AppImage contract. No native libraries, bus or profile access."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.desktop import linux_events as desktop_linux_events
from proxy_workbench.desktop.updates import portable_profile
from proxy_workbench.network import system_proxy_gnome
from tests.support.offline_guard import offline_network


PACKAGING = Path(__file__).resolve().parents[2] / 'packaging'
with patch.object(sys, 'path', [str(PACKAGING), *sys.path]):
    import build_linux_appimage as builder
    import linux_portable as launcher
    import verify_portable_linux as verifier


@unittest.skipUnless(os.name == 'posix', 'Linux launcher')
class GnomeImageTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(offline_network())

    def test_only_opt_in_freezes_desktop_and_requires_probe(self):
        def stage(payload):
            (payload / 'packaging').mkdir(parents=True)
            (payload / 'packaging/linux_portable.py').write_bytes((PACKAGING / 'linux_portable.py').read_bytes())
            (payload / 'LICENSE').touch()
            return {}

        def freeze(command, **kwargs):
            binary = Path(command[command.index('--distpath') + 1]) / 'proxy-workbench'
            binary.write_bytes(b'\x7fELF\x02\x01\x01' + bytes(11) + b'\x3e\x00')

        with (patch.object(builder, 'freezer_available', return_value=True),
              patch.object(builder.source, 'build', side_effect=stage),
              patch.object(builder, 'check_dependencies'), patch.object(builder, '_metadata'),
              patch.object(builder.pack_core, 'pack') as component,
              patch.object(builder, 'check_gnome_build') as preflight,
              patch.object(builder.notices, 'appimage', return_value='notices') as notices,
              patch.object(builder.subprocess, 'run', side_effect=freeze) as run,
              patch.object(builder, 'verify_gnome', side_effect=ValueError('missing typelib')) as probe):
            normal = builder.frozen_appdir(self.base / 'default', self.base, 'x86_64')
            component.assert_called_once_with('linux-amd64', self.base / 'default/usr/bin')
            self.assertNotIn('flavor', normal)
            self.assertTrue(notices.call_args.kwargs['strict'])     # Only the trial build may have parts that nobody knows.
            self.assertEqual((self.base / 'default/usr/share/licenses/proxy-workbench/THIRD_PARTY_NOTICES.txt').read_text(), 'notices')
            self.assertNotIn('gi.repository.Gio', run.call_args.args[0])
            probe.assert_not_called()
            preflight.assert_not_called()
            folder = self.base / 'gnome'
            with self.assertRaisesRegex(ValueError, 'missing typelib'):
                builder.frozen_appdir(folder, self.base / 'stage', 'x86_64', gnome=True)
            preflight.assert_called_once_with()
            probe.assert_called_once_with(folder)
            command = run.call_args.args[0]
            self.assertIn('GNOME_FLAVOR = True', command[-1].read_text())
            for module in ('gi', 'gi._gi', 'gi.repository.GLib', 'gi.repository.GObject',
                           'gi.repository.Gio', 'proxy_workbench.desktop.linux_events',
                           'proxy_workbench.network.system_proxy_gnome'):
                self.assertEqual(command[command.index(module) - 1], '--hidden-import')

    def test_check_refuses_unprepared_linux(self):
        output = io.StringIO()
        with (patch.object(sys, 'argv', ['builder', '--gnome', '--check']),
              patch.object(sys, 'platform', 'linux'), patch.object(os, 'geteuid', return_value=1000),
              patch.object(builder, 'freezer_available', return_value=True),
              patch.object(builder.shutil, 'which', side_effect=lambda n: None if n == 'glib-compile-schemas' else n),
              redirect_stdout(output)):
            self.assertEqual(builder.main(), 1)
        report = json.loads(output.getvalue())
        self.assertFalse(report['ready'])
        self.assertIn('glib-compile-schemas', report['gnome_error'])

    def test_empty_or_misleading_report_cannot_pass(self):
        for report in ({'ok': True}, {'frozen': True, 'checked': ['Gio.Settings']},
                       {'failed': 'private/path'}, None):
            with (patch.object(subprocess, 'run', return_value=SimpleNamespace(
                    returncode=0, stdout=json.dumps(report))) as run,
                  self.assertRaisesRegex(ValueError, 'incomplete probe')):
                verifier.verify_gnome(self.base)
            self.assertEqual(run.call_args.args[0], [self.base / 'AppRun', '--check-gnome'])
            env = run.call_args.kwargs['env']
            self.assertEqual(env['GSETTINGS_BACKEND'], 'memory')
            self.assertEqual(env['DBUS_SYSTEM_BUS_ADDRESS'], 'disabled:')
            self.assertNotIn('XDG_CONFIG_HOME', env)

    def fake_desktop(self):
        glib, gio = Mock(), Mock()
        source = gio.SettingsSchemaSource.new_from_directory.return_value

        def lookup(name, recursive):
            self.assertFalse(recursive)
            child = name.removeprefix('org.gnome.system.proxy').lstrip('.')
            schema = Mock()
            schema.get_path.return_value = '/system/proxy/' + (child + '/' if child else '')
            schema.list_children.return_value = ('http', 'https', 'ftp', 'socks')
            return schema

        source.lookup.side_effect = lookup
        repo = Mock()
        repo.get_typelib_path.side_effect = lambda name: str(self.base / 'gi_typelibs' / (name + '-2.0.typelib'))
        for name in ('gio', 'glib', 'gobject'):
            (self.base / f'lib{name}-2.0.so.0').touch()
        gi = SimpleNamespace(__version__='3.0', _gi=SimpleNamespace(__file__=str(self.base / 'gi/_gi.so')),
                             Repository=SimpleNamespace(get_default=lambda: repo), require_version=Mock())
        modules = {'gi': gi, 'gi.repository': SimpleNamespace(Gio=gio, GLib=glib),
                   'gi.repository.GLib': glib, 'gi.repository.Gio': gio, 'gi.repository.GObject': Mock()}
        self.enterContext(patch.dict(sys.modules, modules))
        self.enterContext(patch.object(sys, 'frozen', True, create=True))
        self.enterContext(patch.object(sys, '_MEIPASS', str(self.base), create=True))
        self.enterContext(patch.object(sys, 'executable', str(self.base / 'usr/bin/proxy-workbench')))
        self.enterContext(patch.object(launcher, 'GNOME_FLAVOR', True))
        self.enterContext(patch.object(os, 'geteuid', return_value=1000))
        self.enterContext(patch.dict(os.environ, {'APPDIR': str(self.base),
                          'GIO_MODULE_DIR': str(self.base / 'gio_modules')}, clear=True))
        return glib, gio, repo

    def probe(self, expected):
        output = io.StringIO()
        with (patch.object(os, 'umask'), patch.object(Path, 'is_socket', return_value=False),
              patch.object(portable_profile, 'prepare') as prepare, redirect_stdout(output)):
            self.assertEqual(launcher.main(['--check-gnome']), expected)
        prepare.assert_not_called()
        return json.loads(output.getvalue())

    def test_frozen_probe_checks_real_adapter_entry_points_without_using_them(self):
        _, gio, repo = self.fake_desktop()
        with (patch('ctypes.CDLL') as load, patch.object(desktop_linux_events.LinuxEvents, 'start') as start,
              patch.object(system_proxy_gnome.DesktopOperations, 'read') as read):
            report = self.probe(0)
            self.assertFalse(report['system_bus_socket'])
            self.assertIn('Gio.DBus', report['checked'])
            self.assertIn('org.gnome.system.proxy', report['checked'])
            load.assert_called_once_with(str(self.base / 'gio_modules/libdconfsettings.so'))
            load.side_effect = OSError('private/path')
            failed = self.probe(1)
            self.assertEqual(failed['failed'], 'libdconfsettings.so')
            self.assertNotIn('private/path', str(failed))
            gio.SettingsSchemaSource.new_from_directory.return_value.lookup.side_effect = None
            gio.SettingsSchemaSource.new_from_directory.return_value.lookup.return_value = None
            self.assertEqual(self.probe(1)['failed'], 'org.gnome.system.proxy')
            repo.get_typelib_path.side_effect = lambda name: '/host/' + name + '-2.0.typelib'
            self.assertEqual(self.probe(1)['failed'], 'GLib-2.0')
            start.assert_not_called()
            read.assert_not_called()
            gio.DBusConnection.new_for_address_sync.assert_not_called()
            gio.Settings.new_full.assert_not_called()

    def test_login_and_watcher_use_same_glib_directory_only_for_default_session(self):
        glib, _, _ = self.fake_desktop()
        glib.get_user_config_dir.side_effect = lambda: os.environ['XDG_CONFIG_HOME']
        os.environ.update(HOME='/home/test', XDG_CURRENT_DESKTOP='GNOME', XDG_RUNTIME_DIR='/run/user/1000',
                          DBUS_SESSION_BUS_ADDRESS='unix:path=/run/user/1000/bus')
        with (patch.object(sys, 'platform', 'linux'), patch.object(os, 'getuid', return_value=1000),
              patch('pwd.getpwuid', return_value=SimpleNamespace(pw_dir='/home/test'))):
            self.assertEqual(launcher._gnome_config(self.base, False)[1], '/home/test/.config')
            self.assertNotIn('XDG_CONFIG_HOME', os.environ)
            os.environ['XDG_CONFIG_HOME'] = '/custom'
            self.assertIsNone(launcher._gnome_config(self.base, False))
            home = self.base / 'data/home'
            os.environ.update(HOME=str(home), XDG_CONFIG_HOME=str(home / '.config'))
            self.assertIsNone(launcher._gnome_config(self.base, False))
            self.assertEqual(launcher._gnome_config(self.base, True)[1], '/home/test/.config')
            self.assertEqual(os.environ['XDG_CONFIG_HOME'], str(home / '.config'))
            os.environ['DBUS_SESSION_BUS_ADDRESS'] = 'disabled:'
            self.assertIsNone(launcher._gnome_config(self.base, True))

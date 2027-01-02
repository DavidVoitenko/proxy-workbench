"""The proxy of more Linux desktops, and the way back after a power cut: one entry at the next login."""
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.desktop import host
from proxy_workbench.desktop.updates import portable_profile
from proxy_workbench.network import linux_next_login as login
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


@unittest.skipUnless(os.name == 'posix' and os.getuid(), 'an ordinary POSIX account')
class Case(unittest.TestCase):
    """A home folder with both kinds of settings. Nothing outside of it is read or written."""

    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.config, self.data = self.home / '.config', self.home / 'My data'
        self.config.mkdir(mode=0o700)
        self.records = self.home / '.proxy-workbench/system-proxy'
        self.kde, self.entry = self.config / 'kioslaverc', self.config / 'autostart' / login.NAME
        self.user = SimpleNamespace(pw_dir=str(self.home), pw_uid=os.getuid(), pw_name='person')
        linux = SimpleNamespace(platform='linux', executable='/opt/a b/$python', argv=[], byteorder='little')
        self.enterContext(patch.dict(os.environ, {
            'HOME': str(self.home), 'XDG_CURRENT_DESKTOP': 'KDE', 'XDG_CONFIG_DIRS': str(self.home / 'system'),
            'DBUS_SESSION_BUS_ADDRESS': f'unix:path=/run/user/{os.getuid()}/bus'}, clear=True))
        self.store, gio = _gnome_store()
        for change in (patch('pwd.getpwuid', return_value=self.user), patch.object(gnome, 'sys', linux),
                       patch.object(runtime, 'sys', linux), patch.object(login, 'sys', linux),
                       patch.object(gnome, '_bindings', return_value=gio),
                       patch.object(host, 'resolve_layout', return_value=SimpleNamespace(data=self.data)),
                       patch.dict(portable_profile.login, clear=True)):
            self.enterContext(change)

    def desktop(self, name):
        os.environ['XDG_CURRENT_DESKTOP'] = name
        return sp.Switch(self.records, *runtime.native())

    def run_session(self, switch, look=lambda: None):
        switch.run(PORT, stop=Stop(), probe=lambda port: HEALTHY, confirmed=True, on_active=look)

    def power_cut(self, name):
        """What is left on the disk when everything ends at once."""
        switch = self.desktop(name)
        with switch._guard():
            before = switch.operations.read()
            switch._save(switch._record(before, PORT))
            self.assertTrue(switch.operations.compare_exchange(before, switch.adapter.target(PORT)))
        return switch

    def sign_in(self, desktop=None):
        """The session of the desktop starts the entry with the variables of the login and nothing of ours."""
        if desktop is not None:
            os.environ['XDG_CURRENT_DESKTOP'] = desktop
        return login.main([login.ARGUMENT, '--data', str(self.data)])

    def wish(self, **saved):
        folder = self.data / 'unblock'
        folder.mkdir(parents=True, exist_ok=True)
        (folder / 'service.json').write_text(json.dumps(saved), encoding='utf-8')
        (folder / 'service.json').chmod(0o600)


class Desktops(Case):
    def test_every_desktop_with_the_settings_of_gnome(self):
        """The names that these sessions really have. Firefox reads the same settings on all of them."""
        own = {'http.host': 'office.invalid', 'http.port': 8080}
        for name, everybody in (('GNOME', True), ('ubuntu:GNOME', True), ('zorin:GNOME', True), ('X-Cinnamon', True), ('Pantheon', True),
                                ('Unity:Unity7:ubuntu', True), ('Budgie:GNOME', True), ('COSMIC', True), ('Budgie', False),
                                ('MATE', False), ('XFCE', False), ('LXQt', False), ('sway', False)):
            with self.subTest(name):
                self.store.user = dict(own)
                switch, seen = self.desktop(name), []
                self.assertIs(switch.adapter, gnome.DesktopGNOME)
                self.assertTrue(switch.operations.write_supported)
                # The page of the found proxies speaks of the whole computer, and offers that only where it is true.
                self.assertEqual((runtime.all_browsers(), runtime.configured(None) is not None), (everybody, everybody))
                self.run_session(switch, lambda: seen.append(dict(self.store.user)))
                self.assertEqual(seen[0]['mode'], 'manual')
                self.assertEqual((self.store.user, switch.journal.exists(), self.entry.exists()), (own, False, False))

        with patch.dict(os.environ, XDG_CURRENT_DESKTOP='MATE', DESKTOP_SESSION='mate'):
            self.assertTrue(runtime.all_browsers())

    def test_plasma_needs_no_variable_any_more_and_zero_still_turns_it_off(self):
        switch = self.desktop('KDE')
        self.assertIs(switch.adapter, kde.KDEAndFirefox)
        manager = runtime.configured(None)
        self.addCleanup(manager.close)
        self.assertTrue(manager.status()['available'])
        os.environ['PROXY_WORKBENCH_SYSTEM_PROXY'] = '0'
        self.assertIsNone(runtime.configured(None))
        self.assertFalse(switch.operations.compare_exchange(switch.operations.read(), switch.adapter.target(PORT)))
        self.assertEqual((self.kde.exists(), self.store.user), (False, {}))

    def test_a_computer_without_a_screen_is_left_alone(self):
        self.assertFalse(self.desktop('').operations.write_supported)
        self.assertIsNone(runtime.configured(None))
        os.environ['DISPLAY'] = ':0'        # A bare window manager has no name.
        self.assertTrue(self.desktop('').operations.write_supported)

    def test_a_folder_that_the_group_of_one_person_may_write(self):
        """Ubuntu and its relatives give every person a group of the same name, and new folders are open to it."""
        self.config.chmod(0o775)
        group = SimpleNamespace(gr_name='person', gr_mem=[])
        with patch('grp.getgrgid', return_value=group):
            self.run_session(self.desktop('KDE'), lambda: self.assertTrue(self.entry.is_file()))
            group.gr_mem = ['person', 'somebody']
            self.assertFalse(kde.Operations().write_supported)
            group.gr_mem, group.gr_name = [], 'users'
            self.assertFalse(kde.Operations().write_supported)
        self.config.chmod(0o777)
        self.assertFalse(kde.Operations().write_supported)


class PlasmaAndFirefox(Case):
    """Firefox does not read the settings of KDE. Both places belong to one session and one record."""

    def look(self):
        return b'ProxyType=1' in (self.kde.read_bytes() if self.kde.exists() else b''), self.store.user.get('mode', 'none') == 'manual'

    def test_both_get_the_route_and_lose_it_together(self):
        own = {'http.host': 'office.invalid', 'http.port': 8080}
        self.store.user, seen = dict(own), []
        self.run_session(self.desktop('KDE'), lambda: seen.append(self.look()))
        self.assertEqual((seen, self.look(), self.store.user), ([(True, True)], (False, False), own))

    def test_a_proxy_of_his_own_in_firefox_stays_and_plasma_works_alone(self):
        for own in ({'mode': 'manual', 'http.host': 'office.invalid', 'http.port': 3128, 'https.host': 'office.invalid', 'https.port': 3128},
                    {'autoconfig-url': 'http://office.invalid/proxy.pac'}):
            self.store.user, seen = dict(own), []
            switch = self.desktop('KDE')
            self.assertIs(switch.adapter, kde.KDE)
            self.run_session(switch, lambda: seen.append(self.look()[0]))
            self.assertEqual((seen, self.store.user, self.look()[0]), ([True], own, False))

    def test_a_power_cut_between_the_two(self):
        for left in ((True, False), (False, True), (True, True)):
            with self.subTest(left):
                self.power_cut('KDE')
                if not left[0]:
                    self.kde.unlink()
                if not left[1]:
                    self.store.user = {}
                self.assertEqual(self.look(), left)
                self.assertEqual(self.sign_in(), 0)
                self.assertEqual((self.look(), self.entry.exists()), ((False, False), False))

    def test_a_record_of_an_older_version(self):
        """4.7 knew only the settings of KDE, and only when somebody had asked for them."""
        switch = sp.Switch(self.records, kde.KDE, kde.Operations())
        with switch._guard():
            before = switch.operations.read()
            switch._save(switch._record(before, PORT))
            self.assertTrue(switch.operations.compare_exchange(before, kde.KDE.target(PORT)))
        self.assertEqual(self.sign_in(), 0)
        self.assertEqual((self.look(), switch.journal.exists()), ((False, False), False))

    def test_when_somebody_changes_one_of_them_the_other_comes_back(self):
        foreign = b'[Proxy Settings]\nProxyType=1\nhttpProxy=http://10.0.0.1:80\n'
        switch = self.power_cut('KDE')
        self.kde.write_bytes(foreign)
        self.assertEqual(self.sign_in(), 1)
        self.assertEqual((self.kde.read_bytes(), self.store.user, switch.journal.exists()), (foreign, {}, True))
        self.kde.unlink()
        switch.journal.unlink()
        own = {'mode': 'manual', 'http.host': 'office.invalid', 'http.port': 3128, 'https.host': 'office.invalid', 'https.port': 3128}
        switch = self.power_cut('KDE')
        self.store.user = dict(own)
        self.assertEqual(self.sign_in(), 0)
        self.assertEqual((self.kde.exists(), self.store.user, switch.journal.exists()), (False, own, False))

    def test_a_change_during_the_session_ends_it(self):
        def change():
            self.store.user = {}
        switch, stop = self.desktop('KDE'), Stop()
        stop.wait = lambda seconds: False
        with self.assertRaisesRegex(sp.ProxyError, 'settings_changed'):
            switch.run(PORT, stop=stop, probe=lambda port: HEALTHY, confirmed=True, on_active=change)
        self.assertEqual((self.look(), switch.journal.exists()), ((False, False), False))

    def test_firefox_refuses_to_change(self):
        switch = self.desktop('KDE')
        with patch.object(gnome.DesktopOperations, 'compare_exchange', return_value=False), self.assertRaises(sp.ProxyError):
            self.run_session(switch)
        self.assertEqual((self.look(), switch.journal.exists()), ((False, False), False))


class Entry(Case):
    def test_it_is_there_exactly_as_long_as_the_record(self):
        for name in ('KDE', 'X-Cinnamon'):
            with self.subTest(name):
                seen = []
                self.run_session(self.desktop(name), lambda: seen.append(self.entry.read_text(encoding='utf-8')))
                self.assertIn(login.MARK + '\n', seen[0])
                self.assertFalse(self.entry.exists())
        self.assertEqual([item.name for item in self.entry.parent.iterdir()], [])

    def test_the_line_survives_the_rules_of_desktop_files(self):
        """Read back like a desktop does: first the escapes of the file, then the quotes of a command, then the field codes."""
        self.data = self.home / 'My "data" $x `y` 100% \\ z'
        login.keep(self.data)
        line = next(line for line in self.entry.read_text(encoding='utf-8').splitlines() if line.startswith('Exec='))
        quoted = re.findall(r'"((?:[^"\\]|\\.)*)"', line[5:].replace('\\\\', '\\'))
        command = [re.sub(r'\\(.)', r'\1', part).replace('%%', '%') for part in quoted]
        self.assertEqual(command, ['env', '/opt/a b/$python', '-P', login.__file__, login.ARGUMENT, '--data', str(self.data)])
        self.assertEqual(stat.S_IMODE(self.entry.stat().st_mode), 0o600)

    def test_the_line_of_each_kind_of_copy(self):
        folder = self.home / 'folder'
        (folder / 'usr/bin').mkdir(parents=True)
        program = str(folder / 'usr/bin/proxy-workbench')
        rest = (login.ARGUMENT, '--data', str(self.data))
        with patch.object(host, 'frozen', return_value=True), patch.object(login.sys, 'executable', program):
            with patch.dict(os.environ, APPDIR=str(folder)):        # An installed package has no AppRun.
                self.assertEqual(login.command(), (program, *rest))
                (folder / 'AppRun').touch()
                self.assertEqual(login.command(), (str(folder / 'AppRun'), *rest))
                with patch.dict(os.environ, APPIMAGE='/a/Workbench.AppImage'):
                    self.assertEqual(login.command(), ('env', 'APPIMAGE_EXTRACT_AND_RUN=1', '/a/Workbench.AppImage', *rest))
        moved = self.home / 'portable/home'                         # A portable copy from the sources.
        with patch.dict(os.environ, HOME=str(moved), XDG_CONFIG_HOME=str(moved / '.config')):
            self.assertEqual(login.command()[:3], ('env', f'HOME={moved}', f'XDG_CONFIG_HOME={moved / ".config"}'))

    def test_the_file_starts_by_itself_and_needs_no_folder_around(self):
        """The real interpreter starts the real file, as at a login, far away from the program. There is no record."""
        start = ("import runpy, sys; sys.platform = 'linux'; sys.argv = sys.argv[1:]; sys.path[:] = [p for p in sys.path if 'site' not in p]; "
                 "runpy.run_path(sys.argv[0], run_name='__main__')")
        # The entry of a person who works here is out of reach: this is neither his folder nor the one of the copy.
        env = {'HOME': str(self.home), 'XDG_CONFIG_HOME': str(self.home / 'elsewhere'), 'PATH': os.environ.get('PATH', '/usr/bin:/bin')}
        for words, code in (([login.ARGUMENT, '--data', str(self.data)], 0), ([login.ARGUMENT, 'unknown'], 2)):
            done = subprocess.run([sys.executable, '-P', '-c', start, login.__file__, *words], env=env, cwd='/',
                                  capture_output=True, text=True, timeout=120)
            self.assertEqual((done.returncode, done.stderr), (code, ''))

    def test_an_entry_or_a_link_of_somebody_else_stays(self):
        self.entry.parent.mkdir(mode=0o700)
        other = self.home / 'notes.txt'
        other.write_text(login.MARK, encoding='utf-8')
        self.entry.symlink_to(other)
        self.run_session(self.desktop('KDE'))
        self.assertTrue(self.entry.is_symlink() and other.exists())
        self.entry.unlink()
        self.entry.write_text('[Desktop Entry]\nExec=/bin/true\n', encoding='utf-8')
        self.run_session(self.desktop('KDE'))
        self.assertIn('/bin/true', self.entry.read_text(encoding='utf-8'))

    def test_a_place_that_cannot_be_written_stops_nothing(self):
        (self.config / 'autostart').write_bytes(b'')
        seen = []
        self.run_session(self.desktop('KDE'), lambda: seen.append(self.kde.read_bytes()))
        self.assertIn(b'ProxyType=1', seen[0])
        self.assertFalse(self.kde.exists())

    def test_the_watching_process_of_an_appimage_takes_it_out_too(self):
        """That process has inherited the home of the profile. The entry lies in the one of the login."""
        from proxy_workbench.network.system_proxy_watch import _recover
        switch = self.power_cut('KDE')
        moved = self.home / 'x.AppImage.profile/data/home'
        inherited = dict(HOME=str(moved), XDG_CONFIG_HOME=str(moved / '.config'))
        portable_profile.login.update(inherited)
        with patch.dict(os.environ, inherited):
            self.assertEqual(_recover(sp.Switch(self.records, *runtime.native()), switch._load()), 0)
        self.assertFalse(self.entry.exists())


class SignIn(Case):
    def test_the_settings_come_back_and_the_entry_goes(self):
        original = b'[Proxy Settings]\nProxyType=0\nNoProxyFor=internal.invalid\n'
        self.kde.write_bytes(original)
        self.power_cut('KDE')
        self.assertIn(b'ProxyType=1', self.kde.read_bytes())
        self.assertTrue(self.entry.is_file())
        self.assertEqual(self.sign_in(), 0)
        self.assertEqual((self.kde.read_bytes(), self.entry.exists()), (original, False))
        self.assertEqual(self.sign_in(), 0)                 # Nothing is left to do.

    def test_another_desktop_this_time(self):
        self.store.user = {'http.host': 'office.invalid', 'http.port': 8080}
        self.power_cut('X-Cinnamon')
        self.assertEqual(self.sign_in('XFCE'), 0)
        self.assertEqual((self.store.user, self.entry.exists()), ({'http.host': 'office.invalid', 'http.port': 8080}, False))
        self.power_cut('KDE')
        self.assertEqual(self.sign_in(''), 0)
        self.assertFalse(self.kde.exists() or self.entry.exists())

    def test_another_program_has_the_settings_now(self):
        switch = self.power_cut('KDE')
        foreign = b'[Proxy Settings]\nProxyType=1\nhttpProxy=http://127.0.0.1:9999\nhttpsProxy=http://127.0.0.1:9999\n'
        self.kde.write_bytes(foreign)
        self.assertEqual(self.sign_in(), 1)
        self.assertEqual((self.kde.read_bytes(), self.entry.exists()), (foreign, False))
        self.assertTrue(switch.journal.exists())            # The application asks about it.

    def test_an_application_at_work_keeps_everything(self):
        switch = self.power_cut('KDE')
        with switch._guard(), patch('proxy_workbench.network.system_proxy_watch.time.sleep'):
            self.assertEqual(self.sign_in(), 1)
            self.assertTrue(self.entry.is_file() and switch.journal.exists())
            self.assertIn(b'ProxyType=1', self.kde.read_bytes())

    def test_a_moment_without_an_answer_is_no_last_word(self):
        self.power_cut('X-Cinnamon')
        with patch.object(gnome.DesktopOperations, 'read', side_effect=sp.ProxyError('gsettings_failed')), \
                patch('proxy_workbench.network.system_proxy.time.sleep'):
            self.assertEqual(self.sign_in(), 1)
        self.assertTrue(self.entry.is_file())
        self.assertEqual(self.sign_in(), 0)
        self.assertFalse(self.entry.exists())

    def test_whoever_wants_no_way_past_a_server_waits_for_the_application(self):
        for options, back in ((dict(hide_address=True), False), (dict(shield='two'), False), (dict(kill_switch=True), False), ({}, True)):
            with self.subTest(options):
                self.wish(wanted=True, options=options)
                switch = self.power_cut('KDE')
                self.assertEqual(self.sign_in(), 0 if back else 1)
                self.assertEqual(self.kde.exists(), not back)
                self.assertFalse(self.entry.exists())
                if not back:                                # A removed package must not leave a closed desktop.
                    self.assertEqual(login.main([login.ARGUMENT]), 0)
                self.assertFalse(switch.journal.exists() or self.kde.exists())

    def test_a_session_that_lets_nothing_past_has_no_entry(self):
        switch = self.desktop('KDE')
        switch.operations.closes = True
        self.run_session(switch, lambda: self.assertFalse(self.entry.exists()))

    def test_a_damaged_record_and_wrong_words(self):
        switch = self.power_cut('KDE')
        switch.journal.write_bytes(b'{}')
        self.assertEqual(self.sign_in(), 1)
        self.assertFalse(self.entry.exists())
        for argv in (['--data'], ['x'], ['--data', 'a', 'b']):
            self.assertEqual(login.main(argv), 2)
        with patch.object(login, 'sys', SimpleNamespace(platform='darwin', argv=[])):
            self.assertEqual(login.main([]), 2)


if __name__ == '__main__':
    unittest.main()

"""Desktop GNOME through a fake Gio tree. No system settings, network or native binaries."""
from contextlib import contextmanager, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.network import system_proxy as sp, system_proxy_gnome as gnome
from proxy_workbench.network import system_proxy_runtime as runtime, system_proxy_watch as watch
from tests.network.test_system_proxy import HEALTHY, PORT, Stop
from tests.network.test_system_proxy_runtime136 import wait


DEFAULTS = {'mode': 'none', 'http.host': '', 'http.port': 8080, 'https.host': '', 'https.port': 0,
            'http.use-authentication': False, 'ftp.host': '', 'socks.host': '', 'use-same-proxy': False,
            'autoconfig-url': ''}
TARGET = gnome.DesktopGNOME.target(PORT)


class Tree:
    def __init__(self, store, child='', pending=None):
        self.store, self.pending = store, pending
        self.prefix = child + '.' if child else ''
        self.props = SimpleNamespace(backend=SimpleNamespace(__gtype__=SimpleNamespace(name=store.backend)),
                                     path='/system/proxy/' + self.prefix.replace('.', '/'),
                                     settings_schema=self, delay_apply=pending is not None)

    def list_keys(self):
        keys = set(DEFAULTS) | {'ignore-hosts', 'http.authentication-password'}
        return [key[len(self.prefix):] for key in keys if key.startswith(self.prefix) and '.' not in key[len(self.prefix):]]

    def has_key(self, name):
        return self.prefix + name in DEFAULTS

    def get_id(self):
        return gnome._SCHEMA + ('.' + self.prefix[:-1] if self.prefix else '')

    def get_path(self):
        return self.props.path

    def list_children(self):
        return ('http', 'https', 'ftp', 'socks')

    def get_child(self, name):
        return Tree(self.store, name, self.pending)

    def delay(self):
        self.props.delay_apply = True
        self.pending = {}

    def is_writable(self, name):
        return self.prefix + name not in self.store.locked

    def get_value(self, name):
        key = self.prefix + name
        value = self.store.user.get(key, DEFAULTS[key])
        return SimpleNamespace(unpack=lambda: value)

    def get_user_value(self, name):
        if self.prefix + name in self.store.user:
            return self.get_value(name)

    def stage(self, name, value):
        key = self.prefix + name
        if key == self.store.fail:
            return False
        self.pending[key] = value
        if key == self.store.race:
            self.store.user[key] = 'foreign.invalid'
        return True

    set_boolean = set_int = set_string = stage

    def reset(self, name):
        self.stage(name, None)

    def get_has_unapplied(self):
        return bool(self.pending)

    def apply(self):
        values = {**self.store.user, **self.pending}
        self.store.user = {k: v for k, v in values.items() if v is not None}
        self.store.commits.append(self.store.user.copy())
        if self.store.partial:
            self.store.user.pop('https.host', None)
        if self.store.lost_reply:
            self.store.lost_reply = False
            raise OSError('private details')

    def revert(self):
        self.pending.clear()


class LinuxDesktop(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder = self.home / 'system-proxy'
        self.enterContext(patch.dict(os.environ, {'HOME': str(self.home), 'USERPROFILE': str(self.home),
                                                  'XDG_CURRENT_DESKTOP': 'ubuntu:GNOME',
                                                  'DBUS_SESSION_BUS_ADDRESS': 'unix:path=/run/user/1234/bus'},
                                     clear=True))
        for module in (gnome, runtime, watch):
            self.enterContext(patch.object(module, 'sys', SimpleNamespace(platform='linux')))
        # Patch IDs only at the native boundary so file guards still check
        # the real owner of the temporary directory.
        self.ids = SimpleNamespace(environ=os.environ, getuid=lambda: 1234, geteuid=lambda: 1234,
                                   getgid=lambda: 10, getegid=lambda: 10)
        self.enterContext(patch.object(gnome, 'os', self.ids))
        self.enterContext(patch.object(runtime, 'os', SimpleNamespace(environ=os.environ, name=os.name,
                                                                    getuid=getattr(os, 'getuid', None), geteuid=lambda: 1234)))
        self.enterContext(patch.object(runtime, 'default_dir', return_value=self.folder))
        self.initial = {'http.host': 'office.invalid', 'http.port': 8080, 'ignore-hosts': ['keep.invalid']}
        self.store = SimpleNamespace(user=self.initial.copy(), commits=[], locked=set(), fail=None,
                                     race=None, partial=False, lost_reply=False, backend='DConfSettingsBackend')
        source = SimpleNamespace(lookup=lambda *args: Tree(self.store))
        gio = SimpleNamespace(SettingsSchemaSource=SimpleNamespace(get_default=lambda: source),
                              Settings=SimpleNamespace(new_full=lambda *args: Tree(self.store), sync=lambda: None))
        self.bindings = self.enterContext(patch.object(gnome, '_bindings', return_value=gio))
        self.enterContext(patch.object(gnome, '_command', side_effect=AssertionError('unexpected command')))
        self.switch = sp.Switch(self.folder, *runtime.native())
        self.ops = self.switch.operations
        self.bindings.reset_mock()

    def session(self, **kw):
        self.switch.run(PORT, stop=Stop(), probe=lambda p: HEALTHY, confirmed=True, **kw)

    def test_shared_default_is_suspended_only_during_the_approved_session(self):
        with patch.dict(DEFAULTS, {'use-same-proxy': True}):
            for original in ({}, {'use-same-proxy': False}):
                self.store.user = dict(original)
                active = []
                self.session(on_active=lambda *args: active.append(dict(self.store.user)))
                self.assertEqual(active, [TARGET])
                self.assertEqual(self.store.user, original)

    def test_preview_and_availability(self):
        for platform in ('gnome', 'linux'):
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(sp.main(['--dry-run', '--platform', platform, '--port', str(PORT)]), 0)
            self.assertEqual(json.loads(out.getvalue().splitlines()[-1]), TARGET)
        self.bindings.assert_not_called()
        for key, value in (('XDG_CURRENT_DESKTOP', 'KDE'), ('GSETTINGS_BACKEND', 'memory'),
                           ('DBUS_SESSION_BUS_ADDRESS', 'unix:path=/run/user/999/bus'),
                           ('DCONF_PROFILE', 'foreign'), ('GSETTINGS_SCHEMA_DIR', '/tmp')):
            with patch.dict(os.environ, {key: value}):
                self.assertFalse(self.ops.write_supported)
        with patch.object(self.ids, 'geteuid', return_value=0):
            self.assertFalse(self.ops.write_supported)
        self.bindings.side_effect = ImportError
        with patch.object(gnome, '_command', side_effect=sp.ProxyError('gsettings_unavailable')):
            self.assertFalse(runtime.configured(None).status()['available'])

    def commands(self):
        """The programs of the system over the same store, in place of the bindings that an AppImage does not have."""
        self.bindings.side_effect = ImportError
        login, profile = self.home / 'login', self.home / 'Workbench.AppImage.profile/data/home'
        database = login / '.config/dconf/user'
        database.parent.mkdir(parents=True)
        database.write_bytes(b'0')
        self.asked, self.published = [], []
        defaults = DEFAULTS | {'use-same-proxy': True}

        def command(action, key, *args, env):
            self.asked.append(key)
            self.assertEqual((env['HOME'], 'XDG_CONFIG_HOME' in env, 'TMPDIR' in env), (str(login), False, False))
            self.assertNotIn('authentication-', key)
            if action == 'writable':
                return str(key not in self.store.locked).lower()
            value = self.store.user.get(key, defaults[key])
            return str(value).lower() if type(value) is bool else str(value) if type(value) is int else f"'{value}'"

        def publish(changes, env):
            self.published.append(changes)
            keys = {path.removeprefix('/system/proxy/').replace('/', '.'): value for path, value in changes.items()}
            for key, value in keys.items():
                self.store.user.pop(key, None)
                self.store.user.update({} if value is None else {key: value})
            if self.store.partial:
                self.store.user.pop('https.host', None)
            database.write_bytes(b'0' * (len(self.published) + 1))
        self.enterContext(patch.dict(os.environ, {'HOME': str(profile), 'XDG_CONFIG_HOME': str(profile / '.config'),
                                                  'TMPDIR': str(profile / 'tmp')}))
        self.enterContext(patch.object(gnome, '_command', command))
        self.enterContext(patch.object(gnome, '_publish', publish))
        self.enterContext(patch.object(gnome.shutil, 'which', lambda name: '/usr/bin/' + name))
        self.enterContext(patch('pwd.getpwuid', return_value=SimpleNamespace(pw_dir=str(login))))
        self.ids.stat = os.stat
        self.switch = sp.Switch(self.folder, *runtime.native())
        self.ops = self.switch.operations

    @unittest.skipIf(os.name == 'nt', 'accounts of a POSIX system')
    def test_an_appimage_without_the_bindings_asks_the_programs_of_the_system(self):
        """The first release image could not switch the proxy of any GNOME: it has no PyGObject and a HOME of its own."""
        self.commands()
        self.assertIsInstance(self.ops, gnome.CommandOperations)
        self.assertTrue(self.ops.write_supported)
        self.assertEqual(self.ops.read().fields, {'http.host': 'office.invalid'})
        self.session()
        self.assertEqual([len(changes) for changes in self.published], [6, 6], 'one step there and one step back')
        self.assertEqual(self.published[0]['/system/proxy/mode'], 'manual')
        self.assertEqual(self.published[1], {
            '/system/proxy/mode': None, '/system/proxy/http/host': 'office.invalid', '/system/proxy/http/port': None,
            '/system/proxy/https/host': None, '/system/proxy/https/port': None, '/system/proxy/use-same-proxy': None})
        self.assertEqual(self.store.user, {'http.host': 'office.invalid', 'ignore-hosts': ['keep.invalid']})
        self.assertFalse(self.switch.journal.exists())
        # Once a second somebody looks. Nobody has written, so no program is started for that.
        self.ops.read()
        self.asked.clear()
        for _ in range(5):
            self.ops.read()
        self.assertEqual(self.asked, [])

    @unittest.skipIf(os.name == 'nt', 'accounts of a POSIX system')
    def test_the_programs_of_the_system_refuse_what_the_bindings_refuse(self):
        self.commands()
        for key, value in (('mode', 'auto'), ('mode', 'manual'), ('autoconfig-url', 'pac.invalid'),
                           ('http.use-authentication', True), ('ftp.host', 'foreign'), ('socks.host', 'foreign')):
            with self.subTest(key=key), self.assertRaises(sp.ProxyError):
                self.store.user, self.ops._seen = self.initial | {key: value}, None
                self.session()
        self.store.user = {}
        for key in ('mode', 'https.port'):
            self.store.locked, self.ops._seen = {key}, None
            with self.assertRaises(sp.ProxyError):
                self.session()
        self.store.locked.clear()
        self.assertEqual(self.published, [])
        with patch.dict(os.environ, XDG_CONFIG_HOME='/elsewhere'):
            self.assertFalse(self.ops.write_supported)
        self.store.partial = True
        with self.assertRaises(sp.ProxyError):
            self.session()
        self.assertTrue(self.switch.journal.exists())

    def test_a_changeset_is_packed_as_glib_packs_it(self):
        """Compared with `GLib.Variant('a{smv}', ...)` on a real system in packaging/newcomer/probe.py."""
        self.assertEqual(gnome._changeset({'/a': 'x'}).hex(), '2f6100000000000078000073000' + '30e')
        self.assertEqual(gnome._changeset({'/a': None}).hex(), '2f610000000000000309')
        self.assertEqual(gnome._changeset({'/a': True, '/b': 8080}).hex(),
                         '2f610000000000000100620003000000' + '2f62000000000000901f000000690003' + '0d20')

    def test_personal_only_and_exact_group_restore(self):
        with self.assertRaises(sp.ProxyError):
            self.session(allow_public=True)
        self.assertFalse(self.store.commits)
        self.session()
        self.assertEqual(self.store.commits, [TARGET | {'ignore-hosts': ['keep.invalid']}, self.initial])
        self.assertFalse(self.switch.journal.exists())

    def test_refuse_managed_automatic_existing_routes_and_credentials(self):
        for key, value in (('mode', 'auto'), ('mode', 'manual'), ('use-same-proxy', True),
                           ('autoconfig-url', 'pac.invalid'), ('http.use-authentication', True),
                           ('ftp.host', 'foreign'), ('socks.host', 'foreign')):
            with self.subTest(key=key), self.assertRaises(sp.ProxyError):
                self.store.user = self.initial | {key: value}
                self.session()
        for original in (TARGET | {'http.host': 'other.invalid'}, gnome.GNOME.target(PORT + 1)):
            self.store.user = original
            with self.assertRaises(sp.ProxyError):
                self.session()
        self.store.user = {}
        for key in gnome._KEYS + ('ignore-hosts', 'http.authentication-password'):
            self.store.locked = {key}
            with self.assertRaises(sp.ProxyError):
                self.session()
        self.store.locked.clear()
        self.store.backend = 'GMemorySettingsBackend'
        with self.assertRaises(sp.ProxyError):
            self.session()
        self.assertFalse(self.store.commits)
        self.assertFalse(self.switch.journal.exists())

    def test_failed_stage_and_external_edit_before_apply(self):
        self.store.fail = 'https.port'
        with self.assertRaises(sp.ProxyError):
            self.session()
        self.assertEqual(self.store.user, self.initial)
        self.store.fail, self.store.race = None, 'https.host'
        with self.assertRaises(sp.ProxyError):
            self.session()
        self.assertEqual(self.store.user['https.host'], 'foreign.invalid')
        self.assertFalse(self.store.commits)
        self.assertFalse(self.switch.journal.exists())

    def test_lost_reply_undo_and_partial_write_block(self):
        self.store.lost_reply = True
        with self.assertRaisesRegex(sp.ProxyError, '^write_failed$'):
            self.session()
        self.assertEqual(self.store.user, self.initial)
        self.assertFalse(self.switch.journal.exists())
        self.store.partial = True
        with self.assertRaises(sp.ProxyError):
            self.session()
        self.assertTrue(self.switch.journal.exists())
        with self.assertRaises(sp.ProxyError):
            self.switch.recover(confirmed=True)
        self.assertNotIn('https.host', self.store.user)
        self.assertEqual(len(self.store.commits), 3)

    def test_manager_watch_conflict_and_relaunch(self):
        @contextmanager
        def armed(record, proof):
            self.assertEqual(record['watch'], hashlib.sha256(proof).hexdigest())
            self.assertFalse(self.store.commits)
            self.assertEqual(self.switch._load(), record)
            yield lambda: None

        self.enterContext(patch.object(watch, 'watch', armed))
        choice = SimpleNamespace(port=PORT, personal=True, probe=lambda p: HEALTHY)
        select = self.enterContext(patch.object(runtime, 'select', return_value=choice))
        manager = runtime.configured(None)
        self.addCleanup(manager.close)
        self.assertTrue(manager.status()['personal_only'])
        with self.assertRaises(sp.ProxyError):
            manager.action(dict(action='prepare', allow_public=True))
        select.assert_not_called()
        review = manager.action(dict(action='prepare', allow_public=False))
        manager.action(dict(action='start', confirm=True, allow_public=False, review=review['review']))
        wait(manager, 'active')
        self.store.user['https.port'] += 1
        manager.action(dict(action='stop'))
        wait(manager, 'recovery')
        self.assertEqual(self.store.user['https.port'], PORT + 1)
        manager.close()
        with patch.dict(os.environ, PROXY_WORKBENCH_SYSTEM_PROXY='0'):
            other = runtime.configured(None)
        self.addCleanup(other.close)
        self.assertTrue(other.status()['available'])
        other.action(dict(action='recover', confirm=True))
        wait(other, 'recovery')
        self.assertEqual(len(self.store.commits), 1)
        self.store.user['https.port'] = PORT
        self.store.locked.add('mode')
        other.action(dict(action='recover', confirm=True))
        wait(other, 'recovery')
        self.assertEqual(len(self.store.commits), 1)
        self.store.locked.clear()
        other.action(dict(action='recover', confirm=True))
        wait(other, 'off')
        self.assertEqual(self.store.user, self.initial)
        self.assertFalse(other.status()['available'])

    def test_watch_entry_eof_recovers_only_the_bound_account(self):
        proof = b'v' * 32
        self.folder.mkdir(mode=0o700)
        record = self.switch._record(self.ops.read(), PORT, watch=hashlib.sha256(proof).hexdigest())
        self.switch._save(record)
        self.store.user.update(TARGET)
        self.enterContext(patch.object(watch, '_pipe', side_effect=lambda fd: fd))
        self.enterContext(patch.object(watch, '_receive', return_value=(proof, watch._fingerprint(record))))
        self.enterContext(patch.object(watch, 'os', SimpleNamespace(name='posix', geteuid=lambda: 1234,
                                                                   write=lambda fd, data: len(data),
                                                                   read=lambda fd, count: b'')))
        with patch.dict(os.environ, HOME=str(self.home / 'other'), USERPROFILE=str(self.home / 'other')):
            self.assertEqual(watch.main(), 1)
        self.assertTrue(self.switch.journal.exists())
        self.assertFalse(self.store.commits)
        self.assertEqual(watch.main(), 0)
        self.assertFalse(self.switch.journal.exists())
        self.assertEqual(self.store.user, self.initial)

"""No desktop access. Use an isolated native keyfile and temporary schema."""
from dataclasses import replace
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.network import system_proxy as sp, system_proxy_gnome as gnome
from tests.support.offline_guard import offline_network
from tests.network.test_system_proxy import HEALTHY, PORT, Stop


_SCHEMA = """<schemalist>
  <schema id="org.gnome.system.proxy" path="/system/proxy/">
    <key name="mode" type="s"><default>'none'</default></key>
    <key name="ignore-hosts" type="as"><default>[]</default></key>
  </schema>
  {children}
</schemalist>""".format(children=''.join(f"""
  <schema id="org.gnome.system.proxy.{scheme}" path="/system/proxy/{scheme}/">
    <key name="host" type="s"><default>''</default></key>
    <key name="port" type="i"><default>0</default></key>
  </schema>""" for scheme in ('http', 'https')))


class DesktopTests(unittest.TestCase):
    def test_native_diagnostic_only_even_when_writable(self):
        values = {'mode': "'none'", 'http.port': '8080', 'https.port': '0',
                  'use-same-proxy': 'false', 'http.use-authentication': 'false'}

        def query(action, key):
            self.assertIn(action, ('writable', 'get'))
            self.assertNotIn('password', key)
            return 'true' if action == 'writable' else values.get(key, "''")

        with patch.object(gnome.sys, 'platform', 'linux'), patch.dict(os.environ, XDG_CURRENT_DESKTOP='GNOME'), \
                patch.object(gnome, '_command', side_effect=query), patch.object(gnome.os, 'getuid', return_value=123,
                                                                               create=True):
            operations = gnome.Operations()
            self.assertFalse(operations.write_supported)
            self.assertFalse(operations.compare_exchange(operations.read(), gnome.GNOME.target(PORT)))
            values['mode'] = "'auto'"
            self.assertTrue(operations.read().auto_detect)


@unittest.skipUnless(os.name == 'posix' and shutil.which('gsettings') and shutil.which('glib-compile-schemas'),
                     'requires native GLib tools')
class IsolatedTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        schemas = self.home / 'schemas'
        schemas.mkdir()
        (schemas / 'test.gschema.xml').write_text(_SCHEMA)
        subprocess.run([shutil.which('glib-compile-schemas'), '--strict', str(schemas)],
                       env={'HOME': str(self.home)}, check=True, capture_output=True, timeout=5)
        self.ops = gnome.Operations.isolated(self.home, schema_dir=schemas)
        self.env = dict(self.ops.environment(), HOME=str(self.home), DBUS_SESSION_BUS_ADDRESS='disabled:')
        self.path = Path(self.env['XDG_CONFIG_HOME']) / 'glib-2.0/settings/keyfile'
        self.switch = sp.Switch(self.home / 'journal', gnome.GNOME, self.ops)
        gnome._command('set', 'ignore-hosts', "['keep.invalid']", env=self.env)

    def start(self, during):
        self.switch.run(PORT, probe=lambda p: HEALTHY, stop=Stop(during), confirmed=True)

    def test_clean_profile_round_trip_and_restore_explicit_manual_values(self):
        clean = self.home / 'clean'
        clean.mkdir(mode=0o700)
        ops = gnome.Operations.isolated(clean, schema_dir=self.home / 'schemas')
        initial = ops.read()
        self.assertEqual(initial.fields, {})
        route = gnome.GNOME.target(PORT)
        self.assertTrue(ops.compare_exchange(initial, route))
        self.assertEqual(ops.read().fields, route)
        self.assertTrue(ops.compare_exchange(ops.read(), {}))
        self.assertEqual(ops.read(), initial)
        previous = {'mode': 'manual', 'http.host': 'office.invalid', 'http.port': 8080,
                    'https.host': 'secure.invalid', 'https.port': 9443}
        self.assertTrue(self.ops.compare_exchange(self.ops.read(), previous))
        self.start(lambda: None)
        self.assertEqual(self.ops.read().fields, previous)

    def test_cancel_restores_missing_keys_and_preserves_exclusions(self):
        before = self.ops.read()
        self.assertEqual(before.fields, {})

        def cancel():
            self.assertEqual(self.ops.read().fields, gnome.GNOME.target(PORT))
            for scheme in ('http', 'https'):
                self.assertEqual(gnome._command('get', scheme + '.host', env=self.env), "'127.0.0.1'")
                self.assertEqual(gnome._command('get', scheme + '.port', env=self.env), str(PORT))
            raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            self.start(cancel)
        self.assertEqual(self.ops.read(), before)
        self.assertEqual(gnome._command('get', 'mode', env=self.env), "'none'")
        self.assertEqual(gnome._command('get', 'ignore-hosts', env=self.env), "['keep.invalid']")
        self.assertFalse(self.switch.journal.exists())

    def test_staged_failure_and_concurrent_edit_never_publish(self):
        original = self.path.read_bytes()
        before = self.ops.read()
        real = gnome._command

        def fail(action, key, *args, **kwargs):
            if key == 'https.host':
                raise sp.ProxyError('synthetic_failure')
            return real(action, key, *args, **kwargs)

        with patch.object(gnome, '_command', side_effect=fail), self.assertRaisesRegex(sp.ProxyError, 'write_failed'):
            self.start(lambda: None)
        self.assertEqual(self.path.read_bytes(), original)
        self.assertFalse(self.switch.journal.exists())
        self.assertFalse(self.ops.compare_exchange(replace(before, scope='other'), gnome.GNOME.target(PORT)))

        def race(action, key, *args, **kwargs):
            if key == 'https.port':
                real('set', 'mode', "'auto'", env=self.env)
            return real(action, key, *args, **kwargs)

        with patch.object(gnome, '_command', side_effect=race):
            self.assertFalse(self.ops.compare_exchange(before, gnome.GNOME.target(PORT)))
        self.assertTrue(self.ops.read().auto_detect)
        self.assertEqual(gnome._command('get', 'http.host', env=self.env), "''")

    def test_foreign_change_preserves_journal_and_blocks_recovery(self):
        def changed():
            gnome._command('set', 'http.port', '8222', env=self.env)

        with self.assertRaisesRegex(sp.ProxyError, 'settings_changed'):
            self.start(changed)
        self.assertTrue(self.switch.journal.exists())
        with self.assertRaisesRegex(sp.ProxyError, 'settings_changed'):
            self.switch.recover(confirmed=True)
        self.assertEqual(self.ops.read().fields['http.port'], 8222)

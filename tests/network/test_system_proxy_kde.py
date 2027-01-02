"""KDE's real file format, in a disposable home. No desktop or network access."""
from contextlib import contextmanager
from dataclasses import replace
import hashlib
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.network import system_proxy as sp, system_proxy_runtime as runtime, system_proxy_watch as watch
from tests.network.test_system_proxy import HEALTHY, PORT, Stop
from tests.network.test_system_proxy_runtime136 import wait


@unittest.skipUnless(os.name == 'posix', 'Linux file permissions')
class Plasma(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.config = self.home / '.config'
        self.config.mkdir(mode=0o700)
        self.path = self.config / 'kioslaverc'
        self.enterContext(patch.dict(os.environ, dict(HOME=str(self.home), XDG_CURRENT_DESKTOP='KDE',
                         WAYLAND_DISPLAY='wayland-0', XDG_CONFIG_DIRS=str(self.home / 'system'),
                         PROXY_WORKBENCH_SYSTEM_PROXY='1'), clear=True))
        self.enterContext(patch('pwd.getpwuid', return_value=SimpleNamespace(pw_dir=str(self.home))))
        self.enterContext(patch.object(runtime, 'sys', SimpleNamespace(platform='linux')))
        self.folder = self.home / 'state' / 'system-proxy'
        self.enterContext(patch.object(runtime, 'default_dir', return_value=self.folder))
        self.switch = sp.Switch(self.folder, *runtime.native())
        self.ops = self.switch.operations

    def session(self, **kw):
        self.switch.run(PORT, stop=Stop(), probe=lambda p: HEALTHY, confirmed=True, **kw)

    def test_default_and_explicit_disable_leave_kde_alone(self):
        # KDE is enabled by default without PROXY_WORKBENCH_SYSTEM_PROXY.
        with patch.dict(os.environ):
            os.environ.pop('PROXY_WORKBENCH_SYSTEM_PROXY', None)
            manager = runtime.configured(None)
            self.assertIsNotNone(manager)
            self.addCleanup(manager.close)
            self.assertTrue(manager.status()['available'])
            self.assertEqual(runtime.native()[0].name, 'kde')
            self.assertTrue(runtime.native()[1].write_supported)
            self.assertFalse(self.path.exists())
        # Explicit disable turns KDE off.
        with patch.dict(os.environ, PROXY_WORKBENCH_SYSTEM_PROXY='0'):
            self.assertIsNone(runtime.configured(None))
            self.assertFalse(self.ops.compare_exchange(self.ops.read(), self.switch.adapter.target(PORT)))
            self.assertFalse(self.path.exists())
        self.assertEqual(self.switch.adapter.name, 'kde')
        self.assertTrue(self.ops.write_supported)
        with patch.object(os, 'geteuid', return_value=0):
            self.assertFalse(self.ops.write_supported)
        with self.assertRaisesRegex(sp.ProxyError, 'switch_requires_consent'):
            self.switch.run(PORT, stop=Stop(), probe=lambda p: HEALTHY)
        public = replace(HEALTHY, personal=False)
        with self.assertRaisesRegex(sp.ProxyError, 'public_pool_requires_separate_consent'):
            self.switch.run(PORT, stop=Stop(), probe=lambda p: public, confirmed=True)
        self.assertFalse(self.path.exists())

    def test_exact_restore_of_missing_file_empty_keys_exclusions_and_mode(self):
        for before in (None, b'', b'[Other]\nKey=value\n',
                       b'[Proxy Settings]\nProxyType=0\nNoProxyFor=internal.invalid\nhttpProxy=\n\n[Other]\nx=y\n'):
            with self.subTest(before=before):
                if before is not None:
                    self.path.write_bytes(before)
                    self.path.chmod(0o640)
                seen = []
                self.session(on_active=lambda: seen.append(self.path.read_bytes()))
                self.assertEqual(len(seen), 1)
                for key in (b'httpProxy', b'httpsProxy'):
                    self.assertIn(key + b'=http://127.0.0.1:8899\n', seen[0])
                self.assertIn(b'ProxyType=1\n', seen[0])
                if before is not None:
                    self.assertEqual(self.path.read_bytes(), before)
                    self.assertEqual(self.path.stat().st_mode & 0o777, 0o640)
                else:
                    self.assertFalse(self.path.exists())
                self.assertFalse(self.switch.journal.exists())

    def test_recovery_child_and_manual_recovery_even_with_opt_in_removed(self):
        self.path.write_bytes(b'[Proxy Settings]\nProxyType=0\nNoProxyFor=private.invalid\n')
        original = self.path.read_bytes()
        for action in ('child', 'manual', 'review'):
            with self.switch._guard():
                initial = self.ops.read()
                record = self.switch._record(initial, PORT, watch=hashlib.sha256(b'x').hexdigest())
                self.switch._save(record)
                self.assertNotIn(b'private.invalid', self.switch.journal.read_bytes())
                self.assertTrue(self.ops.compare_exchange(initial, self.switch.adapter.target(PORT)))
            with patch.dict(os.environ, PROXY_WORKBENCH_SYSTEM_PROXY='0'):
                manager = runtime.configured(None)
                self.addCleanup(manager.close)
                self.assertEqual(manager.status()['state'], 'recovery')
                if action == 'child':
                    self.assertEqual(watch._recover(manager.switch, record), 0)
                else:
                    approval = dict(action='recover', confirm=True)
                    if action == 'review':
                        plan = manager.action(dict(action='inspect'))
                        self.assertEqual((plan['plan'], plan['port']), ('restore', PORT))
                        approval.update(review=plan['review'])
                    manager.action(approval)
                    wait(manager, 'off')
                self.assertFalse(manager.status()['available'])
                self.assertEqual(self.path.read_bytes(), original)
                self.assertFalse(self.switch.journal.exists())

    def test_regular_entry_point_starts_watcher_before_changing_anything(self):
        armed = []

        @contextmanager
        def monitor(record, proof):
            armed.append((record['platform'], self.path.exists(), self.switch.journal.exists()))
            yield lambda: None

        with patch.object(watch, 'watch', monitor):
            manager = runtime.configured(None)
        self.addCleanup(manager.close)
        choice = SimpleNamespace(port=PORT, personal=True, probe=lambda p: HEALTHY)
        with patch.object(runtime, 'select', return_value=choice):
            with self.assertRaisesRegex(sp.ProxyError, 'stale_review'):
                manager.action(dict(action='prepare', allow_public=True))
            offer = manager.action(dict(action='prepare', allow_public=False))
        self.assertFalse(self.path.exists())
        manager.action(dict(action='start', allow_public=False, confirm=True, review=offer['review']))
        wait(manager, 'active')
        self.assertEqual(armed, [('kde', False, True)])
        manager.action(dict(action='stop'))
        wait(manager, 'off')
        self.assertFalse(self.path.exists())
        public = SimpleNamespace(port=PORT, personal=False, probe=lambda p: replace(HEALTHY, personal=False))
        with patch.object(runtime, 'select', return_value=public):
            with self.assertRaisesRegex(sp.ProxyError, 'stale_review'):
                manager.action(dict(action='prepare', allow_public=False))
            offer = manager.action(dict(action='prepare', allow_public=True))
        self.assertFalse(self.path.exists())
        manager.action(dict(action='start', allow_public=True, confirm=True, review=offer['review']))
        wait(manager, 'active')
        self.assertFalse(manager.status()['personal'])
        manager.action(dict(action='stop'))
        wait(manager, 'off')
        self.assertFalse(self.path.exists())

    def test_external_edits_are_never_overwritten(self):
        self.path.write_bytes(b'[Proxy Settings]\nProxyType=0\n')
        previous = self.ops.read()
        foreign = b'[Proxy Settings]\nProxyType=2\n'
        self.path.write_bytes(foreign)
        with self.assertRaises(sp.ProxyError):
            self.session()
        self.assertEqual(self.path.read_bytes(), foreign)
        self.path.write_bytes(b'[Other]\nfoo=bar\n')
        self.assertFalse(self.ops.compare_exchange(previous, self.switch.adapter.target(PORT)))
        with self.assertRaises(sp.ProxyError):
            self.session(on_active=lambda: self.path.write_bytes(foreign))
        self.assertTrue(self.switch.journal.exists())
        with self.assertRaises(sp.ProxyError):
            self.switch.recover(confirmed=True)
        self.assertEqual(self.path.read_bytes(), foreign)

    def test_return_preserves_new_unrelated_entries_even_in_a_new_file(self):
        for extra in (b'[Other]\nKey=value\n', b'NoProxyFor=internal.invalid\n'):
            with self.subTest(extra=extra):
                def edit():
                    with self.path.open('ab') as stream:
                        stream.write(extra)
                self.session(on_active=edit)
                expected = extra if extra.startswith(b'[') else b'[Proxy Settings]\n' + extra
                self.assertEqual(self.path.read_bytes(), expected)
                self.assertFalse(self.switch.journal.exists())
                self.path.unlink()

    def test_a_racing_editor_and_a_locked_file_win_before_publication(self):
        from proxy_workbench.network import system_proxy_kde as kde
        initial = self.ops.read()
        self.path.with_suffix('.lock').touch()
        self.assertFalse(self.ops.compare_exchange(initial, kde.KDE.target(PORT)))
        self.assertFalse(self.path.exists())
        self.path.with_suffix('.lock').unlink()
        other = b'[Other]\nKey=new\n'
        with patch.object(kde, '_durable_file', side_effect=lambda fd: self.path.write_bytes(other)):
            self.assertFalse(self.ops.compare_exchange(initial, kde.KDE.target(PORT)))
        self.assertEqual(self.path.read_bytes(), other)
        self.assertEqual(list(self.config.iterdir()), [self.path])

    def test_refuses_unsafe_storage_inherited_policy_and_conflicting_routes(self):
        for bad in (b'ProxyType=1', b'ProxyType=3', b'ProxyType=4', b'ProxyType[$i]=0',
                    b'ProxyType=0\nProxyType=0', b'socksProxy=socks://example.invalid:1080',
                    b'httpProxy=http://other.invalid:8080', b'Proxy Config Script=other.invalid',
                    b'ReversedException=true', b'[Proxy Settings]', b'x' * 65537):
            with self.subTest(example=bad[:20]):
                initial = b'[Proxy Settings]\n' + bad + b'\n'
                self.path.write_bytes(initial)
                with self.assertRaises(sp.ProxyError):
                    self.session()
                self.assertEqual(self.path.read_bytes(), initial)
        self.path.unlink()
        self.path.symlink_to(self.home / 'elsewhere')
        with self.assertRaises(sp.ProxyError):
            self.session()
        self.assertTrue(self.path.is_symlink())
        self.path.unlink()
        policy = self.home / 'system/kioslaverc'
        policy.parent.mkdir()
        policy.write_bytes(b'[Proxy Settings][$i]\nProxyType=0\n')
        with self.assertRaises(sp.ProxyError):
            self.session()
        self.assertFalse(self.path.exists())

    def test_portable_profile_and_watcher_use_the_login_directory(self):
        from proxy_workbench.desktop.updates import portable_profile
        shadow = self.home / 'app.profile/data/home'
        with patch.dict(os.environ, HOME=str(shadow), XDG_CONFIG_HOME=str(shadow / '.config')):
            for home in (self.home, shadow):
                with patch.dict(portable_profile.login, HOME=str(home), XDG_CONFIG_HOME=str(home / '.config')):
                    active = []
                    self.session(on_active=lambda: active.append(self.path.exists()))
                    self.assertEqual(active, [True])
                    self.assertFalse(shadow.exists())
        with patch.dict(os.environ, XDG_CONFIG_HOME=str(self.home / 'elsewhere')):
            self.assertFalse(self.ops.write_supported)
        with patch.dict(portable_profile.login, HOME='/different/login', XDG_CONFIG_HOME=None):
            self.assertFalse(self.ops.write_supported)

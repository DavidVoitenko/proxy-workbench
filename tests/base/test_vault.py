"""Unit tests for `proxy_workbench.base.vault`.

No test ever touches the real macOS Keychain, Windows DPAPI, or Linux Secret Service.
All OS backends are tested via injected fake APIs or `MemoryBackend`.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import secrets
import stat
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.base import held as held_files, vault


class FakeMacApi:
    """In-memory fake of Security.framework generic password calls."""

    def __init__(self):
        self.items: dict[tuple[bytes, bytes], bytes] = {}
        self.lock_status: int | None = None
        self.freed = 0
        self.released = 0
        self._handles: dict[int, tuple[bytes, bytes]] = {}
        self._next_handle = 1

    def _alloc(self, key):
        handle = self._next_handle
        self._next_handle += 1
        self._handles[handle] = key
        return handle

    def find(self, service: bytes, account: bytes):
        if self.lock_status is not None:
            return self.lock_status, 0, None, None
        key = (service, account)
        if key not in self.items:
            return -25300, 0, None, None
        data = self.items[key]
        return 0, len(data), data, self._alloc(key)

    def add(self, service: bytes, account: bytes, data: bytes):
        if self.lock_status is not None:
            return self.lock_status, None
        key = (service, account)
        if key in self.items:
            return -25299, None
        self.items[key] = bytes(data)
        return 0, self._alloc(key)

    def modify(self, item_ref, data: bytes):
        if self.lock_status is not None:
            return self.lock_status
        key = self._handles.get(item_ref)
        if key is None or key not in self.items:
            return -25300
        self.items[key] = bytes(data)
        return 0

    def delete(self, item_ref):
        if self.lock_status is not None:
            return self.lock_status
        key = self._handles.get(item_ref)
        if key is None or key not in self.items:
            return -25300
        del self.items[key]
        return 0

    def free_content(self, data_ptr):
        if data_ptr:
            self.freed += 1

    def release(self, item_ref):
        if item_ref:
            self.released += 1

    def read_bytes(self, data_ptr, length: int) -> bytes:
        return bytes(data_ptr[:length])


class PrimitivesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    @unittest.skipIf(os.name != 'posix', 'POSIX permissions only')
    def test_ensure_private_dir_and_atomic_write_modes(self):
        folder = self.root / 'private'
        folder.mkdir(mode=0o755)
        os.chmod(folder, 0o755)
        vault.ensure_private_dir(folder, 0o700)
        self.assertEqual(stat.S_IMODE(folder.stat().st_mode), 0o700)

        target = folder / 'secret.json'
        vault.atomic_write_private(target, b'{"a":1}')
        self.assertEqual(target.read_bytes(), b'{"a":1}')
        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)
        self.assertEqual(list(folder.glob('.pwb-tmp-*')), [])

    def test_redact_record_scrubs_secrets_and_uris(self):
        raw = {
            'event': 'test',
            'password': 'super-secret-password',
            'nested': {'api_key': 'abc', 'note': 'ok'},
            'proxy': 'socks5://alice:bob@proxy.example:1080',
            'uri': 'vless://12345678-1234-1234-1234-123456789abc@host:443?sni=x',
            'token_str': 'Bearer eyJhbGciOiJIUzI1NiJ9.payload.sig',
            'key_str': 'pwk_0123456789abcdef0123456789abcdef',
        }
        cleaned = vault.redact_record(raw)
        serialized = json.dumps(cleaned)
        for leak in ('super-secret-password', 'alice:bob', '12345678-1234', 'eyJhbGciOiJIUzI1NiJ9', '0123456789abcdef'):
            self.assertNotIn(leak, serialized)
        self.assertEqual(cleaned['password'], '***')
        self.assertEqual(cleaned['nested']['api_key'], '***')
        self.assertEqual(cleaned['nested']['note'], 'ok')

    def test_disable_core_dumps_calls_platform_guards(self):
        fake_resource = SimpleNamespace(RLIMIT_CORE=4, setrlimit=mock.Mock(), getrlimit=mock.Mock(return_value=(100, 100)))
        with mock.patch.dict('sys.modules', {'resource': fake_resource}), \
                mock.patch.object(vault.os, 'name', 'posix'), \
                mock.patch.object(vault.sys, 'platform', 'linux'), \
                mock.patch.object(vault.ctypes, 'CDLL') as cdll:
            cdll.return_value.prctl.return_value = 0
            res = vault.disable_core_dumps()
        fake_resource.setrlimit.assert_called_once_with(4, (0, 0))
        cdll.return_value.prctl.assert_called_once_with(4, 0, 0, 0, 0)
        self.assertTrue(res['rlimit_core'])
        self.assertTrue(res['dumpable'])


class EnvelopeAndBackendsTests(unittest.TestCase):
    def test_envelope_roundtrip_and_tampering(self):
        key = secrets.token_bytes(vault.KEY_BYTES)
        profile = secrets.token_hex(16)
        raw = b'{"secret":"hello"}'
        sealed = vault._encode_envelope(raw, key, backend='memory', profile=profile, item='nodes')
        self.assertTrue(vault.is_sealed(sealed))
        self.assertNotIn(b'hello', sealed)

        backend = vault.MemoryBackend()
        backend.store_key(profile, key)
        pv = vault.ProfileVault(tempfile.gettempdir(), backend=backend)
        self.assertEqual(pv.unseal_bytes(sealed, item='nodes'), raw)

        # Item mismatch rejected
        with self.assertRaises(vault.VaultCorruptError):
            pv.unseal_bytes(sealed, item='gateway_password')

        # Ciphertext flip rejected
        tampered = bytearray(sealed)
        tampered[-1] ^= 0xFF
        with self.assertRaises(vault.VaultCorruptError):
            pv.unseal_bytes(bytes(tampered), item='nodes')

        # Truncated rejected
        with self.assertRaises(vault.VaultCorruptError):
            pv.unseal_bytes(sealed[:12], item='nodes')

    def test_dpapi_backend_wrap_unwrap_and_errors(self):
        store = {}

        def fake_protect(data, entropy):
            marker = b'DPAPI:' + entropy + b':' + bytes(b ^ 0x5A for b in data)
            store['last'] = marker
            return marker

        def fake_unprotect(blob, entropy):
            prefix = b'DPAPI:' + entropy + b':'
            if not blob.startswith(prefix):
                raise RuntimeError('wrong entropy')
            return bytes(b ^ 0x5A for b in blob[len(prefix):])

        dpapi = vault.DpapiBackend(protect=fake_protect, unprotect=fake_unprotect, platform='win32')
        self.assertTrue(dpapi.available())
        profile = secrets.token_hex(16)
        key = secrets.token_bytes(vault.KEY_BYTES)
        wrapped = dpapi.wrap_key(profile, key)
        self.assertEqual(dpapi.unwrap_key(profile, wrapped), key)

        with self.assertRaises(vault.VaultKeyLostError):
            dpapi.unwrap_key(secrets.token_hex(16), wrapped)

    def test_macos_keychain_backend_uses_ctypes_api_and_frees_memory(self):
        api = FakeMacApi()
        kc = vault.MacKeychainBackend(api=api, platform='darwin')
        self.assertTrue(kc.available())
        profile = secrets.token_hex(16)
        key1 = secrets.token_bytes(vault.KEY_BYTES)
        key2 = secrets.token_bytes(vault.KEY_BYTES)

        # Missing key -> VaultKeyLostError
        with self.assertRaises(vault.VaultKeyLostError):
            kc.load_key(profile)

        # Store, duplicate update, load, delete
        kc.store_key(profile, key1)
        self.assertEqual(kc.load_key(profile), key1)
        kc.store_key(profile, key2)
        self.assertEqual(kc.load_key(profile), key2)

        # Locked / canceled / denied -> VaultLockedError
        for status in (-128, -25293, -25308, -25291):
            api.lock_status = status
            with self.assertRaises(vault.VaultLockedError):
                kc.load_key(profile)
        api.lock_status = None

        self.assertTrue(kc.delete_key(profile))
        self.assertFalse(kc.delete_key(profile))
        self.assertGreater(api.freed, 0)
        self.assertGreater(api.released, 0)

    def test_a_mac_shows_its_question_only_after_a_press(self):
        """After an update the keychain does not know the application, and a question at the start would stop it."""
        said = []

        class Security:
            def SecKeychainSetUserInteractionAllowed(self, allowed):
                said.append(allowed)

            def SecKeychainFindGenericPassword(self, *_):
                said.append('read')
                return -25308
        api = object.__new__(vault._MacSecurityCtypesApi)
        api._sec = Security()
        backend = vault.MacKeychainBackend(api=api, platform='darwin')
        api.free_content = api.release = lambda *_: None
        with self.assertRaises(vault.VaultLockedError):
            backend.load_key(secrets.token_hex(16))
        self.assertEqual(said, [0, 'read', 1])
        with vault.may_ask(), self.assertRaises(vault.VaultLockedError):
            backend.load_key(secrets.token_hex(16))
        self.assertEqual(said[3:], ['read'])

    @unittest.skipUnless(sys.platform == 'darwin', 'the library of a Mac')
    def test_a_mac_has_its_key_store(self):
        """The file of the library is gone since macOS 11, and the lock said that this computer has no key store."""
        self.assertTrue(vault.MacKeychainBackend().available())
        self.assertEqual(vault.detect_backend().name, 'macos_keychain')

    def test_linux_secret_service_passes_secret_via_stdin_only(self):
        stored = {}
        calls = []

        def fake_runner(args, *, input=None, text=True, capture_output=True, timeout=15, check=False):
            calls.append((list(args), input))
            cmd = args[1]
            account = args[args.index('account') + 1]
            if cmd == 'store':
                stored[account] = input
                return subprocess.CompletedProcess(args, 0, '', '')
            if cmd == 'lookup':
                if account in stored:
                    return subprocess.CompletedProcess(args, 0, stored[account] + '\n', '')
                return subprocess.CompletedProcess(args, 1, '', '')
            if cmd == 'clear':
                return subprocess.CompletedProcess(args, 0 if stored.pop(account, None) else 1, '', '')
            return subprocess.CompletedProcess(args, 1, '', 'unknown')

        backend = vault.LinuxSecretServiceBackend(
            runner=fake_runner,
            which=lambda name: '/usr/bin/secret-tool' if name == 'secret-tool' else None,
            environ={'DBUS_SESSION_BUS_ADDRESS': 'unix:path=/run/user/1000/bus'},
            platform='linux',
        )
        self.assertTrue(backend.available())
        profile = secrets.token_hex(16)
        key = secrets.token_bytes(vault.KEY_BYTES)
        encoded = vault._b64u_encode(key)

        backend.store_key(profile, key)
        store_args, store_input = calls[-1]
        self.assertEqual(store_input, encoded)
        self.assertNotIn(encoded, ' '.join(store_args))

        self.assertEqual(backend.load_key(profile), key)
        self.assertTrue(backend.delete_key(profile))
        with self.assertRaises(vault.VaultKeyLostError):
            backend.load_key(profile)

    def test_linux_backend_refuses_plaintext_keyring(self):
        class PlainKeyring:
            priority = 10

        backend = vault.LinuxSecretServiceBackend(
            which=lambda _name: None,
            environ={},
            keyring_backend=PlainKeyring(),
            platform='linux',
        )
        self.assertFalse(backend.available())


class ProfileVaultTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = Path(self.tmp.name)
        (self.data / 'unblock').mkdir(mode=0o700)
        (self.data / 'unblock/nodes.json').write_bytes(b'{"nodes":[{"secret":"vless-key-123"}]}')
        (self.data / 'gateway-password.json').write_bytes(b'{"password":"' + b'A' * 32 + b'"}')
        (self.data / 'unblock/warp.json').write_bytes(b'{"private_key":"warp-secret-456","version":1}')
        self.backend = vault.MemoryBackend()
        self.pv = vault.ProfileVault(self.data, backend=self.backend)

    def test_off_by_default_enable_disable_roundtrip(self):
        status = self.pv.status(probe=False)
        self.assertFalse(status['enabled'])
        self.assertEqual(status['state'], 'off')
        self.assertFalse(vault.is_sealed((self.data / 'unblock/nodes.json').read_bytes()))

        enabled = self.pv.enable()
        self.assertTrue(enabled['enabled'])
        self.assertEqual(enabled['state'], 'ok')
        self.assertEqual(sorted(enabled['sealed_files']), [
            'gateway-password.json', 'unblock/nodes.json', 'unblock/warp.json',
        ])
        for rel, needle in (
            ('unblock/nodes.json', b'vless-key-123'),
            ('gateway-password.json', b'A' * 32),
            ('unblock/warp.json', b'warp-secret-456'),
        ):
            raw = (self.data / rel).read_bytes()
            self.assertTrue(vault.is_sealed(raw))
            self.assertNotIn(needle, raw)
            if os.name == 'posix':
                self.assertEqual(stat.S_IMODE((self.data / rel).stat().st_mode), 0o600)

        disabled = self.pv.disable()
        self.assertFalse(disabled['enabled'])
        self.assertEqual(disabled['state'], 'off')
        self.assertFalse((self.data / vault.STATE_FILE).exists())
        self.assertIn(b'vless-key-123', (self.data / 'unblock/nodes.json').read_bytes())
        self.assertIn(b'A' * 32, (self.data / 'gateway-password.json').read_bytes())
        self.assertIn(b'warp-secret-456', (self.data / 'unblock/warp.json').read_bytes())

    def test_enable_rolls_back_on_midway_failure(self):
        original_write = vault.atomic_write_private
        count = 0

        def fail_second(path, data, **kwargs):
            nonlocal count
            count += 1
            if count == 2:
                raise OSError('disk full')
            return original_write(path, data, **kwargs)

        with mock.patch.object(vault, 'atomic_write_private', side_effect=fail_second):
            with self.assertRaises(OSError):
                self.pv.enable()

        self.assertFalse(self.pv.is_enabled())
        self.assertIn(b'vless-key-123', (self.data / 'unblock/nodes.json').read_bytes())
        self.assertEqual(self.backend._keys, {})

    def test_locked_and_key_lost_never_destroy_sealed_files(self):
        self.pv.enable()
        sealed_before = (self.data / 'unblock/nodes.json').read_bytes()
        pv2 = vault.ProfileVault(self.data, backend=self.backend)

        self.backend.lock()
        self.assertEqual(pv2.status(probe=True)['state'], 'locked')
        with self.assertRaises(vault.VaultLockedError):
            pv2.disable()
        self.assertEqual((self.data / 'unblock/nodes.json').read_bytes(), sealed_before)

        self.backend.unlock()
        self.backend.clear()
        self.assertEqual(pv2.status(probe=True)['state'], 'key_lost')
        with self.assertRaises(vault.VaultKeyLostError):
            pv2.disable()
        self.assertEqual((self.data / 'unblock/nodes.json').read_bytes(), sealed_before)

        res = pv2.reset()
        self.assertEqual(res['state'], 'off')
        self.assertFalse((self.data / vault.STATE_FILE).exists())
        self.assertEqual(len(res['moved_aside']), 3)
        for rel in res['moved_aside']:
            moved = self.data / rel
            self.assertTrue(moved.is_file())
            self.assertTrue(vault.is_sealed(moved.read_bytes()))
            if os.name == 'posix':
                self.assertEqual(stat.S_IMODE(moved.stat().st_mode), 0o600)

    def test_one_damaged_file_costs_none_of_the_others(self):
        plain = (self.data / 'unblock/nodes.json').read_bytes()
        self.pv.enable()
        damaged = self.data / 'gateway-password.json'
        damaged.write_bytes(damaged.read_bytes()[:-1] + b'?')
        result = vault.ProfileVault(self.data, backend=self.backend).reset()
        self.assertEqual((len(result['moved_aside']), result['state']), (1, 'off'))
        self.assertEqual((self.data / 'unblock/nodes.json').read_bytes(), plain)

    def test_files_set_aside_while_the_store_was_locked_open_again_later(self):
        plain = (self.data / 'unblock/nodes.json').read_bytes()
        self.pv.enable()
        later = vault.ProfileVault(self.data, backend=self.backend)
        self.backend.lock()
        with mock.patch.object(self.backend, 'delete_key', lambda profile: self.backend._keys.pop(profile, None)):
            result = later.reset()                  # Some stores let an entry go without opening it.
        self.backend.unlock()
        aside = next(self.data / rel for rel in result['moved_aside'] if 'nodes' in rel)
        self.assertEqual(vault.ProfileVault(self.data, backend=self.backend).unseal_bytes(aside.read_bytes(), item='nodes'), plain)

    def test_a_state_that_is_held_for_a_moment_is_no_lock_that_is_off(self):
        self.pv.enable()
        opened, calls = os.open, []

        def held(path, *args, **options):
            if Path(path).name == vault.STATE_FILE and not calls:
                calls.append(path)
                raise PermissionError(13, 'held')
            return opened(path, *args, **options)

        with mock.patch.object(held_files, 'TRIES', 3), mock.patch.object(held_files, 'PAUSE', 0), \
                mock.patch.object(vault.os, 'open', held):
            self.assertTrue(self.pv.is_enabled())
        self.assertEqual(len(calls), 1)

    def test_forget_key_removes_os_entry_and_verifies(self):
        self.pv.enable()
        self.assertEqual(self.pv.forget_key(), (1, 0))
        self.assertEqual(self.backend._keys, {})
        self.assertEqual(self.pv.status(probe=True)['state'], 'key_lost')


if __name__ == '__main__':
    unittest.main()

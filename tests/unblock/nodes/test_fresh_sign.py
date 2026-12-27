# SPDX-License-Identifier: GPL-3.0-only
"""Offline tests for packaging/fresh_sign.py."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import unittest
from unittest import mock
from tests.support.unix_text import setUpModule  # noqa: F401  unittest calls it

ROOT = Path(__file__).resolve().parents[3]


def _load(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


fresh_sign = _load('fresh_sign', 'packaging/fresh_sign.py')


def _populate_branch(directory: Path) -> None:
    (directory / 'servers').mkdir(parents=True, exist_ok=True)
    (directory / 'proxies').mkdir(parents=True, exist_ok=True)
    (directory / 'fresh.txt').write_text('vless://u@198.51.100.1:443#DE\n', encoding='utf-8')
    (directory / 'proxies.txt').write_text('http://198.51.100.2:8080\n', encoding='utf-8')
    (directory / 'servers' / 'DE.txt').write_text('vless://u@198.51.100.1:443#DE\n', encoding='utf-8')
    (directory / 'servers' / 'NL.txt').write_text('trojan://p@198.51.100.3:443#NL\n', encoding='utf-8')
    (directory / 'proxies' / 'http.txt').write_text('http://198.51.100.2:8080\n', encoding='utf-8')
    (directory / 'report.json').write_text('{"schema":1,"rows":[]}\n', encoding='utf-8')
    # Non-manifest files must not affect verification.
    (directory / 'README.md').write_text('readme\n', encoding='utf-8')
    (directory / 'servers' / 'badge.svg').write_text('<svg/>', encoding='utf-8')


class ManifestSigningTests(unittest.TestCase):
    def test_keep_fresh_signs_an_overlay_without_renewing_retained_lists(self):
        from proxy_workbench.unblock.sharing import iphone_profiles

        with tempfile.TemporaryDirectory() as work, contextlib.redirect_stdout(io.StringIO()):
            root = Path(work)
            base, updates = root / 'snapshot', root / 'updates'
            _populate_branch(base)
            link = 'trojan://demo@45.10.1.1:443?sni=ok.example#DE\n'
            (base / 'fresh.txt').write_text(link, encoding='utf-8')
            (updates / 'servers').mkdir(parents=True)
            signer = fresh_sign.Ed25519PrivateKey.generate()
            old, new = '2026-12-25T10:00:00Z', '2026-12-26T10:00:00Z'
            with mock.patch.object(fresh_sign.os, 'environ', {fresh_sign.ENV_KEY: signer.private_bytes_raw().hex()}):
                self.assertEqual(fresh_sign.main(['sign', '--dir', str(base), '--time', old]), 0)
                original = (base / 'fresh.txt').read_bytes()
                for name in ('reliable.txt', 'servers/DE.reliable.txt'):
                    (updates / name).write_bytes(b'checked\n')
                for name in ('iphone.json', 'iphone.yaml'):
                    (updates / name).write_bytes(b'{}')
                args = ['sign', '--dir', str(updates), '--time', new, '--base-dir', str(base)]
                with contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(fresh_sign.main(args), 1)
                self.assertFalse((updates / 'manifest.sig').exists())
                for name in ('reliable.txt', 'servers/DE.reliable.txt'):
                    (updates / name).write_text(link, encoding='utf-8')
                iphone_profiles.build_branch_profiles(updates)
                self.assertEqual(fresh_sign.main(args), 0)
                self.assertEqual((base / 'fresh.txt').read_bytes(), original)
                self.assertFalse((updates / 'fresh.txt').exists())
                for path in updates.rglob('*'):
                    if path.is_file():
                        (base / path.relative_to(updates)).write_bytes(path.read_bytes())
                self.assertTrue(fresh_sign.verify_directory(base, signer.public_key())[0])
                fresh_sign.sign_lists(base, signer, '2026-12-26T12:00:00Z')
                for name in ('reliable.txt', 'servers/DE.reliable.txt'):
                    self.assertTrue((base / name).read_bytes().startswith(f'# signed 1 {name} {new} '.encode()))
                with contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(fresh_sign.main(args), 1)
                self.assertFalse((updates / 'manifest.sig').exists())

    def test_verification_rejects_a_list_reached_through_a_directory_link(self):
        with tempfile.TemporaryDirectory() as work, contextlib.ExitStack() as stack:
            branch = Path(work) / 'branch'
            _populate_branch(branch)
            signer = fresh_sign.Ed25519PrivateKey.generate()
            manifest = fresh_sign.build_manifest(branch)
            (branch / 'manifest.txt').write_bytes(manifest)
            (branch / 'manifest.sig').write_text(fresh_sign.sign_bytes(signer, manifest), encoding='ascii')
            self.assertTrue(fresh_sign.verify_directory(branch, signer.public_key())[0])
            if os.name == 'nt':  # Windows can require administrator rights to create links.
                stack.enter_context(mock.patch.object(Path, 'is_symlink', lambda path: path == branch / 'servers'))
            else:
                outside = Path(work) / 'outside'
                (branch / 'servers').rename(outside)
                (branch / 'servers').symlink_to(outside, target_is_directory=True)
            self.assertFalse(fresh_sign.verify_directory(branch, signer.public_key())[0])

    def test_signature_and_manifest_fit_the_client_limits(self):
        from proxy_workbench.unblock.nodes import opens
        with tempfile.TemporaryDirectory() as work:
            branch = Path(work)
            _populate_branch(branch)
            signer = fresh_sign.Ed25519PrivateKey.generate()
            manifest = fresh_sign.build_manifest(branch)
            (branch / 'manifest.txt').write_bytes(manifest)
            signature = fresh_sign.sign_bytes(signer, manifest)
            (branch / 'manifest.sig').write_text(signature + ' ' * opens.SIG_MAX_BYTES, encoding='ascii')
            self.assertFalse(fresh_sign.verify_directory(branch, signer.public_key())[0])
            path = 'proxies/' + 'a' * 64
            rows = ''.join('0' * 64 + f' 1 {path}{i:04d}.txt\n' for i in range(2000))
            oversized = b'version 1\ntime 2026-12-23T12:00:00Z\n' + rows.encode('ascii')
            self.assertGreater(len(oversized), opens.MANIFEST_MAX_BYTES)
            with self.assertRaises(ValueError):
                fresh_sign.parse_manifest(oversized)

    def test_signed_list_limit_includes_the_header(self):
        from proxy_workbench.unblock.nodes import public_nodes
        self.assertEqual(fresh_sign.LIST_MAX_BYTES, public_nodes.MAX_BYTES)
        with tempfile.TemporaryDirectory() as work, mock.patch.object(fresh_sign, 'LIST_MAX_BYTES', 128):
            folder = Path(work)
            path = folder / 'fresh.txt'
            signer = fresh_sign.Ed25519PrivateKey.generate()
            for size in (110, 129):
                path.write_bytes(b'a' * size)
                with self.assertRaises(ValueError):
                    fresh_sign.sign_lists(folder, signer)
                self.assertEqual(path.read_bytes(), b'a' * size)

    def test_bad_snapshot_cannot_leave_a_previous_signature(self):
        with tempfile.TemporaryDirectory() as work, mock.patch.dict(os.environ, {fresh_sign.ENV_KEY: ''}):
            folder = Path(work)
            _populate_branch(folder)
            (folder / 'manifest.sig').write_text('stale', encoding='ascii')
            (folder / 'proxies' / 'two words.txt').write_bytes(b'data')
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(fresh_sign.main(['sign', '--dir', work]), 1)
            self.assertFalse((folder / 'manifest.sig').exists())

    def _set_env_key(self, value: str | None):
        old = os.environ.get(fresh_sign.ENV_KEY)
        if value is None:
            os.environ.pop(fresh_sign.ENV_KEY, None)
        else:
            os.environ[fresh_sign.ENV_KEY] = value
        return old

    def _restore_env_key(self, old: str | None):
        if old is None:
            os.environ.pop(fresh_sign.ENV_KEY, None)
        else:
            os.environ[fresh_sign.ENV_KEY] = old

    def _make_pair(self, tmp: Path, name: str = 'key.priv') -> tuple[str, str]:
        key_path = tmp / name
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            rc = fresh_sign.main(['new-key', str(key_path)])
        self.assertEqual(rc, 0)
        pub_hex = stdout.getvalue().strip()
        self.assertRegex(pub_hex, r'^[0-9a-f]{64}$')
        if os.name != 'nt':
            mode = stat.S_IMODE(key_path.stat().st_mode)
            self.assertEqual(mode, 0o600)
        priv_text = key_path.read_text(encoding='ascii').strip()
        self.assertNotIn(priv_text, pub_hex)
        return priv_text, pub_hex

    def test_sign_and_verify_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            priv, pub = self._make_pair(root)
            branch = root / 'branch'
            branch.mkdir()
            _populate_branch(branch)

            old = self._set_env_key(priv)
            try:
                stdout = io.StringIO()
                with contextlib.redirect_stdout(stdout):
                    rc = fresh_sign.main(['sign', '--dir', str(branch), '--time', '2026-12-23T12:00:00Z'])
                self.assertEqual(rc, 0)
                self.assertNotIn(priv, stdout.getvalue())
            finally:
                self._restore_env_key(old)

            manifest_text = (branch / 'manifest.txt').read_text(encoding='utf-8')
            lines = manifest_text.strip().splitlines()
            self.assertEqual(lines[0], 'version 1')
            self.assertEqual(lines[1], 'time 2026-12-23T12:00:00Z')
            paths = [line.split(' ')[2] for line in lines[2:]]
            self.assertEqual(
                paths,
                ['fresh.txt', 'proxies.txt', 'proxies/http.txt', 'report.json', 'servers/DE.txt', 'servers/NL.txt'],
            )
            self.assertTrue(all(re.fullmatch(r'[0-9a-f]{64} \d+ \S+', line) for line in lines[2:]))

            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = fresh_sign.main(['verify', '--dir', str(branch), '--public-key', pub])
            self.assertEqual(rc, 0)

    def test_changed_byte_missing_file_extra_file_and_other_key_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            priv1, pub1 = self._make_pair(root, 'k1.priv')
            _, pub2 = self._make_pair(root, 'k2.priv')
            branch = root / 'branch'
            branch.mkdir()
            _populate_branch(branch)

            old = self._set_env_key(priv1)
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(fresh_sign.main(['sign', '--dir', str(branch), '--time', '2026-12-23T12:00:00Z']), 0)
            finally:
                self._restore_env_key(old)

            # Wrong public key fails.
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(fresh_sign.main(['verify', '--dir', str(branch), '--public-key', pub2]), 1)

            # Changed byte in data file fails.
            orig_fresh = (branch / 'fresh.txt').read_bytes()
            (branch / 'fresh.txt').write_bytes(orig_fresh + b' ')
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(fresh_sign.main(['verify', '--dir', str(branch), '--public-key', pub1]), 1)
            (branch / 'fresh.txt').write_bytes(orig_fresh)

            orig_report = (branch / 'report.json').read_bytes()
            (branch / 'report.json').write_bytes(orig_report + b' ')
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(fresh_sign.main(['verify', '--dir', str(branch), '--public-key', pub1]), 1)
            (branch / 'report.json').write_bytes(orig_report)

            # Changed byte in manifest fails.
            orig_manifest = (branch / 'manifest.txt').read_bytes()
            (branch / 'manifest.txt').write_bytes(orig_manifest.replace(b'version 1', b'version 2', 1))
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(fresh_sign.main(['verify', '--dir', str(branch), '--public-key', pub1]), 1)
            (branch / 'manifest.txt').write_bytes(orig_manifest)

            # Missing listed file fails.
            nl_path = branch / 'servers' / 'NL.txt'
            nl_bytes = nl_path.read_bytes()
            nl_path.unlink()
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(fresh_sign.main(['verify', '--dir', str(branch), '--public-key', pub1]), 1)
            nl_path.write_bytes(nl_bytes)

            # Extra unlisted country file fails.
            extra_path = branch / 'servers' / 'FR.txt'
            extra_path.write_text('trojan://p@198.51.100.4:443#FR\n', encoding='utf-8')
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(fresh_sign.main(['verify', '--dir', str(branch), '--public-key', pub1]), 1)
            extra_path.unlink()

            # Extra unlisted proxy file fails.
            extra_proxy = branch / 'proxies' / 'socks5.txt'
            extra_proxy.write_text('socks5://198.51.100.5:1080\n', encoding='utf-8')
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(fresh_sign.main(['verify', '--dir', str(branch), '--public-key', pub1]), 1)
            extra_proxy.unlink()

            # Restored tree verifies cleanly again.
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(fresh_sign.main(['verify', '--dir', str(branch), '--public-key', pub1]), 0)

    def test_no_secret_and_invalid_secret(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            priv, _ = self._make_pair(root)
            branch = root / 'branch'
            branch.mkdir()
            _populate_branch(branch)

            # First create a stale signature.
            old = self._set_env_key(priv)
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(fresh_sign.main(['sign', '--dir', str(branch)]), 0)
            finally:
                self._restore_env_key(old)
            self.assertTrue((branch / 'manifest.sig').is_file())

            # Without LIST_SIGNING_KEY: exits 0, writes manifest.txt, removes stale manifest.sig, prints one line.
            old = self._set_env_key(None)
            try:
                stdout = io.StringIO()
                with contextlib.redirect_stdout(stdout):
                    rc = fresh_sign.main(['sign', '--dir', str(branch)])
                self.assertEqual(rc, 0)
            finally:
                self._restore_env_key(old)
            self.assertTrue((branch / 'manifest.txt').is_file())
            self.assertFalse((branch / 'manifest.sig').exists())
            self.assertEqual(len(stdout.getvalue().strip().splitlines()), 1)

            # Invalid secret fails without printing the secret value.
            bad_secret = 'not-a-real-ed25519-key-value-xyz'
            old = self._set_env_key(bad_secret)
            try:
                stderr = io.StringIO()
                with contextlib.redirect_stderr(stderr):
                    rc = fresh_sign.main(['sign', '--dir', str(branch)])
                self.assertEqual(rc, 1)
                self.assertNotIn(bad_secret, stderr.getvalue())
            finally:
                self._restore_env_key(old)
            self.assertFalse((branch / 'manifest.sig').exists())

    def test_sign_puts_a_signed_first_line_into_lists_of_servers_only(self):
        with tempfile.TemporaryDirectory() as folder:
            tmp = Path(folder)
            branch = tmp / 'branch'
            _populate_branch(branch)
            before = {name: (branch / name).read_bytes() for name in ('fresh.txt', 'servers/DE.txt', 'proxies.txt', 'proxies/http.txt')}
            key_path = tmp / 'key.priv'
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                self.assertEqual(fresh_sign.main(['new-key', str(key_path)]), 0)
            public = stdout.getvalue().strip()
            old = self._set_env_key(key_path.read_text())
            try:
                for _ in range(2):              # the second time replaces the line of the first
                    with contextlib.redirect_stdout(io.StringIO()):
                        self.assertEqual(fresh_sign.main(['sign', '--dir', str(branch)]), 0)
                        self.assertEqual(fresh_sign.main(['verify', '--dir', str(branch), '--public-key', public]), 0)
            finally:
                self._restore_env_key(old)
            for name in ('fresh.txt', 'servers/DE.txt'):
                raw = (branch / name).read_bytes()
                self.assertEqual(raw.count(b'# signed '), 1)
                self.assertEqual(raw.count(fresh_sign.RENEW), 1)
                self.assertEqual(fresh_sign.signed_list.proved(name, raw, (public,)), fresh_sign.RENEW + before[name])
            for name in ('proxies.txt', 'proxies/http.txt'):    # other programs read them, and know no comments
                self.assertEqual((branch / name).read_bytes(), before[name])


if __name__ == '__main__':
    unittest.main()

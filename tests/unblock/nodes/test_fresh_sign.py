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

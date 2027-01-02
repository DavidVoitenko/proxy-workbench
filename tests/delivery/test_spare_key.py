"""Tests for packaging/spare_key.py using temporary source copies and a fake gh CLI."""
from __future__ import annotations

import base64
from contextlib import redirect_stderr, redirect_stdout
import importlib.util
import io
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.delivery import spare_note
from proxy_workbench.unblock.nodes import signed_list

ROOT = Path(__file__).resolve().parents[2]


def load_tool():
    spec = importlib.util.spec_from_file_location('spare_key', ROOT / 'packaging/spare_key.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_fake_gh(folder: Path, record_path: Path, exit_code: int = 0, stderr_text: str = '',
                 echo_stdin_to_stderr: bool = False) -> Path:
    script = folder / 'fake_gh.py'
    script.write_text(f"""#!{sys.executable}
import json, os, sys
from pathlib import Path
data = sys.stdin.read()
Path({str(record_path)!r}).write_text(json.dumps({{
    'argv': sys.argv[1:],
    'stdin': data,
    'env_has_key': any('SPARE_SIGNING_KEY' in k or 'SPARE_SIGNING_KEY' in v for k, v in os.environ.items()),
}}), encoding='utf-8')
if {echo_stdin_to_stderr!r}:
    sys.stderr.write(f'error with {{data.strip()}}\\n')
elif {stderr_text!r}:
    sys.stderr.write({stderr_text!r} + '\\n')
raise SystemExit({exit_code})
""", encoding='utf-8')
    script.chmod(0o755)
    return script


class SpareKeyTool(unittest.TestCase):
    def setUp(self):
        self.tool = load_tool()
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.repo = self.tmp / 'repo'
        self.outside = self.tmp / 'outside'
        self.outside.mkdir()
        for rel in (self.tool.PY_REL, self.tool.JAVA_REL, self.tool.LIST_REL):
            dest = self.repo / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes((ROOT / rel).read_bytes())

    def test_real_repo_currently_has_placeholders_and_release_gate_is_wired(self):
        self.assertFalse(spare_note.configured())
        self.assertFalse(spare_note.release_ready())
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            code = self.tool.main(['--check'])
        self.assertEqual(code, 1)
        self.assertIn('placeholder', out.getvalue().lower())

        release_yml = (ROOT / '.github/workflows/release.yml').read_text(encoding='utf-8')
        gate = 'python packaging/spare_key.py --check'
        self.assertIn(gate, release_yml)
        self.assertLess(release_yml.index(gate), release_yml.index('Publish GitHub release'))

    def test_happy_path_sets_secret_via_stdin_writes_0600_backup_and_updates_both_sources(self):
        record = self.tmp / 'gh.json'
        gh = make_fake_gh(self.tmp, record)
        backup_path = self.outside / 'spare-backup.key'
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = self.tool.main([
                '--root', str(self.repo),
                '--gh', str(gh),
                '--backup-key', str(backup_path),
            ])
        self.assertEqual(code, 0, stderr.getvalue())
        self.assertEqual(stderr.getvalue(), '')

        seen = json.loads(record.read_text(encoding='utf-8'))
        self.assertEqual(seen['argv'], ['secret', 'set', 'SPARE_SIGNING_KEY', '--repo', 'DavidVoitenko/proxy-workbench'])
        self.assertFalse(seen['env_has_key'])

        primary_b64 = seen['stdin'].strip()
        primary_seed = base64.b64decode(primary_b64, validate=True)
        self.assertEqual(len(primary_seed), 32)
        primary_key = Ed25519PrivateKey.from_private_bytes(primary_seed)
        primary_pub = primary_key.public_key().public_bytes_raw().hex()

        self.assertTrue(backup_path.is_file())
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(backup_path.stat().st_mode), 0o600)
        backup_b64 = backup_path.read_text(encoding='ascii').strip()
        backup_seed = base64.b64decode(backup_b64, validate=True)
        self.assertEqual(len(backup_seed), 32)
        backup_key = Ed25519PrivateKey.from_private_bytes(backup_seed)
        backup_pub = backup_key.public_key().public_bytes_raw().hex()
        self.assertNotEqual(primary_pub, backup_pub)

        # Private material never appears in stdout, stderr, argv or repo files.
        combined = stdout.getvalue() + stderr.getvalue() + ' '.join(seen['argv'])
        for secret in (primary_b64, backup_b64, primary_seed.hex(), backup_seed.hex()):
            self.assertNotIn(secret, combined)
            for rel in (self.tool.PY_REL, self.tool.JAVA_REL):
                self.assertNotIn(secret, (self.repo / rel).read_text(encoding='utf-8'))

        # Public keys match in both Python and Java, and --check succeeds.
        py_keys, java_keys = self.tool._extract_keys(self.repo)
        self.assertEqual(py_keys, (primary_pub, backup_pub))
        self.assertEqual(java_keys, (primary_pub, backup_pub))
        self.assertEqual(self.tool.check_keys(self.repo), (primary_pub, backup_pub))

        # Both generated private keys verify a spare_note against the written public keys.
        for signer in (primary_key, backup_key):
            raw = spare_note.write(version='4.8.1', made=1_800_000_000, withdrawn=(), places={}, files={
                'proxy-workbench-4.8.1-linux-x86_64.AppImage': {
                    'size': 1, 'sha256': 'a' * 64, 'pieces': [[1, 'a' * 64]],
                }
            }, sign=signer.sign)
            self.assertEqual(spare_note.read(raw, keys=py_keys).version, '4.8.1')

        # Re-running without --force refuses to overwrite configured keys.
        out2 = io.StringIO()
        with redirect_stdout(out2), redirect_stderr(out2):
            self.assertEqual(self.tool.main([
                '--root', str(self.repo), '--gh', str(gh), '--backup-key', str(self.outside / 'second.key'),
            ]), 1)
        self.assertFalse((self.outside / 'second.key').exists())

    def test_refuses_backup_inside_repo_or_existing_or_symlink(self):
        record = self.tmp / 'gh.json'
        gh = make_fake_gh(self.tmp, record)
        existing = self.outside / 'exists.key'
        existing.write_text('old', encoding='utf-8')
        symlink = self.outside / 'link.key'
        symlink.symlink_to(existing)
        inside_link = self.outside / 'to-repo'
        inside_link.symlink_to(self.repo)

        for target in (self.repo / 'backup.key', inside_link / 'backup.key', existing, symlink):
            with self.subTest(target=str(target)):
                out = io.StringIO()
                with redirect_stdout(out), redirect_stderr(out):
                    code = self.tool.main(['--root', str(self.repo), '--gh', str(gh), '--backup-key', str(target)])
                self.assertEqual(code, 1)
                self.assertFalse(record.exists())

    def test_gh_failure_leaves_sources_untouched_removes_backup_and_scrubs_output(self):
        record = self.tmp / 'gh.json'
        gh = make_fake_gh(self.tmp, record, exit_code=1, echo_stdin_to_stderr=True)
        backup_path = self.outside / 'spare-backup.key'
        py_before = (self.repo / self.tool.PY_REL).read_text(encoding='utf-8')
        java_before = (self.repo / self.tool.JAVA_REL).read_text(encoding='utf-8')

        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = self.tool.main(['--root', str(self.repo), '--gh', str(gh), '--backup-key', str(backup_path)])
        self.assertEqual(code, 1)
        self.assertFalse(backup_path.exists())
        self.assertEqual((self.repo / self.tool.PY_REL).read_text(encoding='utf-8'), py_before)
        self.assertEqual((self.repo / self.tool.JAVA_REL).read_text(encoding='utf-8'), java_before)
        secret_in_stdin = json.loads(record.read_text(encoding='utf-8'))['stdin'].strip()
        self.assertNotIn(secret_in_stdin, out.getvalue() + err.getvalue())
        self.assertIn('[redacted]', err.getvalue())

    def test_check_catches_mismatch_duplicate_and_list_key_overlap(self):
        k1 = Ed25519PrivateKey.generate().public_key().public_bytes_raw().hex()
        k2 = Ed25519PrivateKey.generate().public_key().public_bytes_raw().hex()
        py_path = self.repo / self.tool.PY_REL
        java_path = self.repo / self.tool.JAVA_REL

        def write_pair(py_pair, java_pair):
            py_t = py_path.read_text(encoding='utf-8')
            py_path.write_text(self.tool._PY_KEYS_RE.sub(rf'\g<1>{py_pair[0]}\g<3>{py_pair[1]}\g<5>', py_t), encoding='utf-8')
            java_t = java_path.read_text(encoding='utf-8')
            java_path.write_text(self.tool._JAVA_KEYS_RE.sub(rf'\g<1>{java_pair[0]}\g<3>{java_pair[1]}\g<5>', java_t), encoding='utf-8')

        write_pair((k1, k2), (k1, k2))
        self.assertEqual(self.tool.check_keys(self.repo), (k1, k2))

        for bad_py, bad_java in (
            ((k1, k2), (k2, k1)),                                # mismatch
            ((k1, k1), (k1, k1)),                                # duplicate
            ((signed_list.KEYS[0], k2), (signed_list.KEYS[0], k2)),  # overlaps LIST_SIGNING_KEY
        ):
            with self.subTest(py=bad_py, java=bad_java):
                write_pair(bad_py, bad_java)
                with self.assertRaises(self.tool.KeyError_):
                    self.tool.check_keys(self.repo)


if __name__ == '__main__':
    unittest.main()

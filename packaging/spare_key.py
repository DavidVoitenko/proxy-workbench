"""Create or verify the dedicated Ed25519 key pair for spare update notes and `.pwpack` heads.

    python packaging/spare_key.py --backup-key /path/outside/repo/spare-backup.key
    python packaging/spare_key.py --check

The coordinator runs the first command once before releasing 4.8.0:
- Generates two Ed25519 key pairs in memory (active + backup).
- Pipes the active private seed directly to `gh secret set SPARE_SIGNING_KEY` via stdin.
- Writes the backup private seed to `--backup-key` (outside the repository) with mode 0600.
- Embeds the two public halves into `proxy_workbench/delivery/spare_note.py` and
  `native/android-vpn/src/update/SpareNote.java`.

Private key material is never printed, logged, passed in command-line arguments, or written into the repository.
"""
from __future__ import annotations

import argparse
import base64
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SECRET_NAME = 'SPARE_SIGNING_KEY'
DEFAULT_REPO = 'DavidVoitenko/proxy-workbench'
PY_REL = Path('proxy_workbench/delivery/spare_note.py')
JAVA_REL = Path('native/android-vpn/src/update/SpareNote.java')
LIST_REL = Path('proxy_workbench/unblock/nodes/signed_list.py')

_HEX64 = re.compile(r'[0-9a-f]{64}')
_PY_KEYS_RE = re.compile(r"(KEYS = \(')([^']*)(',\s*')([^']*)('\))")
_JAVA_KEYS_RE = re.compile(
    r'(public static final String\[\] KEYS = \{\s*")([^"]*)(",\s*")([^"]*)("\s*\};)'
)
_LIST_KEYS_RE = re.compile(r"KEYS = \('([0-9a-f]{64})',\s*'([0-9a-f]{64})'\)")


class KeyError_(Exception):
    """Safe error message guaranteed to contain no private key material."""


def _need(ok: bool, message: str) -> None:
    if not ok:
        raise KeyError_(message)


def _read_regular(path: Path) -> str:
    _need(not path.is_symlink() and path.is_file(), f'Expected a regular file: {path.name}')
    return path.read_text(encoding='utf-8')


def _atomic_write(path: Path, text: str) -> None:
    _need(not path.is_symlink() and not path.parent.is_symlink(), f'Unsafe path: {path.name}')
    fd, tmp_name = tempfile.mkstemp(prefix=f'.{path.name}.', dir=path.parent)
    try:
        if hasattr(os, 'fchmod'):
            os.fchmod(fd, 0o644)
        with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as handle:
            handle.write(text)
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _extract_keys(root: Path) -> tuple[tuple[str, str], tuple[str, str]]:
    py_text = _read_regular(root / PY_REL)
    java_text = _read_regular(root / JAVA_REL)
    py_match = _PY_KEYS_RE.search(py_text)
    java_match = _JAVA_KEYS_RE.search(java_text)
    _need(py_match is not None and _PY_KEYS_RE.search(py_text, py_match.end()) is None,
          f'Could not find unique KEYS tuple in {PY_REL}')
    _need(java_match is not None and _JAVA_KEYS_RE.search(java_text, java_match.end()) is None,
          f'Could not find unique KEYS array in {JAVA_REL}')
    return (py_match.group(2), py_match.group(4)), (java_match.group(2), java_match.group(4))


def _list_keys(root: Path) -> set[str]:
    list_path = root / LIST_REL
    if not list_path.is_file() or list_path.is_symlink():
        return set()
    match = _LIST_KEYS_RE.search(list_path.read_text(encoding='utf-8'))
    return {match.group(1), match.group(2)} if match else set()


def check_keys(root: Path) -> tuple[str, str]:
    """Return the validated (primary, backup) public hex keys, or raise KeyError_."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    py_keys, java_keys = _extract_keys(root)
    _need(py_keys == java_keys, 'Python and Java spare update keys do not match')
    for label, key in zip(('primary', 'backup'), py_keys):
        _need(bool(_HEX64.fullmatch(key)), f'Spare {label} public key is not configured (placeholder or invalid hex)')
        try:
            Ed25519PublicKey.from_public_bytes(bytes.fromhex(key))
        except ValueError as exc:
            raise KeyError_(f'Spare {label} public key is not a valid Ed25519 key') from exc
    _need(py_keys[0] != py_keys[1], 'Primary and backup spare update keys must differ')
    overlap = set(py_keys) & _list_keys(root)
    _need(not overlap, 'Spare update keys must be separate from server-list keys')
    return py_keys


def _write_backup_key(path: Path, encoded: bytes, root: Path) -> None:
    _need(not path.exists() and not path.is_symlink(), 'Backup key path already exists')
    resolved_root = root.resolve()
    resolved_target = path.resolve(strict=False)
    _need(not resolved_target.is_relative_to(resolved_root), 'Backup key must be saved outside the repository')
    _need(path.parent.is_dir() and not path.parent.is_symlink(), 'Backup key directory does not exist or is a symlink')
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0)
    fd = os.open(str(path), flags, 0o600)
    try:
        if hasattr(os, 'fchmod'):
            os.fchmod(fd, 0o600)
        with os.fdopen(fd, 'wb') as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        try:
            os.unlink(path)
        except OSError:
            pass
        raise


def _scrub(text: str, *secrets: str) -> str:
    cleaned = text or ''
    for item in secrets:
        if item:
            cleaned = cleaned.replace(item, '[redacted]')
    return cleaned


def setup_keys(
    *,
    backup_key: Path,
    repo: str = DEFAULT_REPO,
    root: Path = ROOT,
    gh: str = 'gh',
    force: bool = False,
) -> tuple[str, str]:
    """Generate two Ed25519 pairs in memory, store private halves safely, and update Python/Java public keys."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    _need(bool(re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repo)), 'Repository must be OWNER/NAME')
    py_keys, java_keys = _extract_keys(root)
    if not force:
        _need(not any(_HEX64.fullmatch(k) for k in (*py_keys, *java_keys)),
              'Spare update keys are already configured; pass --force to replace them')

    # Validate backup destination before generating or uploading anything.
    _need(not backup_key.exists() and not backup_key.is_symlink(), 'Backup key path already exists')
    _need(not backup_key.resolve(strict=False).is_relative_to(root.resolve()),
          'Backup key must be saved outside the repository')
    _need(backup_key.parent.is_dir() and not backup_key.parent.is_symlink(),
          'Backup key directory does not exist or is a symlink')

    primary = Ed25519PrivateKey.generate()
    backup = Ed25519PrivateKey.generate()
    raw = serialization.Encoding.Raw
    fmt = serialization.PrivateFormat.Raw
    enc = serialization.NoEncryption()
    primary_seed = primary.private_bytes(raw, fmt, enc)
    backup_seed = backup.private_bytes(raw, fmt, enc)
    primary_b64 = base64.b64encode(primary_seed).decode('ascii') + '\n'
    backup_b64 = base64.b64encode(backup_seed).decode('ascii') + '\n'
    primary_pub = primary.public_key().public_bytes_raw().hex()
    backup_pub = backup.public_key().public_bytes_raw().hex()
    _need(primary_pub != backup_pub, 'Generated keys collided')

    # Write backup private key with mode 0600 outside the repository first; remove it if gh fails.
    _write_backup_key(backup_key, backup_b64.encode('ascii'), root)
    try:
        done = subprocess.run(
            [gh, 'secret', 'set', SECRET_NAME, '--repo', repo],
            input=primary_b64,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        try:
            backup_key.unlink()
        except OSError:
            pass
        raise KeyError_(f'Failed to run {gh} secret set {SECRET_NAME}') from None

    if done.returncode != 0:
        try:
            backup_key.unlink()
        except OSError:
            pass
        detail = _scrub(done.stderr.strip().splitlines()[0] if done.stderr.strip() else '',
                        primary_b64.strip(), backup_b64.strip(), primary_seed.hex(), backup_seed.hex())
        suffix = f': {detail[:160]}' if detail else ''
        raise KeyError_(f'{gh} secret set {SECRET_NAME} failed (exit {done.returncode}){suffix}')

    py_path = root / PY_REL
    java_path = root / JAVA_REL
    py_orig = _read_regular(py_path)
    java_orig = _read_regular(java_path)
    py_next, py_count = _PY_KEYS_RE.subn(rf'\g<1>{primary_pub}\g<3>{backup_pub}\g<5>', py_orig)
    java_next, java_count = _JAVA_KEYS_RE.subn(rf'\g<1>{primary_pub}\g<3>{backup_pub}\g<5>', java_orig)
    _need(py_count == 1 and java_count == 1, 'Failed to update source key slots')

    _atomic_write(py_path, py_next)
    try:
        _atomic_write(java_path, java_next)
        checked = check_keys(root)
    except BaseException:
        _atomic_write(py_path, py_orig)
        _atomic_write(java_path, java_orig)
        raise
    return checked


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
                                     allow_abbrev=False)
    parser.add_argument('--check', action='store_true',
                        help='verify that Python and Java contain matching, valid, non-placeholder spare keys')
    parser.add_argument('--backup-key', type=Path,
                        help='path outside the repository for the backup Ed25519 private key (mode 0600)')
    parser.add_argument('--repo', default=DEFAULT_REPO, help='GitHub repository OWNER/NAME')
    parser.add_argument('--root', type=Path, default=ROOT, help='repository root directory')
    parser.add_argument('--gh', default='gh', help='path to the gh CLI executable')
    parser.add_argument('--force', action='store_true', help='replace already-configured keys')
    args = parser.parse_args(argv)
    try:
        if args.check:
            primary, backup = check_keys(args.root)
            print(f'Spare update keys OK: primary={primary} backup={backup}')
            return 0
        if args.backup_key is None:
            parser.error('--backup-key is required unless --check is set')
        primary, backup = setup_keys(
            backup_key=args.backup_key,
            repo=args.repo,
            root=args.root,
            gh=args.gh,
            force=args.force,
        )
        print(f'Stored {SECRET_NAME} via {args.gh} and wrote backup key with mode 0600.')
        print(f'primary={primary}')
        print(f'backup={backup}')
        return 0
    except KeyError_ as error:
        print(str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())

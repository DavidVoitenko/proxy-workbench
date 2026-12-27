"""Build, sign and verify manifest.txt and manifest.sig for the `servers` branch.

    python packaging/fresh_sign.py new-key PATH
    python packaging/fresh_sign.py sign --dir DIR [--time UTC] [--base-dir PREVIOUS]
    python packaging/fresh_sign.py verify --dir DIR (--public-key KEY | --public-key-file PATH)

`sign` also puts a signed first line into every list of servers (proxy_workbench/unblock/nodes/signed_list.py). The apps
prove a list from a mirror with that line, because a mirror keeps the files of a branch for different times. The line
behind it asks the apps of other people to renew the list, see RENEW.

The private key is read only from the LIST_SIGNING_KEY environment variable during `sign`.
It is never passed on the command line, printed, or written to a file by `sign`.
"""
from __future__ import annotations

import argparse
import base64
import binascii
import datetime
import hashlib
import os
from pathlib import Path
import re
import sys
import tempfile

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives import serialization

# The isolated signer must import its own sibling validators, never the download directory.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from proxy_workbench.unblock.nodes import opens, signed_list  # noqa: E402

MANIFEST_VERSION = 1
MANIFEST_NAME = 'manifest.txt'
SIGNATURE_NAME = 'manifest.sig'
MANIFEST_MAX_BYTES = opens.MANIFEST_MAX_BYTES
SIG_MAX_BYTES = opens.SIG_MAX_BYTES
LIST_MAX_BYTES = 8 * 1024 * 1024
ENV_KEY = 'LIST_SIGNING_KEY'
#: Hours between two renewals, for the apps that take a list by its address. Hiddify never renews a list without this line.
#: A new list appears every three hours, but Hiddify connects again after each renewal, so it is asked half as often.
RENEW = b'#profile-update-interval: 6\n'

_STATS = ('fresh.json', 'history.json', 'life.json', 'proxies.json', 'stability.json', 'proxy-lists.json')
_ROOT_FILES = (*_STATS, 'fresh.txt', 'iphone.json', 'iphone.yaml', 'opens.json', 'proxies.txt', 'reliable.txt', 'report.json')
_SERVER_MANIFEST_RE = re.compile(r'^[A-Z]{2}\.(?:txt|reliable\.txt|json|yaml)$')
_GROUPS_RE = re.compile(r'iphone(?:\.(?:[a-z]{2}|zh-CN))?\.(?:json|yaml)|iphone\.(?:srs|mrs|LICENSE)')
_BADGE_RE = re.compile(r'servers/(?:badge|checked|countries)(?:\.ru)?\.svg')
_ENTRY_RE = re.compile(r'^([0-9a-f]{64}) (\d+) ([A-Za-z0-9_./-]+)$')
_HEX_RE = re.compile(r'^[0-9a-fA-F]{64}$')


def _is_manifest_path(rel_path: str) -> bool:
    if rel_path in _ROOT_FILES:
        return True
    parts = rel_path.split('/')
    if len(parts) != 2:
        return False
    folder, name = parts
    if folder == 'servers':
        return bool(_SERVER_MANIFEST_RE.fullmatch(name) or _GROUPS_RE.fullmatch(name))
    if folder == 'proxies':
        return name in ('telegram.json', 'countries.json') or (
            not name.startswith('.') and '..' not in name and bool(re.fullmatch(r'[A-Za-z0-9_.-]+\.txt', name)))
    return False


def snapshot_sizes(directory: Path, *, limit: int = 16 * 1024 * 1024) -> dict[str, int]:
    """Bound a snapshot before reading lists, following no links."""
    from proxy_workbench.unblock.sharing import iphone_profiles as profiles

    size = count = 0
    sizes = {}
    limits = {MANIFEST_NAME: MANIFEST_MAX_BYTES, SIGNATURE_NAME: SIG_MAX_BYTES,
              'fresh.json': 256 * 1024, 'proxies.json': 256 * 1024}
    for folder in (directory, directory / 'servers', directory / 'proxies'):
        if folder.is_symlink():
            raise ValueError('Unsafe snapshot directory')
        if not folder.exists():
            continue
        for path in folder.iterdir():
            if folder == directory and path.name in ('.git', 'servers', 'proxies'):
                continue
            # Git control files are unsigned and can change the next checkout or staging.
            if path.name.startswith('.') or path.is_symlink() or not path.is_file():
                raise ValueError('Unsafe snapshot file')
            info = path.stat()
            name = path.relative_to(directory).as_posix()
            # The full job stages these two folders wholesale, including the public badges.
            if info.st_nlink != 1 or (name not in ('README.md', MANIFEST_NAME, SIGNATURE_NAME)
                                     and not _is_manifest_path(name) and not _BADGE_RE.fullmatch(name)):
                raise ValueError('Unexpected snapshot file')
            length = info.st_size
            count += 1
            size += length
            if count > 2048 or size > limit or length > limits.get(path.name, profiles.MAX_INPUT_BYTES):
                raise ValueError('Oversized snapshot')
            # The full job measures the branch before adding the report and signatures.
            if name in ('report.json', 'manifest.txt', 'manifest.sig'):
                continue
            if name in ('fresh.txt', 'reliable.txt') or (folder == directory / 'servers' and path.suffix == '.txt'):
                with path.open('rb') as stream:
                    head = stream.readline(8192)
                    if head.startswith(b'# signed 1 ') and stream.readline(128) == RENEW:
                        length -= len(head) + len(RENEW)
            sizes[name] = length
    return sizes


def collect_manifest_files(directory: Path) -> list[str]:
    """Return sorted relative POSIX paths covered by the manifest inside `directory`."""
    found: list[str] = []
    for name in _ROOT_FILES:
        path = directory / name
        if path.is_file() and not path.is_symlink():
            found.append(name)
    for folder in ('servers', 'proxies'):
        parent = directory / folder
        if not parent.is_symlink() and parent.is_dir():
            for entry in parent.iterdir():
                rel_path = f'{folder}/{entry.name}'
                if _is_manifest_path(rel_path) and not entry.is_symlink() and entry.is_file():
                    found.append(rel_path)
    return sorted(found)


def _sha256_and_size(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(65_536), b''):
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def _stamp(timestamp: str | None) -> str:
    if timestamp is None:
        return datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    if not isinstance(timestamp, str) or not timestamp.isascii() or opens.parse_utc(timestamp) is None:
        raise ValueError('Timestamp must be YYYY-MM-DDTHH:MM:SSZ')
    return timestamp


def build_manifest(directory: Path, *, timestamp: str | None = None, base_dir: Path | None = None) -> bytes:
    """Cover the resulting snapshot, including untouched files from an optional base."""
    stamp = _stamp(timestamp)
    lines = [f'version {MANIFEST_VERSION}', f'time {stamp}']
    files = {path: base_dir / path for path in collect_manifest_files(base_dir)} if base_dir else {}
    files.update({path: directory / path for path in collect_manifest_files(directory)})
    for rel_path, path in sorted(files.items()):
        if not _is_manifest_path(rel_path) or not re.fullmatch(r'[A-Za-z0-9_./-]+', rel_path):
            raise ValueError('Disallowed manifest path')
        digest, size = _sha256_and_size(path)
        lines.append(f'{digest} {size} {rel_path}')
    data = ('\n'.join(lines) + '\n').encode('utf-8')
    if len(data) > MANIFEST_MAX_BYTES:
        raise ValueError('Manifest too large')
    return data


def parse_manifest(raw: bytes) -> tuple[int, str, list[tuple[str, int, str]]]:
    """Validate and parse manifest.txt bytes into (version, time, [(sha256, size, rel_path)])."""
    if len(raw) > MANIFEST_MAX_BYTES:
        raise ValueError('Manifest too large')
    try:
        text = raw.decode('utf-8')
    except UnicodeDecodeError as exc:
        raise ValueError('Manifest is not valid UTF-8') from exc
    if not text.endswith('\n') or '\r' in text:
        raise ValueError('Manifest must use LF line endings and end with newline')
    lines = text[:-1].split('\n')
    if len(lines) < 2:
        raise ValueError('Manifest is too short')
    if lines[0] != f'version {MANIFEST_VERSION}':
        raise ValueError('Unsupported manifest version')
    if not lines[1].startswith('time '):
        raise ValueError('Missing manifest timestamp')
    stamp = _stamp(lines[1][5:])

    entries: list[tuple[str, int, str]] = []
    seen_paths: set[str] = set()
    prev_path: str | None = None
    for line in lines[2:]:
        match = _ENTRY_RE.fullmatch(line)
        if match is None:
            raise ValueError('Invalid manifest entry line')
        digest, size_text, rel_path = match.groups()
        if not _is_manifest_path(rel_path):
            raise ValueError('Disallowed manifest path')
        if rel_path in seen_paths:
            raise ValueError('Duplicate manifest path')
        if prev_path is not None and rel_path < prev_path:
            raise ValueError('Manifest paths are not sorted')
        seen_paths.add(rel_path)
        prev_path = rel_path
        entries.append((digest, int(size_text), rel_path))
    return MANIFEST_VERSION, stamp, entries


def _load_private_key(raw_value: str) -> Ed25519PrivateKey:
    text = raw_value.strip()
    if not text:
        raise ValueError('Empty signing key')
    if '-----BEGIN' in text:
        key = serialization.load_pem_private_key(text.encode('utf-8'), None)
        if not isinstance(key, Ed25519PrivateKey):
            raise ValueError('Signing key must be Ed25519')
        return key
    if _HEX_RE.fullmatch(text):
        return Ed25519PrivateKey.from_private_bytes(bytes.fromhex(text))
    try:
        decoded = base64.b64decode(text.encode('ascii'), validate=True)
    except (binascii.Error, ValueError, UnicodeEncodeError) as exc:
        raise ValueError('Invalid signing key encoding') from exc
    if len(decoded) != 32:
        raise ValueError('Raw Ed25519 private key must be 32 bytes')
    return Ed25519PrivateKey.from_private_bytes(decoded)


def _load_public_key(raw_value: str) -> Ed25519PublicKey:
    text = raw_value.strip()
    if not text:
        raise ValueError('Empty public key')
    if '-----BEGIN' in text:
        key = serialization.load_pem_public_key(text.encode('utf-8'))
        if not isinstance(key, Ed25519PublicKey):
            raise ValueError('Public key must be Ed25519')
        return key
    if _HEX_RE.fullmatch(text):
        return Ed25519PublicKey.from_public_bytes(bytes.fromhex(text))
    try:
        decoded = base64.b64decode(text.encode('ascii'), validate=True)
    except (binascii.Error, ValueError, UnicodeEncodeError) as exc:
        raise ValueError('Invalid public key encoding') from exc
    if len(decoded) != 32:
        raise ValueError('Raw Ed25519 public key must be 32 bytes')
    return Ed25519PublicKey.from_public_bytes(decoded)


def sign_bytes(private_key: Ed25519PrivateKey, data: bytes) -> str:
    """Return base64-encoded Ed25519 signature over exact bytes with trailing newline."""
    sig = private_key.sign(data)
    return base64.b64encode(sig).decode('ascii') + '\n'


def sign_lists(directory: Path, private_key: Ed25519PrivateKey, timestamp: str | None = None) -> None:
    """Put the signed first line and RENEW into every list of servers. The apps ask for the signature of a mirror."""
    stamp = _stamp(timestamp)
    for rel_path in collect_manifest_files(directory):
        if rel_path not in ('fresh.txt', 'reliable.txt') and not (rel_path.startswith('servers/') and rel_path.endswith('.txt')):
            continue            # JSON/YAML profiles and proxy lists must stay free of comment headers
        path = directory / rel_path
        with path.open('rb') as stream:
            raw = stream.read(LIST_MAX_BYTES + 1)
        if len(raw) > LIST_MAX_BYTES:
            raise ValueError('Server list too large')
        body = RENEW + re.sub(rb'\A(?:#[^\n]*\n)+', b'', raw)  # a retained list has both headers
        # Re-publishing a retained shortlist does not mean its servers were checked again.
        previous = re.match(rb'# signed 1 (\S+) ([0-9T:Z-]{20}) ', raw) if rel_path.endswith('reliable.txt') else None
        checked = min(stamp, previous[2].decode('ascii')) if previous and previous[1] == rel_path.encode('ascii') else stamp
        signed = signed_list.head(rel_path, body, checked, private_key.sign) + body
        if len(signed) > LIST_MAX_BYTES:
            raise ValueError('Signed server list too large')
        _atomic_write_bytes(path, signed)


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    fd, tmp_name = tempfile.mkstemp(prefix=f'.{path.name}.', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as handle:
            handle.write(data)
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _remove_if_exists(path: Path) -> None:
    try:
        path.unlink()
    except FileNotFoundError:
        pass


def verify_directory(directory: Path, public_key: Ed25519PublicKey, *, previous_full=False) -> tuple[bool, str]:
    """Verify manifest.sig, manifest.txt structure, file hashes, sizes, and exact file set."""
    manifest_path = directory / MANIFEST_NAME
    sig_path = directory / SIGNATURE_NAME
    try:
        snapshot_sizes(directory)
    except (ValueError, OSError):
        return False, 'Unsafe snapshot directory.'
    if manifest_path.is_symlink() or not manifest_path.is_file():
        return False, 'Missing manifest.txt.'
    if sig_path.is_symlink() or not sig_path.is_file():
        return False, 'Missing manifest.sig.'

    try:
        with manifest_path.open('rb') as stream:
            manifest_bytes = stream.read(MANIFEST_MAX_BYTES + 1)
        with sig_path.open('rb') as stream:
            signature = stream.read(SIG_MAX_BYTES + 1)
        if len(manifest_bytes) > MANIFEST_MAX_BYTES or len(signature) > SIG_MAX_BYTES:
            return False, 'Manifest or signature too large.'
        sig_text = signature.decode('ascii').strip()
        sig_bytes = base64.b64decode(sig_text.encode('ascii'), validate=True)
    except (OSError, UnicodeError, binascii.Error, ValueError):
        return False, 'Invalid manifest.sig encoding.'
    if len(sig_bytes) != 64:
        return False, 'Invalid signature length.'
    try:
        public_key.verify(sig_bytes, manifest_bytes)
    except InvalidSignature:
        return False, 'Signature check failed.'

    try:
        _, _, entries = parse_manifest(manifest_bytes)
    except ValueError as exc:
        return False, f'Invalid manifest: {exc}.'

    # Check membership before opening a file. Its parent directory may be a link.
    actual_paths = set(collect_manifest_files(directory))
    listed_paths = {path for _, _, path in entries}
    missing = sorted(listed_paths - actual_paths)
    if missing:
        return False, f'Missing file: {missing[0]}.'
    # Only the full builder can replace the unsigned metadata of a legacy snapshot.
    if previous_full and not listed_paths.intersection(_STATS):
        actual_paths.difference_update(_STATS, ('proxies/telegram.json', 'proxies/countries.json'))
        actual_paths = {name for name in actual_paths if not name.startswith('servers/iphone.')}
    extra = sorted(actual_paths - listed_paths)
    if extra:
        return False, f'Extra file: {extra[0]}.'
    for expected_hash, expected_size, rel_path in entries:
        target = directory / rel_path
        if target.is_symlink() or not target.is_file():
            return False, f'Missing file: {rel_path}.'
        if target.stat().st_size != expected_size:
            return False, f'Size mismatch: {rel_path}.'
        actual_hash, actual_size = _sha256_and_size(target)
        if actual_size != expected_size:
            return False, f'Size mismatch: {rel_path}.'
        if actual_hash != expected_hash:
            return False, f'Hash mismatch: {rel_path}.'

    return True, 'Manifest and signature are valid.'


def _cmd_new_key(path: Path) -> int:
    private_key = Ed25519PrivateKey.generate()
    seed = private_key.private_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PrivateFormat.Raw,
        encryption_algorithm=serialization.NoEncryption(),
    )
    pub_hex = private_key.public_key().public_bytes_raw().hex()
    encoded = (base64.b64encode(seed).decode('ascii') + '\n').encode('ascii')

    path.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    try:
        fd = os.open(str(path), flags, 0o600)
    except FileExistsError:
        print('Key file already exists.', file=sys.stderr)
        return 1
    try:
        if hasattr(os, 'fchmod'):
            os.fchmod(fd, 0o600)
        with os.fdopen(fd, 'wb') as handle:
            handle.write(encoded)
    except BaseException:
        _remove_if_exists(path)
        raise
    print(pub_hex)
    return 0


def _only_short_updates(directory: Path) -> bool:
    """Keep the signing scope identical to the files the short job can stage."""
    from proxy_workbench.unblock.sharing import iphone_profiles as profiles

    roots = {'reliable.txt', 'iphone.json', 'iphone.yaml'}
    files = set()
    text_bytes = profile_bytes = 0
    for folder in (directory, directory / 'servers'):
        if folder.is_symlink():
            return False
        if not folder.exists():
            continue
        for path in folder.iterdir():
            if path.is_symlink():
                return False
            if folder == directory and path.name == 'servers' and path.is_dir():
                continue
            if not path.is_file():
                return False
            name = path.relative_to(directory).as_posix()
            if name in (MANIFEST_NAME, SIGNATURE_NAME):
                continue
            if name not in roots and not re.fullmatch(r'servers/[A-Z]{2}\.(?:reliable\.txt|json|yaml)', name):
                return False
            size = path.stat().st_size
            if not size:
                return False
            if path.suffix == '.txt':
                text_bytes += size
            else:
                if size > profiles.MAX_PROFILE_BYTES:
                    return False
                profile_bytes += size
            files.add(name)
    json_stems = {name.removesuffix('.json') for name in files if name.endswith('.json')}
    yaml_stems = {name.removesuffix('.yaml') for name in files if name.endswith('.yaml')}
    return (roots <= files and json_stems == yaml_stems and text_bytes <= profiles.MAX_INPUT_BYTES
            and profile_bytes <= profiles.MAX_PROFILES_TOTAL_BYTES)


def _cmd_sign(directory: Path, timestamp: str | None, base_dir: Path | None = None) -> int:
    if directory.is_symlink() or not directory.is_dir():
        print('Target directory does not exist.', file=sys.stderr)
        return 1
    sig_path = directory / SIGNATURE_NAME
    if base_dir is not None:
        if base_dir.is_symlink() or directory.resolve().is_relative_to(base_dir.resolve()):
            print('Sign updates outside the base snapshot.', file=sys.stderr)
            return 1
    try:
        timestamp = _stamp(timestamp)
    except ValueError:
        print('Invalid manifest timestamp.', file=sys.stderr)
        return 1
    _remove_if_exists(sig_path)
    try:
        snapshot_sizes(directory)
    except (OSError, ValueError):
        print('Unsafe or oversized snapshot.', file=sys.stderr)
        return 1
    if base_dir is not None and not _only_short_updates(directory):
        print('Unexpected or missing update files.', file=sys.stderr)
        return 1
    raw_key = os.environ.get(ENV_KEY, '')
    try:
        private_key = _load_private_key(raw_key) if raw_key.strip() else None
    except Exception:
        _remove_if_exists(sig_path)
        print(f'{ENV_KEY} is not a valid Ed25519 private key.', file=sys.stderr)
        return 1
    if base_dir is not None:
        # A partial renewal must never downgrade or bless an unverified snapshot.
        if private_key is None or not verify_directory(base_dir, private_key.public_key())[0]:
            print('Cannot sign updates without a verified base and its signing key.', file=sys.stderr)
            return 1
        from fresh_iphone import verify_updates

        try:
            verify_updates(directory, base_dir)
        except (OSError, ValueError, RecursionError, OverflowError):
            print('Unsafe or inconsistent profile update.', file=sys.stderr)
            return 1
    try:
        if private_key is not None:
            sign_lists(directory, private_key, timestamp)
        manifest_bytes = build_manifest(directory, timestamp=timestamp, base_dir=base_dir)
        _atomic_write_bytes(directory / MANIFEST_NAME, manifest_bytes)
        # The next renewal reads the headers and the manifest within the same limits.
        snapshot_sizes(directory)
    except (OSError, ValueError):
        _remove_if_exists(sig_path)
        print('Cannot build a valid snapshot.', file=sys.stderr)
        return 1
    if private_key is None:
        _remove_if_exists(sig_path)
        print(f'{ENV_KEY} is not set; wrote {MANIFEST_NAME} without {SIGNATURE_NAME}.')
        return 0

    sig_text = sign_bytes(private_key, manifest_bytes)
    _atomic_write_bytes(sig_path, sig_text.encode('ascii'))
    print(f'Wrote {MANIFEST_NAME} and {SIGNATURE_NAME}.')
    return 0


def _cmd_verify(directory: Path, public_key_value: str | None, public_key_file: Path | None) -> int:
    if public_key_file is not None:
        try:
            raw_pub = public_key_file.read_text(encoding='utf-8')
        except (OSError, UnicodeError):
            print('Cannot read public key file.', file=sys.stderr)
            return 1
    else:
        raw_pub = public_key_value or ''
    try:
        public_key = _load_public_key(raw_pub)
    except Exception:
        print('Invalid Ed25519 public key.', file=sys.stderr)
        return 1

    ok, message = verify_directory(directory, public_key)
    if ok:
        print(message)
        return 0
    print(message, file=sys.stderr)
    return 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)

    p_new = sub.add_parser('new-key', help='generate a new Ed25519 key pair')
    p_new.add_argument('path', type=Path, help='output path for private key (mode 0600)')

    p_sign = sub.add_parser('sign', help='write manifest.txt and manifest.sig')
    p_sign.add_argument('--dir', type=Path, required=True, help='directory with branch files')
    p_sign.add_argument('--base-dir', type=Path, help='signed snapshot to overlay without re-signing old lists')
    p_sign.add_argument('--time', default=None, help='optional UTC timestamp YYYY-MM-DDTHH:MM:SSZ')

    p_verify = sub.add_parser('verify', help='verify manifest.txt and manifest.sig')
    p_verify.add_argument('--dir', type=Path, required=True, help='directory with branch files')
    key_group = p_verify.add_mutually_exclusive_group(required=True)
    key_group.add_argument('--public-key', default=None, help='Ed25519 public key (hex or base64)')
    key_group.add_argument('--public-key-file', type=Path, default=None, help='file containing Ed25519 public key')

    args = parser.parse_args(argv)
    if args.command == 'new-key':
        return _cmd_new_key(args.path)
    if args.command == 'sign':
        return _cmd_sign(args.dir, args.time, args.base_dir)
    if args.command == 'verify':
        return _cmd_verify(args.dir, args.public_key, args.public_key_file)
    return 1


if __name__ == '__main__':
    raise SystemExit(main())

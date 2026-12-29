"""Preview, fetch or stage a signed desktop update, or manage an encrypted recovery point."""
from __future__ import annotations

import argparse
import base64
from contextlib import closing, contextmanager
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import sqlite3
import stat
import sys

from proxy_workbench.desktop import host as desktop
from proxy_workbench.base.branding import PRODUCT_VERSION, PROJECT_URL
from proxy_workbench.base.i18n import utf8_output
from proxy_workbench.base.paths import snapshot_time_ns


# Set only in the staging tree for an operator-pinned build. The Desktop
# publisher is a separate trust decision from the asset publisher.
_BUILTIN_PUBLISHER = None

FIELDS = frozenset(('product', 'version', 'url', 'size', 'sha256', 'channel', 'min_data_schema',
                    'max_data_schema', 'target_data_schema', 'key_id', 'signature'))
MAX_MANIFEST = 64 * 1024
FETCH_TARGETS = {'macos-arm64': 'macos-arm64.dmg', 'macos-x86_64': 'macos-x86_64.dmg',
                 'windows-x64': 'windows-x64-setup.exe'}
TARGETS = tuple(FETCH_TARGETS.values())
CATALOG = 'proxy-workbench-update-catalog-v1'
VERSION = re.compile(r'(?:0|[1-9][0-9]{0,8})(?:\.(?:0|[1-9][0-9]{0,8})){2}')
ROLLBACK = (
    'Before any change, stop all writers and verify a separate backup of the database and settings.',
    'Keep the previous program intact until the new version has launched and opened its data successfully.',
    'On failure, preserve the newer data separately. Restore the previous program with its verified backup.',
    'Never open a newer database with an older program or change its schema version manually.',
)


class Refusal(Exception):
    pass


def _unique(items):
    result = {}
    for key, value in items:
        if key in result:
            raise Refusal('duplicate_manifest_key')
        result[key] = value
    return result


def _stamp(path):
    if str(path).startswith(('//', '\\\\')):
        raise Refusal('local_file_required')
    return _file_stamp(path.lstat())


def _file_stamp(info):
    if (not stat.S_ISREG(info.st_mode) or not info.st_size
            or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise Refusal('local_file_required')
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, snapshot_time_ns(info)


def _require_unchanged(path, before):
    try:
        if _stamp(path) == before:
            return
    except (OSError, Refusal):
        pass
    raise Refusal('changed_during_check')


@contextmanager
def _checked_open(path, before):
    """Check the opened object too. Path checks alone can miss temporary substitutions."""
    flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    with os.fdopen(os.open(path, flags), 'rb') as stream:
        opened = os.fstat(stream.fileno())
        if _file_stamp(opened) != before:
            raise Refusal('changed_during_check')
        yield stream
        after = os.fstat(stream.fileno())
        if after.st_ctime_ns != opened.st_ctime_ns or _file_stamp(after) != before:
            raise Refusal('changed_during_check')
        _require_unchanged(path, before)


def _digest(stream, size):
    digest = hashlib.sha256()
    remaining = size
    while remaining:
        block = stream.read(min(remaining, desktop.READ_CHUNK))
        if not block:
            raise Refusal('changed_during_check')
        remaining -= len(block)
        digest.update(block)
    return digest.hexdigest()


def _signed_fields(payload, *, catalog=False):
    fields = {key: value for key, value in payload.items() if key != 'signature'}
    prefix = CATALOG.encode('ascii') if catalog else b'proxy-workbench-update-v1'
    return prefix + b'\0' + json.dumps(
        fields, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode('utf-8')


def _publisher_key(public):
    """A provisioned build cannot be redirected by a workspace or CLI option."""
    if _BUILTIN_PUBLISHER is not None:
        if type(_BUILTIN_PUBLISHER) is not bytes or len(_BUILTIN_PUBLISHER) != 32:
            raise Refusal('trusted_public_key_required')
        if public is None:
            return _BUILTIN_PUBLISHER.hex()
    if type(public) is not str or not re.fullmatch('[a-fA-F0-9]{64}', public):
        raise Refusal('trusted_public_key_required')
    if _BUILTIN_PUBLISHER is not None and bytes.fromhex(public) != _BUILTIN_PUBLISHER:
        raise Refusal('publisher_key_mismatch')
    return public


def _verify_publisher(payload, publisher_key, *, catalog=False):
    public = bytes.fromhex(_publisher_key(publisher_key))
    try:
        from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    except (ImportError, OSError):
        raise Refusal('signature_check_unavailable') from None
    if 'transition' in payload:
        from . import publisher_transition

        try:
            version = payload['version']
            signer = publisher_transition.verify(payload['transition'], public, version, allow_successor=True,
                                                  archived=not catalog and version == PRODUCT_VERSION)
        except (InvalidSignature, UnsupportedAlgorithm, ValueError, TypeError):
            raise Refusal('invalid_publisher_transition') from None
        if signer != public and desktop.compare_versions(version, PRODUCT_VERSION) <= 0:
            raise Refusal('newer_stable_version_required')
        public = signer
    if payload.get('key_id') != hashlib.sha256(public).hexdigest():
        raise Refusal('publisher_key_mismatch')
    try:
        signature = base64.b64decode(payload['signature'], validate=True)
        if base64.b64encode(signature).decode('ascii') != payload['signature']:
            raise Refusal('invalid_publisher_signature')
        Ed25519PublicKey.from_public_bytes(public).verify(signature, _signed_fields(payload, catalog=catalog))
    except (InvalidSignature, UnsupportedAlgorithm, ValueError, TypeError):
        raise Refusal('invalid_publisher_signature') from None


def _verify_pointer(payload, publisher_key, *, require_newer):
    if not isinstance(payload, dict) or not payload.get('signature') or not payload.get('key_id'):
        raise Refusal('signed_update_manifest_required')
    if (set(payload) - {'transition'} != FIELDS or payload['product'] != 'proxy-workbench'
            or payload['channel'] != 'stable'):
        raise Refusal('invalid_manifest')
    candidate = desktop.read_manifest(payload)
    if not VERSION.fullmatch(candidate.version) or (
            require_newer and desktop.compare_versions(candidate.version, PRODUCT_VERSION) <= 0):
        raise Refusal('newer_stable_version_required')
    target = payload['target_data_schema']
    if (candidate.size is None or candidate.min_data_schema is None or candidate.max_data_schema is None
            or type(target) is not int or not 1 <= candidate.min_data_schema <= target <= candidate.max_data_schema):
        raise Refusal('invalid_schema_contract')
    _verify_publisher(payload, publisher_key)
    return candidate


def _verify_catalog(payload, publisher_key, *, require_newer):
    """Authenticate membership and every v1 pointer before selecting a local path."""
    if (not isinstance(payload, dict)
            or set(payload) - {'transition'} != {'format', 'version', 'entries', 'key_id', 'signature'}
            or payload['format'] != CATALOG or not isinstance(payload['version'], str)
            or not VERSION.fullmatch(payload['version']) or not isinstance(payload['entries'], dict)
            or not 1 <= len(payload['entries']) <= len(TARGETS)):
        raise Refusal('invalid_catalog')
    _verify_publisher(payload, publisher_key, catalog=True)
    version = payload['version']
    allowed = {f'proxy-workbench-{version}-{suffix}' for suffix in TARGETS}
    candidates = {}
    schemas = set()
    for name, entry in payload['entries'].items():
        candidate = _verify_pointer(entry, publisher_key, require_newer=require_newer)
        if (name not in allowed or candidate.version != version or candidate.key_id != payload['key_id']
                or entry.get('transition') != payload.get('transition')
                or candidate.url != f'{PROJECT_URL}/releases/download/v{version}/{name}'):
            raise Refusal('wrong_artifact_pointer')
        schemas.add((candidate.min_data_schema, candidate.max_data_schema, entry['target_data_schema']))
        candidates[name] = candidate
    if len(schemas) != 1:
        raise Refusal('invalid_schema_contract')
    return candidates


def _require_release_dir(directory):
    if not str(directory).startswith(('//', '\\\\')):
        try:
            info = directory.lstat()
            if stat.S_ISDIR(info.st_mode) and not getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                return
        except OSError:
            pass
    raise Refusal('local_release_directory_required')


def _windows_x64_available():
    """Desktop ships as x64. A native ARM64 core is a separate download."""
    import ctypes
    from proxy_workbench.vpn import distribution as vpn_distribution

    try:
        native = vpn_distribution._windows_machine()
        if native != 'arm64':
            return native == 'amd64'
        # On Windows 11, x64 emulation can be available outside WOW64.
        # Require user-mode support for AMD64, not merely a kernel flag.
        kernel = ctypes.WinDLL('kernel32.dll', winmode=0x800)
        attributes = getattr(kernel, 'GetMachineTypeAttributes', None)
        if attributes is not None:
            attributes.argtypes = [ctypes.c_ushort, ctypes.POINTER(ctypes.c_uint32)]
            attributes.restype = ctypes.c_int32
            flags = ctypes.c_uint32()
            status = attributes(0x8664, ctypes.byref(flags))
            return status == 0 and bool(flags.value & 1)  # UserEnabled
        # Older Windows versions have only the WOW64 guest query.
        guest = kernel.IsWow64GuestMachineSupported
        guest.argtypes = [ctypes.c_ushort, ctypes.POINTER(ctypes.c_int)]
        guest.restype = ctypes.c_int32
        supported = ctypes.c_int()
        status = guest(0x8664, ctypes.byref(supported))
        return status == 0 and bool(supported.value)
    except (AttributeError, ctypes.ArgumentError, OSError):
        return False


def _target(version):
    if sys.platform == 'win32':
        if not _windows_x64_available():
            raise Refusal('unsupported_desktop_target')
        suffix = 'windows-x64-setup.exe'
    elif sys.platform == 'darwin' and (machine := platform.machine().lower()) in ('arm64', 'x86_64'):
        suffix = 'macos-' + machine + '.dmg'
    else:
        raise Refusal('unsupported_desktop_target')
    return f'proxy-workbench-{version}-{suffix}'


def _artifact_digest(path, before, expected=None):
    """Use one descriptor for both the digest and the container header."""
    size = before[2]
    with _checked_open(path, before) as stream:
        actual = _digest(stream, size)
        if expected is not None and actual != expected:
            raise Refusal('artifact_mismatch')
        if not _container(stream, path.suffix, size):
            raise Refusal('unexpected_container')
    return actual


def _container(stream, suffix, size):
    """Reject obvious format swaps. Never mount, extract or load a candidate."""
    if suffix == '.dmg' and size > 512:
        stream.seek(-512, 2)
        header = stream.read(12)
        return header[:4] == b'koly' and int.from_bytes(header[8:12], 'big') == 512
    if suffix == '.exe':
        stream.seek(0)
        header = stream.read(64)
        if len(header) != 64 or header[:2] != b'MZ':
            return False
        offset = int.from_bytes(header[60:], 'little')
        if not 64 <= offset <= size - 26:
            return False
        stream.seek(offset)
        pe = stream.read(26)
        # An Inno Setup bootstrap can be PE32 even for a 64-bit application.
        return (pe[:4] == b'PE\0\0'
                and int.from_bytes(pe[22:24], 'little') & 0x2002 == 2
                and (pe[4:6], pe[24:26]) in ((b'\x4c\x01', b'\x0b\x01'), (b'\x64\x86', b'\x0b\x02')))
    return False


def _database(data):
    from proxy_workbench.base.storage import db
    if str(data).startswith(('//', '\\\\')) or data.is_symlink() or not data.is_dir():
        raise Refusal('local_data_directory_required')
    pending = data / (desktop.UPDATE_STATE_NAME + '.pending')
    if pending.exists() or pending.is_symlink():
        raise Refusal('pending_update')
    path = data / db.DB_FILENAME
    journals = [Path(str(path) + suffix) for suffix in ('-wal', '-shm', '-journal')]
    if any(file.exists() or file.is_symlink() for file in journals):
        raise Refusal('close_database_first')
    try:
        before = _stamp(path)
    except FileNotFoundError:
        return None
    with closing(sqlite3.connect(path.absolute().as_uri() + '?mode=ro&immutable=1', uri=True)) as conn:
        conn.execute('PRAGMA trusted_schema=OFF')
        version, identity = db.read_header(conn)
        if (identity != db.APPLICATION_ID or version < 1 or version > db.SCHEMA_VERSION
                or not {'endpoints', 'results'}.issubset(db.tables(conn))
                or conn.execute('PRAGMA quick_check(1)').fetchone() != ('ok',)):
            raise Refusal('database_not_verified')
    if (_stamp(path) != before or any(file.exists() or file.is_symlink() for file in journals)
            or pending.exists() or pending.is_symlink()):
        raise Refusal('database_changed')
    return version


def preview(manifest, artifact, data, *, publisher_key=None, catalog=False):
    """Preview one pointer/file pair, or a signed catalog and local release directory."""
    return _preview(manifest, artifact, data, publisher_key=publisher_key, catalog=catalog)


def _check_schema(candidate, current):
    from proxy_workbench.base.storage import db
    target = candidate.extra['target_data_schema']
    if current is not None and not candidate.min_data_schema <= current <= candidate.max_data_schema:
        raise Refusal('unsupported_database')
    if not 1 <= target <= db.SCHEMA_VERSION or (current is not None and target < current):
        raise Refusal('unsafe_schema_transition')


def _read_pointer(manifest, *, expected_sha256=None):
    pointer = _stamp(manifest)
    with _checked_open(manifest, pointer) as stream:
        raw = stream.read(MAX_MANIFEST + 1)
    if len(raw) > MAX_MANIFEST:
        raise Refusal('invalid_manifest')
    if expected_sha256 is not None and hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise Refusal('catalog_mismatch')
    try:
        return pointer, json.loads(raw.decode('utf-8'), object_pairs_hook=_unique)
    except (ValueError, RecursionError):
        raise Refusal('invalid_manifest') from None


def _select_catalog(payload, publisher_key, *, require_newer):
    candidates = _verify_catalog(payload, publisher_key, require_newer=require_newer)
    name = _target(payload['version'])
    if name not in candidates:
        raise Refusal('target_not_in_catalog')
    return name, candidates[name]


def _verify_package(artifact, candidate):
    original = _stamp(artifact)
    if original[2] != candidate.size:
        raise Refusal('artifact_mismatch')
    _artifact_digest(artifact, original, candidate.sha256)
    return original


def _preview(manifest, artifact, data, *, publisher_key, catalog, create=None, expected_sha256=None):
    result = dict(ok=False, publisher_verified=False, package_verified=False, applied=False,
                  backup_created=False, rollback_plan=ROLLBACK, current_version=PRODUCT_VERSION)
    try:
        manifest, artifact, data = map(Path, (manifest, artifact, data))
        pointer, payload = _read_pointer(manifest, expected_sha256=expected_sha256)
        if catalog:
            name, candidate = _select_catalog(payload, publisher_key, require_newer=True)
            _require_release_dir(artifact)
            artifact = artifact / name
            result['artifact'] = name
        else:
            candidate = _verify_pointer(payload, publisher_key, require_newer=True)
        target = candidate.extra['target_data_schema']
        result.update(publisher_verified=True, version=candidate.version, target_data_schema=target)
        from . import rollout
        rollout.require_available(data, candidate.version)
        if not catalog:
            name = _target(candidate.version)
            if artifact.name != name or candidate.url != f'{PROJECT_URL}/releases/download/v{candidate.version}/{name}':
                raise Refusal('wrong_artifact_pointer')
        original = _verify_package(artifact, candidate)
        current = _database(data)
        _require_unchanged(artifact, original)
        result['package_verified'] = True
        result['data_schema'] = current
        _check_schema(candidate, current)
        if create is not None:
            def recheck():
                rollout.require_available(data, candidate.version)
                _require_unchanged(manifest, pointer)
                _require_unchanged(artifact, original)
            recheck()
            result.update(create(payload['entries'][name] if catalog else payload, current, recheck))
        else:
            result.update(ok=True, code='preview_only')
    except Refusal as exc:
        result['code'] = str(exc)
    except (ValueError, RecursionError, desktop.UpdateError):
        result['code'] = 'invalid_manifest'
    except sqlite3.Error:
        result['code'] = 'database_not_verified'
    except OSError:
        result['code'] = 'file_unavailable'
    if result['publisher_verified']:
        try:
            _require_unchanged(manifest, pointer)
        except Refusal:
            result.update(ok=False, publisher_verified=False, package_verified=False, code='changed_during_check')
    if result['package_verified'] and create is not None:
        try:
            _require_unchanged(artifact, original)
        except Refusal:
            result.update(ok=False, package_verified=False, code='changed_during_check')
    return result


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # Never echo a misplaced passphrase or a private path.
        self.exit(2, 'Invalid arguments. See update-preflight --help.\n')


def _parser():
    from .release_proof import _Once

    parser = _Parser(prog='proxy-workbench update-preflight', description=__doc__, allow_abbrev=False)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--manifest', type=Path, help='one signed update pointer, used with --artifact')
    source.add_argument('--catalog', type=Path, help='signed desktop catalog, used with --release-dir')
    source.add_argument('--fetch-version', metavar='X.Y.Z',
                        help='fetch a signed catalog and packages without installing (default: this host)')
    source.add_argument('--stage-version', metavar='X.Y.Z',
                        help='copy a verified cached update into stopped Desktop data for separate confirmation')
    parser.add_argument('--fetch-target', choices=FETCH_TARGETS, action='append',
                        help='with --fetch-version, repeat for distinct platforms in one separate cache')
    parser.add_argument('--mirror', action='append', metavar='SOURCE',
                        help='approve up to five mirrors in priority order: https://host/path, gcs:BUCKET, '
                             's3:BUCKET, github:OWNER/REPO@COMMIT or jsdelivr:OWNER/REPO@COMMIT '
                             '(40 lowercase hex digits), plus optional tun+https://host/path last '
                             'for an already active personal tunnel')
    parser.add_argument('--cache', type=Path, help='dedicated private release cache for fetch or staging')
    proof = parser.add_argument_group('offline build origin for --stage-version only')
    proof.add_argument('--proof', type=Path, action=_Once, metavar='FILE',
                       help='require verify-release check with this complete saved proof and local gh')
    proof.add_argument('--proof-sha256', type=str.lower, action=_Once, metavar='HASH',
                       help='independently retained SHA-256 from verify-release save, required with --proof')
    proof.add_argument('--commit', type=str.lower, action=_Once,
                       help='independently reviewed commit (40 hex digits), required with --proof')
    proof.add_argument('--checksums', type=Path, action=_Once, metavar='PATH',
                       help='with --proof use this SHA256SUMS (default: beside the cached installer)')
    source.add_argument('--verify-recovery', type=Path, metavar='FILE', help='check a saved recovery point')
    source.add_argument('--inspect-handoff', action='store_true',
                        help='check the pending Desktop handoff and identify its recovery point offline')
    source.add_argument('--compare-recovery', type=Path, metavar='FILE',
                        help='compare stopped --data with a pinned recovery point before reopening Desktop')
    source.add_argument('--restore-recovery', type=Path, metavar='FILE', help='recover into a new data directory')
    source.add_argument('--rehearse-recovery', type=Path, metavar='FILE',
                        help='test opening and migrating a disposable restore with this build')
    files = parser.add_mutually_exclusive_group()
    files.add_argument('--artifact', type=Path)
    files.add_argument('--release-dir', type=Path, help='directory containing the local package for this host')
    parser.add_argument('--data', type=Path, help='stopped data directory for preview, handoff, staging, backup or comparison')
    parser.add_argument('--create-recovery', type=Path, metavar='FILE', help='save an encrypted point after preview')
    parser.add_argument('--restore-to', type=Path, metavar='NEW_DIR', help='new directory for --restore-recovery')
    parser.add_argument('--resume-restore', action='store_true',
                        help='resume an interrupted restore or verify an already published result')
    parser.add_argument('--confirm-sha256',
                        help='SHA-256 of updates.json for fetch/staging, or of the recovery point for comparison/restore/rehearsal')
    parser.add_argument('--passphrase-stdin', action='store_true', help='read recovery passphrase from non-TTY stdin')
    parser.add_argument('--publisher-key', help='trusted Ed25519 public key, 64 hex digits. Must match the built-in Desktop key if present')
    return parser


def main(argv=None):
    utf8_output()
    parser = _parser()
    args = parser.parse_args(argv)
    if any(v is not None for v in (args.proof, args.proof_sha256, args.commit, args.checksums)):
        from . import release_provenance as origin
        if (args.stage_version is None or args.proof is None or not origin.COMMIT.fullmatch(args.commit or '')
                or not re.fullmatch('[a-f0-9]{64}', args.proof_sha256 or '')
                or args.checksums is not None and args.checksums.name != origin.INDEX):
            parser.error('invalid staging proof options')
    if _BUILTIN_PUBLISHER is not None:
        try:
            args.publisher_key = _publisher_key(args.publisher_key)
        except Refusal as exc:
            print(json.dumps(dict(ok=False, applied=False, code=str(exc))))
            return 1
    pinned_recovery = args.restore_recovery or args.rehearse_recovery or args.compare_recovery
    recovering = args.verify_recovery or pinned_recovery
    if args.fetch_target and (args.fetch_version is None or len(set(args.fetch_target)) != len(args.fetch_target)):
        parser.error('select each target only once, for fetch only')
    if args.resume_restore and not args.restore_recovery:
        parser.error('resume requires a restore')
    if args.fetch_version is not None:
        if (not args.mirror or args.cache is None or args.confirm_sha256 is None or args.publisher_key is None
                or args.data or args.artifact or args.release_dir or args.create_recovery
                or args.restore_to or args.passphrase_stdin):
            parser.error('invalid fetch options')
    elif args.stage_version is not None:
        if (args.cache is None or args.confirm_sha256 is None or not args.data or args.mirror
                or args.artifact or args.release_dir or args.create_recovery or args.restore_to
                or args.passphrase_stdin):
            parser.error('invalid staging options')
    elif args.cache is not None or args.mirror:
        parser.error('invalid mirror options')
    elif args.inspect_handoff:
        if (not args.data or args.artifact or args.release_dir or args.create_recovery
                or args.restore_to or args.confirm_sha256 is not None or args.passphrase_stdin):
            parser.error('invalid handoff options')
    elif recovering:
        if (bool(args.data) != bool(args.compare_recovery) or args.artifact or args.release_dir or args.create_recovery
                or bool(args.restore_recovery) != bool(args.restore_to)
                or bool(pinned_recovery) != (args.confirm_sha256 is not None)):
            parser.error('invalid recovery options')
    elif (not args.data or not (args.catalog and args.release_dir or args.manifest and args.artifact)
          or args.restore_to or args.confirm_sha256 is not None or args.passphrase_stdin and not args.create_recovery):
        parser.error('invalid preview options')
    if args.inspect_handoff:
        from proxy_workbench.desktop.updates import desktop_startup as desktop_updates_startup
        result = desktop_updates_startup.review(args.data, publisher_key=args.publisher_key)
    elif args.fetch_version is not None or args.stage_version is not None:
        from . import update_preflight_mirrors
        result = update_preflight_mirrors.run(args)
    elif args.create_recovery or recovering:
        from . import update_preflight_recovery
        result = update_preflight_recovery.run(args)
    else:
        result = preview(args.catalog or args.manifest, args.release_dir or args.artifact, args.data,
                         publisher_key=args.publisher_key, catalog=args.catalog is not None)
    print(json.dumps(result, indent=2))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())

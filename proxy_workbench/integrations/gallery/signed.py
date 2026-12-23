"""Offline Ed25519 releases for the local check profile gallery."""
from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time

from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from proxy_workbench.base import local_files as corporate_bundle
from proxy_workbench.base.storage import db
from . import bundle as bundles, profiles as profile_gallery
from proxy_workbench.proxies.checks import profiles, service_catalog as servicecatalog
from proxy_workbench.delivery.delivery_signature import sign_from_stdin
from proxy_workbench.base.file_vault import _sync_directory
from proxy_workbench.base.maintenance import exclusive_lock
from proxy_workbench.vpn.exits import VpnError


_KIND = 'proxy-workbench/signed-gallery'
_DOMAIN = b'proxy-workbench/signed-gallery/v1\0'
_PUBLISHER = re.compile('[a-z0-9][a-z0-9-]{0,47}')
_RECEIPT = re.compile(r'([0-9]{16})-([a-f0-9]{64})\.json')
_FIELDS = {'kind', 'version', 'publisher', 'key_sha256', 'revision', 'issued_at', 'expires_at', 'entries'}
_LIMIT = bundles.MAX_BUNDLE_BYTES + 4096
_COMMANDS = ('sign', 'signed-verify', 'signed-plan', 'signed-install')


class ReleaseError(ValueError):
    """Fixed refusal codes only."""


def _bytes(document):
    return json.dumps(document, allow_nan=False, sort_keys=True, ensure_ascii=False,
                      separators=(',', ':')).encode('utf-8')


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _read(path, limit):
    path = corporate_bundle.local_path(path)
    raw, info = bundles._read_local_bytes(path, max_bytes=limit)
    if info.st_nlink != 1 or info.st_size != len(raw):
        raise ReleaseError('invalid_file')
    return raw


def _public(path):
    return _parse_public(_read(path, 66))


def _parse_public(raw):
    if not re.fullmatch(rb'[A-Fa-f0-9]{64}(?:\r?\n)?', raw):
        raise ReleaseError('invalid_public_key')
    return bytes.fromhex(raw.decode('ascii'))


def _window(doc):
    now = time.time()
    if not doc['issued_at'] <= now < doc['expires_at']:
        raise ReleaseError('outside_validity_window')


def _metadata(doc, publisher, public):
    if (type(doc) is not dict or doc.keys() != _FIELDS or doc['kind'] != _KIND
            or type(doc['version']) is not int or doc['version'] != 1
            or type(doc['revision']) is not int or not 1 <= doc['revision'] < 2**53
            or type(doc['issued_at']) is not int or type(doc['expires_at']) is not int
            or not 0 < doc['issued_at'] < doc['expires_at'] < 253402300800):
        raise ReleaseError('invalid_release')
    if (type(publisher) is not str or not _PUBLISHER.fullmatch(publisher)
            or doc['publisher'] != publisher or doc['key_sha256'] != _sha(public)):
        raise ReleaseError('publisher_mismatch')


def _verified(envelope, publisher, public):
    if type(envelope) is not dict:
        raise ReleaseError('invalid_release')
    doc = envelope.copy()
    encoded = doc.pop('signature', None)
    _metadata(doc, publisher, public)
    if type(encoded) is not str or len(encoded) != 88:
        raise ReleaseError('invalid_signature')
    try:
        signature = base64.b64decode(encoded, validate=True)
        if len(signature) != 64 or base64.b64encode(signature).decode('ascii') != encoded:
            raise ReleaseError('invalid_signature')
        Ed25519PublicKey.from_public_bytes(public).verify(signature, _DOMAIN + _bytes(doc))
    except (ValueError, InvalidSignature, UnsupportedAlgorithm):
        raise ReleaseError('invalid_signature') from None
    return doc


def _entries(doc, *, roundtrip):
    raw = _bytes(doc['entries'])
    if len(raw) > bundles.MAX_BUNDLE_BYTES:
        raise ReleaseError('bundle_too_large')
    catalog = servicecatalog.load_catalog()
    source = bundles._parse_bundle([(Path('signed.json'), True, raw)], catalog)
    if roundtrip:
        bundles._roundtrip_all(source, catalog=catalog)
    return [item.entry for item in source.items]


def _publish(target, payload, *, expected_parent=None):
    try:
        corporate_bundle.publish_private_file(target, payload, expected_parent=expected_parent)
    except FileExistsError:
        raise ReleaseError('already_exists') from None
    _sync_directory(target.parent)


def _gallery_snapshot(folder):
    """Read only single-link gallery entries, with a bound on count and size."""
    root = corporate_bundle.local_path(folder).lstat()
    if not corporate_bundle._real_directory(root) or (os.name == 'posix' and root.st_uid != os.getuid()):
        raise ReleaseError('invalid_gallery')
    files = {}
    with os.scandir(folder) as listing:
        for item in listing:
            path = Path(item.path)
            if (len(files) >= bundles.MAX_BUNDLE_ENTRIES or path.suffix != '.json'
                    or not profile_gallery._ENTRY_ID.fullmatch(path.stem)):
                raise ReleaseError('invalid_gallery')
            info = path.lstat()
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                    or getattr(info, 'st_file_attributes', 0) & (
                        stat.FILE_ATTRIBUTE_REPARSE_POINT | stat.FILE_ATTRIBUTE_HIDDEN)
                    or os.name == 'posix' and (info.st_uid != os.getuid() or info.st_mode & 0o111)):
                raise ReleaseError('invalid_gallery')
            raw, before = bundles._read_local_bytes(path, max_bytes=bundles.MAX_ENTRY_BYTES)
            if info != before or len(raw) != info.st_size:
                raise ReleaseError('confirmation_changed')
            files[item.name] = raw
    if not files:
        raise ReleaseError('invalid_gallery')
    return (root.st_dev, root.st_ino), files


def _moderated_source(files):
    # The PR checker reads files several times. Give it a private snapshot and
    # never let a community checkout supply the executable or inherit key stdin.
    checker = Path(__file__).resolve().parents[3] / 'packaging' / 'check_gallery.py'
    if checker.is_symlink() or checker.parent.is_symlink() or not checker.is_file():
        raise ReleaseError('gallery_checker_unavailable')
    with tempfile.TemporaryDirectory(prefix='pw-release-') as tmp:
        for name, raw in files.items():
            (Path(tmp) / name).write_bytes(raw)
        result = subprocess.run(
            [sys.executable, '-I', '-B', '-S', '-X', 'utf8', checker, tmp, '--canonical', '--json'],
            stdin=subprocess.DEVNULL, capture_output=True,
        )
        if result.returncode:
            raise ReleaseError('gallery_moderation_failed')
        report = json.loads(result.stdout)
    source = bundles._parse_bundle(((Path(name), False, files[name]) for name in sorted(files)),
                                   servicecatalog.load_catalog())
    checked = [(item['file'], item['sha256']) for item in report.get('items', [])]
    if (not report.get('passed') or report.get('bundle_check', {}).get('content_sha256') != source.content_sha256
            or checked != [(f.path.name, f.sha256) for f in source.files]):
        raise ReleaseError('gallery_moderation_failed')
    return source


def _sign(args, public):
    target = corporate_bundle.local_path(args.output)
    parent = target.parent.lstat()
    if os.path.lexists(target):
        raise ReleaseError('already_exists')
    if args.gallery is not None:
        if args.key_stdin != (args.confirm_sha256 is not None):
            raise ReleaseError('confirmation_and_key_required')
        folder = corporate_bundle.local_path(args.gallery)
        identity, files = _gallery_snapshot(folder)
        if (parent.st_dev, parent.st_ino) == identity:
            raise ReleaseError('output_inside_gallery')
        source = _moderated_source(files)
    else:
        if not args.key_stdin or args.confirm_sha256 is not None:
            raise ReleaseError('invalid_sign_arguments')
        source = bundles.read_bundle(bundle_files=[corporate_bundle.local_path(args.bundle)])
    doc = dict(kind=_KIND, version=1, publisher=args.publisher, key_sha256=_sha(public),
               revision=args.revision, issued_at=args.issued_at, expires_at=args.expires_at,
               entries=[item.entry.as_dict() for item in source.items])
    _metadata(doc, args.publisher, public)
    _window(doc)
    entries = _entries(doc, roundtrip=True)

    def check_inputs():
        if args.gallery is not None and (
                _gallery_snapshot(folder) != (identity, files) or _public(args.public_key_file) != public):
            raise ReleaseError('confirmation_changed')

    if args.gallery is not None:
        manifest = [dict(file=f.path.name, sha256=f.sha256) for f in source.files]
        confirmation = _sha(_DOMAIN + b'approve-gallery\0' + _bytes(dict(
            gallery=str(folder), identity=identity, files=manifest, output=str(target),
            parent=(parent.st_dev, parent.st_ino), release=doc)))
        check_inputs()
        if args.confirm_sha256 is None:
            return dict(ok=True, signed=False, confirm_sha256=confirmation,
                        files=manifest, count=len(entries), **doc)
        if args.confirm_sha256 != confirmation:
            raise ReleaseError('confirmation_changed')
    sig = sign_from_stdin(_DOMAIN + _bytes(doc), public)
    envelope = dict(doc, signature=base64.b64encode(sig).decode('ascii'))
    _window(_verified(envelope, args.publisher, public))
    raw = _bytes(envelope) + b'\n'
    if len(raw) > _LIMIT:
        raise ReleaseError('bundle_too_large')
    check_inputs()
    _publish(target, raw, expected_parent=parent)
    return dict(ok=True, signed=True, key_sha256=_sha(public), sha256=_sha(raw),
                revision=doc['revision'], count=len(entries))


def _folder(data):
    folder = corporate_bundle.local_path(Path(data) / 'signed-gallery')
    if os.path.lexists(folder):
        info = folder.lstat()
        if (not stat.S_ISDIR(info.st_mode) or os.name == 'posix'
                and (info.st_uid != os.getuid() or info.st_mode & 0o077)):
            raise ReleaseError('unsafe_storage')
    return folder


def _receipt(path):
    raw = _read(path, _LIMIT + 256)
    if _sha(raw) != _RECEIPT.fullmatch(path.name)[2]:
        raise ReleaseError('changed_store')
    record = bundles._strict_json(raw, 'receipt')
    if (type(record) is not dict or record.keys() != {'trusted_key', 'release'}
            or type(record['trusted_key']) is not str or not re.fullmatch('[a-f0-9]{64}', record['trusted_key'])
            or type(record['release']) is not dict):
        raise ReleaseError('invalid_store')
    return record


def _head(folder):
    """The first owner-approved record pins the publisher. Expiry never lowers the floor."""
    if not folder.exists():
        return None
    paths = sorted(path for path in folder.iterdir() if path.name.endswith('.json'))
    if not paths:
        return None
    if (any(not _RECEIPT.fullmatch(path.name) for path in paths)
            or len({path.name[:16] for path in paths}) != len(paths)):
        raise ReleaseError('invalid_store')
    first = _receipt(paths[0])
    public = bytes.fromhex(first['trusted_key'])
    publisher = first['release'].get('publisher')
    endpoints = (paths[0], paths[-1]) if len(paths) > 1 else (paths[0],)
    for path in endpoints:
        record = first if path == paths[0] else _receipt(path)
        doc = _verified(record['release'], publisher, public)
        if record['trusted_key'] != first['trusted_key'] or doc['revision'] != int(path.name[:16]):
            raise ReleaseError('changed_store')
    return doc


def _plan(folder, doc, file_digest):
    head = _head(folder)
    if head is not None:
        if (head['publisher'], head['key_sha256']) != (doc['publisher'], doc['key_sha256']):
            raise ReleaseError('publisher_mismatch')
        if doc['revision'] <= head['revision']:
            raise ReleaseError('revision_not_newer')
    # Bind approval to the existing channel, the exact file and the destination.
    return _sha(_DOMAIN + _bytes(dict(target=str(folder), release=file_digest,
                                      previous=_sha(_bytes(head)) if head else None)))


def _review(raw, publisher, public):
    envelope = bundles._strict_json(raw, 'release')
    doc = _verified(envelope, publisher, public)
    _window(doc)
    entries = _entries(doc, roundtrip=True)
    _window(doc)
    result = dict(ok=True, compatible=True, publisher=doc['publisher'], revision=doc['revision'],
                  issued_at=doc['issued_at'], expires_at=doc['expires_at'], key_sha256=_sha(public),
                  sha256=_sha(raw), count=len(entries))
    return envelope, doc, entries, result


def _check_lock(folder):
    lock = folder.parent / 'workbench.lock'
    if lock.is_symlink() or lock.exists() and (not lock.is_file() or lock.stat().st_nlink != 1):
        raise ReleaseError('unsafe_storage')
    return lock


def _commit(data, folder, envelope, doc, public, digest, confirmation):
    """Caller holds the Workbench data lock."""
    if _folder(data) != folder or _plan(folder, doc, digest) != confirmation:
        raise ReleaseError('confirmation_changed')
    folder.mkdir(mode=0o700, exist_ok=True)
    receipt = _bytes(dict(trusted_key=public.hex(), release=envelope))
    _window(doc)
    _publish(folder / f"{doc['revision']:016d}-{_sha(receipt)}.json", receipt)


def _run(args):
    public = _public(args.public_key_file)
    if args.command == 'sign':
        return _sign(args, public)
    raw = _read(args.bundle, _LIMIT)
    envelope, doc, entries, result = _review(raw, args.publisher, public)
    if args.command == 'signed-verify':
        return dict(result, entries=[entry.as_dict() for entry in entries])
    folder = _folder(args.data)
    confirmation = _plan(folder, doc, result['sha256'])
    if args.command == 'signed-plan':
        return dict(result, confirm_sha256=confirmation, entries=[entry.as_dict() for entry in entries])
    if args.confirm_sha256 != confirmation:
        raise ReleaseError('confirmation_changed')
    with exclusive_lock(_check_lock(folder)):
        if _read(args.bundle, _LIMIT) != raw or _public(args.public_key_file) != public:
            raise ReleaseError('confirmation_changed')
        _commit(args.data, folder, envelope, doc, public, result['sha256'], confirmation)
    return dict(result, installed=True)


def arguments(sub):
    for name in _COMMANDS:
        command = sub.add_parser(name, allow_abbrev=False, help='Offline Ed25519 gallery release')
        if name == 'sign':
            source = command.add_mutually_exclusive_group(required=True)
            source.add_argument('--bundle', help='Local JSON array for direct signing')
            source.add_argument('--gallery', help='Preview a moderated local gallery directory')
            command.add_argument('--confirm-sha256', help='Approve the --gallery preview with --key-stdin')
        else:
            command.add_argument('--bundle', required=True, help='Signed release file')
        command.add_argument('--publisher', required=True, help='Approved publisher ID')
        command.add_argument('--public-key-file', required=True, help='Independent Ed25519 public key, hexadecimal')
        if name == 'sign':
            command.add_argument('--output', required=True)
            command.add_argument('--key-stdin', action='store_true',
                                 help='Required to sign. Omit for a --gallery preview')
            for field in ('revision', 'issued-at', 'expires-at'):
                command.add_argument('--' + field, type=int, required=True)
        if name in ('signed-plan', 'signed-install'):
            command.add_argument('--data', required=True, help='Existing Workbench data directory')
        if name == 'signed-install':
            command.add_argument('--confirm-sha256', required=True)


def command(args):
    try:
        result = _run(args)
    except ReleaseError as exc:
        result = dict(ok=False, code=str(exc))
    except VpnError as exc:
        result = dict(ok=False, code=exc.code)
    except (profile_gallery.GalleryError, profiles.ProfileError, servicecatalog.CatalogError, db.DbError) as exc:
        result = dict(ok=False, code=getattr(exc, 'code', 'invalid_release'))
    except (OSError, sqlite3.Error, RuntimeError, TypeError, ValueError, OverflowError, NotImplementedError):
        result = dict(ok=False, code='release_unavailable')
    print(json.dumps(result, sort_keys=True))
    return 0 if result['ok'] else 2


def _installed(data):
    head = _head(_folder(data))
    if head is None:
        return []
    _window(head)
    entries = _entries(head, roundtrip=False)
    release = _sha(_bytes(head))
    result = []
    for entry in entries:
        identifier = 'signed-' + _sha(_bytes([head['publisher'], entry.entry_id]))[:32]
        digest = _sha(_bytes([release, entry.entry_id]))
        title = f"[{head['publisher']} r{head['revision']}] {entry.title}"
        result.append((identifier, digest, title, entry))
    _window(head)
    return result


def installed(data):
    """An unavailable or incompatible signed channel never suppresses shipped profiles."""
    try:
        return _installed(data)
    except (OSError, sqlite3.Error, RuntimeError, TypeError, ValueError,
            servicecatalog.CatalogError, db.DbError, profiles.ProfileError):
        return []


def import_reviewed(app, identifier, digest):
    """Re-resolve the exact signed entry after taking the normal desktop write lock."""
    def selected():
        match = next((entry for key, sha, _, entry in installed(app.data)
                      if key == identifier and sha == digest), None)
        if match is None:
            raise profile_gallery.GalleryError(profile_gallery.E_GALLERY_CONFIRM, 'changed')
        return match

    with profile_gallery._desktop_lock(app):
        match = selected()
        with app.writable_connection() as conn:
            db.assert_current(conn)
            action, _, ref = profile_gallery._write_install(conn, match, 'reuse', before_commit=selected)
    return dict(action=action, profile_id=ref.profile_id, revision=ref.revision)

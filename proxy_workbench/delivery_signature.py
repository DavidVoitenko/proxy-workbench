"""Sign or verify an offline delivery using an external Ed25519 trust anchor."""
from __future__ import annotations

import argparse
from contextlib import suppress
import hashlib
import json
import os
from pathlib import Path
import re
import sys

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from . import corporate_bundle, offline_delivery as delivery, offline_kit as kit, vpn_distribution as dist
from .vpn_exits import VpnError


DOMAIN = b'proxy-workbench/offline-delivery/v1\x00'
_HEX = re.compile(rb'[a-fA-F0-9]{64}(?:\r?\n)?')


def _external(folder, path):
    path = dist._local(path)
    if path.is_relative_to(folder) or path.resolve().is_relative_to(folder.resolve()):
        raise VpnError('external_file_required')
    return path


def _inventory(folder):
    root = delivery._dir_inventory(folder)
    return (delivery._file_stamp(kit._folder(folder)), root, {
        name: delivery._dir_inventory(folder / name)
        for name in (delivery.APP_DIR, delivery.CORES_DIR) if root.get(name, ('',))[0] == 'dir'
    })


def _sign(message, public):
    # No key strings in argv, terminal echo, diagnostics or sidecar files.
    if sys.stdin is None or sys.stdin.isatty() or not hasattr(sys.stdin, 'buffer'):
        raise VpnError('private_key_stdin_required')
    text = bytearray(sys.stdin.buffer.read(67))
    try:
        if not _HEX.fullmatch(text):
            raise VpnError('invalid_private_key')
        key = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(text.decode('ascii')))
    finally:
        text[:] = bytes(len(text))
    if key.public_key().public_bytes_raw() != public:
        raise VpnError('private_key_mismatch')
    return key.sign(message)


def _publish(path, signature):
    """Use the same exclusive publication primitive as the delivery builder."""
    parent = kit._folder(path.parent)
    with corporate_bundle._directory(path.parent) as fd:
        if fd is not None and not os.path.samestat(parent, os.fstat(fd)):
            raise VpnError('changed_file')
        name = '.pwb-signature-' + os.urandom(16).hex()
        stage = name if fd is not None else path.parent / name
        created = {}
        try:
            corporate_bundle._write(fd, stage, signature, created)
            info = os.stat(stage, dir_fd=fd, follow_symlinks=False)
            if (not os.path.samestat(parent, kit._folder(dist._local(path.parent)))
                    or not os.path.samestat(info, created[stage]) or info.st_nlink != 1
                    or info.st_size != len(signature)):
                raise VpnError('changed_file')
            corporate_bundle._publish(fd, stage, path.name if fd is not None else path)
        except FileExistsError:
            raise VpnError('signature_exists') from None
        finally:
            if stage in created:
                with suppress(OSError):
                    if os.path.samestat(created[stage], os.stat(stage, dir_fd=fd, follow_symlinks=False)):
                        os.unlink(stage, dir_fd=fd)


def _run(args):
    with kit._errors('delivery_unavailable'):
        folder = dist._local(args.delivery)
        kit._folder(folder)
        key_path = _external(folder, args.public_key_file)
        sidecar = _external(folder, args.signature)
        if args.command == 'sign' and os.path.lexists(sidecar):
            raise VpnError('signature_exists')
        before = _inventory(folder)
    with kit._errors('public_key_missing'):
        encoded = delivery._read_bounded(key_path, 66, 'invalid_public_key')
        if not _HEX.fullmatch(encoded):
            raise VpnError('invalid_public_key')
        public = bytes.fromhex(encoded.decode('ascii'))
        verifier = Ed25519PublicKey.from_public_bytes(public)
    # The canonical manifest commits to the complete file set, including
    # app label, selected platforms, core listing and both guide digests.
    result = delivery.verify_delivery(folder, app_sha256=args.app_sha256,
                                      app_version=args.app_version, app_name=args.app_name)
    if args.portable_zip:
        package = folder / delivery.APP_DIR / result['app']['filename']
        result['portable_zip'] = kit.verify_portable(package, args.app_sha256)
    with kit._errors('changed_file'):
        raw = delivery._read_bounded(folder / delivery.MANIFEST, delivery._MANIFEST_LIMIT, 'manifest_mismatch')
        if before != _inventory(folder):
            raise VpnError('changed_file')
    message = DOMAIN + raw
    if args.command == 'sign':
        with kit._errors('private_key_stdin_required'):
            signature = _sign(message, public)
    else:
        with kit._errors('signature_missing'):
            signature = delivery._read_bounded(sidecar, 64, 'invalid_signature')
    try:
        verifier.verify(signature, message)
    except InvalidSignature:
        raise VpnError('invalid_signature') from None
    with kit._errors('changed_file'):
        if (before != _inventory(folder)
                or encoded != delivery._read_bounded(key_path, 66, 'changed_file')):
            raise VpnError('changed_file')
    if args.command == 'sign':
        with kit._errors('signature_destination_unavailable'):
            _publish(sidecar, signature)
    return dict(ok=True, code='ok', action=args.command, algorithm='Ed25519',
                key_sha256=hashlib.sha256(public).hexdigest(),
                manifest_sha256=hashlib.sha256(raw).hexdigest(),
                platforms=result['cores']['platforms'], app_version=result['app']['version'],
                portable_zip_checked=args.portable_zip)


def _parser() -> argparse.ArgumentParser:
    parser = dist._Parser(prog='proxy-workbench delivery-signature',
                          description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='command', required=True)
    for action in ('sign', 'verify'):
        command = commands.add_parser(action, allow_abbrev=False)
        command.add_argument('--delivery', required=True, type=Path)
        command.add_argument('--app-sha256', required=True, help='independently trusted app digest')
        command.add_argument('--app-version')
        command.add_argument('--app-name')
        command.add_argument('--portable-zip', action='store_true')
        command.add_argument('--public-key-file', required=True, type=Path, help='trusted external Ed25519 hex file')
        command.add_argument('--signature', required=True, type=Path, help='detached 64-byte signature outside delivery')
        if action == 'sign':
            command.add_argument('--key-stdin', action='store_true', required=True,
                                 help='read 64 hexadecimal seed digits from a pipe or redirected stdin')
    return parser


def main(argv=None):
    args = _parser().parse_args(argv)
    try:
        result = _run(args)
    except VpnError as exc:
        result = dict(ok=False, code=exc.code)
    print(json.dumps(result, sort_keys=True))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())

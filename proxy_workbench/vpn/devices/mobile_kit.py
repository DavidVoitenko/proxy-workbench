"""Prepare, authenticate or explicitly install an Android client without launching it."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import zipfile
import zlib

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from proxy_workbench.base.storage import backup_guard
from proxy_workbench.base import local_files as corporate_bundle
from proxy_workbench.delivery import delivery_signature as signing
from proxy_workbench.delivery import offline_delivery as delivery, offline_kit as kit
from .. import distribution as dist
from ..exits import VpnError


APK = 'client.apk'
LICENSE = 'LICENSE.txt'
GUIDE = 'READ-ME.txt'
MANIFEST = 'MOBILE-KIT.json'
FILES = {APK, LICENSE, GUIDE, MANIFEST}
DOMAIN = b'proxy-workbench/mobile-kit/v1\x00'
MAX_APK = 512 << 20
MAX_LICENSE = 512 << 10
MAX_TEXT = 16 << 10


def _digest(value):
    if not isinstance(value, str) or not re.fullmatch('[a-fA-F0-9]{64}', value):
        raise VpnError('trusted_sha256_required')
    return value.lower()


def _labels(name, version, source_url, license_id):
    values = (name, version, source_url, license_id)
    if not all(isinstance(item, str) and item.isprintable() and item == item.strip()
               and len(item) <= 512 and not backup_guard.contains_credential(item) for item in values):
        raise VpnError('invalid_metadata')
    if not (re.fullmatch(r'[\w][\w .()+-]{0,79}', name)
            and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.+_-]{0,63}', version)
            and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.+_-]{0,79}', license_id)):
        raise VpnError('invalid_metadata')
    if (not re.fullmatch(r'https://(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,63}/[A-Za-z0-9._~+/-]+', source_url)
            or '..' in source_url.split('/')):
        raise VpnError('invalid_source_url')
    return dict(name=name, version=version, source_url=source_url, license=license_id)


def _license(path):
    raw = delivery._read_bounded(path, MAX_LICENSE, 'invalid_license')
    try:
        text = raw.decode('utf-8')
    except UnicodeError:
        raise VpnError('invalid_license') from None
    if (not text.strip() or any(ord(c) < 32 and c not in '\n\r\t' for c in text)
            or 'PRIVATE KEY-----' in text or backup_guard.contains_credential(text)):
        raise VpnError('invalid_license')
    return raw


def _apk(path, digest):
    """Check trusted bytes first, then bound the ZIP and binary XML envelope."""
    with dist._read(dist._local(path), private=False) as (stream, info):
        if not 22 <= info.st_size <= MAX_APK or path.suffix.lower() != '.apk':
            raise VpnError('invalid_apk')
        if delivery._stream_digest(stream, info.st_size, 'changed_file') != digest:
            raise VpnError('apk_mismatch')
        stream.seek(0)
        if stream.read(4) != b'PK\x03\x04':
            raise VpnError('invalid_apk')
        stream.seek(max(0, info.st_size - 65557))
        tail = stream.read(65557)
        offset = tail.rfind(b'PK\x05\x06')
        if offset < 0 or len(tail) - offset < 22:
            raise VpnError('invalid_apk')
        disk, start, count, total, size, pos, comment = struct.unpack_from('<4H2LH', tail, offset + 4)
        if (disk or start or count != total or not 1 <= count < 65535 or size > 16 << 20
                or pos + size + 22 + comment != info.st_size or len(tail) - offset != 22 + comment
                or (offset >= 20 and tail[offset-20:offset-16] == b'PK\x06\x07')):
            raise VpnError('invalid_apk')
        try:
            with zipfile.ZipFile(stream) as archive:
                if len(archive.infolist()) != total:
                    raise VpnError('invalid_apk')
                seen = set()
                for item in archive.infolist():
                    name = item.orig_filename
                    if (name != item.filename or name in seen or '\\' in name or ':' in name
                            or any(part in ('', '.', '..') for part in name.removesuffix('/').split('/'))
                            or item.flag_bits & 1 or stat.S_ISLNK(item.external_attr >> 16)
                            or item.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)):
                        raise VpnError('invalid_apk')
                    seen.add(name)
                manifest = archive.getinfo('AndroidManifest.xml')
                if not 16 <= manifest.file_size <= 4 << 20 or manifest.compress_size > 4 << 20:
                    raise VpnError('invalid_apk')
                with archive.open(manifest) as member:
                    xml = member.read(manifest.file_size + 1)
                if len(xml) != manifest.file_size or struct.unpack_from('<HHI', xml) != (3, 8, len(xml)):
                    raise VpnError('invalid_apk')
        except (KeyError, ValueError, zipfile.BadZipFile, struct.error, zlib.error, NotImplementedError):
            raise VpnError('invalid_apk') from None
        return info.st_size, delivery._file_stamp(info)


def _documents(labels, apk_sha256, size, license_text):
    instructions = f"""Android client / Клиент Android
{labels['name']} {labels['version']}
Source / Исходный код
{labels['source_url']}
License / Лицензия
{labels['license']} (LICENSE.txt)

Run from the copy of Workbench you already trust.
Используйте доверенную копию Workbench.
proxy-workbench mobile-kit verify --kit . --apk-sha256 APK_HASH --manifest-sha256 KIT_HASH
proxy-workbench mobile-kit verify --kit . --apk-sha256 APK_HASH --public-key-file PUBLIC_FILE --signature SIGNATURE_FILE

Before opening client.apk, verify the entire folder with mobile-kit verify.
Use the APK SHA-256 obtained independently and the trusted manifest digest
or the sender's detached signature and independently trusted public key.
Stop on any mismatch. Review LICENSE.txt and verify the Android signing
certificate with the publisher. This kit has not checked that certificate.

До открытия client.apk проверьте всю папку командой mobile-kit verify.
Используйте независимо полученную сумму APK и доверенную сумму манифеста
либо отдельную подпись отправителя с заранее проверенным открытым ключом.
При несовпадении остановитесь. Изучите LICENSE.txt. Сверьте сертификат
подписи Android с издателем. Комплект не проверяет этот сертификат.
""".encode('utf-8')
    def item(raw):
        return dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
    record = dict(format=1, kind='proxy-workbench/mobile-kit', client=labels,
                  redistribution_confirmed=True, files={
                      APK: dict(bytes=size, sha256=apk_sha256),
                      LICENSE: item(license_text), GUIDE: item(instructions)})
    raw = (json.dumps(record, sort_keys=True, ensure_ascii=False, indent=2) + '\n').encode()
    return instructions, raw


def _inventory(folder):
    files, unexpected = kit._inventory(folder, FILES)
    if unexpected:
        raise VpnError('unexpected_file')
    if files.keys() != FILES:
        raise VpnError('missing_file')
    return delivery._file_stamp(kit._folder(folder)), files


def _inspect(folder, apk_sha256, manifest_sha256):
    before = _inventory(folder)
    raw = delivery._read_bounded(folder / MANIFEST, MAX_TEXT, 'invalid_manifest')
    actual = hashlib.sha256(raw).hexdigest()
    if manifest_sha256 is not None and actual != _digest(manifest_sha256):
        raise VpnError('manifest_mismatch')
    try:
        labels = json.loads(raw.decode('utf-8'), object_pairs_hook=dist._unique)['client']
        labels = _labels(labels['name'], labels['version'], labels['source_url'], labels['license'])
    except (ValueError, KeyError, TypeError, RecursionError):
        raise VpnError('invalid_manifest') from None
    size, _ = _apk(folder / APK, apk_sha256)
    guide, canonical = _documents(labels, apk_sha256, size, _license(folder / LICENSE))
    if raw != canonical:
        raise VpnError('manifest_mismatch')
    if delivery._read_bounded(folder / GUIDE, MAX_TEXT, 'guide_mismatch') != guide:
        raise VpnError('guide_mismatch')
    if _inventory(folder) != before:
        raise VpnError('changed_file')
    return dict(ok=True, code='ok', apk_sha256=apk_sha256, manifest_sha256=actual,
                apk_certificate_verified=False, signature_verified=False), raw, before


def create(folder, *, apk, apk_sha256, name, version, source_url, license_id, license_file,
           confirm_redistribution=False):
    if confirm_redistribution is not True:
        raise VpnError('redistribution_confirmation_required')
    digest = _digest(apk_sha256)
    labels = _labels(name, version, source_url, license_id)
    with kit._errors('source_unavailable'):
        path = dist._local(apk)
        size, stamp = _apk(path, digest)
        license_text = _license(license_file)
        guide, raw = _documents(labels, digest, size, license_text)
    with kit._errors('destination_unavailable'):
        target = dist._local(folder)
        parent = kit._folder(target.parent)
        if os.path.lexists(target):
            raise VpnError('kit_exists')
    with kit._staged_folder(target, parent, 'kit_exists') as (stage, transaction):
        delivery._stream_copy_new(path, stage / APK, size, digest, stamp, transaction)
        for filename, content in ((LICENSE, license_text), (GUIDE, guide), (MANIFEST, raw)):
            kit._write_new(stage / filename, content, transaction)
        return _inspect(stage, digest, hashlib.sha256(raw).hexdigest())[0]


def verify(folder, *, apk_sha256, manifest_sha256=None, public_key_file=None, signature=None, sign=False):
    if bool(public_key_file) != bool(signature) or ((sign or not signature) and not manifest_sha256):
        raise VpnError('trust_anchor_required')
    if sign and not signature:
        raise VpnError('signature_required')
    with kit._errors('kit_unavailable'):
        folder = dist._local(folder)
        result, raw, before = _inspect(folder, _digest(apk_sha256), manifest_sha256)
    if not signature:
        return result
    with kit._errors('signature_unavailable'):
        key_path = signing._external(folder, public_key_file)
        sidecar = signing._external(folder, signature)
        encoded = delivery._read_bounded(key_path, 66, 'invalid_public_key')
        if not signing._HEX.fullmatch(encoded):
            raise VpnError('invalid_public_key')
        public = bytes.fromhex(encoded.decode('ascii'))
        message = DOMAIN + raw
        if sign and os.path.lexists(sidecar):
            raise VpnError('signature_exists')
        proof = (signing.sign_from_stdin(message, public) if sign else
                 delivery._read_bounded(sidecar, 64, 'invalid_signature'))
        try:
            Ed25519PublicKey.from_public_bytes(public).verify(proof, message)
        except InvalidSignature:
            raise VpnError('invalid_signature') from None
        if (before != _inventory(folder)
                or encoded != delivery._read_bounded(key_path, 66, 'changed_file')):
            raise VpnError('changed_file')
        if sign:
            try:
                corporate_bundle.publish_private_file(sidecar, proof, expected_parent=kit._folder(sidecar.parent))
            except FileExistsError:
                raise VpnError('signature_exists') from None
        return dict(result, signature_verified=True, key_sha256=hashlib.sha256(public).hexdigest())


def _parser() -> argparse.ArgumentParser:
    parser = dist._Parser(prog='proxy-workbench mobile-kit', description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='command', required=True)
    for action in ('create', 'sign', 'verify', 'install'):
        sub = commands.add_parser(action, allow_abbrev=False)
        sub.add_argument('--kit', type=Path, required=True)
        sub.add_argument('--apk-sha256', required=True, help='independently trusted SHA-256 of the APK')
        if action == 'create':
            sub.add_argument('--apk', type=Path, required=True)
            sub.add_argument('--name', required=True)
            sub.add_argument('--version', required=True)
            sub.add_argument('--source-url', required=True)
            sub.add_argument('--license', dest='license_id', required=True)
            sub.add_argument('--license-file', type=Path, required=True)
            sub.add_argument('--confirm-redistribution', action='store_true')
        else:
            sub.add_argument('--manifest-sha256', required=action == 'sign')
            sub.add_argument('--public-key-file', type=Path, required=action == 'sign')
            sub.add_argument('--signature', type=Path, required=action == 'sign')
            if action == 'sign':
                sub.add_argument('--key-stdin', action='store_true', required=True)
            if action == 'install':
                sub.add_argument('--serial', required=True, help='exact serial of an authorized USB device')
                sub.add_argument('--sdk', type=Path, required=True, help='absolute local Android SDK directory')
                sub.add_argument('--build-tools', required=True, help='installed Android Build Tools version X.Y.Z')
                sub.add_argument('--java-home', type=Path, required=True, help='absolute trusted JDK directory')
                sub.add_argument('--package-id', required=True, help='expected Android application ID')
                sub.add_argument('--cert-sha256', required=True, help='trusted publisher signing certificate SHA-256')
                sub.add_argument('--allow-update', action='store_true', help='allow only a higher version, keeping data')
                sub.add_argument('--confirm', metavar='INSTALL_PREVIEW', help='omit for read-only preview')
                sub.add_argument('--confirm-serial', help='repeat the selected serial together with --confirm')
    return parser


def main(argv=None):
    options = vars(_parser().parse_args(argv))
    command = options.pop('command')
    folder = options.pop('kit')
    options.pop('key_stdin', None)
    try:
        if command == 'install':
            from . import mobile_install
            result = mobile_install.install(folder, **options)
        elif command == 'create':
            result = create(folder, **options)
        else:
            result = verify(folder, sign=command == 'sign', **options)
    except VpnError as exc:
        result = dict(ok=False, code=exc.code)
    print(json.dumps(result, sort_keys=True))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())

"""Transfer a verified mobile kit, offline core kit and optional sealed device profile."""
from __future__ import annotations

import argparse
import getpass
import hashlib
import json
import os
from pathlib import Path
import secrets
import sys
import warnings

from cryptography.exceptions import InvalidTag

from . import family_print, mobile_kit as mobile
from proxy_workbench.base import file_vault
from proxy_workbench.delivery import offline_delivery as delivery
from proxy_workbench.delivery import offline_kit as offline
from ..clients import devices as vpn_devices
from .. import distribution as files
from ..exits import VpnError


MOBILE = 'mobile'
CORES = 'cores'
GUIDE = 'START.txt'
MANIFEST = 'FAMILY-KIT.json'
PROFILE = 'profile.sealed'
MAGIC = b'PWBFAMILY\x01'
HEADER = len(MAGIC) + file_vault.SALT + file_vault.NONCE
MAX_PROFILE = 256 << 10
MAX_SEALED = HEADER + MAX_PROFILE + 64
MAX_TEXT = 64 << 10


def _encoded(value):
    return (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=True) + '\n').encode('ascii')


def _hash(raw):
    return hashlib.sha256(raw).hexdigest()


def _passphrase(stdin, *, confirm):
    try:
        if stdin:
            if sys.stdin is None or sys.stdin.isatty() or not hasattr(sys.stdin, 'buffer'):
                raise VpnError('passphrase_pipe_required')
            raw = sys.stdin.buffer.read(4099)
            password = raw.decode('utf-8').removesuffix('\n').removesuffix('\r')
        else:
            with warnings.catch_warnings():
                warnings.simplefilter('error', getpass.GetPassWarning)
                password = getpass.getpass('Family kit passphrase: ')
                if confirm and password != getpass.getpass('Repeat passphrase: '):
                    raise VpnError('passphrase_mismatch')
    except (EOFError, OSError, UnicodeError, getpass.GetPassWarning):
        raise VpnError('passphrase_unavailable') from None
    if (not 12 <= len(password) <= 1024 or not password.strip()
            or any(c in password for c in '\r\n\0')):
        raise VpnError('invalid_passphrase')
    return password


def _profile(kind, raw):
    """Recognize the Workbench device formats without activating a client or rewriting bytes."""
    if kind not in vpn_devices.FILENAMES or not 0 < len(raw) <= MAX_PROFILE:
        raise VpnError('invalid_client_profile')
    try:
        if kind in ('links', 'base64'):
            if not vpn_devices._records(kind, raw, ()):
                raise ValueError
        else:
            doc = json.loads(raw.decode('utf-8'), object_pairs_hook=files._unique)
            if not isinstance(doc, dict):
                raise ValueError
            members = doc.get('outbounds' if kind == 'sing-box' else 'proxies')
            if not isinstance(members, list) or not members or not all(isinstance(m, dict) for m in members):
                raise ValueError
            if kind == 'sing-box' and not isinstance(doc.get('route'), dict):
                raise ValueError
            if kind == 'clash' and not isinstance(doc.get('rules'), list):
                raise ValueError
    except (*vpn_devices._PARSE_ERRORS, RecursionError, OverflowError):
        raise VpnError('invalid_client_profile') from None
    return raw


def _seal(path, kind, binding, stdin):
    raw = _profile(kind, delivery._read_bounded(path, MAX_PROFILE, 'invalid_client_profile'))
    password = _passphrase(stdin, confirm=True)
    salt = secrets.token_bytes(file_vault.SALT)
    nonce = secrets.token_bytes(file_vault.NONCE)
    header = MAGIC + salt + nonce
    cipher = file_vault._cipher(password, salt)
    # Bind the original bytes and format to these exact two component kits.
    plaintext = kind.encode('ascii') + b'\0' + raw
    encrypted = cipher.encrypt(nonce, plaintext, header + binding)
    return header + encrypted


def _unseal(sealed, binding, stdin):
    password = _passphrase(stdin, confirm=False)
    header = sealed[:HEADER]
    nonce = header[-file_vault.NONCE:]
    salt = header[len(MAGIC):-file_vault.NONCE]
    try:
        cipher = file_vault._cipher(password, salt)
        clear = cipher.decrypt(nonce, sealed[HEADER:], header + binding)
        kind, separator, raw = clear.partition(b'\0')
        if not separator:
            raise ValueError
        kind = kind.decode('ascii')
        return kind, _profile(kind, raw)
    except (InvalidTag, ValueError):
        raise VpnError('profile_unlock_failed') from None


def _inventory(folder):
    folder = files._local(folder)
    return delivery._file_stamp(offline._folder(folder)), delivery._dir_inventory(folder)


def _components(mobile_dir, core_dir, apk_digest, mobile_digest):
    """Read only fixed or packaged names. Keep the two original verification contracts."""
    before = (_inventory(mobile_dir), _inventory(core_dir))
    client = mobile.verify(mobile_dir, apk_sha256=apk_digest, manifest_sha256=mobile_digest)
    cores = offline.verify(core_dir)
    pins = offline._kit_pins()
    # The canonical core listing already includes the archive and program hashes.
    listing = offline._listing([pins[key] for key in cores['platforms']])
    summary = dict(apk_sha256=client['apk_sha256'], mobile_manifest_sha256=client['manifest_sha256'],
                   core_listing_sha256=_hash(listing), core_version=cores['version'],
                   platforms=cores['platforms'])
    if before != (_inventory(mobile_dir), _inventory(core_dir)):
        raise VpnError('changed_file')
    return summary, before


def _guide(includes_profile):
    text = """Proxy Workbench | Offline family kit / Семейный комплект

Use a trusted copy of Workbench with the same core pins. Obtain APK_HASH
from the publisher and KIT_HASH separately from the sender. Run from
the parent directory of the transferred folder, replacing FOLDER.

Используйте доверенную копию Workbench с теми же версиями ядер.
Получите APK_HASH у издателя и KIT_HASH отдельно от отправителя.
Из родительского каталога выполните команду, заменив FOLDER именем папки.

proxy-workbench family-kit verify --kit FOLDER --apk-sha256 APK_HASH --manifest-sha256 KIT_HASH

Stop on any error. Open mobile/READ-ME.txt and review mobile/LICENSE.txt.
Check the Android signing certificate with the publisher separately.
cores/OFFLINE-KIT.txt describes the desktop archives. Do not run them by hand.

При ошибке остановитесь. Прочитайте mobile/READ-ME.txt и mobile/LICENSE.txt.
Отдельно сверьте сертификат Android с издателем. В cores/OFFLINE-KIT.txt
описаны архивы для компьютера. Не запускайте их вручную.
"""
    if includes_profile:
        text += """
Get the passphrase separately. Choose a new private folder outside this kit.
Получите пароль отдельно. Укажите новую личную папку вне комплекта.

proxy-workbench family-kit receive --kit FOLDER --apk-sha256 APK_HASH --manifest-sha256 KIT_HASH --profile-into NEW_DIR --confirm-plaintext

The resulting file may include credentials. Import only into the intended
client. Keep it private. This command does not install or activate anything.

Полученный файл может содержать пароли. Импортируйте его только в выбранный
клиент. Не передавайте дальше. Команда ничего не устанавливает и не включает.
"""
    return text.encode('utf-8')


def _documents(summary, sealed, *, print_guide=False):
    guide = _guide(sealed is not None)
    if print_guide:
        if sealed is None:
            raise VpnError('profile_required')
        guide += """
After verification, open PRINT.html locally. Wait for the QR and print or
save to PDF outside this folder. Give the sheet separately to the recipient.
The QR carries the public family digest for receive --scan, never a password.
Do not trust a QR from an unverified folder.

После проверки откройте PRINT.html локально. Дождитесь QR и распечатайте
лист или сохраните PDF вне папки. Передайте лист получателю отдельно.
В QR только контрольная сумма для receive --scan. Пароль передайте отдельно.
Не доверяйте QR из непроверенного комплекта.
""".encode('utf-8')
    record = dict(kind='proxy-workbench/family-kit', format=1, components=summary,
                  guide_sha256=_hash(guide), profile=None)
    if sealed is not None:
        record['profile'] = dict(format='PWBFAMILY-1', bytes=len(sealed), sha256=_hash(sealed))
    template = None
    if print_guide:
        # Break the hash cycle by committing to a template with a zero receipt.
        # Verification also compares the complete, filled-in sheet byte for byte.
        template = family_print.template(summary['apk_sha256'])
        record.update(format=2, print_template_sha256=_hash(template))
    raw = _encoded(record)
    sheet = family_print.fill(template, _hash(raw)) if template is not None else None
    return guide, raw, sheet


def _inspect(folder, apk_sha256, manifest_sha256):
    """Authenticate the family inventory before interpreting any component metadata."""
    apk_digest = mobile._digest(apk_sha256)
    expected = mobile._digest(manifest_sha256)
    before = _inventory(folder)
    names = before[1]
    required = {MOBILE, CORES, MANIFEST, GUIDE}
    if names.keys() not in (required, required | {PROFILE}, required | {PROFILE, family_print.FILENAME}):
        raise VpnError('unexpected_inventory')
    if any(entry[0] != ('dir' if key in (MOBILE, CORES) else 'file') for key, entry in names.items()):
        raise VpnError('unsafe_path')
    raw = delivery._read_bounded(folder / MANIFEST, MAX_TEXT, 'invalid_manifest')
    if _hash(raw) != expected:
        raise VpnError('family_manifest_mismatch')
    try:
        record = json.loads(raw.decode('ascii'), object_pairs_hook=files._unique)
        mobile_digest = mobile._digest(record['components']['mobile_manifest_sha256'])
    except (ValueError, KeyError, TypeError, RecursionError):
        raise VpnError('invalid_manifest') from None
    mobile_dir, core_dir = folder / MOBILE, folder / CORES
    summary, components = _components(mobile_dir, core_dir, apk_digest, mobile_digest)
    sealed = None
    if PROFILE in names:
        sealed = delivery._read_bounded(folder / PROFILE, MAX_SEALED, 'invalid_profile_envelope')
        if len(sealed) <= HEADER + 16 or not sealed.startswith(MAGIC):
            raise VpnError('invalid_profile_envelope')
    guide, canonical, sheet = _documents(summary, sealed, print_guide=family_print.FILENAME in names)
    if raw != canonical:
        raise VpnError('family_manifest_mismatch')
    if guide != delivery._read_bounded(folder / GUIDE, MAX_TEXT, 'guide_mismatch'):
        raise VpnError('guide_mismatch')
    if sheet is not None and sheet != delivery._read_bounded(
            folder / family_print.FILENAME, MAX_TEXT, 'print_guide_mismatch'):
        raise VpnError('print_guide_mismatch')
    if before != _inventory(folder) or components != (_inventory(mobile_dir), _inventory(core_dir)):
        raise VpnError('changed_file')
    receipt = dict(ok=True, code='ok', manifest_sha256=expected, **summary,
                   encrypted_profile=sealed is not None, apk_certificate_verified=False)
    if sheet is not None:
        receipt.update(print_guide=family_print.FILENAME, pdf_requires_print=True)
    return receipt, sealed, _encoded(summary), (before, *components)


def _copy_component(source, destination, snapshot, transaction):
    transaction.mkdir(destination)
    for name, (kind, *stamp) in snapshot[1].items():
        if kind != 'file':
            raise VpnError('unsafe_path')
        path = files._local(source / name)
        with files._read(path, private=False) as (stream, info):
            if delivery._file_stamp(info) != tuple(stamp):
                raise VpnError('changed_file')
            digest = delivery._stream_digest(stream, info.st_size, 'changed_file')
        delivery._stream_copy_new(path, destination / name, info.st_size, digest, tuple(stamp), transaction)


def _new_folder(path, sources):
    target = files._local(path)
    if os.path.lexists(target):
        raise VpnError('destination_exists')
    if any(target.resolve().is_relative_to(source.resolve()) for source in sources):
        raise VpnError('separate_destination_required')
    return target, offline._folder(target.parent)


def create(kit, *, mobile_kit, offline_kit, apk_sha256, mobile_manifest_sha256, profile=None,
           profile_format=None, confirm_profile=False, passphrase_stdin=False, print_guide=False,
           pdf_guide=False):
    if pdf_guide:
        print_guide = True
    if profile is not None:
        if confirm_profile is not True or profile_format not in vpn_devices.FILENAMES:
            raise VpnError('profile_consent_required')
    elif confirm_profile or profile_format is not None or passphrase_stdin or print_guide:
        raise VpnError('profile_required')
    with offline._errors('source_unavailable'):
        client = files._local(mobile_kit)
        cores = files._local(offline_kit)
        target, parent = _new_folder(kit, (client, cores))
        summary, snapshots = _components(client, cores, apk_sha256, mobile_manifest_sha256)
        sealed = None if profile is None else _seal(profile, profile_format, _encoded(summary), passphrase_stdin)
        guide, raw, sheet = _documents(summary, sealed, print_guide=print_guide)
    # The PDF is a print artifact, separate from the byte-exact kit inventory.
    # Publish both in a single rename. A failed render never leaves a half-kit.
    pdf = family_print.render_pdf(summary['apk_sha256'], _hash(raw)) if pdf_guide else None
    with offline._staged_folder(target, parent, 'destination_exists') as (root, transaction):
        stage = root
        if pdf is not None:
            stage = root / 'kit'
            transaction.mkdir(stage)
            offline._write_new(root / 'PRINT.pdf', pdf, transaction)
        _copy_component(client, stage / MOBILE, snapshots[0], transaction)
        _copy_component(cores, stage / CORES, snapshots[1], transaction)
        offline._write_new(stage / GUIDE, guide, transaction)
        if sealed is not None:
            offline._write_new(stage / PROFILE, sealed, transaction)
        if sheet is not None:
            offline._write_new(stage / family_print.FILENAME, sheet, transaction)
        offline._write_new(stage / MANIFEST, raw, transaction)
        receipt = _inspect(stage, apk_sha256, _hash(raw))[0]
        if pdf is not None:
            if delivery._read_bounded(root / 'PRINT.pdf', 4 << 20, 'print_guide_mismatch') != pdf:
                raise VpnError('print_guide_mismatch')
            receipt.update(kit_subdirectory='kit', pdf_requires_print=False, pdf_guide='PRINT.pdf',
                           pdf_sha256=_hash(pdf))
        if snapshots != (_inventory(client), _inventory(cores)):
            raise VpnError('changed_file')
        return receipt


def verify(kit, *, apk_sha256, manifest_sha256):
    with offline._errors('kit_unavailable'):
        return _inspect(files._local(kit), apk_sha256, manifest_sha256)[0]


def receive(kit, *, apk_sha256, manifest_sha256=None, scan=None, profile_into, confirm_plaintext=False,
            passphrase_stdin=False):
    if confirm_plaintext is not True:
        raise VpnError('plaintext_consent_required')
    if scan is not None:
        if manifest_sha256 is not None:
            raise VpnError('ambiguous_family_digest')
        manifest_sha256 = family_print.scan_digest(scan)
    if os.name == 'nt' and sys.version_info < (3, 13):
        raise VpnError('private_storage_unavailable')
    with offline._errors('kit_unavailable'):
        folder = files._local(kit)
        # A PDF handover has an outer transfer folder. Plaintext beside
        # PRINT.pdf would travel with it, outside the verified kit inventory.
        transfer = folder
        if folder.name.casefold() == 'kit' and os.path.lexists(folder.parent / 'PRINT.pdf'):
            transfer = folder.parent
        target, parent = _new_folder(profile_into, (transfer,))
        receipt, sealed, binding, before = _inspect(folder, apk_sha256, manifest_sha256)
        if sealed is None:
            raise VpnError('profile_missing')
        kind, raw = _unseal(sealed, binding, passphrase_stdin)
        filename = vpn_devices.FILENAMES[kind]
    with offline._staged_folder(target, parent, 'destination_exists') as (stage, transaction):
        offline._write_new(stage / filename, raw, transaction)
        if (delivery._read_bounded(stage / filename, MAX_PROFILE, 'profile_write_failed') != raw
                or before != (_inventory(folder), _inventory(folder / MOBILE), _inventory(folder / CORES))):
            raise VpnError('changed_file')
        return dict(receipt, profile_filename=filename, plaintext_written=True)


def _parser() -> argparse.ArgumentParser:
    parser = files._Parser(prog='proxy-workbench family-kit', description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='command', required=True)
    for action in ('create', 'verify', 'receive'):
        sub = commands.add_parser(action, allow_abbrev=False)
        sub.add_argument('--kit', type=Path, required=True, help='family folder')
        sub.add_argument('--apk-sha256', required=True, help='independently trusted APK digest')
        if action == 'create':
            sub.add_argument('--mobile-kit', required=True, type=Path)
            sub.add_argument('--offline-kit', required=True, type=Path, help='verified core-only folder')
            sub.add_argument('--mobile-manifest-sha256', required=True)
            sub.add_argument('--profile', type=Path, help='one existing private Workbench device export')
            sub.add_argument('--profile-format', choices=tuple(vpn_devices.FILENAMES))
            sub.add_argument('--confirm-profile', action='store_true',
                             help='consent to sharing this entire profile, including any credentials')
            printing = sub.add_mutually_exclusive_group()
            printing.add_argument('--pdf-guide', action='store_true',
                                  help='create one transfer folder with kit/ and a ready PRINT.pdf using local Chromium')
            printing.add_argument('--print-guide', action='store_true',
                             help='include offline PRINT.html with import QR for a sealed profile, print to PDF manually')
        elif action == 'receive':
            trust = sub.add_mutually_exclusive_group(required=True)
            trust.add_argument('--manifest-sha256', help='trusted digest of the family manifest')
            trust.add_argument('--scan', metavar='CODE', help='full QR text from the sender’s separately trusted sheet')
        else:
            sub.add_argument('--manifest-sha256', required=True, help='trusted digest of the family manifest')
        if action == 'receive':
            sub.add_argument('--profile-into', type=Path, required=True, help='new private destination directory')
            sub.add_argument('--confirm-plaintext', action='store_true', help='write one decrypted client file')
        if action != 'verify':
            sub.add_argument('--passphrase-stdin', action='store_true', help='read passphrase from a pipe')
    return parser


def main(argv=None):
    options = vars(_parser().parse_args(argv))
    operation = {'create': create, 'verify': verify, 'receive': receive}[options.pop('command')]
    try:
        result = operation(**options)
    except VpnError as exc:
        result = dict(ok=False, code=exc.code)
    print(json.dumps(result, sort_keys=True))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())

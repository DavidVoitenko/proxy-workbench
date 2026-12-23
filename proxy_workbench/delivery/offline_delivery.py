"""Portable offline delivery folder with the owner's local app, pinned cores and bilingual guide.

The delivery folder combines:

* ``app/<filename>`` — an exact, streaming-copied local Proxy Workbench artifact
  supplied by the owner and verified against an independently trusted SHA-256
  provided on the local CLI (never trusted from inside the delivery folder);
* ``cores/`` — the existing ``offline_kit`` folder of unmodified official mihomo
  archives verified against the packaged ``vpn-cores.json`` manifest;
* ``OFFLINE-DELIVERY.json``, ``OFFLINE-GUIDE.html`` and ``OFFLINE-GUIDE.txt`` —
  deterministic UTF-8 metadata and self-contained Russian/English instructions,
  including explicit code-signature warnings and AGPL-3.0-only / GNU GPL v3 license
  notices.

Core bytes are decompressed only for hashing. The app is copied as supplied.
No download, program execution or scan of the owner's workspace is performed.
"""
from __future__ import annotations

import hashlib
import hmac
import html
import json
import os
from pathlib import Path
import re

from proxy_workbench.base.storage import backup_guard
from . import offline_kit as kit
from proxy_workbench.base import paths
from . import update_preflight as preflight
from proxy_workbench.vpn import distribution as dist
from proxy_workbench.base.branding import PRODUCT_NAME, PRODUCT_VERSION, PROJECT_URL
from proxy_workbench.vpn.exits import VpnError


FORMAT = 1
MANIFEST = 'OFFLINE-DELIVERY.json'
GUIDE_HTML = 'OFFLINE-GUIDE.html'
GUIDE_TEXT = 'OFFLINE-GUIDE.txt'
APP_DIR = 'app'
CORES_DIR = 'cores'

_MANIFEST_LIMIT = 64 * 1024
_GUIDE_LIMIT = 256 * 1024
_HEX64 = re.compile(r'[a-fA-F0-9]{64}')
_SAFE_APP_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9._ -]{0,179}')
ALLOWED_APP_SUFFIXES = ('.tar.gz', '.dmg', '.zip', '.exe', '.msi', '.whl', '.pkg', '.appimage')
_APP_KINDS = {
    '.tar.gz': 'source-archive',
    '.dmg': 'macos-dmg',
    '.zip': 'archive-zip',
    '.exe': 'windows-executable',
    '.msi': 'windows-installer',
    '.whl': 'wheel',
    '.pkg': 'macos-pkg',
    '.appimage': 'linux-appimage',
}
_RESERVED_NAMES = frozenset({
    MANIFEST.casefold(),
    GUIDE_HTML.casefold(),
    GUIDE_TEXT.casefold(),
    APP_DIR.casefold(),
    CORES_DIR.casefold(),
    kit.LISTING.casefold(),
})


def _trusted_sha256(value: str) -> str:
    if not isinstance(value, str) or not _HEX64.fullmatch(value):
        raise VpnError('trusted_app_sha256_required')
    return value.lower()


# Offline media can carry a preview. Update candidates still require a stable tag.
_DELIVERY_VERSION = re.compile(preflight.VERSION.pattern + r'(?:(?:a|b|rc)(?:0|[1-9][0-9]{0,8}))?')


def _validate_version(value: str) -> str:
    if not isinstance(value, str) or not _DELIVERY_VERSION.fullmatch(value):
        raise VpnError('invalid_app_version')
    return value


def _app_suffix(name: str) -> str | None:
    lowered = name.casefold()
    for suffix in ALLOWED_APP_SUFFIXES:
        if lowered.endswith(suffix):
            return suffix
    return None


def _validate_app_name(name: str) -> str:
    if (not isinstance(name, str) or not _SAFE_APP_NAME.fullmatch(name)
            or '..' in name or name.endswith(('.', ' '))
            or name.casefold() in _RESERVED_NAMES or backup_guard.contains_credential(name)
            or re.fullmatch(r'con|prn|aux|nul|com[1-9]|lpt[1-9]', name.split('.')[0].rstrip(), re.I)):
        raise VpnError('invalid_app_name')
    suffix = _app_suffix(name)
    if suffix is None:
        raise VpnError('unsupported_app_format')
    return suffix


def _file_stamp(info) -> tuple[int, int, int, int, int, int]:
    return (info.st_dev, info.st_ino, info.st_nlink, info.st_size,
            info.st_mtime_ns, paths.snapshot_time_ns(info))


def _stream_digest(stream, expected_size: int, eof_code: str) -> str:
    digest = hashlib.sha256()
    remaining = expected_size
    while remaining:
        block = stream.read(min(dist._CHUNK, remaining))
        if not block:
            raise VpnError(eof_code)
        remaining -= len(block)
        digest.update(block)
    if stream.read(1):
        raise VpnError(eof_code)
    return digest.hexdigest()


def _check_app_container(stream, suffix: str, size: int) -> None:
    """Inspect magic bytes / container headers on the already-open stream without unpacking."""
    if suffix in ('.dmg', '.exe'):
        if not preflight._container(stream, suffix, size):
            raise VpnError('unexpected_container')
        return
    stream.seek(0)
    if suffix in ('.zip', '.whl'):
        if size < 22 or stream.read(4) not in (b'PK\x03\x04', b'PK\x05\x06'):
            raise VpnError('unexpected_container')
    elif suffix == '.tar.gz':
        if size < 10 or stream.read(2) != b'\x1f\x8b':
            raise VpnError('unexpected_container')
    elif suffix == '.msi':
        if size < 8 or stream.read(8) != b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1':
            raise VpnError('unexpected_container')
    elif suffix == '.pkg':
        if size < 4 or stream.read(4) != b'xar!':
            raise VpnError('unexpected_container')
    elif suffix == '.appimage':
        if size < 4 or stream.read(4) != b'\x7fELF':
            raise VpnError('unexpected_container')
    else:
        raise VpnError('unsupported_app_format')


def _verify_app_file(path: Path, expected_sha256: str) -> tuple[str, int, str, tuple[int, int, int, int, int, int]]:
    suffix = _validate_app_name(path.name)
    resolved = dist._local(path)
    with dist._read(resolved, private=False) as (stream, info):
        if info.st_size <= 0:
            raise VpnError('app_mismatch')
        actual = _stream_digest(stream, info.st_size, 'changed_file')
        if not hmac.compare_digest(actual, expected_sha256):
            raise VpnError('app_mismatch')
        _check_app_container(stream, suffix, info.st_size)
        stamp = _file_stamp(info)
    return resolved.name, info.st_size, _APP_KINDS[suffix], stamp


def _verify_core_source(source: Path, pins: dict):
    path = dist._local(source)
    with dist._read(path, private=False) as (stream, info):
        candidates = [pin for pin in pins.values() if pin.archive_size == info.st_size]
        if not candidates:
            raise VpnError('archive_mismatch')
        actual = _stream_digest(stream, info.st_size, 'changed_file')
        pin = next((item for item in candidates if hmac.compare_digest(item.archive_sha256, actual)), None)
        if pin is None:
            raise VpnError('archive_mismatch')
        stream.seek(0)
        dist._unpack(stream, pin, kit._Discard())
        stamp = _file_stamp(info)
    return pin, path, stamp


def _verify_core_archive_in_kit(path: Path, pin) -> None:
    with dist._read(dist._local(path), private=False) as (stream, info):
        if info.st_size != pin.archive_size:
            raise VpnError('archive_mismatch')
        actual = _stream_digest(stream, pin.archive_size, 'changed_file')
        if not hmac.compare_digest(actual, pin.archive_sha256):
            raise VpnError('archive_mismatch')
        stream.seek(0)
        dist._unpack(stream, pin, kit._Discard())


def _dir_inventory(folder: Path) -> dict[str, tuple[str, int, int, int, int, int, int]]:
    entries = {}
    with os.scandir(dist._local(folder)) as scan:
        for entry in scan:
            if len(entries) >= 64:
                raise VpnError('unexpected_file')
            info = os.lstat(entry.path)
            if entry.is_symlink():
                kind = 'other'
            elif entry.is_file(follow_symlinks=False):
                kind = 'file'
            elif entry.is_dir(follow_symlinks=False):
                kind = 'dir'
            else:
                kind = 'other'
            entries[entry.name] = (kind, *_file_stamp(info))
    return entries


def _stream_copy_new(src_path: Path, dst_path: Path, expected_size: int, expected_sha256: str,
                     expected_stamp: tuple[int, int, int, int, int, int], stage: kit._Stage) -> None:
    with dist._read(dist._local(src_path), private=False) as (src_stream, src_info):
        if _file_stamp(src_info) != expected_stamp or src_info.st_size != expected_size:
            raise VpnError('changed_file')
        computed = hashlib.sha256()
        copied = 0
        with stage.write(dst_path, sha256=expected_sha256) as dst_stream:
            while copied < expected_size:
                block = src_stream.read(min(dist._CHUNK, expected_size - copied))
                if not block:
                    raise VpnError('changed_file')
                computed.update(block)
                if dst_stream.write(block) != len(block):
                    raise VpnError('storage_error')
                copied += len(block)
            if src_stream.read(1) or not hmac.compare_digest(computed.hexdigest(), expected_sha256):
                raise VpnError('changed_file')


def _signature_warning() -> dict:
    return {
        'code_signature_verified': False,
        'notarization_verified': False,
        'ru': (
            'Предупреждение о подписи: автономная папка НЕ проверяет подпись кода ОС '
            '(Developer ID / Authenticode) и нотаризацию Apple. Перед установкой на чистом '
            'устройстве сверьте SHA-256 файла приложения с независимой доверенной суммой и, '
            'при наличии полного комплекта релиза или подписанного обновления, используйте verify_release '
            'или update-preflight.'
        ),
        'en': (
            'Signature warning: this offline delivery folder does NOT verify OS code signatures '
            '(Developer ID / Authenticode) or Apple notarization. Before installing on a clean '
            'device, verify the application SHA-256 against an independently trusted checksum and, '
            'for a complete release or a signed update, use verify_release or '
            'update-preflight.'
        ),
        'verify_commands': [
            'python packaging/verify_release.py <release-manifest.json> --dir <complete-release-dir>',
            'python -m proxy_workbench.update_preflight --manifest <update.json> '
            '--artifact <delivery>/app/<app-filename> --data <data-dir> '
            '--publisher-key <64-hex-ed25519-key>',
        ],
    }


def _license_notice(core_version: str) -> dict:
    return {
        'app': {
            'name': PRODUCT_NAME,
            'license': 'AGPL-3.0-only',
            'url': f'{PROJECT_URL}/blob/main/LICENSE',
            'ru': 'Proxy Workbench распространяется по лицензии AGPL-3.0-only.',
            'en': 'Proxy Workbench is distributed under the AGPL-3.0-only license.',
        },
        'cores': {
            'name': 'mihomo',
            'version': core_version,
            'license': 'GNU General Public License v3',
            'repository': kit._REPOSITORY,
            'source_url': f'{kit._REPOSITORY}/tree/{core_version}',
            'license_url': f'{kit._REPOSITORY}/blob/{core_version}/LICENSE',
            'ru': (
                'Архивы ядра mihomo распространяются их авторами по лицензии GNU GPL v3 без '
                'изменений и перепаковки. При передаче папки другому лицу соблюдайте условия GPL v3 '
                'и при необходимости приложите исходный код соответствующего тега.'
            ),
            'en': (
                'mihomo core archives are distributed unmodified by their authors under GNU GPL v3. '
                'If you hand this folder to someone else, comply with GPL v3 and bring the '
                'matching tagged source code if the recipient cannot reach it.'
            ),
        },
    }


def _install_steps(pins, language):
    """Preserve signed format-1 guides byte for byte for standard-only kits."""
    compatible = [pin for pin in pins if pin.target in dist.COMPATIBLE_TARGETS]
    if not compatible:
        return [f'python -m proxy_workbench.offline_kit install --kit <delivery-dir>/{CORES_DIR} --data <data-dir>']

    steps = [
        '# При передаче от другого отправителя проверьте его подпись отдельно полученным ключом. При ошибке остановитесь.'
        if language == 'ru' else
        '# For a handover, verify the signature using a separately trusted sender key. Stop on any failure.',
        'python -m proxy_workbench delivery-signature verify --delivery "<delivery-dir>" '
        '--app-sha256 "<trusted-sha256>" --public-key-file "<trusted-key-file>" --signature "<signature-file>"',
        '# Замените пути. Выберите одну команду для своей ОС. Вариант compatible доступен только на Intel/AMD x86-64.'
        if language == 'ru' else
        '# Replace the paths. Choose one command for your OS. Only Intel/AMD x86-64 supports compatible.',
    ]
    ordinary = [pin.target for pin in pins if pin.target in kit.PLATFORMS]
    if ordinary:
        steps.extend([
            '# standard (' + ', '.join(ordinary) + ')',
            f'python -m proxy_workbench offline-kit install --kit "<delivery-dir>/{CORES_DIR}" '
            '--data "<data-dir>" --cpu standard',
        ])
    for pin in compatible:
        steps.extend(['# ' + pin.target, kit._compatible_command(pin, f'<delivery-dir>/{CORES_DIR}')])
    return steps


def _guide_text(app_info: dict, pins: list) -> bytes:
    core_version = pins[0].version
    sig = _signature_warning()
    lic = _license_notice(core_version)
    lines = [
        'Proxy Workbench — Автономная папка передачи / Portable Offline Delivery (format 1)',
        '====================================================================================',
        '',
        '[RU] Назначение и состав',
        '------------------------',
        'Эта папка предназначена для автономного переноса локально проверенной копии',
        f'{PRODUCT_NAME} вместе с неизменёнными официальными архивами ядра mihomo и',
        'локальной инструкцией по установке и проверке на чистом устройстве.',
        'Сборщик не добавляет данные рабочего пространства. Он копирует пакет приложения',
        'целиком без проверки его содержимого. Используйте только доверенный дистрибутив.',
        '',
        'Структура папки:',
        f'  - {APP_DIR}/{app_info["filename"]}  (приложение, {app_info["kind"]})',
        f'  - {CORES_DIR}/                      (набор ядер offline-kit: {kit.LISTING} и архивы mihomo)',
        f'  - {MANIFEST}         (канонический манифест UTF-8)',
        f'  - {GUIDE_HTML}           (автономная инструкция RU/EN в HTML)',
        f'  - {GUIDE_TEXT}            (эта текстовая инструкция RU/EN)',
        '',
        '[RU] Приложение (требует независимой проверки SHA-256)',
        f'  Файл: {APP_DIR}/{app_info["filename"]}',
        f'  Версия: {app_info["version"]}',
        f'  Тип: {app_info["kind"]}',
        f'  Размер (байт): {app_info["size"]}',
        f'  SHA-256 (сверено при сборке по сумме владельца): {app_info["sha256"]}',
        '',
        '[RU] Предупреждение о подписи и лицензиях',
        f'  Подпись: {sig["ru"]}',
        f'  Лицензия приложения: {lic["app"]["license"]} ({lic["app"]["url"]})',
        f'  Лицензия ядер: {lic["cores"]["license"]} ({lic["cores"]["license_url"]})',
        f'  Исходный код ядра: {lic["cores"]["source_url"]}',
        f'  Примечание: {lic["cores"]["ru"]}',
        '',
        '[RU] Архивы ядра mihomo (не распаковывать и не запускать вручную)',
        f'  Версия ядра: {core_version}',
    ]
    for pin in pins:
        lines.append(
            f'  - {pin.target}: {CORES_DIR}/{pin.archive} | archive_size={pin.archive_size} '
            f'| archive_sha256={pin.archive_sha256} | program_sha256={pin.sha256}'
        )
    lines += [
        '',
        '[RU] Установка и проверка на чистом устройстве',
        '  1. Не запускайте и не распаковывайте файлы до проверки контрольных сумм.',
        '  2. Сверьте SHA-256 файла приложения независимой утилитой ОС с доверенной суммой владельца',
        '     (НЕ берите доверенную сумму только из файлов внутри переносимой папки):',
        f'     macOS:   shasum -a 256 "{APP_DIR}/{app_info["filename"]}"',
        f'     Linux:   sha256sum "{APP_DIR}/{app_info["filename"]}"',
        f'     Windows: Get-FileHash ".\\{APP_DIR}\\{app_info["filename"]}" -Algorithm SHA256',
        '  3. Используйте доверенные инструменты вне папки. Для полного релиза нужен весь набор файлов, для подписанного обновления — ключ издателя.',
        '     python packaging/verify_release.py <release-manifest.json> --dir <complete-release-dir>',
        f'     python -m proxy_workbench.update_preflight --manifest <update.json> '
        f'--artifact "./{APP_DIR}/{app_info["filename"]}" --data <data-dir> --publisher-key <64-hex-key>',
        '     Перед обновлением существующей установки остановите запись и сделайте резервную копию БД.',
        f'  4. Если проверка не пройдена, остановитесь. Устанавливайте только проверенный файл {APP_DIR}/{app_info["filename"]}.',
        '  5. Проверьте папку в доверенном окружении Python с той же версией Workbench. Только при успехе установите ядро для текущей платформы:',
        f'     python -m proxy_workbench.offline_kit verify-delivery --delivery <delivery-dir> '
        f'--app-sha256 <trusted-sha256> --app-version {app_info["version"]}',
        f'     python -m proxy_workbench.offline_kit verify --kit <delivery-dir>/{CORES_DIR}',
        *('     ' + line for line in _install_steps(pins, 'ru')),
        '     python -m proxy_workbench.vpn_distribution --data <data-dir> --status',
        '',
        '====================================================================================',
        '',
        '[EN] Purpose and Contents',
        '-------------------------',
        f'This folder carries a locally verified copy of {PRODUCT_NAME} together with',
        'unmodified official mihomo core archives and offline verification/installation steps.',
        'The tool skips workspace data. It copies the supplied application package',
        'without inspecting its contents. Use a trusted distribution only.',
        '',
        'Folder layout:',
        f'  - {APP_DIR}/{app_info["filename"]}  (application artifact, {app_info["kind"]})',
        f'  - {CORES_DIR}/                      (offline-kit core folder: {kit.LISTING} and mihomo archives)',
        f'  - {MANIFEST}         (canonical UTF-8 manifest)',
        f'  - {GUIDE_HTML}           (self-contained RU/EN HTML guide)',
        f'  - {GUIDE_TEXT}            (this RU/EN plain-text guide)',
        '',
        '[EN] Application (requires independent SHA-256 verification)',
        f'  File: {APP_DIR}/{app_info["filename"]}',
        f'  Version: {app_info["version"]}',
        f'  Kind: {app_info["kind"]}',
        f'  Size (bytes): {app_info["size"]}',
        f'  SHA-256 (checked against owner CLI digest at creation): {app_info["sha256"]}',
        '',
        '[EN] Signature Warning and Licenses',
        f'  Signature: {sig["en"]}',
        f'  Application license: {lic["app"]["license"]} ({lic["app"]["url"]})',
        f'  Cores license: {lic["cores"]["license"]} ({lic["cores"]["license_url"]})',
        f'  Core source tag: {lic["cores"]["source_url"]}',
        f'  Note: {lic["cores"]["en"]}',
        '',
        '[EN] mihomo Core Archives (do not unpack or run manually)',
        f'  Core version: {core_version}',
    ]
    for pin in pins:
        lines.append(
            f'  - {pin.target}: {CORES_DIR}/{pin.archive} | archive_size={pin.archive_size} '
            f'| archive_sha256={pin.archive_sha256} | program_sha256={pin.sha256}'
        )
    lines += [
        '',
        '[EN] Clean-Device Installation and Verification',
        '  1. Do not launch or unpack any file before verifying checksums.',
        '  2. Verify the application SHA-256 with a built-in OS tool against the owner\'s',
        '     independently trusted checksum (NEVER trust a checksum only from this folder):',
        f'     macOS:   shasum -a 256 "{APP_DIR}/{app_info["filename"]}"',
        f'     Linux:   sha256sum "{APP_DIR}/{app_info["filename"]}"',
        f'     Windows: Get-FileHash ".\\{APP_DIR}\\{app_info["filename"]}" -Algorithm SHA256',
        '  3. Use trusted tools outside this folder. Release verification needs all release files. A signed update needs a trusted publisher key.',
        '     python packaging/verify_release.py <release-manifest.json> --dir <complete-release-dir>',
        f'     python -m proxy_workbench.update_preflight --manifest <update.json> '
        f'--artifact "./{APP_DIR}/{app_info["filename"]}" --data <data-dir> --publisher-key <64-hex-key>',
        '     Before upgrading an existing installation, stop writers and back up data.',
        f'  4. Stop if verification fails. Install only the verified {APP_DIR}/{app_info["filename"]} file.',
        '  5. Use a trusted Python environment with the same Workbench version. Verify the delivery folder. Only on success, install the core for this machine:',
        f'     python -m proxy_workbench.offline_kit verify-delivery --delivery <delivery-dir> '
        f'--app-sha256 <trusted-sha256> --app-version {app_info["version"]}',
        f'     python -m proxy_workbench.offline_kit verify --kit <delivery-dir>/{CORES_DIR}',
        *('     ' + line for line in _install_steps(pins, 'en')),
        '     python -m proxy_workbench.vpn_distribution --data <data-dir> --status',
        '',
    ]
    return ('\n'.join(lines)).encode('utf-8')


def _guide_html(app_info: dict, pins: list) -> bytes:
    esc = lambda value: html.escape(str(value), quote=True)
    core_version = pins[0].version
    sig = _signature_warning()
    lic = _license_notice(core_version)
    core_rows = '\n'.join(
        f'      <tr><td><code>{esc(pin.target)}</code></td>'
        f'<td><code>{esc(CORES_DIR)}/{esc(pin.archive)}</code></td>'
        f'<td>{pin.archive_size}</td>'
        f'<td><code>{esc(pin.archive_sha256)}</code></td>'
        f'<td><code>{esc(pin.sha256)}</code></td></tr>'
        for pin in pins
    )
    rollback_ru = (
        'Перед обновлением существующей установки остановите запись и сделайте отдельную '
        'резервную копию базы данных и настроек; сохраняйте предыдущую программу до успешного запуска.'
    )
    rollback_en = ''.join(f'<li>{esc(item)}</li>' for item in preflight.ROLLBACK)
    app_rel = f'{APP_DIR}/{app_info["filename"]}'
    install_ru = '\n'.join(_install_steps(pins, 'ru'))
    install_en = '\n'.join(_install_steps(pins, 'en'))
    page = f"""<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
  <title>{esc(PRODUCT_NAME)} — Автономная папка передачи / Offline Delivery</title>
  <style>
    body {{ font-family: system-ui, -apple-system, sans-serif; line-height: 1.5; max-width: 960px; margin: 24px auto; padding: 0 16px; color: #1b1f23; background: #ffffff; }}
    h1, h2, h3 {{ line-height: 1.25; }}
    nav a {{ margin-right: 12px; }}
    .box {{ border: 1px solid #d0d7de; border-radius: 6px; padding: 12px 16px; margin: 12px 0; background: #f6f8fa; }}
    .warn {{ border-left: 4px solid #9a6700; background: #fff8c5; padding: 12px 16px; margin: 12px 0; }}
    table {{ border-collapse: collapse; width: 100%; margin: 12px 0; font-size: 0.92em; }}
    th, td {{ border: 1px solid #d0d7de; padding: 6px 8px; text-align: left; vertical-align: top; word-break: break-word; }}
    th {{ background: #f6f8fa; }}
    code, pre {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.9em; }}
    pre {{ background: #f6f8fa; border: 1px solid #d0d7de; border-radius: 6px; padding: 10px 12px; overflow-x: auto; }}
  </style>
</head>
<body>
  <h1>{esc(PRODUCT_NAME)} — Автономная передача / Portable Offline Delivery (format {FORMAT})</h1>
  <nav><a href="#ru">Русский</a> <a href="#en">English</a></nav>

  <section id="ru">
    <h2>Русская инструкция</h2>
    <div class="box">
      <p>Автономная папка объединяет проверенный локальный файл приложения <strong>{esc(PRODUCT_NAME)}</strong>,
      неизменённые архивы ядра <strong>mihomo</strong> (<code>{esc(CORES_DIR)}/</code>) и эту инструкцию.</p>
      <p>Сборщик не добавляет данные рабочего пространства. Он копирует пакет целиком без проверки его содержимого. Используйте доверенный дистрибутив.</p>
    </div>

    <h3>1. Передаваемое приложение</h3>
    <table>
      <tr><th>Поле</th><th>Значение</th></tr>
      <tr><td>Файл</td><td><code>{esc(app_rel)}</code></td></tr>
      <tr><td>Версия</td><td><code>{esc(app_info['version'])}</code></td></tr>
      <tr><td>Тип контейнера</td><td><code>{esc(app_info['kind'])}</code></td></tr>
      <tr><td>Размер (байт)</td><td>{app_info['size']}</td></tr>
      <tr><td>SHA-256 (по доверенной сумме CLI)</td><td><code>{esc(app_info['sha256'])}</code></td></tr>
    </table>

    <div class="warn">
      <h3>Предупреждение о подписи</h3>
      <p>{esc(sig['ru'])}</p>
      <p>{esc(rollback_ru)}</p>
    </div>

    <div class="box">
      <h3>Лицензии</h3>
      <p><strong>{esc(PRODUCT_NAME)}:</strong> {esc(lic['app']['license'])} — <code>{esc(lic['app']['url'])}</code>. {esc(lic['app']['ru'])}</p>
      <p><strong>mihomo ({esc(core_version)}):</strong> {esc(lic['cores']['license'])} — <code>{esc(lic['cores']['license_url'])}</code>; исходный код: <code>{esc(lic['cores']['source_url'])}</code>. {esc(lic['cores']['ru'])}</p>
    </div>

    <h3>2. Архивы ядра mihomo ({esc(core_version)})</h3>
    <table>
      <tr><th>Платформа</th><th>Файл</th><th>Размер</th><th>SHA-256 архива</th><th>SHA-256 программы</th></tr>
{core_rows}
    </table>

    <h3>3. Установка и проверка на чистом устройстве</h3>
    <ol>
      <li>Не запускайте и не распаковывайте файлы до завершения проверки контрольных сумм.</li>
      <li>Сверьте SHA-256 файла приложения с независимой доверенной суммой владельца (не доверяйте сумме только из этой папки):</li>
    </ol>
    <pre>shasum -a 256 "{esc(app_rel)}"
sha256sum "{esc(app_rel)}"
Get-FileHash ".\\{esc(APP_DIR)}\\{esc(app_info['filename'])}" -Algorithm SHA256</pre>
    <ol start="3">
      <li>Используйте доверенные инструменты вне папки. Для проверки релиза нужны все его файлы, для подписанного обновления — доверенный ключ издателя.</li>
    </ol>
    <pre>python packaging/verify_release.py &lt;release-manifest.json&gt; --dir &lt;complete-release-dir&gt;
python -m proxy_workbench.update_preflight --manifest &lt;update.json&gt; --artifact "./{esc(app_rel)}" --data &lt;data-dir&gt; --publisher-key &lt;64-hex-key&gt;</pre>
    <ol start="4">
      <li>Если проверка не пройдена, остановитесь. Установите {esc(PRODUCT_NAME)} из проверенного файла <code>{esc(app_rel)}</code>.</li>
      <li>Проверьте папку в доверенном окружении Python с той же версией Workbench. Только при успехе установите ядро mihomo для текущей платформы:</li>
    </ol>
    <pre>python -m proxy_workbench.offline_kit verify-delivery --delivery &lt;delivery-dir&gt; --app-sha256 &lt;trusted-sha256&gt; --app-version {esc(app_info['version'])}
python -m proxy_workbench.offline_kit verify --kit &lt;delivery-dir&gt;/{esc(CORES_DIR)}
{esc(install_ru)}
python -m proxy_workbench.vpn_distribution --data &lt;data-dir&gt; --status</pre>
  </section>

  <hr>

  <section id="en">
    <h2>English Guide</h2>
    <div class="box">
      <p>This portable folder packages a locally verified <strong>{esc(PRODUCT_NAME)}</strong> artifact together with
      unmodified official <strong>mihomo</strong> core archives (<code>{esc(CORES_DIR)}/</code>) and this offline guide.</p>
      <p>The tool skips workspace data. It copies the application package without inspecting its contents. Use a trusted distribution only.</p>
    </div>

    <h3>1. Application Artifact</h3>
    <table>
      <tr><th>Field</th><th>Value</th></tr>
      <tr><td>File</td><td><code>{esc(app_rel)}</code></td></tr>
      <tr><td>Version</td><td><code>{esc(app_info['version'])}</code></td></tr>
      <tr><td>Container kind</td><td><code>{esc(app_info['kind'])}</code></td></tr>
      <tr><td>Size (bytes)</td><td>{app_info['size']}</td></tr>
      <tr><td>SHA-256 (verified via owner CLI digest)</td><td><code>{esc(app_info['sha256'])}</code></td></tr>
    </table>

    <div class="warn">
      <h3>Signature Warning</h3>
      <p>{esc(sig['en'])}</p>
      <ul>{rollback_en}</ul>
    </div>

    <div class="box">
      <h3>License Notices</h3>
      <p><strong>{esc(PRODUCT_NAME)}:</strong> {esc(lic['app']['license'])} — <code>{esc(lic['app']['url'])}</code>. {esc(lic['app']['en'])}</p>
      <p><strong>mihomo ({esc(core_version)}):</strong> {esc(lic['cores']['license'])} — <code>{esc(lic['cores']['license_url'])}</code>; tagged source: <code>{esc(lic['cores']['source_url'])}</code>. {esc(lic['cores']['en'])}</p>
    </div>

    <h3>2. mihomo Core Archives ({esc(core_version)})</h3>
    <table>
      <tr><th>Platform</th><th>File</th><th>Size</th><th>Archive SHA-256</th><th>Program SHA-256</th></tr>
{core_rows}
    </table>

    <h3>3. Clean-Device Verification and Installation</h3>
    <ol>
      <li>Do not launch or unpack any file before verifying checksums.</li>
      <li>Verify the application SHA-256 against the owner's independently trusted digest (never trust a digest only from inside this folder):</li>
    </ol>
    <pre>shasum -a 256 "{esc(app_rel)}"
sha256sum "{esc(app_rel)}"
Get-FileHash ".\\{esc(APP_DIR)}\\{esc(app_info['filename'])}" -Algorithm SHA256</pre>
    <ol start="3">
      <li>Use trusted tools outside this folder. Release verification needs all release files. A signed update needs a trusted publisher key.</li>
    </ol>
    <pre>python packaging/verify_release.py &lt;release-manifest.json&gt; --dir &lt;complete-release-dir&gt;
python -m proxy_workbench.update_preflight --manifest &lt;update.json&gt; --artifact "./{esc(app_rel)}" --data &lt;data-dir&gt; --publisher-key &lt;64-hex-key&gt;</pre>
    <ol start="4">
      <li>Stop if verification fails. Install {esc(PRODUCT_NAME)} from the verified <code>{esc(app_rel)}</code> artifact.</li>
      <li>Use a trusted Python environment with the same Workbench version. Verify the delivery folder. Only on success, install the mihomo core for this platform:</li>
    </ol>
    <pre>python -m proxy_workbench.offline_kit verify-delivery --delivery &lt;delivery-dir&gt; --app-sha256 &lt;trusted-sha256&gt; --app-version {esc(app_info['version'])}
python -m proxy_workbench.offline_kit verify --kit &lt;delivery-dir&gt;/{esc(CORES_DIR)}
{esc(install_en)}
python -m proxy_workbench.vpn_distribution --data &lt;data-dir&gt; --status</pre>
  </section>
</body>
</html>
"""
    return page.encode('utf-8')


def _manifest_bytes(app_info: dict, pins: list, listing_bytes: bytes,
                    html_bytes: bytes, text_bytes: bytes) -> bytes:
    core_version = pins[0].version
    payload = {
        'format': FORMAT,
        'product': 'proxy-workbench',
        'app': {
            'filename': app_info['filename'],
            'kind': app_info['kind'],
            'path': f'{APP_DIR}/{app_info["filename"]}',
            'size': app_info['size'],
            'sha256': app_info['sha256'],
            'version': app_info['version'],
            'trust_source': 'owner_cli_sha256',
        },
        'cores': {
            'dir': CORES_DIR,
            'listing': f'{CORES_DIR}/{kit.LISTING}',
            'listing_size': len(listing_bytes),
            'listing_sha256': hashlib.sha256(listing_bytes).hexdigest(),
            'version': core_version,
            'platforms': [pin.target for pin in pins],
            'archives': [
                {
                    'platform': pin.target,
                    'archive': pin.archive,
                    'archive_size': pin.archive_size,
                    'archive_sha256': pin.archive_sha256,
                    'member': pin.member,
                    'program_size': pin.size,
                    'program_sha256': pin.sha256,
                }
                for pin in pins
            ],
        },
        'guides': {
            'html': {
                'path': GUIDE_HTML,
                'size': len(html_bytes),
                'sha256': hashlib.sha256(html_bytes).hexdigest(),
            },
            'text': {
                'path': GUIDE_TEXT,
                'size': len(text_bytes),
                'sha256': hashlib.sha256(text_bytes).hexdigest(),
            },
        },
        'signature_warning': _signature_warning(),
        'license_notice': _license_notice(core_version),
    }
    return (json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + '\n').encode('utf-8')


def _read_bounded(path: Path, limit: int, mismatch_code: str) -> bytes:
    with dist._read(dist._local(path), private=False) as (stream, info):
        if info.st_size > limit:
            raise VpnError(mismatch_code)
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise VpnError(mismatch_code)
    return raw


def create_delivery(delivery: Path, *, app: Path, app_sha256: str, archives,
                    app_version: str = PRODUCT_VERSION) -> dict:
    """Create a verified portable offline delivery folder without overwriting anything."""
    trusted_sha = _trusted_sha256(app_sha256)
    version = _validate_version(app_version)
    archives = list(archives)
    pins = kit._kit_pins(app_sha256=trusted_sha)
    if not 0 < len(archives) <= len(pins):
        raise VpnError('choose_archives')

    with kit._errors('destination_unavailable'):
        folder = dist._local(delivery)
        parent_info = kit._folder(folder.parent)
        if os.path.lexists(folder):
            raise VpnError('delivery_exists')

    with kit._errors('app_unavailable'):
        app_name, app_size, app_kind, app_stamp = _verify_app_file(Path(app), trusted_sha)
        app_source = dist._local(Path(app))

    with kit._errors('archive_unavailable'):
        chosen = {}
        for source in archives:
            pin, src_path, src_stamp = _verify_core_source(Path(source), pins)
            if pin.target in chosen:
                raise VpnError('duplicate_platform')
            chosen[pin.target] = (pin, src_path, src_stamp)

    ordered = [chosen[target] for target in pins if target in chosen]
    ordered_pins = [pin for pin, _, _ in ordered]
    app_info = {
        'filename': app_name,
        'kind': app_kind,
        'size': app_size,
        'sha256': trusted_sha,
        'version': version,
    }
    listing_bytes = kit._listing(ordered_pins)
    html_bytes = _guide_html(app_info, ordered_pins)
    text_bytes = _guide_text(app_info, ordered_pins)
    manifest_bytes = _manifest_bytes(app_info, ordered_pins, listing_bytes, html_bytes, text_bytes)

    target = folder
    with kit._staged_folder(target, parent_info, 'delivery_exists') as (folder, stage):
        app_dir = folder / APP_DIR
        cores_dir = folder / CORES_DIR
        stage.mkdir(app_dir)
        stage.mkdir(cores_dir)
        _stream_copy_new(app_source, app_dir / app_name, app_size, trusted_sha, app_stamp, stage)
        for pin, src_path, src_stamp in ordered:
            _stream_copy_new(src_path, cores_dir / pin.archive, pin.archive_size,
                             pin.archive_sha256, src_stamp, stage)
        kit._write_new(cores_dir / kit.LISTING, listing_bytes, stage)
        kit._write_new(folder / GUIDE_HTML, html_bytes, stage)
        kit._write_new(folder / GUIDE_TEXT, text_bytes, stage)
        kit._write_new(folder / MANIFEST, manifest_bytes, stage)

        stage.check()
        result = verify_delivery(folder, app_sha256=trusted_sha, app_version=version, app_name=app_name)
        if (result['cores']['platforms'] != [pin.target for pin in ordered_pins]
                or result['app']['filename'] != app_name):
            raise VpnError('changed_file')
        return result


def verify_delivery(delivery: Path, *, app_sha256: str, app_version: str | None = None,
                    app_name: str | None = None, details: bool = False) -> dict:
    """Verify the entire offline delivery folder against trusted CLI inputs and packaged pins."""
    trusted_sha = _trusted_sha256(app_sha256)
    expected_version = _validate_version(app_version) if app_version is not None else None
    if app_name is not None:
        _validate_app_name(app_name)

    with kit._errors('delivery_unavailable'):
        pins = kit._kit_pins(app_sha256=trusted_sha)
        folder = dist._local(delivery)
        before_root = kit._folder(folder)
        before_root_inv = _dir_inventory(folder)

        allowed_files = {MANIFEST, GUIDE_HTML, GUIDE_TEXT}
        allowed_dirs = {APP_DIR, CORES_DIR}
        unexpected = False
        for name, entry in before_root_inv.items():
            kind = entry[0]
            if not ((name in allowed_files and kind == 'file') or (name in allowed_dirs and kind == 'dir')):
                unexpected = True

        error = 'unexpected_file' if unexpected else None
        if error and not details:
            raise VpnError(error)

        app_dir = folder / APP_DIR
        cores_dir = folder / CORES_DIR
        before_app_stat = kit._folder(app_dir) if before_root_inv.get(APP_DIR, ('',))[0] == 'dir' else None
        before_app_inv = _dir_inventory(app_dir) if before_app_stat is not None else None
        before_cores_stat = kit._folder(cores_dir) if before_root_inv.get(CORES_DIR, ('',))[0] == 'dir' else None
        before_cores_inv = _dir_inventory(cores_dir) if before_cores_stat is not None else None

        # 1. Verify app/
        app_status = 'app_missing'
        app_info = None
        if APP_DIR not in before_root_inv:
            error = error or 'app_missing'
        elif before_root_inv[APP_DIR][0] != 'dir':
            app_status = 'unsafe_path'
            error = error or 'unsafe_path'
        elif not before_app_inv:
            error = error or 'app_missing'
        elif len(before_app_inv) != 1 or any(entry[0] != 'file' for entry in before_app_inv.values()):
            app_status = 'unsafe_path' if (
                len(before_app_inv) == 1 and next(iter(before_app_inv.values()))[0] != 'file'
            ) else 'unexpected_file'
            error = error or 'unexpected_file'
        else:
            found_name = next(iter(before_app_inv))
            try:
                if app_name is not None and found_name != app_name:
                    raise VpnError('app_name_mismatch')
                with kit._errors('changed_file'):
                    verified_name, verified_size, verified_kind, _ = _verify_app_file(
                        app_dir / found_name, trusted_sha)
                app_info = {
                    'filename': verified_name,
                    'kind': verified_kind,
                    'size': verified_size,
                    'sha256': trusted_sha,
                }
                app_status = 'matches_trusted_sha256'
            except VpnError as exc:
                if not details or exc.code == 'changed_file':
                    raise
                app_status = exc.code
                error = error or exc.code

        if error and not details:
            raise VpnError(error)

        # 2. Verify cores/ (streaming)
        core_components = {}
        core_listing_status = 'listing_missing'
        listed_platforms = None
        found_pins = []
        cores_error = None
        if CORES_DIR not in before_root_inv:
            cores_error = 'cores_missing'
        elif before_root_inv[CORES_DIR][0] != 'dir':
            cores_error = 'unsafe_path'
        else:
            allowed_cores = {pin.archive for pin in pins.values()} | {kit.LISTING}
            core_files, core_unexpected = kit._inventory(cores_dir, allowed_cores)
            found_pins = [pin for pin in pins.values() if pin.archive in core_files]
            if core_unexpected:
                cores_error = 'unexpected_file'
            elif not found_pins:
                cores_error = 'empty_kit'
            elif kit.LISTING not in core_files:
                cores_error = 'listing_missing'
            if cores_error and not details:
                raise VpnError(cores_error)

            for pin in found_pins:
                try:
                    with kit._errors('changed_file'):
                        _verify_core_archive_in_kit(cores_dir / pin.archive, pin)
                    core_components[pin.target] = 'matches_pin'
                except VpnError as exc:
                    if not details or exc.code == 'changed_file':
                        raise
                    core_components[pin.target] = exc.code
                    cores_error = cores_error or exc.code

            if kit.LISTING in core_files:
                try:
                    with kit._errors('changed_file'):
                        listed_platforms = kit._listed_platforms(cores_dir, pins)
                    core_listing_status = 'canonical'
                    if listed_platforms != [pin.target for pin in found_pins]:
                        cores_error = cores_error or 'listing_mismatch'
                    for target in listed_platforms:
                        core_components.setdefault(target, 'missing')
                except VpnError as exc:
                    if not details or exc.code == 'changed_file':
                        raise
                    core_listing_status = exc.code
                    cores_error = cores_error or exc.code

        if cores_error:
            error = error or cores_error
        if error and not details:
            raise VpnError(error)

        # 3. Verify manifest and bilingual guides
        manifest_raw = html_raw = text_raw = None
        manifest_status = 'manifest_missing'
        html_status = 'guide_missing'
        text_status = 'guide_missing'
        resolved_version = expected_version

        for filename, limit, missing_code, mismatch_code in (
            (MANIFEST, _MANIFEST_LIMIT, 'manifest_missing', 'manifest_mismatch'),
            (GUIDE_HTML, _GUIDE_LIMIT, 'guide_missing', 'guide_mismatch'),
            (GUIDE_TEXT, _GUIDE_LIMIT, 'guide_missing', 'guide_mismatch'),
        ):
            entry = before_root_inv.get(filename)
            if entry is None:
                status = missing_code
                error = error or missing_code
            elif entry[0] != 'file':
                status = 'unsafe_path'
                error = error or 'unsafe_path'
            else:
                try:
                    with kit._errors('changed_file'):
                        raw = _read_bounded(folder / filename, limit, mismatch_code)
                    status = 'present'
                except VpnError as exc:
                    if not details or exc.code == 'changed_file':
                        raise
                    raw = None
                    status = exc.code
                    error = error or exc.code
                if filename == MANIFEST:
                    manifest_raw = raw
                elif filename == GUIDE_HTML:
                    html_raw = raw
                else:
                    text_raw = raw
            if filename == MANIFEST:
                manifest_status = status
            elif filename == GUIDE_HTML:
                html_status = status
            else:
                text_status = status

        if manifest_raw is not None:
            try:
                parsed = json.loads(manifest_raw.decode('utf-8'), object_pairs_hook=dist._unique)
                if (not isinstance(parsed, dict) or parsed.get('format') != FORMAT
                        or parsed.get('product') != 'proxy-workbench'
                        or not isinstance(parsed.get('app'), dict)):
                    raise ValueError
                manifest_version = _validate_version(parsed['app'].get('version'))
                if expected_version is not None and manifest_version != expected_version:
                    manifest_status = 'version_mismatch'
                    error = error or 'version_mismatch'
                elif resolved_version is None:
                    resolved_version = manifest_version
            except (UnicodeDecodeError, ValueError, TypeError, RecursionError, VpnError):
                manifest_status = 'manifest_mismatch'
                error = error or 'manifest_mismatch'

        cores_ok = cores_error is None and bool(found_pins)
        if app_info is not None and cores_ok and resolved_version is not None:
            canonical_info = dict(app_info, version=resolved_version)
            expected_listing = kit._listing(found_pins)
            expected_html = _guide_html(canonical_info, found_pins)
            expected_text = _guide_text(canonical_info, found_pins)
            expected_manifest = _manifest_bytes(
                canonical_info, found_pins, expected_listing, expected_html, expected_text)
            if manifest_raw is not None and manifest_status == 'present':
                if manifest_raw == expected_manifest:
                    manifest_status = 'canonical'
                else:
                    manifest_status = 'manifest_mismatch'
                    error = error or 'manifest_mismatch'
            if html_raw is not None and html_status == 'present':
                if html_raw == expected_html:
                    html_status = 'canonical'
                else:
                    html_status = 'guide_mismatch'
                    error = error or 'guide_mismatch'
            if text_raw is not None and text_status == 'present':
                if text_raw == expected_text:
                    text_status = 'canonical'
                else:
                    text_status = 'guide_mismatch'
                    error = error or 'guide_mismatch'
        else:
            if manifest_status == 'present':
                manifest_status = 'not_checked'
            if html_status == 'present':
                html_status = 'not_checked'
            if text_status == 'present':
                text_status = 'not_checked'

        # 4. Post-verification TOCTOU check (always refuses changed_file even with details=True)
        if (_file_stamp(before_root) != _file_stamp(kit._folder(dist._local(folder)))
                or _dir_inventory(folder) != before_root_inv):
            raise VpnError('changed_file')
        if before_app_stat is not None and (
                not os.path.samestat(before_app_stat, kit._folder(app_dir))
                or _dir_inventory(app_dir) != before_app_inv):
            raise VpnError('changed_file')
        if before_cores_stat is not None and (
                not os.path.samestat(before_cores_stat, kit._folder(cores_dir))
                or _dir_inventory(cores_dir) != before_cores_inv):
            raise VpnError('changed_file')

        if error and not details:
            raise VpnError(error)

        if error:
            result = dict(ok=False, code=error, format=FORMAT)
        else:
            result = {
                'ok': True,
                'code': 'ok',
                'format': FORMAT,
                'app': {
                    'filename': app_info['filename'],
                    'kind': app_info['kind'],
                    'size': app_info['size'],
                    'sha256': app_info['sha256'],
                    'version': resolved_version,
                    'trust_source': 'owner_cli_sha256',
                },
                'cores': {
                    'version': found_pins[0].version,
                    'platforms': [pin.target for pin in found_pins],
                },
                'guides': {
                    'html': GUIDE_HTML,
                    'text': GUIDE_TEXT,
                    'languages': ['ru', 'en'],
                },
                'manifest': MANIFEST,
                'warnings': {
                    'code_signature_verified': False,
                    'notarization_verified': False,
                },
            }
        if details:
            result['components'] = {
                'app': app_status,
                'cores': core_components,
                'core_listing': core_listing_status,
                'listed_platforms': listed_platforms,
                'manifest': manifest_status,
                'guide_html': html_status,
                'guide_text': text_status,
            }
        return result

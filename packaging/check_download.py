"""Compare one local download with a named SHA-256 entry without running it."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import stat
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from proxy_workbench.desktop import sha256_file
from proxy_workbench.i18n import tr, utf8_output


MAX_LIST_BYTES = 1024 * 1024
MESSAGES = {
    'match': tr('Имя и SHA-256 совпали. Это не подтверждает издателя или безопасность файла.',
                'Name and SHA-256 match. Publisher and file safety are still unverified.'),
    'mismatch': tr('SHA-256 не совпадает. Не запускайте файл. Проверьте источник и версию.',
                   'SHA-256 mismatch. Do not run this file. Check its source and version.'),
    'download_unavailable': tr('Нужен обычный непустой локальный файл. Если защита заблокировала его, остановитесь.',
                               'Select a nonempty local file. If security software blocked it, stop here.'),
    'checksums_unavailable': tr('Не удалось прочитать файл сумм. Укажите файл .sha256 или список для вашей сборки.',
                                'Cannot read the checksum file. Supply the .sha256 file or list for your build.'),
    'invalid_list': tr('Неверный формат списка. Возьмите исходный файл сумм нужного выпуска.',
                       'Invalid checksum list. Use the original checksum file for this release.'),
    'duplicate': tr('Повторяющееся имя в списке. Получите однозначный список сумм у издателя.',
                    'Duplicate filename. Obtain an unambiguous checksum list from the publisher.'),
    'name_missing': tr('Точного имени нет в списке. Проверьте имя, версию и архитектуру.',
                       'No exact filename match. Check the name, version and architecture.'),
    'changed': tr('Во время проверки один из файлов изменился. Не запускайте загрузку.',
                  'A file changed during verification. Do not run the download.'),
}


def _stamp(path):
    if str(path).startswith(('//', '\\\\')):
        raise ValueError  # An explicit network share is not an offline input.
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or not info.st_size:
        raise ValueError
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _entry(raw, filename):
    # Parse the release workflow's sha256sum, shasum and PowerShell formats.
    # A name in an untrusted list is data only. Never open it as a path.
    if len(raw) > MAX_LIST_BYTES:
        return 'invalid_list', None
    try:
        text = raw.decode('utf-8-sig').replace('\r\n', '\n')
    except UnicodeError:
        return 'invalid_list', None
    seen = set()
    digest = None
    for line in text.removesuffix('\n').split('\n'):
        match = re.fullmatch(r'([a-fA-F0-9]{64}) [ *](.+)', line)
        if not match:
            return 'invalid_list', None
        name = match[2]
        if (not name.isprintable() or name.strip() != name or name in ('.', '..')
                or any(c in name for c in ('/', '\\', ':'))):
            return 'invalid_list', None
        if name.casefold() in seen:
            return 'duplicate', None
        seen.add(name.casefold())
        if name == filename:
            digest = match[1].lower()
    return ('name_missing' if digest is None else None), digest


def _result(code, *, expected=None, actual=None):
    return dict(ok=code == 'match', code=code, message=MESSAGES[code], expected_sha256=expected,
                actual_sha256=actual, publisher_verified=False, malware_scan_performed=False)


def check_download(download, checksums=None):
    path = Path(download)
    listing = Path(checksums) if checksums is not None else Path(str(path) + '.sha256')
    try:
        original = _stamp(path)
    except (OSError, ValueError):
        return _result('download_unavailable')
    try:
        reference = _stamp(listing)
        with listing.open('rb') as stream:
            raw = stream.read(MAX_LIST_BYTES + 1)
    except (OSError, ValueError):
        return _result('checksums_unavailable')
    error, expected = _entry(raw, path.name)
    if error:
        return _result(error)
    try:
        actual = sha256_file(path)
        if _stamp(path) != original or _stamp(listing) != reference:
            return _result('changed')
    except (OSError, ValueError):
        return _result('changed')
    return _result('match' if actual == expected else 'mismatch', expected=expected, actual=actual)


def main(argv=None):
    utf8_output()
    parser = argparse.ArgumentParser(description=tr(
        'Сверка имени файла и SHA-256 без запуска и отправки файла.',
        'Check the filename and SHA-256 offline without running or uploading the file.'))
    parser.add_argument('download', type=Path, help=tr('скачанный файл', 'downloaded file'))
    parser.add_argument('checksums', nargs='?', type=Path, help=tr(
        'файл сумм (по умолчанию рядом с загрузкой, с суффиксом .sha256)',
        'checksum file (default: adjacent file with .sha256 appended)'))
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    result = check_download(args.download, args.checksums)
    if args.json:
        print(json.dumps(result, ensure_ascii=False))
    else:
        print(result['message'])
        if result['actual_sha256']:
            print('SHA-256', result['actual_sha256'])
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())

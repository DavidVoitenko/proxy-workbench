"""One offline check between an approved handoff and the first successful GUI start."""
from __future__ import annotations

from contextlib import ExitStack
import hashlib
import json
import os
import re
import sys

from proxy_workbench.base import local_files as corporate_bundle
from proxy_workbench.base.storage import db
from .. import host as desktop
from . import desktop as updates, desktop_receipt as receipt
from proxy_workbench.base import file_vault
from proxy_workbench.delivery import update_preflight as check, update_preflight_recovery as recovery
from proxy_workbench.vpn import distribution as vpn_distribution
from proxy_workbench.workspace import records, transfer
from proxy_workbench.base.i18n import tr

_ERRORS = (OSError, ValueError, RecursionError, NotImplementedError, desktop.UpdateError,
           check.Refusal, transfer.WorkspaceTransferError)


def _identity(path):
    info = path.lstat()
    return [info.st_dev, info.st_ino]


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _workspace(data, digest):
    """Match the approved physical files without opening SQLite, including on an old build."""
    if os.path.lexists(data / (desktop.UPDATE_STATE_NAME + '.pending')):
        raise check.Refusal('pending_update')
    transfer._check_wal_and_sidecars(data)
    stamps = {}
    files = {}
    for name, limit in recovery._LIMITS.items():
        path = data / name
        try:
            before = path.lstat()
        except FileNotFoundError:
            if name == db.DB_FILENAME:
                raise check.Refusal('database_required') from None
            stamps[path] = None
            continue
        vpn_distribution._safe(before, private=False)
        if os.name == 'posix' and before.st_uid != os.geteuid():
            raise check.Refusal('unsafe_permissions')
        if before.st_size > limit:
            raise check.Refusal('too_large')
        stamps[path] = transfer._stat_stamp(before)
        if name == db.DB_FILENAME:
            with check._checked_open(path, check._file_stamp(before)) as stream:
                files[name] = check._digest(stream, before.st_size)
        else:
            files[name] = hashlib.sha256(transfer._read_regular_file(path, limit)[0]).hexdigest()
    transfer._check_wal_and_sidecars(data)
    for path, before in stamps.items():
        try:
            after = transfer._stat_stamp(path.lstat())
        except FileNotFoundError:
            after = None
        if after != before:
            raise check.Refusal('changed_during_check')
    return _hash([digest, files])


def _check_stopped(data, digest, expected, gui):
    with ExitStack() as stack:
        for name in transfer._LOCK_FILES:
            # Desktop already owns its own instance lock, before gui.main.
            if not gui or name != desktop.INSTANCE_LOCK_NAME:
                transfer._try_lock_existing(data / name, stack)
        if _workspace(data, digest) != expected:
            raise check.Refusal('workspace_changed')


def _binding(folder, fields):
    # The checksum detects damage and accidental copies. Only the publisher
    # signature and the user's independent recovery pin are trust anchors.
    return _hash([_identity(folder), _identity(folder.parent), _identity(folder.parent.parent), fields])


def remember(data, directory, point, suffix, digest, recheck):
    """Publish only after final approval, the verified backup and the original receipt."""
    folder = data / receipt.DIRECTORY
    marker = folder / receipt.PENDING
    current = receipt.current(folder)
    if current is None:
        raise check.Refusal('invalid_receipt')
    fields = dict(suffix=suffix, point=_identity(point), receipt=current[1],
                  workspace=_workspace(data, digest))
    raw = json.dumps(dict(fields, checksum=_binding(folder, fields)), separators=(',', ':')).encode()
    recheck()
    corporate_bundle.publish_private_file(marker, raw, expected_parent=directory)
    file_vault._sync_directory(folder)
    saved, info = transfer._read_regular_file(transfer._local_path(marker), 1024)
    vpn_distribution._safe(info)
    if saved != raw:
        raise check.Refusal('changed_during_check')
    recheck()
    return marker, check._file_stamp(info)


def _record(data, key):
    folder = transfer._local_path(data / receipt.DIRECTORY)
    vpn_distribution._safe(folder.lstat(), directory=True)
    path = transfer._local_path(folder / receipt.PENDING)
    vpn_distribution._safe(path.lstat())
    raw, info = transfer._read_regular_file(path, 1024)
    vpn_distribution._safe(info)
    fields = records.strict_json_loads(raw, limit=1024, error_code='invalid_receipt')
    if not isinstance(fields, dict) or set(fields) != {'suffix', 'point', 'receipt', 'workspace', 'checksum'}:
        raise check.Refusal('invalid_receipt')
    checksum = fields.pop('checksum')
    if (not isinstance(fields['suffix'], str) or not re.fullmatch('[a-f0-9]{16}', fields['suffix'])
            or not isinstance(fields['point'], list) or len(fields['point']) != 2
            or any(type(value) is not int for value in fields['point'])
            or checksum != _binding(folder, fields)):
        raise check.Refusal('invalid_receipt')
    record = transfer._local_path(folder / receipt.FILE)
    vpn_distribution._safe(record.lstat())
    payload, saved = transfer._read_regular_file(record, records.MAX_MANIFEST_BYTES)
    vpn_distribution._safe(saved)
    if hashlib.sha256(payload).hexdigest() != fields['receipt']:
        raise check.Refusal('invalid_receipt')
    signed = receipt._parse(payload)
    target, mac, _ = receipt._validate_header(signed, key)
    return fields, signed, target, mac, check._file_stamp(info)


def _point(data, fields, signed):
    # No enumeration of siblings. Don't hash even a private namesake in a
    # different workspace, a replacement file or a link.
    name = f"pre-update-{signed['previous']}-{fields['suffix']}.pwr"
    path = transfer._local_path(data.parent / name)
    try:
        info = path.lstat()
    except FileNotFoundError:
        raise check.Refusal('recovery_missing') from None
    vpn_distribution._safe(info)
    if [info.st_dev, info.st_ino] != fields['point'] or not 0 < info.st_size <= recovery._MAX_POINT:
        raise check.Refusal('recovery_changed')
    with check._checked_open(path, check._file_stamp(info)) as stream:
        if check._digest(stream, info.st_size) != signed['recovery_sha256']:
            raise check.Refusal('recovery_changed')
    return path, check._file_stamp(info)


def _error(exc):
    if isinstance(exc, check.Refusal):
        return str(exc)
    if isinstance(exc, transfer.WorkspaceTransferError):
        return exc.code
    return 'invalid_receipt'


def review(data, *, publisher_key=None, gui=False):
    """Offline evidence only. A matching CLI version says nothing about an installed GUI."""
    result = dict(ok=False, applied=False, backup_created=False, publisher_verified=False,
                  current_version=receipt.PRODUCT_VERSION, next_action='keep_apps_closed_and_review')
    try:
        data = transfer._local_path(data)
        if not receipt.pending(data):
            raise check.Refusal('no_pending_handoff')
        if os.name == 'posix' and data.lstat().st_uid != os.geteuid():
            raise check.Refusal('unsafe_permissions')
        if gui:
            key_path = data / updates.PUBLIC_KEY
            if os.path.lexists(key_path):
                vpn_distribution._safe(key_path.lstat(), private=False)
            _, publisher_key = updates._read_key(key_path)
        key = check._publisher_key(publisher_key)
        fields, signed, target, mac, stamp = _record(data, key)
        digest = signed['recovery_sha256']
        point, point_stamp = _point(data, fields, signed)
        try:
            if receipt.PRODUCT_VERSION not in (signed['previous'], target.version):
                raise check.Refusal('version_mismatch')
            if target.extra['target_data_schema'] != db.SCHEMA_VERSION:
                raise check.Refusal('incompatible_rehearsal_schema')
            _check_stopped(data, digest, fields['workspace'], gui)
        except _ERRORS as exc:
            result.update(code=_error(exc))
        # A damaged or missing workspace still needs a safe path to its point.
        # Withhold the hint if its own evidence changed during that check.
        if _record(data, key) != (fields, signed, target, mac, stamp):
            raise check.Refusal('changed_during_check')
        check._require_unchanged(point, point_stamp)
        result.update(publisher_verified=True, previous=signed['previous'], expected=target.version,
                      recovery_sha256=digest, recovery_file=point.name,
                      next_action='preserve_data_and_restore_separately')
        if 'code' not in result:
            previous = receipt.PRODUCT_VERSION == signed['previous']
            result.update(ok=True, code='previous_version' if previous else 'target_version',
                          next_action='verify_installed_version_and_publisher')
            if gui:
                return result, (fields, mac, stamp)
    except _ERRORS as exc:
        result.update(code=_error(exc))
    return (result, None) if gui else result


def _message(result, confirm):
    previous = result['code'] == 'previous_version'
    lines = [tr('После обновления запущена прежняя версия.', 'The previous version started after an update.')
             if previous else tr('Обновление не подтверждено. Папка данных не открыта.',
                                 'Update unconfirmed. The data folder was not opened.')]
    if result.get('previous'):
        lines.append(f"{result['previous']} → {result['expected']}")
    if result.get('recovery_file'):
        lines.extend([tr('Копия рядом с папкой данных. Сверьте SHA-256 со своей записью.',
                         'Backup beside the data folder. Check the SHA-256 against your own record.'),
                      result['recovery_file'], 'SHA-256 ' + result['recovery_sha256']])
    program = 'proxy-workbench-cli.exe' if os.name == 'nt' else 'proxy-workbench'
    lines.extend([tr('Дождитесь завершения установки. Сохраните обе версии и копию. Для восстановления '
                     'в новую папку используйте прежнюю версию CLI.',
                     'Wait for setup to finish. Keep both versions and the backup. To restore into a new '
                     'folder, use the previous CLI.'),
                  f'{program} update-preflight --restore-recovery FILE --restore-to NEW_DIR '
                  '--publisher-key KEY --confirm-sha256 SHA256', result['code']])
    if confirm:
        lines.append(tr('Открыть прежнюю версию с неизменёнными данными?',
                        'Open the previous version with the unchanged data?'))
    elif previous:
        lines.append(tr('Откройте Desktop вручную для подтверждения.', 'Open Desktop interactively to confirm.'))
    return '\n'.join(lines)


def _notice(result, interactive, *, confirm=False, mac=False):
    from . import desktop_install as install
    from proxy_workbench.base import startup_help

    message = _message(result, confirm)
    if interactive and confirm:
        if mac:
            return install.mac.dialog(message, confirm=True, action=tr('Открыть прежнюю версию', 'Open previous'))
        return install._dialog(message, confirm=True)
    if sys.stderr is not None:
        print(message, file=sys.stderr, flush=True)
    if interactive and not startup_help.has_console(sys.stderr):
        startup_help.show_native(startup_help.title(), message)
    return False


def _started(data, fields, stamp):
    """Retire only our own marker after the GUI has acquired the folder and initialized."""
    try:
        folder = transfer._local_path(data / receipt.DIRECTORY)
        marker = folder / receipt.PENDING
        completed = folder / ('started-' + fields['receipt'])
        with corporate_bundle._directory(folder) as fd:
            if fd is not None and not os.path.samestat(folder.lstat(), os.fstat(fd)):
                raise check.Refusal('changed_during_check')
            check._require_unchanged(marker, stamp)
            corporate_bundle._publish(fd, marker if fd is None else marker.name,
                                      completed if fd is None else completed.name)
            if fd is not None:
                os.fsync(fd)
    except _ERRORS:
        if sys.stderr is not None:
            print('update_status_unconfirmed', file=sys.stderr, flush=True)


def allow(data, interactive):
    """Check local evidence before any native probe. Never grant installation or restore consent."""
    result, saved = review(data, gui=True)
    if saved is None:
        return _notice(result, interactive)
    fields, mac, stamp = saved
    try:
        if result['code'] == 'previous_version' and not interactive:
            return _notice(result, False)
        status, _ = receipt.inspect(data, before_open=True)
        expected = 'previous' if result['code'] == 'previous_version' else 'installed'
        if not status or status['code'] != expected:
            raise check.Refusal(status['code'] if status else 'invalid_receipt')
        if expected == 'previous' and not _notice(result, interactive, confirm=True, mac=mac):
            return False
        # The platform probe and native prompt can take time. Re-read all
        # bytes before the database opener gets a chance to change anything.
        if review(data, gui=True) != (result, saved):
            raise check.Refusal('changed_during_check')
    except _ERRORS as exc:
        code = _error(exc)
        refusal = dict(result, code=code) if code in ('publisher_mismatch', 'unverified') else dict(code=code)
        return _notice(refusal, interactive)
    return lambda: _started(data, fields, stamp)

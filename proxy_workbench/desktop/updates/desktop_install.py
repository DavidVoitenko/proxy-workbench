"""One-shot Windows setup or macOS disk image handoff on the Desktop main thread after shutdown."""
from __future__ import annotations

from contextlib import ExitStack, contextmanager
import hashlib
import os
import secrets
import sqlite3
import threading
import time

from proxy_workbench.base.storage import db
from . import desktop as updates, desktop_macos as mac, desktop_windows as win
from proxy_workbench.vpn import distribution as vpn_distribution
from . import desktop_database as database, desktop_receipt as receipt
from . import desktop_startup as startup
from proxy_workbench.desktop import macos_events
from proxy_workbench.delivery import update_preflight as check, update_preflight_recovery as recovery
from proxy_workbench.delivery import update_preflight_rehearsal as rehearsal
from proxy_workbench.network import session_end_windows
from proxy_workbench.workspace import transfer
from proxy_workbench.base.branding import PRODUCT_NAME, PRODUCT_VERSION
from proxy_workbench.base.i18n import tr


@contextmanager
def _pin(path):
    """Keep local parent names fixed and deny file writers and deletion through ShellExecuteEx."""
    import ctypes as c
    from ctypes import wintypes as w

    kernel = c.WinDLL('kernel32', use_last_error=True)
    kernel.GetDriveTypeW.argtypes = [w.LPCWSTR]
    kernel.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE]
    kernel.CreateFileW.restype = w.HANDLE
    kernel.CloseHandle.argtypes = [w.HANDLE]
    if (len(path.drive) != 2 or not path.is_absolute() or kernel.GetDriveTypeW(path.anchor) != 3
            or any(':' in part or part.endswith((' ', '.')) for part in path.parts[1:])):
        raise check.Refusal('local_file_required')
    with ExitStack() as stack:
        for entry in (*reversed(path.parents[:-1]), path):
            directory = entry != path
            # OPEN_EXISTING, OPEN_REPARSE_POINT, BACKUP_SEMANTICS for directory handles.
            # Parents allow child writes, but none of these handles share DELETE.
            handle = kernel.CreateFileW(str(entry), 0x80 if directory else 0x80000000,
                                        3 if directory else 1, None, 3,
                                        0x02200000 if directory else 0x00200000, None)
            if handle == w.HANDLE(-1).value:
                raise c.WinError(c.get_last_error())
            stack.callback(kernel.CloseHandle, handle)
            info = entry.lstat()
            if (transfer._is_reparse_point(info) or directory != transfer._real_directory(info)
                    or (not directory and info.st_nlink != 1)):
                raise check.Refusal('local_file_required')
        yield


def _dialog(text, *, confirm=False, info=False):
    import ctypes as c
    from ctypes import wintypes as w

    box = c.WinDLL('user32').MessageBoxW
    box.argtypes = [w.HWND, w.LPCWSTR, w.LPCWSTR, w.UINT]
    # OK/Cancel, default Cancel. Failure to display also refuses.
    return box(None, text, PRODUCT_NAME, 0x131 if confirm else (0x40 if info else 0x10)) == 1


def _launch(package, *, watch=None):
    """Use the normal shell verb. A watched setup must suppress its own Start checkbox."""
    import ctypes as c
    from ctypes import wintypes as w

    class ShellExecuteInfo(c.Structure):
        _fields_ = [('cbSize', w.DWORD), ('fMask', w.ULONG), ('hwnd', w.HWND),
                    ('lpVerb', w.LPCWSTR), ('lpFile', w.LPCWSTR), ('lpParameters', w.LPCWSTR),
                    ('lpDirectory', w.LPCWSTR), ('nShow', c.c_int), ('hInstApp', w.HINSTANCE),
                    ('lpIDList', w.LPVOID), ('lpClass', w.LPCWSTR), ('hkeyClass', w.HKEY),
                    ('dwHotKey', w.DWORD), ('hIcon', w.HANDLE), ('hProcess', w.HANDLE)]

    execute = c.WinDLL('shell32', use_last_error=True).ShellExecuteExW
    execute.argtypes = [c.POINTER(ShellExecuteInfo)]
    # SEE_MASK_NOASYNC | SEE_MASK_NOCLOSEPROCESS. Keep pins through shell processing.
    request = ShellExecuteInfo(cbSize=c.sizeof(ShellExecuteInfo), fMask=0x140, lpVerb='open',
                               lpFile=str(package), lpDirectory=str(win.vpn_local_routes._windows_directory()),
                               lpParameters='/PWBUPDATE=1' if watch else None, nShow=1)
    ole = c.WinDLL('ole32')
    if ole.CoInitializeEx(None, 2) not in (0, 1):  # COINIT_APARTMENTTHREADED
        raise check.Refusal('windows_shell_unavailable')
    try:
        if not execute(c.byref(request)):
            error = c.get_last_error()
            if error == 1223:  # ERROR_CANCELLED
                return False
            raise c.WinError(error)
        if not request.hProcess:
            raise check.Refusal('windows_launch_unconfirmed')
        try:
            if watch:
                watch(request.hProcess)
        finally:
            c.WinDLL('kernel32').CloseHandle(w.HANDLE(request.hProcess))
        return True
    finally:
        ole.CoUninitialize()


def _working():
    """Threads that can still change something.

    Two others live as long as the process: they only listen to Windows and macOS. After the exit of the host a word from
    there adds a line to the log at most, see `DesktopHost.session_over` and `DesktopHost.reopened`.
    """
    ears = session_end_windows.THREAD, macos_events.THREAD
    return [thread for thread in threading.enumerate()
            if thread is not threading.current_thread() and thread.name not in ears]


def _ready(stopped):
    stopped()
    if _working():
        raise check.Refusal('instance_running')


def _handoff(data, catalog, state, pins, password, stopped):
    """The browser supplies neither paths nor commands. Repeat checks after shutdown and consent."""
    data = transfer._local_path(data)
    key_path = data / updates.PUBLIC_KEY
    remote = state.get('remote', False)
    pointer = updates._catalog_path(data, remote)
    package = data / updates.DIRECTORY / state['artifact']
    image = state.get('macos_verified') is True
    pin = mac.pin if image else _pin
    platform_pin, key_stamp, pointer_stamp, package_stamp = pins
    stamps = {pointer: pointer_stamp, package: package_stamp}
    if key_stamp is not None:
        stamps[key_path] = key_stamp
    if image:
        if (remote and platform_pin is not None) or (not remote and not platform_pin):
            raise check.Refusal('catalog_mismatch')
        folder = package.parent.lstat()
    else:
        app, app_stamp, app_digest = platform_pin
        stamps[app] = app_stamp
    _ready(stopped)
    with ExitStack() as stack:
        for path, stamp in stamps.items():
            stack.enter_context(pin(transfer._local_path(path)))
            check._require_unchanged(path, stamp)
        current, key = updates._read_key(key_path)
        if current != key_stamp:
            raise check.Refusal('changed_during_check')
        if image and not remote:
            # The live GitHub check pinned the exact bytes of the staged mirror catalog.
            from proxy_workbench.delivery import update_preflight_mirrors as mirrors

            if mirrors.staged_digest(data, state['version']) != platform_pin:
                raise check.Refusal('changed_during_check')
            _, signed = check._read_pointer(pointer, expected_sha256=platform_pin)
        else:
            _, signed = updates._read_catalog(pointer, remote)
        name, candidate = check._select_catalog(signed, key, require_newer=True)
        if (signed != catalog or name != package.name or candidate.sha256 != state['sha256']
                or candidate.version != state['version'] or candidate.key_id != state['key_id']
                or candidate.size != state['size']):
            raise check.Refusal('changed_during_check')
        check._verify_package(package, candidate)
        if not image:
            check._artifact_digest(app, app_stamp, app_digest)
        receipt_dir = receipt.prepare(data)
        records = data / receipt.DIRECTORY
        if receipt.pending(data):
            raise check.Refusal('pending_update')
        previous = receipt.current(records, key=key)
        parent = data.parent.lstat()
        _, unchanged = stack.enter_context(transfer._stopped_source_guard(data))
        missing = {}

        def recheck():
            _ready(stopped)
            unchanged()
            directory = transfer._local_path(records).lstat()
            vpn_distribution._safe(directory, directory=True)
            if (not os.path.samestat(parent, transfer._local_path(data).parent.lstat())
                    or not os.path.samestat(receipt_dir, directory)):
                raise check.Refusal('changed_during_check')
            for lost, (hint, saved_retry) in missing.items():
                if not recovery._missing_point(lost) or receipt.retry_point(hint) != saved_retry:
                    raise check.Refusal('recovery_changed')
            if image and transfer._stat_stamp(package.parent.lstat()) != transfer._stat_stamp(folder):
                raise check.Refusal('changed_during_check')
            if key_stamp is None:
                updates._require_key(key_path, None)
            for path, stamp in stamps.items():
                check._require_unchanged(path, stamp)

        def verify():
            recheck()
            if image:
                if mac.verify_image(package, candidate, recheck) != state['developer_team']:
                    raise check.Refusal('macos_signature_failed')
            else:
                certificate, current, gui = win.verify_setup(package, candidate, recheck, with_gui=True)
                if certificate != state['certificate_sha256'] or current != platform_pin:
                    raise check.Refusal('windows_signature_failed')
            check._artifact_digest(package, package_stamp, candidate.sha256)
            return None if image else gui

        restart_gui = verify()
        if restart_gui:
            from . import desktop_restart as restart
            restart.ordinary_user()
        for name in recovery._LIMITS:
            path = data / name
            if os.path.lexists(path):
                stack.enter_context(pin(path))
        schema = check._database(data)
        if schema is None:
            raise check.Refusal('database_required')
        check._check_schema(candidate, schema)
        files = recovery._read_settings(data)
        files[db.DB_FILENAME] = recovery._snapshot(data / db.DB_FILENAME, schema)
        recheck()
        previous_gui = None if image else app_digest
        entry = signed['entries'][package.name]
        publisher = state['developer_team' if image else 'certificate_sha256']
        marker = receipt.retry_marker(records, receipt_dir, parent, previous, entry, publisher, previous_gui, files)
        marker, retry, missing = recovery._retry_backup(marker, data.parent)
        if retry is None:
            suffix = secrets.token_hex(8)
            raw = recovery._seal(files, entry, password, previous_gui=previous_gui)
            digest = hashlib.sha256(raw).hexdigest()
        else:
            suffix, digest = retry
        point = transfer._local_path(data.parent / f'pre-update-{PRODUCT_VERSION}-{suffix}.pwr')
        if retry is None:
            if point in missing:
                raise check.Refusal('recovery_changed')
            transfer._publish_file(point, raw, parent, recheck)
            del raw
        stack.enter_context(pin(point))
        stamps[point] = check._stamp(point)
        saved, info = transfer._read_regular_file(point, recovery._MAX_POINT)
        vpn_distribution._safe(info)
        if check._file_stamp(info) != stamps[point] or hashlib.sha256(saved).hexdigest() != digest:
            raise check.Refusal('recovery_changed')
        restored, restored_schema, target = recovery._open(saved, password, key, rehearse=True,
                                                            expected_pointer=entry, running_gui=previous_gui)
        if (restored != files or restored_schema != schema or target != candidate.version
                or rehearsal.rehearse_open(restored, schema).get('ready') is not True):
            raise check.Refusal('rehearsal_open_failed')
        backup_db = restored[db.DB_FILENAME]
        del saved, files, restored
        recheck()
        if image:
            from . import desktop_bundle as bundle

            installed = bundle.installed(data)
            prompt = tr('Открыть DMG? Отмена сохранит копию.',
                        'Open the DMG? Cancel keeps the recovery point.')
            if installed:
                prompt += tr(' После проверки приложения macOS отдельно запросит подтверждение замены.',
                             ' After app verification a separate prompt will ask you to approve replacement.')
            else:
                prompt += tr(' Доступно только открытие образа. Проверьте приложение вручную.',
                             ' Only opening the image is available. Check the app manually.')
            signer = f"Developer ID {state['developer_team']}"
            dialog = mac.dialog
        else:
            fallback = point.with_suffix('') / 'proxy-workbench-gui.exe'
            prompt = tr('Сохранить прежнее приложение и открыть установщик Windows? '
                        'Отмена сохранит только копию данных. Запишите путь и SHA-256 прежней программы.',
                        'Save the previous app and open Windows setup? Cancel keeps only the data backup. '
                        'Record the previous app path and SHA-256.')
            if retry:
                prompt = tr('Повторно проверить сохранённое приложение и открыть установщик Windows? '
                            'Отмена сохранит прежнее приложение и копию данных.',
                            'Recheck the saved app and open Windows setup? '
                            'Cancel keeps the previous app and data backup.')
            if restart_gui:
                prompt += tr(' После успешной установки отдельное окно предложит запустить проверенную версию. '
                             'Для этого сохранённая копия будет следить за завершением установки.',
                             ' After setup, the saved copy will offer to start the verified version. '
                             'It runs in the background to check the setup result.')
            prompt += f'\n{fallback}\nSHA-256 {previous_gui}'
            signer = f"Authenticode SHA-256 {state['certificate_sha256']}"
            dialog = _dialog
        if retry:
            prompt += tr(' Повтор после прерывания. Сверьте путь и SHA-256 сохранённой копии.',
                         ' Retrying an interrupted update. Check the saved recovery point path and SHA-256.')
        elif missing:
            prompt += '\n\n' + tr('Прежняя копия не найдена', 'Previous recovery point missing')
            prompt += f'\n{next(reversed(missing)).name}\n'
            prompt += tr('Создана новая копия. Запишите её путь и SHA-256. Если пропажа неожиданна, нажмите «Отмена».',
                         'A new backup was created. Record its path and SHA-256. Cancel if the loss is unexpected.')
        backup = tr('Проверенная копия', 'Verified recovery point')
        if not dialog(f"{prompt}\n\n{PRODUCT_VERSION} → {candidate.version}\n{package.name}\n"
                      f"SHA-256 {candidate.sha256}\n{signer}\n\n"
                      f"{backup}\n{point}\nSHA-256 {digest}", confirm=True):
            return False
        if verify() != restart_gui:
            raise check.Refusal('changed_during_check')
        with check._checked_open(point, stamps[point]) as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest() != digest:
                raise check.Refusal('recovery_changed')
        recheck()

        def record():
            nonlocal backup_db

            def before_file():
                receipt.remember_point(marker, receipt_dir, suffix, digest, recheck)

            baseline = database.snapshot(backup_db, digest, folder=records, directory=receipt_dir,
                                         before_file=before_file)
            del backup_db
            evidence = database.pin_file(records, baseline, digest, stack, pin, stamps)
            path, stamp = receipt.save(data, receipt_dir, entry, publisher, digest, recheck, previous_gui=previous_gui,
                                       baseline=baseline, previous=previous)
            stack.enter_context(pin(path))
            stamps[path] = stamp
            marker_path, marker_stamp = startup.remember(data, receipt_dir, point, suffix, digest, recheck)
            stack.enter_context(pin(marker_path))
            stamps[marker_path] = marker_stamp
            recheck()
            return evidence

        if image:
            team = state['developer_team']
            result = mac.open_image(package, package_stamp, candidate, team, recheck, record,
                                    installed=installed)
            if installed and result:
                bundle.restart(result, data, candidate, team, recheck, stack.close)
            return True
        verify_copy = win.preserve_gui(platform_pin, fallback, recheck, retry=retry is not None)
        stack.enter_context(pin(fallback))
        stamps[fallback] = check._stamp(fallback)
        verify_copy()
        evidence_sha256 = record()
        verify_copy()
        if restart_gui:
            def watch(process):
                restart.start(process, fallback, key, digest, candidate.sha256, restart_gui,
                              state['certificate_sha256'], previous_gui, evidence_sha256)
            return _launch(package, watch=watch)
        return _launch(package)


def _wait_for_shutdown():
    # A listener's last request or server shutdown can still be returning.
    deadline = time.monotonic() + 5
    for thread in _working():
        thread.join(timeout=max(0, deadline - time.monotonic()))


def finish_mirror(stage, artifact):
    """Report the offline copy. No installation, approval or native verification."""
    try:
        _wait_for_shutdown()
        result = stage()
        ok = result.get('ok') is True and result['code'] == 'update_staged'
        code = result['code']
    except check.Refusal as exc:
        ok, code = False, str(exc)
    except Exception:
        ok, code = False, 'storage_error'
    if ok:
        message = tr('Пакет скопирован. Откройте Desktop снова и проверьте каталог и локальный пакет.',
                     'Package copied. Reopen Desktop, choose Check catalog, then Verify local package.')
    elif code in ('invalid_settings', 'credentials_detected'):
        message = tr('Проверьте настройки, сохранённые представления и список запретов. '
                     'После исправления снова проверьте кеш зеркал. Загружать пакет повторно не нужно.',
                     'Check your settings, saved views and denylist. After fixing them, choose Check mirror cache '
                     'again. You can reuse the downloaded package.')
    else:
        message = tr('Не удалось подготовить пакет. Проверьте кеш и базу данных.',
                     'Could not stage the package. Check the cache and database.')
    try:
        text = f'{message}\n{artifact}\n{code}'
        if artifact.endswith('.dmg'):
            mac.dialog(text)
        else:
            _dialog(text, info=ok)
    except Exception:
        pass  # The native dialog itself may be unavailable.
    return 0 if ok else 1


def finish(data, catalog, state, pins, password, stopped):
    """No persisted installation intent, no automatic retry, no raw exceptions in the dialog."""
    try:
        _wait_for_shutdown()
        _handoff(data, catalog, state, pins, password, stopped)
        return 0
    except check.Refusal as exc:
        code = str(exc)
    except transfer.WorkspaceTransferError as exc:
        code = exc.code
    except (sqlite3.Error, db.DbError):
        code = 'database_not_verified'
    except Exception:
        code = 'macos_open_failed' if state.get('macos_verified') else 'windows_handoff_failed'
    if state.get('macos_verified'):
        try:
            mac.dialog(tr('Не удалось подтвердить обновление. Проверьте версию перед запуском. '
                          'Сохраните прежнее приложение и резервную копию.',
                          'Update unconfirmed. Verify the version before launching. '
                          'Keep the previous app and recovery point.')
                       + '\n' + code)
        except Exception:
            pass  # The native dialog itself may be unavailable.
        return 1
    _dialog(tr('Не удалось подтвердить запуск установки. Проверьте копию и повторите проверку выпуска.',
               'Could not confirm setup launch. Check the recovery point and verify the release again.')
            + '\n' + code)
    return 1

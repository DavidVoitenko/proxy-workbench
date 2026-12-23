"""One-shot Windows update continuation in the pinned copy of the old one-file GUI."""
from __future__ import annotations

from contextlib import ExitStack
import ctypes as c
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

from .. import host as desktop
from . import desktop as updates, desktop_install as install
from . import desktop_database as database, desktop_receipt as receipt, desktop_windows as win
from proxy_workbench.delivery import update_preflight as check
from proxy_workbench.base.i18n import tr

_CHANNEL = 'PWB_UPDATE_PIPE'
_FAILED = 'windows_restart_unconfirmed'


def ordinary_user():
    # Reject services and elevated tokens, including a Desktop run as administrator.
    from proxy_workbench.vpn.wireguard.port_windows import _identity
    try:
        _identity()
    except Exception:
        raise check.Refusal('ordinary_user_required') from None


def _spawn(path, *args, **extra):
    """Start this exact pinned file with fresh PyInstaller extraction, no shell or inherited handles."""
    import _winapi as api

    env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT='1', **extra)
    command = subprocess.list2cmdline([str(path), *args])
    process, thread, _, _ = api.CreateProcess(str(path), command, None, None, False, 0, env,
                                              str(win.vpn_local_routes._windows_directory()),
                                              subprocess.STARTUPINFO())
    api.CloseHandle(thread)
    api.CloseHandle(process)


def start(setup, fallback, key, recovery, package, gui, signer, previous, evidence_sha256):
    """Pass one record through an anonymous pipe. Keep the setup handle open until acknowledged."""
    import _winapi as api

    kernel = c.WinDLL('kernel32.dll', winmode=0x800)
    kernel.CreateEventW.restype = c.c_void_p
    with ExitStack() as stack:
        ready = kernel.CreateEventW(None, False, False, None)
        if not ready:
            raise check.Refusal(_FAILED)
        stack.callback(api.CloseHandle, ready)
        reader, writer = api.CreatePipe(None, 4096)
        stack.callback(api.CloseHandle, reader)
        try:
            raw = json.dumps(dict(setup=setup, ready=ready, key=key, recovery=recovery, package=package,
                                  gui=gui, signer=signer, previous=previous,
                                  evidence_sha256=evidence_sha256)).encode('ascii')
            if len(raw) >= 4096 or api.WriteFile(writer, raw) != (len(raw), 0):
                raise check.Refusal(_FAILED)
        finally:
            api.CloseHandle(writer)
        _spawn(fallback, '--windows-update-watch', **{_CHANNEL: str(reader)})
        if api.WaitForSingleObject(ready, 45000) != 0:
            raise check.Refusal(_FAILED)


def _image(handle):
    path = c.create_unicode_buffer(32768)
    length = c.c_uint32(len(path))
    kernel = c.WinDLL('kernel32.dll', winmode=0x800)
    if not kernel.QueryFullProcessImageNameW(c.c_void_p(handle), 0, path, c.byref(length)):
        raise check.Refusal(_FAILED)
    return Path(path.value)


def _launcher(bootloader):
    # The one-file PyInstaller bootloader is our immediate parent. Its creator
    # is the Desktop process that owns the non-inheritable pipe and ShellExecute handle.
    basic = (c.c_size_t * 6)()
    query = c.WinDLL('ntdll.dll', winmode=0x800).NtQueryInformationProcess
    if query(c.c_void_p(bootloader), 0, c.byref(basic), c.sizeof(basic), None) or not basic[5]:
        raise check.Refusal(_FAILED)
    return basic[5]


def _wait(channel):
    import _winapi as api

    kernel = c.WinDLL('kernel32.dll', winmode=0x800)
    fallback = Path(sys.executable)
    with ExitStack() as stack:
        def keep(handle):
            stack.callback(api.CloseHandle, handle)
            return handle

        boot = keep(api.OpenProcess(0x0400, False, os.getppid()))  # PROCESS_QUERY_INFORMATION
        if _image(boot) != fallback:
            raise check.Refusal(_FAILED)
        parent = keep(api.OpenProcess(0x1040, False, _launcher(boot)))  # query + duplicate
        app = _image(parent)
        if app == fallback or app.name.lower() != 'proxy-workbench-gui.exe':
            raise check.Refusal(_FAILED)

        def duplicate(handle):
            return keep(api.DuplicateHandle(parent, handle, api.GetCurrentProcess(), 0, False, 2))

        with install._pin(app), install._pin(fallback):
            original = check._artifact_digest(app, check._stamp(app))
            check._artifact_digest(fallback, check._stamp(fallback), original)
            pipe = duplicate(int(channel))
            if kernel.GetFileType(c.c_void_p(pipe)) != 3:  # FILE_TYPE_PIPE
                raise check.Refusal(_FAILED)
            raw, error = api.ReadFile(pipe, 4096)
            message = json.loads(raw)
            if error or message['previous'] != original:
                raise check.Refusal(_FAILED)
            setup = duplicate(message.pop('setup'))
            ready = duplicate(message.pop('ready'))
            package = _image(setup)
        if not kernel.SetEvent(c.c_void_p(ready)):
            raise check.Refusal(_FAILED)
        if api.WaitForSingleObject(setup, 0xffffffff) != 0 or api.GetExitCodeProcess(setup) != 0:
            raise check.Refusal('windows_setup_cancelled_or_failed')
        return app, package, message


def _restart(app, package, expected):
    """Bind the installed file to this setup, its signed version and the backup recorded at approval."""
    fallback = Path(sys.executable)
    point = fallback.parent.with_name(fallback.parent.name + '.pwr')
    data = package.parent.parent
    key_path = data / updates.PUBLIC_KEY
    record = data / receipt.DIRECTORY / receipt.FILE
    if (package.parent != data / updates.DIRECTORY or fallback.parent.parent != data.parent
            or fallback.name != 'proxy-workbench-gui.exe' or app in (package, fallback)):
        raise check.Refusal(_FAILED)
    with ExitStack() as stack:
        stamps = {}
        key_stamp, key = updates._read_key(key_path)
        required = (app, package, fallback, point, record)
        for path in required if key_stamp is None else (*required, key_path):
            stack.enter_context(install._pin(path))
            stamps[path] = check._stamp(path)
        workspace = stack.enter_context(ExitStack())
        _, stopped = workspace.enter_context(install.transfer._stopped_source_guard(data))

        def unchanged():
            stopped()
            if key_stamp is None:
                updates._require_key(key_path, None)
            for path, stamp in stamps.items():
                check._require_unchanged(path, stamp)

        _, saved = receipt.read(record)
        if updates._read_key(key_path) != (key_stamp, key):
            raise check.Refusal('changed_during_check')
        if (key != expected['key'] or saved['previous'] != win.PRODUCT_VERSION
                or saved['previous_gui_sha256'] != expected['previous'] or saved['signer'] != expected['signer']
                or saved['recovery_sha256'] != expected['recovery']):
            raise check.Refusal('invalid_receipt')
        evidence = database.pin_file(record.parent, saved['database_v1'], expected['recovery'],
                                     stack, install._pin, stamps)
        if evidence != expected['evidence_sha256']:
            raise check.Refusal('invalid_receipt')
        target = check._verify_pointer(saved['pointer'], key, require_newer=True)
        if target.sha256 != expected['package'] or expected['gui'] == expected['previous']:
            raise check.Refusal('changed_during_check')
        with check._checked_open(point, stamps[point]) as source:
            if hashlib.file_digest(source, 'sha256').hexdigest() != expected['recovery']:
                raise check.Refusal('recovery_changed')
        check._verify_package(package, target)
        check._artifact_digest(app, stamps[app], expected['gui'])
        signer, current, gui = win.verify_setup(package, target, unchanged, installed=app, with_gui=True)
        if (signer != expected['signer'] or current[2] != expected['previous'] or gui != expected['gui']):
            raise check.Refusal('windows_signature_failed')
        unchanged()
        prompt = tr('Запустить проверенное приложение? Отмена оставит Desktop закрытым.',
                    'Start the verified app? Cancel leaves Desktop closed.')
        if not install._dialog(f'{prompt}\n\n{win.PRODUCT_NAME} {target.version}\n{app}\n'
                               f'SHA-256 {gui}\nAuthenticode SHA-256 {signer}', confirm=True):
            return
        ordinary_user()
        unchanged()
        check._artifact_digest(app, stamps[app], gui)
        # The next Desktop needs these same instance locks on startup.
        # Release those only, keeping the executable pinned through CreateProcess.
        workspace.close()
        _spawn(app, '--data', str(data))


def watch():
    channel = os.environ.pop(_CHANNEL, '')
    if sys.platform != 'win32' or not desktop.frozen() or not channel.isdecimal():
        return 2
    try:
        ordinary_user()
        _restart(*_wait(channel))
        return 0
    except Exception as exc:
        code = str(exc) if isinstance(exc, check.Refusal) else _FAILED
        install._dialog(tr('Desktop не запущен. Проверьте результат установки и сохраните резервную копию.',
                           'Desktop was not started. Check setup and keep your recovery point.') + '\n' + code)
        return 1

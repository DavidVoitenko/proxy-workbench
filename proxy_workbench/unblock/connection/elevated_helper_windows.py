"""The lasting helper on Windows: a service that starts only when the account that agreed connects.

The service manager lets this account start it and read its state, and nothing more. The service then opens one pipe
that admits this account, compares its number once more with the one that Windows tells about the other end, serves one
conversation and ends. The application looks who owns the pipe before it says a word: a program without rights can name
only itself there.

The program is one packed file. It unpacks itself into a folder below its own, which only administrators can write to:
the usual one for temporary files is open to everybody. An outer process of it waits for the inner one and then deletes that
folder. When it cannot, it shows a warning and waits for an answer, and nobody sees a window of a service. So whoever takes
the files away ends such a process first. He knows it by an open handle and the full path of its program, never by a name:
another program of somebody else may have the same one.
"""
from __future__ import annotations

from contextlib import contextmanager, nullcontext, suppress
import ctypes as c
from ctypes import wintypes as w
import os
from pathlib import Path, PureWindowsPath
import re
import secrets
import shutil
import subprocess
import sys
import time

from . import elevated_helper as helper, elevated_host as host, elevated_windows as windows
from ..nodes.model import UnblockError


SERVICE, PIPE, PROGRAM = 'ProxyWorkbenchHelper', 'proxy-workbench-helper', 'proxy-workbench-helper.exe'
_KEY = rf'SYSTEM\CurrentControlSet\Services\{SERVICE}'
_SYSTEM, _ADMINISTRATORS = 'S-1-5-18', 'S-1-5-32-544'
#: Everybody may read the program and what the helper says about itself. Only administrators may change it.
_FOLDER = 'O:BAG:BAD:P(A;OICI;FA;;;BA)(A;OICI;FA;;;SY)(A;OICI;0x1200a9;;;BU)'
#: Read and write a pipe, and nothing else: the general right to write would also allow one more pipe of this name.
_TALK = 0x12019B
#: The account may start the service and ask for its state. A program of low integrity, such as a page of a browser, may not
#: even open the pipe.
_DOOR = 'O:SYG:SYD:P(A;;GA;;;SY)(A;;{rights:#x};;;{owner})S:(ML;;NWNR;;;ME)'
_CONTROL = 'D:P(A;;CCDCLCSWRPWPDTLOCRSDRCWDWO;;;SY)(A;;CCDCLCSWRPWPDTLOCRSDRCWDWO;;;BA)(A;;LCRPRC;;;{owner})'
#: The system, administrators and the installer of Windows. Nobody else may be able to replace a folder of installed programs.
_TRUSTED = frozenset(('SY', 'BA', _SYSTEM, _ADMINISTRATORS, 'S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464'))
#: To delete or rename it or what is in it, and to change its rights or its owner.
_REPLACE = 0x40 | 0x10000 | 0x40000 | 0x80000 | 0x10000000
_REPLACE_WORDS = frozenset(('GA', 'FA', 'SD', 'WD', 'WO', 'DT'))
_ABSENT, _DELETED, _RUNNING, _CONTROLLED = 1060, 1072, 1056, 1061
_STOPPED, _STARTED, _STOPPING = 1, 4, 3
_ENDS = (1, 5)                      # Stop and the end of Windows.


class _Status(c.Structure):
    """SERVICE_STATUS"""
    _fields_ = [(name, c.c_uint32) for name in ('type', 'state', 'accepts', 'code', 'own', 'step', 'hint')]


class _Row(c.Structure):
    """SERVICE_TABLE_ENTRYW"""
    _fields_ = [('name', w.LPWSTR), ('main', c.c_void_p)]


_CALLS = (
    ('OpenSCManagerW', w.HANDLE, w.LPCWSTR, w.LPCWSTR, w.DWORD), ('OpenServiceW', w.HANDLE, w.HANDLE, w.LPCWSTR, w.DWORD),
    ('CreateServiceW', w.HANDLE, w.HANDLE, w.LPCWSTR, w.LPCWSTR, w.DWORD, w.DWORD, w.DWORD, w.DWORD, w.LPCWSTR, w.LPCWSTR,
     c.c_void_p, w.LPCWSTR, w.LPCWSTR, w.LPCWSTR),
    ('CloseServiceHandle', w.BOOL, w.HANDLE), ('DeleteService', w.BOOL, w.HANDLE),
    ('StartServiceW', w.BOOL, w.HANDLE, w.DWORD, c.c_void_p), ('ControlService', w.BOOL, w.HANDLE, w.DWORD, c.c_void_p),
    ('QueryServiceStatus', w.BOOL, w.HANDLE, c.c_void_p),
    ('ChangeServiceConfig2W', w.BOOL, w.HANDLE, w.DWORD, c.c_void_p),
    ('SetServiceObjectSecurity', w.BOOL, w.HANDLE, w.DWORD, c.c_void_p),
    ('StartServiceCtrlDispatcherW', w.BOOL, c.c_void_p),
    ('RegisterServiceCtrlHandlerExW', w.HANDLE, w.LPCWSTR, c.c_void_p, c.c_void_p),
    ('SetServiceStatus', w.BOOL, w.HANDLE, c.c_void_p),
    ('ImpersonateNamedPipeClient', w.BOOL, w.HANDLE), ('RevertToSelf', w.BOOL),
    ('OpenThreadToken', w.BOOL, w.HANDLE, w.DWORD, w.BOOL, c.c_void_p),
    ('GetTokenInformation', w.BOOL, w.HANDLE, c.c_int, c.c_void_p, w.DWORD, c.c_void_p),
    ('SetFileSecurityW', w.BOOL, w.LPCWSTR, w.DWORD, c.c_void_p))
_loaded = []


def _api():
    """The calls of `advapi32` that only the helper needs."""
    if not _loaded:
        library = c.WinDLL('advapi32.dll', use_last_error=True, winmode=windows._SYSTEM32)
        for function, result, *arguments in _CALLS:
            found = getattr(library, function)
            found.restype, found.argtypes = result, arguments
        _loaded.append(library)
    return _loaded[0]


@contextmanager
def _service(rights, manager=1):
    """An open handle of our service, or OSError. `manager` is the right to look into the list of services."""
    api = _api()
    scm = windows._check(api.OpenSCManagerW(None, None, manager))
    try:
        service = windows._check(api.OpenServiceW(scm, SERVICE, rights))
        try:
            yield service
        finally:
            api.CloseServiceHandle(service)
    finally:
        api.CloseServiceHandle(scm)


def _closed(path):
    """Whether administrators own this file or folder, and they alone may change it."""
    if path.is_dir():
        return windows.closed_folder(path, _FOLDER)
    # Windows drops the words about what a file hands down, because it has nothing below it.
    return (not os.lstat(path).st_file_attributes & 0x400
            and windows._descriptor(path).replace('D:PAI', 'D:P') in (_FOLDER.replace('G:BA', ''),
                                                                      _FOLDER.replace('G:BA', '').replace('OICI', '')))


def _guarded(text):
    """Whether these rights of a folder, as Windows writes them, let nobody but administrators replace what lies in it.

    Our own folder is closed, but whoever may delete the folders of the one above it could put another one in its place.
    """
    found = re.fullmatch(r'O:(S-[\d-]+|[A-Z]{2})D:[A-Z]*((?:\([AD](?:;[\w-]*){5}\))+)', text, re.A)
    if not found or found[1] not in _TRUSTED:       # Also rights with a condition, which nobody here can judge.
        return False
    for kind, flags, rights, _, _, who in (row.split(';') for row in found[2][1:-1].split(')(')):
        letters = {rights[place:place + 2] for place in range(0, len(rights), 2)}
        dangerous = int(rights, 16) & _REPLACE if rights.startswith('0x') else letters & _REPLACE_WORDS
        if kind == 'A' and 'IO' not in re.findall('..', flags) and who not in _TRUSTED and dangerous:
            return False
    return True


def _image(process):
    """The full path of the program behind an open process, or None."""
    text, size = c.create_unicode_buffer(32768), w.DWORD(32768)
    found = windows._dll('kernel32').QueryFullProcessImageNameW(process, 0, text, c.byref(size))
    return PureWindowsPath(text.value) if found and text.value else None


def _begun(process):
    """When an open process was started."""
    row = [c.c_uint64() for _ in range(4)]
    windows._check(windows._dll('kernel32').GetProcessTimes(process, *map(c.byref, row)))
    return row[0].value


def _ours(image, folder, keep=None):
    """Whether this program lies in our folder, or in that of a killed attempt beside it."""
    folder = PureWindowsPath(folder)
    if image is None or not image.is_relative_to(folder.parent):
        return False
    place = PureWindowsPath(image.relative_to(folder.parent).parts[0])         # Windows does not tell capitals apart.
    return place == PureWindowsPath(folder.name) or str(place).lower().startswith(f'.{folder.name.lower()}-') and (
        keep is None or place != PureWindowsPath(keep.name))


class Windows(helper.Place):
    commands = f'sc.exe delete {SERVICE}', f'Remove-Item -Recurse -Force "$env:ProgramFiles\\{helper.NAME}"'

    def __init__(self):
        self._own, self._handle, self._job = False, None, None

    @property
    def folder(self):
        return windows.program_files() / helper.NAME

    # What everybody may see.

    def record(self):
        folder = self.folder
        with suppress(OSError):
            if windows.closed_folder(folder, _FOLDER):
                with (folder / helper.RECORD).open('rb') as stream:
                    return helper._read_record(stream.read(4096))
        return None

    @staticmethod
    def user():
        return windows.user()

    def _present(self):
        """Whether the service manager knows the helper. One that is being deleted counts until it is gone."""
        try:
            with _service(4):
                return True
        except OSError as exc:
            return exc.winerror not in (_ABSENT, _DELETED)

    def _installed(self):
        return os.path.lexists(self.folder) or self._present()

    def exists(self, keep=None):
        return self._installed() or bool(self._staging(keep))

    def _install_lock_path(self):
        """Exclusive lock file outside the staging folder so `os.rename(fresh, self.folder)` is never blocked."""
        return self.folder.parent / f'.{self.folder.name}.lock'

    @contextmanager
    def _hold_staging(self, fresh):
        kernel = windows._dll('kernel32')
        security = windows._security(_FOLDER)
        handle = kernel.CreateFileW(str(self._install_lock_path()), 0xC0000000, 0, c.byref(security), 4, 0x04000000, None)
        if handle in (None, windows._BAD):
            raise UnblockError('device_busy')
        try:
            yield
        finally:
            kernel.CloseHandle(handle)

    def _install_locked(self):
        kernel = windows._dll('kernel32')
        handle = kernel.CreateFileW(str(self._install_lock_path()), 0x80000000, 0, None, 3, 0, None)
        if handle in (None, windows._BAD):
            return c.get_last_error() not in (2, 3)
        kernel.CloseHandle(handle)
        return False

    def _staging_locked(self, path):
        return self._install_locked()

    def installing(self, keep=None):
        return self._install_locked()

    def registered(self):
        return self._present()

    @staticmethod
    def problem():
        return None if getattr(sys, 'frozen', False) else 'helper_needs_app'

    def knock(self, seconds=helper.WAKE, cancelled=None):
        """Start the service and open its pipe."""
        if cancelled and cancelled():
            raise UnblockError('interrupted')
        kernel, end, busy = windows._dll('kernel32'), time.monotonic() + seconds, 0
        while True:
            if cancelled and cancelled():
                raise UnblockError('interrupted')
            self._wake()
            # Overlapped, and the other side may only learn who we are, not act as we.
            handle = kernel.CreateFileW(rf'\\.\pipe\{PIPE}', _TALK, 0, None, 3, 0x40110000, None)
            if handle not in (None, windows._BAD):
                if cancelled and cancelled():
                    kernel.CloseHandle(handle)
                    raise UnblockError('interrupted')
                break
            error = c.get_last_error()
            # ERROR_PIPE_BUSY, or a service that works without a free pipe: it talks to somebody.
            busy = busy or time.monotonic() if error == 231 or error == 2 and self._works() else 0
            if busy and time.monotonic() - busy > host.Posix.patience:
                raise UnblockError('device_busy')
            if error not in (2, 231) or time.monotonic() > end:
                raise UnblockError('helper_silent', f'error {error}')
            if cancelled and cancelled():
                raise UnblockError('interrupted')
            time.sleep(.1)
        try:
            if windows._owner(handle) not in (_SYSTEM, _ADMINISTRATORS):
                raise UnblockError('helper_silent', 'another listener')
            windows._check(kernel.SetNamedPipeHandleState(handle, c.byref(w.DWORD(2)), None, None))
        except OSError:
            kernel.CloseHandle(handle)
            raise UnblockError('helper_silent', 'pipe') from None
        except BaseException:
            kernel.CloseHandle(handle)
            raise
        return windows._pipe(handle, host.MAX_ANSWER)

    @staticmethod
    def _works():
        """Whether the service runs at this moment."""
        status = _Status()
        with suppress(OSError), _service(4) as service:
            return bool(_api().QueryServiceStatus(service, c.byref(status))) and status.state == _STARTED
        return False

    @staticmethod
    def _wake():
        try:
            with _service(0x10) as service:
                if not _api().StartServiceW(service, 0, None):
                    raise c.WinError(c.get_last_error())
        except OSError as exc:
            if exc.winerror not in (_RUNNING, _CONTROLLED):     # It works, or the last one is just ending.
                raise UnblockError('helper_silent', f'error {exc.winerror}') from None

    # What only the administrator does.

    def _parent(self):
        parent = windows.program_files()
        if os.lstat(parent).st_file_attributes & 0x400 or not _guarded(windows._descriptor(parent)):
            raise UnblockError('helper_folder_unavailable')
        return parent

    @staticmethod
    def _closed_folder(path):
        security = windows._security(_FOLDER)
        windows._check(windows._dll('kernel32').CreateDirectoryW(str(path), c.byref(security)))
        if not windows.closed_folder(path, _FOLDER):
            raise UnblockError('helper_folder_unavailable')

    def _tidy(self, folder):
        """Write owner and rights on everything. The owner of a file may always change its rights, and Windows can make the
        person who has answered the question the owner of what is created for him."""
        security = windows._security(_FOLDER)
        for path in (folder, *folder.rglob('*')):
            windows._check(_api().SetFileSecurityW(str(path), 0x80000005, security.descriptor))     # Owner, own rights only.
            if not _closed(path):
                raise UnblockError('helper_folder_unavailable')

    def _variables(self, folder):
        return dict(windows._environment(), TEMP=str(folder / helper.TEMP), TMP=str(folder / helper.TEMP))

    def idle(self):
        kernel = windows._dll('kernel32')
        handle = kernel.CreateFileW(str(windows.program_files() / host.FOLDER / 'lock'), 0xC0000000, 0, None, 3, 0, None)
        if handle in (None, windows._BAD):
            return c.get_last_error() in (2, 3)
        kernel.CloseHandle(handle)
        return True

    @contextmanager
    def reserved(self):
        """Hold the same exclusive session lock file as `elevated_windows.Host.open()`."""
        kernel, folder = windows._dll('kernel32'), windows.program_files() / host.FOLDER
        if not kernel.CreateDirectoryW(str(folder), c.byref(windows._security(windows._ONLY_ADMINISTRATORS))):
            if c.get_last_error() != 183:
                raise UnblockError('device_folder_unavailable')
        if not windows.closed_folder(folder):
            raise UnblockError('device_folder_unavailable')
        handle = kernel.CreateFileW(str(folder / 'lock'), 0xC0000000, 0, None, 4, 0x04000000, None)
        if handle in (None, windows._BAD):
            raise UnblockError('device_busy')
        try:
            yield
        finally:
            kernel.CloseHandle(handle)
            with suppress(OSError):     # Remove empty device folder so nothing lingers after revoke/uninstall.
                os.rmdir(folder)

    def fill(self, fresh):
        if self.problem():
            raise UnblockError('helper_needs_app')
        os.mkdir(fresh / 'bin')
        helper._copy_file(os.path.realpath(sys.executable), fresh / 'bin' / PROGRAM, 0o755)
        return [str(self.folder / 'bin' / PROGRAM), '--wireguard-guard', 'device']

    def _rename(self, fresh):
        self._again(lambda: os.rename(fresh, self.folder))

    @staticmethod
    def _again(step, seconds=20):
        """An antivirus or the end of the last process holds a file a little longer."""
        end = time.monotonic() + seconds
        while True:
            try:
                return step()
            except OSError:
                if time.monotonic() > end:
                    raise
            time.sleep(.2)

    def _delete(self, folder):
        def step():
            shutil.rmtree(folder, ignore_errors=True)
            if os.path.lexists(folder):
                raise OSError('still there')

        with suppress(OSError):
            self._again(step)

    def register(self, owner, words):
        import winreg
        api, end = _api(), time.monotonic() + 20
        line = subprocess.list2cmdline([*words, helper.START])
        scm = windows._check(api.OpenSCManagerW(None, None, 3))
        try:
            while not (service := api.CreateServiceW(    # An own process, started on demand, as the system itself.
                    scm, SERVICE, 'Proxy Workbench Helper', 0xF01FF, 0x10, 3, 1, line, None, None, None, None, None)):
                if c.get_last_error() != _DELETED or time.monotonic() > end:
                    raise UnblockError('helper_not_registered', f'error {c.get_last_error()}')
                time.sleep(.2)
            try:
                about = c.c_wchar_p('Lets one account turn on the VPN of Proxy Workbench for the whole computer without a '
                                    'question each time. Runs only while it is used.')
                windows._check(api.ChangeServiceConfig2W(service, 1, c.byref(about)))
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _KEY, 0, winreg.KEY_SET_VALUE) as key:
                    own = self._variables(self.folder)
                    winreg.SetValueEx(key, 'Environment', 0, winreg.REG_MULTI_SZ, [f'{name}={own[name]}' for name in ('TEMP', 'TMP')])
                access = windows._security(_CONTROL.format(owner=owner))
                windows._check(api.SetServiceObjectSecurity(service, 4, access.descriptor))
            finally:
                api.CloseServiceHandle(service)
        finally:
            api.CloseServiceHandle(scm)

    def unregister(self):
        """Stop it and take it out of the list. The service itself only leaves a note there and then ends."""
        api = _api()
        try:
            with _service(0x10024) as service:              # Delete, stop, ask for the state.
                status, end = _Status(), time.monotonic() + 35
                while not self._own and api.QueryServiceStatus(service, c.byref(status)) and status.state != _STOPPED:
                    api.ControlService(service, 1, c.byref(status))
                    if time.monotonic() > end:
                        break
                    time.sleep(.2)
                if not api.DeleteService(service) and c.get_last_error() != _DELETED:
                    raise c.WinError(c.get_last_error())
        except OSError as exc:
            if exc.winerror not in (_ABSENT, _DELETED):
                raise

    def _leftovers(self, keep=None, *, own_install=False):
        if own_install:
            # This installer holds the single global install lock, so every other leftover folder is orphaned.
            for rest in self.folder.parent.glob(f'.{self.folder.name}-*'):
                if rest != keep:
                    self._delete(rest)
            return
        super()._leftovers(keep)
        if keep is None and not self._install_locked():
            with suppress(OSError):
                os.unlink(self._install_lock_path())

    def remove(self, keep=None, *, locked=False, expected=None, own_install=False):
        if not own_install and self.installing(keep):
            raise UnblockError('device_busy')
        guard = nullcontext() if locked else self.reserved() if self.exists(keep) or expected is not None else nullcontext()
        with guard:
            if not own_install and self.installing(keep):
                raise UnblockError('device_busy')
            if expected is not None and self.record() != expected:
                raise UnblockError('not_allowed')
            with suppress(OSError):                     # Marks the folder as being removed, so a reinstall is never deleted.
                os.unlink(self.folder / helper.RECORD)
            self.unregister()
            if self._own:
                self._leftovers(keep, own_install=own_install)
                return self._later()
            self._end_others(keep)
            self._delete(self.folder)
            self._leftovers(keep, own_install=own_install)
        end = time.monotonic() + 10
        while self.exists(keep):
            if time.monotonic() > end:
                raise UnblockError('helper_left')
            time.sleep(.2)

    def _end_others(self, keep=None):
        """No session runs, so a process of our files only waits for an answer that nobody can give, see above."""
        kernel, tool, own = windows._dll('kernel32'), windows.system() / 'System32' / 'taskkill.exe', os.getpid()
        for number in windows._parents():
            if number == own:
                continue
            process = kernel.OpenProcess(0x1000, False, number)     # Only to ask about it. Windows gives its number to
            if not process:                                         # nobody else as long as this handle is open.
                continue
            try:
                if _ours(_image(process), self.folder, keep):
                    with suppress(OSError, subprocess.SubprocessError):
                        subprocess.run([str(tool), '/f', '/pid', str(number)], env=windows._environment(), timeout=20,
                                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                       creationflags=subprocess.CREATE_NO_WINDOW)
            finally:
                kernel.CloseHandle(process)

    def _end_outer(self):
        """Let Windows end the outer process together with this one. It ends everything in a job when the last handle of the job
        closes, and this process never closes it. A later program with the same number is told by its path and its start."""
        kernel = windows._dll('kernel32')
        number = windows._parents().get(os.getpid())
        process = kernel.OpenProcess(0x1101, False, number) if number else None      # Ask, end, put into a job.
        if not process:
            return
        with suppress(OSError):
            own = _image(-1)
            if own is not None and _image(process) == own and _begun(process) <= _begun(-1):
                limits = windows._Limits(flags=0x2000)
                self._job = windows._check(kernel.CreateJobObjectW(None, None))
                windows._check(kernel.SetInformationJobObject(self._job, 9, c.byref(limits), c.sizeof(limits)))
                windows._check(kernel.AssignProcessToJobObject(self._job, process))
        kernel.CloseHandle(process)

    def _later(self):
        """A program cannot delete its own file. Move it under a unique name and let cmd.exe remove only that target."""
        folder = str(self.folder)
        plain = r'[A-Za-z]:\\[\w .()-]+(?:\\[\w .()-]+)*'
        if not re.fullmatch(plain, folder):
            raise UnblockError('helper_left')
        target = self.folder.with_name(f'.{self.folder.name}-gone-{secrets.token_hex(8)}')
        target_str = str(target)
        if not re.fullmatch(plain, target_str):
            raise UnblockError('helper_left')
        self._end_outer()
        try:
            os.rename(self.folder, target)
            line = (f'ping -n 3 127.0.0.1 & for /l %i in (1,1,60) do @if exist "{target_str}\\" '
                    f'(rd /s /q "{target_str}" & if exist "{target_str}\\" ping -n 2 127.0.0.1)')
        except OSError:
            line = (f'ping -n 3 127.0.0.1 & for /l %i in (1,1,60) do @('
                    f'if exist "{folder}\\" if not exist "{folder}\\{helper.RECORD}" ren "{folder}" "{target.name}" & '
                    f'if exist "{target_str}\\" rd /s /q "{target_str}" & '
                    f'if exist "{target_str}\\" ping -n 2 127.0.0.1 & '
                    f'if not exist "{target_str}\\" if exist "{folder}\\" if not exist "{folder}\\{helper.RECORD}" ping -n 2 127.0.0.1)')
        system = windows.system() / 'System32'
        subprocess.Popen(f'"{system / "cmd.exe"}" /d /c "{line}"', executable=str(system / 'cmd.exe'), cwd=str(system),
                         env=windows._environment(), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)

    # The conversation.

    def sound(self):
        with suppress(OSError):
            program = Path(sys.executable)
            return program.resolve().is_relative_to(self.folder.resolve()) and all(
                _closed(path) for path in (self.folder, self.folder / helper.RECORD, program.parent, program))
        return False

    def serve(self, talk):
        """Let the service manager call this process. Returns when the conversation is over."""
        api, session, code = _api(), windows.Host(), [5]
        self._own = True
        main = c.WINFUNCTYPE(None, w.DWORD, c.c_void_p)
        control = c.WINFUNCTYPE(w.DWORD, w.DWORD, w.DWORD, c.c_void_p, c.c_void_p)

        def stop(number, _kind, _data, _context):
            if number in _ENDS:
                self.stopping = True
                self._tell(_STOPPING)
                getattr(session, 'finish', lambda: None)()
            return 0 if number in (*_ENDS, 4) else 120          # ERROR_CALL_NOT_IMPLEMENTED

        def work(_count, _words):
            self._handle = api.RegisterServiceCtrlHandlerExW(SERVICE, stop, None)
            self._tell(_STARTED)
            try:
                code[0] = talk(session)
            except BaseException as exc:                # Only the place: a text could quote a node.
                code[0] = 5
                self.complain(host._place_of(exc))
            finally:
                self._tell(_STOPPED, code[0])

        stop, work = control(stop), main(work)
        rows = (_Row * 2)(_Row(SERVICE, c.cast(work, c.c_void_p)), _Row(None, None))
        if not api.StartServiceCtrlDispatcherW(rows):   # Somebody has started the program by hand.
            return 2
        return code[0]

    def _tell(self, state, code=0):
        status = _Status(type=0x10, state=state, accepts=5 if state == _STARTED else 0, code=1066 if code else 0, own=code,
                         step=int(state == _STOPPING), hint=30000 if state == _STOPPING else 0)
        if self._handle:
            _api().SetServiceStatus(self._handle, c.byref(status))

    def arrived(self, session, owner):
        session.prepare(owner)
        self._sweep_temp()
        listener = self._listener(owner)
        try:
            end = time.monotonic() + 30
            while not listener.accept(.5):
                if self.stopping or time.monotonic() > end:
                    raise UnblockError('not_allowed')       # Nobody came.
            handle, listener._handle = listener._handle, None
            # Without a break of the pipe at the end: the last word may still wait for its reader.
            return windows._pipe(handle, host.MAX_REQUEST)
        finally:
            listener.close()

    def _listener(self, owner):
        end = time.monotonic() + 10
        while True:
            try:
                return windows.Listener(PIPE, _DOOR.format(rights=_TALK, owner=owner))
            except OSError:                                 # The last conversation is just closing its pipe.
                if time.monotonic() > end:
                    raise UnblockError('not_allowed') from None
            time.sleep(.1)

    def same(self, channel, owner):
        """Whether Windows names the account that agreed at the other end of this very pipe."""
        api = _api()
        if not api.ImpersonateNamedPipeClient(channel._connection.fileno()):
            return False
        token, data, used, found = w.HANDLE(), c.create_string_buffer(1024), w.DWORD(), False
        try:
            if api.OpenThreadToken(w.HANDLE(-2), 8, True, c.byref(token)):
                found = bool(api.GetTokenInformation(token, 1, data, len(data), c.byref(used)))
        finally:
            if not api.RevertToSelf():
                os._exit(5)                                 # Never go on under another name.
            if token.value:
                windows._dll('kernel32').CloseHandle(token)
        return found and windows._sid(c.c_void_p.from_buffer(data)) == owner

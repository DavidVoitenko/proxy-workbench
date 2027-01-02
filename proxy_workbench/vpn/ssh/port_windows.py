"""Private Windows OpenSSH channels for the dedicated CLI or Desktop worker."""

from __future__ import annotations

import asyncio
import ctypes as c
import ntpath
import os
import re
import stat
import subprocess
from contextlib import ExitStack, contextmanager
from ctypes import wintypes as w
from pathlib import Path, PureWindowsPath

from .. import local_routes as vpn_local_routes
from ..wireguard import nm as wireguard_nm
from ..exits import VpnError


def _check(ok, code='unsafe_path'):
    if not ok:
        raise VpnError(code)


def _path(raw):
    path = PureWindowsPath(raw)
    _check(
        path.is_absolute() and re.fullmatch('[A-Za-z]:', path.drive)
        and len(path.parts) > 1 and raw.isprintable()
        and all(not part.endswith((' ', '.')) and not re.search(r'[:%"$*?<>|]', part)
                for part in path.parts[1:])
        and not (ntpath.isreserved(raw) if hasattr(ntpath, 'isreserved') else path.is_reserved())
    )
    return path


def _user(advapi, kernel):
    token, size = w.HANDLE(), w.DWORD()
    _check(advapi.OpenProcessToken(w.HANDLE(-1), 8, c.byref(token)), 'ordinary_user_required')
    try:
        # TokenElevation and TokenUser. UAC-limited processes are ordinary users.
        elevated = w.DWORD()
        _check(advapi.GetTokenInformation(token, 20, c.byref(elevated), c.sizeof(elevated), c.byref(size))
               and not elevated.value, 'ordinary_user_required')
        advapi.GetTokenInformation(token, 1, None, 0, c.byref(size))
        user = c.create_string_buffer(size.value)
        _check(advapi.GetTokenInformation(token, 1, user, len(user), c.byref(size)), 'ordinary_user_required')
        sid = w.LPWSTR()
        _check(advapi.ConvertSidToStringSidW(c.c_void_p.from_buffer(user), c.byref(sid)), 'ordinary_user_required')
        try:
            return sid.value
        finally:
            kernel.LocalFree(sid)
    finally:
        kernel.CloseHandle(token)


def _private(descriptor, sid):
    # Protected DACL, one explicit current-user ACE. Reject unknown ACEs,
    # inherited grants, missing owners and filesystems that discard permissions.
    return bool(re.fullmatch(
        rf'O:{re.escape(sid)}D:P(?:AI)?\(A;;F[AR];;;{re.escape(sid)}\)', descriptor
    ))


def _trusted(descriptor, sid):
    # What OpenSSH itself accepts for a key, and what ssh-keygen writes: nobody
    # but this account, the administrators and the system. Inherited is fine.
    who = rf'(?:{re.escape(sid)}|SY|BA{"|LA" if sid.endswith("-500") else ""})'     # LA is how the text names that account
    return bool(re.fullmatch(rf'O:{who}D:[A-Z]*(?:\(A;(?:ID)?;[^;()]*;;;{who}\))+', descriptor))


def _descriptor(advapi, kernel, handle):
    size, text = w.DWORD(), w.LPWSTR()
    descriptor = c.create_string_buffer(65536)
    # OWNER_SECURITY_INFORMATION | DACL_SECURITY_INFORMATION
    _check(advapi.GetKernelObjectSecurity(handle, 5, descriptor, len(descriptor), c.byref(size)))
    _check(advapi.ConvertSecurityDescriptorToStringSecurityDescriptorW(
        descriptor, 1, 5, c.byref(text), None))
    try:
        return text.value
    finally:
        kernel.LocalFree(text)


def _own_children(kernel):
    """Run the dedicated worker and its descendants in a kill-on-close job.

    Attach before creation of any SSH process. The job handle is not
    inheritable and must live until OS process teardown (closing it earlier
    would terminate the worker too). Never attach the Desktop host.
    """
    class Limits(c.Structure):
        _fields_ = [('process_time', c.c_int64), ('job_time', c.c_int64), ('flags', w.DWORD),
                    ('min_working_set', c.c_size_t), ('max_working_set', c.c_size_t),
                    ('active', w.DWORD), ('affinity', c.c_size_t), ('priority', w.DWORD),
                    ('scheduling', w.DWORD), ('io_counters', c.c_uint64 * 6),
                    ('memory', c.c_size_t * 4)]

    kernel.CreateJobObjectW.restype = w.HANDLE
    job = w.HANDLE(kernel.CreateJobObjectW(None, None))
    _check(job.value, 'ssh_unavailable')
    limits = Limits(flags=0x2000)  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not (kernel.SetInformationJobObject(job, 9, c.byref(limits), c.sizeof(limits))
            and kernel.AssignProcessToJobObject(job, w.HANDLE(-1))):
        kernel.CloseHandle(job)
        raise VpnError('ssh_unavailable')


class _Session:
    failed = False

    def __init__(self, stack, *, checkpoint_only=False, own_key=False):
        self.stack = stack
        self.private = _trusted if own_key else _private
        self.kernel = c.WinDLL('kernel32', use_last_error=True)
        self.advapi = c.WinDLL('advapi32', use_last_error=True)
        self.sid = _user(self.advapi, self.kernel)
        self.files = []
        self.kernel.CreateFileW.restype = w.HANDLE
        self.kernel.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE]
        if checkpoint_only:
            return
        directory = vpn_local_routes._windows_directory()
        self.exe = _path(str(directory / 'OpenSSH' / 'ssh.exe'))
        binary = Path(self.exe)
        _check(binary.is_file() and binary.resolve(strict=True) == binary, 'openssh_required')

    def profile_root(self):
        # Resolve the current account, independent of portable data, HOME
        # and USERPROFILE. Never enumerate a redirected or remote directory.
        token = w.HANDLE()
        _check(self.advapi.OpenProcessToken(w.HANDLE(-1), 8, c.byref(token)), 'ordinary_user_required')
        try:
            home = c.create_unicode_buffer(32768)
            size = w.DWORD(len(home))
            userenv = c.WinDLL('userenv.dll', winmode=0x800)
            _check(userenv.GetUserProfileDirectoryW(token, home, c.byref(size)))
            return Path(_path(home.value)) / '.proxy-workbench-ssh'
        finally:
            self.kernel.CloseHandle(token)

    def _pin(self, raw, *, folder, code):
        path = Path(_path(raw))
        _check(self.kernel.GetDriveTypeW(path.anchor) == 3)  # DRIVE_FIXED
        for entry in (*reversed(path.parents[:-1]), path):
            directory = folder or entry != path
            # Open each component without following reparse points. Hold the
            # names against deletion and leaf files against any writer. For
            # a profile directory also request READ_CONTROL to verify its DACL.
            access = (0x20080 if entry == path else 0x80) if directory else 0x80000000
            handle = w.HANDLE(self.kernel.CreateFileW(
                str(entry), access, 3 if directory else 1,
                None, 3, 0x02200000 if directory else 0x00200000, None))
            if handle.value == w.HANDLE(-1).value and folder and c.get_last_error() in (2, 3):
                raise FileNotFoundError
            _check(handle.value and handle.value != w.HANDLE(-1).value, code)
            self.stack.callback(self.kernel.CloseHandle, handle)
            attrs = self.kernel.GetFileAttributesW(str(entry))
            _check(not attrs & stat.FILE_ATTRIBUTE_REPARSE_POINT, code)
            info = entry.lstat()
            _check(stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode), code)
        _check(path.resolve(strict=True) == path, code)
        _check(self.private(_descriptor(self.advapi, self.kernel, handle), self.sid), code)
        self.files.append(handle)
        return path, handle, info

    def directory(self, path):
        _, _, info = self._pin(str(path), folder=True, code='private_directory_required')
        return wireguard_nm._stamp(info)

    def read(self, raw, *, private):
        code = 'private_identity_required' if private else 'unsafe_host_key'
        path, handle, info = self._pin(raw, folder=False, code=code)
        _check(info.st_nlink == 1 and 0 < info.st_size <= 65536, code)
        data, count = c.create_string_buffer(info.st_size), w.DWORD()
        _check(self.kernel.ReadFile(handle, data, len(data), c.byref(count), None)
               and count.value == len(data), 'review_changed')
        if private:
            self.identity = path
        return data.raw, wireguard_nm._stamp(info)

    def current(self):
        # No implicit public key or client certificate beside the dedicated key.
        return (all(self.private(_descriptor(self.advapi, self.kernel, handle), self.sid)
                    for handle in self.files)
                and not any(os.path.lexists(str(self.identity) + ext) for ext in ('.pub', '-cert.pub')))

    @staticmethod
    def host_key(args, data):
        name = args.server if args.ssh_port == 22 else f'[{args.server}]:{args.ssh_port}'
        entry = re.fullmatch(re.escape(name.encode('ascii')) + rb'[ \t]+(ssh-ed25519 [A-Za-z0-9+/=]+)(?:\r?\n)?', data)
        _check(entry, 'invalid_host_key')
        return entry[1]

    def prepare(self, args, plan, options):
        _own_children(self.kernel)
        hosts = f'"{_path(args.server_key).as_posix()}"'
        return [
            str(self.exe), '-F', 'none',
            *options(args, _path(args.identity).as_posix(), hosts, hosts),
            '-W', f'{plan["address"]}:{plan["service"]}', args.server,
        ]

    def host_command(self, args, options):
        _own_children(self.kernel)
        hosts = f'"{_path(args.server_key).as_posix()}"'
        return [str(self.exe), '-F', 'none',
                *options(args, _path(args.identity).as_posix(), hosts, hosts, session=True), args.server]

    def environment(self):
        """Nothing of the user's variables but these. Without ProgramData ssh.exe ends at once with code 255 and no word."""
        return {'SystemRoot': str(self.exe.parents[2]),
                'ProgramData': os.environ.get('ProgramData') or f'{self.exe.drive}\\ProgramData'}

    async def connect(self, command):
        return await asyncio.create_subprocess_exec(
            *command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            close_fds=True, cwd=str(self.exe.parent), creationflags=0x08000000,  # CREATE_NO_WINDOW
            env=self.environment(),
        )

    async def finish(self, process):
        try:
            if process.returncode is None:
                try:
                    process.kill()
                except ProcessLookupError:
                    pass
            # Drain residual stdout even if the relay stopped with a full pipe.
            await asyncio.wait_for(process.communicate(), 3)
        except (OSError, RuntimeError, TimeoutError):
            self.failed = True


@contextmanager
def session(*, checkpoint_only=False, own_key=False):
    """With `own_key` a key as ssh-keygen makes it is enough. A dedicated key has to belong to this account alone."""
    with ExitStack() as stack:
        yield _Session(stack, checkpoint_only=checkpoint_only, own_key=own_key)

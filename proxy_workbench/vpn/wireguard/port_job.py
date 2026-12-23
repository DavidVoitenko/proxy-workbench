"""One Windows core, assigned at creation to an unnamed, non-inheritable kill-on-close job."""
from __future__ import annotations

from contextlib import contextmanager, ExitStack
import ctypes as c
from dataclasses import dataclass
import os
import subprocess

from .. import local_routes as vpn_local_routes
from ..exits import VpnError


_PTR = c.c_void_p
_DWORD = c.c_uint32
_SIZE = c.c_size_t
_WAIT_TIMEOUT = 258
_JOB_LIST = 0x2000D
_HANDLE_LIST = 0x20002


class _Limits(c.Structure):
    """JOBOBJECT_EXTENDED_LIMIT_INFORMATION on the supported 64-bit targets."""
    _fields_ = [('times', c.c_int64 * 2), ('flags', _DWORD), ('working_set', _SIZE * 2),
                ('active', _DWORD), ('affinity', _SIZE), ('priority', _DWORD), ('scheduling', _DWORD),
                ('io', c.c_uint64 * 6), ('memory', _SIZE * 4)]


class _Startup(c.Structure):
    """STARTUPINFOEXW. Only the two standard I/O handles are inherited."""
    _fields_ = [('size', _DWORD), ('strings', _PTR * 3), ('window', _DWORD * 7),
                ('flags', _DWORD), ('show', c.c_uint16), ('reserved', c.c_uint16),
                ('buffer', _PTR), ('stdin', _PTR), ('stdout', _PTR), ('stderr', _PTR),
                ('attributes', _PTR)]


class _Process(c.Structure):
    _fields_ = [('process', _PTR), ('thread', _PTR), ('pid', _DWORD), ('tid', _DWORD)]


def _kernel():
    kernel = c.WinDLL('kernel32.dll', winmode=0x800)

    def bind(name, result, *args):
        fn = getattr(kernel, name)
        fn.restype, fn.argtypes = result, args

    bind('CreateJobObjectW', _PTR, _PTR, _PTR)
    bind('SetInformationJobObject', c.c_int, _PTR, c.c_int, _PTR, _DWORD)
    bind('InitializeProcThreadAttributeList', c.c_int, _PTR, _DWORD, _DWORD, _PTR)
    bind('UpdateProcThreadAttribute', c.c_int, _PTR, _DWORD, _SIZE, _PTR, _SIZE, _PTR, _PTR)
    bind('DeleteProcThreadAttributeList', None, _PTR)
    bind('CreateProcessW', c.c_int, c.c_wchar_p, c.c_wchar_p, _PTR, _PTR, c.c_int, _DWORD,
         _PTR, c.c_wchar_p, _PTR, _PTR)
    bind('IsProcessInJob', c.c_int, _PTR, _PTR, _PTR)
    bind('WaitForSingleObject', _DWORD, _PTR, _DWORD)
    bind('GetExitCodeProcess', c.c_int, _PTR, _PTR)
    bind('CloseHandle', c.c_int, _PTR)
    return kernel


@dataclass(frozen=True, repr=False)
class _Child:
    kernel: object
    _handle: int
    pid: int

    def poll(self, timeout=0):
        status = self.kernel.WaitForSingleObject(self._handle, timeout)
        if status == _WAIT_TIMEOUT:
            return None
        code = _DWORD()
        if status or not self.kernel.GetExitCodeProcess(self._handle, c.byref(code)):
            raise VpnError('cleanup_unconfirmed')
        return code.value


@contextmanager
def _attributes(kernel, job, reader, sink):
    # The attribute buffers must remain live until the list is deleted.
    size = _SIZE()
    kernel.InitializeProcThreadAttributeList(None, 2, 0, c.byref(size))
    if not 0 < size.value <= 65536:
        raise VpnError('job_unavailable')
    attrs = c.create_string_buffer(size.value)
    if not kernel.InitializeProcThreadAttributeList(attrs, 2, 0, c.byref(size)):
        raise VpnError('job_unavailable')
    try:
        handles, jobs = (_PTR * 2)(reader, sink), (_PTR * 1)(job)
        for key, values in ((_JOB_LIST, jobs), (_HANDLE_LIST, handles)):
            if not kernel.UpdateProcThreadAttribute(attrs, 0, key, values, c.sizeof(values), None, None):
                raise VpnError('job_unavailable')
        yield _Startup(size=c.sizeof(_Startup), flags=0x100, stdin=reader, stdout=sink,
                       stderr=sink, attributes=c.addressof(attrs))
    finally:
        kernel.DeleteProcThreadAttributeList(attrs)


def _spawn(kernel, job, core, check, reader):
    import msvcrt

    directory = str(core.parent)
    system = vpn_local_routes._windows_directory()
    env = c.create_unicode_buffer(f'HOME={directory}\0SystemRoot={system.parent}\0TEMP={directory}\0TMP={directory}\0')
    args = [str(core), *(['-t'] if check else []), '-d', directory, '-f', '-']
    cmd = c.create_unicode_buffer(subprocess.list2cmdline(args))
    info = _Process()
    with open(os.devnull, 'wb') as sink:
        inp, out = msvcrt.get_osfhandle(reader), msvcrt.get_osfhandle(sink.fileno())
        with _attributes(kernel, job, inp, out) as startup:
            os.set_handle_inheritable(inp, True)
            os.set_handle_inheritable(out, True)
            # CREATE_NO_WINDOW | EXTENDED_STARTUPINFO_PRESENT | CREATE_UNICODE_ENVIRONMENT.
            if not kernel.CreateProcessW(str(core), cmd, None, None, True, 0x08080400,
                                         env, directory, c.byref(startup), c.byref(info)):
                raise VpnError('core_start_failed')
    kernel.CloseHandle(info.thread)
    return _Child(kernel, info.process, info.pid)


@contextmanager
def run(core, payload, *, check=False):
    """Never start outside the job. Verify membership before releasing any secrets."""
    if c.sizeof(_PTR) != 8 or not 0 < len(payload) <= 4096:
        raise VpnError('job_unavailable')
    kernel = _kernel()
    job = kernel.CreateJobObjectW(None, None)
    if not job:
        raise VpnError('job_unavailable')
    child = None
    try:
        # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE | JOB_OBJECT_LIMIT_ACTIVE_PROCESS.
        limits = _Limits(flags=0x2008, active=1)
        if not kernel.SetInformationJobObject(job, 9, c.byref(limits), c.sizeof(limits)):
            raise VpnError('job_unavailable')
        with ExitStack() as pipes:
            reader, writer = os.pipe()
            pipes.callback(os.close, writer)
            with os.fdopen(reader, 'rb'):
                child = _spawn(kernel, job, core, check, reader)
            member = c.c_int()
            if not kernel.IsProcessInJob(child._handle, job, c.byref(member)) or not member.value:
                raise VpnError('job_unavailable')
            if os.write(writer, payload) != len(payload):
                raise VpnError('core_start_failed')
        yield child
    finally:
        closed = kernel.CloseHandle(job)
        if child is not None:
            try:
                if not closed or child.poll(5000) is None:
                    raise VpnError('cleanup_unconfirmed')
            finally:
                kernel.CloseHandle(child._handle)

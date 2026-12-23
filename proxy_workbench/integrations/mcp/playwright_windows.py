"""Private Windows transport for one controlled Playwright MCP or Browser Use probe."""
from __future__ import annotations

from contextlib import ExitStack, contextmanager
import ctypes as c
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
from types import SimpleNamespace

from proxy_workbench.network.dns import lab_windows as dns_lab_windows
from . import playwright_stdio as stdio
from proxy_workbench.vpn.windows import core as vpn_core_windows
from proxy_workbench.vpn import local_routes as vpn_local_routes
from proxy_workbench.vpn.wireguard import port_job as jobs, port_windows as win
from ..monitor.pages import MonitorError
from proxy_workbench.desktop.updates.desktop_install import _pin
from proxy_workbench.vpn.ssh.port_desktop_windows import _available
from proxy_workbench.delivery.update_preflight import Refusal
from proxy_workbench.vpn.exits import VpnError


def _folder(csidl):
    # CSIDL_FLAG_DONT_VERIFY. Check the drive locally before touching any path.
    value = c.create_unicode_buffer(260)
    shell = c.WinDLL('shell32.dll', winmode=0x800)
    if shell.SHGetFolderPathW(None, csidl | 0x4000, None, 0, value):
        raise MonitorError('mcp_unavailable')
    return Path(value.value)


@contextmanager
def _workspace(*, python=None):
    if not vpn_core_windows.supported() or c.sizeof(c.c_void_p) != 8:
        raise MonitorError('mcp_unavailable')
    win._identity()  # No elevated process or service session.
    programs, local = _folder(0x26), _folder(0x1C)  # Program Files, Local AppData
    win._local_paths(programs, local)
    if not vpn_core_windows._supports_acls(local.anchor):
        raise MonitorError('mcp_installation_refused')
    chrome = programs / 'Google/Chrome/Application/chrome.exe'
    with ExitStack() as stack:
        # Keep the whole path and file contents pinned until Chrome has stopped.
        stack.enter_context(_pin(chrome))
        if python is None:
            prefix = programs / 'nodejs'
            exe, package = prefix / 'node.exe', prefix / 'node_modules/@playwright/mcp'
            script = package / 'cli.js'
            for file in (exe, *(package / name for name in stdio._PINNED)):
                stack.enter_context(_pin(file))
            stdio._verify(package)
        else:
            exe, script = python, Path(__file__).with_name('browser_use_client.py')
            win._local_paths(exe, script)
            stack.enter_context(_pin(exe))
            stack.enter_context(_pin(script))
        # Python 3.13+ applies the restricted mkdir(0700) DACL at creation.
        # Verify the resulting owner and ACL before writing any probe data.
        win.vpn_distribution._local(local)
        root = Path(stack.enter_context(tempfile.TemporaryDirectory(dir=local, prefix='pwb-mcp-')))
        stack.enter_context(dns_lab_windows._pin(root))
        yield root, exe, script, chrome


def read_block(stream, deadline):
    # select() on Windows cannot wait on anonymous pipes.
    while time.monotonic() < deadline:
        try:
            available = _available(stream.fileno())
        except EOFError:
            raise MonitorError('mcp_unavailable') from None
        if available:
            return stream.read(min(available, 16384))
        time.sleep(0.01)
    raise MonitorError('mcp_timeout')


@contextmanager
def _startup(kernel, job, handles):
    # Unlike a standalone core we need a third, separate handle for stderr.
    # No inherited Desktop streams, token pipe or job handle.
    size = c.c_size_t()
    kernel.InitializeProcThreadAttributeList(None, 2, 0, c.byref(size))
    if not 0 < size.value <= 65536:
        raise MonitorError('mcp_unavailable')
    attrs = c.create_string_buffer(size.value)
    if not kernel.InitializeProcThreadAttributeList(attrs, 2, 0, c.byref(size)):
        raise MonitorError('mcp_unavailable')
    try:
        job_list, std_handles = (c.c_void_p * 1)(job), (c.c_void_p * 3)(*handles)
        for key, values in ((jobs._JOB_LIST, job_list), (jobs._HANDLE_LIST, std_handles)):
            if not kernel.UpdateProcThreadAttribute(attrs, 0, key, values, c.sizeof(values), None, None):
                raise MonitorError('mcp_unavailable')
        for handle in handles:
            os.set_handle_inheritable(handle, True)
        yield jobs._Startup(size=c.sizeof(jobs._Startup), flags=0x100, stdin=handles[0],
                            stdout=handles[1], stderr=handles[2], attributes=c.addressof(attrs))
    finally:
        kernel.DeleteProcThreadAttributeList(attrs)


def _environment(root):
    env = dict.fromkeys(('HOME', 'USERPROFILE', 'TMP', 'TEMP', 'APPDATA', 'LOCALAPPDATA'), str(root))
    env['SystemRoot'] = str(vpn_local_routes._windows_directory().parent)
    return c.create_unicode_buffer(''.join(f'{key}={env[key]}\0' for key in sorted(env, key=str.upper)))


def _pipe(parent, child, mode):
    import _winapi
    import msvcrt

    # All four bounded RPC packets together fit in the stdin pipe even if
    # Node stops reading. No unbounded synchronous write before a deadline.
    reader, writer = _winapi.CreatePipe(None, 16384)
    ours, theirs = (reader, writer) if mode == 'rb' else (writer, reader)
    child.callback(_winapi.CloseHandle, theirs)
    try:
        fd = msvcrt.open_osfhandle(ours, os.O_BINARY | (os.O_RDONLY if mode == 'rb' else os.O_WRONLY))
    except BaseException:
        _winapi.CloseHandle(ours)
        raise
    return parent.enter_context(os.fdopen(fd, mode, buffering=0)), theirs


def _spawn(kernel, job, root, argv, pipes):
    import msvcrt

    command = c.create_unicode_buffer(subprocess.list2cmdline(argv))
    info = jobs._Process()
    with ExitStack() as child:
        stdin, reader = _pipe(pipes, child, 'wb')
        stdout, writer = _pipe(pipes, child, 'rb')
        sink = child.enter_context(open(os.devnull, 'wb'))
        with _startup(kernel, job, (reader, writer, msvcrt.get_osfhandle(sink.fileno()))) as startup:
            # CREATE_NO_WINDOW | EXTENDED_STARTUPINFO_PRESENT | CREATE_UNICODE_ENVIRONMENT
            if not kernel.CreateProcessW(str(argv[0]), command, None, None, True, 0x08080400,
                                         _environment(root), str(root), c.byref(startup), c.byref(info)):
                raise MonitorError('mcp_unavailable')
    kernel.CloseHandle(info.thread)
    return jobs._Child(kernel, info.process, info.pid), SimpleNamespace(stdin=stdin, stdout=stdout)


def _shutdown(kernel, job, process):
    deadline = time.monotonic() + 12
    code = process.poll(12000)
    if code is None:
        raise MonitorError('mcp_shutdown_timeout')
    if code:
        raise MonitorError('mcp_unavailable')
    # JobObjectBasicAccountingInformation.ActiveProcesses includes Chrome.
    query = kernel.QueryInformationJobObject
    query.argtypes = [c.c_void_p, c.c_int, c.c_void_p, c.c_uint32, c.c_void_p]
    counts = (c.c_uint32 * 12)()
    while query(job, 1, counts, c.sizeof(counts), None):
        if not counts[10]:
            return
        if time.monotonic() >= deadline:
            break
        time.sleep(0.02)
    raise MonitorError('mcp_shutdown_timeout')


@contextmanager
def _server(root, argv):
    kernel = jobs._kernel()
    job = kernel.CreateJobObjectW(None, None)
    if not job:
        raise MonitorError('mcp_unavailable')
    process = None
    try:
        # KILL_ON_JOB_CLOSE, no breakaway. Chrome needs multiple descendants.
        limits = jobs._Limits(flags=0x2000)
        if not kernel.SetInformationJobObject(job, 9, c.byref(limits), c.sizeof(limits)):
            raise MonitorError('mcp_unavailable')
        with ExitStack() as pipes:
            process, channel = _spawn(kernel, job, root, argv, pipes)
            member = c.c_int()
            if not kernel.IsProcessInJob(process._handle, job, c.byref(member)) or not member.value:
                raise MonitorError('mcp_unavailable')
            yield channel
            channel.stdin.close()
            _shutdown(kernel, job, process)
    finally:
        closed = kernel.CloseHandle(job)
        if process is not None:
            try:
                if not closed or process.poll(5000) is None:
                    raise MonitorError('mcp_shutdown_timeout')
            finally:
                kernel.CloseHandle(process._handle)


def navigate(proxy, origin, path, preflight):
    try:
        with _workspace() as (root, node, cli, chrome):
            (root / 'target.json').write_text(json.dumps(origin + path), encoding='utf-8')
            argv = stdio._arguments(root, node, cli, proxy, origin, chrome=chrome)
            with _server(root, argv) as channel:
                return stdio._probe(channel, root, origin + path, preflight)
    except (Refusal, dns_lab_windows.lab.LabInputError, VpnError):
        raise MonitorError('mcp_installation_refused') from None
    except (c.ArgumentError, AttributeError, OverflowError, vpn_local_routes.ExportError):
        raise MonitorError('mcp_unavailable') from None

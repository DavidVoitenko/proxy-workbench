"""Scheduled CSV/TSV table writes and allowlisted post-export commands.

Both features are off until the owner creates the corresponding local config
file in the data directory:

- ``export-table-targets.json``: maps a schedule id (or ``"default"``) to
  ``{"path": "/abs/path/proxies.csv", "format": "csv"|"tsv", "fields": [...]}``.
- ``export-commands.json``: maps safe command ids to fixed absolute-path argv
  arrays and optional schedule bindings::

      {
        "commands": {
          "notify": {"argv": ["/usr/local/bin/my-script"], "timeout_s": 30}
        },
        "schedules": {
          "daily-export": "notify"
        }
      }

No network-derived data (proxy addresses, URLs, headers, responses or logins)
is ever placed into command arguments or environment variables.
"""
from __future__ import annotations

from contextlib import contextmanager
import csv
import ctypes
import io
import json
import os
from pathlib import Path
import re
import secrets
import signal
import stat
import subprocess
import threading
import time
from types import SimpleNamespace
from typing import Any

from proxy_workbench.base import local_files, paths, route_policy
from proxy_workbench.base.held import BRIEF, patiently
from . import hook_program, service as export_service

TABLE_CONFIG_FILE = 'export-table-targets.json'
COMMANDS_CONFIG_FILE = 'export-commands.json'
MAX_CONFIG_BYTES = 64 * 1024
MAX_EXPORT_JSON_BYTES = 16 * 1024 * 1024
MAX_ARGV_ITEMS = 32
MAX_OUTPUT_BYTES = 16 * 1024
DEFAULT_TIMEOUT_S = 30
HOOK_DEFAULT_TIMEOUT_S = 10
MAX_TIMEOUT_S = 300
MAX_HOOK_INPUT_BYTES = 4096
HOOK_STOP_CHECK_S = 0.1
HOOK_EVENT_FIELDS = ('published_at', 'scope_candidates', 'checked', 'passed', 'exported')
_DENIED_SCRIPT_SUFFIXES = ('.bat', '.cmd')
_COMMAND_ID = re.compile(r'[A-Za-z0-9._-]{1,64}\Z')
_DEFAULT_TABLE_FIELDS = ('proxy', 'country', 'latency_ms', 'min_target_reliability')
_SAFE_ENV_KEYS = ('PATH', 'HOME', 'LANG', 'LC_ALL', 'SYSTEMROOT', 'TEMP', 'TMP')


class PostExportError(ValueError):
    """Safe machine-readable error without leaking local paths or secrets."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class HookStopped(KeyboardInterrupt):
    """The watcher was told to stop while its command was running."""

    def __init__(self, signum: int):
        super().__init__()
        self.signum = signum


def _load_local_json(path: Path) -> dict[str, Any] | None:
    """Read a bounded, non-symlink, non-world-writable local JSON config file."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    except OSError:
        raise PostExportError('config_unreadable') from None
    if not paths.regular_file(info):
        raise PostExportError('config_not_regular')
    if os.name == 'posix' and (info.st_mode & 0o002):
        raise PostExportError('config_world_writable')
    if os.name == 'posix' and (info.st_uid != os.getuid() or info.st_mode & 0o020):
        raise PostExportError('config_not_private')
    try:
        if hook_program.opened_by_list(path):
            raise PostExportError('config_not_private')
    except OSError:
        raise PostExportError('config_unreadable') from None
    if info.st_size > MAX_CONFIG_BYTES:
        raise PostExportError('config_too_large')
    try:
        flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
        with os.fdopen(os.open(path, flags), 'rb') as stream:
            opened = os.fstat(stream.fileno())
            if not paths.regular_file(opened) or not os.path.samestat(info, opened):
                raise PostExportError('config_not_regular')
            if opened.st_size > MAX_CONFIG_BYTES:
                raise PostExportError('config_too_large')
            raw = stream.read(MAX_CONFIG_BYTES + 1)
            if not paths.unchanged_read(info, opened, os.fstat(stream.fileno()), path.lstat()):
                raise PostExportError('config_unreadable')
    except OSError:
        raise PostExportError('config_unreadable') from None
    if len(raw) > MAX_CONFIG_BYTES:
        raise PostExportError('config_too_large')
    try:
        doc = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
    except (UnicodeError, ValueError, RecursionError):
        raise PostExportError('config_invalid_json') from None
    if type(doc) is not dict:
        raise PostExportError('config_invalid_schema')
    return doc


def _validate_target_path(value: Any) -> Path:
    if type(value) is not str or not value or '\x00' in value:
        raise PostExportError('table_invalid_path')
    target = Path(value)
    if not target.is_absolute():
        raise PostExportError('table_invalid_path')
    try:
        target = local_files.local_path(target)
    except OSError:
        raise PostExportError('table_parent_missing') from None
    except ValueError:
        raise PostExportError('table_invalid_parent') from None
    try:
        existing = target.lstat()
    except FileNotFoundError:
        return target
    except OSError:
        raise PostExportError('table_invalid_path') from None
    if not paths.regular_file(existing):
        raise PostExportError('table_invalid_path')
    return target


def _render_table(rows, fmt: str, fields: tuple[str, ...]) -> str:
    if fmt == 'csv':
        return export_service.render_csv(rows, fields)
    if fmt == 'tsv':
        buf = io.StringIO(newline='')
        writer = csv.writer(buf, delimiter='\t')
        writer.writerow(fields)
        for row in rows:
            redacted = export_service.redact_row(row)
            writer.writerow(export_service._flat(redacted, [name if name in export_service.ROW_FIELDS else None for name in fields]))
        return buf.getvalue()
    raise PostExportError('table_invalid_format')


def _read_export_rows(export_dir: Path, generation: str | None, *, required=False) -> list[dict[str, Any]]:
    try:
        if generation is not None and not export_service.valid_generation_name(generation):
            raise ValueError
        folder = export_dir / 'generations' / generation if generation else export_dir
        json_path = local_files.local_path(folder / 'ranked.json')
        # Standalone list exports have no generation manifest.
        if not os.path.lexists(json_path) and not os.path.lexists(folder / 'status.json'):
            json_path = json_path.with_name('proxies.json')
        before = json_path.lstat()
        if not paths.regular_file(before) or before.st_size > MAX_EXPORT_JSON_BYTES:
            raise ValueError
        flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
        with os.fdopen(os.open(json_path, flags), 'rb') as stream:
            info = os.fstat(stream.fileno())
            if not paths.regular_file(info) or not os.path.samestat(before, info):
                raise ValueError
            raw = stream.read(MAX_EXPORT_JSON_BYTES + 1)
            if not paths.unchanged_read(before, info, os.fstat(stream.fileno()), json_path.lstat()):
                raise ValueError
        data = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
        if not isinstance(data, list) or any(not isinstance(row, dict) for row in data):
            raise ValueError
        return data
    except (OSError, ValueError, RecursionError):
        if required:
            raise PostExportError('table_invalid_export') from None
        return []


def write_table_for_schedule(data: Path, *, schedule_id: str | None, export_dir: Path,
                             generation: str | None = None, exported: int | None = None) -> Path | None:
    """Write a formula-safe CSV/TSV table if configured for this schedule or default."""
    config = _load_local_json(Path(data) / TABLE_CONFIG_FILE)
    if not config:
        return None
    entry = None
    if schedule_id and schedule_id in config:
        entry = config[schedule_id]
    elif 'default' in config:
        entry = config['default']
    if entry is None:
        return None
    if type(entry) is not dict or entry.keys() - {'path', 'format', 'fields'}:
        raise PostExportError('table_invalid_schema')
    target = _validate_target_path(entry.get('path'))
    if 'format' in entry:
        raw_fmt = entry['format']
        if type(raw_fmt) is not str:
            raise PostExportError('table_invalid_format')
        fmt = raw_fmt.lower()
    else:
        fmt = 'csv'
    if fmt not in ('csv', 'tsv'):
        raise PostExportError('table_invalid_format')
    raw_fields = entry.get('fields')
    if raw_fields is None:
        fields = _DEFAULT_TABLE_FIELDS
    else:
        if (type(raw_fields) is not list or not raw_fields
                or any(item not in export_service.ROW_FIELDS for item in raw_fields)
                or len(set(raw_fields)) != len(raw_fields)):
            raise PostExportError('table_invalid_fields')
        fields = tuple(raw_fields)
    rows = _read_export_rows(Path(export_dir), generation, required=True)
    if exported is not None and len(rows) != exported:
        raise PostExportError('table_invalid_export')
    try:
        content = _render_table(rows, fmt, fields).encode('utf-8')
    except (ValueError, TypeError, RecursionError, export_service.ExportError):
        raise PostExportError('table_invalid_export') from None
    temp = target.with_name(f'.{target.name}.{secrets.token_hex(8)}.tmp')
    try:
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0)
        descriptor = os.open(temp, flags, 0o600)
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(content)
        patiently(lambda: os.replace(temp, target), BRIEF)
    except OSError:
        try:
            temp.unlink()
        except OSError:
            pass
        raise PostExportError('table_write_failed') from None
    return target


def _validate_command_entry(command_id: str, config: dict[str, Any],
                            *, default_timeout_s: int = DEFAULT_TIMEOUT_S) -> tuple[list[str], int]:
    if type(command_id) is not str or not _COMMAND_ID.fullmatch(command_id):
        raise PostExportError('command_invalid_id')
    commands = config.get('commands')
    if type(commands) is not dict or command_id not in commands:
        raise PostExportError('command_not_allowed')
    entry = commands[command_id]
    if type(entry) is not dict or entry.keys() - {'argv', 'timeout_s'}:
        raise PostExportError('command_invalid_schema')
    argv = entry.get('argv')
    if (type(argv) is not list or not 1 <= len(argv) <= MAX_ARGV_ITEMS
            or any(type(arg) is not str or not arg or '\x00' in arg for arg in argv)):
        raise PostExportError('command_invalid_argv')
    if not Path(argv[0]).is_absolute():
        raise PostExportError('command_relative_executable')
    timeout_s = entry.get('timeout_s', default_timeout_s)
    if type(timeout_s) is not int or not 1 <= timeout_s <= MAX_TIMEOUT_S:
        raise PostExportError('command_invalid_timeout')
    return list(argv), timeout_s


def _suffix_lower(path: Path) -> str:
    return Path(path.name.rstrip(' .')).suffix.lower()


def _open_to_others(path: Path) -> bool:
    try:
        return hook_program.others_can_replace(path)
    except (OSError, ValueError):
        return True


def _validate_hook_executable(raw: str) -> Path:
    """Require a real executable that no other account can replace; reject .bat and .cmd."""
    exe = Path(raw)
    if _suffix_lower(exe) in _DENIED_SCRIPT_SUFFIXES:
        raise PostExportError('command_not_executable')
    if os.name == 'nt' and (not paths.windows_local_path(exe) or _suffix_lower(exe) != '.exe'):
        raise PostExportError('command_not_executable')
    try:
        resolved = exe.resolve(strict=True)
        info = resolved.stat()
    except (OSError, RuntimeError):  # Python before 3.13 reports a link loop as RuntimeError.
        raise PostExportError('command_not_executable') from None
    if _suffix_lower(resolved) in _DENIED_SCRIPT_SUFFIXES or not stat.S_ISREG(info.st_mode):
        raise PostExportError('command_not_executable')
    if os.name == 'nt':
        if _suffix_lower(resolved) != '.exe':
            raise PostExportError('command_not_executable')
        try:
            with resolved.open('rb') as stream:
                if stream.read(2) != b'MZ':
                    raise PostExportError('command_not_executable')
        except OSError:
            raise PostExportError('command_not_executable') from None
    else:
        if not (os.access(resolved, os.X_OK) and (info.st_mode & 0o111)):
            raise PostExportError('command_not_executable')
    if _open_to_others(exe):
        raise PostExportError('command_not_private')
    return exe


def _hook_env() -> dict[str, str]:
    """Minimal environment for --on-export hooks: never pass export metadata or secrets."""
    return {key: os.environ[key] for key in _SAFE_ENV_KEYS if key in os.environ}


def _hook_payload(event: dict[str, Any]) -> bytes:
    """Serialize only the five fixed numeric summary fields for hook stdin."""
    if not isinstance(event, dict):
        raise PostExportError('command_invalid_event')
    published_at = event.get('published_at')
    if type(published_at) not in (int, float) or not 0 < published_at < 8.64e12:
        raise PostExportError('command_invalid_event')
    payload: dict[str, int | float] = {'published_at': published_at}
    for name in HOOK_EVENT_FIELDS[1:]:
        value = event.get(name)
        if type(value) is not int or not 0 <= value < 2**53:
            raise PostExportError('command_invalid_event')
        payload[name] = value
    raw = json.dumps(payload).encode('ascii')
    if len(raw) > MAX_HOOK_INPUT_BYTES:
        raise PostExportError('command_invalid_event')
    return raw


def validate_hook_command(data: Path, command_id: str) -> tuple[list[str], int]:
    """Load and validate an --on-export hook command (10 s default timeout)."""
    if os.name == 'nt' and ctypes.sizeof(ctypes.c_void_p) != 8:
        raise PostExportError('command_unsupported_platform')
    config = _load_local_json(Path(data) / COMMANDS_CONFIG_FILE)
    if config is None:
        raise PostExportError('command_not_allowed')
    # Whoever can edit the list chooses what runs. macOS and Linux answer this
    # while the file is read, Windows needs its access lists.
    if os.name == 'nt' and _open_to_others(Path(data).absolute() / COMMANDS_CONFIG_FILE):
        raise PostExportError('config_not_private')
    argv, timeout_s = _validate_command_entry(command_id, config, default_timeout_s=HOOK_DEFAULT_TIMEOUT_S)
    try:
        for arg in argv:
            os.fsencode(arg)
    except UnicodeError:
        raise PostExportError('command_invalid_argv') from None
    _validate_hook_executable(argv[0])
    return argv, timeout_s


@contextmanager
def _stop_signals():
    """Note a request to stop instead of dying with the command still running.

    The command has its own session, so Ctrl+C in the terminal, SIGTERM from a
    service manager and SIGHUP from a closed terminal reach only the watcher.
    Ignored signals (nohup) and handlers of other code stay as they are.
    """
    stop = SimpleNamespace(signum=None)
    previous = {}

    def note(signum, _frame):
        stop.signum = signum

    try:
        if threading.current_thread() is threading.main_thread():
            for signum in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
                handler = signal.getsignal(signum)
                if handler in (signal.SIG_DFL, signal.default_int_handler):
                    previous[signum] = handler
                    signal.signal(signum, note)
        yield stop
    finally:
        for signum, handler in previous.items():
            signal.signal(signum, handler)
    if stop.signum is not None:
        raise HookStopped(stop.signum)


def _kill_posix_group(proc: subprocess.Popen[bytes]) -> None:
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass
    try:
        proc.wait(timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        pass


def _run_hook_posix(argv: list[str], payload: bytes, env: dict[str, str],
                    timeout_s: int | float) -> tuple[str, int | None]:
    """Run in a new session and kill its process group on exit, timeout or a request to stop.

    Note: a descendant that starts its own session (setsid) can escape killpg.
    """
    with _stop_signals() as stop:
        deadline = time.monotonic() + timeout_s
        try:
            proc = subprocess.Popen(
                argv,
                shell=False,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                env=env,
                start_new_session=True,
                close_fds=True,
            )
        except (OSError, ValueError, subprocess.SubprocessError):
            return 'failed', None
        try:
            # The summary is far smaller than a pipe buffer, so this cannot block.
            try:
                assert proc.stdin is not None
                proc.stdin.write(payload)
                proc.stdin.close()
            except OSError:
                pass  # The command may exit without reading its input.
            while stop.signum is None:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                try:
                    returncode = proc.wait(timeout=min(HOOK_STOP_CHECK_S, remaining))
                except subprocess.TimeoutExpired:
                    continue
                return ('ok' if returncode == 0 else 'nonzero'), returncode
            return 'timeout', None  # A request to stop replaces this result on the way out.
        finally:
            _kill_posix_group(proc)


def _run_hook_windows(argv: list[str], payload: bytes, env: dict[str, str],
                      timeout_s: int | float) -> tuple[str, int | None]:
    """Assign the hook atomically at creation to a kill-on-close Job Object (no active limit)."""
    from contextlib import ExitStack
    from ctypes import wintypes as w
    import msvcrt

    if ctypes.sizeof(ctypes.c_void_p) != 8:
        return 'failed', None

    ptr = ctypes.c_void_p
    dword = ctypes.c_uint32
    size_t = ctypes.c_size_t
    job_list_attr = 0x2000D
    handle_list_attr = 0x20002
    kill_on_job_close = 0x2000
    extended_limit_info = 9
    startf_usestdhandles = 0x100
    # CREATE_NO_WINDOW | EXTENDED_STARTUPINFO_PRESENT | CREATE_UNICODE_ENVIRONMENT
    creation_flags = 0x08080400
    wait_timeout = 258
    wait_object_0 = 0

    class _Limits(ctypes.Structure):
        _fields_ = [
            ('times', ctypes.c_int64 * 2), ('flags', dword), ('working_set', size_t * 2),
            ('active', dword), ('affinity', size_t), ('priority', dword), ('scheduling', dword),
            ('io', ctypes.c_uint64 * 6), ('memory', size_t * 4),
        ]

    class _Startup(ctypes.Structure):
        _fields_ = [
            ('size', dword), ('strings', ptr * 3), ('window', dword * 7),
            ('flags', dword), ('show', ctypes.c_uint16), ('reserved', ctypes.c_uint16),
            ('buffer', ptr), ('stdin', ptr), ('stdout', ptr), ('stderr', ptr),
            ('attributes', ptr),
        ]

    class _Process(ctypes.Structure):
        _fields_ = [('process', ptr), ('thread', ptr), ('pid', dword), ('tid', dword)]

    kernel = ctypes.WinDLL('kernel32.dll', winmode=0x800)

    def bind(name, result, *args):
        fn = getattr(kernel, name)
        fn.restype, fn.argtypes = result, args

    bind('CreateJobObjectW', ptr, ptr, ptr)
    bind('SetInformationJobObject', ctypes.c_int, ptr, ctypes.c_int, ptr, dword)
    bind('InitializeProcThreadAttributeList', ctypes.c_int, ptr, dword, dword, ptr)
    bind('UpdateProcThreadAttribute', ctypes.c_int, ptr, dword, size_t, ptr, size_t, ptr, ptr)
    bind('DeleteProcThreadAttributeList', None, ptr)
    bind('CreateProcessW', ctypes.c_int, ctypes.c_wchar_p, ctypes.c_wchar_p, ptr, ptr,
         ctypes.c_int, dword, ptr, ctypes.c_wchar_p, ptr, ptr)
    bind('IsProcessInJob', ctypes.c_int, ptr, ptr, ptr)
    bind('WaitForSingleObject', dword, ptr, dword)
    bind('GetExitCodeProcess', ctypes.c_int, ptr, ptr)
    bind('CloseHandle', ctypes.c_int, ptr)

    job = kernel.CreateJobObjectW(None, None)
    if not job:
        return 'failed', None
    job_open = True
    proc_handle = None
    try:
        # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE only (no active-process limit).
        limits = _Limits(flags=kill_on_job_close)
        if not kernel.SetInformationJobObject(job, extended_limit_info, ctypes.byref(limits), ctypes.sizeof(limits)):
            return 'failed', None

        env_text = '\0'.join(f'{key}={value}' for key, value in sorted(env.items())) + '\0'
        if not env:
            env_text = '\0'
        env_block = ctypes.create_unicode_buffer(env_text)
        cmdline = ctypes.create_unicode_buffer(subprocess.list2cmdline(argv))
        info = _Process()

        with ExitStack() as pipes:
            reader, writer = os.pipe()
            pipes.callback(os.close, writer)
            with os.fdopen(reader, 'rb'), open(os.devnull, 'wb') as sink:
                inp = msvcrt.get_osfhandle(reader)
                out = msvcrt.get_osfhandle(sink.fileno())
                os.set_handle_inheritable(inp, True)
                os.set_handle_inheritable(out, True)
                attr_size = size_t()
                kernel.InitializeProcThreadAttributeList(None, 2, 0, ctypes.byref(attr_size))
                if not 0 < attr_size.value <= 65536:
                    return 'failed', None
                attrs = ctypes.create_string_buffer(attr_size.value)
                if not kernel.InitializeProcThreadAttributeList(attrs, 2, 0, ctypes.byref(attr_size)):
                    return 'failed', None
                try:
                    handles = (ptr * 2)(inp, out)
                    jobs = (ptr * 1)(job)
                    if not (kernel.UpdateProcThreadAttribute(
                                attrs, 0, job_list_attr, jobs, ctypes.sizeof(jobs), None, None)
                            and kernel.UpdateProcThreadAttribute(
                                attrs, 0, handle_list_attr, handles, ctypes.sizeof(handles), None, None)):
                        return 'failed', None
                    startup = _Startup(
                        size=ctypes.sizeof(_Startup),
                        flags=startf_usestdhandles,
                        stdin=inp,
                        stdout=out,
                        stderr=out,
                        attributes=ctypes.addressof(attrs),
                    )
                    if not kernel.CreateProcessW(
                        argv[0], cmdline, None, None, True, creation_flags,
                        env_block, None, ctypes.byref(startup), ctypes.byref(info),
                    ):
                        return 'failed', None
                finally:
                    kernel.DeleteProcThreadAttributeList(attrs)
            kernel.CloseHandle(info.thread)
            proc_handle = info.process
            member = ctypes.c_int()
            if not kernel.IsProcessInJob(proc_handle, job, ctypes.byref(member)) or not member.value:
                job_open = False
                kernel.CloseHandle(job)
                kernel.WaitForSingleObject(proc_handle, 5000)
                return 'failed', None
            offset = 0
            while offset < len(payload):
                try:
                    written = os.write(writer, payload[offset:])
                except OSError:
                    break
                if written <= 0:
                    break
                offset += written

        deadline = time.monotonic() + timeout_s
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                job_open = False
                kernel.CloseHandle(job)
                kernel.WaitForSingleObject(proc_handle, 5000)
                return 'timeout', None
            slice_ms = max(1, min(100, int(remaining * 1000)))
            status = kernel.WaitForSingleObject(proc_handle, slice_ms)
            if status == wait_object_0:
                code = w.DWORD()
                if not kernel.GetExitCodeProcess(proc_handle, ctypes.byref(code)):
                    return 'failed', None
                return ('ok' if code.value == 0 else 'nonzero'), int(code.value)
            if status != wait_timeout:
                job_open = False
                kernel.CloseHandle(job)
                kernel.WaitForSingleObject(proc_handle, 5000)
                return 'failed', None
    except BaseException:
        if job_open:
            job_open = False
            kernel.CloseHandle(job)
        if proc_handle is not None:
            kernel.WaitForSingleObject(proc_handle, 5000)
        raise
    finally:
        if job_open:
            kernel.CloseHandle(job)
        if proc_handle is not None:
            kernel.CloseHandle(proc_handle)


def run_hook_command(data: Path, command_id: str, event: dict[str, Any]) -> dict[str, Any]:
    """Run one allowlisted --on-export hook with JSON on stdin and tree cleanup."""
    argv, timeout_s = validate_hook_command(data, command_id)
    payload = _hook_payload(event)
    env = _hook_env()
    try:
        runner = _run_hook_windows if os.name == 'nt' else _run_hook_posix
        status, returncode = runner(argv, payload, env, timeout_s)
    except OSError:
        return {'command': command_id, 'status': 'failed', 'returncode': None}
    return {'command': command_id, 'status': status, 'returncode': returncode}


def _clean_env(export_dir: Path, generation: str | None, exported: int | None,
               csv_path: Path | None, table_path: Path | None) -> dict[str, str]:
    """Pass only fixed local metadata to allowlisted commands (never network data)."""
    env = {key: os.environ[key] for key in _SAFE_ENV_KEYS if key in os.environ}
    env['PROXY_WORKBENCH_EXPORT_DIR'] = str(export_dir)
    if generation:
        env['PROXY_WORKBENCH_EXPORT_GENERATION'] = str(generation)
    if isinstance(exported, int) and not isinstance(exported, bool) and exported >= 0:
        env['PROXY_WORKBENCH_EXPORT_COUNT'] = str(exported)
    if csv_path is not None:
        env['PROXY_WORKBENCH_EXPORT_CSV'] = str(csv_path)
    if table_path is not None:
        env['PROXY_WORKBENCH_EXPORT_TABLE'] = str(table_path)
    return env


def _read_ready(fd):
    # Windows 3.11 cannot set a pipe to nonblocking mode.
    if os.name == 'nt':
        import _winapi
        import msvcrt
        try:
            available, _ = _winapi.PeekNamedPipe(msvcrt.get_osfhandle(fd), 0)
        except BrokenPipeError:
            return b''
        if not available:
            return None
    try:
        return os.read(fd, MAX_OUTPUT_BYTES)
    except BlockingIOError:
        return None


def _wait_command(proc, timeout_s):
    """Drain both pipes until exit. A descendant can keep either write end open."""
    deadline = time.monotonic() + timeout_s
    pipes = {proc.stdout.fileno(): 0, proc.stderr.fileno(): 1}
    counts = [0, 0]
    if os.name != 'nt':
        for fd in pipes:
            os.set_blocking(fd, False)
    while True:
        finished = proc.poll() is not None
        progress = False
        for fd, index in list(pipes.items()):
            chunk = _read_ready(fd)
            if chunk:
                counts[index] = min(MAX_OUTPUT_BYTES, counts[index] + len(chunk))
                progress = True
            if chunk == b'' or finished and (not chunk or counts[index] == MAX_OUTPUT_BYTES):
                del pipes[fd]
        if finished and not pipes:
            return counts
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise subprocess.TimeoutExpired(proc.args, timeout_s)
        if not progress:
            time.sleep(min(0.01, remaining))


def run_allowed_command(data: Path, command_id: str, *, export_dir: Path,
                        generation: str | None = None, exported: int | None = None,
                        csv_path: Path | None = None, table_path: Path | None = None) -> dict[str, Any]:
    """Execute one allowlisted command without shell or network-derived arguments."""
    config = _load_local_json(Path(data) / COMMANDS_CONFIG_FILE)
    if config is None:
        raise PostExportError('command_not_allowed')
    argv, timeout_s = _validate_command_entry(command_id, config)
    env = _clean_env(Path(export_dir), generation, exported, csv_path, table_path)
    try:
        proc = subprocess.Popen(
            argv,
            shell=False,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )
    except OSError:
        return {'command': command_id, 'status': 'failed', 'returncode': None}
    try:
        stdout_len, stderr_len = _wait_command(proc, timeout_s)
        returncode = proc.returncode
    except subprocess.TimeoutExpired:
        return {'command': command_id, 'status': 'timeout', 'returncode': None}
    except OSError:
        return {'command': command_id, 'status': 'failed', 'returncode': None}
    finally:
        proc.stdout.close()
        proc.stderr.close()
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)
    return {
        'command': command_id,
        'status': 'ok' if returncode == 0 else 'nonzero',
        'returncode': returncode,
        'stdout_bytes': stdout_len,
        'stderr_bytes': stderr_len,
    }


def after_scheduled_export(data: Path, *, schedule_id: str | None, export_dir: Path,
                           result: dict[str, Any]) -> dict[str, Any]:
    """Run optional table write and allowlisted post-export command after a scheduled export."""
    summary: dict[str, Any] = {}
    generation = result.get('generation') if isinstance(result.get('generation'), str) else None
    exported = result.get('exported') if type(result.get('exported')) is int else None
    table_path: Path | None = None
    try:
        table_path = write_table_for_schedule(
            data, schedule_id=schedule_id, export_dir=export_dir, generation=generation, exported=exported,
        )
        if table_path is not None:
            summary['table_status'] = 'written'
    except PostExportError as exc:
        summary['table_status'] = exc.code

    try:
        cmd_config = _load_local_json(Path(data) / COMMANDS_CONFIG_FILE)
    except PostExportError as exc:
        summary['command_status'] = exc.code
        return summary
    if not cmd_config:
        return summary
    schedules = cmd_config.get('schedules')
    command_id = schedules.get(schedule_id) if isinstance(schedules, dict) and schedule_id else None
    if command_id is None and isinstance(schedules, dict):
        command_id = schedules.get('default')
    if command_id is None:
        return summary
    csv_candidate = (Path(export_dir) / 'generations' / generation / 'ranked.csv') if generation else None
    csv_path = csv_candidate if csv_candidate and not csv_candidate.is_symlink() and csv_candidate.is_file() else None
    try:
        outcome = run_allowed_command(
            data, command_id, export_dir=export_dir, generation=generation,
            exported=exported, csv_path=csv_path, table_path=table_path,
        )
        summary['command_status'] = outcome['status']
        summary['command_returncode'] = outcome['returncode']
    except PostExportError as exc:
        summary['command_status'] = exc.code
    return summary

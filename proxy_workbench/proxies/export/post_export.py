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

import csv
import io
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import threading
from typing import Any

from proxy_workbench.base import route_policy
from . import service as export_service

TABLE_CONFIG_FILE = 'export-table-targets.json'
COMMANDS_CONFIG_FILE = 'export-commands.json'
MAX_CONFIG_BYTES = 64 * 1024
MAX_EXPORT_JSON_BYTES = 16 * 1024 * 1024
MAX_ARGV_ITEMS = 32
MAX_OUTPUT_BYTES = 16 * 1024
DEFAULT_TIMEOUT_S = 30
MAX_TIMEOUT_S = 300
_COMMAND_ID = re.compile(r'[A-Za-z0-9._-]{1,64}\Z')
_DEFAULT_TABLE_FIELDS = ('proxy', 'country', 'latency_ms', 'min_target_reliability')
_SAFE_ENV_KEYS = ('PATH', 'HOME', 'LANG', 'LC_ALL', 'SYSTEMROOT', 'TEMP', 'TMP')


class PostExportError(ValueError):
    """Safe machine-readable error without leaking local paths or secrets."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _is_reparse(info: os.stat_result) -> bool:
    return bool(getattr(info, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0))


def _load_local_json(path: Path) -> dict[str, Any] | None:
    """Read a bounded, non-symlink, non-world-writable local JSON config file."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    except OSError:
        raise PostExportError('config_unreadable') from None
    if stat.S_ISLNK(info.st_mode) or _is_reparse(info) or not stat.S_ISREG(info.st_mode):
        raise PostExportError('config_not_regular')
    if os.name == 'posix' and (info.st_mode & 0o002):
        raise PostExportError('config_world_writable')
    if info.st_size > MAX_CONFIG_BYTES:
        raise PostExportError('config_too_large')
    try:
        flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0)
        with os.fdopen(os.open(path, flags), 'rb') as stream:
            opened = os.fstat(stream.fileno())
            if not stat.S_ISREG(opened.st_mode) or not os.path.samestat(info, opened):
                raise PostExportError('config_not_regular')
            if os.name == 'posix' and (opened.st_mode & 0o002):
                raise PostExportError('config_world_writable')
            if opened.st_size > MAX_CONFIG_BYTES:
                raise PostExportError('config_too_large')
            raw = stream.read(MAX_CONFIG_BYTES + 1)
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
    parent = target.parent
    try:
        parent_info = parent.lstat()
    except OSError:
        raise PostExportError('table_parent_missing') from None
    if not stat.S_ISDIR(parent_info.st_mode) or stat.S_ISLNK(parent_info.st_mode) or _is_reparse(parent_info):
        raise PostExportError('table_invalid_parent')
    try:
        existing = target.lstat()
    except FileNotFoundError:
        return target
    except OSError:
        raise PostExportError('table_invalid_path') from None
    if stat.S_ISLNK(existing.st_mode) or _is_reparse(existing) or not stat.S_ISREG(existing.st_mode):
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


def _read_export_rows(export_dir: Path, generation: str | None) -> list[dict[str, Any]]:
    if generation is not None and not export_service.valid_generation_name(generation):
        return []
    if generation:
        generations_dir = export_dir / 'generations'
        folder = generations_dir / generation
        try:
            for check_dir in (generations_dir, folder):
                dinfo = check_dir.lstat()
                if not stat.S_ISDIR(dinfo.st_mode) or stat.S_ISLNK(dinfo.st_mode) or _is_reparse(dinfo):
                    return []
        except OSError:
            return []
    else:
        folder = export_dir
    json_path = folder / 'proxies.json'
    # Windows lacks O_NOFOLLOW; check lstat and samestat so symlinks and reparse points are refused.
    try:
        linfo = json_path.lstat()
    except OSError:
        return []
    if (not stat.S_ISREG(linfo.st_mode) or stat.S_ISLNK(linfo.st_mode)
            or _is_reparse(linfo) or linfo.st_size > MAX_EXPORT_JSON_BYTES):
        return []
    flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0)
    try:
        with os.fdopen(os.open(json_path, flags), 'rb') as stream:
            info = os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or not os.path.samestat(linfo, info)
                    or info.st_size > MAX_EXPORT_JSON_BYTES):
                return []
            raw = stream.read(MAX_EXPORT_JSON_BYTES + 1)
    except OSError:
        return []
    if len(raw) > MAX_EXPORT_JSON_BYTES:
        return []
    try:
        data = json.loads(raw.decode('utf-8'))
    except (UnicodeError, ValueError, RecursionError):
        return []
    return [row for row in data if isinstance(row, dict)] if isinstance(data, list) else []


def write_table_for_schedule(data: Path, *, schedule_id: str | None, export_dir: Path,
                             generation: str | None = None) -> Path | None:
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
        if type(raw_fields) is not list or not raw_fields or any(type(item) is not str for item in raw_fields):
            raise PostExportError('table_invalid_fields')
        fields = tuple(raw_fields)
    rows = _read_export_rows(Path(export_dir), generation)
    content = _render_table(rows, fmt, fields)
    temp = target.with_name(f'.{target.name}.{secrets.token_hex(8)}.tmp')
    try:
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0)
        descriptor = os.open(temp, flags, 0o600)
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(content.encode('utf-8'))
        os.replace(temp, target)
    except OSError:
        try:
            temp.unlink()
        except OSError:
            pass
        raise PostExportError('table_write_failed') from None
    return target


def _validate_command_entry(command_id: str, config: dict[str, Any]) -> tuple[list[str], int]:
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
    timeout_s = entry.get('timeout_s', DEFAULT_TIMEOUT_S)
    if type(timeout_s) is not int or not 1 <= timeout_s <= MAX_TIMEOUT_S:
        raise PostExportError('command_invalid_timeout')
    return list(argv), timeout_s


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


def _drain_pipe(pipe, result: list[int]) -> None:
    total = 0
    try:
        while True:
            chunk = pipe.read(4096)
            if not chunk:
                break
            if total < MAX_OUTPUT_BYTES:
                total = min(MAX_OUTPUT_BYTES, total + len(chunk))
    except OSError:
        pass
    finally:
        result[0] = total
        try:
            pipe.close()
        except OSError:
            pass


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
    stdout_len, stderr_len = [0], [0]
    t_out = threading.Thread(target=_drain_pipe, args=(proc.stdout, stdout_len), daemon=True)
    t_err = threading.Thread(target=_drain_pipe, args=(proc.stderr, stderr_len), daemon=True)
    t_out.start()
    t_err.start()
    try:
        returncode = proc.wait(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        proc.kill()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass
        t_out.join(timeout=1)
        t_err.join(timeout=1)
        return {'command': command_id, 'status': 'timeout', 'returncode': None}
    t_out.join(timeout=5)
    t_err.join(timeout=5)
    return {
        'command': command_id,
        'status': 'ok' if returncode == 0 else 'nonzero',
        'returncode': returncode,
        'stdout_bytes': stdout_len[0],
        'stderr_bytes': stderr_len[0],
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
            data, schedule_id=schedule_id, export_dir=export_dir, generation=generation,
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
    csv_candidate = (Path(export_dir) / 'generations' / generation / 'proxies.csv') if generation else None
    csv_path = csv_candidate if csv_candidate is not None and csv_candidate.is_file() else None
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

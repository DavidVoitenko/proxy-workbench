"""Compare a fresh observation to the exact preview and journal one change at a time."""
from __future__ import annotations

from contextlib import ExitStack
import json
import os
import re

from proxy_workbench.base import maintenance
from proxy_workbench.base.file_vault import _sync_directory
from proxy_workbench.network.dns import system_apply
from proxy_workbench.unblock.nodes.model import UnblockError

from . import antivirus
from .findings import ERRORS, Report, digest, local_dns
from .host import run
from .profiles import docker

_MAX = 64
_LOCKS = ('system-proxy', 'system-dns')


def _protected(host, busy):
    if host.stopped():
        raise UnblockError('cancelled')
    if busy():
        return True
    base = host.directory.parent
    journals = [base / name / (name + '-recovery.json') for name in _LOCKS]
    if host.runner is run and os.name == 'posix':
        journals.append(system_apply.admin_dir() / 'system-dns-recovery.json')
    return any(os.path.lexists(path) for path in journals)


def inspect(host, busy=lambda: False):
    def before_write():
        if _protected(host, busy):
            raise UnblockError('settings_changed')

    report = Report(before_write)
    if host.platform == 'win32':
        from . import windows
        try:
            windows.inspect(host, report)
        except ERRORS:
            report.blocked = 'unknown'
            report.add('proxy', 'unknown')
    elif host.platform in ('darwin', 'linux'):
        from . import unix
        unix.inspect(host, report)
    else:
        report.blocked = 'unknown'
    report.check('env', lambda: report.environment(host.environ))
    report.check('docker', lambda: docker(host, report))
    if _protected(host, busy):
        report.blocked = 'protected'
    return report


def _valid(record, key):
    if (type(record) is not dict or set(record) != {'kind', 'scope', 'before', 'after', 'patch'}
            or not re.fullmatch('[a-f0-9]{64}', key) or record['scope'] != key):
        return False
    kind, old, new = record['kind'], record['before'], record['after']
    if kind == 'wsl':
        patch = record['patch']
        return (all(type(v) is str and re.fullmatch('[a-f0-9]{64}', v) for v in (old, new)) and old != new
                and type(patch) is list and len(patch) == 4 and type(patch[0]) is list and len(patch[0]) <= 2
                and all(type(item) is list and len(item) == 3 and type(item[0]) is int and type(item[1]) is int
                        and type(item[2]) is str and item[2].lower() == 'false' for item in patch[0])
                and type(patch[1]) is int and type(patch[2]) is int and patch[1] >= 0 and patch[2] >= 0
                and type(patch[3]) is bool)
    if record['patch'] is not None:
        return False
    if kind in ('proxy', 'pac'):
        return (old is True and new is False or
                old == ('manual' if kind == 'proxy' else 'auto') and new == 'none')
    if kind == 'docker':
        return old is None and type(new) is int and 1 <= new <= 65535
    if kind == 'dns':
        if new == ['no', '']:
            return (type(old) is list and len(old) == 2 and old[0] in ('yes', 'no') and type(old[1]) is str and
                    len(old[1]) < 256 and all(local_dns(ip) and ':' not in ip for ip in old[1].split(',')))
        return (type(old) is str and local_dns(old) and new == '' or
                type(old) is list and 0 < len(old) <= 16 and new == [] and
                all(type(ip) is str and local_dns(ip) for ip in old))
    return False


def _saved(host):
    from proxy_workbench.integrations.dev import tool_files

    previous = tool_files.read(host.directory / 'undo.json')
    text, mode = previous
    if text is None:
        return previous, {}
    if len(text) > 65536 or os.name == 'posix' and mode & 0o077:
        raise ValueError
    saved = json.loads(text)
    if (type(saved) is not dict or len(saved) > _MAX or not all(_valid(v, k) for k, v in saved.items())
            or text != json.dumps(saved, sort_keys=True)):
        raise ValueError
    return previous, saved


def _save(host, previous, saved):
    from proxy_workbench.integrations.dev import tool_files

    path = host.directory / 'undo.json'
    text = json.dumps(saved, sort_keys=True) if saved else None
    if len(saved) > _MAX or text and len(text) > 65536:
        raise ValueError
    tool_files.write(path, previous, text)
    _sync_directory(path.parent)
    fresh, found = _saved(host)
    if found != saved:
        raise ValueError
    return fresh


def _choices(report, saved):
    choices = {}
    for row in report.rows:
        key = row.get('id')
        if not key or report.blocked:
            continue
        item = report.controls[key]
        record = saved.get(key)
        if record:
            if record['kind'] != item.kind or not any(digest(item.value) == digest(record[k]) for k in ('before', 'after')):
                continue
            action = 'undo' if digest(item.value) == digest(record['after']) else 'clear'
        elif item.allowed and item.value != item.target and _valid(item.record(), key):
            action, record = 'apply', item.record()
        else:
            continue
        row.update(id=key, change=action)
        choices[key] = (action, digest([record, row]))
    return choices


def review(host, busy=lambda: False):
    report = inspect(host, busy)
    try:
        _, saved = _saved(host)
    except ERRORS:
        saved = {}
        report.blocked = 'storage'
    choices = _choices(report, saved)
    for row in report.rows:
        if 'change' not in row:
            row.pop('id', None)
    result = dict(rows=report.rows, blocked=report.blocked, conflicts=len(saved.keys() - choices.keys()))
    brands = report.antivirus if host.platform == 'win32' else antivirus.detect(host)
    if brands:
        result['antivirus'] = antivirus.guidance(host.platform, brands)
    return result, (host.port, choices)


def _lock(stack, path):
    from proxy_workbench.integrations.dev import tool_files

    path = tool_files.safe_path(path, create=True)
    info = path.parent.stat()
    if os.name == 'posix' and (info.st_uid != os.getuid() or info.st_mode & 0o022):
        raise ValueError
    if path.is_symlink() or path.exists() and not path.is_file():
        raise ValueError
    stack.enter_context(maintenance.exclusive_lock(path))


def change(host, plan, selected, *, undo, confirmed, busy=lambda: False):
    if confirmed is not True:
        raise UnblockError('confirm_required')
    port, choices = plan
    if (type(undo) is not bool or host.port != port or type(selected) is not list or not 1 <= len(selected) <= _MAX
            or not all(type(k) is str and k in choices and (choices[k][0] != 'apply') == undo for k in selected)
            or len(selected) != len(set(selected))):
        raise UnblockError('invalid_request')
    try:
        with ExitStack() as stack:
            _lock(stack, host.directory / 'repair.lock')
            for name in _LOCKS:
                _lock(stack, host.directory.parent / name / (name + '.lock'))
            previous, saved = _saved(host)
            report = inspect(host, busy)
            fresh = _choices(report, saved)
            for key in selected:
                if fresh.get(key) != choices[key]:
                    raise UnblockError('settings_changed')
            for key in selected:
                if fresh.get(key) != choices[key] or _protected(host, busy):
                    raise UnblockError('settings_changed')
                item = report.controls[key]
                if not undo:
                    saved[key] = item.record()
                    previous = _save(host, previous, saved)
                record = saved[key]
                goal = record['before' if undo else 'after']
                if choices[key][0] != 'clear':
                    report.before_write()
                    if item.kind == 'wsl':
                        item.write(goal, record['patch'])
                    else:
                        item.write(goal)
                    report = inspect(host, busy)
                    check = report.controls.get(key)
                    if not check or digest(check.value) != digest(goal):
                        raise UnblockError('write_failed')
                if undo:
                    del saved[key]
                    previous = _save(host, previous, saved)
                fresh = _choices(report, saved)
    except maintenance.DataBusy:
        raise UnblockError('busy') from None
    except UnblockError:
        raise
    except ERRORS:
        raise UnblockError('write_failed') from None

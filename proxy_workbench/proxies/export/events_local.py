"""Private archive of explicitly selected, saved loopback group ports."""
from __future__ import annotations

import os
import re
import sys
import time

from proxy_workbench.gateway import browser_groups, group_ports
from proxy_workbench.base import local_files as corporate_bundle
from proxy_workbench.delivery import offline_kit
from proxy_workbench.vpn import distribution as vpn_distribution
from proxy_workbench.workspace import records as workspace_records
from .events_archive import _digest, _json


def _owner(info):
    if os.name == 'posix' and (info.st_uid != os.geteuid() or info.st_mode & 0o022):
        raise ValueError
    return info.st_dev, info.st_ino


def _destination(path, source, existing):
    target = corporate_bundle.local_path(path)
    if (existing is not None and os.path.lexists(target) != existing) or target.name.casefold() == '.git':
        raise ValueError
    if os.name == 'nt' and sys.version_info < (3, 13):
        # Older Windows Python versions ignore mode=0o700; allow only new
        # directories on volumes supporting explicit owner-only ACLs.
        if existing is not False:
            raise ValueError
        import ctypes
        from proxy_workbench.vpn.exits import VpnError

        try:
            offline_kit._check_private_directory_support(target)
        except (AttributeError, ctypes.ArgumentError, OSError, TypeError, ValueError, OverflowError, VpnError):
            raise ValueError from None
    for parent in target.parents:
        if (os.path.samestat(parent.lstat(), source) or parent.name.casefold() == '.git'
                or os.path.lexists(parent / '.git')
                or (os.path.lexists(parent / 'HEAD') and os.path.lexists(parent / 'objects'))):
            raise ValueError
    return target, target.parent.lstat()


def _files(ports):
    # Both local protocols share one socket. A group's protocol filters upstreams.
    entries = [dict(protocol=scheme, host='127.0.0.1', port=port)
               for port in ports for scheme in ('http', 'socks5')]
    files = {'proxies.json': _json(entries)}
    for label in ('all', 'http', 'socks5'):
        lines = (f"{item['protocol']}://127.0.0.1:{item['port']}\n" for item in entries
                 if label == 'all' or item['protocol'] == label)
        files[label + '.txt'] = ''.join(lines).encode('ascii')
    return entries, files


def _plan(data, archive, ports, checksums, *, schedule=None, existing=False):
    windows_watch = schedule is not None and os.name == 'nt'
    if windows_watch:
        from .events_live_windows import check_local

        check_local(data, archive)
    folder, groups = browser_groups._snapshot(data)
    if windows_watch:
        # Match GroupPorts' path spelling without accepting redirection.
        canonical = folder.resolve(strict=True)
        if folder != canonical:
            raise ValueError
        folder = canonical
    source = folder.lstat()
    _owner((folder / group_ports.CONFIG).lstat())
    target, parent = _destination(archive, source, existing)
    by_port = {group['port']: group for group in groups.values()}
    chosen = [by_port[port] for port in ports]
    try:
        workspace_records.check_no_credentials(chosen)
    except workspace_records.WorkspaceTransferError:
        raise ValueError from None
    # Bind approval to the group settings (including IDs), not traffic counters.
    selections = [browser_groups._selection(folder, group) for group in chosen]
    approval = ['local-group-ports/1', _owner(source), selections, str(target), _owner(parent), checksums]
    if schedule is not None:
        from .events_live import bindings

        approval.extend([schedule, bindings(folder, selections)])
    return target, parent, _digest(_json(approval))


def _prepare(requested):
    if (not 1 <= len(requested) <= browser_groups.MAX_GROUPS
            or any(not re.fullmatch('[1-9][0-9]{0,4}', value) for value in requested)):
        raise ValueError
    ports = list(map(int, requested))
    if len(set(ports)) != len(ports) or max(ports) > 65535:
        raise ValueError
    entries, files = _files(ports)
    checksums = {name: _digest(raw) for name, raw in files.items()}
    return ports, entries, files, checksums


def archive_ports(data, archive, requested, confirm):
    ports, entries, files, checksums = _prepare(requested)
    target, parent, token = _plan(data, archive, ports, checksums)
    if confirm is None:
        return dict(result='local_preview', entries=entries, sha256=checksums, confirmation=token)
    if confirm != token:
        raise ValueError
    with offline_kit._staged_folder(target, parent, 'archive_exists') as (stage, transaction):
        vpn_distribution._safe(stage.lstat(), directory=True)
        for name, content in files.items():
            offline_kit._write_new(stage / name, content, transaction)
        _tree(stage, files)
        if _plan(data, archive, ports, checksums)[2] != token:
            raise ValueError
    return dict(result='local_archived', ports=len(ports), sha256=checksums)


def _verified(path, value):
    with vpn_distribution._read(path) as (stream, opened):
        if stream.read(len(value) + 1) != value:
            raise ValueError
        return _owner(opened), opened.st_mtime_ns, opened.st_ctime_ns


def _tree(folder, expected, staging=None):
    """Match the exact contents and record identities, including same-byte replacements."""
    info = folder.lstat()
    vpn_distribution._safe(info, directory=True)
    names = set(expected)
    if staging is not None:
        names.add(staging.name)
    with os.scandir(folder) as listing:
        for entry in listing:
            names.remove(entry.name)
    if names:
        raise ValueError
    proof = {'.': _owner(info)}
    for name, value in expected.items():
        path = folder / name
        if isinstance(value, dict):
            proof[name] = _tree(path, value)
        else:
            proof[name] = _verified(path, value)
    if not os.path.samestat(info, folder.lstat()):
        raise ValueError
    return proof


def watch_ports(args, log):
    """Each consent covers one bounded foreground session and immutable dated copies."""
    ports, entries, files, checksums = _prepare(args.local_port)
    until, interval = args.local_until, args.interval
    started = time.time()
    if not 0 < until - started <= min(86400, 96 * interval):
        raise ValueError
    deadline = time.monotonic() + (until - started)
    schedule = dict(until=until, interval=interval)

    if args.local_repo:
        from . import events_repo as export_events_repo

        files = export_events_repo.templates(files, ports, interval, until)
        checksums = {name: _digest(raw) for name, raw in files.items()}
        schedule['format'] = 'local-repo/1'

    def plan(existing):
        return _plan(args.data, args.archive, ports, checksums, schedule=schedule, existing=existing)

    if args.local_repo:
        # Probe both paths only after the normal path and listener checks.
        target, _, _ = plan(None)
        history = export_events_repo.history(args.data, target, files)
        if history.tip:
            schedule.update(previous_commit=history.tip, repository_sha256=_digest(history.receipt))
        target, parent, token = plan(history.tip is not None)
    else:
        target, parent, token = plan(False)
    if args.confirm_local is None:
        if args.local_repo:
            log('local_repo_preview', entries=entries, template_sha256=checksums, confirmation=token, **schedule)
        else:
            log('local_watch_preview', entries=entries, sha256=checksums, confirmation=token, **schedule)
        return
    if args.confirm_local != token:
        raise ValueError

    def remaining():
        now = time.time()
        if now < started:
            raise ValueError
        return min(until - now, deadline - time.monotonic())

    def recheck(existing):
        if plan(existing)[2] != token or remaining() <= 0:
            raise ValueError

    def wait(verify, expires=None):
        due = time.monotonic() + (interval if expires is None else expires - time.time())
        while (delay := min(remaining(), due - time.monotonic())) > 0:
            time.sleep(min(delay, 3))
            if remaining() > 0:
                recheck(True)
                verify()

    if args.local_repo:
        export_events_repo.watch(target, parent, files, history, interval=interval, until=until, remaining=remaining,
                                 recheck=recheck, wait=wait, log=log)
        return

    consent = {'approval.json': _json(dict(schedule, confirmation=token, sha256=checksums))}
    history = consent.copy()
    proof = None
    destination = parent

    def verify():
        info = target.lstat()
        vpn_distribution._safe(info, directory=True)
        if (not os.path.samestat(info, destination) or
                _verified(target / 'approval.json', consent['approval.json']) != proof['approval.json']):
            raise ValueError

    while remaining() > 0:
        first = proof is None
        name = f'snapshot-{int(time.time())}'
        if name in history:
            raise ValueError
        if not first:
            recheck(True)
            if _tree(target, history) != proof:
                raise ValueError
        output = target if first else target / name
        with offline_kit._staged_folder(output, destination, 'archive_exists') as (stage, transaction):
            if first:
                offline_kit._write_new(stage / 'approval.json', consent['approval.json'], transaction)
                transaction.mkdir(stage / name)
            snapshot = stage / name if first else stage
            for file, raw in files.items():
                offline_kit._write_new(snapshot / file, raw, transaction)
            if first:
                destination = stage.lstat()
                proof = _tree(stage, {**history, name: files})
            else:
                if _tree(target, history, staging=stage) != proof:
                    raise ValueError
                proof[name] = _tree(stage, files)
            recheck(not first)
        history[name] = files
        if _tree(target, history) != proof:
            raise ValueError
        recheck(True)
        log('local_snapshot', snapshot=name, ports=len(ports), sha256=checksums)
        wait(verify)
    log('local_expired')

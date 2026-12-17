"""One-shot private archive of explicitly selected, saved loopback group ports."""
from __future__ import annotations

import os
import re
import sys

from . import browser_groups, corporate_bundle, group_ports, offline_kit, vpn_distribution, workspace_records
from .export_events_archive import _digest, _json


def _owner(info):
    if os.name == 'posix' and (info.st_uid != os.geteuid() or info.st_mode & 0o022):
        raise ValueError
    return info.st_dev, info.st_ino


def _destination(path, source):
    if os.name == 'nt' and sys.version_info < (3, 13):
        # Older Windows Python versions ignore owner-only directory permissions.
        raise ValueError
    target = corporate_bundle.local_path(path)
    if os.path.lexists(target) or target.name.casefold() == '.git':
        raise ValueError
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


def _plan(data, archive, ports, checksums):
    folder, groups = browser_groups._snapshot(data)
    source = folder.lstat()
    _owner((folder / group_ports.CONFIG).lstat())
    target, parent = _destination(archive, source)
    by_port = {group['port']: group for group in groups.values()}
    chosen = [by_port[port] for port in ports]
    try:
        workspace_records.check_no_credentials(chosen)
    except workspace_records.WorkspaceTransferError:
        raise ValueError from None
    # Bind approval to the group settings (including IDs), not traffic counters.
    selections = [browser_groups._selection(folder, group) for group in chosen]
    approval = ['local-group-ports/1', _owner(source), selections, str(target), _owner(parent), checksums]
    return target, parent, _digest(_json(approval))


def archive_ports(data, archive, requested, confirm):
    if (not 1 <= len(requested) <= browser_groups.MAX_GROUPS
            or any(not re.fullmatch('[1-9][0-9]{0,4}', value) for value in requested)):
        raise ValueError
    ports = list(map(int, requested))
    if len(set(ports)) != len(ports) or max(ports) > 65535:
        raise ValueError
    entries, files = _files(ports)
    checksums = {name: _digest(raw) for name, raw in files.items()}
    target, parent, token = _plan(data, archive, ports, checksums)
    if confirm is None:
        return dict(result='local_preview', entries=entries, sha256=checksums, confirmation=token)
    if confirm != token:
        raise ValueError
    with offline_kit._staged_folder(target, parent, 'archive_exists') as (stage, transaction):
        vpn_distribution._safe(stage.lstat(), directory=True)
        for name, content in files.items():
            offline_kit._write_new(stage / name, content, transaction)
        for name, content in files.items():
            with vpn_distribution._read(stage / name) as (stream, _):
                if stream.read(len(content) + 1) != content:
                    raise ValueError
        if _plan(data, archive, ports, checksums)[2] != token:
            raise ValueError
    return dict(result='local_archived', ports=len(ports), sha256=checksums)

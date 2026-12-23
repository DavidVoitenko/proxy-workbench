"""Select one approved home exit node on the current Linux Tailscale client."""
from __future__ import annotations

import argparse
from contextlib import nullcontext, suppress
import hashlib
import json
import os
import re
import secrets
import stat
import sys
import time

from proxy_workbench.vpn.host_vpn import _Once, _runtime
from .tailnet_local import LocalClient, node_id
from proxy_workbench.vpn.exits import VpnError


_RECORD = 'tailnet-exit.json'
_REVIEW_SECONDS = 120
_ERRORS = {
    'unsupported_platform': 'This command needs a Linux system tailscaled socket.',
    'ordinary_user_required': 'Use your regular Linux account without privilege elevation.',
    'daemon_unavailable': 'The local Tailscale service did not respond. Check its system status.',
    'unsafe_daemon': 'Cannot establish the identity of the local Tailscale service.',
    'permission_denied': 'The local service denied access. Use an account already authorized for this operation.',
    'not_running': 'An already connected Tailscale client is required.',
    'owner_required': 'This device must have one personal, untagged Tailscale owner.',
    'invalid_state': 'The local client cannot establish an unambiguous exit selection.',
    'state_changed': 'The local service, profile or exit selection changed. Read status before trying again.',
    'invalid_node': 'Specify a complete stable node ID from tailnet-exit list.',
    'not_eligible': 'Select an approved exit offered by a personal device of this same owner.',
    'offline': 'Both this computer and the selected home node must be online and unexpired.',
    'selection_conflict': 'An existing exit selection or incompatible exit preference must be handled in Tailscale.',
    'confirmation_required': 'Confirm the exact personal node with --confirm.',
    'review_required': 'Run preview for this node again and use its current review code.',
    'not_owned': 'This selection has no matching Workbench record. Use Tailscale to manage it.',
    'invalid_receipt': 'The local ownership record cannot be trusted. Check the selection in Tailscale.',
    'storage_unavailable': 'Private login storage is unavailable. Check the selection in Tailscale.',
    'busy': 'Another Workbench VPN command is running. Wait for it to finish.',
    'pending': 'Selection recorded, but online use is unconfirmed. Read status or clear this exact node.',
    'outcome_unknown': 'The result is unknown. Check the exit directly in Tailscale before any further changes.',
}


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, '{"ok":false,"code":"invalid_arguments","message":"Use tailnet-exit --help."}\n')


def _parser():
    parser = _Parser(prog='proxy-workbench tailnet-exit', description=__doc__, allow_abbrev=False)
    parser.add_argument('--json', action='store_true', help='print JSON')
    commands = parser.add_subparsers(dest='operation', required=True)
    for name, description in (
        ('list', 'list approved exits of this device owner'),
        ('status', 'read configured selection and online state'),
        ('preview', 'review one personal exit without changing Tailscale'),
        ('apply', 'use the reviewed exit on this computer'),
        ('clear', 'stop using the exact exit selected by Workbench'),
    ):
        sub = commands.add_parser(name, help=description, allow_abbrev=False)
        sub.add_argument('--json', action='store_true', default=argparse.SUPPRESS)
        if name in ('preview', 'apply', 'clear'):
            sub.add_argument('--node', action=_Once, required=True, help='stable personal node ID')
        if name == 'apply':
            sub.add_argument('--review', action=_Once, required=True, help='single-use code from preview')
        if name in ('apply', 'clear'):
            sub.add_argument('--confirm', action='store_true', help='confirm this change to local traffic')
    return parser


def _binding(client, snapshot, node):
    # Retain no tailnet name, user ID, host name, address or key in login storage.
    values = ['tailnet-exit-v1', os.geteuid(), client.instance, snapshot.network, snapshot.local,
              snapshot.user, node.id, node.label]
    return hashlib.sha256(json.dumps(values, separators=(',', ':')).encode()).hexdigest()


def _load(directory):
    if directory is None:
        return None
    try:
        fd = os.open(_RECORD, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    except FileNotFoundError:
        return None
    try:
        with os.fdopen(fd, 'rb') as stream:
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_nlink != 1
                    or info.st_mode & 0o7077 or not 0 < info.st_size <= 512):
                raise ValueError
            raw = stream.read(513)
        data = json.loads(raw.decode('ascii'))
        if (type(data) is not dict or set(data) != {'phase', 'binding', 'expires', 'review'}
                or data['phase'] not in ('review', 'pending', 'owned')
                or type(data['expires']) is not int or type(data['review']) is not str
                or not re.fullmatch('[a-f0-9]{64}', data['binding'])
                or len(raw) != info.st_size or json.dumps(data, sort_keys=True).encode() != raw):
            raise ValueError
        if data['phase'] == 'review':
            if not re.fullmatch('[0-9a-f]{24}', data['review']) or data['expires'] <= 0:
                raise ValueError
        elif data['review'] or data['expires']:
            raise ValueError
        return data
    except (ValueError, KeyError, TypeError, RecursionError):
        raise VpnError('invalid_receipt') from None


def _save(directory, phase, binding, *, review='', expires=0):
    record = dict(phase=phase, binding=binding, review=review, expires=expires)
    tmp = '.new-tailnet-' + secrets.token_hex(12)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=directory)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(json.dumps(record, sort_keys=True).encode())
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, _RECORD, src_dir_fd=directory, dst_dir_fd=directory)
        os.fsync(directory)
    finally:
        with suppress(FileNotFoundError):
            os.unlink(tmp, dir_fd=directory)


def _owned(client, snapshot, record):
    node = snapshot.nodes.get(snapshot.selected)
    return bool(not snapshot.conflict and node and record and record['phase'] == 'owned'
                and record['binding'] == _binding(client, snapshot, node))


def _public(node):
    return dict(id=node.id, name=node.label, online=node.online)


def _stale(client, snapshot, record):
    if not record or record['phase'] == 'pending':
        return False
    if record['phase'] == 'owned':
        return not _owned(client, snapshot, record)
    # A CLI review stores only a digest. Find the reviewed node without
    # keeping its raw ID, even when the observation is a list/status read.
    return (bool(snapshot.selected) or snapshot.conflict or not snapshot.local_online
            or not any(node.online and record['binding'] == _binding(client, snapshot, node)
                       for node in snapshot.nodes.values()))


def _discard(directory):
    os.unlink(_RECORD, dir_fd=directory)
    os.fsync(directory)


def _read(client, operation):
    storage = 'ok'
    snapshot = None
    try:
        with _runtime(create=False) as directory:
            record = _load(directory)
            snapshot = client.snapshot()
            if _stale(client, snapshot, record):
                # Returning to the earlier state must not revive a claim or a review.
                import fcntl
                try:
                    fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    raise VpnError('busy') from None
                if _load(directory) == record:
                    _discard(directory)
    except VpnError as exc:
        if exc.code not in ('invalid_receipt', 'storage_unavailable', 'busy'):
            raise
        record = None
        storage = exc.code
        if snapshot is None:
            snapshot = client.snapshot()
    if operation == 'list':
        return dict(nodes=[_public(snapshot.nodes[k]) for k in sorted(snapshot.nodes)],
                    local_online=snapshot.local_online, exit_selected=bool(snapshot.selected),
                    conflict=snapshot.conflict)
    managed = _owned(client, snapshot, record)
    if record and record['phase'] != 'review' and not managed:
        storage = 'pending' if record['phase'] == 'pending' else 'stale'
    selected = snapshot.nodes.get(snapshot.selected)
    result = dict(state=('conflict' if snapshot.conflict else 'none' if not snapshot.selected else 'external' if not selected
                       else 'online' if snapshot.active else 'unconfirmed'),
                node=_public(selected) if selected else None, managed_by_workbench=managed,
                local_online=snapshot.local_online, ownership=storage)
    if operation == 'panel':
        result['nodes'] = [_public(snapshot.nodes[k]) for k in sorted(snapshot.nodes)]
    return result


def _now():
    return time.clock_gettime_ns(time.CLOCK_BOOTTIME)


def _change(client, directory, snapshot, node, binding, *, clear, guard=None):
    # Never promote a request to ownership when the write or its readback
    # is uncertain. In particular a failed clear must not claim a later exit.
    target = '' if clear else node.id
    with guard if guard is not None else nullcontext():
        _save(directory, 'pending', binding)
        client.change(snapshot.selected, target)
    try:
        after = client.snapshot()
        if (after.conflict or after.selected != target or node.id not in after.nodes
                or _binding(client, after, after.nodes[node.id]) != binding):
            raise VpnError('outcome_unknown')
        if clear:
            _discard(directory)
            return dict(state='none', managed_by_workbench=False)
        _save(directory, 'owned', binding)
    except (OSError, VpnError):
        raise VpnError('outcome_unknown') from None
    if not after.active:
        raise VpnError('pending')
    return dict(state='online', node=_public(after.nodes[node.id]), managed_by_workbench=True)


def _target(client, directory, key, *, clear):
    record = _load(directory)
    snapshot = client.snapshot()
    if _stale(client, snapshot, record):
        _discard(directory)
        record = None
    if snapshot.conflict:
        raise VpnError('selection_conflict')
    if clear:
        if snapshot.selected != key or not _owned(client, snapshot, record):
            raise VpnError('not_owned')
    elif snapshot.selected:
        raise VpnError('selection_conflict')
    node = snapshot.nodes.get(key)
    if node is None:
        raise VpnError('not_eligible')
    if not clear and (not node.online or not snapshot.local_online):
        raise VpnError('offline')
    return record, snapshot, node, _binding(client, snapshot, node)


def _execute(args):
    op = args.operation
    key = node_id(args.node) if op in ('preview', 'apply', 'clear') else None
    if op in ('apply', 'clear') and args.confirm is not True:
        raise VpnError('confirmation_required')
    if op == 'apply' and not re.fullmatch('[0-9a-f]{24}', args.review):
        raise VpnError('review_required')
    client = LocalClient()
    if op in ('list', 'status'):
        return _read(client, op)
    with _runtime(create=True) as directory:
        record, snapshot, node, binding = _target(client, directory, key, clear=op == 'clear')
        if op == 'clear':
            return _change(client, directory, snapshot, node, binding, clear=True)
        if op == 'preview':
            review = secrets.token_hex(12)
            _save(directory, 'review', binding, review=review, expires=_now() + _REVIEW_SECONDS * 10**9)
            return dict(node=_public(node), review=review, expires_in=_REVIEW_SECONDS,
                        effect='use_personal_exit_on_this_computer')
        if (not record or record['phase'] != 'review' or record['binding'] != binding
                or not secrets.compare_digest(record['review'], args.review) or _now() >= record['expires']):
            raise VpnError('review_required')
        return _change(client, directory, snapshot, node, binding, clear=False)


def _print(report, as_json):
    if as_json:
        print(json.dumps(report, sort_keys=True))
    elif not report['ok']:
        print(report['message'], file=sys.stderr)
    elif 'nodes' in report:
        print('NODE ID                           HOST NAME                       STATUS')
        for node in report['nodes']:
            print(f"{node['id']:<33} {node['name'] or '-':<31} {'online' if node['online'] else 'unavailable'}")
        if not report['nodes']:
            print('No personal exit nodes are available.')
        if report['conflict']:
            print(_ERRORS['selection_conflict'])
        elif report['exit_selected']:
            print('An exit is already selected. Read tailnet-exit status.')
    elif 'review' in report:
        node = report['node']
        print(f"Use {node['id']} ({node['name'] or '-'}) for Internet traffic on this computer.")
        print('Confirm only your own home device. Traffic and DNS may change until you clear the selection.')
        print(f"Review code {report['review']} expires in {report['expires_in']} seconds.")
    else:
        node = report.get('node')
        print('Exit selection', report['state'], node['id'] if node else '')
        if report['managed_by_workbench']:
            print('Workbench owns this selection.')
        if report.get('ownership', 'ok') != 'ok':
            print('Local ownership record is ' + report['ownership'] + '.')
    if not as_json and report.get('local_online') is False:
        print('The local client is offline or expired.')


def main(argv=None):
    args = _parser().parse_args(argv)
    try:
        report = dict(ok=True, operation=args.operation, **_execute(args))
    except (VpnError, KeyboardInterrupt) as exc:
        code = exc.code if isinstance(exc, VpnError) and exc.code in _ERRORS else 'outcome_unknown'
        report = dict(ok=False, operation=args.operation, code=code, message=_ERRORS[code])
    _print(report, args.json)
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())

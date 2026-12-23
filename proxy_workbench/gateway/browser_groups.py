"""Offline, opt-in export of saved loopback group ports for the browser extension."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import ipaddress
import json
import os
import sys
import time

from proxy_workbench.reports import check_evidence, check_explanation
from proxy_workbench.base import admission as core
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.export import events as export_events, service as exportsvc
from . import quarantine as gateway_quarantine, group_ports, group_targets
from .group_metrics import MAX_CONFIG_BYTES


SCHEMA = 'proxy-workbench-browser-groups/1'
MAX_GROUPS = 200
MAX_BYTES = 256 * 1024
_COUNTERS = {'used_bytes', 'period_start', 'spent_until'}


class BrowserGroupsError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def _encode(value):
    return (json.dumps(value, sort_keys=True, separators=(',', ':')) + '\n').encode('utf-8')


def _snapshot(data):
    """Use the manager's validators, without opening pools or checkpointing traffic."""
    from proxy_workbench.workspace import transfer as files  # also imports the GUI

    try:
        folder = files._local_path(data)
        raw, _ = files._read_regular_file(folder / group_ports.CONFIG, MAX_CONFIG_BYTES)
        source = files.records.strict_json_loads(raw, limit=MAX_CONFIG_BYTES)
        if (not isinstance(source, dict) or set(source) - {'schema', 'groups', 'reserved'}
                or type(source.get('schema')) is not int or source['schema'] != 1
                or not isinstance(source.get('groups'), list)):
            raise ValueError
        groups = {}
        ports = set()
        for group in source['groups']:
            group_ports._validate(group)
            group_ports._validate_window(group)
            if group['id'] in groups or group['port'] in ports:
                raise ValueError
            groups[group['id']] = group
            ports.add(group['port'])
        held = source.get('reserved', [])
        if (not isinstance(held, list) or len(set(held)) != len(held)
                or not set(held).issubset(groups)):
            raise ValueError
        return folder, groups
    except (files.WorkspaceTransferError, OSError, TypeError, ValueError, KeyError, OverflowError,
            RecursionError, AttributeError):
        raise BrowserGroupsError('invalid_config') from None


def _selection(folder, group, manager=None):
    # A traffic checkpoint alone must not invalidate an open dialog.
    settings = {key: value for key, value in group.items() if key not in _COUNTERS}
    seed = [SCHEMA, str(folder), settings]
    if manager is not None:
        binding = manager.route_binding(group['id'])
        if binding:
            seed.append(binding)
    revision = hashlib.sha256(_encode(seed)).hexdigest()
    return dict(id=group['id'], port=group['port'], revision=revision)


@contextmanager
def _current(manager):
    """Pin settings across verification. Allow independent traffic checkpoints."""
    if not isinstance(manager, group_ports.GroupPorts):
        raise BrowserGroupsError('invalid_config')
    with manager._lock:
        if manager._closed or manager._damaged:
            raise BrowserGroupsError('invalid_config')
        try:
            # Never acquire a live budget lock under _storage_lock. A relay
            # reserving a new period takes these locks in the opposite order.
            with manager._storage_lock:
                manager._check_config()
                if manager._config_stamp is None:
                    folder, groups = manager.data, {}
                else:
                    folder, groups = _snapshot(manager.data)
                if groups != manager._groups:
                    raise BrowserGroupsError('invalid_config')
            yield folder, groups
            manager._check_config()
        except group_ports.GroupPortError:
            raise BrowserGroupsError('invalid_config') from None


def selections(manager, *, labels=False):
    """Read labels and approval revisions in the same private GUI snapshot."""
    with _current(manager) as (folder, groups):
        return [dict(_selection(folder, group, manager), **({'label': group['name']} if labels else {}))
                for group in groups.values()]


def _selected(groups, identifier):
    if not isinstance(identifier, str) or identifier not in groups:
        raise BrowserGroupsError('unknown_group')
    return groups[identifier]


def selection(manager, group_id):
    """Return the binding for a single saved group."""
    with _current(manager) as (folder, groups):
        return _selection(folder, _selected(groups, group_id), manager)


def _pick(groups, ids):
    if not isinstance(ids, list) or not 1 <= len(ids) <= MAX_GROUPS:
        raise BrowserGroupsError('invalid_selection')
    chosen = [_selected(groups, key) for key in ids]
    if len(set(ids)) != len(ids):
        raise BrowserGroupsError('invalid_selection')
    return chosen


def _document(chosen):
    # The gateway accepts HTTP and SOCKS5 on the same socket. The group's
    # protocol filters upstreams. No saved result proves this port's exit IP.
    rows = [dict(id=group['id'], name=f"Local {group['port']}", country=group['country'],
                 host='127.0.0.1', port=group['port'], scheme='http', exit_ip=None)
            for group in chosen]
    result = dict(schema=SCHEMA, groups=rows)
    if len(_encode(result)) > MAX_BYTES:
        raise BrowserGroupsError('file_too_large')
    return result


_READ_ERRORS = (*group_ports._READ_ERRORS, exportsvc.ExportError, RuntimeError)


def _members(manager, group, view):
    """Use the live selector. Include even temporarily busy or resting alternatives."""
    listener = manager._connection_listener(group['id'])
    if (listener is None or listener.listen_host != group_ports.HOST or listener.lan
            or listener.port != group['port'] or not listener.server.is_serving()):
        return None
    budget = listener.gateway.traffic_budget
    if budget is not None and budget.exhausted:
        return None
    pool = listener.gateway.pool
    if (pool.exports is not manager._exports or pool.scope != group_ports._scope(view.status)
            or not pool.route_binding or _selection(manager.data, pool.group) != _selection(manager.data, group)
            or not pool.refresh()):
        return None
    with pool.lock:
        if (not pool._stamp or pool._stamp[0] is not view or pool.generation != view.status['generation']
                or not pool.available(binding=pool.default_binding)):
            return None
        return (pool.route_binding, pool._stamp, tuple(
            (key, pool.index[key]['checked_at'], pool.index[key]['valid_until'], pool.index[key]['exit_ip'])
            for key in pool.matching(binding=pool.default_binding)))


def _measurement(row, scope, policy, issued, now, known_codes):
    """Require a successful local judge observation, never a proxy address or a client leak."""
    proxy = row['proxy']
    echo = row.get('anonymity')
    if (not isinstance(echo, dict) or echo.get('level') not in ('elite', 'anonymous')
            or echo.get('confirmed', True) is not True or echo.get('judge_verified', True) is not True):
        return None
    checked = core._number(row.get('checked_at'))
    measured = core._number(echo.get('checked_at'))
    until = core._number(row.get('valid_until'))
    if (not checked or not measured or not until or not checked <= measured <= issued <= now < until
            or now - checked >= policy.max_age_seconds or row.get('ttl_backfilled')
            or row.get('endpoint_id') != db.endpoint_id(proxy)
            or type(row.get('profile_revision')) is not int or type(row.get('access_revision', 1)) is not int
            or row.get('access_ref') or row.get('credentials_state') == 'reference'
            or row.get('admission_reason') not in (None, 'OK')
            or row.get('time_state') not in (None, core.TIME_OK)
            or row.get('observation_state', core.OBSERVATION_OK) != core.OBSERVATION_OK
            or row.get('last_observation_state', 'measured') != 'measured'
            or row.get('evidence') != 'transfer_ok' or row.get('is_working') is not True
            or any(row.get(flag, True) is not True for flag in ('admitted', 'confirmed', 'check_passed'))
            or any(row.get(flag) for flag in ('aborted', 'cancelled', 'partial', 'interrupted', 'error', 'error_code'))):
        return None
    # Public snapshots omit the default access identity. Do not repair a conflicting one.
    public = dict(access_id=db.PUBLIC_ACCESS_ID, access_revision=1)
    public.update(row)
    if not core.admit(public, scope, core.Access(db.PUBLIC_ACCESS_ID, 1), policy, now).admitted:
        return None
    verdict = check_evidence._analyze_anonymity(row, 'result_row', known_codes, 'en', set())
    if not verdict['confirmed'] or not verdict['exit_ip_recorded'] or row.get('exit_ip') != echo.get('exit_ip'):
        return None
    ip = ipaddress.ip_address(echo['exit_ip'])
    host = proxy.partition('://')[2].rpartition(':')[0].strip('[]')
    if (not ip.is_global or ip.is_multicast or ip.is_reserved or ip == group_ports.proxytool._source_ip_literal(host)):
        return None
    return ip.compressed, measured


def _evidence(manager, view, wanted):
    """One checksum-verified pass over the original measurements for all selected groups."""
    root = manager.data / 'exports'
    pointer = export_events._pointer(root)
    folder, saved = export_events._status(root, pointer)
    scope = gateway_quarantine._scope(view.status)
    now = time.time()
    if (not scope or not 0 < saved['published_at'] <= now < saved['expires_at']
            or any(saved[k] != pointer[k] or saved[k] != view.status[k]
                   for k in ('generation', 'manifest', 'published_at', 'collection_id', 'profile_id',
                             'profile_revision', 'scope_digest'))):
        return {}
    policy = core.Policy(max_age_seconds=saved['max_age_seconds'], min_success=saved['min_success'],
                         min_anonymity=saved['min_anonymity'], backfill_legacy_ttl=False)
    identity = core.Scope(*scope[1:])
    known_codes = check_explanation._known_codes()
    index = {}
    for row in group_targets._published_rows(folder / 'ranked.json', saved['manifest']['ranked.json'],
                                             saved['exported']):
        key = row['proxy']
        if key not in wanted:
            continue
        if key in index or row.get('generation', scope[0]) != scope[0]:
            index[key] = None
            continue
        proof = _measurement(row, identity, policy, saved['published_at'], now, known_codes)
        index[key] = ((key, row['checked_at'], row['valid_until'], row['exit_ip']), proof) if proof else None
    return index


def _exits(manager, chosen):
    try:
        if not any(group['id'] in manager._listeners for group in chosen):
            return {}
        view = manager._exports._view()
        if gateway_quarantine._scope(view.status) is None:
            return {}
        before = {g['id']: _members(manager, g, view) for g in chosen}
        wanted = {r[0] for state in before.values() if state for r in state[2]}
        if not wanted:
            return {}
        index = _evidence(manager, view, wanted)
        result = {}
        for group in chosen:
            key = group['id']
            state = before[key]
            if not state or state != _members(manager, group, view):
                continue
            members = state[2]
            if any(not index.get(r[0]) or index[r[0]][0] != r for r in members):
                continue
            readings = [index[r[0]][1] for r in members]
            if len({ip for ip, _ in readings}) != 1:
                continue
            latest = datetime.fromtimestamp(max(t for _, t in readings), timezone.utc)
            result[key] = dict(address=readings[0][0], confirmed=True, source='local_measurement',
                               measured_at=latest.strftime('%Y-%m-%dT%H:%M:%SZ'))
        if manager._exports._view() is view:
            return result
    except _READ_ERRORS:
        pass
    return {}


def document(manager, selected, *, include_exit=False):
    """Verify the exact GUI selection and return only extension-safe fields."""
    if type(include_exit) is not bool:
        raise BrowserGroupsError('invalid_selection')
    if not isinstance(selected, list) or not 1 <= len(selected) <= MAX_GROUPS:
        raise BrowserGroupsError('invalid_selection')
    for item in selected:
        if (not isinstance(item, dict) or set(item) != {'id', 'port', 'revision'}
                or type(item['port']) is not int or not isinstance(item['revision'], str)):
            raise BrowserGroupsError('invalid_selection')
    with _current(manager) as (folder, groups):
        chosen = _pick(groups, [item['id'] for item in selected])
        if selected != [_selection(folder, group, manager) for group in chosen]:
            raise BrowserGroupsError('stale_selection')
        result = _document(chosen)
        if include_exit:
            exits = _exits(manager, chosen)
            if selected != [_selection(folder, group, manager) for group in chosen]:
                raise BrowserGroupsError('stale_selection')
            for item in result['groups']:
                item['exit_ip'] = exits.get(item['id'])
        return result


def preview(data, ids):
    """Read selected IDs in order. Bind approval to the settings and exported fields."""
    folder, groups = _snapshot(data)
    chosen = _pick(groups, ids)
    selected = [_selection(folder, group) for group in chosen]
    result = _document(chosen)
    confirm = hashlib.sha256(_encode([selected, result])).hexdigest()
    return dict(confirm=confirm, document=result)


def export(data, ids, *, confirm, out):
    """Publish a new private file, checking the approval again just before publication."""
    from proxy_workbench.workspace import transfer as files

    def approved():
        plan = preview(data, ids)
        if not isinstance(confirm, str) or confirm != plan['confirm']:
            raise BrowserGroupsError('confirmation_required')
        return plan['document']

    result = approved()
    content = _encode(result)
    try:
        path = files._local_path(out)
        if os.path.lexists(path):
            raise BrowserGroupsError('output_exists')
        files._publish_file(path, content, path.parent.lstat(), approved)
    except BrowserGroupsError:
        raise
    except files.WorkspaceTransferError as exc:
        code = 'output_exists' if exc.code == 'output_exists' else 'invalid_output'
        raise BrowserGroupsError(code) from None
    except (OSError, ValueError, NotImplementedError):
        raise BrowserGroupsError('invalid_output') from None
    return dict(groups=len(result['groups']), sha256=hashlib.sha256(content).hexdigest())


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse normally echoes unrecognized options, including their values.
        raise BrowserGroupsError('invalid_arguments')


def _parser():
    parser = _Parser(prog='proxy-workbench browser-groups', allow_abbrev=False,
                     description='Export selected local group ports without starting or probing them.')
    commands = parser.add_subparsers(dest='command', required=True)
    for name, help_text in [('preview', 'show the document and confirmation digest without writing'),
                            ('export', 'save the approved document to a new file')]:
        command = commands.add_parser(name, help=help_text, allow_abbrev=False)
        command.add_argument('--data', required=True, help='local Workbench data directory')
        command.add_argument('--id', required=True, action='append', help='saved group ID, repeat up to 200 times')
        if name == 'export':
            command.add_argument('--confirm', required=True, help='confirmation digest from preview')
            command.add_argument('--out', required=True, help='new local JSON file')
    return parser


def main(argv=None, *, stdout=None, stderr=None):
    try:
        args = _parser().parse_args(argv)
        if args.command == 'preview':
            result = preview(args.data, args.id)
        else:
            result = export(args.data, args.id, confirm=args.confirm, out=args.out)
    except BrowserGroupsError as exc:
        print(json.dumps(dict(error=exc.code)), file=stderr if stderr is not None else sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True), file=stdout)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

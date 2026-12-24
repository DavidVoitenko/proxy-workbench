"""Declarative settings and stopped group creation for group ports: plan, then apply.

Usage::

    python -m proxy_workbench.group_plan check  FILE [--strict]
    python -m proxy_workbench.group_plan export --data DIR
    python -m proxy_workbench.group_plan plan   --data DIR FILE
    python -m proxy_workbench.group_plan apply  --data DIR FILE --confirm PLAN_ID [--approve-create CREATE_ID] [--approve-policy POLICY_ID]

FILE is JSON, the subset of YAML 1.2 that needs no new dependency. It may
use a ``.json``, ``.yaml`` or ``.yml`` name, but YAML-only syntax is refused::

    {"schema": 1, "groups": [{"id": "<16 hex>", "name": "DE", "port": 8901}]}

Integration interface (stable):

* ``read_desired(path) -> dict`` validates a file without touching data.
* ``check(path) -> dict`` reports every static problem of a file at once for
  CI. It reads no data folder, config or database. Each finding has a
  ``code`` and, where known, the group ``index`` and the ``field`` name.
  Conditions that need the current configuration are listed as
  ``unverified``. The CLI exits 0 when clean, 1 with findings.
* ``plan(data, desired) -> dict`` is read-only. Its ``plan_id`` covers the
  data folder, the exact ``group-ports.json`` bytes and the desired settings.
* ``apply(data, desired, confirm, *, approve_policy=None, approve_create=None) -> dict`` holds ``gui-instance.lock`` (the
  GUI's owner lock) for the whole change, recomputes the plan, refuses a stale
  ``confirm``, writes a private backup, creates missing stopped groups marked
  ``create: true`` (with separate ``approve_create``) and saves each group through
  ``GroupPorts`` using its validator/writer and separately approved destination
  rules, verifies the result by reopening the file and rolls back only its own writes.
* Errors are ``PlanError(code, index=None)``. The CLI prints
  ``{"error": code[, "index": n]}`` to stderr and exits with 2. Messages never
  contain input values, proxy addresses or counters.

The file edits ``SAFE_FIELDS``, creates missing stopped groups when ``create``
is explicitly ``true`` with ``id``, ``name`` and ``port``, and optionally sets or
replaces ordered destination rules. It cannot remove a policy, start listeners
or supply selections, target IDs, usage counters or reservations.
"""
from __future__ import annotations

import argparse
from contextlib import ExitStack, closing
import hashlib
from itertools import zip_longest
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import time

from . import group_ports
from proxy_workbench.base import route_policy
from proxy_workbench.base.held import patiently
from proxy_workbench.base.storage.backup_guard import contains_credential
from proxy_workbench.base.maintenance import exclusive_lock


SCHEMA = 1
MAX_BYTES = 256 * 1024
MAX_GROUPS = 256
SAFE_FIELDS = ('name', 'port', 'protocol', 'country', 'max_latency', 'tag', 'pool_id', 'limit_bytes', 'period')
_REQUIRED_CREATE_FIELDS = ('name', 'port')
_CREATE_DEFAULTS = dict(protocol='all', country='', max_latency=0, tag='', pool_id='',
                        limit_bytes=None, period='total')
# The internal route_policy field is never accepted directly. Destinations
# go through the policy validator, a separate confirmation and policy-set.
_INPUT_FIELDS = frozenset(('id', 'create', *SAFE_FIELDS, 'destinations'))
_KEPT = ('selection', 'route_policy', 'target_id', 'used_bytes', 'period_start')
LOCK = 'gui-instance.lock'
BACKUPS = 'group-plan-backups'
_PARK_PORTS = range(65535, 1023, -1)


class PlanError(ValueError):
    def __init__(self, code, index=None):
        self.code, self.index = code, index
        super().__init__(code)

    def payload(self):
        return dict(error=self.code) if self.index is None else dict(error=self.code, index=self.index)


def _no_constant(_name):
    raise ValueError('invalid_number')


def _loads(raw, hook=route_policy.unique_fields):
    try:
        text = raw.decode('utf-8')
    except UnicodeError:
        raise PlanError('invalid_encoding') from None
    if not text.lstrip().startswith('{'):
        # YAML block syntax, comments or a document marker. Not a parser here.
        raise PlanError('json_subset_required')
    try:
        return json.loads(text, object_pairs_hook=hook, parse_constant=_no_constant)
    except json.JSONDecodeError as exc:
        # Only the position is kept, never the text around it.
        error = PlanError('invalid_json')
        # Before Python 3.13 the decoder points at the closing delimiter
        # rather than the trailing comma. Report the same offending byte.
        prefix = text[:exc.pos].rstrip()
        if text[exc.pos:exc.pos + 1] in ('}', ']') and prefix.endswith(','):
            error.position = dict(line=prefix.count('\n') + 1, column=len(prefix.rsplit('\n', 1)[-1]))
        else:
            error.position = dict(line=exc.lineno, column=exc.colno)
        raise error from None
    except ValueError as exc:
        raise PlanError('duplicate_field' if str(exc) == 'duplicate_field' else 'invalid_json') from None
    except RecursionError:
        raise PlanError('invalid_json') from None


def _read_raw(path):
    path = Path(path)
    try:
        if path.is_symlink() or not path.is_file():
            raise PlanError('invalid_file')
        def _open_checked():
            if path.is_symlink() or not path.is_file():
                raise PlanError('invalid_file')
            return path.open('rb')
        with patiently(_open_checked) as stream:
            raw = stream.read(MAX_BYTES + 1)
    except OSError:
        raise PlanError('invalid_file') from None
    if len(raw) > MAX_BYTES:
        raise PlanError('file_too_large')
    return raw


def read_desired(path):
    """Return {'groups': [{'id': ..., field: value}, ...]} from a checked local file."""
    return parse_desired(_loads(_read_raw(path)))


# Field names that may appear in findings. Any other key is input text.
_NAMEABLE = frozenset(('schema', 'groups', *_INPUT_FIELDS, *_KEPT, 'members', 'running', 'host', 'reserved'))
# Codes that plan/apply have always raised with the group index.
_INDEXED = frozenset(('invalid_group', 'unsupported_field', 'duplicate_group', 'invalid_policy'))
_TYPES = dict(name=(str,), tag=(str,), pool_id=(str,), protocol=(str,), country=(str,), period=(str,),
              port=(int,), max_latency=(int,), limit_bytes=(int, type(None)))
# A valid group the static check changes one field at a time.
_BASELINE = dict(id='0' * 16, name='check', port=1, protocol='all', country='', max_latency=0, tag='',
                 pool_id='', limit_bytes=None, period='total', selection=None, used_bytes=0, period_start=None)


def _finding(code, index=None, field=None, **extra):
    result = dict(code=code)
    if index is not None:
        result['index'] = index
    if field is not None:
        result['field'] = field if field in _NAMEABLE else None
    result.update(extra)
    return result


def _secrets(doc):
    """Locate credentials as precisely as possible, without returning them."""
    found = False
    for key, value in doc.items():
        if key != 'groups' and contains_credential({key: value}):
            found = True
            yield _finding('secret_in_file', field=key)
    groups = doc.get('groups')
    for index, item in enumerate(groups if isinstance(groups, list) else ()):
        if not contains_credential(item if isinstance(item, dict) else [item]):
            continue
        found = True
        pairs = [key for key, value in item.items() if contains_credential({key: value})] \
            if isinstance(item, dict) else []
        for key in pairs:
            yield _finding('secret_in_file', index, key)
        if not pairs:
            yield _finding('secret_in_file', index)
    if not found:
        yield _finding('secret_in_file')


def _structure(doc):
    """Findings shared by plan/apply and check, in the order plan has always refused them."""
    if not isinstance(doc, dict):
        yield _finding('invalid_document')
        return
    for key in ('schema', 'groups'):
        if key not in doc:
            yield _finding('invalid_document', field=key, reason='missing')
    for key in doc:
        if key not in ('schema', 'groups'):
            yield _finding('invalid_document', field=key, reason='unsupported')
    if 'schema' in doc and (type(doc['schema']) is not int or doc['schema'] != SCHEMA):
        yield _finding('invalid_document', field='schema',
                       reason='invalid_value' if type(doc['schema']) is int else 'invalid_type')
    groups = doc.get('groups')
    if 'groups' in doc and not isinstance(groups, list):
        yield _finding('invalid_document', field='groups', reason='invalid_type')
    elif isinstance(groups, list) and len(groups) > MAX_GROUPS:
        yield _finding('invalid_document', field='groups', reason='too_many', limit=MAX_GROUPS)
    if contains_credential(doc):
        yield from _secrets(doc)
    first = {}
    for index, item in enumerate(groups if isinstance(groups, list) else ()):
        if not isinstance(item, dict):
            yield _finding('invalid_group', index, reason='invalid_type')
            continue
        if 'id' not in item:
            yield _finding('invalid_group', index, 'id', reason='missing')
            continue
        for key in item:
            if key not in _INPUT_FIELDS:
                yield _finding('unsupported_field', index, key)
        if 'create' in item and type(item['create']) is not bool:
            yield _finding('invalid_group', index, 'create', reason='invalid_type')
        elif item.get('create') is True:
            for required in _REQUIRED_CREATE_FIELDS:
                if required not in item:
                    yield _finding('invalid_group', index, required, reason='missing')
        if 'destinations' in item:
            try:
                # Reject encoded JSON strings and null. Neither may act as a
                # back door to policy-clear or override the outer parser.
                if not isinstance(item['destinations'], dict):
                    raise ValueError
                route_policy.Policy(item['destinations'])
            except ValueError:
                yield _finding('invalid_policy', index, 'destinations')
        identifier = item['id']
        if not isinstance(identifier, str) or not group_ports._ID.fullmatch(identifier):
            yield _finding('invalid_group', index, 'id',
                           reason='invalid_value' if isinstance(identifier, str) else 'invalid_type')
        elif identifier in first:
            yield _finding('duplicate_group', index, 'id', first=first[identifier])
        else:
            first[identifier] = index


def parse_desired(doc):
    for problem in _structure(doc):
        code = problem['code']
        raise PlanError(code, problem.get('index') if code in _INDEXED else None)
    result = []
    for item in doc['groups']:
        entry = dict(item)
        if isinstance(entry.get('country'), str):
            entry['country'] = entry['country'].strip().upper()
        result.append(entry)
    return dict(groups=result)


class _Pairs(dict):
    """A JSON object that remembers duplicate keys instead of refusing them."""
    duplicates = ()


def _collect_pairs(pairs):
    result, duplicates = _Pairs(), []
    for key, value in pairs:
        if key in result:
            duplicates.append(key)
        else:
            result[key] = value
    result.duplicates = duplicates
    return result


def _has_duplicates(value):
    if isinstance(value, dict):
        return bool(getattr(value, 'duplicates', ())) or any(_has_duplicates(item) for item in value.values())
    if isinstance(value, list):
        return any(_has_duplicates(item) for item in value)
    return False


def _duplicate_keys(doc):
    if not isinstance(doc, dict):
        return
    for key in getattr(doc, 'duplicates', ()):
        yield _finding('duplicate_field', field=key)
    for key, value in doc.items():
        if key != 'groups' and _has_duplicates(value):
            yield _finding('duplicate_field', field=key, nested=True)
    groups = doc.get('groups')
    for index, item in enumerate(groups if isinstance(groups, list) else ()):
        if not isinstance(item, dict):
            if _has_duplicates(item):
                yield _finding('duplicate_field', index)
            continue
        for key in getattr(item, 'duplicates', ()):
            yield _finding('duplicate_field', index, key)
        for key, value in item.items():
            if _has_duplicates(value):
                yield _finding('duplicate_field', index, key, nested=True)


def _value_problem(key, value):
    """'invalid_type', 'invalid_value' or None, judged by the manager's own validator."""
    if type(value) is bool or not isinstance(value, _TYPES[key]):
        return 'invalid_type'
    if key == 'country':
        value = value.strip().upper()
    try:
        group_ports._validate(dict(_BASELINE, **{key: value}))
    except (group_ports.GroupPortError, ValueError, TypeError, KeyError):
        return 'invalid_value'
    return None


def _values(groups, skip):
    """Field values and static port conflicts between the listed groups."""
    ports = {}
    for index, item in enumerate(groups):
        if not isinstance(item, dict):
            continue
        for key in SAFE_FIELDS:
            if key in item:
                problem = _value_problem(key, item[key])
                if problem:
                    yield _finding(problem, index, key)
        port = item.get('port')
        if index in skip or 'port' not in item or _value_problem('port', port):
            continue
        if port in ports:
            yield _finding('duplicate_port', index, 'port', first=ports[port])
        else:
            ports[port] = index


def _unverified(groups, skip):
    """What only plan can confirm against the current group-ports.json."""
    listed = [(index, item) for index, item in enumerate(groups)
              if isinstance(item, dict) and index not in skip]
    needs = (
        ('group_exists', 'id', [index for index, item in listed if item.get('create') is not True]),
        ('group_create', 'create', [index for index, item in listed if item.get('create') is True]),
        ('policy_change', 'destinations', [index for index, item in listed if 'destinations' in item]),
        ('port_unique_with_current', 'port', [index for index, item in listed if 'port' in item]),
        ('budget_usage_after_edit', 'limit_bytes',
         [index for index, item in listed if {'limit_bytes', 'period'} & set(item)]),
    )
    return [dict(code=code, field=field, indexes=indexes) for code, field, indexes in needs if indexes]


def check(path):
    """Static check of a desired settings file. Reads no data folder and changes nothing."""
    report = dict(format=1, ok=False, groups=0, errors=[], warnings=[], unverified=[])
    try:
        doc = _loads(_read_raw(path), hook=_collect_pairs)
    except PlanError as exc:
        report['errors'].append(_finding(exc.code, **getattr(exc, 'position', {})))
        return report
    errors = report['errors']
    errors.extend(_duplicate_keys(doc))
    errors.extend(_structure(doc))
    groups = doc.get('groups') if isinstance(doc, dict) else None
    groups = groups if isinstance(groups, list) else []
    # Groups whose identity is unclear are not compared or promised anything.
    skip = {problem['index'] for problem in errors if problem['code'] in ('invalid_group', 'duplicate_group')
            and problem.get('field', 'id') == 'id' and 'index' in problem}
    errors.extend(_values(groups, skip))
    report['groups'] = len(groups)
    if not groups and isinstance(doc, dict) and isinstance(doc.get('groups'), list):
        report['warnings'].append(_finding('no_groups'))
    for index, item in enumerate(groups):
        if isinstance(item, dict) and not (set(item) - {'id', 'create'}) and item.get('create') is not True:
            report['warnings'].append(_finding('no_fields', index))
    report['unverified'] = _unverified(groups, skip)
    report['ok'] = not errors
    return report


def _check_folder(data):
    data = Path(data)
    try:
        info = data.lstat()
    except OSError:
        raise PlanError('invalid_data') from None
    if not stat.S_ISDIR(info.st_mode):
        raise PlanError('invalid_data')
    if os.name != 'nt' and (info.st_uid != os.geteuid() or info.st_mode & 0o022):
        # Another account could swap files between the plan and the apply.
        raise PlanError('data_not_private')
    return data.resolve()


def _read_config(data):
    path = data / group_ports.CONFIG
    try:
        if path.is_symlink():
            raise PlanError('invalid_config')
        def _read_checked():
            if path.is_symlink():
                raise PlanError('invalid_config')
            return path.read_bytes()
        raw = patiently(_read_checked)
    except FileNotFoundError:
        return None, None, set()
    except OSError:
        raise PlanError('invalid_config') from None
    try:
        doc = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
        return raw, {group['id']: group for group in doc['groups']}, set(doc.get('reserved', []))
    except (ValueError, TypeError, KeyError, UnicodeError, RecursionError):
        raise PlanError('invalid_config') from None


def _open_manager(data):
    manager = group_ports.GroupPorts(data)
    try:
        # Public contract: a damaged or unreadable file refuses every action.
        manager.status()
    except group_ports.GroupPortError as exc:
        manager.close()
        raise PlanError('invalid_config' if exc.code == 'invalid_config' else exc.code) from None
    return manager


def _plan_id(data, raw, desired):
    digest = hashlib.sha256(b'proxy-workbench/group-plan/1\0')
    digest.update(str(data).encode('utf-8') + b'\0')
    digest.update(hashlib.sha256(raw or b'').digest())
    digest.update(json.dumps(desired, sort_keys=True, separators=(',', ':')).encode('utf-8'))
    return digest.hexdigest()


def _steps(current, changes, creates=None):
    """Order creates and saves so no intermediate file holds two groups on one port.

    A port swap is a cycle; one member is parked on an unused high port first.
    The parked value exists only in the file under the lock, never as a socket.
    """
    creates = creates or {}
    ports = {identifier: group['port'] for identifier, group in current.items()}
    final = (set(ports.values())
             | {fields['port'] for fields in changes.values() if 'port' in fields}
             | {group['port'] for group in creates.values()})
    pending_saves, pending_creates, steps, policies = {}, dict(creates), [], []
    for identifier, fields in changes.items():
        ordinary = fields.copy()
        if 'route_policy' in ordinary:
            policies.append(('policy-set', identifier, {'route_policy': ordinary.pop('route_policy')}))
        if ordinary:
            pending_saves[identifier] = ordinary
    while pending_saves or pending_creates:
        ready_saves = [
            identifier for identifier in sorted(pending_saves)
            if not any(port == pending_saves[identifier].get('port', ports[identifier]) and other != identifier
                       for other, port in ports.items())]
        ready_creates = [
            identifier for identifier in sorted(pending_creates)
            if pending_creates[identifier]['port'] not in ports.values()]
        if ready_saves or ready_creates:
            for identifier in ready_saves:
                fields = pending_saves.pop(identifier)
                steps.append(('save', identifier, fields))
                ports[identifier] = fields.get('port', ports[identifier])
            for identifier in ready_creates:
                group = pending_creates.pop(identifier)
                steps.append(('create', identifier, group))
                ports[identifier] = group['port']
            continue
        identifier = sorted(pending_saves)[0]
        park = next(port for port in _PARK_PORTS if port not in final and port not in ports.values())
        steps.append(('save', identifier, dict(port=park)))
        ports[identifier] = park
    return steps + policies


def _policy_change(previous, desired):
    """Compare ordered canonical rules without printing private destinations."""
    before = route_policy.Policy(previous).document()['rules'] if previous is not None else []
    after = desired['rules']
    if previous is not None and before == after:
        return None

    def summary(rules, default):
        allowed = sum(rule['action'] == 'allow' for rule in rules)
        return dict(default=default, allow=allowed, block=len(rules) - allowed)

    # A missing policy allows unmatched destinations. An installed policy,
    # including one with zero rules, blocks every unmatched destination.
    edits = []
    for position, (old, new) in enumerate(zip_longest(before, after, fillvalue={}), 1):
        if old != new:
            edits.append({'position': position, 'from': old.get('action'), 'to': new.get('action'),
                          'match_changed': old.get('match') != new.get('match')})
    return {'from': summary(before, 'allow' if previous is None else 'block'),
            'to': summary(after, 'block'), 'edits': edits}


def _compute(data, raw, current, desired):
    # Python callers may bypass read_desired. Recheck the same boundaries
    # and take a fresh copy before computing and executing the plan.
    desired = parse_desired({'schema': SCHEMA, **desired})
    changes, creates, report = {}, {}, []
    untouched = set(current) - {g['id'] for g in desired['groups']}
    final_ports = {identifier: group['port'] for identifier, group in current.items()}
    for index, item in enumerate(desired['groups']):
        identifier = item['id']
        if identifier not in current:
            if item.get('create') is not True:
                raise PlanError('unknown_group', index)
            candidate = dict(id=identifier, **_CREATE_DEFAULTS, selection=None, used_bytes=0, period_start=None)
            candidate.update({key: item[key] for key in SAFE_FIELDS if key in item})
            # Publish the approved policy with the group itself. Even a crash
            # immediately after creation must never leave an unrestricted port.
            if 'destinations' in item:
                candidate['route_policy'] = route_policy.Policy(item['destinations']).document()
            try:
                group_ports._validate(candidate)
                group_ports._validate_window(candidate)
            except (group_ports.GroupPortError, ValueError, TypeError, KeyError):
                raise PlanError('invalid_group', index) from None
            creates[identifier] = candidate
            diff = {key: {'from': None, 'to': candidate[key]} for key in SAFE_FIELDS}
            if 'route_policy' in candidate:
                diff['destinations'] = _policy_change(None, candidate['route_policy'])
            final_ports[identifier] = candidate['port']
            report.append(dict(id=identifier, action='create', name=candidate['name'], stopped=True, changes=diff))
            continue
        before = current[identifier]
        after = dict(before, **{key: item[key] for key in SAFE_FIELDS if key in item})
        try:
            group_ports._validate(after)
        except (group_ports.GroupPortError, ValueError, TypeError, KeyError):
            raise PlanError('invalid_group', index) from None
        fields = {key: item[key] for key in SAFE_FIELDS if key in item and item[key] != before[key]}
        diff = {key: {'from': before[key], 'to': value} for key, value in fields.items()}
        if 'destinations' in item:
            policy = route_policy.Policy(item['destinations']).document()
            policy_diff = _policy_change(before.get('route_policy'), policy)
            if policy_diff:
                fields['route_policy'] = policy
                diff['destinations'] = policy_diff
        final_ports[identifier] = after['port']
        if fields:
            changes[identifier] = fields
            entry = dict(id=identifier, name=after['name'], changes=diff)
            if {'limit_bytes', 'period'} & set(fields):
                # The manager keeps usage of the current window and charges an
                # unresolved reservation in full. Nothing is reset here.
                entry['usage_kept'] = True
            report.append(entry)
    seen = {}
    for identifier, port in final_ports.items():
        if port in seen:
            raise PlanError('duplicate_port')
        seen[port] = identifier
    step_list = _steps(current, changes, creates) if (changes or creates) else []
    result = dict(plan_id=_plan_id(data, raw, desired), changes=report,
                  unchanged=len(desired['groups']) - len(report), untouched=len(untouched),
                  steps=len(step_list))
    if creates:
        result['created'] = len(creates)
        result['create_id'] = hashlib.sha256(
            b'proxy-workbench/group-plan/create/1\0' + result['plan_id'].encode('ascii')).hexdigest()
    if any('destinations' in entry['changes'] for entry in report):
        result['policy_id'] = hashlib.sha256(
            b'proxy-workbench/group-plan/policy/1\0' + result['plan_id'].encode('ascii')).hexdigest()
    return result, changes, creates


def _load(data):
    """Current groups, after the manager itself accepted the same bytes."""
    raw, current, held = _read_config(data)
    if current is None:
        return None, {}, set()
    with closing(_open_manager(data)):
        pass
    if _read_config(data)[0] != raw:
        raise PlanError('config_changed')
    return raw, current, held


def plan(data, desired):
    """Read-only preview. Opens no socket, takes no lock and writes nothing."""
    data = _check_folder(data)
    raw, current, _held = _load(data)
    return _compute(data, raw, current, desired)[0]


def _write_private(path, raw):
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0)
    descriptor = os.open(path, flags, 0o600)
    with os.fdopen(descriptor, 'wb') as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def _backup(data, raw, plan_id):
    folder = data / BACKUPS
    try:
        if folder.is_symlink():
            raise PlanError('invalid_backup_folder')
        folder.mkdir(mode=0o700, exist_ok=True)
        if not folder.is_dir():
            raise PlanError('invalid_backup_folder')
        stamp = time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())
        for attempt in range(100):
            name = f'group-ports-{stamp}-{plan_id[:12]}' + (f'-{attempt}' if attempt else '') + '.json'
            try:
                _write_private(folder / name, raw)
                return folder / name
            except FileExistsError:
                continue
    except OSError:
        pass
    raise PlanError('backup_failed')


def _require_stamp(path, expected):
    try:
        if group_ports._config_stamp(path) != expected:
            raise PlanError('config_changed')
    except OSError:
        raise PlanError('config_changed') from None


def _restore(data, raw, expected_stamp):
    path = data / group_ports.CONFIG
    if raw is None:
        def _unlink_checked():
            _require_stamp(path, expected_stamp)
            path.unlink()
        patiently(_unlink_checked)
        return not path.exists()
    handle = tempfile.NamedTemporaryFile('wb', dir=data, prefix=path.name + '.', suffix='.tmp', delete=False)
    try:
        with handle:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        # A writer could have replaced the file while the backup was staged.
        def _replace_checked():
            _require_stamp(path, expected_stamp)
            os.replace(handle.name, path)
        patiently(_replace_checked)
    except BaseException:
        try:
            patiently(lambda: os.unlink(handle.name))
        except OSError:
            pass
        raise
    return patiently(path.read_bytes) == raw


def _create_group(manager, group):
    """Add one new stopped group through the manager's validator and atomic writer."""
    with manager._lock:
        if manager._closed:
            raise group_ports.GroupPortError('closed')
        if manager._damaged:
            raise group_ports.GroupPortError('invalid_config')
        identifier = group['id']
        if identifier in manager._groups:
            raise group_ports.GroupPortError('invalid_group')
        if manager._listeners:
            raise group_ports.GroupPortError('stop_first')
        candidate = dict(group)
        group_ports._validate(candidate)
        if any(other['port'] == candidate['port'] for other in manager._groups.values()):
            raise group_ports.GroupPortError('duplicate_port')
        manager._write(identifier, candidate)


def _verify(data, before, held, changes, creates=None):
    creates = creates or {}
    _raw, after, held_after = _read_config(data)
    with closing(_open_manager(data)) as reopened:
        status = reopened.status()
        if any(item.get('running') for item in status['groups']) or reopened._listeners:
            return False
    if after is None or set(after) != set(before) | set(creates):
        return False
    for identifier, group in before.items():
        if (identifier in held) != (identifier in held_after) and not (
                identifier in held and {'limit_bytes', 'period'} & set(changes.get(identifier, {}))):
            # Only the manager's own budget edit may settle a reservation.
            return False
        expected = dict(group, **changes.get(identifier, {}))
        if any(after[identifier].get(key) != expected.get(key) for key in SAFE_FIELDS):
            return False
        if (after[identifier].get('route_policy') != expected.get('route_policy')
                or after[identifier].get('target_id', '') != group.get('target_id', '')
                or after[identifier]['selection'] != group['selection']):
            return False
        budget_edit = {'limit_bytes', 'period'} & set(changes.get(identifier, {}))
        if not budget_edit and any(after[identifier].get(key) != group.get(key)
                                   for key in ('used_bytes', 'period_start', 'spent_until')):
            return False
        if budget_edit and after[identifier]['used_bytes'] < group['used_bytes'] \
                and after[identifier]['period_start'] == group['period_start']:
            # Only an expired window may start again from zero.
            return False
    for identifier, group in creates.items():
        if identifier in held_after:
            return False
        if after[identifier] != group:
            return False
    return True


def apply(data, desired, confirm, *, approve_policy=None, approve_create=None):
    """Apply a previewed plan under the GUI owner lock. Preserve concurrent edits."""
    data = _check_folder(data)
    if not isinstance(confirm, str) or len(confirm) != 64:
        raise PlanError('confirmation_required')
    lock = data / LOCK
    if lock.is_symlink():
        raise PlanError('invalid_lock')
    with ExitStack() as stack:
        try:
            stack.enter_context(exclusive_lock(lock))
        except RuntimeError:
            # The GUI keeps its manager and any running listener for its whole life.
            raise PlanError('gui_or_manager_busy') from None
        return _apply_locked(data, desired, confirm, approve_policy, approve_create)


def _apply_locked(data, desired, confirm, approve_policy, approve_create):
    raw, current, held = _load(data)
    report, changes, creates = _compute(data, raw, current, desired)
    if report['plan_id'] != confirm:
        raise PlanError('stale_plan')
    if 'create_id' in report and approve_create is None:
        raise PlanError('create_confirmation_required')
    if approve_create != report.get('create_id'):
        raise PlanError('stale_create')
    if 'policy_id' in report and approve_policy is None:
        raise PlanError('policy_confirmation_required')
    if approve_policy != report.get('policy_id'):
        raise PlanError('stale_policy')
    if not changes and not creates:
        return dict(applied=False, plan_id=confirm, changed=0, created=0, backup=None)
    backup = _backup(data, raw, confirm) if raw is not None else None
    manager = _open_manager(data)
    initial_stamp = manager._config_stamp
    failure = None
    try:
        if _read_config(data)[0] != raw:
            raise PlanError('config_changed')
        if manager._listeners:
            raise PlanError('stop_first')
        for operation, identifier, fields in _steps(current, changes, creates):
            if operation == 'create':
                _create_group(manager, fields)
            elif operation == 'policy-set':
                manager.action(dict(action='policy-set', id=identifier, policy=fields['route_policy']))
            else:
                manager.action(dict(fields, action='save', id=identifier))
    except group_ports.GroupPortError as exc:
        failure = exc.code
    except (PlanError, OSError, ValueError) as exc:
        failure = getattr(exc, 'code', 'storage_failed')
    finally:
        manager.close()
    if failure is None:
        try:
            if not _verify(data, current, held, changes, creates):
                failure = 'verification_failed'
        except PlanError as exc:
            failure = exc.code
    # _write updates this stamp only after a successful atomic replacement.
    # A refused first write owns nothing, and external edits are never ours
    # to delete or replace, even when they caused the verification failure.
    last_stamp = manager._config_stamp
    _require_stamp(manager.path, last_stamp)
    if failure is not None:
        if last_stamp == initial_stamp:
            raise PlanError(failure)
        try:
            restored = _restore(data, raw, last_stamp)
        except OSError:
            restored = False
        raise PlanError(failure if restored else 'rollback_failed')
    return dict(applied=True, plan_id=confirm, changed=len(set(changes) | set(creates)),
                created=len(creates), backup=f'{BACKUPS}/{backup.name}' if backup is not None else None)


def export(data, *, group=None, tag=None):
    """Export matching public settings, without counters, members or rules."""
    for value, maximum in ((group, 80), (tag, 40)):
        if value is not None and not group_ports._label(value, maximum):
            raise PlanError('invalid_filter')
    data = _check_folder(data)
    _raw, current, _held = _read_config(data)
    if current is not None:
        with closing(_open_manager(data)):
            pass
    groups = []
    for identifier, item in (current or {}).items():
        if group is not None and item['name'].casefold() != group.casefold():
            continue
        if tag is not None and item['tag'].casefold() != tag.casefold():
            continue
        groups.append(dict(id=identifier, **{key: item[key] for key in SAFE_FIELDS}))
    if not groups and (group is not None or tag is not None):
        raise PlanError('no_matching_groups')
    return dict(schema=SCHEMA, groups=groups)


def main(argv=None):
    parser = argparse.ArgumentParser(description='Plan and apply declarative group port settings.',
                                     prog='python -m proxy_workbench.group_plan')
    commands = parser.add_subparsers(dest='command', required=True)
    checker = commands.add_parser('check', help='Check a settings file offline, without a data folder')
    checker.add_argument('file', type=Path, help='JSON (YAML-compatible) settings file')
    checker.add_argument('--strict', action='store_true', help='Also fail on warnings')
    for name in ('export', 'plan', 'apply'):
        command = commands.add_parser(name)
        command.add_argument('--data', type=Path, required=True, help='Data folder of the app')
        if name == 'export':
            command.add_argument('--group', help='Only include groups with this name')
            command.add_argument('--tag', help='Only include groups with this exact tag')
        else:
            command.add_argument('file', type=Path, help='JSON (YAML-compatible) settings file')
        if name == 'apply':
            command.add_argument('--confirm', required=True, help='plan_id printed by plan')
            command.add_argument('--approve-create',
                                 help='Separate create_id printed when new stopped groups will be created')
            command.add_argument('--approve-policy', help='Separate policy_id printed for destination rule changes')
    args = parser.parse_args(argv)
    if args.command == 'check':
        report = check(args.file)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report['ok'] and not (args.strict and report['warnings']) else 1
    try:
        if args.command == 'export':
            result = export(args.data, group=args.group, tag=args.tag)
        elif args.command == 'plan':
            result = plan(args.data, read_desired(args.file))
        else:
            result = apply(args.data, read_desired(args.file), args.confirm,
                           approve_policy=args.approve_policy, approve_create=args.approve_create)
    except PlanError as exc:
        print(json.dumps(exc.payload()), file=sys.stderr)
        return 2
    except OSError:
        print(json.dumps(dict(error='file_error')), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

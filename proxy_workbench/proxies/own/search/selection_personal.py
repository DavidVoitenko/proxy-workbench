"""One reusable selection per private store. Only the ordinary manual worker sends requests."""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time

from .. import check as personal_check, profiles as personal_profiles, recovery
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.base import secrets as vaults
from ..desk import MAX_ROWS, PREVIEW_SECONDS, PersonalError, in_use


def _members(conn, salt, ids=None):
    # Bind the original access, including its endpoint and credential handle,
    # without reading a password. New measurements do not affect membership.
    sql = vaults.SELECT
    params = ()
    if ids is not None:
        sql += ' WHERE id IN (SELECT value FROM json_each(?))'
        params = (json.dumps(ids),)
    for row in conn.execute(sql, params):
        yield row[0], row['access_revision'], recovery._digest(salt, 'member', *row)


def _saved(desk, storage):
    conn = desk._db[storage]
    if not recovery._has(conn, 'private_check_list'):
        return None
    row = conn.execute('SELECT salt,members FROM private_check_list WHERE slot=1').fetchone()
    if row is None:
        return None
    salt, members = row
    if (type(salt) is not bytes or len(salt) != 16 or type(members) is not bytes
            or not 1 <= len(members) <= MAX_ROWS * 32 or len(members) % 32):
        raise PersonalError('invalid_record')
    key = desk._file.unlock_id if storage == 'file' else desk._check_seed
    token = hmac.digest(key, b'check-list/' + storage.encode() + salt + members, 'sha256').hex()
    return dict(storage=storage, count=len(members) // 32, token=token), salt, members


def lists(desk):
    return [saved[0] for storage in desk._db if (saved := _saved(desk, storage))]


def _selected(desk, body):
    if (not isinstance(body['ids'], list) or not 1 <= len(body['ids']) <= MAX_ROWS or
            any(not isinstance(key, str) or not key.isascii() or not 1 <= len(key) <= 128 for key in body['ids'])):
        raise PersonalError('invalid_selection')
    rows = desk._selected(body, manual_check=True)
    if any(row['storage'] != body['storage'] for row in rows):
        raise PersonalError('mixed_storage')
    return rows


def _membership(desk, action, body):
    storage = body['storage']
    if storage not in desk._db:
        raise PersonalError('check_selection_changed')
    conn = desk._db[storage]
    with conn:
        conn.execute('BEGIN' if action == 'restore' else 'BEGIN IMMEDIATE')
        saved = _saved(desk, storage)
        if body['token'] != (saved[0]['token'] if saved else '') or (not saved and action != 'save'):
            raise PersonalError('check_selection_changed')
        if action == 'restore':
            info, salt, members = saved
            tags = [members[i:i + 32] for i in range(0, len(members), 32)]
            wanted = set(tags)
            found = {}
            # Never substitute a different login on the same endpoint or
            # silently shorten a selection after removal or rotation.
            for key, revision, tag in _members(conn, salt):
                if tag in wanted:
                    found[tag] = (key, revision)
            if len(found) != info['count']:
                raise PersonalError('check_selection_changed')
            result = dict(ids=[found[tag][0] for tag in tags],
                          expected_accesses=[[storage, found[tag][1]] for tag in tags])
            rows = _selected(desk, dict(result, storage=storage))
            if any(row['status'] in ('delete_pending', 'unavailable') for row in rows):
                raise PersonalError('check_selection_changed')
            return result
        if action == 'forget':
            conn.execute('DELETE FROM private_check_list WHERE slot=1')
        else:
            rows = _selected(desk, body)
            if any(row['status'] in ('delete_pending', 'unavailable') for row in rows):
                raise PersonalError('check_selection_changed')
            salt = secrets.token_bytes(16)
            tags = {key: tag for key, _, tag in _members(conn, salt, body['ids'])}
            members = b''.join(tags[row['id']] for row in rows)
            conn.execute("""CREATE TABLE IF NOT EXISTS private_check_list(
                slot INTEGER PRIMARY KEY CHECK(slot=1),salt BLOB NOT NULL,members BLOB NOT NULL)""")
            conn.execute('INSERT OR REPLACE INTO private_check_list VALUES(1,?,?)', (salt, members))
    if storage == 'file':
        desk._save_file()
    return dict(check_lists=lists(desk))


def exhausted(desk, rows):
    """Include crash reservations in the same account cap used by My proxies."""
    result = set()
    for storage in {row['storage'] for row in rows if row['limit_mb']}:
        conn = desk._db[storage]
        ids = json.dumps([row['id'] for row in rows if row['storage'] == storage and row['limit_mb']])
        for table, field in (('private_traffic', 'bytes'), ('private_holds', 'ceiling')):
            if recovery._has(conn, table):
                result.update(row[0] for row in conn.execute(f"""
                    SELECT p.id FROM json_each(?) j CROSS JOIN personal p ON p.id=j.value
                    CROSS JOIN {table} t ON t.id=p.id WHERE t.{field} >= p.limit_mb * 1000000
                """, (ids,)))
    return result


def _skip(desk, row, task, minutes, age, now, rules, limited, stamp):
    status = row['status']
    if status in ('expired', 'delete_pending', 'unavailable', 'auth_failed', 'auth_required'):
        return status
    if in_use(desk.listener, row['id']):
        return 'active'
    if row['id'] in limited:
        return 'limit'
    if rules.match(row['proxy']):
        return 'blocked'
    history = row.get('history') or {}
    if history.get('quarantined'):
        return 'quarantine'
    if (row['checked_at'] or 0) > now:
        return 'future'
    if age is None:
        if status != 'unchecked' or row['checked_at'] is not None or history.get('sites'):
            return 'checked'
    elif stamp is not None and stamp > now - age * 60:
        return 'recent'
    if (history.get('trimmed_at') or 0) > now - max(age or 0, minutes) * 60:
        return 'incomplete'
    if not next(personal_profiles.eligible([row], task, minutes, False, now), None):
        return 'interval'
    return None


def _review(desk, body, launch_limits):
    raw, age, keep = body['spec'], body['age_min'], body['keep_remaining']
    if (type(raw) is not dict or set(raw) - {'target', 'expected_status', 'contains', 'reference',
            'reference_pair', 'ipv6_pin', 'interval_min', 'exit_lookup'} or type(keep) is not bool
            or (age is not None and (type(age) is not int or not 15 <= age <= 10080))):
        raise PersonalError('invalid_request')
    if keep and body['storage'] == 'session':
        raise PersonalError('check_plan_storage')
    starting = body['action'] == 'start'
    preview = desk._selection_preview
    if starting and (not preview or preview[0] != body['token'] or preview[1] <= time.monotonic()):
        raise PersonalError('check_selection_changed')
    desk._selection_preview = None
    rows = _selected(desk, body)
    storage = body['storage']
    try:
        spec = personal_check.with_saved_reference(desk.path.parent, raw, desk._db)
        task, config, minutes = personal_profiles.validate(spec)
        task = personal_check.bind_manual_ca(desk.path.parent, task, config)
    except (ValueError, KeyError, TypeError):
        raise PersonalError('invalid_target') from None
    rules = proxytool.load_local_denylist(desk.path.parent)
    if rules.error:
        raise PersonalError('invalid_denylist')
    limited = exhausted(desk, rows)
    decisions, ready = [], []
    now = time.time()
    for row in rows:
        sites = (row.get('history') or {}).get('sites', ())
        stamp = next((site['checked_at'] for site in sites if site['profile_id'] == task), None)
        reason = _skip(desk, row, task, minutes, age, now, rules, limited, stamp)
        decisions.append(dict(skipped=reason, checked_at=stamp if age is not None else row['checked_at']))
        if reason is None:
            ready.append(row)
    if ready:
        if desk._remaining or recovery.Saved.load(desk, storage):
            raise PersonalError('check_plan_exists')
        recovery.check_delay(desk, ready, config)
    # A single short-lived digest is sufficient. Keep addresses, target URLs,
    # references and secret handles out of both the ticket and the response.
    key = desk._file.unlock_id if storage == 'file' else desk._check_seed
    identities = dict(recovery._bindings(desk._db[storage], key, body['ids']))
    saved = _saved(desk, storage)
    bound = [storage, saved[0]['token'] if saved else None, age, keep, raw, task, decisions,
             desk._admission_limits(ready), [identities[row['id']].hex() for row in rows]]
    digest = hashlib.sha256(json.dumps(bound, sort_keys=True, separators=(',', ':')).encode()).digest()
    if not starting:
        token = secrets.token_hex(16) if ready else None
        desk._selection_preview = (token, time.monotonic() + PREVIEW_SECONDS, digest) if ready else None
        return dict(rows=decisions, count=len(ready), token=token)
    if not ready or preview[1] <= time.monotonic() or not hmac.compare_digest(preview[2], digest):
        raise PersonalError('check_selection_changed')
    started = desk.start(ready, dict(spec, keep_remaining=keep), manual=True, launch_limits=launch_limits,
                         reviewed_task=task)
    # Keep the preview's skips visible after the panel refreshes. The queue
    # itself, including any saved remainder, contains only admitted entries.
    desk.progress['skipped'] += len(rows) - len(ready)
    return started


def action(desk, body, *, launch_limits=None):
    """PersonalDesk holds its mutex and excludes sync and other checks for all five actions."""
    op = body.get('action')
    if op not in ('save', 'restore', 'forget', 'preview', 'start'):
        raise PersonalError('invalid_request')
    fields = {'action', 'storage'}
    if op != 'preview':
        fields.add('token')
    if op in ('save', 'forget', 'start'):
        fields.add('confirm')
        if body.get('confirm') is not True:
            raise PersonalError('confirmation_required')
    if op in ('save', 'preview', 'start'):
        fields.update(('ids', 'expected_accesses'))
    if op in ('preview', 'start'):
        fields.update(('spec', 'age_min', 'keep_remaining'))
    if body.keys() != fields or body['storage'] not in ('file', 'system', 'session'):
        raise PersonalError('invalid_request')
    if op in ('preview', 'start'):
        return _review(desk, body, launch_limits)
    return _membership(desk, op, body)

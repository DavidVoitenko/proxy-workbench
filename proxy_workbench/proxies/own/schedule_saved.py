"""Private schedule selections inside the open encrypted file. No timer or grant."""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets

from . import profiles as personal_profiles, recovery as personal_recovery, schedule_recovery as recovery
from .search import selection_personal
from .desk import PersonalError


def _current(desk):
    vault = desk._file
    if vault is None:
        raise PersonalError('vault_locked')
    try:
        vault.require_current(vault.unlock_id)
    except Exception:
        raise PersonalError('vault_changed') from None
    return desk._db['file']


def _members(conn, ids, salt):
    # Include the endpoint and credential handle without reading a secret.
    # A completed row may receive a new measurement between cycles.
    tags = {key: tag for key, _, tag in selection_personal._members(conn, salt, ids)}
    if tags.keys() != set(ids):
        raise PersonalError('check_selection_changed')
    return hashlib.sha256(b''.join(tags[key] for key in ids)).hexdigest()


def _rows(desk):
    conn = _current(desk)
    if not personal_recovery._has(conn, 'private_schedule_plans'):
        return
    tails = personal_recovery._has(conn, 'private_schedule_tail')
    for key, payload in conn.execute('SELECT selection,payload FROM private_schedule_plans ORDER BY rowid'):
        if not isinstance(key, bytes) or len(key) != 32 or type(payload) is not str:
            raise PersonalError('invalid_record')
        tail = None
        if tails:
            tail = conn.execute('SELECT payload FROM private_schedule_tail WHERE selection=?', (key,)).fetchone()
        # A reviewed plan cannot be replayed against a later unlock or checkpoint.
        if tail and type(tail[0]) is not str:
            raise PersonalError('invalid_record')
        evidence = personal_recovery._digest(b'schedule/', payload, tail[0] if tail else None)
        token = hmac.digest(desk._file.unlock_id, key + evidence, 'sha256').hex()
        yield token, key, payload


def _read(key, payload):
    from .schedule import MAX_IDS, MAX_INTERVAL, MIN_INTERVAL, _PROFILE
    try:
        data = json.loads(payload)
        ids, task, minutes = data['ids'], data['profile_id'], data['interval_min']
        if (type(ids) is not list or not 1 <= len(ids) <= MAX_IDS
                or any(type(i) is not str or not 1 <= len(i) <= 128 or not i.isascii() for i in ids)
                or len(set(ids)) != len(ids) or not _PROFILE.fullmatch(task)
                or type(minutes) is not int or not MIN_INTERVAL <= minutes <= MAX_INTERVAL
                or type(data['restricted']) is not bool or len(bytes.fromhex(data['salt'])) != 16
                or len(bytes.fromhex(data['members'])) != 32 or len(bytes.fromhex(data['profile'])) != 32
                or recovery._key(data) != key):
            raise ValueError
        return data
    except (ValueError, KeyError, TypeError, RecursionError):
        raise PersonalError('invalid_record') from None


def _active(schedule, key):
    return any(p['storage'] == 'file' and p['vault']() is schedule.desk._file
               and recovery._key(p) == key for p in schedule.plans.values())


def find(schedule, token):
    if type(token) is not str or len(token) != 64 or not token.isascii():
        raise PersonalError('invalid_request')
    for expected, key, payload in _rows(schedule.desk):
        if hmac.compare_digest(token, expected) and not _active(schedule, key):
            return key, payload
    raise PersonalError('check_selection_changed')


def _review(schedule, data, listing):
    desk = schedule.desk
    ids = data['ids']
    rows = {r['id']: r for r in listing['items'] if r['storage'] == 'file'}
    if any(i not in rows for i in ids):
        return None, 'selection_changed'
    plan = dict(ids=tuple(ids), storage='file', profile_id=data['profile_id'], interval_min=data['interval_min'],
                revisions={i: rows[i]['revision'] for i in ids}, vault=schedule._file_ref(),
                fingerprint=bytes.fromhex(data['profile']), requires_network=data['restricted'])
    profile = next((p for p in listing['profiles'] if p['storage'] == 'file' and p['id'] == plan['profile_id']), None)
    if _members(desk._db['file'], ids, bytes.fromhex(data['salt'])) != data['members']:
        return None, 'revision_changed'
    reason = recovery.restore(desk, plan) or schedule._verify(plan, listing, profile)
    if not reason:
        # A manual check may have extended the site's wait after this queue
        # was sealed, or while the schedule was idle.
        _, config, _ = personal_profiles.validate(profile['spec'])
        try:
            personal_recovery.check_delay(desk, [plan], config)
        except PersonalError as exc:
            if exc.code != 'check_cooldown':
                raise
            plan['backoff_until'] = max(plan.get('backoff_until', 0), exc.retry_at)
    return plan, reason


def listing(schedule):
    desk = schedule.desk
    if desk._file is None:
        return []
    result = []
    current = None
    for token, key, payload in _rows(desk):
        if _active(schedule, key):
            continue
        row = dict(token=token)
        result.append(row)
        try:
            data = _read(key, payload)
            row.update(profile_id=data['profile_id'], interval_min=data['interval_min'], count=len(data['ids']))
            if current is None:
                current = desk.handle('list', {})
            plan, reason = _review(schedule, data, current)
            if reason:
                row.update(reason=reason)
                continue
            row.update(ids=list(plan['ids']), revisions=[plan['revisions'][i] for i in plan['ids']],
                       restricted=plan['requires_network'], pending=len(plan.get('tail', {})),
                       backoff_until=plan.get('backoff_until'), last=plan.get('last'))
        except PersonalError as exc:
            row.update(reason=exc.code)
    return result


def selection(schedule, token):
    data = _read(*find(schedule, token))
    return dict(storage='file', confirm=True, ids=data['ids'], profile_id=data['profile_id'],
                interval_min=data['interval_min'])


def attach(schedule, plan, listing):
    """Match ordinary confirmed creations too, including older clients."""
    from .schedule import MAX_PLANS
    desk = schedule.desk
    conn = _current(desk)
    key = recovery._key(plan)
    count = 0
    for _, existing, payload in _rows(desk):
        count += 1
        try:
            data = _read(existing, payload)
        except PersonalError:
            if existing == key:
                raise
            continue
        if existing == key:
            restored, reason = _review(schedule, data, listing)
            if reason:
                raise PersonalError('check_selection_changed')
            plan.update(restored, restored=True)
            return
        if data['profile_id'] == plan['profile_id'] and set(data['ids']) == set(plan['ids']):
            raise PersonalError('plan_exists')
    if count >= MAX_PLANS:
        raise PersonalError('plan_limit')
    # A legacy checkpoint has no recoverable full selection. The matching
    # confirmed request supplies it, but must still satisfy the old binding.
    reason = recovery.restore(desk, plan)
    if reason:
        return reason
    if plan.get('tail'):
        profile = next(p for p in listing['profiles'] if p['storage'] == 'file' and p['id'] == plan['profile_id'])
        reason = schedule._verify(plan, listing, profile)
        if reason:
            return reason
    salt = secrets.token_bytes(16)
    payload = dict(ids=plan['ids'], profile_id=plan['profile_id'], interval_min=plan['interval_min'],
                   salt=salt.hex(), members=_members(conn, plan['ids'], salt),
                   profile=plan['fingerprint'].hex(), restricted=plan.get('requires_network', False))
    with conn:
        conn.execute('CREATE TABLE IF NOT EXISTS private_schedule_plans('
                     'selection BLOB PRIMARY KEY, payload TEXT NOT NULL)')
        conn.execute('INSERT INTO private_schedule_plans VALUES(?,?)', (key, json.dumps(payload)))
    desk._save_file()


def restrict(desk, plan):
    """Persist only the requirement for fresh consent before accepting a grant."""
    if plan['storage'] != 'file' or 'device_timer' in plan:
        return
    conn = _current(desk)
    key = recovery._key(plan)
    row = conn.execute('SELECT payload FROM private_schedule_plans WHERE selection=?', (key,)).fetchone()
    if not row or plan['vault']() is not desk._file:
        raise PersonalError('check_selection_changed')
    data = _read(key, row[0])
    if not data['restricted']:
        data['restricted'] = True
        with conn:
            conn.execute('UPDATE private_schedule_plans SET payload=? WHERE selection=?', (json.dumps(data), key))
        desk._save_file()
    plan['requires_network'] = True


def forget(desk, key):
    conn = _current(desk)
    with conn:
        for table in ('private_schedule_plans', 'private_schedule_tail'):
            if personal_recovery._has(conn, table):
                conn.execute(f'DELETE FROM {table} WHERE selection=?', (key,))
    desk._save_file()

"""Named private checks. Save only in a live session or the unlocked encrypted file."""
from __future__ import annotations

import json
from urllib.parse import urlsplit

from . import check as personal_check, history as personal_history
from .desk import PersonalError


MAX_PROFILES = 50
# Old clients recompute every private_profiles key without a reference and
# reject the entire desk on a mismatch. Keep new rules out of that table.
_TABLES = ('private_profiles', 'private_reference_profiles', 'private_pair_profiles', 'private_ipv6_profiles')


def validate(body):
    target = body.get('target')
    lookup = body.get('exit_lookup', False)
    status = body.get('expected_status')
    if 'reference_pair' in body:
        status = body.get('expected_status', 200)
        if (lookup is not False or status != 200 or 'reference' in body or body.get('method', 'GET') != 'GET'
                or body.get('headers') or body.get('sha256') is not None):
            raise ValueError('invalid_target')
    if 'reference' in body:
        status = body.get('expected_status', 200)
        if lookup is not False or status != 200 or type(body['reference']) is not dict:
            raise ValueError('invalid_target')
    config = personal_check.check_config(target, status=status, contains=body.get('contains'))
    rule = config['targets'][0]
    if 'reference' in body:
        rule['reference'] = body['reference'].copy()
    if 'reference_pair' in body:
        rule['reference_pair'] = body['reference_pair']
    if 'ipv6_pin' in body:
        from . import check_ipv6 as personal_check_ipv6
        rule['ipv6_pin'] = personal_check_ipv6.pin(body)
    task = personal_history.profile_id(rule)
    minutes = body.get('interval_min', 0)
    if type(lookup) is not bool or (lookup and urlsplit(target).scheme != 'https'):
        raise PersonalError('invalid_echo')
    if type(minutes) is not int or not 0 <= minutes <= 10080:
        raise PersonalError('invalid_request')
    if 'check_certificates' in body:
        if type(body['check_certificates']) is not bool:
            raise ValueError('invalid_target')
        if body['check_certificates']:      # Never by itself: somebody pays for every connection of an own proxy.
            config['check_certificates'] = True
    config['exit_lookup'] = lookup
    return task, config, minutes


def _tables(conn):
    if conn is None:
        return []
    found = {row[0] for row in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name IN (?,?,?,?)", _TABLES)}
    return [table for table in _TABLES if table in found]


def entries(connections):
    rows = []
    for storage in ('session', 'file'):
        conn = connections.get(storage)
        tables = _tables(conn)
        if not tables:
            continue
        union = ' UNION ALL '.join(f'SELECT id, name, spec FROM {table}' for table in tables)
        for key, name, spec in conn.execute(union + ' ORDER BY name, id LIMIT ?', (MAX_PROFILES,)):
            try:
                fields = json.loads(spec)
                if not isinstance(fields, dict):
                    raise ValueError
                task, _, _ = validate(fields)
                if task != key or urlsplit(fields['target']).query:
                    raise ValueError
            except (ValueError, KeyError, TypeError, PersonalError):
                raise PersonalError('invalid_record') from None
            rows.append(dict(storage=storage, id=key, name=name, spec=fields))
    return rows


def change(desk, action, body):
    storage = body.get('storage')
    if storage not in ('session', 'file'):
        raise PersonalError('select_storage')
    conn = desk._store(storage).conn
    if action == 'profile-delete':
        if body.get('confirm') is not True or not isinstance(body.get('id'), str):
            raise PersonalError('invalid_selection')
        for table in _tables(conn):
            if conn.execute(f'DELETE FROM {table} WHERE id=?', (body['id'],)).rowcount == 1:
                return
        raise PersonalError('invalid_selection')
    name = body.get('name')
    if (not isinstance(name, str) or not name.strip() or len(name) > 80
            or not name.isprintable() or '://' in name or '@' in name):
        raise PersonalError('invalid_metadata')
    fields = {k: body[k] for k in ('target', 'expected_status', 'contains', 'interval_min', 'exit_lookup', 'reference')
              if k in body}
    if 'check_certificates' in body:
        if type(body['check_certificates']) is not bool:
            raise PersonalError('invalid_target')
        if body['check_certificates']:
            fields['check_certificates'] = True
    try:
        if 'ipv6_pin' in body:
            from . import check_ipv6 as personal_check_ipv6
            fields['ipv6_pin'] = personal_check_ipv6.pin(body)
        if 'reference_pair' in body:
            from . import pair as personal_pair
            pair = personal_pair.snapshot(desk.path.parent, body, desk._db)
            fields['reference_pair'] = pair['reference_pair']
        task, _, _ = validate(fields)
        if urlsplit(fields['target']).query:
            raise ValueError
    except (ValueError, KeyError, TypeError):
        raise PersonalError('invalid_target') from None
    table = 'private_reference_profiles' if 'reference' in fields else 'private_profiles'
    if 'reference_pair' in fields:
        table = 'private_pair_profiles'
    if 'ipv6_pin' in fields:
        table = 'private_ipv6_profiles'
    with conn:
        conn.execute('BEGIN IMMEDIATE')
        conn.execute(f"""CREATE TABLE IF NOT EXISTS {table}(
            id TEXT PRIMARY KEY, name TEXT NOT NULL, spec TEXT NOT NULL)""")
        count = sum(conn.execute(f'SELECT count(*) FROM {source} WHERE id!=?', (task,)).fetchone()[0]
                    for source in _tables(conn))
        if count >= MAX_PROFILES:
            raise PersonalError('profile_limit')
        conn.execute(f'INSERT INTO {table} VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET '
                     'name=excluded.name,spec=excluded.spec', (task, name.strip(), json.dumps(fields)))


def eligible(items, task, minutes, retry, now):
    """Respect cooldown and skip automatic checks of quarantined accounts."""
    for item in items:
        history = item.get('history') or {}
        if history.get('quarantined') and not retry:
            continue
        if minutes:
            threshold = now - minutes * 60
            if (history.get('trimmed_at') or 0) > threshold:
                continue
            if any(site['profile_id'] == task and site['checked_at'] > threshold
                   for site in history.get('sites', ())):
                continue
        yield item

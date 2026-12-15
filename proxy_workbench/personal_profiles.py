"""Named private checks. Save only in a live session or the unlocked encrypted file."""
from __future__ import annotations

import json
from urllib.parse import urlsplit

from . import personal_check, personal_history
from .personal import PersonalError


MAX_PROFILES = 50


def validate(body):
    target = body.get('target')
    config = personal_check.check_config(target, status=body.get('expected_status'), contains=body.get('contains'))
    task = personal_history.profile_id(config['targets'][0])
    lookup = body.get('exit_lookup', False)
    minutes = body.get('interval_min', 0)
    if type(lookup) is not bool or (lookup and urlsplit(target).scheme != 'https'):
        raise PersonalError('invalid_echo')
    if type(minutes) is not int or not 0 <= minutes <= 10080:
        raise PersonalError('invalid_request')
    config['exit_lookup'] = lookup
    return task, config, minutes


def _exists(conn):
    return conn is not None and conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='private_profiles'").fetchone() is not None


def entries(connections):
    rows = []
    for storage in ('session', 'file'):
        conn = connections.get(storage)
        if not _exists(conn):
            continue
        for key, name, spec in conn.execute(
                'SELECT id, name, spec FROM private_profiles ORDER BY name, id LIMIT ?', (MAX_PROFILES,)):
            fields = json.loads(spec)
            task, _, _ = validate(fields)
            if task != key or urlsplit(fields['target']).query:
                raise PersonalError('invalid_record')
            rows.append(dict(storage=storage, id=key, name=name, spec=fields))
    return rows


def change(desk, action, body):
    storage = body.get('storage')
    if storage not in ('session', 'file'):
        raise PersonalError('select_storage')
    conn = desk._store(storage).conn
    if action == 'profile-delete':
        if (body.get('confirm') is not True or not isinstance(body.get('id'), str)
                or not _exists(conn) or conn.execute('DELETE FROM private_profiles WHERE id=?',
                                                      (body['id'],)).rowcount != 1):
            raise PersonalError('invalid_selection')
        return
    name = body.get('name')
    if (not isinstance(name, str) or not name.strip() or len(name) > 80
            or not name.isprintable() or '://' in name or '@' in name):
        raise PersonalError('invalid_metadata')
    fields = {k: body[k] for k in ('target', 'expected_status', 'contains', 'interval_min', 'exit_lookup')
              if k in body}
    try:
        task, _, _ = validate(fields)
        if urlsplit(fields['target']).query:
            raise ValueError
    except (ValueError, KeyError, TypeError):
        raise PersonalError('invalid_target') from None
    with conn:
        conn.execute('BEGIN IMMEDIATE')
        conn.execute("""CREATE TABLE IF NOT EXISTS private_profiles(
            id TEXT PRIMARY KEY, name TEXT NOT NULL, spec TEXT NOT NULL)""")
        if conn.execute('SELECT count(*) FROM private_profiles WHERE id!=?', (task,)).fetchone()[0] >= MAX_PROFILES:
            raise PersonalError('profile_limit')
        conn.execute('INSERT INTO private_profiles VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET '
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

"""Owner-approved Desktop defaults. Keep the consent with the private profile."""
from __future__ import annotations

import secrets

from . import pair as personal_pair, profiles as personal_profiles
from proxy_workbench.sites import reference_store
from .desk import PersonalError


def _defaults(connections, origin=None):
    for storage in ('session', 'file'):
        conn = connections.get(storage)
        if conn is None or not conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='private_pair_defaults'").fetchone():
            continue
        for key, profile, token in conn.execute('SELECT origin,profile,token FROM private_pair_defaults'):
            if origin is None or origin == key:
                yield key, storage, profile, token


def profiles(desk):
    """Annotate only Desktop listings. Scheduled specs and identities never change."""
    entries = personal_profiles.entries(desk._db)
    defaults = {}
    for origin, storage, key, token in _defaults(desk._db):
        defaults.setdefault(origin, {})[storage, key] = token
    for entry in entries:
        spec = entry['spec']
        if 'reference_pair' not in spec:
            continue
        origin, _ = reference_store._split(spec['target'])
        selected = defaults.get(origin, {})
        token = selected.get((entry['storage'], entry['id']))
        if token:
            entry['pair_default'] = token
            # A session choice made with the file locked may conflict on unlock.
            # Do not silently substitute either approval.
            try:
                personal_pair.snapshot(desk.path.parent, spec)
                entry['pair_active'] = len(selected) == 1
            except ValueError:
                entry['pair_active'] = False
    return entries


def resolve(data, target, request, connections):
    """Revalidate the visible pair and consent before profile pinning or dispatch."""
    pair = request.copy()
    token = pair.pop('default_token')
    origin, _ = personal_pair._keys(target, pair)
    saved = list(_defaults(connections or {}, origin))
    if len(saved) != 1 or saved[0][3] != token:
        raise PersonalError('pair_changed')
    _, storage, key, _ = saved[0]
    for entry in personal_profiles.entries(connections):
        if entry['storage'] == storage and entry['id'] == key and entry['spec'].get('reference_pair') == pair:
            try:
                # Deliberately skip saved-profile fallback for a *new* check.
                return personal_pair.snapshot(data, entry['spec'])['reference_pair']
            except ValueError:
                break
    raise PersonalError('pair_changed')


def action(desk, body):
    """Set or revoke one default. A replacement needs a separate explicit reset."""
    fields = {'action', 'id', 'storage', 'confirm'}
    if body.get('action') == 'remove':
        fields.add('token')
    if body.get('action') not in ('save', 'remove') or body.keys() != fields:
        raise PersonalError('invalid_request')
    if body['confirm'] is not True:
        raise PersonalError('confirmation_required')
    if desk.running:
        raise PersonalError('busy')
    storage, key = body['storage'], body['id']
    entry = next((p for p in personal_profiles.entries(desk._db)
                  if p['storage'] == storage and p['id'] == key), None)
    if not entry or 'reference_pair' not in entry['spec']:
        raise PersonalError('invalid_selection')
    spec = entry['spec']
    origin, _ = reference_store._split(spec['target'])
    conn = desk._db[storage]
    current = list(_defaults(desk._db, origin))
    if body['action'] == 'remove':
        if (origin, storage, key, body['token']) not in current:
            raise PersonalError('pair_changed')
        conn.execute('DELETE FROM private_pair_defaults WHERE origin=?', (origin,))
    else:
        if current:
            raise PersonalError('pair_changed')
        try:
            personal_pair.snapshot(desk.path.parent, spec)
        except ValueError:
            raise PersonalError('pair_changed') from None
        conn.execute("""CREATE TABLE IF NOT EXISTS private_pair_defaults(
            origin TEXT PRIMARY KEY, profile TEXT NOT NULL REFERENCES private_pair_profiles(id) ON DELETE CASCADE,
            token TEXT NOT NULL)""")
        conn.execute('INSERT INTO private_pair_defaults VALUES(?,?,?)', (origin, key, secrets.token_hex(16)))
    if storage == 'file':
        desk._save_file()
    return desk.listing()

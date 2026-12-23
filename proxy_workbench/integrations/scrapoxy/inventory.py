"""Reversible expiry changes for explicitly reviewed private Scrapoxy accounts."""
from __future__ import annotations

from collections import Counter
from datetime import date, timedelta
import hmac
import json
import re
import sqlite3
import time

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.providers import sync as provider_sync
from proxy_workbench.base import secrets as vaults


def _validate(desk, payload, fields):
    from .migration import _matches

    if (payload.keys() != {'ticket', 'storage', 'comparison'} | fields
            or payload['storage'] not in ('session', 'system', 'file')):
        raise personal.PersonalError('invalid_request')
    if (desk.closed or not _matches(desk, payload['ticket'])
            or time.monotonic() >= desk.ticket[1]):
        raise personal.PersonalError('preview_expired')
    if desk.running or desk.sync.busy:
        raise personal.PersonalError('busy')


def _choices(desk, payload):
    from .migration import _verify

    storage = payload['storage']
    inventory = {}
    _verify(desk, payload, inventory=inventory)
    if not inventory:
        return
    conn = desk._db[storage]
    linked = provider_sync.linked(conn)
    paused = {}
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='scrapoxy_paused'").fetchone():
        paused = {key: (previous, ended) for key, previous, ended in
                  conn.execute('SELECT id,previous,ended FROM scrapoxy_paused')}

    # Logins stay in the vault. Never ask the owner to choose between
    # indistinguishable labels for accounts sharing a private address.
    labels = Counter((row['proxy'], row['note']) for _, _, row in inventory.values())
    today = date.today()
    yesterday = (today - timedelta(days=1)).isoformat()
    for key, (category, binding, row) in inventory.items():
        if (key in linked or labels[row['proxy'], row['note']] != 1
                or category not in ('missing', 'unchanged')):
            continue
        item = personal._public(row, storage)
        if key in paused and item['expires'] == paused[key][1]:
            action, target = 'restore-expiry', paused[key][0]
            if target:
                target = date.fromisoformat(target).isoformat()
        elif category == 'missing' and item['status'] != 'expired':
            action, target = 'pause-missing', yesterday
        else:
            continue
        scope = ['scrapoxy-expiry-v1', payload['comparison'], action, target, binding, row]
        proof = hmac.digest(desk.ticket[0].encode('ascii'), json.dumps(scope).encode('ascii'), 'sha256')
        yield row, dict(action=action, approval=proof.hex(), proxy=item['proxy'], note=item['note'],
                        expires=item['expires'], target=target)


def review(desk, payload):
    """Only the private selection endpoint returns private display labels."""
    _validate(desk, payload, {'inventory'})
    choices = [choice for _, choice in _choices(desk, payload)]
    if time.monotonic() >= desk.ticket[1]:
        raise personal.PersonalError('preview_expired')
    return dict(choices=choices)


def _change(conn, row, choice):
    changed = conn.execute(
        "UPDATE personal SET expires=?,status='unchecked',checked_at=NULL,latency_ms=NULL,country=NULL "
        "WHERE id=? AND revision=? AND expires=? AND provider='Scrapoxy'",
        (choice['target'], row['id'], row['revision'], row['expires']))
    if changed.rowcount != 1:
        raise personal.PersonalError('preview_expired')
    if choice['action'] == 'pause-missing':
        conn.execute("""CREATE TABLE IF NOT EXISTS scrapoxy_paused(
            id TEXT PRIMARY KEY REFERENCES personal(id) ON DELETE CASCADE,
            previous TEXT NOT NULL, ended TEXT NOT NULL)""")
        # A manual edit supersedes a saved expiry, even if changed back later.
        # Restoring the expiry also consumes this record in the same transaction.
        conn.execute("""CREATE TRIGGER IF NOT EXISTS scrapoxy_expiry_edit
            AFTER UPDATE OF expires,provider ON personal
            WHEN NEW.expires<>OLD.expires OR NEW.provider<>OLD.provider
            BEGIN DELETE FROM scrapoxy_paused WHERE id=OLD.id; END""")
        conn.execute('INSERT INTO scrapoxy_paused VALUES(?,?,?)',
                     (row['id'], row['expires'], choice['target']))


def apply(desk, payload):
    _validate(desk, payload, {'action', 'approval', 'confirm'})
    if payload['confirm'] is not True:
        raise personal.PersonalError('confirmation_required')
    if type(payload['approval']) is not str or not re.fullmatch('[a-f0-9]{64}', payload['approval']):
        raise personal.PersonalError('invalid_request')
    storage = payload['storage']
    if storage not in desk._db:
        raise personal.PersonalError('preview_expired')
    conn = desk._db[storage]
    try:
        with conn:
            conn.execute('BEGIN IMMEDIATE')
            match = next(((row, choice) for row, choice in _choices(desk, payload)
                          if choice['action'] == payload['action']
                          and hmac.compare_digest(choice['approval'], payload['approval'])), None)
            if not match:
                raise personal.PersonalError('preview_expired')
            row, choice = match
            item, = desk._selected(dict(ids=[row['id']], expected_accesses=[[storage, row['revision']]]))
            if personal.in_use(desk.listener, row['id']) or 'reserved_bytes' in item:
                raise personal.PersonalError('disconnect_first')
            _change(conn, row, choice)
            if time.monotonic() >= desk.ticket[1]:
                raise personal.PersonalError('preview_expired')
        if storage == 'file':
            desk._save_file()
        desk._forget()
        return dict(changed=1)
    except (sqlite3.Error, vaults.SecretError, OSError, ValueError):
        raise personal.PersonalError('unavailable') from None

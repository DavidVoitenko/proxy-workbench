"""One explicit selection inside the unlocked encrypted personal database."""
from __future__ import annotations

import hmac
import json
import re
import sqlite3

from . import file_vault, personal


def current(desk):
    if desk._file is None:
        raise personal.PersonalError('vault_unavailable')
    try:
        desk._file.require_current(desk._file.unlock_id)
    except file_vault.VaultError as exc:
        raise personal.PersonalError(str(exc)) from None
    return desk._db['file']


def read(desk):
    conn = current(desk)
    matches = {}
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='scrapoxy_group'").fetchone():
        for line, key, revision in conn.execute(
                'SELECT line, id, revision FROM scrapoxy_group ORDER BY line LIMIT ?', (personal.MAX_ROWS + 1,)):
            if (type(line) is not int or not 1 <= line <= 2**31 or line in matches
                    or type(key) is not str or not re.fullmatch('acc_[0-9a-f]{24}', key)
                    or type(revision) is not int or revision < 1 or len(matches) >= personal.MAX_ROWS):
                raise personal.PersonalError('invalid_record')
            matches[line] = key, revision
    clients = None
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='scrapoxy_clients'").fetchone():
        rows = conn.execute(
            'SELECT line, country, port FROM scrapoxy_clients ORDER BY line LIMIT 9').fetchall()
        if rows:
            if (not 2 <= len(rows) <= 8 or len({line for line, _, _ in rows}) != len(rows)
                    or any(type(line) is not int or line not in matches
                           or type(country) is not str or not re.fullmatch('[A-Z]{2}', country) or country == 'ZZ'
                           or type(port) is not int or not 1024 <= port <= 65535 or port != rows[0][2]
                           for line, country, port in rows)):
                raise personal.PersonalError('invalid_record')
            clients = dict(port=rows[0][2], profiles=[dict(line=n, country=c) for n, c, _ in rows])
    # Compare-and-swap is scoped to this unlock. No persistent comparison token.
    slot = hmac.digest(desk._file.unlock_id, json.dumps([list(matches.items()), clients]).encode('ascii'), 'sha256')
    return matches, slot.hex(), clients


def recheck_pending(conn):
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='scrapoxy_recheck'").fetchone():
        return False
    return conn.execute('SELECT 1 FROM scrapoxy_recheck LIMIT 1').fetchone() is not None


def set_recheck(desk, pending):
    """Keep interrupted runs fail-closed across unlocks, without saving any credentials or proofs."""
    conn = current(desk)
    try:
        if recheck_pending(conn) == pending:
            return
        with conn:
            conn.execute('BEGIN IMMEDIATE')
            if pending:
                # Replacing or forgetting the assignments removes their marker.
                conn.execute('''CREATE TABLE IF NOT EXISTS scrapoxy_recheck(
                    line INTEGER PRIMARY KEY REFERENCES scrapoxy_clients(line) ON DELETE CASCADE)''')
                conn.execute('INSERT INTO scrapoxy_recheck SELECT line FROM scrapoxy_clients')
            else:
                conn.execute('DELETE FROM scrapoxy_recheck')
    except sqlite3.Error:
        raise personal.PersonalError('vault_write') from None
    desk._save_file()


def remember_clients(desk, port, selected):
    """Called only for a successfully bound protected group, under the desk lock."""
    conn = current(desk)
    try:
        with conn:
            conn.execute('BEGIN IMMEDIATE')
            conn.execute('''CREATE TABLE IF NOT EXISTS scrapoxy_clients(
                line INTEGER PRIMARY KEY REFERENCES scrapoxy_group(line) ON DELETE CASCADE,
                country TEXT NOT NULL, port INTEGER NOT NULL)''')
            conn.execute('DELETE FROM scrapoxy_clients')
            conn.executemany('INSERT INTO scrapoxy_clients(line, country, port) VALUES(?,?,?)',
                             ((line, row['country'], port) for line, row in selected.items()))
    except sqlite3.Error:
        raise personal.PersonalError('vault_write') from None
    desk._save_file()


def write(desk, payload, batch=None):
    if payload['confirm'] is not True:
        raise personal.PersonalError('confirmation_required')
    if desk.running or desk.sync.busy or desk.listener is not None:
        raise personal.PersonalError('busy' if desk.listener is None else 'disconnect_first')
    previous, slot, clients = read(desk)
    if payload['slot'] != slot:
        raise personal.PersonalError('scrapoxy_changed')
    if batch is not None:
        group = batch.group
        if (batch.storage != 'file' or group.reopened or not group.approval
                or group.approval != payload['approval']):
            raise personal.PersonalError('scrapoxy_stale')
        group.rows(desk, batch)
    elif not previous:
        raise personal.PersonalError('scrapoxy_empty')
    conn = current(desk)
    # No foreign keys to accounts. A missing account must invalidate
    # the whole selection instead of silently narrowing it at the next unlock.
    try:
        conn.execute('BEGIN IMMEDIATE')
        conn.execute('''CREATE TABLE IF NOT EXISTS scrapoxy_group(
            line INTEGER PRIMARY KEY, id TEXT UNIQUE NOT NULL, revision INTEGER NOT NULL)''')
        if clients:
            conn.execute('DELETE FROM scrapoxy_clients')
        conn.execute('DELETE FROM scrapoxy_group')
        if batch is not None:
            conn.executemany('INSERT INTO scrapoxy_group(line, id, revision) VALUES(?,?,?)',
                             ((line, *pair) for line, pair in group.matches.items()))
        conn.commit()
    except sqlite3.Error:
        conn.rollback()
        raise personal.PersonalError('vault_write') from None
    desk._save_file()
    if batch is None and desk.scrapoxy_batch and getattr(desk.scrapoxy_batch.group, 'reopened', False):
        desk._forget()
    return dict(saved=batch is not None)

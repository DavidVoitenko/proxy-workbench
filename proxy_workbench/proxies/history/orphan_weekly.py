"""Opt-in weekly public membership moves. The journal and the move commit together."""
from __future__ import annotations

from contextlib import closing, contextmanager
import hashlib
import hmac
import json
from pathlib import Path
import sqlite3
import time

from proxy_workbench.base.storage import db
from proxy_workbench.base import maintenance
from . import orphan_compact, orphan_evidence, orphans
from ..sources import catalog as source_catalog


WEEK = 7 * orphans.DAY
TABLE = 'orphan_weekly_journal'
_DDL = """CREATE TABLE orphan_weekly_journal(
    id INTEGER PRIMARY KEY, at REAL NOT NULL, action TEXT NOT NULL,
    enabled INTEGER NOT NULL, batch_limit INTEGER NOT NULL, due_at REAL NOT NULL,
    binding TEXT NOT NULL, last_scan REAL, reasons TEXT NOT NULL,
    moved INTEGER NOT NULL, members TEXT NOT NULL)"""
_FIELDS = ('id', 'at', 'action', 'enabled', 'batch_limit', 'due_at', 'binding', 'last_scan')
_CHANGED = 'Weekly archive conditions changed. Obtain a new preview.'


def _digest(value):
    encoded = json.dumps(value, sort_keys=True, allow_nan=False, separators=(',', ':'))
    return hashlib.sha256(encoded.encode('utf-8')).hexdigest()


def _binding(data, stamp):
    # A copied database must not silently activate a policy in a different
    # installation. Keep only a digest of the location and source settings.
    inputs = []
    for path in (data / 'gui-settings.json', data / 'source-catalog.json', data / 'sources.json'):
        if not path.exists():
            inputs.append(None)
            continue
        if path.stat().st_size > 8 * 1024**2:
            raise orphans.ReportError('Source settings exceed the weekly policy limit.')
        if path.name == 'gui-settings.json':
            settings = json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=orphan_evidence.unique_fields)
            if not isinstance(settings, dict):
                raise orphans.ReportError('Invalid source settings.')
            fields = ('use_sources', 'source_selection', 'sources', 'download_disabled_ids', 'proxies')
            inputs.append(_digest({key: settings.get(key) for key in fields}))
        else:
            inputs.append(hashlib.sha256(path.read_bytes()).hexdigest())
    if inputs[1] is None:
        inputs[1] = _digest(source_catalog.load_bundled())
    return _digest(['orphan-weekly-v1', str(data.resolve()), stamp[0][:2], inputs])


def _installed(conn):
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (TABLE,)).fetchone()


def _policy(conn):
    if not _installed(conn):
        return None
    row = conn.execute('SELECT ' + ','.join(_FIELDS) + ' FROM orphan_weekly_journal ORDER BY id DESC LIMIT 1').fetchone()
    if not row:
        raise orphans.ReportError('The weekly archive journal is empty.')
    policy = dict(zip(_FIELDS, row))
    if (policy['enabled'] not in (0, 1) or type(policy['batch_limit']) is not int
            or not 1 <= policy['batch_limit'] <= orphan_evidence.MAX_MOVES
            or not all(type(policy[k]) in (float, int) and 0 < policy[k] < 2**53 for k in ('at', 'due_at'))
            or not isinstance(policy['binding'], str) or len(policy['binding']) != 64):
        raise orphans.ReportError('Invalid weekly archive policy.')
    return policy


def _record(conn, now, action, policy, *, members=(), reasons=()):
    conn.execute("""INSERT INTO orphan_weekly_journal
        (at,action,enabled,batch_limit,due_at,binding,last_scan,reasons,moved,members)
        VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (now, action, policy['enabled'], policy['batch_limit'], policy['due_at'], policy['binding'],
         policy['last_scan'], json.dumps(reasons), len(members), json.dumps(members, allow_nan=False)))


def _last_move(conn):
    row = conn.execute("""SELECT id, action, moved, members FROM orphan_weekly_journal
                          WHERE action IN ('archive','undo') ORDER BY id DESC LIMIT 1""").fetchone()
    if not row or row[1] != 'archive':
        return None, ()
    pairs = json.loads(row[3])
    if (not isinstance(pairs, list) or not 0 < len(pairs) == row[2] <= orphan_evidence.MAX_MOVES
            or not all(isinstance(pair, list) and len(pair) == 2 and isinstance(pair[0], str)
                       and type(pair[1]) in (int, float) and 0 < pair[1] < 2**53 for pair in pairs)):
        raise orphans.ReportError('The last weekly archive record is invalid.')
    return row[0], [tuple(pair) for pair in pairs]


def _undo_token(data, policy, move, rows):
    return _digest(['weekly-undo', str(data.resolve()), policy['id'], move, rows]) if rows else None


def _status(data, conn, policy, now):
    result = dict(mode='weekly_archive', enabled=False, due=False, next_run_at=None,
                  limit=None, history=[], undo_preview=None, moved=0, deleted=0)
    if not policy:
        return result
    move, rows = _last_move(conn)
    history = [dict(id=i, at=at, action=action, moved=n, blockers=json.loads(reasons)) for i, at, action, n, reasons
               in conn.execute('SELECT id,at,action,moved,reasons FROM orphan_weekly_journal ORDER BY id DESC LIMIT 12')]
    active = bool(policy['enabled'])
    result.update(enabled=active, limit=policy['batch_limit'], due=active and now >= policy['due_at'],
                  next_run_at=policy['due_at'] if active else None, history=history,
                  undo_preview=_undo_token(data, policy, move, rows), undo_count=len(rows),
                  last_archived_scan_at=policy['last_scan'])
    return result


def _idle(conn):
    return not conn.execute("""SELECT 1 FROM job WHERE state IS NULL OR state NOT IN
        ('succeeded','partial','failed','cancelled','timed_out') LIMIT 1""").fetchone()


def _confirm(expected, supplied):
    if not expected or not supplied or not supplied.isascii() or not hmac.compare_digest(expected, supplied):
        raise orphans.ReportError(_CHANGED)


def _desk_token(data, before, policy, action, detail=None):
    # Lock files may first be created by a writer. Bind the actual database,
    # the current journal head and the inputs that informed the decision.
    inputs = before[1:1 + len(orphans.SIDECARS)] if action != 'disable' else ()
    return _digest(['archive-desk-v1', str(data.resolve()), before[0][:2], inputs, policy, action, detail])


def _archive(data, conn, action, limit, confirmation, now, before, *, desktop=False):
    policy = _policy(conn)
    if action == 'status':
        return _status(data, conn, policy, now)
    if action == 'disable':
        if desktop:
            _confirm(_desk_token(data, before, policy, 'disable') if policy and policy['enabled'] else None,
                     confirmation)
        if policy and policy['enabled']:
            _record(conn, now, 'disable', dict(policy, enabled=0))
        return _status(data, conn, _policy(conn), now)
    if action in ('run', 'undo') and not policy:
        raise orphans.ReportError('No weekly archive policy in this workspace.')
    if policy and now < policy['at']:
        raise orphans.ReportError('Clock rollback. The weekly archive is on hold.')
    if action == 'run' and (not policy['enabled'] or now < policy['due_at']):
        return _status(data, conn, policy, now)
    if not _idle(conn):
        raise orphans.ReportError('Weekly archive deferred while jobs are unfinished.')

    orphan_compact.validate_source(conn, error_cls=orphans.ReportError)
    conn.create_function('marked', 1, orphans._marked(data / orphans.ANNOTATIONS).__contains__)
    evidence, eligible, restore = orphan_evidence.evaluate(data, conn, now)
    blockers = list(evidence['blockers'])
    latest = evidence['latest_verified_scan_at']
    moved = []
    if action == 'undo':
        move, rows = _last_move(conn)
        expected = _undo_token(data, policy, move, rows)
        if desktop and expected:
            expected = _desk_token(data, before, policy, 'undo', expected)
        _confirm(expected, confirmation)
        # Re-imported public rows and other archive batches must never
        # be overwritten or silently included in a partial reversal.
        if len(set(rows)) != len(rows) or not set(rows).issubset(restore):
            raise orphans.ReportError('The last batch is no longer fully restorable. No memberships changed.')
        orphans._move_membership(conn, 'restore', rows, now)
        moved = rows
        _record(conn, now, 'undo', dict(policy, enabled=0), members=rows)
    elif action in ('preview', 'enable', 'once'):
        if type(limit) is not int or not 1 <= limit <= orphan_evidence.MAX_MOVES:
            raise orphans.ReportError('Invalid weekly archive limit.')
        binding = _binding(data, before)
        token = _digest(['weekly-enable', binding, limit, policy and policy['id'], latest, blockers, eligible])
        once = None
        if desktop:
            if policy and policy['last_scan'] is not None and latest is not None and latest <= policy['last_scan']:
                blockers.append('no_new_verified_scan')
            token = _desk_token(data, before, policy, 'enable', [token, evidence])
            if not blockers and latest is not None and eligible:
                once = _desk_token(data, before, policy, 'once', [token, eligible[:limit]])
        if action == 'preview':
            preview = dict(mode='weekly_archive_preview', limit=limit, eligible=len(eligible),
                           latest_verified_scan_at=latest, blockers=blockers, enable_preview=token,
                           moved=0, deleted=0)
            if desktop:
                preview.update(once_preview=once, projected=0 if blockers else min(limit, len(eligible)),
                               public=sum(evidence['public_groups'].values()), archived=evidence['archived'],
                               verified_sources=evidence['verified_sources'],
                               next_run_at=policy['due_at'] if policy and policy['due_at'] > now else None)
            return preview
        if action == 'once':
            # Approval covers just the displayed batch. A manual pass cannot
            # install a schedule, change an existing cap or approve new sources.
            _confirm(once, confirmation)
            if policy is None:
                conn.execute(_DDL)
                policy = dict(enabled=0, batch_limit=limit, due_at=now, binding=binding)
            moved = eligible[:limit]
            orphans._move_membership(conn, 'archive', moved, now)
            updated = dict(policy, last_scan=latest, due_at=max(policy['due_at'], now + WEEK))
            if policy['enabled'] and not hmac.compare_digest(policy['binding'], binding):
                # The calendar only retains its original, independently consented scope.
                raise orphans.ReportError(_CHANGED)
            _record(conn, now, 'archive', updated, members=moved)
            return dict(_status(data, conn, _policy(conn), now), moved=len(moved))
        _confirm(token, confirmation)
        if not policy:
            conn.execute(_DDL)
        # Disabling and enabling cannot buy an extra pass in the same week.
        due = max(now, policy['due_at']) if policy else now
        _record(conn, now, 'enable', dict(enabled=1, batch_limit=limit, due_at=due,
                                         binding=binding, last_scan=policy and policy['last_scan']))
    else:
        if action != 'run':
            raise orphans.ReportError('Unknown weekly archive action.')
        updated = dict(policy, due_at=now + WEEK)
        if not hmac.compare_digest(policy['binding'], _binding(data, before)):
            _record(conn, now, 'suspended', dict(policy, enabled=0), reasons=['policy_inputs_changed'])
        else:
            if latest is not None and policy['last_scan'] is not None and latest <= policy['last_scan']:
                blockers.append('no_new_verified_scan')
            if not blockers and latest is not None and eligible:
                moved = eligible[:policy['batch_limit']]
                orphans._move_membership(conn, 'archive', moved, now)
                updated['last_scan'] = latest
            event = 'blocked' if blockers else ('archive' if moved else 'empty')
            _record(conn, now, event, updated, members=moved, reasons=blockers)
    result = _status(data, conn, _policy(conn), now)
    result['moved'] = len(moved)
    return result


@contextmanager
def _transaction(data, action, *, after_commit=None):
    before = orphans._snapshot(data, writing=True)
    path = data / db.DB_FILENAME
    if path.stat().st_nlink != 1 or any(Path(str(path) + suffix).is_symlink()
                                       for suffix in ('-wal', '-journal', '-shm')):
        raise orphans.ReportError('Use one local Workbench database without file aliases.')
    reading = action in ('status', 'preview')
    uri = path.as_uri() + ('?mode=ro' if reading else '?mode=rw')
    with closing(sqlite3.connect(uri, uri=True, timeout=0, isolation_level=None)) as conn:
        conn.execute('PRAGMA trusted_schema=OFF')
        conn.execute('PRAGMA foreign_keys=ON')
        if not reading:
            conn.execute('PRAGMA synchronous=FULL')
        conn.execute('BEGIN' if reading else 'BEGIN IMMEDIATE')
        if (not orphan_compact.supported_schema(conn)
                or conn.execute("SELECT 1 FROM sqlite_master WHERE type='trigger' LIMIT 1").fetchone()):
            raise orphans.ReportError('Unsupported database structure.')
        yield conn, before
        after = orphans._snapshot(data, writing=True)
        if after[0][:2] != before[0][:2] or after[1:] != before[1:]:
            raise orphans.ReportError(_CHANGED)
        conn.commit()
        if after_commit:
            after_commit(conn)


def _locked(data, action, limit=None, confirmation=None, *, desktop=False):
    with _transaction(data, action) as (conn, before):
        result = _archive(data, conn, action, limit, confirmation, time.time(), before, desktop=desktop)
        if desktop and action != 'preview':
            policy = _policy(conn)
            if result['enabled']:
                result['disable_preview'] = _desk_token(data, before, policy, 'disable')
            if result['undo_preview']:
                result['undo_preview'] = _desk_token(data, before, policy, 'undo', result['undo_preview'])
        return result


@contextmanager
def _workspace(directory, action):
    data = Path(directory).absolute()
    if data.is_symlink() or not data.is_dir():
        raise orphans.ReportError('Select an existing local Workbench folder.')
    orphans._snapshot(data, writing=True)
    if action == 'status':
        yield data
        return
    try:
        # Match the order of the calendar's locks, without acquiring the
        # GUI instance lock already held by desktop and headless workers.
        with maintenance.exclusive_lock(data / 'schedule-runtime.lock'), maintenance.exclusive_lock(data / 'workbench.lock'):
            yield data
    except RuntimeError:
        raise orphans.ReportError('Workbench is busy. Retry when the worker is idle.') from None


def command(directory, action, limit=None, confirmation=None, *, desktop=False):
    with _workspace(directory, action) as data:
        return _locked(data, action, limit, confirmation, desktop=desktop)


def scheduled(data, conn, now):
    """Called under both calendar locks. Never start a second worker or replay missed weeks."""
    policy = _policy(conn)
    if not policy or not policy['enabled'] or now < policy['due_at'] or not _idle(conn):
        return None
    return _locked(data, 'run')

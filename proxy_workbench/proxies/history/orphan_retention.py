"""Opt-in retirement of whole public checks under the calendar's writer locks."""
from __future__ import annotations

from contextlib import closing, contextmanager
import json
import os
import shutil
import sqlite3
import time

from proxy_workbench.base.storage import db
from . import job_rows as jobs, partition as history
from . import orphan_compact, orphan_evidence, orphan_weekly as weekly, orphans

TABLE = 'orphan_history_journal'
_DDL = """CREATE TABLE orphan_history_journal(
    id INTEGER PRIMARY KEY, at REAL NOT NULL, action TEXT NOT NULL,
    enabled INTEGER NOT NULL, retention_days INTEGER NOT NULL, batch_limit INTEGER NOT NULL,
    due_at REAL NOT NULL, binding TEXT NOT NULL, moved INTEGER NOT NULL,
    digest TEXT, restored INTEGER NOT NULL, reasons TEXT NOT NULL)"""
_FIELDS = 'id,at,enabled,retention_days,batch_limit,due_at,binding'
_FOLDER = 'history-archive'
_MAX_DAYS = 3650
_ERROR = orphans.ReportError


def _policy(conn):
    ddl = conn.execute('SELECT sql FROM sqlite_master WHERE name=?', (TABLE,)).fetchone()
    if not ddl:
        return None
    if ddl[0] != _DDL:
        raise _ERROR('Unknown history journal structure.')
    row = conn.execute(f'SELECT {_FIELDS} FROM orphan_history_journal ORDER BY id DESC LIMIT 1').fetchone()
    if not row:
        raise _ERROR('Empty history journal.')
    policy = dict(zip(_FIELDS.split(','), row))
    _settings(policy['retention_days'], policy['batch_limit'])
    if (policy['enabled'] not in (0, 1) or not history._is_sha256_hex(policy['binding'])
            or not all(history._is_finite_ts(policy[key]) for key in ('at', 'due_at'))):
        raise _ERROR('Invalid history policy.')
    return policy


def _settings(days, limit):
    if (type(days) is not int or not history.MIN_RETENTION_DAYS <= days <= _MAX_DAYS
            or type(limit) is not int or not 1 <= limit <= orphan_evidence.MAX_MOVES):
        raise _ERROR('Choose 90–3650 days and 1–10000 observations per pass.')


def _record(conn, now, action, policy, moved=0, digest=None, reasons=()):
    if not db._table_exists(conn, TABLE):
        conn.execute(_DDL)
    conn.execute("""INSERT INTO orphan_history_journal
        (at,action,enabled,retention_days,batch_limit,due_at,binding,moved,digest,restored,reasons)
        VALUES (?,?,?,?,?,?,?,?,?,0,?)""",
        (now, action, policy['enabled'], policy['retention_days'], policy['batch_limit'],
         policy['due_at'], policy['binding'], moved, digest, json.dumps(reasons)))


def _last(conn):
    row = conn.execute("""SELECT id,digest,moved FROM orphan_history_journal
        WHERE action='archive' AND restored=0 ORDER BY id DESC LIMIT 1""").fetchone()
    if row and (not history._is_sha256_hex(row[1]) or type(row[2]) is not int
                or not 1 <= row[2] <= orphan_evidence.MAX_MOVES):
        raise _ERROR('Invalid archived batch.')
    return row


def _bytes(conn):
    return conn.execute('PRAGMA page_size').fetchone()[0] * conn.execute('PRAGMA page_count').fetchone()[0]


def _status(data, conn, before, now, moved=0):
    policy = _policy(conn)
    active = bool(policy and policy['enabled'])
    last = _last(conn) if policy else None
    events = []
    if policy:
        for at, action, count, reasons in conn.execute(
                'SELECT at,action,moved,reasons FROM orphan_history_journal ORDER BY id DESC LIMIT 12'):
            events.append(dict(at=at, action=action, moved=count, blockers=json.loads(reasons)))
    return dict(mode='history_retention', enabled=active, due=active and now >= policy['due_at'],
                limit=policy and policy['batch_limit'], retention_days=policy and policy['retention_days'],
                next_run_at=policy['due_at'] if active else None, history=events, database_bytes=_bytes(conn),
                moved=moved, deleted=0, undo_count=last[2] if last else 0,
                undo_preview=weekly._desk_token(data, before, policy, 'history-undo', last) if last else None,
                disable_preview=weekly._desk_token(data, before, policy, 'history-disable') if active else None)


def _batch(conn, rows, pairs, limit):
    # The v2 planner already checked all references in both directions. Cap
    # whole jobs only. Standalone rows have no verifiable check provenance.
    # Preserve the high water marks so normal appends cannot reuse rowids.
    high = {conn.execute(f'SELECT {key} FROM "{table}" ORDER BY _rowid_ DESC LIMIT 1').fetchone()[0]
            for table, key in [('job', 'id'), ('observations', 'job_id'), ('job_item', 'job_id'),
                               ('job_event', 'job_id'), ('checkpoint', 'job_id')]}
    units = conn.execute("""SELECT j.id, j.scope_json, count(*)
        FROM job j JOIN job_item i ON i.job_id=j.id
        WHERE j._rowid_ IN (SELECT value FROM json_each(?))
        GROUP BY j.id ORDER BY j.finished_at, j.id""", (json.dumps(rows['job']),))
    chosen = set()
    eligible = projected = 0
    for jid, scope, count in units:
        filters = json.loads(scope, object_pairs_hook=orphan_evidence.unique_fields)['filters']
        if jid in high or any(key in filters for key in ('manual', 'interactive', 'no_sources', 'endpoint')):
            continue
        eligible += count
        if projected + count <= limit:
            chosen.add(jid)
            projected += count
    ids = json.dumps(sorted(chosen))
    selected = {}
    for table in (*jobs.TABLES, 'observations'):
        key = 'id' if table == 'job' else 'job_id'
        selected[table] = tuple(r[0] for r in conn.execute(
            f'SELECT _rowid_ FROM "{table}" WHERE {key} IN (SELECT value FROM json_each(?)) ORDER BY _rowid_',
            (ids,)))
    obs = selected.pop('observations')
    if (len(obs) != projected or not set(obs).issubset(rid for rid, _ in pairs)
            or any(not set(values).issubset(rows[key]) for key, values in selected.items())):
        raise _ERROR('Incomplete checked history selection.')
    return eligible, selected, obs


def _plan(data, conn, now, days, limit):
    marked = orphans._marked(data / orphans.ANNOTATIONS)
    conn.create_function('marked', 1, marked.__contains__)
    evidence, _, _ = orphan_evidence.evaluate(data, conn, now)
    rows = {}
    plan, problems, pairs = history.evaluate(
        data, conn, data / db.DB_FILENAME, now, marked=marked, retention_days=days,
        job_rows=rows, include_superseded_checks=True)
    blockers = list(dict.fromkeys([*evidence['blockers'], *problems]))
    eligible, selected, obs = 0, {}, ()
    if not blockers and rows.get('job'):
        eligible, selected, obs = _batch(conn, rows, pairs, limit)
    if not blockers and not obs:
        blockers.append('batch_too_small' if eligible else 'no_eligible_history')
    size = _bytes(conn)
    result = dict(mode='history_retention_preview', limit=limit, retention_days=days,
                  total=plan['total_observations'], eligible=eligible, projected=len(obs),
                  jobs=len(selected.get('job', ())), database_bytes=size,
                  latest_verified_scan_at=evidence['latest_verified_scan_at'],
                  blockers=blockers, moved=0, deleted=0)
    return result, selected, obs


def _folder(data, *, create=False):
    root = data / _FOLDER
    if create:
        root.mkdir(mode=0o700, exist_ok=True)
    if (root.is_symlink() or not root.is_dir()
            or (os.name != 'nt' and (root.stat().st_mode & 0o077 or root.stat().st_uid != os.getuid()))):
        raise _ERROR('A private local history archive directory is required.')
    return root


def _publish(data, conn, selected, obs, days, source):
    root = _folder(data, create=True)
    info = root.stat()
    with history._stage_dir(root, info, '.batch-', _ERROR) as (stage, _):
        cold = stage / history.COLD_DB_FILENAME
        history._build_cold_db(conn, stage / 'work.sqlite3', cold, obs, retention_days=days,
                               source_snapshot_sha256=source, jobs=selected)
        cold.chmod(0o600)
        history._fsync_file(cold)
        digest = db.sha256_file(cold)
        if not os.path.samestat(info, _folder(data).stat()):
            raise _ERROR('History archive directory changed.')
        target = root / (digest + '.sqlite3')
        # A previous trial may have rolled back after publishing this exact
        # batch. Never replace it. _verified checks the file against the
        # freshly built digest before any rows leave the active database.
        if not os.path.lexists(target):
            orphan_compact._publish_new(cold, target, error_cls=_ERROR)
    if os.name != 'nt':
        history._fsync_dir(root)
        history._fsync_dir(data)
    return digest


@contextmanager
def _verified(data, conn, digest, count):
    # Check the durable, published bytes again before committing either move.
    root = _folder(data)
    folder = root.stat()
    path = root / (digest + '.sqlite3')

    def check():
        if (not os.path.samestat(folder, _folder(data).stat()) or path.is_symlink()
                or not path.is_file() or path.stat().st_nlink != 1
                or any(os.path.lexists(str(path) + s) for s in history._SIDECARS)
                or db.sha256_file(path) != digest):
            raise _ERROR('History batch missing or changed.')

    check()
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro&immutable=1', uri=True, timeout=0)) as cold:
        cold.execute('PRAGMA trusted_schema=OFF')
        cold.execute('PRAGMA query_only=ON')
        if (db.read_header(cold) != (history.JOB_COLD_VERSION, history.COLD_APPLICATION_ID)
                or orphan_compact.has_unsupported_structure(cold)
                or cold.execute('PRAGMA integrity_check').fetchall() != [('ok',)]
                or orphan_compact.has_plaintext_credentials(cold)):
            raise _ERROR('History batch verification failed.')
        meta = history._read_cold_meta(cold)
        measured = history._observations_digest(cold, cold=True)
        if (not meta or meta.get('format') != history.JOB_FORMAT or meta.get('moved_rows') != count
                or measured['rows'] != count or measured['sha256'] != meta.get('moved_digest_sha256')):
            raise _ERROR('Invalid history batch metadata.')
        history._check_job_archive(conn, cold, meta, meta.get('jobs'), _ERROR)
        yield cold
    check()


def _restore(conn, cold):
    # A v20 batch can outlive migration of the working database. Only the
    # appended, nullable v21 fields are absent from its verified row layout.
    fields = orphan_compact.archive_columns('observations', db.read_header(conn)[0])
    columns = ','.join(fields)
    marks = ','.join('?' * (1 + len(fields)))
    padding = ', NULL' * (1 + len(fields) - len(db.columns(cold, 'cold_observations')))
    rows = cold.execute(f'SELECT *{padding} FROM cold_observations ORDER BY source_rowid')
    for row in rows:
        conn.execute(f'INSERT OR ABORT INTO observations(_rowid_,{columns}) VALUES ({marks})', row)
        actual = conn.execute(f'SELECT _rowid_,{columns} FROM observations WHERE _rowid_=?', (row[0],)).fetchone()
        if not history._cells_equal(row, actual):
            raise _ERROR('Restored measurement differs from archive.')
    jobs.restore(conn, cold)
    if conn.execute('PRAGMA foreign_key_check').fetchone():
        raise _ERROR('Restoration would break history links.')


def _transfer(data, conn, policy, now, selected, obs, days, source):
    digest = _publish(data, conn, selected, obs, days, source)
    with _verified(data, conn, digest, len(obs)) as cold:
        jobs.prune(conn, selected)
        deleted = conn.execute('DELETE FROM observations WHERE _rowid_ IN (SELECT value FROM json_each(?))',
                               (json.dumps(obs),)).rowcount
        if deleted != len(obs) or conn.execute('PRAGMA foreign_key_check').fetchone():
            raise _ERROR('Incomplete history transfer.')
        # Exercise the actual undo path against the same locked database.
        # Roll back just the trial. A failed trial aborts the outer transaction.
        conn.execute('SAVEPOINT trial')
        _restore(conn, cold)
        if history._full_snapshot_digest(conn) != source:
            raise _ERROR('Trial restoration differs from the original history.')
        conn.execute('ROLLBACK TO trial')
        conn.execute('RELEASE trial')
        _record(conn, now, 'archive', policy, len(obs), digest)

def _shrink(conn, data, result):
    """SQLite's own atomic rebuild keeps open connections on the same inode."""
    result.update(compacted=False, database_bytes_before=result['database_bytes'], reclaimed_bytes=0)
    try:
        # Non-indexed tables can lose implicit rowids in a plain VACUUM.
        # All standard Workbench tables have indexes or explicit integer keys.
        for table in db.tables(conn):
            name = db._ident(table)
            if (not conn.execute(f'PRAGMA index_list({name})').fetchone()
                    and not any(r[5] == 1 and r[2] == 'INTEGER'
                                for r in conn.execute(f'PRAGMA table_info({name})'))):
                return
        if shutil.disk_usage(data).free < 2 * result['database_bytes']:
            return
        conn.execute('VACUUM')
        checkpoint = conn.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()
        result.update(compacted=not checkpoint[0], database_bytes=_bytes(conn))
        result['reclaimed_bytes'] = max(0, result['database_bytes_before'] - result['database_bytes'])
    except (sqlite3.Error, OSError):
        # The archive has already committed. Free pages remain reusable.
        return


def _apply(data, conn, before, now, action, days, limit, token):
    policy = _policy(conn)
    if action == 'status':
        return _status(data, conn, before, now)
    if action == 'disable':
        if policy and policy['enabled']:
            weekly._confirm(weekly._desk_token(data, before, policy, 'history-disable'), token)
            _record(conn, now, 'disable', dict(policy, enabled=0))
        return _status(data, conn, before, now)
    if policy and now < policy['at']:
        raise _ERROR('Clock rollback. History archiving is paused.')
    if action == 'run':
        if not policy or not policy['enabled'] or now < policy['due_at']:
            return _status(data, conn, before, now)
        days, limit = policy['retention_days'], policy['batch_limit']
    if not weekly._idle(conn):
        raise _ERROR('Weekly archive deferred while jobs are unfinished.')
    orphan_compact.validate_source(conn, error_cls=_ERROR)
    if not history._known_tables(conn) or orphan_compact.has_unsupported_structure(conn):
        raise _ERROR('Unsupported history database structure.')
    if action == 'undo':
        last = _last(conn) if policy else None
        weekly._confirm(weekly._desk_token(data, before, policy, 'history-undo', last) if last else None, token)
        number, digest, count = last
        with _verified(data, conn, digest, count) as cold:
            _restore(conn, cold)
            conn.execute('UPDATE orphan_history_journal SET restored=1 WHERE id=?', (number,))
            _record(conn, now, 'undo', dict(policy, enabled=0), count)
        return _status(data, conn, before, now, count)

    _settings(days, limit)
    binding = weekly._binding(data, before)
    if action == 'run' and policy['binding'] != binding:
        _record(conn, now, 'suspended', dict(policy, enabled=0), reasons=['policy_inputs_changed'])
        return _status(data, conn, before, now)
    review, selected, obs = _plan(data, conn, now, days, limit)
    source = history._full_snapshot_digest(conn) if obs else None
    if action != 'run':
        approval = [binding, review, source, selected, obs]
        enable = weekly._desk_token(data, before, policy, 'history-enable', approval)
        once = weekly._desk_token(data, before, policy, 'history-once', approval) if obs else None
        if action == 'preview':
            return dict(review, enable_preview=enable, once_preview=once,
                        next_run_at=policy['due_at'] if policy and policy['due_at'] > now else None)
        if action == 'enable':
            weekly._confirm(enable, token)
            due = max(now, policy['due_at']) if policy else now
            updated = dict(enabled=1, due_at=due, binding=binding, retention_days=days, batch_limit=limit)
            _record(conn, now, 'enable', updated)
            return _status(data, conn, before, now)
        if action != 'once':
            raise _ERROR('Unknown history action.')
        weekly._confirm(once, token)
        if policy and policy['enabled'] and policy['binding'] != binding:
            raise _ERROR(weekly._CHANGED)
    if not policy or not policy['enabled']:
        policy = dict(enabled=0, binding=binding, retention_days=days, batch_limit=limit)
    updated = dict(policy, due_at=now + weekly.WEEK)
    if obs:
        _transfer(data, conn, updated, now, selected, obs, days, source)
    else:
        event = 'empty' if review['blockers'] == ['no_eligible_history'] else 'blocked'
        _record(conn, now, event, updated, reasons=review['blockers'])
    return _status(data, conn, before, now, len(obs))


def _locked(data, action, days=None, limit=None, token=None):
    def compact(conn):
        if action in ('once', 'run') and result['moved']:
            _shrink(conn, data, result)

    with weekly._transaction(data, action, after_commit=compact) as (conn, before):
        result = _apply(data, conn, before, time.time(), action, days, limit, token)
    return result


def command(directory, action, days=None, limit=None, token=None):
    with weekly._workspace(directory, action) as data:
        return _locked(data, action, days, limit, token)


def scheduled(data, conn, now):
    policy = _policy(conn)
    if not policy or not policy['enabled'] or now < policy['due_at'] or not weekly._idle(conn):
        return None
    return _locked(data, 'run')

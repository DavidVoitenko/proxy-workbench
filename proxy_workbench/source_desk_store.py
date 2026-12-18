"""Feed persistence and source membership transactions on a caller-owned connection."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import replace

from .source_desk_sources import SourceDeskError, UserSource
from .source_desk_imports import ImportResult
from .source_desk_feeds import (
    MERGE_MODES, FeedState, FeedResult, FeedPolicy, RefreshPlan, RotationPlan,
)


# --------------------------------------------------------------------------
# Storage (DML only; the schema belongs to db.migrate())
# --------------------------------------------------------------------------

#: Migration 15 for db.py.  Declared here as a constant so the migrator and the
#: tests cannot drift apart; this module never executes it.
REQUESTED_DDL = (
    """CREATE TABLE source_feed(
        source_id TEXT NOT NULL,
        collection_id TEXT NOT NULL,
        mode TEXT NOT NULL,
        url_ref TEXT NOT NULL,
        public_url TEXT NOT NULL,
        source_format TEXT NOT NULL,
        adapter_kind TEXT,
        adapter_profile TEXT,
        header_refs_json TEXT NOT NULL,
        access_ref TEXT,
        access_id TEXT,
        access_revision INTEGER NOT NULL DEFAULT 1,
        etag TEXT,
        last_modified TEXT,
        body_sha256 TEXT,
        active_json TEXT NOT NULL,
        last_good_json TEXT NOT NULL,
        last_attempt_at REAL,
        last_success_at REAL,
        last_good_at REAL,
        last_validated_at REAL,
        expires_at REAL,
        next_attempt_at REAL,
        retry_after REAL,
        quarantine_until REAL,
        consecutive_failures INTEGER NOT NULL DEFAULT 0,
        last_outcome TEXT,
        last_error TEXT,
        PRIMARY KEY(source_id, collection_id))""",
    """CREATE TABLE membership_source(
        collection_id TEXT NOT NULL,
        endpoint_id TEXT NOT NULL,
        source_id TEXT NOT NULL,
        origin TEXT NOT NULL,
        added_at REAL NOT NULL,
        last_seen_at REAL,
        PRIMARY KEY(collection_id, endpoint_id, source_id)) WITHOUT ROWID""",
    "CREATE INDEX membership_source_by_source ON membership_source(collection_id, source_id)",
    "CREATE INDEX source_feed_by_collection ON source_feed(collection_id)",
)

FEED_COLUMNS = (
    'source_id', 'collection_id', 'mode', 'url_ref', 'public_url', 'source_format',
    'adapter_kind', 'adapter_profile', 'access_ref', 'access_id', 'access_revision',
    'etag', 'last_modified', 'body_sha256', 'last_attempt_at', 'last_success_at',
    'last_good_at', 'last_validated_at', 'expires_at', 'next_attempt_at', 'retry_after',
    'quarantine_until', 'consecutive_failures', 'last_outcome', 'last_error',
)
#: The columns :class:`FeedState` owns.  The rest of FEED_COLUMNS describes the
#: binding, and the two JSON columns carry the endpoint sets.
STATE_COLUMNS = tuple(name for name in FEED_COLUMNS if name not in
                      ('url_ref', 'public_url', 'source_format', 'adapter_kind', 'adapter_profile')) + (
    'active_json', 'last_good_json')

ORIGIN_SUBSCRIPTION = 'source_subscription'


def _loads(value, name):
    try:
        parsed = json.loads(value)
    except (TypeError, ValueError):
        raise SourceDeskError('E_DATA_MIGRATION_FAILED', f'Повреждённое поле {name} в source_feed.') from None
    if not isinstance(parsed, list) or any(not isinstance(item, str) for item in parsed):
        raise SourceDeskError('E_DATA_MIGRATION_FAILED', f'Поле {name} должно быть списком строк.')
    return tuple(parsed)


@contextmanager
def _feed_write(conn):
    """Atomic in autocommit mode and inside a caller-owned transaction."""
    conn.execute('SAVEPOINT source_update')
    try:
        yield
        conn.execute('RELEASE source_update')
    except BaseException:
        if conn.in_transaction:
            conn.execute('ROLLBACK TO source_update')
            conn.execute('RELEASE source_update')
        raise


class SourceDesk:
    """Persistence for feed bindings and source-scoped collection membership.

    The connection is the caller's; the tables are the ones ``REQUESTED_DDL``
    describes.  Only the rows this source owns are ever written or removed, so
    an endpoint shared with another source keeps its membership.
    """

    def __init__(self, conn, *, origin=ORIGIN_SUBSCRIPTION):
        if not isinstance(conn, sqlite3.Connection):
            raise SourceDeskError('E_VALIDATION_FIELD', 'SourceDesk требует sqlite3.Connection.')
        if not isinstance(origin, str) or not origin:
            raise SourceDeskError('E_VALIDATION_FIELD', 'Нужно происхождение membership (origin).')
        self._conn = conn
        self.origin = origin

    # -- bindings ---------------------------------------------------------

    def bind(self, source, *, collection_id, mode='merge', adapter_kind=None, adapter_profile=None,
             state=None):
        """Persist a :class:`UserSource` as a feed bound to a collection."""
        if not isinstance(source, UserSource):
            raise SourceDeskError('E_VALIDATION_FIELD', 'Ожидался UserSource.')
        if not isinstance(collection_id, str) or not collection_id:
            raise SourceDeskError('E_VALIDATION_FIELD', 'Нужен collection_id.')
        if mode not in MERGE_MODES:
            raise SourceDeskError('E_VALIDATION_FIELD', f'Неизвестный режим слияния: {mode!r}.')
        current = self.feed_row(source.id, collection_id)
        if current is not None and current['url_ref'] != source.url_ref:
            # Editing a URL is a new source, not a re-pointed old one: the
            # previous feed keeps its id, its generation and its last-good.
            raise SourceDeskError('E_CONFLICT_REVISION',
                                  'Источник уже привязан к другому URL; создайте новый источник.')
        base = state or FeedState(source.id, collection_id, mode=mode)
        values = {
            'source_id': source.id, 'collection_id': collection_id, 'mode': mode,
            'url_ref': source.url_ref, 'public_url': source.public_url, 'source_format': source.format,
            'adapter_kind': adapter_kind, 'adapter_profile': adapter_profile,
            'header_refs_json': json.dumps(dict(source.header_refs), sort_keys=True),
            'access_ref': source.access_ref, 'access_id': source.access_id,
            'access_revision': source.access_revision,
            'active_json': json.dumps(list(base.active)), 'last_good_json': json.dumps(list(base.last_good)),
            'last_attempt_at': None, 'last_success_at': None, 'last_good_at': None,
            'last_validated_at': None, 'expires_at': None, 'next_attempt_at': None,
            'retry_after': None, 'quarantine_until': None, 'consecutive_failures': 0,
            'last_outcome': None, 'last_error': None,
        }
        columns = ', '.join(values)
        updates = ', '.join(f'{name}=excluded.{name}' for name in
                            ('mode', 'public_url', 'source_format', 'adapter_kind', 'adapter_profile',
                             'header_refs_json', 'access_ref', 'access_id', 'access_revision'))
        with self._conn:
            self._conn.execute(
                f'INSERT INTO source_feed ({columns}) VALUES ({", ".join("?" * len(values))}) '
                f'ON CONFLICT(source_id, collection_id) DO UPDATE SET {updates}', tuple(values.values()))
        return self.get(source.id, collection_id)

    def get(self, source_id, collection_id):
        row = self._conn.execute(
            f'SELECT {", ".join(STATE_COLUMNS)} FROM source_feed WHERE source_id=? AND collection_id=?',
            (source_id, collection_id)).fetchone()
        return None if row is None else self._state(dict(zip(STATE_COLUMNS, row)))

    def _state(self, record):
        record = dict(record)
        active = _loads(record.pop('active_json'), 'active_json')
        last_good = _loads(record.pop('last_good_json'), 'last_good_json')
        return FeedState(active=active, last_good=last_good, **record)

    def feed_row(self, source_id, collection_id):
        """The persisted binding including its secret references."""
        row = self._conn.execute(
            'SELECT source_id, collection_id, mode, url_ref, public_url, source_format, adapter_kind, '
            'adapter_profile, header_refs_json, access_ref, access_id, access_revision '
            'FROM source_feed WHERE source_id=? AND collection_id=?', (source_id, collection_id)).fetchone()
        if row is None:
            return None
        keys = ('source_id', 'collection_id', 'mode', 'url_ref', 'public_url', 'source_format',
                'adapter_kind', 'adapter_profile', 'header_refs', 'access_ref', 'access_id', 'access_revision')
        record = dict(zip(keys, row))
        try:
            refs = json.loads(record['header_refs'] or '{}')
        except ValueError:
            raise SourceDeskError('E_DATA_MIGRATION_FAILED', 'Повреждённое поле header_refs_json.') from None
        record['header_refs'] = refs if isinstance(refs, dict) else {}
        return record

    def list_feeds(self, *, collection_id=None):
        if collection_id is None:
            rows = self._conn.execute(
                f'SELECT {", ".join(STATE_COLUMNS)} FROM source_feed ORDER BY collection_id, source_id').fetchall()
        else:
            rows = self._conn.execute(
                f'SELECT {", ".join(STATE_COLUMNS)} FROM source_feed WHERE collection_id=? '
                'ORDER BY source_id', (collection_id,)).fetchall()
        return [self._state(dict(zip(STATE_COLUMNS, row))) for row in rows]

    # -- membership -------------------------------------------------------

    def membership(self, source_id, collection_id):
        rows = self._conn.execute(
            'SELECT endpoint_id FROM membership_source WHERE collection_id=? AND source_id=? '
            'ORDER BY endpoint_id', (collection_id, source_id)).fetchall()
        return tuple(row[0] for row in rows)

    def foreign_membership(self, source_id, collection_id, endpoints=()):
        """Endpoints of this collection contributed by at least one other source."""
        if not endpoints:
            return frozenset()
        placeholders = ', '.join('?' * len(endpoints))
        rows = self._conn.execute(
            f'SELECT DISTINCT endpoint_id FROM membership_source '
            f'WHERE collection_id=? AND source_id<>? AND endpoint_id IN ({placeholders})',
            (collection_id, source_id, *endpoints)).fetchall()
        return frozenset(row[0] for row in rows)

    def contributors(self, endpoint_id, collection_id):
        rows = self._conn.execute(
            'SELECT source_id FROM membership_source WHERE collection_id=? AND endpoint_id=? '
            'ORDER BY source_id', (collection_id, endpoint_id)).fetchall()
        return tuple(row[0] for row in rows)

    def add_membership(self, collection_id, source_id, endpoints, *, now, origin=None):
        """Record this source's contribution; another source's rows are left alone."""
        rows = [(collection_id, endpoint_id, source_id, origin or self.origin, now, now)
                for endpoint_id in dict.fromkeys(endpoints)]
        with _feed_write(self._conn):
            self._conn.executemany(
                'INSERT INTO membership_source (collection_id, endpoint_id, source_id, origin, added_at, '
                'last_seen_at) VALUES (?,?,?,?,?,?) ON CONFLICT(collection_id, endpoint_id, source_id) '
                'DO UPDATE SET last_seen_at=excluded.last_seen_at, origin=excluded.origin', rows)
        return len(rows)

    # -- applying a plan --------------------------------------------------

    def apply_plan(self, plan, *, now=None):
        """Apply a :class:`RefreshPlan` in one transaction.

        Only rows of this source are deleted, so a membership another source
        owns survives a replace refresh.  The returned state is the one that
        was actually persisted, which is what a caller should compare against
        ``plan.next_state`` instead of trusting the prediction.
        """
        if not isinstance(plan, RefreshPlan):
            raise SourceDeskError('E_VALIDATION_FIELD', 'Ожидался RefreshPlan.')
        at = float(now if now is not None else plan.at)
        try:
            with _feed_write(self._conn):
                for endpoint_id in plan.removed:
                    self._conn.execute(
                        'DELETE FROM membership_source WHERE collection_id=? AND source_id=? AND endpoint_id=?',
                        (plan.collection_id, plan.source_id, endpoint_id))
                if plan.added:
                    self.add_membership(plan.collection_id, plan.source_id, plan.added, now=at)
                if plan.kept:
                    self._conn.execute(
                        'UPDATE membership_source SET last_seen_at=? WHERE collection_id=? AND source_id=? '
                        'AND endpoint_id IN ({})'.format(', '.join('?' * len(plan.kept))),
                        (at, plan.collection_id, plan.source_id, *plan.kept))
                membership = self.membership(plan.source_id, plan.collection_id)
                state = replace(plan.next_state, active=membership)
                # A retried plan may predate a longer refusal already saved
                # by another update. Read the current deadline in this write.
                row = self._conn.execute(
                    'SELECT retry_after, next_attempt_at FROM source_feed WHERE source_id=? AND collection_id=?',
                    (state.source_id, state.collection_id)).fetchone()
                if row and row[0] is not None and row[0] > at:
                    state = replace(state, retry_after=max(row[0], state.retry_after or 0),
                                    next_attempt_at=max(row[0], row[1] or 0, state.next_attempt_at or 0))
                self._write_state(state)
        except sqlite3.Error as exc:
            raise SourceDeskError('E_DATA_MIGRATION_FAILED', f'Не удалось применить план источника: {exc}') from None
        return state

    def _write_state(self, state):
        values = {'mode': state.mode, 'etag': state.etag, 'last_modified': state.last_modified,
                  'body_sha256': state.body_sha256, 'last_attempt_at': state.last_attempt_at,
                  'last_success_at': state.last_success_at, 'last_good_at': state.last_good_at,
                  'last_validated_at': state.last_validated_at, 'expires_at': state.expires_at,
                  'next_attempt_at': state.next_attempt_at, 'retry_after': state.retry_after,
                  'quarantine_until': state.quarantine_until,
                  'consecutive_failures': state.consecutive_failures,
                  'last_outcome': state.last_outcome, 'last_error': state.last_error,
                  'active_json': json.dumps(list(state.active)),
                  'last_good_json': json.dumps(list(state.last_good))}
        assignments = ', '.join(f'{name}=?' for name in values)
        self._conn.execute(
            f'UPDATE source_feed SET {assignments} WHERE source_id=? AND collection_id=?',
            (*values.values(), state.source_id, state.collection_id))

    def apply_rotation(self, plan, state, *, now=None):
        """Persist a bumped access revision and return the access to revoke."""
        if not isinstance(plan, RotationPlan):
            raise SourceDeskError('E_VALIDATION_FIELD', 'Ожидался RotationPlan.')
        _at = float(now if now is not None else plan.at)  # Validate the timestamp before writing.
        with self._conn:
            self._conn.execute(
                'UPDATE source_feed SET access_id=?, access_revision=? WHERE source_id=? AND collection_id=?',
                (plan.access_id, plan.revision, plan.source_id, plan.collection_id))
        return plan.invalidates

    def apply_import(self, result, *, source_id, collection_id, mode='merge', now=0.0,
                     source_format='text', base_state=None):
        """Turn an :class:`ImportResult` into a refresh and apply it.

        This is the subscription path: a document becomes entries, an entry set
        becomes a plan, and a plan touches only this source's membership.
        """
        from .sourcedesk import plan_refresh

        if not isinstance(result, ImportResult):
            raise SourceDeskError('E_VALIDATION_FIELD', 'Ожидался ImportResult.')
        if result.outcome in ('invalid', 'unsupported', 'limit_exceeded'):
            outcome = 'invalid' if result.outcome != 'limit_exceeded' else 'too_large'
            feed = FeedResult(outcome=outcome, fetched_at=now, error=result.outcome)
        elif result.outcome == 'empty':
            feed = FeedResult(outcome='empty', fetched_at=now)
        elif result.outcome == 'partial':
            feed = FeedResult(outcome='partial', fetched_at=now, entries=result.endpoints)
        else:
            feed = FeedResult(outcome='ok', fetched_at=now, entries=result.endpoints)
        stored = base_state or self.get(source_id, collection_id)
        state = replace(stored or FeedState(source_id, collection_id, mode=mode), mode=mode,
                        active=self.membership(source_id, collection_id))
        foreign = self.foreign_membership(source_id, collection_id, state.active)
        plan = plan_refresh(state, feed, policy=FeedPolicy(mode=mode), now=now, foreign=foreign)
        self.apply_plan(plan, now=now)
        return plan

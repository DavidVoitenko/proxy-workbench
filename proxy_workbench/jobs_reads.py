"""Job and item lookup, result and event pages, progress and ETA queries."""
from __future__ import annotations

import json
import re
import sqlite3
from types import MappingProxyType
from typing import Any, Mapping, Sequence

from .jobs_contract import (
    CODE_INTERRUPTED, DETAIL_ALL_FAILED, DETAIL_BUDGET, DETAIL_CANCELLED,
    DETAIL_COMPLETE, DETAIL_CRASHED, DETAIL_EMPTY, DETAIL_STOPPED,
    ITEM_STATES, JOB_STATES, TERMINAL_ITEM_STATES, UNFINISHED_ITEM_STATES,
    ItemNotFound, Job, JobEvent, JobItem, JobNotFound, Progress, Scope, Validation,
    _EVENT_COLUMNS, _ITEM_COLUMNS, _JOB_COLUMNS, _SUMMARY_COLUMNS,
    _canonical, _event_json, _event_number, _text, stream_id,
)

# Seek to the next distinct state on (job_id, state), then let SQLite
# count that contiguous range. This avoids grouping every queue row and
# still discovers states written by another version of the workbench.
# The final NULL also counts legacy rows with no state through SQL IS.
# SQLite counts the whole B-tree by page. When both adjacent ranges
# are small, subtract their exact sizes to recover this job's total.
# Derive one common state from it. The thresholds affect cost only.
_INDEXED_PROGRESS = """
    WITH RECURSIVE states(value) AS (
        SELECT (SELECT state FROM job_item
                WHERE job_id=?1 AND state IS NOT NULL ORDER BY state LIMIT 1)
        UNION ALL
        SELECT (SELECT state FROM job_item
                WHERE job_id=?1 AND state>states.value ORDER BY state LIMIT 1)
        FROM states WHERE value IS NOT NULL
    ), queue(skipped) AS (
        SELECT CASE WHEN NOT EXISTS (SELECT 1 FROM job_item WHERE job_id<?1 LIMIT 1 OFFSET 32)
                     AND NOT EXISTS (SELECT 1 FROM job_item WHERE job_id>?1 LIMIT 1 OFFSET 32)
                    THEN (SELECT value FROM states
                          WHERE EXISTS (SELECT 1 FROM job_item
                                        WHERE job_id=?1 AND state=states.value LIMIT 1 OFFSET 31)
                          ORDER BY value=?2 DESC LIMIT 1) END
    )
    SELECT value, CASE WHEN value=skipped THEN NULL
                       ELSE (SELECT count(*) FROM job_item WHERE job_id=?1 AND state IS states.value) END,
           CASE WHEN value=skipped THEN (SELECT count(*) FROM job_item)
                                        - (SELECT count(*) FROM job_item WHERE job_id<?1)
                                        - (SELECT count(*) FROM job_item WHERE job_id>?1) END,
           (SELECT max(seq) FROM job_event WHERE job_id=?1)
    FROM states CROSS JOIN queue"""


def scope_sql(collection_ids, pool_ids):
    """SQL predicates for job alias j, shared by history and progress reads."""
    conditions, params = [], []
    if collection_ids is not None:
        conditions.append('j.collection_id IN (SELECT value FROM json_each(?))')
        params.append(json.dumps(sorted(collection_ids)))
    if pool_ids is not None:
        # Only a pool-restricted caller needs this one field from the
        # scope. Missing pool bindings on pool jobs must fail closed.
        conditions.append("""
            CASE WHEN json_valid(j.scope_json) THEN
                CASE WHEN json_type(j.scope_json, '$.filters.pool_id') = 'text'
                     THEN json_extract(j.scope_json, '$.filters.pool_id') IN (SELECT value FROM json_each(?))
                     ELSE json_extract(j.scope_json, '$.filters.pool_id') IS NULL
                          AND substr(j.kind, 1, 5) <> 'pool_' END
            ELSE 0 END""")
        params.append(json.dumps(sorted(pool_ids)))
    return conditions, params


class JobReadsMixin:
    """Read using the JobStore connection or the caller's current transaction."""

    @staticmethod
    def _job_from_row(row: Sequence[Any]) -> Job:
        values = dict(zip(_JOB_COLUMNS, row))
        return Job(
            id=values['id'], kind=values['kind'], state=values['state'],
            scope=Scope.from_json(values['scope_json']), input_digest=values['input_digest'],
            profile_id=values['profile_id'], profile_revision=values['profile_revision'],
            collection_id=values['collection_id'], created_at=values['created_at'],
            started_at=values['started_at'], finished_at=values['finished_at'],
            idempotency_key=values['idempotency_key'],
        )

    @staticmethod
    def _item_from_row(row: Sequence[Any]) -> JobItem:
        values = dict(zip(_ITEM_COLUMNS, row))
        return JobItem(
            job_id=values['job_id'], item_id=values['item_id'], state=values['state'],
            endpoint_id=values['endpoint_id'], access_id=values['access_id'],
            access_revision=values['access_revision'], observation_id=values['observation_id'],
            error_code=values['error_code'],
        )

    def _job(self, conn: sqlite3.Connection, job_id: str) -> Job:
        _text(job_id, 'job_id', max_length=256)
        row = conn.execute(
            f'SELECT {", ".join(_JOB_COLUMNS)} FROM job WHERE id=?', (job_id,)).fetchone()
        if row is None:
            raise JobNotFound(job_id)
        # Each batch still reads the current transaction's row. Only reuse
        # the frozen Job and its nested Scope while every column matches.
        values = tuple(row)
        previous = self._last_job
        if previous is not None and previous[0] == values:
            return previous[1]
        job = self._job_from_row(values)
        self._last_job = values, job
        return job

    @staticmethod
    def _require_job(conn: sqlite3.Connection, job_id: str) -> None:
        """Check existence in this transaction without loading the input filters."""
        _text(job_id, 'job_id', max_length=256)
        if conn.execute('SELECT 1 FROM job WHERE id=?', (job_id,)).fetchone() is None:
            raise JobNotFound(job_id)

    def _item(self, conn: sqlite3.Connection, job_id: str, item_id: str) -> JobItem:
        row = conn.execute(
            f'SELECT {", ".join(_ITEM_COLUMNS)} FROM job_item WHERE job_id=? AND item_id=?',
            (job_id, item_id)).fetchone()
        if row is None:
            raise ItemNotFound(f'{job_id}/{item_id}')
        return self._item_from_row(row)

    def job(self, job_id: str) -> Job:
        return self._job(self._conn, job_id)

    def items(self, job_id: str, *, state: str | None = None, limit: int | None = None) -> list[JobItem]:
        if state is not None and state not in ITEM_STATES:
            raise Validation(f'unknown item state {state}')
        self._require_job(self._conn, job_id)
        sql = f'SELECT {", ".join(_ITEM_COLUMNS)} FROM job_item WHERE job_id=?'
        params = [job_id]
        if state is not None:
            sql += ' AND state=?'
            params.append(state)
        sql += ' ORDER BY rowid'
        if limit is not None:
            sql += ' LIMIT ?'
            params.append(max(0, int(limit)))
        rows = self._conn.execute(sql, params).fetchall()
        return [self._item_from_row(row) for row in rows]

    def item(self, job_id: str, item_id: str) -> JobItem:
        return self._item(self._conn, job_id, item_id)

    def unfinished(self, job_id: str) -> int:
        self._require_job(self._conn, job_id)
        placeholders = ','.join('?' * len(UNFINISHED_ITEM_STATES))
        return int(self._conn.execute(
            f'SELECT count(*) FROM job_item WHERE job_id=? AND state IN ({placeholders})',
            (job_id, *UNFINISHED_ITEM_STATES)).fetchone()[0])

    def active_counts(self) -> dict[str, int]:
        """Count jobs occupying queue slots without loading individual jobs or items."""
        return dict(self._conn.execute(
            "SELECT state, count(*) FROM job WHERE state IN ('queued','running','paused') GROUP BY state"))

    def jobs(self, *, kind: str | None = None, state: str | None = None,
             collection_ids: Sequence[str] | None = None, pool_ids: Sequence[str] | None = None,
             limit: int | None = None, offset: int = 0, newest_first: bool = False) -> list[Job]:
        rows = self._job_rows(_JOB_COLUMNS, collection_ids, limit, offset,
                              kind=kind, state=state, newest_first=newest_first, pool_ids=pool_ids)
        return [self._job_from_row(row) for row in rows]

    def job_summaries(self, *, collection_ids: Sequence[str] | None = None, pool_ids: Sequence[str] | None = None,
                      limit: int | None = 50, offset: int = 0) -> list[dict]:
        """Page operator-visible fields in the default jobs() order."""
        rows = self._job_rows(_SUMMARY_COLUMNS, collection_ids, limit, offset, pool_ids=pool_ids)
        return [dict(zip(_SUMMARY_COLUMNS, row), stream=stream_id(row[0])) for row in rows]

    def _job_rows(self, columns, collection_ids, limit, offset, *, kind=None, state=None, newest_first=False,
                  pool_ids=None):
        clauses, params = [], []
        if pool_ids is not None:
            clauses, params = scope_sql(collection_ids, pool_ids)
        elif collection_ids is not None:
            if not collection_ids:
                return ()
            clauses.append(f'collection_id IN ({",".join("?" * len(collection_ids))})')
            params.extend(collection_ids)
        if kind is not None:
            clauses.append('kind=?')
            params.append(kind)
        if state is not None:
            if state not in JOB_STATES:
                raise Validation(f'unknown job state {state}')
            clauses.append('state=?')
            params.append(state)
        source = ' FROM job AS j' if pool_ids is not None else ' FROM job'
        if collection_ids is None and state is None and kind is not None:
            # A kind-only filter has no matching ordering index. State polls
            # can instead seek directly to the running or queued range.
            source += ' NOT INDEXED'
        if clauses:
            source += ' WHERE ' + ' AND '.join(clauses)
        order = ' ORDER BY created_at DESC, id DESC' if newest_first else ' ORDER BY created_at, id'
        source += order
        limit = -1 if limit is None else int(limit)
        offset = max(0, int(offset))
        if limit >= 0 or offset:
            source += ' LIMIT ?'
            params.append(limit)
        if offset:
            source += ' OFFSET ?'
            params.append(offset)
        if offset and limit > 0 and collection_ids and len(collection_ids) > 1:
            # Each collection is ordered separately. Sort just the index
            # keys across collections, then fetch the requested rows. IN
            # does not preserve order, so order the small page again.
            source = ' FROM job WHERE rowid IN (SELECT rowid' + source + ')' + order
        return self._conn.execute(f'SELECT {", ".join(columns)}' + source, params)

    def count_jobs(self, *, collection_ids: Sequence[str] | None = None,
                   pool_ids: Sequence[str] | None = None) -> int:
        if pool_ids is not None:
            conditions, params = scope_sql(collection_ids, pool_ids)
            return int(self._conn.execute(
                'SELECT count(*) FROM job AS j WHERE ' + ' AND '.join(conditions), params).fetchone()[0])
        if collection_ids is None:
            return int(self._conn.execute('SELECT count(*) FROM job').fetchone()[0])
        if not collection_ids:
            return 0
        placeholders = ','.join('?' * len(collection_ids))
        return int(self._conn.execute(
            f'SELECT count(*) FROM job WHERE collection_id IN ({placeholders})',
            tuple(collection_ids)).fetchone()[0])

    def result_events(self, job: Job, *, after_seq: int, limit: int):
        """Only committed observations still belonging to this job's live collection."""
        return self._result_rows(job, after_seq, limit, probe=True)

    def _result_rows(self, job, after_seq, limit, positions=(), *, probe=False):
        # Partial queue items yield no results. For a long tail with
        # few potentially matching items, rule out unrelated IDs before
        # seeking into the queue for each verdict. Probe only the indexes
        # and use the same snapshot for the bounded list and the joins.
        params = [job.collection_id, job.id, after_seq]
        shortlist = ''
        if positions:
            # Previously located sparse windows still undergo every live
            # join. Only the event index seeks change.
            shortlist = f"AND v.seq IN ({','.join('?' * len(positions))}) "
            params.extend(positions)
        elif probe and after_seq and self._conn.in_transaction:
            long_tail = self._conn.execute(
                'SELECT 1 FROM job_event WHERE job_id=? AND seq > ? + 128 LIMIT 1', (job.id, after_seq)).fetchone()
            candidates = "FROM job_item WHERE job_id=? AND state IN ('done','unreachable')"
            if long_tail and self._has_queue_index() and not self._conn.execute(
                    f'SELECT 1 {candidates} LIMIT 1 OFFSET 32', (job.id,)).fetchone():
                shortlist = f"AND json_extract(v.data_json,'$.item_id') IN (SELECT item_id {candidates}) "
                params.append(job.id)

        # LIMIT 1 keeps SQLite from flattening EXISTS into a late join.
        # Check the live, nonempty collection once before the ordered
        # event scan. Skip removed items before fetching observations.
        return self._conn.execute(
            "SELECT v.seq,v.at,i.item_id,i.state,e.canonical,o.job_id,o.verdict "
            "FROM collections c CROSS JOIN job_event v "
            "CROSS JOIN job_item i ON i.job_id=v.job_id AND i.item_id=json_extract(v.data_json,'$.item_id') "
            "CROSS JOIN membership m ON m.collection_id=c.id AND m.endpoint_id=i.endpoint_id "
            "CROSS JOIN observations o ON o.id=i.observation_id AND o.endpoint_id=i.endpoint_id "
            "CROSS JOIN endpoints e ON e.id=i.endpoint_id "
            "WHERE c.id=? AND c.archived_at IS NULL "
            "AND EXISTS (SELECT 1 FROM membership WHERE collection_id=c.id LIMIT 1) "
            "AND v.job_id=? AND v.seq>? AND v.type='item.verdict' "
            f"{shortlist}AND i.state IN ('done','unreachable') AND o.profile_id=? AND o.profile_revision=? "
            "ORDER BY v.seq LIMIT ?",
            (*params, job.scope.profile_id, job.scope.profile_revision, limit)
        ).fetchall()

    def recheck_hint(self, job: Job, endpoint: str, verdict: Mapping[str, Any]) -> dict:
        """Estimate an inspection interval from past completed success runs.

        A failure is observed at a check, not at the instant a connection
        stopped working. This is a scheduling hint, never a new validity TTL.
        """
        return self.recheck_hints(job, [(endpoint, verdict)]).get(0, {})

    def recheck_hints(self, job: Job, results: Sequence[tuple[str, Mapping[str, Any]]]) -> dict:
        """Read one SSE batch in the caller's snapshot, keyed by result position."""
        from itertools import groupby

        hints = {}
        params = []
        for index, (endpoint, verdict) in enumerate(results):
            checked = verdict.get('checked_at')
            expires = verdict.get('valid_until')
            if (type(checked) in (int, float) and type(expires) in (int, float)
                    and 0 < checked < expires < float('inf') and verdict.get('check_passed') is True):
                params.extend((index, endpoint, checked))
                hints[index] = {'completed_intervals': 0}
        if not hints:
            return hints

        # Seek the 64 newest rows separately for each result, before
        # filtering verdict scope. CROSS JOIN keeps each window together
        # so only one endpoint's samples are in memory at a time.
        values = ','.join(['(?,?,?)'] * len(hints))
        summary = ("CASE WHEN typeof(o.verdict)='text' AND length(CAST(o.verdict AS BLOB)) >= 1024 "
                   "AND json_valid(o.verdict) THEN json_remove(o.verdict,'$.samples') END")
        sql = (
            f'WITH wanted(pos,endpoint,checked) AS (VALUES {values}) '
            'SELECT w.pos,o.started_at,o.rowid,o.verdict,{summary} FROM wanted w '
            'CROSS JOIN observations o ON o.rowid IN ('
            'SELECT rowid FROM observations WHERE endpoint_id=w.endpoint '
            'AND profile_id=? AND profile_revision=? AND started_at<w.checked '
            'ORDER BY started_at DESC LIMIT 64)')
        params.extend((job.scope.profile_id, job.scope.profile_revision))
        try:
            rows = self._conn.execute(sql.format(summary=summary), params)
        except sqlite3.OperationalError as exc:
            # Standalone hint readers also work on SQLite builds without JSON.
            if not str(exc).startswith('no such function: json_'):
                raise
            rows = self._conn.execute(sql.format(summary='NULL'), params)
        for index, group in groupby(rows, key=lambda row: row[0]):
            hints[index] = self._interval_hint(results[index][1], group)
        return hints

    @staticmethod
    def _interval_hint(verdict, rows):
        import sys
        from statistics import median

        scope = ('collection_id', 'network_id', 'access_id', 'access_revision')
        samples = []
        digits = sys.get_int_max_str_digits()
        depth = sys.getrecursionlimit() // 2
        for _, at, rid, raw, summary in rows:
            # Hints never inspect individual attempts. Keep Python's full
            # decoder for NUL suffixes, long integers and deep documents
            # that SQLite might otherwise accept when removing samples.
            # A number over the limit spans at least four stride samples.
            if (summary is not None and '\0' not in raw and raw.count('[') + raw.count('{') < depth
                    and not (digits and len(raw) > digits and re.search('[0-9]{4}', raw[::digits // 4]))):
                raw = summary
            try:
                row = json.loads(raw)
            except (TypeError, ValueError, RecursionError):
                continue
            if not isinstance(row, dict) or any(row.get(k) != verdict.get(k) for k in scope):
                continue
            # IN returns rowids out of time order. Restore the start index's
            # descending times and ascending rowid tie-breaker.
            passed = row.get('check_passed')
            if type(passed) is bool:
                samples.append((at, -rid, passed))
        checked, expires = verdict['checked_at'], verdict['valid_until']
        spans = []
        failure = first = None
        for at, _, passed in sorted(samples, reverse=True):
            if passed is True:
                first = at
            elif passed is False:
                if first is not None and failure is not None and first < failure:
                    spans.append(failure - first)
                failure, first = at, None
        if first is not None and failure is not None and first < failure:
            spans.append(failure - first)
        hint = {'completed_intervals': len(spans)}
        if len(spans) >= 3:
            typical = median(spans)
            hint.update(median_observed_uptime_s=typical,
                        suggested_recheck_at=min(expires, checked + typical / 2))
        return hint

    def events(self, job_id: str, *, after_seq: int = 0, limit: int = 500,
               types: Sequence[str] | None = None) -> list[JobEvent]:
        """Events of a job with ``seq > after_seq`` (§5.7 resume rule)."""
        self._require_job(self._conn, job_id)
        events = []
        for seq, at, kind, code, raw in self._event_rows(job_id, after_seq, limit, types):
            data = json.loads(raw or '{}')
            events.append(JobEvent(job_id=job_id, seq=seq, at=at, type=kind, code=code,
                                   data=MappingProxyType(data), item_id=data.get('item_id')))
        return events

    def _event_rows(self, job_id, after_seq, limit, types=None):
        params: list[Any] = [job_id, int(after_seq)]
        sql = f'SELECT {", ".join(_EVENT_COLUMNS)} FROM job_event WHERE job_id=? AND seq>?'
        if types:
            sql += f' AND type IN ({",".join("?" * len(types))})'
            params.extend(types)
        sql += ' ORDER BY seq LIMIT ?'
        params.append(int(limit))
        return self._conn.execute(sql, params).fetchall()

    def _event_page(self, job: Job, after_seq: int, limit: int):
        """For a job just authorized in this snapshot, decode each payload once."""
        items = []
        decoder = json.JSONDecoder(parse_float=_event_number, parse_constant=_event_number)
        for seq, at, kind, code, raw in self._event_rows(job.id, after_seq, limit):
            if isinstance(raw, bytes):  # Legacy BLOB with a JSON encoding marker.
                data = json.loads(raw or '{}', parse_float=_event_number, parse_constant=_event_number)
            else:
                data = decoder.decode(raw or '{}')
            items.append(_event_json(job.id, seq, at, kind, code, data.get('item_id'), data))
        return items

    def last_seq(self, job_id: str) -> int:
        row = self._conn.execute('SELECT max(seq) FROM job_event WHERE job_id=?',
                                 (job_id,)).fetchone()
        return 0 if row is None or row[0] is None else int(row[0])

    def pause_reason(self, job: Job) -> str | None:
        """Expose a recognized pause transition, never its raw event or a stale interrupt."""
        if job.state != 'paused':
            return None
        row = self._conn.execute(
            "SELECT code, data_json FROM job_event WHERE job_id=? AND type='job.state' "
            "ORDER BY seq DESC LIMIT 1", (job.id,)).fetchone()
        if not row or row[0] not in ('paused_by_user', CODE_INTERRUPTED):
            return None
        try:
            event = json.loads(row[1])
            # A damaged or ambiguous record is not evidence for a pause reason.
            if (not isinstance(event, dict) or event.get('to') != 'paused'
                    or event.get('from') not in ('queued', 'running') or _canonical(event) != row[1]):
                return None
        except (ValueError, RecursionError, TypeError, OverflowError):
            return None
        if row[0] == 'paused_by_user' and event.get('action') == 'pause':
            return 'paused_by_user'
        if row[0] == CODE_INTERRUPTED and event.get('action') == 'recover':
            return 'heartbeat_timeout'
        return None

    def run_eta(self, job_id: str) -> dict:
        """Safe run forecast from one read snapshot without scanning the item journal."""
        conn = self._conn
        own = not conn.in_transaction
        if own:
            conn.execute('BEGIN')
        try:
            return self._run_eta_snapshot(self._job(conn, job_id))
        finally:
            if own:
                conn.rollback()

    def _run_eta_snapshot(self, job, *, execution=None, collection=None, progress=None, checkpoints=None):
        """Use any counters already read from the same authorized snapshot."""
        from .run_eta import estimate

        if job.kind != 'run' or job.state not in JOB_STATES:
            raise Validation('run_eta requires a run job with a known state')

        def read(name):
            if checkpoints is not None:
                return json.loads(checkpoints[name] or '{}') or {}
            return (self._get_checkpoint(self._conn, job.id, name) or {}).get('state') or {}

        counts = {} if job.scope.filters.get('reuse_fresh') is False else read('run_counts')
        if job.cli_owned:
            return estimate(job, read('cli_progress'), {}, counts, current=True)
        if execution is None:
            execution = read('execution')
        if collection is None:
            collection = read('collection')
        current = True
        if job.state == 'running':
            seq = execution.get('queue_seq')
            last = progress['last_seq'] if progress is not None else self.last_seq(job.id)
            current = type(seq) is int and seq == last
        return estimate(job, execution, collection, counts, current=current)

    def progress_many(self, job_ids, *, collection_ids=None, pool_ids=None):
        """One snapshot of visible queues. Never materialize a Job, checkpoint or event payload."""
        if not job_ids:
            return {}
        marks = ','.join('?' for _ in job_ids)
        params = list(job_ids)
        conditions = [f'j.id IN ({marks})']
        scope, values = scope_sql(collection_ids, pool_ids)
        conditions.extend(scope)
        params.extend(values)
        # Seek distinct states only for authorized jobs. Carry their event
        # positions through the recursion so each journal is probed once.
        # The final NULL counts legacy NULL states and preserves empty jobs.
        visible_sql = f"""
            WITH RECURSIVE visible AS (
                SELECT j.id, j.kind, j.state,
                       (SELECT max(e.seq) FROM job_event e WHERE e.job_id=j.id) AS last_seq
                FROM job j WHERE {' AND '.join(conditions)}
            ),"""
        if self._has_queue_index():
            # If the 33rd entry from each end belongs to the same job,
            # at most 32 entries lie on either side of it. As in
            # _INDEXED_PROGRESS, derive one large state from the page
            # count, subtracting both neighbours and the remaining states.
            # Claims usually follow insertion order. A point lookup near
            # the middle lets us skip a long finished range late in a run.
            # Holes or out-of-order work only affect which count we derive.
            sql = """
                states(id, kind, status, last_seq, value) AS (
                    SELECT v.id, v.kind, v.state, v.last_seq,
                           (SELECT state FROM job_item WHERE job_id=v.id AND state IS NOT NULL
                            ORDER BY state LIMIT 1)
                    FROM visible v
                    UNION ALL
                    SELECT s.id, s.kind, s.status, s.last_seq,
                           (SELECT state FROM job_item WHERE job_id=s.id AND state>s.value
                            ORDER BY state LIMIT 1)
                    FROM states s WHERE value IS NOT NULL
                ), skipped AS (
                    SELECT id, value FROM states
                    WHERE id=(SELECT job_id FROM job_item ORDER BY job_id LIMIT 1 OFFSET 32)
                      AND id=(SELECT job_id FROM job_item ORDER BY job_id DESC LIMIT 1 OFFSET 32)
                      AND EXISTS (SELECT 1 FROM job_item WHERE job_id=states.id AND state=states.value
                                  LIMIT 1 OFFSET 31)
                    ORDER BY value=(SELECT state FROM job_item WHERE job_id=states.id AND rowid=
                                    ((SELECT min(rowid) FROM job_item) + (SELECT max(rowid) FROM job_item))/2)
                             DESC, value='pending' DESC LIMIT 1
                )
                SELECT s.id, s.kind, s.status, s.last_seq, s.value,
                       CASE WHEN k.id IS NULL THEN
                           (SELECT count(*) FROM job_item WHERE job_id=s.id AND state IS s.value) END,
                       CASE WHEN k.id IS NOT NULL THEN (SELECT count(*) FROM job_item)
                           - (SELECT count(*) FROM job_item WHERE job_id<s.id)
                           - (SELECT count(*) FROM job_item WHERE job_id>s.id) END
                FROM states s LEFT JOIN skipped k ON k.id=s.id AND k.value=s.value"""
        else:
            sql = """
                counts AS (
                    SELECT job_id, state, count(*) AS n FROM job_item
                    WHERE job_id IN (SELECT id FROM visible) GROUP BY job_id, state
                )
                SELECT v.id, v.kind, v.state, v.last_seq, c.state, c.n, NULL
                FROM visible v LEFT JOIN counts c ON c.job_id=v.id"""
        rows = self._conn.execute(visible_sql + sql, params)
        visible = {}
        skipped = None
        for job_id, kind, state, seq, item_state, count, size in rows:
            if job_id not in visible:
                progress = dict(total=0, finished=0, unfinished=0, last_seq=seq or 0,
                                by_state=dict.fromkeys(ITEM_STATES, 0))
                visible[job_id] = dict(id=job_id, kind=kind, state=state, progress=progress)
            progress = visible[job_id]['progress']
            if size is not None:
                skipped = progress, item_state, size
            elif count:
                self._add_state_count(progress, item_state, count)
        if skipped is not None:
            progress, item_state, size = skipped
            self._add_state_count(progress, item_state, size - progress['total'])
        return visible

    def eta_progress(self, visible):
        """Add run forecasts to already scoped queues inside the same read transaction."""
        runs = [row['id'] for row in visible.values() if row['kind'] == 'run']
        if not runs:
            return
        from . import run_inputs

        # One indexed join for the batch. Keep large lists of completed feeds
        # out of Python. Multi-path json_extract preserves JSON booleans.
        marks = ','.join('?' for _ in runs)
        columns = ', '.join('j.' + name for name in _JOB_COLUMNS)
        rows = self._conn.execute(f"""
            SELECT {columns}, e.state_json, b.state_json, n.state_json,
                   CASE WHEN instr(j.scope_json, '"local_inputs"') THEN c.state_json
                        ELSE json_extract(c.state_json, '$.queue_ready', '$.sources_done', '$.sources_total') END
            FROM job j
            LEFT JOIN checkpoint e ON e.job_id=j.id AND e.name='execution'
            LEFT JOIN checkpoint b ON b.job_id=j.id AND b.name='cli_progress'
            LEFT JOIN checkpoint n ON n.job_id=j.id AND n.name='run_counts'
            LEFT JOIN checkpoint c ON c.job_id=j.id AND c.name='collection'
            WHERE j.id IN ({marks})""", runs)
        for row in rows:
            job = self._job_from_row(row)
            item = visible[job.id]
            execution, cli, counts, collection = row[-4:]
            saved = json.loads(collection or '{}')
            if isinstance(saved, list):
                saved = dict(zip(('queue_ready', 'sources_done', 'sources_total'), saved, strict=True))
            filters = job.scope.filters
            if filters.get('local_inputs'):
                staged = run_inputs.progress(filters['local_inputs'], filters.get('staged_candidates'), saved)
                if staged:
                    item['staged'] = staged
            checkpoints = {'execution': execution, 'cli_progress': cli, 'run_counts': counts}
            item['eta'] = self._run_eta_snapshot(job, collection=saved, progress=item['progress'],
                                                 checkpoints=checkpoints)

    def staged_progress(self, visible):
        """Supplement an authorized batch of queues within its read transaction."""
        runs = [row['id'] for row in visible.values() if row['kind'] == 'run']
        if not runs:
            return
        from . import run_inputs

        # Restrict the checkpoint lookup to staged runs. Ordinary jobs can
        # have a large source journal that a progress poll must not load.
        marks = ','.join('?' for _ in runs)
        rows = self._conn.execute(f"""
            SELECT j.id, j.scope_json, c.state_json FROM job j
            LEFT JOIN checkpoint c ON c.job_id=j.id AND c.name='collection'
            WHERE j.id IN ({marks}) AND instr(j.scope_json, '"local_inputs"')""", runs)
        for job_id, scope, state in rows:
            try:
                scope = json.loads(scope)
                saved = json.loads(state) if state is not None else {}
            except (ValueError, TypeError, RecursionError):
                continue
            filters = scope.get('filters') if isinstance(scope, dict) else None
            if isinstance(filters, dict):
                counters = run_inputs.progress(filters.get('local_inputs'), filters.get('staged_candidates'), saved)
                if counters:
                    visible[job_id]['staged'] = counters

    @staticmethod
    def _add_state_count(progress, item_state, count):
        by_state = progress['by_state']
        bucket = item_state if item_state in ITEM_STATES else 'unknown'
        by_state[bucket] = by_state.get(bucket, 0) + count
        progress['total'] += count
        progress['finished' if item_state in TERMINAL_ITEM_STATES else 'unfinished'] += count

    def _has_queue_index(self):
        # A standalone lifecycle store can predate the covering index.
        # Keep the single table scan there instead of scanning per state.
        index = tuple(row[2] for row in self._conn.execute('PRAGMA index_info(job_item_state)'))
        return index[:2] == ('job_id', 'state')

    def queue_progress(self, job: Job) -> dict:
        """Only queue counts and event position for an already loaded job."""
        conn = self._conn
        # The choice only affects cost. A stale Job cannot affect counts.
        common = 'done' if job.terminal else 'pending'
        # The indexed statement always yields at least one row and also
        # carries the event position, so counts and last_seq come from one
        # statement (one read even in autocommit mode) without a second seek.
        indexed = self._has_queue_index()
        if indexed:
            rows = conn.execute(_INDEXED_PROGRESS, (job.id, common))
        else:
            rows = conn.execute('SELECT state, count(*), NULL, NULL FROM job_item WHERE job_id=? GROUP BY state',
                                (job.id,))
        counts = {state: 0 for state in ITEM_STATES}
        single_total = None
        last_seq = 0
        for state, count, size, seq in rows:
            if seq is not None:
                last_seq = int(seq)
            if count is None:
                common = state
                single_total = size
            elif count:
                counts[state] = int(count)
        total = sum(counts.values())
        if single_total is not None:
            counts[common] = single_total - total
            total = single_total
        finished = sum(counts[state] for state in TERMINAL_ITEM_STATES)
        if not indexed:
            last_seq = self.last_seq(job.id)
        return dict(total=total, finished=finished, unfinished=total - finished,
                    by_state=counts, last_seq=last_seq)

    def progress(self, job_id: str, *, now: float | None = None) -> Progress:
        """Counters of a job in one snapshot, plus its budget position."""
        stamp = self._now(now)
        conn = self._conn
        job = self._job(conn, job_id)
        queue = self.queue_progress(job)
        counts, total, finished = queue['by_state'], queue['total'], queue['finished']
        deadline = self._deadline(conn, job, stamp)
        suspend = self._get_checkpoint(conn, job_id, 'suspend') or {'state': {}}
        slept = float(suspend['state'].get('total_slept_s') or 0.0)
        interrupt = (self._get_checkpoint(conn, job_id, 'interrupt') or {}).get('state') or {}
        started = job.started_at
        return Progress(
            job_id=job_id, state=job.state, state_detail=self._state_detail(job, counts, total,
                                                                           finished, interrupt),
            by_state=MappingProxyType(counts), total=total, finished=finished,
            unfinished=queue['unfinished'], last_seq=queue['last_seq'],
            elapsed_s=max(0.0, (job.finished_at or stamp) - started) if started else 0.0,
            remaining_s=None if deadline is None else max(0.0, deadline - stamp),
            deadline_at=deadline, slept_s=slept,
            last_checkpoint=self._last_checkpoint(conn, job_id),
        )

    @staticmethod
    def _state_detail(job: Job, counts: Mapping[str, int], total: int, finished: int,
                      interrupt: Mapping[str, Any]) -> str | None:
        """Why a job is in its terminal state, in the §4.3 vocabulary."""
        if job.state in ('created', 'queued', 'running'):
            return None
        if job.state == 'cancelled':
            return DETAIL_CANCELLED
        if job.state == 'timed_out':
            return DETAIL_BUDGET
        if job.state == 'paused':
            return DETAIL_CRASHED if interrupt.get('reason') == 'heartbeat_timeout' else DETAIL_STOPPED
        if job.state == 'failed':
            return DETAIL_ALL_FAILED if counts.get('done', 0) == 0 else DETAIL_STOPPED
        if finished < total:
            return DETAIL_STOPPED
        if total == 0 or counts.get('done', 0) == 0:
            return DETAIL_ALL_FAILED if total else DETAIL_EMPTY
        return DETAIL_COMPLETE

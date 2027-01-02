"""Store source observations, generations and cache state for the collector.

Resolve shared policy and write hooks through proxytool at call time so
overrides at the original import paths still apply.
"""
from __future__ import annotations

import json
from pathlib import Path
import sqlite3
import time

from proxy_workbench.base.storage import db as schema
from proxy_workbench.base import http_outcomes
from . import abandoned


def _source_state_row(db, source_id, endpoint_id=''):
    """The stored state of one source, whatever row factory the caller set.

    ``sqlite3.Row``, a plain tuple and a dict row are all read here, because the
    same connection is handed in by the CLI, the API and the tests and each of
    them configures ``row_factory`` its own way.
    """
    cursor = db.execute('SELECT s.*, o.status AS generation_status FROM source_state s '
                        'LEFT JOIN source_generation g ON g.id=s.last_good_generation '
                        'LEFT JOIN source_observation o ON o.id=g.observation_id '
                        'WHERE s.source_id=? AND s.endpoint_id=?',
                        (source_id, endpoint_id or ''))
    row = cursor.fetchone()
    if row is None:
        return None
    if isinstance(row, sqlite3.Row):
        return dict(row)
    if isinstance(row, dict):
        return dict(row)
    return dict(zip([item[0] for item in cursor.description], row))


def _source_state_for_fetch(db, source_id):
    """Recover refusals committed before interrupted source_state writes."""
    from ..checks.engine import (
        SOURCE_BACKOFF_S,
        SOURCE_QUARANTINE_AFTER,
        SOURCE_QUARANTINE_S,
        _source_backoff_seconds,
        _source_state_row,
    )

    state = _source_state_row(db, source_id)
    # The indexed newest observation normally matches the saved state. Stop
    # there so an explicit recovery isn't undone. Only a missing suffix of
    # refusals is relevant, and the backoff saturates after a few attempts.
    rows = db.execute('SELECT ended_at, status, retry_after FROM source_observation '
                      'WHERE source_id=? ORDER BY id DESC LIMIT ?', (source_id, len(SOURCE_BACKOFF_S)))
    missing = []
    for row in rows:
        if isinstance(row, dict):
            row = (row['ended_at'], row['status'], row['retry_after'])
        ended, status, retry = row
        if (ended == (state or {}).get('last_attempt_at') or type(ended) not in (int, float)
                or (status != 429 and status not in http_outcomes.TRANSIENT_TARGET_STATUSES)):
            break
        missing.append((ended, retry))
    for ended, retry in reversed(missing):
        state = state or {}
        failures = (state.get('consecutive_failures') or 0) + 1
        if type(retry) in (int, float) and 0 <= retry <= 253402300799:
            state['retry_after'] = max(retry, state.get('retry_after') or 0)
        state['backoff_until'] = max(ended + _source_backoff_seconds(failures), state.get('retry_after') or 0,
                                     state.get('backoff_until') or 0)
        if failures >= SOURCE_QUARANTINE_AFTER:
            state['quarantine_until'] = max(ended + SOURCE_QUARANTINE_S, state.get('quarantine_until') or 0)
        state.update(consecutive_failures=failures, last_attempt_at=ended)
    return state


def record_source_observation(db, run_id, plan, endpoint_url, *, started_at, ended_at,
                              http_state, parse_state, cache_state, outcome, status=None,
                              attempts=0, pages=0, nbytes=0, received=0, recognized=0,
                              accepted=0, rejected=0, duplicate=0, blocked=0,
                              new_endpoints=0, partial=0, error=None, retryable=False,
                              body_sha256=None, profile_digest=None, retry_after=None):
    """One fetch of one source, with the counters F21 compares sources by.

    Counters are about *this* fetch, not about the source in general: "raw",
    "valid", "duplicate", "new".  A source that offered nothing is recorded as
    a run that delivered nothing, which is a different statement from one that
    was never tried.
    """
    db.execute(
        'INSERT OR REPLACE INTO source_observation(run_id, source_id, endpoint_id, started_at, ended_at,'
        ' http_state, parse_state, cache_state, outcome, status, attempts, pages, bytes, received,'
        ' recognized, accepted, rejected, duplicate, duplicates_existing, blocked, new_endpoints,'
        ' partial, error, retryable, body_sha256, fallback_used, profile_digest, retry_after)'
        ' VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
        (run_id, plan.source_id, endpoint_url, started_at, ended_at, http_state, parse_state,
         cache_state, outcome, status, int(attempts), int(pages), int(nbytes), int(received),
         int(recognized), int(accepted), int(rejected), int(duplicate), 0, int(blocked),
         int(new_endpoints), 1 if partial else 0, error, 1 if retryable else 0, body_sha256,
         0, profile_digest, retry_after))


def stored_generation(db, source_id, now=None, endpoint_id=''):
    """The last good answer a source gave, with its age, or ``None``.

    Read by the collector when the origin answers ``304 Not Modified``: the
    conditional request proved the stored answer is still current, so the run
    reports that answer instead of an empty one.  ``record_count`` is the number
    the run counted when it was fetched; the age is measured from when it was
    written, so "delivered 51 936, 4 minutes old" is a statement about the
    source and not about this run.
    """
    from ..checks.engine import _source_state_row

    clock = now or time.time
    try:
        state = _source_state_row(db, source_id, endpoint_id)
        if state is not None and state.get('generation_status') == 206:
            return None
        if state is not None and state.get('last_good_generation'):
            row = db.execute('SELECT id, record_count, created_at FROM source_generation WHERE id=?',
                             (state['last_good_generation'],)).fetchone()
        else:
            row = db.execute('SELECT g.id, g.record_count, g.created_at FROM source_generation g'
                             ' LEFT JOIN source_observation o ON o.id=g.observation_id'
                             ' WHERE g.source_id=? AND g.last_good=1 AND o.status IS NOT 206'
                             ' ORDER BY g.id DESC LIMIT 1',
                             (source_id,)).fetchone()
    except sqlite3.Error:
        return None
    if row is None:
        return None
    created = float(row['created_at'] if isinstance(row, sqlite3.Row) else row[2] or 0)
    return {'generation_id': int(row['id'] if isinstance(row, sqlite3.Row) else row[0]),
            'rows': int(row['record_count'] if isinstance(row, sqlite3.Row) else row[1] or 0),
            'age_seconds': max(0.0, clock() - created) if created else None}


def record_source_generation(db, plan, observation_id, endpoints, *, state, now, endpoint_url=None,
                             profile_digest=None, estimated_bytes=0, metadata=None):
    """An immutable snapshot of what one source offered this time.

    A generation is a record of an answer, not a mutable list: a later fetch
    that fails leaves it alone, which is what "last good" means and what keeps
    a provider outage from wiping a working collection.
    """
    if state in ('304', 'not_modified'):
        # A 304 is a validation of the transport, not a new answer.  Creating a
        # generation here is what made "not modified" look like "delivered
        # nothing" in the source views.
        return None
    if not db.in_transaction:
        db.execute('BEGIN')
    cursor = db.execute(
        'INSERT INTO source_generation(source_id, observation_id, state, active, last_good,'
        ' created_at, record_count, estimated_bytes, profile_digest, endpoint_url)'
        ' VALUES (?,?,?,0,0,?,?,?,?,?)',
        (plan.source_id, observation_id, state, now, len(endpoints), int(estimated_bytes),
         profile_digest, endpoint_url))
    generation = cursor.lastrowid
    metadata = metadata or {}
    db.executemany('INSERT OR IGNORE INTO source_generation_entry(generation_id, endpoint_id,'
                   ' metadata_json) VALUES (?,?,?)',
                   ((generation, schema.endpoint_id(value),
                     json.dumps(metadata[value], ensure_ascii=False) if value in metadata else None)
                    for value in dict.fromkeys(endpoints)))
    db.execute('UPDATE source_generation SET active=0, last_good=0 WHERE source_id=? AND id<>?',
               (plan.source_id, generation))
    db.execute('UPDATE source_generation SET active=1, last_good=1 WHERE id=?', (generation,))
    return generation


def record_source_state(db, plan, endpoint_url, *, now, etag=None, last_modified=None,
                        final_url=None, success=False, error=None, retry_after=None,
                        previous=None, generation=None, not_modified=False, limited=False,
                        feed_digest=None):
    """Cache validators, backoff and quarantine of one source.

    A successful fetch clears the backoff and the quarantine; three failures in
    a row quarantine the source, so a provider that has gone away is asked
    hourly instead of every collection.  The previous generation is kept and
    only promoted to ``last_good`` on a real answer -- a 304 is a validation of
    the transport, not a new one.
    """
    from ..checks.engine import (
        SOURCE_QUARANTINE_AFTER,
        SOURCE_QUARANTINE_S,
        _source_backoff_seconds,
    )

    previous = previous or {}
    # 304 is a working transport with a current answer, so it must not spend the
    # failure budget: counting it as a failure quarantined a perfectly healthy
    # source after three collections, and every collection after that stopped
    # asking it at all.
    answered = bool(success or not_modified)
    # A body past the user's own limits came from a working transport: it is
    # neither backed off nor quarantined, so raising the limit takes effect on
    # the next collection.
    healthy = answered or bool(limited)
    failures = 0 if healthy else int(previous.get('consecutive_failures') or 0) + 1
    # Validators describe the body they came with.  Only a body that was read
    # whole may replace them; otherwise a later 304 would vouch for a body
    # that was never stored.  A 304 without validators keeps the stored ones.
    if not_modified:
        etag = etag or previous.get('etag')
        last_modified = last_modified or previous.get('last_modified')
    elif not success:
        etag, last_modified = previous.get('etag'), previous.get('last_modified')
    backoff_until = None
    quarantine_until = None if healthy else previous.get('quarantine_until')
    if not healthy:
        backoff_until = now + _source_backoff_seconds(failures)
        if retry_after is not None:
            backoff_until = max(backoff_until, retry_after)
        if failures >= SOURCE_QUARANTINE_AFTER:
            quarantine_until = now + SOURCE_QUARANTINE_S
    current = previous.get('current_generation')
    last_good = previous.get('last_good_generation')
    if success and generation:
        current, last_good = generation, generation
    values = (plan.source_id, '', final_url or endpoint_url, etag, last_modified, now,
              now if answered else previous.get('last_success_at'),
              now if success else previous.get('last_body_at'),
              now if not_modified else previous.get('last_304_at'),
              current, last_good, failures, backoff_until, quarantine_until,
              None if healthy else retry_after, error,
              feed_digest if success else previous.get('profile_digest'))
    db.execute(
        'INSERT INTO source_state(source_id, endpoint_id, final_url, etag, last_modified,'
        ' last_attempt_at, last_success_at, last_body_at, last_304_at, current_generation,'
        ' last_good_generation, consecutive_failures, backoff_until, quarantine_until, retry_after,'
        ' last_error, profile_digest)'
        ' VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)'
        ' ON CONFLICT(source_id, endpoint_id) DO UPDATE SET'
        ' final_url=excluded.final_url, etag=excluded.etag, last_modified=excluded.last_modified,'
        ' last_attempt_at=excluded.last_attempt_at,'
        ' last_success_at=excluded.last_success_at, last_body_at=excluded.last_body_at,'
        ' last_304_at=excluded.last_304_at, current_generation=excluded.current_generation,'
        ' last_good_generation=excluded.last_good_generation,'
        ' consecutive_failures=excluded.consecutive_failures, backoff_until=excluded.backoff_until,'
        ' quarantine_until=excluded.quarantine_until, retry_after=excluded.retry_after,'
        ' last_error=excluded.last_error, profile_digest=excluded.profile_digest',
        values)


def record_source_identity(db, plan):
    """Family, publisher and dataset of one source.

    ``dataset_group`` is what F21 needs to tell "the same list published twice"
    from "two independent publishers"; without it two byte-identical lists look
    like independent corroboration.
    """
    db.execute('INSERT INTO source_identity(source_id, family_id, publisher_id, metadata_json)'
               ' VALUES (?,?,?,?) ON CONFLICT(source_id) DO UPDATE SET'
               ' family_id=excluded.family_id, publisher_id=excluded.publisher_id,'
               ' metadata_json=excluded.metadata_json',
               (plan.source_id, plan.family_id, plan.publisher_id,
                json.dumps(plan.identity, sort_keys=True)))


def source_contributions(db, source_ids=()):
    """What each source actually contributed, for the source views.

    ``source_management.attach_contributions`` calls this by name and checks
    that it exists, so an exclusive set and a shared set are computed from the
    same numbers on every surface.
    """
    # Latest active generations only: historical answers never inflate the
    # contribution of the current dataset. Legacy rows remain visible as seen.
    ids = list(dict.fromkeys(source_ids)) if source_ids else [
        row[0] for row in db.execute('SELECT DISTINCT source FROM candidate_seen')]
    result = {source_id: {'seen': 0, 'accepted': 0, 'exclusive': 0, 'shared': 0}
              for source_id in ids}
    if not ids:
        return result
    marks = ','.join('?' for _ in ids)
    for source_id, count in db.execute(
            f'SELECT source,COUNT(*) FROM candidate_seen WHERE source IN ({marks}) GROUP BY source', ids):
        result[source_id]['seen'] = count
    rows = db.execute('''WITH current AS (
        SELECT source_id,MAX(id) AS id FROM source_generation WHERE active=1 GROUP BY source_id
    ), entries AS (
        SELECT c.source_id,e.endpoint_id FROM current c
        JOIN source_generation_entry e ON e.generation_id=c.id
    ), counts AS (
        SELECT endpoint_id,COUNT(DISTINCT source_id) AS suppliers FROM entries GROUP BY endpoint_id
    ) SELECT e.source_id,COUNT(*),SUM(c.suppliers=1)
      FROM entries e JOIN counts c ON c.endpoint_id=e.endpoint_id
      GROUP BY e.source_id''')
    for source_id, count, exclusive in rows:
        if source_id in result:
            result[source_id].update(accepted=count, exclusive=exclusive, shared=count-exclusive)
    return result


def _without_key(db, source_id, url):
    """The address as the database keeps it. With a key or a token in it only the host stays, also in earlier rows.

    A database with a key in plain sight is never backed up, and the person could not take it out himself.
    """
    from proxy_workbench.base.storage.backup_guard import contains_credential
    from ..checks.engine import public_url

    if not url or not contains_credential(url):
        return url
    kept = public_url(url)
    db.execute('UPDATE source_observation SET endpoint_id=? WHERE source_id=? AND endpoint_id=?', (kept, source_id, url))
    db.execute('UPDATE source_generation SET endpoint_url=? WHERE source_id=? AND endpoint_url=?', (kept, source_id, url))
    return kept


def _write_source_provenance(db, run_id, plan, url, *, started_at, clock, http_state, parse_state,
                             outcome, status, attempts, pages, nbytes, received, recognized,
                             accepted, rejected, duplicate, blocked, new_endpoints, partial,
                             error, body_sha256, delivered, values, previous, final_url, not_modified,
                             etag=None, last_modified=None, stale=False, metadata=None, retry_after=None,
                             feed_digest=None):
    """Observation, generation and cache state of one fetch, in that order.

    The order matters and is the whole of "last good": the observation is
    written first because the generation points at it, and the state is written
    last because a generation id is what it has to store.  A failed or empty
    fetch writes an observation and touches no generation, so the previous
    answer survives a provider outage -- and reports itself as
    ``stale_last_good`` rather than as a source that delivered nothing.
    """
    from ..checks.engine import (
        COLLECT_BUDGET_ERRORS,
        SOURCE_LIMIT_ERRORS,
        record_source_generation,
        record_source_observation,
        record_source_state,
    )

    url, final_url = (_without_key(db, plan.source_id, value) for value in (url, final_url))
    ended = clock()
    cache_state = 'not_modified' if not_modified else (
        'last_good' if delivered else ('stale_last_good' if stale else 'none'))
    record_source_observation(
        db, run_id, plan, final_url or url, started_at=started_at, ended_at=ended,
        http_state=http_state, parse_state=parse_state, cache_state=cache_state, outcome=outcome,
        status=status, attempts=attempts, pages=pages, nbytes=nbytes, received=received,
        recognized=recognized, accepted=accepted, rejected=rejected, duplicate=duplicate,
        blocked=blocked, new_endpoints=new_endpoints, partial=partial, error=error,
        body_sha256=body_sha256, retry_after=retry_after)
    observation = db.execute('SELECT id FROM source_observation WHERE run_id=? AND source_id=?'
                             ' AND endpoint_id=?', (run_id, plan.source_id, final_url or url)).fetchone()
    observation_id = observation[0] if observation is not None else None
    generation = None
    if delivered:
        generation = record_source_generation(
            db, plan, observation_id, sorted(values), state=outcome, now=ended,
            endpoint_url=final_url or url, estimated_bytes=nbytes, metadata=metadata)
    # A successful refill can stop halfway through a list. Leave both its
    # health history and the validators of its last full answer untouched.
    # Nor can a computer without a network tell anything about the list.
    if (error not in COLLECT_BUDGET_ERRORS and error != 'DEVICE_NETWORK_DOWN'
            and not (partial and error is None)):
        record_source_state(db, plan, url, now=ended, etag=etag, last_modified=last_modified,
                            final_url=final_url, success=delivered, error=error, previous=previous,
                            generation=generation, not_modified=not_modified, retry_after=retry_after,
                            limited=error in SOURCE_LIMIT_ERRORS, feed_digest=feed_digest)
    try:
        for row in db.execute('PRAGMA database_list'):
            name, filename = (row['name'], row['file']) if isinstance(row, dict) else (row[1], row[2])
            if name == 'main' and filename and filename != ':memory:':
                folder = Path(filename).parent
                known = plan.source_id in abandoned.load_local_state(folder)
                before = None if known else abandoned.db_change_fallback(db, [plan.source_id]).get(plan.source_id)
                abandoned.record_change(folder, plan.source_id, values=values if delivered else None,
                                        body_sha256=body_sha256, delivered=delivered, not_modified=not_modified,
                                        before=before, now=ended)
                break
    except Exception:
        # Optional freshness metadata must never prevent collection.
        pass
    return {'observation_id': observation_id, 'generation_id': generation,
            'cache_state': cache_state, 'outcome': outcome}

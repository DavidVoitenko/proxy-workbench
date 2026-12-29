"""Read saved verdicts and persist observations for tracked scans.

Look up shared hooks and limits through proxytool at call time so existing
overrides also apply when a scan resumes or reuses a saved measurement.
"""
from __future__ import annotations

import json
import math
import re
import sqlite3
import sys

from proxy_workbench.base import admission as core
from ..export import formats

MIN_FRESHNESS_SECONDS = 2 * 60 * 60


def next_history(previous, ok, checked_at):
    """Running record of how often a proxy passed across re-checks."""
    previous = previous or {}
    return {
        'checks': previous.get('checks', 0) + 1,
        'passes': previous.get('passes', 0) + int(ok),
        'first_checked': previous.get('first_checked') or checked_at,
        'last_ok': checked_at if ok else previous.get('last_ok'),
    }


def row_history(row, min_success=2/3):
    """History of a stored row; rows from before 1.6 count as one check."""
    from .engine import next_history, result_allowed
    return row.get('history') or next_history(None, result_allowed(row, min_success), row.get('checked_at'))


def freshness_seconds(watch_minutes=0):
    """A result is fresh for two watch intervals, but never less than two hours."""
    from .engine import MIN_FRESHNESS_SECONDS
    try:
        watch = max(0.0, float(watch_minutes))
    except (TypeError, ValueError):
        watch = 0.0
    return max(MIN_FRESHNESS_SECONDS, 2 * watch * 60)


def stamp_freshness(row, watch_minutes=0, fallback_checked_at=None):
    """Add the freshness contract without resurrecting an already expired row."""
    from .engine import freshness_seconds, time
    checked_at = row.get('checked_at')
    if not isinstance(checked_at, (int, float)) or isinstance(checked_at, bool) or not math.isfinite(checked_at) or checked_at <= 0:
        checked_at = fallback_checked_at or time.time()
        row['checked_at'] = checked_at
    existing = row.get('valid_until')
    try:
        valid = float(existing)
        preserve = math.isfinite(valid) and valid > 0
    except (TypeError, ValueError, OverflowError):
        preserve = False
    if preserve:
        row['valid_until'] = valid
    else:
        row['valid_until'] = checked_at + freshness_seconds(watch_minutes)
    return row


def row_fresh(row, now=None):
    """Whether a ranked row is currently usable; legacy rows without TTL stay compatible."""
    from .engine import time
    valid_until = row.get('valid_until')
    if valid_until is None:
        return True
    try:
        return float(valid_until) > (time.time() if now is None else now)
    except (TypeError, ValueError, OverflowError):
        return False


REPUTATION_STATUSES = frozenset({'clean', 'listed', 'unknown', 'local_denied'})


def reputation_status(row):
    """Return a truthful quality label when a legacy/malformed row has no verdict."""
    from .engine import REPUTATION_STATUSES
    verdict = row.get('reputation') if isinstance(row, dict) else None
    status = verdict.get('status') if isinstance(verdict, dict) else None
    return status if status in REPUTATION_STATUSES else 'unknown'


def _number(value):
    """A finite number, or 0.0 for anything else — for ordering, never for math."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    return number if math.isfinite(number) else 0.0


def _recency(row):
    """How recent a stored verdict is: its measurement time, then its lifetime.

    Both are part of the order so that two rows stamped alike still have one
    answer, and a row without a time is the oldest rather than a random one.
    """
    from .engine import _number
    return (_number(row.get('checked_at')), _number(row.get('valid_until')))


# Both continuation and bounded exports decide on measurement-level fields.
# Keep the original payload available: SQLite JSON and Python JSON differ
# on embedded NUL suffixes and the maximum length of integer literals.
_MEASUREMENT_SUMMARY = """CASE WHEN length(CAST(r.payload AS BLOB)) >= 1024 AND json_valid(r.payload)
                               THEN CAST(json_remove(r.payload, '$.samples') AS BLOB) END"""


def _long_integer_pattern():
    limit = sys.get_int_max_str_digits()
    return re.compile(r'[0-9]{%d}' % (limit + 1)) if limit else None


def _decode_measurement(raw, short, long_digits):
    payload = raw.decode('utf-8')
    if short is not None and '\0' not in payload and not (long_digits and long_digits.search(payload)):
        return json.loads(short.decode('utf-8')), payload
    row = json.loads(payload)
    return row, row


def _collection_window(conn, collection_id):
    """Use a bounded list of endpoint IDs for sparse profile reads."""
    from .engine import CANDIDATE_PAGE
    more = conn.execute('SELECT 1 FROM membership WHERE collection_id=? LIMIT 1 OFFSET ?',
                        (collection_id, CANDIDATE_PAGE)).fetchone()
    if not more:
        return 'SELECT endpoint_id FROM membership WHERE collection_id=?', (collection_id,)
    return '', ()


def _job_window(conn, collection_id, job_id, frozen, finished, *, recheck):
    """A short queue or the unfinished tail of a resumed recheck.

    Only explicit rechecks can ignore prior rows of terminal items. A normal
    continuation still needs them to seed the success and uniqueness counts.
    """
    from .engine import CANDIDATE_PAGE
    if frozen is None:
        return None
    pending_only = recheck and bool(finished)
    size = len(frozen) - (len(finished) if pending_only else 0)
    if size > CANDIDATE_PAGE:
        # A second sort only pays off when most collection members are
        # outside this job. Probe a bounded range of the membership index.
        if size > 2 * CANDIDATE_PAGE or not conn.execute(
                'SELECT 1 FROM membership WHERE collection_id=? LIMIT 1 OFFSET ?',
                (collection_id, 2 * size)).fetchone():
            return None
    if pending_only:
        from ..jobs.store import UNFINISHED_ITEM_STATES
        states = ','.join('?' * len(UNFINISHED_ITEM_STATES))
        return (f'SELECT endpoint_id FROM job_item WHERE job_id=? AND state IN ({states})',
                (job_id, *UNFINISHED_ITEM_STATES))
    return 'SELECT endpoint_id FROM job_item WHERE job_id=?', (job_id,)


def _result_restriction(window):
    # The last column of the result key is endpoint_id. A subquery avoids
    # binding a variable per item and keeps the original result ordering.
    sql, params = window
    return (f'AND r.endpoint_id IN ({sql})' if sql else ''), params


def _prior_successes(conn, profile, window, *, first_only=False):
    """Other profiles are a ranking hint, never a current measurement."""
    from .engine import _result_restriction
    clause, bindings = _result_restriction(window)
    limit = 'LIMIT 1' if first_only else ''
    # On a single-profile catalogue two index ranges can establish
    # that there are no other profiles without scanning result bodies.
    # A small window already has an index lookup on endpoint_id.
    other = 'r.profile_id<>?1' if clause else '(r.profile_id<?1 OR r.profile_id>?1)'
    return {proxy for (proxy,) in conn.execute(
        f"SELECT DISTINCT r.proxy FROM results r WHERE r.profile<>?1 AND {other} {clause} "
        "AND CASE WHEN json_valid(r.payload) THEN json_extract(r.payload,'$.min_target_reliability')>0 END "
        f"{limit}", (profile, *bindings))}


#: In how many lists an address is found says most about it. Of 20,100 addresses tried on 2026-12-22 one in 1,000
#: worked when a single list had it, one in 140 with four to nine lists and one in 50 with ten or more.
LISTED = (10, 4)
FRESH_LIST = 86400


def _late_lists():
    from ..sources.catalog import DEFAULT_LAST, DEFAULT_STOPPED
    return json.dumps((*DEFAULT_LAST, *DEFAULT_STOPPED))


def _has_late_lists(conn, collection_id):
    """Whether the collection holds addresses from the lists that are read last."""
    return conn.execute('SELECT 1 FROM membership_source WHERE collection_id=? AND source_id IN '
                        '(SELECT value FROM json_each(?)) LIMIT 1', (collection_id, _late_lists())).fetchone() is not None


def _only_late(conn, collection_id, page):
    """Those of these addresses that no other list names."""
    return {proxy for proxy, in conn.execute(
        'SELECT e.canonical FROM json_each(?1) j CROSS JOIN endpoints e ON e.canonical=j.value '
        'WHERE EXISTS (SELECT 1 FROM membership_source s WHERE s.collection_id=?2 AND s.endpoint_id=e.id) '
        'AND NOT EXISTS (SELECT 1 FROM membership_source s WHERE s.collection_id=?2 AND s.endpoint_id=e.id '
        'AND s.source_id NOT IN (SELECT value FROM json_each(?3)))',
        (json.dumps(page), collection_id, _late_lists()))}


def _often_listed(conn, collection_id, window, now):
    """The rank of the addresses that several lists named within a day: 0 for the most lists."""
    sql, params = window
    clause = f'AND endpoint_id IN ({sql})' if sql else ''
    return {proxy: 0 if count >= LISTED[0] else 1 for proxy, count in conn.execute(
        'SELECT e.canonical,s.lists FROM (SELECT endpoint_id,COUNT(*) AS lists FROM membership_source '
        f'WHERE collection_id=? AND last_seen_at>=? {clause} AND source_id NOT IN (SELECT value FROM json_each(?)) '
        'GROUP BY endpoint_id HAVING COUNT(*)>=?) s CROSS JOIN endpoints e ON e.id=s.endpoint_id',
        (collection_id, now - FRESH_LIST, *params, _late_lists(), LISTED[-1]))}


def _finished_job_measurements(conn, job_id, scope, access, policy):
    """Recover search progress from this job's observations, even if a later
    job has since replaced the current result for the same endpoint.
    """
    from . import engine as proxytool
    sql = f"""SELECT e.canonical, CAST(r.payload AS BLOB), {proxytool._MEASUREMENT_SUMMARY}
              FROM job_item j JOIN endpoints e ON e.id=j.endpoint_id
              JOIN (SELECT id, job_id, endpoint_id, profile_id, profile_revision, verdict AS payload
                    FROM observations) r ON r.id=j.observation_id
              WHERE j.job_id=? AND j.state='done' AND r.job_id=j.job_id AND r.endpoint_id=j.endpoint_id
                AND r.profile_id=? AND r.profile_revision=?"""
    long_digits = proxytool._long_integer_pattern()
    now = proxytool.time.time()
    for proxy, raw, short in conn.execute(sql, (job_id, scope.profile_id, scope.profile_revision)):
        try:
            row, _ = proxytool._decode_measurement(raw, short, long_digits)
        except (TypeError, ValueError, RecursionError):
            continue
        if (isinstance(row, dict) and row.get('proxy') == proxy and row.get('job_id') == job_id
                and core._identity_reason(row, scope, access, policy) is None
                and core.observation_state(row) != core.OBSERVATION_MISSING
                and core.time_state_of(row, now, policy)['state'] == core.TIME_OK):
            yield proxy, row


# Only a unique, ordinary numeric deadline can rule out a fresh verdict
# before decoding. A stale column alone proves nothing. Escaped or duplicate
# keys can differ between SQLite's first match and Python's last match.
# The one-second margin leaves boundary decisions to core.time_state_of.
# GLOB checks the original text without copying its tail for each key.
# Treat non-text representations as ambiguous, including SQLite JSONB.
_KEEP_POSSIBLY_FRESH = r"""
    AND CASE WHEN r.valid_until > 0 AND r.valid_until < ? AND typeof(r.payload)='text'
                  AND r.payload NOT GLOB '*\*' AND r.payload NOT GLOB '*"valid_until"*"valid_until"*'
                  AND json_valid(r.payload)
             THEN NOT (json_type(r.payload, '$.valid_until') IN ('integer', 'real')
                       AND json_extract(r.payload, '$.valid_until') IS r.valid_until)
             ELSE 1 END"""


def _scoped_measurements(conn, profile, scope, access, policy, *, frozen=None, compact=False, window=None,
                         fresh_at=None):
    """Stream one matching result per endpoint, including its job references.

    With the first four fields fixed, the results primary key orders records
    by endpoint. Older keys can have several jobs for the same endpoint, so
    keep the newest eligible record in each group before seeding counters.
    """
    from . import engine as proxytool
    # Continuation uses row-level verdicts. Unfinished work never replaces
    # the stored row, so a recheck need not decode the old attempts.
    summary = proxytool._MEASUREMENT_SUMMARY if compact else 'NULL'
    clause, bindings = proxytool._result_restriction(window or proxytool._collection_window(conn, scope.collection_id))
    if fresh_at is not None:
        clause += proxytool._KEEP_POSSIBLY_FRESH
        bindings = (*bindings, fresh_at - 1)
    sql = f"""SELECT r.proxy, CAST(r.payload AS BLOB), r.endpoint_id, r.observation_id, {summary}
             FROM results r JOIN endpoints e ON e.id=r.endpoint_id AND e.canonical=r.proxy
             WHERE r.profile=? AND r.profile_id=? AND r.profile_revision=?
               AND r.access_id=? AND r.access_revision=?
               AND EXISTS (SELECT 1 FROM membership m
                           WHERE m.endpoint_id=r.endpoint_id AND m.collection_id=?)
               {clause}
             ORDER BY r.endpoint_id"""
    params = (profile, scope.profile_id, scope.profile_revision, access.access_id,
              access.access_revision, scope.collection_id, *bindings)
    long_digits = proxytool._long_integer_pattern()
    latest = None
    for proxy, raw, endpoint, observation, short in conn.execute(sql, params):
        if raw is None or (frozen is not None and proxy not in frozen):
            continue
        try:
            row, _ = proxytool._decode_measurement(raw, short, long_digits)
        except (TypeError, ValueError, RecursionError):
            continue
        if (not isinstance(row, dict) or row.get('proxy') != proxy
                or core._identity_reason(row, scope, access, policy) is not None):
            continue
        if latest is not None:
            if latest[0] != proxy:
                yield latest
            elif proxytool._recency(latest[1]) >= proxytool._recency(row):
                continue
        latest = proxy, row, endpoint, observation
    if latest is not None:
        yield latest


def newest_measurements(conn, profile, *, scope=None, access=None, policy=None):
    """The most recent verdict of every address of one profile.

    ``results`` is keyed by ``(profile_id, profile_revision, access_id,
    access_revision, endpoint_id)``, so one address owns several rows of the same
    profile as soon as the profile revision or the access revision moved.
    Reading them in table order and letting the last row win made the base of the
    next measurement an arbitrary one: the history counters were accumulated on
    top of a verdict that was not the newest, and every field the new verdict did
    not carry was inherited from it.  The newest measurement wins here, so
    ``--recheck`` builds on the verdict the user would see in the list.
    """
    from . import engine as proxytool
    if scope is not None:
        return {proxy: row for proxy, row, _, _ in proxytool._scoped_measurements(
            conn, profile, scope, access, policy)}
    newest = {}
    for proxy, payload in conn.execute('SELECT proxy, payload FROM results WHERE profile=?', (profile,)):
        try:
            row = json.loads(payload)
        except (TypeError, ValueError):
            continue
        if not isinstance(row, dict):
            continue
        known = newest.get(proxy)
        if known is not None and proxytool._recency(known) >= proxytool._recency(row):
            continue
        newest[proxy] = row
    return newest


def _observation_access_store(db):
    from proxy_workbench.base import secrets as secretstore
    return secretstore.AccessStore(db, secretstore.vault_for_database(db), commit=False)


def anonymous_access(db, endpoint_id, scheme, *, store=None):
    """The credential-free access identity of one endpoint (``secrets``).

    An address without a login is still measured *as somebody*, and the schema
    says so: ``observations.access_id`` points at a real ``accesses`` row.  The
    identity is created through the secret store, so a credentialed endpoint and
    a public one differ only by the mode recorded there -- not by two parallel
    notions of "who measured this".
    """
    from proxy_workbench.base import secrets as secretstore
    if store is None:
        from .engine import _observation_access_store
        store = _observation_access_store(db)
    for access in store.list_for_endpoint(endpoint_id):
        if access.mode == secretstore.MODE_NONE:
            return access
    return store.create(endpoint_id, scheme, mode=secretstore.MODE_NONE)


def record_observation(db, row, *, job_id, endpoint_id, access, profile, profile_revision,
                       provider_of=None, access_store=None, _result_json=None, _location=None):
    """Write one finished measurement as an ``observations`` row and return its id.

    The observation is the measurement of record: the row the item refers to and
    the payload the result keeps are the same instant.  It is
    written before the job item is finished so a stop between "measured" and
    "judged" still leaves the measurement recoverable.

    ``access`` is the *consumer* identity the result row carries (the shared
    public one for the built-in scan).  The observation stores the *credential*
    identity, because that is what the foreign key names; for an address
    without a login the two are the same revision, and a rotation changes only
    the credential identity.
    """
    import uuid
    from . import engine as proxytool
    # Keep historical ASN attribution confined to the observation. Never
    # inherit it from an earlier result or a third-party source record.
    provider = provider_of(row['proxy']) if provider_of is not None else None
    asn = provider.get('asn') if isinstance(provider, dict) else None
    has_asn = type(asn) is int and 0 < asn < 2**32
    if has_asn or 'observed_asn' in row:
        row = dict(row)
        row.pop('observed_asn', None)
        if has_asn:
            row['observed_asn'] = asn
        _result_json = None
    # The tracked writer just encoded this same measurement for results.
    # Only a different observation payload needs a second serialization.
    verdict = _result_json if _result_json is not None else json.dumps(row, ensure_ascii=False)
    scheme = (formats.split(row.get('proxy', ''))[0] if row.get('proxy') else 'http')
    stored = proxytool.anonymous_access(db, endpoint_id, scheme, store=access_store)
    access = core.Access(stored.id, stored.access_revision)
    observation_id = uuid.uuid4().hex
    if _location is None:
        from .geography.observations import Snapshot
        _location = Snapshot(db)
    values = (observation_id, job_id or None, endpoint_id, access.access_id or '',
              int(access.access_revision or 0), profile, int(profile_revision or 1),
              row.get('checked_at'), proxytool.time.time(), verdict, row.get('error_code'), row.get('error_stage'))
    sql = ('INSERT OR REPLACE INTO observations(id, job_id, endpoint_id, access_id, access_revision, '
           'profile_id, profile_revision, started_at, finished_at, verdict, error_code, error_stage')
    if _location.supported:
        if has_asn:
            _location.record_basis(endpoint_id, provider)
        db.execute(sql + ', exit_ip, exit_country, exit_country_source, exit_country_at) '
                   'VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)', values + _location.exit_fields(row))
    else:
        db.execute(sql + ') VALUES (?,?,?,?,?,?,?,?,?,?,?,?)', values)
    return observation_id


def finish_job_item(store, job_id, endpoint_id, row, observation_id):
    """Claim the item, attach its observation and finish it.

    The order is the contract: the item leaves the queue only when a measurement
    with an explicit time exists, so a cancelled re-check keeps the previous
    payload and the queue of unfinished items survives a crash (defect 6,
    the shared contract).  A lifecycle that refuses the transition must never cost
    the measurement itself -- it is already written -- so the refusal is
    contained here and the job state stays the honest record of what happened.
    """
    from ..jobs import store as jobs
    try:
        item = store.claim(job_id, item_id=endpoint_id)
    except (jobs.JobError, sqlite3.Error):
        return False
    if item is None:
        return False
    try:
        store.record_observation(job_id, item.item_id, observation_id)
        state = 'unreachable' if row.get('error') == 'UNREACHABLE' else 'done'
        store.finish_item(job_id, item.item_id, state, observation_id=observation_id,
                          error_code=row.get('error_code'))
    except (jobs.JobError, sqlite3.Error, KeyError, AttributeError, TypeError):
        return False
    return True

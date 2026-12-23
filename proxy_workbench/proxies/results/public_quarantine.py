"""Read-only pause deadlines for comparable, anonymous proxy observations."""
from itertools import groupby
import logging
import sqlite3

from proxy_workbench.base.storage import db
from . import quality, result_stability


INITIAL_DELAY = 15 * 60
MAX_DELAY = 6 * 60 * 60
WINDOW = 7 * quality.DAY
log = logging.getLogger(__name__)


# The credential identity on the observation and the public consumer identity
# inside the verdict are different. Check both without resolving a credential.
_QUERY = """
    SELECT o.endpoint_id, o.started_at, e.canonical,
           CASE WHEN length(CAST(o.verdict AS BLOB)) <= :cap THEN CAST(o.verdict AS BLOB) END
    FROM observations o
    JOIN endpoints e ON e.id=o.endpoint_id
    JOIN accesses a ON a.id=o.access_id AND a.endpoint_id=o.endpoint_id
                   AND a.access_revision=o.access_revision
    WHERE o.profile_id=:profile_id AND o.profile_revision=:profile_revision
      AND o.started_at>0 AND o.started_at BETWEEN :since AND :now
      AND a.mode='none' AND a.secret_ref IS NULL
    ORDER BY o.endpoint_id, o.started_at DESC
"""


def _pause(records, identity, config, now):
    from ..checks.engine import normalize_custom

    latest = proxy = None
    failures = count = consumed = 0
    for at, simultaneous in groupby(records, key=lambda record: record[1]):
        if latest is None and at + MAX_DELAY <= now:
            return None, False
        verdict = None
        for endpoint, _, canonical, raw in simultaneous:
            count += 1
            if (count > quality.HISTORY_CANDIDATES or raw is None
                    or consumed + len(raw) > quality.BYTE_LIMIT):
                return None, True
            consumed += len(raw)
            if proxy is None:
                if not isinstance(canonical, str) or len(canonical) > 512 or normalize_custom(canonical) != canonical:
                    return None, False
                proxy = canonical
                scope = dict(identity, proxy=proxy)
            observed = quality._observation(raw, scope, endpoint, at)
            if observed is None:
                continue
            row, passed = observed
            if not result_stability._confirmed(row, passed, config):
                continue
            if verdict is not None and verdict != passed:
                # A tied pass and failure have no defensible ordering.
                return None, False
            verdict = passed
        if verdict is True:
            break
        if verdict is False:
            if latest is None:
                latest = at
            failures += 1
            if failures == 8:  # the cap is already reached
                break
    if failures >= 3:
        until = latest + min(MAX_DELAY, INITIAL_DELAY * 2 ** (failures - 3))
        if until > now:
            return (proxy, until), False
    return None, False


def deferred_until(conn, *, collection_id, profile_id, profile_revision, network_id, config, now):
    """Return canonical public endpoint -> exclusive Unix deadline, with one streaming read."""
    if (conn is None or not result_stability._transfer(config)
            or any(not isinstance(value, str) or not value.strip() for value in (collection_id, profile_id, network_id))
            or type(profile_revision) is not int or not 1 <= profile_revision < 2**63
            or type(now) not in (int, float) or not 0 < now < 8640000000000):
        return {}
    identity = dict(collection_id=collection_id, profile_id=profile_id, profile_revision=profile_revision,
                    network_id=network_id, access_id=db.PUBLIC_ACCESS_ID, access_revision=1)
    params = dict(profile_id=profile_id, profile_revision=profile_revision, now=now,
                  since=now - WINDOW, cap=quality.VERDICT_LIMIT)
    result = {}
    incomplete = 0
    try:
        rows = conn.execute(_QUERY, params)
        for _, records in groupby(rows, key=lambda record: record[0]):
            pause, limited = _pause(records, identity, config, now)
            if pause is not None:
                proxy, until = pause
                result[proxy] = float(until)
            incomplete += int(limited)
    except sqlite3.OperationalError as exc:
        if str(exc).startswith(('no such table:', 'no such column:')):
            log.warning('Public quarantine history is unavailable in this database')
            return {}
        raise
    if incomplete:
        log.warning('Public quarantine history exceeded the per-address limit for %d addresses', incomplete)
    return result

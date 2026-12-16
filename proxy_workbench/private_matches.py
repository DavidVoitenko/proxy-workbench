"""Read the completed part of a private search in a Desktop or API job snapshot."""
from __future__ import annotations

from itertools import islice

from . import core, proxytool as engine, quick_find


def _members(conn, job, geo):
    # Drive the query from the job even when it covers a tiny fraction of
    # the collection. Sort only identities and country codes, never payloads.
    sql = f"""
        SELECT j.endpoint_id,e.canonical,c.country
        FROM job_item j
        CROSS JOIN membership m ON m.endpoint_id=j.endpoint_id
        CROSS JOIN endpoints e ON e.id=j.endpoint_id
        LEFT JOIN candidate_meta c ON c.proxy=e.canonical
        WHERE j.job_id=? AND j.state IN ('done','partial')
          AND m.collection_id=? AND {quick_find._owned_member_sql(conn)}
          AND EXISTS (
              SELECT 1 FROM results r WHERE r.endpoint_id=j.endpoint_id
              AND r.profile_id=? AND r.profile_revision=? AND r.access_id=? AND r.access_revision=1
              AND r.observation_id IS j.observation_id)
        ORDER BY e.canonical"""
    flags = job.scope.filters
    previous = None
    for endpoint, address, declared in conn.execute(sql, (
            job.id, job.collection_id, job.profile_id, job.profile_revision, engine.PUBLIC_ACCESS_ID)):
        # Several legacy job items can refer to the same endpoint.
        if endpoint == previous:
            continue
        previous = endpoint
        eligible, country = quick_find._eligible_member(
            endpoint, address, declared, flags['protocol'], flags['countries'], geo)
        if eligible:
            yield endpoint, address, country


def accepted(wb, job, config, minimum, now, geo):
    """Keep the caller's read transaction open across all measurement windows."""
    identity = core.Scope(job.collection_id, job.profile_id, job.profile_revision, engine.snapshot_network(config))
    policy, denylist = quick_find._policy(wb, config, minimum)
    members = _members(wb.conn, job, geo)
    reused = 0
    while batch := list(islice(members, 64)):
        selected = {address: country for _, address, country in batch}
        ids = [endpoint for endpoint, _, _ in batch]
        window = (','.join('?' * len(ids)), ids)
        for row in quick_find._matches(wb, identity, selected, policy, denylist, minimum, now, window, job.id):
            reused += row['reused']
            yield row
        # The final order is reused first, then address. Within a batch
        # measurements arrive by endpoint ID, so always finish that batch.
        if reused >= job.scope.filters['want']:
            break

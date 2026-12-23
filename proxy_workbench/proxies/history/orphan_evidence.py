"""Conservative eligibility from the retained public source and measurement records."""

import json
from collections import Counter
from itertools import groupby

from proxy_workbench.base.storage import db
from ..checks import engine as proxytool
from ..results import quality, result_stability
from ..sources import catalog as source_catalog

DAY = quality.DAY
ARCHIVE = 'orphan-archive-v1'
NAME = 'Archived public endpoints (Workbench v1)'
MAX_MOVES = 10000


def unique_fields(pairs):
    """Duplicate JSON fields could hide a saved mark or a paused feed."""
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError('duplicate field')
    return data


def _sources(data, conn, now):
    """Require a complete pre-cutoff baseline and a recent current answer for every selected feed."""
    settings = data / 'gui-settings.json'
    if (
        not settings.is_file()
        or settings.stat().st_size > 8 * 1024**2
        or (data / 'sources.json').exists()
        or conn.execute('SELECT 1 FROM source_feed LIMIT 1').fetchone()
    ):
        return {}, 'source_selection_unverified'
    try:
        document = json.loads(settings.read_text(encoding='utf-8'), object_pairs_hook=unique_fields)
        selection = document.get('source_selection')
        if (
            document.get('use_sources') is not True
            or not isinstance(selection, dict)
            or selection.get('download_disabled_ids')
            or document.get('download_disabled_ids')
        ):
            return {}, 'sources_disabled_or_paused'
        if document.get('proxies') or selection.get('custom_sources'):
            return {}, 'manual_sources_present'
        if not isinstance(selection.get('selected_ids'), list) or not isinstance(
            selection.get('download_disabled_ids'), list
        ):
            return {}, 'source_selection_unverified'
        selected = source_catalog.selection_ids(document)
        if not selected or len(selected) != len(set(selected)):
            return {}, 'source_selection_unverified'
        catalog = source_catalog.load_bundled()
        if (data / 'source-catalog.json').exists():
            catalog = source_catalog.load_catalog(data / 'source-catalog.json', allow_research=False)
        sources = source_catalog.materialize_selection(document, catalog)
        if {s['id'] for s in sources} != set(selected) or source_catalog.migrate_settings(document, catalog)[
            'sources'
        ] != document.get('sources'):
            return {}, 'source_selection_unverified'
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return {}, 'source_selection_unverified'

    cutoff = now - 30 * DAY
    baselines = {}
    for source in sources:
        name = source['id']
        record = conn.execute(
            """SELECT current_generation,last_body_at,last_success_at
            FROM source_state WHERE source_id=? AND endpoint_id='' AND current_generation=last_good_generation
            AND consecutive_failures=0 AND last_error IS NULL AND last_attempt_at=last_success_at
            AND last_success_at BETWEEN ? AND ? AND coalesce(backoff_until,0)<=?
            AND coalesce(quarantine_until,0)<=? AND coalesce(retry_after,0)<=?""",
            (name, cutoff, now, now, now, now),
        ).fetchone()
        if not record:
            return {}, 'source_paused_or_stale'
        current, body_at, last = record
        urls = {e['url'] for e in source['endpoints']}
        generations = conn.execute(
            """SELECT g.id,g.created_at,g.active,g.endpoint_url FROM source_generation g
            JOIN source_observation o ON o.id=g.observation_id AND o.source_id=g.source_id
            WHERE g.source_id=? AND g.state='delivered' AND o.outcome='delivered' AND o.parse_state='complete'
            AND o.status BETWEEN 200 AND 299 AND o.partial=0 AND o.error IS NULL AND o.blocked=0
            AND o.http_state='http_2xx_nonempty' AND o.endpoint_id=g.endpoint_url AND o.attempts>0
            AND o.rejected=0 AND o.accepted=g.record_count AND g.record_count>0
            AND o.ended_at=g.created_at AND g.created_at BETWEEN 1 AND ?
            AND g.record_count=(SELECT count(*) FROM source_generation_entry WHERE generation_id=g.id)
            ORDER BY g.id DESC""",
            (name, now),
        )
        verified = False
        for identifier, at, active, url in generations:
            if url not in urls:
                continue
            if identifier == current and active == 1 and at == body_at and at <= last:
                verified = True
            if at < cutoff and verified:
                baselines[name] = at
                break
        if name not in baselines:
            return {}, 'source_history_incomplete'
        latest = conn.execute(
            """SELECT outcome,ended_at,partial,error FROM source_observation
                                 WHERE source_id=? ORDER BY id DESC LIMIT 1""",
            (name,),
        ).fetchone()
        if (
            not latest
            or latest[0] not in ('delivered', 'not_modified')
            or latest[1] != last
            or latest[2]
            or latest[3]
        ):
            return {}, 'source_history_incomplete'
    return baselines, None


def _failures(conn, now):
    """Use only completed tracked observations, in one comparable scope per endpoint."""
    rows = conn.execute(
        """SELECT o.endpoint_id,o.started_at,o.profile_id,o.profile_revision,
            CASE WHEN length(CAST(o.verdict AS BLOB))<=? THEN CAST(o.verdict AS BLOB) END,
            j.kind,j.state,j.collection_id,i.state,i.access_id,i.access_revision,a.mode,a.secret_ref IS NULL,
            j.id,o.finished_at,j.started_at,j.finished_at
        FROM observations o
        LEFT JOIN accesses a ON a.id=o.access_id AND a.endpoint_id=o.endpoint_id AND a.access_revision=o.access_revision
        LEFT JOIN job j ON j.id=o.job_id AND j.profile_id=o.profile_id AND j.profile_revision=o.profile_revision
        LEFT JOIN job_item i ON i.job_id=j.id AND i.item_id=o.endpoint_id AND i.endpoint_id=o.endpoint_id
                            AND i.observation_id=o.id
        ORDER BY o.endpoint_id,o.started_at DESC""",
        (quality.VERDICT_LIMIT,),
    )
    configs = {}
    confirmed = set()
    latest_scan = None
    endpoint = scope = last = oldest = last_ok = None
    rejected = False
    for (
        key,
        at,
        profile,
        revision,
        raw,
        kind,
        state,
        collection,
        done,
        access,
        version,
        mode,
        anonymous,
        job_id,
        finished,
        start,
        end,
    ) in rows:
        if key != endpoint:
            endpoint, scope, last, oldest, last_ok, rejected = key, None, None, None, None, False
        if rejected:
            continue
        if at is not None and oldest is not None and at == oldest:
            confirmed.discard(key)
            rejected = True
            continue
        if key in confirmed:
            continue
        if (
            not raw
            or type(at) not in (int, float)
            or not 0 < at <= now
            # Observations are newest first. Only the chain after the last
            # long pause counts, even if an earlier chain was long enough.
            or (oldest is not None and oldest - at > 30 * DAY)
            or mode != 'none'
            or not anonymous
            or any(type(t) not in (int, float) for t in (finished, start, end))
            or not 0 < start <= at <= finished <= end <= now
            or kind not in ('check', 'recheck', 'scan', 'quick_test', 'run', 'pool_recheck')
            or state != 'succeeded'
            or collection != db.PUBLIC_COLLECTION_ID
            or done != 'done'
            or access != db.PUBLIC_ACCESS_ID
            or version != 1
        ):
            rejected = True
            continue
        oldest = at
        if (profile, revision) not in configs:
            record = conn.execute(
                """SELECT config FROM profiles WHERE id=? AND revision=?
                                   AND length(CAST(config AS BLOB))<=?""",
                (profile, revision, quality.VERDICT_LIMIT),
            ).fetchone()
            try:
                cfg = json.loads(record[0], object_pairs_hook=unique_fields) if record else None
            except (ValueError, RecursionError):
                cfg = None
            configs[profile, revision] = cfg if result_stability._transfer(cfg) else None
        config = configs[profile, revision]
        if not config:
            rejected = True
            continue
        identity = {
            'collection_id': collection,
            'access_id': access,
            'access_revision': version,
            'profile_id': profile,
            'profile_revision': revision,
            'network_id': proxytool.snapshot_network(config),
        }
        observed = quality._observation(raw, identity, key, at, object_pairs_hook=unique_fields)
        if observed is None or (scope and identity != scope):
            rejected = True
            continue
        row, passed = observed
        if (
            row.get('job_id') != job_id
            or row.get('check_passed') is not passed
            or not row.get('samples')
            or not result_stability._confirmed(row, passed, config)
        ):
            rejected = True
            continue
        latest_scan = max(latest_scan or 0, at)
        if passed or (last is None and at < now - 30 * DAY):
            rejected = True
            continue
        if last is None:
            scope, last, last_ok = identity, at, row['history']['last_ok']
        if row['history']['last_ok'] != last_ok:
            rejected = True
            continue
        if last - at > 14 * DAY:
            confirmed.add(key)
    return confirmed, latest_scan


# A JSON path selects just the first matching field. Check the report keys
# once per batch in SQLite, outside the per-endpoint candidate query. An
# escaped key which the JSON path cannot resolve is also unsafe.
_AMBIGUOUS_IMPORT = """
SELECT 1 FROM import_batch b
WHERE json_type(b.report_json) IS NOT 'object' OR EXISTS (
    SELECT 1 FROM json_each(b.report_json) field
    GROUP BY field.key
    HAVING count(*) > 1
       OR (field.key='added' AND json_type(b.report_json,'$.added') IS NOT 'array')
       OR (field.key='removed' AND json_type(b.report_json,'$.removed') IS NOT 'array')
) LIMIT 1
"""


# Only the public base can be a source of candidates. Ordinary completed
# observations and credential-free accesses are expected on eligible rows.
_CANDIDATES = """
WITH protected(ref) AS (
    SELECT endpoint_id FROM membership WHERE collection_id<>:public
    UNION ALL SELECT endpoint_id FROM membership_source WHERE collection_id<>:public OR origin<>'public'
    UNION ALL SELECT endpoint_id FROM accesses WHERE mode<>'none' OR secret_ref IS NOT NULL
    UNION ALL SELECT endpoint_id FROM pool_member
    UNION ALL SELECT endpoint_id FROM source_generation_entry e JOIN source_generation g ON g.id=e.generation_id
        WHERE g.active=1 OR g.created_at>=:baseline
    UNION ALL SELECT cs.endpoint_id FROM candidate_seen cs WHERE NOT EXISTS (
        SELECT 1 FROM membership_source s WHERE s.collection_id=:public AND s.endpoint_id=cs.endpoint_id
        AND s.source_id=cs.source AND s.origin='public')
    UNION ALL SELECT r.endpoint_id FROM results r WHERE r.access_id<>'default' OR r.access_revision<>1
        OR NOT EXISTS (SELECT 1 FROM observations o WHERE o.id=r.observation_id AND o.endpoint_id=r.endpoint_id
            AND o.job_id=r.job_id AND o.started_at=r.checked_at AND o.verdict=r.payload)
    UNION ALL SELECT proxy FROM candidate_scope_exclusion
    UNION ALL SELECT item.value FROM import_batch b, json_each(b.report_json,'$.added') item
    UNION ALL SELECT item.value FROM import_batch b, json_each(b.report_json,'$.removed') item
)
SELECT m.endpoint_id,e.canonical,m.origin,m.added_at,
       CASE WHEN m.origin<>'public' OR marked(e.canonical) OR m.endpoint_id IN (SELECT ref FROM protected)
            OR e.canonical IN (SELECT ref FROM protected) THEN 'protected'
            WHEN typeof(m.added_at) NOT IN ('real','integer') OR NOT (m.added_at>0 AND m.added_at<:cutoff)
              OR (e.last_seen_at IS NOT NULL AND NOT (e.last_seen_at>0 AND e.last_seen_at<:cutoff))
              THEN 'recent_or_unknown'
            ELSE '' END AS guard,
       s.source_id,s.last_seen_at,s.added_at
FROM membership m JOIN endpoints e ON e.id=m.endpoint_id
LEFT JOIN membership_source s ON s.collection_id=m.collection_id AND s.endpoint_id=m.endpoint_id
WHERE m.collection_id=:public ORDER BY m.endpoint_id
"""


def evaluate(data, conn, now):
    """Return counts and the exact, bounded sets for the matching preview."""
    blockers = []
    if any((data / name).exists() for name in ('personal.sqlite3', 'personal.pwv', 'gui-scope-exclusions.json')):
        blockers.append('private_or_unverified_sidecar')
    if conn.execute(
        'SELECT 1 FROM job WHERE state IS NULL OR state NOT IN '
        "('succeeded','partial','failed','cancelled','timed_out') LIMIT 1"
    ).fetchone():
        blockers.append('unfinished_jobs')
    if not conn.execute(
        "SELECT 1 FROM collections WHERE id=? AND kind='public' AND archived_at IS NULL",
        (db.PUBLIC_COLLECTION_ID,),
    ).fetchone():
        blockers.append('public_base_unavailable')
    archive = conn.execute('SELECT name,kind,archived_at FROM collections WHERE id=?', (ARCHIVE,)).fetchone()
    if archive and (
        tuple(archive[:2]) != (NAME, 'private')
        or type(archive[2]) not in (int, float)
        or not 0 < archive[2] <= now
    ):
        blockers.append('archive_identity_unknown')
    archived = list(
        conn.execute(
            """SELECT m.endpoint_id,m.added_at,EXISTS(
        SELECT 1 FROM membership p WHERE p.collection_id=? AND p.endpoint_id=m.endpoint_id)
        FROM membership m WHERE m.collection_id=? ORDER BY m.endpoint_id LIMIT ?""",
            (db.PUBLIC_COLLECTION_ID, ARCHIVE, MAX_MOVES + 1),
        )
    )
    if conn.execute(
        """SELECT 1 FROM membership m LEFT JOIN endpoints e ON m.endpoint_id=e.id
        WHERE m.collection_id=:archive AND (m.origin<>'public' OR e.canonical IS NULL OR marked(e.canonical)
            OR typeof(m.added_at) NOT IN ('real','integer') OR m.added_at<=0 OR m.added_at>:now
            OR NOT EXISTS (SELECT 1 FROM membership_source s WHERE s.collection_id=:public
                           AND s.endpoint_id=m.endpoint_id AND s.origin='public')
            OR EXISTS (SELECT 1 FROM membership x WHERE x.endpoint_id=m.endpoint_id
                       AND x.collection_id NOT IN (:archive,:public))
            OR EXISTS (SELECT 1 FROM accesses a WHERE a.endpoint_id=m.endpoint_id
                       AND (a.mode<>'none' OR a.secret_ref IS NOT NULL))) LIMIT 1""",
        {'archive': ARCHIVE, 'public': db.PUBLIC_COLLECTION_ID, 'now': now},
    ).fetchone():
        blockers.append('archive_membership_changed')
    if len(archived) > MAX_MOVES:
        blockers.append('archive_limit')
    restore = [] if blockers or not archive else [(key, at) for key, at, present in archived if not present]
    # Ambiguous evidence prevents new moves, never undo of an existing archive.
    if conn.execute(_AMBIGUOUS_IMPORT).fetchone():
        blockers.append('import_history_unverified')
    sources, problem = _sources(data, conn, now)
    if problem:
        blockers.append(problem)
    failed, latest = _failures(conn, now)
    if latest is None or latest < now - 30 * DAY:
        blockers.append('no_verified_scan_in_last_30_days')
    counts = Counter()
    eligible = []
    for endpoint, records in groupby(
        conn.execute(
            _CANDIDATES,
            {
                'public': db.PUBLIC_COLLECTION_ID,
                'baseline': min(sources.values(), default=now - 30 * DAY),
                'cutoff': now - 30 * DAY,
            },
        ),
        key=lambda row: row[0],
    ):
        rows = list(records)
        _, canonical, _, at, guard, *_ = rows[0]
        if not guard and (proxytool.normalize(canonical) != canonical or db.endpoint_id(canonical) != endpoint):
            guard = 'unverified_identity'
        if not guard and any(
            source not in sources
            or type(seen) not in (float, int)
            or type(added) not in (float, int)
            or not 0 < added <= seen < sources[source]
            for *_, source, seen, added in rows
        ):
            guard = 'absence_unverified'
        if not guard and endpoint not in failed:
            guard = 'failure_span_unverified'
        if not guard and blockers:
            guard = 'blocked'
        counts[guard or 'eligible'] += 1
        if not guard and len(eligible) <= MAX_MOVES:
            eligible.append((endpoint, at))
    if len(eligible) + len(archived) > MAX_MOVES and 'archive_limit' not in blockers:
        blockers.append('archive_limit')
    if blockers and counts['eligible']:
        counts['blocked'] += counts.pop('eligible')
    return (
        {
            'blockers': blockers,
            'latest_verified_scan_at': latest,
            'public_groups': dict(counts),
            'verified_sources': len(sources),
            'archived': len(archived),
            'already_restored': sum(r[2] for r in archived),
        },
        [] if blockers else eligible,
        restore,
    )

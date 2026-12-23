"""Bind private Broker selections to the history copy of the same measurement."""
import hashlib
import json

from proxy_workbench.base.route_policy import unique_fields


def scan_profile(conn, profile, config, revision=None):
    """Require the active, unambiguous content-addressed profile of the scan."""
    stored = conn.execute('SELECT config,revision FROM profiles WHERE id=? AND digest=? AND archived_at IS NULL',
                          (profile, profile)).fetchone()
    if not stored or revision is not None and stored[1] != revision:
        return False
    try:
        encoded = json.dumps(json.loads(stored[0], object_pairs_hook=unique_fields), sort_keys=True, allow_nan=False)
        return (hashlib.sha256(encoded.encode()).hexdigest()[:20] == profile
                and encoded == json.dumps(config, sort_keys=True, allow_nan=False))
    except (ValueError, TypeError, RecursionError):
        return False


def observation_digest(conn, row, *, measured_at=None, now=None, require_job=False):
    if (type(row.get('job_id')) is not str or not row['job_id'] or not row.get('endpoint_id')
            or type(row.get('valid_until')) not in (int, float)
            or type(row.get('profile_revision')) is not int or type(row.get('access_revision')) is not int):
        return None
    # No lookup by address alone. The full results key plus job also disambiguates
    # older schemas that retained several measurements for one endpoint.
    stored = conn.execute("""
        SELECT o.id, o.verdict, r.payload, o.finished_at, o.access_id, o.access_revision, o.error_code, o.error_stage,
               r.error_code, r.error_stage
        FROM results r JOIN observations o ON o.id=r.observation_id
        WHERE r.profile_id=? AND r.profile_revision=? AND r.access_id=? AND r.access_revision=?
          AND r.endpoint_id=? AND r.job_id=? AND r.profile=r.profile_id
          AND o.job_id=r.job_id AND o.endpoint_id=r.endpoint_id AND o.profile_id=r.profile_id
          AND o.profile_revision=r.profile_revision AND o.started_at=r.checked_at
          AND r.proxy=? AND r.checked_at=? AND r.valid_until=?""", (
            row['profile_id'], row['profile_revision'], row['access_id'], row['access_revision'],
            row['endpoint_id'], row['job_id'], row['proxy'], row['checked_at'], row['valid_until'])).fetchone()
    if not stored or type(stored[0]) is not str or not stored[0]:
        return None
    observation, verdict, current, finish, access, revision, error, stage, result_error, result_stage = stored
    if measured_at is not None:
        # The history writer records the credential-free endpoint identity.
        # Its ID differs from the result's shared consumer access ID.
        if (type(finish) not in (int, float) or not measured_at <= finish <= now
                or error is not None or stage is not None
                or not conn.execute('''SELECT 1 FROM accesses WHERE id=? AND endpoint_id=?
                                       AND access_revision=? AND mode='none' AND secret_ref IS NULL''',
                                    (access, row['endpoint_id'], revision)).fetchone()):
            return None
        # A restored result pointing to an older observation must not revive it.
        if conn.execute('''SELECT 1 FROM observations WHERE endpoint_id=? AND started_at>=?
                           AND profile_id=? AND profile_revision=? AND access_id=? AND access_revision=?
                           AND id<>? LIMIT 1''', (row['endpoint_id'], row['checked_at'], row['profile_id'],
                                                 row['profile_revision'], access, revision, observation)).fetchone():
            return None
    if require_job:
        # A standalone history import cannot attest to an owned POST. Require
        # the completed item and the original private job that saved this result.
        if (result_error is not None or result_stage is not None
                or row.get('observation_id', observation) != observation):
            return None
        job = conn.execute("""
            SELECT j.scope_json FROM job j JOIN job_item i ON i.job_id=j.id
            WHERE j.id=? AND j.kind='check' AND j.state='succeeded' AND i.state='done' AND i.observation_id=?
              AND i.item_id=? AND i.endpoint_id=i.item_id AND i.access_id=? AND i.access_revision=? AND i.error_code IS NULL
              AND j.collection_id=? AND j.profile_id=? AND j.profile_revision=?
              AND j.started_at<=? AND j.finished_at BETWEEN ? AND ?""", (
                  row['job_id'], observation, row['endpoint_id'], row['access_id'], row['access_revision'],
                  row['collection_id'], row['profile_id'], row['profile_revision'], row['checked_at'], finish, now)).fetchone()
        try:
            scope = json.loads(job[0], object_pairs_hook=unique_fields) if job else None
            if (type(scope) is not dict or scope.get('profile_digest') != row['profile_id']
                    or type(scope.get('profile_revision')) is not int
                    or any(scope.get(k) != row[k] for k in ('collection_id', 'profile_id', 'profile_revision'))):
                return None
        except (ValueError, TypeError, RecursionError):
            return None
    try:
        observed = json.loads(verdict, object_pairs_hook=unique_fields)
        if type(observed) is not dict:
            return None
        # record_observation may attach ASN metadata solely to the history copy.
        observed.pop('observed_asn', None)
        payload = json.dumps(observed, sort_keys=True, allow_nan=False)
        if payload != json.dumps(row, sort_keys=True, allow_nan=False):
            return None
        if verdict != current:
            # quick-find decoded the current payload with ordinary JSON semantics.
            # Reject conflicting keys even if the last value matches the observation.
            decoded = json.loads(current, object_pairs_hook=unique_fields)
            if json.dumps(decoded, sort_keys=True, allow_nan=False) != payload:
                return None
    except (TypeError, ValueError, RecursionError):
        return None
    binding = [observation, payload]
    if measured_at is not None:
        binding.extend([finish, access, revision])
    return hashlib.sha256(json.dumps(binding).encode()).hexdigest()

"""Summarize confirmed proxy outcomes from the selected result's saved timeline."""
from itertools import groupby
import json
import sqlite3

from proxy_workbench.base.storage import db
from . import quality
from ..health import summary as target_health


def _transfer(config):
    try:
        return (isinstance(config, dict) and isinstance(config.get('targets'), list)
                and bool(config['targets']) and target_health.checks_transfer(config))
    except (ValueError, TypeError):
        return False


def _identity(status, access):
    if not isinstance(status, dict) or status.get('published') is not True or status.get('state') == 'error':
        return None
    network = status.get('request_profile_digest') or status.get('network_id') or 'default'
    if status.get('network_id') and status['network_id'] != network:
        return None
    scope = dict(collection_id=status.get('collection_id'), profile_id=status.get('profile'),
                 profile_revision=status.get('profile_revision'), access_id=access.access_id,
                 access_revision=access.access_revision, network_id=network)
    if any(type(scope[k]) is not int or not 1 <= scope[k] < 2**63 for k in ('profile_revision', 'access_revision')):
        return None
    if any(not isinstance(scope[k], str) or not scope[k].strip()
           for k in ('profile_id', 'collection_id', 'network_id', 'access_id')):
        return None
    return scope


def _matches(row, status, scope, now):
    at = row.get('checked_at')
    return (scope is not None
            and row.get('generation', status.get('generation')) == status.get('generation')
            and type(at) in (int, float) and 0 < at <= now < 8640000000000
            and all(type(row.get(field)) is type(value) and row[field] == value for field, value in scope.items()))


def public_scope_matches(row, status, access, now):
    """Check the selected result without requiring samples or resolving credentials."""
    if not isinstance(row, dict) or not isinstance(status, dict):
        return False
    return _public_scope_matches(row, status, access, now, _identity(status, access))


def _public_scope_matches(row, status, access, now, scope):
    from ..checks.engine import normalize_custom
    proxy = row.get('proxy')
    visible = status.get('visible')
    return (isinstance(proxy, str) and 0 < len(proxy) <= 512 and isinstance(visible, (set, frozenset))
            and proxy in visible and access.access_id == db.PUBLIC_ACCESS_ID and access.access_revision == 1
            and _matches(row, status, scope, now) and normalize_custom(proxy) == proxy
            and ('endpoint_id' not in row or row['endpoint_id'] == db.endpoint_id(proxy))
            and isinstance(row.get('history'), dict)
            and row.get('last_observation_state', 'measured') == 'measured'
            and not row.get('access_ref') and row.get('credentials_state') != 'reference')


def _missing_start(lifetime, retained, oldest):
    lifetime = lifetime if isinstance(lifetime, dict) else {}
    first, checks = lifetime.get('first_checked'), lifetime.get('checks')
    return (oldest is None or type(checks) is int and checks > retained
            or type(first) in (float, int) and 0 < first < oldest)


class _Window:
    """A rolling rating in newest-first order, independent of the lifetime score."""

    def __init__(self, now):
        self.now = now
        self.checks = self.passes = 0
        self.newest = self.oldest = None
        self.ambiguous = False

    def add(self, at, passed):
        if at <= self.now - 7 * quality.DAY:
            return
        if at == self.oldest:
            # Never inflate a rating from duplicate timestamps or decide
            # between conflicting outcomes by SQLite insertion order.
            self.ambiguous = True
        if self.checks == 10:
            return
        if not self.checks and passed:
            self.newest = at
        self.oldest = at
        self.checks += 1
        self.passes += int(passed)

    def expires(self, missing_start):
        if (self.ambiguous or self.newest is None or self.checks < 5
                or self.passes * 5 < self.checks * 4 or missing_start and self.checks < 10):
            return None
        expiry = min(self.newest + quality.DAY, self.oldest + 7 * quality.DAY)
        return expiry if self.now < expiry else None


def _proxy_failure(item):
    """Only explicit connection refusal or proxy authentication is attributable.

    A target 401 was historically also classified as AUTH_FAILED. A generic
    transport error (even UNREACHABLE) can mean a device or route failure.
    """
    stage, outcome = item.get('error_stage'), item.get('outcome')
    errors = (item.get('error'), item.get('error_code'))
    status, proxy_status = item.get('status'), item.get('proxy_status')
    if any(code is not None and (type(code) is not int or code != 407) for code in (status, proxy_status)):
        return False
    auth = ('HTTP_407', 'E_SECRET_UPSTREAM_AUTH_FAILED', 'E_SECRET_UPSTREAM_AUTH_REQUIRED')
    if (status == 407 or proxy_status == 407 or outcome == 'proxy_auth'
            or any(error in auth for error in errors)):
        return (stage in (None, '', 'auth', 'handshake') and outcome in (None, '', 'proxy_auth')
                and all(error in (*auth, None, '', 'AUTH_FAILED', 'ProxyError', 'HTTP_4XX') for error in errors))
    refused = ('TCP_REFUSED', 'ConnectionRefusedError')
    return (stage in (None, '', 'tcp') and outcome in (None, '', 'transport_error')
            and any(error in refused for error in errors)
            and all(error in (*refused, None, '', 'ConnectError') for error in errors))


def _decisive_refusal(row, config, attempts):
    """Distinguish a saved fail-fast verdict from an interrupted measurement."""
    from ..checks.engine import allowed_failures
    policy = config.get('fail_fast')
    threshold = policy.get('min_success') if isinstance(policy, dict) else None
    planned = config.get('attempts')
    if (type(threshold) not in (int, float) or not 0 <= threshold <= 1
            or type(planned) is not int or not 1 <= planned <= 100 or config.get('confirm_passed')
            or row.get('aborted') is not True or row.get('check_passed') is not False
            or row.get('is_working') is not False or row.get('evidence') != 'none'
            or row.get('error') or row.get('error_code') or row.get('stop_reason')
            or row.get('cancelled') or row.get('interrupted') or row.get('partial')
            or type(row.get('requests')) is not int or row['requests'] != len(attempts)
            or type(row.get('successes')) is not int or row['successes'] != 0):
        return False
    # All attempts are already confirmed proxy failures. The scanner visits
    # the targets in order and must stop exactly when target zero cannot pass.
    width = len(config['targets'])
    if not width or len(attempts) != allowed_failures(config) * width + 1:
        return False
    for i, item in enumerate(attempts):
        if (item['target'] != i % width or item.get('attempt') != 1 + i // width
                or item.get('confirmation') or item.get('budget_limited')):
            return False
    final = attempts[-1]
    return bool(row.get('code') and row['code'] == (final.get('error_code') or final.get('error'))
                and row.get('stage') == final.get('error_stage'))


def _confirmed(row, passed, config, *, transfer_targets=None):
    """An observation is one verdict, no matter how many targets or retries."""
    if (row.get('last_observation_state', 'measured') != 'measured'
            or row.get('check_passed', passed) is not passed
            or row.get('confirmed', True) is not True or row.get('access_ref')
            or row.get('credentials_state') == 'reference'):
        return False
    if not passed and (row.get('error') or row.get('error_code')) and not _proxy_failure(row):
        return False
    attempts = row.get('samples')
    if not isinstance(attempts, list) or not attempts:
        return not passed and not row.get('aborted') and attempts in (None, []) and _proxy_failure(row)
    # A batch already validated its transfer mode and targets. We require
    # every slot to be valid, so count the original validator's yields
    # without building a second list or reordering the fail-fast evidence.
    if transfer_targets is None:
        if not _transfer(config):
            return False
        transfer_targets = len(config['targets'])
    if target_health._transport_only(row):
        return False
    planned = config.get('attempts')
    limit = planned + (config.get('confirm_passed') is True) if type(planned) is int else None
    valid = 0
    for item in target_health._attempts(attempts, transfer_targets):
        if limit is not None and item.get('attempt', 1) > limit:
            return False
        valid += 1
    if valid != len(attempts):
        return False
    if passed:
        # history.last_ok records the original profile verdict. Require actual
        # transfer evidence too, and never reconstruct a pass from HTTP alone.
        return (not row.get('aborted') and not row.get('error') and not row.get('error_code')
                and row.get('is_working', True) is True and row.get('evidence', 'transfer_ok') == 'transfer_ok'
                and any(item['ok'] and not item.get('error') and not item.get('error_code')
                        and item.get('proxy_status') is None
                        and item.get('outcome', 'passed') == 'passed'
                        and type(item.get('status')) is int and 200 <= item['status'] < 400
                        for item in attempts))
    # A mixture of target errors, successes or uncertain attempts cannot
    # establish why this observation failed.
    if not all(not item['ok'] and _proxy_failure(item) for item in attempts):
        return False
    return not row.get('aborted') or _decisive_refusal(row, config, attempts)


def detail(conn, row, config, status, access, now):
    """Read the 20-point chart and aggregate the bounded history in one pass."""
    if not _transfer(config) or not _matches(row, status, _identity(status, access), now):
        return quality.check_history(conn, row, recent=True)['checks'], None

    summary = dict(checks_24h=0, passed_24h=0, checks_7d=0, passed_7d=0,
                   recent_checks=0, recent_passed=0, last_ok=None, score=None, first_seen=None,
                   failure_streak=None, avg_latency_ms_24h=None, avg_latency_ms_7d=None,
                   latency_samples_24h=0, latency_samples_7d=0)
    windows = (('24h', now - quality.DAY), ('7d', now - 7 * quality.DAY))
    timeout = config.get('timeout')
    means = {'24h': 0.0, '7d': 0.0}
    retained = failures = 0
    oldest = previous_failure = None
    ambiguous = False
    rating = _Window(now)

    def observe(saved, passed):
        nonlocal retained, failures, oldest, previous_failure, ambiguous
        if saved.get('generation', status.get('generation')) != status.get('generation'):
            return
        retained += 1
        oldest = saved['checked_at']
        if not _confirmed(saved, passed, config):
            return
        at = saved['checked_at']
        rating.add(at, passed)
        summary['first_seen'] = at
        # The reader is newest first. Only the leading confirmed failures
        # belong to this streak. A tie must not invent an order.
        if passed:
            if summary['last_ok'] is None:
                summary['last_ok'] = at
                ambiguous = at == previous_failure
        elif summary['last_ok'] is None:
            failures += 1
            previous_failure = at
        elif summary['last_ok'] == at:
            ambiguous = True
        latency = saved.get('latency_ms')
        measured = (passed and quality._measured(latency)
                    and (timeout is None or quality._measured(timeout) and timeout > 0 and latency / 1000 <= timeout))
        for window, start in windows:
            if at < start:
                continue
            summary['checks_' + window] += 1
            summary['passed_' + window] += passed
            if measured:
                key = 'latency_samples_' + window
                summary[key] += 1
                means[window] += (latency - means[window]) / summary[key]
        if summary['recent_checks'] < 10:
            summary['recent_checks'] += 1
            summary['recent_passed'] += passed

    history = quality.check_history(conn, row, recent=True, observe=observe)
    summary['limited'] = history['limited']
    missing_start = history['limited'] or _missing_start(row.get('history'), retained, oldest)
    summary['stable'] = (not history['limited'] and rating.expires(missing_start) is not None
                         and public_scope_matches(row, status, access, now))
    if missing_start:
        summary['first_seen'] = None
    for window, _ in windows:
        if summary['latency_samples_' + window]:
            summary['avg_latency_ms_' + window] = round(means[window], 2)
    if summary['recent_checks']:
        if not ambiguous and not history['limited'] and (not missing_start or summary['last_ok'] is not None):
            summary['failure_streak'] = failures
        summary['score'] = round(100 * summary['recent_passed'] / summary['recent_checks'])
    return history['checks'], summary


def _score(records, scope, endpoint, candidate, config, transfer_targets, generation, now, *, summaries=None,
           tail_ok=None):
    """Score a retained timeline up to the exact measurement selected by its reader."""
    proxy, at, checks, first = candidate
    identity = dict(scope, proxy=proxy)
    rating = _Window(now)
    expiry = None
    retained = size = 0
    oldest = None
    for record in records:
        _, started, raw = record[:3]
        if started > at:
            continue
        if tail_ok is not None and rating.checks == 10 and started < rating.oldest:
            # All ties are settled. The retained start no longer matters
            # with a full window, but every older byte still counts.
            if tail_ok(rating.oldest, quality.BYTE_LIMIT - size):
                expiry = rating.expires(False)
            break
        if raw is None:
            break
        if not raw:
            continue
        size += len(raw)
        if size > quality.BYTE_LIMIT:
            break
        # After ten confirmed checks, older verdicts cannot affect
        # the score or missing-start rule. Still charge every byte
        # and validate all ties at the tenth timestamp.
        if rating.checks == 10 and started < rating.oldest:
            continue
        observed = quality._observation(raw, identity, endpoint, started)
        if observed is None:
            continue
        saved, passed = observed
        if saved.get('generation', generation) != generation:
            continue
        if len(record) > 3 and saved.get('job_id') and saved['job_id'] != record[3]:
            continue
        retained += 1
        oldest = started
        if started > now - 7 * quality.DAY and _confirmed(
                saved, passed, config, transfer_targets=transfer_targets):
            rating.add(started, passed)
            # No older outcome can undo a leading failure, a tie
            # or three failures in an 80%-of-ten rating.
            if rating.newest is None or rating.ambiguous or rating.checks - rating.passes > 2:
                break
    else:
        missing = _missing_start(dict(checks=checks, first_checked=first), retained, oldest)
        expiry = rating.expires(missing)
    # An excluded address may enter when an old refusal or a tie ages out.
    boundary = expiry if expiry is not None else float('inf')
    if rating.oldest is not None:
        boundary = min(boundary, rating.oldest + 7 * quality.DAY)
    if expiry is not None and summaries is not None:
        summaries[proxy] = dict(passed=rating.passes, checks=rating.checks, latest=rating.newest,
                                oldest=rating.oldest, until=expiry)
    return expiry, boundary


def stable_addresses(conn, config, status, access, now, *, collections=None, pools=None):
    """Return proxy -> (result timestamp, exclusive rating deadline) in endpoint order.

    The caller pins a read transaction and passes the current publication's
    visible addresses in status. No unfiltered or per-address query fallback.
    """
    scope = _identity(status, access)
    if (conn is None or not _transfer(config) or scope is None
            or not isinstance(status.get('visible'), (set, frozenset)) or not status['visible']
            or access.access_id != db.PUBLIC_ACCESS_ID or access.access_revision != 1
            or type(now) not in (int, float) or not 0 < now < 8640000000000):
        return {}
    # At least five observations for this endpoint must be possible in the
    # last week. This cheap indexed check avoids loading entire result payloads
    # for newly seen addresses. A final scope and evidence check follows.
    visible = ''
    bindings = {}
    if collections is not None or pools is not None:
        # Apply the observations route's job guard before both retention
        # limits and scoring. Hidden jobs cannot add a pass or cause overflow.
        from ..jobs.store import scope_sql
        clauses, values = scope_sql(collections, pools)
        visible = ' AND EXISTS (SELECT 1 FROM job j WHERE j.id=h.job_id AND ' + ' AND '.join(clauses) + ')'
        for index, value in enumerate(values):
            name = f'job_scope_{index}'
            visible = visible.replace('?', ':' + name, 1)
            bindings[name] = value
    query = f"""
        SELECT r.endpoint_id, r.proxy, r.checked_at, CAST(r.payload AS BLOB)
        FROM results r
        WHERE r.profile_id=:profile_id AND r.profile=:profile_id AND r.profile_revision=:profile_revision
          AND r.access_id=:access_id AND r.access_revision=:access_revision
          AND r.checked_at>:day AND r.checked_at<=:now
          AND EXISTS (SELECT 1 FROM observations h WHERE h.endpoint_id=r.endpoint_id
                      AND h.started_at>:week AND h.started_at<=r.checked_at {visible} LIMIT 1 OFFSET 4)
          AND NOT EXISTS (SELECT 1 FROM observations h WHERE h.endpoint_id=r.endpoint_id
                          AND h.started_at>0 AND h.started_at<=r.checked_at {visible} LIMIT 1 OFFSET :candidates)
          AND length(CAST(r.payload AS BLOB))<=:cap
    """
    parameters = dict(scope, day=now - quality.DAY, week=now - 7 * quality.DAY,
                      now=now, cap=quality.VERDICT_LIMIT, candidates=quality.HISTORY_CANDIDATES, **bindings)
    candidates = {}
    try:
        for endpoint, proxy, at, payload in conn.execute(query, parameters):
            if not isinstance(proxy, str) or proxy not in status['visible'] or db.endpoint_id(proxy) != endpoint:
                continue
            try:
                row = json.loads(payload)
            except (ValueError, RecursionError):
                continue
            if (not isinstance(row, dict) or row.get('proxy') != proxy or row.get('checked_at') != at
                    or not _public_scope_matches(row, status, access, now, scope)):
                continue
            lifetime = row['history']
            checks, first = lifetime.get('checks'), lifetime.get('first_checked')
            candidates[endpoint] = (proxy, at, checks if type(checks) is int else None,
                                    first if type(first) in (float, int) else None)
        if not candidates:
            return {}

        # Use the endpoint/time index to stream all candidate histories in one
        # statement. Keep only the selected keys and scalar cutoffs in memory.
        sql = f"""
            SELECT endpoint_id, started_at, CASE
                WHEN profile_id IS NOT :profile_id OR profile_revision IS NOT :profile_revision THEN X''
                WHEN length(CAST(verdict AS BLOB))<=:cap THEN CAST(verdict AS BLOB) END
            FROM observations h
            WHERE endpoint_id IN (SELECT value FROM json_each(:ids)) AND started_at>0 AND started_at<=:now {visible}
            ORDER BY endpoint_id, started_at DESC
        """
        parameters['ids'] = json.dumps(list(candidates))
        stable = {}
        transfer_targets = len(config['targets'])
        generation = status.get('generation')
        for endpoint, records in groupby(conn.execute(sql, parameters), key=lambda record: record[0]):
            proxy, at, _, _ = candidates[endpoint]
            expiry, _ = _score(records, scope, endpoint, candidates[endpoint], config,
                               transfer_targets, generation, now)
            if expiry is not None:
                stable[proxy] = (at, expiry)
        return stable
    except sqlite3.OperationalError as exc:
        # Legacy workspaces can predate the scoped identity or observation log.
        if str(exc).startswith(('no such table:', 'no such column:')):
            return {}
        raise


def next_boundary(conn, profile, members, now):
    """Earliest instant a page could change even without a database write.

    A row can enter when a future-dated result becomes current or when
    an older failure leaves its weekly window. Count both, including for
    currently ineligible addresses. An eligible row also has its own expiry.
    """
    cutoff = now - 7 * quality.DAY
    try:
        future, oldest = conn.execute('''
            SELECT (SELECT min(checked_at) FROM results
                    WHERE profile=? AND checked_at>?),
                   (SELECT min(started_at) FROM observations
                    WHERE profile_id=? AND started_at>? AND started_at<=?)
        ''', (profile, now, profile, cutoff, now)).fetchone()
    except sqlite3.OperationalError as exc:
        if str(exc).startswith(('no such table:', 'no such column:')):
            return now
        raise
    end = min((entry[1] for entry in members.values()), default=float('inf'))
    for moment, offset in ((future, 0), (oldest, 7 * quality.DAY)):
        if moment is not None:
            if type(moment) not in (int, float) or not 0 < moment < 8640000000000:
                return now
            end = min(end, moment + offset)
    return end


class PrivateRatings:
    """Rate only admitted winners in this read, sharing work across overlapping groups."""

    def __init__(self, conn, config, identity, now, principal, *, explain=False):
        self.conn = conn
        self.config = config
        self.scope = dict(collection_id=identity.collection_id, profile_id=identity.profile_id,
                          profile_revision=identity.profile_revision, network_id=identity.network_id,
                          access_id=db.PUBLIC_ACCESS_ID, access_revision=1)
        self.now = now
        self.until = float('inf')
        self.pending = {}
        self.stable = set()
        self.summaries = {} if explain else None
        self.enabled = _transfer(config)
        self.collections = getattr(principal, 'collections', ())
        self.pools = getattr(principal, 'pools', ()) or None

    def consider(self, endpoint, row):
        # Admission has resolved legacy recency, canonical membership and freshness.
        # Keep only scalar lifetime hints from that winner, never its raw samples.
        if (not self.enabled or not _matches(row, {}, self.scope, self.now)
                or row['checked_at'] <= self.now - quality.DAY
                or row.get('last_observation_state', 'measured') != 'measured'
                or row.get('access_ref') or row.get('credentials_state') == 'reference'
                or not isinstance(row.get('history'), dict)):
            return
        lifetime = row['history']
        checks, first = lifetime.get('checks'), lifetime.get('first_checked')
        self.pending[endpoint] = (row['proxy'], row['checked_at'], checks if type(checks) is int else None,
                                  first if type(first) in (float, int) else None)

    def select(self, ids):
        candidates = {key: self.pending.pop(key) for key in ids if key in self.pending}
        if not candidates or not self.enabled:
            return self.stable
        try:
            for endpoint, timeline, tail_ok in self._records(candidates):
                expiry, boundary = _score(timeline, self.scope, endpoint, candidates[endpoint], self.config,
                                          len(self.config['targets']), None, self.now,
                                          summaries=self.summaries, tail_ok=tail_ok)
                self.until = min(self.until, boundary)
                if expiry is not None:
                    self.stable.add(endpoint)
        except sqlite3.OperationalError as exc:
            if not str(exc).startswith(('no such table:', 'no such column:')):
                raise
            self.enabled = False
        return self.stable

    def _records(self, candidates):
        from ..jobs.store import scope_sql

        # A scoped key needs a visible job even on a legacy standalone observation.
        # An unrestricted reader can also verify records without a job, but a
        # linked job must always belong to this exact private search scope.
        filters, values = scope_sql(None, self.pools)
        pool = ' AND ' + filters[0].replace('?', ':pools') if filters else ''
        standalone = '' if self.collections or self.pools else 'h.job_id IS NULL OR '
        visible = f"""({standalone}EXISTS (
            SELECT 1 FROM job j WHERE j.id=h.job_id AND j.collection_id=:collection_id
              AND j.profile_id=:profile_id AND j.profile_revision=:profile_revision {pool}))"""
        # Observation access IDs name the credential store, whereas the JSON
        # verdict carries the consumer access. Both identities must agree.
        access = f"""h.profile_id=:profile_id AND h.profile_revision=:profile_revision AND {visible}
            AND h.access_revision=1 AND EXISTS (
                SELECT 1 FROM accesses a WHERE a.id=h.access_id AND a.endpoint_id=h.endpoint_id
                  AND a.access_revision=1 AND a.mode='none' AND a.secret_ref IS NULL)"""
        period = 'h.endpoint_id=q.key AND h.started_at>0 AND h.started_at<=q.value'
        where = f'{period} AND {access}'
        params = dict(self.scope, limit=quality.HISTORY_CANDIDATES, cap=quality.VERDICT_LIMIT,
                      pools=values[0] if values else None)
        ids = {k: v[1] for k, v in candidates.items()}
        # An index-only probe separates long timelines from the ordinary
        # batch. Its unscoped count can prove a history fits, never exclude
        # an address. Only the exact visible count can reject an overflow.
        guard = f'NOT EXISTS (SELECT 1 FROM observations h WHERE {where} LIMIT 1 OFFSET :limit) AND'
        if self.conn.execute("SELECT 1 FROM sqlite_master WHERE type='index' "
                             "AND name='observations_endpoint_started' AND tbl_name='observations'").fetchone():
            long = self.conn.execute(f"""
                SELECT q.key, q.value, CASE WHEN EXISTS (
                    SELECT 1 FROM observations h WHERE {period} LIMIT 1 OFFSET :limit)
                THEN EXISTS (SELECT 1 FROM observations h WHERE {where} LIMIT 1 OFFSET :limit)
                ELSE 0 END
                FROM json_each(:ids) q WHERE EXISTS (
                    SELECT 1 FROM observations h WHERE {period} LIMIT 1 OFFSET min(32, :limit))
            """, dict(params, ids=json.dumps(ids)))
            for endpoint, at, overflow in long:
                del ids[endpoint]
                if not overflow:
                    yield self._timeline(endpoint, access, dict(params, endpoint=endpoint, at=at))
            if not ids:
                return
            # Every remaining range fits even before applying access filters.
            guard = ''

        # Keep small or unindexed timelines together. Sort row IDs only.
        sql = f"""
            WITH page AS (
                SELECT h.rowid AS rid FROM json_each(:ids) q CROSS JOIN observations h
                WHERE {guard} {where}
                ORDER BY h.endpoint_id, h.started_at DESC LIMIT -1
            )
            SELECT h.endpoint_id, h.started_at, CASE WHEN length(CAST(h.verdict AS BLOB))<=:cap
                THEN CAST(h.verdict AS BLOB) END, h.job_id
            FROM page CROSS JOIN observations h ON h.rowid=page.rid
        """
        records = self.conn.execute(sql, dict(params, ids=json.dumps(ids)))
        for endpoint, timeline in groupby(records, key=lambda record: record[0]):
            yield endpoint, timeline, None

    def _timeline(self, endpoint, access, params):
        # Independent cursors let a decisive failure stop immediately
        # without draining this endpoint to find the start of the next.
        where = f'h.endpoint_id=:endpoint AND h.started_at>0 AND {access}'
        # On recent SQLite versions the stored byte length is available
        # without reading overflow pages of a large text or blob verdict.
        size = ('octet_length(h.verdict)' if sqlite3.sqlite_version_info >= (3, 43)
                else 'length(CAST(h.verdict AS BLOB))')
        rows = self.conn.execute(f"""
            SELECT h.endpoint_id, h.started_at, CASE WHEN {size}<=:cap THEN CAST(h.verdict AS BLOB) END,
                   h.job_id
            FROM observations h WHERE {where} AND h.started_at<=:at ORDER BY h.started_at DESC
        """, params)

        def tail_ok(before, remaining):
            # The first older row proves this range is nonempty. Use the
            # same read snapshot, access filters and per-verdict byte cap.
            total, = self.conn.execute(f"""
                SELECT sum(CASE WHEN {size}<=:cap THEN {size} ELSE :over END)
                FROM observations h WHERE {where} AND h.started_at<:before
            """, dict(params, before=before, over=remaining + 1)).fetchone()
            return total is not None and total <= remaining

        return endpoint, rows, tail_ok

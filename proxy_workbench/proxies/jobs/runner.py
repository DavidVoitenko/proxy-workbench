"""Execute the durable API/GUI queue through the existing scan engine.

One runner is shared by a data folder. The operating-system workbench lock also
excludes CLI scans; an occupied writer leaves jobs queued for the next poll.
"""
from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
from pathlib import Path
import threading
import time
from types import SimpleNamespace

from proxy_workbench.base.storage import db
from . import store as jobs
from proxy_workbench.base.http_outcomes import service_stop
from proxy_workbench.base.maintenance import exclusive_lock


def resolve_profile(workbench, profile_id=None, revision=None, *, active=False):
    """Resolve a pinned named revision, legacy profile, or the configured default."""
    from ..checks import engine as proxytool
    conn = workbench.conn
    wanted = str(profile_id or '')
    if wanted and wanted != 'unprofiled':
        query = 'SELECT id, config, revision, archived_at FROM profiles WHERE id=?'
        if active and revision is None:
            row = conn.execute(query + " || '@' || revision ORDER BY revision DESC LIMIT 1", (wanted,)).fetchone()
        else:
            row = conn.execute(query, (f'{wanted}@{int(revision or 1)}',)).fetchone()
        if row is None:
            row = conn.execute(query, (wanted,)).fetchone()
        if row is None or (active and (row[3] is not None or (revision is not None and int(row[2] or 1) != revision))):
            raise jobs.Validation('profile is unavailable: ' + wanted)
        identifier = str(row[0]).rsplit('@', 1)[0] if row[2] else str(row[0])
        return identifier, int(row[2] or revision or 1), json.loads(row[1])
    try:
        previous = (workbench.data / 'last-profile.txt').read_text(encoding='utf-8').strip()
    except (OSError, UnicodeError):
        previous = ''
    if previous and previous != 'unprofiled':
        try:
            return resolve_profile(workbench, previous, revision, active=active)
        except jobs.Validation:
            pass
    row = conn.execute('SELECT id, revision FROM profiles WHERE is_default=1 '
                       'ORDER BY revision DESC LIMIT 1').fetchone()
    if row is not None:
        return resolve_profile(workbench, str(row[0]), row[1], active=active)
    path = workbench.data / 'gui-targets.json'
    args = proxytool.parser().parse_args(['scan', '--data', str(workbench.data)])
    args.config = path if path.is_file() else None
    config = proxytool.target_config(args)
    encoded = json.dumps(config, sort_keys=True)
    identifier = hashlib.sha256(encoded.encode()).hexdigest()[:20]
    db_conn = workbench.conn
    db_conn.execute('INSERT OR IGNORE INTO profiles(id, config, digest, created_at) VALUES (?,?,?,?)',
                    (identifier, encoded, identifier, workbench.clock()))
    db_conn.commit()
    return identifier, 1, config


def _sample_profile_digest(config):
    encoded = json.dumps(config, sort_keys=True, separators=(',', ':'), allow_nan=False)
    return hashlib.sha256(encoded.encode()).hexdigest()


def _check_sample_queue(conn, job):
    # Revalidate the exact identities on every start or resume. The engine
    # separately drops members removed since submission.
    if (job.scope.profile_id in ('', 'unprofiled') or job.scope.collection_id != job.collection_id
            or not conn.execute("SELECT 1 FROM collections WHERE id=? AND kind='private' AND archived_at IS NULL",
                                (job.collection_id,)).fetchone()):
        raise jobs.Validation('sample collection or profile unavailable')
    rows = conn.execute('SELECT j.endpoint_id, e.canonical FROM job_item j '
                        'LEFT JOIN endpoints e ON j.endpoint_id=e.id WHERE j.job_id=? LIMIT 51', (job.id,)).fetchall()
    if not 1 <= len(rows) <= 50 or any(not address or db.endpoint_id(address) != key for key, address in rows):
        raise jobs.Validation('sample queue changed')


def check_desktop_queue(conn, job):
    """A recovered private search may neither collect sources nor adopt another list."""
    if (job.scope.filters.get('no_sources') is not True or job.scope.collection_id != job.collection_id
            or not conn.execute("SELECT 1 FROM collections WHERE id=? AND kind='private' AND archived_at IS NULL",
                                (job.collection_id,)).fetchone()):
        raise jobs.Validation('private search scope changed')
    from ..results import quick_find
    if conn.execute(f"""
            SELECT 1 FROM job_item j WHERE j.job_id=? AND NOT EXISTS (
                SELECT 1 FROM membership m WHERE m.collection_id=? AND m.endpoint_id=j.endpoint_id
                AND {quick_find._owned_member_sql(conn)}) LIMIT 1""", (job.id, job.collection_id)).fetchone():
        raise jobs.Validation('private search membership changed')


def _saved_min_success(config):
    """URL profiles persist the per-target threshold in their fail-fast policy."""
    policy = config.get('fail_fast')
    if policy is None or policy is False:
        return 2 / 3
    value = policy.get('min_success') if isinstance(policy, dict) else None
    if type(value) not in (int, float) or not 0 <= value <= 1:
        raise jobs.Validation('invalid saved minimum success fraction')
    return value


def _scan_config(workbench, config):
    """Convert selected service rules into concrete catalog probes."""
    from ..checks import profiles, engine as proxytool, service_catalog as servicecatalog
    targets = config.get('targets') or []
    if targets and all(isinstance(target, dict) and target.get('url') for target in targets):
        return dict(config), None, None
    spec = profiles.ProfileSpec.from_dict(config)
    catalog = servicecatalog.load_catalog()
    resolved, groups = [], {}
    for rule in spec.targets:
        if not rule.enabled:
            continue
        preset = catalog.preset(rule.id)
        indices = []
        for target in servicecatalog.build_targets((preset,)):
            indices.append(len(resolved))
            resolved.append(target)
        groups[rule.id] = indices
    args = proxytool.parser().parse_args(['scan', '--data', str(workbench.data)])
    args.attempts = spec.attempts
    # Named services have their own thresholds. The parser default would
    # prematurely abort a recoverable service or an optional fallback.
    args.fail_fast = False
    if spec.budget.max_duration_s is not None:
        args.timeout = min(args.timeout, spec.budget.max_duration_s)
    return proxytool.validate_targets(resolved, args), spec, groups


def _service_limits(spec, groups):
    """Map each HTTP probe to its rule and count tolerable optional failures."""
    optionals = len(spec.optional_targets)
    needed = spec.optional_rule.need(optionals)
    rules = []
    for service, indices in groups.items():
        rules.extend([spec.target(service)] * len(indices))
    return rules, 0 if needed is None else optionals - needed


def _service_evidence(spec, groups, samples):
    """Count the rounds actually reached for each service, including partial runs."""
    by_probe = {}
    for sample in samples:
        by_probe.setdefault(sample['target'], []).append(sample)
    evidence = []
    for service, indices in groups.items():
        subsets = [by_probe.get(index, ()) for index in indices]
        successes = min(sum(sample['ok'] for sample in subset) for subset in subsets)
        rounds = max(map(len, subsets))
        latency = max((sample['ms'] for subset in subsets for sample in subset
                       if sample['ok'] and sample.get('ms') is not None), default=None)
        evidence.append(spec.evidence(service, ok=successes, attempts=rounds, latency_ms=latency))
    return evidence


def queue_items(workbench, collection_id):
    """Freeze the collection membership when submitting a check."""
    from ..checks import engine as proxytool
    if not workbench.conn.execute('SELECT 1 FROM collections WHERE id=?', (collection_id,)).fetchone():
        raise jobs.Validation('collection is unavailable: ' + collection_id)
    return [jobs.QueueItem(endpoint_id=row[0], access_id=proxytool.PUBLIC_ACCESS_ID, access_revision=1)
            for row in workbench.conn.execute('SELECT endpoint_id FROM membership '
                                              'WHERE collection_id=? ORDER BY endpoint_id',
                                              (collection_id,))]


def _schedule_pauses(workbench, collection, profile, revision, config):
    """Only numeric deadlines and opaque endpoint IDs leave this read."""
    from ..checks import engine as proxytool
    from ..results import public_quarantine
    now = workbench.clock()
    paused = public_quarantine.deferred_until(
        workbench.conn, collection_id=collection, profile_id=profile, profile_revision=revision,
        network_id=proxytool.snapshot_network(config), config=config, now=now)
    return {db.endpoint_id(proxy): until for proxy, until in paused.items() if until > now}


def submit_schedule(data, run, *, db_path=None):
    """Create exactly one durable job for a requested schedule occurrence."""
    from ..checks import engine as proxytool
    from . import schedule as scheduler
    with proxytool.Workbench(data, db_path=db_path) as workbench:
        existing = workbench.conn.execute('SELECT id FROM job WHERE idempotency_key=?',
                                          (run.run_id,)).fetchone()
        if existing is not None:
            return workbench.jobs().job(existing[0])
        action = run.action or ('refill' if run.pool_id else 'check')
        collection = run.collection_id or db.PUBLIC_COLLECTION_ID
        profile_id, revision = None, None
        if run.pool_id:
            pool = workbench.pools().require(run.pool_id)
            collection, profile_id, revision = pool.collection_id, pool.profile_id, pool.profile_revision
        if action not in ('source', 'refill'):
            profile_id, revision, raw = resolve_profile(workbench, profile_id, revision)
        kind = {'source': 'collect', 'refill': 'pool_refill'}.get(action, action)
        if kind == 'pool_refill' and not run.pool_id:
            raise jobs.Validation('refill requires a pool')
        filters = {'schedule_run_id': run.run_id, 'schedule_id': run.schedule_id,
                   'pool_id': run.pool_id, 'stages': list(run.stages)}
        budgets = {'max_requests': run.budgets.requests, 'max_bytes': run.budgets.bytes,
                   'max_seconds': run.budgets.seconds, 'workers': run.budgets.concurrency}
        if run.launch_rate is not None:
            budgets['rate'] = run.launch_rate
        items = ()
        if kind in ('check', 'recheck', 'pool_recheck'):
            items = queue_items(workbench, collection)
            if collection == db.PUBLIC_COLLECTION_ID and run.reason != scheduler.REASON_MANUAL:
                # Exclude only from this occurrence. The next one reads live
                # membership again, including addresses whose pause expired.
                filters['quarantine_skipped'] = 0
                if items:
                    config, _, _ = _scan_config(workbench, raw)
                    paused = _schedule_pauses(workbench, collection, profile_id, revision, config)
                    if paused:
                        skipped = [paused[item.endpoint_id] for item in items if item.endpoint_id in paused]
                        filters.update(quarantine_skipped=len(skipped), quarantine_until=min(skipped, default=None))
                        items = [item for item in items if item.endpoint_id not in paused]
        scope = jobs.Scope(collection_id=str(collection), profile_id=profile_id or 'unprofiled',
                           profile_revision=int(revision or 1), filters=filters, budgets=budgets)
        workbench.conn.commit()
        return workbench.jobs().submit(kind, scope, items, idempotency_key=run.run_id)


def _scheduled_queue(workbench, job, config, previous):
    """Recheck a delayed or resumed submission without widening its frozen scope."""
    filters = job.scope.filters
    conn, store = workbench.conn, workbench.jobs()
    count = filters['quarantine_skipped']
    first = previous.get('quarantine_until', filters.get('quarantine_until'))
    pending = """SELECT i.item_id, i.endpoint_id FROM job_item i JOIN membership m
        ON m.endpoint_id=i.endpoint_id AND m.collection_id=?
        WHERE i.job_id=? AND i.state IN ('pending','prefiltered')"""
    params = (job.collection_id, job.id)
    ready = conn.execute(pending + ' LIMIT 1', params).fetchone() is not None
    if ready:
        paused = _schedule_pauses(workbench, job.collection_id, job.profile_id, job.profile_revision, config)
        if paused:
            # A different queued job may just have recorded the third failure.
            # The normal blocked state records a skip without a new observation.
            skipped = [(item, paused[endpoint]) for item, endpoint in conn.execute(pending, params)
                       if endpoint in paused]
            if skipped:
                with store._write():
                    for item, deadline in skipped:
                        store.finish_item(job.id, item, 'blocked', error_code='E_PUBLIC_QUARANTINE')
                        first = _minimum(first, deadline)
                ready = conn.execute(pending + ' LIMIT 1', params).fetchone() is not None
    if not ready:
        # A removed member must still reach the usual blocked state. A job
        # interrupted after the last commit can still publish its real results.
        if store.unfinished(job.id):
            members = conn.execute("""SELECT i.endpoint_id FROM job_item i JOIN membership m
                ON m.endpoint_id=i.endpoint_id AND m.collection_id=? WHERE i.job_id=?""", params)
            store.sync_membership(job.id, (row[0] for row in members))
        ready = conn.execute("""SELECT 1 FROM job_item i JOIN membership m
            ON m.endpoint_id=i.endpoint_id AND m.collection_id=?
            WHERE i.job_id=? AND i.state IN ('done','unreachable') LIMIT 1""", params).fetchone() is not None
    count += conn.execute("""SELECT count(*) FROM job_item WHERE job_id=? AND state='blocked'
                             AND error_code='E_PUBLIC_QUARANTINE'""", (job.id,)).fetchone()[0]
    return ready, dict(quarantine_skipped=count, quarantine_until=first)


def _minimum(*values):
    values = [value for value in values if value is not None]
    return min(values) if values else None


def _budget_spent(limits):
    return any(limits.get(key) is not None and limits[key] <= 0
               for key in ('max_requests', 'max_bytes', 'max_seconds'))


def _remaining_budget(limits, segment, previous):
    """Report only finite ceilings, before segment costs become cumulative."""
    remaining = {}
    # When a job limit was already spent we did not reload the profile.
    # Retain its tighter balances rather than reporting a larger allowance.
    saved = previous.get('budget_remaining') if _budget_spent(limits) else None
    for field in ('requests', 'bytes', 'seconds'):
        limit = limits.get('max_' + field)
        if isinstance(saved, dict) and type(saved.get(field)) in (int, float):
            limit = _minimum(limit, saved[field])
        if limit is not None:
            remaining[field] = max(0, limit - segment.get(field, 0))
    return remaining


_CHECK_KINDS = ('check', 'scan', 'quick_test', 'recheck', 'pool_recheck', 'run')


def _stored_collection_size(conn, collection_id):
    """Count exactly without walking a dominant collection for a short queue."""
    # A bare count(*) can count B-tree pages. Only subtract the other
    # collections when both index ranges are short. SQLite allows NULL
    # keys in the legacy composite primary key, so fall back in that case.
    return conn.execute("""
        SELECT CASE WHEN EXISTS (SELECT 1 FROM membership WHERE collection_id IS NULL)
                      OR EXISTS (SELECT 1 FROM membership WHERE collection_id<?1 LIMIT 1 OFFSET 32)
                      OR EXISTS (SELECT 1 FROM membership WHERE collection_id>?1 LIMIT 1 OFFSET 32)
                    THEN (SELECT count(*) FROM membership WHERE collection_id=?1)
                    ELSE (SELECT count(*) FROM membership)
                       - (SELECT count(*) FROM membership WHERE collection_id<?1)
                       - (SELECT count(*) FROM membership WHERE collection_id>?1)
               END
        """, (collection_id,)).fetchone()[0]


def collection_summary(saved):
    """Public first-phase counters only, never the source resume cursor."""
    counters = ('requests', 'bytes', 'added', 'blocked', 'raw_rows', 'sources_total', 'sources_done',
                'collection_before', 'collection_size', 'inputs_total', 'inputs_done')
    summary = {key: saved[key] for key in counters if type(saved.get(key)) is int and saved[key] >= 0}
    remaining = saved.get('budget_remaining')
    if isinstance(remaining, dict):
        balance = {key: remaining[key] for key in ('requests', 'bytes', 'items')
                   if type(remaining.get(key)) is int and remaining[key] >= 0}
        if balance:
            summary['budget_remaining'] = balance
    if saved.get('state') == 'partial':
        summary['state'] = 'partial'
        if saved.get('stop_reason') in ('E_LIMIT_BUDGET', 'DEADLINE_EXCEEDED'):
            summary['stop_reason'] = saved['stop_reason']
    return summary


def _account_segment(state, previous, started, limits=None, *, collecting=False):
    """Combine this segment with the fixed starting totals, never an intermediate save."""
    state['seconds'] = time.monotonic() - started
    if limits is not None:
        remaining = _remaining_budget(limits, state, previous)
        if collecting and limits.get('max_items') is not None:
            remaining['items'] = max(0, limits['max_items'] - state.get('added', 0))
        if remaining:
            state['budget_remaining'] = remaining
    if collecting:
        # Manual changes during a pause affect size but never this job's cost.
        for field in ('added', 'raw_rows', 'blocked'):
            state[field] = state.get(field, 0) + previous.get(field, 0)
        if 'collection_before' in previous:
            state['collection_before'] = previous['collection_before']
    else:
        for field in ('time_to_first_pass_s', 'time_to_n_s'):
            if type(previous.get(field)) in (int, float):
                state[field] = previous[field]
            elif type(state.get(field)) in (int, float):
                state[field] += previous.get('seconds', 0)
    for field in ('requests', 'bytes', 'seconds'):
        state[field] = state.get(field, 0) + previous.get(field, 0)
    for field in ('workers', 'peak_inflight', 'peak_requests'):
        if type(previous.get(field)) is int:
            state[field] = max(state.get(field, 0), previous[field])


class _LostCheckpoint(Exception):
    def __init__(self, name, counters):
        super().__init__('E_DATA_WRITE')
        self.name = name
        self.counters = counters
        self.related = {}


@contextlib.contextmanager
def _batch_checkpoints(conn, store, job_id, name):
    """Stop a failed batch from being saved again by engine cleanup."""
    failed = None

    def save(counters):
        nonlocal failed
        if failed is not None:
            # Siblings may have spent more transport before cancellation.
            failed = failed[0], counters
            raise failed[0]
        try:
            store.save_checkpoint(job_id, name, counters, emit=False)
        except BaseException as exc:
            failed = exc, counters
            raise

    try:
        yield save
    except Exception:
        if failed is None:
            raise
    finally:
        if failed is not None:
            # SQLite may have rolled back the entire batch, or only the
            # checkpoint savepoint. Workbench.close commits any open writes.
            conn.rollback()
    # The control loop may have consumed the task error during a pause.
    if failed is not None:
        exc, counters = failed
        if isinstance(exc, Exception):
            raise _LostCheckpoint(name, counters) from exc
        raise exc


def _pause_lost_batch(conn, store, job, failure):
    """Keep actual transport costs, but only committed members and verdicts."""
    with conn:
        conn.execute('BEGIN IMMEDIATE')
        saved = (store.checkpoint(job.id, failure.name) or {}).get('state') or {}
        for field in ('requests', 'bytes', 'seconds'):
            saved[field] = failure.counters[field]
        if failure.name == 'execution' and (job.kind == 'run' and job.scope.filters.get('check_as_collected') is True
                                            or 'interruption' in failure.counters):
            # A rolled-back verdict is uncommitted. A received Retry-After
            # remains binding even if it arrived during a manual pause.
            saved.update(service_stop(failure.counters))
            if (failure.counters.get('interruption') or {}).get('goal'):
                # The durable item set may predate this service hold. Never
                # treat a lost first pause as a brand-new private search.
                store.save_checkpoint(job.id, 'find_pause', {'incomplete': True}, emit=False)
        saved['active_requests'] = 0
        balance = dict(failure.counters.get('budget_remaining') or {})
        if 'items' in balance:
            limits = job.scope.filters['collect_budget'] if failure.name == 'collection' else job.scope.budgets
            balance['items'] = max(0, limits['max_items'] - saved.get('added', 0))
        if balance:
            saved['budget_remaining'] = balance
        store.save_checkpoint(job.id, failure.name, saved, emit=False)
        # A combined run writes both phases through the same transaction.
        # Retain transport already spent but never resurrect rolled-back
        # memberships, cursor positions or verdicts from in-memory counters.
        for name, usage in failure.related.items():
            other = (store.checkpoint(job.id, name) or {}).get('state') or {}
            for field in ('requests', 'bytes', 'seconds'):
                other[field] = max(other.get(field, 0), usage.get(field, 0))
            other['active_requests'] = 0
            for field in ('requests', 'bytes', 'seconds'):
                if field in usage.get('budget_remaining', {}):
                    other.setdefault('budget_remaining', {})[field] = usage['budget_remaining'][field]
            store.save_checkpoint(job.id, name, other, emit=False)
        current = store.job(job.id)
        if current.state == 'running':
            current = store.pause(job.id, reason_code='E_DATA_WRITE')
        return current, saved


class JobRunner:
    def __init__(self, data, *, db_path=None, scan=None, collect=None, poll_seconds=1.0):
        self.data = Path(data).resolve()
        self.db_path = Path(db_path).resolve() if db_path else self.data / db.DB_FILENAME
        self.scan = scan
        self.collect = collect
        self.poll_seconds = poll_seconds
        self._work_lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread = None
        self._users = 0
        self._sample_spans = {}
        self.last_error = None

    def start(self):
        """Acquire one surface's use of the shared background worker."""
        with self._state_lock:
            self._users += 1
            if self._thread is None or not self._thread.is_alive():
                self._stop = threading.Event()
                self._thread = threading.Thread(target=self._loop, daemon=True,
                                                name='workbench-job-runner')
                self._thread.start()
            else:
                self._stop.clear()
        return self

    def stop(self, timeout=5.0):
        """Release one surface; another API/GUI owner keeps its worker alive."""
        with self._state_lock:
            self._users = max(0, self._users - 1)
            if self._users:
                return
            self._stop.set()
            self._wake.set()
            thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout)
        if thread is None or not thread.is_alive():
            self._sample_spans.clear()

    def _loop(self):
        next_tick = 0.0
        schedule_error = None
        while True:
            # Clear before reading the durable queue. A concurrent submission
            # is then either visible in SQLite or leaves the event set.
            self._wake.clear()
            if self._stop.is_set():
                return
            if time.monotonic() >= next_tick:
                try:
                    from .schedule_runtime import runtime_for
                    calendar = runtime_for(self.data, db_path=self.db_path).tick()
                    # Network work must not hold either calendar lock.
                    if calendar.get('page_due') and not self._stop.is_set():
                        from proxy_workbench.sites.regions.page_watch import run_due
                        run_due(self.data)
                    schedule_error = None
                except Exception as exc:
                    schedule_error = getattr(exc, 'code', None) or type(exc).__name__
                next_tick = time.monotonic() + self.poll_seconds
            if self._stop.is_set():
                return
            try:
                reports = self.run_pending()
                self.last_error = schedule_error
            except Exception as exc:
                reports = []
                self.last_error = getattr(exc, 'code', None) or type(exc).__name__
            # Release the writer between jobs. Only an empty or busy queue
            # needs to wait. Periodic polling also picks up other processes.
            if not reports:
                self._wake.wait(max(0.0, next_tick - time.monotonic()))

    def run_pending(self, limit=1):
        """Run bounded queued work; never steal the CLI's writer or duplicate a job."""
        if not self.db_path.is_file() or not self._work_lock.acquire(blocking=False):
            return []
        try:
            with contextlib.ExitStack() as stack:
                try:
                    stack.enter_context(exclusive_lock(self.data / 'workbench.lock'))
                except RuntimeError:
                    return []
                from ..checks import engine as proxytool
                workbench = stack.enter_context(proxytool.Workbench(self.data, db_path=self.db_path))
                store = workbench.jobs()
                # A live CLI worker holds the same OS lock. Do not overwrite
                # any stale state here: recovery remains an explicit job action.
                if store.jobs(state='running', limit=1):
                    store.recover()
                    return []
                pending = store.jobs(state='queued', limit=max(0, int(limit)), newest_first=True)
                reports = []
                for job in pending:
                    try:
                        reports.append(self._execute(workbench, job))
                    except jobs.Busy:
                        break
                return reports
        finally:
            self._work_lock.release()

    async def _controlled(self, workbench, job, operation):
        """Observe control on a fresh connection while the engine awaits I/O."""
        task = asyncio.create_task(operation)
        control = db.connect(self.db_path, read_only=True)
        last_heartbeat = time.monotonic()
        try:
            while not task.done():
                await asyncio.wait((task,), timeout=0.1)
                if task.done():
                    break
                row = control.execute('SELECT state FROM job WHERE id=?', (job.id,)).fetchone()
                state = row[0] if row else 'cancelled'
                if state != 'running' or self._stop.is_set():
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
                    if state == 'running':
                        workbench.jobs().pause(job.id, reason_code=jobs.CODE_INTERRUPTED)
                    return None
                if time.monotonic() - last_heartbeat >= 2:
                    workbench.jobs().heartbeat(job.id, runner='durable')
                    last_heartbeat = time.monotonic()
            return await task
        finally:
            if not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
            control.close()

    def _feeds_settled(self, completed):
        """Every feed of the current plan is already in the saved resume cursor.

        A restart after the last list was committed, but before the job was
        finished or its run queue sealed, can find a balance spent exactly.
        It then refuses nothing and must not be reported as a budget stop.
        A changed plan or local rule needs a new read and stays unsettled.
        """
        from ..checks import engine as proxytool
        if self.collect is not None or not completed or isinstance(completed, (str, bytes)):
            return False
        try:
            options = SimpleNamespace(data=self.data, sources=None, no_sources=False, persist_selection=False)
            plans = proxytool.resolve_collect_sources(options)
            denylist = proxytool.load_local_denylist(self.data)
            if getattr(denylist, 'error', None):
                return False
            digests = {proxytool._feed_digest(plan, denylist)
                       for _, _, plan in proxytool._collection_specs(plans, None)}
        except Exception:  # noqa: BLE001 - the normal path reports the problem
            return False
        return bool(digests) and digests <= {value for value in completed if isinstance(value, str)}

    def _all_checks_saved(self, job, conn, saved, limits):
        """A spent request allowance does not prove that the queued work is done."""
        checked = saved.get('checked')
        want, found = job.scope.filters.get('want'), saved.get('found')
        if (self.scan is not None or limits.get('max_seconds') == 0 or saved.get('pending') != 0
                or type(checked) is not int or checked <= 0 or checked != saved.get('scope_candidates')
                or saved.get('store_failures') or service_stop(saved)
                or saved.get('stop_reason') not in (None, 'complete', 'want_reached', 'E_LIMIT_BUDGET')
                or (want and (type(found) is not int or found < want))):
            return False
        # A terminal item may be blocked or lack a committed observation.
        # Neither is evidence that all the promised checks were saved.
        # Observation access IDs name credentials, whereas queued IDs
        # describe consumers. Match by observation, endpoint and profile.
        total, measured = conn.execute("""
            SELECT count(*), count(o.id) FROM job_item i LEFT JOIN observations o
            ON i.state IN ('done','unreachable') AND o.id=i.observation_id AND o.endpoint_id=i.endpoint_id
               AND o.profile_id=? AND o.profile_revision=? AND (o.job_id=i.job_id OR ?)
               AND EXISTS (SELECT 1 FROM membership WHERE collection_id=? AND endpoint_id=i.endpoint_id)
            WHERE i.job_id=?""", (job.profile_id, job.profile_revision,
                                  job.scope.filters.get('reuse_fresh', job.kind == 'run'),
                                  job.collection_id, job.id)).fetchone()
        return total == measured == checked

    def _can_finish_stream(self, job, conn, sources, saved, limits):
        """A lost final queue seal can follow the last permitted check."""
        if (sources.get('queue_ready') or sources.get('state') == 'partial'
                or not self._all_checks_saved(job, conn, saved, limits)):
            return False
        if job.scope.filters.get('local_inputs'):
            from . import run_inputs
            return run_inputs.settled(self.data, job, sources)
        return self._feeds_settled(sources.get('completed_feeds'))

    def _collect_segment(self, workbench, job, store, state, limits, previous_cost, started, *, name, want):
        return asyncio.run(self._collect_into(workbench, job, store, state, limits, previous_cost, started,
                                              name=name, want=want))

    async def _collect_into(self, workbench, job, store, state, limits, previous_cost, started, *, name, want,
                            batches=None, save_batch=None, settled=None):
        """Use the same collector and cumulative checkpoints for both job types."""
        from ..checks import engine as proxytool
        from proxy_workbench.base.feed_cursor import CompletedFeeds
        saved = previous_cost.get('completed_feeds') if self.collect is None else None
        completed_feeds = CompletedFeeds(saved if isinstance(saved, list) else ())
        inputs = job.scope.filters.get('local_inputs', ())
        if inputs:
            from . import run_inputs
            completed_inputs = dict(previous_cost.get('completed_inputs') or {})
            input_prefix = run_inputs.saved_prefix(previous_cost, len(inputs), staged=True)

        def with_feeds(counters, *, live=False):
            # Intermediate writes can append in completion order. The
            # terminal record uses the same canonical order as before.
            if inputs:
                result = dict(counters, completed_inputs=completed_inputs.copy(),
                              inputs_done=len(completed_inputs), inputs_total=len(inputs))
                if input_prefix:
                    result['input_prefix'] = input_prefix.copy()
                return result
            if not completed_feeds:
                return counters
            feeds = completed_feeds.checkpoint() if live else sorted(completed_feeds)
            return dict(counters, completed_feeds=feeds)

        def save_cost(counters):
            # Keep the segment separately for normal completion or a
            # control action. The journal always holds cumulative costs.
            state.update(counters)
            counters['queue_seq'] = store.last_seq(job.id)
            _account_segment(counters, previous_cost, started, limits, collecting=True)
            save_batch(with_feeds(counters, live=True))

        deadline_expired = False
        if _budget_spent(limits) or limits.get('max_items') == 0:
            # A stream may already have verified this exact checkpoint just
            # before calling us. Never retain that answer across a yield.
            if settled is None:
                settled = (run_inputs.settled(self.data, job, previous_cost) if inputs
                           else self._feeds_settled(completed_feeds))
            if not settled:
                state.update(state='partial', stop_reason='E_LIMIT_BUDGET')
            size = workbench.conn.execute('SELECT count(*) FROM membership WHERE collection_id=?',
                                          (job.scope.collection_id,)).fetchone()[0]
            state.update(collection_size=size, collection_before=size)
            for field in ('sources_total', 'sources_done'):
                if type(previous_cost.get(field)) is int:
                    state[field] = previous_cost[field]
            if want:
                state.update(requested=want, goal_met=size >= want)
                if size >= want:
                    state.update(state='complete', stop_reason='want_reached')
                elif settled:
                    # Every list was read: the same outcome as without a restart.
                    state.update(state='partial', stop_reason='want_short_endpoint')
        else:
            def sources():
                if inputs:
                    return []
                plans = proxytool.resolve_collect_sources(SimpleNamespace(data=self.data, sources=None,
                                                                           no_sources=False))
                if job.kind == 'run' and job.scope.filters.get('prioritize_sources'):
                    from ..sources import desk as sourcedesk
                    profile, revision, config = resolve_profile(workbench, job.scope.profile_id,
                                                                job.scope.profile_revision, active=True)
                    return sourcedesk.prioritize_sources(workbench.conn, plans, collection_id=job.collection_id,
                                                         profile_id=profile, profile_revision=revision,
                                                         min_success=_saved_min_success(config))
                return plans

            denylist = proxytool.load_local_denylist(self.data)
            kwargs = {'quiet': True, 'denylist': denylist}
            if inputs:
                kwargs.update(_completed_inputs=completed_inputs, origin='import', allow_private_endpoints=inputs[0][3],
                              _open_input=lambda item: run_inputs.open_input(workbench.data, item))
                kwargs['_verify_completed'] = lambda item, rules, proof: run_inputs.matches_completed(
                    workbench.data, item, rules, proof)
                kwargs['_input_prefix'] = input_prefix
            if self.collect is None or inputs:
                kwargs['on_checkpoint'] = save_cost
                kwargs['_completed_feeds'] = completed_feeds
                if batches is not None:
                    kwargs['_batches'] = batches

                    def keep_completed_page():
                        # A pause during HTTP cleanup can follow EOF. A
                        # terminal stop must not add a late queue entry.
                        if batches.stopped or (batches.deadline is not None and time.monotonic() >= batches.deadline):
                            return False
                        return store.job(job.id).state in ('running', 'paused')

                    kwargs['_keep_completed_page'] = keep_completed_page
            for key in ('max_requests', 'max_bytes', 'max_items'):
                if limits.get(key) is not None:
                    kwargs[key] = int(limits[key])

            async def collect_once():
                nonlocal deadline_expired
                deadline = asyncio.timeout(limits.get('max_seconds'))
                try:
                    async with deadline:
                        return await proxytool.collect_to_size(
                            workbench.conn, job.scope.collection_id, sources, inputs or [],
                            want=want, collector=None if inputs else self.collect, **kwargs)
                except TimeoutError:
                    if not deadline.expired():
                        raise
                    deadline_expired = True
                    state.update(state='partial', stop_reason='DEADLINE_EXCEEDED')
                    return None
            if batches is None:
                with _batch_checkpoints(workbench.conn, store, job.id, name) as save_batch:
                    result = await self._controlled(workbench, job, collect_once())
            else:
                try:
                    result = await collect_once()
                finally:
                    batches.collect_cost = None
            if result is not None:
                state.update({key: result[key] for key in ('raw_rows', 'blocked', 'sources_total',
                              'collection_before', 'collection_size', 'added', 'requested', 'goal_met')
                              if key in result})
                state['sources_done'] = 0 if inputs else len(result.get('sources') or ())
                spent = result.get('budget') or {}
                state['requests'] = spent.get('requests', sum(item.get('attempts', 0)
                                                              for item in result.get('sources', ())))
                state['bytes'] = spent.get('bytes', sum(item.get('bytes', 0)
                                                        for item in result.get('sources', ())))
                if result.get('budget_exhausted'):
                    state.update(state='partial', stop_reason='E_LIMIT_BUDGET')
                elif result.get('sources') and all(item.get('error') for item in result['sources']):
                    state['state'] = 'partial'
                if want:
                    if result['goal_met']:
                        state.update(state='complete', stop_reason='want_reached')
                    else:
                        state.update(state='partial', stop_reason='want_short_endpoint')
        _account_segment(state, previous_cost, started, limits, collecting=True)
        # On a coarse clock asyncio may expire one tick early. A terminal
        # deadline cannot grant those milliseconds back on a later resume.
        if deadline_expired and limits.get('max_seconds') is not None:
            ceiling = previous_cost.get('seconds', 0) + limits['max_seconds']
            state['seconds'] = max(state['seconds'], ceiling)
            state.setdefault('budget_remaining', {})['seconds'] = 0
        return with_feeds(state)

    def _prepare_run(self, workbench, job, store, limits, started):
        """Collect under its own transport limits, sharing only the job deadline."""
        import sqlite3
        from ..checks import engine as proxytool
        if not workbench.conn.execute('SELECT 1 FROM collections WHERE id=? AND archived_at IS NULL',
                                      (job.collection_id,)).fetchone():
            raise jobs.Validation('collection is unavailable')
        saved = (store.checkpoint(job.id, 'collection') or {}).get('state') or {}
        if not saved.get('queue_ready'):
            budget = dict(job.scope.filters.get('collect_budget') or {})
            budget['max_seconds'] = limits.get('max_seconds')
            for field in ('requests', 'bytes', 'seconds', 'items'):
                key = 'max_' + field
                if budget.get(key) is not None:
                    spent = saved.get('added' if field == 'items' else field, 0)
                    budget[key] = max(0, budget[key] - spent)
            if job.scope.filters.get('no_sources'):
                # Seal the same queue as a combined run without even resolving feeds.
                size = _stored_collection_size(workbench.conn, job.collection_id)
                saved = dict(state='complete', requests=0, bytes=0, seconds=0.0, raw_rows=0,
                             blocked=0, added=0, sources_total=0, sources_done=0,
                             collection_before=size, collection_size=size)
            else:
                saved = self._collect_segment(workbench, job, store, {}, budget, saved, started,
                                              name='collection', want=0)

            def select_items():
                if not workbench.conn.execute('SELECT 1 FROM collections WHERE id=? AND archived_at IS NULL',
                                              (job.collection_id,)).fetchone():
                    raise jobs.Validation('collection is unavailable')
                return proxytool.collection_queue(workbench.conn, job.collection_id, limit=limits.get('max_items'),
                                                  protocol=job.scope.filters.get('protocol', 'all'))

            handoff = time.monotonic()
            try:
                if saved.get('stop_reason') == 'DEADLINE_EXCEEDED':
                    limits['max_seconds'] = 0
                elif budget['max_seconds'] != 0:
                    saved = store.freeze_run_queue(job.id, saved, select_items) or saved
                if not saved.get('queue_ready'):
                    store.save_checkpoint(job.id, 'collection', saved, emit=False)
            except sqlite3.Error as exc:
                # The queue and queue_ready share one transaction. Keep the
                # earlier collection commits and charge time spent sealing it.
                workbench.conn.rollback()
                elapsed = time.monotonic() - handoff
                saved['seconds'] += elapsed
                balance = saved.get('budget_remaining', {})
                if 'seconds' in balance:
                    balance['seconds'] = max(0, balance['seconds'] - elapsed)
                raise _LostCheckpoint('collection', saved) from exc
        if limits.get('max_seconds') is not None:
            limits['max_seconds'] = max(0, limits['max_seconds'] - saved.get('seconds', 0))
        return collection_summary(saved)

    def _execute(self, workbench, job):
        from proxy_workbench.web.api import server as api
        from ..checks import engine as proxytool
        from . import schedule as scheduler
        store = workbench.jobs()
        if store.job(job.id).state != 'queued':
            return {'job_id': job.id, 'state': store.job(job.id).state}
        filters, limits = dict(job.scope.filters), dict(job.scope.budgets)
        sample = job.kind == 'check' and filters.get('source_sample') is True
        private_find = job.kind in ('run', 'recheck') and (
            filters.get('desktop_find') is True or bool(filters.get('find_request')))
        if job.cli_owned:
            # Older clients could queue a CLI batch. The API execution
            # checkpoint excludes costs recorded in the CLI run journal.
            paused = store.pause(job.id, reason_code=jobs.CODE_INTERRUPTED)
            return {'job_id': job.id, 'state': paused.state, 'reason': 'cli_run'}
        if 'region' in filters:
            from ..sources.collection_find import dispatch_regional
            return dispatch_regional(self, workbench, job)
        if job.kind == 'recheck' and filters.get('interactive_recheck'):
            # Signed GUI selections run synchronously under the writer lock.
            # A recovered or retried job has no live proof of that selection.
            stopped = store.cancel(job.id, reason_code='E_CONFLICT_REVISION')
            return {'job_id': job.id, 'state': stopped.state}
        search_pause = job.kind == 'run' and store.has_search_pause(job.id)
        try:
            execution = store.checkpoint(job.id, 'execution')
        except (ValueError, TypeError, RecursionError):
            if not search_pause:
                raise
            execution = None  # The receipt below still requires an intact recorded balance.
        previous_cost = (execution or {}).get('state') or {}
        stored_check = (job.kind == 'run' and filters.get('no_sources') is True
                        and filters.get('reuse_fresh') is False and not job.cli_owned)
        search = (job.private_search and filters.get('no_sources') is True
                  and filters.get('reuse_fresh') is True and not filters.get('require_robots'))
        ordinary = (job.kind in ('check', 'recheck') or stored_check) and not private_find
        protected = ((ordinary or search) and not sample
                     and job.collection_id not in (db.PUBLIC_COLLECTION_ID, db.LEGACY_COLLECTION_ID)
                     and 'schedule_id' not in filters and self.scan is None)
        recovery = None
        continuing = search_pause or 'interruption' in previous_cost
        if continuing:
            from ..health import outage_retry
            # A resume can also arrive from the general Jobs view or API.
            # Recheck the delay and pinned inputs before changing any costs.
            if (not protected or search_pause and not search
                    or not outage_retry.resume_ready(workbench, job, previous_cost)):
                paused = store.pause(job.id, reason_code=jobs.CODE_INTERRUPTED)
                return {'job_id': job.id, 'state': paused.state}
        interleaved = (job.kind == 'run' and not filters.get('no_sources')
                       and filters.get('check_as_collected') is True)
        if interleaved:
            from .run_stream import restore_costs
            # Both clocks start together. The producer may have saved a
            # newer timestamp while the checker was waiting for candidates.
            source_cost = (store.checkpoint(job.id, 'collection') or {}).get('state') or {}
            previous_cost['seconds'] = max(previous_cost.get('seconds', 0), source_cost.get('seconds', 0))
        checking = job.kind in _CHECK_KINDS
        # A pause can win the state transition after the server has already
        # requested a delay. A fresh worker must honor it before collection,
        # profile activation, queue submission or any transport work.
        deferred = {}
        if checking and not interleaved and previous_cost and not continuing:
            deferred = service_stop(previous_cost, now=workbench.clock(), started=job.created_at)
        collecting = job.kind in ('collect', 'source')
        if collecting and limits.get('max_items') is not None:
            limits['max_items'] = max(0, limits['max_items'] - previous_cost.get('added', 0))
        if checking:
            # CLI and legacy jobs may have recorded the deadline under
            # another name. Resolve it before charging the previous run.
            limits['max_seconds'] = _minimum(limits.get('max_seconds'), limits.get('deadline_s'),
                                             limits.get('timeout_s'))
        for field in ('requests', 'bytes', 'seconds'):
            key = 'max_' + field
            if limits.get(key) is not None:
                limits[key] = max(0, limits[key] - previous_cost.get(field, 0))
        state, started = {}, time.monotonic()
        failure_detail = None
        checkpoint = None
        collected = None
        quarantine = {}
        ready = True

        def private_queue_complete(saved, request_cap):
            # The transport gate closes at the ceiling even when it refused
            # no work. Only a fixed private queue with its own committed
            # verdict for every item can settle that stop as complete.
            if (job.kind not in ('check', 'recheck') or private_find or filters.get('want')
                    or filters.get('reuse_fresh') or 'schedule_id' in filters
                    or (sample and not filters.get('outage_parent'))):
                return False
            if (type(request_cap) is not int or request_cap <= 0 or saved.get('requests') != request_cap
                    or saved.get('active_requests') != 0 or saved.get('incomplete_probes')
                    or saved.get('job_item_failures') or saved.get('error')):
                return False
            from . import run_inputs
            return (run_inputs.private(workbench.conn, job.collection_id)
                    and self._all_checks_saved(job, workbench.conn, saved, limits))

        def save_cost(counters):
            counters.update(quarantine)
            if recovery:
                recovery.capture(counters)
            if named is None:
                counters['min_success'] = minimum
            counters['queue_seq'] = store.last_seq(job.id)
            _account_segment(counters, previous_cost, started, limits)
            save_batch(counters)

        try:
            if not checking and job.kind not in ('collect', 'source', 'pool_refill', 'export'):
                raise jobs.Validation('unsupported queued job kind: ' + job.kind)
            stage = scheduler.SOURCE if job.kind in ('collect', 'source') else scheduler.PROBE
            stages = filters.get('stages')
            if stages is not None and stage not in stages and job.kind != 'export':
                raise jobs.Validation('the scheduled power policy does not allow this work')
            schedule_id = filters.get('schedule_id')
            if schedule_id:
                schedule_engine = scheduler.Scheduler(workbench.schedules(), clock=workbench.clock)
                spec = schedule_engine.get(schedule_id)
                if spec is None:
                    raise jobs.Validation('the schedule was removed before execution')
                if schedule_engine.blocked_by(schedule_id) is not None:
                    store.cancel(job.id, reason_code='E_SCHEDULE_PAUSED')
                    self._record_schedule(workbench, store.job(job.id), {})
                    return {'job_id': job.id, 'state': 'cancelled', 'reason': 'schedule_paused'}
                ledger = schedule_engine.ledger(schedule_id)
                snapshot = ledger.snapshot()
                for field in ('requests', 'bytes', 'seconds'):
                    view = getattr(snapshot, field)
                    if view.limit is not None:
                        limits['max_' + field] = _minimum(limits.get('max_' + field), view.remaining)
                if _budget_spent(limits):
                    store.cancel(job.id, reason_code='E_LIMIT_BUDGET')
                    self._record_schedule(workbench, store.job(job.id), {})
                    return {'job_id': job.id, 'state': 'cancelled', 'reason': 'schedule_budget'}
                workbench.schedules().save_state(schedule_id, schedule_engine.state(schedule_id))
            store.start(job.id)
            store.heartbeat(job.id, runner='durable')
            # Keep zero transport limits. RunStream can replay committed
            # observations, seal and publish without opening either transport.
            finish_only = (interleaved and _budget_spent(limits)
                           and self._can_finish_stream(job, workbench.conn, source_cost, previous_cost, limits))
            if checking and not deferred and (finish_only or not _budget_spent(limits)):
                if sample:
                    _check_sample_queue(workbench.conn, job)
                if private_find:
                    check_desktop_queue(workbench.conn, job)
                    if filters.get('find_parent') is not None:
                        from ..own.search.advance import require_handoff
                        require_handoff(store, job, previous_cost)
                    if filters.get("desktop_queue") is True:
                        from ..sources.collection_find import dispatch_goal
                        filters["want"] = dispatch_goal(workbench, job)
                        limits["workers"] = min(limits["workers"], filters["want"])
                    frozen = (store.checkpoint(job.id, 'collection') or {}).get('state') or {}
                    if job.kind == 'run' and frozen.get('queue_ready') is not True:
                        raise jobs.Validation('private search queue unavailable')
                active = sample or private_find or job.kind == 'run' or bool(filters.get('local_inputs'))
                profile, revision, raw = resolve_profile(workbench, job.scope.profile_id,
                                                         job.scope.profile_revision, active=active)
                governed = filters.get('require_robots') is True
                if filters.get('local_inputs'):
                    from . import run_inputs
                    if job.kind not in ('run', 'recheck') or not run_inputs.private(workbench.conn, job.collection_id):
                        raise jobs.Validation('private input collection unavailable')
                if (sample or private_find or governed or filters.get('local_inputs')) and (
                        profile != job.profile_id or revision != job.profile_revision
                        or _sample_profile_digest(raw) != job.scope.profile_digest):
                    raise jobs.Validation('sample profile changed')
                if governed:
                    # Re-evaluate the owner's current file on dispatch and resume.
                    # Never carry a stale permission over a pause in the queue.
                    from proxy_workbench.web.api import v1 as apiv1
                    from proxy_workbench.integrations.mcp import robots as mcp_robots
                    if job.kind != 'run' or filters.get('no_sources') is not True:
                        raise jobs.Validation('invalid policy scope')
                    try:
                        approval = mcp_robots.require_search if private_find else mcp_robots.require
                        policy_digest = approval(workbench.data, job.collection_id, profile, revision, raw)
                        if policy_digest != filters.get('robots_digest'):
                            raise jobs.Validation('local robots policy changed')
                    except apiv1.ApiError:
                        raise jobs.Validation('local robots policy refused') from None
                config, named, groups = _scan_config(workbench, raw)
                if (schedule_id and 'quarantine_skipped' in filters and job.collection_id == db.PUBLIC_COLLECTION_ID
                        and job.kind in ('check', 'recheck', 'pool_recheck')):
                    ready, quarantine = _scheduled_queue(workbench, job, config, previous_cost)
                    state.update(quarantine)
                if job.kind == 'run' and not interleaved:
                    collected = self._prepare_run(workbench, job, store, limits, started)
                    current = store.job(job.id)
                    if current.state != 'running':
                        return {'job_id': job.id, 'state': current.state, 'result': {'collect': collected}}
                    started = time.monotonic()
                if named is not None:
                    # The schedule and job limits already describe the
                    # remaining allowance. Charge prior work only against
                    # the newly loaded profile limits before taking the min.
                    for field, cap in (('requests', named.budget.max_probes),
                                       ('seconds', named.budget.max_duration_s)):
                        if cap is not None:
                            key = 'max_' + field
                            limits[key] = _minimum(limits.get(key), max(0, cap - previous_cost.get(field, 0)))
                if interleaved and execution is not None:
                    restore_costs(previous_cost, limits)
            if collecting:
                checkpoint = self._collect_segment(workbench, job, store, state, limits, previous_cost, started,
                                                   name='execution', want=int(filters.get('want') or 0))
            elif deferred:
                # The queue can lose members while paused. Use the actual
                # queue counts and keep the original charges exactly once.
                progress = store.queue_progress(job)
                state.update(previous_cost)
                state.update(deferred, state='partial', checked=progress['finished'],
                             pending=progress['unfinished'], scope_candidates=progress['total'])
                checkpoint = state
            elif not ready:
                # No measurement, no export, and no new budget charge. Preserve
                # any work already committed before a pause or interruption.
                reason = 'E_PUBLIC_QUARANTINE' if quarantine['quarantine_skipped'] else 'E_STATE_NO_OBSERVATION'
                state.update({key: previous_cost.get(key, 0) for key in
                              ('checked', 'passed', 'requests', 'bytes', 'seconds')})
                state.update(state='partial', stop_reason=reason, scope_candidates=state['checked'], pending=0)
                checkpoint = state
            elif _budget_spent(limits) and not finish_only:
                state.update(state='partial', stop_reason='E_LIMIT_BUDGET')
                if interleaved:
                    state.update(service_stop(previous_cost, now=workbench.clock(), started=job.created_at))
                if collected is not None and limits.get('max_seconds') == 0:
                    state['stop_reason'] = 'DEADLINE_EXCEEDED'
                if checking:
                    # There is no new scan to recreate the counters. Do
                    # not copy the costs that will be accumulated below.
                    for field in ('scope_candidates', 'checked', 'pending', 'passed', 'found',
                                  'endpoints', 'unique_ips', 'exit_ips', 'local_denied', 'rate'):
                        if type(previous_cost.get(field)) is int:
                            state[field] = previous_cost[field]
                    if type(previous_cost.get('min_success')) in (int, float):
                        state['min_success'] = previous_cost['min_success']
                    # A pause can land between the last batch commit and
                    # the terminal event. Settle it without starting a scan.
                    if limits.get('max_requests') == 0 and private_queue_complete(
                            previous_cost, job.scope.budgets.get('max_requests')):
                        state.update(state='complete', stop_reason='complete', active_requests=0)
                    if interleaved and source_cost:
                        # The last allowed check can be interrupted while
                        # another list commits. Recover and seal the same
                        # queue as a normal stop, without either transport.
                        if not source_cost.get('queue_ready'):
                            import sqlite3
                            try:
                                # A committed list may have arrived after the last check.
                                # As on a live restart, exclude the journal before sorting
                                # and limit only new members. Admission rechecks the cap.
                                slots = limits.get('max_items')
                                if type(slots) is int:
                                    queued = workbench.conn.execute(
                                        'SELECT count(*) FROM job_item WHERE job_id=?', (job.id,)).fetchone()[0]
                                    slots = max(0, slots - queued)
                                members = proxytool.collection_queue(
                                    workbench.conn, job.collection_id, protocol=filters.get('protocol', 'all'),
                                    exclude_job_id=job.id, limit=slots)
                                store.append_run_batch(job.id, members, seal=True)
                            except sqlite3.Error as exc:
                                usage = dict(requests=0, bytes=0, seconds=0)
                                usage.update(previous_cost)
                                raise _LostCheckpoint('execution', usage) from exc
                        progress = store.queue_progress(job)
                        state.update(checked=progress['finished'], pending=progress['unfinished'],
                                     scope_candidates=progress['total'])
            elif job.kind == 'pool_refill':
                pool_id = filters.get('pool_id')
                if not pool_id:
                    raise jobs.Validation('pool_refill requires filters.pool_id')
                result = workbench.pool_refill(pool_id, api.pool_candidate_source(workbench.conn),
                                               budget=limits.get('max_requests'))
                state.update(result.to_dict() if hasattr(result, 'to_dict') else {'served': result.served})
            elif job.kind == 'export':
                profile, revision, raw = resolve_profile(workbench, job.scope.profile_id,
                                                         job.scope.profile_revision)
                state.update(proxytool.export(workbench.conn, profile, self.data / 'exports',
                                              min_success=_saved_min_success(raw),
                                              denylist=proxytool.load_local_denylist(self.data),
                                              collection_id=job.scope.collection_id,
                                              profile_revision=revision,
                                              _sample_spans=self._sample_spans,
                                              active_profile_path=self.data / 'last-profile.txt'))
                from ..export import post_export
                extra = post_export.after_scheduled_export(
                    self.data, schedule_id=filters.get('schedule_id'),
                    export_dir=self.data / 'exports', result=state,
                )
                if extra:
                    state.update(extra)
            else:
                minimum = _saved_min_success(raw) if named is None else 0.0
                if job.kind == 'quick_test':
                    config = dict(config, attempts=1)
                if stages is not None:
                    if scheduler.SPEEDTEST not in stages:
                        config.pop('speedtest', None)
                    if scheduler.JUDGE not in stages:
                        config.pop('anonymity', None)
                probe = proxytool.check_proxy
                if named is not None:
                    async def named_probe(proxy, config, rate, own_ips=None):
                        row = await proxytool.check_proxy(proxy, config, rate, own_ips)
                        if row.get('error') == 'TLS_CERT_FORGED':
                            row['is_working'] = False
                            row['code'] = 'TLS_CERT_FORGED'
                            row['stage'] = 'tls'
                            return row
                        evidence = _service_evidence(named, groups, row['samples'])
                        from ..checks import profiles
                        decision = profiles.evaluate(named, evidence)
                        row['profile_verdict'] = decision
                        row['min_target_reliability'] = 1.0 if decision['pass'] else 0.0
                        if row.get('is_working') != decision['pass']:
                            # The profile can allow a missing optional service
                            # or reject a slow one despite HTTP successes.
                            mode, _ = rate.plan_for(config)
                            outcome = proxytool.plan_outcome_of(proxy, config, mode, row['samples'],
                                                                minimums=rate.minimums, passed=decision['pass'],
                                                                timed_rules=rate.timed_rules)
                            proxytool._stamp_evidence(row, outcome)
                        return row
                    named_probe._uses_http_checker = True
                    probe = named_probe
                scanner = self.scan or proxytool.scan
                # Read the current rules at execution, including after a
                # pause or retry. Keep one snapshot for the job and its export.
                denylist = proxytool.load_local_denylist(self.data)
                kwargs = dict(profile_id=profile, profile_revision=revision,
                              denylist=denylist,
                              collection_id=job.scope.collection_id, job_id=job.id, job_store=store,
                              # A submitted job freezes the items it promises
                              # to measure. Completed items are excluded by the
                              # engine's job scope when this same job resumes.
                              recheck=not (job.kind in ('check', 'run') and
                                           filters.get('reuse_fresh', job.kind == 'run')),
                              min_success=minimum,
                              protocol=filters.get('protocol', 'all'),
                              want=int(filters.get('want') or 0),
                              deadline_s=limits.get('max_seconds'),
                              max_requests=limits.get('max_requests'), max_bytes=limits.get('max_bytes'),
                              workers=int(limits.get('workers') or 128), probe=probe,
                              progress=False, run_state=state)
                if private_find and governed:
                    kwargs['site_guard'] = mcp_robots.SearchGuard(workbench.data, job, raw)
                if private_find or governed or limits.get('max_requests') is not None:
                    kwargs['check_certificates'] = False
                if previous_cost:
                    kwargs['include_finished'] = True
                if quarantine.get('quarantine_skipped'):
                    kwargs['_scheduled_quarantine'] = True
                if named is not None:
                    kwargs['service_limits'] = _service_limits(named, groups)
                if 'rate' in limits:
                    kwargs['rate'] = limits['rate']
                if 'max_per_host' in filters:
                    kwargs['max_per_host'] = int(filters['max_per_host'])
                if 'min_host_interval_s' in filters:
                    kwargs['min_host_interval_s'] = float(filters['min_host_interval_s'])
                if 'count_what' in filters:
                    kwargs['count_what'] = filters['count_what']
                if 'cancel_on_goal' in filters:
                    kwargs['cancel_on_goal'] = filters['cancel_on_goal']
                if self.scan is None:
                    kwargs['on_checkpoint'] = save_cost
                    kwargs['provider_of'] = proxytool.local_provider_resolver(self.data)
                if protected and named is None:
                    from ..health import outage_retry, pause as target_health_pause
                    if continuing or target_health_pause.enabled(self.data):
                        try:
                            recovery = outage_retry.protected_run(workbench, job, config, kwargs, previous_cost)
                            kwargs['_recovery_run'] = recovery
                        except outage_retry.RetryError as exc:
                            if continuing or search and exc.code == 'changed':
                                raise jobs.Validation('interrupted check changed') from None
                if interleaved:
                    from .run_stream import RunStream
                    stream = RunStream(self, workbench, job, store, limits, started, scanner, config, kwargs,
                                       finish_only=finish_only)
                    save_batch = stream.save_check
                    collected = stream.execute()
                    if store.job(job.id).state != 'running':
                        return dict(job_id=job.id, state=store.job(job.id).state, result={'collect': collected})
                else:
                    with _batch_checkpoints(workbench.conn, store, job.id, 'execution') as save_batch:
                        asyncio.run(self._controlled(workbench, job, scanner(workbench.conn, config, **kwargs)))
                    if (state.get('stop_reason') == 'E_LIMIT_BUDGET'
                            and private_queue_complete(state, limits.get('max_requests'))):
                        state.update(state='complete', stop_reason='complete')
                    # Here the staged inputs were verified and the queue sealed
                    # before scanning. Keep a real shortfall or a service hold,
                    # even if it coincides with the last allowed request.
                    if (collected and filters.get('local_inputs') and not filters.get('want')
                            and state.get('stop_reason') == 'E_LIMIT_BUDGET'
                            and collected.get('state') != 'partial'
                            and collected.get('inputs_done') == len(filters['local_inputs'])
                            and self._all_checks_saved(job, workbench.conn, state, limits)):
                        state.update(state='complete', stop_reason='complete')
                if private_find and governed and kwargs['site_guard'].refused:
                    raise jobs.Validation('private search stopped by site policy')
                if named is None:
                    state['min_success'] = minimum
                if (collected and collected.get('state') == 'partial'
                        and state.get('scope_candidates') == 0 and state.get('state') == 'complete'):
                    # A failed first collection must not publish an empty
                    # replacement for the last usable generation.
                    state.update(state='partial', stop_reason=collected.get('stop_reason', 'E_STATE_NO_OBSERVATION'))
                if state.get('store_failures'):
                    state.update(state='partial', stop_reason='E_DATA_WRITE')
                if recovery:
                    recovery.capture(state)
                current = store.job(job.id)
                # An automation checking stored members must not replace the
                # active gateway export or switch the operator's last profile.
                if (current.state == 'running' and not sample and not filters.get('local_inputs')
                        and not (job.kind == 'run' and filters.get('no_sources'))):
                    proxytool.export(workbench.conn, profile, self.data / 'exports',
                                     denylist=denylist, min_success=minimum,
                                     protocol=kwargs['protocol'],
                                     collection_id=job.scope.collection_id, profile_revision=revision,
                                     _sample_spans=self._sample_spans,
                                     run_state=state, diagnostic=state.get('state') != 'complete',
                                     active_profile_path=self.data / 'last-profile.txt')
        except _LostCheckpoint as failure:
            current, saved = _pause_lost_batch(workbench.conn, store, job, failure)
            self._record_schedule(workbench, current, saved)
            return {'job_id': job.id, 'state': current.state, 'result': {'error': 'E_DATA_WRITE'}}
        except jobs.Busy:
            raise
        except Exception as exc:
            workbench.conn.rollback()
            failure_detail = type(exc).__name__
            state['error'] = getattr(exc, 'code', None) or jobs.CODE_INTERRUPTED
        if checkpoint is None:
            budget = limits if (checking or collecting) and not failure_detail else None
            _account_segment(state, previous_cost, started, budget, collecting=collecting)
            checkpoint = state
        if job.kind == 'export':
            # The full report includes nested credential policies, target
            # metadata and local paths. Only progress belongs in the journal.
            checkpoint = {key: state[key] for key in (
                'state', 'stop_reason', 'error', 'generation', 'kind', 'checked',
                'scope_candidates', 'passed', 'exported', 'requests', 'bytes', 'seconds'
            ) if key in state}
        try:
            pause = (recovery and not failure_detail and checkpoint.get('pending')
                     and checkpoint.get('stop_reason') in target_health_pause.STOPS and not recovery.limited
                     and (not recovery.goal or checkpoint['found'] < recovery.goal)
                     and all(n > 0 for n in checkpoint.get('budget_remaining', {}).values()))
            record_search = recovery and search and 'interruption' in checkpoint and not failure_detail
            if pause or record_search:
                with store._write():
                    if pause and store.job(job.id).state == 'running':
                        store.pause(job.id, reason_code=checkpoint['stop_reason'])
                    current = store.record_execution(job.id, checkpoint)
                    if record_search:
                        outage_retry.save_search_receipt(store, job, checkpoint)
            else:
                current = store.record_execution(job.id, checkpoint, failure_detail=failure_detail)
        except jobs.Validation:
            # The terminal event was rolled back with the rejected metadata.
            # Keep only numeric costs and a public error, never the payload.
            state = {key: state[key] for key in ('requests', 'bytes', 'seconds')}
            state['error'] = jobs.Validation.code
            current = store.record_execution(job.id, state, failure_detail='Validation')
        self._record_schedule(workbench, current, state)
        if collected is not None:
            state['collect'] = collected
        return {'job_id': job.id, 'state': current.state, 'result': state}

    def _record_schedule(self, workbench, job, result):
        filters = job.scope.filters
        run_id, schedule_id = filters.get('schedule_run_id'), filters.get('schedule_id')
        if not run_id or not schedule_id:
            return
        store = workbench.schedules()
        record = workbench.conn.execute('SELECT counters_json FROM schedule_run WHERE id=?',
                                        (run_id,)).fetchone()
        if record is None:
            return
        previous = json.loads(record[0] or '{}')
        usage = previous.get('usage') or {}
        state = store.load_state(schedule_id)
        if state is not None:
            for field in ('requests', 'bytes', 'seconds'):
                delta = max(0, result.get(field, 0) - usage.get(field, 0))
                setattr(state.counters, field, getattr(state.counters, field) + delta)
            store.save_state(schedule_id, state)
        payload = {**previous, 'job_id': job.id, 'usage': {key: result.get(key, 0)
                                                         for key in ('requests', 'bytes', 'seconds')}}
        if 'quarantine_skipped' in filters:
            for key in ('quarantine_skipped', 'quarantine_until'):
                payload[key] = result.get(key, filters.get(key))
            if result.get('stop_reason') in ('E_PUBLIC_QUARANTINE', 'E_STATE_NO_OBSERVATION'):
                payload['stop_reason'] = result['stop_reason']
        workbench.conn.execute('UPDATE schedule_run SET state=?, finished_at=?, counters_json=? WHERE id=?',
                               (job.state, workbench.clock() if job.terminal else None,
                                json.dumps(payload, sort_keys=True), run_id))
        workbench.conn.commit()


_RUNNERS = {}
_RUNNERS_LOCK = threading.Lock()


def notify_queued(db_path, job):
    """Wake an existing local consumer after the submitter commits the job."""
    if job.state != 'queued':
        return
    target = Path(db_path).resolve()
    with _RUNNERS_LOCK:
        runner = _RUNNERS.get(target)
    if runner is not None:
        runner._wake.set()


def runner_for(data, *, db_path=None):
    target = (Path(db_path) if db_path else Path(data) / db.DB_FILENAME).resolve()
    with _RUNNERS_LOCK:
        if target not in _RUNNERS:
            _RUNNERS[target] = JobRunner(data, db_path=target)
        return _RUNNERS[target]

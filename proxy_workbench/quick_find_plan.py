"""A private pointer to an immutable quick-find job and its durable attempt ledger."""
from __future__ import annotations

import asyncio
import hashlib
import heapq
import hmac
from itertools import groupby
import json
import math
import os
import re
import stat
import time
from types import SimpleNamespace

from . import db, geoip, jobrunner, jobs, maintenance, overlap, pipeline, proxytool as engine
from . import private_matches, quick_find
from .http_outcomes import service_stop
from .i18n import tr
from .redirect_compare import write_new_file
from .source_assessment import Refusal, _local


def _encoded(value):
    return json.dumps(value, allow_nan=False, sort_keys=True, separators=(',', ':')) + '\n'


def _digest(value):
    return hashlib.sha256(_encoded(value).encode()).hexdigest()


def _load(path):
    before = path.lstat()
    if (not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or before.st_size > 1024
            or (os.name == 'posix' and (before.st_uid != os.getuid() or before.st_mode & 0o077))):
        raise Refusal('unsafe_plan_file')
    with os.fdopen(os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) |
                           getattr(os, 'O_NONBLOCK', 0)), 'rb') as handle:
        if not os.path.samestat(before, os.fstat(handle.fileno())):
            raise Refusal('plan_changed')
        raw = handle.read(1025)
    try:
        record = json.loads(raw)
        if (type(record) is not dict or set(record) != {'schema', 'job', 'digest', 'binding'}
                or record['schema'] != 'quick-find/1' or _encoded(record).encode() != raw
                or not re.fullmatch(r'job-[0-9a-f]{16}', record['job'])
                or any(not re.fullmatch('[0-9a-f]{64}', record[k]) for k in ('digest', 'binding'))):
            raise Refusal('invalid_plan')
    except (ValueError, TypeError, RecursionError):
        raise Refusal('invalid_plan') from None
    return record


def _policy(wb, job, *, desktop=False):
    return next(_policies(wb, [job], desktop=desktop))


def _policies(wb, queues, *, desktop=False):
    """Load one active policy for queues with the same verified scope in this transaction."""
    job = queues[0]
    flags = job.scope.filters
    owner = (flags.get('desktop_find') is True and flags.get('desktop_queue') is True and not job.cli_owned
             if desktop else flags.get('cli_run') == 'quick-find-v1' and flags.get('quick_find_plan') == 1)
    if (not owner or flags.get('no_sources') is not True
            or not wb.conn.execute("SELECT 1 FROM collections WHERE id=? AND kind='private' AND archived_at IS NULL",
                                   (job.collection_id,)).fetchone()):
        raise Refusal('plan_scope_changed')
    for queue in queues:
        if (queue.scope is not job.scope or queue.kind != 'run' or queue.collection_id != queue.scope.collection_id
                or (queue.profile_id, queue.profile_revision) != (queue.scope.profile_id, queue.scope.profile_revision)):
            raise Refusal('plan_scope_changed')
    profile, revision, raw = jobrunner.resolve_profile(wb, job.profile_id, job.profile_revision, active=True)
    if ((profile, revision) != (job.profile_id, job.profile_revision)
            or jobrunner._sample_profile_digest(raw) != job.scope.profile_digest):
        raise Refusal('plan_profile_changed')
    config, spec, groups = jobrunner._scan_config(wb, raw)
    minimum = jobrunner._saved_min_success(raw) if spec is None else 0.0
    denylist = engine.load_local_denylist(wb.data)
    engine._require_readable_denylist(denylist)
    countries = flags['countries']
    geo = geoip.CountryDB.load_optional(geoip.default_path(wb.data)) if countries else None
    file = wb.data / db.DB_FILENAME
    identity = file.stat()
    prefix = [str(file.resolve()), identity.st_dev, identity.st_ino, config]
    # One ordered read also builds the legacy unindexed access exclusion
    # list just once. Keep empty queues visible for their digest check.
    rows = wb.conn.execute(f"""
        SELECT q.key,j.item_id,j.endpoint_id,j.access_id,j.access_revision,e.canonical,m.origin,m.added_at,c.country,
               {quick_find._restricted_member_sql(wb.conn)}
        FROM json_each(?) q LEFT JOIN job_item j ON j.job_id=q.value
        LEFT JOIN endpoints e ON e.id=j.endpoint_id
        LEFT JOIN membership m ON m.endpoint_id=j.endpoint_id AND m.collection_id=?
        LEFT JOIN candidate_meta c ON c.proxy=e.canonical
        ORDER BY q.key,j.rowid""", (json.dumps([queue.id for queue in queues]), job.collection_id))
    rows.row_factory = None
    for index, group in groupby(rows, key=lambda row: row[0]):
        queue = queues[index]
        pointer, selected = _verify_queue(queue, group, geo, prefix, denylist.digest)
        yield pointer, selected, config, spec, groups, minimum, denylist


def _verify_queue(job, rows, geo, prefix, deny_digest):
    flags = job.scope.filters
    selected = {}
    membership = hashlib.sha256()

    def fixed():
        for _, key, endpoint, access, revision, address, origin, added, declared, restricted in rows:
            if key is None:
                continue
            if (origin not in ('manual', 'import') or key != endpoint or access != engine.PUBLIC_ACCESS_ID
                    or revision != 1 or restricted):
                raise Refusal('plan_membership_or_access_changed')
            eligible, country = quick_find._eligible_member(
                endpoint, address, declared, flags['protocol'], flags['countries'], geo)
            if not eligible:
                raise Refusal('plan_membership_or_access_changed')
            selected[address] = country
            membership.update(_encoded([key, origin, added, country]).encode())
            yield key, endpoint, access, revision

    digest, count = jobs._digest_rows('run', job.scope, fixed())
    if digest != job.input_digest or len(selected) != count:
        raise Refusal('plan_queue_changed')
    binding = _digest([*prefix, membership.hexdigest(), deny_digest])
    pointer = dict(schema='quick-find/1', job=job.id, digest=digest, binding=binding)
    return pointer, selected


def _collection_revision(wb, job):
    row = wb.conn.execute('SELECT created_at,revision FROM collections WHERE id=?', (job.collection_id,)).fetchone()
    return _digest(list(row))


def _successor_job(conn, key, scope, canonical):
    """Reuse the frozen scope only for an exact match in the current snapshot."""
    row = conn.execute(f'SELECT {", ".join(jobs._JOB_COLUMNS)} FROM job WHERE id=?', (key,)).fetchone()
    if row is None:
        raise jobs.JobNotFound(key)
    values = dict(zip(jobs._JOB_COLUMNS, row))
    if values.pop('scope_json') != canonical:
        # Keep support for older, differently formatted JSON.
        if jobs.JobStore._job_from_row(row).scope.canonical() != canonical:
            raise Refusal('plan_changed')
    return jobs.Job(scope=scope, **values)


def _history(wb, saved):
    """Follow committed successors only. Never reconstruct a lost queue from membership."""
    store = wb.jobs()
    history = []
    job = store.job(saved['job'])
    scope = job.scope.canonical()
    digests = []
    while True:
        marker = (store.checkpoint(job.id, 'quick_plan') or {}).get('state') or {}
        if not history and (not hmac.compare_digest(_digest(saved), marker.get('digest', ''))
                            or 'previous' in marker):
            raise Refusal('plan_changed')
        if history and (marker.get('previous') != history[-1].id
                        or job.idempotency_key != 'quick-advance:' + history[-1].id):
            raise Refusal('plan_changed')
        digests.append(marker.get('digest', ''))
        history.append(job)
        if 'next' not in marker:
            break
        if (job.state != 'succeeded' or store.unfinished(job.id)
                or len(history) == 1 and marker.get('collection_revision') != _collection_revision(wb, job)
                or not re.fullmatch('job-[0-9a-f]{16}', marker['next'])):
            raise Refusal('plan_changed')
        job = _successor_job(wb.conn, marker['next'], history[0].scope, scope)

    after = None
    for index, (digest, plan) in enumerate(zip(digests, _policies(wb, history), strict=True)):
        if not hmac.compare_digest(_digest(plan[0]), digest):
            raise Refusal('plan_policy_changed')
        if index and (not plan[1] or min(plan[1]) <= after):
            raise Refusal('plan_changed')
        if index < len(history) - 1:
            if len(plan[1]) != job.scope.budgets.get('max_items'):
                raise Refusal('plan_changed')
            after = max(plan[1])
    return history[:-1], job, plan


def _results(wb, queues, plan, want):
    """Re-admit each queue's own observations against current rights and expiry."""
    _, _, config, _, _, minimum, _ = plan
    flags = queues[0].scope.filters
    geo = geoip.CountryDB.load_optional(geoip.default_path(wb.data)) if flags['countries'] else None
    now = time.time()

    # Outside advance/finalization there is no enclosing writer. Keep job
    # membership, observation IDs and each 64-row read in one snapshot there too.
    wb.conn.execute('SAVEPOINT quick_find_results')
    try:
        accepted = private_matches.accepted(wb, queues[0], queues, config, minimum, now, geo, want)
        items = heapq.nsmallest(want, accepted, key=lambda item: (not item['reused'], item['proxy']))
    finally:
        wb.conn.execute('RELEASE quick_find_results')
    at = time.time()
    if at < now:
        raise Refusal('plan_clock_changed')
    return at, [item for item in items if item['valid_until'] > at]


def _next_members(wb, root, job, selected, state, left, *, preview=False):
    cap = job.scope.budgets.get('max_items')
    if (not cap or len(selected) != cap or job.state != 'succeeded' or wb.jobs().unfinished(job.id)
            or min(left.values()) <= 0 or 'inflight_hold' in state
            or service_stop(state, now=time.time(), started=job.created_at).get('next_attempt_at') is not None):
        return {}
    marker = wb.jobs().checkpoint(root.id, 'quick_plan')['state']
    if marker.get('collection_revision') != _collection_revision(wb, job):
        return {}
    flags = job.scope.filters
    geo = geoip.CountryDB.load_optional(geoip.default_path(wb.data)) if flags['countries'] else None
    args = SimpleNamespace(collection=job.collection_id, protocol=flags['protocol'])
    members, _ = quick_find._cached_candidates(wb.conn, args, flags['countries'], geo, 1 if preview else cap,
                                               after=max(selected), added_by=root.created_at)
    return members


def _advance(wb, history, job, plan, expected):
    """Install exactly one new paused queue and transfer the ledger before any I/O."""
    store = wb.jobs()
    if job.id != expected:
        raise Refusal('stale_advance')
    record = store.checkpoint(job.id, 'execution')
    if not record:
        raise Refusal('plan_cost_missing')
    state = record['state']
    _, left = _budgets(job, plan[3], state)
    want = job.scope.filters['want']
    queues = [*history, job]
    members = _next_members(wb, queues[0], job, plan[1], state, left)
    if not members or len(_results(wb, queues, plan, want)[1]) >= want:
        raise Refusal('cannot_advance')
    if store.jobs(state='running', limit=1):
        raise Refusal('worker_busy')
    child, new_plan = _successor(wb, job, members, state, left)
    return queues, child, new_plan


def _successor(wb, job, members, state, left, *, desktop=False):
    """Seal one authorized address window and transfer cumulative costs atomically."""
    store = wb.jobs()
    items = [jobs.QueueItem(endpoint, access_id=engine.PUBLIC_ACCESS_ID, access_revision=1) for endpoint in members]
    child = store.submit('run', job.scope, items, idempotency_key='quick-advance:' + job.id)
    if child.state != 'queued' or store.checkpoint(child.id, 'quick_plan'):
        raise Refusal('stale_advance')
    if not desktop:
        child = store.pause(child.id)
    new_plan = _policy(wb, child, desktop=desktop)
    marker = store.checkpoint(job.id, 'quick_plan')['state']
    store.save_checkpoint(job.id, 'quick_plan', dict(marker, next=child.id), emit=False)
    store.save_checkpoint(child.id, 'quick_plan', dict(digest=_digest(new_plan[0]), previous=job.id), emit=False)
    store.save_checkpoint(child.id, 'collection', dict(queue_ready=True, state='complete',
                          collection_size=len(items), collection_before=len(items), sources_total=0,
                          sources_done=0, raw_rows=0, added=0, blocked=0, requests=0, bytes=0, seconds=0), emit=False)
    store.save_checkpoint(child.id, 'execution', dict(requests=state['requests'], bytes=state['bytes'],
                          seconds=state['seconds'], budget_remaining=left, conservative=bool(state.get('conservative')),
                          checked=0, pending=len(items), found=0), emit=False)
    return child, new_plan


def _prepare(wb, args, countries, path, started):
    store = wb.jobs()
    history = []
    with store._write():
        if hasattr(args, 'resume'):
            saved = _load(path)
            history, job, plan = _history(wb, saved)
            if getattr(args, 'advance', None):
                history, job, plan = _advance(wb, history, job, plan, args.advance)
                if _load(path) != saved:
                    raise Refusal('plan_changed')
            if job.state in ('running', 'queued'):
                # The caller already owns workbench.lock. Only this plan's
                # interrupted job can be recovered here.
                job = store.pause(job.id, reason_code=jobs.CODE_INTERRUPTED)
            if job.state == 'cancelled':
                raise Refusal('plan_cancelled')
        else:
            geo = geoip.CountryDB.load_optional(geoip.default_path(wb.data)) if countries else None
            job, _, _, _ = quick_find._queue(wb, args, countries, geo, started, planned=True)
            job = store.pause(job.id)
            plan = _policy(wb, job)
            saved = plan[0]
            marker = {'digest': _digest(saved)}
            if 'max_items' in job.scope.budgets:
                marker['collection_revision'] = _collection_revision(wb, job)
            store.save_checkpoint(job.id, 'quick_plan', marker, emit=False)
            store.save_checkpoint(job.id, 'execution', dict(requests=0, bytes=0, seconds=0,
                                  checked=0, pending=len(plan[1]), found=0), emit=False)
            write_new_file(path, _encoded(saved))
            if _load(path) != saved:
                raise Refusal('plan_changed')
        version = wb.conn.execute('PRAGMA data_version').fetchone()[0]
    return saved, history, job, plan, version


def _budgets(job, spec, saved):
    limits = dict(job.scope.budgets)
    if spec is not None:
        for unit, bound in (('requests', spec.budget.max_probes), ('seconds', spec.budget.max_duration_s)):
            if bound is not None:
                limits['max_' + unit] = min(limits['max_' + unit], bound)
    remaining = {}
    for unit in ('requests', 'bytes', 'seconds'):
        cost = saved.get(unit)
        if (type(cost) not in ((int, float) if unit == 'seconds' else (int,))
                or not 0 <= cost < 2**63 or not math.isfinite(cost)):
            raise Refusal('plan_cost_missing')
        left = max(0, limits['max_' + unit] - cost)
        prior = saved.get('budget_remaining', {}).get(unit, left)
        if type(prior) not in (int, float) or not 0 <= prior < 2**63:
            raise Refusal('plan_cost_missing')
        remaining[unit] = min(left, prior)
    return limits, remaining


class _Pass:
    """Use scan's real journal, accounting and backoff with a durable in-flight allowance."""
    def __init__(self, wb, job, plan, previous, remaining, version):
        self.wb, self.job, self.store = wb, job, wb.jobs()
        _, _, self.config, self.spec, self.groups, self.minimum, self.denylist = plan
        self.previous, self.remaining = previous, remaining
        self.version = version
        self.started = time.monotonic()
        self.limits = {'max_' + k: v for k, v in remaining.items()}
        self.batches = overlap.CheckBatches(max_requests=remaining['requests'], max_bytes=remaining['bytes'],
                                            deadline_s=remaining['seconds'], single_job=True)
        self.batches.deadline = self.started + remaining['seconds']
        self.active = 0
        self.failed = False

    def save(self, counters):
        values = dict(counters)
        values.update(self.batches.limiter.backoff)
        jobrunner._account_segment(values, self.previous, self.started, self.limits)
        if self.active:
            # An abrupt process exit can lose the final settlement. Hold
            # enough for every target and confirmation of each active check.
            rounds = self.config.get('attempts', 1) + int(bool(self.config.get('confirm_passed')))
            count = self.active * rounds * len(self.config['targets'])
            size = count * (self.config.get('max_bytes') or self.remaining['bytes'])
            if self.config.get('capabilities'):
                count, size = self.remaining['requests'], self.remaining['bytes']
            values['inflight_hold'] = dict(requests=count, bytes=size)
        if self.previous.get('conservative'):
            values['conservative'] = True
        self.store.save_checkpoint(self.job.id, 'execution', values, emit=False)

    async def probe(self, proxy, config, rate):
        if self.failed:
            raise pipeline.MeasurementDeferred('E_DATA_WRITE', 'Cannot reserve plan cost.')
        self.active += 1
        try:
            # Commit any prior verdict together with its job item before
            # entering the next transport. A refusal must stop all siblings.
            try:
                self.batches.before_commit()
                self.wb.conn.commit()
                if self.wb.conn.execute('PRAGMA data_version').fetchone()[0] != self.version:
                    # A different writer may have revoked rights since preparation.
                    # Stop before the next request. Resume validates every queue again.
                    raise Refusal('plan_changed')
            except Exception:
                self.failed = True
                self.wb.conn.rollback()
                rate.control.pause()
                raise pipeline.MeasurementDeferred('E_DATA_WRITE', 'Cannot reserve plan cost.') from None
            row = await engine.check_proxy(proxy, config, rate)
            if self.spec is not None:
                from . import profiles
                evidence = jobrunner._service_evidence(self.spec, self.groups, row['samples'])
                decision = profiles.evaluate(self.spec, evidence)
                row['profile_verdict'] = decision
                row['min_target_reliability'] = 1.0 if decision['pass'] else 0.0
                if row.get('is_working') != decision['pass']:
                    mode, _ = rate.plan_for(config)
                    outcome = engine.plan_outcome_of(proxy, config, mode, row['samples'],
                                                     minimums=rate.minimums, passed=decision['pass'],
                                                     timed_rules=rate.timed_rules)
                    engine._stamp_evidence(row, outcome)
            return row
        finally:
            self.active -= 1

    def execute(self, want):
        job, store = self.job, self.store
        state = {}
        limits = job.scope.budgets
        with store._write():
            store.resume(job.id, scope=job.scope)
            store.start(job.id)
        try:
            task = engine.scan(
                self.wb.conn, self.config, profile_id=job.profile_id, profile_revision=job.profile_revision,
                collection_id=job.collection_id, job_id=job.id, job_store=store,
                workers=limits['workers'], rate=limits['rate'], max_per_host=1,
                want=want, count_what='endpoint', cancel_on_goal=True,
                protocol=job.scope.filters['protocol'], denylist=self.denylist, min_success=self.minimum,
                recheck=False, include_finished=True, progress=False, run_state=state,
                probe=self.probe, provider_of=engine.local_provider_resolver(self.wb.data),
                service_limits=jobrunner._service_limits(self.spec, self.groups) if self.spec else None,
                deadline_s=self.remaining['seconds'], max_requests=self.remaining['requests'],
                max_bytes=self.remaining['bytes'], on_checkpoint=self.save, _batches=self.batches)
            runner = jobrunner.JobRunner(self.wb.data)
            asyncio.run(runner._controlled(self.wb, job, task))
            if self.failed:
                raise Refusal('plan_cost_write_failed')
            if store.job(job.id).state != 'running':
                return
            self.batches.summary = state
            self.batches.settle(final=True)
            with store._write():
                self.save(state)
                if store.unfinished(job.id) and state.get('found', 0) < job.scope.filters['want']:
                    store.pause(job.id, reason_code=state.get('stop_reason') or jobs.CODE_INTERRUPTED)
                else:
                    store.finish(job.id, state='partial' if store.unfinished(job.id) else 'succeeded',
                                 reason_code=state.get('stop_reason'))
        except BaseException:
            self.wb.conn.rollback()
            if store.job(job.id).state == 'running':
                store.pause(job.id, reason_code=jobs.CODE_INTERRUPTED)
            raise


def _settle_crash(store, job, spec, record):
    state = record['state']
    _, left = _budgets(job, spec, state)
    if 'inflight_hold' not in state:
        return state
    # In a killed process we cannot tell which outstanding requests
    # reached their targets. Never reissue their reserved allowance.
    hold = state.pop('inflight_hold')
    elapsed = time.time() - record['at']
    for key in ('requests', 'bytes', 'seconds'):
        cost = (elapsed if elapsed >= 0 else left[key]) if key == 'seconds' else hold[key]
        if type(cost) not in (int, float) or not math.isfinite(cost) or cost < 0:
            raise Refusal('plan_cost_missing')
        used = min(left[key], cost)
        state[key] += used
        left[key] -= used
    state.update(conservative=True, budget_remaining=left, active_requests=0)
    store.save_checkpoint(job.id, 'execution', state, emit=False)
    return state


def run(args, data, countries, output):
    started = time.monotonic()
    path = _local(args.resume if hasattr(args, 'resume') else args.plan)
    if (path.resolve().is_relative_to(data) or not path.parent.is_dir()
            or any(parent.is_symlink() for parent in path.parents)
            or (output is not None and path.resolve() == output.resolve())):
        raise Refusal('unsafe_plan_file')
    db_path = data / db.DB_FILENAME
    if db_path.is_symlink() or db_path.stat().st_nlink != 1:
        raise Refusal('unsafe_database')
    with maintenance.exclusive_lock(data / 'workbench.lock'), engine.Workbench(data) as wb:
        pointer, history, job, plan, version = _prepare(wb, args, countries, path, started)
        _, selected, _, spec, _, _, _ = plan
        store = wb.jobs()
        want = job.scope.filters['want']
        if getattr(args, 'plan_only', False):
            return dict(planned_only=True, job_id=job.id, state='paused', eligible=len(selected),
                        requested=want, can_resume=True, requests=0, bytes=0)
        record = store.checkpoint(job.id, 'execution')
        if not record:
            raise Refusal('plan_cost_missing')
        saved = _settle_crash(store, job, spec, record)
        limits, left = _budgets(job, spec, saved)
        cooldown = service_stop(saved, now=time.time(), started=job.created_at)
        pending = store.unfinished(job.id)
        reason = None
        if cooldown.get('next_attempt_at') is not None:
            reason = cooldown['stop_reason']
        elif job.terminal:
            reason = saved.get('stop_reason') or job.state
        elif not left['requests'] or not left['bytes']:
            reason = 'E_LIMIT_BUDGET'
        elif left['seconds'] <= time.monotonic() - started:
            reason = 'DEADLINE_EXCEEDED'
        elif pending:
            needed = want - len(_results(wb, history, plan, want)[1]) if history else want
            if _load(path) != pointer:
                raise Refusal('plan_changed')
            preparation = time.monotonic() - started
            left['seconds'] = max(0, left['seconds'] - preparation)
            saved = dict(saved, seconds=saved['seconds'] + preparation)
            if not needed:
                reason = 'want_reached'
            elif left['seconds'] > 0:
                _Pass(wb, job, plan, saved, left, version).execute(needed)
            else:
                reason = 'DEADLINE_EXCEEDED'
        if (not pending or reason in ('E_LIMIT_BUDGET', 'DEADLINE_EXCEEDED')) and not job.terminal:
            with store._write():
                store.resume(job.id, scope=job.scope)
                store.start(job.id)
                store.finish(job.id, state='partial' if pending else 'succeeded', reason_code=reason)
        job = store.job(job.id)
        state = store.checkpoint(job.id, 'execution')['state']
        _, left = _budgets(job, spec, state)
        pending = store.unfinished(job.id)
        flags = job.scope.filters
        queues = [*history, job]
        eligible = len(selected) + len(history) * job.scope.budgets.get('max_items', 0)
        with store._write():
            if wb.conn.execute('PRAGMA data_version').fetchone()[0] != version:
                _history(wb, pointer)
            now, items = _results(wb, queues, plan, want)
            can_advance = False
            if len(items) < want:
                can_advance = bool(_next_members(wb, queues[0], job, selected, state, left, preview=True))
                at = time.time()
                if at < now:
                    raise Refusal('plan_clock_changed')
                now = at
                items = [item for item in items if item['valid_until'] > now]
        reason = reason or state.get('stop_reason') or job.state
        if len(items) == want and reason not in ('TARGET_UNAVAILABLE', 'RATE_LIMITED'):
            reason = 'want_reached'
        elif reason in ('succeeded', 'complete', 'want_reached'):
            reason = 'want_short_endpoint'
        can_resume = bool(pending and not job.terminal and len(items) < want and min(left.values()) > 0)
        hint = None if len(items) == want else quick_find._hint(reason, selected, flags['countries'])
        if can_advance:
            hint = tr('Есть ещё адреса. Для следующей очереди добавьте к --resume',
                      'More addresses are available. For the next queue add to --resume') + ' --advance ' + job.id
        if state.get('conservative'):
            warning = tr('После обрыва резерв незавершённых запросов учтён как расход.',
                         'Unsettled request reservations were charged after an unclean exit.')
            hint = f'{hint} {warning}' if hint else warning
        return dict(job_id=job.id, state=job.state, requested=want, found=len(items), missing=want - len(items),
                    goal_met=len(items) == want, stop_reason=reason, countries=flags['countries'],
                    protocol=flags['protocol'], eligible=eligible, pending=pending, checked=eligible-pending,
                    requests=state['requests'], bytes=state['bytes'], elapsed_s=round(state['seconds'], 3),
                    budget_remaining=left, limits=dict(requests=limits['max_requests'], bytes=limits['max_bytes'],
                                                       seconds=limits['max_seconds'], workers=limits['workers'],
                                                       rate=limits['rate'],
                                                       **({'max_items': limits['max_items']} if 'max_items' in limits else {})),
                    as_of=now, next_attempt_at=state.get('next_attempt_at'), can_resume=can_resume, can_advance=can_advance,
                    conservative=bool(state.get('conservative')), items=items,
                    reused=sum(item['reused'] for item in items),
                    measured_in_plan=sum(not item['reused'] for item in items), hint=hint)

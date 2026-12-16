"""A private pointer to an immutable quick-find job and its durable attempt ledger."""
from __future__ import annotations

import asyncio
import hashlib
import heapq
import hmac
import json
import math
import os
import re
import stat
import time

from . import db, geoip, jobrunner, jobs, maintenance, overlap, pipeline, proxytool as engine
from . import quick_find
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


def _policy(wb, job):
    flags = job.scope.filters
    if (job.kind != 'run' or flags.get('cli_run') != 'quick-find-v1' or flags.get('quick_find_plan') != 1
            or flags.get('no_sources') is not True or job.collection_id != job.scope.collection_id
            or (job.profile_id, job.profile_revision) != (job.scope.profile_id, job.scope.profile_revision)
            or not wb.conn.execute("SELECT 1 FROM collections WHERE id=? AND kind='private' AND archived_at IS NULL",
                                   (job.collection_id,)).fetchone()):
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
    # Read the saved queue once. New members are irrelevant and must never
    # consume the recovery budget or change the approved row order.
    selected = {}
    membership = hashlib.sha256()
    rows = wb.conn.execute("""
        SELECT j.item_id,j.endpoint_id,j.access_id,j.access_revision,e.canonical,m.origin,m.added_at,c.country,
               EXISTS (SELECT 1 FROM accesses a WHERE a.endpoint_id=j.endpoint_id AND
                       (a.mode IS NOT 'none' OR a.secret_ref IS NOT NULL OR a.access_revision IS NOT 1))
        FROM job_item j LEFT JOIN endpoints e ON e.id=j.endpoint_id
        LEFT JOIN membership m ON m.endpoint_id=j.endpoint_id AND m.collection_id=?
        LEFT JOIN candidate_meta c ON c.proxy=e.canonical
        WHERE j.job_id=? ORDER BY j.rowid""", (job.collection_id, job.id))

    def fixed():
        for key, endpoint, access, revision, address, origin, added, declared, restricted in rows:
            if (origin not in ('manual', 'import') or key != endpoint or access != engine.PUBLIC_ACCESS_ID
                    or revision != 1 or restricted):
                raise Refusal('plan_membership_or_access_changed')
            eligible, country = quick_find._eligible_member(
                endpoint, address, declared, flags['protocol'], countries, geo)
            if not eligible:
                raise Refusal('plan_membership_or_access_changed')
            selected[address] = country
            membership.update(_encoded([key, origin, added, country]).encode())
            yield key, endpoint, access, revision

    digest, count = jobs._digest_rows('run', job.scope, fixed())
    if digest != job.input_digest or len(selected) != count:
        raise Refusal('plan_queue_changed')
    file = wb.data / db.DB_FILENAME
    identity = file.stat()
    binding = _digest([str(file.resolve()), identity.st_dev, identity.st_ino, config,
                       membership.hexdigest(), denylist.digest])
    pointer = dict(schema='quick-find/1', job=job.id, digest=digest, binding=binding)
    return pointer, selected, config, spec, groups, minimum, denylist


def _prepare(wb, args, countries, path, started):
    store = wb.jobs()
    with store._write():
        if hasattr(args, 'resume'):
            saved = _load(path)
            job = store.job(saved['job'])
            marker = (store.checkpoint(job.id, 'quick_plan') or {}).get('state') or {}
            if not hmac.compare_digest(_digest(saved), marker.get('digest', '')):
                raise Refusal('plan_changed')
            plan = _policy(wb, job)
            if plan[0] != saved:
                raise Refusal('plan_policy_changed')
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
            store.save_checkpoint(job.id, 'quick_plan', {'digest': _digest(saved)}, emit=False)
            store.save_checkpoint(job.id, 'execution', dict(requests=0, bytes=0, seconds=0,
                                  checked=0, pending=len(plan[1]), found=0), emit=False)
            write_new_file(path, _encoded(saved))
            if _load(path) != saved:
                raise Refusal('plan_changed')
    return job, plan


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
    def __init__(self, wb, job, plan, previous, remaining):
        self.wb, self.job, self.store = wb, job, wb.jobs()
        _, _, self.config, self.spec, self.groups, self.minimum, self.denylist = plan
        self.previous, self.remaining = previous, remaining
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

    def execute(self):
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
                want=job.scope.filters['want'], count_what='endpoint', cancel_on_goal=True,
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
        job, plan = _prepare(wb, args, countries, path, started)
        pointer, selected, config, spec, _, minimum, _ = plan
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
            if _load(path) != pointer:
                raise Refusal('plan_changed')
            preparation = time.monotonic() - started
            left['seconds'] = max(0, left['seconds'] - preparation)
            saved = dict(saved, seconds=saved['seconds'] + preparation)
            if left['seconds'] > 0:
                _Pass(wb, job, plan, saved, left).execute()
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
        now = time.time()
        flags = job.scope.filters
        geo = geoip.CountryDB.load_optional(geoip.default_path(data)) if flags['countries'] else None
        _, _, permitted = quick_find._selection(wb.conn, job.collection_id, flags['protocol'], flags['countries'],
                                                geo, owned_only=True, finished_job=job)
        items = heapq.nsmallest(want, quick_find._accepted(wb, job, permitted, config, minimum, now),
                                key=lambda item: (not item['reused'], item['proxy']))
        reason = reason or state.get('stop_reason') or job.state
        if len(items) == want and reason not in ('TARGET_UNAVAILABLE', 'RATE_LIMITED'):
            reason = 'want_reached'
        elif reason in ('succeeded', 'complete', 'want_reached'):
            reason = 'want_short_endpoint'
        can_resume = bool(pending and not job.terminal and len(items) < want and min(left.values()) > 0)
        hint = None if len(items) == want else quick_find._hint(reason, selected, flags['countries'])
        if state.get('conservative'):
            warning = tr('После обрыва резерв незавершённых запросов учтён как расход.',
                         'Unsettled request reservations were charged after an unclean exit.')
            hint = f'{hint} {warning}' if hint else warning
        return dict(job_id=job.id, state=job.state, requested=want, found=len(items), missing=want - len(items),
                    goal_met=len(items) == want, stop_reason=reason, countries=flags['countries'],
                    protocol=flags['protocol'], eligible=len(selected), pending=pending, checked=len(selected)-pending,
                    requests=state['requests'], bytes=state['bytes'], elapsed_s=round(state['seconds'], 3),
                    budget_remaining=left, limits=dict(requests=limits['max_requests'], bytes=limits['max_bytes'],
                                                       seconds=limits['max_seconds'], workers=limits['workers'],
                                                       rate=limits['rate'],
                                                       **({'max_items': limits['max_items']} if 'max_items' in limits else {})),
                    as_of=now, next_attempt_at=state.get('next_attempt_at'), can_resume=can_resume,
                    conservative=bool(state.get('conservative')), items=items,
                    reused=sum(item['reused'] for item in items),
                    measured_in_plan=sum(not item['reused'] for item in items), hint=hint)

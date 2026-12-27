"""A private pointer to an immutable quick-find job and its durable attempt ledger."""
from __future__ import annotations

import asyncio
from contextlib import ExitStack, closing
from dataclasses import replace
import hashlib
import heapq
import hmac
from itertools import groupby, islice
import json
import math
import os
import re
import sqlite3
import stat
import time
from types import SimpleNamespace

from proxy_workbench.base.storage import db
from ..checks.geography import geoip
from ..jobs import runner as jobrunner, store as jobs, overlap
from proxy_workbench.base import maintenance
from ..checks import pipeline, engine
from ..own.search import matches as private_matches
from . import quick_find
from proxy_workbench.base.http_outcomes import service_stop
from proxy_workbench.base.i18n import tr
from proxy_workbench.sites.regions.redirect_compare import write_new_file
from proxy_workbench.base.local_arguments import Refusal, _local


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
        fields = {'schema', 'job', 'digest', 'binding'}
        if type(record) is dict and record.get('schema') in ('quick-find/2', 'quick-find/3'):
            fields.add('pause_on_interruption')
            if record.get('pause_on_interruption') is not True:
                raise Refusal('invalid_plan')
        if (type(record) is not dict or set(record) != fields
                or record['schema'] not in ('quick-find/1', 'quick-find/2', 'quick-find/3')
                or _encoded(record).encode() != raw
                or not re.fullmatch(r'job-[0-9a-f]{16}', record['job'])
                or any(not re.fullmatch('[0-9a-f]{64}', record[k]) for k in ('digest', 'binding'))):
            raise Refusal('invalid_plan')
    except (ValueError, TypeError, RecursionError):
        raise Refusal('invalid_plan') from None
    return record


def _policy(wb, job, *, desktop=False, api=False):
    return next(_policies(wb, [job], desktop=desktop, api=api))


def _policies(wb, queues, *, desktop=False, api=False):
    """Load one active policy for queues with the same verified scope in this transaction."""
    job = queues[0]
    flags = job.scope.filters
    if api:
        owner = ('region' in flags and flags.get('find_request') and not job.cli_owned
                 and not any(k in flags for k in ('desktop_find', 'desktop_queue', 'find_parent')))
    elif desktop:
        owner = flags.get('desktop_find') is True and flags.get('desktop_queue') is True and not job.cli_owned
    else:
        owner = job.protected_cli_search or (flags.get('cli_run') == 'quick-find-v1'
                                             and flags.get('quick_find_plan') == 1)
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
    if flags.get('find_request') and 'region' in flags:
        pointer.update(schema='api-find/region-1')
    if flags.get('desktop_find') and 'region' in flags:
        # Older Desktop workers must reject the marker before dispatch.
        pointer.update(schema='desktop-find/region-1')
    if job.protected_cli_search:
        # An older CLI must refuse this plan rather than silently drop the guard.
        pointer.update(schema='quick-find/3' if 'region' in flags else 'quick-find/2', pause_on_interruption=True)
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
        if (job.protected_cli_search or job.state != 'succeeded' or store.unfinished(job.id)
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
    if (job.protected_cli_search or not cap or len(selected) != cap
            or job.state != 'succeeded' or wb.jobs().unfinished(job.id)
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


def _save_execution(store, job, state):
    if not job.protected_cli_search and 'region' not in job.scope.filters:
        store.save_checkpoint(job.id, 'execution', state, emit=False)
        return
    from ..health import outage_retry
    # Keep the balance, holds and settled positions bound even across a
    # process exit between a transport reservation and the final pause.
    with store._write():
        store.save_checkpoint(job.id, 'execution', state, emit=False)
        outage_retry.save_search_receipt(store, job, state)


def _protection(wb, job, plan, previous, args, *, inspecting=False):
    """Validate opt-in before writing the pointer, and on every continuation."""
    from ..health import outage_retry
    store = wb.jobs()
    receipt = store.checkpoint(job.id, 'find_pause')
    if not receipt or receipt['state'] != outage_retry._search_receipt(store, job, previous):
        raise Refusal('plan_checkpoint_changed')
    if job.terminal:
        return None
    options = {'denylist': plan[6], 'min_success': plan[5], 'rate': job.scope.budgets['rate'],
               'want': job.scope.filters['want']}
    try:
        if inspecting:
            outage_retry.protected_context(wb, job, plan[2], options, previous)
            return
        if 'region' in job.scope.filters:
            from . import quick_find_region
            # Validate the unmodified saved profile and receipt. Apply stricter
            # limits only to this pass and its response rules.
            context = outage_retry.protected_context(wb, job, plan[2], options, previous)
            return quick_find_region.RegionalRun(plan[2], options, data=wb.data, args=args,
                                                 pin=job.scope.filters['region'], **context)
        return outage_retry.protected_run(wb, job, plan[2], options, previous)
    except outage_retry.RetryError as exc:
        raise Refusal('protected_profile_required' if exc.code == 'profile' else 'plan_changed') from None


def _review(wb, job, plan, state, *, compare_paths=False):
    """Only publish the bounded evidence, never the profile or its request data."""
    from ..health import outage_retry
    if 'interruption' not in state:
        if (job.terminal and state.get('pending') and state['found'] < job.scope.filters['want']
                and 0 in state.get('budget_remaining', {}).values()):
            return {'status': 'spent'}
        # A later job can request a delay between --plan-only and --resume.
        if not job.terminal:
            until = outage_retry._later_delay(wb.conn, job, job.created_at, None)
            if until and until > time.time():
                return {'status': 'wait', 'until': until}
        return {'status': 'not_recorded'}
    report = outage_retry._continuation(wb.conn, job, state, plan[6], wb.data, compare_paths=compare_paths)
    status = report.get('reason') or ('eligible' if 'resume_seq' in report else 'history')
    if status == 'changed':
        raise Refusal('plan_checkpoint_changed')
    return dict(status=status, windows=report['windows'], services=report['service_history'],
                **({'path_recovery': report['path_recovery']} if 'path_recovery' in report else {}),
                **({'until': report['until']} if status == 'wait' else {}))


def _protected_hint(review, default):
    if review['status'] == 'rate':
        return tr('Сервис вернул HTTP 429. Продолжение этого плана заблокировано.',
                  'The service returned HTTP 429. This plan cannot continue.')
    if review['status'] == 'spent':
        return tr('Квота плана исчерпана.', 'The plan budget is exhausted.')
    if not review.get('windows'):
        return default
    latest = review['windows'][-1]
    if 'failed_item' in latest:
        return tr('Проверьте соединение для позиции {number} исходной очереди.',
                  'Check the connection for entry {number} of the original queue.').format(number=latest['failed_item'])
    if latest['reason'] in ('NETWORK_UNCERTAIN', 'INCONCLUSIVE'):
        return tr('Причина сбоя неясна. Перед продолжением проверьте сеть устройства, DNS и сервис.',
                  'The cause is uncertain. Check device connectivity, DNS and service availability before continuing.')
    return default


def _finish_without_dispatch(store, job, pending, reason):
    # Caller holds the transaction that validated the saved balance.
    store.resume(job.id, scope=job.scope)
    store.start(job.id)
    return store.finish(job.id, state='partial' if pending else 'succeeded', reason_code=reason)


def _prepare(wb, args, countries, path, started, approved):
    store = wb.jobs()
    history = []
    recovery = None
    with store._write():
        if hasattr(args, 'resume'):
            saved = _load(path)
            history, job, plan = _history(wb, saved)
            if 'region' in job.scope.filters and not approved:
                raise Refusal('region_confirmation_required')
            if approved and job.scope.filters.get('region') != approved[0]:
                raise Refusal('region_policy_changed')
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
            job, _, _, _ = quick_find._queue(wb, args, countries, geo, started, planned=True,
                                               region=approved[0] if approved else None)
            job = store.pause(job.id)
            plan = _policy(wb, job)
            saved = plan[0]
            marker = {'digest': _digest(saved)}
            if 'max_items' in job.scope.budgets:
                marker['collection_revision'] = _collection_revision(wb, job)
            store.save_checkpoint(job.id, 'quick_plan', marker, emit=False)
            _save_execution(store, job, {'requests': 0, 'bytes': 0, 'seconds': 0,
                                         'checked': 0, 'pending': len(plan[1]), 'found': 0})
        record = store.checkpoint(job.id, 'execution')
        if not record:
            raise Refusal('plan_cost_missing')
        if job.protected_cli_search:
            recovery = _protection(wb, job, plan, record['state'], args)
        if approved:
            from . import quick_find_region
            if (not job.protected_cli_search or approved != quick_find_region.approval(args, wb.data)
                    or any(job.scope.budgets[k] > approved[0]['options'][k] for k in ('rate', 'workers'))):
                raise Refusal('region_policy_changed')
        state = _settle_crash(store, job, plan[3], record)
        if recovery:
            # The last measurement may have committed just before the
            # process exited, leaving only the state transition unfinished.
            pending = store.unfinished(job.id)
            limited = state.get('interruption', {}).get('limited')
            if not pending or state['found'] >= job.scope.filters['want'] or limited:
                reason = 'RATE_LIMITED' if limited else state.get('stop_reason')
                job = _finish_without_dispatch(store, job, pending, reason)
        if not hasattr(args, 'resume'):
            write_new_file(path, _encoded(saved))
            if _load(path) != saved:
                raise Refusal('plan_changed')
        version = wb.conn.execute('PRAGMA data_version').fetchone()[0]
    return saved, history, job, plan, version, recovery, state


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
    def __init__(self, wb, job, plan, previous, remaining, version, recovery=None):
        self.wb, self.job, self.store = wb, job, wb.jobs()
        _, _, self.config, self.spec, self.groups, self.minimum, self.denylist = plan
        self.previous, self.remaining = previous, remaining
        self.version = version
        self.recovery = recovery
        # scan() may register the original profile. Keep per-request ceilings
        # local to the transport and its in-flight allowance.
        self.request_config = recovery.request_config if 'region' in job.scope.filters else self.config
        self.lost = None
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
        if self.recovery:
            self.recovery.capture(values)
        jobrunner._account_segment(values, self.previous, self.started, self.limits)
        if self.active:
            # An abrupt process exit can lose the final settlement. Hold
            # enough for every target and confirmation of each active check.
            rounds = self.config.get('attempts', 1) + int(bool(self.config.get('confirm_passed')))
            count = self.active * rounds * len(self.config['targets'])
            size = count * (self.request_config.get('max_bytes') or self.remaining['bytes'])
            if self.config.get('capabilities'):
                count, size = self.remaining['requests'], self.remaining['bytes']
            values['inflight_hold'] = dict(requests=count, bytes=size)
        if self.previous.get('conservative'):
            values['conservative'] = True
        if self.lost:
            self.lost.counters = values
            raise self.lost
        try:
            _save_execution(self.store, self.job, values)
        except Exception as exc:
            if self.recovery:
                self.lost = jobrunner._LostCheckpoint('execution', values)
                raise self.lost from exc
            raise
        return values

    def _check_version(self, *, running):
        if self.wb.conn.execute('PRAGMA data_version').fetchone()[0] == self.version:
            return
        flags = self.job.scope.filters
        if 'region' in flags and flags.get('find_request'):
            from ..own.search import resume as private_find_resume
            self.version = private_find_resume.revalidate(self.wb, self.job, running=running)
            return
        # A different writer may have revoked rights since preparation.
        raise Refusal('plan_changed')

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
                self._check_version(running=True)
            except Exception:
                self.failed = True
                self.wb.conn.rollback()
                rate.control.pause()
                raise pipeline.MeasurementDeferred('E_DATA_WRITE', 'Cannot reserve plan cost.') from None
            if 'region' in self.job.scope.filters:
                config = self.request_config
            row = await engine.check_proxy(proxy, config, rate)
            if self.spec is not None:
                from ..checks import profiles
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

    def execute(self, want, *, runner=None):
        job, store = self.job, self.store
        state = {}
        limits = job.scope.budgets
        with store._write():
            if self.recovery:
                self._check_version(running=False)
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
                max_bytes=self.remaining['bytes'], on_checkpoint=self.save, _batches=self.batches,
                check_certificates=False, _recovery_run=self.recovery)
            runner = runner or jobrunner.JobRunner(self.wb.data)
            asyncio.run(runner._controlled(self.wb, job, task))
            if self.failed:
                raise Refusal('plan_cost_write_failed')
            if store.job(job.id).state != 'running':
                return
            self.batches.summary = state
            self.batches.settle(final=True)
            with store._write():
                saved = self.save(state)
                blocked = self.recovery and (self.recovery.limited or min(saved['budget_remaining'].values()) <= 0)
                if not blocked and store.unfinished(job.id) and state.get('found', 0) < job.scope.filters['want']:
                    store.pause(job.id, reason_code=state.get('stop_reason') or jobs.CODE_INTERRUPTED)
                else:
                    store.finish(job.id, state='partial' if store.unfinished(job.id) else 'succeeded',
                                 reason_code=state.get('stop_reason'))
        except BaseException:
            self.wb.conn.rollback()
            if self.lost:
                jobrunner._pause_lost_batch(self.wb.conn, store, job, self.lost)
            if store.job(job.id).state == 'running':
                store.pause(job.id, reason_code=jobs.CODE_INTERRUPTED)
            raise


def _preview_crash(job, spec, record):
    state = dict(record['state'])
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
    return state


def _settle_crash(store, job, spec, record):
    state = _preview_crash(job, spec, record)
    if 'inflight_hold' in record['state']:
        _save_execution(store, job, state)
    return state


def _plan_path(data, value, output=None):
    path = _local(value)
    if (path.resolve().is_relative_to(data) or not path.parent.is_dir()
            or any(parent.is_symlink() for parent in path.parents)
            or (output is not None and path.resolve() == output.resolve())):
        raise Refusal('unsafe_plan_file')
    db_path = data / db.DB_FILENAME
    if db_path.is_symlink() or db_path.stat().st_nlink != 1:
        raise Refusal('unsafe_database')
    return path


def _matches_and_advance(wb, queues, plan, state, left):
    job = queues[-1]
    want = job.scope.filters['want']
    selected = plan[1]
    now, items = _results(wb, queues, plan, want)
    can_advance = False
    if len(items) < want:
        can_advance = bool(_next_members(wb, queues[0], job, selected, state, left, preview=True))
        at = time.time()
        if at < now:
            raise Refusal('plan_clock_changed')
        now = at
        items = [item for item in items if item['valid_until'] > now]
    return now, items, can_advance


def _limits(limits):
    return dict(requests=limits['max_requests'], bytes=limits['max_bytes'], seconds=limits['max_seconds'],
                workers=limits['workers'], rate=limits['rate'],
                **({'max_items': limits['max_items']} if 'max_items' in limits else {}))


def run(args, data, countries, output, *, approved=None):
    started = time.monotonic()
    path = _plan_path(data, args.resume if hasattr(args, 'resume') else args.plan, output)
    with maintenance.exclusive_lock(data / 'workbench.lock'), engine.Workbench(data) as wb:
        pointer, history, job, plan, version, recovery, saved = _prepare(wb, args, countries, path, started, approved)
        regional = {}
        if approved:
            from . import quick_find_region
            regional = quick_find_region.summary(approved, job, plan[2])
        protected = job.protected_cli_search
        _, selected, _, spec, _, _, _ = plan
        store = wb.jobs()
        want = job.scope.filters['want']
        if getattr(args, 'plan_only', False):
            return dict(**regional, planned_only=True, job_id=job.id, state='paused', eligible=len(selected),
                        requested=want, can_resume=True, requests=0, bytes=0,
                        **({'pause_on_interruption': True} if protected else {}))
        limits, left = _budgets(job, spec, saved)
        cooldown = service_stop(saved, now=time.time(), started=job.created_at)
        review = _review(wb, job, plan, saved) if protected else {}
        pending = store.unfinished(job.id)
        reason = None
        if review.get('status') == 'rate':
            reason = 'RATE_LIMITED'
        elif review.get('status') == 'wait':
            reason = saved.get('stop_reason') or 'TARGET_UNAVAILABLE'
        elif cooldown.get('next_attempt_at') is not None:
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
                _Pass(wb, job, plan, saved, left, version, recovery).execute(needed)
                if approved and recovery.refusal:
                    raise recovery.refusal
            else:
                reason = 'DEADLINE_EXCEEDED'
        if (not pending or reason in ('E_LIMIT_BUDGET', 'DEADLINE_EXCEEDED')) and not job.terminal:
            with store._write():
                if protected and reason == 'DEADLINE_EXCEEDED':
                    saved.update(seconds=limits['max_seconds'], budget_remaining=dict(left, seconds=0),
                                 stop_reason=reason)
                    _save_execution(store, job, saved)
                _finish_without_dispatch(store, job, pending, reason)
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
            if protected:
                review = _review(wb, job, plan, state, compare_paths=True)
            now, items, can_advance = _matches_and_advance(wb, queues, plan, state, left)
        reason = reason or state.get('stop_reason') or job.state
        if review.get('status') == 'rate':
            reason = 'RATE_LIMITED'
        if len(items) == want and reason not in ('TARGET_UNAVAILABLE', 'RATE_LIMITED'):
            reason = 'want_reached'
        elif reason in ('succeeded', 'complete', 'want_reached'):
            reason = 'want_short_endpoint'
        can_resume = bool(pending and not job.terminal and len(items) < want and min(left.values()) > 0
                          and review.get('status') != 'rate')
        hint = None if len(items) == want else quick_find._hint(reason, selected, flags['countries'])
        if protected:
            hint = _protected_hint(review, hint)
        if can_advance:
            hint = tr('Есть ещё адреса. Для следующей очереди добавьте к --resume',
                      'More addresses are available. For the next queue add to --resume') + ' --advance ' + job.id
        if state.get('conservative'):
            warning = tr('После обрыва резерв незавершённых запросов учтён как расход.',
                         'Unsettled request reservations were charged after an unclean exit.')
            hint = f'{hint} {warning}' if hint else warning
        return dict(**regional, job_id=job.id, state=job.state, requested=want, found=len(items), missing=want - len(items),
                    goal_met=len(items) == want, stop_reason=reason, countries=flags['countries'],
                    protocol=flags['protocol'], eligible=eligible, pending=pending, checked=eligible-pending,
                    requests=state['requests'], bytes=state['bytes'], elapsed_s=round(state['seconds'], 3),
                    budget_remaining=left, limits=_limits(limits),
                    as_of=now, next_attempt_at=review.get('until', state.get('next_attempt_at')),
                    can_resume=can_resume, can_advance=can_advance,
                    **({'pause_on_interruption': True, 'recovery': review} if protected else {}),
                    conservative=bool(state.get('conservative')), items=items,
                    reused=sum(item['reused'] for item in items),
                    measured_in_plan=sum(not item['reused'] for item in items), hint=hint)


def _snapshot_stamp(database):
    """Never use immutable mode over a live WAL, or create missing SQLite sidecars."""
    files = []
    for suffix in ('', '-wal', '-shm', '-journal'):
        try:
            info = os.lstat(str(database) + suffix)
        except FileNotFoundError:
            files.append(None)
            continue
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise Refusal('unsafe_database')
        files.append((info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns))
    if not files[0] or bool(files[1]) != bool(files[2]) or files[3]:
        raise Refusal('workbench_busy')
    return files[0], files[1]


def inspect(args, data):
    """Open just the committed snapshot. Never run startup, migration or job recovery."""
    from proxy_workbench.workspace import guard as workspace_guard
    path = _plan_path(data, args.inspect_plan)
    pointer = _load(path)
    database = data / db.DB_FILENAME
    with ExitStack() as stack:
        try:
            workspace_guard._try_lock_existing(data / 'workbench.lock', stack, read_only=True)
        except workspace_guard.WorkspaceTransferError:
            raise Refusal('workbench_busy') from None
        before = _snapshot_stamp(database)
        uri = database.as_uri() + '?mode=ro' + ('' if before[1] else '&immutable=1')
        conn = stack.enter_context(closing(sqlite3.connect(uri, uri=True, timeout=0)))
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA trusted_schema=OFF')
        conn.execute('PRAGMA query_only=ON')
        conn.execute('BEGIN')
        if db.read_header(conn) != (db.SCHEMA_VERSION, db.APPLICATION_ID):
            raise Refusal('unsupported_database')
        wb = engine.Workbench(data, conn=conn)
        history, job, plan = _history(wb, pointer)
        pin = job.scope.filters.get('region')
        if pin:
            from . import quick_find_region
            keys = args.region_key or ['']
            if (len(keys) != 1 or not job.protected_cli_search
                    or quick_find_region._selection(data, pin['country'], pin['revision'], keys[0])[0] != pin):
                raise Refusal('region_policy_changed')
        elif args.region_key:
            raise Refusal('invalid_arguments')
        result = _inspection(wb, history, job, plan)
        if _load(path) != pointer or _snapshot_stamp(database) != before:
            raise Refusal('plan_changed')
        return result


def _pending_positions(conn, job, offset):
    # The scan may shuffle and parallelize checks. A count is not a cursor.
    rows = conn.execute('SELECT state FROM job_item WHERE job_id=? ORDER BY rowid', (job.id,))
    pending = (i for i, (state,) in enumerate(rows, offset + 1) if state in jobs.UNFINISHED_ITEM_STATES)
    protected = job.protected_cli_search or 'region' in job.scope.filters
    return list(islice(pending, jobs.PROTECTED_QUEUE_LIMIT if protected else 20))


def _inspection(wb, history, job, plan):
    from ..health import pause as target_health_pause
    store = wb.jobs()
    record = store.checkpoint(job.id, 'execution')
    if not record:
        raise Refusal('plan_cost_missing')
    if job.state not in jobs.JOB_STATES or job.state == 'created':
        raise Refusal('plan_changed')
    state = record['state']
    pending = store.unfinished(job.id)
    want = job.scope.filters['want']
    protected = job.protected_cli_search
    review = {}
    view = job
    if protected:
        _protection(wb, job, plan, state, None, inspecting=True)
        # A crash can leave only the final state transition outstanding.
        finished = not pending or state['found'] >= want or state.get('interruption', {}).get('limited')
        if finished and not job.terminal:
            view = replace(job, state='partial' if pending else 'succeeded')
        review = _review(wb, view, plan, state, compare_paths=True)
    limits, left = _budgets(job, plan[3], state)
    offset = len(history) * limits.get('max_items', 0)
    eligible = offset + len(plan[1])
    positions = _pending_positions(wb.conn, job, offset) if pending else []
    projected = left
    if 'inflight_hold' in state:
        projected = _preview_crash(job, plan[3], record)['budget_remaining']
    now, items, advance = _matches_and_advance(wb, [*history, job], plan, state, projected)
    found = len(items)
    cooldown = service_stop(state, now=now, started=job.created_at)
    until = review.get('until') or cooldown.get('next_attempt_at')
    reason = state.get('stop_reason')
    if reason not in (*target_health_pause.STOPS, 'RATE_LIMITED', 'DEADLINE_EXCEEDED', 'E_LIMIT_BUDGET',
                      'E_DATA_WRITE', 'stopped', 'E_STATE_NO_OBSERVATION', 'want_unreachable_endpoint'):
        reason = job.state
    if review.get('status') == 'rate':
        reason = 'RATE_LIMITED'
    elif found == want:
        reason = 'want_reached'
    elif reason == job.state:
        if until:
            reason = cooldown.get('stop_reason', 'TARGET_UNAVAILABLE')
        elif not min(projected.values()):
            reason = 'DEADLINE_EXCEEDED' if not projected['seconds'] else 'E_LIMIT_BUDGET'
        elif job.state in ('succeeded', 'partial'):
            reason = 'want_short_endpoint'
        elif job.active:
            reason = jobs.CODE_INTERRUPTED
    resume = bool(pending and not view.terminal and found < want and min(projected.values()) > 0
                  and review.get('status') not in ('rate', 'spent'))
    action, hint = _next_action(job, found == want, resume, advance, until, review)
    return dict(inspected_only=True, job_id=job.id, state=job.state, queue_number=len(history) + 1,
                requested=want, found=found, missing=want - found, goal_met=found == want, as_of=now,
                eligible=eligible, checked=eligible - pending, pending=pending, pending_positions=positions,
                requests=state['requests'], bytes=state['bytes'], elapsed_s=round(state['seconds'], 3),
                conservative=bool(state.get('conservative')), budget_remaining=left, limits=_limits(limits),
                **({'after_reservation': projected} if 'inflight_hold' in state else {}),
                stop_reason=reason, next_attempt_at=until, can_resume=resume, can_advance=advance,
                **({'pause_on_interruption': True, 'recovery': review} if protected else {}),
                next_action=action, hint=hint)


def _next_action(job, goal, resume, advance, until, review):
    if advance:
        hint = tr('Для следующей очереди используйте', 'For the next queue use')
        return 'advance', f'{hint} --resume FILE --advance {job.id}'
    if goal and job.state != 'cancelled':
        action = 'complete'
        hint = tr('Цель достигнута. Для получения адресов используйте --resume FILE.',
                  'Goal reached. Use --resume FILE to obtain addresses.')
    elif not resume:
        hint = tr('Для дальнейших проверок нужен новый план.', 'Further checks require a new plan.')
        warning = _protected_hint(review, None) if review else None
        return 'new_plan', f'{warning} {hint}' if warning else hint
    elif until:
        action = 'wait'
        hint = tr('Дождитесь next_attempt_at, затем используйте --resume FILE.',
                  'Wait until next_attempt_at, then use --resume FILE.')
    else:
        action = 'resume'
        hint = tr('Чтобы запустить проверки, используйте --resume FILE.',
                  'To start checks, use --resume FILE.')
    if 'region' in job.scope.filters:
        hint += tr(' Повторите параметры набора и --confirm-region.',
                   ' Repeat the preset options and --confirm-region.')
    return action, hint

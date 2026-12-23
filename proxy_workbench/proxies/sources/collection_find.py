"""Desktop quick-find. Read private measurements or run approved frozen queues."""
from __future__ import annotations

from contextlib import closing
import heapq
import json
import math
from types import SimpleNamespace
import time
from urllib.parse import urlsplit

from proxy_workbench.base.storage import db
from ..checks.geography import geoip
from ..jobs import runner as jobrunner, store as jobs
from ..checks import engine as proxytool
from ..results import quick_find
from ..results import quick_find_plan as plan
from proxy_workbench.base.http_outcomes import service_stop
from proxy_workbench.base.local_arguments import Refusal


_SEARCH_FIELDS = frozenset({'action', 'collection_id', 'profile_id', 'profile_revision',
                            'protocol', 'countries', 'want', 'max_items'})
_START_FIELDS = _SEARCH_FIELDS | {'confirm', 'max_requests', 'max_bytes', 'deadline', 'workers', 'rate'}
_SAVED_FIELDS = _SEARCH_FIELDS | {'max_latency_ms', 'min_valid_seconds', 'stable_only'}


def _integer(value, high):
    if type(value) is not int or not 1 <= value <= high:
        raise Refusal('invalid')
    return value


def _identity(value):
    if (type(value) is not str or not value.strip() or len(value) > 256
            or any(ord(char) < 32 for char in value)):
        raise Refusal('invalid')
    return value


def _search_args(payload):
    profile = _identity(payload.get('profile_id'))
    protocol = payload.get('protocol', 'all')
    if '@' in profile or profile == 'unprofiled' or protocol not in proxytool.PROTOCOLS:
        raise Refusal('invalid')
    text = payload.get('countries', '')
    if type(text) is not str or len(text) > 512:
        raise Refusal('countries')
    try:
        countries = geoip.parse_countries(text)
    except ValueError:
        raise Refusal('countries') from None
    if (text.strip() and not countries) or 'ZZ' in countries:
        raise Refusal('countries')
    want = _integer(payload.get('want'), 1000)
    cap = _integer(payload.get('max_items', 5000), 5000)
    if cap < want:
        raise Refusal('invalid')
    return SimpleNamespace(
        collection=_identity(payload.get('collection_id')), profile=profile,
        profile_revision=_integer(payload.get('profile_revision'), 2**31 - 1),
        protocol=protocol, countries=countries, want=want, max_items=cap)


def _settings(payload, *, preview=False):
    if preview:
        if set(payload) - (_START_FIELDS - {'confirm'}):
            raise Refusal('invalid')
    elif set(payload) - _START_FIELDS or payload.get('confirm') is not True:
        raise Refusal('permission')
    return SimpleNamespace(
        **vars(_search_args(payload)),
        max_requests=_integer(payload.get('max_requests', 100), 1_000_000),
        max_bytes=_integer(payload.get('max_bytes', 8 * 1024**2), 1024**3),
        deadline=_integer(payload.get('deadline', 60), 86400),
        workers=_integer(payload.get('workers', 8), 64), rate=_integer(payload.get('rate', 8), 100))


def _saved_limits(payload):
    limit = payload.get('max_latency_ms')
    if 'max_latency_ms' in payload and (type(limit) not in (int, float) or not 0 < limit <= 600000):
        raise Refusal('invalid')
    minimum = payload.get('min_valid_seconds', 0)
    if type(minimum) is not int or not 0 <= minimum <= 86400:
        raise Refusal('invalid')
    return limit, minimum


def _saved(app, payload):
    stable = payload.get('stable_only', False)
    if set(payload) - _SAVED_FIELDS or type(stable) is not bool:
        raise Refusal('invalid')
    args = _search_args(payload)
    limit, minimum = _saved_limits(payload)
    if stable:
        # Keep the single-search schema while sharing the batch's rating and explanation.
        args.min_valid_seconds = minimum
        args.max_latency_ms = limit
        args.sort = 'latency'
        args.stable_only = True
        result = _read_groups(app, [args])
        row, = result.pop('groups')
        return dict(result, **row)
    # cached owns its read transaction. app.read_connection() would begin a nested one.
    with closing(db.connect(app.data / db.DB_FILENAME, read_only=True)) as conn:
        result = quick_find.cached(proxytool.Workbench(app.data, conn=conn), args, args.countries,
                                   cap=args.max_items, sort='latency', max_latency_ms=limit,
                                   min_valid_seconds=minimum)
    result.update(protocol=args.protocol, countries=sorted(args.countries), sort='latency', max_latency_ms=limit)
    return result


def _saved_batch(app, payload):
    """Use the same closed request schema and single snapshot as the private API."""
    from proxy_workbench.web.api import v1 as apiv1
    from ..own.search import match_batch as private_match_batch

    body = dict(payload)
    body.pop('action')
    collection = _identity(body.pop('collection_id', None))
    try:
        groups = private_match_batch.selections(collection, body)
    except apiv1.ApiError as exc:
        raise Refusal('countries' if exc.details.get('field') == 'countries' else 'invalid') from None
    seen = set()
    for group in groups:
        # Desktop's saved-only mode always lists the fastest measurements first.
        group.sort = 'latency'
        key = (group.protocol, group.countries, group.want, group.max_items,
               group.max_latency_ms, group.min_valid_seconds, group.stable_only)
        if key in seen:
            raise Refusal('duplicateFilter')
        seen.add(key)
    return _read_groups(app, groups)


def _read_groups(app, groups):
    from ..own.search import match_batch as private_match_batch

    with closing(db.connect(app.data / db.DB_FILENAME, read_only=True)) as conn:
        return private_match_batch.read(proxytool.Workbench(app.data, conn=conn), groups, timeout=15,
                                        explain_stability=True)


def _recent(conn):
    # Bound JSON work even for a long-lived installation. Use the existing
    # creation index rather than decoding every retained scope on each visit.
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='job'").fetchone():
        return []
    rows = conn.execute("""
        WITH candidates AS (
          SELECT id,state,collection_id,created_at,scope_json,kind,profile_id,profile_revision FROM job
          ORDER BY created_at DESC,id DESC LIMIT 200
        )
        SELECT j.id,j.state,c.name,j.created_at,c.id,j.profile_id,j.profile_revision,
               json_extract(j.scope_json,'$.filters.want'),json_type(j.scope_json,'$.filters.desktop_queue')
        FROM candidates j
        JOIN collections c ON j.collection_id=c.id AND c.archived_at IS NULL AND c.kind='private'
        WHERE j.kind='run' AND CASE WHEN json_valid(j.scope_json) THEN
          json_type(j.scope_json,'$.filters.desktop_find')='true' AND
          json_type(j.scope_json,'$.filters.cli_run') IS NULL AND
          json_type(j.scope_json,'$.filters.find_request') IS NULL AND
          json_type(j.scope_json,'$.filters.find_parent') IS NULL AND
          json_extract(j.scope_json,'$.collection_id')=j.collection_id AND
          json_extract(j.scope_json,'$.profile_id')=j.profile_id AND
          json_extract(j.scope_json,'$.profile_revision')=j.profile_revision AND
          json_type(j.scope_json,'$.filters.no_sources')='true' ELSE 0 END
        ORDER BY j.created_at DESC,j.id DESC LIMIT 20""")
    return [dict(id=key, state=state, name=name, created_at=created, collection_id=collection,
                 profile_id=profile, profile_revision=revision, requested=want if type(want) is int else None,
                 frozen=frozen == 'true')
            for key, state, name, created, collection, profile, revision, want, frozen in rows]


def _options(app):
    from ..results import quick_find_region
    choices = dict(collections=[], profiles=[], region=quick_find_region.desktop_catalog(app.data),
                   worker=app._job_runner is not None,
                   current=getattr(app, '_collection_find_job', None))
    conn = app.read_connection()
    if conn is None:
        return choices
    with closing(conn):
        recent = choices['recent'] = _recent(conn)
        if recent and not choices['current']:
            choices['current'] = recent[0]['id']
        for key, name, size in conn.execute("""
                SELECT c.id,c.name,count(m.endpoint_id) FROM collections c
                JOIN membership m ON m.collection_id=c.id AND m.origin IN ('manual','import')
                WHERE c.kind='private' AND c.archived_at IS NULL
                GROUP BY c.id ORDER BY c.name,c.id"""):
            choices['collections'].append(dict(id=key, name=name, size=size))
        seen = set()
        for key, name, revision in conn.execute("""
                SELECT id,name,revision FROM profiles WHERE archived_at IS NULL
                ORDER BY name,id,revision DESC"""):
            if type(key) is not str or type(revision) is not int or revision < 1:
                continue
            base = key.removesuffix(f'@{revision}')
            if not base or base == 'unprofiled' or '@' in base or (base, revision) in seen:
                continue
            seen.add((base, revision))
            choices['profiles'].append(dict(id=base, revision=revision, name=name or base))
    return choices


def _wizard_settings(app, payload):
    """Build one immutable web check. Never inherit source, account or header settings."""
    from proxy_workbench.sites import browser_check
    fields = dict(payload)
    if 'profile_id' in fields or 'profile_revision' in fields or fields.get('confirm') is not True:
        raise Refusal('permission')
    purpose = fields.pop('purpose', None)
    url = fields.pop('url', '')
    if purpose == 'telegram' and not url and fields.get('protocol') == 'socks5':
        target = dict(name='Telegram', url='https://telegram.org/', statuses=[200], contains='Telegram')
    elif purpose == 'youtube' and not url:
        target = dict(name='YouTube', url='https://www.youtube.com/generate_204', statuses=[204])
    elif purpose in ('site', 'extract', 'custom') and isinstance(url, str):
        try:
            parts = urlsplit(url)
            host = browser_check.normalize_domain(parts.hostname or '')
            canonical, origin = browser_check.parse_target_url(url, host)
            if origin[2] != 443 or '?' in url:
                raise ValueError
        except ValueError:
            raise Refusal('invalid_profile') from None
        target = dict(name=host, url=canonical, statuses=[200])
    else:
        raise Refusal('invalid_profile')
    args = SimpleNamespace(attempts=1, timeout=8, max_bytes=256 * 1024, fail_fast=True,
                           min_success=1.0, local_denylist=True, dnsbl=False)
    rules = proxytool.load_local_denylist(app.data)
    proxytool._require_readable_denylist(rules)
    config = proxytool.validate_targets([target], args, denylist=rules)
    digest = jobrunner._sample_profile_digest(config)
    key = 'quick-' + digest[:32]
    fields.update(profile_id=key, profile_revision=1)
    return _settings(fields), (key, target['name'], config, digest)


def _ensure_wizard_profile(conn, profile):
    key, name, config, digest = profile
    # Never overwrite an edited or archived revision or let an @1 row
    # shadow the content-addressed URL profile in resolve_profile.
    if conn.execute("SELECT 1 FROM profiles WHERE id=?", (key + '@1',)).fetchone():
        raise Refusal('changed')
    row = conn.execute('SELECT config,archived_at,revision FROM profiles WHERE id=?', (key,)).fetchone()
    if row:
        if row[1] is not None or row[2] != 1 or jobrunner._sample_profile_digest(json.loads(row[0])) != digest:
            raise Refusal('changed')
        return
    conn.execute('INSERT INTO profiles(id,name,config,digest,revision,created_at,is_default) VALUES(?,?,?,?,1,?,0)',
                 (key, name, json.dumps(config, sort_keys=True), digest, time.time()))


def _regional_review(wb, args, selection):
    from ..results import quick_find_region

    if type(selection) is not dict or set(selection) != {'country', 'revision'}:
        raise Refusal('invalid')
    if args.max_items > jobs.PROTECTED_QUEUE_LIMIT:
        raise Refusal('protected_queue_size')
    revision = _integer(selection['revision'], 2**53 - 1)
    approved = quick_find_region.desktop_selection(wb.data, selection['country'], revision)
    _, raw, config, named, minimum = quick_find._search_profile(wb, args)
    limits = quick_find._search_limits(args, args.max_items, region=approved[0])
    view = quick_find_region.review(approved, limits, config, named, minimum)
    identity = wb.conn.execute('SELECT created_at,revision FROM collections WHERE id=?', (args.collection,)).fetchone()
    digest = plan._digest([approved[0], jobrunner._sample_profile_digest(raw), tuple(identity),
                           args.collection, args.profile, args.profile_revision, args.protocol,
                           sorted(args.countries), args.want, limits, args.workers, args.rate])
    return approved[0], dict(region=view, review=digest)


def _preview(app, payload):
    fields = dict(payload)
    selection = fields.pop('region', None)
    args = _settings(fields, preview=True)
    conn = app.read_connection()
    if conn is None:
        raise Refusal('changed')
    with closing(conn):
        return _regional_review(proxytool.Workbench(app.data, conn=conn), args, selection)[1]


def seal_plan(wb, job, pending, started):
    """Bind the frozen queue and any signed limits in the submit transaction."""
    store = wb.jobs()
    api = bool(job.scope.filters.get('find_request'))
    pointer = plan._policy(wb, job, desktop=not api, api=api)[0]
    marker = {'digest': plan._digest(pointer), 'collection_revision': plan._collection_revision(wb, job)}
    regional = 'region' in job.scope.filters
    if regional:
        marker['approved_seq'] = store.last_seq(job.id)
    store.save_checkpoint(job.id, 'quick_plan', marker, emit=False)
    if regional:
        plan._save_execution(store, job, {'requests': 0, 'bytes': 0, 'seconds': time.monotonic() - started,
                                          'checked': 0, 'pending': pending, 'found': 0})
        _regional_pass(wb, job)


def _regional_pass(wb, job):
    """All protected regional searches share the same balance and crash reservations."""
    from ..results import quick_find_region

    store = wb.jobs()
    pin = job.scope.filters['region']
    quick_find_region.require_current(wb.data, pin)
    api = bool(job.scope.filters.get('find_request'))
    if api:
        from ..own.search import resume as private_find_resume
        check_operator = private_find_resume.require_dispatch(wb, job)
    if ((not api and job.idempotency_key) or job.scope.budgets['max_items'] > jobs.PROTECTED_QUEUE_LIMIT
            or any(job.scope.budgets[field] > pin['options'][field] for field in ('workers', 'rate'))):
        raise Refusal('changed')
    current = _validate(wb, [job], api=api)
    record = store.checkpoint(job.id, 'execution')
    if not record:
        raise Refusal('changed')
    protection = plan._protection(wb, job, current, record['state'], None)
    if api:
        protection.check_operator = check_operator
    saved = plan._settle_crash(store, job, current[3], record)
    review = plan._review(wb, job, current, saved)
    if review['status'] == 'wait':
        raise Refusal('cooldown')
    if review['status'] == 'rate' or saved.get('interruption', {}).get('limited'):
        raise Refusal('changed')
    return current, protection, saved


def dispatch_regional(runner, wb, job):
    """Accept only the queue revision explicitly confirmed by its submitting client."""
    store = wb.jobs()
    started = time.monotonic()
    try:
        with store._write():
            if (runner.scan is not None or job.kind != 'run' or not job.private_search
                    or store.job(job.id) != job or _marker(store, job).get('approved_seq') != store.last_seq(job.id)):
                raise Refusal('changed')
            current, protection, saved = _regional_pass(wb, job)
            version = wb.conn.execute('PRAGMA data_version').fetchone()[0]
            limits, left = plan._budgets(job, current[3], saved)
            pending = store.unfinished(job.id)
            preparation = time.monotonic() - started
            left['seconds'] = max(0, left['seconds'] - preparation)
            saved = dict(saved, seconds=saved['seconds'] + preparation)
            dispatch = pending and saved['found'] < job.scope.filters['want'] and min(left.values()) > 0
            if not dispatch:
                reason = 'want_reached' if pending else None
                if min(left.values()) <= 0:
                    reason = 'DEADLINE_EXCEEDED' if not left['seconds'] else 'E_LIMIT_BUDGET'
                    saved.update(seconds=min(saved['seconds'], limits['max_seconds']), budget_remaining=left,
                                 stop_reason=reason)
                    plan._save_execution(store, job, saved)
                plan._finish_without_dispatch(store, job, pending, reason)
        if dispatch:
            plan._Pass(wb, job, current, saved, left, version, protection).execute(
                job.scope.filters['want'], runner=runner)
    except jobs.Busy:
        raise
    except Exception:
        # Keep the original receipt intact on policy, profile or checkpoint failures.
        wb.conn.rollback()
        if store.job(job.id).state in ('queued', 'running'):
            store.pause(job.id, reason_code='E_CONFLICT_REVISION')
    return dict(job_id=job.id, state=store.job(job.id).state)


def require_ready(wb, args):
    """A fresh submission must honor the previous service pause."""
    previous = wb.conn.execute("""
        SELECT id FROM job WHERE collection_id=? AND profile_id=? AND profile_revision=?
        AND kind='run' ORDER BY created_at DESC,id DESC LIMIT 1""",
        (args.collection, args.profile, args.profile_revision)).fetchone()
    if previous:
        counters = (wb.jobs().checkpoint(previous[0], 'execution') or {}).get('state') or {}
        if (counters.get('next_attempt_at') or 0) > wb.clock():
            raise Refusal('cooldown')


def _start(app, payload):
    regional = 'region' in payload and payload.get('action') == 'start'
    if regional:
        payload = dict(payload)
        selection = payload.pop('region')
        review = payload.pop('review', None)
        if payload.pop('confirm_region', None) is not True:
            raise Refusal('permission')

    if payload.get('action') == 'wizard':
        args, wizard = _wizard_settings(app, payload)
    else:
        args, wizard = _settings(payload), None
    if app._job_runner is None:
        raise Refusal('worker')
    started = time.monotonic()
    geo = geoip.CountryDB.load_optional(geoip.default_path(app.data)) if args.countries else None
    with app.collection_write() as conn:
        wb = proxytool.Workbench(app.data, conn=conn)
        store = wb.jobs()
        with store._write():
            previous = getattr(app, '_collection_find_job', None)
            if (previous and store.job(previous).state in ('queued', 'running')
                    or any(row['state'] in ('queued', 'running') for row in _recent(conn))):
                raise Refusal('busy')
            require_ready(wb, args)
            if wizard:
                _ensure_wizard_profile(conn, wizard)
            pin = None
            if regional:
                pin, view = _regional_review(wb, args, selection)
                if view['review'] != review:
                    raise Refusal('region_changed')
            job, selected, _, _ = quick_find._queue(wb, args, args.countries, geo, started, desktop=True, region=pin)
            seal_plan(wb, job, len(selected), started)
        app._collection_find_job = job.id
    jobrunner.notify_queued(app.data / db.DB_FILENAME, job)
    return dict(job_id=job.id, state=job.state, requested=args.want, eligible=len(selected),
                profile_id=job.profile_id, profile_revision=job.profile_revision)


def _owned(store, key):
    job = store.job(key)
    flags = job.scope.filters
    if (job.kind != 'run' or job.cli_owned or 'find_request' in flags or 'find_parent' in flags
            or flags.get('desktop_find') is not True or flags.get('no_sources') is not True
            or (job.profile_id, job.profile_revision) != (job.scope.profile_id, job.scope.profile_revision)
            or job.collection_id != job.scope.collection_id):
        raise Refusal('changed')
    return job


def _marker(store, job):
    return (store.checkpoint(job.id, 'quick_plan') or {}).get('state') or {}


def _chain(store, job):
    """Follow only paired, committed links. Earlier reports never include a later approval."""
    chain = [job]
    if job.scope.filters.get('desktop_queue') is not True:
        return chain
    seen = {job.id}
    while True:
        parent = _marker(store, job).get('previous')
        if not parent:
            if job.idempotency_key:
                raise Refusal('changed')
            return chain[::-1]
        if parent in seen or job.idempotency_key != 'quick-advance:' + parent:
            raise Refusal('changed')
        earlier = _owned(store, parent)
        if (earlier.scope.canonical() != job.scope.canonical() or earlier.state != 'succeeded'
                or _marker(store, earlier).get('next') != job.id):
            raise Refusal('changed')
        seen.add(parent)
        chain.append(earlier)
        job = earlier


def _validate(wb, chain, *, api=False):
    store = wb.jobs()
    root = chain[0]
    if _marker(store, root).get('collection_revision') != plan._collection_revision(wb, root):
        raise Refusal('changed')
    after = None
    for job in chain:
        current = plan._policy(wb, job, desktop=not api, api=api)
        selected = current[1]
        if (plan._digest(current[0]) != _marker(store, job).get('digest')
                or after is not None and (not selected or min(selected) <= after)
                or job != chain[-1] and (len(selected) != job.scope.budgets['max_items'] or store.unfinished(job.id))):
            raise Refusal('changed')
        after = max(selected, default=None)
    return current


def dispatch_goal(wb, job):
    """Revalidate the sealed queue after waiting for the worker or resuming from pause."""
    store = wb.jobs()
    with store._write():
        chain = _chain(store, job)
        current = _validate(wb, chain)
        if len(chain) == 1:
            return job.scope.filters['want']
        # A missing or rolled-back handoff must never restore the full allowance.
        prior = (store.checkpoint(chain[-2].id, 'execution') or {}).get('state') or {}
        saved = (store.checkpoint(job.id, 'execution') or {}).get('state') or {}
        plan._budgets(job, current[3], prior)
        plan._budgets(job, current[3], saved)
        if any(saved[key] < prior[key] for key in ('requests', 'bytes', 'seconds')):
            raise Refusal('changed')
        remaining = _combined(wb, wb.conn, chain[:-1])['missing']
        if not remaining:
            raise Refusal('changed')
        return remaining


def _next_queue(wb, chain, state, *, preview):
    store = wb.jobs()
    job = chain[-1]
    if ('region' in job.scope.filters or job.scope.filters.get('desktop_queue') is not True or job.state != 'succeeded'
            or _marker(store, job).get('next') or store.unfinished(job.id)):
        raise Refusal('changed')
    if service_stop(state, now=time.time(), started=job.created_at).get('next_attempt_at') is not None:
        raise Refusal('cooldown')
    current = _validate(wb, chain)
    _, left = plan._budgets(job, current[3], state)
    members = plan._next_members(wb, chain[0], job, current[1], state, left, preview=preview)
    return members, left


def _resume(app, key, seq, *, advance=False, review=None):
    if app._job_runner is None:
        raise Refusal('worker')
    if type(seq) is not int or seq < 0:
        raise Refusal('invalid')
    with app.collection_write() as conn:
        wb = proxytool.Workbench(app.data, conn=conn)
        store = wb.jobs()
        with store._write():
            job = _owned(store, key)
            if job.state != ('succeeded' if advance else 'paused') or store.last_seq(key) != seq:
                raise Refusal('changed')
            recent = _recent(conn)
            if any(row['state'] in ('queued', 'running') for row in recent) or store.jobs(state='running', limit=1):
                raise Refusal('busy')
            state = (store.checkpoint(key, 'execution') or {}).get('state') or {}
            if (state.get('next_attempt_at') or 0) > time.time():
                raise Refusal('cooldown')
            if 'region' in job.scope.filters:
                if advance or review != plan._digest([job.id, job.input_digest, seq]):
                    raise Refusal('permission')
                _regional_pass(wb, job)
                queued = store.resume(key, expected_seq=seq)
                marker = dict(_marker(store, job), approved_seq=store.last_seq(key))
                store.save_checkpoint(key, 'quick_plan', marker, emit=False)
            elif review is not None:
                raise Refusal('changed')
            elif advance:
                if key != getattr(app, '_collection_find_job', None) and not any(row['id'] == key for row in recent):
                    raise Refusal('changed')
                chain = _chain(store, job)
                members, left = _next_queue(wb, chain, state, preview=False)
                if not members or not _combined(wb, conn, chain)['missing']:
                    raise Refusal('changed')
                queued, _ = plan._successor(wb, job, members, state, left, desktop=True)
            else:
                if 'interruption' in state or store.has_search_pause(key):
                    from ..health import outage_retry
                    if not outage_retry.resume_ready(wb, job, state):
                        raise Refusal('changed')
                jobrunner.check_desktop_queue(conn, job)
                if job.scope.filters.get('desktop_queue') is True:
                    dispatch_goal(wb, job)
                else:
                    profile, revision, raw = jobrunner.resolve_profile(wb, job.profile_id, job.profile_revision, active=True)
                    if ((profile, revision) != (job.profile_id, job.profile_revision) or
                            jobrunner._sample_profile_digest(raw) != job.scope.profile_digest):
                        raise Refusal('changed')
                queued = store.resume(key, expected_seq=seq)
        app._collection_find_job = queued.id
    jobrunner.notify_queued(app.data / db.DB_FILENAME, queued)
    return dict(job_id=queued.id, state=queued.state)


def _stop(app, key):
    # The worker owns workbench.lock. Send its usual durable cancellation
    # on another connection so stop cannot queue behind the running check.
    with closing(db.connect(app.data / db.DB_FILENAME)) as conn:
        store = jobs.JobStore(conn)
        with store._write():
            job = _owned(store, key)
            if not job.terminal:
                job = store.cancel(key)
    return dict(job_id=key, state=job.state)


def _combined(app, conn, chain, *, now=None):
    return _results(app, conn, chain[-1], now=now, history=chain)


def _results(app, conn, job, *, now=None, history=None, want=None, poll=None, sort=None, max_latency_ms=None,
             min_valid_seconds=0, stable_principal=None):
    """The caller validates each queue in history against the same approved scope."""
    from ..own.search import matches as private_matches

    flags = job.scope.filters
    if want is None:
        want = flags['want']
    _integer(want, 1000)
    if (history is not None and not conn.in_transaction) or job.collection_id != job.scope.collection_id:
        raise Refusal('changed')
    if not conn.execute("SELECT 1 FROM collections WHERE id=? AND kind='private' AND archived_at IS NULL",
                        (job.collection_id,)).fetchone():
        raise Refusal('changed')
    wb = proxytool.Workbench(app.data, conn=conn)
    profile, revision, raw = jobrunner.resolve_profile(wb, job.profile_id, job.profile_revision, active=True)
    if ((profile, revision) != (job.profile_id, job.profile_revision)
            or jobrunner._sample_profile_digest(raw) != job.scope.profile_digest):
        raise Refusal('changed')
    config, named, _ = jobrunner._scan_config(wb, raw)
    minimum = jobrunner._saved_min_success(raw) if named is None else 0.0
    countries = flags['countries']
    geo = geoip.CountryDB.load_optional(geoip.default_path(app.data)) if countries else None
    # Both the Desktop reader and API hold a single read snapshot. Page the
    # finished queue without retaining every matching address in Python.
    ratings = None
    desktop_read = flags.get('desktop_find') is True and flags.get('no_sources') is True
    if conn.in_transaction and (history is not None or desktop_read or (flags.get('find_request') and now is not None)):
        now = time.time() if now is None else now
        queues = (job,) if history is None else history
        if stable_principal is not None:
            from ..results.result_stability import PrivateRatings
            ratings = PrivateRatings(conn, config, private_matches.result_scope(job, config), now, stable_principal)
        accepted = private_matches.accepted(wb, job, queues, config, minimum, now, geo, want, poll=poll,
                                            sort=sort, max_latency_ms=max_latency_ms,
                                            min_valid_seconds=min_valid_seconds, ratings=ratings)
        if accepted is None:
            return None
    else:
        if sort is not None or max_latency_ms is not None or min_valid_seconds or stable_principal is not None:
            raise Refusal('changed')
        _, _, selected = quick_find._selection(conn, job.collection_id, flags['protocol'], countries, geo,
                                               owned_only=True, finished_job=job)
        now = time.time() if now is None else now
        accepted = quick_find._accepted(wb, job, selected, config, minimum, now)
    items = heapq.nsmallest(want, accepted, key=private_matches.order(sort))
    result = dict(items=items, as_of=now, found=len(items), missing=want - len(items),
                  reused=sum(item['reused'] for item in items))
    if ratings is not None:
        result['stable_only'] = True
        if math.isfinite(ratings.until):
            result['history_until'] = ratings.until
    return result


def _current(result, at, *, min_valid_seconds=0):
    # A slow snapshot can outlive an observation. Also fail closed on clock rollback.
    cutoff = at + min_valid_seconds
    items = [item for item in result['items'] if result['as_of'] <= at and item['valid_until'] > cutoff]
    want = result['found'] + result['missing']
    result.update(items=items, as_of=at, found=len(items), missing=want - len(items),
                  reused=sum(item['reused'] for item in items))
    return result


def _common(app, payload):
    """Read only the selected recent Desktop queues, in one read-only transaction."""
    from proxy_workbench.web.api.v1_validation import MATCH_GROUP_LIMIT, MATCH_TOTAL_LIMIT
    from ..results.match_union import common_matches

    keys = payload.get('job_ids')
    if (set(payload) - {'action', 'job_ids', 'want', 'match_limit', 'max_latency_ms', 'min_valid_seconds'}
            or type(keys) is not list or not 2 <= len(keys) <= MATCH_GROUP_LIMIT
            or len({_identity(key) for key in keys}) != len(keys)):
        raise Refusal('invalid')
    want = _integer(payload.get('want'), MATCH_TOTAL_LIMIT // len(keys))
    cap = _integer(payload.get('match_limit', MATCH_TOTAL_LIMIT), MATCH_TOTAL_LIMIT)
    if cap < want:
        raise Refusal('invalid')
    latency, minimum = _saved_limits(payload)
    conn = app.read_connection()
    if conn is None:
        raise Refusal('changed')
    with closing(conn):
        if not conn.in_transaction or not set(keys).issubset(row['id'] for row in _recent(conn)):
            raise Refusal('changed')
        wb = proxytool.Workbench(app.data, conn=conn)
        store = wb.jobs()
        selected = [_owned(store, key) for key in keys]
        if len({job.collection_id for job in selected}) != 1:
            raise Refusal('changed')
        inputs = []
        for job in selected:
            flags = job.scope.filters
            if not (job.terminal or job.state == 'paused') or flags.get('desktop_queue') is not True:
                raise Refusal('changed')
            goal = _integer(flags.get('want'), MATCH_TOTAL_LIMIT)
            if goal > _integer(job.scope.budgets.get('max_items'), 5000):
                raise Refusal('changed')
            if want > goal:
                raise Refusal('invalid')
            chain = _chain(store, job)
            _validate(wb, chain)
            if 'region' in flags:
                from ..results import quick_find_region
                quick_find_region.require_current(app.data, flags['region'])
            inputs.append((chain, min(goal, cap)))

        def read(chain, limit, now):
            return _results(app, conn, chain[-1], history=chain, now=now, want=limit, sort='latency',
                            max_latency_ms=latency, min_valid_seconds=minimum)

        now = time.time()
        batch = []
        total = 0
        for chain, limit in inputs:
            sample = read(chain, limit, now)
            total += sample['found']
            if total > MATCH_TOTAL_LIMIT:
                raise Refusal('commonLimit')
            batch.append(sample)
        # A slow later queue can age an earlier winner out of its list.
        # Refill once in this snapshot before enforcing the final boundary.
        at = time.time()
        if at < now:
            raise Refusal('changed')
        for index, (chain, limit) in enumerate(inputs):
            if any(row['valid_until'] <= at + minimum for row in batch[index]['items']):
                batch[index] = read(chain, limit, at)
        final = time.time()
        if final < at:
            raise Refusal('changed')
        for sample in batch:
            _current(sample, final, min_valid_seconds=minimum)
        if sum(sample['found'] for sample in batch) > MATCH_TOTAL_LIMIT:
            raise Refusal('commonLimit')
        result = common_matches(batch, want, 'latency')
        result.update(cached_only=True, requested=want, collection_id=selected[0].collection_id,
                      min_valid_seconds=minimum, max_latency_ms=latency, sort='latency',
                      match_limit=payload.get('match_limit'))
        return result


def _read(app, key, *, result):
    conn = app.read_connection()
    if conn is None:
        raise Refusal('changed')
    with closing(conn):
        store = jobs.JobStore(conn)
        job = _owned(store, key)
        progress = store.queue_progress(job)
        execution = (store.checkpoint(key, 'execution') or {}).get('state') or {}
        eta = store._run_eta_snapshot(job, execution=execution, progress=progress)
        flags = job.scope.filters
        target = flags['want']
        chain = _chain(store, job)
        found = eta['found'] or 0
        prior = (len(chain) - 1) * job.scope.budgets.get('max_items', 0)
        for previous in chain[:-1]:
            counts = store._run_eta_snapshot(previous)
            found += counts['found'] or 0
            for name in ('new_checks', 'reused_checks'):
                eta[name] = None if None in (eta[name], counts[name]) else eta[name] + counts[name]
        found = min(target, found)
        stop = execution.get('stop_reason')
        reason = ('target' if stop in ('RATE_LIMITED', 'TARGET_UNAVAILABLE') else
                  'network' if stop in ('LOCAL_NETWORK_UNAVAILABLE', 'NETWORK_UNCERTAIN', 'INCONCLUSIVE') else
                  'deadline' if stop == 'DEADLINE_EXCEEDED' else
                  'budget' if stop == 'E_LIMIT_BUDGET' else
                  'empty' if progress['total'] == 0 else 'short')
        report = dict(job_id=job.id, state=job.state, last_seq=progress['last_seq'], collection_id=job.collection_id, profile_id=job.profile_id,
                      profile_revision=job.profile_revision, protocol=flags['protocol'], countries=flags['countries'],
                      requested=target, eligible=prior + progress['total'], checked=prior + progress['finished'],
                      pending=progress['unfinished'], found=found, missing=max(0, target - found),
                      new_checks=eta['new_checks'], reused_checks=eta['reused_checks'],
                      eta_s=None if prior else eta['eta_goal_s'], reason=reason, can_advance=False,
                      limits={key: job.scope.budgets[key] for key in
                              ('max_seconds', 'max_requests', 'max_bytes', 'workers', 'rate')})
        if 'max_items' in job.scope.budgets:
            report['limits']['max_items'] = job.scope.budgets['max_items']
        for field in ('requests', 'bytes', 'seconds', 'next_attempt_at'):
            value = execution.get(field)
            if type(value) in (float, int) and 0 <= value <= 2**53 and math.isfinite(value):
                report[field] = value
        if 'region' in flags:
            from ..results import quick_find_region
            pin = flags['region']
            try:
                approved = quick_find_region.require_current(app.data, pin)
                _, _, config = jobrunner.resolve_profile(proxytool.Workbench(app.data, conn=conn),
                                                         job.profile_id, job.profile_revision, active=True)
                if jobrunner._sample_profile_digest(config) != job.scope.profile_digest:
                    raise Refusal('changed')
                report.update(quick_find_region.summary(approved, job, config))
                if execution and 'inflight_hold' not in execution:
                    report['remaining'] = plan._budgets(job, None, execution)[1]
                if job.state == 'paused':
                    report['review'] = plan._digest([job.id, job.input_digest, progress['last_seq']])
            except Refusal:
                report['region'] = dict(country=pin['country'], revision=pin['revision'], unavailable=True)
        if result:
            if not job.terminal and job.state != 'paused':
                raise Refusal('busy')
            report.update(_combined(app, conn, chain))
            if report['missing'] and flags.get('desktop_queue') is True:
                wb = proxytool.Workbench(app.data, conn=conn)
                try:
                    members, _ = _next_queue(wb, chain, execution, preview=True)
                    report['can_advance'] = bool(members)
                except Refusal:
                    # Changed rights can preclude more checks while other results remain usable.
                    pass
            _current(report, time.time())
            if report['found'] < min(target, found):
                report['reason'] = 'expired'
        return report


def _manual_clash(items):
    """A local selection only. No gateway, background URL tests or DIRECT rule."""
    from ..export import formats
    proxies = []
    for row in items:
        scheme, host, port = formats.split(row['proxy'])
        if scheme in formats.CLASH_TYPES:
            proxies.append(dict(name=f'private-{len(proxies) + 1}', type=formats.CLASH_TYPES[scheme],
                                server=host, port=port))
        if len(proxies) == formats.CLASH_LIMIT:
            break
    if not proxies:
        return ''
    return json.dumps({'mixed-port': 7890, 'allow-lan': False, 'mode': 'rule', 'proxies': proxies,
                       'proxy-groups': [dict(name='private', type='select', proxies=[p['name'] for p in proxies])],
                       'rules': ['MATCH,private']}, ensure_ascii=False, indent=2) + '\n'


def handler(app, payload):
    """Respond to authenticated local POSTs with fixed error codes and a narrow result shape."""
    try:
        if type(payload) is not dict:
            raise Refusal('invalid')
        action = payload.get('action')
        if payload == {'action': 'options'}:
            value = _options(app)
        elif action == 'saved':
            value = _saved(app, payload)
        elif action == 'saved_batch':
            value = _saved_batch(app, payload)
        elif action == 'common':
            value = _common(app, payload)
        elif action == 'region_preview':
            value = _preview(app, payload)
        elif action == 'resume' and set(payload) == {
                'action', 'job_id', 'last_seq', 'confirm', 'confirm_region', 'review'}:
            if (payload['confirm'] is not True or payload['confirm_region'] is not True
                    or type(payload['review']) is not str):
                raise Refusal('permission')
            value = _resume(app, _identity(payload['job_id']), payload['last_seq'], review=payload['review'])
        elif action in ('start', 'wizard'):
            value = _start(app, payload)
        elif action in ('resume', 'advance') and set(payload) == {'action', 'job_id', 'last_seq', 'confirm'}:
            if payload['confirm'] is not True:
                raise Refusal('permission')
            value = _resume(app, _identity(payload['job_id']), payload['last_seq'], advance=action == 'advance')
        elif action in ('status', 'result', 'clash', 'stop') and set(payload) == {'action', 'job_id'}:
            key = _identity(payload['job_id'])
            if key != getattr(app, '_collection_find_job', None):
                conn = app.read_connection()
                if conn is None:
                    raise Refusal('changed')
                with closing(conn):
                    if not any(row['id'] == key for row in _recent(conn)):
                        raise Refusal('changed')
            value = _stop(app, key) if action == 'stop' else _read(app, key, result=action in ('result', 'clash'))
            if action == 'clash':
                value['clash'] = _manual_clash(value['items'])
        else:
            raise Refusal('invalid')
        return dict(ok=True, **value)
    except Refusal as exc:
        code = {'worker_busy': 'busy', 'unknown_collection': 'changed',
                'unknown_profile_revision': 'changed'}.get(str(exc), str(exc))
        if code.startswith('plan_') or code == 'stale_advance':
            code = 'changed'
    except (jobs.JobNotFound, jobs.Validation, jobs.Conflict, jobs.StateConflict):
        code = 'changed'
    except (jobs.Busy, RuntimeError):
        code = 'busy'
    except Exception:
        code = 'unavailable'
    return dict(ok=False, code=code)

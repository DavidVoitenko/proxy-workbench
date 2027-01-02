"""Run the resumable measurement pipeline for a collection and persist its results.

Keep the built-in checker as the original default argument. Resolve hooks for
selection, scheduling, measurements and storage separately for every run.
"""
from __future__ import annotations

import hashlib
from itertools import islice
import json
import random
import sqlite3
import sys

from proxy_workbench.base import admission as core, diagnostics
from proxy_workbench.network import pace
from proxy_workbench.base.storage import db as schema
from proxy_workbench.base.i18n import tr
from . import probe_transport
from .open_network import (
    CANARY_MIN_CANDIDATES, CANARY_PROXIES, CANARY_TIMEOUT_S, check_open_network,
    has_public_candidates, warning_text,
)
from .pipeline import MeasurementDeferred
from .probe_results import _config_needs_cert_check, check_proxy
from .probe_runtime import _CheckRun
from .reputation import Denylist
from .saved_measurements import _has_late_lists, _often_listed, _only_late
from .workbench import WorkbenchError


#: An address with no credentials still has an access identity, and a named one:
#: an empty id is indistinguishable from a row that never recorded who measured
#: it, and admission refuses that.  The web
#: surface reads the same identity (``gui.App.snapshot_access``); the two have to
#: name the same thing or the table and the engine disagree about which rows
#: exist at all.
PUBLIC_ACCESS_ID = 'default'
PUBLIC_ACCESS = core.Access(PUBLIC_ACCESS_ID, 1)


def as_access(value):
    """One access identity in the shape the admission contract reads.

    The vault's record (`secrets.Access`) and the contract's own `core.Access` are
    two dataclasses with the same meaning, and passing the vault's one used to
    raise `AttributeError: 'Access' object has no attribute 'access_id'` at the
    first row: a caller that had a real credential identity could not measure
    with it.  The credential value is never touched here -- only the identity and
    its revision travel into a row.
    """
    from .engine import PUBLIC_ACCESS

    if value is None:
        return PUBLIC_ACCESS
    if isinstance(value, core.Access):
        return value
    identifier = getattr(value, 'access_id', None) or getattr(value, 'id', None)
    if isinstance(identifier, str) and identifier:
        return core.Access(identifier, int(getattr(value, 'access_revision', 0) or 0))
    if isinstance(value, (tuple, list)) and len(value) == 2:
        return core.Access(str(value[0]), int(value[1] or 0))
    raise ValueError('Не удалось прочитать идентичность доступа: ожидается Access, '
                     '(access_id, access_revision) или None')


def _unanswered(row):
    """Whether the last request of a check got no HTTP status at all."""
    samples = row.get('samples') if isinstance(row, dict) else None
    return bool(samples) and not samples[-1].get('ok') and samples[-1].get('status') is None


# The measurement row is written with every key column named:
# a positional insert breaks the moment a migration adds a column, which is
# exactly how a stale binary is stopped from writing into a newer schema.
_RESULT_VALUES = '''INTO results(
    profile, proxy, payload, endpoint_id, access_id, access_revision,
    profile_id, profile_revision, checked_at, valid_until, error_code, error_stage, job_id,
    observation_id)
    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)'''
INSERT_RESULT = 'INSERT OR REPLACE ' + _RESULT_VALUES
# On current databases a recheck changes the measurement, not its key.
# Preserve the row and its stable index entries instead of deleting it.
UPSERT_RESULT = 'INSERT ' + _RESULT_VALUES + '''
    ON CONFLICT(profile_id,profile_revision,access_id,access_revision,endpoint_id)
    DO UPDATE SET profile=excluded.profile, proxy=excluded.proxy,
        payload=excluded.payload, observation_id=excluded.observation_id,
        checked_at=excluded.checked_at, valid_until=excluded.valid_until,
        error_code=excluded.error_code, error_stage=excluded.error_stage, job_id=excluded.job_id'''


# Give a waiting pause/cancel and progress readers a turn during a slow
# check without committing every individual result in a busy stream.
SCAN_IDLE_COMMIT_S = 0.15
SCAN_CHECKPOINT_S = 1.0


# Keep the actual built-in runner distinct from injected probes. A custom
# runner can have its own attempt counts and timeout contract.
_HTTP_CHECKER = check_proxy


async def scan(db, config, *, workers=128, rate=100, recheck=False, probe=_HTTP_CHECKER, progress=True, on_progress=None, min_success=2/3, screen=None, denylist=None, min_anonymity='any', protocol='all', max_latency=None,
               countries=(), country_exclude=(), country_basis='endpoint', country_unknown='exclude',
               country_of=None, want=0, recheck_passing=False, prefilter=0, prefilter_timeout=3,
               exclude_hosting=False, exclude_socks4=False, provider_of=None, run_state=None,
               collection_id=None, profile_revision=1, max_age_seconds=None, profile_id=None,
               access=None, job_id=None, job_store=None, deadline_s=None,
               max_requests=None, max_bytes=None, count_what='endpoint', cancel_on_goal=False,
               max_per_host=1, more_ports=0, min_host_interval_s=0.0, target_inflight=2, expensive_probe=None,
               open_job=None, service_limits=None, include_finished=False, on_checkpoint=None,
               _batches=None, _gui_progress=False, _finished_only=False, _after_item_rowid=None,
               _scheduled_quarantine=False, site_guard=None, _recovery_run=None,
               check_certificates=None, canary_proxies=None, canary_min_candidates=CANARY_MIN_CANDIDATES):
    """Check every pending candidate of the profile.

    The run *is* the chain of ``proxies/checks/pipeline.py`` — the same ``Pipeline``,
    ``Budgets``, ``ResourceGate``, ``AdaptiveConcurrency``, ``HostLimiter``,
    ``TargetPolicy``, ``Ledger`` and ``FindPolicy`` the module documents, driven
    by ``run``'s own sources and runners.  Nothing here re-implements a rule that
    already has one owner: the worker count is derived from the descriptor and
    RAM budgets rather than taken from ``--workers`` as a constant, the request
    and byte totals are reserved before a measurement and charged with what it
    really spent, per-host and per-target limits hold, and the three units of
    ``--want`` are three different numbers.

    The stages, from cheap to expensive:

    * ``cheap`` — a TCP connect, when ``prefilter`` is on.  Most public
      addresses are dead, and dropping them there is far faster than a full
      request with its own connect timeout.  ``prefilter`` is how many connects
      may wait at once, beside the full checks and as far as the descriptors go.
    * ``basic`` — the reputation screen and then one request through every
      target of the profile.  This is ``probe``, unchanged, so a caller that
      injects its own probe still gets exactly the measurements it injected.
    * ``expensive`` — ``expensive_probe``, when the caller supplies one: the
      judge and the bandwidth download, the two things only a proxy that already
      works may cost.  They are a separate stage so that somebody else's service
      and a body-sized download are bounded by the per-target limits and by the
      run's byte budget instead of sitting outside them.

    ``job_store`` hands the run to the persistent lifecycle of ``proxies/jobs/store.py``: the
    queue, the per-item states and the events come from there, so a cancel, a
    crash or a restart keeps the last completed result and the queue of
    unfinished items.  ``deadline_s``, ``max_requests`` and
    ``max_bytes`` are the resource budgets of ``proxies/checks/pipeline.py`` -- one global
    time and one request/byte ceiling instead of ``attempts x targets`` per
    address.

    ``open_job`` registers the job once the scope is known, for a run whose
    queue only this function can name (a ``--watch`` round re-checks the
    addresses that pass): it is called with the addresses the run will measure
    and returns the job id.

    The durable worker saves on_checkpoint counters on this connection
    before the transaction containing the corresponding results commits.
    """
    from .engine import (
        CANDIDATE_PAGE, EXPENSIVE_TARGET, EndpointConcurrency, HostSpread, MIN_FRESHNESS_SECONDS,
        SCAN_CHECKPOINT_S, SCAN_IDLE_COMMIT_S, _already_canonical, _candidate_batches, _candidate_line_bytes,
        _check_budgets, _check_workers, _collection_window, _finished_job_measurements, _finished_probe,
        _job_window, _network_down, _number, _observation_access_store, _prior_successes, _requests_per_item,
        _require_readable_denylist, _scoped_measurements, _worked, as_access, asyncio, blocked_result,
        candidate_pages, country_criterion, ensure_collection, exit_address_of, exit_address_possible,
        finish_job_item, ip_literal, is_hosting, local_denial, local_os_error, make_policy, matches_selection,
        measurement_bytes, measurement_requests, policy_min_success, proxy_client, proxy_protocol, reachable,
        record_observation, reputation_status, result_allowed, snapshot_network, time, unreachable_result,
        verdict_blocks,
    )

    limiter = _recovery_run or (_batches.limiter if _batches is not None else None)
    if limiter is None:
        limiter = _CheckRun(rate, config, prepare_plan=probe is _HTTP_CHECKER or service_limits is not None,
                            min_success=min_success, service_limits=service_limits)
    if _batches is not None:
        _batches.limiter = limiter
    limiter.max_latency = max_latency
    limiter.site_guard = site_guard
    denylist = denylist or Denylist.empty()
    policy = config.get('reputation', {})
    strict = bool(policy.get('strict', False))
    active_denylist = denylist if policy.get('local_enabled', True) else None
    _require_readable_denylist(active_denylist)
    if active_denylist and active_denylist.rules and policy.get('denylist_digest') != active_denylist.digest:
        # A queued profile can predate an edit to the rule file. Attribute
        # the rejection to the actual rules without changing profile identity.
        policy = make_policy(policy, active_denylist)
    if not config.get('anonymity'):
        min_anonymity = 'any'
    encoded = json.dumps(config, sort_keys=True)
    profile = profile_id or hashlib.sha256(encoded.encode()).hexdigest()[:20]
    db.execute('INSERT OR IGNORE INTO profiles(id, config, digest, created_at) VALUES (?, ?, ?, ?)',
               (profile, encoded, profile, time.time()))
    countries = frozenset(countries or ())
    country_of = country_of or (lambda proxy: None)
    # The scope is fixed here and pinned into every row: the same collection, the
    # same profile revision and the same access revision must be visible to the
    # GUI, the API and the gateway, or a consumer could mix two measurements.
    collection_id = ensure_collection(db, collection_id)
    limiter.check_certificates_allowed = (
        check_certificates is not False
        and config.get('check_certificates') is not False
        and max_requests is None
        and site_guard is None
        and (collection_id == schema.PUBLIC_COLLECTION_ID or config.get('check_certificates') is True)
    )
    builtin_cert_probe = (
        (probe is _HTTP_CHECKER or getattr(probe, '_uses_http_checker', False) is True)
        and proxy_client is probe_transport.proxy_client
    )
    cert_fresh_required = (
        limiter.check_certificates_allowed
        and builtin_cert_probe
        and collection_id == schema.PUBLIC_COLLECTION_ID
        and _config_needs_cert_check(config)
    )
    access = as_access(access)
    network_id = snapshot_network(config)
    # The same criterion the export uses, so a row the check narrows and a row
    # the export drops are the same row for the same reason.
    criterion = country_criterion(countries, country_exclude, country_basis, country_unknown)
    admission_policy = core.Policy(
        max_age_seconds=float(max_age_seconds if max_age_seconds else MIN_FRESHNESS_SECONDS),
        min_success=policy_min_success(min_success), min_anonymity=min_anonymity, strict=strict,
        countries=countries, denied=frozenset(active_denylist.proxies) if active_denylist else frozenset(),
        max_latency_ms=max_latency,
        country_criterion=criterion, exit_country_of=country_of,
        deny_match=active_denylist.match if active_denylist is not None else None,
        protocol_of=proxy_protocol, country_of=country_of,
        hosting_of=(lambda proxy: is_hosting(proxy, provider_of)) if exclude_hosting else None,
        exclude_hosting=bool(exclude_hosting))
    engine = core.AdmissionEngine(admission_policy)
    frozen_candidates = None
    finished_candidates = set()
    if job_id is not None and job_store is not None:
        from ..jobs.store import TERMINAL_ITEM_STATES
        frozen_candidates = set()
        removed = False
        tail, params = '', (collection_id, job_id)
        if _scheduled_quarantine:
            # Deferred calendar rows have no measurement to count as checked.
            tail = " AND NOT (j.state='blocked' AND j.error_code IS 'E_PUBLIC_QUARANTINE')"
        if _after_item_rowid is not None:
            tail, params = tail + ' AND j.rowid>?', (*params, _after_item_rowid)
        for canonical, item_state, missing in db.execute(
                'SELECT e.canonical, j.state, m.endpoint_id IS NULL FROM job_item j '
                'LEFT JOIN endpoints e ON e.id=j.endpoint_id '
                'LEFT JOIN membership m ON m.endpoint_id=j.endpoint_id AND m.collection_id=? '
                'WHERE j.job_id=?' + tail, params):
            if _finished_only and item_state not in TERMINAL_ITEM_STATES:
                continue
            if not canonical or missing:
                removed |= item_state not in TERMINAL_ITEM_STATES
                continue
            frozen_candidates.add(canonical)
            if item_state in TERMINAL_ITEM_STATES:
                finished_candidates.add(canonical)
        # A removal between submission and execution must not leave a
        # permanent pending item behind a successfully finished job.
        if (removed and hasattr(job_store, 'sync_membership')
                and job_store.job(job_id).scope.collection_id == collection_id):
            members = db.execute(
                'SELECT j.endpoint_id FROM job_item j CROSS JOIN membership m ON m.endpoint_id=j.endpoint_id '
                'WHERE j.job_id=? AND m.collection_id=?', (job_id, collection_id))
            job_store.sync_membership(job_id, (row[0] for row in members))

    def selected(proxy):
        # Protocol and country narrow which candidates are checked; they are not
        # part of the profile, so a later wider run reuses these results.
        # The country half goes through the same criterion the admission
        # contract uses, so `basis=exit` and an exclude set are honoured here
        # too instead of only at export time.
        if frozen_candidates is not None and proxy not in frozen_candidates:
            return False
        if protocol not in (None, 'all') and proxy_protocol(proxy) != protocol:
            return False
        if exclude_socks4 and proxy_protocol(proxy) == 'socks4':
            return False
        if exclude_hosting and is_hosting(proxy, provider_of):
            return False
        if getattr(criterion, 'active', False):
            # An exit is learned through the probe. Even an endpoint outside
            # the include set can have a matching exit under basis='either'.
            if criterion.basis in ('exit', 'either'):
                return True
            return core._country_criterion_reason({'proxy': proxy}, admission_policy) is None
        return not countries or country_of(proxy) in countries

    def counts_as_passed(row):
        # A completed check can have reached the target and failed a later
        # stage. Its transport success alone cannot seed a resumed search.
        return (row.get('check_passed', True) is True
                and result_allowed(row, min_success, denylist=active_denylist, strict=strict, min_anonymity=min_anonymity)
                and matches_selection(row, protocol, max_latency)
                and core._country_criterion_reason(row, admission_policy) is None)

    from . import pipeline as chain

    # ``--want`` counts endpoints unless the user asks for another unit: N
    # endpoints, N IPs and N confirmed exit IPs are different numbers, and the
    # caller names the one it means.  The chain owns the
    # arithmetic of the three units; what this function does is fill the other
    # two so the report can show them beside the one that was asked for.
    find = chain.FindPolicy(n=want, what=count_what)
    unique_ips = set() if _batches is None else _batches.ips
    unique_exits = set() if _batches is None else _batches.exits
    passed = 0
    status_counts = {'clean': 0, 'listed': 0, 'unknown': 0, 'local_denied': 0}

    def counted(row):
        """What the store has already confirmed of ``--want``'s unit.

        Only used to *seed* the chain with what the database already holds; the
        chain counts everything this run measures.  The two never overlap: a row
        that is already confirmed is not measured again, and a row this run
        measures is not in the store yet.

        ``ip`` counts an address that really is one.  A hostname endpoint has an
        address and no IP, so reporting it as an IP — here or in the counter the
        chain keeps — would make "N unique IPs" a number nothing can satisfy.
        """
        host = str(row.get('proxy') or '').partition('://')[2].rpartition(':')[0]
        host = ip_literal(host.strip('[]').lower())
        fresh_ip = bool(host) and host not in unique_ips
        if host:
            unique_ips.add(host)
        exit_ip = exit_address_of(row)
        fresh_exit = bool(exit_ip) and exit_ip not in unique_exits
        if exit_ip:
            unique_exits.add(exit_ip)
        if find.what == 'endpoint':
            return 1
        return int(fresh_ip) if find.what == 'ip' else int(fresh_exit)

    # A re-check keeps each proxy's history and its last usable payload until a
    # replacement is actually written.  A cancellation must never erase data.
    # A verdict that is already trustworthy is not kept: the run will not measure
    # it, so its payload is only needed for the counters below, and holding every
    # stored row of a large profile for the whole sweep is what the front half of
    # a scan must not do.
    previous = {}
    forged_prior = {}
    only = None
    seeded = _batches.summary.get('found', 0) if _batches is not None else 0
    done = set()
    now = time.time()
    scope = core.Scope(collection_id, profile, int(profile_revision or 1), network_id)
    # Completed observations and reused results share the same bounded
    # journal path. Never buffer network responses or credentials here.
    from ..jobs import store as jobs
    batch_writer = getattr(job_store, 'finish_scan_batch', None)
    pending_items = []
    journal_failures = 0

    def finish_items(batch):
        try:
            batch_writer(job_id, batch)
            return 0
        except (jobs.ItemNotFound, jobs.Validation, jobs.StateConflict, sqlite3.IntegrityError):
            # The savepoint rolled back. Isolate an invalid item while keeping
            # the event order of every successful sub-batch.
            if len(batch) <= 1:
                return len(batch)
            mid = len(batch) // 2
            return finish_items(batch[:mid]) + finish_items(batch[mid:])
        except (jobs.JobError, sqlite3.Error):
            # Retrying the whole queue individually cannot repair a DB failure.
            return len(batch)

    def flush_items():
        nonlocal journal_failures
        if pending_items:
            batch = tuple(pending_items)
            pending_items.clear()
            journal_failures += finish_items(batch)

    def queue_item(endpoint, row, observation):
        if observation:
            state = 'unreachable' if row.get('error') == 'UNREACHABLE' else 'done'
            pending_items.append((endpoint, state, observation, row.get('error_code')))
        else:
            pending_items.append((endpoint, 'partial', None, None))
        if len(pending_items) >= jobs.SCAN_BATCH_SIZE:
            flush_items()

    job_window = _job_window(db, collection_id, job_id, frozen_candidates, finished_candidates,
                             recheck=recheck and not recheck_passing)
    if _after_item_rowid is not None:
        # This run only appends while its single writer owns the workbench.
        # The cursor is process-local. Recovery always re-reads the full queue.
        job_window = ('SELECT endpoint_id FROM job_item WHERE job_id=? AND rowid>?',
                      (job_id, _after_item_rowid))
    window = job_window or _collection_window(db, collection_id)
    if (find.enabled or include_finished) and recheck and not recheck_passing and finished_candidates:
        # A durable worker reports the whole job even without a search
        # target. Rebuild distinct IPs from this job's live observations.
        for proxy, row in _finished_job_measurements(db, job_id, scope, access, admission_policy):
            if proxy not in finished_candidates or not selected(proxy):
                continue
            status = reputation_status(row)
            status_counts[status] = status_counts.get(status, 0) + 1
            if counts_as_passed(row):
                passed += 1
                seeded += counted(row)
    # Explicit rechecks do not use old verdicts to select or skip items.
    # A short search can start before loading history. An ordinary
    # continuation and a passing-only watch still need existing verdicts.
    short_search = ((find.enabled and find.n - seeded <= CANDIDATE_PAGE)
                    or (max_requests is not None and max_requests <= CANDIDATE_PAGE))
    defer_recheck = recheck and not recheck_passing and short_search
    # A legacy table can hold several jobs per endpoint. Choose its winner
    # before checking age so an expired newer verdict cannot revive an old one.
    defer_expired = (not recheck and not recheck_passing and short_search
                     and tuple(schema.primary_key(db, 'results')) == schema.RESULTS_KEY)
    prior = () if defer_recheck else _scoped_measurements(
        db, profile, scope, access, admission_policy, frozen=frozen_candidates, compact=True, window=window,
        fresh_at=now if defer_expired else None)
    for proxy, row, endpoint_id, prior_observation in prior:
        if recheck_passing:
            if not (selected(proxy) and counts_as_passed(row)):
                continue
            previous[proxy] = core.measurement_context(row)
            continue
        if recheck:
            previous[proxy] = core.measurement_context(row)
            continue
        # A normal continuation may skip a result only while its verdict is still
        # trustworthy.  In particular, UNREACHABLE and expired rows are pending on
        # the next scan; treating every row as done made a dead proxy permanent.
        # "Trustworthy" is the one admission contract, not a local freshness test:
        # a row with no recorded lifetime is never assumed fresh.
        if (not limiter.check_certificates_allowed
                and (row.get('error') == 'TLS_CERT_FORGED' or row.get('error_code') == 'TLS_CERT_FORGED')):
            forged_prior[proxy] = row
        if (core.observation_state(row) != core.OBSERVATION_MISSING and not row.get('error') and not row.get('error_code')
                and core.time_state_of(row, now, admission_policy)['state'] == core.TIME_OK
                and (not cert_fresh_required or row.get('cert_check') in ('checked', 'not_compared'))):
            done.add(proxy)
            if not selected(proxy):
                continue
            if job_store is not None and job_id and proxy not in finished_candidates:
                if batch_writer is not None:
                    queue_item(endpoint_id, row, prior_observation)
                elif prior_observation:
                    finish_job_item(job_store, job_id, endpoint_id, row, prior_observation)
                else:
                    item = job_store.claim(job_id, item_id=endpoint_id)
                    if item is not None:
                        job_store.finish_item(job_id, item.item_id, 'partial', verdict={'reused': True})
            status = reputation_status(row)
            status_counts[status] = status_counts.get(status, 0) + 1
            if counts_as_passed(row):
                passed += 1
                seeded += counted(row)
            continue
        if not defer_expired:
            previous[proxy] = core.measurement_context(row)
    flush_items()
    if journal_failures:
        # A stopped or incomplete queue cannot seed another run as complete.
        raise WorkbenchError('Не удалось обновить очередь сохранённых проверок.', 'E_STATE_JOB_TRANSITION')
    done.update(finished_candidates)
    if recheck_passing:
        only = set(previous)
    if _batches is not None and _batches.collect_cost is not None:
        _batches.collect_cost()
    if (_recovery_run is not None and _batches is not None and on_checkpoint
            and frozen_candidates is not None and len(done) > len(finished_candidates)):
        # Reused verdicts also change the saved progress of a protected CLI plan.
        on_checkpoint({'checked': len(done), 'pending': len(frozen_candidates) - len(done),
                       'requests': 0, 'bytes': 0, 'found': seeded})
    db.commit()

    # The scope, counted without materialising it: the progress of a sweep of a
    # half-million addresses has to have a denominator before the first probe.
    total = 0
    initial = 0
    source_bytes = 0
    pending_sample = None
    queue = [] if open_job is not None and job_id is None else None
    unfiltered = (only is None and queue is None and protocol in (None, 'all')
                  and not exclude_hosting and not exclude_socks4 and not countries and not getattr(criterion, 'active', False))
    if unfiltered and frozen_candidates is not None:
        # Both sets have already been restricted to the job's live members.
        total, initial = len(frozen_candidates), len(done)
        source_bytes = sum(_candidate_line_bytes(proxy) for proxy in frozen_candidates if proxy not in done)
    elif (unfiltered and not done and frozen_candidates is None
          and db.execute('PRAGMA encoding').fetchone()[0] == 'UTF-8'):
        # Count unsorted membership once. BLOB length counts exactly the
        # UTF-8 bytes the feeder will emit, including one newline per row.
        total, source_bytes = db.execute(
            "SELECT count(*), coalesce(sum(length(CAST(e.canonical AS BLOB)) + 1), 0) "
            "FROM membership m CROSS JOIN endpoints e ON e.id=m.endpoint_id "
            "WHERE m.collection_id=? AND e.canonical>''", (collection_id,)).fetchone()
    else:
        scope_addresses = frozen_candidates if frozen_candidates is not None else candidate_pages(db, collection_id)
        # Reuse the filtered pass so completed or out-of-scope addresses
        # cannot trigger external probes for a loopback-only scan.
        if prefilter and canary_proxies is None:
            pending_sample = []
        for proxy in scope_addresses:
            if (only is not None and proxy not in only) or not selected(proxy):
                continue
            total += 1
            if proxy in done:
                initial += 1
                continue
            source_bytes += _candidate_line_bytes(proxy)
            if pending_sample is not None and len(pending_sample) < 50:
                pending_sample.append(proxy)
            if queue is not None:
                queue.append(proxy)
    if queue is not None:
        job_id = open_job(queue)

    needs_more = not find.enabled or seeded < find.n
    if (find.enabled and needs_more and find.what == 'exit'
            and not exit_address_possible(config, probe, expensive_probe)):
        # Asked for a unit this profile cannot produce at all.  Saying so before
        # the first probe is the difference between a run that costs a minute and
        # a run that costs the whole budget to report `found=0`.
        message = tr(
            'Нельзя набрать подтверждённые выходные IP: в профиле нет judge. '
            'Добавьте --judge-url (он же включает проверку анонимности) или считайте '
            'адреса через --count-what ip.',
            'Cannot reach the requested number of confirmed exit IPs: this profile has no judge. '
            'Add --judge-url (it also turns the anonymity check on) or count addresses with '
            '--count-what ip.')
        if progress:
            print(message, file=sys.stderr, flush=True)
        counts = {'endpoints': passed, 'unique_ips': len(unique_ips), 'exit_ips': len(unique_exits),
                  'local_denied': status_counts['local_denied']}
        if run_state is not None:
            run_state.update(profile=profile, state='partial', stop_reason='want_unreachable_exit',
                             scope_candidates=total, checked=initial, pending=max(0, total - initial),
                             passed=passed, found=seeded, count_what=find.what, workers=0,
                             peak_inflight=0, peak_requests=0, rate=rate, requests=0, concurrency={}, **counts)
        if on_progress:
            on_progress(dict(phase='scanning', profile=profile, checked=initial, candidates=total,
                             passed=passed, pending=max(0, total - initial), state='partial',
                             stop_reason='want_unreachable_exit', scope_candidates=total, speed=0.0,
                             found=seeded, eta_seconds=None, workers=0, peak_inflight=0, peak_requests=0, rate=rate,
                             concurrency={}, reputation=status_counts, unreachable=0, **counts))
        return profile

    # Other profiles only influence the order of pending probes. When
    # stored measurements already meet the goal, never read their payloads.
    proven = set()
    paged_priority = short_search and total > CANDIDATE_PAGE
    if initial < total and needs_more:
        # A small search often stops inside the first page. First establish
        # whether a priority pass is needed at all, preserving shuffle order.
        proven = _prior_successes(db, profile, window, first_only=paged_priority)

    unreachable = 0
    started = last_commit = time.monotonic()

    pending_count = total - initial if needs_more else 0
    effective_prefilter = prefilter
    open_network_info = None
    if prefilter > 0 and needs_more and pending_count >= canary_min_candidates:
        if canary_proxies is None and pending_sample is None:
            # The two unfiltered count shortcuts above don't build a sample.
            if frozen_candidates is not None:
                pending_sample = islice((proxy for proxy in frozen_candidates if proxy not in done), 50)
            else:
                pending_sample = [row[0] for row in db.execute(
                    "SELECT e.canonical FROM membership m CROSS JOIN endpoints e ON e.id=m.endpoint_id "
                    "WHERE m.collection_id=? AND e.canonical>'' LIMIT 50", (collection_id,))]
        if canary_proxies is not None or has_public_candidates(pending_sample):
            try:
                open_net = await check_open_network(reachable, canaries=canary_proxies or CANARY_PROXIES,
                                                    timeout=min(prefilter_timeout, CANARY_TIMEOUT_S))
            except Exception:
                # A failed diagnostic is not evidence of TCP interception.
                open_net = {'detected': False}
            if open_net['detected']:
                effective_prefilter = 0
                open_network_info = open_net
                if run_state is not None:
                    run_state['open_network'] = open_net
                if progress:
                    print(warning_text(open_net), file=sys.stderr, flush=True)

    # The budgets of the run.  ``--workers`` is the ceiling the user asks for, not
    # the number of workers: the chain derives its own from the descriptors the
    # process really has and from the RAM each in-flight measurement may hold,
    # and moves that number with the observed success rate.  ``--max-requests``
    # and ``--run-max-bytes`` are the totals a stage is charged against, and the
    # probes reserve every request and its body allowance before I/O.
    workers = _check_workers(workers, pending_count, config.get('targets') or (), max_per_host, min_host_interval_s)
    budgets = _check_budgets(config, workers, source_bytes=source_bytes,
                             max_requests=max_requests, max_bytes=max_bytes, deadline_s=deadline_s,
                             connects=max(0, min(int(effective_prefilter), pending_count)))
    # One target: the expensive stage's.  The judge is somebody else's service
    # and the bandwidth test reads a body, so the share it may take is bounded
    # separately from the run's own total.
    targets = ()
    if expensive_probe is not None:
        judge_requests = max_requests if max_requests is None else max(1, max_requests // 2)
        if _batches is not None and _batches.request_limit is not None:
            judge_requests = max(0, max(1, _batches.request_limit // 2) - _batches.expensive_requests)
        targets = (chain.TargetPolicy(EXPENSIVE_TARGET, max_inflight=max(1, int(target_inflight)),
                                      max_requests=judge_requests),)
    limits = chain.Limits(max_per_host=max(1, int(max_per_host)),
                          min_host_interval_s=max(0.0, float(min_host_interval_s)),
                          targets=targets)
    access_store = None
    observation_location = None
    # What the scope already holds when the run starts.  ``completed`` counts a
    # row from the moment the scope is satisfied, so "how much of the scope is
    # done" is one number throughout the run and not one that jumps when the
    # first new verdict is written.
    completed = initial
    committed = initial
    # Publish the first verdict and a small group even when a steady
    # stream never goes idle. Count across batches, including resumed
    # observations. A last result already commits in the finalizer.
    early_commits = []
    if _batches is not None and _batches.single_job:
        previous_checks = _batches.summary.get('checked', 0)
        early_commits = [n - previous_checks for n in (4, 1) if initial < n - previous_checks < total]
        # Recovery can already be past both milestones. Commit the first
        # new observation promptly, even if earlier batches only replayed.
        if _batches.commit_first_new and initial < total:
            early_commits.append(initial + 1)
    dirty_batch = asyncio.Event() if job_store is not None and job_id else None

    def save_check_cost(counters):
        if _batches is not None:
            counters['expensive'] = engine.target_used(EXPENSIVE_TARGET)
        on_checkpoint(counters)

    def commit_results(counters=None):
        nonlocal last_commit, committed
        flush_items()
        if counters is not None:
            save_check_cost(counters)
        if _batches is not None and _batches.collect_cost is not None:
            _batches.collect_cost()
        db.commit()
        if _batches is not None and completed > initial:
            _batches.commit_first_new = False
        committed = completed
        while early_commits and committed >= early_commits[-1]:
            early_commits.pop()
        if dirty_batch is not None:
            dirty_batch.clear()
        last_commit = time.monotonic()

    async def commit_when_idle():
        # A durable worker can spend requests before the first result.
        # Record that initial wait promptly, then sample long waits at a
        # bounded rate. Other scans wake only when a batch opens.
        interval = SCAN_IDLE_COMMIT_S if on_checkpoint is not None else None
        while True:
            try:
                async with asyncio.timeout(interval):
                    await dirty_batch.wait()
            except TimeoutError:
                if not dirty_batch.is_set():
                    save_check_cost(run_counters())
            if on_checkpoint is not None:
                interval = SCAN_CHECKPOINT_S
            if not dirty_batch.is_set():
                continue
            # Never keep the SQLite write lock for the next slow reply.
            count = completed
            await asyncio.sleep(SCAN_IDLE_COMMIT_S)
            if dirty_batch.is_set() and count == completed:
                commit_results(run_counters() if on_checkpoint is not None else None)

    result_sql = INSERT_RESULT
    if pending_count and tuple(schema.primary_key(db, 'results')) == schema.RESULTS_KEY:
        result_sql = UPSERT_RESULT
    encode_result = json.JSONEncoder(ensure_ascii=False).encode
    deferred_history = (defer_recheck or defer_expired) and pending_count > 0 and db.execute(
        'SELECT 1 FROM results WHERE profile_id=? AND profile_revision=? '
        'AND access_id=? AND access_revision=? LIMIT 1',
        (profile, scope.profile_revision, access.access_id, access.access_revision)).fetchone() is not None
    # _scoped_measurements binds six fixed values before the endpoint IDs.
    lookup_size = min(500, max(1, db.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER) - 6))

    # One queue, the same number parked on busy hosts, plus the active
    # workers. Unfinished attempts must not grow the history cache forever.
    history_capacity = 2 * budgets.max_queue_items + workers + budgets.cheap_inflight
    unread = set()
    ready = {}

    def take_history(proxy):
        if not deferred_history:
            return schema.endpoint_id(proxy), previous.pop(proxy, None)
        if proxy not in ready:
            # A handful of replies can finish a short search. After that,
            # read the outstanding queue together, including addresses
            # fed before the first worker finished. Replies can be out
            # of order, so always key history by the canonical address.
            if completed - initial < 4 or proxy not in unread:
                unread.discard(proxy)
                batch = [proxy]
            else:
                batch = list(unread)
                unread.clear()
            for start in range(0, len(batch), lookup_size):
                endpoints = []
                for name in batch[start:start + lookup_size]:
                    endpoint = schema.endpoint_id(name)
                    endpoints.append(endpoint)
                    ready[name] = endpoint, None
                marks = ','.join('?' * len(endpoints))
                history = _scoped_measurements(db, profile, scope, access, admission_policy,
                                               frozen=frozen_candidates, compact=True, window=(marks, endpoints))
                for name, old, endpoint, _ in history:
                    # apply_measurement filters the old evidence once.
                    ready[name] = endpoint, old
        return ready.pop(proxy)

    def _stored_forged(proxy):
        if proxy in forged_prior:
            return forged_prior[proxy]
        if not deferred_history:
            return None
        if proxy not in ready:
            endpoint = schema.endpoint_id(proxy)
            ready[proxy] = endpoint, None
            history = _scoped_measurements(db, profile, scope, access, admission_policy,
                                           frozen=frozen_candidates, compact=True, window=('?', [endpoint]))
            for name, old, found_endpoint, _ in history:
                ready[name] = found_endpoint, old
        _, old = ready[proxy]
        if old and (old.get('error') == 'TLS_CERT_FORGED' or old.get('error_code') == 'TLS_CERT_FORGED'):
            return old
        return None

    def prepare_measurement(proxy, row):
        country = country_of(proxy)
        if country:
            row['country'] = country
        # The collection stream contains existing endpoints. Re-inserting the
        # same endpoint here adds an indexed write and a schema lookup to every
        # measurement without changing the row.
        endpoint, old = take_history(proxy)
        # One measurement folded into the row by the one admission contract:
        # ``valid_until`` is written here, once, from the measurement time and
        # the policy of this profile revision, and is never recomputed at export
        # time.
        measurement = core.Measurement(
            endpoint_id=endpoint, checked_at=row.get('checked_at'), verdict=row,
            error=row.get('error'), job_id=job_id, network_id=network_id,
            ok=result_allowed(row, min_success))
        merged = core.apply_measurement(old, measurement, admission_policy,
                                        access=access, collection_id=collection_id,
                                        profile=(profile, int(profile_revision or 1)))
        merged.setdefault('proxy', proxy)
        return endpoint, merged

    def write_measurement(proxy, endpoint, merged):
        # A deferred write must retain its original job, not the current
        # batch's scope, input set, history cache or transport.
        nonlocal access_store, observation_location
        observation_id = None
        payload = encode_result(merged)
        # The measurement of record is written first and the result row points
        # at it, so no stop can leave a result without an observation behind it.
        # It exists only when the run is a tracked job.
        if job_store is not None and job_id:
            if access_store is None:
                schema.ensure_observation_lookup(db)
                from .geography.observations import Snapshot
                access_store = _observation_access_store(db)
                observation_location = Snapshot(db, country_of)
            observation_id = record_observation(
                db, merged, job_id=job_id, endpoint_id=endpoint, access=access,
                profile=profile, profile_revision=profile_revision, provider_of=provider_of,
                access_store=access_store, _result_json=payload, _location=observation_location)
        db.execute(result_sql, (
            profile, proxy, payload, endpoint,
            access.access_id or '', int(access.access_revision or 0), profile,
            int(profile_revision or 1),
            merged.get('checked_at'), merged.get('valid_until'),
            merged.get('error_code'), merged.get('error_stage'), job_id or '',
            observation_id))
        return observation_id

    def store(proxy, row, passed_ok):
        """Store and count the same verdict that advanced the search goal."""
        nonlocal completed, passed
        if not db.in_transaction:
            # Reserve the writer before reading history or the access schema.
            # A concurrent API audit could otherwise invalidate this WAL
            # snapshot and prevent both the result and its checkpoint writes.
            db.execute('BEGIN IMMEDIATE')
            if dirty_batch is not None:
                dirty_batch.set()
        endpoint, merged = prepare_measurement(proxy, row)
        observation_id = write_measurement(proxy, endpoint, merged)
        completed += 1
        status = reputation_status(merged)
        status_counts[status] = status_counts.get(status, 0) + 1
        # The three units of the report beside the one the chain counts: the
        # host of every address that passed and the exit address the judge
        # confirmed.  A proxy nobody measured through a target has no exit IP,
        # and "no exit IP" is not "the exit is the proxy's own address".
        if passed_ok:
            passed += 1
            counted(merged)
        if observation_id is not None:
            if batch_writer is not None:
                queue_item(endpoint, merged, observation_id)
            else:
                finish_job_item(job_store, job_id, endpoint, merged, observation_id)
        # Flush at least once a second while measurements arrive, or every
        # thousand fast results. Tiny batches rewrite the same index pages and
        # stall a large scan on Windows; cancellation still commits in finally.
        if on_checkpoint is None and (completed % 1000 == 0 or time.monotonic() - last_commit >= 1):
            commit_results()

    # -- the chain's own source, stages and result stream --------------------

    def candidate_chunk(batch):
        if deferred_history:
            # Some probes may be deferred without ever writing a row.
            # Dropping old hints is safe: a late reply can read by ID.
            if len(unread) + len(ready) > history_capacity:
                unread.clear()
                ready.clear()
            unread.update(batch)
        return ('\n'.join(batch) + '\n').encode('utf-8')

    async def candidates():
        """The scope as a bounded byte stream, one page at a time.

        This is the source half of the chain: the corpus is read a page at a
        time and handed to the pipeline as a stream, so the first probes start
        while the last addresses are still being read, and a run holds a page of
        the collection instead of all of it.  ``collect`` still fills the
        collection first — the addresses have to be in the database to be a
        scope — but from here the bytes flow into the measurements directly.
        """
        if initial == total:
            return
        # Feed enough input to fill the queue and yield to its workers.
        # Selection and shuffling still see a full database page.
        chunk_size = min(CANDIDATE_PAGE, budgets.max_queue_items + 1)
        # Proven addresses first, so the first results of a run are the ones
        # most likely to work.  With an empty known-good index the order is the
        # address order, which is also the cheapest order to insert into SQLite.
        # After them the addresses that the most lists name, which work far more often than the rest.
        listed = _often_listed(db, collection_id, window, time.time()) if want else {}
        # At the end, also of a full check, those that only the late lists name: many, and hardly ever alive.
        late = _has_late_lists(db, collection_id)
        phases = sorted({2, *listed.values(), *((-1,) if proven else ()), *((3,) if late else ())})
        for phase in phases:
            # Pages come in address order, so the thousands of ports some lists
            # publish for one IP arrive together and every worker queued behind
            # that one host (a 663k corpus ran at 28 checks/s).  The first port
            # of a host goes out at once; further ports of the same host wait and
            # are sent afterwards one per host per round, so hosts stay in
            # parallel and the per-host limit still holds.
            spread = HostSpread()
            for page in _candidate_batches(db, collection_id, CANDIDATE_PAGE, job_window=job_window):
                if phase == -1 and paged_priority:
                    # Restrict lookups by the indexed endpoint key. Retain the
                    # matches for the second pass so no address is sent twice.
                    for start in range(0, len(page), lookup_size):
                        part = page[start:start + lookup_size]
                        marks = ','.join('?' * len(part))
                        ids = f'SELECT id FROM endpoints WHERE canonical IN ({marks})'
                        proven.update(_prior_successes(db, profile, (ids, part)))
                if want:
                    # find-N mode shuffles so early results are not all from one
                    # subnet or source.  Per page, so the shuffle is still spread
                    # over the corpus without materialising the corpus to do it.
                    random.shuffle(page)
                body, behind = [], _only_late(db, collection_id, page) if late and phase >= 2 else ()
                for proxy in page:
                    if (only is not None and proxy not in only) or not selected(proxy):
                        continue
                    if proxy in done:
                        # Its verdict is still trustworthy, so this run does not
                        # measure it again — the same rule the whole continuation
                        # is built on, applied where the addresses are read.
                        continue
                    if len(phases) > 1 and phase != (
                            -1 if proxy in proven else listed.get(proxy, 3 if proxy in behind else 2)):
                        continue
                    if spread.admit(proxy):
                        body.append(proxy)
                        if len(body) == chunk_size:
                            yield candidate_chunk(body)
                            body.clear()
                if body:
                    yield candidate_chunk(body)
                # With many ports of one host a page may enqueue just one
                # address, or none. Give workers a turn and let the stream
                # reader check its stop flags before fetching another page.
                await asyncio.sleep(0)
                if limiter._interrupted.is_set():
                    return
                yield b''
            # Only a few hosts are left, and a slow one with many ports would
            # hold the end of the batch, and with it the next one, for minutes.
            engine._hosts.more_ports = more_ports if min_host_interval_s <= 0 else 0
            for batch in spread.rounds(page_size=chunk_size):
                yield candidate_chunk(batch)

    rows: dict[str, dict] = {}
    store_failures: list[str] = []
    incomplete_probes = 0

    def incomplete_result(proxy, stage, row):
        nonlocal incomplete_probes
        incomplete_probes += 1
        unread.discard(proxy)
        ready.pop(proxy, None)
        rows.pop(proxy, None)
        return chain.StageOutcome(stage, False, code='E_STATE_NO_OBSERVATION',
                                  requests=measurement_requests(row), bytes=measurement_bytes(row))

    def finish(proxy, passed_ok):
        """Write the verdict the chain has just decided, before the next item.

        Durability belongs here, inside the chain, and not in the consumer of
        the result stream: a run interrupted between the decision and the
        hand-off would otherwise lose a measurement it had already paid for and
        re-measure the address next time.  A write that fails is counted rather
        than raised — one unwritable row must not take the run down — and the
        count is reported with the rest of the run.
        """
        row = rows.pop(proxy, None)
        if row is None:
            return
        if job_id and job_store is not None:
            row['check_passed'] = bool(passed_ok)
        limiter.record(proxy, row.get('samples'), passed_ok, row, persist)

    def persist(proxy, row, passed_ok):
        if _batches is not None and proxy in _batches.held:
            _batches.resolved.add(proxy)
            return
        try:
            store(proxy, row, passed_ok)
        except Exception as exc:  # noqa: BLE001 - one row must not end the run
            store_failures.append(type(exc).__name__)

    def reject_local(proxy, stage):
        verdict = local_denial(proxy, policy, active_denylist)
        if not verdict:
            return None
        rows[proxy] = blocked_result(proxy, verdict)
        finish(proxy, False)
        return chain.StageOutcome(stage, False, code='LOCAL_DENIED', failed_stage='reputation')

    def going_on():
        """Asked while an address waits for its turn. A spent budget ends the run without the limiter."""
        limiter.check()
        if (reason := engine.stopped()[1]) is not None:
            raise MeasurementDeferred(reason, 'The run has ended.')

    async def cheap_stage(item, *, stage, limit):
        """The cheap stage: does anything accept a connection at this address?

        A TCP connect is a fraction of a full request and no HTTP request at all,
        so it is charged no request — only the descriptors it holds.  Most public
        addresses are dead, and dropping them here is what keeps a sweep of a
        large corpus affordable.
        """
        nonlocal unreachable
        proxy = item.endpoint
        limiter.check()
        limit.budget.before_request = going_on          # Also asked while the router has no room.
        denied = reject_local(proxy, stage)
        if denied is not None:
            return denied
        try:
            with limit.budget:
                if await reachable(proxy, prefilter_timeout):
                    return chain.StageOutcome(stage, True)
        except OSError as exc:
            if _network_down(exc):
                limiter.network_down()
            raise
        unreachable += 1
        rows[proxy] = unreachable_result(proxy)
        finish(proxy, False)
        return chain.StageOutcome(stage, False, code='UNREACHABLE', failed_stage='tcp')

    def _verdict(stage, row, *, final):
        """One stage's own answer, and the verdict the whole run will record.

        ``final`` is the stage that applies the run's own policy (denylist,
        anonymity level, latency) and therefore the last word; an earlier stage
        only reports whether the measurement itself worked.  The verdict is
        returned as well as the stage outcome, because it is the one number the
        store and the chain's find-N must agree on — decided once, here.
        """
        ok = counts_as_passed(row) if final else _worked(row)
        if ok:
            return chain.StageOutcome(stage, True, exit_ip=exit_address_of(row) or None,
                                      latency_ms=_number(row.get('latency_ms')) or None,
                                      requests=measurement_requests(row), bytes=measurement_bytes(row)), True
        if row.get('error'):
            return chain.StageOutcome(stage, False, code=row.get('error') or 'PROBE_FAILED',
                                      failed_stage=row.get('error_stage') or 'target',
                                      latency_ms=_number(row.get('latency_ms')) or None,
                                      requests=measurement_requests(row), bytes=measurement_bytes(row)), False
        return chain.StageOutcome(stage, False, code='POLICY_REJECTED', failed_stage='policy',
                                  exit_ip=exit_address_of(row) or None,
                                  requests=measurement_requests(row), bytes=measurement_bytes(row)), False

    async def basic_stage(item, *, stage, limit):
        """The basic stage: the reputation screen, then one request per target.

        ``probe`` is the caller's own seam and is called exactly as before, with
        the profile and the rate limiter, so a caller that injects a probe gets
        the measurements it injected and no more.
        """
        proxy = item.endpoint
        limiter.check()
        if not effective_prefilter:
            denied = reject_local(proxy, stage)
            if denied is not None:
                return denied
        limit.budget.before_request = limiter.check
        verdict = None
        if screen is not None:
            try:
                with limit.budget:
                    verdict = await screen(proxy, config)
                    limit.budget.check()
            except (chain.BudgetExhausted, MeasurementDeferred):
                raise
            except Exception:
                verdict = {'status': 'unknown', 'checked_at': time.time(), 'error': 'SCREEN_ERROR',
                           'local_rule': None, 'dnsbl': []}
            if not isinstance(verdict, dict) or not isinstance(verdict.get('status'), str):
                verdict = {'status': 'unknown', 'checked_at': time.time(), 'error': 'SCREEN_ERROR',
                           'local_rule': None, 'dnsbl': []}
            if verdict_blocks(verdict, strict):
                rows[proxy] = blocked_result(proxy, verdict)
                finish(proxy, False)
                return chain.StageOutcome(stage, False,
                                          code=str(verdict.get('status') or 'BLOCKED').upper(),
                                          failed_stage='reputation')
            limiter.check()
        try:
            with limit.budget:
                began = time.monotonic()
                row = await probe(proxy, config, limiter)
                limit.budget.check()
                if (_unanswered(row) and not result_allowed(row, min_success) and pace.proxy_outside(proxy)
                        and pace.CURRENT.lost_since(began)):
                    # The network dropped connections meanwhile. It says
                    # nothing about a proxy that has just accepted one.
                    row = await probe(proxy, config, limiter)
                    limit.budget.check()
        except (chain.BudgetExhausted, MeasurementDeferred):
            raise
        except Exception as exc:
            local = local_os_error(exc)
            if local is not None:
                if _network_down(local):
                    limiter.network_down()
                # Not a verdict: the chain records a failed stage, the limit
                # shrinks and the address stays pending for the next run.
                raise
            # One malformed proxy must never stop the whole scan, and the reason
            # it died is recorded with a stage so the funnel can count it.
            row = unreachable_result(proxy)
            row['error'] = type(exc).__name__
            row['error_stage'], row['error_code'] = diagnostics.classification(exc)
        if not _finished_probe(row, proxy):
            return incomplete_result(proxy, stage, row)
        row.setdefault('proxy', proxy)
        if not limiter.check_certificates_allowed and _worked(row):
            # Do not let a run that skipped certificate checks overwrite a stored forgery verdict.
            prior_forged = _stored_forged(proxy)
            if prior_forged is not None:
                row = dict(row)
                row['error'] = 'TLS_CERT_FORGED'
                row['error_code'] = 'TLS_CERT_FORGED'
                row['error_stage'] = prior_forged.get('error_stage') or 'tls'
                row['is_working'] = False
                row['code'] = 'TLS_CERT_FORGED'
                row['stage'] = 'tls'
                row['cert_check'] = 'forged'
        if verdict is not None:
            row['reputation'] = verdict
        rows[proxy] = row
        outcome, ok = _verdict(stage, row, final=expensive_probe is None)
        # A failed basic check never reaches the expensive stage.  Persist its
        # verdict here even when judge/speed probes are configured.
        if not outcome.ok or expensive_probe is None:
            finish(proxy, ok)
        return outcome

    async def expensive_stage(item, *, stage, limit):
        """The expensive stage: what only a proxy that already works may cost.

        The judge is somebody else's service and the bandwidth test reads a body:
        this is where the per-target limits and the run's byte budget apply, which
        is exactly what did not happen while both were folded into one call.
        """
        proxy = item.endpoint
        limiter.check()
        limit.budget.before_request = limiter.check
        row = rows.get(proxy)
        if row is None:  # pragma: no cover - the basic stage always stores a row
            return chain.StageOutcome(stage, True)
        try:
            with limit.budget:
                row = await expensive_probe(proxy, config, limiter, row)
                limit.budget.check()
        except (chain.BudgetExhausted, MeasurementDeferred):
            raise
        except Exception as exc:
            # A judge that failed is unknown, never a pass, and it must not throw
            # away a working measurement: the basic verdict stands and the reason
            # is recorded on the row.
            row = dict(row)
            row['expensive_error'] = type(exc).__name__
        if not isinstance(row, dict):
            row = dict(rows.get(proxy) or unreachable_result(proxy))
        if not _finished_probe(row, proxy):
            return incomplete_result(proxy, stage, row)
        row.setdefault('proxy', proxy)
        rows[proxy] = row
        outcome, ok = _verdict(stage, row, final=True)
        finish(proxy, ok)
        return outcome

    planned_requests = 1
    if (probe is _HTTP_CHECKER or _recovery_run is not None
            or service_limits is not None or expensive_probe is not None):
        planned_requests = _requests_per_item(
            config, pending_count, max_requests, judge=expensive_probe is not None and bool(config.get('anonymity')))
    def found_goal():
        limiter.want_reached()
        # A CLI check may still be draining in-flight replies. Stop the
        # source readers now, before another retry or page is dispatched.
        if _batches is not None and not _batches.single_job and not _batches.stopped:
            _batches.stop_readers('want_reached')

    config_chain = chain.PipelineConfig(
        sources=(chain.SourceSpec(source_id=f'collection:{collection_id}', fetch=candidates),),
        budgets=budgets, limits=limits, find=find, on_want_reached=found_goal,
        cancel_on_goal=cancel_on_goal,
        requests_per_item=planned_requests,
        # What the store already proves in the requested unit.  Those verdicts are
        # not measured again, so the chain cannot count them a second time.
        initial_met=seeded,
        initial_ips=frozenset(unique_ips), initial_exit_ips=frozenset(unique_exits),
        runners=chain.Runners(cheap=cheap_stage if effective_prefilter else None,
                               basic=basic_stage,
                               expensive=expensive_stage if expensive_probe is not None else None),
        normalize=_already_canonical, parse=chain.parse_lines,
        run_cheap=bool(effective_prefilter), run_basic=True,
        run_expensive=expensive_probe is not None,
        # Deliberate decision, not a default: every proxy this run is willing to
        # publish pays for the expensive stage.
        #
        # `EXPENSIVE_UNTIL_N` stops paying for the judge and the bandwidth
        # download as soon as the requested N is met.  That is the right policy
        # for a run whose *only* goal is "give me N", and it is wrong for this
        # one: `--min-anonymity` is a filter, not a goal.  A row that skipped the
        # expensive stage has no anonymity verdict at all, so `core.Policy`
        # ranks it `unknown` and drops it from the export -- and a corpus of
        # 4000 addresses measured with `--want 5` would yield 5 elite proxies
        # and 3995 silent rejections, with the filter looking like it had
        # rejected 3995 addresses.  Under `ALL_PASSING` every passing address
        # gets a real level, and the export is "the elite ones" instead of "the
        # first five measured".
        #
        # The price is real -- one judge request and one body-sized download per
        # passing address -- and it is what `--max-requests`, `--deadline`,
        # `--judge-concurrency` and the per-target budgets exist to bound.  A
        # run that stops early leaves the unmeasured rows with no verdict at all,
        # which is the honest state; it does not leave them with a wrong one.
        expensive_policy=chain.EXPENSIVE_ALL_PASSING,
        carry_fresh_prior=False)
    if _batches is not None:
        if _batches.hosts is None:
            _batches.hosts = chain.HostLimiter(max_per_host=limits.max_per_host,
                                              min_interval_s=limits.min_host_interval_s)
        _batches.flush_items = flush_items
        _batches.hosts.more_ports = 0
    clock = chain.SystemClock()
    deadline_at = None
    if _batches is not None and _batches.deadline is not None and not _finished_only:
        # The coordinator uses monotonic(); the pipeline clock uses
        # perf_counter(). Map the remaining duration, not their epochs.
        deadline_at = clock.monotonic() + (_batches.deadline - time.monotonic())
    engine = chain.Pipeline(config_chain, clock=clock, control=limiter.control,
                            deadline_at=deadline_at,
                            hosts=_batches.hosts if _batches is not None else None,
                            concurrency=EndpointConcurrency(
                                minimum=1, maximum=budgets.worker_ceiling(),
                                target_success=0.8, window=16, increase=2, decrease_factor=0.5))

    cached_pass = passed > 0

    def run_counters():
        """Numerical progress only. Request charges include work still in flight."""
        spent = engine.resources()
        timings = engine.live_metrics()
        return dict(scope_candidates=total, checked=completed, pending=max(0, total - completed),
                    time_to_first_pass_s=0.0 if cached_pass else timings.time_to_first_pass_s,
                    time_to_n_s=timings.time_to_n_s,
                    passed=passed, found=engine.progress().met, endpoints=passed, unique_ips=len(unique_ips),
                    exit_ips=len(unique_exits), local_denied=status_counts['local_denied'],
                    workers=budgets.worker_ceiling(), peak_inflight=spent.peak_inflight,
                    peak_requests=spent.peak_requests, active_requests=spent.active_requests,
                    rate=rate, requests=spent.requests,
                    bytes=spent.bytes, peak_fds=spent.peak_fds)

    if _batches is not None and on_checkpoint is not None:
        # A source commit also drains the check journal, including any
        # request already in flight before the next periodic checkpoint.
        _batches.check_cost = lambda: save_check_cost(run_counters())

    def publish(*, file_only=False):
        elapsed = max(0.001, time.monotonic() - started)
        speed = (completed - initial) / elapsed
        eta = (total - completed) / speed if speed else 0
        incomplete = completed < total
        counts = run_counters()
        found_now = counts['found']
        state, reason, detail = engine.stopped()
        if reason in ('budget_exhausted', 'deadline_exceeded'):
            # The budget ended the run, and the budget's own code is reported in
            # place of the bare reason: "stopped" does not say which ceiling was
            # reached or how much of it was spent.
            snapshot_state = 'partial'
            stop_reason = detail or reason
        elif recheck_passing:
            snapshot_state = 'partial'
            stop_reason = 'recheck_passing'
        elif reason in ('cancelled', 'paused', 'stopped'):
            # A run that did not finish is "stopped" to everything downstream —
            # the job, the export, the report.  The chain's finer reason is kept
            # beside it rather than replacing it.
            snapshot_state = 'partial'
            stop_reason = 'stopped'
        elif reason == 'want_reached':
            snapshot_state = 'partial' if incomplete else 'complete'
            stop_reason = 'want_reached'
        elif reason == 'items_exhausted':
            snapshot_state, stop_reason = 'complete', 'complete'
        elif incomplete and want and found_now >= want:
            snapshot_state = 'partial'
            stop_reason = 'want_reached'
        elif incomplete:
            snapshot_state = 'partial'
            stop_reason = 'stopped'
        else:
            snapshot_state = 'complete'
            stop_reason = 'complete'
        if find.enabled and not incomplete and found_now < find.n:
            # The sweep finished and the requested unit is still short.  Saying
            # `complete` alone left "N unique IPs" indistinguishable from a
            # corpus of nothing; the reason names the unit that was unreachable.
            stop_reason = ('want_unreachable_' + find.what if not found_now
                           else 'want_short_' + find.what)
        if incomplete_probes and reason == 'items_exhausted':
            snapshot_state, stop_reason = 'partial', 'E_STATE_NO_OBSERVATION'
        if limiter.backoff:
            snapshot_state, stop_reason = 'partial', limiter.backoff['stop_reason']
        if journal_failures or store_failures:
            snapshot_state, stop_reason = 'partial', 'E_DATA_WRITE'
        metrics = engine.live_metrics()
        target_info = {k: v for k, v in limiter.backoff.items() if k != 'stop_reason'}
        if open_network_info is not None:
            target_info['open_network'] = open_network_info
        if run_state is not None and not file_only:
            run_state.update(profile=profile, state=snapshot_state, stop_reason=stop_reason,
                             chain_stop=reason, chain_state=state,
                             expensive_policy=config_chain.expensive_policy,
                             run_expensive=config_chain.expensive_required,
                             count_what=find.what,
                             concurrency=metrics.concurrency, **target_info, **counts)
        if on_progress:
            on_progress(dict(phase='scanning', profile=profile, candidates=total,
                             state=snapshot_state, stop_reason=stop_reason, chain_stop=reason,
                             speed=round(speed, 2), eta_seconds=round(eta) if speed else None,
                             concurrency=metrics.concurrency,
                             reputation=status_counts, unreachable=unreachable, **target_info, **counts))
        if progress and not file_only:
            print(tr(f'Проверено {completed}/{total}; {speed:.1f} прокси/с; осталось ~{eta / 60:.1f} мин', f'Checked {completed}/{total}; {speed:.1f} proxies/s; ~{eta / 60:.1f} min left'), flush=True)

    async def reporter():
        while True:
            # A progress callback may inspect the queue on the same connection.
            flush_items()
            publish()
            if not _gui_progress:
                await asyncio.sleep(2)
                continue
            # The GUI callback only writes the progress file. Sample changing
            # counters between the ordinary console and queue updates without
            # flushing SQLite or rewriting a stalled check on every tick.
            before = progress_mark()
            for _ in range(3):
                await asyncio.sleep(.5)
                current = progress_mark()
                if current != before:
                    publish(file_only=True)
                    before = current
            await asyncio.sleep(.5)

    def progress_mark():
        spent = engine.resources()
        return completed, spent.requests, spent.active_requests, spent.bytes

    def unmeasured(result):
        """Whether a result is a measurement the run must not record as one.

        A spent budget ends the run; it does not make the addresses it did not
        reach dead.  Such an item never reaches a runner at all — the gate
        refuses the stage before the socket is opened — so nothing was written
        for it and nothing has to be taken back.  The check stays as the one place
        that says so, in case a stage ever fails for a budget reason after it
        started.
        """
        codes = {outcome.code for outcome in result.stages if not outcome.ok}
        if codes & {chain.E_LIMIT_BUDGET, chain.DEADLINE_EXCEEDED, chain.E_LIMIT_BODY}:
            rows.pop(result.endpoint, None)
            return True
        return False

    reporter_task = None
    idle_task = None

    try:
        async def consume():
            """Drain the result stream; the verdicts are already written.

            Each item is written the moment the chain decides it, inside the
            stage that decided it, so an interrupted run keeps what it measured
            and never writes it twice.  The stream is still read here, because a
            chain whose results nobody takes blocks once its queue is full.
            """
            try:
                async for result in engine.stream():
                    unmeasured(result)
                    # The stage has now settled its reservation and the
                    # pipeline has credited this result toward the goal.
                    if (on_checkpoint is not None and db.in_transaction
                            and ((early_commits and completed >= early_commits[-1])
                                 or completed - committed >= 1000 or time.monotonic() - last_commit >= 1)):
                        commit_results(run_counters())
            finally:
                # The chain is over, so the live report is over with it.  Left
                # running it would keep the run alive after the last result.
                if reporter_task is not None:
                    reporter_task.cancel()
                if idle_task is not None:
                    idle_task.cancel()

        async with asyncio.TaskGroup() as group:
            if progress or on_progress:
                reporter_task = group.create_task(reporter())
            if dirty_batch is not None:
                idle_task = group.create_task(commit_when_idle())
            group.create_task(consume())
    finally:
        try:
            # A protected CLI plan uses batch hooks for its cost journal,
            # but has only one fixed queue. Settle silence and HTTP evidence
            # together here, before committing its last observations.
            if _recovery_run is None and _batches is not None and job_store is not None and job_id:
                _batches.hold(limiter, job_store, job_id, prepare_measurement, write_measurement)
            else:
                limiter.settle_failures(persist)
            commit_results(run_counters() if on_checkpoint is not None else None)
        except BaseException:
            db.rollback()
            raise
        finally:
            rows.clear()
            if _batches is not None:
                _batches.check_cost = None
                _batches.flush_items = None
                _batches.expensive_requests += engine.target_used(EXPENSIVE_TARGET)
            publish()
    if incomplete_probes and run_state is not None:
        run_state['incomplete_probes'] = incomplete_probes
    if journal_failures and run_state is not None:
        run_state['job_item_failures'] = journal_failures
    if store_failures and run_state is not None:
        # A verdict the run decided and could not write is not a verdict the user
        # can rely on, so it is named rather than counted away.
        run_state['store_failures'] = len(store_failures)
        run_state['store_failure_kinds'] = sorted(set(store_failures))
    return profile

"""Controlled comparative sampling across saved personal proxy accounts."""
from __future__ import annotations

from datetime import date
import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import threading
import time
from urllib.parse import urlsplit
import weakref

from . import (
    personal,
    personal_history,
    personal_profiles,
    provider_budget,
    provider_report,
    proxytool as engine,
)


SCHEMA = 'provider-trial/1'
RESULT_SCHEMA = 'provider-trial-result/1'
STORAGES = ('session', 'file')
MIN_PROVIDERS = 2
MAX_PROVIDERS = 5
MAX_SAMPLE = 40
MAX_TOTAL_REQUESTS = 200
MAX_CHECK_BYTES = 262144
MAX_TOTAL_BYTES = MAX_TOTAL_REQUESTS * MAX_CHECK_BYTES
PREVIEW_SECONDS = personal.PREVIEW_SECONDS
UNUSABLE = frozenset({'expired', 'delete_pending', 'unavailable'})
AUTH_LOST = frozenset({'auth_failed', 'auth_required'})
_PROFILE_RE = re.compile('[a-f0-9]{24}')
_SKIP_KEYS = ('unusable', 'quarantined', 'busy', 'cooldown', 'budget', 'denied')


def _fingerprint(spec):
    return hashlib.sha256(json.dumps(spec, sort_keys=True).encode('utf-8')).digest()


def _validate_provider_label(value):
    try:
        label = provider_report._provider_label(value)
    except provider_report.ReportError:
        raise personal.PersonalError('invalid_providers') from None
    key = personal._provider_name(label).casefold()
    if not label.isprintable() or key in ('__proto__', 'constructor', 'prototype'):
        raise personal.PersonalError('invalid_providers')
    return label


def _validate_storage(desk, storage):
    if storage not in STORAGES:
        raise personal.PersonalError('select_storage')
    if storage == 'file' and desk._file is None:
        raise personal.PersonalError('vault_locked')


def _file_ref(desk):
    vault = getattr(desk, '_file', None)
    if vault is None:
        return None
    try:
        return weakref.ref(vault)
    except TypeError:
        return None


def _load_denylist(data_dir):
    rules = engine.load_local_denylist(data_dir)
    if rules.error:
        raise personal.PersonalError('unavailable')
    return rules


def _load_https_profile(desk, storage, profile_id):
    if not isinstance(profile_id, str) or not _PROFILE_RE.fullmatch(profile_id):
        raise personal.PersonalError('invalid_selection')
    conn = desk._db.get(storage)
    entries = personal_profiles.entries({storage: conn}) if conn is not None else []
    profile = next((p for p in entries if p['storage'] == storage and p['id'] == profile_id), None)
    if profile is None:
        raise personal.PersonalError('invalid_selection')
    spec = dict(profile['spec'])
    try:
        task, config, interval_min = personal_profiles.validate(spec)
    except (ValueError, KeyError, TypeError):
        raise personal.PersonalError('invalid_target') from None
    parsed = urlsplit(spec['target'])
    if task != profile_id or parsed.scheme != 'https' or parsed.query:
        raise personal.PersonalError('invalid_target')
    return spec, config, interval_min


def _provider_budget_remaining(desk, storage, provider_key):
    conn = desk._db.get(storage)
    row = provider_budget._read(conn, personal._limit_digest(provider_key))
    if row is None or row['limit_bytes'] is None:
        return None
    listener = desk.listener
    if (listener is not None and listener.storage == storage
            and listener.slots.key == provider_key and listener.provider_budget is not None):
        snap = listener.provider_budget.snapshot()
    else:
        snap = provider_budget._budget(row).snapshot()
    return 0 if snap['exhausted'] else int(snap['remaining_bytes'])


def _item_skip_reason(desk, item, profile_id, interval_min, rules, now):
    if (item['status'] in UNUSABLE or item['status'] in AUTH_LOST
            or (item['expires'] and date.fromisoformat(item['expires']) < date.today())):
        return 'unusable'
    if desk.listener is not None and desk.listener.access_id == item['id']:
        return 'busy'
    if rules.match(item['proxy']):
        return 'denied'
    if (item.get('history') or {}).get('quarantined'):
        return 'quarantined'
    checked = item.get('checked_at')
    if checked is not None and checked > now:
        return 'cooldown'
    if interval_min > 0 and not list(personal_profiles.eligible([item], profile_id, interval_min, False, now)):
        return 'cooldown'
    charged = max(item['traffic_bytes'], item.get('reserved_bytes', 0))
    if item.get('over_limit') or (item['limit_mb'] > 0 and charged + MAX_CHECK_BYTES > item['limit_mb'] * 1_000_000):
        return 'budget'
    return None


def _sort_key(item, profile_id):
    sites = (item.get('history') or {}).get('sites', ())
    profile_at = next((s.get('checked_at') or 0 for s in sites if s.get('profile_id') == profile_id), 0)
    return (profile_at, item.get('checked_at') or 0, item['id'])


def _safe_progress(progress):
    if not isinstance(progress, dict):
        return dict(checked=0, total=0, skipped=0, error=None)
    result = dict(
        checked=int(progress.get('checked', 0)),
        total=int(progress.get('total', 0)),
        skipped=int(progress.get('skipped', 0)),
        error=progress.get('error') if isinstance(progress.get('error'), str) else None,
    )
    for key in ('gateway_wait_skipped', 'expired_skipped'):
        if type(progress.get(key)) is int and progress[key] > 0:
            result[key] = progress[key]
    if type(progress.get('retry_at')) in (int, float):
        result['retry_at'] = progress['retry_at']
    return result


def _safe_outcomes(outcomes):
    if not isinstance(outcomes, dict):
        return {}
    return {k: int(v) for k, v in outcomes.items() if isinstance(k, str) and type(v) is int and v > 0}


def _limits_info():
    return dict(
        min_providers=MIN_PROVIDERS,
        max_providers=MAX_PROVIDERS,
        max_sample_per_provider=MAX_SAMPLE,
        max_total_requests=MAX_TOTAL_REQUESTS,
        max_bytes_per_request=MAX_CHECK_BYTES,
        max_total_bytes=MAX_TOTAL_BYTES,
        global_concurrency=personal.CHECK_WORKERS,
        rate_limit_per_sec=personal.CHECK_RATE,
        preview_seconds=PREVIEW_SECONDS,
    )


def _empty_skipped():
    return {key: 0 for key in _SKIP_KEYS}


def _estimates(sample, providers_count, max_bytes):
    per_provider_bytes = sample * MAX_CHECK_BYTES
    return dict(
        requests_per_provider=sample,
        total_requests=sample * providers_count,
        max_bytes_per_request=MAX_CHECK_BYTES,
        max_bytes_per_provider=per_provider_bytes,
        max_total_bytes=providers_count * per_provider_bytes,
        applied_max_bytes=max_bytes,
        global_concurrency=personal.CHECK_WORKERS,
        rate_limit_per_sec=personal.CHECK_RATE,
    )


class Trial:
    """Controlled preview -> confirm -> run -> stop -> results lifecycle."""

    def __init__(self, desk, *, clock=time.time, monotonic=None):
        self.desk = desk
        self.clock = clock
        self.monotonic = monotonic
        self._pending = None
        self._run = None
        self._retry_after = {}
        self.closed = False

    def _elapsed(self):
        if self.monotonic is not None:
            return self.monotonic()
        return time.monotonic() if self.clock is time.time else self.clock()

    def _is_running(self):
        return (self._run is not None and self._run['finished_at'] is None and self.desk.running
                and self._run['worker'] is getattr(self.desk, 'worker', None))

    def _vault_valid(self, storage, vault_ref):
        if storage != 'file':
            return True
        current = getattr(self.desk, '_file', None)
        return current is not None and vault_ref is not None and vault_ref() is current

    def _expire_pending(self):
        pending = self._pending
        if pending is None:
            return
        if (self._elapsed() >= pending['deadline_mono']
                or self.clock() >= pending['expires_at']):
            self._pending = None

    def on_vault_lock(self):
        """Called under desk.lock when the encrypted file vault locks."""
        if self._pending and self._pending['storage'] == 'file':
            self._pending['vault_invalidated'] = True
        if self._run and self._run['storage'] == 'file':
            self._run['results'] = None
            if self._is_running():
                self._run['stopped'] = True
                self.desk.stop.set()

    def _worker_run(self):
        run = self._run
        if run and run['worker'] is threading.current_thread() and run['finished_at'] is None:
            return run
        return None

    def on_recorded(self, access_id, stamp):
        """Track only observations committed by this trial's worker under desk.lock."""
        run = self._worker_run()
        if run is not None:
            run['recorded'][access_id] = stamp

    def on_finished(self):
        """Freeze results under desk.lock after saving the vault, while the worker is alive."""
        run = self._worker_run()
        if run is None:
            return
        run['finished_at'] = self.clock()
        run['progress'] = progress = _safe_progress(run['progress'])
        run['outcomes'] = _safe_outcomes(run['outcomes'])
        if progress.get('retry_at'):
            key = (run['storage'], run['profile_id'])
            self._retry_after[key] = max(self._retry_after.get(key, 0), progress['retry_at'])
        if self._vault_valid(run['storage'], run['vault_ref']):
            try:
                run['results'] = self._collect_results(run)
            except (sqlite3.Error, ValueError, TypeError, OverflowError, KeyError):
                # Never retry against another worker's history or expose database details.
                progress['error'] = progress.get('error') or 'unavailable'

    def on_stop(self):
        """Called under desk.lock when the desk receives a stop action."""
        if self._is_running():
            self._run['stopped'] = True

    def close(self):
        self.closed = True
        self._pending = None
        self._run = None
        self._retry_after.clear()

    def action(self, body):
        if type(body) is not dict:
            raise personal.PersonalError('invalid_request')
        with self.desk.lock:
            if self.closed or self.desk.closed:
                raise personal.PersonalError('unavailable')
            action = 'status' if not body else body.get('action')
            if action == 'options':
                return self._options(body)
            if action == 'preview':
                return self._preview(body)
            if action == 'start':
                return self._start(body)
            if action in ('status', 'result'):
                return self._status(body)
            if action == 'stop':
                return self._stop(body)
            raise personal.PersonalError('invalid_request')

    def _options(self, body):
        if set(body) != {'action', 'storage'}:
            raise personal.PersonalError('invalid_request')
        storage = body.get('storage')
        _validate_storage(self.desk, storage)
        rules = _load_denylist(self.desk.path.parent)
        now = self.clock()
        counts = {}
        for item in self.desk._items():
            if item['storage'] != storage:
                continue
            try:
                label = _validate_provider_label(item['provider'])
            except personal.PersonalError:
                continue
            bucket = counts.setdefault(label, [0, 0])
            bucket[0] += 1
            if _item_skip_reason(self.desk, item, '', 0, rules, now) is None:
                bucket[1] += 1
        providers = [
            dict(provider=label, total=total, eligible_base=elig)
            for label, (total, elig) in sorted(counts.items(), key=lambda pair: pair[0].casefold())
        ]
        conn = self.desk._db.get(storage)
        entries = personal_profiles.entries({storage: conn}) if conn is not None else []
        profiles = []
        for entry in entries:
            target = entry['spec'].get('target', '')
            parsed = urlsplit(target)
            if parsed.scheme == 'https' and not parsed.query:
                profiles.append(dict(profile_id=entry['id'], interval_min=entry['spec'].get('interval_min', 0)))
        return dict(
            schema=SCHEMA,
            storage=storage,
            running=self._is_running(),
            providers=providers,
            profiles=profiles,
            limits=_limits_info(),
        )

    def _preview(self, body):
        allowed = {'action', 'storage', 'providers', 'profile_id', 'sample', 'max_bytes'}
        required = {'action', 'storage', 'providers', 'profile_id', 'sample'}
        if not required <= set(body) or set(body) - allowed:
            raise personal.PersonalError('invalid_request')
        if self.desk.running or self.desk.sync.busy:
            raise personal.PersonalError('busy')
        storage = body['storage']
        _validate_storage(self.desk, storage)

        raw_providers = body['providers']
        if not isinstance(raw_providers, list) or not MIN_PROVIDERS <= len(raw_providers) <= MAX_PROVIDERS:
            raise personal.PersonalError('invalid_providers')
        providers = [_validate_provider_label(p) for p in raw_providers]
        provider_keys = [personal._provider_name(p).casefold() for p in providers]
        if len(set(providers)) != len(providers) or len(set(provider_keys)) != len(provider_keys):
            raise personal.PersonalError('invalid_providers')

        profile_id = body['profile_id']
        spec, _, interval_min = _load_https_profile(self.desk, storage, profile_id)

        sample = body['sample']
        if type(sample) is not int or not 1 <= sample <= MAX_SAMPLE or sample * len(providers) > MAX_TOTAL_REQUESTS:
            raise personal.PersonalError('invalid_sample')

        max_bytes = body.get('max_bytes')
        if max_bytes is not None and (type(max_bytes) is not int or not 1 <= max_bytes <= MAX_TOTAL_BYTES):
            raise personal.PersonalError('invalid_limits')

        now = self.clock()
        if self._retry_after.get((storage, profile_id), 0) > now:
            raise personal.PersonalError('interval_active')

        rules = _load_denylist(self.desk.path.parent)
        per_provider_max_bytes = sample * MAX_CHECK_BYTES
        total_max_bytes = len(providers) * per_provider_max_bytes
        if max_bytes is not None and total_max_bytes > max_bytes:
            raise personal.PersonalError('budget_exhausted')

        budget_remaining = {}
        for label, pkey in zip(providers, provider_keys):
            rem = _provider_budget_remaining(self.desk, storage, pkey)
            if rem is not None and rem < per_provider_max_bytes:
                raise personal.PersonalError('budget_exhausted')
            budget_remaining[label] = rem

        by_provider = {label: [] for label in providers}
        matching_items = []
        for item in self.desk._items():
            if item['storage'] != storage:
                continue
            label = item['provider'].strip()
            if label in by_provider:
                by_provider[label].append(item)
                matching_items.append(item)

        limits = self.desk._admission_limits(matching_items)

        eligible = {}
        skipped = {}
        for label in providers:
            elig_list = []
            skip_counts = _empty_skipped()
            for item in by_provider[label]:
                reason = _item_skip_reason(self.desk, item, profile_id, interval_min, rules, now)
                if reason is None:
                    elig_list.append(item)
                else:
                    skip_counts[reason] += 1
            elig_list.sort(key=lambda item: _sort_key(item, profile_id))
            eligible[label] = elig_list
            skipped[label] = skip_counts

        max_equal_sample = min(len(eligible[label]) for label in providers)
        if max_equal_sample < sample:
            if all(len(eligible[label]) + skipped[label]['budget'] >= sample for label in providers):
                raise personal.PersonalError('budget_exhausted')
            self._pending = None
            short_providers = [label for label in providers if len(eligible[label]) < sample]
            if all(len(eligible[label]) + skipped[label]['cooldown'] >= sample for label in short_providers):
                reason = 'interval_active'
            elif all(len(eligible[label]) + skipped[label]['quarantined'] >= sample for label in short_providers):
                reason = 'quarantined'
            elif all(len(eligible[label]) + skipped[label]['busy'] >= sample for label in short_providers):
                reason = 'busy_accesses'
            else:
                reason = 'insufficient_accesses'
            per_provider = [
                dict(
                    provider=label,
                    selected=0,
                    eligible=len(eligible[label]),
                    total=len(by_provider[label]),
                    concurrency_limit=limits.get(pkey),
                    budget_remaining_bytes=budget_remaining[label],
                    skipped=skipped[label],
                )
                for label, pkey in zip(providers, provider_keys)
            ]
            return dict(
                schema=SCHEMA,
                ready=False,
                reason=reason,
                storage=storage,
                profile_id=profile_id,
                providers=list(providers),
                sample=sample,
                max_equal_sample=max_equal_sample,
                ticket=None,
                selection_digest=None,
                expires_at=None,
                expires_in_s=0,
                estimates=_estimates(0, len(providers), max_bytes),
                per_provider=per_provider,
            )

        chosen_by_provider = {label: eligible[label][:sample] for label in providers}
        ordered = [chosen_by_provider[label][idx] for idx in range(sample) for label in providers]
        if len({item['id'] for item in ordered}) != len(ordered):
            raise personal.PersonalError('invalid_selection')

        fp = _fingerprint(spec)
        selection_digest = hashlib.sha256(
            json.dumps(
                [storage, profile_id, fp.hex(), list(providers), sample,
                 [[item['id'], item['revision']] for item in ordered]],
                separators=(',', ':'),
            ).encode('utf-8')
        ).hexdigest()[:16]

        ticket = secrets.token_urlsafe(32)
        expires_at = now + PREVIEW_SECONDS
        deadline_mono = self._elapsed() + PREVIEW_SECONDS
        estimates = _estimates(sample, len(providers), max_bytes)
        self._pending = dict(
            ticket=ticket,
            selection_digest=selection_digest,
            storage=storage,
            profile_id=profile_id,
            profile_fingerprint=fp,
            providers=tuple(providers),
            provider_keys=tuple(provider_keys),
            sample=sample,
            max_bytes=max_bytes,
            selected_ids=tuple(item['id'] for item in ordered),
            revisions={item['id']: item['revision'] for item in ordered},
            provider_of={item['id']: item['provider'].strip() for item in ordered},
            estimates=estimates,
            expires_at=expires_at,
            deadline_mono=deadline_mono,
            vault_ref=_file_ref(self.desk) if storage == 'file' else None,
            vault_invalidated=False,
        )
        per_provider = [
            dict(
                provider=label,
                selected=sample,
                eligible=len(eligible[label]),
                total=len(by_provider[label]),
                concurrency_limit=limits.get(pkey),
                budget_remaining_bytes=budget_remaining[label],
                skipped=skipped[label],
            )
            for label, pkey in zip(providers, provider_keys)
        ]
        return dict(
            schema=SCHEMA,
            ready=True,
            reason=None,
            storage=storage,
            profile_id=profile_id,
            providers=list(providers),
            sample=sample,
            max_equal_sample=max_equal_sample,
            ticket=ticket,
            selection_digest=selection_digest,
            expires_at=expires_at,
            expires_in_s=PREVIEW_SECONDS,
            estimates=estimates,
            per_provider=per_provider,
        )

    def _start(self, body):
        allowed = {'action', 'ticket', 'confirm', 'selection_digest'}
        required = {'action', 'ticket', 'confirm'}
        if not required <= set(body) or set(body) - allowed:
            raise personal.PersonalError('invalid_request')
        if body.get('confirm') is not True:
            raise personal.PersonalError('confirmation_required')
        if self.desk.running or self.desk.sync.busy:
            raise personal.PersonalError('busy')

        pending = self._pending
        if pending is None:
            raise personal.PersonalError('preview_expired')
        ticket = body.get('ticket')
        if not isinstance(ticket, str) or not ticket.isascii() or not hmac.compare_digest(ticket, pending['ticket']):
            raise personal.PersonalError('preview_expired')
        if 'selection_digest' in body:
            digest = body['selection_digest']
            if (not isinstance(digest, str) or not digest.isascii()
                    or not hmac.compare_digest(digest, pending['selection_digest'])):
                raise personal.PersonalError('selection_changed')

        if pending.get('vault_invalidated') or not self._vault_valid(pending['storage'], pending['vault_ref']):
            self._pending = None
            raise personal.PersonalError('vault_locked')

        now = self.clock()
        if self._elapsed() >= pending['deadline_mono'] or now >= pending['expires_at']:
            self._pending = None
            raise personal.PersonalError('preview_expired')

        storage = pending['storage']
        profile_id = pending['profile_id']
        if self._retry_after.get((storage, profile_id), 0) > now:
            raise personal.PersonalError('interval_active')

        try:
            spec, _, interval_min = _load_https_profile(self.desk, storage, profile_id)
        except personal.PersonalError:
            self._pending = None
            raise personal.PersonalError('profile_changed') from None
        if _fingerprint(spec) != pending['profile_fingerprint']:
            self._pending = None
            raise personal.PersonalError('profile_changed')

        rules = _load_denylist(self.desk.path.parent)
        by_id = {}
        for row in self.desk._items():
            key = row['id']
            if key not in pending['revisions']:
                continue
            # The standard checker selects by ID across all unlocked stores.
            if row['storage'] != storage or key in by_id:
                self._pending = None
                raise personal.PersonalError('selection_changed')
            by_id[key] = row
        chosen_items = []
        for access_id in pending['selected_ids']:
            row = by_id.get(access_id)
            if row is None or row['provider'].strip() != pending['provider_of'][access_id]:
                self._pending = None
                raise personal.PersonalError('selection_changed')
            if (row['revision'] != pending['revisions'][access_id]
                    or row['status'] in UNUSABLE
                    or (row['expires'] and date.fromisoformat(row['expires']) < date.today())):
                self._pending = None
                raise personal.PersonalError('revision_changed')
            if row['status'] in AUTH_LOST:
                self._pending = None
                raise personal.PersonalError('selection_changed')
            if self.desk.listener is not None and self.desk.listener.access_id == access_id:
                self._pending = None
                raise personal.PersonalError('disconnect_first')
            if (row.get('history') or {}).get('quarantined') or rules.match(row['proxy']):
                self._pending = None
                raise personal.PersonalError('selection_changed')
            checked = row.get('checked_at')
            if (checked is not None and checked > now) or (
                    interval_min > 0 and not list(personal_profiles.eligible([row], profile_id, interval_min, False, now))):
                self._pending = None
                raise personal.PersonalError('interval_active')
            charged = max(row['traffic_bytes'], row.get('reserved_bytes', 0))
            if row.get('over_limit') or (row['limit_mb'] > 0 and charged + MAX_CHECK_BYTES > row['limit_mb'] * 1_000_000):
                self._pending = None
                raise personal.PersonalError('budget_exhausted')
            chosen_items.append(row)

        per_provider_max_bytes = pending['sample'] * MAX_CHECK_BYTES
        if pending['max_bytes'] is not None and len(pending['providers']) * per_provider_max_bytes > pending['max_bytes']:
            self._pending = None
            raise personal.PersonalError('budget_exhausted')
        for pkey in pending['provider_keys']:
            rem = _provider_budget_remaining(self.desk, storage, pkey)
            if rem is not None and rem < per_provider_max_bytes:
                self._pending = None
                raise personal.PersonalError('budget_exhausted')

        self.desk._admission_limits(chosen_items)

        self._pending = None
        check_body = dict(spec)
        check_body.pop('retry_quarantined', None)
        check_body['ids'] = list(pending['selected_ids'])
        self.desk.handle('check', check_body)

        self._run = dict(
            id=secrets.token_hex(8),
            storage=storage,
            profile_id=profile_id,
            providers=pending['providers'],
            sample=pending['sample'],
            selected_ids=pending['selected_ids'],
            provider_of=pending['provider_of'],
            estimates=dict(pending['estimates']),
            started_at=now,
            finished_at=None,
            stopped=False,
            vault_ref=pending['vault_ref'],
            worker=getattr(self.desk, 'worker', None),
            progress=self.desk.progress,
            outcomes=self.desk.outcomes,
            recorded={},
            results=None,
        )
        return self._render_run()

    def _stop(self, body):
        if set(body) != {'action', 'trial_id'} or type(body['trial_id']) is not str:
            raise personal.PersonalError('invalid_request')
        if self._run is None or body['trial_id'] != self._run['id']:
            raise personal.PersonalError('stale_trial')
        if self._is_running():
            self._run['stopped'] = True
            self.desk.stop.set()
        return self._render_run()

    def _status(self, body):
        if body and set(body) != {'action'}:
            raise personal.PersonalError('invalid_request')
        return self._render_run()

    def _collect_results(self, run):
        conn = self.desk._db.get(run['storage'])
        if conn is None:
            return None
        recorded = run['recorded']
        read_now = max(recorded.values(), default=time.time())
        by_provider = {label: [] for label in run['providers']}
        for key, _, _, _, _, _, trimmed_at, events in personal_history._rows(
                conn, read_now, access_ids=recorded):
            event = next((e for e in events if e.task == run['profile_id'] and e.at == recorded[key]), None)
            if event is None:
                continue
            by_provider[run['provider_of'][key]].append((event, (0, key), trimmed_at is not None))

        rows = []
        row_shares = []
        for label in run['providers']:
            picked = sorted(by_provider[label], key=lambda item: item[0].at, reverse=True)
            cell = provider_report._cell(picked, run['sample'], None)
            for cost_key in ('rate_usd_per_gb', 'cost_usd', 'cost_per_success_usd'):
                cell.pop(cost_key, None)
            rows.append(dict(profile_id=run['profile_id'], provider=label, **cell))
            row_shares.append(provider_report._largest_share(picked))

        rel = provider_report.reliability(
            rows,
            [dict(row) for row in rows],
            row_shares,
            list(row_shares),
            list(run['providers']),
            [run['profile_id']],
        )
        short = sum(1 for row in rows if row['insufficient'])
        return dict(
            schema=RESULT_SCHEMA,
            profile_id=run['profile_id'],
            storage=run['storage'],
            sample=run['sample'],
            providers=list(run['providers']),
            comparable=not short,
            insufficient_cells=short,
            rows=rows,
            reliability=rel,
        )

    def _render_run(self):
        self._expire_pending()
        pending = self._pending
        has_preview = (
            pending is not None
            and not pending.get('vault_invalidated')
            and self._vault_valid(pending['storage'], pending['vault_ref'])
        )
        preview_expires_at = pending['expires_at'] if has_preview else None

        run = self._run
        if run is None:
            return dict(
                schema=SCHEMA,
                state='idle',
                trial_id=None,
                running=False,
                desk_running=self.desk.running,
                has_preview=has_preview,
                preview_expires_at=preview_expires_at,
            )

        if not self._vault_valid(run['storage'], run['vault_ref']):
            return dict(
                schema=SCHEMA,
                state='vault_locked',
                trial_id=run['id'],
                storage=run['storage'],
                running=False,
                desk_running=self.desk.running,
                has_preview=False,
                preview_expires_at=None,
                results=None,
            )

        running = self._is_running()
        progress = _safe_progress(run['progress'])
        outcomes = _safe_outcomes(run['outcomes'])
        if running:
            state = 'stopping' if run['stopped'] else 'running'
        else:
            error = progress.get('error')
            checked = progress['checked']
            if run['stopped']:
                state = 'stopped'
            elif error and checked == 0:
                state = 'failed'
            elif error or checked < len(run['selected_ids']):
                state = 'partial'
            else:
                state = 'completed'

        return dict(
            schema=SCHEMA,
            state=state,
            trial_id=run['id'],
            running=running,
            desk_running=self.desk.running,
            storage=run['storage'],
            profile_id=run['profile_id'],
            providers=list(run['providers']),
            sample=run['sample'],
            started_at=run['started_at'],
            finished_at=run['finished_at'],
            estimates=dict(run['estimates']),
            progress=progress,
            outcomes=outcomes,
            results=run['results'],
            has_preview=has_preview,
            preview_expires_at=preview_expires_at,
        )

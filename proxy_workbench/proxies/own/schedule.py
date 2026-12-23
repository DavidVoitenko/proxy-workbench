"""Session timers for explicitly chosen private accesses.

File selections and unfinished queues can survive this process. A plan is created by an explicit confirmed
request, keeps the selected IDs as given and never widens them. Each run goes
through the desk's own ``check`` action, so cooldown, quarantine, denylist and
service backoff stay in one place. Any sign that the vault, the selection or
the profile changed pauses the plan for good: it is never resumed on its own.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import secrets
import threading
import time
import weakref

from . import schedule_recovery as recovery, schedule_saved as saved
from .desk import CHECK_RATE, CHECK_WORKERS, PersonalDesk, PersonalError


MIN_INTERVAL = 15
MAX_INTERVAL = 10080
MAX_PLANS = 20
MAX_IDS = 200
MIN_GAP = 60  # seconds between two scheduled runs, even after a sleep
BUSY_RETRY = 300  # the desk is busy with a manual job: try again later
MAX_BACKOFF = MAX_INTERVAL * 60
RECOVERY_INTERVALS = 4
POLL_RUNNING = 2.0
MAX_SLEEP = 60.0
STORAGES = ('session', 'file')
UNUSABLE = frozenset({'expired', 'delete_pending', 'unavailable'})
AUTH_LOST = frozenset({'auth_failed', 'auth_required'})
SERVICE_ERRORS = recovery.SERVICE_ERRORS
# Desk refusals that mean the stored selection no longer holds.
PAUSE_CODES = {
    'invalid_selection': 'selection_changed',
    'check_selection_changed': 'selection_changed',
    'invalid_record': 'selection_changed',
    'invalid_target': 'profile_changed',
    'vault_locked': 'vault_locked',
    'vault_unavailable': 'vault_locked',
    'select_storage': 'vault_locked',
    'unavailable': 'unavailable',
}
_PROFILE = re.compile('[a-f0-9]{24}')
log = logging.getLogger(__name__)


def _fingerprint(spec):
    # Never retain target URLs or search terms past a vault lock.
    return hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).digest()


class Schedule:
    def __init__(self, desk, *, clock=time.time, background=True, monotonic=None):
        self.desk = desk
        self.clock = clock
        self.monotonic = monotonic
        self._gap_until = None
        self._power_retry = None
        self.background = background
        self.plans = {}
        # A deferred batch may leave checked_at unchanged. Share the recovery
        # cooldown between plans for the same access revision in this session.
        self._recovery_until = {}
        self.inflight = None
        self.last_finish = None
        self.closed = False
        self.lock = threading.RLock()
        self.wake = threading.Event()
        self.thread = None
        self.eco = False

    # Public contract -------------------------------------------------

    def action(self, payload):
        if type(payload) is not dict:
            raise PersonalError('invalid_request')
        action = payload.get('action')
        # Always take these in the same order. No manual action can swap a
        # credential, lock the file or start another job between check and use.
        with self.lock, self.desk.lock:
            if self.closed:
                raise PersonalError('unavailable')
            if action in ('create', 'delete') and 'saved' in payload:
                if set(payload) != {'action', 'confirm', 'saved'}:
                    raise PersonalError('invalid_request')
                if payload['confirm'] is not True:
                    raise PersonalError('confirmation_required')
            if action == 'create':
                if 'saved' in payload:
                    payload = saved.selection(self, payload['saved'])
                plan = self._create(payload)
                result = self._listing()
                result['created'] = plan['id']
            elif action == 'list':
                if set(payload) - {'action', 'saved'} or payload.get('saved', True) is not True:
                    raise PersonalError('invalid_request')
                result = self._listing()
                if 'saved' in payload:
                    result['saved'] = saved.listing(self)
            elif action == 'delete':
                if 'saved' in payload:
                    key, _ = saved.find(self, payload['saved'])
                    saved.forget(self.desk, key)
                else:
                    self._delete(payload)
                result = self._listing()
            elif action == 'run-due':
                if set(payload) != {'action'}:
                    raise PersonalError('invalid_request')
                result = self._tick()
                result.update(self._listing())
            else:
                raise PersonalError('invalid_request')
            self._ensure_thread()
        self.wake.set()
        return result

    def close(self):
        with self.lock:
            self.closed = True
            with self.desk.lock:
                for plan in self.plans.values():
                    if 'network_limit' in plan and plan.get('tail') and self.inflight is None:
                        try:
                            recovery.update_hold(self.desk, plan)
                        except PersonalError:
                            log.warning('private schedule hold could not be saved')
            self.plans.clear()
            self._recovery_until.clear()
            self.inflight = None
            thread = self.thread
        self.wake.set()
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=5)

    # Plans -----------------------------------------------------------

    def create_device_timer(self, body, window):
        """Only the live owner review can supply this in-memory permission."""
        with self.lock, self.desk.lock:
            if self.closed or not window.active(verify=True):
                raise PersonalError('check_selection_changed')
            plan = self._create(body, device=window)
            self._ensure_thread()
        self.wake.set()
        return plan['id']

    def _create(self, body, *, device=None):
        if body.get('confirm') is not True:
            raise PersonalError('confirmation_required')
        allowed = {'action', 'confirm', 'ids', 'storage', 'profile_id', 'interval_min'}
        if set(body) - allowed:
            raise PersonalError('invalid_request')
        storage = body.get('storage')
        if storage not in STORAGES:
            raise PersonalError('select_storage')
        task = body.get('profile_id')
        if not isinstance(task, str) or not _PROFILE.fullmatch(task):
            raise PersonalError('invalid_selection')
        minutes = body.get('interval_min')
        if type(minutes) is not int or (minutes != 10 if device is not None
                                        else not MIN_INTERVAL <= minutes <= MAX_INTERVAL):
            raise PersonalError('invalid_interval')
        ids = body.get('ids')
        if (not isinstance(ids, list) or not 1 <= len(ids) <= MAX_IDS
                or any(type(i) is not str for i in ids) or len(set(ids)) != len(ids)):
            raise PersonalError('invalid_selection')
        previous = next((p for p in self.plans.values() if p['storage'] == storage
                         and p['profile_id'] == task and set(p['ids']) == set(ids)), None)
        if previous:
            # Fresh consent after relocking can replace an inert timer. Never
            # remove the saved selection belonging to the current unlock.
            if storage != 'file' or previous['vault']() is self.desk._file:
                raise PersonalError('plan_exists')
            if self.inflight and self.inflight['plan'] == previous['id']:
                raise PersonalError('busy')
        elif len(self.plans) >= MAX_PLANS:
            raise PersonalError('plan_limit')
        listing = self.desk.handle('list', {})
        if storage == 'file' and not listing.get('file_unlocked'):
            raise PersonalError('vault_locked')
        profile = next((p for p in listing.get('profiles', ())
                        if p['storage'] == storage and p['id'] == task), None)
        if profile is None:
            raise PersonalError('invalid_selection')
        spec = dict(profile['spec'])
        if (spec.get('interval_min') or 0) > minutes:
            # The desk would refuse every run because of its own cooldown.
            raise PersonalError('invalid_interval')
        rows = {row['id']: row for row in listing.get('items', ())}
        chosen = [rows.get(i) for i in ids]
        if any(row is None or row['storage'] != storage or row['status'] in UNUSABLE for row in chosen):
            raise PersonalError('invalid_selection')
        vault = None
        if storage == 'file':
            vault = self._file_ref()
            if vault is None:
                raise PersonalError('vault_locked')
        now = self.clock()
        plan = dict(id=secrets.token_hex(8), storage=storage, profile_id=task, fingerprint=_fingerprint(spec),
                    ids=tuple(ids), revisions={row['id']: row['revision'] for row in chosen},
                    vault=vault, interval_min=minutes, created_at=now,
                    next_at=now + minutes * 60, backoff_until=None, failures=0,
                    state='active', reason=None, last=None)
        if device is not None:
            plan.update(device_timer=device, next_at=now + device.delay,
                        hold_elapsed=self._elapsed() + device.delay)
        elif storage == 'file' and isinstance(self.desk, PersonalDesk):
            reason = saved.attach(self, plan, listing)
            if reason:
                self._pause(plan, reason)
            elif plan.get('restored') or plan.get('tail'):
                # Re-anchor the remaining service wait and the newly confirmed
                # interval to this process's elapsed clock, never a saved one.
                wait = max(plan['next_at'], plan['backoff_until'] or 0) - now
                plan['hold_elapsed'] = self._elapsed() + wait
            for key, (_, _, until) in plan.get('tail', {}).items():
                if until:
                    identity = (storage, key, plan['revisions'][key])
                    self._recovery_until[identity] = max(until, self._recovery_until.get(identity, 0))
        self.plans[plan['id']] = plan
        if previous:
            self._delete({'id': previous['id']})
        return plan

    def _delete(self, body):
        if set(body) - {'action', 'id'} or not isinstance(body.get('id'), str):
            raise PersonalError('invalid_request')
        plan = self.plans.pop(body['id'], None)
        if plan is None:
            raise PersonalError('invalid_selection')
        if self._recovery_until:
            retained = {(p['storage'], key, revision) for p in self.plans.values()
                        for key, revision in p['revisions'].items()}
            self._recovery_until = {key: at for key, at in self._recovery_until.items() if key in retained}
        if self.inflight and self.inflight['plan'] == plan['id']:
            run, self.inflight = self.inflight, None
            if run['scheduled']:
                run['scheduled'].cancelled = True
            if self.desk.running and run['worker'] is getattr(self.desk, 'worker', None):
                self.desk.handle('stop', {})
            self._record_finish(max(run['last_seen'], self.clock()))
        if ('device_timer' not in plan and plan['storage'] == 'file' and isinstance(self.desk, PersonalDesk)
                and self.desk._file is not None and plan['vault']() is self.desk._file):
            saved.forget(self.desk, recovery._key(plan))

    def _file_ref(self):
        """Identity of the unlocked file vault. A relock yields a new object."""
        vault = getattr(self.desk, '_file', None)
        if vault is None:
            return None
        try:
            return weakref.ref(vault)
        except TypeError:
            return None

    def _pause(self, plan, reason):
        plan.update(state='paused', reason=reason, next_at=None, backoff_until=None)

    # Status ----------------------------------------------------------

    def _listing(self, *, read_only=False):
        """Counts and opaque IDs only. No names, no addresses, no targets."""
        plans = []
        now = self.clock()
        earliest = self._earliest_start(now)
        for plan in self.plans.values():
            if not read_only and plan['storage'] == 'file' and plan['state'] == 'active':
                vault = plan['vault']()
                if vault is None or vault is not getattr(self.desk, '_file', None):
                    self._pause(plan, 'vault_locked')
            row = dict(id=plan['id'], storage=plan['storage'], state=plan['state'], reason=plan['reason'],
                       interval_min=plan['interval_min'], count=len(plan['ids']),
                       next_at=plan['next_at'], backoff_until=plan['backoff_until'],
                       failures=plan['failures'], last=dict(plan['last']) if plan['last'] else None,
                       running=bool(self.inflight and self.inflight['plan'] == plan['id']))
            if 'device_timer' in plan:
                row['device_until'] = plan['device_timer'].until
                if not plan['device_timer'].active():
                    row.update(state='paused', reason='selection_changed', next_at=None, backoff_until=None)
                    plans.append(row)
                    continue
            if plan['state'] == 'active':
                # Translate short elapsed-time holds for the desktop without
                # overwriting either the original deadline or service backoff.
                retry = max(earliest, self._ready(plan, now))
                if retry > now and retry > plan['next_at']:
                    row['backoff_until'] = retry
                row.update(profile_id=plan['profile_id'], ids=list(plan['ids']))
                if plan.get('tail'):
                    row['pending'] = len(plan['tail'])
                if 'network_limit' in plan or plan.get('requires_network'):
                    row['network_paused'] = not recovery.permitted(plan)
                    if row['network_paused']:
                        # Report a temporary pause without clearing the actual
                        # deadline, service backoff or permanent pause reasons.
                        row.update(state='paused', next_at=None, backoff_until=None)
            plans.append(row)
        return dict(plans=plans, thread=self.thread is not None and self.thread.is_alive())

    # Runs ------------------------------------------------------------

    def _elapsed(self):
        # The desk also allows an injected clock after construction. In
        # single-clock simulations the same clock advances both timelines.
        if self.monotonic is not None:
            return self.monotonic()
        return time.monotonic() if self.clock is time.time else self.clock()

    def _record_finish(self, now):
        self.last_finish = now
        self._gap_until = self._elapsed() + MIN_GAP

    def _earliest_start(self, now):
        if self.last_finish is None:
            return now
        # A forward clock correction cannot consume a real inter-run gap.
        # The wall-clock bound also keeps the existing rollback protection.
        return max(self.last_finish + MIN_GAP, now + max(0, self._gap_until - self._elapsed()))

    def _tick(self):
        """Finish the run in flight, otherwise start at most one due plan."""
        result = dict(started=None, finished=None)
        for current in tuple(self.plans.values()):
            if 'device_timer' in current and not current['device_timer'].active():
                self._delete({'id': current['id']})
        if self.inflight is not None:
            # Restoring a rolled-back clock must not skip the gap or backoff.
            # A job cannot have ended before we last saw it running.
            self.inflight['last_seen'] = max(self.inflight['last_seen'], self.clock())
            if self.desk.running and self.inflight['worker'] is getattr(self.desk, 'worker', None):
                plan = self.plans.get(self.inflight['plan'])
                limit = plan.get('network_limit') if plan else None
                if (limit is not None and self.inflight['worker'] is not None
                        and not self.inflight.get('network_stop') and not limit.allowed()):
                    self.desk.handle('stop', {})
                    self.inflight['network_stop'] = True
                scheduled = self.inflight['scheduled']
                if scheduled:
                    try:
                        scheduled.seal_progress(self.desk)
                    except PersonalError:
                        self._pause(plan, 'vault_locked')
                return result
            result['finished'] = self._finish()
            return result
        now = self.clock()
        if self._earliest_start(now) > now:
            return result
        due = [p for p in self.plans.values() if p['state'] == 'active' and self._ready(p, now) <= now]
        if not due:
            return result
        # A manual worker owns the entire desk. Avoid one expensive listing
        # and power probe per overdue plan while it is still running.
        if self.desk.running:
            for pending in due:
                self._refused(pending, 'busy', now)
            return result
        advice = None
        if self.eco:
            # One reading covers plans falling due at slightly different
            # times. Only a deferral is shared, never an old mains reading.
            elapsed = self._elapsed()
            wait = self._power_retry - elapsed if self._power_retry is not None else 0
            if not 0 < wait <= MAX_SLEEP:
                advice = self._power_advice()
                wait = MAX_SLEEP if advice is None else 0
                self._power_retry = elapsed + wait if wait else None
            if wait:
                for pending in due:
                    pending['power_until'] = self._power_retry
                return result
        # A common battery or busy retry time erases priority if used to
        # order the backlog. Keep the oldest original deadline first.
        plan = min(due, key=lambda p: p['next_at'])
        try:
            if self._start(plan, now, advice):
                result['started'] = plan['id']
        except PersonalError as exc:
            # A provider sync can own the whole desk even when no check
            # worker was running at the initial busy test.
            affected = due if exc.code == 'busy' else (plan,)
            for pending in affected:
                self._refused(pending, exc.code, now, getattr(exc, 'retry_at', None))
        except Exception:
            # Unknown failures stay visible and need a new explicit plan.
            log.warning('scheduled private check failed to start')
            self._pause(plan, 'unavailable')
        return result

    @staticmethod
    def _power_advice():
        from ..jobs.eco import recommendation
        try:
            advice = recommendation()
            return None if advice['on_battery'] is True else advice
        except Exception:
            # A broken probe must not permanently pause unrelated plans.
            # Retry on the normal battery cadence, without starting a check.
            log.warning('private schedule power probe failed')
            return None

    def _ready(self, plan, now):
        ready = max(plan['next_at'], plan['backoff_until'] or 0)
        if 'hold_elapsed' in plan:
            ready = max(ready, now + max(0, plan['hold_elapsed'] - self._elapsed()))
        if not recovery.permitted(plan):
            return max(ready, now + MAX_SLEEP)
        if 'power_until' in plan:
            wait = plan['power_until'] - self._elapsed()
            if 0 < wait <= MAX_SLEEP:
                return max(ready, now + wait)
        return ready

    def _verify(self, plan, listing, profile):
        """Return a pause reason if the saved selection no longer holds."""
        if 'device_timer' in plan and not plan['device_timer'].active(verify=True):
            return 'selection_changed'
        if plan['storage'] == 'file':
            ref = plan['vault']
            current = getattr(self.desk, '_file', None)
            if not listing.get('file_unlocked') or current is None or ref() is not current:
                return 'vault_locked'
        if profile is None or _fingerprint(profile['spec']) != plan['fingerprint']:
            return 'profile_changed'
        rows = {}
        for row in listing.get('items', ()):
            key = row['id']
            if key in rows and key in plan['revisions']:
                return 'selection_changed'
            rows[key] = row
        for key in plan['ids']:
            row = rows.get(key)
            if row is None or row['storage'] != plan['storage']:
                return 'selection_changed'
            if row['revision'] != plan['revisions'][key] or row['status'] in UNUSABLE:
                return 'revision_changed'
            if row['status'] in AUTH_LOST:
                return 'auth_failed'
            if 'device_timer' in plan:
                from proxy_workbench.vpn.personal import MAX_AGE
                if (row['status'] != 'passed' or row.get('over_limit') or not row.get('checked_at')
                        or not 0 <= self.clock() - row['checked_at'] < MAX_AGE):
                    return 'selection_changed'
            if key in plan.get('tail', {}) and row['checked_at'] != plan['tail'][key][0]:
                return 'selection_changed'
        return None

    def _selection(self, plan, listing, now):
        """Only retry a due private access after the entire plan passed verification."""
        rows = {row['id']: row for row in listing['items']}
        ids, retries = [], {}
        delay = RECOVERY_INTERVALS * plan['interval_min'] * 60
        for key in plan.get('tail', plan['ids']):
            row = rows[key]
            history = row.get('history') or {}
            checked = row.get('checked_at')
            # A clock rollback can temporarily hide the latest observations
            # (including a quarantine) from the rolling history.
            if row.get('over_limit') or (checked is not None and checked > now):
                continue
            if history.get('quarantined'):
                # Authentication pauses the plan in _verify. Never retry a
                # blocked, locally denied or unavailable access on this path.
                if row['status'] not in ('failed', 'timeout', 'target_unavailable'):
                    continue
                if type(checked) not in (int, float) or not 0 < checked <= now - delay:
                    continue
                identity = (row['storage'], key, row['revision'])
                if self._recovery_until.get(identity, 0) > now:
                    continue
                retries[identity] = now + delay
            ids.append(key)
        if not ids:
            raise PersonalError('interval_active')
        return ids, retries

    def _start(self, plan, now, advice):
        listing = self.desk.handle('list', {})
        if listing.get('running'):
            raise PersonalError('busy')
        profile = next((p for p in listing.get('profiles', ())
                        if p['storage'] == plan['storage'] and p['id'] == plan['profile_id']), None)
        reason = self._verify(plan, listing, profile)
        if reason:
            self._pause(plan, reason)
            return False
        # Both locks remain held through selection and the ordinary check
        # action. Never forward a retry flag supplied by a saved profile.
        ids, retries = self._selection(plan, listing, now)
        body = dict(profile['spec'], ids=ids)
        body.pop('retry_quarantined', None)
        if retries:
            body['retry_quarantined'] = True
        # A saved profile or a request body cannot set launch limits.
        options = {}
        if advice is not None and 'recommended_workers' in advice:
            from ..jobs.eco import check_limits
            options['launch_limits'] = check_limits(CHECK_WORKERS, CHECK_RATE, advice)
        if isinstance(self.desk, PersonalDesk):
            options['apply_saved_reference'] = False  # Preserve the approved profile ID.
            options['scheduled'] = recovery.ScheduledRun(plan, self.clock, retries)
            body['expected_accesses'] = [[plan['storage'], plan['revisions'][key]] for key in ids]
        # The network may have changed during profile verification.
        if not recovery.permitted(plan):
            return False
        self.desk.handle('check', body, **options)
        # The worker must acquire the desk lock before taking its first
        # entry. Save the admitted order and ceilings before releasing it.
        if options.get('scheduled'):
            options['scheduled'].seal_progress(self.desk)
        self._recovery_until.update(retries)
        self.inflight = dict(plan=plan['id'], last_seen=now, worker=getattr(self.desk, 'worker', None),
                             retries=tuple(retries), skipped=len(plan['ids']) - len(ids),
                             outcomes=self.desk.outcomes, progress=self.desk.progress,
                             scheduled=options.get('scheduled'))
        return True

    def _refused(self, plan, code, now, retry_at=None):
        if code == 'check_cooldown':
            plan['backoff_until'] = retry_at or (now + BUSY_RETRY)
        elif code == 'busy':
            plan['backoff_until'] = now + BUSY_RETRY
        elif code in ('interval_active', 'disconnect_first'):
            # Nothing to check now. Try again one interval later, no burst.
            plan['next_at'] = now + plan['interval_min'] * 60
            plan['backoff_until'] = None
            if not plan.get('tail'):
                plan['last'] = dict(at=now, outcome=code)
        else:
            self._pause(plan, PAUSE_CODES.get(code, 'refused'))
            if not plan.get('tail'):
                plan['last'] = dict(at=now, outcome=code)

    def _finish(self):
        run, self.inflight = self.inflight, None
        now = run['last_seen']
        self._record_finish(now)
        plan = self.plans.get(run['plan'])
        if plan is None:
            return None
        progress, statuses = run['progress'], run['outcomes']
        scheduled = run['scheduled']
        if scheduled:
            checked, passed = scheduled.counts(statuses)
            tail = scheduled.pending(progress)
            if tail:
                plan['tail'] = tail
            else:
                plan.pop('tail', None)
            skipped = len(plan['ids']) - checked - len(tail)
        else:
            checked, passed = sum(statuses.values()), statuses.get('passed', 0)
            skipped = run['skipped'] + progress.get('skipped', 0)
        plan['last'] = dict(at=now, checked=checked, passed=passed, failed=checked - passed,
                            skipped=skipped, error=progress.get('error'))
        if plan['state'] == 'paused':
            # A vault relock may have been observed before result collection.
            return plan['id']
        error = progress.get('error')
        if error == 'vault_locked' or 'vault_locked' in statuses:
            self._pause(plan, 'vault_locked')
        elif AUTH_LOST.intersection(statuses):
            self._pause(plan, 'auth_failed')
        elif error in SERVICE_ERRORS:
            # Keep the service's refusal (429, 503, network down): grow the
            # wait, never retry sooner than the plan's own interval.
            plan['backoff_until'] = recovery.deadline(plan, now, progress)
            plan['failures'] += 1
            plan['hold_elapsed'] = self._elapsed() + plan['backoff_until'] - now
            for identity in run['retries']:
                self._recovery_until[identity] = max(self._recovery_until[identity], plan['backoff_until'])
            plan['next_at'] = now + plan['interval_min'] * 60
        else:
            plan['failures'] = 0
            plan.pop('hold_elapsed', None)
            plan['backoff_until'] = None
            # Counting from the end of the run keeps the desk's cooldown
            # satisfied and collapses runs missed during a sleep into one.
            plan['next_at'] = now + plan['interval_min'] * 60
        if 'device_timer' in plan and plan['state'] == 'active':
            # A wall clock jump cannot consume the agreed ten-minute interval.
            plan['hold_elapsed'] = max(plan.get('hold_elapsed', 0), self._elapsed() + plan['interval_min'] * 60)
        if scheduled and plan.get('tail'):
            try:
                recovery.update_hold(self.desk, plan)
            except PersonalError:
                self._pause(plan, 'vault_locked')
        return plan['id']

    # Background thread -----------------------------------------------

    def _ensure_thread(self):
        """One daemon thread, and only while an active plan exists."""
        if (not self.background or self.closed or self.thread is not None
                or not any(p['state'] == 'active' for p in self.plans.values())):
            return
        self.thread = threading.Thread(target=self._loop, name='personal-schedule', daemon=True)
        self.thread.start()

    def _delay(self):
        if self.inflight is not None:
            return POLL_RUNNING
        now = self.clock()
        ready = [self._ready(p, now) for p in self.plans.values() if p['state'] == 'active']
        next_wake = max(self._earliest_start(now), min(ready))
        return max(1.0, min(MAX_SLEEP, next_wake - now))

    def _loop(self):
        while True:
            self.wake.clear()
            with self.lock:
                if self.closed or (self.inflight is None
                                   and not any(p['state'] == 'active' for p in self.plans.values())):
                    self.thread = None
                    return
                try:
                    with self.desk.lock:
                        self._tick()
                except PersonalError as exc:
                    if exc.code == 'unavailable':  # the desk is closed
                        for plan in self.plans.values():
                            if plan['state'] == 'active':
                                self._pause(plan, 'unavailable')
                        self.inflight = None
                except Exception:
                    log.warning('private schedule tick failed')
                    for plan in self.plans.values():
                        if plan['state'] == 'active':
                            self._pause(plan, 'unavailable')
                    self.inflight = None
                delay = self._delay() if any(p['state'] == 'active' for p in self.plans.values()) \
                    or self.inflight else 0
            if delay:
                self.wake.wait(delay)

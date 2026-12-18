"""Private schedule checkpoints. No timer or permission is loaded from the vault."""
from __future__ import annotations

import hashlib
import json
import secrets

from . import personal_recovery
from .personal import CHECK_WORKERS, PersonalError, _effective_limits, _provider_name


SERVICE_ERRORS = frozenset({'target_unavailable', 'network_down', 'network_uncertain', 'unavailable'})


def deadline(plan, now, progress):
    from .personal_schedule import MAX_BACKOFF
    delay = min(plan['interval_min'] * 60 * 2 ** min(plan['failures'] + 1, 10), MAX_BACKOFF)
    return max(now + delay, progress.get('retry_at') or 0)


def permitted(plan):
    limit = plan.get('network_limit')
    return limit.allowed() if limit is not None else not plan.get('requires_network')


def _key(plan):
    # Reordering the same selection in the UI is immaterial. The saved
    # remainder retains the original dispatch order.
    return hashlib.sha256(json.dumps([plan['profile_id'], plan['interval_min'],
                                     sorted(plan['ids'])]).encode()).digest()


def _binding(plan):
    return hashlib.sha256(plan['fingerprint'] + json.dumps(plan['revisions'], sort_keys=True).encode()).hexdigest()


def _when(value):
    return type(value) in (float, int) and 0 <= value <= 253402300799


def restore(desk, plan):
    """Validate a checkpoint into a candidate. The caller decides whether to arm it."""
    conn = desk._db['file']
    if not personal_recovery._has(conn, 'private_schedule_tail'):
        return
    row = conn.execute('SELECT payload FROM private_schedule_tail WHERE selection=?', (_key(plan),)).fetchone()
    if not row:
        return
    try:
        data = json.loads(row[0])
        pending = data['pending']
        if (type(pending) is not dict or not pending or pending.keys() - plan['revisions'].keys()
                or type(data['restricted']) is not bool or not _when(data['at']) or not _when(data['until'])
                or data['error'] not in SERVICE_ERRORS | {None}
                or any(type(data[field]) is not int for field in ('checked', 'passed', 'failures'))
                or data['failures'] < 0 or data['until'] < data['at']
                or not 0 <= data['passed'] <= data['checked'] <= len(plan['ids']) - len(pending)):
            raise ValueError
        for stamp, ceiling, recovery in pending.values():
            if ((stamp is not None and not _when(stamp)) or not _when(recovery)
                    or type(ceiling) is not int or not 1 <= ceiling <= CHECK_WORKERS):
                raise ValueError
        if data['profile'] != plan['fingerprint'].hex():
            return 'profile_changed'
        if data['binding'] != _binding(plan):
            return 'revision_changed'
    except (ValueError, KeyError, TypeError, RecursionError):
        raise PersonalError('invalid_record') from None
    checked, passed = data['checked'], data['passed']
    plan.update(tail=pending, failures=data['failures'],
                requires_network=data['restricted'] or plan.get('requires_network', False),
                backoff_until=data['until'], last=dict(
                    at=data['at'], checked=checked, passed=passed, failed=checked - passed,
                    skipped=len(plan['ids']) - checked - len(pending), error=data['error']))


def update_hold(desk, plan):
    # A scheduler tick can observe completion later than the worker did,
    # and a network restriction can be added while already waiting.
    if ('device_timer' in plan or plan['storage'] != 'file' or not plan.get('tail') or not plan['vault']()
            or plan['vault']() is not desk._file):
        return
    conn = desk._db['file']
    key = _key(plan)
    row = conn.execute('SELECT payload FROM private_schedule_tail WHERE selection=?', (key,)).fetchone()
    if not row:
        return
    data = json.loads(row[0])
    until = max(data['until'], plan.get('backoff_until') or 0)
    restricted = data['restricted'] or 'network_limit' in plan
    if until != data['until'] or restricted != data['restricted']:
        data.update(until=until, restricted=restricted)
        conn.execute('UPDATE private_schedule_tail SET payload=? WHERE selection=?',
                     (json.dumps(data, allow_nan=False), key))
        desk._save_file()


class ScheduledRun:
    """Owned by one worker. The desk lock protects its queue and every file seal."""

    def __init__(self, plan, clock, retries):
        self.plan = plan
        self.clock = clock
        self.retries = retries
        self.resuming = bool(plan.get('tail'))
        self.persisted = self.resuming
        self.sealed = None
        self.previous = plan['last'] if self.resuming else {}
        self.salt = secrets.token_bytes(16)
        self.retry_at = 0
        self.cancelled = False
        self.entries = {}

    def permitted(self):
        return (not self.cancelled and permitted(self.plan)
                and ('device_timer' not in self.plan or self.plan['device_timer'].active(verify=True)))

    def begin(self, remaining, items, limits):
        if self.plan['storage'] == 'file':
            vault = self.plan['vault']()
            try:
                vault.require_current(vault.unlock_id)
            except Exception:
                raise PersonalError('vault_locked') from None
        self.remaining = remaining
        tail = self.plan.get('tail', {})
        ceilings = {}
        for item in items:
            key = item['id']
            if item['storage'] != self.plan['storage'] or item['revision'] != self.plan['revisions'][key]:
                raise PersonalError('invalid_selection')
            provider = _provider_name(item['provider']).casefold()
            cap = limits.get(provider, CHECK_WORKERS)
            if key in tail:
                cap = min(cap, tail[key][1])
                ceilings[provider] = min(cap, ceilings.get(provider, cap))
            identity = (item['storage'], key, item['revision'])
            self.entries[key] = (item['checked_at'], cap, self.retries.get(identity, 0))
        return _effective_limits(limits, ceilings)

    def delay(self, desk, config, when):
        if when > self.retry_at:
            self.retry_at = when
            personal_recovery.record_delay(desk, self.plan['storage'], self.salt, config, when)

    def pending(self, progress):
        # A gateway skip is an ordinary skip when no other work was interrupted.
        if len(self.remaining.pending) == progress.get('gateway_wait_skipped', 0):
            return {}
        return {key: self.entries[key] for key in self.remaining.pending}

    def counts(self, outcomes):
        return (self.previous.get('checked', 0) + sum(outcomes.values()),
                self.previous.get('passed', 0) + outcomes.get('passed', 0))

    def _progress(self, desk):
        # Entries can only leave this worker's queue. Include a new network
        # restriction even if the outstanding reply has been stalled for hours.
        return (len(self.remaining.pending), 'network_limit' in self.plan,
                desk.progress.get('error'), desk.progress.get('gateway_wait_skipped', 0))

    def seal_progress(self, desk):
        """Under the desk lock, use the normal file save hook on changed polls only."""
        queue = desk._check_queue
        if (self.cancelled or self.plan['storage'] != 'file' or queue is None
                or queue.scheduled is not self or self.sealed == self._progress(desk)):
            return
        try:
            desk._save_file()
        except PersonalError:
            # The failed replacement relocks the vault. Prevent both a first
            # dispatch and any further handoffs from a running worker.
            self.cancelled = True
            desk.stop.set()
            raise PersonalError('vault_locked') from None

    def checkpoint(self, desk):
        # This runs just before the existing encrypted file replacement,
        # including a header-induced save before the worker has returned.
        plan = self.plan
        if self.cancelled or plan['storage'] != 'file' or plan['vault']() is not desk._file:
            return
        self.sealed = self._progress(desk)
        if 'device_timer' in plan:
            # Save observations and service waits normally. The short schedule
            # and its transient queue must not be resumable after a new unlock.
            return
        conn = desk._db['file']
        pending = self.pending(desk.progress)
        if not pending and not self.persisted:
            return
        with conn:
            conn.execute('CREATE TABLE IF NOT EXISTS private_schedule_tail('
                         'selection BLOB PRIMARY KEY, payload TEXT NOT NULL)')
            if not pending:
                conn.execute('DELETE FROM private_schedule_tail WHERE selection=?', (_key(plan),))
                return
            checked, passed = self.counts(desk.outcomes)
            now = self.clock()
            error = desk.progress.get('error')
            if error not in SERVICE_ERRORS:
                error = 'target_unavailable' if self.retry_at else None
            until = deadline(plan, now, desk.progress) if error else now + plan['interval_min'] * 60
            self.persisted = True
            payload = dict(binding=_binding(plan), profile=plan['fingerprint'].hex(),
                           pending=pending, restricted='network_limit' in plan or plan.get('requires_network', False),
                           checked=checked, passed=passed, at=now, error=error,
                           failures=plan['failures'] + int(bool(error)), until=until)
            conn.execute('INSERT OR REPLACE INTO private_schedule_tail VALUES(?,?)',
                         (_key(plan), json.dumps(payload, allow_nan=False)))

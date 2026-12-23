"""Refresh a supervised provider from one existing manual approval."""
from __future__ import annotations

from collections.abc import Callable
import threading

from proxy_workbench.proxies.own.history import PROXY_FAILURES
from .controller import Controller, UpdateStatus
from .exits import VpnError
from .personal import PersonalPool, _key


class PoolStopRequired(VpnError):
    """The supervisor must stop the session and discard its private provider."""


def _can_remove(item, now):
    # A previous pass can lose eligibility through age, budget, a local
    # rule or a vault transition. A site's refusal must never rotate exits.
    status = item['status']
    if status in ('expired', 'delete_pending', 'unavailable', 'vault_locked'):
        return True
    history = item['history'] or {}
    stamp = item['checked_at']
    if (history.get('revision') != item['revision'] or type(stamp) not in (int, float)
            or not 0 < stamp <= now):
        return False
    if status == 'passed':
        # A missing or future check is not an expired, proven pass.
        return history.get('last_ok') == stamp
    if status not in ('failed', 'timeout') and status not in PROXY_FAILURES:
        return False
    # The desk uses "failed" for both endpoint failures and HTTP errors.
    # Require positive access evidence from the same observation.
    observations = {site['status'] for site in history.get('sites', ()) if site['checked_at'] == stamp}
    return bool(observations) and observations <= PROXY_FAILURES


def _refresh(pool, controller, original, stop):
    with pool._desk.lock:
        if not original or pool._approved is not original or (stop and stop.is_set()):
            return False
        selected = {grant.key for grant in original}
        available = pool._available(selected)
        kept = tuple(grant for grant in original
                     if grant.key in available and available[grant.key][0] == grant)
        if not kept:
            return False
        removed = selected.difference(grant.key for grant in kept)
        if removed:
            now = pool._clock()
            if any(_key(item) in removed and not _can_remove(item, now) for item in pool._desk._items()):
                return False
        if pool._approved is not original or (stop and stop.is_set()):
            return False
        if stop is not None and not removed:
            # Checking saved admission needs neither credentials nor a write.
            return original
        if removed:
            # Narrow the original proof permanently. Never approve a new
            # revision, a recovered record or a replacement storage session.
            pool._approved = kept
            # The observer also handles expiry, retirement and account deletion
            # on its timer. Future checks of removed accesses do not re-add them.
        approval = pool._approved
        exits = pool.resolve()

    # Revocation must remain possible while the controller is responding.
    if not exits or (stop and stop.is_set()) or controller.replace(exits) is not UpdateStatus.APPLIED:
        return False
    with pool._desk.lock:
        if not (stop and stop.is_set()) and pool._approved is approval and pool.resolve() == exits:
            return approval
        return False


def refresh(pool: PersonalPool, controller: Controller) -> UpdateStatus:
    """Apply the remaining selection once, or require a supervised stop."""
    _checked_refresh(pool, controller)
    return UpdateStatus.APPLIED


def _checked_refresh(pool, controller, original=None, stop=None):
    with pool._desk.lock:
        # A controller serializes writes, but it can receive snapshots in
        # reverse order. Never queue another snapshot behind a pending one.
        if getattr(pool, '_refreshing', False) or getattr(pool, '_pool_watch', None) is not stop:
            pool.revoke()
            raise PoolStopRequired('pool_stop_required')
        pool._refreshing = True
        if original is None:
            original = pool._approved

    confirmed = None
    try:
        confirmed = _refresh(pool, controller, original, stop)
    except Exception:
        # Keep controller responses, credentials and vault errors out of
        # the exception chain exposed to the supervisor.
        pass
    finally:
        with pool._desk.lock:
            pool._refreshing = False
            if not confirmed or pool._approved is not confirmed:
                pool.revoke()
                confirmed = None
    if confirmed:
        return confirmed
    raise PoolStopRequired('pool_stop_required')


class PoolSupervisor:
    """One running session and one manual approval. Never performs a live check."""

    def __init__(self, pool: PersonalPool, controller: Controller, *,
                 stop_session: Callable[[], None], interval=1.0):
        if (not callable(stop_session) or type(interval) not in (int, float)
                or not 0 < interval <= threading.TIMEOUT_MAX):
            raise VpnError('invalid_request')
        self._pool = pool
        self._controller = controller
        self._stop_session = stop_session
        self._interval = interval
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._state = 'idle'
        self._reason = ''
        self._members = self._updates = 0

    def status(self):
        with self._lock:
            return dict(state=self._state, reason=self._reason, members=self._members, updates=self._updates)

    def start(self):
        """Check the already running provider before accepting change notifications."""
        with self._lock:
            if self._state != 'idle':
                raise PoolStopRequired('pool_stop_required')
            self._state = 'starting'
        pool = self._pool
        try:
            with pool._desk.lock:
                if getattr(pool, '_pool_watch', None) is not None or getattr(pool, '_refreshing', False):
                    raise PoolStopRequired('pool_stop_required')
                pool._pool_watch = self._stop
                approval = pool._approved
                if self._stop.is_set() or not approval:
                    raise PoolStopRequired('pool_stop_required')
                exits = pool.resolve()
            if self._stop.is_set() or self._controller.verify_provider(exits) is not True:
                raise PoolStopRequired('pool_stop_required')
            with pool._desk.lock:
                if self._stop.is_set() or pool._approved is not approval or pool.resolve() != exits:
                    raise PoolStopRequired('pool_stop_required')
                with self._lock:
                    if self._stop.is_set():
                        raise PoolStopRequired('pool_stop_required')
                    pool._desk._pool_wakes[self._wake] = frozenset(grant.key for grant in approval)
                    self._members = len(approval)
                    self._state = 'running'
                    threading.Thread(target=self._watch, args=(approval,), daemon=True).start()
            return
        except Exception:
            self._finish('pool_stop_required')
            self._release()
        raise PoolStopRequired('pool_stop_required')

    def changed(self):
        """Coalesce notifications while a saved result is being processed."""
        self._wake.set()

    def _watch(self, approval):
        try:
            while not self._stop.is_set():
                self._wake.wait(self._interval)
                self._wake.clear()
                if self._stop.is_set():
                    break
                kept = _checked_refresh(self._pool, self._controller, approval, self._stop)
                if kept is not approval:
                    with self._pool._desk.lock:
                        if self._wake in self._pool._desk._pool_wakes:
                            self._pool._desk._pool_wakes[self._wake] = frozenset(grant.key for grant in kept)
                    with self._lock:
                        if self._stop.is_set():
                            break
                        self._updates += 1
                        self._members = len(kept)
                    approval = kept
        except Exception:
            self._finish('pool_stop_required')
        finally:
            self._release()

    def _release(self):
        pool = self._pool
        with pool._desk.lock:
            pool._desk._pool_wakes.pop(self._wake, None)
            if getattr(pool, '_pool_watch', None) is self._stop:
                pool.revoke()
                pool._pool_watch = None

    def _finish(self, reason):
        with self._lock:
            if self._stop.is_set():
                return
            self._stop.set()
            self._wake.set()
            self._state, self._reason, self._members = 'stopped', reason, 0
        # A vault prompt can hold the desk lock. Signal shutdown now and let
        # the worker or the pending start revoke when that lock is available.
        lock = self._pool._desk.lock
        if lock.acquire(blocking=False):
            try:
                self._release()
            finally:
                lock.release()
        try:
            self._stop_session()
        except Exception:
            # A failed external stop cannot be reported as a clean shutdown.
            with self._lock:
                self._reason = 'pool_stop_required'

    def close(self):
        self._finish('closed')

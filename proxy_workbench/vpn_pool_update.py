"""Refresh a supervised provider from one existing manual approval."""
from __future__ import annotations

from .personal_history import PROXY_FAILURES
from .vpn_controller import Controller, UpdateStatus
from .vpn_exits import VpnError
from .vpn_personal import PersonalPool, _key


class PoolStopRequired(VpnError):
    """The supervisor must stop the session and discard its private provider."""


def _can_remove(item):
    # A previous pass can lose eligibility through age, budget, a local
    # rule or a vault transition. A site's refusal must never rotate exits.
    status = item['status']
    if status in ('passed', 'expired', 'delete_pending', 'unavailable', 'vault_locked') or status in PROXY_FAILURES:
        return True
    if status not in ('failed', 'timeout'):
        return False
    # The desk uses "failed" for both endpoint failures and HTTP errors.
    # Require positive access evidence from the same observation.
    observations = {site['status'] for site in (item['history'] or {}).get('sites', ())
                    if site['checked_at'] == item['checked_at']}
    return bool(observations) and observations <= PROXY_FAILURES


def _refresh(pool, controller, original):
    with pool._desk.lock:
        if not original or pool._approved is not original:
            return False
        selected = {grant.key for grant in original}
        available = pool._available(selected)
        kept = tuple(grant for grant in original
                     if grant.key in available and available[grant.key][0] == grant)
        if not kept:
            return False
        removed = selected.difference(grant.key for grant in kept)
        if removed and any(_key(item) in removed and not _can_remove(item) for item in pool._desk._items()):
            return False
        if pool._approved is not original:
            return False
        if removed:
            # Narrow the original proof permanently. Never approve a new
            # revision, a recovered record or a replacement storage session.
            pool._approved = kept
        approval = pool._approved
        exits = pool.resolve()

    # Revocation must remain possible while the controller is responding.
    if not exits or controller.replace(exits) is not UpdateStatus.APPLIED:
        return False
    with pool._desk.lock:
        if pool._approved is approval and pool.resolve() == exits:
            return approval
        return False


def refresh(pool: PersonalPool, controller: Controller) -> UpdateStatus:
    """Apply the remaining selection once, or require a supervised stop."""
    with pool._desk.lock:
        # A controller serializes writes, but it can receive snapshots in
        # reverse order. Never queue another snapshot behind a pending one.
        if getattr(pool, '_refreshing', False):
            pool.revoke()
            raise PoolStopRequired('pool_stop_required')
        pool._refreshing = True
        original = pool._approved

    confirmed = None
    try:
        confirmed = _refresh(pool, controller, original)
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
        return UpdateStatus.APPLIED
    raise PoolStopRequired('pool_stop_required')

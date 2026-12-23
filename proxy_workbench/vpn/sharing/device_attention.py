"""Private owner summaries of completed deliveries and invitation refreshes."""
from __future__ import annotations

import time

from . import grants as vpn_grants
from ..exits import VpnError


def invitation_gap(item, *, at):
    """Whole hours without a successful ordinary profile response on this live link."""
    activation = item.get('activation') or {}
    profile = item.get('profile_refresh') or {}
    start = activation.get('at')
    interval = profile.get('hours')
    last = profile.get('checked_at')
    since = start if last is None else last
    # A missing/invalid clock or a backwards jump is not evidence of inactivity.
    if (any(type(n) is not int for n in (at, start, since, interval))
            or not 0 < start <= since <= at or interval < 1):
        return None
    hours = (at - since) // 3600
    if hours >= interval:
        return {'hours': hours, 'first': last is None}
    return None


def _device(row, at, days):
    grant_id = vpn_grants._grant_id(row['id'])
    created, last, sent = row['created_at'], row['last_sent_at'], row['sent']
    complete = row['history_complete'] is True
    category, elapsed = 'unknown', None
    if type(created) is int and 0 <= created <= at and type(sent) is int:
        if sent > 0 and type(last) is int and created <= last <= at and row['uses'] > 0:
            # Even a truncated journal still contains the latest retained delivery.
            elapsed = (at - last) // vpn_grants.DAY
            category = 'inactive' if elapsed >= days else 'ok'
        elif sent == 0 and last is None and complete:
            elapsed = (at - created) // vpn_grants.DAY
            category = 'never'
    return dict(grant_id=grant_id, category=category, days_without_download=elapsed,
                needs_attention=elapsed is not None and elapsed >= days, history_complete=complete)


def report(data, *, days=3, now=None) -> dict:
    """Count whole days since a full write, or since issue if none was recorded."""
    if type(days) is not int or not 1 <= days <= vpn_grants.MAX_TTL // vpn_grants.DAY:
        raise VpnError('invalid_threshold')
    try:
        stamp = time.time() if now is None else now
    except (OSError, OverflowError):
        raise VpnError('clock_unavailable') from None
    if type(stamp) not in (int, float) or not 0 < stamp < 2**53:
        raise VpnError('clock_unavailable')
    try:
        store = vpn_grants.GrantStore(data, read_only=True, clock=lambda: stamp)
        activity = store.activity(deliveries=True, quiet_after=days * vpn_grants.DAY)
        if activity['clock_rollback']:
            raise VpnError('clock_rollback')
        at = activity['at']
        devices = [_device(row, at, days) for row in activity['grants'] if row['state'] == 'active']
    except VpnError:
        raise
    except (OSError, KeyError, ValueError, TypeError, OverflowError):
        raise VpnError('store_unavailable') from None
    counts = dict(inactive=0, never=0, ok=0, unknown=0)
    for device in devices:
        counts[device['category']] += 1
    return dict(ok=True, at=at, days=days, active=len(devices),
                attention=sum(device['needs_attention'] for device in devices), counts=counts, devices=devices)

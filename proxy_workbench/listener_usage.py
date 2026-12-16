"""One owner-confirmed grant per loopback listener. No client attribution."""
from __future__ import annotations

import secrets

from . import device_meter, device_usage, vpn_grants, vpn_personal
from .personal import PersonalError
from .vpn_exits import VpnError


def binding(desk, body, item, store, access):
    """Pin the live identity before a new access hold makes it over-limit."""
    if body.keys() - {'ids', 'confirm', 'device_id', 'hard_limit', 'save_traffic', 'media_domains',
                      'blocklist_digest', 'asset_cache_origins'} or body.get('hard_limit', True) is not True:
        raise PersonalError('invalid_request')
    try:
        device = device_meter.validate_device_id(body['device_id'])
        if not device.startswith('grt_'):
            raise VpnError('invalid_device_id')
        key = (item['id'], item['revision'], item['storage'])
        # A vault prompt can outlive a reservation or credential change in
        # another desk. Revalidate under the private store's write lock.
        grant, current = vpn_personal.PersonalPool(desk)._available({key})[key]
        if current != item or grant != vpn_personal._Grant.capture(item, store, access):
            raise VpnError('denied')
        return device, (*key, grant.identity.hex())
    except Exception:
        raise PersonalError('device_denied') from None


def start(data, pinned):
    """Claim the meter from zero *before* opening the port, after vault prompts."""
    device, key = pinned
    try:
        # Public status omits the vault identity. Compare the exact single
        # grant binding without authorizing a token or reading its verifier.
        grants = vpn_grants.GrantStore(data, read_only=True)
        with grants._transaction(write=False) as conn:
            now, rolled = grants._tick(conn, write=False)
            row = conn.execute("SELECT selection FROM grants WHERE id=? AND state='active' AND expires_at>?",
                               (device, now)).fetchone()
            if rolled or row is None or vpn_grants._keys(row['selection']) != [key]:
                raise VpnError('denied')
        usage = ListenerUsage(device_usage.DeviceUsageStore(data))
        result = usage.store.start_session(device, usage.session, source_kind='local_gateway',
                                           meter_id=usage.meter, require_access=True)
        # Only an explicit null permits an unlimited session. Never re-read
        # the policy outside the claim transaction to obtain a newer limit.
        remaining = result.get('remaining_bytes', False)
        if remaining is not None and (type(remaining) is not int or remaining <= 0):
            usage.finish()
            raise VpnError('denied')
        usage.limit = remaining
        return usage
    except VpnError as exc:
        code = {'budget_exhausted': 'budget_exhausted', 'session_already_open': 'busy'}.get(exc.code)
        raise PersonalError(code or 'device_denied') from None
    except Exception:
        raise PersonalError('device_denied') from None


class ListenerUsage:
    """Retain just the final counters for a retry if the usage store is busy."""

    def __init__(self, store):
        self.store = store
        self.session = 'ses_' + secrets.token_hex(16)
        self.meter = 'gw-' + secrets.token_hex(16)
        self.counts = None

    def capture(self, counts, observed):
        self.counts = {key: counts[key] for key in ('bytes_up', 'bytes_down', 'failed_bytes', 'requests', 'errors')}
        self.counts['verified'] = counts['verified'] is True and counts['bytes_up'] + counts['bytes_down'] == observed

    def finish(self):
        try:
            if self.counts is None:  # Binding the port failed.
                self.store.mark_interrupted(self.session)
            else:
                self.store.end_session(self.session, meter_id=self.meter, **self.counts)
        except Exception:
            raise PersonalError('device_usage_unavailable') from None

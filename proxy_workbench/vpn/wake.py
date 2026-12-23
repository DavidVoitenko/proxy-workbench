"""Invalidate one desktop preview's device deliveries on local lifecycle signals."""
from __future__ import annotations

from contextlib import ExitStack
import secrets
import threading

from proxy_workbench.network.trusted.networks import NetworkTracker
from .exits import VpnError


NETWORK_HOLDS = frozenset({'captive_portal', 'network_limited', 'network_unsettled'})
_NETWORK_ONLINE = frozenset({'satisfied', 'online', 'connected'})
_NETWORK_OFFLINE = frozenset({'unsatisfied', 'offline', 'none', 'disconnected', 'lost'})
_NETWORK_REQUIRES = frozenset({'requires_connection', 'requiresconnection', 'requires connection'})


def _normalize_network_state(network_state=None, online=None):
    """Normalize host-supplied network state without retaining arbitrary strings."""
    if online is not None and type(online) is not bool:
        raise ValueError('invalid network online flag')
    normalized_state = None
    implied_online = None
    if network_state is not None:
        if type(network_state) is not str:
            raise ValueError('invalid network state')
        cleaned = network_state.strip().lower()
        if cleaned in ('', 'unknown'):
            normalized_state = None
        elif cleaned == 'internet_access':
            # Windows IP Helper's positive aggregate hint still needs a route.
            normalized_state, implied_online = cleaned, True
        elif cleaned in _NETWORK_ONLINE:
            normalized_state, implied_online = 'satisfied', True
        elif cleaned in _NETWORK_OFFLINE:
            normalized_state = 'unsatisfied' if cleaned == 'unsatisfied' else 'offline'
            implied_online = False
        elif cleaned in NETWORK_HOLDS:
            normalized_state, implied_online = cleaned, False
        elif cleaned in _NETWORK_REQUIRES:
            normalized_state, implied_online = 'requires_connection', False
        else:
            normalized_state = 'unknown'
    return normalized_state, (implied_online if online is None else online)


class DeliveryGuard:
    """One per Preview. No saved approvals, network identifiers or listener state."""

    def __init__(self):
        self._lock = threading.Lock()
        self._revision = self._reason = None
        self._sleeping = False
        self._stopping = 0
        self._failed = False
        self._network_online = None
        self._network_state = None
        self._route_available = None
        self._tracker = None

    def attach_tracker(self, tracker):
        """Attach an optional local NetworkTracker for advisory wake/network checks."""
        if tracker is not None and not isinstance(tracker, NetworkTracker):
            raise TypeError('tracker must be a NetworkTracker or None')
        with self._lock:
            self._tracker = tracker

    def set_network_state(self, *, online=None, network_state=None, route_available=None):
        """Update normalized host connectivity state without rotating delivery revision."""
        with self._lock:
            self._update_network_locked(network_state, online, route_available)

    def _update_network_locked(self, network_state, online, route_available):
        state, effective_online = _normalize_network_state(network_state, online)
        if route_available is not None:
            if type(route_available) is not bool:
                raise ValueError('invalid route flag')
            self._route_available = route_available
        if network_state is not None:
            self._network_state = state
        if effective_online is not None:
            self._network_online = effective_online

    def _connectivity_locked(self):
        # A local route can disappear before a native path notification, or
        # return while the OS still requires a connection. Respect both holds.
        if self._network_state in NETWORK_HOLDS:
            return False, self._network_state
        if self._network_state == 'internet_access':
            if self._route_available is not True or self._network_online is not True:
                return False, 'network_unsettled'
            return True, 'satisfied'
        if self._route_available is False:
            return False, 'offline'
        return self._network_online, self._network_state

    def observe_network(self, event, *, close=None):
        """A tracker transition invalidates delivery just like a native signal."""
        with self._lock:
            tracker = self._tracker
            if tracker is None:
                raise VpnError('unavailable')
            before = tracker.status()
            result = tracker.observe(event)
            changed = (before['ref'], before['state']) != (result.ref, result.state)
            if (close is None or before['reason'] == 'no_snapshot' or not changed
                    or result.outcome == 'ignored'):
                return result
            # Mark the hold before a concurrent restore can publish its URL.
            self._begin_locked('network')
        self._stop('network', close, tracker)
        return result

    def state(self) -> dict:
        with self._lock:
            return self._state_locked()

    def _state_locked(self):
        online, state = self._connectivity_locked()
        return dict(reason=self._reason, revision=self._revision, sleeping=self._sleeping,
                    network_online=online, network_state=state)

    def matches_revision(self, revision) -> bool:
        with self._lock:
            return (self._revision == revision
                    and not (self._stopping or self._sleeping or self._failed))

    def network_status(self) -> dict:
        with self._lock:
            online, state = self._connectivity_locked()
            tracker = self._tracker
        advisory = tracker.status() if tracker is not None else None
        if advisory is not None:
            # The browser needs the blocker, not a local network identifier.
            advisory = {key: value for key, value in advisory.items() if key not in ('label', 'ref')}
        return dict(online=online, state=state, advisory=advisory)

    def permits_delivery(self) -> bool:
        """Check from a listener holding its own lock, before and after rendering.

        An interrupt marks the transition before waiting for Preview or the
        listener. It cannot finish until that listener has closed.
        """
        with self._lock:
            return not (self._stopping or self._sleeping or self._failed
                        or self._connectivity_locked()[1] in NETWORK_HOLDS)

    def interrupt(self, reason, close, *, online=None, network_state=None, route_available=None):
        if reason not in ('sleep', 'wake', 'network', 'vault-lock'):
            raise ValueError('invalid delivery event')
        # Invalidate even a request already inside Preview.action. Do not wait
        # for Preview.lock while holding this lock: action takes them in reverse.
        with self._lock:
            self._update_network_locked(network_state, online, route_available)
            self._begin_locked(reason)
            tracker = self._tracker
        self._stop(reason, close, tracker)

    def _begin_locked(self, reason):
        self._revision = secrets.token_hex(16)
        self._reason = reason
        if reason in ('sleep', 'wake'):
            self._sleeping = reason == 'sleep'
        self._stopping += 1

    def _stop(self, reason, close, tracker):
        stopped = False
        try:
            try:
                if tracker is not None:
                    if reason == 'sleep':
                        tracker.note_sleep()
                    elif reason == 'wake':
                        tracker.note_wake()
            finally:
                # A failed advisory clock must not leave the old listener
                # or its grants alive. Keep delivery blocked until a retry.
                close(permanent=False)
            stopped = True
        finally:
            with self._lock:
                self._stopping -= 1
                self._failed = not stopped

    def run(self, body, dispatch):
        """Called under Preview.lock. Keep revocation available even during a hold."""
        action = body.get('action')
        if action not in ('status', 'wake-status', 'restore-status', 'restore-issue',
                          'issue', 'invite', 'reach-issue', 'renew', 'label', 'export', 'country-export', 'app-export',
                          'policy-export', 'router-export',
                          'udp-template', 'udp-import', 'udp-probe', 'udp-export', 'two-hop-export', 'split-tun-export',
                          'default-tun-export', 'private-port-open',
                          'check', 'readiness', 'formats'):
            return dispatch(body)
        reading = action in ('status', 'wake-status', 'restore-status')
        if action == 'wake-status' and set(body) != {'action'}:
            raise VpnError('invalid_request')
        with self._lock:
            if self._stopping or self._failed:
                raise VpnError('busy')
            revision = self._revision
            _, state = self._connectivity_locked()
            held = state in NETWORK_HOLDS
            if action == 'restore-status' and 'delivery_revision' in body:
                # A late review from before the transition must not replace a
                # newer window's confirmation. Older clients omit this field.
                body = dict(body)
                if body.pop('delivery_revision') != revision:
                    raise VpnError('preview_expired')
            if not reading:
                body = dict(body)
                if self._sleeping or body.pop('delivery_revision', None) != revision:
                    raise VpnError('preview_expired')
                if body.get('confirm') is not True:
                    raise VpnError('confirmation_required')
                if held and action in ('issue', 'restore-issue', 'invite', 'reach-issue', 'renew', 'udp-probe', 'private-port-open'):
                    raise VpnError(state)

        # Poll only the local delivery guard. Preparing a restore review here
        # would replace the single-use confirmation in every other window.
        result = {} if action == 'wake-status' else dispatch(body)
        if action == 'wake-status' or (action == 'status' and (held or result.get('restore', {}).get('has_pending'))):
            from .restore import RestoreJournal
            try:
                result['network_blockers'], _ = RestoreJournal._network_blockers(self)
            except VpnError as error:
                # A failed advisory clock should not hide device revocation.
                if error.code != 'clock_unavailable':
                    raise
                result['network_blockers'] = [error.code]
        with self._lock:
            # Never attach a fresh revision to stale status, or return an
            # export/link produced while the event was waiting to close it.
            if self._revision != revision:
                raise VpnError('preview_expired')
            if reading:
                result['delivery'] = self._state_locked()
            return result


def interrupt(app, reason, *, online=None, network_state=None, route_available=None):
    """Call outside the personal desk and preview locks. Preview is opt-in."""
    preview = getattr(app, 'vpn_preview', None)
    panel = getattr(app, '_network_trust', None)

    def close(*, permanent):
        # Set the delivery hold before a slow runtime stop. Still close the
        # listener and the other runtime if one of the stops raises.
        with ExitStack() as stops:
            if preview is not None:
                stops.callback(preview.close, permanent=permanent)
            for name in ('system_proxy', 'vpn_lab'):
                runtime = getattr(app, name, None)
                if runtime is not None:
                    stops.callback(runtime.stop)
            if panel is not None and reason in ('sleep', 'wake', 'network'):
                panel.interrupt_port()

    if preview is None:
        close(permanent=False)
    else:
        preview.delivery.interrupt(reason, close, online=online, network_state=network_state,
                                   route_available=route_available)
        if panel is not None and reason in ('wake', 'network'):
            panel.refresh_port()

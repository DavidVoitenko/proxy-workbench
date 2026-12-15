"""Invalidate one desktop preview's device deliveries on local lifecycle signals."""
from __future__ import annotations

import secrets
import threading

from .vpn_exits import VpnError


class DeliveryGuard:
    """One per Preview. No saved approvals, network identifiers or listener state."""

    def __init__(self):
        self._lock = threading.Lock()
        self._revision = self._reason = None
        self._sleeping = False
        self._stopping = 0
        self._failed = False

    def permits_delivery(self) -> bool:
        """Check from a listener holding its own lock, before and after rendering.

        An interrupt marks the transition before waiting for Preview or the
        listener. It cannot finish until that listener has closed.
        """
        with self._lock:
            return not (self._stopping or self._sleeping or self._failed)

    def interrupt(self, reason, close):
        if reason not in ('sleep', 'wake', 'network', 'vault-lock'):
            raise ValueError('invalid delivery event')
        # Invalidate even a request already inside Preview.action. Do not wait
        # for Preview.lock while holding this lock: action takes them in reverse.
        with self._lock:
            self._revision = secrets.token_hex(16)
            self._reason = reason
            if reason in ('sleep', 'wake'):
                self._sleeping = reason == 'sleep'
            self._stopping += 1
        stopped = False
        try:
            close(permanent=False)
            stopped = True
        finally:
            with self._lock:
                self._stopping -= 1
                self._failed = not stopped

    def run(self, body, dispatch):
        """Called under Preview.lock. Keep revocation available even during a hold."""
        action = body.get('action')
        if action not in ('status', 'issue', 'renew', 'label', 'export', 'check', 'readiness', 'formats'):
            return dispatch(body)
        with self._lock:
            if self._stopping or self._failed:
                raise VpnError('busy')
            revision = self._revision
            if action != 'status':
                body = dict(body)
                if self._sleeping or body.pop('delivery_revision', None) != revision:
                    raise VpnError('preview_expired')
                if body.get('confirm') is not True:
                    raise VpnError('confirmation_required')

        result = dispatch(body)
        with self._lock:
            # Never attach a fresh revision to stale status, or return an
            # export/link produced while the event was waiting to close it.
            if self._revision != revision:
                raise VpnError('preview_expired')
            if action == 'status':
                result['delivery'] = dict(reason=self._reason, revision=revision, sleeping=self._sleeping)
            return result


def interrupt(app, reason):
    """Call outside the personal desk and preview locks. Preview is opt-in."""
    preview = getattr(app, 'vpn_preview', None)
    if preview is not None:
        preview.delivery.interrupt(reason, preview.close)

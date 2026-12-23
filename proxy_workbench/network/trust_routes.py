"""In-memory choices from explicitly started, metered personal gateways."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
import sys
import time

from proxy_workbench.gateway import listener_usage
from proxy_workbench.vpn import personal as vpn_personal
from proxy_workbench.vpn.exits import VpnError


@dataclass(frozen=True, repr=False)
class Exit:
    number: int
    port: int
    device: str
    grant: vpn_personal._Grant
    document: dict | None
    hours: tuple
    checked: float
    terms: tuple

    def matches(self, guard):
        return (guard._device == self.device and guard._key == (*self.grant.key, self.grant.identity.hex())
                and guard._destination_document == self.document and guard._hours == self.hours)

    def fresh(self):
        return 0 <= time.time() - self.checked < vpn_personal.MAX_AGE

    def resolve(self, desk, *, opening):
        key = self.grant.key
        grant, item = vpn_personal.PersonalPool(desk)._available({key})[key]
        if (grant != self.grant or item['checked_at'] != self.checked
                or _terms(item) != self.terms or not self.fresh()):
            raise VpnError('stale_review')
        if opening:
            choice = dict(zip(('id', 'revision', 'storage'), key))
            if not any(row['id'] == self.device for row in listener_usage.options(desk, choice)):
                raise VpnError('stale_review')
            pinned = (self.device, (*key, grant.identity.hex()))
            _, document, hours = listener_usage._grant_snapshot(desk.path.parent, pinned)
            if document != self.document or hours != self.hours:
                raise VpnError('stale_review')
        return item


def _terms(item):
    return item['provider'], item['expires'], item['limit_mb']


def capture(desk, listener, number):
    guard = listener.gateway._grant_guard
    key = guard._key[:3]
    grant, item = vpn_personal.PersonalPool(desk)._available({key})[key]
    target = Exit(number, listener.port, guard._device, grant, guard._destination_document,
                  guard._hours, item['checked_at'], _terms(item))
    if (not target.matches(guard) or not target.fresh() or listener.gateway._asset_cache is not None
            or not guard.verify_sync(listener.gateway.access, listener.gateway.vault)):
        raise VpnError('stale_review')
    return target


@dataclass(repr=False)
class _Handoff:
    listener: object
    target: Exit
    limit: object
    sock: object


def switch(desk, limit, target, identity):
    """The panel owns desk.lock. No delivery or tracker lock across close or vault I/O."""
    old = limit.listener
    item = target.resolve(desk, opening=True)
    body = dict(ids=[item['id']], confirm=True, device_id=target.device)
    if (desk._selected(body) != [item] or old.phone_paused or not old.gateway.can_admit_device()
            or (sys.platform == 'win32' and not isinstance(old.loop, asyncio.SelectorEventLoop))):
        raise VpnError('stale_review')
    # Resolution may block on the vault. If the interface disappeared
    # meanwhile, leave the original meter paused for the next observation.
    panel = limit.panel
    with panel.guard._lock, limit.tracker._lock:
        if (not limit.auto or not limit.remaining() or panel.guard._tracker is not limit.tracker
                or panel._network_identity(limit.tracker, limit.tracker.status()) != identity):
            return False
    # Never leave the port free between listeners. Only the normal Desk
    # paths settle reservations, claim a meter and open a checked access.
    sock, = old.server.sockets
    with sock.dup() as reserved:
        desk._close_listener()
        desk._save_file()
        if old.gateway._grant_enforced:
            raise VpnError('stale_review')
        if not limit.remaining() or limit.panel.stop.is_set():
            raise VpnError('stale_review')
        handoff = _Handoff(old, target, limit, reserved)
        desk._open_listener([item], body, port=old.port, network_handoff=handoff)
    return True

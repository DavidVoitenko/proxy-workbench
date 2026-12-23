"""A short-lived, explicitly approved UDP listener owned by the personal desk."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
import secrets
import threading
import time
from types import SimpleNamespace

from proxy_workbench.base import file_vault, secrets as vaults
from . import desk as personal
from ..checks import engine as proxytool
from proxy_workbench.network import system_proxy_gateway
from proxy_workbench.vpn import udp as vpn_udp
from .udp import Approval
from proxy_workbench.integrations.proxybroker.serve import _fresh
from proxy_workbench.vpn.personal import _Grant


@dataclass(frozen=True, repr=False)
class _Observation:
    """Display evidence only. Never keep a listener, grant, pool or credentials."""
    identity: bytes
    checked_at: float
    measured_at: int
    expires_at: float
    deadline: float
    proof: bytes
    peer: vpn_udp._Peer
    binding_key: bytes

    def current(self, desk, item, settings, rules):
        if (not settings or self.proof != vpn_udp._proof(settings)
                or item['checked_at'] != self.checked_at or not _fresh(item)
                or not self.measured_at <= time.time() < self.expires_at
                or time.monotonic() >= self.deadline or rules.match(item['proxy'])
                or not vpn_udp._allowed(rules, personal.parse_entry(item['proxy']).endpoint,
                                        self.peer.address, settings[0], self.peer.relay_port)):
            return False
        # The encrypted file can be replaced, or an in-memory secret edited
        # without advancing the revision. Never resolve a system-store login.
        store = desk._store('file')
        store.vault.require_current(store.vault.unlock_id)
        with store.resolve(item['id'], access_revision=item['revision']) as login:
            return (self.identity == _Grant.capture(item, store, login.access).identity
                    and self.peer.matches(login, self.binding_key))


def _remember(desk, approval, *, refused=None):
    # Called under the desk lock after a signed echo or an explicit SOCKS
    # command refusal. Silence, cancellation and invalid replies prove neither.
    key = (*approval.account[:2], 'file')
    record = approval.measurements._records.get(key)
    if (getattr(desk.listener, '_udp_associate', None) is not approval
            or not approval.live() or not record or not record.measured or not record.peer):
        return
    # A refused renewal leaves the previous live measurement intact.
    peer = refused or record.peer
    measured_at = int(time.time()) if refused else record.measured['measured_at']
    passed = peer.relay_port is not None
    if passed:
        desk._udp_observations.pop((key, False), None)
    desk._udp_observations[key, passed] = _Observation(
        record.grant.identity, record.checked_at, measured_at, approval.limit.expires,
        approval.limit.deadline, approval._proof, peer, approval.measurements._binding_key)


def decorate(desk, items):
    """Expose only dates for matching rows of the local Desktop listing."""
    rows = {(row['id'], row['revision'], row['storage']): row for row in items if row['storage'] == 'file'}
    settings = vpn_udp._settings()
    rules = proxytool.load_local_denylist(desk.path.parent)
    for (key, passed), fact in list(desk._udp_observations.items()):
        row = rows.get(key)
        try:
            if row and fact.current(desk, row, settings, rules):
                row['udp_echo_at' if passed else 'udp_refused_at'] = fact.measured_at
                row['udp_history_until'] = fact.expires_at
                continue
        except (file_vault.VaultError, vaults.SecretError, personal.PersonalError, ValueError, OSError):
            pass
        del desk._udp_observations[key, passed]


def _finish(desk, approval):
    approval.stop()
    with desk.lock:
        # A concurrent disconnect can already have settled this reservation
        # and started another listener, even for the same account and port.
        if getattr(desk.listener, '_udp_associate', None) is approval:
            try:
                desk._close_listener()
            finally:
                desk._save_file()


def _watch(desk, approval, binding, stop):
    try:
        while not stop.wait(min(1, max(0, approval.term.deadline - time.monotonic()))):
            if not approval.live():
                break
            binding.probe(binding.port)
            binding._service.check_policy()
            approval.recheck()
    except Exception:
        # A lost policy, vault, budget or listener always ends the lease.
        pass
    finally:
        _finish(desk, approval)


def _validate(body, *, renewal=False):
    fields = {'ids', 'expected_accesses', 'confirm', 'confirm_udp', 'udp_target', 'seconds'}
    if renewal:
        fields.add('binding')
    if (set(body) != fields
            or type(body['ids']) is not list or len(body['ids']) != 1
            or type(body['seconds']) is not int or not 1 <= body['seconds'] <= 900
            or type(body['udp_target']) is not str or len(body['udp_target']) > 21):
        raise personal.PersonalError('invalid_request')
    if body['confirm'] is not True or body['confirm_udp'] is not True:
        raise personal.PersonalError('confirmation_required')


def start(desk, body):
    _validate(body)
    stop = threading.Event()
    approval = None
    try:
        with desk.lock:
            if desk.closed or desk.running or desk.sync.busy or desk.listener is not None:
                raise personal.PersonalError('busy')
            item, = desk._selected(body)
            if not _fresh(item):
                raise personal.PersonalError('check_first')
            approval = Approval(desk, item, body['udp_target'], stop)
            if not approval.permits_delivery():
                raise personal.PersonalError('udp_unavailable')
            desk._open_listener([item], body, udp_associate=approval)
            listener = desk.listener
            binding = system_proxy_gateway._Selection(SimpleNamespace(personal=desk), True)

        # The listener loop needs the desk lock for its heartbeat. During
        # the probe the port is withheld and UDP ASSOCIATE is refused.
        binding.probe(binding.port)
        try:
            approval.measure(listener.gateway, body['seconds'])
        finally:
            # measure refuses to open the listener on SOCKS reply 0x07.
            with desk.lock:
                _remember(desk, approval)
        binding.probe(binding.port)
        with desk.lock:
            if desk.listener is not listener or not approval.live():
                raise personal.PersonalError('udp_unavailable')
            approval.recheck()
            result = desk.listing()
            threading.Thread(target=_watch, args=(desk, approval, binding, stop),
                             name='personal-udp', daemon=True).start()
            return result
    except Exception as exc:
        if approval is not None:
            _finish(desk, approval)
        if isinstance(exc, personal.PersonalError):
            raise
        raise personal.PersonalError('udp_unavailable') from None


class _Renewal:
    """Probe the already pinned peer without dropping the live measurement."""

    def __init__(self, desk, listener):
        self.desk = desk
        self.listener = listener
        self.service = listener.gateway
        self.approval = listener._udp_associate

    def permits_delivery(self):
        # vpn_udp calls this under the desk lock before sending credentials
        # and the datagram. The original approval must survive the entire probe.
        if self.desk.listener is not self.listener or self.listener._closed or self.service.shutting_down:
            return False
        self.service.check_policy()
        self.approval.recheck()
        budget = self.service.traffic_budget
        return (not self.listener.revoked and self.service.slots.permits_cache()
                and not self.service._admission_paused() and not (budget and budget.exhausted))

    def probe(self):
        approval = self.approval
        settings = vpn_udp._settings()
        with self.desk.lock:
            if (vpn_udp._proof(settings) != approval._proof or not self.permits_delivery()
                    or not self.service.slots.take_check()):
                raise personal.PersonalError('udp_extend_failed')
        try:
            grant, = approval.pool._approved
            # Measurements.probe clears the old proof and resolves the hostname
            # again. Reuse its signed exchange with the original numeric endpoint.
            approval.measurements._last_send = time.monotonic()
            return asyncio.run(vpn_udp._probe(approval.pool, grant, approval.peer, settings, self,
                                              approval.measurements._binding_key))
        finally:
            self.service.slots.release_check()


def extend(desk, body):
    _validate(body, renewal=True)
    with desk.lock:
        listener = desk.listener
        approval = getattr(listener, '_udp_associate', None)
        if (desk.closed or desk.running or desk.sync.busy or approval is None or approval.peer is None
                or approval.renewing or approval.binding != body['binding'] or not approval.live()
                or not approval.extra_seconds() or approval.cooldown()
                or body['udp_target'] != f'{approval.target[0]}:{approval.target[1]}'):
            raise personal.PersonalError('udp_extend_failed')
        item, = desk._selected(body)
        if not _fresh(item) or approval.account != (item['id'], item['revision'], item['proxy']):
            raise personal.PersonalError('udp_extend_failed')
        approval.renewing = True
        approval.binding = secrets.token_hex(16)

    try:
        request = _Renewal(desk, listener)
        binding = system_proxy_gateway._Selection(SimpleNamespace(personal=desk), True)
        binding.probe(listener.port)
        peer = request.probe()
        binding.probe(listener.port)
        with desk.lock:
            if not request.permits_delivery():
                raise personal.PersonalError('udp_extend_failed')
            listener.gateway.check_policy(peer.relay_port)
            if peer.relay_port is None:
                _remember(desk, approval, refused=peer)
                raise personal.PersonalError('udp_extend_failed')
            approval.extend(peer, body['seconds'])
            _remember(desk, approval)
            approval.renewing = False
            return desk.listing()
    except Exception:
        with desk.lock:
            approval.renewing = False
        # A failed check grants no time. The existing watcher still owns
        # expiry and settlement, even if a different listener has replaced it.
        raise personal.PersonalError('udp_extend_failed') from None

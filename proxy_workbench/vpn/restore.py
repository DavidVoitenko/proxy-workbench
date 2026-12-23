"""Secret-free wake and network-change recovery state for local VPN preview.

Keeps only opaque in-memory descriptions of interrupted local subscriptions
(never credentials, URLs, tokens, hosts, paths, or network identifiers) and
requires fresh validation plus a one-time confirmation revision before a
brand-new subscription can be issued.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac
import math
import os
import re
import secrets
import threading
import time

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.base import secrets as vaults
from .clients import devices as vpn_devices
from .sharing import grants as vpn_grants
from . import personal as vpn_personal
from .exits import VpnError
from .wake import NETWORK_HOLDS


VERSION = 1
MAX_RECORDS = 32
DEFAULT_RECORD_TTL = 1800.0
DEFAULT_CONFIRMATION_TTL = 120.0
CLOCK_SKEW = 5.0

_ENTRY_ID = re.compile(r'rst_[0-9a-f]{24}')
_RESTORE_REV = re.compile(r'rsv_[0-9a-f]{32}')
_ISSUE_FIELDS = frozenset({
    'action', 'entry_id', 'restore_revision', 'selection', 'format',
    'minutes', 'confirm', 'include_credentials', 'confirm_credentials',
})


def _entry_id(value):
    if type(value) is not str or not _ENTRY_ID.fullmatch(value):
        raise VpnError('unknown_restore')
    return value


def _restore_revision(value):
    if type(value) is not str or not _RESTORE_REV.fullmatch(value):
        raise VpnError('confirmation_stale')
    return value


@dataclass(slots=True)
class _ActiveMeta:
    grant_id: str
    grant_label: str
    device_name: str
    selection: tuple
    format: str
    minutes: int
    include_credentials: bool
    grant_expires_at: float
    owner_proof: bytes
    access_proofs: dict
    policy_proof: bytes | None = None
    country_routed: bool = False

    def __repr__(self):
        return f'_ActiveMeta(grant_label={self.grant_label!r}, format={self.format!r})'

    def __reduce__(self):
        raise TypeError('_ActiveMeta cannot be serialized')


@dataclass(slots=True)
class _PendingConfirmation:
    token: str
    delivery_revision: str | None
    owner_proof: bytes
    created_at: float
    expires_at: float
    used: bool = False

    def __repr__(self):
        return '_PendingConfirmation(<private>)'

    def __reduce__(self):
        raise TypeError('_PendingConfirmation cannot be serialized')


@dataclass(slots=True)
class _InterruptedRecord:
    entry_id: str
    grant_label: str
    device_name: str
    selection: tuple
    format: str
    minutes: int
    include_credentials: bool
    interrupted_by: str
    interrupted_at: float
    expires_at: float
    owner_proof: bytes
    access_proofs: dict
    policy_proof: bytes | None = None
    country_routed: bool = False
    pending: _PendingConfirmation | None = None

    def __repr__(self):
        return f'_InterruptedRecord(entry_id={self.entry_id!r}, format={self.format!r})'

    def __reduce__(self):
        raise TypeError('_InterruptedRecord cannot be serialized')


class RestoreJournal:
    """In-memory recovery descriptions for one Preview instance. Never persisted."""

    def __init__(self, desk, *, clock=None, owner_id=None, uid_getter=None,
                 record_ttl=DEFAULT_RECORD_TTL, confirmation_ttl=DEFAULT_CONFIRMATION_TTL):
        if type(record_ttl) not in (int, float) or not math.isfinite(record_ttl) or record_ttl <= 0:
            raise ValueError('invalid record_ttl')
        if type(confirmation_ttl) not in (int, float) or not math.isfinite(confirmation_ttl) or confirmation_ttl <= 0:
            raise ValueError('invalid confirmation_ttl')
        self._desk = desk
        self._clock = clock
        self._owner_id = owner_id
        self._uid_getter = uid_getter
        self._record_ttl = float(record_ttl)
        self._confirmation_ttl = float(confirmation_ttl)
        self._key = secrets.token_bytes(32)
        self._lock = threading.RLock()
        self._active: dict[str, _ActiveMeta] = {}
        self._records: dict[str, _InterruptedRecord] = {}

    def __repr__(self):
        return f'RestoreJournal(records={len(self._records)})'

    def __reduce__(self):
        raise TypeError('RestoreJournal cannot be serialized')

    def _now(self) -> float:
        value = time.time() if self._clock is None else self._clock()
        if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
            raise VpnError('clock_unavailable')
        return float(value)

    def _owner_uid(self) -> int:
        if self._uid_getter is not None:
            uid = self._uid_getter()
            if type(uid) is not int or uid < 0:
                raise VpnError('owner_changed')
            return uid
        return os.geteuid() if os.name == 'posix' else 0

    def _effective_owner_id(self) -> str:
        raw = self._owner_id if self._owner_id is not None else getattr(self._desk, 'owner_id', '')
        return '' if raw is None else str(raw)

    def _storage_anchor(self, storage: str) -> str:
        if storage == 'file':
            file_vault = self._desk._file
            if file_vault is None:
                raise VpnError('vault_locked')
            return 'file:' + file_vault.header.hex()
        if storage == 'session':
            session = self._desk._session
            return 'session:' + (str(id(session)) if session is not None else 'none')
        if storage == 'system':
            system = self._desk._system
            service = getattr(system, 'service', 'system') if system is not None else 'none'
            return 'system:' + str(service)
        raise VpnError('invalid_selection')

    def _owner_proof(self, storages) -> bytes:
        uid = self._owner_uid()
        desk_path = str(self._desk.path.absolute())
        owner = self._effective_owner_id()
        anchors = [self._storage_anchor(storage) for storage in sorted(set(storages))]
        payload = '\0'.join([str(uid), desk_path, owner, *anchors]).encode('utf-8')
        return hmac.new(self._key, b'owner\0' + payload, hashlib.sha256).digest()

    def _access_proof(self, item, access) -> bytes:
        payload = '\0'.join([
            item['id'],
            str(item['revision']),
            item['storage'],
            access.endpoint_id,
            access.mode,
            access.secret_ref or '',
        ]).encode('utf-8')
        return hmac.new(self._key, b'access\0' + payload, hashlib.sha256).digest()

    # -- lifecycle tracking ----------------------------------------------

    def _policy_proof(self, document, country_plan=None):
        if document is None:
            return None
        text = vpn_grants._policy_text(document)
        if country_plan is not None:
            return hmac.digest(self._key, b'countries\0' + text.encode('ascii') + b'\0' +
                               country_plan.proof_bytes(), 'sha256')
        return hmac.digest(self._key, b'destinations\0' + text.encode('ascii'), 'sha256')

    def track_issued(self, *, grant, selection, fmt, minutes, include_credentials, device_name='',
                     destination_policy=None, country_plan=None):
        if (bool(grant.get('country_routed')) != (country_plan is not None)
                or bool(grant.get('destination_restricted')) != (destination_policy is not None)):
            raise VpnError('invalid_policy')
        keys = vpn_personal._selection(selection)
        with self._desk.lock, self._lock:
            items_by_key = {(item['id'], item['revision'], item['storage']): item
                            for item in self._desk._items()}
            access_proofs = {}
            for key in keys:
                item = items_by_key.get(key)
                if item is None:
                    raise VpnError('selection_changed')
                store = self._desk._store(key[2])
                access = self._desk._access(store, item)
                access_proofs[key] = self._access_proof(item, access)
            owner_proof = self._owner_proof(k[2] for k in keys)
            grant_id = grant['id']
            self._active[grant_id] = _ActiveMeta(
                grant_id=grant_id,
                grant_label=grant_id[-8:],
                device_name=device_name if isinstance(device_name, str) else '',
                selection=tuple(keys),
                format=fmt,
                minutes=int(minutes),
                include_credentials=bool(include_credentials),
                grant_expires_at=float(grant['expires_at']),
                owner_proof=owner_proof,
                access_proofs=access_proofs,
                policy_proof=self._policy_proof(destination_policy, country_plan),
                country_routed=country_plan is not None,
            )

    def track_renewed(self, grant_id, *, minutes, expires_at):
        with self._lock:
            meta = self._active.get(grant_id)
            if meta is not None:
                meta.minutes = int(minutes)
                meta.grant_expires_at = float(expires_at)

    def track_label(self, grant_id, name):
        with self._lock:
            meta = self._active.get(grant_id)
            if meta is not None and isinstance(name, str):
                meta.device_name = name

    def forget_active(self, grant_id=None):
        with self._lock:
            if grant_id is None:
                self._active.clear()
            else:
                self._active.pop(grant_id, None)

    def capture_interrupted(self, *, reason, served_grant_ids):
        now = self._now()
        with self._lock:
            for record in self._records.values():
                if record.pending is not None:
                    record.pending.used = True
                    record.pending = None
            for grant_id in served_grant_ids:
                meta = self._active.get(grant_id)
                if meta is None:
                    continue
                entry_id = 'rst_' + secrets.token_hex(12)
                expires_at = min(now + self._record_ttl, meta.grant_expires_at)
                self._records[entry_id] = _InterruptedRecord(
                    entry_id=entry_id,
                    grant_label=meta.grant_label,
                    device_name=meta.device_name,
                    selection=meta.selection,
                    format=meta.format,
                    minutes=meta.minutes,
                    include_credentials=meta.include_credentials,
                    interrupted_by=reason,
                    interrupted_at=now,
                    expires_at=expires_at,
                    owner_proof=meta.owner_proof,
                    access_proofs=dict(meta.access_proofs),
                    policy_proof=meta.policy_proof,
                    country_routed=meta.country_routed,
                    pending=None,
                )
            self._active.clear()
            self._enforce_limit(now)

    def _enforce_limit(self, now):
        if len(self._records) <= MAX_RECORDS:
            return
        expired = [eid for eid, rec in self._records.items() if now >= rec.expires_at]
        for eid in expired:
            if len(self._records) <= MAX_RECORDS:
                break
            del self._records[eid]
        if len(self._records) > MAX_RECORDS:
            oldest = sorted(self._records.items(), key=lambda pair: pair[1].interrupted_at)
            for eid, _ in oldest[:len(self._records) - MAX_RECORDS]:
                del self._records[eid]

    def clear_all(self):
        with self._lock:
            self._active.clear()
            self._records.clear()

    def summary(self) -> dict:
        with self._lock:
            count = len(self._records)
            return dict(pending_count=count, has_pending=bool(count),
                        can_enable_tunnel=False, auto_activated=False)

    # -- fresh verification & diagnosis ----------------------------------

    @staticmethod
    def _network_blockers(delivery_guard) -> tuple[list[str], dict]:
        net = delivery_guard.network_status()
        blockers = []
        if net['state'] in NETWORK_HOLDS:
            blockers.append(net['state'])
        elif net['online'] is False:
            blockers.append('network_offline')
        advisory = net['advisory']
        if advisory is not None:
            state = advisory.get('state')
            reason = advisory.get('reason')
            if reason in ('offline', 'network_unknown', 'connectivity_unknown'):
                if 'network_offline' not in blockers:
                    blockers.append('network_offline')
            elif state == 'paused' or reason == 'captive_portal':
                blockers.append('captive_portal')
            elif reason in ('clock_rollback', 'clock_skew'):
                blockers.append('clock_rollback')
            elif reason == 'asleep':
                blockers.append('sleeping')
            elif state == 'hold':
                blockers.append('network_unsettled')
        return list(dict.fromkeys(blockers)), net

    def _grant_permissions(self) -> dict:
        try:
            status = vpn_grants.GrantStore(self._desk.path.parent, clock=self._now, read_only=True).status()
            return dict(grant_store='ok', active_grants=status['active'],
                        grant_limit=status['limit'], clock_rollback=bool(status['clock_rollback']))
        except VpnError as exc:
            if exc.code == 'not_created':
                return dict(grant_store='not_created', active_grants=0,
                            grant_limit=vpn_grants.MAX_ACTIVE, clock_rollback=False)
            return dict(grant_store='unavailable', active_grants=0,
                        grant_limit=vpn_grants.MAX_ACTIVE, clock_rollback=False)
        except OSError:
            return dict(grant_store='unavailable', active_grants=0,
                        grant_limit=vpn_grants.MAX_ACTIVE, clock_rollback=False)

    def _diagnose_access(self, key, expected_proof, candidates_by_key, items_by_storage_id, denylist, now):
        acc_id, rev, storage = key
        if storage == 'file' and self._desk._file is None:
            return False, dict(id=acc_id, revision=rev, storage=storage, reason='vault_locked')
        if storage == 'system' and self._desk._vault('system') is None:
            return False, dict(id=acc_id, revision=rev, storage=storage, reason='vault_unavailable')
        if key in candidates_by_key:
            item = items_by_storage_id.get((storage, acc_id))
            if item is None:
                return False, dict(id=acc_id, revision=rev, storage=storage, reason='access_missing')
            try:
                store = self._desk._store(storage)
                access = self._desk._access(store, item)
                actual_proof = self._access_proof(item, access)
            except (personal.PersonalError, vaults.SecretError):
                return False, dict(id=acc_id, revision=rev, storage=storage, reason='access_changed')
            if not hmac.compare_digest(actual_proof, expected_proof):
                return False, dict(id=acc_id, revision=rev, storage=storage, reason='access_changed')
            return True, None

        item = items_by_storage_id.get((storage, acc_id))
        if item is None:
            return False, dict(id=acc_id, revision=rev, storage=storage, reason='access_missing')
        if item['revision'] != rev:
            current_key = (acc_id, item['revision'], storage)
            return False, dict(id=acc_id, revision=rev, storage=storage, reason='revision_changed',
                               current_revision=item['revision'],
                               current_candidate=current_key in candidates_by_key)
        history = item.get('history') or {}
        stamp = item.get('checked_at')
        if item['status'] == 'delete_pending':
            reason = 'deleting'
        elif item['status'] == 'expired':
            reason = 'access_expired'
        elif item['status'] == 'unchecked':
            reason = 'not_checked'
        elif item['status'] != 'passed':
            reason = 'check_failed'
        elif item.get('over_limit'):
            reason = 'over_limit'
        elif history.get('quarantined') is not False or history.get('revision') != rev:
            reason = 'quarantined'
        elif type(stamp) not in (int, float) or not 0 < stamp <= now or now - stamp >= vpn_personal.MAX_AGE:
            reason = 'check_expired'
        elif denylist.error or denylist.match(item['proxy']):
            reason = 'denylisted'
        elif not item['proxy'].startswith(('http://', 'https://', 'socks5://', 'socks5h://')):
            reason = 'unsupported_scheme'
        else:
            try:
                store = self._desk._store(storage)
                access = self._desk._access(store, item)
                if store.vault.locked or getattr(store.vault, 'expired', False):
                    reason = 'vault_locked'
                elif access.rotated_at is not None and stamp < access.rotated_at:
                    reason = 'rotated_after_check'
                else:
                    reason = 'credential_unusable'
            except (personal.PersonalError, vaults.SecretError):
                reason = 'vault_unavailable'
        return False, dict(id=acc_id, revision=rev, storage=storage, reason=reason)

    def _format_check(self, record: _InterruptedRecord, resumable_keys: list[tuple]) -> tuple[bool, dict | None]:
        if record.format not in vpn_devices.RENDERERS:
            return False, None
        if not resumable_keys:
            return False, None
        try:
            pool = vpn_personal.PersonalPool(self._desk, clock=self._now)
            rows = [dict(zip(vpn_personal._FIELDS, key)) for key in resumable_keys]
            pool.approve(rows, confirm=True)
            try:
                compat = vpn_devices.compatibility(
                    pool.resolve(),
                    include_credentials=record.include_credentials,
                    confirm=record.include_credentials,
                    recheck=pool.resolve,
                )
            finally:
                pool.revoke()
        except VpnError:
            return False, None
        info = compat['formats'].get(record.format)
        if not info:
            return False, None
        return info['included'] > 0 and info['refusal'] is None, info

    def _evaluate_record(self, record: _InterruptedRecord, *, now: float, delivery_state: dict,
                         global_blockers: list[str], permissions: dict,
                         candidates_by_key: dict, items_by_storage_id: dict, denylist) -> dict:
        blockers = list(global_blockers)
        if now < record.interrupted_at - CLOCK_SKEW:
            blockers.append('clock_rollback')
        expired = now >= record.expires_at
        if expired:
            blockers.append('record_expired')
        if permissions['grant_store'] == 'unavailable':
            blockers.append('store_unavailable')
        elif permissions['clock_rollback']:
            if 'clock_rollback' not in blockers:
                blockers.append('clock_rollback')
        elif permissions['active_grants'] >= permissions['grant_limit']:
            blockers.append('too_many_grants')

        storages = {key[2] for key in record.selection}
        vault_ready = True
        owner_verified = False
        if 'file' in storages and self._desk._file is None:
            vault_ready = False
            blockers.append('vault_locked')
        elif 'system' in storages and self._desk._vault('system') is None:
            vault_ready = False
            blockers.append('vault_unavailable')
        else:
            try:
                current_owner = self._owner_proof(storages)
                if hmac.compare_digest(current_owner, record.owner_proof):
                    owner_verified = True
                else:
                    blockers.append('owner_changed')
            except VpnError as exc:
                if exc.code == 'vault_locked':
                    vault_ready = False
                blockers.append(exc.code)

        resumable_keys = []
        missing = []
        if owner_verified and vault_ready:
            for key in record.selection:
                ok, miss = self._diagnose_access(
                    key, record.access_proofs[key], candidates_by_key, items_by_storage_id, denylist, now
                )
                if ok:
                    resumable_keys.append(key)
                else:
                    missing.append(miss)
        else:
            reason = 'vault_locked' if not vault_ready else 'owner_changed'
            for acc_id, rev, storage in record.selection:
                missing.append(dict(id=acc_id, revision=rev, storage=storage, reason=reason))

        if not resumable_keys and 'no_usable_access' not in blockers and vault_ready and owner_verified:
            blockers.append('no_usable_access')

        format_ok, format_info = (False, None)
        if not blockers and resumable_keys:
            format_ok, format_info = self._format_check(record, resumable_keys)
            if not format_ok:
                blockers.append('format_incompatible')

        # Deduplicate blockers while preserving order.
        unique_blockers = list(dict.fromkeys(blockers))
        can_resume = not unique_blockers and bool(resumable_keys) and format_ok
        if expired:
            state = 'expired'
        elif can_resume and not missing:
            state = 'resumable'
        elif can_resume and missing:
            state = 'partial'
        else:
            state = 'blocked'

        missing_requirements = list(unique_blockers)
        for item in missing:
            if item['reason'] not in missing_requirements:
                missing_requirements.append(item['reason'])

        restore_rev = None
        conf_expires = None
        if can_resume:
            token = 'rsv_' + secrets.token_hex(16)
            conf_expires = min(now + self._confirmation_ttl, record.expires_at)
            record.pending = _PendingConfirmation(
                token=token,
                delivery_revision=delivery_state['revision'],
                owner_proof=current_owner,
                created_at=now,
                expires_at=conf_expires,
                used=False,
            )
            restore_rev = token
            conf_expires = int(conf_expires)
        else:
            if record.pending is not None:
                record.pending.used = True
                record.pending = None

        requires = ['explicit_selection', 'confirm', 'delivery_revision', 'restore_revision']
        if record.include_credentials:
            requires.append('confirm_credentials')

        return dict(
            entry_id=record.entry_id,
            grant_label=record.grant_label,
            device_name=record.device_name,
            format=record.format,
            minutes=record.minutes,
            include_credentials=record.include_credentials,
            interrupted_by=record.interrupted_by,
            interrupted_at=int(record.interrupted_at),
            expires_at=int(record.expires_at),
            state=state,
            can_resume=can_resume,
            owner_verified=owner_verified,
            vault_ready=vault_ready,
            old_subscription_revivable=False,
            **({'destination_restricted': True} if record.policy_proof is not None else {}),
            **({'country_routed': True} if record.country_routed else {}),
            selection_count=len(record.selection),
            resumable_selection=[dict(zip(vpn_personal._FIELDS, key)) for key in resumable_keys],
            missing=missing,
            blockers=unique_blockers,
            missing_requirements=missing_requirements,
            format_ok=format_ok,
            format_info=format_info,
            restore_revision=restore_rev,
            confirmation_expires_at=conf_expires,
            requires=requires,
        )

    def report(self, *, delivery_guard, entry_id=None) -> dict:
        if entry_id is not None:
            entry_id = _entry_id(entry_id)
        now = self._now()
        delivery_state = delivery_guard.state()
        global_blockers, net = self._network_blockers(delivery_guard)
        if delivery_state['sleeping'] and 'sleeping' not in global_blockers:
            global_blockers.append('sleeping')
        if self._desk.closed:
            raise VpnError('unavailable')
        permissions = self._grant_permissions()

        with self._desk.lock, self._lock:
            if self._desk.closed:
                raise VpnError('unavailable')
            if entry_id is not None:
                rec = self._records.get(entry_id)
                if rec is None:
                    raise VpnError('unknown_restore')
                targets = [rec]
            else:
                targets = list(self._records.values())

            pool = vpn_personal.PersonalPool(self._desk, clock=self._now)
            candidates = pool.candidates() if targets else []
            candidates_by_key = {(c['id'], c['revision'], c['storage']): c for c in candidates}
            items_by_storage_id = {(item['storage'], item['id']): item
                                   for item in self._desk._items()} if targets else {}
            denylist = proxytool.load_local_denylist(self._desk.path.parent)
            entries = [
                self._evaluate_record(
                    rec,
                    now=now,
                    delivery_state=delivery_state,
                    global_blockers=global_blockers,
                    permissions=permissions,
                    candidates_by_key=candidates_by_key,
                    items_by_storage_id=items_by_storage_id,
                    denylist=denylist,
                )
                for rec in targets
            ]
            return dict(
                version=VERSION,
                can_enable_tunnel=False,
                tunnel=False,
                routes_changed=False,
                auto_activated=False,
                old_links_revivable=False,
                network=net,
                permissions=permissions,
                blockers=list(dict.fromkeys(global_blockers)),
                pending_count=len(self._records),
                entries=entries,
            )

    def prepare_issue(self, *, body, delivery_guard, delivery_revision, country_plan=None):
        if set(body) - {'destination_policy'} != _ISSUE_FIELDS:
            raise VpnError('invalid_request')
        if body.get('confirm') is not True:
            raise VpnError('confirmation_required')
        include_creds = body.get('include_credentials')
        confirm_creds = body.get('confirm_credentials')
        if type(include_creds) is not bool or type(confirm_creds) is not bool:
            raise VpnError('confirmation_required')
        if include_creds and not confirm_creds:
            raise VpnError('confirmation_required')
        fmt = body.get('format')
        if type(fmt) is not str or fmt not in vpn_devices.RENDERERS:
            raise VpnError('invalid_request')
        minutes = body.get('minutes')
        if type(minutes) is not int or not 1 <= minutes <= 1440:
            raise VpnError('invalid_lifetime')
        entry_id = _entry_id(body.get('entry_id'))
        restore_rev = _restore_revision(body.get('restore_revision'))
        keys = vpn_personal._selection(body.get('selection'))
        if self._desk.closed:
            raise VpnError('unavailable')
        if self._desk.running or self._desk.sync.busy:
            raise VpnError('busy')

        now = self._now()
        blockers, _ = self._network_blockers(delivery_guard)
        for blocker in blockers:
            if blocker == 'sleeping':
                raise VpnError('preview_expired')
            raise VpnError(blocker)
        permissions = self._grant_permissions()
        if permissions['grant_store'] == 'unavailable':
            raise VpnError('store_unavailable')
        if permissions['clock_rollback']:
            raise VpnError('clock_rollback')
        if permissions['active_grants'] >= permissions['grant_limit']:
            raise VpnError('too_many_grants')

        with self._desk.lock, self._lock:
            if self._desk.closed:
                raise VpnError('unavailable')
            if self._desk.running or self._desk.sync.busy:
                raise VpnError('busy')
            record = self._records.get(entry_id)
            if record is None:
                raise VpnError('unknown_restore')
            if now < record.interrupted_at - CLOCK_SKEW:
                raise VpnError('clock_rollback')
            if now >= record.expires_at:
                if record.pending is not None:
                    record.pending.used = True
                    record.pending = None
                raise VpnError('record_expired')

            storages = {k[2] for k in record.selection} | {k[2] for k in keys}
            if 'file' in storages and self._desk._file is None:
                raise VpnError('vault_locked')
            if 'system' in storages and self._desk._vault('system') is None:
                raise VpnError('vault_unavailable')
            current_owner = self._owner_proof(k[2] for k in record.selection)
            if not hmac.compare_digest(current_owner, record.owner_proof):
                raise VpnError('owner_changed')

            pending = record.pending
            if (pending is None or pending.used
                    or not hmac.compare_digest(pending.token, restore_rev)
                    or pending.delivery_revision != delivery_revision
                    or not hmac.compare_digest(pending.owner_proof, current_owner)
                    or now >= pending.expires_at):
                if pending is not None:
                    pending.used = True
                    record.pending = None
                raise VpnError('confirmation_stale')
            # Single-use confirmation: consume immediately before any rendering/issue.
            pending.used = True
            record.pending = None

            # This review authorizes a replacement of the described
            # subscription. Broader access needs a separate, new approval.
            if (include_creds and not record.include_credentials) or fmt != record.format or minutes > record.minutes:
                raise VpnError('invalid_selection')
            # The journal retains a keyed digest, never the device's list of
            # domains. A fresh confirmation cannot silently remove that list.
            proof = self._policy_proof(body.get('destination_policy'), country_plan)
            if (proof is None) != (record.policy_proof is None) or (
                    proof is not None and not hmac.compare_digest(proof, record.policy_proof)):
                raise VpnError('invalid_policy')
            allowed_keys = set(record.selection)
            if any(key not in allowed_keys for key in keys):
                raise VpnError('invalid_selection')

            pool = vpn_personal.PersonalPool(self._desk, clock=self._now)
            candidates = pool.candidates()
            candidate_keys = {(c['id'], c['revision'], c['storage']) for c in candidates}
            items_by_key = {(item['id'], item['revision'], item['storage']): item
                            for item in self._desk._items()}
            for key in keys:
                if key not in candidate_keys or key not in items_by_key:
                    raise VpnError('selection_changed')
                item = items_by_key[key]
                try:
                    store = self._desk._store(key[2])
                    access = self._desk._access(store, item)
                    proof = self._access_proof(item, access)
                except (personal.PersonalError, vaults.SecretError):
                    raise VpnError('selection_changed') from None
                if not hmac.compare_digest(proof, record.access_proofs[key]):
                    raise VpnError('selection_changed')

            return record, body['selection'], fmt, minutes, include_creds, confirm_creds

    def complete_issue(self, entry_id, *, grant, selection, fmt, minutes, include_credentials,
                       destination_policy=None, country_plan=None):
        # Keep the interrupted record if revalidation fails. Its consumed
        # one-time confirmation cannot be replayed, so review is still required.
        with self._desk.lock, self._lock:
            old = self._records.get(entry_id)
            if old is None:
                raise VpnError('unknown_restore')
            self.track_issued(
                grant=grant, selection=selection, fmt=fmt, minutes=minutes,
                include_credentials=include_credentials, device_name=old.device_name,
                destination_policy=destination_policy, country_plan=country_plan,
            )
            del self._records[entry_id]

    def discard(self, *, entry_id=None, confirm=False) -> dict:
        if confirm is not True:
            raise VpnError('confirmation_required')
        if entry_id is not None:
            entry_id = _entry_id(entry_id)
        with self._lock:
            if entry_id is not None:
                rec = self._records.pop(entry_id, None)
                if rec is None:
                    raise VpnError('unknown_restore')
                if rec.pending is not None:
                    rec.pending.used = True
                removed = 1
            else:
                removed = len(self._records)
                for rec in self._records.values():
                    if rec.pending is not None:
                        rec.pending.used = True
                self._records.clear()
            remaining = [
                dict(entry_id=rec.entry_id, grant_label=rec.grant_label, interrupted_by=rec.interrupted_by)
                for rec in self._records.values()
            ]
            return dict(removed=removed, pending_count=len(self._records), entries=remaining)

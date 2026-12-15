"""One manually approved, in-memory pool over the existing personal desk."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import math
import re
import time
import weakref

from . import core, formats, personal, proxytool, secrets as vaults
from .vpn_exits import Exit, Source, VpnError, from_personal


MAX_SELECTION = 30
MAX_AGE = core.DEFAULT_MAX_AGE_SECONDS
_STORES = ('session', 'system', 'file')
_FIELDS = ('id', 'revision', 'storage')
_ID = re.compile('acc_[0-9a-f]{24}')


def _key(row):
    return tuple(row[name] for name in _FIELDS)


def _selection(rows):
    if type(rows) is not list or not 1 <= len(rows) <= MAX_SELECTION:
        raise VpnError('invalid_selection')
    keys = []
    for row in rows:
        if (type(row) is not dict or row.keys() != set(_FIELDS)
                or type(row['id']) is not str or not _ID.fullmatch(row['id'])
                or type(row['revision']) is not int or row['revision'] < 1
                or type(row['storage']) is not str or row['storage'] not in _STORES):
            raise VpnError('invalid_selection')
        keys.append(_key(row))
    if len(set(keys)) != len(keys):
        raise VpnError('invalid_selection')
    return keys


def _safe_fields(item):
    # A provider is optional user-entered metadata. Suppress address, URL,
    # credential and token-like syntax rather than copying the whole record.
    label = item['provider']
    _, host, _ = formats.split(item['proxy'])
    if (not isinstance(label, str) or not re.fullmatch(r'[\w ()-]{1,80}', label)
            or host.casefold() in label.casefold() or re.search(r'(?:sec_|[a-z0-9_-]{32})', label, re.I)):
        label = ''
    country, latency = item['country'], item['latency_ms']
    if not isinstance(country, str) or not re.fullmatch('[A-Z]{2}', country):
        country = None
    if type(latency) not in (int, float) or not math.isfinite(latency) or latency < 0:
        latency = None
    return dict(id=item['id'], revision=item['revision'], storage=item['storage'], provider=label,
                country=country, latency_ms=latency, checked_at=item['checked_at'])


@dataclass(frozen=True, slots=True)
class _Grant:
    key: tuple
    vault: weakref.ReferenceType
    connection: int
    identity: bytes

    @classmethod
    def capture(cls, item, store, access):
        # Also bind the endpoint and opaque vault reference, without retaining
        # an Access, a secret handle, credentials, or the unlocked vault.
        identity = hashlib.sha256(repr(access.as_row()).encode()).digest()
        return cls(_key(item), weakref.ref(store.vault), id(store.conn), identity)


class PersonalPool:
    """Revalidate the complete selection under the desk lock before each use."""

    def __init__(self, desk: personal.PersonalDesk, *, clock=time.time):
        self._desk = desk
        self._clock = clock
        self._approved = ()

    def _available(self, selected=None):
        desk = self._desk
        now = self._clock()
        rules = proxytool.load_local_denylist(desk.path.parent)
        if desk.closed or type(now) not in (int, float) or not math.isfinite(now) or rules.error:
            raise VpnError('unavailable')
        available = {}
        for item in desk._items():
            if selected is not None and _key(item) not in selected:
                continue
            stamp = item['checked_at']
            history = item.get('history') or {}
            if (item['status'] != 'passed' or item['over_limit'] or history.get('quarantined') is not False
                    or history.get('revision') != item['revision']
                    or type(stamp) not in (float, int) or not 0 < stamp <= now or now - stamp >= MAX_AGE
                    or type(item['id']) is not str or not _ID.fullmatch(item['id'])
                    or type(item['revision']) is not int or item['revision'] < 1
                    or item['storage'] not in _STORES or rules.match(item['proxy'])
                    or not item['proxy'].startswith(('http://', 'https://', 'socks5://', 'socks5h://'))):
                continue
            try:
                store = desk._store(item['storage'])
                access = desk._access(store, item)
                if (store.vault.locked or getattr(store.vault, 'expired', False)
                        or (access.rotated_at is not None and stamp < access.rotated_at)):
                    continue
                # OS state() retrieves a password. Do not query keychain
                # entries just to populate the chooser.
                if isinstance(store.vault, vaults.MemoryVault) and not store.usable(access):
                    continue
            except (personal.PersonalError, vaults.SecretError):
                continue
            grant = _Grant.capture(item, store, access)
            available[grant.key] = (grant, item)
        return available

    def candidates(self) -> list[dict]:
        with self._desk.lock:
            try:
                available = self._available()
                if any(grant.key not in available or available[grant.key][0] != grant for grant in self._approved):
                    self._approved = ()
                return [_safe_fields(item) for _, item in available.values()]
            except Exception:
                self._approved = ()
                raise VpnError('unavailable') from None

    def approve(self, selection, *, confirm) -> list[dict]:
        with self._desk.lock:
            self._approved = ()
            if confirm is not True:
                raise VpnError('confirmation_required')
            keys = _selection(selection)
            try:
                available = self._available(set(keys))
            except Exception:
                raise VpnError('unavailable') from None
            if any(key not in available for key in keys):
                raise VpnError('invalid_selection')
            self._approved = tuple(available[key][0] for key in keys)
            return [dict(zip(_FIELDS, key)) for key in keys]

    def resolve(self) -> list[Exit]:
        """Only for the private core call. Never serialize the returned entries."""
        with self._desk.lock:
            if not self._approved:
                raise VpnError('approval_required')
            try:
                available = self._available({item.key for item in self._approved})
                exits = []
                for approved in self._approved:
                    grant, item = available[approved.key]
                    if grant != approved:
                        raise VpnError('approval_expired')
                    store = self._desk._store(item['storage'])
                    endpoint = personal.parse_entry(item['proxy']).endpoint
                    with store.resolve(item['id'], access_revision=item['revision']) as resolved:
                        if _Grant.capture(item, store, resolved.access) != approved:
                            raise VpnError('approval_expired')
                        user, password = resolved.auth if item['auth'] else (None, None)
                        exits.append(from_personal(personal.Entry(endpoint, user, password),
                                                   source=Source.OWNER_APPROVED))
                # A password-store prompt may outlast the remaining freshness.
                now = self._clock()
                if any(not 0 <= now - item['checked_at'] < MAX_AGE for _, item in available.values()):
                    raise VpnError('approval_expired')
                if len({item.id for item in exits}) != len(exits):
                    raise VpnError('approval_expired')
                return exits
            except Exception:
                # Reject the entire pool. Never substitute another access on
                # the same endpoint or return the already resolved prefix.
                self._approved = ()
                raise VpnError('approval_expired') from None

    def revoke(self) -> None:
        with self._desk.lock:
            self._approved = ()

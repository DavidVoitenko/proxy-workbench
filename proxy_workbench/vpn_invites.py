"""One-time in-memory handoff of a grant token to a device.

The owner revokes unclaimed grants returned by sweep(). After claim(), the
grant store remains authoritative for expiry, renewal and authorization.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import math
import re
import secrets
import threading
import time

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from . import vpn_devices, vpn_grants
from .vpn_exits import VpnError


_TICKET = re.compile(r'inv_[A-Za-z0-9_-]{43}')


def _lookup(ticket):
    return hashlib.sha256(b'pwb-invite-lookup-v1\0' + ticket.encode('ascii')).digest()


def _cipher(ticket):
    # The ticket already has 256 random bits. The stored lookup digest must
    # never serve as the encryption key or allow reconstruction of that key.
    key = hashlib.sha256(b'pwb-invite-aesgcm-v1\0' + ticket.encode('ascii')).digest()
    return AESGCM(key)


def _aad(grant_id, kind, deadline):
    return f'{grant_id}\0{kind}\0{deadline.hex()}'.encode('ascii')


@dataclass(frozen=True, slots=True, repr=False)
class _Pending:
    grant_id: str
    kind: str
    deadline: float
    nonce: bytes
    ciphertext: bytes

    def __reduce__(self):
        raise TypeError('Private invitation cannot be serialized')


class Invitations:
    """One ledger per subscription server. Nothing survives clear() or restart."""

    def __init__(self, clock=time.time, monotonic=time.monotonic):
        self._clock = clock
        self._monotonic = monotonic
        self._last = None
        self._lock = threading.Lock()
        self._pending: dict[bytes, _Pending] = {}
        self._active: set[str] = set()

    def __repr__(self):
        return 'Invitations(<private>)'

    def __reduce__(self):
        raise TypeError('Invitations cannot be serialized')

    def _now(self):
        # A wall-clock jump forward counts, even if the clock is subsequently
        # corrected. Monotonic elapsed time still advances this high-water mark.
        try:
            wall, mono = self._clock(), self._monotonic()
            if all(type(t) in (float, int) and math.isfinite(t) for t in (wall, mono)):
                if self._last is not None:
                    previous, stamp = self._last
                    if mono < stamp:
                        raise ValueError
                    wall = max(wall, previous + (mono - stamp))
                self._last = float(wall), mono
                return float(wall)
        except Exception:
            pass
        raise VpnError('clock_unavailable')

    def create(self, grant_id, token, *, kind, expires_at, minutes=10) -> str:
        if (type(grant_id) is not str or not vpn_grants._GRANT_ID.fullmatch(grant_id)
                or type(token) is not str or not vpn_grants._TOKEN.fullmatch(token)):
            raise VpnError('invalid_invitation')
        if type(kind) is not str or kind not in vpn_devices.RENDERERS:
            raise VpnError('invalid_kind')
        if (type(minutes) is not int or not 1 <= minutes <= 10 or type(expires_at) not in (int, float)
                or not 0 < expires_at < math.inf):
            raise VpnError('invalid_lifetime')
        with self._lock:
            now = self._now()
            if expires_at <= now:
                raise VpnError('invalid_lifetime')
            if grant_id in self._active or any(row.grant_id == grant_id for row in self._pending.values()):
                raise VpnError('invalid_invitation')
            deadline = float(min(expires_at, now + 60 * minutes))
            ticket = 'inv_' + secrets.token_urlsafe(32)
            digest = _lookup(ticket)
            if digest in self._pending:
                raise VpnError('invalid_invitation')
            nonce = secrets.token_bytes(12)
            sealed = _cipher(ticket).encrypt(nonce, token.encode('ascii'), _aad(grant_id, kind, deadline))
            self._pending[digest] = _Pending(grant_id, kind, deadline, nonce, sealed)
            return ticket

    def claim(self, ticket) -> tuple[str, str, str]:
        if type(ticket) is not str or not _TICKET.fullmatch(ticket):
            raise VpnError('denied')
        digest = _lookup(ticket)
        with self._lock:
            row = self._pending.get(digest)
            try:
                if row is not None and self._now() < row.deadline:
                    aad = _aad(row.grant_id, row.kind, row.deadline)
                    token = _cipher(ticket).decrypt(row.nonce, row.ciphertext, aad).decode('ascii')
                    if vpn_grants._TOKEN.fullmatch(token):
                        self._active.add(row.grant_id)
                        del self._pending[digest]
                        return row.grant_id, token, row.kind
            except (InvalidTag, ValueError, TypeError):
                pass
        # Leave expired entries for sweep() to return to the grant owner.
        raise VpnError('denied')

    def is_active(self, grant_id) -> bool:
        with self._lock:
            return type(grant_id) is str and grant_id in self._active

    def revoke(self, grant_id) -> None:
        if type(grant_id) is not str:
            return
        with self._lock:
            self._active.discard(grant_id)
            for key, row in self._pending.items():
                if row.grant_id == grant_id:
                    del self._pending[key]
                    break

    def clear(self) -> None:
        with self._lock:
            self._pending.clear()
            self._active.clear()

    def sweep(self) -> tuple[str, ...]:
        with self._lock:
            if not self._pending:
                return ()
            now = self._now()
            expired = [key for key, row in self._pending.items() if row.deadline <= now]
            return tuple(self._pending.pop(key).grant_id for key in expired)

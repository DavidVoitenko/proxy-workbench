"""One-time in-memory handoff of a grant token to a device.

The owner revokes unclaimed grants returned by sweep(). After claim(), the
grant store remains authoritative for expiry, renewal and authorization.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass, replace
import hashlib
import json
import math
import re
import secrets
import struct
import threading
import time
import zlib

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from ..clients import devices as vpn_devices
from . import grants as vpn_grants
from ..exits import VpnError


_TICKET = re.compile(r'inv_[A-Za-z0-9_-]{43}')


_PICTURE_LIMIT = 2 * 1024 * 1024
_LEDGER_LIMIT = 24 * 1024 * 1024


def _clean_png(value):
    """Only static browser-encoded RGB(A) screenshots. Discard ancillary metadata."""
    if type(value) is not str or len(value) > 4 * ((_PICTURE_LIMIT + 2) // 3):
        raise ValueError
    data = base64.b64decode(value, validate=True)
    if len(data) > _PICTURE_LIMIT or not data.startswith(b'\x89PNG\r\n\x1a\n'):
        raise ValueError
    offset = 8
    clean = bytearray(data[:offset])
    compressed = bytearray()
    for _ in range(2048):
        length, kind = struct.unpack_from('>I4s', data, offset)
        end = offset + length + 12
        if end > len(data) or zlib.crc32(data[offset + 4:end - 4]) != struct.unpack_from('>I', data, end - 4)[0]:
            raise ValueError
        payload = data[offset + 8:end - 4]
        if offset == 8:
            if kind != b'IHDR':
                raise ValueError
            width, height, depth, color, compression, filtering, interlace = struct.unpack('>IIBBBBB', payload)
            if (not 0 < width <= 1600 or not 0 < height <= 1600 or depth != 8
                    or color not in (2, 6) or compression or filtering or interlace):
                raise ValueError
            stride = 1 + width * (4 if color == 6 else 3)
        elif kind == b'IDAT':
            compressed.extend(payload)
        elif kind == b'IEND' and not length and end == len(data):
            decoder = zlib.decompressobj()
            pixels = decoder.decompress(compressed, height * stride + 1)
            if (not decoder.eof or decoder.unused_data or len(pixels) != height * stride
                    or max(pixels[::stride]) > 4):
                raise ValueError
            clean.extend(data[offset:end])
            return base64.b64encode(clean).decode('ascii')
        elif kind in (b'sRGB', b'gAMA', b'pHYs', b'cHRM', b'iCCP', b'eXIf'):
            # WebKit's canvas can add a fresh EXIF block on PNG export.
            # Discard it before the invitation is sealed or delivered.
            offset = end
            continue
        else:
            raise ValueError
        clean.extend(data[offset:end])
        offset = end
    raise ValueError


def picture_payload(pictures):
    if type(pictures) is not dict or not pictures.keys() <= {'installImage', 'importImage', 'connectImage'}:
        raise VpnError('invalid_request')
    if not pictures:
        return b''
    try:
        cleaned = {step: _clean_png(value) for step, value in pictures.items()}
        return json.dumps(cleaned, separators=(',', ':')).encode('ascii')
    except (ValueError, struct.error, zlib.error):
        raise VpnError('invalid_request') from None


def _lookup(ticket):
    return hashlib.sha256(b'pwb-invite-lookup-v1\0' + ticket.encode('ascii')).digest()


def _cipher(ticket):
    # The ticket already has 256 random bits. The stored lookup digest must
    # never serve as the encryption key or allow reconstruction of that key.
    key = hashlib.sha256(b'pwb-invite-aesgcm-v1\0' + ticket.encode('ascii')).digest()
    return AESGCM(key)


def _recovery(ticket, retry_key, peer):
    if (type(ticket) is not str or not _TICKET.fullmatch(ticket) or type(peer) is not str or not peer
            or type(retry_key) is not str or not re.fullmatch('[a-f0-9]{64}', retry_key)):
        raise VpnError('denied')
    # Only the requesting page has the second random secret. The lookup
    # fingerprint in memory cannot decrypt the entry, even with the original QR.
    key = hashlib.sha256(b'pwb-claim-recovery-v1\0' + (ticket + retry_key + peer).encode('ascii')).digest()
    return hashlib.sha256(key).digest(), AESGCM(key)


def _aad(grant_id, kind, deadline):
    return f'{grant_id}\0{kind}\0{deadline.hex()}'.encode('ascii')


@dataclass(frozen=True, slots=True, repr=False)
class _Pending:
    grant_id: str
    kind: str
    deadline: float
    nonce: bytes
    ciphertext: bytes
    pictures: bytes = b''
    sequence: int = 0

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
        self._replies: dict[bytes, _Pending] = {}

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

    def set_pictures(self, grant_id, ticket, payload, sequence):
        if type(ticket) is not str or not _TICKET.fullmatch(ticket):
            raise VpnError('denied')
        digest = _lookup(ticket)
        with self._lock:
            row = self._pending.get(digest)
            # A delayed upload must never undo a subsequently confirmed withdrawal.
            if (row is None or row.grant_id != grant_id or sequence <= row.sequence
                    or self._now() >= row.deadline):
                raise VpnError('denied')
            sealed = b''
            if payload:
                used = sum(len(item.pictures) for item in self._pending.values())
                used += sum(len(item.pictures) for item in self._replies.values())
                if used - len(row.pictures) + len(payload) + 28 > _LEDGER_LIMIT:
                    raise VpnError('busy')
                nonce = secrets.token_bytes(12)
                aad = b'pictures\0' + _aad(row.grant_id, row.kind, row.deadline)
                sealed = nonce + _cipher(ticket).encrypt(nonce, payload, aad)
            self._pending[digest] = replace(row, pictures=sealed, sequence=sequence)

    def claim(self, ticket) -> tuple[str, str, str]:
        return self.claim_with_pictures(ticket)[:3]

    def claim_with_pictures(self, ticket):
        return self.claim_for_delivery(ticket)[:4]

    def claim_for_delivery(self, ticket, *, retry_key=None, peer=None):
        """Consume once. A keyed claim permits one matching retry until receipt or expiry."""
        if type(ticket) is not str or not _TICKET.fullmatch(ticket):
            raise VpnError('denied')
        digest = _lookup(ticket)
        if retry_key is not None:
            fingerprint, cipher = _recovery(ticket, retry_key, peer)
        with self._lock:
            now = self._now()
            row = self._pending.get(digest)
            retry = row is None and retry_key is not None
            if retry:
                row = self._replies.pop(fingerprint, None)
            if row is None or now >= row.deadline or (retry and row.grant_id not in self._active):
                raise VpnError('denied')
            aad = _aad(row.grant_id, row.kind, row.deadline)
            reader = cipher if retry else _cipher(ticket)
            try:
                token = reader.decrypt(row.nonce, row.ciphertext, aad).decode('ascii')
                if not vpn_grants._TOKEN.fullmatch(token):
                    raise ValueError
                pictures = {}
                if row.pictures:
                    plaintext = reader.decrypt(row.pictures[:12], row.pictures[12:], b'pictures\0' + aad)
                    pictures = json.loads(plaintext)
            except (InvalidTag, ValueError, TypeError):
                token = None
            if token is None:
                raise VpnError('denied')
            if retry:
                return row.grant_id, token, row.kind, pictures, row.deadline
            if retry_key is not None:
                deadline = min(now + 30, row.deadline)
                binding = _aad(row.grant_id, row.kind, deadline)
                nonce = secrets.token_bytes(12)
                sealed = cipher.encrypt(nonce, token.encode('ascii'), binding)
                images = b''
                if row.pictures:
                    iv = secrets.token_bytes(12)
                    images = iv + cipher.encrypt(iv, plaintext, b'pictures\0' + binding)
                self._replies[fingerprint] = _Pending(row.grant_id, row.kind, deadline, nonce, sealed, images)
            self._active.add(row.grant_id)
            del self._pending[digest]
            return row.grant_id, token, row.kind, pictures, None

    def received(self, ticket, retry_key, peer):
        fingerprint, _ = _recovery(ticket, retry_key, peer)
        with self._lock:
            row = self._replies.pop(fingerprint, None)
            return row.grant_id if row else None

    def check_deadline(self, deadline):
        with self._lock:
            if self._now() >= deadline:
                raise VpnError('denied')

    def is_active(self, grant_id) -> bool:
        with self._lock:
            return type(grant_id) is str and grant_id in self._active

    def revoke(self, grant_id) -> None:
        if type(grant_id) is not str:
            return
        with self._lock:
            self._active.discard(grant_id)
            for entries in (self._pending, self._replies):
                for key, row in entries.items():
                    if row.grant_id == grant_id:
                        del entries[key]
                        break

    def clear(self) -> None:
        with self._lock:
            self._pending.clear()
            self._active.clear()
            self._replies.clear()

    def sweep(self) -> tuple[str, ...]:
        with self._lock:
            if not self._pending and not self._replies:
                return ()
            now = self._now()
            # Expired replies are not unclaimed grants. Never revoke their subscriptions.
            for key, row in tuple(self._replies.items()):
                if row.deadline <= now:
                    del self._replies[key]
            expired = [key for key, row in self._pending.items() if row.deadline <= now]
            return tuple(self._pending.pop(key).grant_id for key in expired)

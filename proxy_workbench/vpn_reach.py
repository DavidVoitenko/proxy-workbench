"""One private round trip per listener, independent of subscription grants."""
from __future__ import annotations

import hashlib
import hmac
import math
import re
import secrets
import threading
import time

from .vpn_exits import VpnError


_LIFETIME = 300
_REPLY_WINDOW = 20
_TOKEN = re.compile(r'[A-Za-z0-9_-]{43}')
_ID = re.compile(r'[a-f0-9]{32}')


def _digest(role, token):
    if type(token) is not str or not _TOKEN.fullmatch(token):
        raise VpnError('denied')
    return hashlib.sha256(b'pwb-reach-v1\0' + role + b'\0' + token.encode('ascii')).digest()


class Reach:
    """Keep only the latest public status and the digest needed for the next step.

    Call clear() when the listener closes or its network authorization changes.
    rtt_ms measures server time from begin to finish, including client handling.
    """

    def __init__(self, clock=time.time, monotonic=time.monotonic):
        self._clock = clock
        self._monotonic = monotonic
        self._lock = threading.Lock()
        self.clear()

    def __repr__(self):
        return 'Reach(<private>)'

    def __reduce__(self):
        raise TypeError('Reach cannot be serialized')

    def _end(self, state, rtt=None):
        self._state = state
        self._rtt = rtt
        self._verifier = self._began = None
        self._deadline = self._wall_until = self._wall = self._mono = None

    def _time(self):
        try:
            wall, mono = self._clock(), self._monotonic()
            if not all(type(v) in (int, float) and math.isfinite(v) for v in (wall, mono)):
                raise ValueError
            if self._mono is not None and mono < self._mono:
                raise ValueError
            if any(t + _REPLY_WINDOW <= t for t in (wall, mono)):
                raise ValueError
            return wall, mono
        except Exception:
            self._end('expired' if self._id else 'idle')
            raise VpnError('denied') from None

    def _advance(self):
        if self._state == 'pending':
            wall, self._mono = self._time()
            # Anchor expiry in monotonic time. A forward jump can shorten the
            # window but clock correction and polling cannot extend it.
            self._deadline = min(self._deadline, self._mono + (self._wall_until - wall))
            if self._mono >= self._deadline:
                self._end('expired')
            else:
                self._wall = wall

    def _status(self):
        seconds = 0
        if self._state == 'pending':
            limit = _REPLY_WINDOW if self._began is not None else _LIFETIME
            seconds = min(limit, math.ceil(self._deadline - self._mono))
        return dict(id=self._id, state=self._state, seconds=seconds, rtt_ms=self._rtt)

    def issue(self):
        with self._lock:
            self._end('revoked' if self._id else 'idle')
            wall, mono = self._time()
            ticket = secrets.token_urlsafe(32)
            self._verifier = _digest(b'ticket', ticket)
            self._id = secrets.token_hex(16)
            self._state = 'pending'
            self._wall, self._mono = wall, mono
            self._deadline = mono + _LIFETIME
            self._wall_until = wall + _LIFETIME
            return dict(self._status(), ticket=ticket)

    def status(self):
        with self._lock:
            self._advance()
            return self._status()

    def begin(self, ticket):
        digest = _digest(b'ticket', ticket)
        with self._lock:
            self._advance()
            if (self._state != 'pending' or self._began is not None
                    or not hmac.compare_digest(self._verifier, digest)):
                raise VpnError('denied')
            challenge = secrets.token_urlsafe(32)
            self._verifier = _digest(b'challenge', challenge)
            self._began = self._mono
            self._deadline = min(self._deadline, self._mono + _REPLY_WINDOW)
            self._wall_until = min(self._wall_until, self._wall + _REPLY_WINDOW)
            return challenge

    def finish(self, challenge):
        digest = _digest(b'challenge', challenge)
        with self._lock:
            self._advance()
            if (self._state != 'pending' or self._began is None
                    or not hmac.compare_digest(self._verifier, digest)):
                raise VpnError('denied')
            self._end('confirmed', round((self._mono - self._began) * 1000))

    def revoke(self, id):
        with self._lock:
            if (type(id) is not str or not _ID.fullmatch(id) or self._id is None
                    or not hmac.compare_digest(self._id, id)):
                raise VpnError('denied')
            self._end('revoked')
            return self._status()

    def clear(self):
        with self._lock:
            self._id = None
            self._end('idle')

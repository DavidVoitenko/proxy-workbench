"""Single-ticket HTTPS checks, independent of subscription grants."""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import math
import re
import secrets
import threading
import time

from .vpn_exits import VpnError


_LIFETIME = 300
_REPLY_WINDOW = 20
_PHONE_WINDOW = 12
_TOKEN = re.compile(r'[A-Za-z0-9_-]{43}')
_ID = re.compile(r'[a-f0-9]{32}')


def _digest(role, token):
    if type(token) is not str or not _TOKEN.fullmatch(token):
        raise VpnError('denied')
    return hashlib.sha256(b'pwb-reach-v1\0' + role + b'\0' + token.encode('ascii')).digest()


class Reach:
    """Keep the latest public status and short-lived exchange material in memory.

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

    def _end(self, state, rtt=None, receipt=None):
        self._peer = self._proof_id = None
        self._proofs = {}
        if state not in ('confirmed', 'partial'):
            self._failed = set()
            self._requests_seen = set()
            self._previous = ()
        self._state = state
        self._rtt = rtt
        self._verifier = self._began = None
        self._receipt = receipt
        if receipt is None:
            self._reload = self._reload_until = None
            self._deadline = self._wall_until = self._wall = self._mono = None

    def _expire(self):
        if self._receipt is not None:
            # Losing the recovery window must never erase a committed result.
            self._end(self._state, self._rtt)
        else:
            self._end('expired' if self._id else 'idle')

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
            self._expire()
            raise VpnError('denied') from None

    def _advance(self):
        if self._state == 'pending' or self._receipt is not None:
            wall, self._mono = self._time()
            # Anchor expiry in monotonic time. A forward jump can shorten the
            # window but clock correction and polling cannot extend it.
            self._deadline = min(self._deadline, self._mono + (self._wall_until - wall))
            if self._mono >= self._deadline:
                self._expire()
            else:
                self._wall = wall
                if self._reload is not None and self._mono >= self._reload_until:
                    self._reload = self._reload_until = None

    def _entries(self, *, desktop=False):
        state = 'confirmed' if self._state == 'partial' else self._state
        rows = []
        for port in self._ports:
            row = dict(port=port, state='failed' if port in self._failed else state)
            if desktop and port in self._failed:
                row['request_received'] = port in self._requests_seen
            rows.append(row)
        return rows

    def _session(self):
        # A started exchange without an accepted report has no per-port
        # verdict. In particular, an issued proof is not a round trip.
        attempts = [dict(rtt_ms=ms, results=list(results)) for ms, results in self._reports]
        if self._outstanding:
            attempts.append(dict(rtt_ms=None, results=None))
        return dict(family=self._family, attempts=attempts)

    def _status(self, *, desktop=False, history=False):
        seconds = 0
        if self._state == 'pending':
            limit = _REPLY_WINDOW if self._began is not None else _LIFETIME
            seconds = min(limit, math.ceil(self._deadline - self._mono))
        status = dict(id=self._id, state=self._state, seconds=seconds, rtt_ms=self._rtt)
        if self._ports:
            status['entries'] = self._entries(desktop=desktop)
            if desktop and history and (self._reports or self._outstanding or self._state in ('expired', 'revoked')):
                status['session'] = self._session()
            if desktop and self._previous and self._state in ('confirmed', 'partial'):
                status['previous_entries'] = [row.copy() for row in self._previous]
        return status

    def issue(self, *, ports=()):
        with self._lock:
            # Rotate once per new link, never on polls, retries or receipt expiry.
            # Only adjacent accepted reports in the same ordered scope can compare.
            ports = tuple(ports)
            previous = ()
            if ports and ports == self._ports and self._state in ('confirmed', 'partial'):
                previous = self._entries(desktop=True)
            self._end('revoked' if self._id else 'idle')
            wall, mono = self._time()
            ticket = secrets.token_urlsafe(32)
            self._verifier = _digest(b'ticket', ticket)
            identifier = secrets.token_hex(16)
            if identifier != self._id:
                self._previous = previous
            self._id = identifier
            self._ports = ports
            self._reset_session()
            self._state = 'pending'
            self._wall, self._mono = wall, mono
            self._deadline = mono + _LIFETIME
            self._wall_until = wall + _LIFETIME
            return dict(self._status(), ticket=ticket)

    def status(self, *, desktop=False, history=False):
        with self._lock:
            self._advance()
            status = self._status(desktop=desktop, history=history)
            if desktop and self._began is not None:
                # The ticket is already spent, but no proof is final yet.
                status['checking'] = True
            return status

    def begin(self, ticket, *, peer=None, variants=False):
        digest = _digest(b'ticket', ticket)
        with self._lock:
            self._advance()
            if (self._state != 'pending' or self._began is not None
                    or not hmac.compare_digest(self._verifier, digest)):
                raise VpnError('denied')
            if variants is not bool(self._ports) or (variants and (type(peer) is not str or not peer)):
                raise VpnError('denied')
            if variants:
                self._proof_id = self._id
                self._outstanding = True
                try:
                    self._family = ipaddress.ip_address(peer).version
                except ValueError:
                    self._family = None
            self._peer = peer
            challenge = secrets.token_urlsafe(32)
            self._verifier = _digest(b'challenge', challenge)
            if variants:
                # Keep the two domain-separated derivatives only as long as
                # the report or its receipt is pending. No clear peer after finish.
                self._reload_until = self._mono + _PHONE_WINDOW
                self._reload = (hashlib.sha256(peer.encode()).digest(),
                                _digest(b'reload-auth', challenge), _digest(b'reload-aes', challenge))
            self._began = self._mono
            self._deadline = min(self._deadline, self._mono + _REPLY_WINDOW)
            self._wall_until = min(self._wall_until, self._wall + _REPLY_WINDOW)
            return challenge

    def resume(self, digest, tag, *, peer):
        """Authenticate a sealed browser report without receiving the report itself."""
        with self._lock:
            self._advance()
            if (self._reload is None or type(peer) is not str or not peer
                    or any(type(v) is not str or not re.fullmatch('[a-f0-9]{64}', v) for v in (digest, tag))):
                raise VpnError('denied')
            address, auth, key = self._reload
            # Neither the public ID nor a new check with the same ports
            # authorizes recovery. Include the original order after bind teardown.
            scope = self._id + ':' + ','.join(map(str, self._ports)) + ':' + digest
            if (not hmac.compare_digest(address, hashlib.sha256(peer.encode()).digest())
                    or not hmac.compare_digest(hmac.digest(auth, scope.encode('ascii'), 'sha256'), bytes.fromhex(tag))):
                raise VpnError('denied')
            remaining = math.floor((min(self._deadline, self._reload_until) - self._mono) * 1000)
            if remaining <= 0:
                raise VpnError('denied')
            return dict(key=key.hex(), remaining_ms=remaining, committed=self._receipt is not None)

    def proof(self, identifier, port, peer):
        """One opaque reply per extra listener and round, returned on the primary."""
        with self._lock:
            self._advance()
            if (self._began is None or self._peer != peer or self._proof_id != identifier
                    or port not in self._ports[1:] or port in self._proofs):
                raise VpnError('denied')
            proof = secrets.token_urlsafe(32)
            self._proofs[port] = _digest(b'proof', proof)
            return proof

    def awaiting_receipt(self):
        with self._lock:
            self._advance()
            return self._receipt is not None

    def _fingerprint(self, challenge, peer, proofs):
        # Include the exact ordered list, even the missing replies. Keep neither
        # the peer address nor individual proof verifiers after committing the report.
        if (type(challenge) is not str or not _TOKEN.fullmatch(challenge)
                or not self._ports or type(peer) is not str or not peer
                or type(proofs) is not list or len(proofs) != len(self._ports) - 1
                or any(p is not None and (type(p) is not str or not _TOKEN.fullmatch(p)) for p in proofs)):
            raise VpnError('denied')
        fields = [self._id, self._ports, peer, challenge, proofs]
        return hashlib.sha256(b'pwb-reach-report-v1\0' + json.dumps(fields).encode('ascii')).digest()

    def received(self, challenge, *, peer, proofs):
        """The original phone received the reply. Forget its recovery capability."""
        with self._lock:
            self._advance()
            if self._receipt is None or not hmac.compare_digest(
                    self._receipt, self._fingerprint(challenge, peer, proofs)):
                raise VpnError('denied')
            self._end(self._state, self._rtt)

    def finish(self, challenge, *, peer=None, proofs=None, recover=False, next_round=False):
        digest = _digest(b'challenge', challenge)
        with self._lock:
            self._advance()
            if type(next_round) is not bool or (next_round and (
                    recover or not self._ports or len(self._reports) >= 2)):
                raise VpnError('denied')
            receipt = self._fingerprint(challenge, peer, proofs) if recover is True else None
            if (receipt is not None and self._receipt is not None
                    and hmac.compare_digest(receipt, self._receipt)):
                return
            if (self._state != 'pending' or self._began is None
                    or not hmac.compare_digest(self._verifier, digest)):
                raise VpnError('denied')
            if self._peer != peer:
                raise VpnError('denied')
            failed = set()
            if self._ports:
                if type(proofs) is not list or len(proofs) != len(self._ports) - 1:
                    raise VpnError('denied')
                for port, proof in zip(self._ports[1:], proofs):
                    if proof is None:
                        failed.add(port)
                    elif not hmac.compare_digest(self._proofs.get(port, b''), _digest(b'proof', proof)):
                        raise VpnError('denied')
            elif proofs is not None:
                raise VpnError('denied')
            elapsed = round((self._mono - self._began) * 1000)
            if self._ports:
                outcomes = tuple('confirmed' if port not in failed else
                                 'no_return' if port in self._proofs else 'no_request'
                                 for port in self._ports)
                if next_round:
                    # Rotate both capabilities, keeping the peer, link ID and
                    # both deadlines. A delayed request cannot enter a new round.
                    following = secrets.token_urlsafe(32)
                    identifier = secrets.token_hex(16)
                    self._verifier = _digest(b'challenge', following)
                    self._proof_id = identifier
                    self._proofs = {}
                    self._began = self._mono
                    if self._reload is not None:
                        self._reload = (self._reload[0], _digest(b'reload-auth', following),
                                        _digest(b'reload-aes', following))
                    self._reports.append((elapsed, outcomes))
                    return dict(challenge=following, id=identifier)
                self._reports.append((elapsed, outcomes))
                self._outstanding = False
            # A proof can be issued even if the browser never receives it.
            # Keep only the affected port numbers once the report is final.
            self._requests_seen = failed.intersection(self._proofs)
            self._failed = failed
            self._end('partial' if failed else 'confirmed', elapsed, receipt)

    def revoke(self, id):
        with self._lock:
            if (type(id) is not str or not _ID.fullmatch(id) or self._id is None
                    or not hmac.compare_digest(self._id, id)):
                raise VpnError('denied')
            self._end('revoked')
            return self._status(desktop=True, history=True)

    def _reset_session(self):
        self.saved_receipt = None
        self._reports = []
        self._family = None
        self._outstanding = False

    def clear(self):
        with self._lock:
            self._reset_session()
            self._ports = ()
            self._id = None
            self._end('idle')

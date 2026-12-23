"""Shared probe errors, measurement codes, clock and transport data types."""
from __future__ import annotations

import time
from dataclasses import dataclass


# --------------------------------------------------------------------------
# errors
# --------------------------------------------------------------------------

# Configuration errors carry the E_* form of the shared contract: the
# VALIDATION domain already exists, so no new domain is introduced here.
E_VALIDATION_SCHEMA = 'E_VALIDATION_SCHEMA'
E_VALIDATION_FIELD = 'E_VALIDATION_FIELD'
E_VALIDATION_UNKNOWN_FIELD = 'E_VALIDATION_UNKNOWN_FIELD'
E_VALIDATION_ANONYMITY_REQUIRED = 'E_VALIDATION_ANONYMITY_REQUIRED'
E_VALIDATION_SCOPE = 'E_VALIDATION_SCOPE'
E_VALIDATION_TARGET_UNSAFE = 'E_VALIDATION_TARGET_UNSAFE'
E_VALIDATION_RETRY_UNSAFE = 'E_VALIDATION_RETRY_UNSAFE'
E_LIMIT_BUDGET = 'E_LIMIT_BUDGET'

# Measurement codes stay bare, exactly like the ones already stored in
# ``results.payload.error``.  This catalogue is
# the reference the diagnostics surface needs for the probe half of it.
UNREACHABLE = 'UNREACHABLE'
CONNECT_TIMEOUT = 'CONNECT_TIMEOUT'
HANDSHAKE_TIMEOUT = 'HANDSHAKE_TIMEOUT'
HANDSHAKE_PROTOCOL = 'HANDSHAKE_PROTOCOL'
READ_TIMEOUT = 'READ_TIMEOUT'
WHOLE_PROBE_TIMEOUT = 'WHOLE_PROBE_TIMEOUT'
DNS_ERROR = 'DNS_ERROR'
INVALID_PROXY = 'INVALID_PROXY'
BODY_TOO_LARGE = 'BODY_TOO_LARGE'
BODY_TOO_SMALL = 'BODY_TOO_SMALL'
CONTENT_MISMATCH = 'CONTENT_MISMATCH'
HASH_MISMATCH = 'HASH_MISMATCH'
CONTENT_TYPE = 'CONTENT_TYPE'
JSON_ASSERT = 'JSON_ASSERT'
REDIRECT_LOOP = 'REDIRECT_LOOP'
REDIRECT_TOO_MANY = 'REDIRECT_TOO_MANY'
JUDGE_INVALID = 'JUDGE_INVALID'
JUDGE_CHALLENGE = 'JUDGE_CHALLENGE'
JUDGE_UNVERIFIED = 'JUDGE_UNVERIFIED'
NO_DNSBL_ZONES = 'NO_DNSBL_ZONES'
DNSBL_TIMEOUT = 'DNSBL_TIMEOUT'
DNSBL_ERROR = 'DNSBL_ERROR'
DNSBL_QUOTA = 'DNSBL_QUOTA'
DNSBL_ACCESS = 'DNSBL_ACCESS'
INSUFFICIENT_SAMPLE = 'INSUFFICIENT_SAMPLE'
BUDGET_EXHAUSTED = 'BUDGET_EXHAUSTED'
TARGET_UNAVAILABLE = 'TARGET_UNAVAILABLE'
# F20 bounded capabilities: every one of these says what failed, so a service
# that merely answers HTTP is never mistaken for one that holds a socket.
WS_HANDSHAKE = 'WS_HANDSHAKE'
WS_NOT_UPGRADED = 'WS_NOT_UPGRADED'
WS_PONG_MISSING = 'WS_PONG_MISSING'
WS_CLOSED = 'WS_CLOSED'
CONNECTION_SHORT = 'CONNECTION_SHORT'
CONNECTION_CLOSED = 'CONNECTION_CLOSED'
MEDIA_MANIFEST_FAILED = 'MEDIA_MANIFEST_FAILED'
MEDIA_NO_MANIFEST = 'MEDIA_NO_MANIFEST'
MEDIA_SEGMENT_FAILED = 'MEDIA_SEGMENT_FAILED'
MEDIA_SEGMENT_SHORT = 'MEDIA_SEGMENT_SHORT'

TRANSPORT_MISSING = 'TRANSPORT_MISSING'

MEASUREMENT_CODES = frozenset({
    UNREACHABLE, CONNECT_TIMEOUT, HANDSHAKE_TIMEOUT, HANDSHAKE_PROTOCOL, READ_TIMEOUT,
    WHOLE_PROBE_TIMEOUT, DNS_ERROR, INVALID_PROXY, BODY_TOO_LARGE, BODY_TOO_SMALL,
    CONTENT_MISMATCH, HASH_MISMATCH, CONTENT_TYPE, JSON_ASSERT, REDIRECT_LOOP,
    REDIRECT_TOO_MANY, JUDGE_INVALID, JUDGE_CHALLENGE, JUDGE_UNVERIFIED, NO_DNSBL_ZONES,
    DNSBL_TIMEOUT, DNSBL_ERROR, DNSBL_QUOTA, DNSBL_ACCESS, INSUFFICIENT_SAMPLE,
    BUDGET_EXHAUSTED, TARGET_UNAVAILABLE,
    WS_HANDSHAKE, WS_NOT_UPGRADED, WS_PONG_MISSING, WS_CLOSED,
    CONNECTION_SHORT, CONNECTION_CLOSED,
    MEDIA_MANIFEST_FAILED, MEDIA_NO_MANIFEST, MEDIA_SEGMENT_FAILED, MEDIA_SEGMENT_SHORT,
    TRANSPORT_MISSING,
})

# Stages a capability can fail at, for the F10 funnel.
CAPABILITY_STAGES = ('cap_ws', 'cap_hold', 'cap_manifest', 'cap_segment')

# Stages are per F10 ("разделять сеть, DNS, TCP, handshake, TLS, ответ цели…").
STAGES = ('tcp', 'handshake', 'target', 'assert', 'judge', 'dnsbl', 'speed')

# Transport-level failures may be retried.  Assertion failures are
# deterministic, so repeating them only costs the target's budget.
RETRYABLE_CODES = frozenset({
    UNREACHABLE, CONNECT_TIMEOUT, HANDSHAKE_TIMEOUT, READ_TIMEOUT, DNS_ERROR, WHOLE_PROBE_TIMEOUT,
})

# Codes that mean "the target answered, and the answer was not what we asked
# for" or "the target itself could not answer".  Failures at the target stage
# are evidence about the target, not about the proxy.
TARGET_FAILURE_CODES = frozenset({
    TARGET_UNAVAILABLE, DNS_ERROR, INVALID_PROXY, BODY_TOO_LARGE, BODY_TOO_SMALL,
    CONTENT_MISMATCH, HASH_MISMATCH, CONTENT_TYPE, JSON_ASSERT, REDIRECT_LOOP,
    REDIRECT_TOO_MANY, READ_TIMEOUT,
})


class ProbeError(ValueError):
    """Configuration failure with a stable code and an actionable message."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message

    def __str__(self):
        return f'{self.code}: {self.message}'


# --------------------------------------------------------------------------
# clock, requests and outcomes
# --------------------------------------------------------------------------


class Clock:
    """Time source seam; the default is the system monotonic clock."""

    def monotonic(self) -> float:  # pragma: no cover - interface
        raise NotImplementedError

    def time(self) -> float:  # pragma: no cover - interface
        raise NotImplementedError


@dataclass
class SystemClock(Clock):
    def monotonic(self) -> float:
        return time.perf_counter()

    def time(self) -> float:
        return time.time()


@dataclass(frozen=True)
class ProbeRequest:
    """One request the transport must perform through the proxy."""

    url: str
    method: str = 'GET'
    headers: tuple[tuple[str, str], ...] = ()
    body: bytes | None = None
    max_bytes: int = 262_144
    dns_mode: str = 'proxy'
    read_timeout_s: float = 8.0
    connect_timeout_s: float = 4.0
    handshake_timeout_s: float = 6.0
    stage: str = 'target'
    hop: int = 0
    # F20: a reused connection makes the same URL cheaper, so the kind of
    # connection is part of what was measured and travels with the request.
    reuse: bool = False

    @property
    def connection(self) -> str:
        return 'reused' if self.reuse else 'cold'

    def header_map(self) -> dict:
        return dict(self.headers)


@dataclass(frozen=True)
class ProbeResponse:
    """What the transport reports back.  ``code``/``stage`` are set on failure."""

    status: int | None = None
    headers: tuple[tuple[str, str], ...] = ()
    body: bytes = b''
    url: str | None = None
    code: str | None = None
    stage: str | None = None
    connect_ms: float | None = None
    handshake_ms: float | None = None
    ttfb_ms: float | None = None
    transfer_ms: float | None = None
    total_ms: float | None = None

    def header(self, name) -> str | None:
        lowered = name.lower()
        for key, value in self.headers:
            if key.lower() == lowered:
                return value
        return None


@dataclass(frozen=True)
class TargetOutcome:
    """Result of one target: what was asked, what came back, and why it failed."""

    target_id: str
    ok: bool
    code: str | None = None
    stage: str | None = None
    status: int | None = None
    bytes: int = 0
    attempts: int = 1
    url: str = ''
    ttfb_ms: float | None = None
    transfer_ms: float | None = None
    total_ms: float | None = None
    connect_ms: float | None = None
    handshake_ms: float | None = None
    detail: str | None = None
    body_limit: int | None = None
    connection: str = 'cold'

    def to_public(self) -> dict:
        return {'target_id': self.target_id, 'ok': self.ok, 'code': self.code, 'stage': self.stage,
                'status': self.status, 'bytes': self.bytes, 'attempts': self.attempts, 'url': self.url,
                'ttfb_ms': self.ttfb_ms, 'transfer_ms': self.transfer_ms, 'total_ms': self.total_ms,
                'connect_ms': self.connect_ms, 'handshake_ms': self.handshake_ms, 'detail': self.detail,
                'body_limit': self.body_limit, 'connection': self.connection}


@dataclass(frozen=True)
class PlanOutcome:
    """Result of running one plan against one endpoint."""

    endpoint: str
    mode: str
    evidence: str
    ok: bool
    targets: tuple[TargetOutcome, ...] = ()
    code: str | None = None
    stage: str | None = None
    monitoring: bool = False
    requested_mode: str = ''
    base: str | None = None
    started_at: float = 0.0
    finished_at: float = 0.0
    whole_probe_timeout_s: float = 0.0

    @property
    def successes(self) -> int:
        return sum(1 for item in self.targets if item.ok)

    @property
    def bytes(self) -> int:
        return sum(item.bytes for item in self.targets)

    def to_public(self) -> dict:
        return {'endpoint': self.endpoint, 'mode': self.mode, 'evidence': self.evidence, 'ok': self.ok,
                'code': self.code, 'stage': self.stage, 'monitoring': self.monitoring,
                'requested_mode': self.requested_mode or self.mode, 'base': self.base or self.mode,
                'successes': self.successes, 'bytes': self.bytes,
                'duration_ms': round((self.finished_at - self.started_at) * 1000, 2),
                'whole_probe_timeout_s': self.whole_probe_timeout_s,
                'targets': [item.to_public() for item in self.targets]}

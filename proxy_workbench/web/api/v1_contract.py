"""The /v1 configuration, request, response and service contracts and shared cursor format."""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping

from .v1_errors import field_error
from .v1_identity import Principal
from proxy_workbench.base.i18n import tr


API_PREFIX = '/v1'
API_VERSION = '1.0.0'
OPENAPI_FILE = 'openapi.json'
DEFAULT_PORT = 8766
LOOPBACK_HOSTS = ('localhost', '127.0.0.1', '::1')
MAX_PAGE_LIMIT = 1000
MAX_BODY_BYTES = 8 * 1024 * 1024


@dataclass(frozen=True)
class ApiConfig:
    """Network model and bounds.  Loopback is the default and stays the default."""
    host: str = '127.0.0.1'
    port: int = DEFAULT_PORT
    max_body_bytes: int = MAX_BODY_BYTES
    max_limit: int = MAX_PAGE_LIMIT
    max_queue_depth: int = 100
    max_concurrency: int = 16
    max_event_history: int = 1000
    request_timeout_s: float = 60.0               # the deadline handed to the service
    rate_limit: tuple = (240, 60)                  # requests, window seconds
    idempotency_ttl_s: float = 900.0
    idempotency_max_entries: int = 512
    require_idempotency_key: bool = True
    allow_query_token: bool = True                # documented legacy path
    allowed_hosts: tuple = ()                     # empty = loopback Host only
    allowed_origins: tuple = ()                   # Origin accepted from a browser
    cors_origins: tuple = ()                      # subset echoed back in CORS headers
    allowed_bind_hosts: tuple = ()                # non-loopback gateway bind addresses
    allow_remote_bind: bool = False
    tls_cert: str | None = None
    tls_key: str | None = None
    sse_reverify_s: float = 15.0

    @property
    def loopback_only(self):
        return not self.allow_remote_bind


class Service:
    """The shared service layer.  One ``invoke`` per API operation."""

    REQUIRED = ('invoke', 'queue_state')

    def invoke(self, operation, call):  # pragma: no cover - interface
        raise NotImplementedError

    def queue_state(self):  # pragma: no cover - interface
        raise NotImplementedError


def require_object(obj, required, label):
    missing = [name for name in required if not callable(getattr(obj, name, None))]
    if missing:
        raise TypeError(f'{label} is missing: {", ".join(missing)}')


# --------------------------------------------------------------------------
# cursors: one scheme for pagination and for events
# --------------------------------------------------------------------------

def digest_of(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     default=str).encode('utf-8')).hexdigest()


def encode_cursor(stream_id, seq, digest=None):
    raw = json.dumps({'s': stream_id, 'n': int(seq), 'd': (digest or '')[:16]},
                     sort_keys=True, separators=(',', ':')).encode('utf-8')
    return base64.urlsafe_b64encode(raw).decode('ascii').rstrip('=')


def decode_cursor(cursor):
    try:
        padded = cursor + '=' * (-len(cursor) % 4)
        data = json.loads(base64.b64decode(padded.encode('ascii'), altchars=b'-_',
                                             validate=True).decode('utf-8'))
        return str(data['s']), int(data['n']), str(data.get('d') or '')
    except (ValueError, TypeError, KeyError, UnicodeError, binascii.Error) as exc:
        raise field_error('cursor', tr('нечитаемый курсор', 'unreadable cursor'),
                          action=tr('начните выдачу заново', 'restart the listing')) from exc


@dataclass(frozen=True)
class Request:
    method: str
    path: str
    query: str = ''
    headers: Mapping[str, str] = field(default_factory=dict)
    body: bytes = b''
    client_host: str = '127.0.0.1'
    wait_cancelled: Any = field(default=None, repr=False, compare=False)

    def header(self, name, default=None):
        lowered = name.lower()
        for key, value in self.headers.items():
            if key.lower() == lowered:
                return value
        return default


@dataclass(frozen=True)
class Response:
    status: int
    body: bytes = b''
    content_type: str = 'application/json; charset=utf-8'
    headers: tuple = ()
    stream: Any = None

    @property
    def status_code(self):
        return self.status

    def json(self):
        return json.loads(self.body.decode('utf-8'))

    @property
    def text(self):
        return self.body.decode('utf-8', 'replace')


@dataclass(frozen=True)
class Call:
    """What the service layer receives for one operation."""
    operation: str
    principal: Principal
    params: Mapping[str, str] = field(default_factory=dict)
    query: Mapping[str, Any] = field(default_factory=dict)
    body: Mapping[str, Any] = field(default_factory=dict)
    idempotency_key: str | None = None
    expected_revision: int | None = None
    deadline_s: float | None = None
    path: str = ''
    method: str = 'GET'


@dataclass(frozen=True)
class DesktopBatchCall(Call):
    """Local owner selection. Public API requests never construct this type."""
    snapshots: Mapping[str, tuple[str, int, float]] = field(default_factory=dict)

    def current(self, store, job):
        return self.snapshots.get(job.id) == (job.state, store.last_seq(job.id), job.created_at)


def _can_validate_page(principal):
    return type(principal) is Principal and principal.kind in ('api_key', 'subscription', 'legacy')


@dataclass(frozen=True)
class _MatchCall(Call):
    offered: str = ''


class MatchRead(dict):
    """An authenticated private selection or the validated tag alone."""

    def __init__(self, data, tag, *, recheck_at=0):
        super().__init__(data or {})
        self.recheck_at = recheck_at  # monotonic, only for an active private job's 304
        self.tag = tag
        self.not_modified = data is None


class _ConditionalResultsCall(Call):
    """Only the HTTP response writer may defer copying a page until an ETag miss."""


class _ProgressCall(Call):
    """The HTTP writer may defer the job query until validation fails."""


@dataclass(frozen=True)
class ProgressRead:
    """A database version and a request-local reader for a progress poll."""
    version: tuple
    read: Callable[[], dict]


class ResultPage(dict):
    """A verified page version and, for conditional reads, a request-local copier."""

    def __init__(self, page, version, copy_items=None):
        super().__init__(page)
        self.version = version
        self.copy_items = copy_items

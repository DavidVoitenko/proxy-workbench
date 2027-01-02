"""Versioned public control API ``/v1``.

This module owns the HTTP contract of the control API and nothing else: the
versioned prefix, the route table, authentication, permissions, resource
scopes, validation, limits, idempotency, cursors, the event stream and the
OpenAPI artifact.  It owns no database, no worker and no second copy of the
domain logic.  Both dependencies are injected:

* ``keys``    -- a key store (see :class:`KeyStore`), implemented by
  ``proxy_workbench.web.api.keys``; the secret is hashed there and never kept here.
* ``service`` -- the shared service layer used by CLI and GUI as well,
  reached through :class:`Service`; one ``invoke`` call is one operation.

Requirements: F29 (API and key manager surface), F18 (one management layer),
F07 (no silently ignored parameter), R03, R12, R17, R18.

One complete flow, as a client sees it::

    POST /v1/keys                       -> create a scoped key, secret shown once
    POST /v1/collections                -> {"name": "mine", "kind": "own"}
    POST /v1/collections/c1/imports     -> 202, job id, one collection only
    POST /v1/checks/check               -> 202, job id, scope fixed at submit
    GET  /v1/jobs/{job}/events          -> text/event-stream, resume with the last id:
    GET  /v1/results?sort=quality       -> fresh results, opaque cursor
    POST /v1/exports                    -> 202, artifact of the selected scope
    GET  /v1/exports/{id}/download/name -> bytes of that artifact
    POST /v1/keys/{id}/revoke           -> the key stops working at once

Every mutation carries ``Idempotency-Key``; every change of a revisioned object
carries ``If-Match``; every answer is a JSON object or a documented ``E_*`` error
with a recovery action.  The packaged OpenAPI artifact is
:func:`openapi_path`, generated from :func:`openapi_document`.
"""
from __future__ import annotations

import json
import re
import threading
import time
from collections import OrderedDict
from dataclasses import replace
from pathlib import Path
from urllib.parse import parse_qs

from . import keys as apikeys
from proxy_workbench.base.auth_backoff import AuthBackoff
from proxy_workbench.base.branding import PRODUCT_NAME, PRODUCT_VERSION as PRODUCT_VERSION, PROJECT_URL
from proxy_workbench.base.i18n import tr

# Keep /v1 contracts and helper names available from their original module.
from .v1_contract import (
    API_PREFIX,
    API_VERSION,
    OPENAPI_FILE,
    DEFAULT_PORT,
    LOOPBACK_HOSTS as LOOPBACK_HOSTS,
    MAX_PAGE_LIMIT,
    MAX_BODY_BYTES,
    ApiConfig,
    Service,
    require_object,
    digest_of,
    encode_cursor as encode_cursor,
    decode_cursor,
    Request as Request,
    Response as Response,
    Call,
    DesktopBatchCall as DesktopBatchCall,
    _can_validate_page,
    _MatchCall,
    MatchRead,
    _ConditionalResultsCall,
    _ProgressCall,
    ProgressRead,
    ResultPage as ResultPage,
)
from .v1_errors import (
    ERROR_DOMAIN_STATUS as ERROR_DOMAIN_STATUS,
    CODE_STATUS as CODE_STATUS,
    MESSAGES,
    STATUS_ERROR_CODE as STATUS_ERROR_CODE,
    DOMAIN_STATUS as DOMAIN_STATUS,
    default_status as default_status,
    ApiError,
    _LoginPaused,
    field_error,
    _domain_refusal,
)
from .v1_events import (
    EventHistory,
    EventStream as EventStream,
    EventStreamMixin,
)
from .v1_http import (
    ControlHTTPMixin,
    ControlHTTPServer as ControlHTTPServer,
    host_header_name as host_header_name,
    is_loopback_host,
)
from .v1_identity import (
    READ_PERMISSIONS,
    PERMISSIONS,
    SUBSCRIPTION_PERMISSIONS as SUBSCRIPTION_PERMISSIONS,
    LEGACY_READ_PERMISSIONS,
    Principal as Principal,
    require_permission,
    require_scope,
    require_saved_matches,
    KeyStore,
    ApiKeyStore as ApiKeyStore,
    KEY_METHODS,
    SUBSCRIPTION_PURPOSE as SUBSCRIPTION_PURPOSE,
    KeyOperationsMixin,
)
from .v1_limits import (
    RateLimiter,
    ConcurrencyLimiter,
    KeyQuota,
    IdempotencyStore,
)
from .v1_responses import (
    REDACTED_FIELDS as REDACTED_FIELDS,
    FILE_CHARS as FILE_CHARS,
    _JSON_SCALAR_TYPES as _JSON_SCALAR_TYPES,
    SCOPE_ENVELOPES as SCOPE_ENVELOPES,
    _redact as _redact,
    _redact_fields as _redact_fields,
    _names_out_of_scope as _names_out_of_scope,
    _redact_file as _redact_file,
    _guard_scope,
    ResponseMixin,
)
from .v1_routes import (
    Route as Route,
    error_response as error_response,
    ROUTES,
)
from .v1_validation import (
    ID_PATTERN,
    Field as Field,
    TRUE_VALUES as TRUE_VALUES,
    FALSE_VALUES as FALSE_VALUES,
    _validate_scalar as _validate_scalar,
    validate_object,
    parse_query_fields,
    PAGE_QUERY as PAGE_QUERY,
    SOURCE_QUERY as SOURCE_QUERY,
    COLLECTION_FIELD as COLLECTION_FIELD,
    BATCH_ACTIONS as BATCH_ACTIONS,
    BATCH_LIMIT as BATCH_LIMIT,
    DIGEST_LIMIT,
    PROGRESS_WAIT_MAX as PROGRESS_WAIT_MAX,
    JOB_BATCH_BODY as JOB_BATCH_BODY,
    progress_ids,
    validate_job_batch,
    canon_sorts as canon_sorts,
    canon_protocols as canon_protocols,
    sort_fields as sort_fields,
    STABLE_ONLY as STABLE_ONLY,
    STABILITY_GRANT as STABILITY_GRANT,
    MATCH_GROUP_LIMIT as MATCH_GROUP_LIMIT,
    MATCH_TOTAL_LIMIT as MATCH_TOTAL_LIMIT,
    MATCH_PROFILE as MATCH_PROFILE,
    MATCH_FILTERS as MATCH_FILTERS,
    MATCH_BATCH_BODY as MATCH_BATCH_BODY,
    validate_match_batch,
    CHECK_LIMITS as CHECK_LIMITS,
    CHECK_BODY as CHECK_BODY,
    CHECK_SEARCH_BODY as CHECK_SEARCH_BODY,
    CHECK_REUSE_BODY as CHECK_REUSE_BODY,
    RUN_BODY as RUN_BODY,
    PRIVATE_PLAN_BODY as PRIVATE_PLAN_BODY,
    COHORT_FIELDS as COHORT_FIELDS,
    COMPARE_BODY as COMPARE_BODY,
    KEY_BODY as KEY_BODY,
    SUBSCRIPTION_BODY as SUBSCRIPTION_BODY,
)

# Additional historical imports exposed by this module.
import base64 as base64
import binascii as binascii
import hashlib as hashlib
import math as math
import select as select
import ssl as ssl
from collections import deque as deque
from contextlib import contextmanager as contextmanager
from dataclasses import dataclass as dataclass, field as field
from http.server import BaseHTTPRequestHandler as BaseHTTPRequestHandler
from typing import Any as Any, Callable as Callable, Iterable as Iterable, Mapping as Mapping
from urllib.parse import urlsplit as urlsplit

from proxy_workbench.base.local_network import LocalHTTPServer as LocalHTTPServer


# A normal pools.read grant also supports reservations. A team guest
# may only read the explicitly named resources and the published list.
TEAM_GUEST_OPERATIONS = frozenset({
    'collections.list', 'collections.get', 'collections.members',
    'pools.list', 'pools.get', 'pools.members', 'pools.status',
    'results.list', 'results.random', 'results.top',
})


def _check_route_table():
    """Invariants that must hold before a single request is served."""
    seen = set()
    for route in ROUTES:
        if not route.path.startswith(API_PREFIX + '/'):
            raise AssertionError(f'{route.path} is outside {API_PREFIX}')
        if route.permission is not None and route.permission not in PERMISSIONS:
            raise AssertionError(f'{route.operation}: unknown permission {route.permission}')
        if route.method == 'GET' and (route.mutating or route.async_job):
            raise AssertionError(f'{route.operation}: a GET must not mutate or start a job')
        if route.sse and route.method != 'GET':
            raise AssertionError(f'{route.operation}: an event stream is a GET')
        if (route.method, route.path) in seen:
            raise AssertionError(f'duplicate route {route.method} {route.path}')
        seen.add((route.method, route.path))
        if route.scope and route.scope[0][0] not in ('collection', 'pool'):
            raise AssertionError(f'{route.operation}: unknown scope kind')


_check_route_table()


def _path_params(route, wanted):
    """Path parameters of a route, or None when the path does not match at all."""
    parts = route.path[len(API_PREFIX):].strip('/').split('/')
    if len(parts) != len(wanted):
        return None
    params = {}
    for spec, value in zip(parts, wanted):
        if spec.startswith('{'):
            if not ID_PATTERN.match(value):
                return None
            params[spec[1:-1]] = value
        elif spec != value:
            return None
    return params


def match_route(method, path):
    """Exact method and path, or (None, {}).  Static segments win over parameters."""
    if not path.startswith(API_PREFIX):
        return None, {}
    wanted = path[len(API_PREFIX):].strip('/').split('/')
    for route in ROUTES:
        if route.method != method:
            continue
        params = _path_params(route, wanted)
        if params is not None:
            return route, params
    return None, {}


def allowed_methods(path):
    """Methods a path accepts, for the Allow header of a 405."""
    if not path.startswith(API_PREFIX):
        return []
    wanted = path[len(API_PREFIX):].strip('/').split('/')
    return sorted({route.method for route in ROUTES if _path_params(route, wanted) is not None})


class ApiV1(ControlHTTPMixin, KeyOperationsMixin, ResponseMixin, EventStreamMixin):
    """Transport independent core of the control API.

    :meth:`handle` is the whole request pipeline; :meth:`make_server` only adds
    an HTTP server around it, so the same behaviour is testable over a socket
    and without one.
    """

    def __init__(self, service, keys, config=None, clock=None):
        require_object(service, Service.REQUIRED, 'service')
        require_object(keys, KeyStore.REQUIRED, 'keys')
        self.config = config or ApiConfig()
        self.clock = clock or time.time
        self._check_config()
        self.service = service
        self.keys = keys
        self.rate = RateLimiter(self.clock)
        self._page_tags = OrderedDict()
        self._page_lock = threading.Lock()
        self.auth_backoff = AuthBackoff('API', clock=clock or time.monotonic)
        self.slots = ConcurrencyLimiter(self.config.max_concurrency)
        # Keep capacity available for pause, cancel and ordinary status calls.
        self._progress_waits = ConcurrencyLimiter(min(8, self.config.max_concurrency // 2))
        self.key_quota = KeyQuota(self.clock)
        self.idempotency = IdempotencyStore(self.config.idempotency_ttl_s,
                                            self.config.idempotency_max_entries, self.clock)
        self.history = EventHistory(self.config.max_event_history)
        self.legacy_deprecations = 0
        self.stats = {'requests': 0, 'denied': 0, 'rate_limited': 0, 'jobs_submitted': 0}

    # -- public API ---------------------------------------------------------

    def handle(self, request):
        """Answer one request.  Returns a :class:`Response`; never raises ApiError."""
        self.stats['requests'] += 1
        try:
            # An authenticated read may need a second live authorization
            # before returning the response. Never reuse work across calls.
            with apikeys.request_verification():
                return self._handle(request)
        except ApiError as exc:
            if exc.status in (401, 403, 429):
                self.stats['denied'] += 1
                # The start of a cooldown is logged once. Rejected traffic
                # must not trigger another verification or a database write.
                if not isinstance(exc, _LoginPaused):
                    self._audit_denial(request, exc)
            if exc.code == 'E_AUTH_RATE_LIMITED':
                self.stats['rate_limited'] += 1
            return self._error(request, exc)

    def openapi(self):
        """The document generated from the single description of the routes."""
        return openapi_document()

    # -- pipeline -----------------------------------------------------------

    def _handle(self, request):
        method = 'GET' if request.method == 'HEAD' else request.method
        self._check_network(request)
        if method == 'OPTIONS':
            return self._preflight(request)
        if not request.path.startswith(API_PREFIX):
            raise ApiError('E_STATE_NOT_FOUND', status=404, details={'path': request.path},
                           action=tr('версионированный API живёт под /v1',
                                     'the versioned API lives under /v1'))
        route, params = match_route(method, request.path)
        if route is None:
            raise self._method_error(method, request.path)
        if len(request.body) > self.config.max_body_bytes:
            raise ApiError('E_LIMIT_BODY', status=413,
                           details={'max_body_bytes': self.config.max_body_bytes,
                                    'body_bytes': len(request.body)},
                           action=tr('разбейте запрос на части', 'split the request'))
        with self.auth_backoff.verification(request.client_host):
            retry = self.auth_backoff.retry_after(request.client_host)
            if retry:
                raise _LoginPaused(retry)
            try:
                principal, legacy_used = self._authenticate(request, route)
            except ApiError as exc:
                if exc.status == 401:
                    self.auth_backoff.failed(request.client_host)
                raise
        if legacy_used:
            self.legacy_deprecations += 1
        self._rate_check(principal, request, route)
        if route.permission is not None:
            require_permission(principal, route.permission, self.clock())
        for kind, source in route.scope:
            require_scope(principal, kind, params.get(source))
        idem_key = request.header('Idempotency-Key') if route.mutating else None
        if idem_key is not None and (not idem_key.strip() or len(idem_key) > 128):
            raise field_error('Idempotency-Key', tr('ожидается непустой ключ до 128 символов',
                                                    'a nonempty key of at most 128 characters is expected'))
        if route.mutating and not idem_key and (self.config.require_idempotency_key or route.operation in (
                'jobs.batch', 'jobs.resume_region', 'jobs.outage_retry')):
            raise field_error('Idempotency-Key', tr('обязателен для изменяющих запросов',
                                                    'required for mutations'),
                              action=tr('повторите запрос с тем же ключом после сбоя',
                                        'repeat the request with the same key after a failure'))
        if route.sse:
            return self._stream(request, route, params, principal)
        if idem_key:
            bucket = (principal.key_id if principal else 'anonymous', request.method,
                      request.path)
            with self.idempotency.serialized(bucket, idem_key):
                return self._invoke(request, route, params, principal, idem_key)
        return self._invoke(request, route, params, principal, idem_key)

    def _method_error(self, method, path):
        allowed = allowed_methods(path)
        if not allowed:
            return ApiError('E_STATE_NOT_FOUND', status=404, details={'path': path})
        return ApiError('E_VALIDATION_METHOD', status=405,
                        details={'method': method, 'allowed': allowed},
                        allow=','.join(allowed))

    def _authenticate(self, request, route):
        """Keys travel in a header.  A query token stays a deprecated read path."""
        secret = ''
        header = request.header('Authorization') or ''
        if header:
            scheme, _, value = header.partition(' ')
            if scheme.lower() != 'bearer' or not value.strip():
                raise ApiError('E_AUTH_INVALID',
                               action=tr('используйте Authorization: Bearer <key>',
                                         'use Authorization: Bearer <key>'))
            secret = value.strip()
        legacy_used = False
        legacy_allowed = route.legacy_token and self.config.allow_query_token
        if not secret and legacy_allowed:
            supplied = (parse_qs(request.query).get('token') or [''])[-1]
            if supplied:
                secret = supplied
                legacy_used = True
        if not secret:
            if route.anonymous and self.config.loopback_only:
                return None, False
            if route.anonymous:
                raise ApiError('E_AUTH_MISSING', action=tr(
                    'на сетевом bind даже /v1/version требует ключа',
                    'on a network bind even /v1/version needs a key'))
            raise ApiError('E_AUTH_MISSING')
        principal = self.keys.verify(secret)
        if principal is None:
            raise ApiError('E_AUTH_INVALID', status=401)
        principal.check_time(self.clock())
        if principal.kind == 'team_guest' and (
                legacy_used or route.method != 'GET' or route.mutating
                or route.operation not in TEAM_GUEST_OPERATIONS):
            raise ApiError('E_AUTH_PERMISSION', status=403, details={'kind': 'team_guest'})
        if not route.anonymous:
            self._check_identity(principal, route)
        return principal, legacy_used

    def _check_identity(self, principal, route):
        """A narrow identity is refused by the kind of operation, not by name."""
        if principal.kind == 'subscription' and (route.mutating or
                                                  route.permission not in READ_PERMISSIONS):
            raise ApiError('E_AUTH_PERMISSION', status=403, details={'kind': 'subscription'},
                           action=tr('секрет подписки только читает результаты',
                                     'a subscription secret only reads results'))
        if principal.kind == 'legacy' and (
                route.mutating or route.permission not in LEGACY_READ_PERMISSIONS):
            raise ApiError('E_AUTH_PERMISSION', status=403, details={'kind': 'legacy'},
                           action=tr('legacy-токен остаётся read-only',
                                     'the legacy token stays read-only'))

    def _rate_check(self, principal, request, route):
        limit, window = self.config.rate_limit
        bucket = f"client:{request.client_host}"
        if principal is not None:
            if principal.rate_limit:
                limit, window = principal.rate_limit
            bucket = principal.key_id
        self.rate.check(f'{bucket}:{route.permission or "anonymous"}', limit, window)

    def _require_local_input(self, request):
        if not self.config.loopback_only or not is_loopback_host(request.client_host):
            raise ApiError('E_AUTH_PERMISSION', status=403)

    def _invoke(self, request, route, params, principal, idem_key):
        extra_headers = ()
        if route.legacy_token and self.config.allow_query_token and \
                (parse_qs(request.query).get('token') or [''])[-1]:
            extra_headers = (('Deprecation', 'true'),
                             ('Warning', '299 - "a token in the query string is deprecated; '
                                         'send Authorization: Bearer instead"'))
        digest = digest_of({'path': request.path, 'query': request.query,
                            'body': request.body.decode('utf-8', 'replace')})
        bucket = (principal.key_id if principal else 'anonymous', request.method, request.path)
        # Durable control receipts require current grants and scope on every replay.
        cache_receipt = idem_key and route.operation not in ('jobs.batch', 'jobs.resume_region', 'jobs.outage_retry')
        outage = route.operation in ('jobs.outage_retry_plan', 'jobs.outage_retry')
        if outage:
            self._require_local_input(request)
            extra_headers += (('Cache-Control', 'no-store'),)
        if cache_receipt:
            cached = self.idempotency.get(bucket, idem_key, digest)
            if cached is not None:
                if route.operation in ('jobs.pause', 'jobs.resume', 'jobs.cancel', 'jobs.retry'):
                    _guard_scope(principal, cached.json())
                if route.operation in ('checks.run', 'imports.commit'):
                    # The same key may now be restricted to another collection.
                    receipt = cached.json()
                    _guard_scope(principal, receipt)
                    if receipt.get('stage_for_run') or receipt.get('inputs_total'):
                        self._require_local_input(request)
                        from proxy_workbench.proxies.jobs import run_inputs
                        run_inputs.authorize(principal, self.clock())
                    if receipt.get('plan_confirmed') is True:
                        require_permission(principal, 'read.results', self.clock())
                        if 'advance_from' in receipt:
                            require_permission(principal, 'jobs.read', self.clock())
                        if principal.kind != 'api_key':
                            raise ApiError('E_AUTH_PERMISSION', status=403)
                return cached
        body = self._parse_body(request, route)
        if body.get('stage_for_run') or 'local_input_ids' in body:
            self._require_local_input(request)
        query = self._parse_query(route, request)
        if query.get('digest') and principal.kind != 'api_key':
            raise ApiError('E_AUTH_PERMISSION', status=403)
        if query.get('recovery') or query.get('digest'):
            extra_headers += (('Cache-Control', 'no-store'),)
        self._check_field_scope(route, principal, params, body, query)
        self._check_sensitive(route, principal, body, query)
        self._apply_guard(route, body)
        expected = self._expected_revision(request, body, route)
        call_type = Call
        options = {}
        job_matches = route.operation in ('jobs.get', 'jobs.progress') and query.get('matches') and not query.get('eta')
        if outage:
            from . import outage_retry as api_outage_retry
            call_type = api_outage_retry.LocalCall
            options['max_queue_depth'] = self.config.max_queue_depth
        elif (route.operation == 'collections.matches' or job_matches) and _can_validate_page(principal):
            call_type = _MatchCall
            options['offered'] = (request.header('If-None-Match') or '').strip()
        elif (route.operation == 'results.list' and request.header('If-None-Match')
                and _can_validate_page(principal)):
            call_type = _ConditionalResultsCall
        elif ((route.operation == 'jobs.progress' and not job_matches and not query.get('digest')) or
              (route.operation == 'jobs.get' and query.get('progress') and not query.get('matches'))):
            # Private match validity depends on the clock as well as commits.
            if _can_validate_page(principal):
                call_type = _ProgressCall
        call = call_type(operation=route.operation, principal=principal, params=params,
                         query=query, body=body, idempotency_key=idem_key,
                         expected_revision=expected, deadline_s=self.config.request_timeout_s,
                         path=request.path, method=request.method, **options)
        self.slots.acquire()
        # The key's own slot is taken after the server-wide one and released in
        # the same `finally`, so a refusal by either limiter cannot leak the
        # other: `key_slot` is only bound once both have answered.
        key_slot = None
        try:
            key_slot = self.key_quota.acquire(principal)
            # The outage receipt must be recoverable even while the queue is full.
            # The handler checks admission under the queue lock on a fresh submit.
            if route.async_job and not outage:
                self._check_queue()
            if (route.operation in ('jobs.progress', 'jobs.get') and request.method == 'GET'
                    and query.get('wait_s') and request.header('If-None-Match')):
                return self._wait_progress(request, route, call, extra_headers)
            result = self._key_call(route, call, principal) \
                if route.operation in KEY_METHODS else self.service.invoke(route.operation, call)
            if route.operation == 'jobs.resume_plan' or outage:
                latest = self._check_job_grants(request, route, principal, private=False)
                if latest.permissions != principal.permissions or latest.expires_at != principal.expires_at:
                    raise ApiError('E_AUTH_PERMISSION', status=403)
            if query.get('recovery'):
                self._check_job_grants(request, route, principal, private=False)
            if (route.operation in ('jobs.get', 'jobs.progress') and (query.get('matches') or query.get('digest'))
                    or query.get('stable_only') and route.operation != 'collections.matches'):
                # Both a scan and a wait for another reader can outlive the
                # grants checked at entry. Verify this request's secret again.
                self._check_job_grants(request, route, principal)
            if route.operation in ('collections.matches', 'collections.matches_batch'):
                # A private ranking may have waited for another request. A
                # rotated secret or reduced scope must not receive those rows.
                latest, _ = self._authenticate(request, route)
                if latest.key_id != principal.key_id or latest.kind != 'api_key':
                    raise ApiError('E_AUTH_INVALID', status=401)
                require_saved_matches(latest, params['id'], self.clock())
                if (query.get('stable_only') or any(g.get('stable_only') for g in body.get('groups', ()))) and (
                        latest.collections, latest.pools) != (principal.collections, principal.pools):
                    raise ApiError('E_AUTH_PERMISSION', status=403)
            if type(result) is ProgressRead:
                # A miss still needs its read inside both concurrency limits.
                return self._response(route, request, result, principal, extra_headers, query)
        except ApiError as exc:
            self._audit(route, request, params, principal, 'error', exc.code, body)
            raise
        except Exception as exc:
            refusal = _domain_refusal(exc)
            if refusal is not None:
                self._audit(route, request, params, principal, 'error', refusal.code, body)
                raise refusal from exc
            self._audit(route, request, params, principal, 'error', 'E_SERVICE_UNAVAILABLE', body)
            raise ApiError('E_SERVICE_UNAVAILABLE',
                           status=503 if isinstance(exc, NotImplementedError) else 500,
                           details={'reason': type(exc).__name__},
                           action=tr('операция не подключена к сервисному слою',
                                     'the operation is not wired to the service layer')) from exc
        finally:
            self.key_quota.release(key_slot)
            self.slots.release()
        response = self._response(route, request, result, principal, extra_headers, query)
        if cache_receipt:
            # Never keep an answer that carries a secret shown once.  `Response`
            # is frozen and its `body` is already serialized bytes, so the
            # `OneShotBody` marker the service returned is gone by now; the
            # cache is the second and last place the value can be taken out.
            # Storing the untouched response here is what let a replay of the
            # same `POST /v1/keys` hand the full `pwk_...` secret out a second
            # time, long after the one moment the shared contract allows it.
            self.idempotency.put(bucket, idem_key, digest,
                                 apikeys.without_one_shot_response(response))
        if outage and isinstance(result, api_outage_retry.Replay):
            # As for a cache hit, the first submission owns the audit entry.
            return response
        self._audit(route, request, params, principal, 'ok', None, body)
        if route.async_job:
            self.stats['jobs_submitted'] += 1
        return response

    def _check_job_grants(self, request, route, original, *, same_scope=True, private=True):
        latest, _ = self._authenticate(request, route)
        require_permission(latest, route.permission, self.clock())
        if latest.key_id != original.key_id:
            raise ApiError('E_AUTH_INVALID', status=401)
        if private:
            for permission in ('read.results', 'read.results.detail'):
                require_permission(latest, permission, self.clock())
        if same_scope and (latest.kind, latest.collections, latest.pools) != (
                original.kind, original.collections, original.pools):
            raise ApiError('E_AUTH_PERMISSION', status=403)
        return latest

    def _wait_progress(self, request, route, call, headers):
        """One bounded conditional GET. Every snapshot owns a short read transaction."""
        deadline = time.monotonic() + min(call.query['wait_s'], self.config.request_timeout_s)
        stamp = getattr(self.service, 'progress_stamp', None)
        private = bool(call.query.get('matches'))

        def snapshot():
            result = self.service.invoke(route.operation, call)
            response = self._response(route, request, result, call.principal, headers, call.query)
            if call.query.get('recovery'):
                # A cooldown may expire with no change to the database.
                self._check_job_grants(request, route, call.principal, private=False)
                return response, time.monotonic() + 1
            if not private:
                return response, time.monotonic() + 4
            # A matching tag knows the first expiry even without a DB commit.
            # An untagged answer or a terminal job must never hold a wait slot.
            recheck = result.recheck_at if type(result) is MatchRead else 0
            now = time.monotonic()
            for limit in (call.principal.expires_at, call.principal.revoked_at):
                if limit is not None:
                    recheck = min(recheck, now + (limit - self.clock()))
            return response, min(recheck, now + 1)

        def checked(response):
            # A read may outlive its grants. Discard these bytes if access
            # changed mid-read, including on an initial private ETag miss.
            self._check_job_grants(request, route, call.principal, private=private)
            return response

        # Sample before reading to avoid sleeping through a commit made
        # between the first SELECT and the beginning of the wait.
        previous = stamp() if stamp else None
        response, recheck = snapshot()
        if response.status != 304 or self.config.max_concurrency < 2 or not recheck:
            return checked(response) if private else response
        self._progress_waits.acquire()
        try:
            delay = .25 if private else .5
            while True:
                now = time.monotonic()
                seconds = min(delay, max(0, min(recheck, deadline) - now))
                if request.wait_cancelled is None:
                    time.sleep(seconds)
                elif request.wait_cancelled(seconds):
                    raise ApiError('E_SERVICE_UNAVAILABLE', status=503)
                if not private:
                    delay = min(2, delay * 2)
                current = stamp() if stamp else None
                now = time.monotonic()
                if current is not None and current == previous and now < min(recheck, deadline):
                    continue
                previous = current
                # Never reuse the first caller's collection or pool grants.
                latest = self._check_job_grants(request, route, call.principal, same_scope=False, private=private)
                call = replace(call, principal=latest)
                response, recheck = snapshot()
                if response.status != 304:
                    return checked(response)
                if not recheck or time.monotonic() >= deadline:
                    return checked(response) if private else response
        finally:
            self._progress_waits.release()

    def _check_queue(self):
        state = self.service.queue_state()
        if not isinstance(state, dict):
            raise ApiError('E_SERVICE_UNAVAILABLE', status=503,
                           details={'reason': 'queue_state is not an object'})
        depth = int(state.get('depth') or 0)
        capacity = state.get('capacity')
        if depth >= self.config.max_queue_depth or (capacity is not None and depth >= int(capacity)):
            raise ApiError('E_LIMIT_QUEUE', status=429, retry_after=5,
                           details={'depth': depth, 'max_queue_depth': self.config.max_queue_depth,
                                    'capacity': capacity},
                           action=tr('дождитесь завершения заданий', 'wait for jobs to finish'))

    def _parse_body(self, request, route):
        if not request.body:
            return validate_object(route.body, {})
        content_type = (request.header('Content-Type') or '').split(';')[0].strip()
        if content_type and content_type != 'application/json':
            raise ApiError('E_VALIDATION_SCHEMA', details={'content_type': content_type},
                           action=tr('тело должно быть application/json',
                                     'the body must be application/json'))
        try:
            if route.operation in ('jobs.batch', 'checks.plan', 'checks.run', 'imports.preview', 'imports.commit',
                                   'collections.matches_batch', 'jobs.resume_region', 'jobs.outage_retry'):
                from proxy_workbench.base.route_policy import unique_fields
                data = json.loads(request.body.decode('utf-8'), object_pairs_hook=unique_fields)
                if route.operation == 'collections.matches_batch':
                    return validate_match_batch(data)
                return validate_job_batch(data) if route.operation == 'jobs.batch' else validate_object(route.body, data)
            data = json.loads(request.body.decode('utf-8'))
        except (ValueError, RecursionError) as exc:
            raise ApiError('E_VALIDATION_SCHEMA', details={'reason': 'invalid json'}) from exc
        return validate_object(route.body, data)

    def _parse_query(self, route, request):
        extra = ('token',) if route.legacy_token else ()
        query = parse_query_fields(route.query, request.query, extra=extra)
        query.pop('token', None)
        if 'stable_only' in query or 'count' in query:
            values = parse_qs(request.query, keep_blank_values=True)
            for name in ('stable_only', 'count'):
                if len(values.get(name, ())) > 1:
                    raise field_error(name, 'supply at most once')
        if route.operation in ('results.top', 'results.random'):
            if 'count' not in query:
                default = next(f.default for f in route.query if f.name == 'count')
                query['count'] = min(default, self.config.max_limit)
            if not 1 <= query['count'] <= self.config.max_limit:
                raise field_error('count', f'<= {self.config.max_limit}')
        if route.operation in ('jobs.get', 'jobs.progress'):
            selection = ('sort', 'max_latency_ms', 'min_valid_seconds', 'match_limit', 'until_unique', 'min_per_job',
                         'intersection_want', 'stable_only')
            values = parse_qs(request.query, keep_blank_values=True)
            options = {'digest', 'ids'} if route.operation == 'jobs.progress' else {'digest'}
            path_fields = {'path_service', 'path_limit', 'path_cursor'}
            if 'recurrence' in query:
                if not query.get('digest') or query.keys() & path_fields or len(values['recurrence']) != 1:
                    raise field_error('recurrence', 'use once with digest=true and without path selection')
                options.add('recurrence')
            if query.keys() & path_fields:
                if (route.operation != 'jobs.get' or not query.get('digest') or 'path_service' not in query
                        or any(len(values.get(name, ())) > 1 for name in path_fields)):
                    raise field_error('path_service', 'use digest=true and one service number on a single job')
                options.update(path_fields)
                maximum = min(self.config.max_limit, 100)
                if query.setdefault('path_limit', maximum) > maximum:
                    raise field_error('path_limit', f'<= {maximum}')
                if 'path_cursor' in query:
                    cursor = query['path_cursor']
                    try:
                        stream, offset, _ = decode_cursor(cursor)
                    except (ApiError, OverflowError):
                        raise field_error('path_cursor', 'invalid page cursor') from None
                    if (not re.fullmatch(r'paths:[0-9a-f]{64}', stream) or not 1 <= offset < 500
                            or cursor != encode_cursor(stream, offset)):
                        raise field_error('path_cursor', 'invalid page cursor')
            if len(values.get('digest', ())) > 1 or query.get('digest') and query.keys() - options:
                raise field_error('digest', 'request the HTTPS digest separately')
            allowed = {'recovery'} if route.operation == 'jobs.get' else {'recovery', 'ids', 'wait_s'}
            if len(values.get('recovery', ())) > 1 or query.get('recovery') and query.keys() - allowed:
                raise field_error('recovery', 'request the recovery report separately')
            for name in (*selection, 'matches'):
                if len(values.get(name, ())) > 1:
                    raise field_error(name, 'supply at most once')
            if query.keys() & set(selection) and not query.get('matches'):
                raise field_error('matches', 'match filters require matches=true')
            if query.get('max_latency_ms') == 0:
                raise field_error('max_latency_ms', 'must be positive')
        if route.operation == 'jobs.progress' or (route.operation == 'jobs.get' and 'wait_s' in query):
            values = parse_qs(request.query, keep_blank_values=True)
            if len(values.get('wait_s', ())) > 1:
                raise field_error('wait_s', 'supply at most one waiting interval')
            if route.operation == 'jobs.progress':
                if len(values.get('eta', ())) > 1:
                    raise field_error('eta', 'supply at most once')
                if query.get('eta') and query.get('matches'):
                    raise field_error('eta', 'incompatible with matches=true')
                if len(values.get('ids', ())) != 1:
                    raise field_error('ids', 'supply exactly one ids parameter')
                count = len(progress_ids(values['ids'][0]))
                if query.get('digest') and count > DIGEST_LIMIT:
                    raise field_error('ids', f'at most {DIGEST_LIMIT} jobs for digest=true')
                target = query.get('until_unique')
                if 'intersection_want' in query:
                    common = query['intersection_want']
                    if not 2 <= count <= MATCH_GROUP_LIMIT:
                        raise field_error('ids', f'expected 2 to {MATCH_GROUP_LIMIT} jobs for intersection_want')
                    if target is not None or 'min_per_job' in query:
                        raise field_error('intersection_want', 'incompatible with until_unique or min_per_job')
                    if common > query.get('match_limit', common) or common * count > MATCH_TOTAL_LIMIT:
                        raise field_error('intersection_want', 'exceeds the individual or combined match limit')
                if target is not None and count * query.get('match_limit', target) < target:
                    raise field_error('until_unique', 'exceeds the combined match limits')
                if 'min_per_job' in query:
                    if target is None:
                        raise field_error('min_per_job', 'requires until_unique')
                    if count * query['min_per_job'] > target:
                        raise field_error('min_per_job', 'combined minima exceed until_unique')
            elif not query.get('matches') or not query.get('progress') or query.get('eta'):
                raise field_error('wait_s', 'requires matches=true and progress=true without eta')
        if 'limit' in query and query['limit'] > self.config.max_limit:
            raise field_error('limit', f'<= {self.config.max_limit}')
        if query.get('cursor'):
            stream_id, seq, bound = decode_cursor(query['cursor'])
            if bound and bound != self.filter_digest(request.path, query):
                raise ApiError('E_CONFLICT_REVISION', status=409,
                               details={'cursor': 'bound to another filter set'},
                               action=tr('\u0444\u0438\u043b\u044c\u0442\u0440 \u0438\u0437\u043c\u0435\u043d\u0438\u043b\u0441\u044f: \u043d\u0430\u0447\u043d\u0438\u0442\u0435 \u0432\u044b\u0434\u0430\u0447\u0443 \u0437\u0430\u043d\u043e\u0432\u043e \u0431\u0435\u0437 \u043a\u0443\u0440\u0441\u043e\u0440\u0430',
                                         'the filter changed: restart the listing without a cursor'))
            query['cursor_stream'] = stream_id
            query['cursor_seq'] = seq
        return query

    def filter_digest(self, path, query):
        """Identity of a listing: the path and the filters, not the page size."""
        return digest_of({'path': path,
                          'filter': {k: v for k, v in query.items()
                                     if k not in ('cursor', 'limit', 'cursor_stream',
                                                  'cursor_seq')}})[:16]

    @staticmethod
    def _check_field_scope(route, principal, params, body, query):
        """The resource scope a route names in its body or query, not its path.

        ``route.scope`` was only ever looked up among the *path* parameters, so
        every entry that names a body field -- ``pool_id`` of the reservation
        routes, of ``gateway.bind`` and of ``schedules.create`` -- was checked
        against ``None`` and passed: a key limited to one pool could lease,
        bind and schedule any other pool.  The path check still runs first,
        before the body is read; this one runs once the body is validated.
        """
        for kind, source in route.scope:
            if source in params:
                continue
            value = body.get(source) if isinstance(body, dict) else None
            if value is None and isinstance(query, dict):
                value = query.get(source)
            if isinstance(value, str) and value:
                require_scope(principal, kind, value)

    def _check_sensitive(self, route, principal, body, query):
        """A sensitive option is a separate permission, never a parameter of convenience."""
        for name, permission in route.sensitive:
            if body.get(name) is True or query.get(name) is True:
                require_permission(principal, permission, self.clock())

    def _apply_guard(self, route, body):
        """Keep one operation inside the bounds of the network model."""
        if route.guard != 'gateway_bind':
            return
        host = body.get('listen_host')
        if host and not is_loopback_host(host) and host not in self.config.allowed_bind_hosts:
            raise field_error('listen_host', tr('адрес привязки не разрешён', 'bind address not allowed'),
                              action=tr('укажите loopback или адрес из allowed_bind_hosts',
                                        'use loopback or an address from allowed_bind_hosts'))

    def _expected_revision(self, request, body, route):
        declared = body.get('revision')
        header = (request.header('If-Match') or '').strip()
        from_header = None
        if header:
            cleaned = header.removeprefix('W/').strip('"')
            tail = re.sub(r'^[A-Za-z]+-', '', cleaned)
            if not re.fullmatch(r'[0-9]{1,18}', tail):
                raise field_error('If-Match', tr('ожидается номер ревизии', 'a revision number'),
                                  action=tr('перечитайте объект и повторите',
                                            'read the object and retry'))
            from_header = int(tail)
        if declared is not None and from_header is not None and int(declared) != from_header:
            raise field_error('revision', tr('расходится с If-Match', 'differs from If-Match'),
                              action=tr('приведите оба значения к одному', 'make both values equal'))
        revision = declared if declared is not None else from_header
        if route.revisioned and revision is None:
            raise field_error('If-Match', tr('обязателен для этого изменения',
                                              'required for this mutation'),
                              action=tr('укажите текущую ревизию объекта',
                                        'supply the current revision of the object'))
        return revision

    def _presented_secret(self, request, route):
        """The secret of a request: a header, or the deprecated query token of a read."""
        header = request.header('Authorization') or ''
        if header:
            scheme, _, value = header.partition(' ')
            if scheme.lower() == 'bearer' and value.strip():
                return value.strip()
        if route is None or (route.legacy_token and self.config.allow_query_token):
            return (parse_qs(request.query).get('token') or [''])[-1]
        return ''

    def _audit_denial(self, request, exc):
        """A refused request is worth a record: who asked, what, and why it failed."""
        method = 'GET' if request.method == 'HEAD' else request.method
        route, params = match_route(method, request.path)
        if route is None:
            return
        principal = None
        # A failed credential or rejected Host/Origin has no authenticated
        # principal. Never repeat an expensive password check for the audit.
        if exc.status != 401 and exc.code != 'E_AUTH_ORIGIN' and (secret := self._presented_secret(request, route)):
            try:
                principal = self.keys.verify(secret)
            except Exception:
                principal = None
        self._audit(route, request, params, principal, 'denied', exc.code, {})

    def _audit(self, route, request, params, principal, result, error_code, body):
        if not route.mutating and error_code is None:
            return
        collection_id = body.get('collection_id')
        pool_id = body.get('pool_id')
        for kind, source in route.scope:
            if source in params:
                if kind == 'collection':
                    collection_id = params[source]
                else:
                    pool_id = params[source]
        record = {'at': self.clock(), 'key_id': principal.key_id if principal else None,
                  'operation': route.operation, 'object_kind': route.tags[0] if route.tags else None,
                  'object_id': params.get('id') or params.get('endpoint_id') or body.get('name'),
                  'collection_id': collection_id, 'pool_id': pool_id,
                  'result': result, 'error_code': error_code}
        try:
            self.keys.audit(record)
        except Exception:  # an audit failure must not fail the request
            pass


# --------------------------------------------------------------------------
# OpenAPI artifact
# --------------------------------------------------------------------------

def _recurrence_schema():
    index = {'type': 'integer', 'minimum': 1, 'maximum': DIGEST_LIMIT}
    path = dict(index, maximum=500)
    span = dict(first_job=index, last_job=index, scope={'enum': ['path', 'service', 'shared', 'mixed']})
    episode = {'type': 'object', 'required': list(span), 'properties': dict(
        span, stage={'enum': ['connection', 'tls_negotiation', 'certificate_verification', 'http']},
        failed_paths=path, failed_item=path, http_status={'type': 'integer', 'minimum': 400, 'maximum': 599},
        recovered_job=index, returned_from=index, changes={'type': 'array', 'minItems': 1, 'uniqueItems': True,
                                                         'items': {'enum': ['scope', 'paths', 'result']}})}
    count = {'type': 'integer', 'minimum': 0, 'maximum': DIGEST_LIMIT // 2}
    return {'type': 'object', 'required': ['finding', 'evidence'],
            'description': ('Only with digest=true and recurrence=true. Job numbers are one-based positions '
                            'in this service’s failed_paths array, oldest first.'),
            'properties': dict(finding={'enum': ['passed', 'first_failure', 'different_failure', 'recurrence',
                                                 'recovered', 'unknown']},
                               evidence={'enum': ['proxy_paths', 'historical', 'insufficient_jobs']},
                               recoveries=count, recurrences=count,
                               episodes={'type': 'array', 'maxItems': (DIGEST_LIMIT + 1) // 2, 'items': episode})}


def openapi_document():
    """The single description of the routes; openapi.json is its snapshot."""
    paths = {}
    for route in ROUTES:
        paths.setdefault(route.path, {})[route.method.lower()] = route.spec()
    count = {'type': 'integer', 'minimum': 0}
    sizes = dict.fromkeys(('bytes_saved', 'bytes_total', 'bytes_remaining'), count)
    counters = dict(sizes, candidates_saved=count, candidates_total=count, candidates_remaining=count)
    current = {'type': 'object', 'required': ['index', *sizes],
               'properties': dict(counters, index={'type': 'integer', 'minimum': 1, 'maximum': 128})}
    measure = {'type': ['number', 'null'], 'minimum': 0}
    allowance = {'type': ['integer', 'null'], 'minimum': 0}
    forecast = dict(active_s=measure, bytes_per_s=measure, candidates_per_s=measure,
                    budget_bytes_remaining=allowance, budget_shortfall_bytes=allowance, eta_read_s=measure,
                    eta_read_reason={'enum': [None, 'insufficient_byte_budget', 'budget_exhausted', 'paused',
                                              'not_running', 'read_stopped', 'awaiting_checkpoint',
                                              'insufficient_samples']})
    return {
        'openapi': '3.1.0',
        'info': {
            'title': f'{PRODUCT_NAME} control API',
            'version': API_VERSION,
            'summary': 'Collect and check proxy lists, manage jobs and stream committed measurements.',
            'description': (
                'Every route lives under /v1. Keys travel in the Authorization header; '
                'a query token is a deprecated read-only compatibility path. Long operations '
                'answer 202 with a job id and never hold the request. Mutations require an '
                'Idempotency-Key. Errors use stable E_* codes with a recovery action. '
                'The default bind is loopback; a remote bind needs keys and TLS or a '
                'reverse proxy, and a Bearer token is not encryption.'),
            'contact': {'name': PRODUCT_NAME, 'url': PROJECT_URL},
            'license': {'name': 'AGPL-3.0-only', 'identifier': 'AGPL-3.0-only'},
        },
        'externalDocs': {'description': 'Guide to the API', 'url': PROJECT_URL + '/blob/main/docs/automation/api.md'},
        'servers': [
            {'url': 'http://127.0.0.1:8765', 'description': 'GUI and serve command on loopback'},
            {'url': f'http://127.0.0.1:{DEFAULT_PORT}', 'description': 'Standalone control API on loopback'},
        ],
        'security': [{'bearerKey': []}],
        'tags': [{'name': name} for name in
                 ('service', 'keys', 'collections', 'sources', 'profiles', 'checks', 'jobs',
                  'results', 'pools', 'gateway', 'schedules', 'exports', 'reservations')],
        'paths': paths,
        'components': {
            'securitySchemes': {
                'bearerKey': {'type': 'http', 'scheme': 'bearer',
                              'description': 'api_key or subscription secret; '
                                             'never a query parameter'},
            },
            'schemas': {
                'HttpsDigest': {
                    'type': 'object', 'required': ['version', 'scope', 'finding', 'fresh', 'queue', 'services', 'history'],
                    'properties': {
                        'version': {'const': 1}, 'scope': {'const': 'private'}, 'finding': {'type': 'string'},
                        'fresh': {'type': 'boolean'}, 'wait_until': {'type': 'number'},
                        'queue': {'type': 'object', 'properties': dict.fromkeys((
                            'total', 'pending', 'unavailable', 'incomplete', 'complete', 'confirmed', 'fresh'), count)},
                        'history': {'type': 'object', 'properties': {'jobs': count, 'paths': count, 'fresh_jobs': count}},
                        'services': {'type': 'array', 'minItems': 1, 'maxItems': 20, 'items': {
                            'type': 'object', 'required': ['service', 'observations', 'attempts', 'history'],
                            'properties': {'service': {'type': 'integer', 'minimum': 1},
                                           'observations': {'type': 'object', 'additionalProperties': count},
                                           'attempts': {'type': 'object', 'additionalProperties': count},
                                           'history': {'type': 'object', 'properties': {
                                               'failed_paths': {'type': 'array', 'maxItems': DIGEST_LIMIT,
                                                                'items': count},
                                               'recurrence': {'$ref': '#/components/schemas/HttpsRecurrence'}}}}}}}},
                'HttpsRecurrence': _recurrence_schema(),
                'StagedProgress': {
                    'type': 'object',
                    'description': ('Progress for staged TXT runs. Counts committed files and the saved line boundary. '
                                    'current gives the one-based input index and its own counters. '
                                    'Older records may lack candidate counts.'),
                    'required': ['inputs_done', 'inputs_total', *sizes],
                    'properties': dict(counters, inputs_done=count, inputs_total=count, current=current)},
                'StagedReadEstimate': {
                    'type': 'object', 'allOf': [{'$ref': '#/components/schemas/StagedProgress'}],
                    'description': ('Time to read the remaining staged TXT bytes at the committed average rate. '
                                    'Excludes pauses. Zero confirms EOF. A null estimate has a reason. '
                                    'Byte allowances refer only to collect_budget.max_bytes. '
                                    'Checks may continue after reading finishes.'),
                    'required': list(forecast), 'properties': forecast},
                'Error': {'type': 'object', 'required': ['error'], 'properties': {'error': {
                    'type': 'object', 'required': ['code', 'message'],
                    'properties': {'code': {'type': 'string', 'enum': sorted(MESSAGES)},
                                   'message': {'type': 'string'},
                                   'action': {'type': 'string'},
                                   'details': {'type': 'object'}}}}},
            },
        },
        'x-permissions': sorted(PERMISSIONS),
        'x-error-codes': sorted(MESSAGES),
        'x-network-model': {
            'default_bind': 'loopback; every non-loopback bind must set allow_remote_bind and allowed_hosts',
            'remote_bind': 'a key is required on every route, including /v1/version',
            'tls': 'ApiConfig(tls_cert=..., tls_key=...) wraps the listener in TLS 1.2+, or run a '
                   'supported reverse proxy in front and set allowed_hosts to its name',
            'bearer_is_not_encryption': 'an Authorization header is not a secure channel; use TLS '
                                        'or a reverse proxy for anything that leaves this machine',
            'host_check': 'loopback binds accept a loopback Host only; other binds accept the names '
                          'in allowed_hosts',
            'origin_check': 'a request with an Origin is refused unless it is in allowed_origins; '
                            'CORS headers are echoed only for origins in cors_origins',
            'key_transport': 'Authorization: Bearer only; ?token= is a deprecated read-only path',
            'subscription_secret': 'read-only, no admin, private fields redacted, with expiry and revoke',
        },
        'x-limits': {
            'max_body_bytes': MAX_BODY_BYTES,
            'max_page_limit': MAX_PAGE_LIMIT,
            'default_rate_limit': 'requests per window, per identity and route; 429 with Retry-After',
            'request_timeout_s': 'deadline handed to the service layer in Call.deadline_s',
        },
    }


def openapi_path():
    """The packaged OpenAPI artifact, generated from :func:`openapi_document`."""
    return Path(__file__).parents[2].joinpath(OPENAPI_FILE)


def make_server(*, service, keys, host='127.0.0.1', port=DEFAULT_PORT, **options):
    """Build the HTTP server around an injected service layer and key store."""
    config = ApiConfig(host=host, port=port, **options)
    return ApiV1(service, keys, config).make_server()

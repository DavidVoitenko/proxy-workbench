"""Versioned public control API ``/v1``.

This module owns the HTTP contract of the control API and nothing else: the
versioned prefix, the route table, authentication, permissions, resource
scopes, validation, limits, idempotency, cursors, the event stream and the
OpenAPI artifact.  It owns no database, no worker and no second copy of the
domain logic.  Both dependencies are injected:

* ``keys``    -- a key store (see :class:`KeyStore`), implemented by
  ``proxy_workbench.apikeys``; the secret is hashed there and never kept here.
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

import base64
import binascii
import hashlib
import json
import math
import re
import select
import ssl
import threading
import time
from collections import OrderedDict, deque
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping
from urllib.parse import parse_qs, urlsplit

from .branding import PRODUCT_NAME, PRODUCT_VERSION
from .auth_backoff import AuthBackoff
from .local_network import LocalHTTPServer
from .i18n import tr
from . import apikeys

# A normal pools.read grant also supports reservations. A team guest
# may only read the explicitly named resources and the published list.
TEAM_GUEST_OPERATIONS = frozenset({
    'collections.list', 'collections.get', 'collections.members',
    'pools.list', 'pools.get', 'pools.members', 'pools.status',
    'results.list', 'results.random', 'results.top',
})

API_PREFIX = '/v1'
API_VERSION = '1.0.0'
OPENAPI_FILE = 'openapi.json'
DEFAULT_PORT = 8766
LOOPBACK_HOSTS = ('localhost', '127.0.0.1', '::1')
MAX_PAGE_LIMIT = 1000
MAX_BODY_BYTES = 8 * 1024 * 1024

# --- permissions: the canon of the shared contract.  Nothing is allowed by default.
READ_PERMISSIONS = frozenset({
    'read.status', 'read.results', 'read.results.detail', 'read.export.artifact',
})
PERMISSIONS = frozenset({
    'read.status', 'read.results', 'read.results.detail', 'read.export.artifact',
    'collections.read', 'collections.write', 'import.read', 'import.commit',
    'profiles.read', 'profiles.write',
    'sources.read', 'sources.write',
    'jobs.read', 'jobs.submit', 'jobs.control',
    'pools.read', 'pools.write',
    'gateway.read', 'gateway.write',
    'schedules.read', 'schedules.write',
    'export.create', 'export.secret',
    'admin.settings', 'admin.keys', 'admin.audit',
})
# A subscription secret serves clients that cannot send a header.  It is narrow
# on purpose: no admin, no writes, no private fields.
SUBSCRIPTION_PERMISSIONS = frozenset({'read.status', 'read.results', 'read.export.artifact'})
# The legacy read token keeps exactly what /proxies, /random, /status, /pac,
# /clash and /singbox gave it.  No admin and no private scope is added.
LEGACY_READ_PERMISSIONS = frozenset({'read.status', 'read.results', 'read.export.artifact'})
# Stripped from every response body for a subscription or legacy identity.
REDACTED_FIELDS = frozenset({
    'secret', 'password', 'credentials', 'upstream_credential', 'access_secret',
    'gateway_password', 'verifier', 'verifier_salt', 'authorization',
})

# --- error codes: the shared contract, plus the three this surface adds.
ERROR_DOMAIN_STATUS = {
    'AUTH': 401, 'VALIDATION': 400, 'CONFLICT': 409, 'STATE': 409, 'TIME': 409,
    'DATA': 409, 'IMPORT': 400, 'SECRET': 409, 'LIMIT': 413, 'GATEWAY': 502,
}
CODE_STATUS = {
    'E_VALIDATION_METHOD': 405,
    'E_STATE_NOT_FOUND': 404,
    'E_AUTH_ORIGIN': 403,
    'E_LIMIT_QUEUE': 429,
    'E_LIMIT_CONCURRENCY': 429,
    'E_SERVICE_UNAVAILABLE': 503,
}
MESSAGES = {
    'E_AUTH_MISSING': (
        'Требуется ключ: передайте его в заголовке Authorization: Bearer.',
        'a key is required: send it in the Authorization: Bearer header'),
    'E_AUTH_INVALID': ('Ключ не найден или неверный.', 'the key is unknown or wrong'),
    'E_AUTH_EXPIRED': ('Срок действия ключа истёк.', 'the key has expired'),
    'E_AUTH_REVOKED': ('Ключ отозван.', 'the key has been revoked'),
    'E_AUTH_DISABLED': ('Ключ отключён администратором.', 'the key is disabled by an administrator'),
    'E_AUTH_PERMISSION': ('У ключа нет права на эту операцию.',
                           'the key has no permission for this operation'),
    'E_AUTH_SCOPE': ('Ключ не ограничен этим объектом.', 'the key is not scoped to this object'),
    'E_AUTH_RATE_LIMITED': ('Превышен лимит запросов для этого ключа.',
                            'the request rate limit for this key is exceeded'),
    'E_AUTH_ORIGIN': ('Заголовок Host или Origin не соответствует сетевой модели.',
                      'the Host or Origin header does not match the network model'),
    'E_AUTH_ROTATION_GRACE': ('Ключ вне окна ротации.', 'the key is outside its rotation grace window'),
    'E_VALIDATION_SCHEMA': ('Тело запроса должно быть объектом JSON.',
                            'the request body must be a JSON object'),
    'E_VALIDATION_FIELD': ('Поле не прошло проверку.', 'a field did not pass validation'),
    'E_VALIDATION_UNKNOWN_FIELD': ('Неизвестное поле: молча игнорировать параметр нельзя.',
                                   'unknown field: a parameter is never ignored silently'),
    'E_VALIDATION_METHOD': ('Метод не поддерживается для этого пути.',
                            'this method is not supported for this path'),
    'E_CONFLICT_REVISION': ('Ревизия устарела. Перечитайте объект и повторите.',
                            'the revision is stale: read the object again and retry'),
    'E_CONFLICT_IDEMPOTENCY': ('Idempotency-Key уже использован с другим телом.',
                               'the Idempotency-Key was already used with a different body'),
    'E_CONFLICT_BUSY': ('База занята другим исполнителем.', 'another writer holds the database'),
    'E_STATE_NOT_FOUND': ('Объект не найден или недоступен для этого ключа.',
                          'the object does not exist or is not available to this key'),
    'E_STATE_NO_SNAPSHOT': ('Нет опубликованного снимка.', 'no published snapshot exists'),
    'E_STATE_SNAPSHOT_STALE': ('Снимок истёк.', 'the snapshot has expired'),
    'E_STATE_JOB_RUNNING': ('Задание уже выполняется.', 'the job is already running'),
    'E_STATE_KEY_NOT_REVOKED': ('Удалить можно только отозванный ключ.',
                                'only a revoked key can be deleted'),
    'E_TIME_UNKNOWN': ('Время измерения неизвестно.', 'the measurement time is unknown'),
    'E_DATA_DB_VERSION_AHEAD': ('База создана более новой версией программы.',
                                'the database was created by a newer program version'),
    'E_SECRET_UPSTREAM_AUTH_REQUIRED': ('Для этого endpoint нужны учётные данные.',
                                        'this endpoint needs upstream credentials'),
    'E_LIMIT_BODY': ('Тело запроса больше допустимого.', 'the request body is too large'),
    'E_LIMIT_QUEUE': ('Очередь заполнена.', 'the queue is full'),
    'E_LIMIT_CONCURRENCY': ('Достигнут лимит одновременных операций.',
                            'the concurrency limit is reached'),
    'E_LIMIT_BUDGET': ('Бюджет задания исчерпан.', 'the job budget is exhausted'),
    'E_SERVICE_UNAVAILABLE': ('Сервисный слой не отвечает или вернул неверный ответ.',
                              'the service layer is unavailable or returned an invalid answer'),
}
STATUS_ERROR_CODE = {
    400: 'E_VALIDATION_FIELD', 401: 'E_AUTH_MISSING', 403: 'E_AUTH_PERMISSION',
    404: 'E_STATE_NOT_FOUND', 405: 'E_VALIDATION_METHOD', 409: 'E_CONFLICT_REVISION',
    410: 'E_STATE_SNAPSHOT_STALE', 413: 'E_LIMIT_BODY', 429: 'E_LIMIT_QUEUE',
    500: 'E_SERVICE_UNAVAILABLE', 502: 'E_GATEWAY_NO_UPSTREAM', 504: 'E_GATEWAY_DEADLINE',
}

#: A path segment.  ``@`` is allowed because a profile revision is addressed as
#: ``<profile_id>@<revision>`` (``GET /v1/profiles/{id}``); without it the
#: documented spelling could not even reach the handler that parses it.
ID_PATTERN = re.compile(r'^[A-Za-z0-9._:@-]{1,128}$')
FILE_CHARS = re.compile(r'[^A-Za-z0-9._-]')


def default_status(code):
    """HTTP status of an ``E_*`` code; the code decides it, not the call site."""
    if code in CODE_STATUS:
        return CODE_STATUS[code]
    domain = code.split('_', 2)[1] if code.count('_') >= 2 else 'STATE'
    return ERROR_DOMAIN_STATUS.get(domain, 400)


class ApiError(Exception):
    """One documented error: stable code, localizable text, a recovery action."""

    def __init__(self, code, *, action=None, details=None, status=None,
                 retry_after=None, message=None, allow=None):
        super().__init__(code)
        self.code = code
        self.status = status or default_status(code)
        self.message = message or tr(*MESSAGES.get(code, (code, code)))
        self.action = action
        self.details = details or {}
        self.retry_after = retry_after
        self.allow = allow

    def body(self):
        error = {'code': self.code, 'message': self.message}
        if self.action:
            error['action'] = self.action
        if self.details:
            error['details'] = self.details
        return {'error': error}


class _LoginPaused(ApiError):
    def __init__(self, retry):
        super().__init__('E_AUTH_RATE_LIMITED', status=429, retry_after=retry,
                         message=tr('Слишком много неудачных попыток входа.', 'Too many failed sign-in attempts.'))


def field_error(name, detail, *, code='E_VALIDATION_FIELD', action=None):
    return ApiError(code, action=action, details={'field': name, 'reason': detail})


#: A domain refusal the service layer already decided on, by the domain of its code.
#: An upstream exception can include a URL, a local path or credentials.
#: Only a structured code and a fixed message may cross this boundary.
DOMAIN_STATUS = (
    ('E_AUTH_', 403), ('E_VALIDATION_', 400), ('E_CONFLICT_', 409),
    ('E_SECRET_', 409), ('E_LIMIT_', 429), ('E_TIME_', 409),
    ('E_STATE_', 409), ('E_EXPORT_', 409), ('E_DATA_', 409), ('E_GATEWAY_', 502),
)


def _domain_refusal(exc):
    """Translate a domain error of the service layer into the API's own answer.

    Every exception used to become ``E_SERVICE_UNAVAILABLE`` -- "the operation is
    not wired to the service layer" -- so a refusal the engine had already decided
    on (no snapshot, credentials not granted, nothing to export) reached the
    caller as a broken feature.  A refusal is a refusal, not an outage (F29,
    F24: a defect must not be reported as a missing function).
    """
    code = getattr(exc, 'code', None)
    if not isinstance(code, str) or not re.fullmatch(r'E_[A-Z0-9_]{1,78}', code):
        return None
    status = next((value for prefix, value in DOMAIN_STATUS if code.startswith(prefix)), 409)
    if code in MESSAGES:
        return ApiError(code, status=status)
    return ApiError(code, status=status,
                    message=tr('Операция отклонена. Проверьте код ошибки.',
                               'Operation refused. Check the error code.'))


# --------------------------------------------------------------------------
# validation
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Field:
    """One validated parameter.  Unknown parameters are rejected, never ignored."""
    name: str
    kind: str = 'string'          # string, int, float, bool, list, object
    required: bool = False
    default: Any = None
    choices: tuple = ()
    minimum: float | None = None
    maximum: float | None = None
    max_len: int = 4096
    max_items: int = 512
    min_items: int = 0
    shape: tuple = ()              # nested fields of an object
    allow_bool_strings: bool = True  # query parameters and legacy request bodies

    def spec(self):
        json_type = {'string': 'string', 'int': 'integer', 'float': 'number',
                     'bool': 'boolean', 'list': 'array', 'object': 'object'}[self.kind]
        out = {'type': json_type}
        if self.required:
            out['description'] = 'required'
        if self.choices:
            out['enum'] = list(self.choices)
        if self.minimum is not None:
            out['minimum'] = self.minimum
        if self.maximum is not None:
            out['maximum'] = self.maximum
        if self.kind == 'string':
            out['maxLength'] = self.max_len
        if self.kind == 'list':
            out['maxItems'] = self.max_items
            if self.min_items:
                out['minItems'] = self.min_items
        if self.shape:
            out['properties'] = {f.name: f.spec() for f in self.shape}
        return out


TRUE_VALUES = ('1', 'true', 'yes', 'on')
FALSE_VALUES = ('0', 'false', 'no', 'off')


def _validate_scalar(field, value):
    if field.kind == 'string':
        if not isinstance(value, str):
            raise field_error(field.name, tr('ожидается строка', 'a string is expected'))
        if len(value) > field.max_len:
            raise field_error(field.name, tr(f'длиннее {field.max_len} символов',
                                              f'longer than {field.max_len} characters'))
        if field.choices and value not in field.choices:
            raise field_error(field.name, ', '.join(field.choices))
        return value
    if field.kind in ('int', 'float'):
        if isinstance(value, str):
            try:
                if field.kind == 'int':
                    if re.fullmatch(r'[+-]?\d+', value) is None:
                        raise ValueError('not an integer')
                    value = int(value)
                else:
                    value = float(value)
            except ValueError:
                raise field_error(field.name, tr('ожидается число', 'a number is expected')) from None
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise field_error(field.name, tr('ожидается число', 'a number is expected'))
        if isinstance(value, float) and not math.isfinite(value):
            raise field_error(field.name, tr('ожидается конечное число',
                                             'a finite number is expected'))
        if field.kind == 'int':
            if isinstance(value, float) and not value.is_integer():
                raise field_error(field.name, tr('ожидается целое', 'an integer is expected'))
            value = int(value)
        if field.minimum is not None and value < field.minimum:
            raise field_error(field.name, f'>= {field.minimum:g}')
        if field.maximum is not None and value > field.maximum:
            raise field_error(field.name, f'<= {field.maximum:g}')
        return value
    if field.kind == 'bool':
        if field.allow_bool_strings and isinstance(value, str):
            if value.lower() in TRUE_VALUES:
                return True
            if value.lower() in FALSE_VALUES:
                return False
        elif isinstance(value, bool):
            return value
        raise field_error(field.name, 'true или false')
    if field.kind == 'list':
        if not isinstance(value, list):
            raise field_error(field.name, tr('ожидается список', 'a list is expected'))
        if len(value) > field.max_items:
            raise field_error(field.name, f'<= {field.max_items} items')
        if len(value) < field.min_items:
            raise field_error(field.name, tr(f'нужно не меньше {field.min_items} элементов',
                                              f'at least {field.min_items} items are required'),
                              action=tr('пустой набор целей не даёт pass',
                                        'an empty set of targets cannot pass'))
        return value
    if field.kind == 'object':
        if not isinstance(value, dict):
            raise field_error(field.name, tr('ожидается объект', 'an object is expected'))
        return validate_object(field.shape, value, field.name)
    raise field_error(field.name, 'unsupported field type')


def validate_object(fields, data, where='body'):
    """Validate a JSON object against a closed set of fields."""
    if not isinstance(data, dict):
        raise ApiError('E_VALIDATION_SCHEMA', details={'where': where})
    known = {f.name: f for f in fields}
    unknown = sorted(set(data) - set(known))
    if unknown:
        raise ApiError('E_VALIDATION_UNKNOWN_FIELD',
                       action=tr('уберите поле или используйте документированное',
                                 'remove the field or use a documented one'),
                       details={'where': where, 'fields': unknown})
    out = {}
    for f in fields:
        if f.name in data:
            out[f.name] = _validate_scalar(f, data[f.name])
        elif f.required:
            raise field_error(f.name, tr('обязательное поле', 'required field'),
                              action=tr('добавьте поле', 'add the field'))
        elif f.default is not None:
            out[f.name] = f.default
    return out


def parse_query_fields(fields, query, *, extra=()):
    """Validate a query string against a closed set of parameters."""
    values = {key: items[-1] for key, items in parse_qs(query, keep_blank_values=True).items()
              if items}
    known = {f.name: f for f in fields}
    known.update({name: Field(name, 'string', max_len=4096) for name in extra})
    unknown = sorted(set(values) - set(known))
    if unknown:
        raise ApiError('E_VALIDATION_UNKNOWN_FIELD',
                       action=tr('уберите параметр или используйте документированный',
                                 'remove the parameter or use a documented one'),
                       details={'where': 'query', 'fields': unknown})
    return {name: _validate_scalar(known[name], text) for name, text in values.items()}


# --------------------------------------------------------------------------
# identities
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Principal:
    """Who is calling.  Identity restrictions apply in addition to permissions."""
    key_id: str
    kind: str = 'api_key'          # api_key | subscription | legacy | bootstrap | team_guest
    permissions: frozenset = frozenset()
    collections: tuple = ()        # empty = everything the permissions allow
    pools: tuple = ()
    name: str | None = None
    purpose: str | None = None
    expires_at: float | None = None
    revoked_at: float | None = None
    rotation_grace_until: float | None = None
    rate_limit: tuple | None = None        # (requests, window_seconds)
    concurrency: int | None = None
    last_used_at: float | None = None

    def has(self, permission):
        return permission in self.permissions

    def allows(self, kind, object_id):
        """True when the resource scope of the key covers the object."""
        if object_id is None or kind not in ('pool', 'collection'):
            return True
        allowed = self.pools if kind == 'pool' else self.collections
        return not allowed or object_id in allowed

    @property
    def redacted(self):
        return self.kind in ('subscription', 'legacy')

    def check_time(self, now):
        if self.revoked_at is not None and self.revoked_at <= now:
            raise ApiError('E_AUTH_REVOKED', status=401)
        if self.expires_at is not None and self.expires_at <= now:
            raise ApiError('E_AUTH_EXPIRED', status=401)


def require_permission(principal, permission, now):
    """Nothing is allowed by default; a missing key is a different error than a weak one."""
    if principal is None:
        raise ApiError('E_AUTH_MISSING', action=tr(
            'передайте ключ в заголовке Authorization: Bearer',
            'send the key in the Authorization: Bearer header'))
    principal.check_time(now)
    if not principal.has(permission):
        raise ApiError('E_AUTH_PERMISSION', status=403,
                       details={'required': permission, 'granted': sorted(principal.permissions)},
                       action=tr('создайте ключ с этим правом', 'create a key with this permission'))


def require_scope(principal, kind, object_id):
    """A key must not even learn whether an out-of-scope object exists."""
    if object_id is None or principal is None or principal.allows(kind, object_id):
        return
    raise ApiError('E_STATE_NOT_FOUND', status=404,
                   action=tr('объект вне scope ключа', 'the object is outside the key scope'))


def require_saved_matches(principal, collection, now):
    if principal.kind != 'api_key':
        raise ApiError('E_AUTH_PERMISSION', status=403)
    require_scope(principal, 'collection', collection)
    for permission in ('collections.read', 'read.results', 'read.results.detail'):
        require_permission(principal, permission, now)


class KeyStore:
    """Key storage implemented by ``proxy_workbench.apikeys``.

    ``verify`` receives a presented secret and returns a :class:`Principal` or
    ``None``.  It is a pure function: no logging and no storage of the plaintext.
    """

    REQUIRED = ('verify', 'list_keys', 'get_key', 'create_key', 'update_key', 'rotate_key',
                'revoke_key', 'disable_key', 'enable_key', 'delete_key', 'read_audit', 'audit')

    def verify(self, secret):  # pragma: no cover - interface
        raise NotImplementedError

    def list_keys(self, principal, limit=None, **kwargs):  # pragma: no cover - interface
        raise NotImplementedError

    def get_key(self, principal, key_id):  # pragma: no cover - interface
        raise NotImplementedError

    def create_key(self, principal, spec):  # pragma: no cover - interface
        raise NotImplementedError

    def update_key(self, principal, key_id, patch):  # pragma: no cover - interface
        raise NotImplementedError

    def rotate_key(self, principal, key_id, grace_s=0.0, **kwargs):  # pragma: no cover - interface
        raise NotImplementedError

    def revoke_key(self, principal, key_id, **kwargs):  # pragma: no cover - interface
        raise NotImplementedError

    def disable_key(self, principal, key_id, **kwargs):  # pragma: no cover - interface
        raise NotImplementedError

    def enable_key(self, principal, key_id, **kwargs):  # pragma: no cover - interface
        raise NotImplementedError

    def delete_key(self, principal, key_id, **kwargs):  # pragma: no cover - interface
        raise NotImplementedError

    def read_audit(self, principal, **filters):  # pragma: no cover - interface
        raise NotImplementedError

    def audit(self, record):  # pragma: no cover - interface
        raise NotImplementedError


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


class ApiKeyStore:
    """The :class:`KeyStore` of this module, bound to ``apikeys.ApiKeyManager``.

    The manager keeps the one-way verifiers, the permissions, the resource scope
    and the audit rows; this adapter only translates its vocabulary into the one
    the request pipeline speaks.  Nothing here re-implements a key check.
    """

    REQUIRED = KeyStore.REQUIRED

    def __init__(self, manager):
        self.manager = manager

    # -- translation ---------------------------------------------------------

    @staticmethod
    def _translate(exc, not_found=False):
        """An apikeys error keeps its code; an unknown key id is a 404 here."""
        original = getattr(exc, 'code', 'E_AUTH_INVALID')
        body = exc.as_json() if hasattr(exc, 'as_json') else {}
        code = 'E_STATE_NOT_FOUND' if original == 'E_VALIDATION_FIELD' and not_found else original
        known = code if code in MESSAGES else 'E_AUTH_INVALID'
        details = dict(body.get('details') or {})
        if body.get('detail'):
            details['reason'] = body['detail']
        # a remapped code owns its status; an unchanged one keeps the manager's
        status = getattr(exc, 'http_status', None) if known == original else None
        return ApiError(known, action=body.get('action'), details=details or None,
                        status=status, retry_after=body.get('retry_after'))

    def _call(self, operation, not_found=False, **kwargs):
        try:
            return getattr(self.manager, operation)(**kwargs)
        except Exception as exc:
            if type(exc).__name__ != 'ApiKeyError':
                raise
            raise self._translate(exc, not_found) from None

    def _principal_of(self, principal):
        """A key that holds nothing but the read rights is a narrow subscription."""
        permissions = frozenset(principal.info.permissions)
        kind = 'api_key'
        if permissions and permissions <= SUBSCRIPTION_PERMISSIONS and \
                not permissions & (PERMISSIONS - SUBSCRIPTION_PERMISSIONS):
            kind = 'subscription'
        if apikeys.team_key_marker(principal.info.name, principal.info.purpose):
            kind = 'team_guest'
        scope = principal.scope
        rate = principal.rate_limit
        return Principal(
            key_id=principal.key_id, kind=kind, permissions=permissions,
            collections=tuple(scope.collections), pools=tuple(scope.pools),
            name=principal.info.name, expires_at=principal.info.expires_at,
            revoked_at=principal.info.revoked_at or principal.info.disabled_at,
            rotation_grace_until=principal.info.rotation_grace_until,
            rate_limit=(rate.requests, rate.window_s) if rate else None,
            concurrency=principal.concurrency.max_active if principal.concurrency else None,
            last_used_at=principal.info.last_used_at)

    @staticmethod
    def _scope_of(spec):
        scope = {}
        if spec.get('collections'):
            scope['collections'] = list(spec['collections'])
        if spec.get('pools'):
            scope['pools'] = list(spec['pools'])
        return scope or None

    # -- KeyStore ------------------------------------------------------------

    def verify(self, secret):
        if not secret:
            return None
        return self._principal_of(self._call('authenticate', secret=secret))

    def list_keys(self, principal, limit=None, **kwargs):
        infos = self._call('list_keys', actor=principal.key_id, limit=limit or 500)
        now = self.manager.now()
        return {'items': [info.as_dict(now) for info in infos], 'stream_id': 'keys',
                'next_seq': None}

    def create_key(self, principal, spec):
        requests = spec.get('rate_limit_requests')
        window = spec.get('rate_limit_window_seconds')
        rate = ({'requests': requests, 'window_s': window}
                if requests is not None and window is not None else None)
        # ``apikeys`` speaks the structured quotas of the shared contract
        # (``{"requests": N, "window_s": S}``, ``{"max_active": N}``), while the
        # route declares the flat shape a user edits.  The translation belongs
        # here: both quotas used to be passed through as bare values, so
        # ``RateLimit.of`` and ``Concurrency.of`` refused them and
        # ``POST /v1/keys`` answered 400 for a body its own table declares --
        # a key's rate and concurrency quota could not be set over the API at all.
        slots = spec.get('concurrency')
        issued = self._call('create', actor=principal.key_id, name=spec['name'],
                            purpose=spec.get('purpose'), permissions=spec['permissions'],
                            scope=self._scope_of(spec), expires_at=spec.get('expires_at'),
                            rate_limit=rate,
                            concurrency=({'max_active': int(slots)} if slots else None))
        return issued.as_json()

    def rotate_key(self, principal, key_id, grace_s=0.0, **kwargs):
        issued = self._call('rotate', not_found=True, key_id=key_id, actor=principal.key_id,
                            grace_s=float(grace_s or 0.0))
        return issued.as_json()

    def revoke_key(self, principal, key_id, **kwargs):
        info = self._call('revoke', not_found=True, key_id=key_id, actor=principal.key_id)
        return info.as_dict(self.manager.now())

    def disable_key(self, principal, key_id, **kwargs):
        info = self._call('disable', not_found=True, key_id=key_id, actor=principal.key_id)
        return info.as_dict(self.manager.now()) if info is not None else {'id': key_id}

    def enable_key(self, principal, key_id, **kwargs):
        info = self._call('enable', not_found=True, key_id=key_id, actor=principal.key_id)
        return info.as_dict(self.manager.now()) if info is not None else {'id': key_id}

    def delete_key(self, principal, key_id, **kwargs):
        # The route deletes a *revoked* key.  An active, disabled or expired
        # key used to be deleted as well, which erased a working credential
        # without the revoke step (and its audit entry) ever happening.
        info = self._call('get_key', not_found=True, key_id=key_id, actor=principal.key_id)
        if info.revoked_at is None:
            raise ApiError('E_STATE_KEY_NOT_REVOKED', status=409,
                           details={'id': key_id, 'state': info.state},
                           action=tr('сначала отзовите ключ: POST /v1/keys/{id}/revoke',
                                     'revoke the key first: POST /v1/keys/{id}/revoke'))
        self._call('delete', not_found=True, key_id=key_id, actor=principal.key_id)
        return {'id': key_id, 'deleted': True}

    def update_key(self, principal, key_id, patch):
        fields = {name: patch[name] for name in ('name', 'purpose', 'expires_at') if name in patch}
        info = self._call('update_metadata', not_found=True, key_id=key_id,
                          actor=principal.key_id, **fields)
        return info.as_dict(self.manager.now())

    def get_key(self, principal, key_id):
        info = self._call('get_key', not_found=True, key_id=key_id, actor=principal.key_id)
        return info.as_dict(self.manager.now())

    def read_audit(self, principal, **filters):
        rows = self._call('read_audit', actor=principal.key_id,
                          limit=int(filters.get('limit') or 200))
        return {'items': rows, 'stream_id': 'audit', 'next_seq': None}

    def audit(self, record):
        """One audit row per answered mutation; never a body, never a secret.

        The writer used to be bound to the name ``record`` as well, so the row
        was read out of a bound method, the ``TypeError`` was swallowed by the
        pipeline and no mutation or refusal answered over ``/v1`` ever reached
        the audit log.
        """
        write = getattr(self.manager, 'record_audit', None) or self.manager._audit
        write(record['key_id'], record['operation'],
              object_kind=record.get('object_kind'), object_id=record.get('object_id'),
              scope={k: v for k, v in record.items()
                     if k in ('collection_id', 'pool_id') and v} or None,
              result=record.get('result') or 'ok', error_code=record.get('error_code'))


# --------------------------------------------------------------------------
# configuration
# --------------------------------------------------------------------------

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


def host_header_name(host):
    """The name part of a ``Host`` header: no port, no IPv6 brackets, lower case."""
    name = (host or '').strip()
    if name.startswith('['):
        return (name[1:name.index(']')] if ']' in name else name[1:]).lower()
    if name.count(':') == 1:
        name = name.rsplit(':', 1)[0]
    return name.lower()


def is_loopback_host(host):
    """True for localhost, 127.0.0.1 and ::1, with or without a port."""
    name = (host or '').strip()
    if name.startswith('['):
        name = name[1:name.index(']')] if ']' in name else name[1:]
    elif name.count(':') == 1:
        name = name.rsplit(':', 1)[0]
    return name.lower() in LOOPBACK_HOSTS


# --------------------------------------------------------------------------
# bounded runtime state
# --------------------------------------------------------------------------

class RateLimiter:
    """Sliding window per identity and path.  Excess gives 429 and a Retry-After."""

    def __init__(self, clock):
        self._clock = clock
        self._hits = {}
        self._lock = threading.Lock()

    def check(self, bucket, limit, window):
        now = self._clock()
        with self._lock:
            hits = deque(self._hits.get(bucket, ()))
            while hits and hits[0] <= now - window:
                hits.popleft()
            if len(hits) >= limit:
                retry = max(1, int(math.ceil(hits[0] + window - now)))
                self._hits[bucket] = hits
                raise ApiError('E_AUTH_RATE_LIMITED', status=429, retry_after=retry,
                               details={'limit': limit, 'window_seconds': window},
                               action=tr('повторите позже', 'retry later'))
            hits.append(now)
            self._hits[bucket] = hits
            if len(self._hits) > 4096:
                self._hits.pop(next(iter(self._hits)))


class ConcurrencyLimiter:
    """Bounded number of in-flight operations; a slot is always released."""

    def __init__(self, maximum):
        self.maximum = maximum
        self._used = 0
        self._lock = threading.Lock()

    def acquire(self):
        with self._lock:
            if self._used >= self.maximum:
                raise ApiError('E_LIMIT_CONCURRENCY', status=429, retry_after=1,
                               details={'maximum': self.maximum},
                               action=tr('повторите после освобождения слота',
                                         'retry once a slot is free'))
            self._used += 1

    def release(self):
        with self._lock:
            self._used = max(0, self._used - 1)


class KeyQuota:
    """How many operations *one key* may hold at once, from that key's quota.

    :class:`ConcurrencyLimiter` bounds the whole server and has nothing to do
    with a key's own ``concurrency``: before this class existed the field was
    filled by the key store and read by nothing, so a key minted with
    ``{"max_active": 1}`` was answered with HTTP 200 as often as the client
    asked.  The limit is per key id, taken for the whole operation and given
    back when the answer -- body, redirect or event stream -- is finished.

    A key without a quota is never refused here: an empty quota is the
    documented meaning of "whatever its rights allow", and the server-wide
    limiter still bounds the process.
    """

    def __init__(self, clock):
        self._clock = clock
        self._held = {}
        self._lock = threading.Lock()

    def acquire(self, principal):
        limit = getattr(principal, 'concurrency', None) if principal is not None else None
        if principal is None or not limit:
            return None
        limit = int(limit)
        key_id = principal.key_id
        with self._lock:
            held = self._held.get(key_id, 0)
            if held >= limit:
                raise ApiError('E_LIMIT_CONCURRENCY', status=429, retry_after=1,
                               details={'max_active': limit, 'active': held},
                               action=tr('дождитесь окончания текущей операции',
                                         'wait for the running operation to finish'))
            self._held[key_id] = held + 1
        return key_id

    def release(self, key_id):
        if key_id is None:
            return
        with self._lock:
            if self._held.get(key_id):
                self._held[key_id] -= 1

    def active(self, key_id):
        with self._lock:
            return self._held.get(key_id, 0)


class IdempotencyStore:
    """Bounded, expiring record of answered mutations.  One key, one answer."""

    def __init__(self, ttl_s, maximum, clock):
        self.ttl_s = ttl_s
        self.maximum = maximum
        self._clock = clock
        self._records = OrderedDict()
        self._lock = threading.Lock()
        # Only identical mutations share a lock. Hash-striped locks also held
        # unrelated requests, changing their concurrency-limit result.
        self._flight_guard = threading.Lock()
        self._flights = {}

    @contextmanager
    def serialized(self, bucket, key):
        identity = (bucket, key)
        with self._flight_guard:
            entry = self._flights.get(identity)
            if entry is None:
                entry = {'lock': threading.RLock(), 'users': 0}
                self._flights[identity] = entry
            entry['users'] += 1
        try:
            with entry['lock']:
                yield
        finally:
            with self._flight_guard:
                entry['users'] -= 1
                if not entry['users']:
                    self._flights.pop(identity, None)

    def get(self, bucket, key, digest):
        with self._lock:
            record = self._records.get((bucket, key))
            if record is None:
                return None
            # An expired key is forgotten before it is compared: once its TTL
            # is over it may carry a new request, so a different body is a new
            # mutation and not a conflict with an answer nobody keeps anymore.
            if self._clock() - record['at'] > self.ttl_s:
                self._records.pop((bucket, key), None)
                return None
            if record['digest'] != digest:
                raise ApiError('E_CONFLICT_IDEMPOTENCY', status=409,
                               details={'idempotency_key': key},
                               action=tr('используйте новый ключ или тот же запрос',
                                         'use a new key or repeat the same request'))
            return record['response']

    def put(self, bucket, key, digest, response):
        with self._lock:
            self._records[(bucket, key)] = {'digest': digest, 'response': response,
                                            'at': self._clock()}
            self._records.move_to_end((bucket, key))
            while len(self._records) > self.maximum:
                self._records.popitem(last=False)


class EventHistory:
    """Keep the most recently issued cursors across at most 64 streams."""

    def __init__(self, maximum):
        self.maximum = maximum
        self._streams = OrderedDict()
        self._recent = OrderedDict()
        self._lock = threading.Lock()

    def record(self, stream_id, seq):
        with self._lock:
            # The limit is shared. Evicting only from the current stream
            # used to discard a new job's first cursor on a full history.
            stream_id = self._streams.setdefault(stream_id, stream_id)
            self._streams.move_to_end(stream_id)
            if len(self._streams) > 64:
                dropped, _ = self._streams.popitem(last=False)
                for key in [key for key in self._recent if key[0] == dropped]:
                    del self._recent[key]
            cursor = (stream_id, seq)
            self._recent[cursor] = None
            self._recent.move_to_end(cursor)
            if len(self._recent) > self.maximum:
                self._recent.popitem(last=False)

    def known(self, stream_id, seq):
        """None when unknown, True when retained, False when the history evicted it."""
        with self._lock:
            if stream_id not in self._streams:
                return None
            return (stream_id, seq) in self._recent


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


# --------------------------------------------------------------------------
# requests, responses, event stream
# --------------------------------------------------------------------------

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


class EventStream:
    """Server-sent events of one stream, normalized to the documented frame."""

    def __init__(self, stream_id, events, clock, history=None, cursor_seq=0,
                 on_close=None):
        self.stream_id = stream_id
        self.events = events
        self.clock = clock
        self.history = history
        self.cursor_seq = cursor_seq
        self._on_close = on_close
        self._close_lock = threading.Lock()
        self._closed = False

    def close(self):
        with self._close_lock:
            if self._closed:
                return
            self._closed = True
        try:
            close = getattr(self.events, 'close', None)
            if close is not None:
                close()
        finally:
            if self._on_close is not None:
                self._on_close()

    def __iter__(self):
        last = self.cursor_seq
        try:
            for raw in self.events:
                if not isinstance(raw, dict) or 'seq' not in raw or 'type' not in raw:
                    yield self._frame({'seq': last + 1, 'type': 'error',
                                       'code': 'E_VALIDATION_FIELD',
                                       '_no_cursor': True,
                                       'data': {'reason': 'event needs seq and type'}})
                    return
                try:
                    seq = int(raw['seq'])
                except (TypeError, ValueError, OverflowError):
                    yield self._frame({'seq': last + 1, 'type': 'error',
                                       'code': 'E_VALIDATION_FIELD',
                                       '_no_cursor': True,
                                       'data': {'reason': 'event seq must be an integer'}})
                    return
                if seq <= last:
                    yield self._frame({'seq': last + 1, 'type': 'error',
                                       'code': 'E_CONFLICT_REVISION',
                                       '_no_cursor': True,
                                       'data': {'reason': 'seq must increase', 'seq': seq,
                                                'last_seq': last}})
                    return
                if self.history is not None and not raw.get('_no_cursor'):
                    self.history.record(self.stream_id, seq)
                last = seq
                yield self._frame(raw)
        finally:
            self.close()

    def _frame(self, raw):
        try:
            at = float(raw.get('at') or self.clock())
            if not math.isfinite(at):
                raise ValueError('nonfinite timestamp')
        except (TypeError, ValueError, OverflowError):
            at = self.clock()
        event = {'stream': self.stream_id, 'seq': int(raw.get('seq') or 0),
                 'at': at,
                 'type': re.sub(r'[\x00-\x1f\x7f]', '', str(raw.get('type') or 'unknown')),
                 'job_id': raw.get('job_id'), 'item_id': raw.get('item_id'),
                 'code': raw.get('code'), 'data': raw.get('data') or {}}
        payload = json.dumps(event, ensure_ascii=False, sort_keys=True, default=str)
        cursor = '' if raw.get('_no_cursor') else \
            f'id: {encode_cursor(self.stream_id, event["seq"])}\n'
        return (cursor + f'event: {event["type"]}\n'
                f'data: {payload}\n\n')


# --------------------------------------------------------------------------
# routes
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Route:
    method: str
    path: str
    operation: str
    permission: str | None
    summary: str
    mutating: bool = False
    async_job: bool = False
    paginated: bool = False
    revisioned: bool = False
    sse: bool = False
    raw_body: bool = False
    anonymous: bool = False
    legacy_token: bool = False
    scope: tuple = ()             # ((kind, path param or body field),) checked before the call
    sensitive: tuple = ()         # ((field, extra permission required when the field is true),)
    guard: str = ''               # named check that keeps one operation inside its bounds
    body: tuple = ()
    query: tuple = ()
    tags: tuple = ()

    def spec(self):
        parameters = [{'name': part[1:-1], 'in': 'path', 'required': True,
                       'schema': {'type': 'string'}}
                      for part in self.path[len(API_PREFIX):].strip('/').split('/')
                      if part.startswith('{')]
        if self.query:
            # parse_query_fields accepts flat keys such as ?progress=true
            # and ?limit=20, not the bracket syntax of deepObject.
            parameters.append({'name': 'filter', 'in': 'query', 'required': False,
                               'style': 'form', 'explode': True,
                               'schema': {'type': 'object', 'additionalProperties': False,
                                          'properties': {f.name: f.spec() for f in self.query}},
                               'description': 'unknown parameters are rejected'})
        if self.mutating and self.path:
            parameters.append({'name': 'Idempotency-Key', 'in': 'header', 'required': True,
                               'schema': {'type': 'string', 'maxLength': 128},
                               'description': 'one key, one answer; a repeat returns the first one'})
        if self.revisioned:
            parameters.append({'name': 'If-Match', 'in': 'header', 'required': False,
                               'schema': {'type': 'string'},
                               'description': 'revision of the object; a stale one gives 409'})
        out = {'operationId': self.operation, 'summary': self.summary, 'tags': list(self.tags),
               'parameters': parameters, 'responses': self.responses(),
               'security': [] if self.permission is None else [{'bearerKey': []}]}
        if self.anonymous:
            out['security'] = [{'bearerKey': []}, {}]
        if self.body:
            out['requestBody'] = {'required': True,
                                  'content': {'application/json': {
                                      'schema': {'type': 'object', 'additionalProperties': False,
                                                 'properties': {f.name: f.spec() for f in self.body}}}}}
        if self.operation == 'checks.run':
            props = out['requestBody']['content']['application/json']['schema']['properties']
            props['local_input_ids'].update(uniqueItems=True, items={'type': 'string', 'pattern': '^job-[0-9a-f]{16}$'},
                                            description='Reviewed private TXT import jobs. No configured feeds or export.')
        if self.operation == 'checks.plan':
            schema = out['requestBody']['content']['application/json']['schema']
            schema['required'] = ['private_find', 'no_sources', 'collection_id', 'profile_id',
                                  'profile_revision', 'want']
            schema['properties']['budget']['additionalProperties'] = False
            for name in ('private_find', 'no_sources'):
                schema['properties'][name]['enum'] = [True]
            count = {'type': 'integer', 'minimum': 0}
            counts = {'type': 'object', 'additionalProperties': count}
            props = {'plan_id': {'type': 'string', 'pattern': '^[a-f0-9]{48}$'},
                     'as_of': {'type': 'number'}, 'expires_at': {'type': 'number'},
                     'members': count, 'excluded': counts, 'selected': count, 'evidence': counts,
                     'already_satisfied': count, 'missing': count, 'needs_measurement': count,
                     'minimum_new_passes': count, 'candidate_shortfall': count,
                     'budget': {'type': 'object', 'additionalProperties': {'type': 'number'}}}
            out['responses']['200']['content']['application/json']['schema'].update(
                required=list(props), properties=props)
            props.update(advance_from={'type': 'string', 'pattern': '^job-[0-9a-f]{16}$'},
                         carried=count, queue_want=count,
                         budget_remaining={'type': 'object', 'additionalProperties': {'type': 'number'}})
        if self.operation == 'jobs.progress':
            out['parameters'] = [{
                'name': 'ids', 'in': 'query', 'required': True, 'style': 'form', 'explode': False,
                'schema': {'type': 'array', 'minItems': 1, 'maxItems': BATCH_LIMIT, 'uniqueItems': True,
                           'items': {'type': 'string', 'pattern': ID_PATTERN.pattern, 'maxLength': 128}},
                'description': 'Comma-separated job IDs in response order',
            }, {
                'name': 'wait_s', 'in': 'query', 'required': False,
                'schema': {'type': 'number', 'minimum': 0, 'maximum': PROGRESS_WAIT_MAX, 'default': 0},
                'description': 'Wait for a changed snapshot only when If-None-Match matches',
            }, {
                'name': 'If-None-Match', 'in': 'header', 'required': False,
                'schema': {'type': 'string'}, 'description': 'Quoted ETag of the previous snapshot',
            }]
            count = {'type': 'integer', 'minimum': 0}
            totals = dict.fromkeys(('total', 'finished', 'unfinished'), count)
            progress = dict(totals, last_seq=count, by_state={'type': 'object', 'additionalProperties': count})
            item = {'id': {'type': 'string'}, 'status': {'type': 'integer', 'enum': [200, 404]},
                    'code': {'type': 'string'}, 'kind': {'type': 'string'}, 'state': {'type': 'string'},
                    'progress': {'type': 'object', 'required': list(progress), 'properties': progress}}
            out['responses']['200']['content']['application/json']['schema'].update(
                required=['requested', 'visible', 'totals', 'items'], properties={
                    'requested': count, 'visible': count,
                    'totals': {'type': 'object', 'required': list(totals), 'properties': totals},
                    'items': {'type': 'array', 'minItems': 1, 'maxItems': BATCH_LIMIT,
                              'items': {'type': 'object', 'required': ['id', 'status'], 'properties': item}},
                })
        if self.operation == 'jobs.batch':
            schema = out['requestBody']['content']['application/json']['schema']
            schema['required'] = ['action', 'job_ids']
            schema['properties']['job_ids'].update(uniqueItems=True, items={
                'type': 'string', 'pattern': ID_PATTERN.pattern, 'maxLength': 128})
            out['responses']['200']['content']['application/json']['schema'].update(
                required=['action', 'items'], properties={
                    'action': {'type': 'string', 'enum': list(BATCH_ACTIONS)},
                    'items': {'type': 'array', 'minItems': 1, 'maxItems': BATCH_LIMIT, 'items': {
                        'type': 'object', 'required': ['job_id', 'status'], 'properties': {
                            'job_id': {'type': 'string'}, 'status': {'type': 'integer', 'enum': [200, 404, 409]},
                            'state': {'type': 'string'}, 'changed': {'type': 'boolean'}, 'code': {'type': 'string'},
                        }}},
                })
        notes = []
        if self.operation == 'jobs.progress':
            for option in self.query:
                if option.name not in ('ids', 'wait_s'):
                    schema = option.spec()
                    if option.name == 'max_latency_ms':
                        schema['exclusiveMinimum'] = 0
                    out['parameters'].append(dict(name=option.name, required=False, schema=schema,
                                                  **{'in': 'query'}))
            notes.append('With eta=true, include a forecast for each visible run in this snapshot. '
                         'Other items are unchanged. Supports If-None-Match and wait_s. '
                         'Incompatible with matches=true')
            notes.append('With matches=true, read current private search matches from one database snapshot. '
                         'Each visible job must be a private search. Sort and time filters apply to each '
                         'queue before its goal. Optional match_limit caps each returned goal. '
                         'At most 1000 addresses in total. Use the same selection with If-None-Match and wait_s')
            notes.append('With matches=true and until_unique=N, return a single union of N distinct addresses '
                         'instead of per-job matches. Every job must be visible or the request fails with 404. '
                         'match_limit defaults to N. Optional min_per_job=M reserves M distinct addresses per job. '
                         'The combined minima must fit N and the effective job limits must cover the request')
        if self.operation == 'jobs.get':
            notes.append('Use recovery=true separately to inspect a protected private queue and saved service '
                         'outcomes. No checks are sent. Eligibility is revalidated by the worker on resume')
            out['parameters'].append({
                'name': 'If-None-Match', 'in': 'header', 'required': False,
                'schema': {'type': 'string'},
                'description': 'ETag from this progress or private matches request. On 304 keep the original matches.as_of.',
            })
            notes.append('With matches=true, validators depend on current permissions and measurement validity. '
                         'Omit eta for conditional match reads. With matches=true and progress=true, wait_s '
                         'allows a conditional GET to wait for a change or an expiry on an active job.')
            notes.append('Only with matches=true on a private search, sort=latency puts measured items first, '
                         'fastest first, preserving reused and address order on ties. Positive max_latency_ms '
                         'requires a timing at or below the limit. min_valid_seconds requires strictly more '
                         'remaining validity. All three apply before each queue and overall goal')
            filters = next(p for p in parameters if p['name'] == 'filter')['schema']['properties']
            filters['max_latency_ms']['exclusiveMinimum'] = 0
        if self.operation in ('jobs.get', 'jobs.progress'):
            notes.append('With matches=true, stable_only=true uses visible saved history before each queue goal '
                         'and any union. Require five confirmed checks in seven days, at least 80% passes among '
                         'the latest ten and a latest pass under 24 hours old. No new checks are sent')
            stability = dict(stable_only={'const': True}, history_until={
                'type': 'number', 'description': 'Exclusive Unix time to refresh the rating, independent of valid_until.'})
            count = {'type': 'integer', 'minimum': 0}
            fields = dict(proxy={'type': 'string'}, country={'type': ['string', 'null']},
                          checked_at={'type': 'number'}, valid_until={'type': 'number'}, reused={'type': 'boolean'})
            item = {'type': 'object', 'required': list(fields),
                    'properties': dict(fields, latency_ms={'type': 'number', 'minimum': 0})}
            snapshot = dict(as_of={'type': 'number'}, found=count, missing=count, reused=count,
                            items={'type': 'array', 'maxItems': 1000, 'items': item})
            answer = out['responses']['200']['content']['application/json']['schema']
            if self.operation == 'jobs.progress':
                answer['properties']['match_scope'] = {
                    'type': 'string', 'pattern': '^[0-9a-f]{64}$',
                    'description': ('With matches=true and all IDs visible, identifies the workspace and ordered '
                                    'private jobs across progress changes. Use the ETag for conditional reads.')}
                winner = dict(item, required=[*item['required'], 'job_id'],
                              properties=dict(item['properties'], job_id={'type': 'string'}))
                union = dict(snapshot, type={'const': 'matches.union'}, ready={'type': 'boolean'},
                             items=dict(snapshot['items'], items=winner))
                answer['properties']['union'] = {
                    'type': 'object', 'required': list(union), 'properties': dict(union, **stability),
                    'description': ('Only with until_unique. Items are empty unless ready. Found counts distinct '
                                    'addresses up to the goal. Missing may be zero when a job minimum fails.')}
                answer = answer['properties']['items']['items']
            answer.setdefault('properties', {})['matches'] = {
                'type': 'object', 'required': list(snapshot), 'properties': dict(snapshot, **stability)}
            answer['properties']['staged'] = {'$ref': '#/components/schemas/StagedProgress'}
            if self.operation == 'jobs.get':
                samples = {'type': 'object', 'required': ['finding', 'event'], 'properties': {
                    'finding': {'type': 'string'}, 'event': {'type': ['string', 'null']}}}
                history = {'type': 'object', 'required': ['incidents', 'recoveries', 'windows'], 'properties': {
                    'incidents': count, 'recoveries': count,
                    'windows': {'type': 'array', 'maxItems': 20, 'items': samples}}}
                answer['properties']['recovery'] = {
                    'type': 'object', 'required': ['status'],
                    'properties': {
                        'status': {'enum': ['not_recorded', 'changed', 'eligible', 'history', 'rate', 'spent', 'wait']},
                        'until': {'type': 'number'}, 'finished': count, 'total': count,
                        'remaining': {'type': 'object', 'properties': {
                            'requests': count, 'bytes': count, 'seconds': {'type': 'number', 'minimum': 0}}},
                        'services': {'type': 'array', 'maxItems': 20, 'items': history}}}
            seconds = {'type': ['number', 'null'], 'minimum': 0}
            reason = {'type': ['string', 'null']}
            answer['properties']['eta'] = {
                'type': 'object',
                'description': ('Run forecasts in seconds with eta=true. Goal and queue estimates refer to '
                                'checks. A null estimate has a reason. Staged TXT reading may overlap checks.'),
                'properties': {'eta_goal_s': seconds, 'eta_goal_reason': reason,
                               'eta_queue_s': seconds, 'eta_queue_reason': reason,
                               'staged': {'$ref': '#/components/schemas/StagedReadEstimate'}}}
        if self.operation in ('collections.matches', 'collections.matches_batch'):
            notes.append('Requires an API key with collections.read, read.results and read.results.detail. '
                         'Current saved private results only. A shortfall never creates a job or makes a network request')
            if self.operation == 'collections.matches':
                out['parameters'].append({
                    'name': 'If-None-Match', 'in': 'header', 'required': False,
                    'schema': {'type': 'string'},
                    'description': 'Weak ETag of a previous selection. A 304 retains its original as_of and elapsed_s.',
                })
                filters = next(p for p in parameters if p['name'] == 'filter')['schema']['properties']
            else:
                notes.append('One read-only snapshot. Groups retain request order and may share addresses. '
                             f'The sum of want must not exceed {MATCH_TOTAL_LIMIT}. '
                             'Each max_items defaults to 5000 and must cover want')
                request = out['requestBody']['content']['application/json']['schema']
                request['required'] = ['profile_id', 'profile_revision', 'groups']
                filters = {field.name: field.spec() for field in MATCH_FILTERS}
                request['properties']['groups']['items'] = {
                    'type': 'object', 'additionalProperties': False, 'required': ['want'], 'properties': filters}
            notes.append('A positive max_latency_ms requires a recorded measurement within the limit. '
                         'sort=latency puts the fastest results first and unknown timings last. '
                         'stable_only requires five confirmed checks in seven days, at least 80% passes among '
                         'the latest ten and a latest confirmed success less than 24 hours old.')
            filters['max_latency_ms']['exclusiveMinimum'] = 0
            count = {'type': 'integer', 'minimum': 0}
            fields = dict(proxy={'type': 'string'}, country={'type': ['string', 'null']},
                          checked_at={'type': 'number'}, valid_until={'type': 'number'}, reused={'const': True})
            result = out['responses']['200']['content']['application/json']['schema']
            group = dict(requested=count, found=count, missing=count, eligible=count, max_items=count,
                         min_valid_seconds=count, items={'type': 'array', 'maxItems': MATCH_TOTAL_LIMIT, 'items': {
                             'type': 'object', 'required': list(fields),
                             'properties': dict(fields, latency_ms={'type': 'number', 'minimum': 0})}})
            snapshot = dict(cached_only={'const': True}, as_of={'type': 'number'})
            if self.operation == 'collections.matches':
                result.update(required=['cached_only', 'as_of', 'requested', 'found', 'missing', 'items'],
                              properties=dict(snapshot, stable_only={'const': True}, **group))
            else:
                group.update(goal_met={'type': 'boolean'}, reused=count, protocol=filters['protocol'],
                             countries={'type': 'array', 'items': {'type': 'string'}})
                groups = {'type': 'array', 'minItems': 1, 'maxItems': MATCH_GROUP_LIMIT, 'items': {
                    'type': 'object', 'required': list(group),
                    'properties': dict(group, stable_only={'const': True}, sort=filters['sort'],
                                       max_latency_ms=filters['max_latency_ms'])}}
                snapshot.update(collection_id={'type': 'string'}, profile_id={'type': 'string'},
                                profile_revision={'type': 'integer'}, requests={'const': 0}, bytes={'const': 0},
                                elapsed_s={'type': 'number'}, groups=groups)
                result.update(required=list(snapshot), properties=snapshot)
        if self.operation == 'checks.plan':
            notes.append('Requires jobs.submit and read.results. No probes or source requests. '
                         'Confirm within 60 seconds by adding plan_id and confirm_plan=true to the same body on checks.run.')
        if self.operation in ('checks.plan', 'checks.run'):
            advance = out['requestBody']['content']['application/json']['schema']['properties']['advance_from']
            advance.update(pattern='^job-[0-9a-f]{16}$',
                           description='Last completed private queue. Repeat the original plan options. '
                           'Requires jobs.read, a new preview and confirmation. Shares the original budget.')
        if self.mutating:
            notes.append('mutation: Idempotency-Key is required, If-Match or body revision '
                         'guards concurrent changes')
        if self.async_job:
            notes.append('long operation: 202 with a job id, the request is not held')
        if self.sse:
            notes.append('text/event-stream with the same cursor scheme as the listings')
        if self.legacy_token:
            notes.append('deprecated compatibility path: ?token= is accepted for reads only')
        if self.sensitive:
            notes.append('extra permission needed: ' + ', '.join(
                f'{name} requires {permission}' for name, permission in self.sensitive))
        if notes:
            out['description'] = '. '.join(notes)
        return out

    def responses(self):
        codes = ['400', '401', '403', '404', '429'] if not self.mutating else [
            '400', '401', '403', '404', '409', '413', '429']
        if self.operation == 'jobs.progress':
            codes.extend(('409', '503'))
        if self.operation == 'collections.matches':
            codes.append('503')
        if self.operation == 'collections.matches_batch':
            codes.extend(('413', '503'))
        if self.operation == 'checks.plan':
            codes = ['400', '401', '403', '404', '409', '413', '429', '503']
        if self.sse:
            return {'200': {'description': 'event stream, text/event-stream'},
                    **{code: error_response() for code in codes}}
        success = '202' if self.async_job else '200'
        result = {success: {'description': 'job id and location' if self.async_job else 'result',
                            'content': {'application/json': {'schema': {'type': 'object'}}}}}
        if self.paginated or self.operation in ('jobs.progress', 'jobs.get', 'collections.matches'):
            result['304'] = {'description': 'not modified, see ETag'}
        return {**result, **{code: error_response() for code in codes}}


def error_response():
    return {'description': 'documented error with a stable E_* code',
            'content': {'application/json': {'schema': {'$ref': '#/components/schemas/Error'}}}}


PAGE_QUERY = (Field('cursor', 'string', max_len=512),
              Field('limit', 'int', minimum=1, maximum=MAX_PAGE_LIMIT))
SOURCE_QUERY = (Field('cursor', 'string', max_len=512),
                Field('limit', 'int', minimum=1, maximum=500),
                Field('offset', 'int', minimum=0, maximum=100000),
                Field('q', 'string', max_len=200),
                *(Field(name, 'string', max_len=100) for name in
                  ('set', 'category', 'protocol', 'format', 'access', 'state', 'sort')))
COLLECTION_FIELD = Field('collection_id', 'string', max_len=128)
BATCH_ACTIONS = ('pause', 'resume', 'cancel')
BATCH_LIMIT = 50
PROGRESS_WAIT_MAX = 15
JOB_BATCH_BODY = (Field('action', required=True, choices=BATCH_ACTIONS),
                  Field('job_ids', 'list', required=True, min_items=1, max_items=BATCH_LIMIT))


def progress_ids(value):
    if not isinstance(value, str) or not 1 <= len(value) <= BATCH_LIMIT * 129 - 1:
        raise field_error('ids', 'expected a bounded comma-separated list of job IDs')
    ids = value.split(',')
    if (len(ids) > BATCH_LIMIT or len(ids) != len(set(ids))
            or any(not ID_PATTERN.fullmatch(job_id) for job_id in ids)):
        raise field_error('ids', f'expected 1 to {BATCH_LIMIT} distinct job IDs')
    return ids


def validate_job_batch(data):
    """Reject the entire malformed selection before the first state change."""
    body = validate_object(JOB_BATCH_BODY, data)
    ids = body['job_ids']
    if any(type(value) is not str or not ID_PATTERN.fullmatch(value) for value in ids):
        raise field_error('job_ids', 'expected valid job identifiers')
    if len(set(ids)) != len(ids):
        raise field_error('job_ids', 'duplicate job identifier')
    return body


def canon_sorts():
    """Closed sort list, taken from the engine so API and CLI cannot diverge."""
    try:
        from .proxytool import SORTS
        return tuple(SORTS)
    except Exception:  # pragma: no cover - only when the engine is unavailable
        return ('recommended', 'quality', 'speed', 'stability', 'uptime', 'bandwidth')


def canon_protocols():
    try:
        from .proxytool import PROTOCOLS
        return tuple(PROTOCOLS)
    except Exception:  # pragma: no cover
        return ('all', 'http', 'https', 'socks4', 'socks5')


def sort_fields():
    return (Field('sort', 'string', choices=canon_sorts(), default=None),
            Field('max_age_seconds', 'int', minimum=0, maximum=30 * 86400),
            Field('include_unknown', 'bool'),
            Field('include_stale', 'bool'))


STABLE_ONLY = Field('stable_only', 'bool')
STABILITY_GRANT = (('stable_only', 'read.results.detail'),)

MATCH_GROUP_LIMIT = 8
MATCH_TOTAL_LIMIT = 1000
MATCH_PROFILE = (Field('profile_id', max_len=128, required=True),
                 Field('profile_revision', 'int', minimum=1, maximum=2**31 - 1, required=True))
MATCH_FILTERS = (Field('want', 'int', minimum=1, maximum=MATCH_TOTAL_LIMIT, required=True),
                 Field('countries', max_len=512), Field('protocol', choices=canon_protocols()),
                 Field('min_valid_seconds', 'int', minimum=0, maximum=86400, default=0),
                 Field('max_latency_ms', 'float', minimum=0, maximum=600000),
                 Field('sort', choices=('latency',)), STABLE_ONLY,
                 Field('max_items', 'int', minimum=1, maximum=5000, default=5000))
MATCH_BATCH_BODY = MATCH_PROFILE + (Field('groups', 'list', required=True, min_items=1, max_items=MATCH_GROUP_LIMIT),)


def validate_match_batch(data):
    """Validate all selections before opening a private snapshot."""
    body = validate_object(MATCH_BATCH_BODY, data)
    groups = []
    for index, group in enumerate(body['groups']):
        location = f'groups[{index}]'
        try:
            if isinstance(group, dict) and 'stable_only' in group and type(group['stable_only']) is not bool:
                raise field_error('stable_only', 'expected a boolean')
            groups.append(validate_object(MATCH_FILTERS, group, location))
        except ApiError as exc:
            exc.details['where'] = location
            raise
    if sum(group['want'] for group in groups) > MATCH_TOTAL_LIMIT:
        raise field_error('groups', f'combined want must be <= {MATCH_TOTAL_LIMIT}')
    return dict(body, groups=groups)


# These are per-job ceilings. An API caller may reduce the checker's
# default concurrency and pacing without changing the server's own quotas.
CHECK_LIMITS = (Field('max_per_host', 'int', minimum=1, maximum=20),
                Field('workers', 'int', minimum=1, maximum=128),
                Field('rate', 'int', minimum=1, maximum=100))
CHECK_BODY = (COLLECTION_FIELD,
              Field('profile_id', 'string', max_len=128),
              Field('profile_revision', 'int', minimum=1),
              Field('mode', 'string', choices=('collect_only', 'tcp', 'basic', 'full')),
              Field('want', 'int', minimum=1, maximum=100000),
              Field('max_seconds', 'int', minimum=1, maximum=86400),
              Field('budget', 'object', shape=(Field('max_requests', 'int', minimum=1),
                                               Field('max_bytes', 'int', minimum=1),
                                               Field('max_items', 'int', minimum=1),
                                               Field('max_seconds', 'int', minimum=1),
                                               Field('max_cost', 'float', minimum=0))),
              Field('notes', 'string', max_len=512))
# Only multi-address checks can count distinct hosts or pause between ports.
# The API worker does not run an exit judge.
CHECK_SEARCH_BODY = CHECK_BODY + CHECK_LIMITS + (
    Field('protocol', 'string', choices=canon_protocols()),
    Field('count_what', choices=('endpoint', 'ip')),
    Field('cancel_on_goal', 'bool'),
    Field('min_host_interval_s', 'float', minimum=0, maximum=86400),
)
CHECK_REUSE_BODY = CHECK_SEARCH_BODY + (Field('reuse_fresh', 'bool'),)
RUN_BODY = CHECK_REUSE_BODY + (
    Field('local_input_ids', 'list', min_items=1, max_items=128),
    Field('require_robots', 'bool', allow_bool_strings=False),
    Field('private_find', 'bool', allow_bool_strings=False),
    Field('plan_id', max_len=48),
    Field('advance_from', max_len=20),
    Field('confirm_plan', 'bool', allow_bool_strings=False),
    Field('countries', 'string', max_len=512),
    Field('no_sources', 'bool', allow_bool_strings=False),
    Field('check_as_collected', 'bool', allow_bool_strings=False),
    Field('prioritize_sources', 'bool'),
    Field('collect_budget', 'object', shape=(Field('max_requests', 'int', minimum=1),
                                            Field('max_bytes', 'int', minimum=1),
                                            Field('max_items', 'int', minimum=1))),
)
PRIVATE_PLAN_BODY = (
    Field('advance_from', max_len=20),
    Field('private_find', 'bool', allow_bool_strings=False),
    Field('no_sources', 'bool', allow_bool_strings=False),
    COLLECTION_FIELD, Field('profile_id', max_len=128), Field('profile_revision', 'int', minimum=1, maximum=2**31 - 1),
    Field('want', 'int', minimum=1, maximum=1000),
    Field('countries', max_len=512), Field('protocol', choices=canon_protocols()),
    Field('workers', 'int', minimum=1, maximum=64), Field('rate', 'int', minimum=1, maximum=100),
    Field('max_seconds', 'int', minimum=1, maximum=86400),
    Field('budget', 'object', shape=(Field('max_items', 'int', minimum=1, maximum=5000),
                                     Field('max_requests', 'int', minimum=1, maximum=1000000),
                                     Field('max_bytes', 'int', minimum=1, maximum=1024**3),
                                     Field('max_seconds', 'int', minimum=1, maximum=86400))),
)
#: One cohort of F21: a window, one profile revision and one admission
#: threshold.  A comparison is only meaningful inside one of these, and the
#: route that takes several says so instead of averaging them.
COHORT_FIELDS = (Field('start', 'float', minimum=0), Field('end', 'float', minimum=0),
                 Field('profile_id', 'string', max_len=128),
                 Field('profile_revision', 'int', minimum=1),
                 Field('collection_id', 'string', max_len=128),
                 Field('min_success', 'float', minimum=0, maximum=1),
                 Field('label', 'string', max_len=128))
#: The three F21 routes share one body so the same question cannot be answered
#: with different terms depending on which route the client happened to pick.
COMPARE_BODY = (Field('sources', 'list', required=True, min_items=1, max_items=256,
                      max_len=128),
                Field('start', 'float', minimum=0), Field('end', 'float', minimum=0),
                Field('profile_id', 'string', max_len=128),
                Field('profile_revision', 'int', minimum=1),
                Field('collection_id', 'string', max_len=128),
                Field('min_success', 'float', minimum=0, maximum=1),
                Field('family_jaccard', 'float', minimum=0, maximum=1),
                Field('sample_floor', 'int', minimum=0, maximum=1000000),
                Field('survival', 'bool'),
                Field('survival_windows', 'int', minimum=2, maximum=64),
                Field('cohort', 'object', shape=COHORT_FIELDS))
KEY_BODY = (Field('name', 'string', required=True, max_len=128),
            Field('purpose', 'string', max_len=256),
            Field('permissions', 'list', required=True, max_items=32),
            Field('collections', 'list', max_items=256),
            Field('pools', 'list', max_items=256),
            Field('expires_at', 'float', minimum=0),
            Field('rate_limit_requests', 'int', minimum=1, maximum=100000),
            Field('rate_limit_window_seconds', 'int', minimum=1, maximum=86400),
            Field('concurrency', 'int', minimum=1, maximum=1024),
            Field('rotation_grace_seconds', 'int', minimum=0, maximum=86400, default=0))
SUBSCRIPTION_BODY = (Field('name', 'string', required=True, max_len=128),
                     Field('collection_id', 'string', max_len=128),
                     Field('expires_at', 'float', minimum=0),
                     Field('max_age_seconds', 'int', minimum=0, maximum=30 * 86400))

ROUTES = (
    # --- service ------------------------------------------------------------
    Route('GET', '/v1/service', 'service.state', 'read.status',
          'service version, queue and the pools allowed for this key', tags=('service',)),
    Route('GET', '/v1/version', 'service.version', None, 'product and API version',
          anonymous=True, tags=('service',)),
    Route('GET', '/v1/capabilities', 'service.capabilities', 'read.status',
          'what this installation supports, including the network model', tags=('service',)),
    Route('GET', '/v1/health', 'service.health', None, 'liveness without scope data',
          anonymous=True, tags=('service',)),
    Route('GET', '/v1/readiness', 'service.readiness', 'read.status',
          'readiness of the service layer', tags=('service',)),
    Route('GET', '/v1/queue', 'service.queue', 'read.status', 'queue depth and capacity',
          tags=('service',)),
    Route('GET', '/v1/audit', 'audit.list', 'admin.audit', 'local audit log of key operations',
          paginated=True, query=PAGE_QUERY, tags=('keys',)),

    # --- keys ---------------------------------------------------------------
    Route('GET', '/v1/keys', 'keys.list', 'admin.keys', 'list keys, never their secrets',
          paginated=True, query=PAGE_QUERY, tags=('keys',)),
    Route('POST', '/v1/keys', 'keys.create', 'admin.keys',
          'create a key; the secret is returned once and never again', mutating=True,
          body=KEY_BODY, tags=('keys',)),
    Route('GET', '/v1/keys/{id}', 'keys.get', 'admin.keys', 'one key with its metadata',
          tags=('keys',)),
    Route('PATCH', '/v1/keys/{id}', 'keys.update', 'admin.keys', 'rename or re-document a key',
          mutating=True, revisioned=True,
          body=(Field('name', 'string', max_len=128), Field('purpose', 'string', max_len=256),
                Field('expires_at', 'float', minimum=0),
                Field('revision', 'int', minimum=1)), tags=('keys',)),
    Route('POST', '/v1/keys/{id}/rotate', 'keys.rotate', 'admin.keys', 'rotate the secret of a key',
          mutating=True,
          body=(Field('rotation_grace_seconds', 'int', minimum=0, maximum=86400, default=0),),
          tags=('keys',)),
    Route('POST', '/v1/keys/{id}/revoke', 'keys.revoke', 'admin.keys',
          'revoke a key for good; its metadata and audit trail stay', mutating=True, body=(),
          tags=('keys',)),
    Route('POST', '/v1/keys/{id}/disable', 'keys.disable', 'admin.keys',
          'stop the use of a key without destroying it', mutating=True, body=(), tags=('keys',)),
    Route('POST', '/v1/keys/{id}/enable', 'keys.enable', 'admin.keys', 'enable a disabled key',
          mutating=True, body=(), tags=('keys',)),
    Route('DELETE', '/v1/keys/{id}', 'keys.delete', 'admin.keys', 'delete a revoked key',
          mutating=True, body=(), tags=('keys',)),
    Route('GET', '/v1/subscriptions', 'subscriptions.list', 'admin.keys', 'subscription secrets',
          paginated=True, query=PAGE_QUERY, tags=('keys',)),
    Route('POST', '/v1/subscriptions', 'subscriptions.create', 'admin.keys',
          'create a narrow read-only subscription secret with expiry', mutating=True,
          body=SUBSCRIPTION_BODY, tags=('keys',)),
    Route('POST', '/v1/subscriptions/{id}/revoke', 'subscriptions.revoke', 'admin.keys',
          'revoke a subscription secret', mutating=True, body=(), tags=('keys',)),

    # --- collections --------------------------------------------------------
    Route('GET', '/v1/collections', 'collections.list', 'collections.read',
          'collections inside the scope of the key', paginated=True, query=PAGE_QUERY,
          tags=('collections',)),
    Route('POST', '/v1/collections', 'collections.create', 'collections.write', 'create a collection',
          mutating=True,
          body=(Field('name', 'string', required=True, max_len=128),
                Field('kind', 'string', choices=('public', 'own'), default='own'),
                Field('allow_private', 'bool', default=False)), tags=('collections',)),
    Route('GET', '/v1/collections/{id}', 'collections.get', 'collections.read', 'one collection',
          scope=(('collection', 'id'),), tags=('collections',)),
    Route('PATCH', '/v1/collections/{id}', 'collections.update', 'collections.write',
          'rename or archive a collection', mutating=True, revisioned=True,
          scope=(('collection', 'id'),),
          body=(Field('name', 'string', max_len=128), Field('allow_private', 'bool'),
                Field('archived', 'bool'), Field('revision', 'int', minimum=1)),
          tags=('collections',)),
    Route('DELETE', '/v1/collections/{id}', 'collections.archive', 'collections.write',
          'archive a collection without deleting its members', mutating=True, revisioned=True,
          scope=(('collection', 'id'),), body=(Field('revision', 'int', minimum=1),),
          tags=('collections',)),
    Route('GET', '/v1/collections/{id}/matches', 'collections.matches', 'read.results.detail',
          'fresh saved matches for one private collection without scheduling checks',
          scope=(('collection', 'id'),), tags=('collections', 'results'),
          query=MATCH_PROFILE + MATCH_FILTERS),
    Route('POST', '/v1/collections/{id}/matches/batch', 'collections.matches_batch', 'read.results.detail',
          'compare saved private matches from one collection and profile in a single read',
          scope=(('collection', 'id'),), tags=('collections', 'results'), body=MATCH_BATCH_BODY),
    Route('GET', '/v1/collections/{id}/members', 'collections.members', 'collections.read',
          'members of one collection', paginated=True, query=PAGE_QUERY,
          scope=(('collection', 'id'),), tags=('collections',)),
    Route('POST', '/v1/collections/{id}/members', 'collections.member_add', 'collections.write',
          'add an endpoint to a collection', mutating=True, scope=(('collection', 'id'),),
          body=(Field('endpoint', 'string', required=True, max_len=512),
                Field('origin', 'string', max_len=64, default='manual')), tags=('collections',)),
    Route('DELETE', '/v1/collections/{id}/members/{endpoint_id}', 'collections.member_remove',
          'collections.write', 'remove a member of one collection only', mutating=True,
          scope=(('collection', 'id'),), body=(), tags=('collections',)),
    # ``allow_private_endpoints`` is the same explicit, recorded choice the CLI
    # has as ``--allow-private-endpoints``: without it ``importer.DEFAULT_POLICY``
    # refuses hostnames, private addresses and the RFC 5737 ranges, so a user's
    # own gateway list was accepted by the form and dropped by the importer.
    # The choice is written to the audit log.
    Route('POST', '/v1/collections/{id}/imports/preview', 'imports.preview', 'import.read',
          'validate an import without changing anything', scope=(('collection', 'id'),),
          body=(Field('format', 'string', choices=('txt', 'uri', 'csv', 'json'), default='txt'),
                Field('stage_for_run', 'bool', allow_bool_strings=False),
                Field('content', 'string', required=True, max_len=8 * 1024 * 1024),
                Field('allow_private_endpoints', 'bool'),
                Field('mapping', 'object', shape=(Field('endpoint', 'string', max_len=64),
                                                  Field('country', 'string', max_len=64)))),
          tags=('collections',)),
    Route('POST', '/v1/collections/{id}/imports', 'imports.commit', 'import.commit',
          'commit an import into one collection', mutating=True, async_job=True,
          scope=(('collection', 'id'),),
          body=(Field('format', 'string', choices=('txt', 'uri', 'csv', 'json'), default='txt'),
                Field('stage_for_run', 'bool', allow_bool_strings=False),
                Field('content', 'string', required=True, max_len=8 * 1024 * 1024),
                Field('mode', 'string', choices=('merge', 'replace'), default='merge'),
                Field('allow_private_endpoints', 'bool'),
                Field('allow_partial', 'bool'),
                Field('revision', 'int', minimum=1), Field('preview_digest', 'string', max_len=128)),
          tags=('collections',)),
    Route('POST', '/v1/collections/{id}/merge', 'collections.merge', 'collections.write',
          'merge the members of another collection into this one', mutating=True, async_job=True,
          scope=(('collection', 'id'), ('collection', 'from_collection_id')),
          body=(Field('from_collection_id', 'string', required=True, max_len=128),
                Field('revision', 'int', minimum=1)), tags=('collections',)),
    Route('POST', '/v1/collections/{id}/replace', 'collections.replace', 'collections.write',
          'replace the members of one collection', mutating=True, async_job=True,
          scope=(('collection', 'id'),),
          body=(Field('format', 'string', choices=('txt', 'uri', 'csv', 'json'), default='txt'),
                Field('content', 'string', required=True, max_len=8 * 1024 * 1024),
                Field('allow_private_endpoints', 'bool'),
                Field('revision', 'int', minimum=1)), tags=('collections',)),

    # --- sources ------------------------------------------------------------
    Route('GET', '/v1/sources/catalog', 'sources.catalog', 'sources.read',
          'catalog with an honest support status per entry', paginated=True,
          query=SOURCE_QUERY, tags=('sources',)),
    Route('GET', '/v1/sources', 'sources.list', 'sources.read', 'configured sources',
          paginated=True, query=SOURCE_QUERY, tags=('sources',)),
    Route('GET', '/v1/sources/{id}', 'sources.get', 'sources.read', 'one source with provenance',
          tags=('sources',)),
    Route('POST', '/v1/sources', 'sources.create', 'sources.write', 'define a custom source',
          mutating=True,
          body=(Field('url', 'string', required=True, max_len=2048),
                Field('format', 'string', required=True,
                      choices=('text', 'json', 'csv', 'page_json', 'html')),
                Field('collection_id', 'string', max_len=128),
                Field('interval_minutes', 'int', minimum=1, maximum=10080),
                Field('max_bytes', 'int', minimum=1, maximum=1024 * 1024 * 1024)),
          tags=('sources',)),
    Route('PATCH', '/v1/sources/{id}', 'sources.update', 'sources.write',
          'update a source definition', mutating=True, revisioned=True,
          body=(Field('url', 'string', max_len=2048),
                Field('format', 'string', choices=('text', 'json', 'csv', 'page_json', 'html')),
                Field('interval_minutes', 'int', minimum=1, maximum=10080),
                Field('max_bytes', 'int', minimum=1, maximum=1024 * 1024 * 1024),
                Field('revision', 'int', minimum=1)), tags=('sources',)),
    Route('POST', '/v1/sources/{id}/enable', 'sources.enable', 'sources.write', 'enable a source',
          mutating=True, body=(), tags=('sources',)),
    Route('POST', '/v1/sources/{id}/disable', 'sources.disable', 'sources.write', 'disable a source',
          mutating=True, body=(), tags=('sources',)),
    Route('POST', '/v1/sources/{id}/refresh/preview', 'sources.refresh_preview', 'sources.read',
          'what a refresh would fetch, without fetching', body=(), tags=('sources',)),
    Route('POST', '/v1/sources/{id}/refresh', 'sources.refresh', 'sources.write',
          'schedule a refresh job', mutating=True, async_job=True,
          body=(Field('collection_id', 'string', max_len=128), Field('delta', 'bool'),
                Field('force', 'bool')), tags=('sources',)),
    Route('GET', '/v1/sources/{id}/refresh/{job_id}', 'sources.refresh_status', 'sources.read',
          'state of a refresh job', tags=('sources',)),
    # F21: the comparison.  These are reads -- nothing is collected, nothing is
    # measured and no address is contacted -- so they need ``sources.read`` and
    # answer 200 with the report rather than 202 with a job id.
    Route('POST', '/v1/sources/compare', 'sources.compare', 'sources.read',
          'compare publishers inside one cohort: overlap, unique contribution, cost, bias',
          body=COMPARE_BODY, tags=('sources',)),
    Route('POST', '/v1/sources/compare/suppliers', 'sources.compare_suppliers', 'sources.read',
          'compare two of your own suppliers on identical terms',
          body=COMPARE_BODY + (Field('left', 'string', required=True, max_len=128),
                               Field('right', 'string', required=True, max_len=128)),
          tags=('sources',)),
    Route('POST', '/v1/sources/compare/cohorts', 'sources.compare_cohorts', 'sources.read',
          'compare the same sources across several windows, and say why they are not one number',
          body=COMPARE_BODY + (Field('cohorts', 'list', required=True, min_items=2, max_items=32,
                                     shape=COHORT_FIELDS),),
          tags=('sources',)),

    # --- profiles -----------------------------------------------------------
    Route('GET', '/v1/profiles/presets', 'profiles.presets', 'profiles.read',
          'preset target sets available for a profile', tags=('profiles',)),
    Route('GET', '/v1/profiles', 'profiles.list', 'profiles.read', 'named profiles and revisions',
          paginated=True, query=PAGE_QUERY, tags=('profiles',)),
    Route('POST', '/v1/profiles', 'profiles.create', 'profiles.write', 'create a profile',
          mutating=True,
          body=(Field('name', 'string', required=True, max_len=128),
                Field('targets', 'list', required=True, min_items=1, max_items=64),
                Field('rule', 'string', choices=('all', 'any', 'at_least_k'), default='all'),
                Field('k', 'int', minimum=1, maximum=64),
                Field('max_age_seconds', 'int', minimum=0, maximum=30 * 86400),
                Field('connect_timeout_s', 'int', minimum=1, maximum=600),
                Field('timeout_s', 'int', minimum=1, maximum=600),
                Field('attempts', 'int', minimum=1, maximum=10),
                Field('max_bytes', 'int', minimum=1, maximum=1024 * 1024),
                Field('parent_id', 'string', max_len=128)), tags=('profiles',)),
    Route('GET', '/v1/profiles/{id}', 'profiles.get', 'profiles.read', 'one profile revision',
          tags=('profiles',)),
    Route('POST', '/v1/profiles/{id}/versions', 'profiles.update_version', 'profiles.write',
          'store a new revision of a profile', mutating=True,
          body=(Field('targets', 'list', max_items=64),
                Field('rule', 'string', choices=('all', 'any', 'at_least_k')),
                Field('k', 'int', minimum=1, maximum=64),
                Field('max_age_seconds', 'int', minimum=0, maximum=30 * 86400),
                Field('connect_timeout_s', 'int', minimum=1, maximum=600),
                Field('timeout_s', 'int', minimum=1, maximum=600),
                Field('attempts', 'int', minimum=1, maximum=10),
                Field('max_bytes', 'int', minimum=1, maximum=1024 * 1024),
                Field('revision', 'int', minimum=1)), tags=('profiles',)),
    Route('POST', '/v1/profiles/{id}/clone', 'profiles.clone', 'profiles.write', 'clone a profile',
          mutating=True, body=(Field('name', 'string', required=True, max_len=128),),
          tags=('profiles',)),
    Route('POST', '/v1/profiles/{id}/archive', 'profiles.archive', 'profiles.write',
          'archive a profile', mutating=True, body=(), tags=('profiles',)),
    Route('POST', '/v1/profiles/{id}/validate', 'profiles.validate', 'profiles.read',
          'validate a profile against the current rules', body=(), tags=('profiles',)),

    # --- checks and jobs ----------------------------------------------------
    Route('POST', '/v1/checks/collect', 'checks.collect', 'jobs.submit',
          'collect candidates as a job', mutating=True, async_job=True, body=CHECK_BODY,
          tags=('checks',)),
    Route('POST', '/v1/checks/plan', 'checks.plan', 'jobs.submit',
          'preview a private search using local measurements', body=PRIVATE_PLAN_BODY, tags=('checks',)),
    Route('POST', '/v1/checks/run', 'checks.run', 'jobs.submit',
          'check stored members only or check during or after collection', mutating=True, async_job=True,
          body=RUN_BODY, tags=('checks',)),
    Route('POST', '/v1/checks/check', 'checks.check', 'jobs.submit', 'check endpoints as a job',
          mutating=True, async_job=True, body=CHECK_REUSE_BODY, tags=('checks',)),
    Route('POST', '/v1/checks/recheck', 'checks.recheck', 'jobs.submit', 'recheck results as a job',
          mutating=True, async_job=True, body=CHECK_SEARCH_BODY, tags=('checks',)),
    Route('POST', '/v1/checks/quick-test', 'checks.quick_test', 'jobs.submit',
          'quick test one endpoint as a job, under the common policy', mutating=True, async_job=True,
          body=(COLLECTION_FIELD, Field('endpoint', 'string', required=True, max_len=512),
                Field('profile_id', 'string', max_len=128),
                Field('max_seconds', 'int', minimum=1, maximum=3600)) + CHECK_LIMITS, tags=('checks',)),
    Route('GET', '/v1/jobs', 'jobs.list', 'jobs.read', 'jobs inside the scope of the key',
          paginated=True, query=PAGE_QUERY + (Field('compact', 'bool'),), tags=('jobs',)),
    Route('POST', '/v1/jobs/batch', 'jobs.batch', 'jobs.control',
          'pause, resume or cancel an explicit list of jobs', mutating=True, body=JOB_BATCH_BODY, tags=('jobs',)),
    Route('GET', '/v1/jobs/progress', 'jobs.progress', 'jobs.read',
          'one compact progress snapshot for selected jobs',
          sensitive=(('matches', 'read.results'), ('matches', 'read.results.detail')),
          query=(Field('ids', required=True, max_len=BATCH_LIMIT * 129 - 1),
                 Field('eta', 'bool'), Field('matches', 'bool'), Field('match_limit', 'int', minimum=1, maximum=1000),
                 Field('until_unique', 'int', minimum=1, maximum=1000),
                 Field('min_per_job', 'int', minimum=1, maximum=1000),
                 Field('min_valid_seconds', 'int', minimum=0, maximum=86400), STABLE_ONLY,
                 Field('sort', choices=('latency',)), Field('max_latency_ms', 'float', minimum=0, maximum=600000),
                 Field('wait_s', 'float', minimum=0, maximum=PROGRESS_WAIT_MAX)), tags=('jobs',)),
    Route('GET', '/v1/jobs/{id}', 'jobs.get', 'jobs.read', 'one job with progress and scope',
          query=(Field('progress', 'bool'), Field('eta', 'bool'), Field('matches', 'bool'), Field('recovery', 'bool'),
                 Field('min_valid_seconds', 'int', minimum=0, maximum=86400), STABLE_ONLY,
                 Field('sort', choices=('latency',)), Field('max_latency_ms', 'float', minimum=0, maximum=600000),
                 Field('wait_s', 'float', minimum=0, maximum=PROGRESS_WAIT_MAX)), tags=('jobs',)),
    Route('POST', '/v1/jobs/{id}/pause', 'jobs.pause', 'jobs.control', 'pause a job',
          mutating=True, body=(), tags=('jobs',)),
    Route('POST', '/v1/jobs/{id}/resume', 'jobs.resume', 'jobs.control',
          'resume a job without widening its scope', mutating=True, body=(), tags=('jobs',)),
    Route('POST', '/v1/jobs/{id}/cancel', 'jobs.cancel', 'jobs.control', 'cancel a job',
          mutating=True, body=(), tags=('jobs',)),
    Route('POST', '/v1/jobs/{id}/retry', 'jobs.retry', 'jobs.control', 'retry a job as a new job',
          mutating=True, async_job=True, body=(), tags=('jobs',)),
    Route('GET', '/v1/jobs/{id}/results', 'jobs.results', 'read.results.detail',
          'committed checks in completion order, also requires jobs.read and read.results',
          sse=True, query=(Field('cursor', 'string', max_len=512),
                           Field('limit', 'int', minimum=1, maximum=MAX_PAGE_LIMIT),
                           Field('history', 'bool'),
                           Field('wait_s', 'float', minimum=0, maximum=10)),
          tags=('jobs',)),
    Route('GET', '/v1/jobs/{id}/events', 'jobs.events', 'jobs.read', 'events of one job stream',
          sse=True, query=(Field('cursor', 'string', max_len=512),
                           Field('limit', 'int', minimum=1, maximum=MAX_PAGE_LIMIT)),
          tags=('jobs',)),
    Route('GET', '/v1/events', 'events.system', 'jobs.read', 'events of the system stream',
          sse=True, query=(Field('stream', 'string', max_len=128),
                           Field('cursor', 'string', max_len=512),
                           Field('limit', 'int', minimum=1, maximum=MAX_PAGE_LIMIT)),
          tags=('jobs',)),

    # --- results ------------------------------------------------------------
    Route('GET', '/v1/results', 'results.list', 'read.results',
          'results of one scope with cursor pagination, filters and sort', paginated=True,
          legacy_token=True, sensitive=STABILITY_GRANT,
          query=PAGE_QUERY + sort_fields() + (
              Field('include_age', 'bool'), STABLE_ONLY,
              COLLECTION_FIELD, Field('profile_id', 'string', max_len=128),
              Field('profile_revision', 'int', minimum=1), Field('generation', 'string', max_len=128),
              Field('protocol', 'string', choices=canon_protocols(), default='all'),
              Field('country', 'string', max_len=64),
              Field('max_latency_ms', 'int', minimum=0, maximum=600000),
              Field('min_mbps', 'float', minimum=0),
              Field('anonymity', 'string',
                    choices=('any', 'transparent', 'anonymous', 'elite'), default='any'),
              Field('exclude_hosting', 'bool')), tags=('results',)),
    Route('GET', '/v1/results/random', 'results.random', 'read.results', 'random admissible results',
          legacy_token=True, sensitive=STABILITY_GRANT,
          query=sort_fields() + (Field('count', 'int', minimum=1, maximum=100, default=1),
                                 COLLECTION_FIELD, STABLE_ONLY),
          tags=('results',)),
    Route('GET', '/v1/results/top', 'results.top', 'read.results', 'best results of one scope',
          sensitive=STABILITY_GRANT,
          query=sort_fields() + (Field('count', 'int', minimum=1, maximum=MAX_PAGE_LIMIT, default=10),
                                 COLLECTION_FIELD, STABLE_ONLY), tags=('results',)),
    Route('GET', '/v1/results/selection', 'results.selection', 'read.results',
          'results of an explicit selection, bound to its own scope',
          query=sort_fields() + (Field('endpoint_ids', 'string', max_len=8192),
                                 Field('selection_id', 'string', max_len=128), COLLECTION_FIELD),
          tags=('results',)),
    Route('GET', '/v1/results/{id}', 'results.detail', 'read.results.detail',
          'one result with its verdict, age and admission reason', tags=('results',)),
    Route('GET', '/v1/results/{id}/observations', 'results.observations', 'read.results.detail',
          'observations of one result', paginated=True, query=PAGE_QUERY, tags=('results',)),

    # --- pools --------------------------------------------------------------
    Route('GET', '/v1/pools', 'pools.list', 'pools.read', 'pools allowed for the key',
          paginated=True, query=PAGE_QUERY, tags=('pools',)),
    Route('POST', '/v1/pools', 'pools.create', 'pools.write', 'create a named pool',
          mutating=True,
          body=(Field('name', 'string', required=True, max_len=128), COLLECTION_FIELD,
                Field('profile_id', 'string', max_len=128),
                Field('desired', 'int', minimum=1, maximum=100000, default=10),
                Field('reserve', 'int', minimum=0, maximum=100000, default=0),
                Field('minimum', 'int', minimum=0, maximum=100000, default=1),
                Field('policy', 'object', shape=(
                    Field('max_age_seconds', 'int', minimum=0, maximum=30 * 86400),
                    Field('countries', 'list', max_items=64), Field('exclude_hosting', 'bool'),
                    Field('cooldown_s', 'int', minimum=0, maximum=86400),
                    Field('quota', 'object', shape=(Field('max_cost', 'float', minimum=0),
                                                    Field('max_requests', 'int', minimum=1)))))),
          tags=('pools',)),
    Route('GET', '/v1/pools/{id}', 'pools.get', 'pools.read', 'one pool with its deficit reason',
          scope=(('pool', 'id'),), tags=('pools',)),
    Route('PATCH', '/v1/pools/{id}', 'pools.update', 'pools.write',
          'change target, reserve or policy', mutating=True, revisioned=True,
          scope=(('pool', 'id'),),
          body=(Field('name', 'string', max_len=128),
                Field('desired', 'int', minimum=1, maximum=100000),
                Field('reserve', 'int', minimum=0, maximum=100000),
                Field('minimum', 'int', minimum=0, maximum=100000),
                Field('policy', 'object', shape=(
                    Field('max_age_seconds', 'int', minimum=0, maximum=30 * 86400),
                    Field('countries', 'list', max_items=64), Field('exclude_hosting', 'bool'),
                    Field('cooldown_s', 'int', minimum=0, maximum=86400))),
                Field('revision', 'int', minimum=1)), tags=('pools',)),
    Route('POST', '/v1/pools/{id}/start', 'pools.start', 'pools.write', 'start maintaining a pool',
          mutating=True,
          body=(Field('watch', 'bool', default=True),
                Field('budget', 'object', shape=(Field('max_requests', 'int', minimum=1),
                                                Field('max_seconds', 'int', minimum=1)))),
          scope=(('pool', 'id'),), tags=('pools',)),
    # ``pause`` stops the pool *and* the watch that was started with it: the
    # two are one thing, and a loop that outlived the pool it maintains would
    # refill a pool the user believes is off.
    Route('POST', '/v1/pools/{id}/pause', 'pools.pause', 'pools.write', 'pause a pool',
          mutating=True, body=(), scope=(('pool', 'id'),), tags=('pools',)),
    # A refill reads stored rows and rewrites membership: it is a local, bounded
    # operation, not a measurement.  It used to be declared `async_job` and answer
    # 202 without touching the pool, so the job id pointed at nothing.
    Route('POST', '/v1/pools/{id}/refill', 'pools.refill', 'pools.write',
          'refill this pool from its collection and report what it can serve',
          mutating=True, scope=(('pool', 'id'),),
          body=(Field('budget', 'object', shape=(Field('max_requests', 'int', minimum=1),
                                                  Field('max_seconds', 'int', minimum=1))),),
          tags=('pools',)),
    Route('POST', '/v1/pools/{id}/recheck', 'pools.recheck', 'pools.write',
          'measure the pool collection again as a job', mutating=True, async_job=True,
          body=(Field('protocol', 'string', choices=('all', 'http', 'https', 'socks4', 'socks5')),
                Field('max_seconds', 'int', minimum=1, maximum=86400)),
          scope=(('pool', 'id'),), tags=('pools',)),
    Route('GET', '/v1/pools/{id}/members', 'pools.members', 'pools.read', 'members of a pool',
          paginated=True, query=PAGE_QUERY, scope=(('pool', 'id'),), tags=('pools',)),
    Route('GET', '/v1/pools/{id}/status', 'pools.status', 'pools.read',
          'state, deficit reasons and next attempt', scope=(('pool', 'id'),), tags=('pools',)),

    # --- gateway ------------------------------------------------------------
    Route('GET', '/v1/gateway/bindings', 'gateway.bindings', 'gateway.read',
          'listener and client bindings to pools and generations', tags=('gateway',)),
    Route('POST', '/v1/gateway/bindings', 'gateway.bind', 'gateway.write', 'bind a listener to a pool',
          mutating=True, revisioned=True,
          body=(Field('listener', 'string', required=True, max_len=128),
                Field('pool_id', 'string', required=True, max_len=128),
                Field('profile_id', 'string', max_len=128),
                Field('generation', 'string', max_len=128),
                Field('session_ttl_s', 'int', minimum=1, maximum=86400),
                Field('revision', 'int', minimum=1)), scope=(('pool', 'pool_id'),),
          tags=('gateway',)),
    Route('GET', '/v1/gateway/listeners', 'gateway.listeners', 'gateway.read',
          'listeners and their bind address', tags=('gateway',)),
    Route('GET', '/v1/gateway/sessions', 'gateway.sessions', 'gateway.read', 'session metadata',
          paginated=True, query=PAGE_QUERY, tags=('gateway',)),
    Route('GET', '/v1/gateway/config', 'gateway.config_get', 'gateway.read',
          'transport and concurrency configuration', tags=('gateway',)),
    Route('PATCH', '/v1/gateway/config', 'gateway.config_set', 'gateway.write',
          'change transport and concurrency configuration; bind addresses stay bounded',
          mutating=True, revisioned=True,
          body=(Field('listen_host', 'string', max_len=64),
                Field('listen_port', 'int', minimum=0, maximum=65535),
                Field('transports', 'list', max_items=8),
                Field('max_per_proxy', 'int', minimum=1, maximum=4096),
                Field('connect_timeout_s', 'int', minimum=1, maximum=600),
                Field('handshake_deadline_s', 'int', minimum=1, maximum=600),
                Field('session_ttl_s', 'int', minimum=1, maximum=86400),
                Field('revision', 'int', minimum=1)), guard='gateway_bind', tags=('gateway',)),

    # --- schedules ----------------------------------------------------------
    Route('GET', '/v1/schedules', 'schedules.list', 'schedules.read', 'schedules',
          paginated=True, query=PAGE_QUERY, tags=('schedules',)),
    Route('POST', '/v1/schedules', 'schedules.create', 'schedules.write', 'create a schedule',
          mutating=True, scope=(('pool', 'pool_id'),),
          body=(Field('name', 'string', required=True, max_len=128),
                Field('kind', 'string', required=True,
                      choices=('check', 'refill', 'recheck', 'export', 'source')),
                Field('pool_id', 'string', max_len=128), COLLECTION_FIELD,
                Field('interval_minutes', 'float', minimum=0.1, maximum=10080, required=True),
                Field('window', 'object', shape=(Field('from', 'string', max_len=16),
                                                 Field('to', 'string', max_len=16),
                                                 Field('timezone', 'string', max_len=64))),
                Field('quiet_hours', 'object', shape=(Field('from', 'string', max_len=16),
                                                      Field('to', 'string', max_len=16))),
                Field('budgets', 'object', shape=(Field('max_requests', 'int', minimum=1),
                                                  Field('max_bytes', 'int', minimum=1),
                                                  Field('max_seconds', 'int', minimum=1))),
                Field('enabled', 'bool', default=True)), tags=('schedules',)),
    Route('GET', '/v1/schedules/{id}', 'schedules.get', 'schedules.read', 'one schedule',
          tags=('schedules',)),
    Route('PATCH', '/v1/schedules/{id}', 'schedules.update', 'schedules.write', 'update a schedule',
          mutating=True, revisioned=True,
          body=(Field('name', 'string', max_len=128),
                Field('interval_minutes', 'float', minimum=0.1, maximum=10080),
                Field('window', 'object', shape=(Field('from', 'string', max_len=16),
                                                 Field('to', 'string', max_len=16),
                                                 Field('timezone', 'string', max_len=64))),
                Field('budgets', 'object', shape=(Field('max_requests', 'int', minimum=1),
                                                  Field('max_bytes', 'int', minimum=1),
                                                  Field('max_seconds', 'int', minimum=1))),
                Field('revision', 'int', minimum=1)), tags=('schedules',)),
    Route('DELETE', '/v1/schedules/{id}', 'schedules.delete', 'schedules.write', 'delete a schedule',
          mutating=True, body=(), tags=('schedules',)),
    Route('POST', '/v1/schedules/{id}/enable', 'schedules.enable', 'schedules.write',
          'enable a schedule', mutating=True, body=(), tags=('schedules',)),
    Route('POST', '/v1/schedules/{id}/disable', 'schedules.disable', 'schedules.write',
          'disable a schedule', mutating=True, body=(), tags=('schedules',)),
    Route('GET', '/v1/schedules/{id}/next-run', 'schedules.next_run', 'schedules.read',
          'next run with its timezone and window', tags=('schedules',)),
    Route('GET', '/v1/schedules/{id}/counters', 'schedules.counters', 'schedules.read',
          'counters of the last runs', tags=('schedules',)),

    # --- exports ------------------------------------------------------------
    Route('POST', '/v1/exports', 'exports.create', 'export.create',
          'create an export artifact as a job', mutating=True, async_job=True,
          body=(COLLECTION_FIELD, Field('profile_id', 'string', max_len=128),
                Field('profile_revision', 'int', minimum=1),
                Field('kind', 'string', default='selection',
                      choices=('published', 'selection', 'diagnostic')),
                Field('format', 'string', default='json',
                      choices=('json', 'txt', 'csv', 'pac', 'clash', 'singbox')),
                Field('endpoint_ids', 'string', max_len=8192),
                Field('include_secrets', 'bool', default=False)),
          sensitive=(('include_secrets', 'export.secret'),), tags=('exports',)),
    Route('GET', '/v1/exports/{id}', 'exports.status', 'read.export.artifact',
          'state of an export artifact', tags=('exports',)),
    Route('GET', '/v1/exports/{id}/compatibility', 'exports.compatibility', 'read.export.artifact',
          'which rows the target client cannot use and why', tags=('exports',)),
    Route('GET', '/v1/exports/{id}/download/{name}', 'exports.download', 'read.export.artifact',
          'download one file of the scope this artifact was created for',
          query=(Field('include_secrets', 'bool', default=False),), raw_body=True,
          sensitive=(('include_secrets', 'export.secret'),), tags=('exports',)),

    # --- reservations -------------------------------------------------------
    Route('POST', '/v1/reservations/acquire', 'reservations.acquire', 'pools.read',
          'take a lease on pool members with a TTL and a bounded count', mutating=True,
          scope=(('pool', 'pool_id'),),
          body=(Field('pool_id', 'string', required=True, max_len=128),
                Field('count', 'int', minimum=1, maximum=64, default=1),
                Field('ttl_s', 'int', minimum=1, maximum=86400, required=True),
                Field('profile_id', 'string', max_len=128),
                Field('max_age_seconds', 'int', minimum=0, maximum=30 * 86400),
                Field('exclude_hosting', 'bool', default=False)), tags=('reservations',)),
    Route('POST', '/v1/reservations/lease', 'reservations.lease', 'pools.read',
          'renew an existing lease', mutating=True, scope=(('pool', 'pool_id'),),
          body=(Field('lease_id', 'string', required=True, max_len=128),
                Field('pool_id', 'string', required=True, max_len=128),
                Field('ttl_s', 'int', minimum=1, maximum=86400, required=True)),
          tags=('reservations',)),
    Route('POST', '/v1/reservations/release', 'reservations.release', 'pools.read',
          'release a lease', mutating=True, scope=(('pool', 'pool_id'),),
          body=(Field('lease_id', 'string', required=True, max_len=128),
                Field('pool_id', 'string', required=True, max_len=128),
                Field('state', 'string', choices=('returned', 'lost', 'consumed'))),
          tags=('reservations',)),
    Route('POST', '/v1/reservations/feedback', 'reservations.feedback', 'pools.write',
          'bounded target-aware feedback; it never changes global reputation', mutating=True,
          scope=(('pool', 'pool_id'),),
          body=(Field('pool_id', 'string', required=True, max_len=128),
                Field('endpoint_id', 'string', required=True, max_len=128),
                Field('ok', 'bool', required=True),
                Field('latency_ms', 'int', minimum=0, maximum=600000),
                Field('target_id', 'string', max_len=128),
                Field('error_code', 'string', max_len=64)), tags=('reservations',)),
)


# Key management belongs to the key store, not to the service layer.
KEY_METHODS = {
    'keys.list': 'list_keys', 'keys.get': 'get_key', 'keys.create': 'create_key',
    'keys.update': 'update_key', 'keys.rotate': 'rotate_key', 'keys.revoke': 'revoke_key',
    'keys.disable': 'disable_key', 'keys.enable': 'enable_key', 'keys.delete': 'delete_key',
    'subscriptions.list': 'list_keys', 'subscriptions.create': 'create_key',
    'subscriptions.revoke': 'revoke_key', 'audit.list': 'read_audit',
}
# A subscription secret is a key whose rights the API narrows, never widens.
SUBSCRIPTION_PURPOSE = 'subscription'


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


# --------------------------------------------------------------------------
# the API
# --------------------------------------------------------------------------

def _redact(value, principal):
    """A subscription or legacy identity never sees private fields."""
    if principal is None or not principal.redacted:
        return value
    return _redact_fields(value)


_JSON_SCALAR_TYPES = frozenset((str, int, float, bool, type(None)))


def _redact_fields(value):
    """Apply the same field policy throughout a response, recursing only into containers."""
    if isinstance(value, dict):
        return {k: v if type(v) in _JSON_SCALAR_TYPES else _redact_fields(v)
                for k, v in value.items() if k not in REDACTED_FIELDS}
    if isinstance(value, list):
        return [item if type(item) in _JSON_SCALAR_TYPES else _redact_fields(item) for item in value]
    return value


#: The envelopes a service answer may put the object in.  The guard looks inside
#: them: the three artifact reads and every list answer `{"item": {...}}` or
#: `{"items": [...]}`, so a guard that only inspected the top level saw no
#: `collection_id` at all and let another collection's object through.
#: The list is explicit -- the walk is one level deep on purpose, not a search.
SCOPE_ENVELOPES = ('item', 'items')


def _names_out_of_scope(principal, body):
    """True when the answer names a collection or a pool the key does not cover."""
    if not isinstance(body, dict):
        return False
    for kind, key in (('collection', 'collection_id'), ('pool', 'pool_id')):
        value = body.get(key)
        if isinstance(value, str) and not principal.allows(kind, value):
            return True
    scope = body.get('scope')
    if isinstance(scope, dict):
        for kind, key in (('collection', 'collection_id'), ('pool', 'pool_id')):
            value = scope.get(key)
            if isinstance(value, str) and not principal.allows(kind, value):
                return True
        # A saved job carries its pool binding inside the frozen filters.
        # Check even a previously issued receipt against the current scope.
        filters = scope.get('filters')
        if principal.pools and isinstance(filters, dict):
            pool = filters.get('pool_id')
            if pool is not None:
                return not isinstance(pool, str) or not principal.allows('pool', pool)
            if str(body.get('kind', '')).startswith('pool_'):
                return True
    return False


def _redact_file(data, content_type, principal):
    """The same private fields the JSON path strips, applied to a file body.

    A raw file used to leave straight out of the service answer, so a redacted
    identity -- a subscription or the legacy token -- received bytes the rest of
    the API would have scrubbed: ``GET /v1/exports/{id}/download/ranked.json``
    handed back a row carrying ``access_secret`` while the identical field of
    ``GET /v1/results`` was stripped.

    Only a JSON payload can be rewritten field by field, and it is the only
    snapshot format that carries row fields at all: every other file of an
    artifact is ``scheme://host:port`` lines, a fixed column list or a header
    comment (``exportsvc.render_*``), so there is no field to strip and the
    exporter's own ``redact_row`` is the whole rule.
    """
    if principal is None or not principal.redacted:
        return data
    if 'json' not in str(content_type or '').lower():
        return data
    try:
        value = json.loads(bytes(data).decode('utf-8'))
    except (ValueError, UnicodeDecodeError):
        return data
    return json.dumps(_redact_fields(value), ensure_ascii=False, default=str).encode('utf-8')


def _guard_scope(principal, body):
    """Backstop: a response naming an out-of-scope object is not returned.

    One object out of scope answers 404 -- the same code a missing one gives, so a
    caller cannot probe for what it may not see.  A *list* keeps the rows it may
    see and loses the rest: refusing the whole page would also refuse the caller's
    own objects, and the acceptance item only asks that the other collection's
    objects do not arrive.
    """
    if not isinstance(body, dict) or principal is None:
        return body
    if _names_out_of_scope(principal, body):
        raise ApiError('E_STATE_NOT_FOUND', status=404,
                       action=tr('объект вне scope ключа', 'the object is outside the key scope'))
    for name in SCOPE_ENVELOPES:
        inner = body.get(name)
        if isinstance(inner, dict):
            _guard_scope(principal, inner)
        elif isinstance(inner, list):
            body[name] = [item for item in inner
                          if not _names_out_of_scope(principal, item)]
    return body


class ControlHTTPServer(LocalHTTPServer):
    """Interrupt idle conditional reads on either HTTP listener's shutdown."""

    def __init__(self, *args, **kwargs):
        self._stop_waits = threading.Event()
        super().__init__(*args, **kwargs)

    def shutdown(self):
        self._stop_waits.set()
        return super().shutdown()

    def server_close(self):
        self._stop_waits.set()
        return super().server_close()

    def finish_request(self, request, client_address):
        try:
            super().finish_request(request, client_address)
        except (BrokenPipeError, ConnectionResetError):
            # A watcher can close during the reply or the next keep-alive
            # read. Do not log its address and a traceback on disconnect.
            pass

    def wait_cancelled(self, connection, seconds):
        # A long poll has already consumed its request. Stop waiting on EOF
        # or unexpected input without reading bytes from a subsequent request.
        until = time.monotonic() + seconds
        while (remaining := until - time.monotonic()) > 0:
            if self._stop_waits.wait(min(.25, remaining)):
                return True
            try:
                readable, _, failed = select.select([connection], [], [connection], 0)
            except (OSError, ValueError):
                return True
            if readable or failed:
                return True
        return self._stop_waits.is_set()


class ApiV1:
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

    def blocked_upload(self, handler):
        """Reject a blocked sender before buffering a potentially large request body."""
        peer = handler.client_address[0]
        retry = self.auth_backoff.retry_after(peer)
        if retry:
            self.stats['requests'] += 1
            self.stats['denied'] += 1
            self.stats['rate_limited'] += 1
            request = Request(handler.command, handler.path, headers=dict(handler.headers), client_host=peer)
            return self._error(request, _LoginPaused(retry))

    def _check_config(self):
        """A network bind the Host check cannot serve is refused at construction."""
        if self.config.loopback_only and not is_loopback_host(self.config.host):
            raise ValueError(tr(
                'Для сетевого адреса включите allow_remote_bind и задайте allowed_hosts.',
                'A network bind requires allow_remote_bind and allowed_hosts.'))
        if not self.config.loopback_only and not self.config.allowed_hosts:
            raise ValueError(tr(
                f'API на {self.config.host} доступно из сети: задайте allowed_hosts, '
                'иначе проверка Host закроет всё.',
                f'the API on {self.config.host} is reachable from the network: set allowed_hosts, '
                'otherwise the Host check rejects everything'))

    def make_server(self, config=None):
        """A threading HTTP server around :meth:`handle`."""
        if config is not None:
            self.config = config
            self._check_config()
        api = self

        class Handler(BaseHTTPRequestHandler):
            server_version = f'{PRODUCT_NAME}/{PRODUCT_VERSION}'
            sys_version = ''
            protocol_version = 'HTTP/1.1'

            def log_message(self, *args):
                pass

            def do_GET(self):
                self._dispatch('GET')

            def do_HEAD(self):
                self._dispatch('HEAD')

            def do_POST(self):
                self._dispatch('POST')

            def do_PATCH(self):
                self._dispatch('PATCH')

            def do_PUT(self):
                # No route takes PUT; the pipeline answers the documented 405
                # with an Allow header instead of the stock HTML 501 page.
                self._dispatch('PUT')

            def do_DELETE(self):
                self._dispatch('DELETE')

            def do_OPTIONS(self):
                self._dispatch('OPTIONS')

            def _dispatch(self, method):
                url = urlsplit(self.path)
                try:
                    # A negative length would make ``read`` wait for EOF and
                    # hold the worker thread until the client gave up.
                    length = max(0, int(self.headers.get('Content-Length') or 0))
                except ValueError:
                    length = 0
                # an oversized body is refused without being buffered in full
                capped = min(length, api.config.max_body_bytes + 1)
                if capped and (blocked := api.blocked_upload(self)):
                    self.close_connection = True
                    return self._send(blocked, head_only=method == 'HEAD')
                body = self.rfile.read(capped) if capped else b''
                if length > capped:
                    self.close_connection = True
                response = api.handle(Request(method=method, path=url.path, query=url.query,
                                              headers=dict(self.headers.items()), body=body,
                                              client_host=self.client_address[0],
                                              wait_cancelled=lambda delay: self.server.wait_cancelled(
                                                  self.connection, delay)))
                self._send(response, head_only=method == 'HEAD')

            def _send(self, response, head_only=False):
                self.send_response(response.status)
                self.send_header('Content-Type', response.content_type)
                self.send_header('X-Content-Type-Options', 'nosniff')
                self.send_header('Cache-Control', 'no-store')
                self.send_header('X-Workbench-Api-Version', API_VERSION)
                for name, value in response.headers:
                    self.send_header(name, value)
                if response.stream is None:
                    self.send_header('Content-Length', str(len(response.body)))
                    self.end_headers()
                    if not head_only:
                        self.wfile.write(response.body)
                    return
                self.send_header('Transfer-Encoding', 'chunked')
                self.end_headers()
                if head_only:
                    response.stream.close()
                    return
                try:
                    for frame in response.stream:
                        payload = frame.encode('utf-8')
                        self.wfile.write(b'%x\r\n' % len(payload) + payload + b'\r\n')
                        self.wfile.flush()
                    self.wfile.write(b'0\r\n\r\n')
                    self.wfile.flush()
                finally:
                    response.stream.close()

        server = ControlHTTPServer((self.config.host, self.config.port), Handler)
        server.daemon_threads = True
        if self.config.tls_cert:
            try:
                context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                context.minimum_version = ssl.TLSVersion.TLSv1_2
                context.load_cert_chain(self.config.tls_cert, self.config.tls_key)
                server.socket = context.wrap_socket(server.socket, server_side=True)
            except Exception:
                server.server_close()
                raise
        return server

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
        if route.mutating and (self.config.require_idempotency_key or route.operation == 'jobs.batch') and not idem_key:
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

    def _check_network(self, request):
        """Host, Origin and CORS follow the real model, not convenience."""
        host = (request.header('Host') or '').strip()
        if self.config.allowed_hosts:
            name = host_header_name(host)
            if name not in {allowed.lower() for allowed in self.config.allowed_hosts}:
                raise ApiError('E_AUTH_ORIGIN', status=403, details={'host': name},
                               action=tr('добавьте это имя в allowed_hosts',
                                         'add this name to allowed_hosts'))
        elif self.config.loopback_only and not is_loopback_host(host):
            raise ApiError('E_AUTH_ORIGIN', status=403, details={'host': host},
                           action=tr('локальный API принимает только loopback Host',
                                     'the local API accepts a loopback Host only'))
        origin = (request.header('Origin') or '').strip()
        if origin and origin not in self.config.allowed_origins:
            raise ApiError('E_AUTH_ORIGIN', status=403, details={'origin': origin},
                           action=tr('добавьте Origin в allowed_origins',
                                     'add the Origin to allowed_origins'))

    def _cors_headers(self, request):
        origin = (request.header('Origin') or '').strip()
        if not origin or origin not in self.config.cors_origins:
            return ()
        return (('Access-Control-Allow-Origin', origin),
                ('Access-Control-Allow-Methods', 'GET, POST, PATCH, DELETE, OPTIONS'),
                ('Access-Control-Allow-Headers',
                 'Authorization, Content-Type, Idempotency-Key, If-Match, If-None-Match'),
                ('Access-Control-Expose-Headers', 'ETag, Location, Retry-After, Warning'),
                ('Access-Control-Max-Age', '600'), ('Vary', 'Origin'))

    def _preflight(self, request):
        origin = (request.header('Origin') or '').strip()
        headers = self._cors_headers(request)
        if not headers:
            raise ApiError('E_AUTH_ORIGIN', status=403, details={'origin': origin},
                           action=tr('этот Origin не разрешён', 'this Origin is not allowed'))
        return Response(204, b'', 'text/plain; charset=utf-8', headers)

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
        # A batch receipt must be projected under the current scope on every replay.
        if idem_key and route.operation != 'jobs.batch':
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
                        from . import run_inputs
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
        self._check_field_scope(route, principal, params, body, query)
        self._check_sensitive(route, principal, body, query)
        self._apply_guard(route, body)
        expected = self._expected_revision(request, body, route)
        call_type = Call
        options = {}
        job_matches = route.operation in ('jobs.get', 'jobs.progress') and query.get('matches') and not query.get('eta')
        if (route.operation == 'collections.matches' or job_matches) and _can_validate_page(principal):
            call_type = _MatchCall
            options['offered'] = (request.header('If-None-Match') or '').strip()
        elif (route.operation == 'results.list' and request.header('If-None-Match')
                and _can_validate_page(principal)):
            call_type = _ConditionalResultsCall
        elif ((route.operation == 'jobs.progress' and not job_matches) or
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
            if route.async_job:
                self._check_queue()
            if (route.operation in ('jobs.progress', 'jobs.get') and request.method == 'GET'
                    and query.get('wait_s') and request.header('If-None-Match')):
                return self._wait_progress(request, route, call, extra_headers)
            result = self._key_call(route, call, principal) \
                if route.operation in KEY_METHODS else self.service.invoke(route.operation, call)
            if (route.operation in ('jobs.get', 'jobs.progress') and query.get('matches')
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
        if idem_key and route.operation != 'jobs.batch':
            # Never keep an answer that carries a secret shown once.  `Response`
            # is frozen and its `body` is already serialized bytes, so the
            # `OneShotBody` marker the service returned is gone by now; the
            # cache is the second and last place the value can be taken out.
            # Storing the untouched response here is what let a replay of the
            # same `POST /v1/keys` hand the full `pwk_...` secret out a second
            # time, long after the one moment the shared contract allows it.
            self.idempotency.put(bucket, idem_key, digest,
                                 apikeys.without_one_shot_response(response))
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

    def _key_call(self, route, call, principal):
        """Key management is answered by the key store, with the API fixing the rights."""
        method = KEY_METHODS[route.operation]
        key_id = call.params.get('id')
        if route.operation == 'keys.create':
            pair = ('rate_limit_requests', 'rate_limit_window_seconds')
            given = [name for name in pair if call.body.get(name) is not None]
            if len(given) == 1:
                # A rate limit is a count *per window*: half of it used to be
                # dropped without a word and the key was issued unlimited.
                missing = next(name for name in pair if name not in given)
                raise field_error(missing, tr('лимит задаётся парой: число запросов и окно',
                                              'a rate limit needs both the request count '
                                              'and the window'),
                                  action=tr('передайте оба поля или ни одного',
                                            'send both fields or neither'))
            if call.body.get('rotation_grace_seconds'):
                # The grace window belongs to one rotation and is given to
                # ``POST /v1/keys/{id}/rotate``; a new key has no old secret.
                raise field_error('rotation_grace_seconds',
                                  tr('окно ротации задаётся при ротации',
                                     'the grace window is set when the key is rotated'),
                                  action=tr('передайте его в POST /v1/keys/{id}/rotate',
                                            'send it to POST /v1/keys/{id}/rotate'))
            return self.keys.create_key(principal, dict(call.body, purpose=call.body.get('purpose')))
        if route.operation == 'subscriptions.create':
            spec = dict(call.body, permissions=sorted(SUBSCRIPTION_PERMISSIONS),
                        purpose=SUBSCRIPTION_PURPOSE, collections=[call.body['collection_id']]
                        if call.body.get('collection_id') else [])
            return self.keys.create_key(principal, spec)
        if route.operation == 'keys.update':
            return self.keys.update_key(principal, key_id,
                                        {k: v for k, v in call.body.items() if k != 'revision'})
        if route.operation == 'keys.rotate':
            return self.keys.rotate_key(principal, key_id,
                                        grace_s=call.body.get('rotation_grace_seconds') or 0.0)
        if route.operation == 'subscriptions.list':
            page = self.keys.list_keys(principal, limit=call.query.get('limit'))
            page = dict(page, items=[item for item in page.get('items', [])
                                     if item.get('purpose') == SUBSCRIPTION_PURPOSE])
            return page
        if route.operation == 'keys.list':
            return self.keys.list_keys(principal, limit=call.query.get('limit'))
        if route.operation == 'audit.list':
            return self.keys.read_audit(principal, limit=call.query.get('limit'))
        if route.operation == 'keys.get':
            return self.keys.get_key(principal, key_id)
        if route.operation == 'subscriptions.revoke':
            # The subscription route acts on subscription secrets only; any
            # other key id is not a subscription and is not found here, the
            # same way ``subscriptions.list`` never shows it.
            current = self.keys.get_key(principal, key_id)
            if not isinstance(current, Mapping) or current.get('purpose') != SUBSCRIPTION_PURPOSE:
                raise ApiError('E_STATE_NOT_FOUND', status=404, details={'id': key_id},
                               action=tr('это не секрет подписки: используйте /v1/keys/{id}/revoke',
                                         'not a subscription secret: use /v1/keys/{id}/revoke'))
        return getattr(self.keys, method)(principal, key_id)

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
                                   'collections.matches_batch'):
                from .route_policy import unique_fields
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
                         'stable_only')
            values = parse_qs(request.query, keep_blank_values=True)
            if route.operation == 'jobs.get' and (len(values.get('recovery', ())) > 1
                    or query.get('recovery') and set(query) != {'recovery'}):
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
                target = query.get('until_unique')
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
            if not tail.isdigit():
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

    def _response(self, route, request, result, principal, extra_headers, query=None):
        headers = list(extra_headers)
        if route.operation == 'checks.plan':
            headers.append(('Cache-Control', 'no-store'))
        if route.raw_body:
            if not isinstance(result, dict) or 'data' not in result:
                raise ApiError('E_SERVICE_UNAVAILABLE', status=503,
                               details={'operation': route.operation, 'reason': 'no file'},
                               action=tr('сервисный слой вернул не файл',
                                         'the service layer did not return a file'))
            # Redaction and the object guard both run before the bytes are read.
            # A raw file used to be returned straight out of `result`, so a
            # redacted identity (a subscription) got a file the rest of the API
            # would have scrubbed, and a body naming another collection was
            # never noticed at all.
            result = _redact(result, principal)
            _guard_scope(principal, result)
            if result.get('secrets') and principal is not None and principal.redacted:
                # The service says this artifact was cut with credential
                # references in it.  A redacted identity has no business reading
                # it whatever the file is, so the answer is a refusal, not a
                # partially scrubbed download.
                raise ApiError('E_AUTH_PERMISSION', status=403,
                               details={'reason': 'the artifact carries credential references'},
                               action=tr('используйте ключ с правом export.secret',
                                         'use a key that holds export.secret'))
            data = result['data']
            if not isinstance(data, (bytes, bytearray)):
                data = str(data).encode('utf-8')
            data = _redact_file(data, result.get('content_type'), principal)
            if result.get('filename'):
                headers.append(('Content-Disposition',
                                'attachment; filename='
                                + f'"{FILE_CHARS.sub("_", str(result["filename"]))}"'))
            headers.extend(self._cors_headers(request))
            return Response(200, bytes(data),
                            str(result.get('content_type') or 'application/octet-stream'),
                            tuple(headers))
        if route.operation in ('collections.matches', 'jobs.get', 'jobs.progress') and type(result) is MatchRead:
            headers.append(('ETag', result.tag))
            if result.not_modified:
                headers.extend(self._cors_headers(request))
                return Response(304, b'', 'application/json; charset=utf-8', tuple(headers))
        validator = None
        if ((type(result) is ProgressRead or (route.operation == 'results.list' and type(result) is ResultPage))
                and _can_validate_page(principal)):
            # Only a successfully rendered, scoped response can seed a tag.
            # The wait duration changes scheduling, never the selected jobs.
            selection = query
            if route.operation == 'jobs.progress':
                selection = {k: v for k, v in query.items() if k != 'wait_s'}
            identity = digest_of((request.path, selection, principal.key_id, principal.kind,
                                  principal.collections, principal.pools, sorted(principal.permissions)))
            validator = result.version, identity
            offered = (request.header('If-None-Match') or '').strip()
            if offered:
                with self._page_lock:
                    if self._page_tags.get(validator) == offered:
                        self._page_tags.move_to_end(validator)
                        headers.append(('ETag', offered))
                        headers.extend(self._cors_headers(request))
                        return Response(304, b'', 'application/json; charset=utf-8', tuple(headers))
        if type(result) is ProgressRead:
            result = result.read()
        if route.operation == 'jobs.progress' and (query or {}).get('eta'):
            # A forecast can have waited for a large read by another caller.
            self._check_job_grants(request, route, principal, private=False)
        if not isinstance(result, dict):
            raise ApiError('E_SERVICE_UNAVAILABLE', status=503,
                           details={'operation': route.operation, 'reason': 'not an object'},
                           action=tr('сервисный слой вернул не объект',
                                     'the service layer did not return an object'))
        if type(result) is ResultPage and result.copy_items is not None:
            result['items'] = result.copy_items()
            result.copy_items = None
        body = _guard_scope(principal, _redact(result, principal))
        if route.paginated:
            if not isinstance(body.get('items'), list) or not isinstance(body.get('stream_id'), str):
                raise ApiError('E_SERVICE_UNAVAILABLE', status=503,
                               details={'operation': route.operation,
                                        'reason': 'items and stream_id are required'},
                               action=tr('сервисный слой нарушил контракт постраничного ответа',
                                         'the service layer broke the paged response contract'))
            cursor_stream = (query or {}).get('cursor_stream')
            if cursor_stream and cursor_stream != body['stream_id']:
                raise field_error('cursor', tr('курсор другого потока', 'cursor of another stream'),
                                  code='E_CONFLICT_REVISION',
                                  action=tr('начните выдачу заново', 'restart the listing'))
            if body.get('cursor_seq') is not None and \
                    not isinstance(body['cursor_seq'], int):
                raise ApiError('E_SERVICE_UNAVAILABLE', status=503,
                               details={'operation': route.operation, 'reason': 'cursor_seq'},
                               action=tr('\u0441\u0435\u0440\u0432\u0438\u0441 \u043d\u0430\u0440\u0443\u0448\u0438\u043b \u043a\u043e\u043d\u0442\u0440\u0430\u043a\u0442 \u043f\u043e\u0441\u0442\u0440\u0430\u043d\u0438\u0446\u0430',
                                         'the service layer broke the paged response contract'))
            next_seq = body.get('next_seq')
            body['next_cursor'] = (encode_cursor(body['stream_id'], next_seq,
                                                 self.filter_digest(request.path, query or {}))
                                   if next_seq is not None else None)
        if route.async_job:
            if not isinstance(body.get('job_id'), str) or not body['job_id']:
                raise ApiError('E_SERVICE_UNAVAILABLE', status=503,
                               details={'operation': route.operation, 'reason': 'job_id is required'},
                               action=tr('долгая операция обязана вернуть job_id',
                                         'a long operation must return a job id'))
            headers.append(('Location', f'{API_PREFIX}/jobs/{body["job_id"]}'))
        payload = json.dumps(body, ensure_ascii=False, default=str).encode('utf-8')
        if route.operation in ('collections.matches', 'collections.matches_batch') or (
                route.operation in ('jobs.get', 'jobs.progress') and (query or {}).get('matches')):
            # Only the private reader can prove that the time window is stable.
            headers.extend(self._cors_headers(request))
        elif route.method == 'GET':
            etag = '"' + hashlib.sha256(payload).hexdigest()[:32] + '"'
            if validator is not None:
                with self._page_lock:
                    self._page_tags[validator] = etag
                    self._page_tags.move_to_end(validator)
                    if len(self._page_tags) > 32:
                        self._page_tags.popitem(last=False)
            headers.append(('ETag', etag))
            headers.extend(self._cors_headers(request))
            if (request.header('If-None-Match') or '').strip() == etag:
                return Response(304, b'', 'application/json; charset=utf-8', tuple(headers))
        return Response(202 if route.async_job else 200, payload,
                        'application/json; charset=utf-8', tuple(headers))

    def _stream(self, request, route, params, principal):
        query = parse_query_fields(route.query, request.query)
        # The job route names its stream by the job; the system route is the
        # ``system`` stream unless the caller picks one.  It used to default to
        # ``job:system``, a name no service answer carries, so a cursor the
        # server itself had handed out could never be used to resume.
        stream_id = query.get('stream') or (f"job:{params['id']}" if 'id' in params else 'system')
        if route.operation == 'jobs.results':
            stream_id = f"results:{params['id']}"
        seq = 0
        cursor = query.get('cursor')
        if cursor:
            try:
                cursor_stream, seq, _ = decode_cursor(cursor)
            except OverflowError:
                raise field_error('cursor', tr('нечитаемый курсор', 'unreadable cursor')) from None
            if cursor_stream != stream_id or (cursor_stream.startswith('results:') and route.operation != 'jobs.results'):
                raise field_error('cursor', tr('курсор другого потока', 'cursor of another stream'),
                                  action=tr('начните подписку заново', 'restart the subscription'))
            query['cursor_stream'] = cursor_stream
            query['cursor_seq'] = seq

        def verify_history():
            if cursor and self.history.known(stream_id, seq) is False:
                raise ApiError('E_CONFLICT_REVISION', status=409,
                               details={'stream': stream_id, 'cursor_seq': seq,
                                        'max_event_history': self.config.max_event_history},
                               action=tr('события вытеснены ограниченной историей: перечитайте '
                                         'состояние ресурса',
                                         'events were evicted by the bounded history: '
                                         're-read the resource state'))

        if route.operation != 'jobs.results':
            verify_history()
        call = Call(operation=route.operation, principal=principal, params=params,
                    query=query, path=request.path, method=request.method,
                    deadline_s=self.config.sse_reverify_s)
        # A subscription is held, not answered: the key's own slot belongs to
        # the stream and is given back when the last event is written (or the
        # client goes away), exactly as a lease is.
        key_slot = self.key_quota.acquire(principal)
        try:
            source = self.service.invoke(route.operation, call)
            # jobs.results checks permissions and the job's collection
            # before returning its lazy reader. Never disclose a hidden
            # stream's history or start iterating a refused request.
            if route.operation == 'jobs.results':
                verify_history()
        except ApiError:
            self.key_quota.release(key_slot)
            raise
        except Exception as exc:
            self.key_quota.release(key_slot)
            raise ApiError('E_SERVICE_UNAVAILABLE',
                           status=503 if isinstance(exc, NotImplementedError) else 500,
                           details={'reason': type(exc).__name__}) from exc
        # a service may return (stream_id, events) when it chose the stream itself,
        # or the same page object every listing returns: ``{"items": [...],
        # "stream_id": ...}``.  The page used to be iterated as it stood, which
        # walks the *keys* of a dict, so every event stream answered one
        # ``error`` frame ("event needs seq and type") and nothing else.
        try:
            if isinstance(source, tuple) and len(source) == 2:
                declared, events = source
            elif isinstance(source, Mapping) and isinstance(source.get('items'), list):
                declared, events = source.get('stream_id') or stream_id, source['items']
            else:
                declared, events = stream_id, source
            if not isinstance(events, Iterable) or isinstance(events, (str, bytes, Mapping)):
                raise ApiError('E_SERVICE_UNAVAILABLE', status=503,
                               details={'reason': 'events are not iterable'})
            limit = int(query.get('limit') or self.config.max_limit)

            def close_stream():
                try:
                    close = getattr(events, 'close', None)
                    if close is not None:
                        close()
                finally:
                    self.key_quota.release(key_slot)

            stream = EventStream(str(declared or stream_id),
                                 self._guarded(events, limit, request), self.clock,
                                 self.history, cursor_seq=seq,
                                 on_close=close_stream)
        except Exception:
            self.key_quota.release(key_slot)
            raise
        return Response(200, b'', 'text/event-stream; charset=utf-8',
                        (('Cache-Control', 'no-store'), ('X-Accel-Buffering', 'no'),
                         ('X-Workbench-Stream', stream.stream_id),
                         *self._cors_headers(request)), stream=stream)

    def _guarded(self, events, limit, request):
        """Bound the stream and re-check the key on a timer while it is open.

        The stream owns and releases the key's concurrency slot when it closes.
        """
        last = 0
        checked_at = self.clock()
        for index, event in enumerate(events):
            if index >= limit:
                yield {'seq': last + 1, 'type': 'stream.closed', 'code': 'E_LIMIT_BUDGET',
                       '_no_cursor': True, 'data': {'reason': 'limit reached'}}
                return
            now = self.clock()
            if now - checked_at >= max(self.config.sse_reverify_s, 0.0):
                try:
                    self._recheck(request)
                except ApiError as exc:
                    yield {'seq': last + 1, 'type': 'session.closed', 'code': exc.code,
                           '_no_cursor': True, 'data': {'reason': exc.message}}
                    return
                checked_at = now
            if isinstance(event, dict):
                try:
                    last = max(last, int(event.get('seq') or 0))
                except (TypeError, ValueError, OverflowError):
                    pass
            yield event

    def _recheck(self, request):
        """A key that expired or was revoked closes the open stream, per policy."""
        secret = self._presented_secret(request, None)
        if not secret:
            raise ApiError('E_AUTH_MISSING')
        principal = self.keys.verify(secret)
        if principal is None:
            raise ApiError('E_AUTH_INVALID', status=401)
        principal.check_time(self.clock())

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

    def _error(self, request, exc):
        headers = []
        if exc.retry_after is not None:
            headers.append(('Retry-After', str(int(exc.retry_after))))
        if exc.allow:
            headers.append(('Allow', exc.allow))
        headers.extend(self._cors_headers(request))
        payload = json.dumps(exc.body(), ensure_ascii=False).encode('utf-8')
        return Response(exc.status, payload, 'application/json; charset=utf-8', tuple(headers))


# --------------------------------------------------------------------------
# OpenAPI artifact
# --------------------------------------------------------------------------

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
            'license': {'name': 'MIT', 'identifier': 'MIT'},
        },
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
    return Path(__file__).with_name(OPENAPI_FILE)


def make_server(*, service, keys, host='127.0.0.1', port=DEFAULT_PORT, **options):
    """Build the HTTP server around an injected service layer and key store."""
    config = ApiConfig(host=host, port=port, **options)
    return ApiV1(service, keys, config).make_server()

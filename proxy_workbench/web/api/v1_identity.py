"""Permissions, principal checks and the API key store adapter for /v1."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from . import keys as apikeys
from .v1_errors import ApiError, MESSAGES, field_error
from proxy_workbench.base.i18n import tr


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
    in_grace: bool = False                 # the previous secret, inside its rotation window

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
    if principal.in_grace and permission.startswith('admin.'):
        raise ApiError('E_AUTH_ROTATION_GRACE', status=401)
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
    """Key storage implemented by ``proxy_workbench.web.api.keys``.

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
        err = body.get('error') if isinstance(body.get('error'), dict) else body
        detail = err.get('detail')
        is_missing = original == 'E_VALIDATION_FIELD' and not_found and detail == 'unknown key id'
        code = 'E_STATE_NOT_FOUND' if is_missing else original
        known = code if code in MESSAGES else 'E_AUTH_INVALID'
        details = dict(err.get('details') or {})
        if detail:
            details['reason'] = detail
        # a remapped code owns its status; an unchanged one keeps the manager's
        status = getattr(exc, 'http_status', None) if known == original else None
        return ApiError(known, action=err.get('action'), details=details or None,
                        status=status, retry_after=err.get('retry_after'))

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
            last_used_at=principal.info.last_used_at, in_grace=principal.in_grace)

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
        # Inside its rotation window the previous secret still works, as promised
        # when the key was rotated. Only the management of keys needs the new one.
        return self._principal_of(self._call('authenticate', secret=secret, allow_grace=True))

    def list_keys(self, principal, limit=None, offset=0, purpose=None, **kwargs):
        infos = self._call('list_keys', actor=principal.key_id, limit=100_000)
        if purpose is not None:
            infos = [info for info in infos if info.purpose == purpose]
        now, end = self.manager.now(), offset + (limit or 500)
        return {'items': [info.as_dict(now) for info in infos[offset:end]], 'stream_id': 'keys',
                'next_seq': end + 1 if end < len(infos) else None}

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


class KeyOperationsMixin:
    """Route key and subscription operations to the injected key store."""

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
            if age := spec.pop('max_age_seconds', None):
                ends = self.clock() + age
                given = spec.get('expires_at')
                spec['expires_at'] = ends if given is None else min(given, ends)
            return self.keys.create_key(principal, spec)
        if route.operation == 'keys.update':
            return self.keys.update_key(principal, key_id,
                                        {k: v for k, v in call.body.items() if k != 'revision'})
        if route.operation == 'keys.rotate':
            return self.keys.rotate_key(principal, key_id,
                                        grace_s=call.body.get('rotation_grace_seconds') or 0.0)
        if route.operation in ('keys.list', 'subscriptions.list'):
            # The subscriptions are chosen before the page is cut: with a small
            # ``limit`` they used to be looked for among the first keys only.
            wanted = {'purpose': SUBSCRIPTION_PURPOSE} if route.operation == 'subscriptions.list' else {}
            page = self.keys.list_keys(principal, limit=call.query.get('limit'),
                                       offset=max(0, int(call.query.get('cursor_seq') or 1) - 1), **wanted)
            if wanted:
                page = dict(page, items=[item for item in page.get('items', [])
                                         if item.get('purpose') == SUBSCRIPTION_PURPOSE])
            return page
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

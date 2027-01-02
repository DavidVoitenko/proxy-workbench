"""Apply scope and redaction, validate ETags and render /v1 response bodies."""
from __future__ import annotations

import hashlib
import json
import re

from .v1_contract import (
    API_PREFIX, MatchRead, ProgressRead, Response, ResultPage, _can_validate_page, digest_of, encode_cursor,
)
from .v1_errors import ApiError, field_error
from proxy_workbench.base.i18n import tr


# Stripped from every response body for a subscription or legacy identity.
REDACTED_FIELDS = frozenset({
    'secret', 'password', 'credentials', 'upstream_credential', 'access_secret',
    'gateway_password', 'verifier', 'verifier_salt', 'authorization',
})
FILE_CHARS = re.compile(r'[^A-Za-z0-9._-]')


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


class ResponseMixin:
    """Render completed calls and errors for the current identity."""

    def _response(self, route, request, result, principal, extra_headers, query=None):
        from .v1 import _redact
        headers = list(extra_headers)
        if route.operation in ('checks.plan', 'jobs.resume_plan', 'jobs.resume_region'):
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
            if result.get('secrets') and (principal is None or principal.redacted
                                          or not principal.has('export.secret')):
                # The service says this artifact was cut with credential
                # references in it.  A caller without export.secret has no
                # business reading it whatever the file is, so the answer is a
                # refusal, not a partially scrubbed download.
                raise ApiError('E_AUTH_PERMISSION', status=403,
                               details={'required': 'export.secret',
                                        'reason': 'the artifact carries credential references'},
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
            checksum = hashlib.sha256(payload)
            if (query or {}).get('digest'):
                # The same counts from a different scope cannot validate this selection.
                checksum.update(digest_of((principal.key_id, principal.collections, principal.pools,
                                           sorted(principal.permissions), principal.expires_at)).encode())
            etag = '"' + checksum.hexdigest()[:32] + '"'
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

    def _error(self, request, exc):
        headers = []
        if exc.retry_after is not None:
            headers.append(('Retry-After', str(int(exc.retry_after))))
        if exc.allow:
            headers.append(('Allow', exc.allow))
        headers.extend(self._cors_headers(request))
        payload = json.dumps(exc.body(), ensure_ascii=False).encode('utf-8')
        return Response(exc.status, payload, 'application/json; charset=utf-8', tuple(headers))

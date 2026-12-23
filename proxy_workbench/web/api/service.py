"""Resource scope and domain error translation shared by /v1 service operations."""
from __future__ import annotations

import ipaddress

from .sources import require_named_collections


def is_loopback(host):
    if host == 'localhost':
        return True
    try:
        return ipaddress.ip_address(host.strip('[]')).is_loopback
    except ValueError:
        return False


#: The kinds a key's resource scope is expressed in (the shared contract: a key is
#: limited to named `collection_id` and `pool_id`).  Every other kind is filtered
#: by the collection the object belongs to, never by a scope list that cannot exist.
SCOPE_KINDS = ('collections', 'pools')


def _scope_values(principal, kind):
    """The resource scope of a principal, or ``None`` when it is unrestricted.

    An empty list means "everything these permissions already allow" -- the
    documented meaning of an unset scope -- so only a non-empty list narrows
    anything.  A missing object and a forbidden one answer alike, so a caller
    cannot probe for the existence of a scope it may not see.

    A kind the scope is not expressed in -- a job, a schedule, a profile, a source
    -- answers with the *collections*, because that is the only thing such an object
    can be inside.  Returning ``None`` there used to read as "this key is
    unrestricted": the principal carries no ``jobs`` attribute, so a key scoped to
    one collection received every other collection's object list.  The same
    rule withholds the shared configuration a scoped key has no claim to: a source
    row carries the provider URL verbatim, credential included.
    """
    if kind not in SCOPE_KINDS:
        kind = 'collections'
    scope = getattr(principal, 'resource_scope', None) or {}
    values = scope.get(kind) if isinstance(scope, dict) else None
    if values is None:
        values = getattr(principal, kind, None)
    if not values:
        return None
    return set(values)


def _require_compare_scope(call):
    if _scope_values(call.principal, 'collections') is not None:
        require_named_collections(call)


def _collection_of(item, field='collection_id'):
    """The collection an object belongs to, read from the row or from its scope."""
    value = item.get(field)
    if isinstance(value, str) and value:
        return value
    scope = item.get('scope')
    if isinstance(scope, dict):
        value = scope.get('collection_id')
        if isinstance(value, str) and value:
            return value
    return None


#: A module code the API answers with a different, canonical one.  A missing
#: object and a forbidden one must look alike, and `E_POOL_UNKNOWN` is a missing
#: object; the module's own vocabulary stays visible in the details.
API_CODE_ALIASES = {'E_POOL_UNKNOWN': 'E_STATE_NOT_FOUND'}


def _api_code(code):
    name = str(code or '')
    return API_CODE_ALIASES.get(name, name)


def _error_status(code):
    """The HTTP status the code canonically carries.

    One table, so a refusal never answers 200 with an error body and never
    answers 500 for a plain validation problem.
    """
    name = str(code or '')
    if name.startswith(('E_AUTH_', 'E_CONFLICT_ACCESS')):
        return 401 if 'EXPIRED' in name or 'FAILED' in name else 403
    if name.startswith('E_STATE_') and name.endswith('NOT_FOUND'):
        # ``E_STATE_JOB_NOT_FOUND`` is a missing object: 404, like every other
        # one, not the 409 of a state conflict.
        return 404
    if name.startswith(('E_CONFLICT_', 'E_STATE_')):
        return 409
    if name.startswith(('E_POOL_', 'E_EXPORT_', 'E_IMPORT_')):
        # A pool/export/import refusal names the state of an object, so it is a
        # conflict, not a malformed request.  `E_POOL_UNKNOWN` in particular is
        # "no such pool": a missing and a forbidden object must answer alike.
        return 409 if name != 'E_POOL_UNKNOWN' else 404
    if name.startswith(('E_LIMIT_',)):
        return 429
    if name.startswith('E_VALIDATION_'):
        # The documented status of a validation error (``openapi.json`` lists
        # 400, never 422), the same one the transport's own checks answer.
        return 400
    if name.startswith('E_SECRET_'):
        return 409
    if name.startswith('E_SERVICE_'):
        return 503
    return 400


def _module_errors():
    """Every public error a module can raise, collected once.

    The service layer must not leak a module class to a client, so the set is
    built from the modules themselves rather than restated here.  Every entry is
    a *base* class of its module (``ImportProblem`` covers format, encoding,
    size, revision, partial, cancelled, busy and an unknown collection), so a
    refusal the module adds later is translated to a code instead of escaping
    as a traceback out of a request.
    """
    from proxy_workbench.proxies.sources import importer
    from proxy_workbench.proxies.jobs import store as jobs, schedule as scheduler
    from proxy_workbench.gateway.rotation import pools
    from proxy_workbench.proxies.checks import profiles
    from proxy_workbench.base import secrets as secretstore
    return (importer.ImportProblem, jobs.JobError, pools.PoolError, profiles.ProfileError,
            scheduler.ScheduleError, secretstore.SecretError)


class _ModuleErrors(tuple):
    """A tuple of exception classes usable in ``except``."""

    def __contains__(self, item):
        return tuple.__contains__(self, item) or any(
            isinstance(item, cls) for cls in self)


_MODULE_ERRORS = _ModuleErrors(_module_errors())

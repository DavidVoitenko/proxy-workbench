"""Public guest views. Check the original grant and read data in one SQLite snapshot."""
from __future__ import annotations

from contextlib import closing
import hmac
import sqlite3

from . import keys as apikeys, v1 as apiv1, team_access
from proxy_workbench.base.storage import db
from proxy_workbench.gateway.rotation import pools


def _deny():
    raise apiv1.ApiError('E_AUTH_PERMISSION', status=403, details={'kind': 'team_guest'})


def _grant(conn, principal, now):
    row = conn.execute('SELECT * FROM api_keys WHERE id=?', (principal.key_id,)).fetchone()
    if row is None:
        _deny()
    info = apikeys.KeyInfo(dict(row), now)
    if (not info.active or not team_access.is_team_guest_key(info)
            or info.expires_at is None or info.expires_at != principal.expires_at
            or info.scope.collections != principal.collections or info.scope.pools != principal.pools):
        _deny()
    meta = team_access.parse_guest_purpose(info.purpose)
    if not meta or info.name != 'team-guest:' + meta['guest']:
        _deny()
    collections, groups, permissions = team_access._inspect_scope_objects(
        conn, principal.collections, principal.pools
    )
    if set(permissions) != principal.permissions or set(info.permissions) != set(permissions):
        _deny()
    revision = team_access._scope_revision(db.read_header(conn), collections, groups)
    if not hmac.compare_digest(revision, meta.get('scope_revision', '')):
        _deny()


def _results(conn, call, handler):
    # Published files can outlive a removed membership. Check every row on
    # the outgoing page, including its canonical address, against the grant.
    response = handler(call)
    rows = []
    for item in response['items']:
        collection = item.get('collection_id')
        if collection not in call.principal.collections:
            _deny()
        endpoint = item.get('endpoint_id')
        row = conn.execute(
            'SELECT e.canonical FROM membership m JOIN endpoints e ON m.endpoint_id=e.id '
            'WHERE m.collection_id=? AND m.endpoint_id=?', (collection, endpoint)
        ).fetchone()
        if (row is None or row['canonical'] != item.get('proxy') or '@' in row['canonical']
                or item.get('access_id') not in (None, '', db.PUBLIC_ACCESS_ID)):
            _deny()
        # Omit provider labels, source keys, annotations and free-form fields.
        result = dict(collection_id=collection, endpoint_id=endpoint, proxy=row['canonical'])
        for key in ('age_seconds', 'checked_at', 'valid_until', 'latency_ms', 'score',
                    'reliability', 'successes', 'requests', 'min_target_reliability'):
            if type(item.get(key)) in (int, float):
                result[key] = item[key]
        country = item.get('country')
        if isinstance(country, str) and len(country) == 2 and country.isascii() and country.isalpha():
            result['country'] = country
        rows.append(result)
    return dict(items=rows, **{k: response[k] for k in ('generation', 'stream_id', 'next_seq', 'total')
                               if k in response})


def _view(service, operation, call, handler, conn):
    wanted = call.params.get('id')
    if operation.startswith('results.'):
        return _results(conn, call, handler)
    if operation.startswith('collections.'):
        allowed = call.principal.collections
        if not allowed or (wanted is not None and wanted not in allowed):
            _deny()
        if operation == 'collections.members':
            rows = conn.execute(
                'SELECT e.id AS endpoint_id, e.canonical FROM membership m JOIN endpoints e '
                'ON e.id=m.endpoint_id WHERE m.collection_id=? ORDER BY e.canonical', (wanted,))
            return service._paged(call, (dict(r) for r in rows), f'collection:{wanted}')
        # A collection's name may contain a private provider or customer label.
        ids = [wanted] if wanted else allowed
        items = [dict(id=key, kind='public') for key in ids]
        if operation == 'collections.get':
            return items[0]
        return dict(items=items, stream_id='collections', next_seq=None)

    allowed = call.principal.pools
    if not allowed or (wanted is not None and wanted not in allowed):
        _deny()
    store = pools.PoolStore(conn)
    if operation == 'pools.members':
        items = (dict(endpoint_id=r.endpoint_id, state=r.state) for r in store.members(wanted))
        return service._paged(call, items, f'pool:{wanted}')
    if operation == 'pools.status':
        report = store.status(wanted).as_dict()
        return {key: report[key] for key in ('pool_id', 'state', 'desired', 'minimum', 'reserve',
                                             'served', 'shortfall', 'below_minimum', 'ready_for_clients')}
    items = []
    for key in ([wanted] if wanted else allowed):
        spec = store.require(key)
        items.append(dict(id=spec.id, desired=spec.desired, reserve=spec.reserve, minimum=spec.minimum))
    if operation == 'pools.get':
        return items[0]
    return dict(items=items, stream_id='pools', next_seq=None)


def read(service, operation, call, handler):
    if operation not in apiv1.TEAM_GUEST_OPERATIONS:
        _deny()
    conn = service.connection()
    if conn is None:
        _deny()
    with closing(conn):
        try:
            conn.execute('PRAGMA trusted_schema = OFF')
            conn.execute('PRAGMA query_only = ON')
            conn.execute('BEGIN')
            _grant(conn, call.principal, service.clock())
            return _view(service, operation, call, handler, conn)
        except (sqlite3.Error, team_access.TeamAccessError, pools.PoolError, apikeys.ApiKeyError,
                TypeError, KeyError, ValueError, OverflowError, RecursionError):
            _deny()

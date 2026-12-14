"""Turn a confirmed set of signed result rows into private memberships."""
import hashlib
import hmac
import json
import re
import secrets
import time

from . import db as schema
from . import proxytool


class InvalidSelection(ValueError):
    """Malformed request, distinct from a selection which went stale."""


class Conflict(Exception):
    def __init__(self, code='selection_changed'):
        self.code = code
        super().__init__('Коллекция с таким названием уже существует.' if code == 'name_conflict'
                         else 'Выбранные измерения изменились или недоступны. Обновите результаты.')


def request(payload, *, apply, maximum):
    fields = {'name', 'items'}
    if apply:
        fields.update(('preview_token', 'confirm_count'))
    if not isinstance(payload, dict) or payload.keys() != fields:
        raise InvalidSelection
    name, items = payload['name'], payload['items']
    if (not isinstance(name, str) or not 1 <= len(name.strip()) <= 160
            or re.search(r'[\x00\ud800-\udfff]', name)
            or not isinstance(items, list) or not 1 <= len(items) <= maximum):
        raise InvalidSelection
    if apply:
        token, count = payload['preview_token'], payload['confirm_count']
        if not isinstance(token, str) or not token.strip() or type(count) is not int or count != len(items):
            raise InvalidSelection
    pairs = {}
    for item in items:
        if not isinstance(item, dict) or item.keys() != {'proxy', 'detail_token'}:
            raise InvalidSelection
        proxy, token = item['proxy'], item['detail_token']
        if (not isinstance(proxy, str) or len(proxy) > 512 or proxy in pairs
                or not proxy.isprintable() or '@' in proxy or proxytool.normalize_custom(proxy) != proxy
                or not isinstance(token, str) or not token.strip()):
            raise InvalidSelection
        pairs[proxy] = token
    if any(not re.fullmatch('[0-9a-f]{64}', token) for token in pairs.values()):
        raise Conflict()
    return name.strip(), pairs


def preview_token(key, name, pairs, supplied=None):
    if supplied is not None and not re.fullmatch('[0-9a-f]{88}', supplied):
        raise Conflict()
    nonce = secrets.token_hex(12) if supplied is None else supplied[:24]
    message = json.dumps([nonce, name, pairs], sort_keys=True, separators=(',', ':')).encode()
    token = nonce + hmac.digest(key, message, 'sha256').hex()
    if supplied is not None and not hmac.compare_digest(token, supplied):
        raise Conflict()
    return token


def verify(app, conn, name, pairs):
    """Resolve the same signed rows as exact_detail, on one caller-owned snapshot."""
    folded = name.casefold()
    if any(row[0].strip().casefold() == folded for row in conn.execute('SELECT name FROM collections')):
        raise Conflict('name_conflict')
    plan = app.result_plan({}, conn=conn)
    if (not plan['profile'] or not plan['available']
            or (plan['visible'] is not None and not pairs.keys() <= plan['visible'])
            or not pairs.keys().isdisjoint(app._comparison_exclusions(conn))):
        raise Conflict()
    cfg = app.profile_config(conn, plan['profile'], required=True)
    context = app._detail_context(plan, cfg)
    columns = schema.columns(conn, 'results')
    by_rowid = app._has_result_rowid(conn)
    locator = 'r.rowid' if by_rowid else 'NULL'
    extra = app._detail_identity_columns(columns) if by_rowid else ''
    endpoint = 'AND r.endpoint_id=e.id' if 'endpoint_id' in columns else ''
    # Drive both indexed lookups from the bounded list, including on SQLite
    # builds whose variable limit is lower than the selection limit.
    endpoints = {proxy: schema.endpoint_id(proxy) for proxy in pairs}
    ids = json.dumps(list(endpoints.values()))
    sql = f"""SELECT e.id, r.proxy, {locator}, r.payload{extra}
              FROM json_each(?) selected
              CROSS JOIN endpoints e ON e.id=selected.value
              CROSS JOIN results r ON r.proxy=e.canonical {endpoint}
              WHERE r.profile=?"""
    pending = pairs.copy()
    for eid, proxy, rowid, raw, *identity in conn.execute(sql, (ids, plan['profile'])):
        if proxy not in pending or endpoints[proxy] != eid:
            continue
        expected = app._detail_token(context, proxy, rowid, app._detail_digest(raw), identity)
        if hmac.compare_digest(expected, pending[proxy]):
            row = json.loads(raw)
            if not isinstance(row, dict) or row.get('proxy') != proxy:
                raise Conflict()
            del pending[proxy]
    if pending:
        raise Conflict()
    return ids


def create(conn, name, ids, count, token):
    # A renamed collection still consumes this confirmation. A fresh preview
    # has its own nonce and thus its own identifier.
    identifier = 'col-' + hashlib.sha256(token.encode('ascii')).hexdigest()[:24]
    if conn.execute('SELECT 1 FROM collections WHERE id=?', (identifier,)).fetchone():
        raise Conflict()
    now = time.time()
    schema.create_collection(conn, name, collection_id=identifier, kind='private', now=now)
    inserted = conn.execute("""INSERT INTO membership(collection_id, endpoint_id, added_at, origin)
                               SELECT ?, value, ?, 'manual' FROM json_each(?)""", (identifier, now, ids))
    if inserted.rowcount != count:
        raise RuntimeError('Incomplete collection write')
    return dict(collection=identifier, name=name, kind='private', members=count)

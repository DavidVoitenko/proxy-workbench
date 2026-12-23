"""Turn a confirmed set of signed result rows into private memberships."""
import hashlib
import hmac
import json
import re
import secrets
import time

from proxy_workbench.base.storage import db as schema
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.web.result_pages import in_results


class InvalidSelection(ValueError):
    """Malformed request, distinct from a selection which went stale."""


class Conflict(Exception):
    def __init__(self, code='selection_changed'):
        self.code = code
        super().__init__({
            'name_conflict': 'Коллекция с таким названием уже существует.',
            'collection_changed': 'Коллекция изменилась или недоступна. Повторите предпросмотр.',
            'selection_changed': 'Выбранные измерения изменились или недоступны. Обновите результаты.',
        }[code])


def request(payload, *, apply, maximum):
    if not isinstance(payload, dict):
        raise InvalidSelection
    existing = 'collection' in payload
    fields = {'collection' if existing else 'name', 'items'}
    if apply:
        fields.update(('preview_token', 'confirm_count'))
    if payload.keys() != fields:
        raise InvalidSelection
    items = payload['items']
    if not isinstance(items, list) or not 1 <= len(items) <= maximum:
        raise InvalidSelection
    name = None
    if existing:
        target = payload['collection']
        if not isinstance(target, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:-]{0,127}', target):
            raise InvalidSelection
    else:
        name = payload['name']
        if (not isinstance(name, str) or not 1 <= len(name.strip()) <= 160
                or re.search(r'[\x00\ud800-\udfff]', name)):
            raise InvalidSelection
        name = name.strip()
    if apply:
        token, count = payload['preview_token'], payload['confirm_count']
        if (not isinstance(token, str) or not token.strip() or type(count) is not int
                or not 1 <= count <= len(items) or (not existing and count != len(items))):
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
    return name, pairs


def preview_token(key, target, pairs, supplied=None, *, changed='selection_changed'):
    if supplied is not None and not re.fullmatch('[0-9a-f]{88}', supplied):
        raise Conflict(changed)
    nonce = secrets.token_hex(12) if supplied is None else supplied[:24]
    message = json.dumps([nonce, target, pairs], sort_keys=True, separators=(',', ':')).encode()
    token = nonce + hmac.digest(key, message, 'sha256').hex()
    if supplied is not None and not hmac.compare_digest(token, supplied):
        raise Conflict(changed)
    return token


def verify(app, conn, name, pairs):
    """Resolve the same signed rows as exact_detail, on one caller-owned snapshot."""
    if name is not None:
        folded = name.casefold()
        if any(row[0].strip().casefold() == folded for row in conn.execute('SELECT name FROM collections')):
            raise Conflict('name_conflict')
    plan = app.result_plan({}, conn=conn)
    if (not plan['profile'] or not plan['available']
            or not in_results(conn, plan, pairs)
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
    return endpoints


def _insert(conn, identifier, ids, now):
    inserted = conn.execute("""INSERT INTO membership(collection_id, endpoint_id, added_at, origin)
                               SELECT ?, value, ?, 'manual' FROM json_each(?)""", (identifier, now, json.dumps(ids)))
    if inserted.rowcount != len(ids):
        raise RuntimeError('Incomplete collection write')


def create(conn, name, endpoints, token):
    # A renamed collection still consumes this confirmation. A fresh preview
    # has its own nonce and thus its own identifier.
    identifier = 'col-' + hashlib.sha256(token.encode('ascii')).hexdigest()[:24]
    if conn.execute('SELECT 1 FROM collections WHERE id=?', (identifier,)).fetchone():
        raise Conflict()
    now = time.time()
    schema.create_collection(conn, name, collection_id=identifier, kind='private', now=now)
    _insert(conn, identifier, list(endpoints.values()), now)
    return dict(collection=identifier, name=name, kind='private', members=len(endpoints))


def extend(conn, payload, pairs, endpoints, key):
    """Only selected addresses participate in the overlap check and the insert."""
    identifier = payload['collection']
    # Read-only previews can precede migration 20. Writers always migrate.
    column = 'revision' if 'revision' in schema.columns(conn, 'collections') else '1'
    row = conn.execute(f"""SELECT name, created_at, {column} FROM collections
                           WHERE id=? AND kind='private' AND archived_at IS NULL""", (identifier,)).fetchone()
    if row is None:
        raise Conflict('collection_changed')
    name, created_at, revision = row
    sql = """SELECT m.endpoint_id FROM json_each(?) selected
             CROSS JOIN membership m ON m.collection_id=? AND m.endpoint_id=selected.value"""
    present = {r[0] for r in conn.execute(sql, (json.dumps(list(endpoints.values())), identifier))}
    already = [proxy for proxy, eid in endpoints.items() if eid in present]
    missing = [eid for eid in endpoints.values() if eid not in present]
    result = dict(collection=identifier, name=name, kind='private', members=len(endpoints),
                  added=len(missing), already=already)
    # Creation signs a string. An append signs a distinct, structured target
    # and the exact overlap, even when a swap leaves the count unchanged.
    target = ['append', identifier, name, created_at, revision, sorted(already)]
    supplied = payload.get('preview_token')
    if supplied is None:
        return dict(result, preview_token=preview_token(key, target, pairs) if missing else '')
    preview_token(key, target, pairs, supplied, changed='collection_changed')
    if not missing:
        raise Conflict('collection_changed')
    if payload['confirm_count'] != len(missing):
        raise InvalidSelection
    _insert(conn, identifier, missing, time.time())
    # Consume this preview even if someone later removes exactly these rows.
    # The revision and all new memberships commit or roll back together.
    changed = conn.execute("""UPDATE collections SET revision=revision+1
                              WHERE id=? AND revision=?""", (identifier, revision))
    if changed.rowcount != 1:
        raise Conflict('collection_changed')
    return result

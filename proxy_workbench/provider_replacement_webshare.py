"""One owner-approved Webshare dry run. No submission or plan mutation."""
from __future__ import annotations

import hashlib
import hmac
import re
import time
from urllib.parse import urlsplit

import httpx

from . import personal, personal_recovery, provider_lists, provider_sync, secrets as vaults
from .provider_replacement import _Refused, _digest, _index, _plan, _policy, _require

_BASE = 'https://proxy.webshare.io/api/'
_REPLACE = 'v3/proxy/replace/'
_MAX_BYTES = 131072
_POLLS = 10
# Keep an in-flight marker across policy edits, account reconnects and crashes.
# A terminal result can be reused only for the exact approval that requested it.
_PREVIEWS = """CREATE TABLE IF NOT EXISTS provider_webshare_preview(
    address_key TEXT PRIMARY KEY, binding TEXT NOT NULL, review TEXT NOT NULL,
    request_id INTEGER, state TEXT NOT NULL CHECK(state IN ('unknown','validating','validated','failed')))"""
_PAUSE = """CREATE TABLE IF NOT EXISTS provider_webshare_pause(
    source TEXT PRIMARY KEY, retry_at REAL NOT NULL)"""


def _allowed(conn):
    wait = conn.execute("SELECT retry_at FROM provider_webshare_pause WHERE source='webshare'").fetchone()
    _require(not wait or wait[0] <= time.time(), 'provider_rate')


def _selection(conn, path, item, revision, plan_id):
    policy = _policy(path)
    _require(policy['source'] == 'webshare', 'unsupported_provider')
    _require(1 <= item <= len(policy['static']), 'invalid_item')
    now = time.time()
    report, keys, _, samples = _plan(conn, policy, now)
    _require(report['revision'] == revision, 'revision_conflict')
    row = report['rows'][item - 1]
    _require(row['state'] == 'review', 'not_eligible')
    entry = policy['static'][item - 1]
    access = entry['id']
    # personal_check._tcp_failure maps ConnectionRefusedError to proxy_error.
    # A timeout can qualify for offline review only.
    series = [e for e in samples[access] if e.at >= row['first_at']]
    _require(all(e.status in ('proxy_error', 'connect_refused') for e in series), 'refusal_required')
    # A service Retry-After can be saved without a new observation. Literal
    # origins are redacted in history, so a match cannot be excluded for them.
    if personal_recovery._has(conn, 'private_check_delay'):
        origins = {e.stored_origin for e in series}
        for salt, tag, retry_at in conn.execute('SELECT salt,site,retry_at FROM private_check_delay'):
            _require(provider_sync._timestamp(retry_at) and isinstance(salt, bytes) and len(salt) == 16
                     and isinstance(tag, bytes) and len(tag) == 32, 'invalid_storage')
            _require(retry_at <= now or all('[' not in origin and
                     personal_recovery._digest(salt, 'site', origin) != tag for origin in origins), 'check_cooldown')
    account = provider_sync._account(conn)
    _require(provider_sync._account_id('system', 'webshare', account['ref'])
             and provider_sync._timestamp(account['last_sync']) and account['last_sync'] <= now,
             'account_unavailable')
    identity = next(key for key, (linked, _) in provider_sync._links(conn, 'webshare').items()
                    if linked == access)
    endpoint = next(personal._records(conn, access_ids=[access]))['proxy']
    binding = _digest([plan_id, account['ref'], identity, entry, endpoint])
    return keys[access], binding, account['ref'], identity, entry, endpoint


def _credentials(conn, ref, entry):
    vault = personal._system_vault()
    _require(vault is not None, 'vault_unavailable')
    token = vault.get(ref)
    _require(token.username == 'webshare' and re.fullmatch(r'[!-~]{1,1024}', token.password)
             and token.matches(token.password), 'account_unavailable')
    with vaults.AccessStore(conn, vault).resolve(entry['id'], access_revision=entry['revision']) as login:
        _require(isinstance(login.username, str) and isinstance(login.password, str), 'account_unavailable')
        return token.password, login.username, login.password


def _request(conn, client, deadline, path, *, params=None, body=None):
    _allowed(conn)
    remaining = deadline - time.monotonic()
    _require(remaining > 0, 'preview_timeout')
    method = 'POST' if body is not None else 'GET'
    if body is not None:
        _require(path == _REPLACE and body['dry_run'] is True, 'invalid_request')
    with client.stream(method, _BASE + path, params=params, json=body, timeout=min(6, remaining)) as reply:
        try:
            provider_lists.check_rate_limit(reply)
        except provider_lists.ProviderRate as exc:
            until = exc.retry_at or 0
            if exc.status_code == 429:
                until = max(until, exc.received_at + provider_sync.INTERVAL)
            # Do not change the connected account's sync history or its schedule.
            with conn:
                conn.execute("""INSERT INTO provider_webshare_pause VALUES('webshare',?)
                    ON CONFLICT(source) DO UPDATE SET retry_at=max(retry_at,excluded.retry_at)""", (until,))
            raise _Refused('provider_rate') from None
        _require(reply.status_code not in (401, 403), 'provider_denied')
        _require(reply.status_code in ((200, 201, 202) if body else (200,)), 'provider_unavailable')
        size = provider_lists._list_length(reply)
        _require(size is None or size <= _MAX_BYTES, 'provider_format')
        raw = bytearray()
        for chunk in reply.iter_bytes():
            _require(time.monotonic() < deadline, 'preview_timeout')
            _require(len(raw) + len(chunk) <= _MAX_BYTES, 'provider_format')
            raw.extend(chunk)
        _require(size is None or size == len(raw), 'provider_format')
        result = provider_lists._decode(raw.decode('utf-8'))
        _require(isinstance(result, dict), 'provider_format')
        return result


def _positive(value):
    return type(value) is int and 0 < value < 2**63


def _verify(conn, client, deadline, plan_id, identity, endpoint, username, password):
    plan = _request(conn, client, deadline, f'v2/subscription/plan/{plan_id}/')
    _require(_positive(plan.get('id')) and plan['id'] == plan_id and plan.get('status') == 'active'
             and plan.get('proxy_subtype') in ('default', 'premium', 'isp', 'datacenter_and_isp')
             and plan.get('pool_filter') != 'residential'
             and type(plan.get('automatic_refresh_frequency')) is int and plan['automatic_refresh_frequency'] == 0,
             'plan_conflict')
    _require(_positive(plan.get('proxy_replacements_available')), 'provider_limit')
    target = urlsplit(endpoint)
    page = _request(conn, client, deadline, 'v2/proxy/list/',
                    params=dict(mode='direct', plan_id=plan_id, proxy_address=target.hostname))
    rows = page.get('results')
    _require(_positive(page.get('count')) and page['count'] == 1 and page.get('next', '') is None
             and page.get('previous') is None and isinstance(rows, list) and len(rows) == 1
             and isinstance(rows[0], dict), 'inventory_conflict')
    row = rows[0]
    # Even an unhealthy direct row must still match the full synced access.
    _require(target.scheme == 'http' and type(row.get('valid')) is bool and isinstance(row.get('id'), str)
             and hashlib.sha256(row['id'].encode()).hexdigest() == identity
             and row.get('proxy_address') == target.hostname and _positive(row.get('port'))
             and row['port'] == target.port and row.get('username') == username
             and isinstance(row.get('password'), str)
             and hmac.compare_digest(row['password'].encode(), password.encode()), 'inventory_conflict')


def _validate(reply, body, request_id, plan_id):
    state = reply.get('state')
    _require(_positive(reply.get('id')) and (request_id is None or reply['id'] == request_id)
             and _positive(reply.get('plan_id', plan_id)) and reply.get('plan_id', plan_id) == plan_id
             and reply.get('dry_run') is True and reply.get('completed_at') is None
             and state in ('validating', 'validated', 'failed')
             and reply.get('to_replace') == body['to_replace']
             and reply.get('replace_with') == body['replace_with']
             and type(reply['to_replace']['count']) is int
             and type(reply['replace_with'][0]['count']) is int, 'preview_mismatch')
    if state != 'failed':
        _require(not reply.get('error') and not reply.get('error_code'), 'preview_mismatch')
        for field in ('proxies_removed', 'proxies_added'):
            value = reply.get(field)
            _require((state == 'validating' and value is None) or (_positive(value) and value == 1),
                     'preview_mismatch')
    return reply['id'], state


def _result(item, state, cached=False):
    result = dict(schema='provider-webshare-preview/1', item=item, dry_run=True, provider_changes=0,
                  state=state, cached=cached)
    if state == 'validated':
        result.update(proxies_removed=1, proxies_added=1)
    else:
        result['error'] = 'preview_failed'
    return result


def _run(conn, path, plan_id, item, revision):
    selection = _selection(conn, path, item, revision, plan_id)
    address, binding, ref, identity, entry, endpoint = selection
    conn.execute(_PREVIEWS)
    conn.execute(_PAUSE)
    saved = conn.execute('SELECT * FROM provider_webshare_preview WHERE address_key=?', (address,)).fetchone()
    request_id = None
    if saved:
        _require(saved['state'] != 'unknown', 'preview_unknown')
        if saved['state'] == 'validating':
            _require(saved['binding'] == binding and _positive(saved['request_id']), 'preview_conflict')
            request_id = saved['request_id']
        elif saved['binding'] == binding and saved['review'] == revision:
            return _result(item, saved['state'], cached=True)
    _allowed(conn)
    conn.commit()
    credentials = _credentials(conn, ref, entry)
    deadline = time.monotonic() + 30
    headers = {'Authorization': 'Token ' + credentials[0], 'Accept-Encoding': 'identity', 'Accept': 'application/json'}
    with httpx.Client(headers=headers, trust_env=False, follow_redirects=False, timeout=6) as client:
        _verify(conn, client, deadline, plan_id, identity, endpoint, *credentials[1:])
        _require(credentials == _credentials(conn, ref, entry), 'account_unavailable')
        conn.execute('BEGIN IMMEDIATE')
        _require(selection == _selection(conn, path, item, revision, plan_id), 'revision_conflict')
        _allowed(conn)
        current = conn.execute('SELECT * FROM provider_webshare_preview WHERE address_key=?', (address,)).fetchone()
        _require(current == saved, 'preview_conflict')
        if request_id is None:
            _require(time.monotonic() < deadline, 'preview_timeout')
            # Commit BEFORE sending. With a lost POST reply we cannot tell whether
            # Webshare created a job. Never automatically repeat this POST.
            conn.execute("INSERT OR REPLACE INTO provider_webshare_preview VALUES(?,?,?,NULL,'unknown')",
                         (address, binding, revision))
        conn.commit()
        body = dict(to_replace=dict(type='ip_address', ip_addresses=[urlsplit(endpoint).hostname], count=1),
                    replace_with=[dict(type='any', count=1)], dry_run=True)
        for poll in range(_POLLS + 1):
            if poll:
                time.sleep(1)
            resource = _REPLACE if request_id is None else f'{_REPLACE}{request_id}/'
            reply = _request(conn, client, deadline, resource, params=dict(plan_id=plan_id),
                             body=body if request_id is None else None)
            request_id, state = _validate(reply, body, request_id, plan_id)
            with conn:
                updated = conn.execute("""UPDATE provider_webshare_preview SET request_id=?, state=?, review=?
                    WHERE address_key=? AND binding=? AND (state='unknown' OR
                    (state='validating' AND request_id=?))""",
                    (request_id, state, revision, address, binding, request_id))
                _require(updated.rowcount == 1, 'preview_conflict')
            if state != 'validating':
                return _result(item, state)
        raise _Refused('preview_timeout')


def preview(data, path, plan_id, item, revision):
    try:
        with _index(data, write=True) as conn:
            return _run(conn, path, plan_id, item, revision)
    except vaults.SecretError:
        raise _Refused('vault_unavailable') from None
    except httpx.TimeoutException:
        raise _Refused('preview_timeout') from None
    except (httpx.HTTPError, httpx.StreamError, httpx.InvalidURL):
        raise _Refused('provider_unavailable') from None

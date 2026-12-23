"""Webshare dry runs and separately approved single-IP replacements."""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import math
import re
import sqlite3
import time
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import datetime
from urllib.parse import urlsplit

import httpx

from ..own import desk as personal, recovery as personal_recovery
from . import lists as provider_lists, sync as provider_sync
from proxy_workbench.base import secrets as vaults
from .replacement import (
    _address_key,
    _candidate,
    _digest,
    _has_ledger,
    _index,
    _inventory,
    _MAX_STATIC,
    _paused_origins,
    _plan,
    _plan_id,
    _policy,
    _record,
    _Refused,
    _refused_series,
    _request_code,
    _require,
    _submission,
    _synced_account,
    _validate as _validate_policy,
    _valid_entry,
    _webshare_job,
)

_BASE = 'https://proxy.webshare.io/api/'
_REPLACE = 'v3/proxy/replace/'
_MAX_BYTES = 131072
_POLLS = 10
# Keep an in-flight marker across policy edits, account reconnects and crashes.
# A terminal result can be reused only for the exact approval that requested it.
_PREVIEWS = """CREATE TABLE IF NOT EXISTS provider_webshare_preview(
    address_key TEXT PRIMARY KEY, binding TEXT NOT NULL, review TEXT NOT NULL,
    request_id INTEGER, state TEXT NOT NULL CHECK(state IN ('unknown','validating','validated','failed')))"""
# Keep older indexes readable. Never guess a start time for an old unknown POST.
_ATTEMPTS = """CREATE TABLE IF NOT EXISTS provider_webshare_preview_attempt(
    address_key TEXT PRIMARY KEY, started_at REAL NOT NULL, proof TEXT NOT NULL)"""
# The binding also covers live plan fields. Keep an offline hint separately,
# so a standalone dry run can never be shown as the saved queue's estimate.
_SCOPES = """CREATE TABLE IF NOT EXISTS provider_webshare_preview_scope(
    address_key TEXT PRIMARY KEY, scope TEXT NOT NULL)"""
_PAUSE = """CREATE TABLE IF NOT EXISTS provider_webshare_pause(
    source TEXT PRIMARY KEY, retry_at REAL NOT NULL)"""


def _allowed(conn):
    wait = conn.execute("SELECT retry_at FROM provider_webshare_pause WHERE source='webshare'").fetchone()
    _require(not wait or wait[0] <= time.time(), 'provider_rate')


def _selection(conn, path, item, revision, plan_id, *, reserve=False):
    # Desktop passes a validated object. The CLI must reread the policy
    # file on each check to catch edits while verifying the provider list.
    policy = path if isinstance(path, dict) else _policy(path)
    _require(policy['source'] == 'webshare', 'unsupported_provider')
    _require(1 <= item <= len(policy['static']), 'invalid_item')
    now = time.time()
    report, keys, prior, samples = _plan(conn, policy, now)
    _require(report['revision'] == revision, 'revision_conflict')
    row = report['rows'][item - 1]
    _require(row['state'] == 'review', 'not_eligible')
    entry = policy['static'][item - 1]
    access = entry['id']
    series = _refused_series(row, samples[access])
    _require(series, 'refusal_required')
    if personal_recovery._has(conn, 'private_check_delay'):
        _require(not _paused_origins(conn, {e.stored_origin for e in series}, now), 'check_cooldown')
    account = provider_sync._account(conn)
    _require(provider_sync._account_id('system', 'webshare', account['ref'])
             and provider_sync._timestamp(account['last_sync']) and account['last_sync'] <= now,
             'account_unavailable')
    identity = next(key for key, (linked, _) in provider_sync._links(conn, 'webshare').items()
                    if linked == access)
    endpoint = next(personal._records(conn, access_ids=[access]))['proxy']
    binding = _digest([plan_id, account['ref'], identity, entry, endpoint])
    if reserve:
        _record(conn, policy, report, keys, prior, samples, now, 'submitted', item, revision)
    return keys[access], binding, account['ref'], identity, entry, endpoint


def _token(ref):
    vault = personal._system_vault()
    _require(vault is not None, 'vault_unavailable')
    token = vault.get(ref)
    _require(token.username == 'webshare' and re.fullmatch(r'[!-~]{1,1024}', token.password)
             and token.matches(token.password), 'account_unavailable')
    return vault, token.password


def _credentials(conn, ref, entry):
    vault, token = _token(ref)
    with vaults.AccessStore(conn, vault).resolve(entry['id'], access_revision=entry['revision']) as login:
        _require(isinstance(login.username, str) and isinstance(login.password, str), 'account_unavailable')
        return token, login.username, login.password


def _request(conn, client, deadline, path, *, params=None, body=None, submit=False):
    _allowed(conn)
    remaining = deadline - time.monotonic()
    _require(remaining > 0, 'preview_timeout')
    method = 'POST' if body is not None else 'GET'
    if body is not None:
        _require(path == _REPLACE and body['dry_run'] is (not submit), 'invalid_request')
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
                    params={'mode': 'direct', 'plan_id': plan_id, 'proxy_address': target.hostname})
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
    return plan, row


def _body(endpoint, *, dry_run):
    return {'to_replace': {'type': 'ip_address', 'ip_addresses': [urlsplit(endpoint).hostname], 'count': 1},
            'replace_with': [{'type': 'any', 'count': 1}], 'dry_run': dry_run}


def _echo_key(reply):
    """Match both documented single-IP echoes without widening the approved set."""
    selector = reply.get('to_replace')
    if (type(selector) is dict and selector.keys() == {'type', 'ip_addresses'}
            and selector['type'] == 'ip_address' and type(selector['ip_addresses']) is list
            and len(selector['ip_addresses']) == 1 and type(selector['ip_addresses'][0]) is str):
        selector = dict(selector, count=1)
    # JSON encoding distinguishes true and 1, and also 1.0 and 1. Match the
    # original request including the IP, replacement quantity and dry-run flag.
    return _digest(dict(dry_run=reply.get('dry_run'), to_replace=selector, replace_with=reply.get('replace_with')))


def _client(token):
    headers = {'Authorization': 'Token ' + token, 'Accept-Encoding': 'identity', 'Accept': 'application/json'}
    return httpx.Client(headers=headers, trust_env=False, follow_redirects=False, timeout=6)


def _no_extra_charge(record, *, plan=False):
    # A quota is never permission to accept a separate fee. Reject even an
    # ambiguous new price field, including a string or boolean value.
    for field, value in record.items():
        if plan and field == 'monthly_price':
            continue
        if re.search(r'(?:^|_)(?:cost|price|charge|surcharge|fee|amount)(?:_|$)', field.lower()):
            _require(type(value) in (float, int) and value == 0, 'cost_unconfirmed')


def _validate(reply, body, request_id, plan_id):
    _no_extra_charge(reply)
    state = reply.get('state')
    _require(_positive(reply.get('id')) and (request_id is None or reply['id'] == request_id)
             and _positive(reply.get('plan_id', plan_id)) and reply.get('plan_id', plan_id) == plan_id
             and reply.get('dry_run') is True and reply.get('completed_at') is None
             and state in ('validating', 'validated', 'failed')
             and _echo_key(reply) == _digest(body), 'preview_mismatch')
    if state != 'failed':
        _require(not reply.get('error') and not reply.get('error_code'), 'preview_mismatch')
        for field in ('proxies_removed', 'proxies_added'):
            value = reply.get(field)
            _require((state == 'validating' and value is None) or (_positive(value) and value == 1),
                     'preview_mismatch')
    return reply['id'], state


def _result(item, state, cached=False):
    result = {'schema': 'provider-webshare-preview/1', 'item': item, 'dry_run': True, 'provider_changes': 0,
              'state': state, 'cached': cached}
    if state == 'validated':
        result.update(proxies_removed=1, proxies_added=1)
    else:
        result['error'] = 'preview_failed'
    return result


def _attempt_proof(token, binding, revision, plan, started):
    digest = _digest(['webshare-preview/1', binding, revision, plan, started])
    return hmac.new(token.encode(), digest.encode(), 'sha256').hexdigest()


def _scope(step, binding):
    return _digest([binding, step['key'], step['position']] if step else [binding, None])


def _save_scope(conn, address, step, binding):
    conn.execute(_SCOPES)
    conn.execute('INSERT OR REPLACE INTO provider_webshare_preview_scope VALUES(?,?)',
                 (address, _scope(step, binding)))


def _check_step(conn, step, plan_id):
    if step:
        _queue_clear(conn, plan_id)
        if step.get('desktop'):
            _require(_saved_key(conn) == step['key'], 'queue_conflict')


def _run(conn, path, plan_id, item, revision, *, step=None, poll_id=None):
    _check_step(conn, step, plan_id)
    selection = _selection(conn, path, item, revision, plan_id)
    address, binding, ref, identity, entry, endpoint = selection
    conn.execute(_PREVIEWS)
    conn.execute(_PAUSE)
    saved = conn.execute('SELECT * FROM provider_webshare_preview WHERE address_key=?', (address,)).fetchone()
    if poll_id is not None:
        _require(step and saved and saved['state'] == 'validating' and saved['review'] == revision
                 and saved['request_id'] == poll_id, 'preview_conflict')
    request_id = None
    if saved:
        _require(saved['state'] != 'unknown', 'preview_unknown')
    if saved and not step:
        if saved['state'] == 'validating':
            _require(saved['binding'] == binding and _positive(saved['request_id']), 'preview_conflict')
            request_id = saved['request_id']
        elif saved['binding'] == binding and saved['review'] == revision:
            return _result(item, saved['state'], cached=True)
    _allowed(conn)
    conn.commit()
    credentials = _credentials(conn, ref, entry)
    deadline = time.monotonic() + 30
    with _client(credentials[0]) as client:
        plan, row = _verify(conn, client, deadline, plan_id, identity, endpoint, *credentials[1:])
        if step:
            binding = _queue_binding(step, binding, plan, row, credentials[0])
        _require(credentials == _credentials(conn, ref, entry), 'account_unavailable')
        conn.execute('BEGIN IMMEDIATE')
        _check_step(conn, step, plan_id)
        _require(selection == _selection(conn, path, item, revision, plan_id), 'revision_conflict')
        _allowed(conn)
        current = conn.execute('SELECT * FROM provider_webshare_preview WHERE address_key=?', (address,)).fetchone()
        _require(current == saved, 'preview_conflict')
        if step and saved:
            if saved['state'] == 'validating':
                _require(saved['binding'] == binding and _positive(saved['request_id']), 'preview_conflict')
                request_id = saved['request_id']
                _save_scope(conn, address, step, binding)
            elif saved['binding'] == binding and saved['review'] == revision:
                # Upgrade older indexes only after the live binding is verified.
                _save_scope(conn, address, step, binding)
                return _result(item, saved['state'], cached=True)
        if request_id is None:
            _require(poll_id is None, 'preview_conflict')
            _require(time.monotonic() < deadline, 'preview_timeout')
            # Commit BEFORE sending. With a lost POST reply we cannot tell whether
            # Webshare created a job. Never automatically repeat this POST.
            conn.execute("INSERT OR REPLACE INTO provider_webshare_preview VALUES(?,?,?,NULL,'unknown')",
                         (address, binding, revision))
            started = float(time.time())
            conn.execute(_ATTEMPTS)
            conn.execute('INSERT OR REPLACE INTO provider_webshare_preview_attempt VALUES(?,?,?)',
                         (address, started, _attempt_proof(credentials[0], binding, revision, plan, started)))
            _save_scope(conn, address, step, binding)
        conn.commit()
        body = _body(endpoint, dry_run=True)
        for poll in range(_POLLS + 1):
            if poll:
                time.sleep(1)
            resource = _REPLACE if request_id is None else f'{_REPLACE}{request_id}/'
            reply = _request(conn, client, deadline, resource, params={'plan_id': plan_id},
                             body=body if request_id is None else None)
            request_id, state = _validate(reply, body, request_id, plan_id)
            with conn:
                if poll_id is not None:
                    conn.execute('BEGIN IMMEDIATE')
                    _check_step(conn, step, plan_id)
                    _require(selection == _selection(conn, path, item, revision, plan_id), 'revision_conflict')
                    _require(credentials == _credentials(conn, ref, entry), 'account_unavailable')
                updated = conn.execute("""UPDATE provider_webshare_preview SET request_id=?, state=?, review=?
                    WHERE address_key=? AND binding=? AND (state='unknown' OR
                    (state='validating' AND request_id=?))""",
                    (request_id, state, revision, address, binding, request_id))
                _require(updated.rowcount == 1, 'preview_conflict')
            if state != 'validating':
                return _result(item, state)
        raise _Refused('preview_timeout')


@contextmanager
def _online(data):
    try:
        with _index(data, write=True) as conn:
            yield conn
    except vaults.SecretError:
        raise _Refused('vault_unavailable') from None
    except httpx.TimeoutException:
        raise _Refused('preview_timeout') from None
    except (httpx.HTTPError, httpx.StreamError, httpx.InvalidURL):
        raise _Refused('provider_unavailable') from None


def preview(data, path, plan_id, item, revision):
    with _online(data) as conn:
        return _run(conn, path, plan_id, item, revision)


def _unused_id(conn, request_id, reason):
    if request_id is None:
        return
    if _has_ledger(conn, 'provider_webshare_preview'):
        _require(not conn.execute('SELECT 1 FROM provider_webshare_preview WHERE request_id=?',
                                  (request_id,)).fetchone(), reason)
    if _has_ledger(conn, 'provider_webshare_job'):
        _require(not conn.execute('SELECT 1 FROM provider_webshare_job WHERE request_id=? OR preview_id=?',
                                  (request_id, request_id)).fetchone(), reason)


def _lost_preview(conn, address, revision, request_id):
    _require(_has_ledger(conn, 'provider_webshare_preview_attempt'), 'preview_conflict')
    attempt = conn.execute("""SELECT binding,started_at,proof FROM provider_webshare_preview
        JOIN provider_webshare_preview_attempt USING(address_key)
        WHERE address_key=? AND review=? AND state='unknown' AND request_id IS NULL""",
        (address, revision)).fetchone()
    _require(attempt and provider_sync._timestamp(attempt['started_at'])
             and attempt['started_at'] <= time.time(), 'preview_conflict')
    _unused_id(conn, request_id, 'preview_conflict')
    return attempt


def _find_job(conn, client, deadline, plan_id, body_key, started):
    """Suggest only a unique match in a complete, bounded list. Never follow a supplied URL."""
    seen = set()
    total = candidate = None
    for number in range(1, 4):
        page = _request(conn, client, deadline, _REPLACE,
                        params={'plan_id': plan_id, 'page': number, 'page_size': 50})
        rows, count = page.get('results'), page.get('count')
        _require(isinstance(rows, list) and len(rows) <= 50 and type(count) is int and 0 <= count <= 150
                 and (total is None or total == count) and 'next' in page, 'job_list_incomplete')
        total = count
        for row in rows:
            _require(isinstance(row, dict) and _positive(row.get('id')) and row['id'] not in seen,
                     'job_list_incomplete')
            seen.add(row['id'])
            _require(_positive(row.get('plan_id', plan_id)), 'job_list_incomplete')
            if row.get('plan_id', plan_id) != plan_id:
                continue
            _require(type(row.get('dry_run')) is bool and isinstance(row.get('to_replace'), dict)
                     and isinstance(row.get('replace_with'), list), 'job_list_incomplete')
            if _echo_key(row) != body_key:
                continue
            created = _job_time(row.get('created_at'), 'job_list_incomplete')
            if started <= created <= min(started + 30, time.time()):
                _require(candidate is None, 'job_ambiguous')
                candidate = row
        if page['next'] is None:
            _require(len(seen) == total, 'job_list_incomplete')
            _require(candidate, 'job_not_found')
            return candidate
        _require(rows and len(seen) < total and isinstance(page['next'], str) and page['next'],
                 'job_list_incomplete')
    raise _Refused('job_list_incomplete')


def _offer_proof(token, context, job_id, created, expires, state):
    # JSON.stringify turns a whole-second timestamp into an integer.
    digest = _digest(['webshare-lookup/1', context, job_id, float(created), expires, state])
    return hmac.new(token.encode(), digest.encode(), 'sha256').hexdigest()


def _suggest(token, context, job_id, created, state):
    expires = int(time.time()) + 300
    proof = _offer_proof(token, context, job_id, created, expires, state)
    return dict(state='suggested', provider_changes=0, dry_run=True, job_id=str(job_id),
                offer=dict(created_at=created, expires=expires, proof=proof, state=state))


def _check_offer(offer, token, context, job_id, *, created=None, state=None):
    if offer is not None:
        now = time.time()
        proof = _offer_proof(token, context, job_id, offer['created_at'], offer['expires'], offer['state'])
        _require(now < offer['expires'] <= now + 300 and hmac.compare_digest(offer['proof'], proof)
                 and (created is None or (offer['created_at'], offer['state']) == (created, state)), 'offer_conflict')


def recover_preview(data, path, plan_id, item, revision, request_id, *, step=None, offer=None):
    """Verify one terminal estimate by GET. Never enter the preview creation path."""
    with _online(data) as conn:
        _check_step(conn, step, plan_id)
        selection = _selection(conn, path, item, revision, plan_id)
        address, binding, ref, identity, entry, endpoint = selection
        attempt = _lost_preview(conn, address, revision, request_id)
        _allowed(conn)
        conn.commit()
        credentials = _credentials(conn, ref, entry)
        find = request_id is None
        context = ['estimate', step and step['key'], revision, item, attempt['proof']]
        _check_offer(offer, credentials[0], context, request_id)
        deadline = time.monotonic() + 30
        with _client(credentials[0]) as client:
            plan, row = _verify(conn, client, deadline, plan_id, identity, endpoint, *credentials[1:])
            if step:
                binding = _queue_binding(step, binding, plan, row, credentials[0])
            started = attempt['started_at']
            proof = _attempt_proof(credentials[0], binding, revision, plan, started)
            _require(binding == attempt['binding'] and hmac.compare_digest(attempt['proof'], proof),
                     'preview_conflict')
            body = _body(endpoint, dry_run=True)
            if find:
                reply = _find_job(conn, client, deadline, plan_id, _digest(body), started)
                request_id = reply['id']
            else:
                reply = _request(conn, client, deadline, f'{_REPLACE}{request_id}/', params={'plan_id': plan_id})
            _, state = _validate(reply, body, request_id, plan_id)
            created = _job_time(reply.get('created_at'), 'preview_mismatch')
            _require(started <= created <= min(started + 30, time.time()), 'preview_mismatch')
            _require(state != 'validating', 'preview_pending')
        conn.execute('BEGIN IMMEDIATE')
        _check_step(conn, step, plan_id)
        _require(selection == _selection(conn, path, item, revision, plan_id), 'revision_conflict')
        _require(attempt == _lost_preview(conn, address, revision, request_id), 'preview_conflict')
        _require(credentials == _credentials(conn, ref, entry), 'account_unavailable')
        _allowed(conn)
        if find:
            return _suggest(credentials[0], context, request_id, created, state)
        _check_offer(offer, credentials[0], context, request_id, created=created, state=state)
        updated = conn.execute("""UPDATE provider_webshare_preview SET request_id=?, state=?
            WHERE address_key=? AND state='unknown' AND request_id IS NULL""", (request_id, state, address))
        _require(updated.rowcount == 1, 'preview_conflict')
        _save_scope(conn, address, step, binding)
        return _result(item, state)


# One committed local decision consumes one slot, including on an interrupted
# POST. Never infer that a job did not run from a network or parsing failure.
_JOBS = """CREATE TABLE IF NOT EXISTS provider_webshare_job(
    review TEXT PRIMARY KEY REFERENCES provider_replacement(review),
    approval TEXT UNIQUE NOT NULL, plan_id INTEGER NOT NULL, preview_id INTEGER NOT NULL,
    available INTEGER NOT NULL, body_key TEXT NOT NULL, old_port INTEGER NOT NULL,
    request_id INTEGER UNIQUE, new_endpoint TEXT,
    state TEXT NOT NULL CHECK(state IN
        ('unknown','validating','validated','processing','verifying','completed','failed')))"""


def _validated_preview(conn, address, binding, revision):
    _require(_has_ledger(conn, 'provider_webshare_preview'), 'preview_required')
    saved = conn.execute('SELECT * FROM provider_webshare_preview WHERE address_key=?', (address,)).fetchone()
    _require(saved and saved['state'] == 'validated' and saved['binding'] == binding
             and saved['review'] == revision and _positive(saved['request_id']), 'preview_required')
    return saved['request_id']


def _included(plan, *, allow_exhausted=False):
    _no_extra_charge(plan, plan=True)
    # Webshare's Manual Proxy Replacement terms include ten individual
    # replacements per paid plan. Reject enlarged or inconsistent balances.
    total = plan.get('proxy_replacements_total')
    used = plan.get('proxy_replacements_used')
    available = plan.get('proxy_replacements_available')
    price = plan.get('monthly_price')
    _require(plan.get('proxy_type') in ('shared', 'semidedicated', 'dedicated')
             and type(price) in (float, int) and math.isfinite(price) and price > 0
             and _positive(total) and total == 10 and type(used) is int and 0 <= used <= total
             and type(available) is int and available == total - used
             and (allow_exhausted or available > 0), 'included_quota_unverified')
    return available


def _summary(job, error=None):
    state = job['state']
    report = {'schema': 'provider-webshare-submission/1', 'dry_run': False, 'state': state,
              'code': _request_code(job['review']), 'provider_confirmed': state == 'completed',
              'provider_changes': 1 if state == 'completed' else None}
    if state == 'failed':
        report['error'] = 'submission_failed'
    elif state == 'unknown':
        report['error'] = 'submission_unknown'
    elif error and state != 'completed':
        report['error'] = error
    return report


def _replacement(conn, client, deadline, job, original):
    page = _request(conn, client, deadline, 'v2/proxy/list/replaced/',
                    params={'proxy_list_replacement': job['request_id']})
    rows = page.get('results')
    _require(_positive(page.get('count')) and page['count'] == 1 and page.get('next', '') is None
             and page.get('previous') is None and isinstance(rows, list) and len(rows) == 1
             and isinstance(rows[0], dict), 'replacement_unverified')
    row = rows[0]

    def key(field):
        address = row.get(field)
        _require(isinstance(address, str) and str(ipaddress.IPv4Address(address)) == address,
                 'replacement_unverified')
        return _address_key('webshare', {'proxy': 'http://' + address})

    port = row.get('replaced_with_port')
    linked_job = row.get('proxy_list_replacement', job['request_id'])
    plan = row.get('plan_id', job['plan_id'])
    _require(_positive(linked_job) and linked_job == job['request_id']
             and _positive(plan) and plan == job['plan_id']
             and row.get('reason') == 'proxy_replaced' and key('proxy') == original
             and _positive(row.get('proxy_port')) and row['proxy_port'] == job['old_port']
             and _positive(port) and port <= 65535, 'replacement_unverified')
    new = key('replaced_with')
    _, context = _submission(conn, 'webshare', _request_code(job['review']))
    before = json.loads(context['inventory'])
    _require(isinstance(before, dict) and list(before.values()).count(original) == 1
             and new != original and new not in before.values(), 'replacement_unverified')
    return _digest([new, port])


def _progress(reply, job):
    _no_extra_charge(reply)
    state = reply.get('state')
    request_id = reply.get('id')
    plan = reply.get('plan_id', job['plan_id'])
    _require(_positive(request_id) and request_id != job['preview_id']
             and (job['request_id'] is None or request_id == job['request_id'])
             and _positive(plan) and plan == job['plan_id'] and _echo_key(reply) == job['body_key']
             and state in ('validating', 'validated', 'processing', 'completed', 'failed'),
             'submission_mismatch')
    if state != 'failed':
        _require(not reply.get('error') and not reply.get('error_code')
                 and reply.get('reason') in (None, '', 'proxy_replaced'), 'submission_mismatch')
        for field in ('proxies_removed', 'proxies_added'):
            value = reply.get(field)
            _require((value is None and state == 'validating') or (_positive(value) and value == 1),
                     'submission_mismatch')
    if state == 'completed':
        _require(reply.get('reason') == 'proxy_replaced', 'submission_mismatch')
        state = 'verifying'
    return request_id, state


def _save_progress(conn, job, request_id, state, new=None):
    updated = conn.execute("""UPDATE provider_webshare_job SET request_id=?,state=?,new_endpoint=?
        WHERE review=? AND state=? AND request_id IS ?""",
        (request_id, state, new, job['review'], job['state'], job['request_id']))
    _require(updated.rowcount == 1, 'submission_conflict')


def _poll(conn, client, deadline, review, original, body=None):
    job = _webshare_job(conn, review)
    try:
        for poll in range(_POLLS + 1):
            if job['state'] in ('completed', 'failed'):
                return _summary(job)
            new = None
            request_id = job['request_id']
            if job['state'] == 'verifying':
                new = _replacement(conn, client, deadline, job, original)
                state = 'completed'
            else:
                if poll:
                    time.sleep(1)
                params = {'plan_id': job['plan_id']}
                if request_id is None:
                    # Only the process which just committed the reservation has a body.
                    _require(body and not poll and job['state'] == 'unknown'
                             and _digest(body) == job['body_key'], 'submission_unknown')
                    reply = _request(conn, client, deadline, _REPLACE, params=params, body=body, submit=True)
                else:
                    _require(_positive(request_id), 'invalid_storage')
                    reply = _request(conn, client, deadline, f'{_REPLACE}{request_id}/', params=params)
                request_id, state = _progress(reply, job)
            with conn:
                _save_progress(conn, job, request_id, state, new)
            job = _webshare_job(conn, review)
        return _summary(job, 'submission_pending')
    except _Refused as exc:
        return _summary(job, str(exc))
    except (OSError, sqlite3.Error, ValueError, TypeError, RecursionError, ArithmeticError,
            personal.PersonalError, httpx.HTTPError, httpx.StreamError, httpx.InvalidURL):
        return _summary(job, 'submission_pending')


def prepare_or_submit(data, path, plan_id, item, revision, approval, *, step=None):
    with _online(data) as conn:
        _check_step(conn, step, plan_id)
        selection = _selection(conn, path, item, revision, plan_id)
        address, binding, ref, identity, entry, endpoint = selection
        _require(ipaddress.ip_address(urlsplit(endpoint).hostname).version == 4, 'inventory_conflict')
        if not step:
            _queue_clear(conn, plan_id)
            preview_id = _validated_preview(conn, address, binding, revision)
        else:
            _require(_has_ledger(conn, 'provider_webshare_preview'), 'preview_required')
        _allowed(conn)
        conn.commit()
        credentials = _credentials(conn, ref, entry)
        deadline = time.monotonic() + 30
        with _client(credentials[0]) as client:
            plan, row = _verify(conn, client, deadline, plan_id, identity, endpoint, *credentials[1:])
            if step:
                binding = _queue_binding(step, binding, plan, row, credentials[0])
                preview_id = _validated_preview(conn, address, binding, revision)
            available = _included(plan)
            _require(row['valid'] is False, 'provider_failure_unconfirmed')
            body = _body(endpoint, dry_run=False)
            proof = _digest(['webshare-submit/1', revision, item, binding, preview_id, plan, body])
            digest = hmac.new(credentials[0].encode(), proof.encode(), 'sha256').hexdigest()
            _require(credentials == _credentials(conn, ref, entry), 'account_unavailable')
            if approval is not None:
                _require(hmac.compare_digest(approval, digest), 'approval_conflict')
            conn.execute('BEGIN IMMEDIATE')
            _check_step(conn, step, plan_id)
            policy = path if isinstance(path, dict) else _policy(path)
            current = _selection(conn, policy, item, revision, plan_id, reserve=approval is not None)
            _require(selection == current, 'revision_conflict')
            _require(preview_id == _validated_preview(conn, address, binding, revision), 'preview_required')
            _allowed(conn)
            if approval is None:
                return {'schema': 'provider-webshare-approval/1', 'state': 'confirmation_required',
                        'item': item, 'revision': revision, 'approval': digest, 'dry_run': True, 'provider_changes': 0,
                        'included_available': available, 'included_required': 1,
                        'estimated_additional_cost_usd': 0, 'provider_price_quote': False,
                        'cost_basis': 'included_plan_balance',
                        **({'monthly_price_usd': plan['monthly_price']} if step else {}),
                        'proxies_removed': 1, 'proxies_added': 1, 'replace_with': 'any'}
            decision, context = _submission(conn, 'webshare', _request_code(revision))
            _require(decision['review'] == revision, 'submission_conflict')
            _queue_clear(conn, plan_id)
            before = json.loads(context['inventory'])
            _require(isinstance(before, dict) and list(before.values()).count(address) == 1, 'inventory_conflict')
            conn.execute(_JOBS)
            conn.execute("""INSERT INTO provider_webshare_job
                (review,approval,plan_id,preview_id,available,body_key,old_port,state)
                VALUES(?,?,?,?,?,?,?,'unknown')""",
                (revision, approval, plan_id, preview_id, available, _digest(body), urlsplit(endpoint).port))
            # A standalone approval has a one-step history of its own. Use a
            # distinct namespace so it can never advance a CLI or Desktop queue.
            if step is None:
                step = dict(key=_single_key(plan_id, revision, item),
                            position=0, revision=revision)
            _reserve_step(conn, policy, step, plan, credentials[0])
            _require(time.monotonic() < deadline, 'preview_timeout')
            conn.commit()
            return _poll(conn, client, deadline, revision, address, body)


def status(data, code):
    with _online(data) as conn:
        decision, context = _submission(conn, 'webshare', code)
        job = _webshare_job(conn, decision['review'])
        _require(job, 'request_not_found')
        if job['state'] in ('unknown', 'completed', 'failed'):
            return _summary(job)
        account = provider_sync._account(conn)
        _require(account and provider_sync._account_id('system', 'webshare', account['ref']) == context['account_id'],
                 'account_changed')
        _require(not account['failure'], 'account_unavailable')
        _allowed(conn)
        conn.commit()
        with _client(_token(account['ref'])[1]) as client:
            return _poll(conn, client, time.monotonic() + 30, decision['review'], decision['address_key'])


@dataclass(frozen=True)
class _RecordedJob:
    decision: sqlite3.Row
    context: sqlite3.Row
    job: sqlite3.Row
    reservation: sqlite3.Row
    account: sqlite3.Row


def _recorded_job(conn, code):
    decision, context = _submission(conn, 'webshare', code)
    job = _webshare_job(conn, decision['review'])
    _require(job, 'request_not_found')
    account = provider_sync._account(conn)
    _require(account and provider_sync._account_id('system', 'webshare', account['ref']) == context['account_id'],
             'account_changed')
    _require(not account['failure'] and not provider_sync._awaiting_review(conn, account), 'account_unavailable')
    _require(_has_ledger(conn, 'provider_webshare_queue'), 'missing_context')
    reservation = conn.execute('SELECT * FROM provider_webshare_queue WHERE review=?', (job['review'],)).fetchone()
    _require(reservation, 'missing_context')
    _require(_positive(job['plan_id']) and _positive(job['preview_id'])
             and _positive(job['old_port']) and job['old_port'] <= 65535
             and (job['request_id'] is None if job['state'] == 'unknown' else _positive(job['request_id']))
             and job['request_id'] != job['preview_id']
             and (job['new_endpoint'] is not None) == (job['state'] == 'completed'), 'invalid_storage')
    return _RecordedJob(decision, context, job, reservation, account)


def _unchanged(conn, item, token):
    code = _request_code(item.job['review'])
    _require(item == _recorded_job(conn, code), 'submission_conflict')
    if token is not None:
        _require(token == _token(item.account['ref'])[1], 'account_changed')


def _batch_entry(conn, item, endpoint, entries, inventory):
    # Look up the exact IP and port. The existing reconciliation rules also
    # reject duplicate addresses, crossed provider identities and old logins.
    _synced_account(conn, 'webshare', item.decision, item.context, time.time())
    entry = entries.get(endpoint)
    _require(entry, 'replacement_unverified')
    address, summary, _ = _candidate(conn, 'webshare', entry, item.decision, item.context, time.time(),
                                     inventory=inventory)
    if _has_ledger(conn, 'provider_replacement_receipt'):
        expected = item.job['review'], address, _digest(entry)
        for row in conn.execute("""SELECT review,address_key,entry_key FROM provider_replacement_receipt
                WHERE review=? OR address_key=? OR entry_key=?""", expected):
            _require(tuple(row) == expected, 'already_matched')
    return summary


def _batch_entries(conn):
    entries = {}
    matches, complete = _inventory(conn, 'webshare', endpoints=entries)
    _require(complete, 'incomplete_inventory')
    _require(all(len(group) == 1 for group in matches.values()), 'ambiguous_address')
    return entries, (matches, complete)


# Track the last explicit Desktop selection per period. Store no endpoints,
# provider replies or credentials. A new selection cannot inherit late errors
# from a previous check of the same request.
_WATCH = """CREATE TABLE IF NOT EXISTS provider_webshare_watch(
    id INTEGER PRIMARY KEY AUTOINCREMENT, period_start TEXT NOT NULL,
    review TEXT UNIQUE NOT NULL REFERENCES provider_webshare_job(review),
    issue TEXT NOT NULL DEFAULT '')"""


def _remember_batch(conn, items):
    conn.execute(_WATCH)
    for start in {item.decision['period_start'] for item in items.values()}:
        conn.execute('DELETE FROM provider_webshare_watch WHERE period_start=?', (start,))
    return {code: conn.execute('INSERT INTO provider_webshare_watch(period_start,review) VALUES(?,?)',
                               (item.decision['period_start'], item.job['review'])).lastrowid
            for code, item in items.items()}


def _unique_pair(conn, item, endpoint):
    _require(not conn.execute('SELECT 1 FROM provider_webshare_job WHERE review<>? AND new_endpoint=?',
                              (item.job['review'], endpoint)).fetchone(), 'ambiguous_address')


def saved_batch(conn, period_start, now):
    """Rebuild the last Desktop selection in the archive's read-only transaction."""
    if not _has_ledger(conn, 'provider_webshare_watch'):
        return
    selection = conn.execute('SELECT review,issue FROM provider_webshare_watch WHERE period_start=? '
                             'ORDER BY id LIMIT 11', (period_start,)).fetchall()
    if not selection:
        return
    _require(len(selection) <= 10, 'invalid_storage')
    rows = []
    snapshot = None
    for review, issue in selection:
        code = _request_code(review)
        row = dict(code=code)
        rows.append(row)
        try:
            item = _recorded_job(conn, code)
            _require(item.job['review'] == review and item.decision['period_start'] == period_start,
                     'missing_context')
            summary = _summary(item.job)
            row.update(state=summary['state'], provider_confirmed=summary['provider_confirmed'])
            if 'error' in summary:
                row['error'] = summary['error']
                continue
            _synced_account(conn, 'webshare', item.decision, item.context, now)
            if snapshot is None:
                snapshot = _batch_entries(conn)
            if row['provider_confirmed']:
                endpoint = item.job['new_endpoint']
                _unique_pair(conn, item, endpoint)
                row['synced_entry'] = _batch_entry(conn, item, endpoint, *snapshot)
                continue
            # Recheck temporary gates. Never offer conflicting or unrecognized
            # outcomes for resumption, or echo arbitrary text from storage.
            _require(issue != 'inventory_conflict', 'inventory_conflict')
            _require(issue not in ('provider_denied', 'vault_unavailable'), 'provider_denied')
            _require(issue in ('', 'submission_pending', 'preview_timeout', 'provider_unavailable',
                               'provider_rate', 'sync_required'), 'replacement_unverified')
            _allowed(conn)
            row['error'] = 'submission_pending'
        except _Refused as exc:
            row['error'] = str(exc)
    result = dict(rows=rows, matched=sum('synced_entry' in row for row in rows), provider_changes=0)
    if any(row.get('error') == 'provider_rate' for row in rows):
        result['retry_at'] = provider_sync._timestamp(conn.execute(
            "SELECT retry_at FROM provider_webshare_pause WHERE source='webshare'").fetchone()[0])
    return result


def status_batch(data, codes, *, desktop=False):
    """One GET per pending job, then verify distinct pairs against one local snapshot."""
    _require(re.fullmatch(r'[a-f0-9]{12}(?:,[a-f0-9]{12}){0,9}', codes), 'invalid_arguments')
    with _online(data) as conn:
        items = {code: _recorded_job(conn, code) for code in dict.fromkeys(codes.split(','))}
        entries, inventory = _batch_entries(conn)
        # Commit before the first GET, even if Desktop loses the HTTP response.
        watch = _remember_batch(conn, items) if desktop else {}
        conn.commit()
        rows, pairs = {}, {}
        deadline = time.monotonic() + 30
        token = None
        for code, item in items.items():
            job = item.job
            rows[code] = _summary(job)
            if job['state'] in ('unknown', 'failed'):
                continue
            if job['state'] == 'completed':
                pairs[code] = job['new_endpoint']
                continue
            try:
                _allowed(conn)
                if token is None:
                    token = _token(item.account['ref'])[1]
                _unchanged(conn, item, token)
                with _client(token) as client:
                    if job['state'] != 'verifying':
                        reply = _request(conn, client, deadline, f"{_REPLACE}{job['request_id']}/",
                                         params={'plan_id': job['plan_id']})
                        request_id, state = _progress(reply, job)
                        with conn:
                            conn.execute('BEGIN IMMEDIATE')
                            _unchanged(conn, item, token)
                            _save_progress(conn, job, request_id, state)
                            job = _webshare_job(conn, job['review'])
                        item = items[code] = replace(item, job=job)
                        rows[code] = _summary(job, 'submission_pending')
                        if state != 'verifying':
                            continue
                    _synced_account(conn, 'webshare', item.decision, item.context, time.time())
                    pairs[code] = _replacement(conn, client, deadline, job, item.decision['address_key'])
            except _Refused as exc:
                rows[code] = _summary(item.job, str(exc))
            except (OSError, ValueError, TypeError, RecursionError, ArithmeticError, personal.PersonalError,
                    httpx.HTTPError, httpx.StreamError, httpx.InvalidURL):
                rows[code] = _summary(item.job, 'submission_pending')

        # Stage the pairs before confirming any. Two jobs claiming a single
        # successor must not let whichever happened to run first win.
        if pairs:
            conn.execute('BEGIN IMMEDIATE')
            if (entries, inventory) != _batch_entries(conn):
                if watch:
                    conn.executemany("UPDATE provider_webshare_watch SET issue='inventory_conflict' WHERE id=?",
                                     ((watch_id,) for watch_id in watch.values()))
                    conn.commit()
                raise _Refused('inventory_conflict')
            claims = Counter(pairs.values())
            for code, endpoint in pairs.items():
                item = items[code]
                job = item.job
                try:
                    _unchanged(conn, item, token)
                    _require(claims[endpoint] == 1, 'ambiguous_address')
                    _unique_pair(conn, item, endpoint)
                    summary = _batch_entry(conn, item, endpoint, entries, inventory)
                    if job['state'] == 'verifying':
                        _save_progress(conn, job, job['request_id'], 'completed', endpoint)
                    rows[code] = dict(_summary(_webshare_job(conn, job['review'])), synced_entry=summary)
                except _Refused as exc:
                    rows[code] = dict(_summary(job), error=str(exc))
        for code, watch_id in watch.items():
            if issue := rows[code].get('error'):
                conn.execute('UPDATE provider_webshare_watch SET issue=? WHERE id=?', (issue, watch_id))
        result = dict(schema='provider-webshare-status-batch/1', provider_changes=0, rows=list(rows.values()),
                      matched=sum('synced_entry' in row for row in rows.values()))
        if result['matched'] != len(rows):
            result['error'] = 'batch_incomplete'
        return result


# Each row is committed with its single-IP reservation, before the POST.
# Only this precise chain of local decisions may advance the original review.
_QUEUE = """CREATE TABLE IF NOT EXISTS provider_webshare_queue(
    queue_key TEXT NOT NULL, position INTEGER NOT NULL,
    review TEXT UNIQUE NOT NULL REFERENCES provider_webshare_job(review),
    next_revision TEXT NOT NULL, terms TEXT NOT NULL, PRIMARY KEY(queue_key,position))"""


def _queue_clear(conn, plan_id):
    # A new offline digest must not bypass an unresolved job on this plan.
    if _has_ledger(conn, 'provider_webshare_job'):
        pending = conn.execute("""SELECT 1 FROM provider_webshare_job
            WHERE plan_id=? AND state NOT IN ('completed','failed') LIMIT 1""", (plan_id,)).fetchone()
        _require(not pending, 'queue_pending')


def _queue_step(conn, path, plan_id, revision, order, *, inspect=False, allow_stale=False):
    key = _digest(['webshare-queue/1', plan_id, revision, order])
    history = []
    terms = available = None
    if _has_ledger(conn, 'provider_webshare_queue'):
        for row in conn.execute('SELECT * FROM provider_webshare_queue WHERE queue_key=? ORDER BY position', (key,)):
            index = len(history)
            job = _webshare_job(conn, row['review'])
            _require(index < len(order) and row['position'] == index and row['review'] == revision
                     and job and job['plan_id'] == plan_id and (not history or
                     (terms == row['terms'] and job['available'] == available)), 'queue_conflict')
            history.append(dict(item=order[index], code=_request_code(revision), state=job['state']))
            revision, terms, available = row['next_revision'], row['terms'], job['available'] - 1
            if job['state'] != 'completed':
                return 'stopped', history, None
    if len(history) == len(order):
        return 'completed', history, None
    _queue_clear(conn, plan_id)
    policy = path if isinstance(path, dict) else _policy(path)
    _require(policy['source'] == 'webshare' and 'proposal_hours' in policy, 'queue_policy_required')
    remaining = order[len(history):]
    try:
        report, keys, _, _ = _plan(conn, policy, time.time())
        _require(report['revision'] == revision, 'revision_conflict')
        _require(set(remaining) <= set(report['proposals']), 'not_eligible')
    except _Refused:
        # Keep confirmed receipts visible after checks expire, without authorizing another step.
        if allow_stale:
            return 'stale', history, None
        raise
    if inspect and _has_ledger(conn, 'provider_webshare_preview'):
        address = keys[policy['static'][remaining[0] - 1]['id']]
        if conn.execute("SELECT 1 FROM provider_webshare_preview WHERE address_key=? AND state='unknown'",
                        (address,)).fetchone():
            return 'preview_unknown', history, None
    return 'ready', history, dict(key=key, revision=revision, position=len(history),
                                  remaining=len(remaining), item=remaining[0], terms=terms, available=available)


def _terms(plan, token):
    # The two counters change after each job. Bind the rest of the plan and
    # the account key, without retaining either in the index.
    stable = {k: v for k, v in plan.items() if k not in
              ('proxy_replacements_used', 'proxy_replacements_available', 'updated_at')}
    return hmac.new(token.encode(), _digest(stable).encode(), 'sha256').hexdigest()


def _single_key(plan_id, revision, item):
    return _digest(['webshare-single/1', plan_id, revision, item])


def single_plan(conn, review):
    # The log retains the digest, not the policy or its original row number.
    # Check the bounded set of valid positions. A queue of one is still a queue.
    if _has_ledger(conn, 'provider_webshare_queue'):
        row = conn.execute('''SELECT j.plan_id,q.queue_key FROM provider_webshare_job j
            JOIN provider_webshare_queue q USING(review) WHERE j.review=? AND q.position=0
            AND j.state='unknown' AND j.request_id IS NULL''', (review,)).fetchone()
        if row and _positive(row['plan_id']) and any(
                row['queue_key'] == _single_key(row['plan_id'], review, i) for i in range(1, _MAX_STATIC + 1)):
            return row['plan_id']


def _recovery_snapshot(conn, code, request_id, desktop):
    decision, context = _submission(conn, 'webshare', code)
    job = _webshare_job(conn, decision['review'])
    _require(job and job['state'] == 'unknown' and job['request_id'] is None
             and _has_ledger(conn, 'provider_webshare_queue'), 'queue_conflict')
    _unused_id(conn, request_id, 'submission_conflict')
    history = conn.execute("""SELECT q.queue_key,q.position,q.review,q.terms,j.state,j.new_endpoint,d.address_key
        FROM provider_webshare_queue q JOIN provider_webshare_job j USING(review)
        JOIN provider_replacement d USING(review)
        WHERE q.queue_key=(SELECT queue_key FROM provider_webshare_queue WHERE review=?)
        ORDER BY q.position""", (job['review'],)).fetchall()
    _require(history and history[-1]['review'] == job['review']
             and all(r['position'] == i and r['terms'] == history[-1]['terms']
                     for i, r in enumerate(history))
             and all(r['state'] == 'completed' for r in history[:-1]), 'queue_conflict')
    if desktop is not None and desktop[0] is None:
        _require(len(history) == 1 and single_plan(conn, job['review']) == desktop[1], 'queue_conflict')
    elif desktop is not None:
        # Stay bound to the displayed queue and plan, including at the final write.
        _require(desktop == (history[-1]['queue_key'], job['plan_id'])
                 and _has_ledger(conn, 'provider_webshare_selection')
                 and _saved_key(conn) == history[-1]['queue_key'], 'queue_conflict')
    now = time.time()
    account = _synced_account(conn, 'webshare', decision, context, now)
    matches, complete = _inventory(conn, 'webshare')
    before = json.loads(context['inventory'])
    _require(complete and isinstance(before, dict) and len(before) == len(set(before.values()))
             and len(matches) == len(before) and all(len(group) == 1 for group in matches.values()),
             'incomplete_inventory')
    _require(decision['address_key'] not in matches, 'original_present')
    # One refresh can apply several queue steps at once. Account for all
    # earlier verified pairs before isolating the last unmatched endpoint.
    old = set(before.values())
    _require(old - matches.keys() == {r['address_key'] for r in history}, 'inventory_conflict')
    added = {}
    for address in matches.keys() - old:
        access, revision, *_ = matches[address][0]
        proxy = next(personal._records(conn, access_ids=[access]))['proxy']
        added[_digest([address, urlsplit(proxy).port])] = dict(id=access, revision=revision)
    for row in history[:-1]:
        _require(added.pop(row['new_endpoint'], None), 'inventory_conflict')
    _require(len(added) == 1, 'inventory_conflict')
    endpoint, entry = added.popitem()
    _, _, inventory = _candidate(conn, 'webshare', entry, decision, context, now)
    return decision, context, job, history, account, endpoint, inventory


def _job_time(value, reason='submission_mismatch'):
    try:
        stamp = datetime.fromisoformat(value)
        if stamp.tzinfo is not None:
            return stamp.timestamp()
    except (TypeError, ValueError, OverflowError, OSError):
        pass
    raise _Refused(reason)


def recover(data, code, request_id, *, desktop=None, offer=None):
    """Verify an operator-supplied job ID without trusting or staging it for polling."""
    with _online(data) as conn:
        snapshot = _recovery_snapshot(conn, code, request_id, desktop)
        decision, _, job, history, account, endpoint, inventory = snapshot
        _allowed(conn)
        conn.commit()
        token = _token(account['ref'])[1]
        find = request_id is None
        context = ['submission', desktop, job['review'], job['approval'], account['last_sync'], endpoint, inventory]
        _check_offer(offer, token, context, request_id)
        deadline = time.monotonic() + 30
        plan_id = job['plan_id']
        with _client(token) as client:
            plan = _request(conn, client, deadline, f'v2/subscription/plan/{plan_id}/')
            _require(_terms(plan, token) == history[-1]['terms']
                     and _included(plan, allow_exhausted=True) == job['available'] - 1, 'queue_plan_changed')
            if find:
                reply = _find_job(conn, client, deadline, plan_id, job['body_key'], decision['recorded_at'])
                request_id = reply['id']
            else:
                reply = _request(conn, client, deadline, f'{_REPLACE}{request_id}/', params={'plan_id': plan_id})
            candidate = dict(job, request_id=request_id)
            _, state = _progress(reply, candidate)
            _require(state == 'verifying', 'replacement_unverified')
            # Exclude an old job for a reissued IP or a later independent
            # replacement. The original submit had a 30-second budget.
            created = _job_time(reply.get('created_at'))
            completed = _job_time(reply.get('completed_at'))
            _require(decision['recorded_at'] <= created <= decision['recorded_at'] + 30
                     and created <= completed <= account['last_sync'], 'submission_mismatch')
            if not find:
                pair = _replacement(conn, client, deadline, candidate, decision['address_key'])
                _require(pair == endpoint, 'replacement_unverified')
        conn.execute('BEGIN IMMEDIATE')
        _allowed(conn)
        _require(snapshot == _recovery_snapshot(conn, code, request_id, desktop)
                 and token == _token(account['ref'])[1], 'submission_conflict')
        if find:
            return _suggest(token, context, request_id, created, 'completed')
        _check_offer(offer, token, context, request_id, created=created, state='completed')
        updated = conn.execute("""UPDATE provider_webshare_job SET request_id=?,state='completed',new_endpoint=?
            WHERE review=? AND state='unknown' AND request_id IS NULL""", (request_id, pair, job['review']))
        _require(updated.rowcount == 1, 'submission_conflict')
        return _summary(_webshare_job(conn, job['review']))


def _queue_binding(step, binding, plan, row, token):
    available = _included(plan)
    _require(row['valid'] is False, 'provider_failure_unconfirmed')
    _require(available >= step['remaining'], 'provider_limit')
    if step['position']:
        _require(available == step['available'] and _terms(plan, token) == step['terms'], 'queue_plan_changed')
    return _digest([step['key'], step['position'], binding, plan])


def _reserve_step(conn, policy, step, plan, token):
    # Recompute after _record in the same transaction. An unrelated local
    # change after this commit invalidates the next step, even if still eligible.
    if step.get('desktop'):
        # Another window may have replaced the saved selection during the GETs.
        _require(_saved_key(conn) == step['key'], 'queue_conflict')
    next_revision = _plan(conn, policy, time.time())[0]['revision']
    conn.execute(_QUEUE)
    conn.execute('INSERT INTO provider_webshare_queue VALUES(?,?,?,?,?)',
                 (step['key'], step['position'], step['revision'], next_revision, _terms(plan, token)))


def queue(data, path, plan_id, revision, items, item, estimate, approval, *, preview_id=None):
    _require(re.fullmatch(r'[1-9][0-9]{0,2}(?:,[1-9][0-9]{0,2}){0,9}', items), 'invalid_arguments')
    order = [int(value) for value in items.split(',')]
    _require(len(set(order)) == len(order), 'invalid_arguments')
    with _index(data, write=False) as conn:
        state, history, step = _queue_step(conn, path, plan_id, revision, order, inspect=item is None)
    if item is None:
        return dict(schema='provider-webshare-queue/1', state=state, order=order, history=history,
                    next_item=step['item'] if step else None, dry_run=True, provider_changes=0,
                    **({'blocked_item': order[len(history)]} if state == 'preview_unknown' else {}))
    return _queue_action(data, path, plan_id, revision, order, step, item, estimate, approval,
                         preview_id=preview_id)


def _queue_action(data, path, plan_id, revision, order, step, item, estimate, approval, *, preview_id=None):
    _require(step and item == step['item'], 'queue_out_of_order')
    if preview_id is not None:
        result = recover_preview(data, path, plan_id, item, step['revision'], preview_id, step=step)
    elif estimate:
        with _online(data) as conn:
            result = _run(conn, path, plan_id, item, step['revision'], step=step)
    else:
        result = prepare_or_submit(data, path, plan_id, item, step['revision'], approval, step=step)
    if 'revision' in result:
        result.update(revision=revision, step_revision=step['revision'])
    result.update(queue_order=order, queue_position=step['position'] + 1, queue_revision=revision)
    return result


# Only the latest Desktop selection is retained. The append-only CLI ledger,
# not this bookmark, determines the next item and survives a changed selection.
_DESKTOP = """CREATE TABLE IF NOT EXISTS provider_webshare_selection(
    slot INTEGER PRIMARY KEY CHECK(slot=1), queue_key TEXT NOT NULL, selection TEXT NOT NULL)"""


def _saved_key(conn):
    row = conn.execute('SELECT queue_key,selection FROM provider_webshare_selection WHERE slot=1').fetchone()
    if row:
        _, plan_id, revision, order = _desktop_selection(json.loads(row['selection']))
        _require(row['queue_key'] == _digest(['webshare-queue/1', plan_id, revision, order]), 'queue_conflict')
        return row['queue_key']


def _desktop_selection(selection):
    _require(isinstance(selection, dict) and set(selection) == {'plan_id', 'revision', 'policy', 'order'},
             'invalid_request')
    policy = _validate_policy(selection['policy'])
    plan_id = _plan_id(selection['plan_id'], 'invalid_request')
    revision, order = selection['revision'], selection['order']
    _require(policy['source'] == 'webshare' and 'proposal_hours' in policy
             and isinstance(revision, str) and re.fullmatch('[a-f0-9]{64}', revision)
             and isinstance(order, list) and 1 <= len(order) <= 10
             and all(type(i) is int and 1 <= i <= len(policy['static']) for i in order)
             and len(set(order)) == len(order), 'invalid_request')
    return policy, plan_id, revision, order


def _desktop_estimate(conn, policy, step):
    """Local display only. Approval still requires the live binding and exact plan."""
    if not _has_ledger(conn, 'provider_webshare_preview'):
        return {}
    entry = policy['static'][step['item'] - 1]
    address = _address_key('webshare', next(personal._records(conn, access_ids=[entry['id']])))
    row = conn.execute('SELECT * FROM provider_webshare_preview WHERE address_key=?', (address,)).fetchone()
    if not row:
        return {}
    scope = None
    if _has_ledger(conn, 'provider_webshare_preview_scope'):
        scope = conn.execute('SELECT scope FROM provider_webshare_preview_scope WHERE address_key=?',
                             (address,)).fetchone()
    matches = row['review'] == step['revision'] and (not scope or scope[0] == _scope(step, row['binding']))
    state = row['state']
    if state == 'unknown':
        blocked = dict(state='preview_unknown', blocked_item=step['item'], next_item=None)
        if matches:
            try:
                attempt = _lost_preview(conn, address, step['revision'], None)
            except _Refused:
                return blocked
            blocked.update(preview_state=state, started_at=attempt['started_at'])
        return blocked
    if matches and _positive(row['request_id']):
        if state == 'validating':
            return dict(preview_state=state, job_id=str(row['request_id']))
        if scope:
            return dict(preview_state=state)
    if state == 'validating':
        return dict(state='stale', blocked_item=step['item'], next_item=None)
    return {}


def _desktop_offer(payload, fields):
    if 'offer' in payload:
        offer = payload['offer']
        _require(isinstance(offer, dict) and set(offer) == {'created_at', 'expires', 'proof', 'state'}
                 and offer['state'] in ('completed', 'validated', 'failed')
                 and provider_sync._timestamp(offer['created_at']) and type(offer['expires']) is int
                 and isinstance(offer['proof'], str) and re.fullmatch('[a-f0-9]{64}', offer['proof']),
                 'invalid_request')
        _require(time.time() < offer['expires'] <= time.time() + 300, 'offer_conflict')
        fields.add('offer')


def _save_selection(conn, policy, plan_id, revision, order):
    _, history, step = _queue_step(conn, policy, plan_id, revision, order)
    _require(step and not history, 'queue_conflict')
    selection = dict(policy=policy, plan_id=str(plan_id), revision=revision, order=order)
    conn.execute(_DESKTOP)
    conn.execute('INSERT OR REPLACE INTO provider_webshare_selection VALUES(1,?,?)',
                 (step['key'], json.dumps(selection, separators=(',', ':'))))
    return dict(state='saved', provider_changes=0, dry_run=True)


def desktop_queue(data, payload):
    action = payload['action']
    if action == 'webshare-status-batch':
        codes = payload.get('codes')
        _require(set(payload) == {'action', 'codes', 'confirm'} and payload['confirm'] is True
                 and isinstance(codes, list) and 1 <= len(codes) <= 10
                 and all(isinstance(code, str) and re.fullmatch('[a-f0-9]{12}', code) for code in codes),
                 'invalid_request')
        return status_batch(data, ','.join(codes), desktop=True)
    if action in ('webshare-status', 'webshare-recover', 'webshare-recover-single', 'queue-find-submission'):
        fields = {'action', 'code', 'confirm'}
        if action != 'webshare-status':
            fields.add('plan_id')
            if action != 'queue-find-submission':
                fields.add('job_id')
        if action in ('webshare-recover', 'queue-find-submission'):
            fields.add('queue_key')
        if action == 'webshare-recover':
            _desktop_offer(payload, fields)
        _require(set(payload) == fields and payload['confirm'] is True
                 and isinstance(payload['code'], str) and re.fullmatch('[a-f0-9]{12}', payload['code']),
                 'invalid_request')
        if action == 'webshare-status':
            return status(data, payload['code'])
        key = payload.get('queue_key')
        if action in ('webshare-recover', 'queue-find-submission'):
            _require(isinstance(key, str) and re.fullmatch('[a-f0-9]{64}', key), 'invalid_request')
        plan_id = _plan_id(payload['plan_id'], 'invalid_request')
        job_id = None if action == 'queue-find-submission' else _plan_id(payload['job_id'], 'invalid_request')
        return recover(data, payload['code'], job_id, desktop=(key, plan_id), offer=payload.get('offer'))
    if action == 'queue-save':
        _require(set(payload) == {'action', 'selection'}, 'invalid_request')
        selection = _desktop_selection(payload['selection'])
        with _index(data, write=True) as conn:
            return _save_selection(conn, *selection)

    opening = action == 'queue-open'
    preview_read = action in ('queue-find-preview', 'queue-recover-preview', 'queue-poll-preview')
    if opening:
        _require(set(payload) == {'action', 'entries'} and isinstance(payload['entries'], list)
                 and len(payload['entries']) <= personal.MAX_ROWS
                 and all(_valid_entry(entry) for entry in payload['entries'])
                 and len({entry['id'] for entry in payload['entries']}) == len(payload['entries']),
                 'invalid_request')
        if not (data / personal.PRIVATE_DB).exists():
            return dict(state='empty')
    else:
        submit = action == 'queue-submit'
        fields = {'action', 'queue_key', 'item', 'confirm', 'dry_run'}
        if preview_read:
            fields.update(('revision', 'plan_id'))
            if action != 'queue-find-preview':
                fields.add('job_id')
            if action == 'queue-recover-preview':
                _desktop_offer(payload, fields)
            _require(isinstance(payload.get('revision'), str) and re.fullmatch('[a-f0-9]{64}', payload['revision']),
                     'invalid_request')
        if submit:
            fields.update(('approval', 'confirm_zero_cost'))
            _require(payload.get('confirm_zero_cost') is True and isinstance(payload.get('approval'), str)
                     and re.fullmatch('[a-f0-9]{64}', payload['approval']), 'invalid_request')
        _require((preview_read or action in ('queue-estimate', 'queue-prepare', 'queue-submit')) and set(payload) == fields
                 and payload['confirm'] is True and payload['dry_run'] is (not submit)
                 and type(payload['item']) is int and isinstance(payload['queue_key'], str)
                 and re.fullmatch('[a-f0-9]{64}', payload['queue_key']), 'invalid_request')

    with _index(data, write=False) as conn:
        saved = None
        if _has_ledger(conn, 'provider_webshare_selection'):
            saved = conn.execute('SELECT * FROM provider_webshare_selection WHERE slot=1').fetchone()
        if opening and not saved:
            return dict(state='empty')
        _require(saved and (opening or saved['queue_key'] == payload['queue_key']), 'queue_conflict')
        policy, plan_id, revision, order = _desktop_selection(json.loads(saved['selection']))
        _require(saved['queue_key'] == _digest(['webshare-queue/1', plan_id, revision, order]), 'queue_conflict')
        state, history, step = _queue_step(conn, policy, plan_id, revision, order, allow_stale=opening)
        if opening:
            # Bind display positions to exact revisions in the owner's current list.
            positions = {(row['id'], row['revision']): i for i, row in enumerate(payload['entries'])}
            entries = [policy['static'][i - 1] for i in order]
            report = dict(state=state, plan_id=str(plan_id), queue_key=saved['queue_key'],
                          positions=[positions.get((e['id'], e['revision'])) for e in entries],
                          history=history, next_item=step['item'] if step else None,
                          revision=step['revision'] if step else None)
            if step:
                report.update(_desktop_estimate(conn, policy, step))
            elif state == 'stopped' and history[-1]['state'] == 'unknown':
                last = history[-1]
                report.update(blocked_item=last['item'])
                try:
                    decision, _ = _submission(conn, 'webshare', last['code'])
                    report.update(started_at=decision['recorded_at'])
                    _recovery_snapshot(conn, last['code'], None, (saved['queue_key'], plan_id))
                except _Refused as exc:
                    report.update(blocked_reason=str(exc))
            return report
        _require(step, 'queue_out_of_order')
        step['desktop'] = True
        if preview_read:
            job_id = None if action == 'queue-find-preview' else _plan_id(payload['job_id'], 'invalid_request')
            _require(_plan_id(payload['plan_id'], 'invalid_request') == plan_id
                     and payload['revision'] == step['revision'], 'queue_conflict')
            _require(payload['item'] == step['item'], 'queue_out_of_order')
            expected = 'validating' if action == 'queue-poll-preview' else 'unknown'
            _require(_desktop_estimate(conn, policy, step).get('preview_state') == expected, 'preview_conflict')
    if preview_read:
        if action == 'queue-poll-preview':
            with _online(data) as conn:
                return _run(conn, policy, plan_id, step['item'], step['revision'], step=step, poll_id=job_id)
        return recover_preview(data, policy, plan_id, step['item'], step['revision'], job_id,
                               step=step, offer=payload.get('offer'))
    return _queue_action(data, policy, plan_id, revision, order, step, payload['item'],
                         action == 'queue-estimate', payload.get('approval'))

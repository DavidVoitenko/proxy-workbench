"""Read the direct list for one explicit, static Webshare Dedicated plan."""
from __future__ import annotations

from contextlib import nullcontext
import ipaddress
import re
import time

import httpx

from . import personal, provider_lists as lists


SOURCE = 'websharededicated'
_BASE = 'https://proxy.webshare.io/api/'
_AUTO_REPLACE = ('auto_replace_invalid_proxies', 'auto_replace_low_country_confidence_proxies',
                 'auto_replace_out_of_rotation_proxies')


def credentials(key, plan_id):
    # The selector is private. Store it alongside the token, never in the
    # provider index. Require canonical decimal text before constructing URLs.
    if (type(key) is not str or not re.fullmatch('[!-~]{1,1024}', key)
            or type(plan_id) is not str or not re.fullmatch('[1-9][0-9]{0,18}', plan_id)
            or int(plan_id) >= 2**63 or key == plan_id):
        raise personal.PersonalError('provider_key')
    return key + '\n' + plan_id


def _plan(document, plan_id):
    if (type(document) is not dict or type(document.get('id')) is not int
            or document['id'] != int(plan_id) or type(document.get('proxy_count')) is not int
            or ('updated_at' in document and type(document['updated_at']) is not str)
            or document['proxy_count'] < 0 or type(document.get('automatic_refresh_frequency')) is not int):
        raise lists._invalid()
    if (document.get('status') != 'active' or document.get('proxy_type') != 'dedicated'
            or document.get('proxy_subtype') != 'default' or document['automatic_refresh_frequency'] != 0
            or document.get('automatic_refresh_next_at') is not None):
        raise personal.PersonalError('provider_key')
    if not document['proxy_count']:
        raise personal.PersonalError('provider_empty')
    if document['proxy_count'] > personal.MAX_ROWS:
        raise personal.PersonalError('provider_limit')
    return document['proxy_count'], document.get('updated_at')


def _configuration(document):
    # The plan's refresh frequency does not cover individual replacements.
    if (type(document) is not dict or any(type(document.get(k)) is not bool for k in _AUTO_REPLACE)
            or document.get('state', 'completed') != 'completed'):
        raise lists._invalid()
    if any(document[k] for k in _AUTO_REPLACE):
        raise personal.PersonalError('provider_key')
    token = document.get('proxy_list_download_token')
    if token is not None and (type(token) is not str or not token):
        raise lists._invalid()
    return token


def _read_pages(read, plan_id, expected, secrets):
    from . import providers

    accounts, seen, addresses = [], set(), set()
    for page in range(1, 41):
        # Never use the server's next URL, even on the same origin. A missing
        # plan_id would silently switch to this account's default plan.
        doc = read(f'v2/proxy/list/?mode=direct&plan_id={plan_id}&page={page}&page_size=100')
        if (type(doc) is not dict or type(doc.get('count')) is not int or doc['count'] != expected
                or type(doc.get('results')) is not list or not 1 <= len(doc['results']) <= 100
                or 'next' not in doc or doc.get('next_page') is not None or 'pagination' in doc
                or doc.get('has_more', False) is not False or len(accounts) + len(doc['results']) > expected):
            raise lists._invalid()
        for row in doc['results']:
            try:
                identity, item = providers._record(row)
            except personal.PersonalError:
                raise lists._invalid() from None
            # A temporarily invalid assignment must not remove a saved login.
            if not item or identity in seen:
                raise lists._invalid()
            ip = ipaddress.ip_address(row['proxy_address'])
            if ip in addresses or getattr(ip, 'ipv4_mapped', None) is not None:
                raise lists._invalid()
            if any(secret == field or (len(secret) >= 8 and secret in field)
                   for secret in secrets for field in (item.entry.username, item.entry.password)):
                raise lists._invalid()
            seen.add(identity)
            addresses.add(ip)
            accounts.append(item)
        if doc['next'] is None:
            if len(accounts) != expected:
                raise lists._invalid()
            return accounts
        if type(doc['next']) is not str or not doc['next'].strip() or len(accounts) >= expected:
            raise lists._invalid()
    raise personal.PersonalError('provider_limit')


def dedicated(value, *, transport=None, cancelled=None):
    key, _, plan_id = value.partition('\n') if type(value) is str else ('', '', '')
    credentials(key, plan_id)
    headers = {'Authorization': 'Token ' + key}
    deadline, remaining = time.monotonic() + 30, lists._LIMIT

    def read(path):
        nonlocal remaining
        raw, _ = lists._download_list(_BASE + path, headers, (), wire, cancelled, None, None,
                                      deadline=deadline, remaining=remaining)
        remaining -= len(raw)
        return lists._decode(raw.decode('utf-8-sig'))

    try:
        # Keep a TLS connection across pages without cookies, redirects or
        # HTTPX client logs containing the selector.
        manager = nullcontext(transport) if transport is not None else httpx.HTTPTransport(trust_env=False)
        with manager as wire:
            path = f'v2/subscription/plan/{plan_id}/'
            before = _plan(read(path), plan_id)
            token = _configuration(read(f'v3/proxy/config?plan_id={plan_id}'))
            secrets = (key, plan_id, token) if token else (key, plan_id)
            accounts = _read_pages(read, plan_id, before[0], secrets)
            if _plan(read(path), plan_id) != before:
                raise lists._invalid()
        if cancelled and cancelled():
            raise personal.PersonalError('unavailable')
        if time.monotonic() >= deadline:
            raise personal.PersonalError('provider_limit')
        return accounts
    except (httpx.HTTPError, httpx.StreamError, OSError):
        raise personal.PersonalError('provider_unavailable') from None
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
        raise lists._invalid() from None

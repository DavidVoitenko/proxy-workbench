"""Read the direct list for one explicit, static Webshare Dedicated plan."""
from __future__ import annotations

from contextlib import closing, nullcontext
import hmac
import ipaddress
import re
import time

import httpx

from ..own import desk as personal
from . import lists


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


def _record(row, secrets, addresses):
    from . import adapters as providers

    try:
        identity, item = providers._record(row)
    except personal.PersonalError:
        raise lists._invalid() from None
    # A temporarily invalid assignment must not remove a saved login.
    if not item:
        raise lists._invalid()
    ip = ipaddress.ip_address(row['proxy_address'])
    if ip in addresses or getattr(ip, 'ipv4_mapped', None) is not None:
        raise lists._invalid()
    if any(secret == field or (len(secret) >= 8 and secret in field)
           for secret in secrets for field in (item.entry.username, item.entry.password)):
        raise lists._invalid()
    addresses.add(ip)
    return identity, item


def dedicated(value, *, transport=None, cancelled=None, resume=None):
    from . import adapters as providers

    key, _, plan_id = value.partition('\n') if type(value) is str else ('', '', '')
    credentials(key, plan_id)
    headers = {'Authorization': 'Token ' + key, 'Accept-Encoding': 'identity', 'Accept': 'application/json'}
    deadline, remaining = time.monotonic() + 30, lists._LIMIT

    def read(path, page=None):
        nonlocal remaining

        def stream(request_headers):
            if resume and resume.checkpoint:
                resume.checkpoint(save=False)
            request = httpx.Request('GET', _BASE + path, headers=request_headers,
                                    extensions={'timeout': httpx.Timeout(6).as_dict()})
            return closing(wire.handle_request(request))

        doc, tag, size = providers._webshare_page(
            stream, headers, page, resume, cancelled, deadline, remaining, strict=True)
        remaining -= size
        return (doc, tag, size) if page else doc

    def read_page(page):
        # Never follow a next URL. Even a same-origin URL can omit plan_id.
        return read(f'v2/proxy/list/?mode=direct&plan_id={plan_id}&page={page}&page_size=100', page)

    try:
        # Keep a TLS connection without a cookie jar, redirects or HTTPX
        # client logs containing the selector.
        manager = nullcontext(transport) if transport is not None else httpx.HTTPTransport(trust_env=False)
        with manager as wire:
            path = f'v2/subscription/plan/{plan_id}/'
            config = f'v3/proxy/config?plan_id={plan_id}'
            before = _plan(read(path), plan_id)
            token = _configuration(read(config))
            secrets = (key, plan_id, token) if token else (key, plan_id)
            resumed = resume and resume.plan_proof is not None
            if resume:
                # Bind to this plan version and configuration without persisting
                # the download token or provider metadata in the checkpoint.
                proof = hmac.digest(resume._secret, repr((_BASE, before, token)).encode(), 'sha256')
                if resumed and not hmac.compare_digest(proof, resume.plan_proof):
                    raise lists._invalid()
                resume.plan_proof = proof
            accounts = providers._webshare_list(read_page, key, resume, expected=before[0], dedicated_secrets=secrets)
            if resume and resume.checkpoint:
                # A lost final plan response must not lose the last complete page.
                resume.checkpoint()
                if (resumed or resume.public()['pages'] > 1) and _configuration(read(config)) != token:
                    raise lists._invalid()
            if _plan(read(path), plan_id) != before:
                raise lists._invalid()
        if cancelled and cancelled():
            raise personal.PersonalError('unavailable')
        providers._check_page_time(deadline, resume)
        return accounts
    except (httpx.HTTPError, httpx.StreamError, OSError):
        if resume:
            resume.retryable = True
        raise personal.PersonalError('provider_unavailable') from None
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
        raise lists._invalid() from None

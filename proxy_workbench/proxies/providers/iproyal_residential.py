"""Read the signed-in owner's IPRoyal Residential sub-users without changing their service."""
from __future__ import annotations

from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, field
import hashlib
import math
import re
import time

import httpx

from ..own import desk as personal
from . import lists as provider_lists


SOURCE = 'iproyalresi'
LIST = 'https://resi-api.iproyal.com/v1/residential-subusers'
GATEWAY = 'geo.iproyal.com'
PORTS = {'http': 12321, 'socks5': 32325}
_PAGE_SIZE = 20
_MAX_PAGES = 50


@dataclass(frozen=True)
class Inventory:
    rows: list = field(repr=False)
    exhausted: int


def credentials(token, protocol):
    if type(protocol) is not str or protocol not in PORTS:
        raise personal.PersonalError('invalid_request')
    if type(token) is not str or not re.fullmatch(r'[!-~]{1,1024}', token):
        raise personal.PersonalError('provider_key')
    return token + '\n' + protocol


@dataclass
class _Budget:
    cancelled: Callable[[], bool] | None
    deadline: float
    remaining: int = provider_lists._LIMIT

    def check(self):
        if self.cancelled and self.cancelled():
            raise personal.PersonalError('unavailable')
        if time.monotonic() >= self.deadline:
            raise personal.PersonalError('provider_limit')


def _page(client, page, budget, *, verify=None):
    # Build each URL ourselves. Provider-supplied links are never followed.
    budget.check()
    # A torn response may already have set a cookie before the retry.
    client.cookies.clear()
    headers = {'If-None-Match': verify[0]} if verify else {}
    with client.stream('GET', LIST, params={'page': page, 'per_page': _PAGE_SIZE}, headers=headers) as response:
        provider_lists.check_rate_limit(response)
        if response.status_code not in (200, 304):
            # A close failure must not convert a refusal into a retry.
            with suppress(httpx.HTTPError, httpx.StreamError, OSError):
                response.close()
            if response.status_code in (401, 403):
                raise personal.PersonalError('provider_key')
            if verify and response.status_code == 412:
                raise provider_lists._invalid()
            raise personal.PersonalError('provider_unavailable')
        tag = provider_lists.strong_etag(response.headers)
        if verify:
            if (response.status_code != 304 or tag != verify[0]
                    or provider_lists._list_length(response) not in (None, verify[1])
                    or any(response.iter_bytes())):
                raise provider_lists._invalid()
            return
        if response.status_code != 200:
            raise personal.PersonalError('provider_unavailable')
        length = provider_lists._list_length(response)
        if length is not None and length > budget.remaining:
            raise personal.PersonalError('provider_limit')
        raw = bytearray()
        for part in response.iter_bytes():
            budget.check()
            # Charge bytes even if this body later breaks and is discarded.
            budget.remaining -= len(part)
            if budget.remaining < 0:
                raise personal.PersonalError('provider_limit')
            raw.extend(part)
        if length is not None and length != len(raw):
            raise provider_lists._invalid()
    return provider_lists._decode(raw.decode('utf-8-sig')), (tag, len(raw))


def _safe_tags(prefix, private):
    # Never turn a credential echoed by the provider into a request header.
    return all(tag and not any(value in tag for value in private) for tag, _ in prefix)


def _records(document, page, prior):
    if type(document) is not dict or type(document.get('data')) is not list or type(document.get('meta')) is not dict:
        raise provider_lists._invalid()
    meta, rows = document['meta'], document['data']
    current, last, size, total = (meta[key] for key in ('current_page', 'last_page', 'per_page', 'total'))
    if (not all(type(n) is int for n in (current, last, size, total)) or current != page
            or not 1 <= size <= _PAGE_SIZE or total < 0 or meta.get('path', LIST) != LIST):
        raise provider_lists._invalid()
    if total > personal.MAX_ROWS or last > _MAX_PAGES:
        raise personal.PersonalError('provider_limit')
    if prior is not None and prior != (total, size):
        raise provider_lists._invalid()
    if not total and not rows and page == 1:
        raise personal.PersonalError('provider_empty')
    start = (page - 1) * size
    if (not rows or last != (total + size - 1) // size or page > last or len(rows) != min(size, total - start)
            or type(meta['from']) is not int or meta['from'] != start + 1
            or type(meta['to']) is not int or meta['to'] != start + len(rows)):
        raise provider_lists._invalid()
    return rows, (total, size), page == last


def _account(row, token, protocol):
    from .adapters import Account

    if type(row) is not dict:
        raise provider_lists._invalid()
    reference, user, password = (row[key] for key in ('hash', 'username', 'password'))
    # The numeric id is deprecated and must not be used as a fallback.
    if (type(reference) is not str or not re.fullmatch(r'[a-zA-Z0-9_-]{1,128}', reference)
            or type(user) is not str or type(password) is not str
            or not user.strip() or not password.strip()
            or any(token == text or (len(token) >= 8 and token in text) for text in (user, password))):
        raise provider_lists._invalid()
    for key in ('traffic_available', 'traffic_used'):
        n = row[key]
        if type(n) not in (float, int) or not math.isfinite(n) or n < 0:
            raise provider_lists._invalid()
    identity = protocol + '.' + hashlib.sha256(reference.encode('ascii')).hexdigest()
    entry = provider_lists._entry(GATEWAY, PORTS[protocol], user, password, protocol)
    return Account(identity, entry)


def residential(value, *, transport=None, cancelled=None):
    """One bounded, complete API snapshot. Only active, distinct logins can be imported."""
    token, _, protocol = value.partition('\n')
    credentials(token, protocol)
    headers = {'Authorization': 'Bearer ' + token, 'Accept': 'application/json', 'Accept-Encoding': 'identity'}
    budget = _Budget(cancelled, time.monotonic() + 30)
    identities, names, rows = set(), set(), []
    prefix, private, retried = [], {token}, False
    prior = None
    try:
        with httpx.Client(transport=transport, headers=headers, timeout=6, trust_env=False,
                          follow_redirects=False) as client:
            for page in range(1, _MAX_PAGES + 1):
                try:
                    data, validator = _page(client, page, budget)
                except (httpx.ReadError, httpx.ReadTimeout, httpx.RemoteProtocolError):
                    if retried or not prefix or not _safe_tags(prefix, private):
                        raise
                    # Count the failed GET and all prefix checks inside the
                    # existing request limit. Never retry a second failure.
                    total, size = prior
                    if (total + size - 1) // size + page > _MAX_PAGES:
                        raise
                    retried = True
                    data, validator = _page(client, page, budget)
                records, prior, complete = _records(data, page, prior)
                for record in records:
                    item = _account(record, token, protocol)
                    private.update((record['hash'], record['username'], record['password']))
                    if item.identity in identities or item.entry.key in names:
                        raise provider_lists._invalid()
                    names.add(item.entry.key)
                    identities.add(item.identity)
                    if record['traffic_available'] > 0:
                        rows.append(item)
                if complete:
                    break
                if not retried:
                    prefix.append(validator)
            else:
                raise personal.PersonalError('provider_limit')
            if retried:
                # A page tag says nothing about the other pages. Verify
                # every earlier page at its own URL after reading the tail.
                if not _safe_tags(prefix, private):
                    raise provider_lists._invalid()
                for page, validator in enumerate(prefix, 1):
                    _page(client, page, budget, verify=validator)
        budget.check()
        if not rows:
            raise personal.PersonalError('provider_empty')
        return Inventory(rows, len(identities) - len(rows))
    except (httpx.HTTPError, httpx.StreamError, OSError):
        raise personal.PersonalError('provider_unavailable') from None
    except (KeyError, TypeError, ValueError, OverflowError, RecursionError):
        raise provider_lists._invalid() from None

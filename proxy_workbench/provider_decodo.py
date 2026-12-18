"""Read one owner's Decodo Residential sub-user. No account or traffic mutations."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import math
import re
import time

import httpx

from . import personal, provider_lists as lists

_USERS = 'https://api.decodo.com/v2/sub-users'
_ENDPOINTS = 'https://api.decodo.com/v2/endpoints/random'
_HOST = 'gate.decodo.com'


def credentials(key, username, password):
    if (type(key) is not str or not re.fullmatch(r'[!-~]{1,1024}', key)
            or type(username) is not str or not re.fullmatch(r'[A-Za-z0-9._-]{1,255}', username)
            or type(password) is not str or not password.strip() or key in (username, password)):
        raise personal.PersonalError('provider_key')
    try:
        personal._credential(password, 'https')
    except (UnicodeError, personal.PersonalError):
        raise personal.PersonalError('provider_key') from None
    return '\n'.join((key, username, password))


@dataclass(repr=False)
class GatewayRetry:
    """Only a selected numeric reading may be reused after revalidation."""
    binding: bytes
    pending: bool = False
    tag: str | None = None
    reading: tuple | None = None
    size: int | None = None


def _read(url, key, *, transport, cancelled, deadline, retry=None, checkpoint=None):
    headers = {'Accept': 'application/json', 'Accept-Encoding': 'identity'}
    validator = retry.tag if retry else None
    if key is not None:
        headers['Authorization'] = key
        if validator:
            headers['If-None-Match'] = validator
    # Use distinct clients. No authentication header or account cookies may
    # accompany the public gateway lookup, even on the same origin.
    def check():
        if cancelled and cancelled():
            raise personal.PersonalError('unavailable')
        if time.monotonic() >= deadline:
            raise personal.PersonalError('provider_limit')

    check()
    with httpx.Client(transport=transport, follow_redirects=False, trust_env=False, timeout=6) as client:
        with client.stream('GET', url, headers=headers) as reply:
            if reply.status_code in (401, 403):
                raise personal.PersonalError('provider_key')
            lists.check_rate_limit(reply)
            if validator and reply.status_code in (200, 304, 412):
                if (reply.status_code == 304 and lists.strong_etag(reply.headers) == validator
                        and 'link' not in reply.headers
                        and reply.headers.get('content-length', str(retry.size)) == str(retry.size)
                        and reply.headers.get('content-encoding', 'identity').lower() == 'identity'
                        and not next(reply.iter_bytes(), b'')):
                    check()
                    return None, validator, retry.size
                # Revoke before reading a replacement or attempting another
                # request. A broken body must not revive a rejected tag.
                retry.tag = retry.reading = retry.size = None
                if checkpoint:
                    checkpoint(save=True)
                if reply.status_code != 200:
                    return None, None, None
            if reply.status_code in (304, 412):
                raise lists._invalid()
            if reply.status_code != 200:
                raise personal.PersonalError('provider_unavailable')
            declared = lists._list_length(reply)
            if 'link' in reply.headers:
                raise lists._invalid()
            raw = bytearray()
            for chunk in reply.iter_bytes():
                check()
                if len(raw) + len(chunk) > lists._LIMIT:
                    raise personal.PersonalError('provider_limit')
                raw.extend(chunk)
            check()
            if declared is not None and declared != len(raw):
                raise lists._invalid()
            rows = lists._decode(raw.decode('utf-8-sig'))
            if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
                raise lists._invalid()
            if len(rows) > personal.MAX_ROWS:
                raise personal.PersonalError('provider_limit')
            return rows, lists.strong_etag(reply.headers), len(raw)


def _amount(value):
    if type(value) not in (float, int) or not 0 <= value <= 10**12 or not math.isfinite(value):
        raise lists._invalid()
    return value


def _selected(rows, username):
    seen_ids, seen_names = set(), set()
    account = None
    for row in rows:
        number, name = row.get('id'), row.get('username')
        if (type(number) is not int or not 0 < number < 2**63 or number in seen_ids
                or type(name) is not str or not name or name in seen_names
                or row.get('status') != 'active' or row.get('service_type') != 'residential_proxies'):
            raise lists._invalid()
        seen_ids.add(number)
        seen_names.add(name)
        if name == username:
            used = _amount(row['traffic'])
            limit = None if row['traffic_limit'] is None else _amount(row['traffic_limit'])
            if limit is not None and used >= limit:
                raise personal.PersonalError('decodo_exhausted')
            account = (number, used, limit)
    if not account:
        raise personal.PersonalError('decodo_unavailable')
    return account


def _gateway(options):
    # Never attach credentials to a server name taken from the response.
    rows, _, _ = _read(_ENDPOINTS, None, **options)
    gateways = [row for row in rows if row.get('hostname') == _HOST or row.get('location') == 'Random']
    if (len(gateways) != 1 or gateways[0].get('hostname') != _HOST
            or gateways[0].get('location') != 'Random' or gateways[0].get('port_range') != '7000'):
        raise lists._invalid()


def decodo(token, *, transport=None, cancelled=None, retry=None, checkpoint=None):
    """Bind the locally supplied login to the exact active sub-user ID and fixed TLS gateway."""
    from .providers import Account

    if type(token) is not str or token.count('\n') != 2:
        raise personal.PersonalError('provider_key')
    key, username, password = token.split('\n')
    credentials(key, username, password)
    options = dict(transport=transport, cancelled=cancelled, deadline=time.monotonic() + 30)
    try:
        resuming = retry is not None and retry.pending
        if resuming:
            # A repeated gateway outage must not spend an authenticated
            # users request. Revalidate the reading only after recovery.
            _gateway(options)
            if checkpoint:
                checkpoint(save=False)
        rows, tag, size = _read(_USERS, key, retry=retry if resuming else None,
                                checkpoint=checkpoint, **options)
        if rows is None and tag is None:
            rows, tag, size = _read(_USERS, key, **options)
        reading = retry.reading if rows is None else _selected(rows, username)
        number, used, limit = reading
        if not resuming:
            if retry is not None:
                retry.pending = True
                if tag and not any(value in tag for value in (key, username, password)):
                    retry.tag, retry.reading, retry.size = tag, reading, size
                if checkpoint:
                    checkpoint(save=True)
            _gateway(options)
        if retry is not None:
            retry.pending = False
        identity = hashlib.sha256(f'residential/{number}'.encode()).hexdigest()
        entry = lists._entry(_HOST, 7000, username, password, 'https')
        return [Account(identity, entry, usage_gb=(used, limit))]
    except (httpx.HTTPError, httpx.StreamError, OSError):
        raise personal.PersonalError('provider_unavailable') from None
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
        raise lists._invalid() from None

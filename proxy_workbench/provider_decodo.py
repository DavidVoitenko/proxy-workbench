"""Read one owner's Decodo Residential sub-user. No account or traffic mutations."""
from __future__ import annotations

import codecs
import hashlib
import hmac
import json
import math
import re
import time
from dataclasses import dataclass

import httpx

from . import personal
from . import provider_lists as lists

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
class UserPrefix:
    """Validated complete records before a comma boundary. No response bodies."""
    tag: str
    total: int
    offset: int
    ids: list
    names: list
    reading: tuple | None


@dataclass(repr=False)
class GatewayRetry:
    """Only a selected numeric reading may be reused after revalidation."""
    binding: bytes
    pending: bool = False
    tag: str | None = None
    reading: tuple | None = None
    size: int | None = None
    settings: tuple | None = None
    prefix: UserPrefix | None = None


def _interrupted(raw, total, tag, retry, credentials):
    """Only skip records ending in a comma, even across a torn UTF-8 character."""
    from . import providers

    previous = retry.prefix
    text = codecs.getincrementaldecoder('utf-8' if previous else 'utf-8-sig')().decode(raw)
    if previous:
        start, pos = previous.offset, 0
    else:
        start = len(codecs.BOM_UTF8) if raw.startswith(codecs.BOM_UTF8) else 0
        opening = re.match(r'[ \r\n\t]*\[', text)
        if not opening:
            return
        pos = opening.end()
    decoder = json.JSONDecoder(object_pairs_hook=providers._object, parse_constant=lists._reject_constant)
    space = re.compile(r'[ \r\n\t]*')
    rows = []
    while True:
        try:
            row, end = decoder.raw_decode(text, space.match(text, pos).end())
        except json.JSONDecodeError:
            break
        end = space.match(text, end).end()
        if text[end:end + 1] != ',':
            break
        if not isinstance(row, dict):
            raise lists._invalid()
        rows.append(row)
        if len(rows) >= personal.MAX_ROWS:
            raise personal.PersonalError('provider_limit')
        pos = end + 1
    if rows:
        ids, names, reading = _scan(rows, credentials[1], retry)
        if len(ids) >= personal.MAX_ROWS:
            raise personal.PersonalError('provider_limit')
        offset = start + len(text[:pos].encode())
        retry.prefix = UserPrefix(tag, total, offset, sorted(ids), sorted(names), reading)
        retry.pending = False


def _body(reply, retry, checkpoint, credentials, check):
    prefix = retry.prefix if retry else None
    if 'link' in reply.headers:
        raise lists._invalid()
    if prefix:
        # A partial response is meaningful only for the requested suffix
        # of this exact representation. Never concatenate two versions.
        headers = reply.headers.copy()
        expected = f'bytes {prefix.offset}-{prefix.total - 1}/{prefix.total}'
        if (headers.pop('content-range', None) != expected or lists.strong_etag(headers) != prefix.tag
                or headers.get('content-encoding', 'identity').lower() != 'identity'
                or headers.get('content-length') != str(prefix.total - prefix.offset)
                or 'transfer-encoding' in headers or 'multipart/' in headers.get('content-type', '').lower()):
            raise lists._invalid()
        tag, total, start = prefix.tag, prefix.total, prefix.offset
    else:
        tag, total, start = lists.strong_etag(reply.headers), lists._list_length(reply), 0
    resumable = (retry and retry.settings and tag and total and checkpoint
                 and (prefix or reply.headers.get('accept-ranges', '').lower() == 'bytes')
                 and 'transfer-encoding' not in reply.headers
                 and not any(value in tag for value in credentials))
    raw = bytearray()
    try:
        for chunk in reply.iter_bytes():
            check(resumable)
            size = start + len(raw) + len(chunk)
            if size > lists._LIMIT:
                raise personal.PersonalError('provider_limit')
            if total is not None and size > total:
                raise lists._invalid()
            raw.extend(chunk)
        check(resumable)
        if total is not None and start + len(raw) != total:
            if not resumable:
                raise lists._invalid()
            raise httpx.ReadError('incomplete')
    except (httpx.TransportError, OSError):
        if resumable and raw and start + len(raw) < total:
            _interrupted(raw, total, tag, retry, credentials)
            if retry.prefix is not prefix:
                checkpoint(save=True)
        raise
    text = '[' + raw.decode('utf-8') if prefix else raw.decode('utf-8-sig')
    rows = lists._decode(text)
    if (not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows)
            or (prefix and not rows)):
        raise lists._invalid()
    if len(rows) > personal.MAX_ROWS:
        raise personal.PersonalError('provider_limit')
    return rows, tag, start + len(raw)


def _read(url, key, *, transport, cancelled, deadline, retry=None, checkpoint=None, credentials=None):
    headers = {'Accept': 'application/json', 'Accept-Encoding': 'identity'}
    prefix = retry.prefix if retry else None
    validator = retry.tag if retry and retry.pending else None
    if key is not None:
        headers['Authorization'] = key
        if prefix:
            headers.update({'Range': f'bytes={prefix.offset}-', 'If-Range': prefix.tag})
        elif validator:
            headers['If-None-Match'] = validator
    # Use distinct clients. No authentication header or account cookies may
    # accompany the public gateway lookup, even on the same origin.
    def check(resumable=False):
        if cancelled and cancelled():
            raise personal.PersonalError('unavailable')
        if time.monotonic() >= deadline:
            if resumable or prefix:
                raise httpx.ReadTimeout('deadline')
            raise personal.PersonalError('provider_limit')

    check()
    with httpx.Client(transport=transport, follow_redirects=False, trust_env=False, timeout=6) as client:
        with client.stream('GET', url, headers=headers) as reply:
            if reply.status_code in (401, 403):
                raise personal.PersonalError('provider_key')
            lists.check_rate_limit(reply)
            if prefix and reply.status_code in (200, 412, 416):
                # Drop the old prefix durably before reading a replacement.
                retry.prefix = None
                checkpoint(save=True)
                if reply.status_code != 200:
                    return None, None, None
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
            if reply.status_code == 206 and not prefix:
                raise lists._invalid()
            if reply.status_code not in (200, 206):
                raise personal.PersonalError('provider_unavailable')
            return _body(reply, retry, checkpoint, credentials, check)


def _amount(value):
    if type(value) not in (float, int) or not 0 <= value <= 10**12 or not math.isfinite(value):
        raise lists._invalid()
    return value


def _scan(rows, username, retry):
    prefix = retry.prefix if retry else None
    seen_ids = set(prefix.ids) if prefix else set()
    seen_names = set(prefix.names) if prefix else set()
    account = prefix.reading if prefix else None
    if len(seen_ids) + len(rows) > personal.MAX_ROWS:
        raise personal.PersonalError('provider_limit')
    name_key = hmac.digest(retry.binding, b'decodo/names/1', 'sha256') if retry and retry.settings else None
    for row in rows:
        number, name = row.get('id'), row.get('username')
        if (type(number) is not int or not 0 < number < 2**63 or number in seen_ids
                or type(name) is not str or not name
                or row.get('status') != 'active' or row.get('service_type') != 'residential_proxies'):
            raise lists._invalid()
        seen_ids.add(number)
        marker = hmac.digest(name_key, name.encode(), 'sha256').hex() if name_key else name
        if marker in seen_names:
            raise lists._invalid()
        seen_names.add(marker)
        if name == username:
            used = _amount(row['traffic'])
            limit = None if row['traffic_limit'] is None else _amount(row['traffic_limit'])
            if limit is not None and used >= limit:
                raise personal.PersonalError('decodo_exhausted')
            account = (number, used, limit)
    return seen_ids, seen_names, account


def _selected(rows, username, retry=None):
    _, _, account = _scan(rows, username, retry)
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
        elif retry and retry.prefix and checkpoint:
            checkpoint(save=False)
        user_options = dict(options, retry=retry, checkpoint=checkpoint, credentials=(key, username, password))
        rows, tag, size = _read(_USERS, key, **user_options)
        if rows is None and tag is None:
            if checkpoint:
                checkpoint(save=False)
            rows, tag, size = _read(_USERS, key, **user_options)
        reading = retry.reading if rows is None else _selected(rows, username, retry)
        number, used, limit = reading
        if not resuming:
            if retry is not None:
                retry.prefix = None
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

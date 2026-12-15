"""Read active accounts from a fixed provider API or an owner's local JSON export."""
from __future__ import annotations

import hashlib
import ipaddress
import json
import re
import time

import httpx

from . import personal

CHEAP_LIST = 'https://api.proxy-cheap.com/proxies'
_LIMIT = 4 * 1024 * 1024
_NAMES = frozenset({'ipv4', 'ipv6', 'mobile', 'isp', 'mix', 'mix_isp', 'resident'})


def _invalid():
    return personal.PersonalError('provider_format')


def _number(value, maximum):
    if isinstance(value, str) and re.fullmatch('[0-9]{1,20}', value):
        value = int(value)
    if type(value) is not int or not 1 <= value <= maximum:
        raise _invalid()
    return value


def _entry(host, port, user, password, scheme='http'):
    if not isinstance(host, str) or '%' in host or len(host) > 253:
        raise _invalid()
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        if (not re.fullmatch(r'[A-Za-z0-9.-]+\.[A-Za-z]{2,63}', host)
                or personal.engine._is_blocked_source_hostname(host)):
            raise _invalid() from None
    else:
        if personal.engine._is_blocked_source_ip(ip):
            raise _invalid()
        host = f'[{ip}]' if ip.version == 6 else str(ip)
    try:
        endpoint = personal.parse_entry(f'{scheme}://{host}:{_number(port, 65535)}').endpoint
        return personal.Entry(endpoint, personal._credential(user, scheme, login=True),
                              personal._credential(password, scheme))
    except personal.PersonalError:
        raise _invalid() from None


def _cheap(rows):
    from . import providers
    if not isinstance(rows, list):
        raise _invalid()
    if len(rows) > personal.MAX_ROWS:
        raise personal.PersonalError('provider_limit')
    result, identities, distinct = [], set(), set()
    for row in rows:
        if not isinstance(row, dict):
            raise _invalid()
        raw_id = _number(row.get('id'), 2**63 - 1)
        identity = hashlib.sha256(str(raw_id).encode()).hexdigest()
        if identity in identities:
            raise _invalid()
        identities.add(identity)
        # Pending orders are not usable. The sync layer separately requires
        # explicit approval before removing any managed Proxy-Cheap entry.
        if row.get('status') in ('PENDING', 'EXPIRED'):
            continue
        if row.get('status') != 'ACTIVE':
            raise _invalid()
        auth, connection = row.get('authentication'), row.get('connection')
        country = row.get('countryCode') or None
        if (not isinstance(auth, dict) or not isinstance(connection, dict)
                or country is not None and (not isinstance(country, str) or not re.fullmatch('[A-Z]{2}', country))):
            raise _invalid()
        scheme = {'HTTP':'http', 'HTTPS':'https', 'SOCKS5':'socks5'}.get(row.get('proxyType'))
        if not scheme:
            raise _invalid()
        entry = _entry(connection.get('connectIp'), connection.get(scheme + 'Port'),
                       auth.get('username'), auth.get('password'), scheme)
        if entry.key in distinct:
            raise _invalid()
        distinct.add(entry.key)
        result.append(providers.Account(identity, entry, country))
    if not result:
        raise personal.PersonalError('provider_empty')
    return result


def credentials(key, secret):
    # Both fields belong to the same vault reference. Delimit with a
    # character forbidden in headers, never with punctuation allowed in keys.
    if any(not isinstance(part, str) or not re.fullmatch(r'[!-~]{1,1024}', part)
           for part in (key, secret)):
        raise personal.PersonalError('provider_key')
    return key + '\n' + secret


def _reject_constant(_):
    raise _invalid()


def _decode(text):
    from . import providers
    return json.loads(text, object_pairs_hook=providers._object, parse_constant=_reject_constant)


def proxycheap(token, *, transport=None, cancelled=None):
    if not isinstance(token, str):
        raise personal.PersonalError('provider_key')
    key, _, secret = token.partition('\n')
    credentials(key, secret)
    headers = {'X-Api-Key':key, 'X-Api-Secret':secret, 'Accept':'application/json', 'Accept-Encoding':'identity'}
    deadline = time.monotonic() + 30
    try:
        with httpx.Client(transport=transport, follow_redirects=False, trust_env=False, timeout=6) as client:
            if cancelled and cancelled():
                raise personal.PersonalError('unavailable')
            with client.stream('GET', CHEAP_LIST, headers=headers) as reply:
                if reply.status_code in (401, 403):
                    raise personal.PersonalError('provider_key')
                if reply.status_code == 429:
                    raise personal.PersonalError('provider_rate')
                if reply.status_code != 200:
                    raise personal.PersonalError('provider_unavailable')
                if reply.headers.get('content-encoding', 'identity').lower() != 'identity':
                    raise _invalid()
                raw = bytearray()
                for chunk in reply.iter_bytes():
                    if cancelled and cancelled():
                        raise personal.PersonalError('unavailable')
                    if len(chunk) + len(raw) > _LIMIT or time.monotonic() >= deadline:
                        raise personal.PersonalError('provider_limit')
                    raw.extend(chunk)
                if time.monotonic() >= deadline:
                    raise personal.PersonalError('provider_limit')
                if 'content-length' in reply.headers and int(reply.headers['content-length']) != len(raw):
                    raise _invalid()
        result = _cheap(_decode(raw.decode('utf-8-sig')))
        for item in result:
            if any(value in (item.entry.username, item.entry.password, item.entry.endpoint.host)
                   for value in (key, secret)):
                raise _invalid()
        return result
    except httpx.HTTPError:
        raise personal.PersonalError('provider_unavailable') from None
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
        raise _invalid() from None


def _seller(doc):
    data = doc.get('data')
    if doc.get('status') != 'success' or doc.get('errors') != [] or not isinstance(data, dict):
        raise _invalid()
    if 'items' in data:
        if _NAMES.intersection(data):
            raise _invalid()
        batches = [data['items']]
    elif set(data) <= _NAMES:
        batches = list(data.values())
    else:
        raise _invalid()
    taken, entries = set(), []
    for batch in batches:
        if not isinstance(batch, list):
            raise _invalid()
        if len(entries) + len(batch) > personal.MAX_ROWS:
            raise personal.PersonalError('provider_limit')
        for row in batch:
            if not isinstance(row, dict) or row.get('status') != 'Active':
                raise _invalid()
            entry = _entry(row.get('ip'), row.get('port_http'), row.get('login'), row.get('password'))
            if entry.key in taken:
                raise _invalid()
            taken.add(entry.key)
            entries.append(entry)
    if not entries:
        raise personal.PersonalError('provider_empty')
    return entries


def preview(text):
    """Use the ordinary one-time private import ticket. No sync link is created."""
    if not isinstance(text, str) or len(text) > personal.MAX_INPUT:
        raise personal.PersonalError('invalid_size')
    try:
        if len(text.encode('utf-8')) > personal.MAX_INPUT:
            raise personal.PersonalError('invalid_size')
        doc = _decode(text.lstrip('\ufeff'))
        if isinstance(doc, list):
            name, entries = 'Proxy-Cheap', [a.entry for a in _cheap(doc)]
        elif isinstance(doc, dict):
            name, entries = 'Proxy-Seller', _seller(doc)
        else:
            raise _invalid()
    except (ValueError, TypeError, RecursionError, OverflowError):
        raise _invalid() from None
    inactive = len(doc) - len(entries) if isinstance(doc, list) else 0
    return entries, dict(valid=len(entries), authenticated=len(entries), duplicates=0, rejected=inactive,
                         issues=[], ambiguous=False, provider=name)

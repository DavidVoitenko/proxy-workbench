"""Read-only provider adapters. Never accept a destination from a feed or the UI."""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import ipaddress
import json
import re
import time

import httpx

from . import personal, provider_lists


@dataclass(frozen=True)
class Account:
    identity: str
    entry: personal.Entry = field(repr=False)
    country: str | None = None


def _invalid():
    return personal.PersonalError('provider_format')


def _object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise _invalid()
    return result


def _record(record):
    if not isinstance(record, dict):
        raise _invalid()
    identity = record.get('id')
    if (not isinstance(identity, str) or not re.fullmatch(r'[-\w.]{1,128}', identity, re.ASCII)
            or type(record.get('valid')) is not bool):
        raise _invalid()
    key = hashlib.sha256(identity.encode()).hexdigest()
    if not record['valid']:
        return key, None
    address, port = record.get('proxy_address'), record.get('port')
    user, password = record.get('username'), record.get('password')
    country = record.get('country_code')
    if country == '':
        country = None
    if (not isinstance(address, str) or '%' in address or type(port) is not int or not 1 <= port <= 65535
            or (country is not None and (not isinstance(country, str) or not re.fullmatch('[A-Z]{2}', country)))):
        raise _invalid()
    ip = ipaddress.ip_address(address)
    if personal.engine._is_blocked_source_ip(ip):
        raise _invalid()
    host = f'[{ip}]' if ip.version == 6 else str(ip)
    endpoint = personal.parse_entry(f'http://{host}:{port}').endpoint
    entry = personal.Entry(endpoint, personal._credential(user, 'http', login=True),
                           personal._credential(password, 'http'))
    return key, Account(key, entry, country)


def webshare(token, *, transport=None, cancelled=None):
    """Load one complete direct-mode list or fail without a partial result."""
    if not isinstance(token, str) or not re.fullmatch(r'[!-~]{1,1024}', token):
        raise personal.PersonalError('provider_key')
    url = 'https://proxy.webshare.io/api/v2/proxy/list/'
    headers = {'Authorization': 'Token ' + token, 'Accept-Encoding': 'identity', 'Accept': 'application/json'}
    deadline = time.monotonic() + 30
    accounts, seen, distinct = [], set(), set()
    expected = None
    remaining = 4 * 1024 * 1024
    try:
        with httpx.Client(transport=transport, follow_redirects=False, trust_env=False, timeout=6) as client:
            for page in range(1, 41):
                if cancelled and cancelled():
                    raise personal.PersonalError('unavailable')
                if time.monotonic() >= deadline:
                    raise personal.PersonalError('provider_unavailable')
                params = dict(mode='direct', page=page, page_size=100)
                with client.stream('GET', url, params=params, headers=headers) as reply:
                    if reply.status_code in (401, 403):
                        raise personal.PersonalError('provider_key')
                    if reply.status_code == 429:
                        raise personal.PersonalError('provider_rate')
                    if reply.status_code != 200:
                        raise personal.PersonalError('provider_unavailable')
                    if reply.headers.get('content-encoding', 'identity').lower() != 'identity':
                        raise _invalid()
                    declared = reply.headers.get('content-length')
                    if declared is not None:
                        if not re.fullmatch('[0-9]{1,16}', declared):
                            raise _invalid()
                        if int(declared) > remaining:
                            raise personal.PersonalError('provider_limit')
                    raw = bytearray()
                    for chunk in reply.iter_bytes():
                        if cancelled and cancelled():
                            raise personal.PersonalError('unavailable')
                        remaining -= len(chunk)
                        if remaining < 0 or time.monotonic() >= deadline:
                            raise personal.PersonalError('provider_limit')
                        raw.extend(chunk)
                    if declared is not None and len(raw) != int(declared):
                        raise _invalid()
                if time.monotonic() >= deadline:
                    raise personal.PersonalError('provider_limit')
                result = json.loads(raw.decode('utf-8'), object_pairs_hook=_object)
                if (not isinstance(result, dict) or type(result.get('count')) is not int
                        or result['count'] < 0 or not isinstance(result.get('results'), list)
                        or 'next' not in result):
                    raise _invalid()
                if expected is None:
                    expected = result['count']
                if expected > personal.MAX_ROWS:
                    raise personal.PersonalError('provider_limit')
                if (result['count'] != expected or len(result['results']) > 100
                        or len(seen) + len(result['results']) > expected):
                    raise _invalid()
                for record in result['results']:
                    key, item = _record(record)
                    if key in seen or (item and item.entry.key in distinct):
                        raise _invalid()
                    seen.add(key)
                    if item:
                        # An echoed API credential must never become a proxy
                        # login that a later check would send to a third party.
                        if token in (item.entry.username, item.entry.password):
                            raise _invalid()
                        distinct.add(item.entry.key)
                        accounts.append(item)
                if result['next'] is None:
                    if expected != len(seen):
                        raise _invalid()
                    if not accounts:
                        raise personal.PersonalError('provider_empty')
                    return accounts
                # Do not dereference "next". It is only a continuation flag.
                if (not result['results'] or not isinstance(result['next'], str) or not result['next'].strip()
                        or len(seen) >= expected):
                    raise _invalid()
            raise personal.PersonalError('provider_limit')
    except httpx.HTTPError:
        raise personal.PersonalError('provider_unavailable') from None
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
        raise _invalid() from None


ADAPTERS = {'webshare': webshare, 'proxycheap': provider_lists.proxycheap, 'proxyseller': provider_lists.proxyseller}

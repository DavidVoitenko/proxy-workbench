"""Read one owner-selected Oxylabs Dedicated Datacenter Enterprise IP list."""
from __future__ import annotations

import base64
import hashlib
import ipaddress
import re
import time

import httpx

from . import personal, provider_lists as lists


SOURCE = 'oxylabs'
LISTS = 'https://api.oxylabs.io/v1/proxies/lists'
FIELDS = ('api_username', 'api_password', 'list_uuid', 'proxy_username', 'proxy_password')
_UUID = re.compile('[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}')


def _uuid(value):
    if type(value) is not str or not _UUID.fullmatch(value) or not value.strip('0-'):
        return None
    return value.lower()


def _basic(user, password):
    return base64.b64encode(f'{user}:{password}'.encode('ascii')).decode('ascii')


def credentials(api_username, api_password, list_uuid, proxy_username, proxy_password):
    # Both pairs and the private selector belong to one vault reference.
    # The API login must never become a default for the HTTP proxy.
    selected = _uuid(list_uuid)
    for user, password in ((api_username, api_password), (proxy_username, proxy_password)):
        if (type(user) is not str or not re.fullmatch('[!-~]{1,255}', user) or ':' in user
                or type(password) is not str or not re.fullmatch('[ -~]{1,1024}', password)
                or not password.strip()):
            raise personal.PersonalError('provider_key')
    if not selected or any(value == field or (len(value) >= 8 and value in field)
                           for value in (api_username, api_password, _basic(api_username, api_password))
                           for field in (proxy_username, proxy_password)):
        raise personal.PersonalError('provider_key')
    if any(selected in field.lower() for field in (proxy_username, proxy_password)):
        raise personal.PersonalError('provider_key')
    return '\n'.join((api_username, api_password, selected, proxy_username, proxy_password))


def _complete(document):
    if type(document) is not list:
        raise lists._invalid()
    if len(document) > personal.MAX_ROWS:
        raise personal.PersonalError('provider_limit')
    for row in document:
        if (type(row) is not dict or row.get('next') is not None or row.get('next_page') is not None
                or row.get('has_more', False) is not False or 'pagination' in row):
            raise lists._invalid()
    return document


def _count(document, selected):
    # Match against the authenticated index. Neither href nor key is a
    # destination, an authorization header or a fallback list selector.
    counts = {}
    for item in _complete(document):
        uid, size = _uuid(item.get('uuid')), item.get('ips_count')
        if uid is None or uid in counts or type(size) is not int or size < 0:
            raise lists._invalid()
        counts[uid] = size
    if selected not in counts:
        raise personal.PersonalError('provider_key')
    if not counts[selected]:
        raise personal.PersonalError('provider_empty')
    if counts[selected] > personal.MAX_ROWS:
        raise personal.PersonalError('provider_limit')
    return counts[selected]


def _rows(document, expected, username, password):
    from .providers import Account

    rows = _complete(document)
    if len(rows) != expected:
        raise lists._invalid()
    seen, result = set(), []
    for row in rows:
        address, port, country = row.get('ip'), row.get('port'), row.get('country')
        if (type(address) is not str or '%' in address or type(port) not in (str, int) or str(port) != '60000'
                or (country is not None and (type(country) is not str or not re.fullmatch('[A-Z]{2}', country)))):
            raise lists._invalid()
        ip = ipaddress.ip_address(address)
        if ip in seen or getattr(ip, 'ipv4_mapped', None) is not None:
            raise lists._invalid()
        seen.add(ip)
        # No provider-supplied username, password, host or protocol override.
        entry = lists._entry(str(ip), 60000, username, password)
        result.append(Account(hashlib.sha256(ip.packed).hexdigest(), entry, country))
    return result


def oxylabs(value, *, transport=None, cancelled=None):
    """Fetch both arrays in full within one time and byte budget, without retries."""
    parts = value.split('\n') if type(value) is str else []
    if len(parts) != len(FIELDS):
        raise personal.PersonalError('provider_key')
    user, password, selected, login, secret = credentials(*parts).split('\n')
    headers = {'Authorization': 'Basic ' + _basic(user, password)}
    deadline, remaining = time.monotonic() + 30, lists._LIMIT

    def read(url):
        nonlocal remaining
        raw = lists._download_list(url, headers, (), transport, cancelled, None, None,
                                   deadline=deadline, remaining=remaining)
        remaining -= len(raw)
        return lists._decode(raw.decode('utf-8-sig'))

    try:
        expected = _count(read(LISTS), selected)
        result = _rows(read(LISTS + '/' + selected), expected, login, secret)
        if cancelled and cancelled():
            raise personal.PersonalError('unavailable')
        if time.monotonic() >= deadline:
            raise personal.PersonalError('provider_limit')
        return result
    except (httpx.HTTPError, httpx.StreamError, OSError):
        raise personal.PersonalError('provider_unavailable') from None
    except (KeyError, TypeError, ValueError, OverflowError, RecursionError):
        raise lists._invalid() from None

"""Read active accounts from a fixed provider API or an owner's local JSON export."""
from __future__ import annotations

import hashlib
from contextlib import nullcontext, suppress
import ipaddress
import json
import re
import time

import httpx

from . import personal, sourcedesk

CHEAP_LIST = 'https://api.proxy-cheap.com/proxies'
SELLER_BASE = 'https://proxy-seller.com/personal/api/v2/'
_LIMIT = 4 * 1024 * 1024
_NAMES = frozenset({'ipv4', 'ipv6', 'mobile', 'isp', 'mix', 'mix_isp', 'resident'})


def _retry_deadlines(headers, now):
    for name, raw in headers.multi_items():
        if name.lower() not in sourcedesk.RETRY_AFTER_HEADERS:
            continue
        # Some intermediaries fold repeated fields into one. Keep the comma
        # preceding the day and month in IMF-fixdate and RFC 850 dates.
        for value in re.split(r',(?![ \t]*[0-9]{1,2}[- ][A-Za-z]{3}[- ])', raw):
            value = value.strip(' \t')
            if not value or len(value) > 128:
                continue
            # The obsolete asctime form omits the zone but always means UTC.
            if re.fullmatch(r'[A-Za-z]{3} [A-Za-z]{3} [ 0-9][0-9] [0-9]{2}:[0-9]{2}:[0-9]{2} [0-9]{4}', value):
                value += ' GMT'
            elif not (value.isascii() and value.isdigit() or re.search(r' (?:GMT|[+-][0-9]{4})$', value, re.I)):
                continue
            try:
                until = sourcedesk.retry_after_from_response({'retry-after': value}, now=now)
            except (OverflowError, OSError, ValueError):
                continue
            if until is not None and now < until <= 253402300799:
                yield until


class ProviderRate(personal.PersonalError):
    """Keep only numeric times from the response, never its raw headers."""

    def __init__(self, headers):
        super().__init__('provider_rate')
        self.received_at = time.time()
        until = max(_retry_deadlines(headers, self.received_at), default=None)
        if until is not None:
            self.retry_at = until


def check_rate_limit(response):
    if response.status_code == 429:
        error = ProviderRate(response.headers)
        # Close once here so a broken stream cannot mask the pause when
        # the enclosing HTTPX context manager releases this response.
        with suppress(httpx.HTTPError, httpx.StreamError, OSError):
            response.close()
        raise error


def _invalid():
    return personal.PersonalError('provider_format')


def _number(value, maximum):
    if isinstance(value, str) and re.fullmatch('[0-9]{1,20}', value):
        value = int(value)
    if type(value) is not int or not 1 <= value <= maximum:
        raise _invalid()
    return value


def _entry(host, port, user, password, scheme='http', *, anonymous=False):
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
        if anonymous:
            return personal.Entry(endpoint, None, None)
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
                check_rate_limit(reply)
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


def _seller(doc, *, managed=False):
    from . import providers
    if not isinstance(doc, dict):
        raise _invalid()
    data = doc.get('data')
    if doc.get('status') != 'success' or doc.get('errors') != [] or not isinstance(data, dict):
        raise _invalid()
    # A single-type response may represent only the first page. It can be
    # imported manually but must never replace a complete linked account.
    if managed and not (_NAMES - {'resident'} <= set(data) <= _NAMES):
        raise _invalid()
    if 'items' in data:
        if _NAMES.intersection(data):
            raise _invalid()
        batches = [data['items']]
    elif set(data) <= _NAMES:
        batches = list(data.values())
    else:
        raise _invalid()
    taken, entries, identities = set(), [], set()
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
            if managed:
                # Preserve leading zeroes on the provider's opaque string IDs.
                identity = row.get('id')
                if type(identity) is int and identity > 0:
                    identity = str(identity)
                if (not isinstance(identity, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', identity)
                        or identity in identities or row.get('status_type', 'ACTIVE') != 'ACTIVE'):
                    raise _invalid()
                identities.add(identity)
                entries.append(providers.Account(hashlib.sha256(identity.encode()).hexdigest(), entry))
            else:
                entries.append(entry)
    if not entries:
        raise personal.PersonalError('provider_empty')
    return entries


def proxyseller(token, *, transport=None, cancelled=None):
    """Fetch the account-wide list exactly once. Never follow a returned URL.

    The key is part of the HTTPS path. Call the transport directly to avoid
    the HTTPX client's INFO log of the full URL. Don't inherit proxies, send
    a referrer, follow redirects or reuse response cookies.
    """
    if not isinstance(token, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,1024}', token):
        raise personal.PersonalError('provider_key')
    if cancelled and cancelled():
        raise personal.PersonalError('unavailable')
    deadline = time.monotonic() + 30
    request = httpx.Request('GET', SELLER_BASE + token + '/proxy/list',
                            headers={'Accept': 'application/json', 'Accept-Encoding': 'identity'},
                            extensions={'timeout': httpx.Timeout(6).as_dict()})
    try:
        manager = nullcontext(transport) if transport is not None else httpx.HTTPTransport(trust_env=False)
        with manager as wire:
            response = wire.handle_request(request)
            try:
                if response.status_code in (401, 403):
                    raise personal.PersonalError('provider_key')
                check_rate_limit(response)
                if response.status_code != 200:
                    raise personal.PersonalError('provider_unavailable')
                if response.headers.get('content-encoding', 'identity').lower() != 'identity':
                    raise _invalid()
                declared = response.headers.get('content-length')
                if declared is not None and not re.fullmatch('[0-9]{1,12}', declared):
                    raise _invalid()
                if declared is not None and int(declared) > _LIMIT:
                    raise personal.PersonalError('provider_limit')
                raw = bytearray()
                for chunk in response.iter_bytes():
                    if cancelled and cancelled():
                        raise personal.PersonalError('unavailable')
                    if len(raw) + len(chunk) > _LIMIT or time.monotonic() >= deadline:
                        raise personal.PersonalError('provider_limit')
                    raw.extend(chunk)
            finally:
                response.close()
        if cancelled and cancelled():
            raise personal.PersonalError('unavailable')
        if time.monotonic() >= deadline:
            raise personal.PersonalError('provider_limit')
        if declared is not None and len(raw) != int(declared):
            raise _invalid()
        rows = _seller(_decode(raw.decode('utf-8-sig')), managed=True)
        for item in rows:
            entry = item.entry
            if any(token == value or (len(token) >= 8 and token in value)
                   for value in (entry.username, entry.password, entry.endpoint.host)):
                raise _invalid()
        return rows
    except (httpx.HTTPError, httpx.StreamError, OSError):
        raise personal.PersonalError('provider_unavailable') from None
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
        raise _invalid() from None


def _private_rows(rows):
    """Validate a whole personal export before offering a one-use ticket."""
    if type(rows) is not list:
        raise _invalid()
    if not rows:
        raise personal.PersonalError('provider_empty')
    if len(rows) > personal.MAX_ROWS:
        raise personal.PersonalError('provider_limit')
    fields = {'protocol', 'host', 'port'}
    unique = {}
    for row in rows:
        if type(row) is not dict or set(row) not in (fields, fields | {'username', 'password'}):
            raise _invalid()
        scheme = row['protocol']
        if type(scheme) is not str or not scheme.isascii() or scheme.lower() not in ('http', 'https', 'socks5', 'socks5h'):
            raise _invalid()
        if any('\ufffd' in row[k] for k in ('username', 'password') if isinstance(row.get(k), str)):
            raise _invalid()
        item = _entry(row['host'], row['port'], row.get('username'), row.get('password'),
                      scheme.lower(), anonymous='username' not in row)
        if unique.setdefault(item.key, item).password != item.password:
            raise _invalid()
    entries = list(unique.values())
    return entries, dict(valid=len(entries), authenticated=sum(e.username is not None for e in entries),
                         duplicates=len(rows) - len(entries), rejected=0, issues=[], ambiguous=False)


def preview(text):
    """Use the ordinary one-time private import ticket. No sync link is created."""
    if not isinstance(text, str) or len(text) > personal.MAX_INPUT:
        raise personal.PersonalError('invalid_size')
    try:
        if len(text.encode('utf-8')) > personal.MAX_INPUT:
            raise personal.PersonalError('invalid_size')
        doc = _decode(text.lstrip('\ufeff'))
        if isinstance(doc, dict) and set(doc) == {'proxies'}:
            return _private_rows(doc['proxies'])
        if isinstance(doc, list) and doc and isinstance(doc[0], dict) and 'host' in doc[0] and 'id' not in doc[0]:
            return _private_rows(doc)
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

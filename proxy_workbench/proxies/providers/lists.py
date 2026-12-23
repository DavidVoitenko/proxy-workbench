"""Read active accounts from a fixed provider API or an owner's local JSON export."""
from __future__ import annotations

import codecs
import hashlib
from contextlib import nullcontext, suppress
from dataclasses import dataclass
import ipaddress
import json
import re
import time

import httpx

from ..own import desk as personal
from ..sources import desk as sourcedesk

CHEAP_LIST = 'https://api.proxy-cheap.com/proxies'
SELLER_BASE = 'https://proxy-seller.com/personal/api/v2/'
_LIMIT = 4 * 1024 * 1024
_NAMES = frozenset({'ipv4', 'ipv6', 'mobile', 'isp', 'mix', 'mix_isp', 'resident'})


class ProviderRate(personal.PersonalError):
    """Keep only the status and numeric times, never raw headers."""

    def __init__(self, headers, *, status_code=429):
        super().__init__('provider_rate')
        self.status_code = status_code
        self.received_at = time.time()
        until = sourcedesk.retry_after_from_response(headers, now=self.received_at)
        self.retry_at = until if until is not None and until > self.received_at else None


def check_rate_limit(response):
    if response.status_code in (429, 503):
        error = ProviderRate(response.headers, status_code=response.status_code)
        # An outage without a future deadline remains an ordinary failure.
        if response.status_code == 503 and error.retry_at is None:
            return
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
    from . import adapters as providers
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
    from . import adapters as providers
    return json.loads(text, object_pairs_hook=providers._object, parse_constant=_reject_constant)


def _array_prefix(raw, start=0):
    """Only skip records ending in a comma, even across a torn UTF-8 character."""
    from . import adapters as providers

    text = codecs.getincrementaldecoder('utf-8' if start else 'utf-8-sig')().decode(raw)
    pos = 0
    if not start:
        start = len(codecs.BOM_UTF8) if raw.startswith(codecs.BOM_UTF8) else 0
        opening = re.match(r'[ \r\n\t]*\[', text)
        if not opening:
            return [], 0
        pos = opening.end()
    decoder = json.JSONDecoder(object_pairs_hook=providers._object, parse_constant=_reject_constant)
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
            raise _invalid()
        rows.append(row)
        if len(rows) >= personal.MAX_ROWS:
            raise personal.PersonalError('provider_limit')
        pos = end + 1
    return rows, start + len(text[:pos].encode())


def strong_etag(headers):
    """Only reuse a complete representation with an unambiguous strong validator."""
    tag = headers.get('etag', '')
    if (re.fullmatch(r'"[!#-~]{1,256}"', tag)
            and 'no-store' not in headers.get('cache-control', '').lower()
            and '*' not in headers.get('vary', '')
            and 'content-range' not in headers):
        return tag
    return None


def _list_length(response):
    # Each response must contain the entire requested page or list.
    # A range may itself be valid JSON and even arrive with status 200.
    if ('content-range' in response.headers
            or response.headers.get('content-encoding', 'identity').lower() != 'identity'):
        raise _invalid()
    declared = response.headers.get('content-length')
    if declared is None:
        return None
    if not re.fullmatch('[0-9]{1,12}', declared):
        raise _invalid()
    length = int(declared)
    if length > _LIMIT:
        raise personal.PersonalError('provider_limit')
    return length


@dataclass(frozen=True, repr=False)
class ListPrefix:
    """Opaque wire bytes. Decode and validate only the reconstructed document."""
    tag: str
    total: int
    raw: bytes
    target: bytes


def check_suffix(headers, offset, total, tag):
    headers = headers.copy()
    expected = f'bytes {offset}-{total - 1}/{total}'
    if (headers.pop('content-range', None) != expected or strong_etag(headers) != tag
            or headers.get('content-encoding', 'identity').lower() != 'identity'
            or headers.get('content-length') != str(total - offset)
            or 'transfer-encoding' in headers or 'multipart/' in headers.get('content-type', '').lower()):
        raise _invalid()


def _list_body(response, prefix, checkpoint, keys, check, target, remaining):
    headers = response.headers
    if 'link' in headers or 'multipart/' in headers.get('content-type', '').lower():
        raise _invalid()
    if prefix:
        if headers.get('accept-ranges', 'bytes').lower() != 'bytes':
            raise _invalid()
        check_suffix(headers, len(prefix.raw), prefix.total, prefix.tag)
        total, tag = prefix.total, prefix.tag
        raw = bytearray(prefix.raw)
    else:
        total, tag = _list_length(response), strong_etag(headers)
        raw = bytearray()
    if total is not None and total > remaining:
        raise personal.PersonalError('provider_limit')
    resumable = (checkpoint and total and tag and 'transfer-encoding' not in headers
                 and (prefix or headers.get('accept-ranges', '').lower() == 'bytes')
                 and not any(key in tag for key in keys))
    start = len(raw)
    try:
        for chunk in response.iter_bytes():
            check(resumable)
            if len(raw) + len(chunk) > remaining:
                raise personal.PersonalError('provider_limit')
            if total is not None and len(raw) + len(chunk) > total:
                raise _invalid()
            raw.extend(chunk)
        check(resumable)
        if total is not None and len(raw) != total:
            if resumable and not prefix:
                raise httpx.ReadError('incomplete')
            raise _invalid()
    except (httpx.TransportError, OSError):
        if resumable and start < len(raw) < total:
            checkpoint(ListPrefix(tag, total, bytes(raw), target))
        raise
    return raw


def _list_target(url, context=b''):
    return hashlib.sha256(url.encode() + context).digest()


def _download_list(url, headers, keys, transport, cancelled, prefix, checkpoint, *,
                   deadline=None, remaining=_LIMIT, context=b''):
    # A path can carry a Seller key or an Oxylabs UUID. Bypass the full-URL
    # INFO log, redirect handling and cookie jar, including on a fallback.
    if deadline is None:
        deadline = time.monotonic() + 30
    target = _list_target(url, context)
    if prefix and (not checkpoint or prefix.target != target):
        raise personal.PersonalError('provider_conflict')

    def check(resumable=False):
        if cancelled and cancelled():
            raise personal.PersonalError('unavailable')
        if time.monotonic() >= deadline:
            if resumable:
                raise httpx.ReadTimeout('deadline')
            raise personal.PersonalError('provider_limit')

    headers.update({'Accept': 'application/json', 'Accept-Encoding': 'identity'})
    manager = nullcontext(transport) if transport is not None else httpx.HTTPTransport(trust_env=False)
    with manager as wire:
        for attempt in range(2):
            check()
            if attempt:
                checkpoint(save=False)
            request = httpx.Request('GET', url, headers=headers, extensions={'timeout': httpx.Timeout(6).as_dict()})
            if prefix:
                request.headers.update({'Range': f'bytes={len(prefix.raw)}-', 'If-Range': prefix.tag})
            response = wire.handle_request(request)
            try:
                status = response.status_code
                if status in (401, 403):
                    raise personal.PersonalError('provider_key')
                check_rate_limit(response)
                if prefix and status in (200, 412, 416):
                    # Revoke before consuming a replacement or issuing the
                    # single fresh GET. The checkpoint rechecks the account.
                    checkpoint(None)
                    prefix = None
                    if status != 200:
                        continue
                if status in (304, 412, 416) or (status == 206 and not prefix):
                    raise _invalid()
                if status not in (200, 206):
                    raise personal.PersonalError('provider_unavailable')
                return _list_body(response, prefix, checkpoint, keys, check, target, remaining), response.headers
            finally:
                response.close()


def _read_list(url, headers, keys, parse, transport, cancelled, prefix, checkpoint):
    try:
        raw, _ = _download_list(url, headers, keys, transport, cancelled, prefix, checkpoint)
        rows = parse(_decode(raw.decode('utf-8-sig')))
        for item in rows:
            if any(value == field or (len(value) >= 8 and value in field)
                   for value in keys
                   for field in (item.entry.username, item.entry.password, item.entry.endpoint.host)):
                raise _invalid()
        return rows
    except (httpx.HTTPError, httpx.StreamError, OSError):
        raise personal.PersonalError('provider_unavailable') from None
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
        raise _invalid() from None


def proxycheap(token, *, transport=None, cancelled=None, prefix=None, checkpoint=None):
    if not isinstance(token, str):
        raise personal.PersonalError('provider_key')
    key, _, secret = token.partition('\n')
    credentials(key, secret)
    headers = {'X-Api-Key': key, 'X-Api-Secret': secret}
    return _read_list(CHEAP_LIST, headers, (key, secret), _cheap, transport, cancelled, prefix, checkpoint)


def _seller(doc, *, managed=False):
    from . import adapters as providers
    if not isinstance(doc, dict):
        raise _invalid()
    data = doc.get('data')
    if doc.get('status') != 'success' or doc.get('errors') != [] or not isinstance(data, dict):
        raise _invalid()
    # A single-type response may represent only the first page. It can be
    # imported manually but must never replace a complete linked account.
    if managed:
        if not (_NAMES - {'resident'} <= set(data) <= _NAMES):
            raise _invalid()
        if (doc.get('next') is not None or doc.get('next_page') is not None
                or 'pagination' in doc or doc.get('has_more', False) is not False):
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


def proxyseller(token, *, transport=None, cancelled=None, prefix=None, checkpoint=None):
    if not isinstance(token, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,1024}', token):
        raise personal.PersonalError('provider_key')
    return _read_list(SELLER_BASE + token + '/proxy/list', {}, (token,), lambda doc: _seller(doc, managed=True),
                      transport, cancelled, prefix, checkpoint)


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

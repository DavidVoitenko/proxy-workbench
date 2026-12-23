"""Read-only provider adapters. Never accept a destination from a feed or the UI."""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import hmac
import ipaddress
from itertools import chain
import json
import re
import secrets
import threading
import time

import httpx

from ..own import desk as personal
from . import (
    decodo as provider_decodo, iproyal_residential as provider_iproyal_residential, lists as provider_lists,
    oxylabs as provider_oxylabs,
)
from . import webshare_dedicated as dedicated


@dataclass(frozen=True)
class Account:
    identity: str
    entry: personal.Entry = field(repr=False)
    country: str | None = None
    usage_gb: tuple[float, float | None] | None = field(default=None, repr=False)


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


class WebsharePages:
    """Keep keyed proofs. Only an encrypted file may also cache validated rows."""

    def __init__(self, binding, account_id):
        self.binding = binding
        self.account_id = account_id
        self._secret = secrets.token_bytes(32)
        self._lock = threading.Lock()
        self._pages = {}
        self.cache = {}
        self.checkpoint = None
        self.plan_proof = None
        self.expected = None
        self.page = 1
        self.cancel = threading.Event()
        self.begin()

    def begin(self):
        with self._lock:
            self.progress_id = secrets.token_hex(16)
            self.state = 'downloading'
            self.retryable = False

    def prefix(self):
        return sum(self._pages[i][0] for i in range(1, self.page))

    def requesting(self, page):
        with self._lock:
            self.page = page
            self.state = 'checking' if page in self._pages else 'downloading'

    def accept(self, page, result, records, tag, size):
        # A continuation URL is neither an address to follow nor a version
        # token. Compare all actual rows, in order, and the continuation bit.
        payload = json.dumps([result['count'], records, result['next'] is not None],
                             separators=(',', ':'), allow_nan=False).encode()
        signature = hmac.digest(self._secret, payload, 'sha256')
        with self._lock:
            if page in self._pages and not hmac.compare_digest(self._pages[page][1], signature):
                raise _invalid()
            self.expected = result['count']
            self._pages[page] = (len(result['results']), signature)
            if self.checkpoint and tag and _safe_validator(tag, result):
                # Do not keep arbitrary provider fields or the continuation URL.
                fields = ('id', 'valid', 'proxy_address', 'port', 'username', 'password', 'country_code')
                rows = [{key: row.get(key) for key in fields} if row['valid']
                        else dict(id=row['id'], valid=False) for row in result['results']]
                self.cache[page] = (tag, size, dict(count=self.expected, results=rows,
                                                    next='more' if result['next'] is not None else None))
            else:
                self.cache.pop(page, None)

    def forget_body(self, page):
        # Only encrypted checkpoints contain cached rows. Retain the proof
        # so a later full response must still match the original page.
        self.cache.pop(page)
        self.checkpoint()

    def pause(self):
        with self._lock:
            if not self.retryable or not self._pages or self.cancel.is_set():
                return False
            self.state = 'paused'
            return True

    def public(self):
        with self._lock:
            return dict(progress_id=self.progress_id, state='cancelling' if self.cancel.is_set() else self.state,
                        page=self.page, pages=len(self._pages), records=sum(x[0] for x in self._pages.values()),
                        expected=self.expected)


def _safe_validator(tag, result):
    # A provider can echo a proxy credential in a syntactically valid ETag.
    # Check restored pages too, including checkpoints from earlier versions.
    return not any(row[field] in tag for row in result['results'] if row['valid']
                   for field in ('username', 'password'))


def _check_page_time(deadline, resume, code='provider_limit'):
    if time.monotonic() >= deadline:
        # The time budget belongs to one attempt. A later encrypted-file
        # refresh can retry the unfinished page, even if sealing the previous
        # page consumed the last of the budget. Size errors remain terminal.
        if resume and resume.checkpoint and resume.expected is not None:
            resume.retryable = True
            raise personal.PersonalError('provider_unavailable')
        raise personal.PersonalError(code)


def _webshare_page(stream, headers, page, resume, cancelled, deadline, remaining, *, strict=False):
    cached = resume.cache.get(page) if resume and page else None
    # A validator is local to this exact account and page. A weak, missing or
    # mismatched response tag cannot authorize reusing rows, even on a 304.
    if cached and not _safe_validator(cached[0], cached[2]):
        resume.forget_body(page)
        cached = None
    for candidate in ((cached, None) if cached else (None,)):
        if cancelled and cancelled():
            raise personal.PersonalError('unavailable')
        _check_page_time(deadline, resume, 'provider_limit' if strict else 'provider_unavailable')
        request_headers = dict(headers)
        if candidate:
            request_headers['If-None-Match'] = candidate[0]
        with stream(request_headers) as reply:
            if reply.status_code in (401, 403):
                raise personal.PersonalError('provider_key')
            if resume:
                resume.retryable = reply.status_code in (408, 429, 500, 502, 503, 504)
            provider_lists.check_rate_limit(reply)
            if strict and ('link' in reply.headers or 'multipart/' in reply.headers.get('content-type', '').lower()
                           or reply.status_code in (206, 416)):
                raise _invalid()
            tag = provider_lists.strong_etag(reply.headers)
            if candidate and reply.status_code in (200, 304, 412):
                previous, size, result = candidate
                if (reply.status_code == 304 and tag == previous
                        and reply.headers.get('content-length', str(size)) == str(size)
                        and reply.headers.get('content-encoding', 'identity').lower() == 'identity'):
                    if size > remaining:
                        raise personal.PersonalError('provider_limit')
                    _check_page_time(deadline, resume)
                    return result, tag, size
                # Keep the proof but revoke the old body before a replacement
                # can fail mid-read or the one unconditional GET can be paused.
                if reply.status_code != 200 or tag != previous:
                    resume.forget_body(page)
                if reply.status_code != 200:
                    continue
            if reply.status_code in (304, 412):
                raise _invalid()
            if reply.status_code != 200:
                raise personal.PersonalError('provider_unavailable')
            declared = provider_lists._list_length(reply)
            if declared is not None and declared > remaining:
                raise personal.PersonalError('provider_limit')
            raw = bytearray()
            for chunk in reply.iter_bytes():
                if cancelled and cancelled():
                    raise personal.PersonalError('unavailable')
                if len(raw) + len(chunk) > remaining:
                    raise personal.PersonalError('provider_limit')
                _check_page_time(deadline, resume)
                raw.extend(chunk)
            if declared is not None and len(raw) != declared:
                raise _invalid()
        _check_page_time(deadline, resume)
        return provider_lists._decode(raw.decode('utf-8-sig' if strict else 'utf-8')), tag, len(raw)


def _webshare_list(read_page, token, resume, *, expected=None, dedicated_secrets=()):
    """Verify every page in one attempt, including the prefix after a resume."""
    addresses = set()
    accounts, seen, distinct = [], set(), set()
    if resume and resume.expected is not None:
        if expected is not None and expected != resume.expected:
            raise _invalid()
        expected = resume.expected
    first = resume.page if resume else 1
    prefix = resume.prefix() if resume else 0
    tail = None
    # Start with the failed page. Only after reaching the final page
    # re-read the prefix, so another interruption advances the cursor
    # without repeatedly fetching the same successful pages.
    for page in chain(range(first, 41), range(1, first)):
        if tail is not None and page >= first:
            continue
        if page < first and tail is None:
            raise personal.PersonalError('provider_limit')
        if resume:
            resume.requesting(page)
            if page != first and resume.checkpoint:
                resume.checkpoint()
        result, tag, size = read_page(page)
        if tag and any(value in tag for value in (dedicated_secrets or (token,))):
            tag = None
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
        if dedicated_secrets and (not result['results'] or result.get('next_page') is not None
                                  or 'pagination' in result or result.get('has_more', False) is not False):
            raise _invalid()
        records = []
        for record in result['results']:
            if dedicated_secrets:
                key, item = dedicated._record(record, dedicated_secrets, addresses)
            else:
                key, item = _record(record)
            if resume:
                # Ignore provider housekeeping fields such as the
                # last health probe time. Include every imported field.
                records.append((key, item.entry.endpoint.canonical, item.entry.username,
                                item.entry.password, item.country) if item else (key, None))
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
            if page < first or prefix + len(seen) != expected:
                raise _invalid()
            tail = len(accounts)
        elif (not result['results'] or not isinstance(result['next'], str) or not result['next'].strip()
              or (page >= first and prefix + len(seen) >= expected)):
            raise _invalid()
        if resume:
            resume.accept(page, result, records, tag, size)
        if tail is not None and (first == 1 or page == first - 1):
            if expected != len(seen):
                raise _invalid()
            if not accounts:
                raise personal.PersonalError('provider_empty')
            # Preserve provider order even if the transfer resumed
            # partway through the final consistency pass.
            return accounts[tail:] + accounts[:tail]
    raise personal.PersonalError('provider_limit')


def webshare(token, *, transport=None, cancelled=None, resume=None):
    """Load one complete direct-mode list or fail without a partial result."""
    if not isinstance(token, str) or not re.fullmatch(r'[!-~]{1,1024}', token):
        raise personal.PersonalError('provider_key')
    url = 'https://proxy.webshare.io/api/v2/proxy/list/'
    headers = {'Authorization': 'Token ' + token, 'Accept-Encoding': 'identity', 'Accept': 'application/json'}
    deadline = time.monotonic() + 30
    remaining = 4 * 1024 * 1024
    try:
        with httpx.Client(transport=transport, follow_redirects=False, trust_env=False, timeout=6) as client:
            def read_page(page):
                nonlocal remaining
                params = dict(mode='direct', page=page, page_size=100)

                def stream(request_headers):
                    # A provider cookie must not change which list a later page selects.
                    client.cookies.clear()
                    return client.stream('GET', url, params=params, headers=request_headers)

                result, tag, size = _webshare_page(stream, headers, page, resume, cancelled, deadline, remaining)
                remaining -= size
                return result, tag, size

            return _webshare_list(read_page, token, resume)
    except (httpx.HTTPError, httpx.StreamError, OSError) as exc:
        # An interrupted body is never accepted. An encrypted checkpoint
        # can retain earlier complete pages even after a read failure.
        if resume:
            resume.retryable = (isinstance(exc, (httpx.ConnectError, httpx.ConnectTimeout))
                                or (resume.checkpoint is not None and isinstance(exc, httpx.TransportError)))
        raise personal.PersonalError('provider_unavailable') from None
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
        raise _invalid() from None


ADAPTERS = {'webshare': webshare, 'proxycheap': provider_lists.proxycheap, 'proxyseller': provider_lists.proxyseller,
            'decodo': provider_decodo.decodo, provider_iproyal_residential.SOURCE: provider_iproyal_residential.residential,
            provider_oxylabs.SOURCE: provider_oxylabs.oxylabs, dedicated.SOURCE: dedicated.dedicated}

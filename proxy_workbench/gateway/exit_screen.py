"""Owner-approved IP review. Never performs a lookup on the gateway's network path."""
from __future__ import annotations

import asyncio
from collections import deque
from datetime import datetime, timezone
import ipaddress
import json
from pathlib import Path
import secrets
import sys
import threading
import time
import weakref

import httpx

from proxy_workbench.base.storage import db
from . import exit_ip2proxy, exit_pauses
from proxy_workbench.sites.regions import qa as region_qa
from proxy_workbench.base import route_policy, tls


_ECHO = 'https://api64.ipify.org?format=json'
_LOOKUP = 'https://proxycheck.io/v3/?tag=0'
_PAGE = 32
_stores = weakref.WeakValueDictionary()
_lock = threading.Lock()


def for_folder(data):
    """The Desktop and its public listeners share exclusions, including newly opened ports."""
    key = Path(data).absolute()
    # Match the macOS aliases handled by corporate_bundle.local_path on disk.
    # Do not resolve arbitrary links when selecting the in-process cache.
    if sys.platform == 'darwin' and key.parts[1:2] in (('tmp',), ('var',)):
        key = Path('/private', *key.parts[1:])
    with _lock:
        store = _stores.get(key)
        if store is None:
            store = _stores[key] = Screen(key)
        return store


def _ip(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 45 or '%' in value:
        return None
    try:
        addr = ipaddress.ip_address(value)
    except ValueError:
        return None
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped:
        addr = addr.ipv4_mapped
    if not addr.is_global or addr.is_reserved or addr.is_multicast or addr.is_unspecified:
        return None
    return str(addr)


class _Limit(Exception):
    pass


async def _body(client, url, *, ip=None):
    options = {} if ip is None else {'data': {'ips': ip}}
    limit = region_qa.MAX_BODY if ip is None else 65536
    async with client.stream('GET' if ip is None else 'POST', url, **options) as response:
        if response.status_code == 429:
            raise _Limit
        size = response.headers.get('content-length')
        if (response.status_code != 200 or 'content-range' in response.headers or
                response.headers.get('content-encoding', 'identity').lower() != 'identity' or
                size is not None and (not size.isdecimal() or len(size) > 6 or int(size) > limit)):
            raise ValueError
        data = bytearray()
        async for part in response.aiter_bytes():
            if len(data) + len(part) > limit:
                raise ValueError
            data.extend(part)
        if size is not None and len(data) != int(size):
            raise ValueError
        return bytes(data)


def _stamp(value):
    stamp = datetime.fromisoformat(value) if isinstance(value, str) else None
    if stamp is None or stamp.tzinfo is None:
        raise ValueError
    return stamp


def _listing_ended(history, last_seen):
    """Whether either v3 history format describes a listing that is over.

    An ended listing cannot support a positive flag. It says nothing against
    two negative ones, which are the provider's current answer. Raise ValueError
    if a time cannot be used or the two formats disagree.
    """
    now = datetime.now(timezone.utc)
    if last_seen is not None and _stamp(last_seen) > now:
        raise ValueError
    if history is None:
        return False
    if type(history) is not dict:
        raise ValueError
    answers = set()
    # The console uses delisted/delist_datetime, OpenAPI uses anonymous.delisted/date.
    for entry, field in ((history, 'delist_datetime'), (history.get('anonymous'), 'date')):
        if entry is None:
            continue
        if type(entry) is not dict or type(entry.get('delisted', False)) is not bool:
            raise ValueError
        delisted, deadline = entry.get('delisted', False), entry.get(field)
        past = deadline is not None and _stamp(deadline) <= now
        if delisted and deadline is not None and not past:
            raise ValueError
        if delisted or past:
            answers.add(True)
        elif 'delisted' in entry or deadline is not None:
            answers.add(False)
    if len(answers) > 1:
        raise ValueError
    return True in answers


def _classify(raw, ip):
    doc = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
    if type(doc) is not dict or doc.get('status') not in ('ok', 'warning'):
        raise ValueError
    if doc['status'] == 'warning' and not (isinstance(doc.get('message'), str) and doc['message'].strip()):
        raise ValueError
    # Match the exact requested address, including alternative IPv6 spellings.
    rows = [(key, item) for key, item in doc.items() if _ip(key)]
    if len(rows) != 1 or _ip(rows[0][0]) != ip or type(rows[0][1]) is not dict:
        raise ValueError
    row = rows[0][1]
    result = row.get('detections')
    if type(result) is not dict:
        raise ValueError
    proxy, compromised = result.get('proxy'), result.get('compromised')
    if any(v is not None and type(v) is not bool for v in (proxy, compromised)):
        raise ValueError
    # A list override is policy, not observation. A recent last_updated timestamp
    # can accompany a detection that has already reached its delist date.
    if result.get('detections_modified_by') not in (None, {}, []):
        return 'unknown'
    try:
        ended = _listing_ended(row.get('detection_history'), result.get('last_seen'))
    except ValueError:
        return 'unknown'
    if proxy is False and compromised is False:
        # Well-known clean addresses often carry an old listing that is over.
        return 'cleared' if ended else 'clear'
    if ended:
        return 'unknown'
    if proxy and compromised:
        return 'flagged'
    if proxy:
        return 'proxy'
    return 'compromised' if compromised else 'unknown'


async def _lookup(ip):
    # The URL is constant and contains no IP, key, username or query result.
    # No proxy from the environment, no cookies between providers and no redirect.
    headers = {'Accept': 'application/json', 'Accept-Encoding': 'identity', 'Cache-Control': 'no-store'}
    async with asyncio.timeout(18), httpx.AsyncClient(
            verify=tls.default_context(), trust_env=False, timeout=7, follow_redirects=False,
            headers=headers) as client:
        if ip is None:
            ip = _ip(region_qa.parse_echo(await _body(client, _ECHO)))
            if not ip:
                raise ValueError
            client.cookies.clear()
        raw = await _body(client, _LOOKUP, ip=ip)
        return _classify(raw, ip), ip


class Screen:
    """Only explicit lookups touch the network. The public pools see an immutable snapshot."""

    def __init__(self, data):
        self._review = threading.Lock()
        self._lock = threading.Lock()
        self._attempts = deque()
        self._cache = exit_pauses.Cache(data)
        self._pending = {}
        self._page_pause = None

    @property
    def blocked(self):
        """Lock-free immutable snapshot for selection and admission."""
        return self._cache.blocked

    def snapshot(self):
        """Off-loop refresh for public listeners and the Desktop."""
        with self._lock:
            self._cache.refresh(time.monotonic)
            return self.blocked

    @staticmethod
    def exclusions(rows, blocked):
        if not blocked:
            return frozenset()
        # Public IPv4 measurements are already canonical. Only IPv6 can
        # require a second spelling check (including mapped IPv4 addresses).
        return frozenset(row['proxy'] for row in rows if isinstance(ip := row.get('exit_ip'), str)
                         and (ip in blocked or ':' in ip and _ip(ip) in blocked))

    def _pause(self, ip, *, verify_local=None):
        self._pause_many((ip,), verify_local=verify_local)

    def _pause_many(self, ips, *, verify_local=None):
        with self._lock:
            self._cache.pause_many(ips, time.monotonic, verify_local=verify_local)

    @staticmethod
    def _current(app):
        view = app.export_reader._view()
        if (view.status.get('reader_state') != 'ok' or view.status.get('kind') != 'published'
                or view.status.get('state') not in ('complete', 'partial')):
            return None
        return view

    def _page(self, app, page):
        if type(page) is not int or page < 0:
            raise ValueError
        self._pending.clear()
        self._page_pause = None
        view = self._current(app)
        rows = view.fresh if view is not None else ()
        blocked = self.snapshot()
        items = []
        entries = []
        # The token sticks to the verified row, never to its position alone.
        start = page
        cursor = None
        if start > len(rows):
            raise ValueError
        for index in range(start, len(rows)):
            row = rows[index]
            ip = _ip(row.get('exit_ip'))
            if not ip or row.get('collection_id') != db.PUBLIC_COLLECTION_ID:
                continue
            proxy = row.get('proxy')
            if not isinstance(proxy, str) or '@' in proxy or len(proxy) > 400:
                continue
            if len(items) == _PAGE:
                cursor = index
                break
            token = secrets.token_hex(16)
            items.append(dict(position=index + 1, proxy=row['proxy'], token=token,
                              family=6 if ':' in ip else 4, paused=ip in blocked))
            if items[-1]['paused'] and blocked.manual(ip):
                items[-1]['manual'] = True
            entries.append((ip, items[-1]))
        evidence = exit_ip2proxy.annotate(app.data, entries)
        groups = {}
        expires = time.monotonic() + 60
        for ip, item in entries:
            index = item['position'] - 1
            pin = None
            if evidence and not item['paused'] and self._eligible(item):
                item['can_pause'] = True
                pin = evidence
                groups.setdefault(ip, []).append(item['position'])
            self._pending[item['token']] = (expires, rows[index], index, ip, pin)
        result = dict(ok=True, page=page, next=cursor, items=items)
        if sum(map(len, groups.values())) > 1:
            # Show duplicates together and count matches beyond this page without
            # disclosing any other row, address, digest or persistent identifier.
            token = secrets.token_hex(16)
            result['batch'] = dict(token=token, groups=list(groups.values()),
                                   affected=len(self.exclusions(rows, groups)))
            self._page_pause = token, view.page_epoch, expires, evidence, tuple(groups)
        return result

    @staticmethod
    def _eligible(item):
        local = item.get('local', {})
        return (local.get('signal') in ('RES', 'PUB', 'WEB', 'TOR')
                and local.get('botnet') is True and local.get('days') is not None)

    def _confirm_page(self, app, token):
        if not self._page_pause or self._page_pause[0] != token:
            raise ValueError
        _, epoch, expires, evidence, ips = self._page_pause
        self._page_pause = None
        self._pending.clear()

        def verify_local():
            if expires <= time.monotonic() or any(ip in self.blocked for ip in ips):
                raise ValueError
            entries = [(ip, {}) for ip in ips]
            if (exit_ip2proxy.annotate(app.data, entries) != evidence
                    or not all(self._eligible(item) for _, item in entries)):
                raise ValueError
            # Even an identical ranking can be republished with shared row
            # objects. Each publication and freshness window has its own epoch.
            current = self._current(app)
            if current is None or current.page_epoch is not epoch or expires <= time.monotonic():
                raise ValueError

        verify_local()
        self._pause_many(ips, verify_local=verify_local)
        return dict(ok=True, paused=True, manual=True, exits=len(ips))

    def _verify_selection(self, app, row, index, ip):
        # Exports replaces the view whenever any measurement expires. A still
        # fresh row keeps its identity even if it moves. Reloaded rows never do.
        view = self._current(app)
        if view is None or _ip(row.get('exit_ip')) != ip:
            raise ValueError
        if index < len(view.fresh) and view.fresh[index] is row:
            return
        if not any(item is row for item in view.fresh):
            raise ValueError

    def _check(self, app, payload):
        if payload['action'] == 'risk-page' and payload.keys() == {'action', 'page'}:
            return self._page(app, payload['page'])
        fields = {'action', 'consent'}
        own = payload['action'] == 'risk-self'
        if (payload.get('consent') is not True or
                payload.keys() != (fields if own else fields | {'token'})):
            raise ValueError
        ip = None
        if not own:
            if type(payload['token']) is not str:
                raise ValueError
            if payload['action'] == 'risk-pause-page':
                return self._confirm_page(app, payload['token'])
            if payload['action'] not in ('risk-exit', 'risk-pause'):
                raise ValueError
            pending = self._pending.pop(payload['token'], None)
            if not pending or pending[0] <= time.monotonic():
                raise ValueError
            self._page_pause = None
            expires, row, index, ip, pin = pending
            if payload['action'] == 'risk-pause':
                result = dict(ok=True, family=4, paused=True, manual=True)

                def verify_local():
                    if (not pin or exit_ip2proxy.annotate(app.data, [(ip, result)]) != pin
                            or not self._eligible(result)):
                        raise ValueError
                    self._verify_selection(app, row, index, ip)
                    if expires <= time.monotonic() or ip in self.blocked:
                        raise ValueError

                # Reject stale requests without creating the pause directory.
                # Check again once both the cache and disk writer are ours.
                verify_local()
                self._pause(ip, verify_local=verify_local)
                return result
            self._verify_selection(app, row, index, ip)
            if expires <= time.monotonic():
                raise ValueError
        now = time.monotonic()
        while self._attempts and now - self._attempts[0] >= 86400:
            self._attempts.popleft()
        if len(self._attempts) >= 100:
            raise _Limit
        self._attempts.append(now)
        verdict, ip = asyncio.run(_lookup(ip))
        if not own:
            self._verify_selection(app, row, index, ip)
            if verdict == 'flagged':
                self._pause(ip)
        blocked = self.snapshot() if not own else None
        paused = not own and ip in blocked
        # The older listing is a remark beside the same finding: an interface
        # that ignores it still reports a clean address, never missing data.
        seen_before = verdict == 'cleared'
        verdict = 'clear' if seen_before else verdict
        result = dict(ok=True, finding=verdict, family=6 if ':' in ip else 4, paused=paused)
        exit_ip2proxy.annotate(app.data, [(ip, result)])
        if paused and blocked.manual(ip):
            result['manual'] = True
        if verdict == 'clear':
            if result.get('local', {}).get('signal') in ('RES', 'PUB', 'WEB', 'TOR') or result.get('manual'):
                result['conflict'] = True
            if paused or result.get('conflict'):
                result['finding'] = 'unknown'
            elif seen_before:
                result['seen_before'] = True
        return result

    def check(self, app, payload):
        if not self._review.acquire(blocking=False):
            return dict(ok=False, code='busy')
        try:
            return self._check(app, payload)
        except _Limit:
            return dict(ok=False, code='quota')
        except (ValueError, KeyError, TypeError, OSError, httpx.HTTPError, RecursionError, region_qa.EchoFailure):
            return dict(ok=False, code='unavailable')
        finally:
            self._review.release()

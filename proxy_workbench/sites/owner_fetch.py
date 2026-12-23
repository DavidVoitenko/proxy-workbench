"""One explicitly configured, signed HTTPS GET for the authenticated desktop owner."""
from __future__ import annotations

import asyncio
import base64
from collections import deque
from contextlib import AsyncExitStack, contextmanager
from copy import deepcopy
from dataclasses import dataclass, field
from functools import partial
import hashlib
import hmac
import ipaddress
import json
import math
import os
import re
import threading
import time
from typing import NamedTuple
from urllib.parse import urlsplit

import httpx

from . import browser_check, owner_fetch_har, owner_fetch_pause
from proxy_workbench.gateway import client_adapters as clients, server as gateway, group_ports
from proxy_workbench.base.storage import db
from proxy_workbench.base.route_policy import unique_fields
from proxy_workbench.proxies.sources import desk as sourcedesk
from . import web_bot_auth, web_bot_keys


MAX_BODY = 262144
_MAX_TIME = 8.0
_MAX_RETRIES = 2
_GROUP = re.compile('[a-f0-9]{16}')
_FIELDS = ('content-type', 'content-language')
_CLIENT_IP = 'x-workbench-client-ip'
_IP_SOURCE = 'response_header:' + _CLIENT_IP
_RECEIPT_TTL = 120
_LABEL = re.compile('[a-z][a-z0-9-]{0,23}')
_LANGUAGES = owner_fetch_har.LANGUAGES
_ACCEPT = ('application/json', 'text/html', 'text/plain')
_USER_AGENTS = ('ProxyWorkbench-Diagnostic/1.0', 'ProxyWorkbench-Diagnostic/2.0')
_FORWARDING = ('Via', 'X-Forwarded-For')
_REPORTS = ('incomplete', 'refused', 'unavailable')
_WINDOW = 1800
_LISTENER_PAUSE = 900


@dataclass
class _JournalEntry:
    expires: float
    prefixes: tuple[str, ...]
    routes: tuple[bytes, bytes]
    scope: str
    preset: str
    country: str | None
    comparison: str
    measurements: dict
    used: bool = False


def _measurements(document):
    row = document['log']['entries'][0]
    return dict(status=row['response']['status'], received_bytes=row['response']['_receivedBytes'],
                time_ms=row['time'], wait_ms=row['timings']['wait'])


class _PendingPair(NamedTuple):
    expires: float
    nonce: str
    digest: str


@dataclass(frozen=True)
class _Delivery:
    identifier: str
    har_scope: str
    size: int
    tag_until: float
    upstream: str | None = field(default=None, repr=False)
    exit_ip: str | None = field(default=None, repr=False)


@dataclass(frozen=True)
class _Receipt:
    expires: float
    scope: bytes
    route: bytes | None
    status: int
    exit_tag: str | None
    delivery: _Delivery | None = None
    upstream: str | None = field(default=None, repr=False)


def _valid_delivery(body):
    return type(body.get('delivery_id')) is str and bool(re.fullmatch('[0-9a-f]{32}', body['delivery_id']))


def _scope(target, group):
    return hashlib.sha256(f'{target}\n{group}'.encode()).digest()


def _route(origin, bound):
    # GroupPorts creates a fresh random binding for each listener start.
    # Neither a client-supplied country nor a reported IP identifies a route.
    binding = getattr(bound, 'route_binding', None)
    if type(binding) is str and re.fullmatch('[a-f0-9]{32}', binding):
        return hashlib.sha256(f'{origin}\n{bound.group_id}\n{binding}'.encode()).digest()
    return None


class _Preset(NamedTuple):
    language: str
    accept: str
    marker: str | None = None
    user_agent: str | None = None

    def scope_fields(self):
        # Preserve the three-field HMAC input for recordings made without a UA rule.
        return self[:3] if self.user_agent is None else self

    def valid(self):
        return (self.language in _LANGUAGES and self.accept in _ACCEPT
                and (self.user_agent is None or self.user_agent in _USER_AGENTS)
                and (self.marker is None or type(self.marker) is str and _LABEL.fullmatch(self.marker)))


def _presets(raw):
    """Only the desktop owner can define the available variants, at startup."""
    if not raw or len(raw) > 4096:
        return {}
    try:
        table = json.loads(raw, object_pairs_hook=unique_fields)
    except (ValueError, RecursionError):
        return {}
    if type(table) is not dict or len(table) > 16:
        return {}
    result = {}
    for name, fields in table.items():
        if (not _LABEL.fullmatch(name) or type(fields) is not dict
                or not {'language', 'accept'} <= fields.keys() <= {'language', 'accept', 'marker', 'user_agent'}
                or any(type(value) is not str for value in fields.values())):
            return {}
        preset = _Preset(**fields)
        if not preset.valid():
            return {}
        result[name] = preset
    return result


class OwnerFetchError(ValueError):
    def __init__(self, code, *, attempts=None, retry_after=None, interrupted=False):
        self.failover_used = None
        self.interrupted = interrupted
        self.retry_after = retry_after
        self.code = code
        self.attempts = attempts
        super().__init__(code)


def _target(url):
    try:
        parts = web_bot_auth._parts(url)
        browser_check.normalize_domain(parts.hostname)
        origin = 'https://' + parts.netloc
        web_bot_auth._target('GET', url, origin)
        if str(httpx.URL(url)) != url or parts.port is not None:
            raise ValueError
        return origin
    except (ValueError, httpx.InvalidURL):
        raise OwnerFetchError('invalid_target') from None


def _check_bound(check):
    if check is not None and not check():
        raise OwnerFetchError('group_changed')


def _reported_ip(fields):
    values = fields.get_list(_CLIENT_IP)
    if len(values) != 1 or not re.fullmatch('[0-9A-Fa-f:.]{2,45}', values[0]):
        return None
    try:
        return str(ipaddress.ip_address(values[0]))
    except ValueError:
        return None


class _Transfer:
    """One deadline and attempt budget across the pinned local listeners."""

    def __init__(self, gateway, binding, retries, reauthorize, capture, preset, observe_tls, failover):
        self.headers = {'Accept-Encoding': 'identity'}
        if preset is not None:
            self.headers.update({'Accept': preset.accept, 'Accept-Language': preset.language})
            if preset.user_agent is not None:
                self.headers['User-Agent'] = preset.user_agent
            if preset.marker is not None:
                self.headers['X-Workbench-Marker'] = preset.marker
        self.capture = capture
        self.observe_tls = observe_tls
        self.gateway = gateway
        self.failover = failover
        self.binding = binding
        self.retries = retries
        self.reauthorize = reauthorize
        self.attempts = 0
        self.reading_body = False

    @property
    def reported(self):
        return self.attempts if self.retries else None

    async def send(self, stack, target, signer, deadline):
        exchange = self.capture is not None and self.capture.exchange_tag is not None

        def check():
            _check_bound(self.binding)
            if asyncio.get_running_loop().time() >= deadline:
                raise TimeoutError

        async def trace(event, info):
            nonlocal stage
            # A ConnectError can also mean TLS failed. Only the exact initial
            # TCP start/failure pair proves no CONNECT or GET was written.
            if (stage == 'new' and event == 'connection.connect_tcp.started'
                    and info.get('host') == '127.0.0.1' and info.get('port') == gateway.port):
                stage = 'connecting'
            elif stage == 'connecting' and event == 'connection.connect_tcp.failed':
                stage = 'failed'
            else:
                stage = 'closed'
            if event.endswith(('.connect_tcp.complete', '.send_request_headers.started')):
                check()
            if (exchange and event == 'http11.send_request_headers.started'
                    and (info['request'].method != b'CONNECT' or self.capture.secure is not None)):
                # Match the signed, bodyless request after the TLS handshake. No late
                # edits, including changes to the default headers, may reach the page.
                outgoing = info['request']
                if (self.capture.exchange is None or outgoing.method != b'GET'
                        or outgoing.url.target != expected_path or httpx.Headers(outgoing.headers) != expected_headers):
                    raise OwnerFetchError('fetch_failed')
                self.capture.exchange.request_omitted = len(outgoing.headers) - 3
            if event == 'http11.send_request_headers.started' and info['request'].method == b'GET':
                # Check the final header list, including duplicate fields, before the write.
                fields = httpx.Headers(info['request'].headers)
                agent = self.headers.get('User-Agent')
                if (any(name in fields for name in _FORWARDING)
                        or agent is not None and fields.get_list('User-Agent') != [agent]):
                    raise OwnerFetchError('fetch_failed')
            if self.capture is not None:
                self.capture.trace(event, info)
                if (event == 'http11.receive_response_headers.complete' and self.capture.proxy_refused
                        and self.capture.status in (429, 503)):
                    # A gateway wait belongs to the listener, not the HTTPS origin.
                    headers = httpx.Headers(info['return_value'][3])
                    now = time.time()
                    until = sourcedesk.retry_after_from_response(headers, now=now)
                    self.capture.proxy_delay = max(60, math.ceil((until or now) - now))
            if self.observe_tls is not None and event == 'proxy.start_tls.complete':
                check()
                self.observe_tls(info.get('return_value'))

        gateway = None
        while True:
            if self.attempts:
                await asyncio.sleep(.05 * self.attempts)
                check()
                self.reauthorize()
            check()
            # Only a confirmed TCP failure reaches another iteration. Once
            # switched, any remaining retry stays on the second listener.
            selected = self.failover if self.attempts and self.failover else self.gateway
            if selected is not gateway:
                gateway = selected
                proxy = httpx.Proxy(gateway.server, headers=gateway.headers())
                client = await stack.enter_async_context(httpx.AsyncClient(
                    proxy=proxy, trust_env=False, follow_redirects=False,
                    timeout=deadline - asyncio.get_running_loop().time()))
                check()
            stage = 'new'
            request = client.build_request('GET', target, headers=self.headers,
                                           extensions={'trace': trace})
            if str(request.url) != target:
                raise OwnerFetchError('invalid_target')
            # Apply only to our origin GET, after any HTTP client defaults have merged.
            for name in _FORWARDING:
                request.headers.pop(name, None)
            signed = clients._signature_headers(signer, 'GET', target, request.headers, b'')
            request.headers.update(signed)
            if exchange:
                expected_path = request.url.raw_path
                expected_headers = request.headers.copy()
                allowed = {'host', 'connection', 'user-agent'}
                allowed.update(name.lower() for name in (*self.headers, *signed))
                if (set(expected_headers) - allowed or len(expected_headers.raw) != len(set(expected_headers))
                        or expected_headers.get('host') != web_bot_auth._parts(target).netloc
                        or any(expected_headers.get(name) != value for name, value in self.headers.items())):
                    raise OwnerFetchError('fetch_failed')
            check()
            self.attempts += 1
            try:
                return await client.send(request, stream=True)
            except (httpx.ConnectError, httpx.ConnectTimeout):
                if stage != 'failed' or self.attempts > self.retries:
                    raise


async def _read(target, transfer, signer, max_bytes, timeout, on_pause, include_exit_ip, tag_exit):
    deadline = asyncio.get_running_loop().time() + timeout
    async with asyncio.timeout_at(deadline), AsyncExitStack() as stack:
        response = await transfer.send(stack, target, signer, deadline)
        try:
            status = response.status_code
            capture = transfer.capture
            fixture = capture is not None and capture.fixture_sha256 is not None
            strict_pause = transfer.failover is not None or (
                capture is not None and (capture.paired or capture.session or fixture))
            if on_pause is not None and (status in (429, 503) or strict_pause and any(
                    name in response.headers for name in sourcedesk.RETRY_AFTER_HEADERS)):
                on_pause(response.headers)
            if fixture:
                owner_fetch_har.check_fixture_headers(response, plain=capture.text_role is not None)
                if capture.exchange_tag is not None:
                    if capture.exchange is None or len(response.headers.raw) != len(set(response.headers)):
                        raise OwnerFetchError('fetch_failed')
                    capture.exchange.response_omitted = len(response.headers.raw) - 4
                max_bytes = min(max_bytes, owner_fetch_har.MAX_FIXTURE_BYTES)
            if not 200 <= status < 300:
                return dict(status=status, headers={}, body_base64='', bytes=0)
            fields = response.headers
            if fields.get('content-encoding', 'identity').strip().lower() != 'identity':
                raise OwnerFetchError('unsupported_encoding')
            if status == 206 or 'content-range' in fields:
                raise OwnerFetchError('incomplete_body')
            length = fields.get('content-length')
            if length is not None:
                if 'transfer-encoding' in fields or not re.fullmatch('[0-9]{1,18}', length):
                    raise OwnerFetchError('invalid_length')
                if int(length) > max_bytes:
                    raise OwnerFetchError('too_large')
            elif status != 204 and fields.get('transfer-encoding', '').lower() != 'chunked':
                # A connection disappearing must not count as a complete response.
                raise OwnerFetchError('incomplete_body')
            data = bytearray()
            size = 0
            transfer.reading_body = True
            async for chunk in response.aiter_raw():
                size += len(chunk)
                if transfer.capture is not None:
                    transfer.capture.received = size
                if size > max_bytes:
                    raise OwnerFetchError('too_large')
                if capture is None or fixture:
                    data.extend(chunk)
            if length is not None and int(length) != size:
                raise OwnerFetchError('incomplete_body')
            transfer.reading_body = False
            if fixture:
                capture.fixture = owner_fetch_har.verified_fixture(
                    data, response.request.headers['accept-language'], capture.fixture_sha256,
                    plain=capture.text_role is not None)
            if capture is not None:
                result = dict(status=status)
                if tag_exit is not None and (address := _reported_ip(fields)):
                    result['exit_tag'] = tag_exit(address)
                return result
            headers = {}
            for name in _FIELDS:
                values = fields.get_list(name)
                if (len(values) == 1 and len(values[0]) <= 256
                        and values[0].isascii() and values[0].isprintable()):
                    headers[name] = values[0]
            result = dict(status=status, headers=headers, bytes=len(data),
                          body_base64=base64.b64encode(data).decode('ascii'))
            if (include_exit_ip or tag_exit is not None) and (address := _reported_ip(fields)):
                if include_exit_ip:
                    result.update(exit_ip=address, exit_ip_source=_IP_SOURCE)
                if tag_exit is not None:
                    result.update(exit_tag=tag_exit(address), exit_tag_source=_IP_SOURCE)
            return result
        finally:
            if transfer.capture is not None:
                transfer.capture.finish()
            await response.aclose()


def fetch(target, *, port, signer, max_bytes=MAX_BODY, timeout=_MAX_TIME, binding=None, on_pause=None,
          include_exit_ip=False, retries=0, reauthorize=None, _capture=None, _preset=None, _tag_exit=None,
          _observe_tls=None, _failover_port=None):
    """Fetch only through the specified loopback route. Never return response data on refusal."""
    if (type(port) is not int or not 1 <= port <= 65535 or type(max_bytes) is not int or not 1 <= max_bytes <= MAX_BODY
            or type(timeout) not in (int, float) or not 0 < timeout <= _MAX_TIME or type(include_exit_ip) is not bool
            or type(retries) is not int or not 0 <= retries <= _MAX_RETRIES
            or (retries and (binding is None or reauthorize is None))
            or (_failover_port is not None and (
                not retries or type(_failover_port) is not int or not 1 <= _failover_port <= 65535
                or _failover_port == port or _observe_tls is not None))
            or (_preset is not None and (binding is None or type(_preset) is not _Preset or not _preset.valid()))
            or (_capture is not None and (binding is None or retries or include_exit_ip))):
        raise OwnerFetchError('invalid_request')
    if type(signer) is not web_bot_auth.Signer or _target(target) != signer._origin:
        raise OwnerFetchError('origin_mismatch')
    # App-owned group ports do not use the password of the general gateway.
    gateway = clients._Gateway(port, '') if binding is not None else clients._gateway(port)
    failover = clients._Gateway(_failover_port, '') if _failover_port is not None else None
    transfer = _Transfer(gateway, binding, retries, reauthorize, _capture, _preset, _observe_tls, failover)
    try:
        _check_bound(binding)
        gateway.available()
        _check_bound(binding)
        if failover is not None:
            failover.available()
            _check_bound(binding)
        result = asyncio.run(_read(target, transfer, signer, max_bytes, timeout, on_pause, include_exit_ip, _tag_exit))
        _check_bound(binding)
        if retries:
            result['attempts'] = transfer.attempts
        return result
    except OwnerFetchError as exc:
        exc.attempts = transfer.reported
        exc.interrupted = transfer.reading_body and exc.code == 'incomplete_body'
        raise
    except (httpx.ReadError, httpx.RemoteProtocolError, httpx.TimeoutException, TimeoutError) as error:
        code = 'timeout' if isinstance(error, (httpx.TimeoutException, TimeoutError)) else 'fetch_failed'
        raise OwnerFetchError(code, attempts=transfer.reported, interrupted=transfer.reading_body) from None
    except (web_bot_auth.AuthError, web_bot_keys.KeyErrorWBA):
        raise OwnerFetchError('signer_unavailable', attempts=transfer.reported) from None
    except group_ports.GroupPortError:
        raise OwnerFetchError('group_unavailable', attempts=transfer.reported) from None
    except (httpx.HTTPError, OSError, clients.GatewayError, ValueError):
        raise OwnerFetchError('fetch_failed', attempts=transfer.reported) from None


class OwnerFetch:
    """Immutable operator inputs for one desktop instance. Nothing is written to app settings."""

    @classmethod
    def configured(cls, data=None):
        values = [os.environ.get('PROXY_WORKBENCH_FETCH_' + field) for field in ('URL','GROUP','AGENT','KEY')]
        if not all(values):
            return None
        limit = os.environ.get('PROXY_WORKBENCH_FETCH_MAX_RETRIES')
        return cls(*values, data=data, max_retries=int(limit) if limit in ('1', '2') else 0,
                   token_hash=os.environ.get('PROXY_WORKBENCH_FETCH_TOKEN_SHA256'),
                   allow_exit_ip=os.environ.get('PROXY_WORKBENCH_FETCH_EXIT_IP') == '1',
                   presets=os.environ.get('PROXY_WORKBENCH_FETCH_PRESETS'),
                   allow_feedback=os.environ.get('PROXY_WORKBENCH_FETCH_FEEDBACK') == '1',
                   allow_exit_tag=os.environ.get('PROXY_WORKBENCH_FETCH_EXIT_TAG') == '1',
                   allow_upstream=os.environ.get('PROXY_WORKBENCH_FETCH_UPSTREAM') == '1',
                   allow_route_feedback=os.environ.get('PROXY_WORKBENCH_FETCH_ROUTE_FEEDBACK') == '1',
                   allow_failover=os.environ.get('PROXY_WORKBENCH_FETCH_FAILOVER') == '1',
                   allow_har=os.environ.get('PROXY_WORKBENCH_FETCH_HAR') == '1',
                   allow_exchange=os.environ.get('PROXY_WORKBENCH_FETCH_HAR_EXCHANGE') == '1',
                   allow_monitor=os.environ.get('PROXY_WORKBENCH_FETCH_HAR_MONITOR') == '1',
                   allow_fixture_monitor=os.environ.get('PROXY_WORKBENCH_FETCH_HAR_MONITOR_FIXTURE') == '1',
                   fixture_sha256=os.environ.get('PROXY_WORKBENCH_FETCH_HAR_FIXTURE_SHA256'),
                   text_sha256=os.environ.get('PROXY_WORKBENCH_FETCH_HAR_TEXT_SHA256'),
                   compare_group=os.environ.get('PROXY_WORKBENCH_FETCH_COMPARE_GROUP'))

    def __init__(self, url, group, agent, key, *, token_hash=None, allow_exit_ip=False, max_retries=0,
                 allow_har=False, data=None, presets=None, allow_feedback=False, allow_exit_tag=False,
                 compare_group=None, fixture_sha256=None, text_sha256=None, allow_upstream=False,
                 allow_failover=False, allow_route_feedback=False, allow_monitor=False, allow_fixture_monitor=False,
                 allow_exchange=False):
        self._allow_exchange = allow_exchange is True
        self._text_sha256 = text_sha256
        self._text_started = False
        self._fixture_sha256 = fixture_sha256
        self._compare_group = compare_group
        self._allow_route_feedback = allow_route_feedback is True
        self._allow_failover = allow_failover is True
        self._pending_pair = None
        self._data = data
        self._presets = _presets(presets)
        self._memory_key = os.urandom(32) if data is None and allow_har is True else None
        self._allow_har = allow_har is True
        self._allow_monitor = allow_monitor is True
        self._monitor = None
        self._allow_fixture_monitor = allow_fixture_monitor is True
        self._fixture_monitor = []
        self._journal_entries = {}
        self._allow_feedback = allow_feedback is True
        self._allow_exit_tag = allow_exit_tag is True
        self._allow_upstream = allow_upstream is True
        self._tag_key = None
        self._tag_until = 0
        self._receipts = {}
        self._reports = deque(maxlen=32)
        self._interruptions = deque(maxlen=32)
        self._listener_pauses = {}
        self._url, self._group, self._agent, self._key = url, group, agent, key
        self._max_retries = max_retries if type(max_retries) is int and 0 <= max_retries <= _MAX_RETRIES else 0
        self._allow_exit_ip = allow_exit_ip is True
        self._token_hash = token_hash if re.fullmatch('[a-f0-9]{64}', token_hash or '') else None
        self._lock = threading.Lock()
        self._retry_at = 0

    def accepts_token(self, value):
        """A separate opt-in capability for the exact POST. Never a desktop credential."""
        if self._token_hash is None or not re.fullmatch('pwb_fetch_[a-f0-9]{64}', value):
            return False
        digest = hashlib.sha256(value.encode('ascii')).hexdigest()
        return hmac.compare_digest(self._token_hash, digest)

    @contextmanager
    def _reserve(self, origin):
        if self._data is None:
            yield lambda until: until
            return
        try:
            with owner_fetch_pause.reserve(self._data, origin) as save:
                yield save
        except OwnerFetchError:
            raise
        except owner_fetch_pause.Busy:
            raise OwnerFetchError('busy') from None
        except (OSError, ValueError):
            raise OwnerFetchError('pause_unavailable') from None

    def _capture(self, *scope, paired=False, fixture_sha256=None, fixture_log=None, repeat_entry=None,
                 text_role=None, exchange_binding=None):
        try:
            key = self._memory_key if self._data is None else owner_fetch_pause.comparison_key(self._data)
        except (ValueError, OSError):
            raise OwnerFetchError('har_unavailable') from None

        def tag(fields):
            raw = json.dumps(fields, separators=(',', ':')).encode('ascii')
            return hmac.digest(key, raw, 'sha256').hex()

        # Keep the original digest-bound scope. Only fixture comparisons may
        # match across pins, still within this page, signer, group and preset.
        fixture_scope = None
        if exchange_binding is not None:
            scope += ('exchange-v1', exchange_binding, 'text' if text_role else 'json', fixture_sha256)
        elif text_role is not None:
            scope += ('text-v1', fixture_sha256)
        elif fixture_sha256 is not None:
            fixture_scope = tag((*scope, 'fixture-v1'))
            scope += ('fixture-v1', fixture_sha256)
        capture = owner_fetch_har.Capture(tag(scope), paired=paired, fixture_sha256=fixture_sha256,
                                          fixture_scope=fixture_scope, text_role=text_role)
        if exchange_binding is not None:
            capture.exchange_tag = lambda endpoint: tag(('exchange-tunnel-v1', scope, endpoint))[:32]
        if fixture_log is not None:
            # One page, group, country selection, agent and signing key. Each
            # row may have its own Desktop preset and approved response pin.
            service = scope[:5]
            previous = ''

            def seal(preset_scope, digest):
                return tag(('fixture-log-v1', service, previous, preset_scope, digest))

            for index, (saved_scope, digest, supplied) in enumerate(fixture_log, 1):
                if (not hmac.compare_digest(seal(saved_scope, digest), supplied)
                        or index == repeat_entry and not hmac.compare_digest(saved_scope, fixture_scope)):
                    raise OwnerFetchError('scope_refused')
                previous = supplied
            capture.seal_recording = partial(seal, fixture_scope)
        return capture

    def _pair_nonce(self, body):
        if 'repeat_scope' not in body:
            return os.urandom(16).hex()
        pending = self._pending_pair
        if (pending is None or time.monotonic() >= pending.expires
                or not hmac.compare_digest(pending.digest, body['repeat_digest'])):
            raise OwnerFetchError('scope_refused')
        return pending.nonce

    def _check_pause(self, origin, groups, requested, *, reserved=False):
        until = 0.0
        if self._data is not None:
            if os.name != 'posix' or not hasattr(os, 'O_NOFOLLOW'):
                raise OwnerFetchError('signer_unavailable')
            try:
                until = owner_fetch_pause.deadline(self._data, origin, recover=not reserved)
            except owner_fetch_pause.Busy:
                raise OwnerFetchError('busy') from None
            except (OSError, ValueError):
                remaining = self._retry_at - time.monotonic()
                raise OwnerFetchError('pause_unavailable',
                                      retry_after=math.ceil(remaining) if remaining > 0 else None) from None
        tick = time.monotonic()
        remaining = max(self._retry_at - tick, until - time.time())
        if self._listener_pauses:
            self._listener_pauses = {k: v for k, v in self._listener_pauses.items() if v > tick}
        if remaining > 0:
            # Retain a monotonic floor even after restoring from disk.
            self._retry_at = tick + remaining
            if self._listener_pauses:
                # Return the longest applicable wait even for a request
                # refused before normal listener authorization.
                for group in requested:
                    try:
                        bound = groups().get_listener_binding(group)
                    except group_ports.GroupPortError:
                        continue
                    remaining = max(remaining, self._listener_pauses.get(_route(origin, bound), 0) - tick)
            raise OwnerFetchError('service_pause', retry_after=math.ceil(remaining))

    def _pause(self, save, headers):
        self._pending_pair = None
        now = time.time()
        until = sourcedesk.retry_after_from_response(headers, now=now)
        until = max(now + 60, until or 0)
        # Keep the in-process guard even if the durable write fails.
        tick = time.monotonic()
        try:
            until = save(until)
            return math.ceil(max(self._retry_at - tick, until - now))
        except (OSError, ValueError):
            delay = math.ceil(max(self._retry_at - tick, until - now))
            raise OwnerFetchError('pause_unavailable', retry_after=delay) from None
        finally:
            self._retry_at = max(self._retry_at, tick + (until - now))

    def _tag_exit(self, route, address):
        # Called under the submission lock only for a complete response.
        # Rotate independently of receipts. Older live receipts keep their own tag.
        now = time.monotonic()
        if self._tag_key is None or now >= self._tag_until:
            self._tag_key = os.urandom(32)
            self._tag_until = now + _RECEIPT_TTL
        return hmac.digest(self._tag_key, route + address.encode('ascii'), 'sha256')[:16].hex()

    def expire_receipts(self):
        """Retire private data on the Desktop server loop without blocking a GET."""
        if (self._receipts or self._journal_entries) and self._lock.acquire(blocking=False):
            try:
                now = time.monotonic()
                if any(item.expires <= now for item in self._journal_entries.values()):
                    self._journal_entries = {k: v for k, v in self._journal_entries.items() if v.expires > now}
                if any(item.expires <= now for item in self._receipts.values()):
                    self._receipts = {k: v for k, v in self._receipts.items() if v.expires > now}
            finally:
                self._lock.release()

    def _receipt(self, target, group, route, status, exit_tag, *, session=None, delivery=None, upstream=None):
        # A receipt is not a bearer credential. A separately authenticated
        # caller has two minutes to report an issue with this one response.
        now = time.monotonic()
        self._receipts = {k: v for k, v in self._receipts.items() if v.expires > now}
        if len(self._receipts) >= 32:
            del self._receipts[next(iter(self._receipts))]
        token = os.urandom(32) if session is None else bytes.fromhex(session)
        item = _Receipt(now + _RECEIPT_TTL, _scope(target, group), route, status, exit_tag, delivery, upstream)
        self._receipts[hashlib.sha256(token).digest()] = item
        return token.hex()

    def _live(self, token, now, *, session=False, identifier=None):
        if type(token) is not str or not re.fullmatch('[a-f0-9]{64}', token):
            raise OwnerFetchError('invalid_request')
        digest = hashlib.sha256(bytes.fromhex(token)).digest()
        item = self._receipts.get(digest)
        if (item is None or item.expires <= now or item.scope != _scope(self._url, self._group)
                or session != (item.delivery is not None)
                or identifier is not None and not hmac.compare_digest(identifier, item.delivery.identifier)):
            raise OwnerFetchError('scope_refused')
        return digest, item

    @staticmethod
    def _card(token, item, now):
        # The listener label is comparable only within this private session.
        label = hmac.digest(bytes.fromhex(token), item.route, 'sha256')[:16].hex()
        card = dict(delivery_id=item.delivery.identifier, listener_tag=label,
                    status=item.status, bytes=item.delivery.size, expires_in=math.ceil(item.expires - now))
        if item.exit_tag is not None:
            card.update(exit_tag=item.exit_tag, exit_tag_source=_IP_SOURCE)
        return card

    def _diagnose(self, item, signal, now):
        # Account against the *original* listener even if it has since stopped.
        route = item.route
        if route is None:
            return dict(scope='unknown', status=item.status, feedback=signal), 0
        self._reports.append((now, route, signal))
        recent = [kind for at, key, kind in self._reports if key == route and at > now - _WINDOW]
        counts = {kind: recent.count(kind) for kind in _REPORTS}
        interrupted = sum(key == route and at > now - _WINDOW for at, key in self._interruptions)
        if signal == 'incomplete' and counts['incomplete'] >= 3:
            # Each accepted report invalidates every receipt and imposes a
            # 300s origin floor, so at most three such pauses can be live.
            self._listener_pauses[route] = now + _LISTENER_PAUSE
        delay = max(0, math.ceil(self._listener_pauses.get(route, 0) - now))
        return dict(scope='group_listener', status=item.status, feedback=signal,
                    window_seconds=_WINDOW, reports=counts, interrupted_reads=interrupted,
                    listener_retry_after=delay), delay

    def _feedback(self, body, groups):
        if not self._allow_feedback:
            raise OwnerFetchError('scope_refused')
        session = 'client_session' in body
        upstream = 'include_upstream' in body
        exit_ip = 'include_exit_ip' in body
        hold = 'pause_upstream' in body
        lookup = upstream or exit_ip or set(body) == {'client_session'}
        if upstream or exit_ip:
            fields = set(body) & {'include_upstream', 'include_exit_ip'}
            if (set(body) - fields != {'client_session', 'delivery_id'}
                    or any(body[key] is not True for key in fields) or not _valid_delivery(body)):
                raise OwnerFetchError('invalid_request')
            if (upstream and not self._allow_upstream) or (exit_ip and not self._allow_exit_ip):
                raise OwnerFetchError('scope_refused')
        if hold:
            fields = {'client_session', 'delivery_id'} if session else {'receipt'}
            if (set(body) != fields | {'feedback', 'pause_upstream'}
                    or session and not _valid_delivery(body)
                    or body['feedback'] != 'refused' or body['pause_upstream'] is not True):
                raise OwnerFetchError('invalid_request')
            if not self._allow_upstream or not self._allow_route_feedback:
                raise OwnerFetchError('scope_refused')
        elif session:
            if not lookup and (set(body) != {'client_session', 'delivery_id', 'feedback'}
                               or body['feedback'] != 'unavailable' or not _valid_delivery(body)):
                raise OwnerFetchError('invalid_request')
        elif (set(body) - {'diagnostics'} != {'feedback', 'receipt'}
                or type(body.get('diagnostics', False)) is not bool
                or body['feedback'] not in _REPORTS):
            raise OwnerFetchError('invalid_request')
        if not self._lock.acquire(blocking=False):
            raise OwnerFetchError('busy')
        try:
            now = time.monotonic()
            token = body['client_session' if session else 'receipt']
            _, item = self._live(token, now, session=session, identifier=body.get('delivery_id'))
            if lookup:
                card = self._card(token, item, now)
                if upstream:
                    endpoint = item.delivery.upstream
                    if endpoint is None:
                        raise OwnerFetchError('group_unavailable')
                    parts = urlsplit(endpoint)
                    card['upstream'] = dict(endpoint_id=db.endpoint_id(endpoint), protocol=parts.scheme,
                                            host=parts.hostname, port=parts.port)
                if exit_ip:
                    if item.delivery.exit_ip is None:
                        raise OwnerFetchError('group_unavailable')
                    card.update(exit_ip=item.delivery.exit_ip, exit_ip_source=_IP_SOURCE)
                return card, None
            with self._reserve(_target(self._url)) as save:
                if hold:
                    # The client cannot submit an arbitrary host, address or
                    # duration. A restarted listener cannot authorize a report.
                    endpoint = item.delivery.upstream if session else item.upstream
                    if not endpoint:
                        raise OwnerFetchError('group_unavailable')
                    manager = groups()
                    bound = manager.fetch_binding(self._group)
                    if _route(_target(self._url), bound) != item.route:
                        raise OwnerFetchError('group_changed')
                    host = web_bot_auth._parts(self._url).hostname
                    manager.pause_delivery(bound, endpoint, host, _LISTENER_PAUSE)
                self._receipts.clear()
                summary, listener_delay = self._diagnose(item, body['feedback'], now)
                try:
                    if hold:
                        listener_delay = max(listener_delay, _LISTENER_PAUSE)
                    delay = max(listener_delay, self._pause(save, {'Retry-After': '300'}))
                except OwnerFetchError as exc:
                    exc.retry_after = max(listener_delay, exc.retry_after or 0)
                    raise
            if hold:
                return dict(paused=True, scope='endpoint_service', retry_after=delay), delay
            reply = dict(paused=True, retry_after=delay)
            if body.get('diagnostics'):
                if item.exit_tag is not None:
                    summary.update(exit_tag=item.exit_tag, exit_tag_source=_IP_SOURCE)
                reply['diagnostics'] = summary
            return reply, delay
        except group_ports.GroupPortError:
            raise OwnerFetchError('group_unavailable') from None
        finally:
            self._lock.release()

    def _monitor_control(self, body):
        """Read or discard a snapshot without consulting the listener or signing key."""
        fixture = 'fixture_sha256' in body
        if (set(body) - {'fixture_sha256'} != {'group', 'record_har', 'har_monitor'} or body['record_har'] is not True
                or fixture and (type(body['fixture_sha256']) is not str
                                or not re.fullmatch('[a-f0-9]{64}', body['fixture_sha256']))
                or body['har_monitor'] not in ('export', 'clear')):
            raise OwnerFetchError('invalid_request')
        if (not self._allow_har or not self._allow_monitor or body['group'] != self._group
                or fixture and (not self._allow_fixture_monitor or body['fixture_sha256'] != self._fixture_sha256)
                or not _GROUP.fullmatch(self._group)):
            raise OwnerFetchError('scope_refused')
        if not self._lock.acquire(blocking=False):
            raise OwnerFetchError('busy')
        try:
            if fixture:
                if body['har_monitor'] == 'clear':
                    count = len(self._fixture_monitor)
                    if self._fixture_monitor:
                        ids = owner_fetch_har.journal_ids(owner_fetch_har.fixture_proofs(self._fixture_monitor))
                        for key in ids:
                            self._journal_entries.pop(key, None)
                    self._fixture_monitor.clear()
                    return dict(cleared=count), None
                if not self._fixture_monitor:
                    raise OwnerFetchError('scope_refused')
                return deepcopy(owner_fetch_har.fixture_log(self._fixture_monitor)), None
            if body['har_monitor'] == 'clear':
                count = len(self._monitor['entries']) if self._monitor else 0
                self._monitor = None
                return dict(cleared=count), None
            if self._monitor is None:
                raise OwnerFetchError('scope_refused')
            return dict(log=deepcopy(self._monitor)), None
        finally:
            self._lock.release()

    def _recording(self, document, delay, monitor):
        # Called under _lock after the final binding check, only for a complete
        # trace. Retain the redacted diagnostic row, never a raw fetch result.
        if not monitor:
            return document, delay
        log = document['log']
        row, = log['entries']
        if self._monitor is None:
            self._monitor = deepcopy(dict(log, comment=owner_fetch_har.MONITOR_COMMENT, entries=[]))
        rows = self._monitor['entries']
        if rows and (row['_observedAt'] < rows[-1]['_observedAt'] or row in rows):
            raise OwnerFetchError('har_unavailable', retry_after=delay)
        rows.append(deepcopy(row))
        return dict(recording=document, monitor_entries=len(rows)), delay

    def _remember_journal(self, manager, origin, bound, preset, country, proofs, capture, digest, seal, result):
        # Fixture dates are placeholders. Only a fresh, local receipt can
        # establish age and pin both running listeners. Store no HAR contents.
        if not self._compare_group or self._compare_group == self._group:
            return
        other = manager.get_listener_binding(self._compare_group)
        routes = _route(origin, bound), _route(origin, other)
        if None in routes:
            return
        ids = owner_fetch_har.journal_ids([*proofs, [capture.fixture_scope, digest, seal]])
        if len(self._journal_entries) >= owner_fetch_har.MAX_FIXTURE_ENTRIES:
            self._journal_entries.pop(next(iter(self._journal_entries)))
        self._journal_entries[ids[-1]] = _JournalEntry(
            time.monotonic() + _RECEIPT_TTL, ids, routes, capture.scope, preset, country,
            self._compare_group, _measurements(result))

    def _journal_selection(self, body):
        if (set(body) != {'recheck_journal', 'entry', 'confirm_get'} or body['confirm_get'] is not True
                or type(body['recheck_journal']) is not str or not re.fullmatch('[a-f0-9]{64}', body['recheck_journal'])
                or type(body['entry']) is not int or not 1 <= body['entry'] <= owner_fetch_har.MAX_FIXTURE_ENTRIES):
            raise OwnerFetchError('invalid_request')
        # At most 32 receipts. Bind the Desktop authorization to both the
        # entire file and the chosen row, including in an extended journal.
        latest = next((item for key, item in self._journal_entries.copy().items()
                       if hmac.compare_digest(owner_fetch_har.journal_selection(key, body['entry']),
                                              body['recheck_journal'])), None)
        now = time.monotonic()
        if latest is None or latest.expires <= now or body['entry'] > len(latest.prefixes):
            raise OwnerFetchError('scope_refused')
        saved = self._journal_entries.get(latest.prefixes[body['entry'] - 1])
        if (saved is None or saved.used or saved.expires <= now or saved.comparison != self._compare_group
                or not self._allow_har or not self._fixture_sha256):
            raise OwnerFetchError('scope_refused')
        return saved

    def submit(self, body, groups):
        reply, _ = self.submit_http(body, groups)
        return reply

    def submit_http(self, body, groups):
        """Return the local Retry-After alongside the reply, also normalized in diagnostic HARs."""
        exchange = type(body) is dict and 'har_exchange' in body
        if exchange:
            if (body['har_exchange'] is not True or body.get('confirm_get') is not True
                    or body.get('record_har') is not True or 'preset' not in body
                    or ('fixture_sha256' in body) == ('text_sha256' in body)
                    or set(body) - {'url', 'group', 'country', 'retries', 'preset', 'record_har',
                                    'har_exchange', 'confirm_get', 'fixture_sha256', 'text_sha256'}):
                raise OwnerFetchError('invalid_request')
            if not self._allow_exchange:
                raise OwnerFetchError('scope_refused')
            body = {k: v for k, v in body.items() if k not in ('har_exchange', 'confirm_get')}
        recheck = None
        if type(body) is dict and 'recheck_journal' in body:
            selection = body
            recheck = self._journal_selection(selection)
            # Rebuild only from the operator's configuration and the original
            # in-process selection. No request field is loaded from the HAR.
            body = dict(group=self._group, url=self._url, preset=recheck.preset,
                        record_har=True, fixture_sha256=self._fixture_sha256)
            if recheck.country:
                body['country'] = recheck.country
        monitor = type(body) is dict and 'har_monitor' in body
        fixture_monitor = monitor and 'fixture_sha256' in body
        if monitor:
            if body['har_monitor'] != 'append':
                return self._monitor_control(body)
            mode = 'fixture_sha256' if fixture_monitor else 'har_diagnostics'
            if (body.get('record_har') is not True or not fixture_monitor and body.get('har_diagnostics') is not True
                    or set(body) - {'url', 'group', 'country', 'retries', 'preset', 'record_har', mode, 'har_monitor'}):
                raise OwnerFetchError('invalid_request')
            if not self._allow_monitor or fixture_monitor and not self._allow_fixture_monitor:
                raise OwnerFetchError('scope_refused')
        if type(body) is dict and (
                'feedback' in body or 'include_upstream' in body or 'pause_upstream' in body
                or 'client_session' in body and ('include_exit_ip' in body or len(body) == 1)):
            return self._feedback(body, groups)
        if (type(body) is not dict or set(body) - {
                'url', 'group', 'country', 'retries', 'include_exit_ip', 'record_har', 'preset',
                'request_receipt', 'repeat_scope', 'compare_group', 'repeat_digest', 'fixture_sha256', 'text_sha256',
                'save_session', 'client_session', 'delivery_id', 'compare_exit', 'fixture_log', 'repeat_entry',
                'har_diagnostics', 'har_monitor', 'failover_group', 'remember_exit_ip', 'route_headers'}
                or type(body.get('request_receipt', False)) is not bool
                or ('preset' in body and (type(body['preset']) is not str or not _LABEL.fullmatch(body['preset'])))
                or type(body.get('record_har', False)) is not bool
                or type(body.get('include_exit_ip', False)) is not bool
                or type(body.get('retries', 0)) is not int or not 0 <= body.get('retries', 0) <= self._max_retries
                or ('country' in body and (type(body['country']) is not str
                                           or not re.fullmatch('[A-Z]{2}', body['country'])))):
            raise OwnerFetchError('invalid_request')
        retries = body.get('retries', 0)
        include_exit_ip = body.get('include_exit_ip', False)
        record_har = body.get('record_har', False)
        failover = 'failover_group' in body
        if failover:
            other = body['failover_group']
            if (not retries or record_har or 'compare_group' in body
                    or type(other) is not str or not _GROUP.fullmatch(other)):
                raise OwnerFetchError('invalid_request')
            if not self._allow_failover or other != self._compare_group or other == self._group:
                raise OwnerFetchError('scope_refused')
        diagnostics = 'har_diagnostics' in body
        if diagnostics and (body['har_diagnostics'] is not True or not record_har or 'preset' not in body
                            or {'save_session', 'repeat_scope', 'compare_group', 'fixture_sha256'} & body.keys()):
            raise OwnerFetchError('invalid_request')
        receipt = body.get('request_receipt', False)
        headers = 'route_headers' in body
        if headers:
            if body['route_headers'] is not True or not receipt or record_har or failover:
                raise OwnerFetchError('invalid_request')
            if not self._allow_upstream:
                raise OwnerFetchError('scope_refused')
        session = 'save_session' in body
        remember_ip = 'remember_exit_ip' in body
        if remember_ip:
            if not session or body['remember_exit_ip'] is not True:
                raise OwnerFetchError('invalid_request')
            if not self._allow_exit_ip:
                raise OwnerFetchError('scope_refused')
        continuing = 'client_session' in body
        if 'compare_exit' in body and (body['compare_exit'] is not True or not continuing):
            raise OwnerFetchError('invalid_request')
        if session or continuing or 'delivery_id' in body:
            if (body.get('save_session') is not True or not record_har or 'preset' not in body
                    or {'repeat_scope', 'compare_group', 'fixture_sha256'} & body.keys()
                    or continuing != ('delivery_id' in body) or continuing and not _valid_delivery(body)):
                raise OwnerFetchError('invalid_request')
        if (receipt or session) and not self._allow_feedback:
            raise OwnerFetchError('scope_refused')
        if 'repeat_scope' in body and (not record_har or type(body['repeat_scope']) is not str
                                       or not re.fullmatch('[a-f0-9]{64}', body['repeat_scope'])):
            raise OwnerFetchError('invalid_request')
        if record_har and (retries or include_exit_ip or receipt):
            raise OwnerFetchError('invalid_request')
        paired = 'compare_group' in body
        second = paired and 'repeat_scope' in body
        if paired:
            other = body['compare_group']
            if not record_har or 'preset' not in body or type(other) is not str or not _GROUP.fullmatch(other):
                raise OwnerFetchError('invalid_request')
            if other != self._compare_group or other == self._group:
                raise OwnerFetchError('scope_refused')
        if second != ('repeat_digest' in body) or (second and (
                type(body['repeat_digest']) is not str or not re.fullmatch('[a-f0-9]{64}', body['repeat_digest']))):
            raise OwnerFetchError('invalid_request')
        preset_name = body.get('preset')
        preset = self._presets.get(preset_name)
        fixture_sha256 = body.get('fixture_sha256')
        if 'fixture_sha256' in body:
            if (not record_har or paired or 'repeat_scope' in body or not preset_name
                    or type(fixture_sha256) is not str or not re.fullmatch('[a-f0-9]{64}', fixture_sha256)):
                raise OwnerFetchError('invalid_request')
            if (fixture_sha256 != self._fixture_sha256 or preset is None or preset.accept != 'application/json'):
                raise OwnerFetchError('scope_refused')
        text_role = None
        if 'text_sha256' in body:
            fixture_sha256 = body['text_sha256']
            if (not (paired or exchange) or {'fixture_sha256', 'fixture_log', 'repeat_entry'} & body.keys()
                    or type(fixture_sha256) is not str or not re.fullmatch('[a-f0-9]{64}', fixture_sha256)):
                raise OwnerFetchError('invalid_request')
            if (fixture_sha256 != self._text_sha256 or preset is None or preset.accept != 'text/plain'
                    or preset.marker is not None or preset.user_agent is not None):
                raise OwnerFetchError('scope_refused')
            text_role = 'comparison' if second else 'primary'
        fixture_log = body.get('fixture_log')
        repeat_entry = body.get('repeat_entry')
        if 'fixture_log' in body or 'repeat_entry' in body:
            if (fixture_sha256 is None or type(fixture_log) is not list
                    or len(fixture_log) >= owner_fetch_har.MAX_FIXTURE_ENTRIES
                    or any(type(row) is not list or len(row) != 3 or any(
                        type(field) is not str or not re.fullmatch('[a-f0-9]{64}', field) for field in row)
                           for row in fixture_log)
                    or 'repeat_entry' in body and (
                        type(repeat_entry) is not int or not 1 <= repeat_entry <= len(fixture_log))):
                raise OwnerFetchError('invalid_request')
        if ((preset_name is not None and preset is None)
                or (include_exit_ip and not self._allow_exit_ip) or (record_har and not self._allow_har)
                or body.get('url') != self._url or body.get('group') != self._group or not _GROUP.fullmatch(self._group)
                or '?' in self._url or len(self._url) > 2048 or not os.path.isabs(self._key)):
            raise OwnerFetchError('scope_refused')
        if not self._lock.acquire(blocking=False):
            raise OwnerFetchError('busy')
        try:
            target, group, agent, key = self._url, self._group, self._agent, self._key
            token_hash = self._token_hash
            origin = _target(target)
            if recheck:
                if self._journal_selection(selection) is not recheck:
                    raise OwnerFetchError('scope_refused')
                other = recheck.comparison
            requested = (group, other) if paired or failover or recheck else (group,)
            self._check_pause(origin, groups, requested)
            if text_role == 'primary' and self._text_started:
                raise OwnerFetchError('scope_refused')
            manager = groups()
            country = body.get('country')
            bindings = [manager.fetch_binding(g, country=country) for g in requested]
            for expected, listener in zip(requested, bindings):
                if listener.host != '127.0.0.1' or listener.group_id != expected:
                    raise OwnerFetchError('group_changed')
            if paired or failover or recheck:
                if (any(_route(origin, b) is None for b in bindings) or bindings[0].port == bindings[1].port
                        or bindings[0].route_binding == bindings[1].route_binding):
                    raise OwnerFetchError('group_changed')
            if recheck and tuple(_route(origin, b) for b in bindings) != recheck.routes:
                raise OwnerFetchError('scope_refused')
            if failover or recheck:
                # A different loopback port alone can still select the same
                # proxy. The running groups pin their explicit selections
                # for the lifetime of these verified listener bindings.
                selected = [manager.resolve_group(g)['selection'] for g in requested]
                if not all(selected) or not set(selected[0]).isdisjoint(selected[1]):
                    raise OwnerFetchError('group_changed')
            bound = bindings[-1] if second or recheck else bindings[0]
            if exchange and _route(origin, bound) is None:
                raise OwnerFetchError('group_changed')
            route = _route(origin, bound) if self._allow_feedback else None

            def check_listeners():
                if not self._listener_pauses:
                    return
                until = max(self._listener_pauses.get(_route(origin, b), 0) for b in bindings)
                delay = until - time.monotonic()
                if delay > 0:
                    raise OwnerFetchError('service_pause', retry_after=math.ceil(delay))

            check_listeners()

            def current():
                if exchange and (not self._allow_exchange or not self._allow_har
                                 or (self._text_sha256 if text_role else self._fixture_sha256) != fixture_sha256
                                 or (self._url, self._group, self._agent, self._key) != (target, group, agent, key)
                                 or self._presets.get(preset_name) != preset or self._token_hash != token_hash
                                 or groups() is not manager):
                    raise OwnerFetchError('scope_refused')
                if recheck and (recheck.expires <= time.monotonic() or not self._allow_har
                                or self._compare_group != other or self._fixture_sha256 != fixture_sha256
                                or (self._url, self._group, self._agent, self._key) != (target, group, agent, key)
                                or self._presets.get(preset_name) != preset or groups() is not manager):
                    raise OwnerFetchError('scope_refused')
                return all(manager.verify_listener_binding(b) for b in bindings)

            retry_after = None

            def pause(headers):
                nonlocal retry_after
                retry_after = self._pause(save, headers)

            def reauthorize():
                nonlocal route
                self._check_pause(origin, groups, requested, reserved=True)
                check_listeners()
                if (retries > self._max_retries or (include_exit_ip and not self._allow_exit_ip)
                        or (receipt and not self._allow_feedback)
                        or (failover and (not self._allow_failover or other != self._compare_group))
                        or (self._url, self._group, self._agent, self._key) != (target, group, agent, key)
                        or self._presets.get(preset_name) != preset or self._token_hash != token_hash):
                    raise OwnerFetchError('scope_refused')
                if groups() is not manager or any(manager.fetch_binding(g, country=country) != b
                                                  for g, b in zip(requested, bindings)):
                    raise OwnerFetchError('group_changed')
                if web_bot_keys.thumbprint(web_bot_keys.load(key).public_key()) != signer._id:
                    raise OwnerFetchError('signer_unavailable')
                if failover:
                    route = _route(origin, bindings[1])

            _check_bound(current)
            signer = web_bot_auth.Signer(web_bot_keys.load(key), agent=agent, origin=origin)
            capture = None
            if record_har:
                scope = (target, group, country, agent, signer._id, preset_name,
                         preset.scope_fields() if preset is not None else None)
                if diagnostics:
                    scope += ('diagnostics-v1',)
                if paired:
                    nonce = self._pair_nonce(body)
                    scope += (other, bindings[0].route_binding, bindings[1].route_binding, nonce)
                if fixture_monitor:
                    if len(self._fixture_monitor) >= owner_fetch_har.MAX_FIXTURE_ENTRIES:
                        raise OwnerFetchError('scope_refused')
                    # Reuse the fixture-log HMAC chain so exported rows can be repeated.
                    fixture_log = owner_fetch_har.fixture_proofs(self._fixture_monitor)
                capture = self._capture(*scope, paired=paired, fixture_sha256=fixture_sha256,
                                        exchange_binding=bound.route_binding if exchange else None,
                                        fixture_log=fixture_log, repeat_entry=repeat_entry, text_role=text_role)
                if recheck and not hmac.compare_digest(recheck.scope, capture.scope):
                    raise OwnerFetchError('scope_refused')
                capture.diagnostics = diagnostics
                if fixture_monitor and self._fixture_monitor:
                    first = self._fixture_monitor[0][0]['log']
                    if first[owner_fetch_har.SCOPE_FIELD] != capture.scope:
                        raise OwnerFetchError('scope_refused')
                if diagnostics and monitor and self._monitor is not None and (
                        len(self._monitor['entries']) >= owner_fetch_har.MAX_TIMELINE_ENTRIES
                        or self._monitor[owner_fetch_har.SCOPE_FIELD] != capture.scope):
                    raise OwnerFetchError('scope_refused')
                # Compare the approved request before opening a tunnel. Never derive it from a HAR.
                if 'repeat_scope' in body and not hmac.compare_digest(capture.scope, body['repeat_scope']):
                    raise OwnerFetchError('scope_refused')
            tag_exit = None
            if session:
                if route is None:
                    raise OwnerFetchError('group_changed')
                capture.session = True
                if continuing:
                    digest, previous = self._live(body['client_session'], time.monotonic(), session=True,
                                                  identifier=body['delivery_id'])
                    if previous.route != route or previous.delivery.har_scope != capture.scope:
                        raise OwnerFetchError('scope_refused')
                    # Invalidate before any network attempt. A failed transfer must
                    # never leave the preceding delivery looking like a fresh one.
                    del self._receipts[digest]
            reported_ip = None
            if remember_ip or ((receipt or session) and self._allow_exit_tag and route is not None):
                # Retain the bare address only for this explicitly approved
                # session delivery. It never goes into the HAR or session file.
                def tag_exit(address):
                    nonlocal reported_ip
                    if remember_ip:
                        reported_ip = address
                    return self._tag_exit(route, address) if self._allow_exit_tag else None

            upstream = None

            def observe_tls(stream):
                nonlocal upstream
                # The relay is live after TLS and before this GET. A later
                # lookup could miss it or find a reused local source port.
                if stream is None:
                    return
                endpoint = bound.listener.tunnel_endpoint(
                    stream.get_extra_info('client_addr'), stream.get_extra_info('server_addr'),
                    web_bot_auth._parts(target).hostname)
                if type(endpoint) is str and gateway._relay_exit(endpoint) == endpoint:
                    if exchange:
                        capture.exchange = owner_fetch_har.Exchange(endpoint.partition('://')[0],
                                                                   capture.exchange_tag(endpoint))
                    else:
                        upstream = endpoint

            # A second leg must be the next transfer. Consume before the first
            # connection attempt, even if it fails or the listener changes.
            self._pending_pair = None
            if text_role == 'primary':
                # A single text exchange spends the same permission as starting a pair.
                self._text_started = True
            try:
                with self._reserve(origin) as save:
                    # Recheck after acquisition in case another desktop just finished.
                    self._check_pause(origin, groups, requested, reserved=True)
                    check_listeners()
                    if recheck:
                        reauthorize()
                        recheck.used = True
                    observe = exchange or ((session or headers) and self._allow_upstream)
                    result = fetch(target, port=bound.port, signer=signer, binding=current, on_pause=pause,
                                   include_exit_ip=include_exit_ip, retries=retries, reauthorize=reauthorize,
                                   _failover_port=bindings[1].port if failover else None,
                                   _capture=capture, _preset=preset, _tag_exit=tag_exit,
                                   _observe_tls=observe_tls if observe else None)
                if not current():
                    raise OwnerFetchError('group_changed', attempts=result.get('attempts'))
            except OwnerFetchError as exc:
                exc.retry_after = retry_after or exc.retry_after
                if failover and exc.attempts is not None:
                    exc.failover_used = exc.attempts > 1
                if receipt and route is not None and exc.interrupted and current():
                    self._interruptions.append((time.monotonic(), route))
                if fixture_sha256 is not None:
                    raise
                # Require a sent GET or a confirmed CONNECT refusal on this binding.
                if capture is None or capture.sent is None or exc.code not in owner_fetch_har.TRANSFER_ERRORS:
                    raise
                _check_bound(current)
                capture.finish()
                if capture.proxy_refused:
                    delay = capture.proxy_delay
                    return self._recording(capture.document(retry_after=delay), delay, monitor)
                return self._recording(capture.document(exc.code, retry_after=retry_after), retry_after, monitor)
            if failover:
                result['failover_used'] = result['attempts'] > 1
            if receipt and retry_after is None:
                selected = upstream if headers and 200 <= result['status'] < 300 else None
                token = self._receipt(target, group, route, result['status'], result.get('exit_tag'), upstream=selected)
                result = dict(result, receipt=token)
                if selected is not None:
                    result['observed_proxy'] = selected
            if capture is not None:
                tag = result.get('exit_tag')
                try:
                    result = capture.document(retry_after=retry_after)
                except ValueError:
                    raise OwnerFetchError('har_unavailable', retry_after=retry_after) from None
                if recheck:
                    after = _measurements(result)
                    return dict(entry=selection['entry'], before=recheck.measurements.copy(), after=after,
                                delta_ms=round(after['time_ms'] - recheck.measurements['time_ms'], 3),
                                wait_delta_ms=round(after['wait_ms'] - recheck.measurements['wait_ms'], 3)), retry_after
                if monitor and diagnostics:
                    return self._recording(result, retry_after, monitor)
                if fixture_log is not None:
                    digest = owner_fetch_har.recording_digest(result)
                    seal = capture.seal_recording(digest)
                    if retry_after is None:
                        self._remember_journal(manager, origin, bound, preset_name, country, fixture_log,
                                               capture, digest, seal, result)
                    if fixture_monitor:
                        if retry_after is not None:
                            raise OwnerFetchError('har_unavailable', retry_after=retry_after)
                        self._fixture_monitor.append((deepcopy(result), seal))
                        return dict(recording=result, monitor_entries=len(self._fixture_monitor)), None
                    result = dict(recording=result, fixture_seal=seal)
                if session and retry_after is None and 200 <= capture.status < 300:
                    delivery = _Delivery(os.urandom(16).hex(), capture.scope, capture.received, self._tag_until,
                                         upstream, reported_ip)
                    token = self._receipt(target, group, route, capture.status, tag,
                                          session=body.get('client_session'), delivery=delivery)
                    now = time.monotonic()
                    _, item = self._live(token, now, session=True)
                    result = dict(recording=result, client_session=token, delivery=self._card(token, item, now))
                    if body.get('compare_exit'):
                        # The session may outlive a tag key. A change of key
                        # alone says nothing about the service's reported IP.
                        comparison = 'unknown'
                        if tag and previous.exit_tag and previous.delivery.tag_until == delivery.tag_until:
                            comparison = 'same' if hmac.compare_digest(previous.exit_tag, tag) else 'changed'
                        result['exit_comparison'] = comparison
                if paired and not second and retry_after is None and 200 <= capture.status < 300:
                    self._pending_pair = _PendingPair(time.monotonic() + 120, nonce,
                                                      owner_fetch_har.recording_digest(result))
            return result, retry_after
        except group_ports.GroupPortError:
            raise OwnerFetchError('group_unavailable') from None
        except (web_bot_auth.AuthError, web_bot_keys.KeyErrorWBA):
            raise OwnerFetchError('signer_unavailable') from None
        finally:
            self._lock.release()

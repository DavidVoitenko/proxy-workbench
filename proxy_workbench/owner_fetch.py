"""One explicitly configured, signed HTTPS GET for the authenticated desktop owner."""
from __future__ import annotations

import asyncio
import base64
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

import httpx

from . import browser_check, clients, group_ports, owner_fetch_har, owner_fetch_pause
from .route_policy import unique_fields
from . import sourcedesk, web_bot_auth, web_bot_keys


MAX_BODY = 262144
_MAX_TIME = 8.0
_MAX_RETRIES = 2
_GROUP = re.compile('[a-f0-9]{16}')
_FIELDS = ('content-type', 'content-language')
_CLIENT_IP = 'x-workbench-client-ip'
_LABEL = re.compile('[a-z][a-z0-9-]{0,23}')
_LANGUAGES = ('en', 'de', 'es', 'fr', 'it', 'pl', 'pt', 'ru', 'uk')
_ACCEPT = ('application/json', 'text/html', 'text/plain')


class _Preset(NamedTuple):
    language: str
    accept: str
    marker: str | None = None

    def valid(self):
        return (self.language in _LANGUAGES and self.accept in _ACCEPT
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
                or set(fields) not in ({'language', 'accept'}, {'language', 'accept', 'marker'})
                or any(type(value) is not str for value in fields.values())):
            return {}
        preset = _Preset(**fields)
        if not preset.valid():
            return {}
        result[name] = preset
    return result


class OwnerFetchError(ValueError):
    def __init__(self, code, *, attempts=None, retry_after=None):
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
    """One budget and one pinned listener for the entire signed transfer."""

    def __init__(self, gateway, binding, retries, reauthorize, capture, preset):
        self.headers = {'Accept-Encoding': 'identity'}
        if preset is not None:
            self.headers.update({'Accept': preset.accept, 'Accept-Language': preset.language})
            if preset.marker is not None:
                self.headers['X-Workbench-Marker'] = preset.marker
        self.capture = capture
        self.gateway = gateway
        self.binding = binding
        self.retries = retries
        self.reauthorize = reauthorize
        self.attempts = 0

    @property
    def reported(self):
        return self.attempts if self.retries else None

    async def send(self, client, target, signer, deadline):
        def check():
            _check_bound(self.binding)
            if asyncio.get_running_loop().time() >= deadline:
                raise TimeoutError

        async def trace(event, info):
            nonlocal stage
            # A ConnectError can also mean TLS failed. Only the exact initial
            # TCP start/failure pair proves no CONNECT or GET was written.
            if (stage == 'new' and event == 'connection.connect_tcp.started'
                    and info.get('host') == '127.0.0.1' and info.get('port') == self.gateway.port):
                stage = 'connecting'
            elif stage == 'connecting' and event == 'connection.connect_tcp.failed':
                stage = 'failed'
            else:
                stage = 'closed'
            if event.endswith(('.connect_tcp.complete', '.send_request_headers.started')):
                check()
            if self.capture is not None:
                self.capture.trace(event, info)

        while True:
            if self.attempts:
                await asyncio.sleep(.05 * self.attempts)
                check()
                self.reauthorize()
            check()
            stage = 'new'
            request = client.build_request('GET', target, headers=self.headers,
                                           extensions={'trace': trace})
            if str(request.url) != target:
                raise OwnerFetchError('invalid_target')
            request.headers.update(clients._signature_headers(signer, 'GET', target, request.headers, b''))
            check()
            self.attempts += 1
            try:
                return await client.send(request, stream=True)
            except (httpx.ConnectError, httpx.ConnectTimeout):
                if stage != 'failed' or self.attempts > self.retries:
                    raise


async def _read(target, transfer, signer, max_bytes, timeout, on_pause, include_exit_ip):
    gateway = transfer.gateway
    proxy = httpx.Proxy(gateway.server, headers=gateway.headers())
    deadline = asyncio.get_running_loop().time() + timeout
    async with asyncio.timeout_at(deadline), httpx.AsyncClient(
            proxy=proxy, trust_env=False, follow_redirects=False, timeout=timeout) as client:
        response = await transfer.send(client, target, signer, deadline)
        try:
            status = response.status_code
            if not 200 <= status < 300:
                if status in (429, 503) and on_pause is not None:
                    on_pause(response.headers)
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
            async for chunk in response.aiter_raw():
                size += len(chunk)
                if transfer.capture is not None:
                    transfer.capture.received = size
                if size > max_bytes:
                    raise OwnerFetchError('too_large')
                if transfer.capture is None:
                    data.extend(chunk)
            if length is not None and int(length) != size:
                raise OwnerFetchError('incomplete_body')
            if transfer.capture is not None:
                return dict(status=status)
            headers = {}
            for name in _FIELDS:
                values = fields.get_list(name)
                if (len(values) == 1 and len(values[0]) <= 256
                        and values[0].isascii() and values[0].isprintable()):
                    headers[name] = values[0]
            result = dict(status=status, headers=headers, bytes=len(data),
                          body_base64=base64.b64encode(data).decode('ascii'))
            if include_exit_ip and (address := _reported_ip(fields)):
                result.update(exit_ip=address, exit_ip_source='response_header:' + _CLIENT_IP)
            return result
        finally:
            if transfer.capture is not None:
                transfer.capture.finish()
            await response.aclose()


def fetch(target, *, port, signer, max_bytes=MAX_BODY, timeout=_MAX_TIME, binding=None, on_pause=None,
          include_exit_ip=False, retries=0, reauthorize=None, _capture=None, _preset=None):
    """Fetch only through the specified loopback route. Never return response data on refusal."""
    if (type(port) is not int or not 1 <= port <= 65535 or type(max_bytes) is not int or not 1 <= max_bytes <= MAX_BODY
            or type(timeout) not in (int, float) or not 0 < timeout <= _MAX_TIME or type(include_exit_ip) is not bool
            or type(retries) is not int or not 0 <= retries <= _MAX_RETRIES
            or (retries and (binding is None or reauthorize is None))
            or (_preset is not None and (binding is None or type(_preset) is not _Preset or not _preset.valid()))
            or (_capture is not None and (binding is None or retries or include_exit_ip))):
        raise OwnerFetchError('invalid_request')
    if type(signer) is not web_bot_auth.Signer or _target(target) != signer._origin:
        raise OwnerFetchError('origin_mismatch')
    # App-owned group ports do not use the password of the general gateway.
    gateway = clients._Gateway(port, '') if binding is not None else clients._gateway(port)
    transfer = _Transfer(gateway, binding, retries, reauthorize, _capture, _preset)
    try:
        _check_bound(binding)
        gateway.available()
        _check_bound(binding)
        result = asyncio.run(_read(target, transfer, signer, max_bytes, timeout, on_pause, include_exit_ip))
        _check_bound(binding)
        if retries:
            result['attempts'] = transfer.attempts
        return result
    except OwnerFetchError as exc:
        exc.attempts = transfer.reported
        raise
    except (httpx.TimeoutException, TimeoutError):
        raise OwnerFetchError('timeout', attempts=transfer.reported) from None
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
                   allow_har=os.environ.get('PROXY_WORKBENCH_FETCH_HAR') == '1')

    def __init__(self, url, group, agent, key, *, token_hash=None, allow_exit_ip=False, max_retries=0,
                 allow_har=False, data=None, presets=None, allow_feedback=False):
        self._data = data
        self._presets = _presets(presets)
        self._memory_key = os.urandom(32) if data is None and allow_har is True else None
        self._allow_har = allow_har is True
        self._allow_feedback = allow_feedback is True
        self._receipts = {}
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

    def _deadline(self, origin, *, extend_to=0.0):
        if self._data is None:
            return extend_to
        if os.name != 'posix' or not hasattr(os, 'O_NOFOLLOW'):
            raise OwnerFetchError('signer_unavailable')
        try:
            return owner_fetch_pause.deadline(self._data, origin, extend_to=extend_to)
        except (OSError, ValueError):
            raise OwnerFetchError('pause_unavailable') from None

    def _capture(self, *scope):
        try:
            key = self._memory_key if self._data is None else owner_fetch_pause.comparison_key(self._data)
        except (ValueError, OSError):
            raise OwnerFetchError('har_unavailable') from None
        raw = json.dumps(scope, separators=(',', ':')).encode('ascii')
        return owner_fetch_har.Capture(hmac.digest(key, raw, 'sha256').hex())

    def _check_pause(self, origin):
        until = self._deadline(origin)
        tick = time.monotonic()
        remaining = max(self._retry_at - tick, until - time.time())
        if remaining > 0:
            # Retain a monotonic floor even after restoring from disk.
            self._retry_at = tick + remaining
            raise OwnerFetchError('service_pause', retry_after=math.ceil(remaining))

    def _pause(self, origin, headers):
        now = time.time()
        until = sourcedesk.retry_after_from_response(headers, now=now)
        until = max(now + 60, until or 0)
        # Keep the in-process guard even if the durable write fails.
        tick = time.monotonic()
        try:
            until = self._deadline(origin, extend_to=until)
        except OwnerFetchError as exc:
            exc.retry_after = math.ceil(until - now)
            raise
        finally:
            self._retry_at = max(self._retry_at, tick + (until - now))
        return math.ceil(until - now)

    def _receipt(self, origin):
        # A receipt is not a bearer credential. A separately authenticated
        # caller has two minutes to report an issue with this one response.
        now = time.monotonic()
        self._receipts = {k: v for k, v in self._receipts.items() if v[0] > now}
        if len(self._receipts) >= 32:
            del self._receipts[next(iter(self._receipts))]
        token = os.urandom(32)
        self._receipts[hashlib.sha256(token).digest()] = (now + 120, origin)
        return token.hex()

    def _feedback(self, body):
        if not self._allow_feedback:
            raise OwnerFetchError('scope_refused')
        if (set(body) != {'feedback', 'receipt'}
                or body['feedback'] not in ('refused', 'incomplete', 'unavailable')
                or type(body['receipt']) is not str
                or not re.fullmatch('[0-9a-f]{64}', body['receipt'])):
            raise OwnerFetchError('invalid_request')
        if not self._lock.acquire(blocking=False):
            raise OwnerFetchError('busy')
        try:
            digest = hashlib.sha256(bytes.fromhex(body['receipt'])).digest()
            item = self._receipts.pop(digest, None)
            if item is None or item[0] <= time.monotonic() or item[1] != _target(self._url):
                raise OwnerFetchError('scope_refused')
            # Apply to the origin, not one exit. A client report can only
            # pause requests, never unlock an address or trigger a new GET.
            self._receipts.clear()
            delay = self._pause(item[1], {'Retry-After': '300'})
            return dict(paused=True, retry_after=delay), delay
        finally:
            self._lock.release()

    def submit(self, body, groups):
        reply, _ = self.submit_http(body, groups)
        return reply

    def submit_http(self, body, groups):
        """Keep the local Retry-After separate from the JSON body and private HAR."""
        if type(body) is dict and 'feedback' in body:
            return self._feedback(body)
        if (type(body) is not dict or set(body) - {
                'url', 'group', 'country', 'retries', 'include_exit_ip', 'record_har', 'preset', 'request_receipt'}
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
        receipt = body.get('request_receipt', False)
        if receipt and not self._allow_feedback:
            raise OwnerFetchError('scope_refused')
        if record_har and (retries or include_exit_ip or receipt):
            raise OwnerFetchError('invalid_request')
        preset_name = body.get('preset')
        preset = self._presets.get(preset_name)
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
            self._check_pause(origin)
            manager = groups()
            country = body.get('country')
            bound = manager.fetch_binding(group, country=country)
            if bound.host != '127.0.0.1' or bound.group_id != group:
                raise OwnerFetchError('group_changed')

            def current():
                return manager.verify_listener_binding(bound)

            retry_after = None

            def pause(headers):
                nonlocal retry_after
                retry_after = self._pause(origin, headers)

            def reauthorize():
                self._check_pause(origin)
                if (retries > self._max_retries or (include_exit_ip and not self._allow_exit_ip)
                        or (self._url, self._group, self._agent, self._key) != (target, group, agent, key)
                        or self._presets.get(preset_name) != preset or self._token_hash != token_hash):
                    raise OwnerFetchError('scope_refused')
                if groups() is not manager or manager.fetch_binding(group, country=country) != bound:
                    raise OwnerFetchError('group_changed')
                if web_bot_keys.thumbprint(web_bot_keys.load(key).public_key()) != signer._id:
                    raise OwnerFetchError('signer_unavailable')

            _check_bound(current)
            signer = web_bot_auth.Signer(web_bot_keys.load(key), agent=agent, origin=origin)
            capture = None
            if record_har:
                capture = self._capture(target, group, country, agent, signer._id, preset_name, preset)
            try:
                result = fetch(target, port=bound.port, signer=signer, binding=current, on_pause=pause,
                               include_exit_ip=include_exit_ip, retries=retries, reauthorize=reauthorize,
                               _capture=capture, _preset=preset)
            except OwnerFetchError as exc:
                # A failed transfer can be reported only after the signed GET
                # was sent and the group still matches. Never invent an entry.
                if capture is None or capture.sent is None or exc.code not in owner_fetch_har.TRANSFER_ERRORS:
                    raise
                _check_bound(current)
                capture.finish()
                return capture.document(exc.code), retry_after
            if not current():
                raise OwnerFetchError('group_changed', attempts=result.get('attempts'))
            if receipt and retry_after is None:
                result = dict(result, receipt=self._receipt(origin))
            return (capture.document() if capture is not None else result), retry_after
        except group_ports.GroupPortError:
            raise OwnerFetchError('group_unavailable') from None
        except (web_bot_auth.AuthError, web_bot_keys.KeyErrorWBA):
            raise OwnerFetchError('signer_unavailable') from None
        finally:
            self._lock.release()

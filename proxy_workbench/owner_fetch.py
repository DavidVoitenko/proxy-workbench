"""One explicitly configured, signed HTTPS GET for the authenticated desktop owner."""
from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import ipaddress
import os
import re
import threading
import time

import httpx

from . import browser_check, clients, group_ports, sourcedesk, web_bot_auth, web_bot_keys


MAX_BODY = 262144
_MAX_TIME = 8.0
_GROUP = re.compile('[a-f0-9]{16}')
_FIELDS = ('content-type', 'content-language')
_CLIENT_IP = 'x-workbench-client-ip'


class OwnerFetchError(ValueError):
    def __init__(self, code):
        self.code = code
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


async def _read(target, gateway, signer, max_bytes, timeout, binding, on_pause, include_exit_ip):
    async def trace(event, info):
        # The socket is now connected. Recheck before writing CONNECT,
        # and once more before the signed request leaves the TLS client.
        if event.endswith(('.connect_tcp.complete', '.send_request_headers.started')):
            _check_bound(binding)

    proxy = httpx.Proxy(gateway.server, headers=gateway.headers())
    async with asyncio.timeout(timeout), httpx.AsyncClient(
            proxy=proxy, trust_env=False, follow_redirects=False, timeout=timeout) as client:
        _check_bound(binding)
        request = client.build_request('GET', target, headers={'Accept-Encoding':'identity'},
                                       extensions={'trace':trace})
        if str(request.url) != target:
            raise OwnerFetchError('invalid_target')
        request.headers.update(clients._signature_headers(signer, 'GET', target, request.headers, b''))
        response = await client.send(request, stream=True)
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
            async for chunk in response.aiter_raw():
                if len(chunk) > max_bytes - len(data):
                    raise OwnerFetchError('too_large')
                data.extend(chunk)
            if length is not None and int(length) != len(data):
                raise OwnerFetchError('incomplete_body')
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
            await response.aclose()


def fetch(target, *, port, signer, max_bytes=MAX_BODY, timeout=_MAX_TIME, binding=None, on_pause=None,
          include_exit_ip=False):
    """Fetch only through the specified loopback route. Never return response data on refusal."""
    if (type(port) is not int or not 1 <= port <= 65535 or type(max_bytes) is not int or not 1 <= max_bytes <= MAX_BODY
            or type(timeout) not in (int, float) or not 0 < timeout <= _MAX_TIME or type(include_exit_ip) is not bool):
        raise OwnerFetchError('invalid_request')
    if type(signer) is not web_bot_auth.Signer or _target(target) != signer._origin:
        raise OwnerFetchError('origin_mismatch')
    # App-owned group ports do not use the password of the general gateway.
    gateway = clients._Gateway(port, '') if binding is not None else clients._gateway(port)
    try:
        _check_bound(binding)
        gateway.available()
        _check_bound(binding)
        result = asyncio.run(_read(target, gateway, signer, max_bytes, timeout, binding, on_pause, include_exit_ip))
        _check_bound(binding)
        return result
    except OwnerFetchError:
        raise
    except (httpx.TimeoutException, TimeoutError):
        raise OwnerFetchError('timeout') from None
    except (httpx.HTTPError, OSError, clients.GatewayError, ValueError):
        raise OwnerFetchError('fetch_failed') from None


class OwnerFetch:
    """Immutable operator inputs for one desktop instance. Nothing is written to app settings."""

    @classmethod
    def configured(cls):
        values = [os.environ.get('PROXY_WORKBENCH_FETCH_' + field) for field in ('URL','GROUP','AGENT','KEY')]
        if not all(values):
            return None
        return cls(*values, token_hash=os.environ.get('PROXY_WORKBENCH_FETCH_TOKEN_SHA256'),
                   allow_exit_ip=os.environ.get('PROXY_WORKBENCH_FETCH_EXIT_IP') == '1')

    def __init__(self, url, group, agent, key, *, token_hash=None, allow_exit_ip=False):
        self._url, self._group, self._agent, self._key = url, group, agent, key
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

    def _pause(self, headers):
        now = time.time()
        until = sourcedesk.retry_after_from_response(headers, now=now)
        hold = max(60, until - now) if until is not None else 60
        self._retry_at = time.monotonic() + hold

    def submit(self, body, groups):
        if (type(body) is not dict or set(body) - {'url', 'group', 'country', 'retries', 'include_exit_ip'}
                or type(body.get('include_exit_ip', False)) is not bool
                or type(body.get('retries', 0)) is not int or body.get('retries', 0) != 0
                or ('country' in body and (type(body['country']) is not str
                                           or not re.fullmatch('[A-Z]{2}', body['country'])))):
            raise OwnerFetchError('invalid_request')
        include_exit_ip = body.get('include_exit_ip', False)
        if ((include_exit_ip and not self._allow_exit_ip)
                or body.get('url') != self._url or body.get('group') != self._group or not _GROUP.fullmatch(self._group)
                or '?' in self._url or len(self._url) > 2048 or not os.path.isabs(self._key)):
            raise OwnerFetchError('scope_refused')
        if not self._lock.acquire(blocking=False):
            raise OwnerFetchError('busy')
        try:
            if time.monotonic() < self._retry_at:
                raise OwnerFetchError('service_pause')
            origin = _target(self._url)
            manager = groups()
            bound = manager.fetch_binding(self._group, country=body.get('country'))
            if bound.host != '127.0.0.1' or bound.group_id != self._group:
                raise OwnerFetchError('group_changed')
            def current():
                return manager.verify_listener_binding(bound)
            _check_bound(current)
            signer = web_bot_auth.Signer(web_bot_keys.load(self._key), agent=self._agent, origin=origin)
            result = fetch(self._url, port=bound.port, signer=signer, binding=current, on_pause=self._pause,
                           include_exit_ip=include_exit_ip)
            _check_bound(current)
            return result
        except group_ports.GroupPortError:
            raise OwnerFetchError('group_unavailable') from None
        except (web_bot_auth.AuthError, web_bot_keys.KeyErrorWBA):
            raise OwnerFetchError('signer_unavailable') from None
        finally:
            self._lock.release()

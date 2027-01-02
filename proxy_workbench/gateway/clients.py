"""Gateway client admission, HTTP requests and SOCKS5 negotiation."""
from __future__ import annotations

import asyncio
import contextlib
import ipaddress
import json
import re
import struct
import time
from datetime import date

from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.base import route_policy
from .pool import SUPPORTED
from .relay import (
    BODY_HEADERS, DestinationDenied, RetryLater, UpstreamError, _abort_writer, _close_client,
    _drain_relay, _forward_fields, _http_field, authorization_header, read_head,
)
from .stats import openmetrics_requested
from proxy_workbench.base.i18n import tr
from proxy_workbench.base.traffic_budget import TrafficLimit
from proxy_workbench.unblock.nodes.model import UnblockError

SESSION = re.compile(r'[A-Za-z0-9_]{1,64}')
#: The body of ``POST /rotate``: two short names at most.
MAX_ROTATE_BODY = 4096
#: A client request may name a listener binding with ``pool-<id>`` in its user
#: name.  Every other client option only narrows the bound scope.
POOL_OPTION = re.compile(r'[A-Za-z0-9._-]{1,64}')


def client_options(username):
    """Per-client choices carried in the proxy user name, e.g. ``country-de_nl-protocol-socks5-session-a1``."""
    parts = [part for part in (username or '').split('-') if part]
    request, session, pool = {}, None, None
    for key, value in zip(parts[::2], parts[1::2]):
        key = key.lower()
        if key == 'country':
            request['countries'] = geoip.parse_countries(value.replace('_', ','))
        elif key == 'protocol':
            if value.lower() not in SUPPORTED:
                raise ValueError('protocol')
            request['protocol'] = value.lower()
        elif key == 'latency':
            request['max_latency'] = float(int(value))
        elif key == 'anonymity':
            if value.lower() not in ('anonymous', 'elite'):
                raise ValueError('anonymity')
            request['anonymity'] = value.lower()
        elif key == 'session':
            if not SESSION.fullmatch(value):
                raise ValueError('session')
            session = value
        elif key == 'pool':
            if not POOL_OPTION.fullmatch(value):
                raise ValueError('pool')
            pool = value
    return request, session, pool


_BRACKETED_HOST = re.compile(r'^\[([^\[\]]+)\](?::([0-9]{1,5}))?$')
_PORT_TEXT = re.compile(r'^[0-9]{1,5}$')


def _valid_target_host(host: str) -> bool:
    """Reject control bytes, whitespace and authority delimiters in target hosts."""
    if type(host) is not str or not 1 <= len(host) <= 253:
        return False
    if any(ord(ch) <= 0x20 or ord(ch) == 0x7f or ch in '/@?#\\[]%,' for ch in host):
        return False
    if ':' in host:
        try:
            ipaddress.IPv6Address(host)
        except ValueError:
            return False
    return True


def _is_loopback_host_header(raw: bytes, listen_host: str) -> bool:
    """Strict RFC 9110 Host check for loopback-only direct gateway endpoints."""
    text = raw.decode('latin-1').strip(' \t')
    if not text or any(ord(ch) <= 0x20 or ord(ch) == 0x7f for ch in text):
        return False
    if text.startswith('['):
        match = _BRACKETED_HOST.fullmatch(text)
        if not match or ':' not in match.group(1):
            return False
        if match.group(2) is not None and not (_PORT_TEXT.fullmatch(match.group(2)) and 1 <= int(match.group(2)) <= 65535):
            return False
        try:
            return '%' not in match[1] and ipaddress.IPv6Address(match[1]).is_loopback
        except ValueError:
            return False
    if ']' in text or '[' in text:
        return False
    if text.count(':') == 1:
        host_part, port_part = text.rsplit(':', 1)
        if not _PORT_TEXT.fullmatch(port_part) or not 1 <= int(port_part) <= 65535:
            return False
        text = host_part
    elif ':' in text:
        return text == '::1'
    return text.lower() in ('127.0.0.1', 'localhost', listen_host)


def split_target(value, default_port):
    host, sep, port = value.rpartition(':')
    if not sep or not port.isdigit() or ']' in port:
        host, port = value, default_port
    host = host.strip('[]')
    if not host or not _valid_target_host(host) or not 0 < int(port) < 65536:
        raise ValueError('bad target')
    return host, int(port)


def _relay_destination(transport, host, port, policy):
    """Keep only a validated target and the shape of the matched rule."""
    try:
        target = route_policy._host(host)
    except ValueError:
        target = None
    rule = None
    if target is not None and type(policy) is route_policy.Policy:
        decision = policy._decide(target)
        if decision['action'] == 'allow' and decision['rule']:
            pattern, _ = policy.rules[decision['rule'] - 1]
            if isinstance(pattern, (ipaddress.IPv4Network, ipaddress.IPv6Network)):
                rule = 'cidr'
            elif isinstance(pattern, str) and pattern.startswith('*.'):
                rule = 'suffix'
            else:
                rule = 'exact'
    return dict(transport=transport, host=str(target) if target is not None else None, port=port, rule=rule)


def _left(deadline):
    """Remaining seconds until an absolute deadline, for ``asyncio.wait_for``."""
    left = deadline - asyncio.get_running_loop().time()
    if left <= 0:
        raise asyncio.TimeoutError
    return left


class GatewayClientMixin:
    """Accept a client and prepare the relay only after the handshake succeeds."""

    async def handle(self, reader, writer):
        self.pool.stats['connections'] += 1
        task = asyncio.current_task()
        if self.shutting_down or (self.lan_active is not None and not self.lan_active()):
            _abort_writer(writer)
            return
        if len(self.tasks) >= self.max_clients:
            # A bounded number of client connections; the rest are told why.
            self.pool.stats['rejected'] += 1
            await self._reject_busy(reader, writer)
            return
        if task is not None:
            self.tasks.add(task)
            self.connections[task] = writer
        loop = asyncio.get_running_loop()
        # One absolute deadline for the whole handshake: the first byte, the
        # request line, the SOCKS5 negotiation and the upstream tunnel all have
        # to fit into it.  The relayed connection is not part
        # of the handshake and is governed by idle_timeout / max_session.
        deadline = loop.time() + self.handshake_timeout
        plan = None
        try:
            first = await asyncio.wait_for(reader.readexactly(1), _left(deadline))
            plan = await asyncio.wait_for(
                self.handle_socks5(reader, writer) if first == b'\x05'
                else self.handle_http(first, reader, writer), _left(deadline))
            if plan is not None:
                await self._relay_plan(reader, writer, plan)
        except (OSError, asyncio.TimeoutError, asyncio.IncompleteReadError, UpstreamError, ValueError):
            self.pool.stats['closed_deadline'] += 1
        finally:
            if plan is not None and len(plan) > 6 and plan[6] is not None:
                plan[6].abort()
            try:
                if self.shutting_down or (task is not None and task.cancelling()):
                    _abort_writer(writer)
                else:
                    await _close_client(writer, min(1.0, self.idle_timeout))
            finally:
                if task is not None:
                    self.connections.pop(task, None)
                    self.tasks.discard(task)

    async def _reject_busy(self, reader, writer):
        # Flush the 503, half-close, then discard a bounded prefix of any
        # unread request so closing on Windows does not emit TCP RST (10054).
        task = asyncio.current_task()
        if (self.shutting_down or (task is not None and task.cancelling())
                or len(self._rejecting) >= self.max_clients):
            _abort_writer(writer)
            return
        timeout = min(1.0, self.idle_timeout)
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        sent = False
        if task is not None:
            self._rejecting.add(task)
        try:
            with contextlib.suppress(OSError, RuntimeError, asyncio.TimeoutError):
                if not writer.is_closing():
                    writer.write(
                        b'HTTP/1.1 503 Service Unavailable\r\nConnection: close\r\nContent-Length: 0\r\n\r\n'
                    )
                    await asyncio.wait_for(writer.drain(), _left(deadline))
                    if not writer.is_closing():
                        if writer.can_write_eof():
                            writer.write_eof()
                        sent = True
            if sent:
                drain_deadline = min(deadline, loop.time() + min(0.25, self.idle_timeout))
                remaining = 65536
                with contextlib.suppress(OSError, RuntimeError, asyncio.TimeoutError):
                    while remaining > 0 and not self.shutting_down:
                        chunk = await asyncio.wait_for(
                            reader.read(min(8192, remaining)), _left(drain_deadline)
                        )
                        if not chunk:
                            break
                        remaining -= len(chunk)
        finally:
            try:
                if self.shutting_down or (task is not None and task.cancelling()):
                    _abort_writer(writer)
                else:
                    await _close_client(writer, timeout)
            finally:
                if task is not None:
                    self._rejecting.discard(task)

    def enter_asset_replay(self):
        """Freeze only an idle listener, atomically on its event loop.

        A handshake is already a client even before it owns a relay or
        starts a capture. Never acknowledge offline mode while one can
        still send data upstream.
        """
        cache = self._asset_cache
        if (self.shutting_down or self.tasks or self.streams or self._live
                or cache is None or not self.bind.local or self.bind.lan):
            return False
        return cache.enter_replay()

    async def _asset_cache_admit(self):
        """Listeners with private credentials can revalidate them off the event loop."""
        return True

    def _asset_cache_context(self, request, session, binding, writer):
        cache = self._asset_cache
        if cache is None or not cache.enabled or self.shutting_down:
            return None
        if not self.bind.local or self.bind.lan or not self.local_client(writer):
            return None
        if self.traffic_budget is not None and self.traffic_budget.exhausted:
            cache.invalidate()
            return None
        expires = getattr(self, 'expires', None)
        if expires is not None and expires < date.today():
            cache.invalidate()
            return None
        cfg = cache.config
        pinned = cfg.pinned_upstream
        with self.pool.lock:
            now_mono = time.monotonic()
            wall_now = time.time()
            if self.pool.matching(None, binding) != [pinned]:
                cache.invalidate()
                return None
            if not self.pool.allowed(pinned):
                cache.invalidate()
                return None
            if self.pool.resting.get(pinned, 0) > now_mono:
                return None
            matching = self.pool.matching(request, binding) if request else [pinned]
            if matching != [pinned]:
                return None
            if session:
                pinned_session = self.pool._session(session, now_mono)
                if pinned_session is not None and pinned_session != pinned:
                    return None
            row = self.pool.row_for(pinned)
            if row is None:
                cache.invalidate()
                return None
            valid_until = row.get('valid_until')
            if valid_until is not None and valid_until <= wall_now:
                cache.invalidate()
                return None
            row_country = (row.get('exit_country') or row.get('country') or '').upper()
            req_countries = tuple(str(c).upper() for c in (request.get('countries') or ())) if request else ()
            if cfg.exit_country:
                if row_country != cfg.exit_country:
                    return None
                if req_countries and cfg.exit_country not in req_countries:
                    return None
            elif req_countries and row_country and row_country not in req_countries:
                return None
            access = getattr(self, 'access', None)
            row_access_id = row.get('access_id') or (getattr(access, 'id', None) if access is not None else None) or ''
            if cfg.owner_id and row_access_id and row_access_id != cfg.owner_id:
                return None

            policy = getattr(self.pool, 'route_policy', None)
            policy_rules = tuple((str(p), a) for p, a in getattr(policy, 'rules', ())) if policy is not None else None
            blocklist = self._domain_blocklist
            blocklist_stamp = (
                (blocklist._blocklist.patterns(), blocklist._blocklist.exceptions())
                if blocklist is not None and hasattr(blocklist, '_blocklist')
                else (id(blocklist) if blocklist is not None else None)
            )
            media = self._media_filter
            media_stamp = media.domains if media is not None else None
            binding_stamp = (
                binding.pool_id,
                binding.generation,
                binding.profile_id,
                binding.profile_revision,
                tuple(sorted((k, tuple(v) if isinstance(v, list) else v) for k, v in binding.policy.items())),
            ) if binding is not None else None
            row_stamp = (
                row.get('proxy'),
                row_access_id,
                row.get('access_revision') or (getattr(access, 'access_revision', None) if access is not None else None),
                row.get('endpoint_id'),
                row_country,
            )
            scope_key = (
                cfg.owner_id,
                row_access_id,
                row.get('endpoint_id') or '',
                cfg.owner_session,
                cfg.exit_country or row_country,
                binding.pool_id if binding is not None else 'default',
                session or '',
            )
            policy_stamp = (
                self.pool.rows_stamp,
                self.pool.generation,
                self.pool.denylist.digest,
                row_stamp,
                binding_stamp,
                policy_rules,
                blocklist_stamp,
                media_stamp,
                bool(self.token),
                str(expires) if expires is not None else None,
            )
            return scope_key, policy_stamp

    async def _http_policy_refusal(self, writer, authority, fields, host, port, path, absolute):
        policy = getattr(self.pool, 'route_policy', None)
        default_port = 443 if path is None else 80
        if self._public_pool or policy is not None:
            try:
                target, header = route_policy.http_endpoints(authority, fields, host, port, default_port)
            except ValueError:
                if policy is None:
                    await self._refuse(writer, b'HTTP/1.1 400 Bad Request\r\n',
                                       tr('Проверьте адрес и Host.', 'Check the destination and Host.').encode())
                    return True
                # Preserve the group policy refusal for malformed requests.
                target = header = None
            # As in preview and SOCKS5, the built-in restriction takes priority.
            # In particular a numeric target must not hide a protected Host.
            if (self._public_pool and target is not None
                    and (route_policy.requires_personal_exit(target[0])
                         or header is not None and route_policy.requires_personal_exit(header[0]))):
                self._personal_only_refusals += 1
                await self._refuse(writer, b'HTTP/1.1 403 Forbidden\r\n',
                                   tr('Для этого сервиса нужен доверенный личный выход.',
                                      'Use a trusted personal exit for this service.').encode())
                return True
            if policy is not None and (target is None or not policy.allows_http(
                    authority, fields, host, port, default_port)):
                await self._refuse(writer, b'HTTP/1.1 403 Forbidden\r\n',
                                   tr('Адрес запрещён правилами группы.', 'Destination blocked by group policy.').encode())
                return True
            if self._public_pool and path is not None and header != target:
                fields[:] = [field for field in fields if field[0] != b'host']
                fields.append((b'host', b'Host: ' + authority.encode('ascii')))
        if self._domain_blocklist is not None and self._domain_blocklist.blocks_http(
                authority, fields, host, port, 443 if path is None else 80):
            await self._refuse(writer, b'HTTP/1.1 403 Forbidden\r\n',
                               tr('Домен запрещён локальным списком блокировки.',
                                  'Destination blocked by the local domain blocklist.').encode())
            return True
        if self._media_filter is not None and self._media_filter.blocks(host, absolute if path is not None else None):
            await self._refuse(writer, b'HTTP/1.1 403 Forbidden\r\n',
                               tr('Запрос отклонён для экономии трафика личного шлюза.',
                                  'Request blocked by the personal gateway traffic saver.').encode())
            return True
        return False

    def _refuse(self, writer, code, body):
        # handle() closes this writer after one request. A persistent HTTP/1.1
        # client must not lease it again while the FIN is still in flight.
        writer.write(code + b'Connection: close\r\nContent-Type: text/plain; charset=utf-8\r\n'
                     b'Content-Length: %d\r\n\r\n' % len(body) + body)
        return writer.drain()

    @staticmethod
    def _forward_payload(lease, method, absolute, path, version, fields, forward=True):
        """The request head for one exit. Its form and its login depend on that exit."""
        # A CONNECT already carried the login. Only an absolute-form
        # request is addressed to the proxy itself, never the origin.
        to_proxy = forward and lease.proxy.startswith(('http://', 'https://'))
        target = absolute if to_proxy else path
        kept = _forward_fields(fields, lease.credentials, lease.exchange)
        authorization = authorization_header(lease.credentials) if to_proxy else ''
        extra = [authorization.encode('ascii')] if authorization else []
        return b'\r\n'.join([b' '.join([method, target.encode('ascii'), version or b'HTTP/1.1']),
                             *kept, *extra, b'Connection: close']) + b'\r\n\r\n'

    def _direct_request_allowed(self, fields, *, mutate=False) -> bool:
        """Block DNS rebinding and browser-initiated cross-origin requests to direct endpoints."""
        hosts = [line.partition(b':')[2].strip() for name, line in fields if name == b'host']
        origins = [line.partition(b':')[2].strip() for name, line in fields if name == b'origin']
        sites = [line.partition(b':')[2].strip().lower() for name, line in fields if name == b'sec-fetch-site']
        if len(hosts) > 1 or len(origins) > 1 or len(sites) > 1:
            return False
        if origins:
            return False
        if sites and (mutate or sites[0] != b'none'):
            return False
        if hosts and self.bind.local and not _is_loopback_host_header(hosts[0], self.bind.listen_host):
            return False
        return True

    async def _rotate_request(self, fields, user, body_size, reader, writer):
        """``POST /rotate``: the client saw a refusal inside HTTPS and asks for another exit.

        The body is empty or ``{"host": "...", "session": "...", "close": true}``.
        The reply holds counts only, never an address.
        """
        if not self._direct_request_allowed(fields, mutate=True):
            # A web page can post here without reading the reply. It is not the owner.
            return await self._refuse(writer, b'HTTP/1.1 403 Forbidden\r\n', b'')
        try:
            if body_size is None or body_size > MAX_ROTATE_BODY:
                raise ValueError('body')
            raw = await reader.readexactly(body_size)
            wanted = json.loads(raw) if raw.strip() else {}
            if type(wanted) is not dict or wanted.keys() - {'host', 'session', 'close'}:
                raise ValueError('fields')
            host = wanted.get('host')
            session = wanted.get('session') or client_options(user.decode('utf-8', 'replace'))[1]
            if any(value is not None and type(value) is not str for value in (host, session)):
                raise ValueError('fields')
            if session is not None and not SESSION.fullmatch(session) or type(wanted.get('close', False)) is not bool:
                raise ValueError('fields')
            result = self.rotate(host, session, wanted.get('close', False))
        except (ValueError, RecursionError, UnblockError, asyncio.IncompleteReadError):
            return await self._refuse(writer, b'HTTP/1.1 400 Bad Request\r\n', b'')
        body = json.dumps(result).encode() + b'\n'
        writer.write(b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nCache-Control: no-store\r\n'
                     b'X-Content-Type-Options: nosniff\r\nCross-Origin-Resource-Policy: same-origin\r\n'
                     b'Content-Length: %d\r\nConnection: close\r\n\r\n' % len(body) + body)
        return await writer.drain()

    async def handle_http(self, first, reader, writer):
        head = first + await read_head(reader)
        peer = (writer.get_extra_info('peername') or (None,))[0]
        retry = self.auth_backoff.retry_after(peer)
        if retry:
            writer.write(b'HTTP/1.1 429 Too Many Requests\r\nRetry-After: %d\r\n'
                         b'Connection: close\r\nContent-Length: 0\r\n\r\n' % retry)
            return await writer.drain()
        lines = head[:-4].split(b'\r\n')
        headers = {}
        fields = []
        try:
            method, target, version = lines[0].split(b' ')
            if version not in (b'HTTP/1.0', b'HTTP/1.1') or re.search(rb'[\x00-\x1f\x7f]', lines[0]):
                raise ValueError('invalid request line')
            for line in lines[1:]:
                name, value = _http_field(line)
                # Routing must be final before we select an upstream. Check
                # every declaration and independently reject late Host fields.
                if name == b'trailer' and any(item.strip(b' \t').lower() == b'host' for item in value.split(b',')):
                    raise ValueError('invalid trailer')
                if name in BODY_HEADERS and name in headers:
                    raise ValueError('duplicate body framing')
                headers[name] = value
                fields.append((name, line))
            if b'transfer-encoding' in headers:
                if headers[b'transfer-encoding'].lower() != b'chunked' or b'content-length' in headers:
                    raise ValueError('ambiguous body framing')
                body_size = None
            else:
                length = headers.get(b'content-length', b'0')
                if not length.isdigit() or len(length) > 20:
                    raise ValueError('invalid body size')
                body_size = int(length)
        except ValueError:
            writer.write(b'HTTP/1.1 400 Bad Request\r\nConnection: close\r\nContent-Length: 0\r\n\r\n')
            return await writer.drain()
        metrics = method == b'GET' and target.split(b'?')[0] == b'/metrics'
        rotate = self.rotation is not None and method == b'POST' and target == b'/rotate'
        status = method == b'GET' and target.split(b'?')[0] in (b'/', b'/status')
        if (metrics or rotate or status) and b'proxy-authorization' not in headers:
            # Direct Prometheus scrapes and scripts use Basic HTTP authentication.
            headers[b'proxy-authorization'] = headers.get(b'authorization', b'')
        user, password = self.basic_credentials(headers)
        if not self._client_authenticated(user, password, writer):
            self.auth_backoff.failed(peer)
            writer.write(b'HTTP/1.1 407 Proxy Authentication Required\r\n'
                         b'Proxy-Authenticate: Basic realm="proxy-workbench"\r\nConnection: close\r\nContent-Length: 0\r\n\r\n')
            return await writer.drain()
        if metrics:
            if not self._direct_request_allowed(fields):
                return await self._refuse(writer, b'HTTP/1.1 403 Forbidden\r\n', b'')
            use_openmetrics = openmetrics_requested(headers.get(b'accept', b''))
            content_type = (b'application/openmetrics-text; version=1.0.0' if use_openmetrics
                            else b'text/plain; version=0.0.4')
            body = await asyncio.to_thread(self._traffic.prometheus, self.pool,
                                           openmetrics=use_openmetrics, refresh=True)
            writer.write(b'HTTP/1.1 200 OK\r\nContent-Type: %s; charset=utf-8\r\nVary: Accept\r\n'
                         b'Cache-Control: no-store\r\n'
                         b'X-Content-Type-Options: nosniff\r\nCross-Origin-Resource-Policy: same-origin\r\n'
                         b'Content-Length: %d\r\nConnection: close\r\n\r\n'
                         % (content_type, len(body)) + body)
            return await writer.drain()
        if rotate:
            return await self._rotate_request(fields, user, body_size, reader, writer)
        if status:
            if not self._direct_request_allowed(fields):
                return await self._refuse(writer, b'HTTP/1.1 403 Forbidden\r\n', b'')
            # Asked directly rather than as a proxy: show the pool state.
            state = await self.pool.asnapshot(0 if self._traffic.private else 20)
            if self.rotation is not None:
                state['rotation'] = self.rotation.snapshot()
            body = json.dumps(state, indent=1).encode() + b'\n'
            writer.write(b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nCache-Control: no-store\r\n'
                         b'X-Content-Type-Options: nosniff\r\nCross-Origin-Resource-Policy: same-origin\r\n'
                         b'Content-Length: %d\r\nConnection: close\r\n\r\n' % len(body) + body)
            return await writer.drain()
        try:
            request, session, pool_name = client_options(user.decode('utf-8', 'replace'))
            binding = self.pool.binding_for(pool_name)
            if method == b'CONNECT':
                host, port = split_target(target.decode('ascii'), 443)
                path = None
            else:
                url = target.decode('ascii')
                if not url.lower().startswith('http://'):
                    raise ValueError('absolute http:// URL expected')
                authority, separator, rest = url[7:].partition('/')
                if '?' in authority:
                    authority, _, query = authority.partition('?')
                    rest = '?' + query + separator + rest
                host, port = split_target(authority, 80)
                path = '/' + rest
                absolute = url
                if self._prefer_connect:
                    # Origin form leaves the Host header as the only authority
                    # visible inside the tunnel. Refuse missing or conflicting names.
                    destination, header = route_policy.http_endpoints(authority, fields, host, port, 80)
                    if header != destination:
                        raise ValueError('invalid tunnel host')
        except (ValueError, UnicodeError, KeyError):
            writer.write(b'HTTP/1.1 400 Bad Request\r\nConnection: close\r\nContent-Length: 0\r\n\r\n')
            return await writer.drain()
        authority_or_target = target.decode('ascii') if path is None else authority
        if await self._http_policy_refusal(
                writer, authority_or_target, fields, host, port, path, absolute if path is not None else None):
            return None
        cache = self._asset_cache
        cache_capture = None
        cache_stamp_getter = None
        if cache is not None and cache.enabled and path is not None:
            if not await self._asset_cache_admit():
                return await self._refuse(writer, b'HTTP/1.1 502 Bad Gateway\r\n',
                                          tr('Доступ закрыт.', 'Access unavailable.').encode())
            if await self._http_policy_refusal(
                    writer, authority_or_target, fields, host, port, path, absolute):
                return None
            ctx = self._asset_cache_context(request, session, binding, writer)
            if ctx is not None:
                scope_key, policy_stamp = ctx
                lookup = cache.begin_lookup(
                    method=method,
                    url=absolute,
                    authority=authority,
                    path=path,
                    host=host,
                    port=port,
                    version=version,
                    body_size=body_size,
                    fields=fields,
                    scope_key=scope_key,
                    policy_stamp=policy_stamp,
                )
                if lookup.action == 'hit':
                    writer.write(lookup.response)
                    await _drain_relay(writer, self.idle_timeout)
                    return None
                if lookup.action == 'wait':
                    entry = await cache.wait_for_inflight(lookup.inflight)
                    if not await self._asset_cache_admit():
                        return await self._refuse(writer, b'HTTP/1.1 502 Bad Gateway\r\n',
                                                  tr('Доступ закрыт.', 'Access unavailable.').encode())
                    if await self._http_policy_refusal(
                            writer, authority_or_target, fields, host, port, path, absolute):
                        return None
                    if entry is not None:
                        ctx_after = self._asset_cache_context(request, session, binding, writer)
                        if ctx_after is not None:
                            rendered = cache.render_coalesced_hit(entry, ctx_after[0], ctx_after[1])
                            if rendered is not None:
                                writer.write(rendered)
                                await _drain_relay(writer, self.idle_timeout)
                                return None
                elif lookup.action == 'leader':
                    cache_capture = lookup.capture
                    cache_stamp_getter = lambda: self._asset_cache_context(request, session, binding, writer)
        # A miss, an ineligible request (including CONNECT), and a lost
        # admission context all stop here. Never fall through to a tunnel.
        if cache is not None and cache.replay_only:
            return await self._refuse(writer, b'HTTP/1.1 504 Gateway Timeout\r\n',
                                      tr('Нет локальной копии.', 'No local copy.').encode())
        try:
            sticky = 'strict' if (session and binding.option('sticky') == 'strict') else None
            try:
                forward = path is not None and not self._prefer_connect
                attempt = self._begin_attempt(host, port, request=request, session=session, binding=binding,
                                              sticky=sticky, forward=forward, method=None if path is None else method,
                                              body_size=body_size, url=absolute if path is not None else None)
                lease, upstream = await self._connect_request(host, port, forward=forward,
                                                              http_tunnel=path is not None and not forward,
                                                              request=request, session=session, binding=binding,
                                                              sticky=sticky,
                                                              **({} if attempt is None else {'attempt': attempt}))
            except TrafficLimit:
                if cache_capture is not None:
                    cache_capture.abort()
                    cache_capture = None
                return await self._refuse(writer, b'HTTP/1.1 429 Too Many Requests\r\n',
                                          tr('Лимит трафика исчерпан.', 'Traffic limit reached.').encode())
            except UpstreamError as exc:
                if cache_capture is not None:
                    cache_capture.abort()
                    cache_capture = None
                if isinstance(exc, DestinationDenied):
                    return await self._refuse(writer, b'HTTP/1.1 403 Forbidden\r\n',
                                              tr('Адрес запрещён правилами группы.',
                                                 'Destination blocked by group policy.').encode())
                if isinstance(exc, RetryLater):
                    return await self._refuse(
                        writer, b'HTTP/1.1 429 Too Many Requests\r\nRetry-After: %d\r\n' % exc.seconds,
                        tr('Сайт попросил подождать. Свободных выходов для него сейчас нет.',
                           'The site asked to wait. No other exit is free for it now.').encode())
                body = tr('Нет рабочих прокси: запустите проверку.', 'No working proxies: run a check first.') \
                    if str(exc) == 'NO_PROXIES' else tr('Все выбранные прокси не ответили.',
                                                        'None of the tried proxies answered.')
                return await self._refuse(writer, b'HTTP/1.1 502 Bad Gateway\r\n', body.encode())
            # The slot is ours from here until the relay takes it.  Telling the
            # client "connection established" is still an await, and a shutdown, a
            # handshake deadline or a client that hangs up in exactly that window
            # must not leave the slot taken.
            try:
                if path is None:
                    writer.write(b'HTTP/1.1 200 Connection established\r\n\r\n')
                    await writer.drain()
                    return lease, upstream, b'', 'tunnel', 0, _relay_destination('connect', host, port, getattr(self.pool, 'route_policy', None))
                # Plain HTTP: one request per connection keeps rotation simple and
                # predictable.  The request is written once per exit, after the tunnel
                # is up.  Without a rotation policy there is only one exit.
                def payload_for(lease):
                    return self._forward_payload(lease, method, absolute, path, version, fields, forward)

                payload = payload_for(lease)
                if lease.attempt is not None:
                    lease.attempt.payload = payload_for
                dest = _relay_destination('http', host, port, getattr(self.pool, 'route_policy', None))
                if cache_capture is not None:
                    if lease.proxy != cache.config.pinned_upstream:
                        cache_capture.abort()
                        cache_capture = None
                    else:
                        return lease, upstream, payload, 'forward', body_size, dest, cache_capture, cache_stamp_getter
                return lease, upstream, payload, 'forward', body_size, dest
            except BaseException:
                self._discard(lease, upstream)
                raise
        except BaseException:
            if cache_capture is not None:
                cache_capture.abort()
            raise

    async def handle_socks5(self, reader, writer):
        methods = await reader.readexactly((await reader.readexactly(1))[0])
        peer = (writer.get_extra_info('peername') or (None,))[0]
        if ((self._asset_cache is not None and self._asset_cache.replay_only)
                or self.auth_backoff.retry_after(peer)):
            writer.write(b'\x05\xff')
            return await writer.drain()
        # User/password is mandatory on LAN. Elsewhere the user name can
        # also carry options when authentication is optional.
        wanted = 2 if (self.token and not (self.allow_local_without_auth and self.local_client(writer))) \
            or 2 in methods else 0
        if wanted not in methods:
            if wanted == 2:
                self.auth_backoff.failed(peer)
            writer.write(b'\x05\xff')
            return await writer.drain()
        writer.write(bytes([5, wanted]))
        await writer.drain()
        user = b''
        if wanted == 2:
            auth_version = await reader.readexactly(1)
            if self._traffic.private and self.token and auth_version != b'\x01':
                self.auth_backoff.failed(peer)
                writer.write(b'\x01\x01')
                return await writer.drain()
            user = await reader.readexactly((await reader.readexactly(1))[0])
            password = await reader.readexactly((await reader.readexactly(1))[0])
            granted = not self.auth_backoff.retry_after(peer) and self._client_authenticated(user, password, writer)
            if not granted:
                self.auth_backoff.failed(peer)
            writer.write(b'\x01\x00' if granted else b'\x01\x01')
            await writer.drain()
            if not granted:
                return
        version, command, _, kind = await reader.readexactly(4)
        policy = getattr(self.pool, 'route_policy', None)
        if kind == 1:
            host = ipaddress.IPv4Address(await reader.readexactly(4)).compressed
        elif kind == 4:
            host = ipaddress.IPv6Address(await reader.readexactly(16)).compressed
        elif kind == 3:
            domain = await reader.readexactly((await reader.readexactly(1))[0])
            if policy is None:
                try:
                    host = domain.decode('idna')
                except UnicodeError:
                    host = None
            else:
                # Match the same ASCII labels as HTTP and CONNECT. An invalid
                # IDNA name cannot become another destination on re-encoding.
                domain = domain.lower()
                try:
                    host = domain.decode('ascii') if domain.decode('idna').encode('idna') == domain else None
                except UnicodeError:
                    host = None
            if host is not None and (':' in host or not _valid_target_host(host)):
                host = None
        else:
            host = None
        port = struct.unpack('>H', await reader.readexactly(2))[0]
        if version != 5 or command != 1 or host is None:
            writer.write(b'\x05\x07\x00\x01' + bytes(6))
            return await writer.drain()
        if self._public_pool and route_policy.requires_personal_exit(host):
            self._personal_only_refusals += 1
            writer.write(b'\x05\x02\x00\x01' + bytes(6))
            return await writer.drain()
        if ((policy is not None and not policy.allows(host, port))
                or (self._domain_blocklist is not None and self._domain_blocklist.blocks(host))
                or (self._media_filter is not None and self._media_filter.blocks(host))):
            writer.write(b'\x05\x02\x00\x01' + bytes(6))
            return await writer.drain()
        try:
            request, session, pool_name = client_options(user.decode('utf-8', 'replace'))
            binding = self.pool.binding_for(pool_name)
            attempt = self._begin_attempt(host, port, request=request, session=session, binding=binding)
            lease, upstream = await self._connect_request(host, port, request=request, session=session,
                                                          binding=binding,
                                                          **({} if attempt is None else {'attempt': attempt}))
        except (TrafficLimit, DestinationDenied):
            writer.write(b'\x05\x02\x00\x01' + bytes(6))
            return await writer.drain()
        except (UpstreamError, ValueError, KeyError):
            writer.write(b'\x05\x01\x00\x01' + bytes(6))
            return await writer.drain()
        # Same rule as the HTTP path: the grant is an await, so a cancellation
        # or a client that hangs up while it is written must give the slot back
        # rather than leak it.
        try:
            writer.write(b'\x05\x00\x00\x01' + bytes(6))
            await writer.drain()
        except BaseException:
            self._discard(lease, upstream)
            raise
        return lease, upstream, b'', 'tunnel', 0, _relay_destination('socks5', host, port, policy)

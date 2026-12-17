"""Opt-in Kerberos for one TLS proxy on the personal PAC CONNECT port."""
from __future__ import annotations

import asyncio
import base64
import ipaddress
import json
import os
from pathlib import Path
import re
import ssl
import threading

from . import corporate_bundle, corporate_pac as pac, corporate_pac_policy, corporate_pac_sspi as sspi
from . import gateway, group_plan, personal, personal_check, personal_gateway, proxytool, tls
from .corporate_pac_gateway import PACGrant


class _WindowsGrant(PACGrant):
    """The logged-in identity is used per handshake. No file-vault access."""

    def __init__(self, args, proxy):
        self._configure(args, threading.Event(), proxy, args.pac, args.confirm_sha256)
        self.ended = asyncio.Event()
        if self.hosts == self.direct:
            raise pac.CorporatePACError('proxy_route_required')

    def verify_sync(self, access, vault):
        return (not self.revoked and not self.stop.is_set() and self.time_remaining() > 0
                and self._verify_policy())

    def revoke(self):
        super().revoke()
        self.ended.set()


async def _challenge(reader):
    """Reuse the verified socket only for one unambiguous, framed 407."""
    lines = (await gateway.read_head(reader))[:-4].split(b'\r\n')
    fields = {}
    if not re.fullmatch(rb'HTTP/1\.1 407 [ -~]*', lines[0]):
        raise gateway.ProxyRejected('CONNECT_REFUSED')
    for line in lines[1:]:
        name, value = gateway._http_field(line)
        if name in (b'transfer-encoding', b'upgrade', b'trailer'):
            raise gateway.ProxyRejected('CONNECT_REFUSED')
        if name in (b'connection', b'proxy-connection') and value.lower() != b'keep-alive':
            raise gateway.ProxyRejected('CONNECT_REFUSED')
        fields.setdefault(name, []).append(value.lower())
    sizes = fields.get(b'content-length', [])
    if (fields.get(b'proxy-authenticate') != [b'negotiate'] or len(sizes) != 1
            or not re.fullmatch(rb'[0-9]{1,5}', sizes[0]) or int(sizes[0]) > 16384):
        raise gateway.ProxyRejected('CONNECT_REFUSED')
    await gateway.read_exactly(reader, int(sizes[0]))


class _WindowsSlots(personal_gateway._ProviderSlots):
    def set_limit(self, limit):
        # A Desktop vault refresh must never relax this independent port's cap.
        super().set_limit(4 if limit is None else min(4, limit))


class _WindowsGateway(personal_gateway._PrivateGateway):
    def __init__(self, data, endpoint, guard, dll, context):
        super().__init__(data, gateway.Bind(port=0), endpoint, None, None, None,
                         _WindowsSlots('', 4), grant_guard=guard,
                         client_token=gateway.new_gateway_token())
        self.dll = dll
        self.ssl_context = context

    async def _authorize(self):
        if not await self._check_grant(fresh=True) or not self._grant_guard.active:
            raise gateway.UpstreamError('NO_PROXIES')

    async def _tunnel(self, proxy, host, port, forward):
        grant = self._grant_guard
        if (self.pool.route_policy is not grant or not grant.active or proxy != grant.proxy
                or proxy != self.endpoint.canonical or host not in grant.hosts or port != 443 or forward):
            raise gateway.UpstreamError('NO_PROXIES')
        if host in grant.direct:
            return await super()._tunnel(proxy, host, port, forward)

        address = str(ipaddress.ip_address(await personal_check.resolve_address(self.endpoint)))
        numeric = f'[{address}]' if ':' in address else address
        if self.pool.denylist.match(f'https://{numeric}:{self.endpoint.port}'):
            raise gateway.UpstreamError('NO_PROXIES')
        await self._authorize()
        reader, writer = await asyncio.open_connection(
            address, self.endpoint.port, ssl=self.ssl_context, server_hostname=self.endpoint.host,
            limit=gateway.MAX_HEAD)
        try:
            await self._authorize()
            request = f'CONNECT {host}:443 HTTP/1.1\r\nHost: {host}:443\r\n'.encode('ascii')
            writer.write(request + b'\r\n')
            await writer.drain()
            await _challenge(reader)
            await self._authorize()
            try:
                token = await asyncio.to_thread(sspi.initial_token, self.dll, 'HTTP/' + self.endpoint.host)
            except Exception:
                raise gateway.ProxyRejected('KERBEROS_FAILED') from None
            await self._authorize()
            writer.write(request + b'Proxy-Authorization: Negotiate ' + base64.b64encode(token) + b'\r\n\r\n')
            del token
            await writer.drain()
            head = await gateway.read_head(reader)
            if not re.match(rb'HTTP/1\.[01] 200 [ -~]*\r\n', head):
                raise gateway.ProxyRejected('CONNECT_REFUSED')
            await self._authorize()
            # No client headers in the proxy handshake, no credentials on the relay lease.
            return (reader, writer), None
        except BaseException:
            writer.close()
            raise


async def listen(data, endpoint, guard):
    """Bind the same authenticated loopback gateway for CLI and Desktop."""
    rules = proxytool.load_local_denylist(data)
    if (rules.error or rules.invalid or rules.match(guard.proxy)
            or any(rules.match(f'https://{name}:443') for name in guard.direct)):
        raise pac.CorporatePACError('blocked')
    if guard._rules is None:
        guard.bind_rules(data, rules)
    elif guard._rules != (data, rules.digest):
        raise pac.CorporatePACError('pac_changed')
    try:
        dll = sspi.load()
    except (OSError, AttributeError):
        raise pac.CorporatePACError('windows_sspi_required') from None
    if os.environ.get('SSLKEYLOGFILE'):
        raise pac.CorporatePACError('proxy_tls_required')
    context = tls.default_context()
    if context.verify_mode != ssl.CERT_REQUIRED or not context.check_hostname or context.keylog_filename:
        raise pac.CorporatePACError('proxy_tls_required')
    service = _WindowsGateway(data, endpoint, guard, dll, context)
    if service.pool.denylist.digest != rules.digest:
        raise pac.CorporatePACError('blocked')

    def protocol():
        return asyncio.StreamReaderProtocol(personal_gateway._ClientReader(limit=gateway.MAX_HEAD), service.handle)

    server = await asyncio.get_running_loop().create_server(protocol, '127.0.0.1', 0, reuse_address=False)
    try:
        server.gateway = service
        service.start_grant_monitor(server)
        if not await service._check_grant(fresh=True):
            raise pac.CorporatePACError('pac_changed')
        return server
    except BaseException:
        server.close()
        await service.shutdown()
        await server.wait_closed()
        raise


async def _run(args, data, endpoint):
    guard = _WindowsGrant(args, endpoint.canonical)
    server = await listen(data, endpoint, guard)
    service = server.gateway
    try:
        guard.active = True
        port = server.sockets[0].getsockname()[1]
        print(json.dumps(dict(address=f'http://127.0.0.1:{port}', local_user='workbench',
                              local_key=service.token, seconds=args.seconds)), flush=True)
        await guard.ended.wait()
        if guard.changed or guard.time_remaining() > 0:
            raise pac.CorporatePACError('pac_changed')
    finally:
        guard.stop.set()
        server.close()
        await service.shutdown()
        await server.wait_closed()


def approved_endpoint(address, spn):
    try:
        proxy = corporate_pac_policy.approved_proxy(address)
        endpoint = personal.parse_entry(proxy).endpoint
    except (ValueError, personal.PersonalError):
        raise pac.CorporatePACError('invalid_approved_proxy') from None
    if (proxy != address or endpoint.canonical != proxy or endpoint.scheme != 'https'
            or not endpoint.is_hostname or spn != 'HTTP/' + endpoint.host):
        raise pac.CorporatePACError('kerberos_proxy_mismatch')
    return endpoint


def profile(path):
    try:
        folder = corporate_bundle.local_path(path)
        if not Path(path).is_absolute() or not corporate_bundle._real_directory(folder.lstat()):
            raise ValueError
        return group_plan._check_folder(folder)
    except (OSError, ValueError):
        raise pac.CorporatePACError('invalid_data') from None


def serve(args):
    endpoint = approved_endpoint(args.approved_proxy[0], args.confirm_kerberos_spn)
    data = profile(args.serve_kerberos)
    args.seconds = args.seconds or 300
    try:
        asyncio.run(_run(args, data, endpoint))
    except KeyboardInterrupt:
        return 0
    except OSError:
        raise pac.CorporatePACError('listener_unavailable') from None
    return 0

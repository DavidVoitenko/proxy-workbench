"""Opt-in Kerberos for one TLS proxy on the personal PAC CONNECT port."""
from __future__ import annotations

import asyncio
import base64
import ipaddress
import json
import os
from pathlib import Path
from urllib.parse import urlsplit
import re
import ssl
import threading

from proxy_workbench.base import local_files as corporate_bundle
from . import pac, pac_policy as corporate_pac_policy, pac_sspi as sspi
from proxy_workbench.gateway import server as gateway, group_plan
from proxy_workbench.proxies.own import desk as personal, check as personal_check, gateway as personal_gateway
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.base import tls
from .pac_gateway import PACGrant


class KerberosGrant(PACGrant):
    """The logged-in identity is used per handshake. No file-vault access."""

    def __init__(self, args, proxy):
        self._configure(args, threading.Event(), proxy, args.pac, args.confirm_sha256)
        self.ended = asyncio.Event()
        self.use_gssapi = getattr(args, 'kerberos_gssapi', False)
        whole = self._gateway_snapshot is not None
        if whole and urlsplit(proxy).hostname in self.hosts:
            raise pac.CorporatePACError('kerberos_proxy_mismatch')
        self.require_mutual = whole or self.use_gssapi or getattr(args, 'require_kerberos_mutual', False)
        if self.hosts == self.direct:
            raise pac.CorporatePACError('proxy_route_required')

    def verify_sync(self, access, vault):
        return (not self.revoked and not self.stop.is_set() and self.time_remaining() > 0
                and self._verify_policy())

    def revoke(self):
        super().revoke()
        self.ended.set()


async def _response(reader, *, first=False):
    """Only a framed 407 may precede another CONNECT on this socket."""
    lines = (await gateway.read_head(reader))[:-4].split(b'\r\n')
    success = bool(re.fullmatch(rb'HTTP/1\.[01] 200 [ -~]*', lines[0]))
    if (success and first) or (not success and not re.fullmatch(rb'HTTP/1\.1 407 [ -~]*', lines[0])):
        raise gateway.ProxyRejected('CONNECT_REFUSED')
    fields = {}
    for line in lines[1:]:
        name, value = gateway._http_field(line)
        if name in (b'transfer-encoding', b'upgrade', b'trailer', b'location', b'www-authenticate'):
            raise gateway.ProxyRejected('CONNECT_REFUSED')
        if name in (b'connection', b'proxy-connection') and value.lower() != b'keep-alive':
            raise gateway.ProxyRejected('CONNECT_REFUSED')
        fields.setdefault(name, []).append(value)
    sizes = fields.get(b'content-length', [])
    offers = fields.get(b'proxy-authenticate', [])
    if success:
        if sizes and sizes != [b'0']:
            raise gateway.ProxyRejected('CONNECT_REFUSED')
        if not offers:
            return True, None
    elif (len(sizes) != 1 or not re.fullmatch(rb'[0-9]{1,5}', sizes[0]) or int(sizes[0]) > 16384):
        raise gateway.ProxyRejected('CONNECT_REFUSED')

    if len(offers) != 1:
        raise gateway.ProxyRejected('CONNECT_REFUSED')
    scheme, _, encoded = offers[0].partition(b' ')
    if scheme.lower() != b'negotiate' or first != (not encoded):
        raise gateway.ProxyRejected('CONNECT_REFUSED')
    token = None
    if encoded:
        token = base64.b64decode(encoded, validate=True)
        if (len(token) > sspi.MAX_TOKEN or base64.b64encode(token) != encoded
                or b'NTLMSSP\0' in token):
            raise gateway.ProxyRejected('CONNECT_REFUSED')
    if not success:
        await gateway.read_exactly(reader, int(sizes[0]))
    return success, token


class _KerberosSlots(personal_gateway._ProviderSlots):
    def set_limit(self, limit):
        # A Desktop vault refresh must never relax this independent port's cap.
        super().set_limit(4 if limit is None else min(4, limit))


class _KerberosGateway(personal_gateway._PrivateGateway):
    def __init__(self, data, endpoint, guard, provider, dll, context):
        super().__init__(data, gateway.Bind(port=0), endpoint, None, None, None,
                         _KerberosSlots('', 4), grant_guard=guard,
                         client_token=gateway.new_gateway_token())
        self.provider = provider
        self.dll = dll
        self.ssl_context = context
        self.require_mutual = guard.require_mutual
        self.mutual_counts = (0, 0)

    async def _authorize(self):
        if (not await self._check_grant(fresh=True) or not self._grant_guard.active
                or self.require_mutual is not self._grant_guard.require_mutual):
            raise gateway.UpstreamError('NO_PROXIES')

    def _refuse(self, writer, code, body):
        client = self._client.get(None)
        if (self.require_mutual and code.startswith(b'HTTP/1.1 502 ')
                and client and client.setup_failure == 'connection'):
            body = b'kerberos_mutual_not_verified'
        return super()._refuse(writer, code, body)

    async def _negotiate(self, reader, writer, request):
        writer.write(request + b'\r\n')
        await writer.drain()
        await _response(reader, first=True)
        context = self.provider.KerberosContext(
            self.dll, 'HTTP/' + self.endpoint.host, mutual=self.require_mutual)
        try:
            success, incoming = False, None
            sent = 0
            while True:
                await self._authorize()
                try:
                    token = await asyncio.to_thread(context.step, incoming)
                except Exception:
                    raise gateway.ProxyRejected('KERBEROS_FAILED') from None
                if success:
                    # A 200 already switched protocols. Never write another token into the tunnel.
                    if not context.complete or token:
                        raise gateway.ProxyRejected('KERBEROS_FAILED')
                    return
                if not token:
                    raise gateway.ProxyRejected('KERBEROS_FAILED')
                await self._authorize()
                writer.write(request + b'Proxy-Authorization: Negotiate ' + base64.b64encode(token) + b'\r\n\r\n')
                del token
                sent += 1
                await writer.drain()
                success, incoming = await _response(reader)
                if context.complete:
                    if not success or incoming is not None:
                        raise gateway.ProxyRejected('CONNECT_REFUSED')
                    return
                if incoming is None or (not success and sent >= 3):
                    raise gateway.ProxyRejected('KERBEROS_FAILED')
        finally:
            await asyncio.shield(asyncio.to_thread(context.close))

    async def _tunnel(self, proxy, host, port, forward):
        grant = self._grant_guard
        if (self.pool.route_policy is not grant or not grant.active or self.require_mutual is not grant.require_mutual
                or proxy != grant.proxy
                or proxy != self.endpoint.canonical or not grant.allows_name(host) or port != 443 or forward
                or self.pool.denylist.match(f'https://{host}:443')):
            raise gateway.UpstreamError('NO_PROXIES')
        if host in grant.direct:
            return await super()._tunnel(proxy, host, port, forward)

        # Publish one snapshot from the listener loop, never a host or token.
        # Count only proxied setups, including TLS failures and timeouts.
        verified = False
        try:
            result = await self._proxy_tunnel(host)
            verified = True
            return result
        finally:
            if self.require_mutual:
                passed, failed = self.mutual_counts
                self.mutual_counts = (passed + 1, failed) if verified else (passed, failed + 1)

    async def _proxy_tunnel(self, host):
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
            try:
                await self._negotiate(reader, writer, request)
            except ValueError:
                raise gateway.ProxyRejected('CONNECT_REFUSED') from None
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
    if guard.use_gssapi:
        from . import pac_gssapi as provider
    else:
        provider = sspi
    try:
        dll = provider.load()
    except (OSError, AttributeError, ValueError):
        code = 'mit_gssapi_required' if guard.use_gssapi else 'windows_sspi_required'
        raise pac.CorporatePACError(code) from None
    if guard.use_gssapi:
        try:
            dll.cache = provider.cache_name()
        except OSError:
            raise pac.CorporatePACError('kerberos_cache_required') from None
    if os.environ.get('SSLKEYLOGFILE'):
        raise pac.CorporatePACError('proxy_tls_required')
    context = tls.default_context()
    if context.verify_mode != ssl.CERT_REQUIRED or not context.check_hostname or context.keylog_filename:
        raise pac.CorporatePACError('proxy_tls_required')
    service = _KerberosGateway(data, endpoint, guard, provider, dll, context)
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
    guard = KerberosGrant(args, endpoint.canonical)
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

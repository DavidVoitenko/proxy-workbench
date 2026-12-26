"""Cloudflare WARP as a WireGuard or AmneziaWG node.

Registration uses the API of the 1.1.1.1 application. It has no public contract,
so the address, headers and fields follow wgcf v2.3.1 (github.com/ViRb3/wgcf,
cloudflare/api.go and openapi-spec.yml). Nothing is sent before the caller passes
the person's own acceptance of Cloudflare's terms. This project is not affiliated
with Cloudflare.

Networks that block WARP usually drop the WireGuard handshake or some of its
addresses. `find_endpoints` looks for an address that answers a real handshake of
this account, at a limited pace and only inside the ranges Cloudflare uses for WARP.
A completed handshake does not prove that traffic passes: check the node itself too.
"""
from __future__ import annotations

import asyncio
import base64
from contextlib import suppress
from contextvars import ContextVar
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import hashlib
import hmac
import ipaddress
import json
import logging
from pathlib import Path
import re
import secrets
import ssl
import struct
import time

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
import httpx

from proxy_workbench.base import tls
from ..nodes.model import Node, UnblockError, host as _valid_host, port as _valid_port


TERMS_URL = 'https://www.cloudflare.com/application/terms/'
API = 'https://api.cloudflareclient.com/v0a5641'
HEADERS = {'User-Agent': '1.1.1.1/6.38.9-5641 (Android 16.0.0)', 'CF-Client-Version': 'a-6.38.9-5641'}

#: Default port first. Cloudflare One documentation, "WARP ingress IP", and wgcf's `Endpoint.ports`.
PORTS = (2408, 500, 1701, 4500)
#: Undocumented ports that answered users of bepass-org/warp-plus (warp/endpoint.go).
EXTRA_PORTS = (854, 859, 864, 878, 880, 890, 891, 894, 903, 908, 928, 934, 939, 942, 943, 945, 946, 955, 968,
               987, 988, 1002, 1010, 1014, 1018, 1070, 1074, 1180, 1387, 1843, 2371, 2506, 3138, 3476, 3581,
               3854, 4177, 4198, 4233, 5279, 5956, 7103, 7152, 7156, 7281, 7559, 8319, 8742, 8854, 8886)
#: Consumer WARP, then Cloudflare One over WireGuard. IPv6 addresses carry the IPv4 one in the last
#: 32 bits: engage.cloudflareclient.com is 162.159.192.1 and 2606:4700:d0::a29f:c001.
NETWORKS = (('162.159.192.0', '2606:4700:d0::'), ('162.159.193.0', '2606:4700:100::'))
DNS = ('1.1.1.1', '1.0.0.1')

MAX_PROBES = 256
MAX_RATE = 20.0                 # WireGuard servers ignore initiations of one peer closer than 20 ms
_MAX_REPLY = 1024 * 1024
_MAX_PACKET = 1280
_PLAIN = {'s1': 0, 's2': 0, 's3': 0, 's4': 0, 'h1': 1, 'h2': 2, 'h3': 3, 'h4': 4}

_SAFE_ID = re.compile(r'[A-Za-z0-9._-]{1,128}')
_SAFE_TOKEN = re.compile(r'[\x21-\x7e]{1,1024}')


# Account ------------------------------------------------------------------------------------------

def _key(value):
    """32 raw bytes of a WireGuard key."""
    try:
        raw = base64.b64decode(value, validate=True)
    except (TypeError, ValueError):
        raw = b''
    if len(raw) != 32:
        raise UnblockError('invalid_credentials')
    return raw


def _text(raw):
    return base64.b64encode(raw).decode('ascii')


@dataclass(frozen=True)
class Endpoint:
    """A WARP address. `latency` is the handshake time in seconds when it was measured."""

    host: str
    port: int = PORTS[0]
    latency: float | None = field(default=None, compare=False)

    @classmethod
    def parse(cls, value):
        """`host`, `host:port`, `[v6]:port`, `(host, port)` or an Endpoint."""
        if isinstance(value, cls):
            return value
        if type(value) is tuple and len(value) == 2:
            return cls(_valid_host(value[0]), _valid_port(value[1]))
        if type(value) is not str:
            raise UnblockError('invalid_server')
        name, number = value.strip(), PORTS[0]
        if name.startswith('['):
            name, bracket, number = name.partition(']')
            if not bracket or number and not number.startswith(':'):
                raise UnblockError('invalid_server')
            number = number[1:] or PORTS[0]
        elif name.count(':') == 1:
            name, _, number = name.partition(':')
        return cls(_valid_host(name), _valid_port(number))

    def __str__(self):
        return f'[{self.host}]:{self.port}' if ':' in self.host else f'{self.host}:{self.port}'


@dataclass(frozen=True)
class Account:
    """One registered device. Keep it private: whoever has it can use and delete the registration."""

    device_id: str = field(repr=False)
    token: str = field(repr=False)
    private_key: str = field(repr=False)
    peer_key: str = field(repr=False)
    ipv4: str = field(repr=False)
    ipv6: str = field(repr=False)
    reserved: tuple = field(default=(0, 0, 0), repr=False)
    servers: tuple = ()
    ports: tuple = PORTS
    kind: str = 'free'
    license: str = field(default='', repr=False)
    accepted: str = ''                       # when the person accepted the terms
    via_server: bool = False                 # registered through a server instead of directly

    def __post_init__(self):
        if type(self.via_server) is not bool:
            raise UnblockError('warp_invalid_account')
        text = (self.device_id, self.token, self.private_key, self.peer_key, self.ipv4, self.ipv6,
                self.kind, self.license, self.accepted)
        if any(type(value) is not str for value in text):
            raise UnblockError('warp_invalid_account')
        try:
            _key(self.private_key), _key(self.peer_key)
            ipaddress.IPv4Address(self.ipv4)
            if self.ipv6:
                ipaddress.IPv6Address(self.ipv6)
            servers = tuple(_valid_host(server) for server in self.servers)
            ports = tuple(_valid_port(number) for number in self.ports)
            reserved = tuple(bytes(self.reserved))
        except (ValueError, TypeError, UnblockError):
            raise UnblockError('warp_invalid_account') from None
        if (len(reserved) != 3 or not ports or len(servers) > 8 or len(ports) > 64
                or not _SAFE_ID.fullmatch(self.device_id) or not _SAFE_TOKEN.fullmatch(self.token)
                or max(map(len, (self.kind, self.license, self.accepted))) > 128):
            raise UnblockError('warp_invalid_account')
        for name, value in (('servers', servers), ('ports', ports), ('reserved', reserved)):
            object.__setattr__(self, name, value)

    @property
    def endpoint(self):
        """The address Cloudflare assigned at registration."""
        return Endpoint(self.servers[0] if self.servers else 'engage.cloudflareclient.com', self.ports[0])

    def public(self):
        """Safe for the interface and reports."""
        return dict(kind=self.kind, accepted=self.accepted, endpoint=str(self.endpoint), ports=list(self.ports),
                    via_server=self.via_server)


def save(account, path):
    """Replace the account file atomically. Only the owner can read it."""
    from proxy_workbench.base import vault as os_vault
    from proxy_workbench.vpn.ssh.port_saved import write_private
    from proxy_workbench.vpn.exits import VpnError
    path = Path(path)
    try:
        os_vault.ensure_private_dir(path.parent, 0o700)
        pv = os_vault.ProfileVault(path.parent.parent)
        if pv.is_enabled():
            raw = json.dumps(dict(asdict(account), version=1), sort_keys=True).encode('utf-8')
            sealed = pv.seal_bytes(raw, item=path.stem)
            os_vault.atomic_write_private(path, sealed, dir_mode=0o700, file_mode=0o600)
        else:
            write_private(path, dict(asdict(account), version=1))
    except os_vault.VaultKeyLostError:
        raise UnblockError('vault_key_lost') from None
    except os_vault.VaultError:
        raise UnblockError('vault_locked') from None
    except (OSError, VpnError):
        raise UnblockError('warp_storage') from None


ACCOUNT_FILES = ('warp.json', 'warp2.json')


def account_paths(folder):
    """Both WARP account file slots in `folder`."""
    base = Path(folder)
    return tuple(base / name for name in ACCOUNT_FILES)


def load_accounts(folder):
    """Existing valid `(path, Account)` pairs in slot order."""
    found = []
    for path in account_paths(folder):
        with suppress(UnblockError):
            account = load(path)
            if account is not None:
                found.append((path, account))
    return found


def pick_account(folder, *, exclude_key=None):
    """`(account_or_None, target_path)` avoiding `exclude_key` when a tunnel is running.

    Without `exclude_key` the first existing account is returned (preferring `warp.json`),
    or `(None, folder / 'warp.json')` when none exists.
    """
    paths = account_paths(folder)
    accounts = load_accounts(folder)
    if exclude_key is None:
        return (accounts[0][1], accounts[0][0]) if accounts else (None, paths[0])
    for path, account in accounts:
        if account.private_key != exclude_key:
            return account, path
    used = {path for path, _ in accounts}
    for path in paths:
        if path not in used:
            return None, path
    return None, paths[1]


def delete_accounts(folder):
    """Remove all WARP account files in `folder` and return how many were removed.

    An antivirus program can hold a file of Windows for a moment. The keys must not stay there because of it.
    """
    from proxy_workbench.proxies.checks.engine import retry_file_access
    removed = 0
    for path in account_paths(folder):
        try:
            retry_file_access(path.unlink)
            removed += 1
        except FileNotFoundError:
            pass
    return removed


def load(path):
    """The saved account, or None when there is no file."""
    import os
    from proxy_workbench.base import vault as os_vault
    from proxy_workbench.vpn.ssh.port_saved import read_private
    from proxy_workbench.vpn.exits import VpnError
    target = Path(path)
    try:
        try:
            fd = os.open(target, os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0))
            with os.fdopen(fd, 'rb') as stream:
                raw = stream.read(os_vault.MAX_HEADER_BYTES + 65536)
        except FileNotFoundError:
            return None
        if os_vault.is_sealed(raw):
            try:
                plain = os_vault.ProfileVault(target.parent.parent).unseal_bytes(raw, item=target.stem)
            except os_vault.VaultKeyLostError:
                raise UnblockError('vault_key_lost') from None
            except (os_vault.VaultLockedError, os_vault.VaultUnavailableError):
                raise UnblockError('vault_locked') from None
            except os_vault.VaultCorruptError:
                raise UnblockError('warp_invalid_account') from None
            row = json.loads(plain)
            if type(row) is not dict:
                raise UnblockError('warp_invalid_account')
        else:
            row = read_private(target)
        if row is None:
            return None
        if row.pop('version', None) != 1:
            raise UnblockError('warp_invalid_account')
        return Account(**row)
    except UnblockError:
        raise
    except (OSError, ValueError, TypeError, VpnError):
        raise UnblockError('warp_invalid_account') from None


# Registration -------------------------------------------------------------------------------------

# httpx writes every address to its log at INFO level, and here the address holds the device
# identifier. httpcore writes the account of a SOCKS proxy at DEBUG.
_quiet = ContextVar('proxy_workbench_warp_fetch', default=False)


def _loggable(record):
    return not _quiet.get()


for _name in ('httpx', *(f'httpcore.{part}' for part in ('connection', 'http11', 'proxy', 'socks'))):
    logging.getLogger(_name).addFilter(_loggable)       # a filter does not apply to child loggers


async def http_fetch(method, url, headers, content=None, *, proxy=None, timeout=20.0):
    """`(status, body)` over TLS 1.2 and HTTP/1.1, the combination the API expects.

    The API is often blocked together with WARP. Bind a working local proxy with
    `functools.partial(http_fetch, proxy='socks5://127.0.0.1:1080')`.
    """
    context = tls.default_context()
    context.maximum_version = ssl.TLSVersion.TLSv1_2
    try:
        client = httpx.AsyncClient(verify=context, proxy=proxy, timeout=timeout, trust_env=False)
    except (ValueError, httpx.InvalidURL):
        raise UnblockError('invalid_proxy') from None
    quiet = _quiet.set(True)
    try:
        async with client:
            client.headers.clear()
            async with client.stream(method, url, headers=headers, content=content) as response:
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body += chunk
                    if len(body) > _MAX_REPLY:
                        raise UnblockError('warp_invalid_response')
                return response.status_code, bytes(body)
    finally:
        _quiet.reset(quiet)


async def _call(fetch, method, path, *, token=None, body=None):
    headers, content = dict(HEADERS), None
    if token is not None:
        headers['Authorization'] = 'Bearer ' + token
    if body is not None:
        headers['Content-Type'] = 'application/json; charset=UTF-8'
        content = json.dumps(body, separators=(',', ':')).encode()
    try:
        status, raw = await (fetch or http_fetch)(method, API + path, headers, content)
    except (httpx.HTTPError, OSError):
        raise UnblockError('warp_unreachable') from None        # the address holds the device identifier
    if not 200 <= status < 300:
        code = {401: 'warp_account_gone', 404: 'warp_account_gone', 429: 'warp_rate_limited'}.get(status)
        raise UnblockError(code or ('warp_unavailable' if status >= 500 else 'warp_rejected'), status)
    if status == 204 or not raw:
        return {}
    try:
        reply = json.loads(raw)
        # Some methods of the same API wrap the object: {"result": {...}, "success": true}.
        reply = reply['result'] if type(reply.get('result')) is dict else reply
    except (ValueError, AttributeError, RecursionError):
        raise UnblockError('warp_invalid_response') from None
    return reply


def _account(reply, token, private_key, accepted):
    """Read `config` of a registration. The interface address may carry a prefix length."""
    try:
        config = reply['config']
        addresses, peer = config['interface']['addresses'], config['peers'][0]
        target = peer['endpoint']
        servers = [Endpoint.parse(target[family].removesuffix(':0')).host
                   for family in ('v4', 'v6') if target.get(family)]
        about = reply.get('account') or {}
        return Account(
            device_id=reply['id'], token=token, private_key=private_key, peer_key=peer['public_key'],
            ipv4=addresses['v4'].partition('/')[0], ipv6=(addresses.get('v6') or '').partition('/')[0],
            reserved=tuple(base64.b64decode(config['client_id'], validate=True)), servers=tuple(servers),
            ports=tuple(target.get('ports') or PORTS), kind=about.get('account_type') or 'free',
            license=about.get('license') or '', accepted=accepted)
    except (KeyError, IndexError, TypeError, ValueError, AttributeError, UnblockError):
        raise UnblockError('warp_invalid_response') from None


async def register(fetch=None, *, accept_terms=False, private_key=None, model='PC', locale='en_US'):
    """Create a free device registration and return its Account.

    `accept_terms=True` records that the person read and accepted `TERMS_URL`; the
    acceptance time is sent to Cloudflare. `fetch(method, url, headers, content)`
    returns `(status, body)` and defaults to `http_fetch`.
    """
    if accept_terms is not True:
        raise UnblockError('terms_required', TERMS_URL)
    private = (X25519PrivateKey.from_private_bytes(_key(private_key)) if private_key is not None
               else X25519PrivateKey.generate())
    accepted = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
    reply = await _call(fetch, 'POST', '/reg', body={
        'fcm_token': '', 'install_id': '', 'key': _text(private.public_key().public_bytes_raw()),
        'locale': locale, 'model': model, 'tos': accepted, 'serial_number': '', 'os_version': '16.0.0',
        'key_type': 'curve25519', 'tunnel_type': 'wireguard'})
    token, device = reply.get('token'), reply.get('id')
    if (type(token) is not str or type(device) is not str or not _SAFE_TOKEN.fullmatch(token)
            or not _SAFE_ID.fullmatch(device)):
        raise UnblockError('warp_invalid_response')
    try:
        if not reply.get('config'):
            reply = await _call(fetch, 'GET', '/reg/' + device, token=token)
        return _account(reply, token, _text(private.private_bytes_raw()), accepted)
    except UnblockError:
        # The person never gets this registration, so nobody could delete it later.
        with suppress(UnblockError):
            await _call(fetch, 'DELETE', '/reg/' + device, token=token)
        raise


async def refresh(account, fetch=None):
    """Read the assigned addresses again. The keys and the acceptance time stay."""
    reply = await _call(fetch, 'GET', '/reg/' + account.device_id, token=account.token)
    return _account(reply, account.token, account.private_key, account.accepted)


async def remove(account, fetch=None):
    """Delete the registration at Cloudflare. A registration that is already gone counts as deleted."""
    try:
        await _call(fetch, 'DELETE', '/reg/' + account.device_id, token=account.token)
    except UnblockError as exc:
        if exc.code != 'warp_account_gone':
            raise


# AmneziaWG options --------------------------------------------------------------------------------

_TAG = re.compile(r'<(b|rc|rd|r|t|c)(?:\s+([^<>\s]+))?>')
_ASCII = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789'


def _signature(value):
    """Tags of one I1..I5 packet, in the grammar of amneziawg-go device_v1/awg/tag_parser.go."""
    if type(value) is not str or len(value) > 8192:
        raise UnblockError('invalid_field')
    text = re.sub(r'>\s+<', '><', value.strip())
    tags, size = _TAG.findall(text), 0
    if not tags or _TAG.sub('', text) or any([t for t, _ in tags].count(once) > 1 for once in 'tc'):
        raise UnblockError('invalid_field')
    for tag, value in tags:
        if tag == 'b' and re.fullmatch(r'0[xX](?:[0-9A-Fa-f]{2})+', value):
            size += len(value) // 2 - 1
        elif tag in ('r', 'rc', 'rd') and re.fullmatch(r'[1-9][0-9]{0,3}', value) and int(value) <= 1000:
            size += int(value)
        elif tag in 'tc' and not value:
            size += 8
        else:
            raise UnblockError('invalid_field')
    if size > _MAX_PACKET:
        raise UnblockError('invalid_field')
    return tags


def _render(tags):
    packet = bytearray()
    for tag, value in tags:
        if tag == 'b':
            packet += bytes.fromhex(value[2:])
        elif tag == 'r':
            packet += secrets.token_bytes(int(value))
        elif tag in ('rc', 'rd'):
            packet += ''.join(secrets.choice(_ASCII if tag == 'rc' else _ASCII[-10:])
                              for _ in range(int(value))).encode()
        else:
            packet += struct.pack('>Q', int(time.time()) if tag == 't' else 0)
    return bytes(packet)


def amnezia_options(jc=4, jmin=40, jmax=70, **extra):
    """AmneziaWG settings that an ordinary WireGuard server accepts.

    Junk packets and the I1..I5 signature packets go out before the handshake and
    WARP ignores them. Padding (S1..S4) and changed headers (H1..H4) need a matching
    server, so any value other than the plain one is refused.
    """
    if any(type(value) is not int for value in (jc, jmin, jmax)) or not (
            0 <= jc <= 128 and 1 <= jmin < jmax <= _MAX_PACKET):
        raise UnblockError('invalid_field')
    signatures = {}
    for name, value in extra.items():
        if name in _PLAIN:
            if value is not None and str(value) != str(_PLAIN[name]):
                raise UnblockError('warp_amnezia_incompatible')
        elif name in ('i1', 'i2', 'i3', 'i4', 'i5'):
            if value:
                _signature(value)
                signatures[name] = value
        else:
            raise UnblockError('unsupported_field', name)
    if set(signatures) != {f'i{number}' for number in range(1, len(signatures) + 1)}:
        raise UnblockError('invalid_field')                 # the core requires a sequence without gaps
    if not jc and not signatures:
        raise UnblockError('invalid_field')
    options = {'jc': jc, 'jmin': jmin, 'jmax': jmax} if jc else {}
    return options | {name: _PLAIN[name] for name in ('s1', 's2', 'h1', 'h2', 'h3', 'h4')} | signatures


def _amnezia(value):
    if value is None or value is False:
        return None
    if value is not True and type(value) is not dict:
        raise UnblockError('invalid_field')
    return amnezia_options(**({} if value is True else value))


def _junk(options):
    """Packets the core sends before each initiation: signatures first, then random junk."""
    packets = [_render(_signature(options[name])) for name in ('i1', 'i2', 'i3', 'i4', 'i5') if name in options]
    packets += [secrets.token_bytes(options['jmin'] + secrets.randbelow(options['jmax'] - options['jmin']))
                for _ in range(options.get('jc', 0))]
    return packets


def node(account, endpoint=None, *, amnezia=None, mtu=1280, keepalive=None, dns=DNS, name='WARP'):
    """A WireGuard outbound of this account.

    `endpoint` is anything `Endpoint.parse` accepts and defaults to the assigned address.
    `amnezia` is True for the default junk or a dictionary for `amnezia_options`. Mihomo
    v1.19.35 neither sends nor clears `reserved` when AmneziaWG is on, so it is left out.
    """
    target = account.endpoint if endpoint is None else Endpoint.parse(endpoint)
    shape = _amnezia(amnezia)
    options = {
        'type': 'wireguard', 'server': target.host, 'port': target.port, 'udp': True,
        'ip': account.ipv4, 'ipv6': account.ipv6 or None, 'private-key': account.private_key,
        'public-key': account.peer_key, 'mtu': mtu, 'persistent-keepalive': keepalive,
        'reserved': list(account.reserved) if shape is None and any(account.reserved) else None,
        'amnezia-wg-option': shape}
    if dns:
        options.update({'remote-dns-resolve': True, 'dns': list(dns)})
    return Node.build(options, name)


def sealed_mtu(first):
    """Inner WireGuard MTU that fits inside the outer server transport without fragmentation."""
    if first.kind == 'wireguard':
        outer = first.options.get('mtu')
        base = outer if type(outer) is int and 576 <= outer <= 1500 else 1280
        return max(1024, min(1280, base - 80))
    if first.kind in ('hysteria', 'hysteria2', 'tuic'):
        return 1120
    if first.transport == 'mkcp':
        outer = (first.options.get('mkcp-opts') or {}).get('mtu', 1350)
        base = outer if type(outer) is int and 576 <= outer <= 1500 else 1350
        return max(1024, min(1240, base - 100))
    if first.kind in ('ss', 'ssr', 'socks5') and not first.options.get('udp-over-tcp'):
        return 1220
    return 1240


def sealed_node(account, endpoint, first, *, name='WARP'):
    """Plain WireGuard outbound sized for `first` with DNS kept inside the inner tunnel."""
    mtu = sealed_mtu(first)
    built = node(account, endpoint, amnezia=None, mtu=mtu, dns=DNS, name=name)
    if mtu < 1280 and built.options.get('ipv6'):
        return built.replace(ipv6=None)
    return built


# Endpoint search ----------------------------------------------------------------------------------

def _hash(*parts):
    return hashlib.blake2s(b''.join(parts)).digest()


def _mac(key, *parts):
    return hashlib.blake2s(b''.join(parts), key=key, digest_size=16).digest()


def _kdf(count, key, value):
    """HKDF of the WireGuard protocol: BLAKE2s, no info."""
    secret = hmac.new(key, value, hashlib.blake2s).digest()
    result, block = [], b''
    for number in range(1, count + 1):
        block = hmac.new(secret, block + bytes([number]), hashlib.blake2s).digest()
        result.append(block)
    return result


def _seal(key, text, extra):
    return ChaCha20Poly1305(key).encrypt(bytes(12), text, extra)


class Handshake:
    """One Noise_IKpsk2 initiation and the check of its answer. Never carries traffic."""

    def __init__(self, private_key, peer_key, reserved=(0, 0, 0)):
        self._static = X25519PrivateKey.from_private_bytes(_key(private_key))
        peer = _key(peer_key)
        self._public = self._static.public_key().public_bytes_raw()
        ephemeral = X25519PrivateKey.generate()
        self._ephemeral, public = ephemeral, ephemeral.public_key().public_bytes_raw()
        remote = X25519PublicKey.from_public_bytes(peer)
        self.index = secrets.token_bytes(4)
        chain = _hash(b'Noise_IKpsk2_25519_ChaChaPoly_BLAKE2s')
        digest = _hash(_hash(chain, b'WireGuard v1 zx2c4 Jason@zx2c4.com'), peer)
        try:
            chain, digest = _kdf(1, chain, public)[0], _hash(digest, public)
            chain, key = _kdf(2, chain, ephemeral.exchange(remote))
            static = _seal(key, self._public, digest)
            digest = _hash(digest, static)
            chain, key = _kdf(2, chain, self._static.exchange(remote))
        except ValueError:                                  # a low order peer key
            raise UnblockError('invalid_credentials') from None
        # TAI64N. The low 24 bits are cleared, as wireguard-go does, to hide the exact clock.
        seconds, nanos = divmod(time.time_ns(), 1_000_000_000)
        stamp = _seal(key, struct.pack('>QI', 0x400000000000000a + seconds, nanos & ~0xffffff), digest)
        self._chain, self._digest = chain, _hash(digest, stamp)
        body = b'\x01\0\0\0' + self.index + public + static + stamp
        body += _mac(_hash(b'mac1----', peer), body) + bytes(16)
        # The server clears the three reserved bytes before it checks the MAC.
        self.packet = body[:1] + bytes(reserved) + body[4:]

    def accepts(self, data, plain=False):
        """True only for a response made with the server's private key for this very initiation.

        `plain` also requires empty reserved bytes, as the core does in AmneziaWG mode.
        """
        if len(data) != 92 or data[0] != 2 or data[8:12] != self.index or plain and any(data[1:4]):
            return False
        public, sealed, body = data[12:44], data[44:60], data[:1] + bytes(3) + data[4:60]
        if not hmac.compare_digest(_mac(_hash(b'mac1----', self._public), body), data[60:76]):
            return False
        try:
            remote = X25519PublicKey.from_public_bytes(public)
            chain = _kdf(1, self._chain, public)[0]
            chain = _kdf(1, chain, self._ephemeral.exchange(remote))[0]
            chain = _kdf(1, chain, self._static.exchange(remote))[0]
            _, extra, key = _kdf(3, chain, bytes(32))
            digest = _hash(_hash(self._digest, public), extra)
            return ChaCha20Poly1305(key).decrypt(bytes(12), sealed, digest) == b''
        except (InvalidTag, ValueError):
            return False


class _Reply(asyncio.DatagramProtocol):
    def __init__(self, handshake, done, plain):
        self.handshake, self.done, self.plain = handshake, done, plain

    def datagram_received(self, data, addr):
        # Cookie replies and anything forged on the way are ignored, not counted as an answer.
        if not self.done.done() and self.handshake.accepts(data, self.plain):
            self.done.set_result(asyncio.get_running_loop().time())

    def error_received(self, exc):
        if not self.done.done():
            self.done.set_result(None)


async def probe(account, endpoint, *, amnezia=None, timeout=1.0):
    """Handshake time in seconds, or None when no valid answer came."""
    endpoint, shape, loop = Endpoint.parse(endpoint), _amnezia(amnezia), asyncio.get_running_loop()
    done, transport = loop.create_future(), None
    try:
        async with asyncio.timeout(timeout):
            handshake = Handshake(account.private_key, account.peer_key, (0, 0, 0) if shape else account.reserved)
            transport, _ = await loop.create_datagram_endpoint(
                lambda: _Reply(handshake, done, shape is not None), remote_addr=(endpoint.host, endpoint.port))
            for packet in _junk(shape) if shape else ():
                transport.sendto(packet)
            started = loop.time()
            transport.sendto(handshake.packet)
            finished = await done
            return None if finished is None else max(finished - started, 0.0)
    except (OSError, TimeoutError):                         # no route for this family, or silence
        return None
    finally:
        if transport is not None:
            transport.close()


def candidates(account, *, limit=32, ports=None, extended=False, ipv6=False, rng=None):
    """Endpoints to try: the assigned address on every port, then random WARP addresses.

    `extended` adds undocumented ports. `ipv6` mixes both families.
    """
    if type(limit) is not int or not 1 <= limit <= MAX_PROBES:
        raise UnblockError('invalid_field')
    ports = [_valid_port(number) for number in (ports or account.ports)]
    ports = list(dict.fromkeys(ports + list(EXTRA_PORTS if extended else ())))
    rng = rng or secrets.SystemRandom()
    own = [server for server in account.servers if ipv6 or ':' not in server]
    # With many ports the assigned address must not use up the whole list.
    found = dict.fromkeys(Endpoint(server, number) for number in ports[:len(PORTS)] for server in own)
    while len(found) < limit:
        v4, v6 = NETWORKS[len(found) % len(NETWORKS)]
        address = int(ipaddress.IPv4Address(v4)) + rng.randint(1, 254)
        if ipv6 and rng.random() < 0.5:
            server = str(ipaddress.IPv6Address(int(ipaddress.IPv6Address(v6)) + address))
        else:
            server = str(ipaddress.IPv4Address(address))
        found[Endpoint(server, rng.choice(ports))] = None
    return list(found)[:limit]


async def find_endpoints(account, *, wanted=3, endpoints=None, rate=10.0, timeout=1.0, amnezia=None,
                         progress=None, **options):
    """Up to `wanted` endpoints that completed a handshake, fastest first.

    One initiation goes to each endpoint, at most `rate` per second, and the search stops
    as soon as enough of them answered. `endpoints` replaces the generated list; other
    `options` go to `candidates`. `progress(tried, found)` is called after each probe.
    Search before the tunnel of this account starts: a server sends to the address of the
    peer's last valid packet, so a probe takes a running tunnel's traffic for a moment.
    """
    if type(wanted) is not int or wanted < 1 or not 0 < rate <= MAX_RATE or not 0 < timeout <= 10:
        raise UnblockError('invalid_field')
    if endpoints is None:
        endpoints = candidates(account, **options)
    else:
        endpoints = list(dict.fromkeys(Endpoint.parse(value) for value in endpoints))
        if options or not 1 <= len(endpoints) <= MAX_PROBES:
            raise UnblockError('invalid_field')
    shape, loop = _amnezia(amnezia), asyncio.get_running_loop()
    running, found, tried = {}, [], 0

    async def collect(until):
        """Take finished probes until the given time, or until all of them ended when it is None."""
        nonlocal tried
        while len(found) < wanted and (running if until is None else loop.time() < until):
            if not running:
                await asyncio.sleep(until - loop.time())
                continue
            finished, _ = await asyncio.wait(running, return_when=asyncio.FIRST_COMPLETED,
                                             timeout=None if until is None else until - loop.time())
            for task in finished:
                endpoint, latency, tried = running.pop(task), task.result(), tried + 1
                if latency is not None:
                    found.append(Endpoint(endpoint.host, endpoint.port, latency))
                if progress is not None:
                    progress(tried, len(found))

    try:
        started = loop.time()
        for number, endpoint in enumerate(endpoints):
            await collect(started + number / rate)
            if len(found) >= wanted:
                break
            running[asyncio.create_task(probe(account, endpoint, amnezia=shape, timeout=timeout))] = endpoint
        await collect(None)
    finally:
        for task in running:
            task.cancel()
        await asyncio.gather(*running, return_exceptions=True)
    if not found:
        raise UnblockError('warp_no_endpoint')
    return sorted(found, key=lambda item: item.latency)[:wanted]


async def find_endpoint(account, **options):
    """The first endpoint that completed a handshake. Options are those of `find_endpoints`."""
    return (await find_endpoints(account, wanted=1, **options))[0]

"""Single-purpose peer invitations over WireGuard for home access, games and travel exit.

Builds on private storage (`portmap.save_private`), WireGuard profile auditing
(`vpn.wireguard.profile`), and honest NAT classification (`portmap.address_kind`).
Invitations are one-time, sealed in memory and on disk with AES-256-GCM, and never
persist plaintext tickets, private keys in status output, or secrets in errors/logs.

All access starts disabled until a person reviews a preview and confirms an invite.
Active protection rules (kill switch, Always hide my address, double protection, Tor)
always block new invites and must stop running sessions.
"""
from __future__ import annotations

import argparse
import base64
from collections import deque
from dataclasses import dataclass, field
from functools import wraps
import hashlib
import hmac
import ipaddress
import json
import math
import os
from pathlib import Path
import re
import secrets
import sys
import threading
import time
from urllib.parse import quote

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from proxy_workbench.base.maintenance import exclusive_lock
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.servers import portmap
from .exits import VpnError
from .wireguard import profile as wg_profile


SCHEMA = 1
TUNNEL_SUBNET = ipaddress.IPv4Network('10.66.0.0/24')
HOST_TUNNEL_IP = '10.66.0.1'
DEFAULT_WG_PORT = 51820

MAX_PEERS = 32
MAX_PORTS_PER_PEER = 12
JOURNAL_MAX = 256
MAX_LABEL = 40
MAX_FILE_BYTES = 256 * 1024
MAX_INVITE_BYTES = 16 * 1024

MIN_TTL = 60
DEFAULT_TTL = 24 * 3600
MAX_TTL = 30 * 86400
MIN_INVITE_TTL = 60
DEFAULT_INVITE_TTL = 900
MAX_INVITE_TTL = 86400
PREVIEW_TTL = 120

_DIR = 'vpn-peers'
_FILE = 'peers.json'
_TICKET_PREFIX = 'pinv_'
_CONFIRM_PREFIX = 'pconf_'
_PEER_ID_RE = re.compile(r'pr_[0-9a-f]{16}')
_TICKET_RE = re.compile(r'pinv_[A-Za-z0-9_-]{43}')
_CONFIRM_RE = re.compile(r'pconf_[A-Za-z0-9_-]{32}')
_GATE_TOKEN_RE = re.compile(r'[A-Za-z0-9_-]{32,64}')
_KEY_RE = re.compile(r'[A-Za-z0-9+/]{42}[AEIMQUYcgkosw048]=')
_SECRET_LABEL_RE = re.compile(
    r'[A-Za-z0-9_-]{24,}|\b(?:bearer|basic|pwd|sk-|pinv_|pwg_|pconf_)'
    r'|api[ -]?key|password|passwd|secret|token|private|парол|токен|ключ',
    re.IGNORECASE,
)

_ERRORS = {
    'invalid_request': 'Invalid request parameters.',
    'invalid_preset': 'Unknown preset. Run peers presets to list supported presets.',
    'invalid_port': 'Port must be an integer from 1 to 65535.',
    'invalid_protocol': 'Protocol must be tcp, udp, or both.',
    'invalid_ports': 'Select 1 to 12 valid TCP/UDP ports.',
    'invalid_ttl': 'Access lifetime must be between 60 seconds and 30 days.',
    'invalid_invite_ttl': 'Invitation lifetime must be between 60 seconds and 24 hours.',
    'invalid_label': 'Label must be 1 to 40 printable characters without secrets.',
    'invalid_endpoint': 'Use a valid host:port or [ipv6]:port endpoint.',
    'invalid_relay': 'Use a valid non-loopback host:port or [ipv6]:port relay endpoint.',
    'invalid_peer_id': 'Use a valid peer ID from peers status.',
    'invalid_invite': 'Invitation is invalid or tampered with.',
    'invite_expired': 'Invitation has expired.',
    'invite_already_used': 'Invitation has already been used.',
    'confirmation_required': 'Run preview first and pass its single-use confirmation token.',
    'blocked_by_protection': 'Blocked by active protection mode (kill switch, Always hide, double protection, or Tor).',
    'peer_not_found': 'Peer not found.',
    'too_many_peers': 'Maximum number of active and pending peers reached.',
    'revoked': 'Access for this peer has been revoked.',
    'expired': 'Access for this peer has expired.',
    'storage_failed': 'Could not read or write private peer storage.',
    'clock_unavailable': 'System clock moved unexpectedly; refusing to proceed.',
    'invalid_wg_config': 'Generated WireGuard configuration failed validation.',
    'no_address': 'Peer address pool is exhausted.',
}

_EVENTS = frozenset({
    'issued', 'claimed', 'revoked', 'revoked_all', 'expired',
    'invite_expired', 'claim_denied', 'blocked_by_protection',
    'clock_rollback',
})


@dataclass(frozen=True, slots=True)
class PortRule:
    """One allowed TCP or UDP port on the host computer."""

    protocol: str
    port: int

    def __post_init__(self):
        if type(self.protocol) is not str or self.protocol not in ('tcp', 'udp'):
            raise VpnError('invalid_protocol')
        if type(self.port) is not int or not 1 <= self.port <= 65535:
            raise VpnError('invalid_port')

    def to_dict(self) -> dict:
        return {'protocol': self.protocol, 'port': self.port}

    @classmethod
    def from_dict(cls, raw) -> PortRule:
        if type(raw) is not dict or set(raw) != {'protocol', 'port'}:
            raise VpnError('storage_failed')
        return cls(raw['protocol'], raw['port'])


@dataclass(frozen=True, slots=True)
class Preset:
    """Static definition of a single-purpose peer access profile."""

    id: str
    default_ports: tuple[PortRule, ...]
    custom_port_allowed: bool
    full_tunnel: bool
    default_ttl: int

    def public(self) -> dict:
        return {
            'id': self.id,
            'default_ports': [rule.to_dict() for rule in self.default_ports],
            'custom_port_allowed': self.custom_port_allowed,
            'full_tunnel': self.full_tunnel,
            'default_ttl': self.default_ttl,
        }


PRESETS: dict[str, Preset] = {
    'single': Preset(
        id='single',
        default_ports=(),
        custom_port_allowed=True,
        full_tunnel=False,
        default_ttl=24 * 3600,
    ),
    'desktop': Preset(
        id='desktop',
        default_ports=(PortRule('tcp', 3389),),
        custom_port_allowed=True,
        full_tunnel=False,
        default_ttl=24 * 3600,
    ),
    'files': Preset(
        id='files',
        default_ports=(PortRule('tcp', 22),),
        custom_port_allowed=True,
        full_tunnel=False,
        default_ttl=24 * 3600,
    ),
    'moonlight': Preset(
        id='moonlight',
        default_ports=(
            PortRule('tcp', 47984),
            PortRule('tcp', 47989),
            PortRule('tcp', 48010),
            PortRule('udp', 47998),
            PortRule('udp', 47999),
            PortRule('udp', 48000),
        ),
        custom_port_allowed=False,
        full_tunnel=False,
        default_ttl=24 * 3600,
    ),
    'steam_link': Preset(
        id='steam_link',
        default_ports=(
            PortRule('tcp', 27036),
            PortRule('udp', 27031),
            PortRule('udp', 27036),
        ),
        custom_port_allowed=False,
        full_tunnel=False,
        default_ttl=24 * 3600,
    ),
    'minecraft_java': Preset(
        id='minecraft_java',
        default_ports=(PortRule('tcp', 25565),),
        custom_port_allowed=True,
        full_tunnel=False,
        default_ttl=12 * 3600,
    ),
    'minecraft_bedrock': Preset(
        id='minecraft_bedrock',
        default_ports=(PortRule('udp', 19132),),
        custom_port_allowed=True,
        full_tunnel=False,
        default_ttl=12 * 3600,
    ),
    'home_exit': Preset(
        id='home_exit',
        default_ports=(),
        custom_port_allowed=False,
        full_tunnel=True,
        default_ttl=7 * 86400,
    ),
}


@dataclass(frozen=True, slots=True)
class NatAssessment:
    """Honest statement of whether peers can connect directly or need a relay."""

    mode: str
    direct_possible: bool
    needs_relay: bool
    reason: str
    recommendation: str | None
    address_kind: str
    relay_endpoint: str | None = None

    def public(self) -> dict:
        return {
            'mode': self.mode,
            'direct_possible': self.direct_possible,
            'needs_relay': self.needs_relay,
            'reason': self.reason,
            'recommendation': self.recommendation,
            'address_kind': self.address_kind,
            'relay_endpoint': self.relay_endpoint,
        }


def _clean_label(value) -> str:
    if type(value) is not str:
        raise VpnError('invalid_label')
    text = ' '.join(''.join(ch if ch.isprintable() else ' ' for ch in value).split())
    if not 1 <= len(text) <= MAX_LABEL or _SECRET_LABEL_RE.search(text):
        raise VpnError('invalid_label')
    return text


def _safe_label(value) -> str:
    """Return sanitized label for status views, blanking anything suspicious."""
    try:
        return _clean_label(value)
    except VpnError:
        return ''


def _parse_endpoint(raw, *, error_code='invalid_endpoint', forbid_loopback=False) -> tuple[str, int]:
    """Validate host:port or [ipv6]:port without performing DNS resolution."""
    if type(raw) is not str or not 3 <= len(raw) <= 265 or any(ord(ch) < 33 or ord(ch) == 127 for ch in raw):
        raise VpnError(error_code)
    if raw.startswith('['):
        host, sep, port_text = raw[1:].partition(']:')
        bracketed = True
    else:
        host, sep, port_text = raw.rpartition(':')
        bracketed = False
    if not sep or not host or not re.fullmatch(r'[1-9][0-9]{0,4}', port_text):
        raise VpnError(error_code)
    port = int(port_text)
    if not 1 <= port <= 65535:
        raise VpnError(error_code)
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        addr = None
    if addr is not None:
        if bracketed != (addr.version == 6) or addr.is_unspecified or addr.is_multicast:
            raise VpnError(error_code)
        if forbid_loopback and addr.is_loopback:
            raise VpnError(error_code)
        return str(addr), port
    if bracketed or not wg_profile._hostname(host):
        raise VpnError(error_code)
    lowered = host.lower().rstrip('.')
    if forbid_loopback and (lowered == 'localhost' or lowered.endswith('.localhost')):
        raise VpnError(error_code)
    return lowered, port


def format_endpoint(host: str, port: int) -> str:
    if type(port) is not int or not 1 <= port <= 65535:
        raise VpnError('invalid_port')
    if ':' in host:
        return f'[{host}]:{port}'
    return f'{host}:{port}'


def protection_conflicts(protection: dict | None, *, bypasses_vpn: bool = True) -> tuple[str, ...]:
    """Return active protection rules that forbid peer access / VPN bypass."""
    if not bypasses_vpn or not protection:
        return ()
    if type(protection) is not dict:
        raise VpnError('invalid_request')
    found: list[str] = []
    if protection.get('kill_switch') is True:
        found.append('kill_switch')
    if protection.get('always_hide') is True or protection.get('strict_network') is True:
        found.append('always_hide')
    shield = protection.get('shield')
    if shield in ('two', 'sealed') or bool(protection.get('chain')):
        found.append('double_protection')
    if shield == 'tor' or protection.get('use_tor') is True or protection.get('tor_active') is True:
        found.append('tor')
    return tuple(sorted(set(found)))


def assess_nat(
    outside_address: str | None = None,
    *,
    mapped: bool = False,
    method: str | None = None,
    relay_endpoint: str | None = None,
) -> NatAssessment:
    """Classify NAT honestly: CGNAT/double-NAT/refused ports need a relay server."""
    if relay_endpoint is not None:
        host, port = _parse_endpoint(relay_endpoint, error_code='invalid_relay', forbid_loopback=True)
        normalized = format_endpoint(host, port)
        return NatAssessment(
            mode='own_relay',
            direct_possible=False,
            needs_relay=False,
            reason='own_relay_configured',
            recommendation='use_configured_relay',
            address_kind='relay',
            relay_endpoint=normalized,
        )
    if outside_address is None or outside_address == '':
        kind = 'none'
    elif type(outside_address) is not str:
        kind = 'none'
    else:
        kind = portmap.address_kind(outside_address)
    if kind == 'public' and mapped is True:
        return NatAssessment(
            mode='direct',
            direct_possible=True,
            needs_relay=False,
            reason='direct_public_port',
            recommendation=None,
            address_kind=kind,
        )
    if kind == 'shared':
        reason = 'carrier_nat'
    elif kind == 'private':
        reason = 'double_nat'
    elif kind == 'public':
        reason = 'router_refused'
    else:
        reason = 'no_public_address'
    return NatAssessment(
        mode='relay_needed',
        direct_possible=False,
        needs_relay=True,
        reason=reason,
        recommendation='own_server',
        address_kind=kind,
    )


def generate_keypair() -> tuple[str, str]:
    """Generate a base64-encoded WireGuard X25519 (private_key, public_key) pair."""
    private = X25519PrivateKey.generate()
    priv_raw = private.private_bytes(
        serialization.Encoding.Raw,
        serialization.PrivateFormat.Raw,
        serialization.NoEncryption(),
    )
    pub_raw = private.public_key().public_bytes(
        serialization.Encoding.Raw,
        serialization.PublicFormat.Raw,
    )
    return base64.b64encode(priv_raw).decode('ascii'), base64.b64encode(pub_raw).decode('ascii')


def generate_psk() -> str:
    """Generate a base64-encoded 32-byte WireGuard preshared key."""
    return base64.b64encode(secrets.token_bytes(32)).decode('ascii')


def _public_from_private(private_key: str) -> str:
    raw = base64.b64decode(private_key, validate=True)
    pub = X25519PrivateKey.from_private_bytes(raw).public_key()
    return base64.b64encode(
        pub.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    ).decode('ascii')


def render_client_wg(
    peer_private_key: str,
    peer_ip: str,
    host_public_key: str,
    preshared_key: str,
    endpoint: str,
    *,
    full_tunnel: bool = False,
    host_ip: str = HOST_TUNNEL_IP,
    keepalive: int = 25,
) -> str:
    """Render and self-verify a WireGuard client configuration."""
    if not _KEY_RE.fullmatch(peer_private_key) or not _KEY_RE.fullmatch(host_public_key) or not _KEY_RE.fullmatch(preshared_key):
        raise VpnError('invalid_wg_config')
    host, port = _parse_endpoint(endpoint)
    ep = format_endpoint(host, port)
    peer_addr = str(ipaddress.IPv4Address(peer_ip))
    tunnel_host = str(ipaddress.IPv4Address(host_ip))
    if type(keepalive) is not int or not 0 <= keepalive <= 65535:
        raise VpnError('invalid_wg_config')

    lines = [
        '[Interface]',
        f'PrivateKey = {peer_private_key}',
        f'Address = {peer_addr}/32',
    ]
    if full_tunnel:
        lines.append(f'DNS = {tunnel_host}')
        allowed_ips = '0.0.0.0/0'
    else:
        allowed_ips = f'{tunnel_host}/32'
    lines.extend([
        '',
        '[Peer]',
        f'PublicKey = {host_public_key}',
        f'PresharedKey = {preshared_key}',
        f'Endpoint = {ep}',
        f'AllowedIPs = {allowed_ips}',
    ])
    if keepalive > 0:
        lines.append(f'PersistentKeepalive = {keepalive}')
    config = '\n'.join(lines) + '\n'
    try:
        wg_profile.parse(config)
    except wg_profile.WireGuardProfileError:
        raise VpnError('invalid_wg_config') from None
    return config


def render_client_link(
    peer_private_key: str,
    peer_ip: str,
    host_public_key: str,
    preshared_key: str,
    endpoint: str,
    *,
    label: str = 'Minecraft',
    full_tunnel: bool = False,
    host_ip: str = HOST_TUNNEL_IP,
    keepalive: int = 25,
) -> str:
    """Render a shareable wireguard:// link matching the generated client profile."""
    if not _KEY_RE.fullmatch(peer_private_key) or not _KEY_RE.fullmatch(host_public_key) or not _KEY_RE.fullmatch(preshared_key):
        raise VpnError('invalid_wg_config')
    host, port = _parse_endpoint(endpoint)
    ep = format_endpoint(host, port)
    peer_addr = str(ipaddress.IPv4Address(peer_ip))
    tunnel_host = str(ipaddress.IPv4Address(host_ip))
    if type(keepalive) is not int or not 0 <= keepalive <= 65535:
        raise VpnError('invalid_wg_config')
    allowed_ips = '0.0.0.0/0' if full_tunnel else f'{tunnel_host}/32'
    clean = _safe_label(label) or 'Minecraft'
    keepalive_part = f"&keepalive={keepalive}" if keepalive > 0 else ''
    return (
        f"wireguard://{quote(peer_private_key, safe='')}@{ep}"
        f"?publickey={quote(host_public_key, safe='')}"
        f"&presharedkey={quote(preshared_key, safe='')}"
        f"&address={peer_addr}/32"
        f"&allowedips={quote(allowed_ips, safe='/')}"
        f"{keepalive_part}"
        f"#{quote(clean, safe='')}"
    )


def render_host_wg(
    host_private_key: str,
    listen_port: int,
    active_peers: list[tuple[str, str, str]],
    *,
    host_ip: str = HOST_TUNNEL_IP,
) -> str:
    """Render WireGuard host interface with only active (peer_public_key, psk, peer_ip) entries."""
    if not _KEY_RE.fullmatch(host_private_key):
        raise VpnError('invalid_wg_config')
    if type(listen_port) is not int or not 1 <= listen_port <= 65535:
        raise VpnError('invalid_port')
    tunnel_host = str(ipaddress.IPv4Address(host_ip))
    lines = [
        '[Interface]',
        f'PrivateKey = {host_private_key}',
        f'Address = {tunnel_host}/24',
        f'ListenPort = {listen_port}',
    ]
    for pub_key, psk, peer_ip in active_peers:
        if not _KEY_RE.fullmatch(pub_key) or not _KEY_RE.fullmatch(psk):
            raise VpnError('invalid_wg_config')
        addr = str(ipaddress.IPv4Address(peer_ip))
        lines.extend([
            '',
            '[Peer]',
            f'PublicKey = {pub_key}',
            f'PresharedKey = {psk}',
            f'AllowedIPs = {addr}/32',
        ])
    return '\n'.join(lines) + '\n'


def resolve_ports(preset_id: str, *, port: int | None = None, protocol: str = 'tcp', ports=None) -> tuple[PortRule, ...]:
    """Validate and resolve the exact port set for a preset."""
    if type(preset_id) is not str or preset_id not in PRESETS:
        raise VpnError('invalid_preset')
    preset = PRESETS[preset_id]
    if preset.full_tunnel:
        if port is not None or ports:
            raise VpnError('invalid_ports')
        return ()
    if ports is not None:
        if not preset.custom_port_allowed:
            raise VpnError('invalid_ports')
        if type(ports) not in (list, tuple) or not 1 <= len(ports) <= MAX_PORTS_PER_PEER:
            raise VpnError('invalid_ports')
        rules = []
        for item in ports:
            if isinstance(item, PortRule):
                rules.append(item)
            elif isinstance(item, dict) and set(item) == {'protocol', 'port'}:
                rules.append(PortRule(item['protocol'], item['port']))
            else:
                raise VpnError('invalid_ports')
        deduped = tuple(dict.fromkeys(rules))
        return deduped
    if port is not None:
        if not preset.custom_port_allowed:
            raise VpnError('invalid_ports')
        if type(port) is not int or not 1 <= port <= 65535:
            raise VpnError('invalid_port')
        if preset_id == 'minecraft_java':
            if protocol not in ('tcp', 'udp', 'both'):
                raise VpnError('invalid_protocol')
            return (PortRule('tcp', port),)
        if preset_id == 'minecraft_bedrock':
            if protocol not in ('tcp', 'udp', 'both'):
                raise VpnError('invalid_protocol')
            return (PortRule('udp', port),)
        if protocol == 'tcp':
            return (PortRule('tcp', port),)
        if protocol == 'udp':
            return (PortRule('udp', port),)
        if protocol == 'both':
            return (PortRule('tcp', port), PortRule('udp', port))
        raise VpnError('invalid_protocol')
    if preset.default_ports:
        return preset.default_ports
    raise VpnError('invalid_port')


def _lookup_digest(ticket: str) -> bytes:
    return hashlib.sha256(b'pwb-peer-invite-lookup-v1\0' + ticket.encode('ascii')).digest()


def _invite_cipher(ticket: str) -> AESGCM:
    key = hashlib.sha256(b'pwb-peer-invite-aesgcm-v1\0' + ticket.encode('ascii')).digest()
    return AESGCM(key)


def _invite_aad(peer_id: str, preset: str, invite_expires_at: float, access_expires_at: float) -> bytes:
    return f'{peer_id}\0{preset}\0{float(invite_expires_at).hex()}\0{float(access_expires_at).hex()}'.encode('ascii')


@dataclass(slots=True, repr=False)
class _PeerRecord:
    peer_id: str
    label: str
    preset: str
    ports: tuple[PortRule, ...]
    full_tunnel: bool
    state: str  # 'pending', 'active', 'revoked', 'expired'
    peer_ip: str
    peer_public_key: str = field(repr=False)
    peer_private_key: str = field(repr=False)
    preshared_key: str = field(repr=False)
    gate_token: str = field(repr=False)
    created_at: float = 0.0
    invite_expires_at: float = 0.0
    expires_at: float = 0.0
    claimed_at: float | None = None
    ended_at: float | None = None
    endpoint: str = ''
    nat: dict = field(default_factory=dict)

    def __reduce__(self):
        raise TypeError('Private peer record cannot be serialized')

    def to_storage(self) -> dict:
        return {
            'peer_id': self.peer_id,
            'label': self.label,
            'preset': self.preset,
            'ports': [p.to_dict() for p in self.ports],
            'full_tunnel': self.full_tunnel,
            'state': self.state,
            'peer_ip': self.peer_ip,
            'peer_public_key': self.peer_public_key,
            'peer_private_key': self.peer_private_key,
            'preshared_key': self.preshared_key,
            'gate_token': self.gate_token,
            'created_at': self.created_at,
            'invite_expires_at': self.invite_expires_at,
            'expires_at': self.expires_at,
            'claimed_at': self.claimed_at,
            'ended_at': self.ended_at,
            'endpoint': self.endpoint,
            'nat': self.nat,
        }

    def public(self) -> dict:
        return {
            'peer_id': self.peer_id,
            'label': _safe_label(self.label),
            'preset': self.preset,
            'ports': [p.to_dict() for p in self.ports],
            'full_tunnel': self.full_tunnel,
            'state': self.state,
            'peer_ip': self.peer_ip,
            'created_at': self.created_at,
            'invite_expires_at': self.invite_expires_at,
            'expires_at': self.expires_at,
            'claimed_at': self.claimed_at,
            'ended_at': self.ended_at,
            'nat': dict(self.nat) if isinstance(self.nat, dict) else {},
        }


@dataclass(frozen=True, slots=True, repr=False)
class _PendingInvite:
    lookup_hex: str
    peer_id: str
    preset: str
    invite_expires_at: float
    access_expires_at: float
    nonce_hex: str
    ciphertext_hex: str

    def __reduce__(self):
        raise TypeError('Pending invite cannot be serialized')

    def to_storage(self) -> dict:
        return {
            'lookup': self.lookup_hex,
            'peer_id': self.peer_id,
            'preset': self.preset,
            'invite_expires_at': self.invite_expires_at,
            'access_expires_at': self.access_expires_at,
            'nonce': self.nonce_hex,
            'ciphertext': self.ciphertext_hex,
        }


@dataclass(slots=True, repr=False)
class IssuedInvite:
    """One-time wrapper holding the plaintext invitation ticket until taken once."""

    peer_id: str
    preset: str
    ports: tuple[PortRule, ...]
    invite_expires_at: float
    expires_at: float
    nat: NatAssessment
    _ticket: str | None = field(repr=False)
    _taken: bool = field(default=False, repr=False)

    def __reduce__(self):
        raise TypeError('IssuedInvite cannot be serialized')

    def take(self) -> str:
        if self._taken or self._ticket is None:
            raise VpnError('invite_already_used')
        ticket = self._ticket
        self._ticket = None
        self._taken = True
        return ticket

    def public(self) -> dict:
        return {
            'peer_id': self.peer_id,
            'preset': self.preset,
            'ports': [p.to_dict() for p in self.ports],
            'invite_expires_at': self.invite_expires_at,
            'expires_at': self.expires_at,
            'nat': self.nat.public(),
        }


@dataclass(frozen=True, slots=True, repr=False)
class ClaimedInvite:
    """Result of consuming a one-time invitation on the friend's side."""

    peer_id: str
    preset: str
    ports: tuple[PortRule, ...]
    full_tunnel: bool
    expires_at: float
    host_tunnel_ip: str
    peer_tunnel_ip: str
    client_wg: str = field(repr=False)
    gate_token: str = field(repr=False)
    nat: dict = field(default_factory=dict)
    minecraft_lan_hint: str | None = None
    client_link: str = field(default='', repr=False)

    def __reduce__(self):
        raise TypeError('ClaimedInvite cannot be serialized')

    def public(self) -> dict:
        return {
            'peer_id': self.peer_id,
            'preset': self.preset,
            'ports': [p.to_dict() for p in self.ports],
            'full_tunnel': self.full_tunnel,
            'expires_at': self.expires_at,
            'host_tunnel_ip': self.host_tunnel_ip,
            'peer_tunnel_ip': self.peer_tunnel_ip,
            'nat': dict(self.nat),
            'minecraft_lan_hint': self.minecraft_lan_hint,
        }


@dataclass(frozen=True, slots=True, repr=False)
class _PreviewOffer:
    token_hash: str
    expires_at: float
    preset: str
    label: str
    ports: tuple[PortRule, ...]
    full_tunnel: bool
    ttl_seconds: int
    invite_ttl_seconds: int
    endpoint: str
    nat: NatAssessment
    conflicts: tuple[str, ...]

    def __reduce__(self):
        raise TypeError('Preview offer cannot be serialized')

    def to_storage(self) -> dict:
        return {
            'token_hash': self.token_hash,
            'expires_at': self.expires_at,
            'preset': self.preset,
            'label': self.label,
            'ports': [p.to_dict() for p in self.ports],
            'full_tunnel': self.full_tunnel,
            'ttl_seconds': self.ttl_seconds,
            'invite_ttl_seconds': self.invite_ttl_seconds,
            'endpoint': self.endpoint,
            'nat': self.nat.public(),
            'conflicts': list(self.conflicts),
        }

    @classmethod
    def from_storage(cls, raw) -> _PreviewOffer | None:
        if raw is None:
            return None
        if type(raw) is not dict:
            raise VpnError('storage_failed')
        try:
            token_hash = raw['token_hash']
            preset = raw['preset']
            if (type(token_hash) is not str or not re.fullmatch(r'[0-9a-f]{64}', token_hash)
                    or preset not in PRESETS):
                raise ValueError
            nat_raw = raw['nat']
            if type(nat_raw) is not dict:
                raise ValueError
            nat = NatAssessment(
                mode=str(nat_raw['mode']),
                direct_possible=nat_raw['direct_possible'] is True,
                needs_relay=nat_raw['needs_relay'] is True,
                reason=str(nat_raw['reason']),
                recommendation=nat_raw.get('recommendation'),
                address_kind=str(nat_raw['address_kind']),
                relay_endpoint=nat_raw.get('relay_endpoint'),
            )
            return cls(
                token_hash=token_hash,
                expires_at=float(raw['expires_at']),
                preset=preset,
                label=_safe_label(raw.get('label', 'Peer')) or 'Peer',
                ports=tuple(PortRule.from_dict(p) for p in raw.get('ports', ())),
                full_tunnel=raw.get('full_tunnel') is True,
                ttl_seconds=int(raw['ttl_seconds']),
                invite_ttl_seconds=int(raw['invite_ttl_seconds']),
                endpoint=str(raw.get('endpoint', '')),
                nat=nat,
                conflicts=tuple(str(c) for c in raw.get('conflicts', ())),
            )
        except (KeyError, TypeError, ValueError, VpnError):
            raise VpnError('storage_failed') from None


def _alone(change):
    """One change of the list at a time, also between the window and the terminal, made to what the file says now."""
    @wraps(change)
    def run(self, *args, **options):
        # Looking and a refusal create nothing on the disk.
        if getattr(self._holder, 'inside', False) or change.__name__ != 'create_invite' and not self.path.exists():
            return change(self, *args, **options)
        try:
            self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with exclusive_lock(self.path.with_suffix('.lock'), blocking=True):
                self._holder.inside = True
                try:
                    self.sync()
                    return change(self, *args, **options)
                finally:
                    self._holder.inside = False
        except OSError:
            raise VpnError('storage_failed') from None
    return run


class PeerStore:
    """Private, persistent store for single-purpose peer access and sealed invites."""

    def __init__(self, data_dir: str | Path, *, clock=time.time, monotonic=time.monotonic):
        self.data_dir = Path(data_dir)
        self.path = self.data_dir / _DIR / _FILE
        self._clock = clock
        self._monotonic = monotonic
        self._lock, self._holder = threading.RLock(), threading.local()
        self._last_clock: tuple[float, float] | None = None
        self._high_water: float = 0.0
        self._enabled: bool = False
        self._host_private_key: str = ''
        self._host_public_key: str = ''
        self._listen_port: int = DEFAULT_WG_PORT
        self._peers: dict[str, _PeerRecord] = {}
        self._pending: dict[str, _PendingInvite] = {}
        self._consumed: set[str] = set()
        self._expired_tickets: set[str] = set()
        self._journal: deque[dict] = deque(maxlen=JOURNAL_MAX)
        self._offer: _PreviewOffer | None = None
        self._revoke_listeners: list = []
        self._stamp: tuple | None = None        # The file as this object has read or written it last.
        self._unsaved = False                   # A term has run out while somebody only looked.
        self._load()

    def __repr__(self) -> str:
        return 'PeerStore(<private>)'

    def __reduce__(self):
        raise TypeError('PeerStore cannot be serialized')

    def _now(self) -> float:
        try:
            wall = float(self._clock())
            mono = float(self._monotonic())
            if not (math.isfinite(wall) and math.isfinite(mono)):
                raise ValueError
            if self._last_clock is not None:
                prev_wall, prev_mono = self._last_clock
                if mono < prev_mono:
                    raise ValueError
                effective = max(wall, prev_wall + (mono - prev_mono), self._high_water)
            else:
                effective = max(wall, self._high_water)
            if wall + 5.0 < self._high_water:
                self._log(None, 'clock_rollback', now=effective)
            self._last_clock = (effective, mono)
            if effective > self._high_water:
                self._high_water = effective
            return effective
        except Exception:
            raise VpnError('clock_unavailable') from None

    def _log(self, peer_id: str | None, event: str, *, now: float | None = None) -> None:
        if event not in _EVENTS:
            return
        stamp = int(self._high_water if now is None else now)
        self._journal.append({'at': stamp, 'peer_id': peer_id, 'event': event})

    def _stat(self) -> tuple | None:
        try:
            info = self.path.stat()
        except OSError:
            return None
        return info.st_ino, info.st_mtime_ns, info.st_size

    def _load(self) -> None:
        stamp = self._stat()                    # Before the reading: a change in between is noticed then.
        self._read()
        self._stamp = stamp

    def _read(self) -> None:
        if self.path.exists() or self.path.is_symlink():
            try:
                info = self.path.lstat()
                if info.st_size > MAX_FILE_BYTES:
                    raise VpnError('storage_failed')
            except OSError:
                raise VpnError('storage_failed') from None
        try:
            raw = portmap.load_private(self.path, None)
        except UnblockError:
            raise VpnError('storage_failed') from None
        if raw is None:
            self._host_private_key, self._host_public_key = generate_keypair()
            return
        if type(raw) is not dict:
            raise VpnError('storage_failed')
        schema = raw.get('schema', SCHEMA)
        if type(schema) is not int or schema > SCHEMA:
            raise VpnError('storage_failed')
        # Minimal/older files default cleanly to disabled without losing existing records.
        self._enabled = raw.get('enabled') is True
        self._high_water = float(raw.get('high_water', 0.0)) if type(raw.get('high_water', 0.0)) in (int, float) and math.isfinite(raw.get('high_water', 0.0)) else 0.0
        listen_port = raw.get('listen_port', DEFAULT_WG_PORT)
        if type(listen_port) is not int or not 1 <= listen_port <= 65535:
            raise VpnError('storage_failed')
        self._listen_port = listen_port
        host_priv = raw.get('host_private_key')
        if host_priv is None:
            self._host_private_key, self._host_public_key = generate_keypair()
        elif type(host_priv) is str and _KEY_RE.fullmatch(host_priv):
            self._host_private_key = host_priv
            self._host_public_key = _public_from_private(host_priv)
        else:
            raise VpnError('storage_failed')

        peers_raw = raw.get('peers', [])
        if type(peers_raw) is not list or len(peers_raw) > 256:
            raise VpnError('storage_failed')
        for item in peers_raw:
            if type(item) is not dict:
                raise VpnError('storage_failed')
            try:
                pid = item['peer_id']
                if type(pid) is not str or not _PEER_ID_RE.fullmatch(pid):
                    raise ValueError
                state = item['state']
                if state not in ('pending', 'active', 'revoked', 'expired'):
                    raise ValueError
                preset = item['preset']
                if preset not in PRESETS:
                    raise ValueError
                ports = tuple(PortRule.from_dict(p) for p in item.get('ports', ()))
                peer_ip = str(ipaddress.IPv4Address(item['peer_ip']))
                pub = item['peer_public_key']
                priv = item['peer_private_key']
                psk = item['preshared_key']
                token = item['gate_token']
                if not (_KEY_RE.fullmatch(pub) and _KEY_RE.fullmatch(priv) and _KEY_RE.fullmatch(psk)):
                    raise ValueError
                if state in ('pending', 'active') and not _GATE_TOKEN_RE.fullmatch(token):
                    raise ValueError
                record = _PeerRecord(
                    peer_id=pid,
                    label=_safe_label(item.get('label', 'Peer')) or 'Peer',
                    preset=preset,
                    ports=ports,
                    full_tunnel=item.get('full_tunnel') is True,
                    state=state,
                    peer_ip=peer_ip,
                    peer_public_key=pub,
                    peer_private_key=priv,
                    preshared_key=psk,
                    gate_token=token if type(token) is str else '',
                    created_at=float(item.get('created_at', 0.0)),
                    invite_expires_at=float(item.get('invite_expires_at', 0.0)),
                    expires_at=float(item.get('expires_at', 0.0)),
                    claimed_at=float(item['claimed_at']) if item.get('claimed_at') is not None else None,
                    ended_at=float(item['ended_at']) if item.get('ended_at') is not None else None,
                    endpoint=item.get('endpoint', '') if type(item.get('endpoint', '')) is str else '',
                    nat=item.get('nat', {}) if type(item.get('nat', {})) is dict else {},
                )
                self._peers[pid] = record
            except (KeyError, TypeError, ValueError, VpnError):
                raise VpnError('storage_failed') from None

        pending_raw = raw.get('pending', [])
        if type(pending_raw) is not list or len(pending_raw) > 256:
            raise VpnError('storage_failed')
        for item in pending_raw:
            if type(item) is not dict:
                raise VpnError('storage_failed')
            try:
                lookup_hex = item['lookup']
                pid = item['peer_id']
                preset = item['preset']
                nonce_hex = item['nonce']
                ct_hex = item['ciphertext']
                if (not re.fullmatch(r'[0-9a-f]{64}', lookup_hex)
                        or not _PEER_ID_RE.fullmatch(pid)
                        or preset not in PRESETS
                        or not re.fullmatch(r'[0-9a-f]{24}', nonce_hex)
                        or not re.fullmatch(r'[0-9a-f]{32,32768}', ct_hex)):
                    raise ValueError
                self._pending[lookup_hex] = _PendingInvite(
                    lookup_hex=lookup_hex,
                    peer_id=pid,
                    preset=preset,
                    invite_expires_at=float(item['invite_expires_at']),
                    access_expires_at=float(item['access_expires_at']),
                    nonce_hex=nonce_hex,
                    ciphertext_hex=ct_hex,
                )
            except (KeyError, TypeError, ValueError):
                raise VpnError('storage_failed') from None

        consumed_raw = raw.get('consumed', [])
        if type(consumed_raw) is not list or len(consumed_raw) > 1024:
            raise VpnError('storage_failed')
        for digest_hex in consumed_raw:
            if type(digest_hex) is str and re.fullmatch(r'[0-9a-f]{64}', digest_hex):
                self._consumed.add(digest_hex)

        expired_raw = raw.get('expired_tickets', [])
        if type(expired_raw) is list and len(expired_raw) <= 1024:
            for digest_hex in expired_raw:
                if type(digest_hex) is str and re.fullmatch(r'[0-9a-f]{64}', digest_hex):
                    self._expired_tickets.add(digest_hex)

        journal_raw = raw.get('journal', [])
        if type(journal_raw) is list:
            for entry in journal_raw[-JOURNAL_MAX:]:
                if (type(entry) is dict and entry.get('event') in _EVENTS
                        and type(entry.get('at')) is int
                        and (entry.get('peer_id') is None or (type(entry.get('peer_id')) is str and _PEER_ID_RE.fullmatch(entry['peer_id'])))):
                    self._journal.append({'at': entry['at'], 'peer_id': entry['peer_id'], 'event': entry['event']})

        self._offer = _PreviewOffer.from_storage(raw.get('offer'))

    def _save(self) -> None:
        document = {
            'schema': SCHEMA,
            'enabled': self._enabled,
            'high_water': self._high_water,
            'listen_port': self._listen_port,
            'host_private_key': self._host_private_key,
            'peers': [record.to_storage() for record in self._peers.values()],
            'pending': [invite.to_storage() for invite in self._pending.values()],
            'consumed': sorted(self._consumed)[-512:],
            'expired_tickets': sorted(self._expired_tickets)[-512:],
            'journal': list(self._journal),
            'offer': self._offer.to_storage() if self._offer is not None else None,
        }
        try:
            portmap.save_private(self.path, document, owner_only=True)
        except UnblockError:
            raise VpnError('storage_failed') from None
        self._stamp, self._unsaved = self._stat(), False

    def reload(self) -> None:
        """Reload peer storage from disk without losing listeners or clock state."""
        with self._lock:
            if not (self.path.exists() or self.path.is_symlink()):
                return
            snapshot = (
                self._high_water,
                self._enabled,
                self._host_private_key,
                self._host_public_key,
                self._listen_port,
                self._peers,
                self._pending,
                self._consumed,
                self._expired_tickets,
                self._journal,
                self._offer,
            )
            old_high_water, self._unsaved = self._high_water, False
            self._enabled = False
            self._peers = {}
            self._pending = {}
            self._consumed = set()
            self._expired_tickets = set()
            self._journal = deque(maxlen=JOURNAL_MAX)
            self._offer = None
            try:
                self._load()
                if old_high_water > self._high_water:
                    self._high_water = old_high_water
            except Exception:
                (
                    self._high_water,
                    self._enabled,
                    self._host_private_key,
                    self._host_public_key,
                    self._listen_port,
                    self._peers,
                    self._pending,
                    self._consumed,
                    self._expired_tickets,
                    self._journal,
                    self._offer,
                ) = snapshot
                raise

    def sync(self) -> None:
        """Take over what another process has changed in the file. Whom it has shut out loses the connection now."""
        with self._lock:
            stamp = self._stat()
            if stamp is None or stamp == self._stamp:
                return
            before = {pid for pid, record in self._peers.items() if record.state == 'active'}
            try:
                self.reload()
            except VpnError:
                if not self.in_use:
                    raise
                return                          # An open gate keeps the list it has: its time still ends, and it can be closed.
            gone = [pid for pid in before if pid not in self._peers or self._peers[pid].state != 'active']
        self._notify_revoked(gone)

    @property
    def in_use(self) -> bool:
        """Whether a running gate asks this object who may come in."""
        return bool(self._revoke_listeners)

    def add_revoke_listener(self, callback) -> None:
        with self._lock:
            if callback not in self._revoke_listeners:
                self._revoke_listeners.append(callback)

    def remove_revoke_listener(self, callback) -> None:
        with self._lock:
            if callback in self._revoke_listeners:
                self._revoke_listeners.remove(callback)

    def _notify_revoked(self, peer_ids: list[str]) -> None:
        if not peer_ids:
            return
        with self._lock:
            listeners = tuple(self._revoke_listeners)
        for pid in peer_ids:
            for callback in listeners:
                try:
                    callback(pid)
                except Exception:
                    pass

    def _allocate_ip(self) -> str:
        used = {record.peer_ip for record in self._peers.values() if record.state in ('pending', 'active')}
        for host in TUNNEL_SUBNET.hosts():
            text = str(host)
            if text != HOST_TUNNEL_IP and text not in used:
                return text
        raise VpnError('no_address')

    def _live_count(self) -> int:
        return sum(1 for record in self._peers.values() if record.state in ('pending', 'active'))

    def _sweep_locked(self, now: float) -> list[str]:
        changed = False
        dropped: list[str] = []
        for digest, pending in tuple(self._pending.items()):
            if now >= pending.invite_expires_at:
                del self._pending[digest]
                changed = True
                record = self._peers.get(pending.peer_id)
                if record is not None and record.state == 'pending':
                    record.state = 'expired'
                    record.ended_at = now
                    record.gate_token = ''
                    self._expired_tickets.add(digest)
                    self._log(record.peer_id, 'invite_expired', now=now)
        for record in self._peers.values():
            if record.state == 'active' and now >= record.expires_at:
                record.state = 'expired'
                record.ended_at = now
                record.gate_token = ''
                dropped.append(record.peer_id)
                self._log(record.peer_id, 'expired', now=now)
                changed = True
        if changed:
            if self._live_count() == 0:
                self._enabled = False
            self._unsaved = True
        # Whoever only looks does not hold the lock of the file, and what he knows may be older than the file.
        if self._unsaved and getattr(self._holder, 'inside', False):
            self._save()
        return dropped

    @_alone
    def sweep(self) -> tuple[str, ...]:
        """Expire past-due pending invites and active peers, firing revocation hooks."""
        with self._lock:
            now = self._now()
            dropped = self._sweep_locked(now)
        self._notify_revoked(dropped)
        return tuple(dropped)

    @_alone
    def preview(
        self,
        preset: str,
        *,
        label: str = 'Peer',
        port: int | None = None,
        protocol: str = 'tcp',
        ports=None,
        ttl_seconds: int | None = None,
        invite_ttl_seconds: int = DEFAULT_INVITE_TTL,
        endpoint: str | None = None,
        relay_endpoint: str | None = None,
        outside_address: str | None = None,
        mapped: bool = False,
        method: str | None = None,
        protection: dict | None = None,
        persist: bool = True,
    ) -> dict:
        """Prepare a read-only preview and issue a single-use confirmation token."""
        if type(preset) is not str or preset not in PRESETS:
            raise VpnError('invalid_preset')
        spec = PRESETS[preset]
        clean_label = _clean_label(label)
        rules = resolve_ports(preset, port=port, protocol=protocol, ports=ports)
        ttl = spec.default_ttl if ttl_seconds is None else ttl_seconds
        if type(ttl) is not int or not MIN_TTL <= ttl <= MAX_TTL:
            raise VpnError('invalid_ttl')
        if type(invite_ttl_seconds) is not int or not MIN_INVITE_TTL <= invite_ttl_seconds <= MAX_INVITE_TTL:
            raise VpnError('invalid_invite_ttl')

        nat = assess_nat(
            outside_address=outside_address,
            mapped=mapped,
            method=method,
            relay_endpoint=relay_endpoint,
        )
        if endpoint is not None:
            ep_host, ep_port = _parse_endpoint(endpoint)
            chosen_endpoint = format_endpoint(ep_host, ep_port)
        elif nat.relay_endpoint is not None:
            chosen_endpoint = nat.relay_endpoint
        elif outside_address and portmap.address_kind(outside_address) == 'public':
            chosen_endpoint = format_endpoint(outside_address, self._listen_port)
        else:
            chosen_endpoint = format_endpoint('127.0.0.1', self._listen_port)

        conflicts = protection_conflicts(protection, bypasses_vpn=True)
        closed_scope = ['home_network'] if spec.full_tunnel else ['other_ports', 'home_network', 'internet']
        warnings = []
        if spec.full_tunnel:
            warnings.append('home_traffic_counts_twice')
            warnings.append('home_computer_must_stay_on')
        if nat.needs_relay:
            warnings.append('relay_needed_behind_nat')
        if conflicts:
            warnings.append('blocked_by_protection')

        with self._lock:
            now = self._now()
            token = _CONFIRM_PREFIX + secrets.token_urlsafe(24)
            token_hash = hashlib.sha256(b'pwb-peer-confirm-v1\0' + token.encode('ascii')).hexdigest()
            self._offer = _PreviewOffer(
                token_hash=token_hash,
                expires_at=now + PREVIEW_TTL,
                preset=preset,
                label=clean_label,
                ports=rules,
                full_tunnel=spec.full_tunnel,
                ttl_seconds=ttl,
                invite_ttl_seconds=invite_ttl_seconds,
                endpoint=chosen_endpoint,
                nat=nat,
                conflicts=conflicts,
            )
            if persist:
                self._save()
            return {
                'confirm': token,
                'expires_in': PREVIEW_TTL,
                'preset': preset,
                'label': clean_label,
                'ports': [r.to_dict() for r in rules],
                'full_tunnel': spec.full_tunnel,
                'ttl_seconds': ttl,
                'invite_ttl_seconds': invite_ttl_seconds,
                'endpoint': chosen_endpoint,
                'bypasses_vpn': True,
                'protection_conflicts': list(conflicts),
                'nat': nat.public(),
                'closed_scope': closed_scope,
                'warnings': warnings,
            }

    @_alone
    def create_invite(self, confirm_token: str, *, protection: dict | None = None) -> IssuedInvite:
        """Consume a preview confirmation token and issue a one-time sealed invitation."""
        if type(confirm_token) is not str or not _CONFIRM_RE.fullmatch(confirm_token):
            raise VpnError('confirmation_required')
        with self._lock:
            now = self._now()
            dropped = self._sweep_locked(now)
            offer, self._offer = self._offer, None
            token_hash = hashlib.sha256(b'pwb-peer-confirm-v1\0' + confirm_token.encode('ascii')).hexdigest()
            if offer is None or now >= offer.expires_at or not secrets.compare_digest(offer.token_hash, token_hash):
                if offer is not None:
                    self._save()
                raise VpnError('confirmation_required')
            conflicts = tuple(sorted(set(offer.conflicts) | set(protection_conflicts(protection, bypasses_vpn=True))))
            if conflicts:
                self._log(None, 'blocked_by_protection', now=now)
                self._save()
                raise VpnError('blocked_by_protection')
            if self._live_count() >= MAX_PEERS:
                raise VpnError('too_many_peers')

            peer_id = 'pr_' + secrets.token_hex(8)
            while peer_id in self._peers:
                peer_id = 'pr_' + secrets.token_hex(8)
            peer_ip = self._allocate_ip()
            priv_key, pub_key = generate_keypair()
            psk = generate_psk()
            gate_token = secrets.token_urlsafe(32)
            invite_expires_at = now + offer.invite_ttl_seconds
            access_expires_at = now + offer.ttl_seconds

            ticket = _TICKET_PREFIX + secrets.token_urlsafe(32)
            lookup_hex = _lookup_digest(ticket).hex()
            nonce = secrets.token_bytes(12)
            payload = json.dumps(
                {
                    'peer_id': peer_id,
                    'preset': offer.preset,
                    'ports': [p.to_dict() for p in offer.ports],
                    'full_tunnel': offer.full_tunnel,
                    'peer_ip': peer_ip,
                    'peer_private_key': priv_key,
                    'host_public_key': self._host_public_key,
                    'preshared_key': psk,
                    'gate_token': gate_token,
                    'endpoint': offer.endpoint,
                    'expires_at': access_expires_at,
                    'nat': offer.nat.public(),
                },
                separators=(',', ':'),
            ).encode('utf-8')
            if len(payload) > MAX_INVITE_BYTES:
                raise VpnError('invalid_request')
            aad = _invite_aad(peer_id, offer.preset, invite_expires_at, access_expires_at)
            ciphertext = _invite_cipher(ticket).encrypt(nonce, payload, aad)

            record = _PeerRecord(
                peer_id=peer_id,
                label=offer.label,
                preset=offer.preset,
                ports=offer.ports,
                full_tunnel=offer.full_tunnel,
                state='pending',
                peer_ip=peer_ip,
                peer_public_key=pub_key,
                peer_private_key=priv_key,
                preshared_key=psk,
                gate_token=gate_token,
                created_at=now,
                invite_expires_at=invite_expires_at,
                expires_at=access_expires_at,
                endpoint=offer.endpoint,
                nat=offer.nat.public(),
            )
            self._peers[peer_id] = record
            self._pending[lookup_hex] = _PendingInvite(
                lookup_hex=lookup_hex,
                peer_id=peer_id,
                preset=offer.preset,
                invite_expires_at=invite_expires_at,
                access_expires_at=access_expires_at,
                nonce_hex=nonce.hex(),
                ciphertext_hex=ciphertext.hex(),
            )
            self._enabled = True
            self._log(peer_id, 'issued', now=now)
            self._save()
        self._notify_revoked(dropped)
        return IssuedInvite(
            peer_id=peer_id,
            preset=offer.preset,
            ports=offer.ports,
            invite_expires_at=invite_expires_at,
            expires_at=access_expires_at,
            nat=offer.nat,
            _ticket=ticket,
        )

    @_alone
    def claim(self, ticket: str) -> ClaimedInvite:
        """Consume a one-time invitation ticket and return the friend's peer config."""
        if type(ticket) is not str or not _TICKET_RE.fullmatch(ticket):
            raise VpnError('invalid_invite')
        lookup_hex = _lookup_digest(ticket).hex()
        with self._lock:
            now = self._now()
            dropped = self._sweep_locked(now)
            if lookup_hex in self._consumed:
                self._log(None, 'claim_denied', now=now)
                self._save()
                raise VpnError('invite_already_used')
            if lookup_hex in self._expired_tickets:
                self._log(None, 'invite_expired', now=now)
                self._save()
                raise VpnError('invite_expired')
            pending = self._pending.get(lookup_hex)
            if pending is None:
                self._log(None, 'claim_denied', now=now)
                self._save()
                raise VpnError('invalid_invite')
            record = self._peers.get(pending.peer_id)
            if record is None:
                del self._pending[lookup_hex]
                self._save()
                raise VpnError('invalid_invite')
            if record.state == 'revoked':
                del self._pending[lookup_hex]
                self._save()
                raise VpnError('revoked')
            if now >= pending.invite_expires_at or record.state == 'expired':
                del self._pending[lookup_hex]
                self._expired_tickets.add(lookup_hex)
                if record.state == 'pending':
                    record.state = 'expired'
                    record.ended_at = now
                    record.gate_token = ''
                self._log(record.peer_id, 'invite_expired', now=now)
                self._save()
                raise VpnError('invite_expired')
            if record.state != 'pending':
                del self._pending[lookup_hex]
                self._save()
                raise VpnError('invite_already_used')

            aad = _invite_aad(pending.peer_id, pending.preset, pending.invite_expires_at, pending.access_expires_at)
            try:
                plaintext = _invite_cipher(ticket).decrypt(
                    bytes.fromhex(pending.nonce_hex),
                    bytes.fromhex(pending.ciphertext_hex),
                    aad,
                )
                data = json.loads(plaintext.decode('utf-8'))
            except (InvalidTag, ValueError, TypeError):
                self._log(record.peer_id, 'claim_denied', now=now)
                self._save()
                raise VpnError('invalid_invite') from None

            client_wg = render_client_wg(
                data['peer_private_key'],
                data['peer_ip'],
                data['host_public_key'],
                data['preshared_key'],
                data['endpoint'],
                full_tunnel=bool(data['full_tunnel']),
                host_ip=HOST_TUNNEL_IP,
            )
            client_link = render_client_link(
                data['peer_private_key'],
                data['peer_ip'],
                data['host_public_key'],
                data['preshared_key'],
                data['endpoint'],
                label=record.label,
                full_tunnel=bool(data['full_tunnel']),
                host_ip=HOST_TUNNEL_IP,
            )

            del self._pending[lookup_hex]
            self._consumed.add(lookup_hex)
            record.state = 'active'
            record.claimed_at = now
            self._log(record.peer_id, 'claimed', now=now)
            self._save()

            hint = None
            if data['preset'] == 'minecraft_java' and data['ports']:
                hint = f"{HOST_TUNNEL_IP}:{data['ports'][0]['port']}"
            elif data['preset'] == 'minecraft_bedrock' and data['ports']:
                hint = f"{HOST_TUNNEL_IP}:{data['ports'][0]['port']}"

            claimed = ClaimedInvite(
                peer_id=data['peer_id'],
                preset=data['preset'],
                ports=tuple(PortRule.from_dict(p) for p in data['ports']),
                full_tunnel=bool(data['full_tunnel']),
                expires_at=float(data['expires_at']),
                host_tunnel_ip=HOST_TUNNEL_IP,
                peer_tunnel_ip=data['peer_ip'],
                client_wg=client_wg,
                gate_token=data['gate_token'],
                nat=data.get('nat', {}),
                minecraft_lan_hint=hint,
                client_link=client_link,
            )
        self._notify_revoked(dropped)
        return claimed

    @_alone
    def revoke(self, peer_id: str) -> bool:
        """Immediately revoke one pending or active peer and fire drop listeners."""
        if type(peer_id) is not str or not _PEER_ID_RE.fullmatch(peer_id):
            raise VpnError('invalid_peer_id')
        with self._lock:
            now = self._now()
            record = self._peers.get(peer_id)
            if record is None:
                raise VpnError('peer_not_found')
            if record.state == 'revoked':
                return False
            record.state = 'revoked'
            record.ended_at = now
            record.gate_token = ''
            for digest, pending in tuple(self._pending.items()):
                if pending.peer_id == peer_id:
                    del self._pending[digest]
            self._log(peer_id, 'revoked', now=now)
            if self._live_count() == 0:
                self._enabled = False
            self._save()
        self._notify_revoked([peer_id])
        return True

    @_alone
    def revoke_all(self) -> int:
        """Revoke every pending and active peer and disable the store."""
        revoked: list[str] = []
        with self._lock:
            now = self._now()
            for record in self._peers.values():
                if record.state in ('pending', 'active'):
                    record.state = 'revoked'
                    record.ended_at = now
                    record.gate_token = ''
                    revoked.append(record.peer_id)
            self._pending.clear()
            self._enabled = False
            self._offer = None
            if revoked:
                self._log(None, 'revoked_all', now=now)
            self._save()
        self._notify_revoked(revoked)
        return len(revoked)

    def authorize_gate(self, peer_id: str, token: str, protocol: str, port: int) -> bool:
        """Constant-time check whether a live peer may open one exact TCP/UDP port."""
        if (type(peer_id) is not str or not _PEER_ID_RE.fullmatch(peer_id)
                or type(token) is not str or not _GATE_TOKEN_RE.fullmatch(token)
                or protocol not in ('tcp', 'udp')
                or type(port) is not int or not 1 <= port <= 65535):
            return False
        dropped: list[str] = []
        allowed = False
        with self._lock:
            now = self._now()
            dropped = self._sweep_locked(now)
            record = self._peers.get(peer_id)
            if record is not None and record.state == 'active' and now < record.expires_at and record.gate_token:
                if hmac.compare_digest(record.gate_token, token):
                    if PortRule(protocol, port) in record.ports:
                        allowed = True
        if dropped:
            self._notify_revoked(dropped)
        return allowed

    def active_wg_config(self) -> str:
        """Render the host WireGuard configuration containing only active non-expired peers."""
        with self._lock:
            now = self._now()
            dropped = self._sweep_locked(now)
            active = [
                (record.peer_public_key, record.preshared_key, record.peer_ip)
                for record in self._peers.values()
                if record.state == 'active' and now < record.expires_at
            ]
            cfg = render_host_wg(self._host_private_key, self._listen_port, active, host_ip=HOST_TUNNEL_IP)
        self._notify_revoked(dropped)
        return cfg

    def status(self) -> dict:
        """JSON-safe summary with zero private keys, PSKs, gate tokens, or tickets."""
        with self._lock:
            now = self._now()
            dropped = self._sweep_locked(now)
            peers = [record.public() for record in self._peers.values()]
            summary = {
                'enabled': self._enabled,
                'host_tunnel_ip': HOST_TUNNEL_IP,
                'listen_port': self._listen_port,
                'counts': {
                    'pending': sum(1 for p in peers if p['state'] == 'pending'),
                    'active': sum(1 for p in peers if p['state'] == 'active'),
                    'revoked': sum(1 for p in peers if p['state'] == 'revoked'),
                    'expired': sum(1 for p in peers if p['state'] == 'expired'),
                },
                'peers': peers,
            }
        self._notify_revoked(dropped)
        return summary

    def journal(self, limit: int = 50) -> list[dict]:
        """Return bounded opaque journal entries without secrets."""
        if type(limit) is not int or not 1 <= limit <= JOURNAL_MAX:
            limit = min(max(int(limit) if type(limit) is int else 50, 1), JOURNAL_MAX)
        with self._lock:
            return [dict(row) for row in list(self._journal)[-limit:]]


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, '{"ok":false,"code":"invalid_arguments","message":"Use peers --help."}\n')


def _default_data_dir() -> Path:
    from proxy_workbench.base import paths
    return paths.data_dir()


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(prog='proxy-workbench peers', description=__doc__, allow_abbrev=False)
    parser.add_argument('--data', default=None, help='data directory override')
    parser.add_argument('--json', action='store_true', help='print JSON')
    commands = parser.add_subparsers(dest='operation', required=True)

    for name, text in (
        ('presets', 'list built-in presets and exact port sets'),
        ('status', 'show current peer states without secrets'),
        ('preview', 'review an invitation before creating it'),
        ('invite', 'create a one-time invitation from a preview token'),
        ('claim', 'consume a one-time invitation ticket'),
        ('revoke', 'revoke one peer immediately'),
        ('revoke-all', 'revoke all peers and disable access'),
        ('wg-host', 'print host WireGuard config for active peers'),
        ('nat-check', 'explain whether direct port access or a relay is needed'),
    ):
        sub = commands.add_parser(name, help=text, allow_abbrev=False)
        sub.add_argument('--data', default=argparse.SUPPRESS)
        sub.add_argument('--json', action='store_true', default=argparse.SUPPRESS)
        if name == 'preview':
            sub.add_argument('--preset', required=True, choices=tuple(PRESETS))
            sub.add_argument('--label', default='Peer')
            sub.add_argument('--port', type=int, default=None)
            sub.add_argument('--protocol', default='tcp', choices=('tcp', 'udp', 'both'))
            sub.add_argument('--ttl', type=int, default=None)
            sub.add_argument('--invite-ttl', type=int, default=DEFAULT_INVITE_TTL)
            sub.add_argument('--endpoint', default=None)
            sub.add_argument('--relay', default=None)
            sub.add_argument('--outside-address', default=None)
            sub.add_argument('--mapped', action='store_true')
        elif name == 'invite':
            sub.add_argument('--confirm', required=True)
        elif name == 'claim':
            group = sub.add_mutually_exclusive_group(required=True)
            group.add_argument('--ticket', default=None)
            group.add_argument('--ticket-stdin', action='store_true')
        elif name == 'revoke':
            sub.add_argument('--peer', required=True)
        elif name == 'nat-check':
            sub.add_argument('--outside-address', default=None)
            sub.add_argument('--mapped', action='store_true')
            sub.add_argument('--relay', default=None)
    return parser


def _execute(args) -> dict:
    op = args.operation
    if op == 'presets':
        return {'presets': [spec.public() for spec in PRESETS.values()]}
    if op == 'nat-check':
        return {'nat': assess_nat(
            outside_address=args.outside_address,
            mapped=args.mapped,
            relay_endpoint=args.relay,
        ).public()}
    data_dir = Path(args.data) if args.data else _default_data_dir()
    store = PeerStore(data_dir)
    if op == 'status':
        return store.status()
    if op == 'preview':
        return store.preview(
            args.preset,
            label=args.label,
            port=args.port,
            protocol=args.protocol,
            ttl_seconds=args.ttl,
            invite_ttl_seconds=args.invite_ttl,
            endpoint=args.endpoint,
            relay_endpoint=args.relay,
            outside_address=args.outside_address,
            mapped=args.mapped,
        )
    if op == 'invite':
        issued = store.create_invite(args.confirm)
        return {**issued.public(), 'ticket': issued.take()}
    if op == 'claim':
        if args.ticket_stdin:
            raw = sys.stdin.readline(512).strip()
        else:
            raw = args.ticket
        claimed = store.claim(raw)
        return {**claimed.public(), 'client_wg': claimed.client_wg, 'gate_token': claimed.gate_token}
    if op == 'revoke':
        return {'peer_id': args.peer, 'revoked': store.revoke(args.peer)}
    if op == 'revoke-all':
        return {'revoked_count': store.revoke_all()}
    if op == 'wg-host':
        return {'config': store.active_wg_config()}
    raise VpnError('invalid_request')


def _print_result(report: dict, as_json: bool) -> None:
    if as_json:
        print(json.dumps(report, sort_keys=True))
        return
    if not report['ok']:
        print(report['message'], file=sys.stderr)
        return
    op = report['operation']
    if op == 'presets':
        for item in report['presets']:
            ports = ', '.join(f"{p['protocol']}/{p['port']}" for p in item['default_ports']) or ('full tunnel' if item['full_tunnel'] else 'custom')
            print(f"{item['id']:<18} {ports}")
    elif op == 'nat-check':
        nat = report['nat']
        print(f"mode={nat['mode']} reason={nat['reason']} recommendation={nat['recommendation'] or '-'}")
    elif op == 'preview':
        ports = ', '.join(f"{p['protocol']}/{p['port']}" for p in report['ports']) or 'full tunnel'
        print(f"Preset: {report['preset']} ({ports})")
        print(f"NAT: {report['nat']['mode']} ({report['nat']['reason']})")
        print(f"Confirm token (expires in {report['expires_in']}s): {report['confirm']}")
    elif op == 'invite':
        print(f"Peer: {report['peer_id']} ({report['preset']})")
        print(f"One-time ticket: {report['ticket']}")
    elif op == 'claim':
        print(report['client_wg'], end='')
    elif op == 'wg-host':
        print(report['config'], end='')
    elif op == 'revoke':
        print(f"revoked={report['revoked']} peer={report['peer_id']}")
    elif op == 'revoke-all':
        print(f"revoked_count={report['revoked_count']}")
    else:
        counts = report['counts']
        print(f"enabled={report['enabled']} active={counts['active']} pending={counts['pending']} revoked={counts['revoked']} expired={counts['expired']}")


def main(argv=None) -> int:
    args = _parser().parse_args(argv)
    try:
        report = {'ok': True, 'operation': args.operation, **_execute(args)}
    except (VpnError, KeyboardInterrupt) as exc:
        code = exc.code if isinstance(exc, VpnError) and exc.code in _ERRORS else 'invalid_request'
        report = {'ok': False, 'operation': args.operation, 'code': code, 'message': _ERRORS[code]}
    _print_result(report, args.json)
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())

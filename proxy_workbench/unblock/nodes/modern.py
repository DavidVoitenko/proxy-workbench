"""Protection settings shared by link, subscription and profile readers."""
from __future__ import annotations

import re

from .model import UnblockError, host, port


HYBRID = 'support-x25519mlkem768'
_NAMES = {'ss': 'Shadowsocks', 'ssr': 'ShadowsocksR', 'vmess': 'VMess', 'vless': 'VLESS', 'trojan': 'Trojan',
          'hysteria2': 'Hysteria 2', 'hysteria': 'Hysteria', 'anytls': 'AnyTLS', 'mieru': 'Mieru',
          'wireguard': 'WireGuard', 'naive': 'NaiveProxy', 'snell': 'Snell'}


def reality_flag(values):
    """Neither core verifies ML-DSA. Never quietly discard a requested signature check."""
    hybrid = None
    for name, value in values.items():
        name = str(name).lower().replace('-', '').replace('_', '')
        if name in ('pqv', 'mldsa65verify', 'mldsa65', 'mldsa65publickey') and value not in (None, ''):
            raise UnblockError('unsupported_security')
        if name == 'supportx25519mlkem768':
            hybrid = value
    return hybrid


def check_download(down):
    if 'server' in down:
        down['server'] = host(down['server'])
    if 'port' in down:
        down['port'] = port(down['port'])


def check_naive(o):
    if o.setdefault('protocol', 'https') not in ('https', 'quic'):
        raise UnblockError('unsupported_security')
    if not o.get('username') or not o.get('password') or ':' in o['username']:
        raise UnblockError('invalid_credentials')
    if o.get('udp-over-tcp-version', 1) not in (1, 2) or o.get('udp') and not o.get('udp-over-tcp'):
        raise UnblockError('invalid_field', 'udp-over-tcp')
    if o.get('insecure-concurrency', 0) > 16:
        raise UnblockError('invalid_field', 'insecure-concurrency')


def check_awg(awg):
    if 'jmax' in awg and awg.get('jmin', 0) > awg['jmax']:
        raise UnblockError('invalid_field', 'amnezia-wg-option')
    ranges = []
    for field in ('h1', 'h2', 'h3', 'h4'):
        if field in awg:
            first, _, last = awg[field].partition('-')
            low, high = int(first), int(last or first)
            if not low <= high < 1 << 32 or any(low <= end and start <= high for start, end in ranges):
                raise UnblockError('invalid_field', field)
            ranges.append((low, high))


def hop_interval(value):
    match = re.fullmatch(r'([0-9]{1,9})s?(?:-([0-9]{1,9})s?)?', value.lower())
    if not match or not 0 < int(match[1]) <= int(match[2] or match[1]):
        raise UnblockError('invalid_field', 'hop-interval')
    return '-'.join(filter(None, match.groups()))


def download_unverified(o):
    down = (o.get('xhttp-opts') or {}).get('download-settings') or {}
    if not down:
        return False
    if down.get('tls') is False:
        return True
    if (down.get('reality-opts', o.get('reality-opts')) or {}).get('public-key'):
        return False
    return bool(down.get('skip-cert-verify', o.get('skip-cert-verify')) and
                not down.get('fingerprint', o.get('fingerprint')))


def warning(node):
    """A closed code. User-chosen names and secrets never enter the method label."""
    o, kind = node.options, node.kind
    cipher = str(o.get('cipher', '')).lower()
    if cipher.startswith('rc4'):
        return 'rc4'
    if kind == 'vmess' and o.get('alterId'):
        return 'legacy_vmess'
    if kind in ('ss', 'ssr') and cipher in ('none', 'dummy', 'plain'):
        return 'not_encrypted'
    if kind == 'snell' and o.get('mode') == 'unsafe-raw':
        return 'not_encrypted'
    if kind == 'vless' and o.get('encryption') not in (None, '', 'none'):
        return None
    if kind in ('vless', 'trojan', 'anytls', 'http', 'socks5') or kind == 'vmess' and cipher in ('none', 'zero'):
        down = (o.get('xhttp-opts') or {}).get('download-settings') or {}
        # ShadowTLS imitates a handshake. Only the inner protocol can protect the payload.
        if node.security == 'none' or down.get('tls') is False or o.get('shadow-tls-opts'):
            return 'not_encrypted'
    return None


def method(node):
    """Only protocol names and fixed descriptors, never arbitrary imported text."""
    o, kind = node.options, node.kind
    parts = [_NAMES.get(kind, kind.upper())]
    if kind == 'ss' and str(o.get('cipher', '')).startswith('2022-'):
        parts[0] += ' 2022'
    if kind == 'tuic':
        parts[0] += ' v4' if o.get('token') else ' v5'
    if kind == 'naive':
        parts.append('QUIC' if node.over_udp else 'HTTPS')
    if kind == 'vless' and str(o.get('encryption', '')).startswith('mlkem768x25519plus.'):
        parts.append('ML-KEM-768 + X25519')
    if kind == 'hysteria2' and o.get('obfs') in ('salamander', 'gecko'):
        parts.append(o['obfs'].title())
    awg = o.get('amnezia-wg-option')
    if awg:
        parts[0] = 'AmneziaWG'
        if awg.get('version') == 3:
            parts[0] += ' 3'
        elif any(key in awg for key in ('j1', 'j2', 'j3', 'itime')):
            parts[0] += ' 1.5'
        elif awg.get('version') == 2 or any('-' in str(awg.get(key, '')) for key in ('h1', 'h2', 'h3', 'h4')):
            parts[0] += ' 2.0'
    if node.security == 'reality':
        parts.append('REALITY')
        if o['reality-opts'].get(HYBRID):
            parts.append('X25519MLKEM768')
    if node.transport == 'xhttp':
        mode = (o.get('xhttp-opts') or {}).get('mode')
        parts.append('XHTTP' + (' ' + mode if mode in ('auto', 'stream-one', 'stream-up', 'packet-up') else ''))
    shadow = o.get('shadow-tls-opts') or (o.get('plugin-opts') if o.get('plugin') == 'shadow-tls' else None)
    if shadow:
        parts.append('ShadowTLS v3' if shadow.get('version') == 3 else 'ShadowTLS')
    if (o.get('ech-opts') or {}).get('enable'):
        parts.append('ECH')
    if o.get('client-fingerprint'):
        parts.append('uTLS')
    return ' + '.join(parts)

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
    pairs = values.items() if isinstance(values, dict) else values
    for name, value in pairs:
        name = str(name).lower().replace('-', '').replace('_', '')
        if name in ('pqv', 'mldsa65verify', 'mldsa65', 'mldsa65publickey') and value not in (None, ''):
            raise UnblockError('unsupported_security')
        if name == 'supportx25519mlkem768':
            if hybrid is not None and value != hybrid:
                raise UnblockError('invalid_reality')
            hybrid = value
    return hybrid


def check_download(down):
    down = dict(down)
    if down.get('server') is not None:
        down['server'] = host(down['server'])
    if down.get('port') is not None:
        down['port'] = port(down['port'])
    for name in ('certificate', 'private-key', 'shadow-tls-opts', 'restls-opts', 'jls-opts'):
        if down.get(name) or down.get(name.replace('-', '_')):
            raise UnblockError('unsupported_field', name)
    return down


def check_xhttp(o, down):
    # Mihomo refuses these combinations on first dial, even if its config check passed.
    alpn, reality = o.get('alpn'), o.get('reality-opts', {})
    if alpn == ['h3'] and reality:
        raise UnblockError('unsupported_transport')
    if down and down.get('alpn', alpn) == ['h3']:
        if not down.get('tls', o.get('tls')) or down.get('reality-opts', reality).get('public-key'):
            raise UnblockError('unsupported_transport')


def check_shadow(o):
    shadow = o.get('shadow-tls-opts') or {}
    if shadow.setdefault('version', 2) not in (1, 2, 3) or not shadow.get('password'):
        raise UnblockError('invalid_plugin')
    if o.get('reality-opts') or o['type'] in ('vless', 'vmess') and not o.get('tls'):
        raise UnblockError('unsupported_security')
    if o.get('network') == 'mkcp' or o.get('network') == 'xhttp' and (
            o.get('alpn') == ['h3'] or o.get('xhttp-opts', {}).get('download-settings')):
        raise UnblockError('unsupported_transport')


def naive_fields(given, allowed):
    # Unrecognised CA, TLS and header settings cannot be dropped from a Naive profile.
    if given.keys() - allowed:
        raise UnblockError('unsupported_field', 'naive')


def check_naive(o):
    if o.setdefault('protocol', 'https') not in ('https', 'quic'):
        raise UnblockError('unsupported_security')
    if not o.get('username') or not o.get('password') or ':' in o['username']:
        raise UnblockError('invalid_credentials')
    if o.get('udp-over-tcp-version', 1) not in (1, 2) or o.get('udp') and not o.get('udp-over-tcp'):
        raise UnblockError('invalid_field', 'udp-over-tcp')
    if o.get('insecure-concurrency', 0) > 16:
        raise UnblockError('invalid_field', 'insecure-concurrency')


_TAG = re.compile(r'<(b|rc|rd|r|t|c|wt)(?:\s+([^<>\s]+))?>')


def signature(value, limit, *, native=False):
    """Tags of an AmneziaWG packet. Only the core handles waits and odd-length hex."""
    if type(value) is not str or len(value) > 8192:
        raise UnblockError('invalid_field')
    text = re.sub(r'>\s+<', '><', value.strip())
    tags, size, wait = _TAG.findall(text), 0, 0
    if not tags or _TAG.sub('', text) or any([t for t, _ in tags].count(once) > 1 for once in 'tc'):
        raise UnblockError('invalid_field')
    for tag, value in tags:
        if tag == 'b' and re.fullmatch(r'0[xX][0-9A-Fa-f]+', value) and (native or len(value) % 2 == 0):
            size += (len(value) - 1) // 2
        elif tag in ('r', 'rc', 'rd') and re.fullmatch(r'[1-9][0-9]{0,3}', value) and int(value) <= 1000:
            size += int(value)
        elif tag in 'tc' and not value:
            size += 8
        elif native and tag == 'wt' and re.fullmatch(r'[0-9]{1,4}', value):
            wait += int(value)
        else:
            raise UnblockError('invalid_field')
    if size > limit or wait > 5000:
        raise UnblockError('invalid_field')
    return tags


def check_awg(awg):
    low, high = awg.get('jmin', 0), awg.get('jmax', 0)
    # The v1/v2 device increments a fixed junk size before checking the segment limit.
    if awg.get('jc', 0) > 128 or low > high or high + (low == high) >= 65535:
        raise UnblockError('invalid_field', 'amnezia-wg-option')
    for index, header in enumerate((148, 92, 64, 32), 1):
        if awg.get(f's{index}', 0) + header >= 65535:
            raise UnblockError('invalid_field', f's{index}')
    if awg.get('version') != 3:
        for prefix, count in (('i', 5), ('j', 3)):
            for index in range(1, count + 1):
                field = f'{prefix}{index}'
                if field in awg:
                    if index > 1 and f'{prefix}{index - 1}' not in awg:
                        raise UnblockError('invalid_field', field)
                    signature(awg[field], 65507, native=True)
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


def hop_seconds(value):
    """Only whole seconds survive conversion to Mihomo, including e.g. 1m30s."""
    if value is None:
        return None
    if type(value) is int and 0 < value < 10**9:
        return value
    if type(value) is str and re.fullmatch(r'(?:[0-9]{1,9}(?:\.[0-9]{1,3})?(?:ms|h|m|s)){1,4}', value):
        total = 0
        for whole, fraction, unit in re.findall(r'([0-9]+)(?:\.([0-9]+))?(ms|h|m|s)', value):
            thousandths = int(whole) * 1000 + int(fraction.ljust(3, '0'))
            total += thousandths * {'h': 3600000, 'm': 60000, 's': 1000, 'ms': 1}[unit]
        if 0 < total < 10**15 and total % 1000000 == 0:
            return total // 1000000
    raise UnblockError('invalid_field', 'hop-interval')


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
    if kind == 'naive':
        return 'unsupported_version'
    if cipher.startswith('rc4'):
        return 'rc4'
    if kind == 'vmess' and o.get('alterId'):
        return 'legacy_vmess'
    return 'not_encrypted' if unencrypted(node) else None


def unencrypted(node):
    o, kind = node.options, node.kind
    cipher = str(o.get('cipher', '')).lower()
    if kind in ('ss', 'ssr') and cipher in ('none', 'dummy', 'plain'):
        return True
    if kind == 'snell' and o.get('mode') == 'unsafe-raw':
        return True
    if kind == 'vless' and o.get('encryption') not in (None, '', 'none'):
        return False
    if kind in ('vless', 'trojan', 'anytls', 'http', 'socks5') or kind == 'vmess' and cipher in ('none', 'zero'):
        down = (o.get('xhttp-opts') or {}).get('download-settings') or {}
        # ShadowTLS imitates a handshake. Only the inner protocol can protect the payload.
        if node.security == 'none' or down.get('tls') is False or o.get('shadow-tls-opts'):
            return True
    return False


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
    if node.security != 'reality' and (o.get('ech-opts') or {}).get('enable'):
        parts.append('ECH')
    if o.get('client-fingerprint') and (node.security != 'none' or shadow or
                                        o.get('plugin-opts', {}).get('tls')):
        parts.append('uTLS')
    return ' + '.join(parts)

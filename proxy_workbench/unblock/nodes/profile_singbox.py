"""The same choices as a sing-box profile for a phone: sing-box, Hiddify, Karing.

Needs sing-box 1.12 or newer: typed DNS servers, AnyTLS and TLS fragmentation
appeared there. By default only fields of 1.12.0 are written, and none that
1.14 removed. Pass target_114=True to opt into the newer outbound fields.

1.15 has new words for two things and drops the old ones in 1.17 (its file
experimental/deprecated/constants.go): how the TLS handshake is divided, and the
networks behind a WireGuard server. A profile for a program of an unknown age
keeps the old words, which 1.12 to 1.16 read. `version` is the version of the
program that asks for the profile, and then it gets the words of its own time.

Differences from the Mihomo profile that come from sing-box itself:

* it has no fallback or balancing group, so every automatic strategy becomes a
  latency test. Before 1.14 a node that stopped answering is only left at the
  next test, so a short list is tested more often than `interval` says;
* 1.12 drops UDP that a program sends by name through WireGuard, 1.13 does not;
* it has no local desync port. `desync_port` turns on the built-in splitting of
  the TLS handshake for the traffic that stays outside the VPN;
* `direct_countries` works by top-level domain only. A GeoIP list would have to
  be downloaded, and `apps` are Android package names here.

A TUN inbound is always present: on a phone it is the only way in.

sing-box sends every datagram of one local socket the way of the first, like
Mihomo. A direct way for a near address would take the later ones past the VPN,
and a web page can arrange that order. So the phone itself keeps its own network
outside the TUN, which casting needs, and UDP that still comes in for a private
address is refused.
"""
from __future__ import annotations

import base64
import binascii
from dataclasses import dataclass, field
import re
from typing import NamedTuple

from . import modern, profile
from .model import UnblockError


MIN_VERSION = '1.12.0'
DIRECT = 'DIRECT'
#: Addresses of the TUN and of the answers for names. None of them is in a network that stays outside.
_TUN, _FAKE, _FAKE6 = ['198.19.0.1/30', 'fcfe:dcba:9876::1/126'], '198.18.0.0/16', 'fc00::/18'
#: The private networks of `profile`, but only the half of fc00::/7 that anybody uses.
_OUTSIDE = [item if item != 'fc00::/7' else 'fd00::/8' for item in profile.PRIVATE_NETWORKS]
#: uTLS names of sing-box. Mihomo has more, with a version at the end.
_BROWSERS = ('chrome', 'firefox', 'edge', 'safari', '360', 'qq', 'ios', 'android', 'randomized', 'random')
_SS_CIPHERS = frozenset(
    'none aes-128-gcm aes-192-gcm aes-256-gcm chacha20-ietf-poly1305 xchacha20-ietf-poly1305 '
    '2022-blake3-aes-128-gcm 2022-blake3-aes-256-gcm 2022-blake3-chacha20-poly1305 aes-128-ctr aes-192-ctr '
    'aes-256-ctr aes-128-cfb aes-192-cfb aes-256-cfb rc4-md5 chacha20-ietf xchacha20'.split())
_VMESS_CIPHERS = frozenset(('auto', 'none', 'zero', 'aes-128-cfb', 'aes-128-gcm', 'chacha20-poly1305'))
_FAMILIES = {'ipv4': 'ipv4_only', 'ipv6': 'ipv6_only', 'ipv4-prefer': 'prefer_ipv4', 'ipv6-prefer': 'prefer_ipv6'}
_MUX = ('h2mux', 'smux', 'yamux')
_PACKAGE = re.compile(r'[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+\Z')


class Skipped(NamedTuple):
    name: str
    kind: str
    code: str


@dataclass(frozen=True)
class Rendered:
    """`config` holds account data. `skipped` lists nodes this program cannot use, with the reason."""

    config: dict = field(repr=False)
    skipped: tuple = ()


def _seconds(value):
    return f'{int(value)}s'


def _mbps(value):
    """Mihomo writes '30 Mbps', '30' or '4 MBps'."""
    found = re.fullmatch(r'(\d+)\s*(?:([KMGT]?)([Bb])ps)?', str(value).strip())
    if not found:
        return None
    if not found[3]:
        return int(found[1])
    scale = {'': 1, 'K': 10**3, 'M': 10**6, 'G': 10**9, 'T': 10**12}[found[2]] * (8 if found[3] == 'B' else 1)
    return max(1, int(found[1]) * scale // 10**6)


def _refuse_checks(settings):
    """Certificate checks without an equivalent. Mihomo pins the certificate, sing-box pins its key."""
    if settings.get('fingerprint'):
        raise UnblockError('unsupported_pin')       # Dropping the pin would hide a substitution.
    if settings.get('name-cert-verify'):
        raise UnblockError('unsupported_tls')


def _tls(node, options, first, server_name=None, quic=False):
    given = node.options
    if node.security == 'none':
        return {}
    _refuse_checks(given)
    tls = {'enabled': True}
    if node.sni or server_name:
        tls['server_name'] = node.sni or server_name
    if given.get('disable-sni'):
        tls['disable_sni'] = True
    if given.get('skip-cert-verify') is True:
        tls['insecure'] = True
    if given.get('alpn'):
        tls['alpn'] = list(given['alpn'])
    reality = given.get('reality-opts')
    ech = given.get('ech-opts') or {}
    if ech.get('enable') and not reality:               # Mihomo ignores the pair, sing-box refuses it
        tls['ech'] = {'enabled': True}
        if ech.get('query-server-name'):
            tls['ech']['query_server_name'] = ech['query-server-name']
        if ech.get('config'):
            tls['ech']['config'] = ['-----BEGIN ECH CONFIGS-----', ech['config'], '-----END ECH CONFIGS-----']
    if quic:
        return {'tls': tls}
    browser = given.get('client-fingerprint') or ''
    if reality:
        if reality.get(modern.HYBRID):
            # sing-box has no equivalent REALITY switch. Its uTLS hello selects the groups.
            raise UnblockError('unsupported_security')
        tls['reality'] = {'enabled': True, 'public_key': reality['public-key'],
                          'short_id': str(reality.get('short-id', ''))}
    if reality or browser not in ('', 'none'):
        known = next((name for name in _BROWSERS if browser.lower().startswith(name)), 'chrome')
        tls['utls'] = {'enabled': True, 'fingerprint': known}
    if first and options.fragment and profile.fragmentable(node):
        tls['record_fragment' if options.fragment == 'record' else 'fragment'] = True
    return {'tls': tls}


def _first(value, default=''):
    return (value[0] if value else default) if isinstance(value, list) else value or default


def _path(value, code='unsupported_transport'):
    """sing-box sends '?' as '%3F', so an address with a query would reach nothing."""
    path = _first(value, '/')
    if '?' in path or '#' in path:
        raise UnblockError(code)
    if profile.BAD_ESCAPE.search(path):
        raise UnblockError('invalid_field')
    return path


def _service(name):
    """The name between the slashes. Mihomo takes `/a/Tun` as the whole path, and `//Tun` when there is no name."""
    if not name.startswith('/'):
        return name
    inner = re.fullmatch('/([^/]*)/Tun', name)
    if not inner:                       # sing-box always adds this end, and it escapes a slash.
        raise UnblockError('unsupported_transport')
    return inner[1]


def _headers(values):
    return {'Host' if key.lower() == 'host' else key: [*map(str, value)] if isinstance(value, list) else str(value)
            for key, value in (values or {}).items()}


def _transport(node):
    """The transport object and the server name that Mihomo would take from the Host header."""
    network = node.options.get('network', 'tcp')
    given = node.options.get(network + '-opts') or {}
    headers = _headers(given.get('headers'))
    if network == 'tcp':
        return {}, None
    if network == 'grpc':
        return {'type': 'grpc', 'service_name': _service(given.get('grpc-service-name', ''))}, None
    if network in ('h2', 'http'):
        if (network == 'h2') != (node.security != 'none'):
            # sing-box speaks HTTP/2 inside TLS and HTTP/1.1 without it. There is no other combination.
            raise UnblockError('unsupported_transport')
        result = {'type': 'http', 'path': _path(given.get('path'))}
        hosts = given.get('host') or headers.pop('Host', None)
        if hosts:
            result['host'] = hosts if isinstance(hosts, list) else [hosts]
        if network == 'http':
            result['method'] = given.get('method') or 'GET'
        return dict(result, **({'headers': headers} if headers else {})), None
    if network != 'ws':
        raise UnblockError('unsupported_transport')
    path, name = (given.get('path') or '/').partition('#')[0], _first(headers.get('Host')) or None
    early, header = given.get('max-early-data'), given.get('early-data-header-name')
    marker = re.search(r'([?&])ed=(\d+)(&|$)', path)
    if marker:                          # the Xray spelling that Mihomo also understands
        early, header = min(int(marker[2]), 65535), 'Sec-WebSocket-Protocol'
        path = path[:marker.start()] + (marker[1] + path[marker.end():] if marker[3] else '')
    path = _path(path)
    if given.get('v2ray-http-upgrade'):
        result = {'type': 'httpupgrade', 'path': path}      # has no early data
        if headers.pop('Host', None):
            result['host'] = name
    else:
        result = {'type': 'ws', 'path': path}
        if early:
            result.update(max_early_data=early, early_data_header_name=header or '')
    return dict(result, **({'headers': headers} if headers else {})), name


def _multiplex(node):
    mux = node.options.get('smux') or {}
    if not mux.get('enabled') or node.options.get('flow'):
        return {}
    result = {'enabled': True, 'protocol': mux.get('protocol') or 'h2mux'}
    if result['protocol'] not in _MUX:
        raise UnblockError('invalid_field')
    for source, name in (('max-connections', 'max_connections'), ('min-streams', 'min_streams'),
                         ('max-streams', 'max_streams'), ('padding', 'padding')):
        if mux.get(source):
            result[name] = mux[source]
    brutal = mux.get('brutal-opts') or {}
    if brutal.get('enabled'):
        up, down = _mbps(brutal.get('up')), _mbps(brutal.get('down'))
        if up and down:
            result['brutal'] = {'enabled': True, 'up_mbps': up, 'down_mbps': down}
    return {'multiplex': result}


def _v2ray(node, options, first):
    """VLESS, VMess and Trojan share the TLS, transport and multiplex parts."""
    given = node.options
    transport, name = _transport(node)
    result = dict(_tls(node, options, first, None if node.kind == 'trojan' else name), **_multiplex(node))
    if transport:
        result['transport'] = transport
        # The transport needs one HTTP version and picks it itself. A link often lists both.
        result.get('tls', {}).pop('alpn', None)
    if node.kind == 'trojan':
        if (given.get('ss-opts') or {}).get('enabled'):
            raise UnblockError('unsupported_encryption')
        return dict(result, password=given['password'])
    result['uuid'] = given['uuid']
    packets = given.get('packet-encoding')
    if packets in ('xudp', 'packetaddr', 'packet'):
        result['packet_encoding'] = 'xudp' if packets == 'xudp' else 'packetaddr'
    if node.kind == 'vmess':
        cipher = given.get('cipher') or 'auto'
        if cipher not in _VMESS_CIPHERS:
            raise UnblockError('unsupported_cipher')
        if cipher == 'auto' and given.get('skip-cert-verify'):
            cipher = 'aes-128-gcm'      # with TLS 'auto' means no encryption, and here TLS proves nothing
        result.update(security=cipher, alter_id=given.get('alterId') or 0)
        result.update({name: True for key, name in (('global-padding', 'global_padding'),
                                                   ('authenticated-length', 'authenticated_length'))
                       if given.get(key)})
        return result
    if given.get('encryption') not in (None, '', 'none'):
        raise UnblockError('unsupported_encryption')
    if given.get('flow'):
        if not given['flow'].startswith('xtls-rprx-vision'):
            raise UnblockError('unsupported_flow')
        result['flow'] = 'xtls-rprx-vision'
    return result


def _plugin_text(values):
    """SIP003 options. A backslash protects the separators."""
    return ';'.join(key if value is True else key + '=' + re.sub(r'([\\;=])', r'\\\1', str(value))
                    for key, value in values if value is not None and value is not False and value != '')


def _shadowsocks(node, options, first):
    given = node.options
    cipher = {'chacha20-poly1305': 'chacha20-ietf-poly1305', 'xchacha20-poly1305': 'xchacha20-ietf-poly1305',
              'aead_aes_128_gcm': 'aes-128-gcm', 'aead_aes_256_gcm': 'aes-256-gcm',
              'aead_chacha20_poly1305': 'chacha20-ietf-poly1305', 'plain': 'none'}.get(
                  given['cipher'].lower(), given['cipher'].lower())
    if cipher not in _SS_CIPHERS:
        raise UnblockError('unsupported_cipher')
    result = dict(method=cipher, password=given['password'], **_multiplex(node))
    if given.get('udp-over-tcp'):
        result['udp_over_tcp'] = {'enabled': True, 'version': given.get('udp-over-tcp-version') or 1}
    plugin, settings = given.get('plugin'), given.get('plugin-opts') or {}
    if plugin == 'obfs':
        result.update(plugin='obfs-local', plugin_opts=_plugin_text(
            [('obfs', settings.get('mode') or 'http'), ('obfs-host', settings.get('host'))]))
    elif plugin == 'v2ray-plugin':
        if any(settings.get(name) for name in ('skip-cert-verify', 'v2ray-http-upgrade', 'fingerprint', 'headers',
                                               'ech-opts', 'name-cert-verify')):
            raise UnblockError('unsupported_plugin')
        result.update(plugin='v2ray-plugin', plugin_opts=_plugin_text(
            [('mode', settings.get('mode') or 'websocket'), ('tls', settings.get('tls') is True),
             ('host', settings.get('host')), ('path', _path(settings.get('path'), 'unsupported_plugin')),
             ('mux', 0 if settings.get('mux') is False else 1)]))
    elif plugin == 'shadow-tls':
        _refuse_checks(settings)
        browser = given.get('client-fingerprint') or 'chrome'
        known = next((name for name in _BROWSERS if browser.lower().startswith(name)), 'chrome')
        cover = dict(type='shadowtls', version=settings.get('version') or 2, password=settings.get('password', ''),
                     tls={'enabled': True, 'server_name': settings.get('host', ''),
                          'utls': {'enabled': True, 'fingerprint': known}})
        if settings.get('alpn'):
            cover['tls']['alpn'] = list(settings['alpn'])
        if settings.get('skip-cert-verify') is True:
            cover['tls']['insecure'] = True
        result['cover'] = cover
    elif plugin:
        raise UnblockError('unsupported_plugin')
    return result


def _hysteria(node, options, first):
    given = node.options
    if given.get('protocol') not in (None, 'udp'):
        raise UnblockError('unsupported_transport')
    result = _quic(node, options, first)
    result['tls'].setdefault('alpn', ['hysteria'])
    result.update({name: given[key] for key, name in (('auth', 'auth'), ('auth-str', 'auth_str'), ('obfs', 'obfs'))
                   if given.get(key)})
    if not (result.get('up_mbps') and result.get('down_mbps')):
        raise UnblockError('invalid_field')         # The protocol does not work without both speeds.
    return result


def _hysteria2(node, options, first, target_114=False):
    given = node.options
    if given.get('realm-opts'):
        raise UnblockError('unsupported_transport')     # sing-box 1.14 brought it.
    result = _quic(node, options, first)
    if target_114 and 'hop_interval' in result and '-' in given['hop-interval']:
        result['hop_interval_max'] = _seconds(given['hop-interval'].split('-')[1])
    result['password'] = given.get('password', '')
    if given.get('obfs'):
        if given['obfs'] != 'salamander' and not (target_114 and given['obfs'] == 'gecko'):
            raise UnblockError('unsupported_obfs')
        result['obfs'] = {'type': given['obfs'], 'password': given.get('obfs-password', '')}
        if given['obfs'] == 'gecko':
            for key in ('min-packet-size', 'max-packet-size'):
                if 'obfs-' + key in given:
                    result['obfs'][key.replace('-', '_')] = given['obfs-' + key]
    return result


def _quic(node, options, first):
    """TLS, ports and speeds of both versions of Hysteria."""
    given = node.options
    result = _tls(node, options, first, quic=True)
    if given.get('ports'):
        ranges = [part.partition('-') for part in str(given['ports']).split(',')]
        result['server_ports'] = [f'{low}:{high or low}' for low, _, high in ranges]
        if given.get('hop-interval'):
            result['hop_interval'] = _seconds(str(given['hop-interval']).partition('-')[0])
    for key in ('up', 'down'):
        if given.get(key) and _mbps(given[key]):
            result[key + '_mbps'] = _mbps(given[key])
    return result


def _tuic(node, options, first):
    given = node.options
    if not given.get('uuid') or given.get('token'):
        raise UnblockError('unsupported_version')       # TUIC 4
    result = _tls(node, options, first, node.server, quic=True)
    result['tls'].setdefault('alpn', ['h3'])
    result.update(uuid=given['uuid'], password=given.get('password', ''))
    if given.get('ip'):
        result['server'] = given['ip']
    if given.get('congestion-controller') in ('cubic', 'new_reno', 'bbr'):
        result['congestion_control'] = given['congestion-controller']
    if given.get('udp-over-stream'):            # The two exclude each other.
        result['udp_over_stream'] = True
    elif given.get('udp-relay-mode') in ('native', 'quic'):
        result['udp_relay_mode'] = given['udp-relay-mode']
    if given.get('reduce-rtt'):
        result['zero_rtt_handshake'] = True
    if given.get('heartbeat-interval'):
        result['heartbeat'] = f"{int(given['heartbeat-interval'])}ms"
    return result


def _anytls(node, options, first):
    given = node.options
    if given.get('disable-reuse'):
        raise UnblockError('unsupported_field', 'disable-reuse')
    result = dict(_tls(node, options, first), password=given['password'])
    for key in ('idle-session-check-interval', 'idle-session-timeout'):
        if given.get(key):
            result[key.replace('-', '_')] = _seconds(given[key])
    if given.get('min-idle-session'):
        result['min_idle_session'] = given['min-idle-session']
    return result


def _ssh(node, options, first):
    given = node.options
    key = given.get('private-key')
    if key and 'PRIVATE KEY' not in key:
        raise UnblockError('local_key_file')            # a path on this computer means nothing elsewhere
    result = {'user': given.get('username') or 'root'}
    for name, value in (('password', given.get('password')), ('private_key', [key] if key else None),
                        ('private_key_passphrase', given.get('private-key-passphrase')),
                        ('host_key', given.get('host-key')),
                        ('host_key_algorithms', given.get('host-key-algorithms'))):
        if value:
            result[name] = value
    return result


def _plain_proxy(node, options, first):
    given = node.options
    result = {name: given[name] for name in ('username', 'password') if given.get(name)}
    if node.kind == 'socks5':
        if given.get('tls'):
            raise UnblockError('unsupported_tls')
        return dict(result, type='socks', version='5')
    if given.get('headers'):
        result['headers'] = _headers(given['headers'])
    return dict(result, **_tls(node, options, first))


def _wireguard(node, options, first, release=(0, 0)):
    given = node.options
    if given.get('amnezia-wg-option'):
        raise UnblockError('unsupported_amnezia')
    peer = {'address': node.server, 'port': node.port, 'public_key': given['public-key'],
            'allowed_ips': list(given.get('allowed-ips') or ('0.0.0.0/0', '::/0'))}
    if release >= _OLD_GONE and not (_EVERYTHING <= set(peer['allowed_ips'])):
        raise UnblockError('unsupported_field', 'allowed-ips')
    if given.get('pre-shared-key'):
        peer['pre_shared_key'] = given['pre-shared-key']
    if given.get('persistent-keepalive'):
        peer['persistent_keepalive_interval'] = given['persistent-keepalive']
    reserved = given.get('reserved')
    if isinstance(reserved, str):
        try:
            reserved = list(base64.b64decode(reserved, validate=True))
        except (binascii.Error, ValueError):
            raise UnblockError('invalid_field') from None
    if reserved:
        peer['reserved'] = reserved
    addresses = [text if '/' in text else text + ('/128' if ':' in text else '/32')
                 for text in (given.get('ip'), given.get('ipv6')) if text]
    result = {'address': addresses, 'private_key': given['private-key'], 'peers': [peer]}
    if given.get('mtu'):
        result['mtu'] = given['mtu']
    return result


def _naive(node, options, first):
    given = node.options
    if given.get('idle-timeout') or given.get('tunnel-timeout') or first and options.fragment:
        raise UnblockError('unsupported_field', 'naive')
    result = dict(_tls(node, options, first), username=given['username'], password=given['password'])
    if node.over_udp:
        result['quic'] = True
    if given.get('insecure-concurrency'):
        result['insecure_concurrency'] = given['insecure-concurrency']
    if given.get('udp-over-tcp') and profile.carries_udp(node):
        result['udp_over_tcp'] = {'enabled': True, 'version': given.get('udp-over-tcp-version', 1)}
    return result


def _absent(node, options, first):
    """ShadowsocksR left sing-box in 1.6, Snell came in 1.14, and Mieru and the four newest kinds were never there."""
    raise UnblockError('unsupported_protocol')


_CONVERTERS = {'vless': _v2ray, 'vmess': _v2ray, 'trojan': _v2ray, 'ss': _shadowsocks, 'hysteria': _hysteria,
               'hysteria2': _hysteria2, 'tuic': _tuic, 'anytls': _anytls, 'ssh': _ssh, 'socks5': _plain_proxy,
               'http': _plain_proxy, 'wireguard': _wireguard,
               **dict.fromkeys(('ssr', 'snell', 'mieru', 'openvpn', 'trusttunnel', 'shadowquic', 'sudoku'), _absent)}


def _convert(link, options, taken, target_114=False, release=(0, 0)):
    """The outbound of one node and, for ShadowTLS, the second one it goes through."""
    node, given = link.node, link.node.options
    if profile.is_local(node.server):
        raise UnblockError('local_only')                # a helper on this computer
    if given.get('shadow-tls-opts'):
        raise UnblockError('unsupported_plugin')
    if not target_114 and node.kind == 'naive':
        raise UnblockError('unsupported_version')
    if not target_114 and (given.get('ech-opts') or {}).get('query-server-name'):
        raise UnblockError('unsupported_ech')
    try:
        if node.kind == 'naive':
            body = _naive(node, options, link.via is None)
        elif target_114 and node.kind == 'hysteria2':
            body = _hysteria2(node, options, link.via is None, target_114=True)
        elif node.kind == 'wireguard':
            body = _wireguard(node, options, link.via is None, release=release)
        else:
            body = _CONVERTERS[node.kind](node, options, link.via is None)
    except UnblockError:
        raise
    except (KeyError, TypeError, ValueError, AttributeError):
        raise UnblockError('invalid_field') from None
    dial = {'detour': link.via} if link.via else {}
    if not link.via:
        if given.get('tfo'):
            dial['tcp_fast_open'] = True
        if given.get('mptcp'):
            dial['tcp_multi_path'] = True
        if given.get('ip-version') in _FAMILIES:
            dial['domain_resolver'] = {'server': 'dns-nodes', 'strategy': _FAMILIES[given['ip-version']]}
    if node.kind == 'wireguard':
        return [dict({'type': 'wireguard', 'tag': link.name}, **body, **dial)]
    address = {'server': body.pop('server', node.server), 'server_port': node.port}
    if 'server_ports' in body:
        del address['server_port']                      # the two conflict
    kind = body.pop('type', {'ss': 'shadowsocks'}.get(node.kind, node.kind))
    cover = body.pop('cover', None)
    main = {'type': kind, 'tag': link.name, **address, **body}
    if node.kind not in ('http', 'ssh', 'anytls', 'naive') and not profile.carries_udp(node):
        main['network'] = 'tcp'
    if cover is None:
        return [dict(main, **dial)]
    tag = link.name + ' ShadowTLS'
    while tag in taken:
        tag += '+'
    del main['server'], main['server_port']
    return [dict(main, detour=tag), dict({'type': cover.pop('type'), 'tag': tag}, **address, **cover, **dial)]


def _match(names=(), networks=(), apps=()):
    """Conditions of one list. Names and networks are alternatives inside one rule, packages are not."""
    result = {}
    if names:
        result['domain_suffix'] = list(names)
    if networks:
        result['ip_cidr'] = list(networks)
    packages = [item.strip() for item in apps if _PACKAGE.match(item.strip())
                and not item.strip().lower().endswith(('.exe', '.app'))]
    return [rule for rule in (result, {'package_name': packages} if packages else {}) if rule]


def _rules(route, options, open_tag, countries, pins=None):
    guard = route.readable and not options.allow_plain_http
    rules = [{'port': 53, 'action': 'hijack-dns'}]
    if options.mode != 'all' or profile.country_sites(options) or profile.pinned_sites(options):
        # Only where the name is unknown. A sniffed name replaces the one from DNS, and a program can put
        # any name into the handshake: a listed site would then go out directly.
        rules.append({'ip_cidr': ['0.0.0.0/0', '::/0'], 'action': 'sniff'})

    def tunnel(conditions):
        for match in conditions:
            if guard:
                rules.append(dict(match, port=list(profile.PLAIN_PORTS), action='reject'))
            if match:
                rules.append(dict(match, outbound=open_tag))

    def direct(conditions):
        rules.extend(dict(match, outbound=DIRECT) for match in conditions)

    near = [_match(('localhost',), profile.LOOPBACK_NETWORKS)]
    if options.direct_private:
        near.append(_match(profile.LOCAL_NAMES, profile.PRIVATE_NETWORKS))
    for conditions in near:
        if options.mode != 'blocked':           # There everything that is not listed goes out directly anyway.
            rules.extend(dict(match, network='udp', action='reject') for match in conditions)
        direct(conditions)
    if not options.ipv6:
        rules.append({'ip_version': 6, 'action': 'reject'})
    if not options.udp:
        rules.append({'network': 'udp', 'action': 'reject'})
    elif options.block_quic:
        rules.append({'network': 'udp', 'port': 443, 'action': 'reject'})
    names, networks = profile.targets(options.domains)
    direct_names, direct_networks = profile.targets(options.direct_domains)
    direct_names += profile.country_names(options.direct_countries)
    listed = _match(names, networks, options.apps)
    excepted = _match(direct_names, direct_networks, options.direct_apps)

    def by_site():
        for name, target in profile.site_targets(options, countries, pins or {}):
            match = {'domain_suffix': [name]}
            if not target:
                rules.append(dict(match, action='reject'))
                continue
            group, link = target
            if guard or not options.allow_plain_http and profile._readable((link.node,), options.strangers):
                rules.append(dict(match, port=list(profile.PLAIN_PORTS), action='reject'))
            rules.append(dict(match, outbound=group))

    if options.mode == 'blocked':
        direct(excepted)
        by_site()
        if route.links:
            tunnel(listed)
        if options.desync_port is not None:
            split = 'tls_fragment' if options.fragment == 'tcp' else 'tls_record_fragment'
            rules += [{'network': 'udp', 'port': 443, 'action': 'reject'}, {'network': 'tcp', 'action': 'sniff'},
                      {'network': 'tcp', 'protocol': 'tls', 'outbound': DIRECT, split: True}]
        return rules, DIRECT
    by_site()
    if options.mode == 'except':
        tunnel(listed)
        direct(excepted)
    tunnel([{}])
    return rules, open_tag


def _dns_server(tag, found, **extra):
    if found.scheme == 'system':
        return dict(type='local', tag=tag)
    server = dict(type=found.scheme, tag=tag, server=found.host, server_port=found.port, **extra)
    if found.scheme in ('https', 'h3'):
        server['path'] = found.path
    if not found.literal:
        server['domain_resolver'] = 'dns-nodes'
    return server


def _dns(options, open_tag, hidden):
    encrypted = [profile.resolver(value) for value in options.dns]
    chosen = [] if options.dns_guard else [profile.resolver(value, plain=True) for value in options.direct_dns]
    # The first server is asked before anything works, so its own address has to be a number.
    literal = [item for item in (*chosen, *encrypted) if item.literal or item.scheme == 'system']
    nodes = (literal or [profile.resolver(profile.DEFAULT_DNS[0])])[0]
    through = {'detour': open_tag} if (options.dns_guard or options.dns_upstream_via_proxy) and open_tag != DIRECT else {}
    fake = {'type': 'fakeip', 'tag': 'dns-fake', 'inet4_range': _FAKE}
    if options.ipv6:
        fake['inet6_range'] = _FAKE6
    system = profile.resolver('system', plain=True)
    rules = []
    if hidden:
        # A node with ECH reads its key from this record, and the VPN is not up yet.
        rules.append({'query_type': ['HTTPS'], 'domain': hidden, 'server': 'dns-nodes'})
    if options.direct_private:          # the pattern is a name without dots, such as 'nas'
        rules.append({'domain_suffix': list(profile.LOCAL_NAMES), 'domain_regex': ['^[^.]+$'], 'server': 'dns-direct'})
    rules += [
        # These answers carry real addresses, and a program that uses them skips the names below.
        {'query_type': ['HTTPS', 'SVCB'], 'action': 'predefined', 'rcode': 'NOERROR'},
        # The numbers start anew with every start. A remembered address would then open another site.
        {'query_type': ['A', 'AAAA'], 'server': 'dns-fake', 'rewrite_ttl': 1},
    ]
    return {'servers': [_dns_server('dns-open', encrypted[0], **through), _dns_server('dns-nodes', nodes),
                        _dns_server('dns-direct', chosen[0] if chosen else system), fake],
            'rules': rules, 'final': 'dns-open', 'strategy': 'prefer_ipv4' if options.ipv6 else 'ipv4_only'}


def version_of(agent):
    """The version of sing-box in the User-Agent of an application, or None. SFI, SFA, SFM and Karing name it there."""
    found = re.search(r'\bsing-box[ /](\d{1,3}\.\d{1,3}(?:\.\d{1,3})?)', agent if type(agent) is str else '', re.IGNORECASE)
    return found and found[1]


#: The first version with the new words, and the first without the old ones.
_NEW_WORDS, _OLD_GONE = (1, 15), (1, 17)
_SPLIT = (('fragment', 'record_fragment'), ('tls_fragment', 'tls_record_fragment'))
_EVERYTHING = {'0.0.0.0/0', '::/0'}


def _release(version):
    match = re.match(r'^v?(\d+)\.(\d+)', version) if isinstance(version, str) else None
    return (int(match[1]), int(match[2])) if match else (0, 0)


def _reworded(config, version):
    """The same profile in the words of this version."""
    release = _release(version)
    if release < _NEW_WORDS:
        return config
    places = [item['tls'] for item in config['outbounds'] if 'tls' in item] + config['route']['rules']
    for place in places:
        for segment, record in _SPLIT:
            # Two switches became one field that names the method.
            if place.pop(record, False):
                place[segment] = 'record'
            elif place.get(segment) is True:
                place[segment] = 'segment'
    for endpoint in config.get('endpoints', ()):
        for peer in endpoint.get('peers', ()):
            # The first server is used for every address now, and only a route rule could narrow it.
            allowed = peer.get('allowed_ips')
            if allowed is None:
                continue
            if _EVERYTHING <= set(allowed):
                del peer['allowed_ips']
            elif release >= _OLD_GONE:
                raise UnblockError('unsupported_field', 'allowed-ips')
    return config


def build(nodes, options, *, target_114=False, version=None) -> Rendered:
    """A profile to import, and the nodes that sing-box has no equivalent for."""
    route, skipped, outbounds, endpoints = profile.plan(list(nodes), options), [], [], []
    if options.mode == 'blocked' and options.desync_port is None and not _match(
            *profile.targets(options.domains), options.apps):
        raise UnblockError('domains_required')          # also when only programs of a computer are listed
    taken = {link.name for link in route.links}
    release = _release(version)
    under_wireguard = {link.via for link in route.links if link.node.kind == 'wireguard'}
    for link in route.links:
        try:
            parts = _convert(link, options, taken, target_114, release=release)
        except UnblockError as exc:
            if options.chain:       # a shorter chain would be a different promise
                raise UnblockError('chain_unsupported', exc.code) from None
            skipped.append(Skipped(link.name, link.node.kind, exc.code))
            continue
        if link.name in under_wireguard and link.node.kind == 'vmess':
            # Plain VMess sends every datagram to the first target, and 1.14 opens this one without a target.
            parts[0].setdefault('packet_encoding', 'xudp')
        (endpoints if link.node.kind == 'wireguard' else outbounds).extend(parts)
    missing = {item.name for item in skipped}
    exits = [name for name in route.exits if name not in missing]
    if not exits and (skipped or options.desync_port is None or options.mode != 'blocked'):
        raise UnblockError('nothing_supported', skipped[0].code) if skipped else UnblockError('no_nodes')
    groups = []
    if exits:
        automatic, interval = options.strategy != 'manual', options.interval
        if len(exits) > 1:              # every test asks all of them, hence the longer list is spared
            interval = min(interval, max(60, 3 * len(exits)))
        choices = [profile.AUTO, *exits] if automatic else exits
        groups.append({'type': 'selector', 'tag': profile.OPEN, 'outbounds': choices, 'default': choices[0],
                       'interrupt_exist_connections': True})
        if automatic:
            groups.append({'type': 'urltest', 'tag': profile.AUTO, 'outbounds': exits, 'url': options.test_url,
                           'interval': _seconds(interval), 'tolerance': options.tolerance,
                           # Testing stops after this much silence, and it may not be below the interval.
                           'idle_timeout': _seconds(max(1800, interval)),
                           'interrupt_exist_connections': True})
    open_tag = profile.OPEN if exits else DIRECT
    route = route._replace(readable=route.readable and any(
        link.node.source == 'public' for link in route.links if link.name not in missing))
    countries = profile.country_groups(route, options, missing)
    groups.extend(dict(type='selector', tag=group, outbounds=[link.name], default=link.name)
                  for group, link in countries.values())
    pins = profile.pin_groups(route, options, missing)
    groups.extend(dict(type='selector', tag=group, outbounds=[link.name], default=link.name)
                  for group, link in pins.values())
    rules, final = _rules(route, options, open_tag, countries, pins)
    # Without a key in the profile the program looks it up under the server name.
    hidden = sorted({tls['ech'].get('query_server_name') or tls.get('server_name') or item['server'] for item in outbounds
                     if (tls := item.get('tls', {})).get('ech') and 'config' not in tls['ech']})
    config = {
        'log': {'level': 'warn'},
        'dns': _dns(options, open_tag, hidden),
        'inbounds': [dict({'type': 'tun', 'tag': 'tun-in', 'address': list(_TUN), 'auto_route': True,
                           'strict_route': True},
                          **({'route_exclude_address': list(_OUTSIDE)} if options.direct_private else {}))],
        'outbounds': [*groups, *outbounds, {'type': 'direct', 'tag': DIRECT, 'domain_resolver': 'dns-direct'}],
        'route': {'rules': rules, 'final': final, 'auto_detect_interface': True,
                  'default_domain_resolver': 'dns-nodes'},
    }
    if endpoints:
        config['endpoints'] = endpoints
    if options.dns_guard:
        from . import dns_guard
        dns_guard.sing_box(config, options)
    return Rendered(_reworded(config, version), tuple(skipped))

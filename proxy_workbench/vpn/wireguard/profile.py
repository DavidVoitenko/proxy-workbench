"""Review a personal WireGuard file, export a keyfile or manage a temporary Linux profile.

The original audit interface remains read-only:

    parse(data) -> WireGuardProfile
        ``data`` is ``bytes`` or ``str`` with one ``[Interface]`` and one ``[Peer]``.
        Raises ``WireGuardProfileError`` whose ``code`` is the first rejection and whose
        ``reasons`` lists every rejection as ``{'code', 'line', 'key'}``.
    audit(data, *, file_warnings=()) -> dict
        JSON-ready report. ``importable`` is True only without rejections. ``summary`` is
        None when rejected. Never contains keys, addresses, host names or comments.
    read_local_conf(path) -> (bytes, warnings)
        Reads a regular local file up to ``MAX_CONF_BYTES`` without following symlinks.
    audit_file(path) -> dict
        ``audit(read_local_conf(path))``; file errors become ``code`` without the path.
    main(argv) -> int
        --conf PATH or --stdin. Exit 0 success, 1 rejected, 2 bad arguments.
        --export-nm FILE --nm-user LOGIN requests an offline export preview.
        Only a matching --confirm can publish a new private keyfile.

The audit keeps key material in memory and excludes it from repr.
The report is a static file check: it does not say that a tunnel is active or safe.
"""
from __future__ import annotations

import argparse
import base64
import binascii
from dataclasses import dataclass, field
import ipaddress
import json
import os
from pathlib import Path
import re
import stat
import sys
import unicodedata

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from proxy_workbench.base.held import patiently


MAX_CONF_BYTES = 16 * 1024
MAX_LINES = 256
MAX_LIST_ITEMS = 64

NOTICE = ('Static check of the file only. No connection was made, no tunnel was created, '
          'and nothing here confirms that a VPN is active or that the provider is safe.')

_KEY = re.compile(r'[A-Za-z0-9+/]{42}[AEIMQUYcgkosw048]=')
_LABEL = re.compile(r'(?!-)[A-Za-z0-9-]{1,63}(?<!-)')
_DIGITS = re.compile(r'[1-9][0-9]{0,4}|0')

_SECTIONS = {'Interface', 'Peer'}
_ALLOWED = {
    'Interface': ('PrivateKey', 'Address', 'DNS', 'MTU', 'ListenPort'),
    'Peer': ('PublicKey', 'PresharedKey', 'Endpoint', 'AllowedIPs', 'PersistentKeepalive'),
}
_CANONICAL = {name.lower(): name for names in _ALLOWED.values() for name in names}
_SCRIPTS = {'PreUp', 'PostUp', 'PreDown', 'PostDown'}
# Host-integration options of wg / wg-quick that make no sense for an imported exit.
_UNSUPPORTED = {'Table', 'FwMark', 'SaveConfig'}
# AmneziaWG and similar traffic-shaping extensions. Masking modes are out of scope.
_OBFUSCATION = ({'Jc', 'Jmin', 'Jmax', 'Itime'} | {f'S{i}' for i in range(1, 5)}
                | {f'H{i}' for i in range(1, 5)} | {f'I{i}' for i in range(1, 6)}
                | {f'J{i}' for i in range(1, 4)})
_NAMED = {name.lower(): name for name in (*_SCRIPTS, *_UNSUPPORTED, *_OBFUSCATION, *_CANONICAL.values())}

_PRIVATE_V4 = tuple(ipaddress.ip_network(n) for n in
                    ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16', '100.64.0.0/10', '169.254.0.0/16'))
_PRIVATE_V6 = tuple(ipaddress.ip_network(n) for n in ('fc00::/7', 'fe80::/10'))
_FULL = {4: ipaddress.ip_network('0.0.0.0/0'), 6: ipaddress.ip_network('::/0')}


class WireGuardProfileError(ValueError):
    """Stable reason codes. Messages carry codes, line numbers and fixed key names only."""

    def __init__(self, code, reasons=()):
        self.code = code
        self.reasons = list(reasons) or [_reason(code)]
        super().__init__(code)


@dataclass(frozen=True)
class WireGuardProfile:
    addresses: tuple = field(repr=False)
    dns_servers: tuple = field(repr=False)
    search_domains: tuple = field(repr=False)
    mtu: int | None
    listen_port: int | None
    endpoint_host: str = field(repr=False)
    endpoint_port: int = field(repr=False)
    allowed_ips: tuple = field(repr=False)
    persistent_keepalive: int | None = None
    private_key: str = field(default='', repr=False)
    public_key: str = field(default='', repr=False)
    preshared_key: str | None = field(default=None, repr=False)


def _reason(code, line=None, key=None):
    return {'code': code, 'line': line, 'key': _NAMED.get(key.lower()) if key else None}


class _Collector:
    def __init__(self):
        self.reasons = []
        self.warnings = []

    def reject(self, code, line=None, key=None):
        self.reasons.append(_reason(code, line, key))

    def warn(self, code):
        if code not in self.warnings:
            self.warnings.append(code)


def _decode(data, out):
    if isinstance(data, str):
        data = data.encode('utf-8', 'surrogatepass')
    if not isinstance(data, (bytes, bytearray)):
        raise WireGuardProfileError('conf_required')
    if len(data) > MAX_CONF_BYTES:
        raise WireGuardProfileError('conf_too_large')
    data = bytes(data)
    if data.startswith(b'\xef\xbb\xbf'):
        data = data[3:]
    try:
        text = data.decode('utf-8')
    except UnicodeDecodeError:
        raise WireGuardProfileError('conf_not_utf8') from None
    if not text.strip():
        raise WireGuardProfileError('conf_empty')
    lines = text.split('\n')
    if len(lines) > MAX_LINES:
        raise WireGuardProfileError('conf_too_many_lines')
    clean = []
    for number, line in enumerate(lines, 1):
        if line.endswith('\r'):
            line = line[:-1]
        if any((ch < ' ' and ch != '\t') or ch == '\x7f'
               or unicodedata.category(ch) in ('Cf', 'Cs', 'Co', 'Zl', 'Zp') for ch in line):
            out.reject('control_character', number)
            line = ''
        clean.append(line)
    return clean


def _sections(lines, out):
    """Split into {'Interface': {key: (line, value)}, 'Peer': ...} with strict wg-quick spelling."""
    found = {}
    current = None
    skipping = False
    seen_headers = {}
    for number, raw in enumerate(lines, 1):
        line = raw.partition('#')[0].strip()
        if not line:
            continue
        if line.startswith('['):
            name = line[1:-1].strip() if line.endswith(']') else None
            if name not in _SECTIONS:
                if name and name.capitalize() in _SECTIONS:
                    out.reject('noncanonical_section', number)
                else:
                    out.reject('unsupported_section', number)
                current, skipping = None, True
                continue
            seen_headers[name] = seen_headers.get(name, 0) + 1
            if seen_headers[name] > 1:
                out.reject('multiple_peers' if name == 'Peer' else 'duplicate_section', number)
                current, skipping = None, True
                continue
            current, skipping = name, False
            found[name] = {}
            continue
        key, sep, value = line.partition('=')
        key, value = key.strip(), value.strip()
        if not sep or not key:
            out.reject('malformed_line', number)
            continue
        if current is None:
            if not skipping:
                out.reject('key_outside_section', number, key)
            continue
        named = _NAMED.get(key.lower())
        if named in _SCRIPTS:
            out.reject('script_hook_forbidden', number, key)
            continue
        if named in _OBFUSCATION:
            out.reject('obfuscation_extension_forbidden', number, key)
            continue
        if named in _UNSUPPORTED:
            out.reject('unsupported_key', number, key)
            continue
        canonical = _CANONICAL.get(key.lower())
        if canonical is None:
            out.reject('unknown_key', number)
            continue
        if canonical not in _ALLOWED[current]:
            out.reject('key_in_wrong_section', number, key)
            continue
        if key != canonical:
            out.reject('noncanonical_key', number, key)
            continue
        if canonical in found[current]:
            out.reject('duplicate_key', number, key)
            continue
        if not value:
            out.reject('empty_value', number, key)
            continue
        found[current][canonical] = (number, value)
    for name in ('Interface', 'Peer'):
        if name not in seen_headers:
            out.reject('interface_required' if name == 'Interface' else 'peer_required')
    return found


def _key(value, out, line, name):
    if not _KEY.fullmatch(value):
        out.reject('key_malformed', line, name)
        return None
    try:
        raw = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError):
        out.reject('key_malformed', line, name)
        return None
    if len(raw) != 32 or not any(raw):
        out.reject('key_malformed', line, name)
        return None
    return value


def _items(value, out, line, name):
    items = [item.strip() for item in value.split(',')]
    if any(not item for item in items):
        out.reject('empty_list_item', line, name)
    items = [item for item in items if item]
    if len(items) > MAX_LIST_ITEMS:
        out.reject('too_many_items', line, name)
        return []
    return items


def _number(value, out, line, name, low, high):
    if not _DIGITS.fullmatch(value) or not low <= int(value) <= high:
        out.reject('number_out_of_range', line, name)
        return None
    return int(value)


def _ip(text):
    """Parse an IP literal without accepting scope ids or other ambiguous forms."""
    if '%' in text:
        raise ValueError
    return ipaddress.ip_address(text)


def _hostname(text):
    if len(text) > 253 or not text.isascii():
        return False
    labels = text[:-1].split('.') if text.endswith('.') else text.split('.')
    return all(_LABEL.fullmatch(label) for label in labels) and not labels[-1].isdigit()


def _addresses(value, out, line):
    result = []
    for item in _items(value, out, line, 'Address'):
        try:
            if '%' in item:
                raise ValueError
            iface = ipaddress.ip_interface(item)
        except ValueError:
            out.reject('address_invalid', line, 'Address')
            continue
        ip = iface.ip
        if ip.is_unspecified or ip.is_multicast or ip.is_loopback:
            out.reject('address_invalid', line, 'Address')
            continue
        if iface in result:
            out.reject('duplicate_value', line, 'Address')
            continue
        result.append(iface)
    return tuple(result)


def _dns(value, out, line):
    servers, domains = [], []
    for item in _items(value, out, line, 'DNS'):
        try:
            ip = _ip(item)
        except ValueError:
            if not _hostname(item):
                out.reject('dns_invalid', line, 'DNS')
            elif item.lower().rstrip('.') in domains:
                out.reject('duplicate_value', line, 'DNS')
            else:
                domains.append(item.lower().rstrip('.'))
            continue
        if ip.is_unspecified or ip.is_multicast:
            out.reject('dns_invalid', line, 'DNS')
        elif ip in servers:
            out.reject('duplicate_value', line, 'DNS')
        else:
            servers.append(ip)
    return tuple(servers), tuple(domains)


def _endpoint(value, out, line):
    if value.startswith('['):
        host, sep, port = value[1:].partition(']:')
        bracketed = True
    else:
        host, sep, port = value.rpartition(':')
        bracketed = False
    if not sep or not host or not _DIGITS.fullmatch(port) or not 1 <= int(port) <= 65535:
        out.reject('endpoint_invalid', line, 'Endpoint')
        return None, None
    try:
        ip = _ip(host)
    except ValueError:
        ip = None
    if ip is not None:
        if bracketed != (ip.version == 6) or ip.is_unspecified or ip.is_multicast:
            out.reject('endpoint_invalid', line, 'Endpoint')
            return None, None
        return ip, int(port)
    if bracketed or not _hostname(host):
        out.reject('endpoint_invalid', line, 'Endpoint')
        return None, None
    return host.lower().rstrip('.'), int(port)


def _allowed(value, out, line):
    result = []
    for item in _items(value, out, line, 'AllowedIPs'):
        try:
            if '%' in item:
                raise ValueError
            network = ipaddress.ip_network(item, strict=False)
        except ValueError:
            out.reject('allowed_ips_invalid', line, 'AllowedIPs')
            continue
        if network.network_address.is_multicast:
            out.reject('allowed_ips_invalid', line, 'AllowedIPs')
            continue
        try:
            ipaddress.ip_network(item)
        except ValueError:
            out.warn('allowed_ip_host_bits')
        if network in result:
            out.reject('duplicate_value', line, 'AllowedIPs')
            continue
        result.append(network)
    return tuple(result)


def _scan(data):
    out = _Collector()
    lines = _decode(data, out)
    found = _sections(lines, out)
    iface, peer = found.get('Interface', {}), found.get('Peer', {})
    for section, values, required in (('Interface', iface, ('PrivateKey', 'Address')),
                                      ('Peer', peer, ('PublicKey', 'Endpoint', 'AllowedIPs'))):
        if section in found:
            for name in required:
                if name not in values:
                    out.reject('key_required', None, name)

    def get(values, name, parse, *args):
        if name not in values:
            return None
        line, value = values[name]
        return parse(value, out, line, *args)

    private = get(iface, 'PrivateKey', _key, 'PrivateKey')
    public = get(peer, 'PublicKey', _key, 'PublicKey')
    preshared = get(peer, 'PresharedKey', _key, 'PresharedKey')
    addresses = get(iface, 'Address', _addresses) or ()
    servers, domains = get(iface, 'DNS', _dns) or ((), ())
    mtu = get(iface, 'MTU', _number, 'MTU', 576, 9200)
    listen = get(iface, 'ListenPort', _number, 'ListenPort', 1, 65535)
    host, port = get(peer, 'Endpoint', _endpoint) or (None, None)
    allowed = get(peer, 'AllowedIPs', _allowed) or ()
    keepalive = None
    if 'PersistentKeepalive' in peer:
        line, value = peer['PersistentKeepalive']
        keepalive = 0 if value == 'off' else _number(value, out, line, 'PersistentKeepalive', 0, 65535)
    if 'Address' in iface and not addresses and not any(r['key'] == 'Address' for r in out.reasons):
        out.reject('address_invalid', iface['Address'][0], 'Address')
    if 'AllowedIPs' in peer and not allowed and not any(r['key'] == 'AllowedIPs' for r in out.reasons):
        out.reject('allowed_ips_invalid', peer['AllowedIPs'][0], 'AllowedIPs')
    if private and public:
        own = X25519PrivateKey.from_private_bytes(base64.b64decode(private)).public_key()
        own = base64.b64encode(own.public_bytes(serialization.Encoding.Raw,
                                                serialization.PublicFormat.Raw)).decode('ascii')
        if own == public:
            out.reject('peer_is_self', peer['PublicKey'][0], 'PublicKey')
    if preshared and preshared in (private, public):
        out.reject('preshared_key_reused', peer['PresharedKey'][0], 'PresharedKey')
    if out.reasons:
        return None, out
    profile = WireGuardProfile(
        addresses=tuple(str(a) for a in addresses), dns_servers=tuple(str(s) for s in servers),
        search_domains=domains, mtu=mtu, listen_port=listen, endpoint_host=str(host),
        endpoint_port=port, allowed_ips=tuple(str(n) for n in allowed),
        persistent_keepalive=keepalive, private_key=private, public_key=public, preshared_key=preshared)
    return (profile, addresses, servers, host, allowed), out


def _coverage(networks, version):
    selected = [n for n in networks if n.version == version]
    if not selected:
        return 'none'
    collapsed = list(ipaddress.collapse_addresses(selected))
    return 'full' if collapsed == [_FULL[version]] else 'partial'


def _summary(parsed, out):
    profile, addresses, servers, host, allowed = parsed
    route = {4: _coverage(allowed, 4), 6: _coverage(allowed, 6)}
    literal_default = {n.version for n in allowed if n.prefixlen == 0}
    for version in (4, 6):
        if route[version] == 'full' and version not in literal_default:
            out.warn('split_default_route')
    for a in allowed:
        if any(a != b and a.version == b.version and a.subnet_of(b) for b in allowed):
            out.warn('overlapping_allowed_ips')
    if route[4] == 'full' and route[6] == 'full':
        scope = 'full'
    elif route[4] == 'full':
        scope = 'full_ipv4_only'
    elif route[6] == 'full':
        scope = 'full_ipv6_only'
    else:
        scope = 'limited'

    def covered(ip):
        return any(ip.version == n.version and ip in n for n in allowed)

    endpoint_inside = covered(host) if not isinstance(host, str) else None
    if endpoint_inside and not (host.version in literal_default):
        out.warn('endpoint_inside_allowed_ips')
    dns_inside = all(covered(ip) for ip in servers) if servers else None
    if scope != 'limited' and not servers:
        out.warn('dns_not_set')
    if servers and not dns_inside:
        out.warn('dns_outside_tunnel')
    v6_address = any(a.version == 6 for a in addresses)
    if route[4] == 'full' and route[6] == 'none':
        out.warn('ipv6_not_routed')
    if v6_address and route[6] == 'none':
        out.warn('ipv6_address_without_route')
    if route[6] != 'none' and not v6_address:
        out.warn('ipv6_route_without_address')
    if profile.mtu is not None and profile.mtu < 1280 and (v6_address or route[6] != 'none'):
        out.warn('mtu_below_ipv6_minimum')
    private_ranges = any(n.overlaps(p) for n in allowed for p in (_PRIVATE_V4 if n.version == 4 else _PRIVATE_V6))
    return {
        'interface': {
            'addresses_ipv4': sum(a.version == 4 for a in addresses),
            'addresses_ipv6': sum(a.version == 6 for a in addresses),
            'mtu': profile.mtu,
            'listen_port_fixed': profile.listen_port is not None,
        },
        'dns': {
            'configured': bool(servers or profile.search_domains),
            'servers_ipv4': sum(ip.version == 4 for ip in servers),
            'servers_ipv6': sum(ip.version == 6 for ip in servers),
            'search_domains': len(profile.search_domains),
            'servers_inside_tunnel': dns_inside,
        },
        'route': {
            'scope': scope,
            'limited': scope == 'limited',
            'ipv4': route[4],
            'ipv6': route[6],
            'allowed_ips_ipv4': sum(n.version == 4 for n in allowed),
            'allowed_ips_ipv6': sum(n.version == 6 for n in allowed),
            'includes_private_ranges': private_ranges,
        },
        'ipv6': {'address': v6_address, 'routed': route[6]},
        'peer': {
            'endpoint_kind': 'hostname' if isinstance(host, str) else f'ipv{host.version}',
            'endpoint_inside_allowed_ips': endpoint_inside,
            'preshared_key': profile.preshared_key is not None,
            'persistent_keepalive': profile.persistent_keepalive,
        },
    }


def parse(data):
    """Return a validated profile or raise ``WireGuardProfileError`` with every reason."""
    parsed, out = _scan(data)
    if parsed is None:
        raise WireGuardProfileError(out.reasons[0]['code'], out.reasons)
    return parsed[0]


def audit(data, *, file_warnings=()):
    """Return a JSON-ready report without key material, addresses or host names."""
    try:
        parsed, out = _scan(data)
    except WireGuardProfileError as exc:
        return _report(None, exc.reasons, list(file_warnings))
    summary = _summary(parsed, out) if parsed else None
    return _report(summary, out.reasons, [*file_warnings, *out.warnings])


def _report(summary, reasons, warnings):
    importable = not reasons
    return {
        'ok': importable,
        'code': 'importable' if importable else 'rejected',
        'importable': importable,
        'scope': 'static_file_check',
        'notice': NOTICE,
        'reasons': reasons,
        'warnings': list(dict.fromkeys(warnings)),
        'summary': summary,
    }


def read_local_conf(path):
    """Read a regular local file without following symlinks. Errors never include the path."""
    if not isinstance(path, (str, Path)) or not str(path) or str(path).startswith(('//', '\\\\')):
        raise WireGuardProfileError('local_conf_required')
    path = Path(path)
    try:
        before = path.lstat()
        if not stat.S_ISREG(before.st_mode) or not before.st_size:
            raise WireGuardProfileError('local_conf_required')
        if before.st_size > MAX_CONF_BYTES:
            raise WireGuardProfileError('conf_too_large')
        flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
        with os.fdopen(patiently(lambda: os.open(path, flags)), 'rb') as stream:
            if not os.path.samestat(before, os.fstat(stream.fileno())):
                raise WireGuardProfileError('conf_changed')
            raw = stream.read(MAX_CONF_BYTES + 1)
            if len(raw) != before.st_size:
                raise WireGuardProfileError('conf_changed')
    except WireGuardProfileError:
        raise
    except FileNotFoundError:
        raise WireGuardProfileError('conf_not_found') from None
    except OSError:
        raise WireGuardProfileError('conf_unreadable') from None
    warnings = []
    if os.name == 'posix' and before.st_mode & (stat.S_IRWXG | stat.S_IRWXO):
        warnings.append('file_accessible_by_others')
    return raw, warnings


def audit_file(path):
    try:
        raw, warnings = read_local_conf(path)
    except WireGuardProfileError as exc:
        return _report(None, exc.reasons, [])
    return audit(raw, file_warnings=warnings)


def _read_stdin():
    stream = getattr(sys.stdin, 'buffer', None)
    raw = stream.read(MAX_CONF_BYTES + 1) if stream is not None else sys.stdin.read(MAX_CONF_BYTES + 1)
    return raw


class _Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest) is not None:
            parser.error('duplicate option')
        setattr(namespace, self.dest, values)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # A misdirected credential or configuration line must not be echoed.
        self.exit(2, '{"ok":false,"code":"invalid_arguments"}\n')


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(description=__doc__.splitlines()[0], allow_abbrev=False)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--conf', help='local WireGuard client .conf with one [Interface] and one [Peer]')
    source.add_argument('--stdin', action='store_true', help='read the .conf from standard input')
    source.add_argument('--connect-nm', action=_Once, metavar='UUID', help='preview activation of your temporary registration')
    source.add_argument('--disconnect-nm', action=_Once, metavar='UUID', help='preview stopping your own activation')
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--register-nm', action='store_true', help='preview disconnected Linux registration in memory')
    action.add_argument('--export-nm', metavar='NEW.nmconnection', help='preview an offline NetworkManager keyfile')
    parser.add_argument('--nm-user', metavar='LOGIN', help='only this Linux login may use the imported profile')
    parser.add_argument('--confirm', action=_Once, metavar='REVIEW', help='approve one reviewed operation')
    return parser


def main(argv=None):
    parser = _parser()
    args = parser.parse_args(argv)
    if args.connect_nm is not None or args.disconnect_nm is not None:
        if args.register_nm or args.export_nm is not None or args.nm_user is not None:
            parser.error('service actions require only a UUID')
        from . import service as wireguard_service
        if args.connect_nm is not None:
            result = wireguard_service.manage('connect', args.connect_nm, args.confirm)
        else:
            result = wireguard_service.manage('disconnect', args.disconnect_nm, args.confirm)
    elif args.register_nm:
        if not args.conf or args.nm_user is not None:
            parser.error('registration requires --conf and the current Linux login')
        from . import register as wireguard_register
        result = wireguard_register.register(args.conf, args.confirm)
    elif any(value is not None for value in (args.export_nm, args.nm_user, args.confirm)):
        if not args.conf or not args.export_nm or not args.nm_user:
            parser.error('export requires --conf, --export-nm and --nm-user')
        from . import nm as wireguard_nm
        result = wireguard_nm.export(args.conf, args.export_nm, args.nm_user, args.confirm)
    else:
        result = audit(_read_stdin()) if args.stdin else audit_file(args.conf)
    print(json.dumps(result, indent=2))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())

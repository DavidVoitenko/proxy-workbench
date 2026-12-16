"""Offline review of route and system proxy conflicts before a VPN installation.

VPN-20 / B11. By default the owner supplies a saved export. Only the explicit
local action invokes a separate, read-only route adapter. Both modes use the
same parser. Adapter names never establish that a VPN is present. Every finding is labelled:

* ``evidence``   - directly visible in the supplied data (or declared by the owner);
* ``assumption`` - an inference from the structure of the data;
* ``missing``    - data needed for the check is absent.

Integration interface
---------------------
``analyze_bytes(raw: bytes, fmt='auto', *, data_dir=None) -> dict``
    Parse an export (an envelope v1 JSON or a raw OS export, see ``FORMATS``)
    and return a report. ``data_dir`` optionally enables the saved-settings
    comparison of ``port_diagnostics.inspect`` for the planned local ports.
``analyze(document: dict, *, data_dir=None) -> dict``
    The same for an already decoded envelope v1 dictionary.
``analyze_local() -> dict``
    Explicit one-shot route check. Only codes and counts cross the boundary.
``read_export(path) -> bytes``
    Bounded read of one regular, non-linked file. Raises ``ExportError(code)``.
``render(report, lang=None) -> str``
    Plain-language summary used by the CLI: per finding a title, what was
    seen, why it matters and what to do; the code is only a reference.
``guidance(code, lang=None, os_name=None)`` / ``reason_guidance(reason, ...)``
    Constant cause and steps for a finding code or an ``invalid_input`` reason.
``guidance_catalog() -> dict``
    Every code and reason with its category (``CATEGORIES``) in Russian and
    English, for the UI. Contains fixed texts only.
CLI: ``python -m proxy_workbench.vpn_conflicts FILE [--format F] [--json] [--data-dir DIR] [--lang ru|en]``
or ``python -m proxy_workbench vpn-conflicts --local [--json] [--lang ru|en]``
or ``python -m proxy_workbench.vpn_conflicts --guidance``.

Report: ``{'version': 1, 'verdict': <VERDICTS>, 'complete': bool, 'os', 'format',
'counts': {...}, 'findings': [{'code', 'basis', 'severity', 'count', 'summary', 'advice'}]}``
or ``{'version': 1, 'verdict': 'invalid_input', 'reason': <code>, 'line': int|None}``.
Exit codes are listed in ``EXIT_CODES``. A report contains fixed codes,
counts and fixed texts only: no interface names, addresses, hosts or paths.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import ipaddress
import json
import os
from pathlib import Path
import re
import stat

from . import i18n
from .i18n import tr


MAX_BYTES = 2 * 1024 * 1024
MAX_LINE = 4096
MAX_ROUTES = 20_000
MAX_DECLARED = 256
MAX_PLAN_PREFIXES = 64
MAX_PROXY_ENTRIES = 16

VERDICTS = ('no_conflict_observed', 'review_needed', 'conflict_signal', 'incomplete', 'invalid_input')
EXIT_CODES = {'no_conflict_observed': 0, 'conflict_signal': 1, 'incomplete': 2, 'invalid_input': 3,
              'review_needed': 4}
FORMATS = {
    'linux-ip': 'linux',             # `ip route show` / `ip -6 route show` text
    'linux-ip-json': 'linux',        # `ip -j route show` JSON array
    'macos-netstat': 'macos',        # `netstat -rn` text
    'windows-route-print': 'windows',  # `route print` text
    'windows-netroute-json': 'windows',  # `Get-NetRoute | ConvertTo-Json`
    'records': None,                 # neutral records, envelope only
}
PROXY_FORMATS = ('records', 'none', 'macos-scutil', 'windows-reg', 'linux-gsettings')
OSES = ('linux', 'macos', 'windows')


class ExportError(ValueError):
    """Fixed reason code with an optional line number. Never carries input text."""

    def __init__(self, reason, line=None):
        super().__init__(reason)
        self.reason = reason
        self.line = line


@dataclass(frozen=True)
class Route:
    family: int
    net: object                 # ipaddress network
    iface: str | None           # opaque identifier, never reported
    gateway: object | None      # ipaddress address, None for on-link / link-layer
    metric: int | None = None
    kind: str = 'unicast'       # unicast | blocking | local
    scoped: bool = False        # macOS interface-scoped copy, not a primary route
    table: str = 'main'         # main | other


_DEFAULT = {4: ipaddress.ip_network('0.0.0.0/0'), 6: ipaddress.ip_network('::/0')}
_HALVES = {4: (ipaddress.ip_network('0.0.0.0/1'), ipaddress.ip_network('128.0.0.0/1')),
           6: (ipaddress.ip_network('::/1'), ipaddress.ip_network('8000::/1'))}
_GLOBAL6 = ipaddress.ip_network('2000::/3')
_V4 = re.compile(r'\d{1,3}(?:\.\d{1,3}){3}', re.ASCII)


def _ip(text):
    """Bare address, optional zone index removed. None if not an address."""
    if type(text) is not str or not 1 <= len(text) <= 64:
        return None
    try:
        return ipaddress.ip_address(text.partition('%')[0])
    except ValueError:
        return None


def _family_of(text):
    if type(text) is not str or not 1 <= len(text) <= 64:
        return None
    base, slash, prefix = text.partition('/')
    try:
        return ipaddress.ip_network(base.partition('%')[0] + slash + prefix, strict=False).version
    except ValueError:
        return None


def _net(text, family, line=None):
    if text == 'default':
        return _DEFAULT[family]
    if type(text) is not str or not 1 <= len(text) <= 64:
        raise ExportError('invalid_destination', line)
    base, _, prefix = text.partition('/')
    base = base.partition('%')[0]
    try:
        net = ipaddress.ip_network(f'{base}/{prefix}' if prefix else base, strict=True)
    except ValueError:
        raise ExportError('invalid_destination', line) from None
    if net.version != family:
        raise ExportError('family_mismatch', line)
    return net


def _metric(value, line=None):
    if value is None:
        return None
    if type(value) is str and value.isdigit() and len(value) <= 10:
        value = int(value)
    if type(value) is not int or not 0 <= value < 2**32:
        raise ExportError('invalid_metric', line)
    return value


def _decode(raw):
    if raw.startswith(b'\xef\xbb\xbf'):
        raw = raw[3:]
    elif raw[:2] in (b'\xff\xfe', b'\xfe\xff'):
        try:
            return raw.decode('utf-16')
        except UnicodeDecodeError:
            raise ExportError('invalid_encoding') from None
    if b'\x00' in raw:
        raise ExportError('invalid_encoding')
    try:
        return raw.decode('utf-8')
    except UnicodeDecodeError:
        # A console code page only affects opaque names and localized labels.
        return raw.decode('latin-1')


def _lines(text):
    lines = text.splitlines()
    if any(len(line) > MAX_LINE for line in lines):
        raise ExportError('line_too_long')
    return lines


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate_field')
        result[key] = value
    return result


# ---------------------------------------------------------------- Linux

_LINUX_TYPES = {'unicast': 'unicast', 'local': 'local', 'broadcast': 'local', 'multicast': 'local',
                'anycast': 'local', 'nat': 'local', 'throw': 'local',
                'blackhole': 'blocking', 'unreachable': 'blocking', 'prohibit': 'blocking'}
_LINUX_ARGS = {'via', 'dev', 'proto', 'scope', 'src', 'metric', 'table', 'pref', 'expires', 'mtu',
               'advmss', 'initcwnd', 'initrwnd', 'hoplimit', 'realms', 'realm', 'from', 'tos',
               'dsfield', 'nhid', 'rtt', 'rttvar', 'rto_min', 'quickack', 'congctl', 'features',
               'window', 'weight', 'error', 'ssthresh', 'cwnd', 'reordering', 'fastopen_no_cookie',
               'ttl-propagate', 'priority'}
_LINUX_FLAGS = {'onlink', 'linkdown', 'dead', 'pervasive', 'notify', 'offload', 'trap',
                'rt_offload', 'rt_trap', 'rt_offload_failed', 'lock', 'cache'}
_LINUX_HEADER = re.compile(r'#\s*ipv([46])\s*', re.IGNORECASE | re.ASCII)


def _linux_fields(tokens, line):
    fields, index = {}, 0
    while index < len(tokens):
        token = tokens[index]
        if token in _LINUX_FLAGS:
            index += 1
            continue
        if token not in _LINUX_ARGS or index + 1 >= len(tokens) or token in fields:
            raise ExportError('unknown_route_field', line)
        value = tokens[index + 1]
        index += 2
        if token == 'via' and value in ('inet', 'inet6'):
            if index >= len(tokens):
                raise ExportError('unknown_route_field', line)
            value = tokens[index]
            index += 1
        fields[token] = value
    return fields


def _linux_text(text):
    segments, current, header = [], [], None
    for number, line in enumerate(_lines(text), 1):
        stripped = line.strip()
        if not stripped:
            continue
        match = _LINUX_HEADER.fullmatch(stripped)
        if match:
            if current or header is not None:
                segments.append((header, current))
            current, header = [], int(match[1])
            continue
        if stripped.startswith('#'):
            continue
        tokens = stripped.split()
        if line[:1].isspace() and tokens[0] == 'nexthop':
            if not current or current[-1]['multipath'] is None:
                raise ExportError('orphan_nexthop', number)
            current[-1]['multipath'].append((_linux_fields(tokens[1:], number), number))
            continue
        kind = 'unicast'
        if tokens[0] in _LINUX_TYPES:
            kind = _LINUX_TYPES[tokens[0]]
            tokens = tokens[1:]
        if not tokens:
            raise ExportError('invalid_destination', number)
        fields = _linux_fields(tokens[1:], number)
        multipath = [] if kind == 'unicast' and 'dev' not in fields and 'via' not in fields else None
        current.append(dict(dest=tokens[0], kind=kind, fields=fields, line=number, multipath=multipath))
    segments.append((header, current))
    routes = []
    for family, entries in segments:
        for entry in entries:
            entry['hops'] = entry['multipath'] or [(entry['fields'], entry['line'])]
        routes.extend(_linux_build(family, entries, lambda e: e['dest'], lambda e: e['kind'],
                                   lambda e: e['fields'].get('table'), lambda e: e['fields'].get('metric'),
                                   lambda e: [(f.get('via'), f.get('dev'), n) for f, n in e['hops']],
                                   lambda e: e['fields'].get('src'), lambda e: e['line']))
    return routes


def _linux_build(family, entries, dest, kind, table, metric, hops, source, line):
    """Shared family inference: an explicit header wins, else literals, else IPv4 like `ip route`."""
    if family is None:
        seen = set()
        for entry in entries:
            literals = [dest(entry) if dest(entry) != 'default' else None, source(entry)]
            literals += [gateway for gateway, _, _ in hops(entry)]
            seen.update(_family_of(item) for item in literals if item)
        seen.discard(None)
        if len(seen) > 1:
            raise ExportError('mixed_families_need_headers')
        family = seen.pop() if seen else 4
    routes = []
    for entry in entries:
        number = line(entry)
        net = _net(dest(entry), family, number)
        route_kind = kind(entry)
        name = table(entry)
        if name == 'local':
            route_kind = 'local'
        where = 'main' if name in (None, 'main', '254') else 'other'
        value = _metric(metric(entry), number)
        for gateway_text, dev, hop_line in hops(entry):
            gateway = None
            if gateway_text is not None:
                gateway = _ip(gateway_text)
                if gateway is None:
                    raise ExportError('invalid_gateway', hop_line)
            if dev is not None and (type(dev) is not str or not 1 <= len(dev) <= 64):
                raise ExportError('invalid_interface', hop_line)
            routes.append(Route(family, net, dev, gateway, value, route_kind, False, where))
    return routes


def _linux_json_items(items, family):
    if type(items) is not list:
        raise ExportError('invalid_linux_json')
    entries = []
    for number, item in enumerate(items, 1):
        if type(item) is not dict or type(item.get('dst')) is not str:
            raise ExportError('invalid_linux_json', number)
        hops = item.get('nexthops')
        if hops is None:
            hops = [item]
        if type(hops) is not list or not hops or any(type(hop) is not dict for hop in hops):
            raise ExportError('invalid_linux_json', number)
        parsed = []
        for hop in hops:
            gateway = hop.get('gateway')
            if gateway is None and type(hop.get('via')) is dict:
                gateway = hop['via'].get('host')
            if gateway is not None and type(gateway) is not str:
                raise ExportError('invalid_gateway', number)
            parsed.append((gateway, hop.get('dev'), number))
        kind = item.get('type', 'unicast')
        if kind not in _LINUX_TYPES:
            raise ExportError('invalid_linux_json', number)
        table = item.get('table')
        if table is not None and type(table) not in (str, int):
            raise ExportError('invalid_linux_json', number)
        source = item.get('prefsrc')
        entries.append(dict(dest=item['dst'], kind=_LINUX_TYPES[kind],
                            table=None if table is None else str(table), metric=item.get('metric'),
                            hops=parsed, source=source if type(source) is str else None, line=number))
    return _linux_build(family, entries, lambda e: e['dest'], lambda e: e['kind'], lambda e: e['table'],
                        lambda e: e['metric'], lambda e: e['hops'], lambda e: e['source'],
                        lambda e: e['line'])


# ---------------------------------------------------------------- macOS

_MAC_V4 = re.compile(r'(\d{1,3}(?:\.\d{1,3}){0,3})(?:/(\d{1,2}))?', re.ASCII)
_MAC_V6 = re.compile(r'([0-9a-fA-F:.]+)(?:%[^/\s]+)?(?:/(\d{1,3}))?', re.ASCII)


def _mac_dest(text, family, line):
    if text == 'default':
        return _DEFAULT[family]
    if family == 4:
        match = _MAC_V4.fullmatch(text)
        if not match:
            raise ExportError('invalid_destination', line)
        octets = match[1].split('.')
        prefix = int(match[2]) if match[2] else (32 if len(octets) == 4 else 8 * len(octets))
        return _net('.'.join(octets + ['0'] * (4 - len(octets))) + f'/{prefix}', 4, line)
    match = _MAC_V6.fullmatch(text)
    if not match:
        raise ExportError('invalid_destination', line)
    return _net(match[1] + (f'/{match[2]}' if match[2] else ''), 6, line)


def _macos_netstat(text):
    routes, family, netif, flags_at = [], None, None, None
    for number, line in enumerate(_lines(text), 1):
        tokens = line.split()
        if not tokens or line.strip() == 'Routing tables':
            continue
        if line.strip() in ('Internet:', 'Internet6:'):
            family, netif = (4 if line.strip() == 'Internet:' else 6), None
            continue
        if tokens[0] == 'Destination':
            if family is None or 'Netif' not in tokens or 'Flags' not in tokens:
                raise ExportError('invalid_netstat_header', number)
            netif, flags_at = tokens.index('Netif'), tokens.index('Flags')
            continue
        if family is None or netif is None:
            raise ExportError('netstat_row_outside_section', number)
        if len(tokens) <= netif:
            raise ExportError('invalid_netstat_row', number)
        flags = tokens[flags_at]
        if not flags.isalnum():
            raise ExportError('invalid_netstat_row', number)
        kind = 'blocking' if ('B' in flags or 'R' in flags) else 'unicast'
        if 'b' in flags or 'm' in flags:
            kind = 'local'
        routes.append(Route(family, _mac_dest(tokens[0], family, number), tokens[netif],
                            _ip(tokens[1]), None, kind, 'I' in flags))
    if family is None:
        raise ExportError('netstat_sections_missing')
    return routes


# ---------------------------------------------------------------- Windows

_SEPARATOR = re.compile(r'={10,}')
_V6_ROW = re.compile(r'(\d{1,10})\s+(\d{1,10})\s+([0-9a-fA-F:.%]+/\d{1,3})(?:\s+(\S+))?', re.ASCII)


def _windows_route_print(text):
    routes, v6_regions, region, pending = [], set(), 0, None
    seen_separator = False
    for number, line in enumerate(_lines(text), 1):
        stripped = line.strip()
        if _SEPARATOR.fullmatch(stripped):
            region, seen_separator, pending = region + 1, True, None
            continue
        if not stripped:
            continue
        if pending is not None:
            route, start = pending
            pending = None
            if len(stripped.split()) == 1 and not _V6_ROW.fullmatch(stripped):
                if region == min(v6_regions):
                    routes.append(Route(6, route[0], route[1], _ip(stripped), route[2]))
                continue
            raise ExportError('incomplete_ipv6_row', start)
        tokens = stripped.split()
        if (len(tokens) >= 4 and _V4.fullmatch(tokens[0]) and _V4.fullmatch(tokens[1])
                and tokens[-1].isdigit()):
            if len(tokens) == 4:
                continue  # Persistent Routes: dest, mask, gateway, metric. Not necessarily active.
            if not _V4.fullmatch(tokens[-2]):
                raise ExportError('invalid_route_row', number)
            try:
                net = ipaddress.IPv4Network(f'{tokens[0]}/{tokens[1]}', strict=True)
            except ValueError:
                raise ExportError('invalid_destination', number) from None
            gateway = _ip(tokens[2]) if len(tokens) == 5 else None
            routes.append(Route(4, net, 'v4:' + tokens[-2], gateway, _metric(tokens[-1], number)))
            continue
        match = _V6_ROW.fullmatch(stripped)
        if match:
            v6_regions.add(region)
            route = (_net(match[3], 6, number), 'v6:' + match[1], _metric(match[2], number))
            if match[4] is None:
                pending = (route, number)
            elif region == min(v6_regions):
                # Later IPv6 regions are "Persistent Routes".
                routes.append(Route(6, *route[:2], _ip(match[4]), route[2]))
            continue
        # Titles, column headers, "None", the interface list (names stay unread).
    if pending is not None:
        raise ExportError('incomplete_ipv6_row', pending[1])
    if not seen_separator:
        raise ExportError('route_print_structure_missing')
    return routes


def _windows_netroute(items):
    if type(items) is dict:
        items = [items]
    if type(items) is not list:
        raise ExportError('invalid_netroute_json')
    routes = []
    for number, item in enumerate(items, 1):
        if type(item) is not dict or type(item.get('DestinationPrefix')) is not str:
            raise ExportError('invalid_netroute_json', number)
        store = item.get('Store')
        if store in (0, 'PersistentStore'):
            continue
        prefix = item['DestinationPrefix']
        family = _family_of(prefix)
        if family is None:
            raise ExportError('invalid_destination', number)
        net = _net(prefix, family, number)
        hop = item.get('NextHop')
        if hop is not None and type(hop) is not str:
            raise ExportError('invalid_gateway', number)
        gateway = _ip(hop) if hop else None
        if hop and gateway is None:
            raise ExportError('invalid_gateway', number)
        if gateway is not None and gateway.is_unspecified:
            gateway = None
        index = item.get('InterfaceIndex', item.get('ifIndex'))
        alias = item.get('InterfaceAlias')
        if type(index) is int:
            iface = f'if:{index}'
        elif type(alias) is str and 1 <= len(alias) <= 256:
            iface = 'alias:' + alias
        else:
            raise ExportError('invalid_interface', number)
        route_metric = _metric(item.get('RouteMetric'), number)
        iface_metric = _metric(item.get('InterfaceMetric', item.get('ifMetric')), number)
        metric = None if route_metric is None else route_metric + (iface_metric or 0)
        routes.append(Route(family, net, iface, gateway, metric))
    return routes


# ---------------------------------------------------------------- records and dispatch

def _records(items):
    if type(items) is not list:
        raise ExportError('invalid_records')
    routes = []
    for number, item in enumerate(items, 1):
        if (type(item) is not dict or item.keys() - {'destination', 'gateway', 'interface', 'metric',
                                                      'type', 'scoped'}
                or type(item.get('destination')) is not str):
            raise ExportError('invalid_records', number)
        family = _family_of(item['destination']) if '/' in item['destination'] else None
        if family is None:
            raise ExportError('invalid_destination', number)
        net = _net(item['destination'], family, number)
        gateway = item.get('gateway')
        if gateway is not None:
            gateway = _ip(gateway)
            if gateway is None or gateway.version != family:
                raise ExportError('invalid_gateway', number)
        iface = item.get('interface')
        if iface is not None and (type(iface) is not str or not 1 <= len(iface) <= 256):
            raise ExportError('invalid_interface', number)
        kind = item.get('type', 'unicast')
        scoped = item.get('scoped', False)
        if kind not in ('unicast', 'blocking', 'local') or type(scoped) is not bool:
            raise ExportError('invalid_records', number)
        routes.append(Route(family, net, iface, gateway, _metric(item.get('metric'), number), kind, scoped))
    return routes


def _detect(text):
    stripped = text.lstrip()
    if stripped[:1] and stripped[0] in '{[':
        return 'json'
    lines = {line.strip() for line in text.splitlines()}
    if lines & {'Routing tables', 'Internet:', 'Internet6:'}:
        return 'macos-netstat'
    if any(_SEPARATOR.fullmatch(line) for line in lines):
        return 'windows-route-print'
    return 'linux-ip'


def _parse_routes(fmt, payload):
    if fmt == 'linux-ip':
        return _linux_text(payload)
    if fmt == 'macos-netstat':
        return _macos_netstat(payload)
    if fmt == 'windows-route-print':
        return _windows_route_print(payload)
    raise ExportError('unknown_format')


# ---------------------------------------------------------------- system proxy

_SCUTIL = re.compile(r'\s*(\w+)\s*:\s*(.*?)\s*')
_REG = re.compile(r'\s+(\S(?:.*?\S)?)\s{2,}(REG_\w+)(?:\s{2,}(.*?))?\s*')
_GSETTINGS = re.compile(r'org\.gnome\.system\.proxy(?:\.([a-z]+))?\s+([\w-]+)\s+(.*?)\s*')


def _endpoint(kind, host, port, enabled=True):
    if host is not None and (type(host) is not str or len(host) > 255):
        raise ExportError('invalid_system_proxy')
    if port is not None and (type(port) is not int or not 0 <= port <= 65535):
        raise ExportError('invalid_system_proxy')
    return dict(kind=kind, enabled=bool(enabled and (kind == 'pac' or (host and port))),
                host=host, port=port)


def _int(text):
    try:
        return int(text, 0)
    except (TypeError, ValueError):
        raise ExportError('invalid_system_proxy') from None


def _proxy_scutil(text):
    lines = [line for line in _lines(text) if line.strip()]
    if not lines or lines[0].strip() != '<dictionary> {':
        raise ExportError('invalid_system_proxy', 1)
    values, depth = {}, 0
    for number, line in enumerate(lines[1:], 2):
        stripped = line.strip()
        if stripped == '}':
            depth -= 1
            continue
        match = _SCUTIL.fullmatch(line)
        if not match:
            raise ExportError('invalid_system_proxy', number)
        if match[2].endswith('{'):
            depth += 1
        elif depth == 0:
            values[match[1]] = match[2]
    entries = []
    for kind, key in (('http', 'HTTP'), ('https', 'HTTPS'), ('socks', 'SOCKS')):
        if values.get(f'{key}Enable') == '1':
            port = values.get(f'{key}Port')
            entries.append(_endpoint(kind, values.get(f'{key}Proxy'), _int(port) if port else None))
    if values.get('ProxyAutoConfigEnable') == '1' or values.get('ProxyAutoDiscoveryEnable') == '1':
        entries.append(_endpoint('pac', None, None))
    return entries


def _split_server(server):
    entries = []
    for part in server.split(';'):
        part = part.strip()
        if not part:
            continue
        kind, _, address = part.rpartition('=')
        kind = {'': 'http', 'http': 'http', 'https': 'https', 'socks': 'socks'}.get(kind.lower())
        address = re.sub(r'^[a-z0-9]+://', '', address, flags=re.IGNORECASE)
        match = re.fullmatch(r'(\[[^\]]+\]|[^:\[\]]+):(\d{1,5})', address)
        if kind is None or not match:
            raise ExportError('invalid_system_proxy')
        entries.append(_endpoint(kind, match[1].strip('[]'), _int(match[2])))
    return entries


def _proxy_reg(text):
    """`reg query` of the Internet Settings key. Values of listed subkeys are ignored."""
    values, headers = {}, 0
    for number, line in enumerate(_lines(text), 1):
        if not line.strip():
            continue
        if line.startswith('HKEY_'):
            headers += 1
            continue
        match = _REG.fullmatch(line)
        if not headers or not match:
            raise ExportError('invalid_system_proxy', number)
        if headers == 1:
            values[match[1]] = (match[2], match[3] or '')
    if not headers:
        raise ExportError('invalid_system_proxy')
    entries = []
    enabled = values.get('ProxyEnable', ('', '0x0'))[1]
    if _int(enabled) and values.get('ProxyServer', ('', ''))[1]:
        entries.extend(_split_server(values['ProxyServer'][1]))
    if values.get('AutoConfigURL', ('', ''))[1] or _int(values.get('AutoDetect', ('', '0x0'))[1]):
        entries.append(_endpoint('pac', None, None))
    return entries


def _proxy_gsettings(text):
    values = {}
    for number, line in enumerate(_lines(text), 1):
        if not line.strip():
            continue
        match = _GSETTINGS.fullmatch(line)
        if not match:
            raise ExportError('invalid_system_proxy', number)
        if match[1] in (None, 'http', 'https', 'socks'):
            values[(match[1], match[2])] = match[3].strip("'")
    mode = values.get((None, 'mode'))
    if mode not in ('none', 'manual', 'auto'):
        raise ExportError('invalid_system_proxy')
    if mode == 'auto':
        return [_endpoint('pac', None, None)]
    if mode == 'none':
        return []
    entries = []
    for kind in ('http', 'https', 'socks'):
        host = values.get((kind, 'host')) or None
        port = values.get((kind, 'port'))
        entries.append(_endpoint(kind, host, _int(port) if port else None))
    return [entry for entry in entries if entry['enabled']]


def _proxy(value):
    if type(value) is not dict or type(value.get('format')) is not str:
        raise ExportError('invalid_system_proxy')
    fmt = value['format']
    if fmt == 'none' and value.keys() == {'format'}:
        return []
    if fmt == 'records' and value.keys() == {'format', 'entries'}:
        entries = value['entries']
        if type(entries) is not list or len(entries) > MAX_PROXY_ENTRIES:
            raise ExportError('invalid_system_proxy')
        result = []
        for entry in entries:
            if (type(entry) is not dict or entry.keys() - {'kind', 'enabled', 'host', 'port'}
                    or entry.get('kind') not in ('http', 'https', 'socks', 'pac')
                    or type(entry.get('enabled')) is not bool):
                raise ExportError('invalid_system_proxy')
            endpoint = _endpoint(entry['kind'], entry.get('host'), entry.get('port'), entry['enabled'])
            if entry['enabled'] and not endpoint['enabled']:
                raise ExportError('invalid_system_proxy')
            result.append(endpoint)
        return [entry for entry in result if entry['enabled']]
    if fmt in ('macos-scutil', 'windows-reg', 'linux-gsettings') and value.keys() == {'format', 'text'}:
        if type(value['text']) is not str:
            raise ExportError('invalid_system_proxy')
        parser = {'macos-scutil': _proxy_scutil, 'windows-reg': _proxy_reg,
                  'linux-gsettings': _proxy_gsettings}[fmt]
        return parser(value['text'])
    raise ExportError('invalid_system_proxy')


# ---------------------------------------------------------------- envelope

_PLAN_IPV6 = ('tunnel', 'block', 'leave', 'unknown')
_PORT_ROLES = ('port', 'api_port', 'gateway_port')


def _plan(value):
    if (type(value) is not dict or value.keys() - {'full_tunnel', 'ipv6', 'prefixes', 'ports'}
            or type(value.get('full_tunnel')) is not bool):
        raise ExportError('invalid_plan')
    ipv6 = value.get('ipv6', 'unknown')
    prefixes = value.get('prefixes', [])
    ports = value.get('ports', {})
    if (ipv6 not in _PLAN_IPV6 or type(prefixes) is not list or len(prefixes) > MAX_PLAN_PREFIXES
            or type(ports) is not dict or ports.keys() - set(_PORT_ROLES)):
        raise ExportError('invalid_plan')
    nets = []
    for prefix in prefixes:
        family = _family_of(prefix) if type(prefix) is str and '/' in prefix else None
        if family is None:
            raise ExportError('invalid_plan')
        net = _net(prefix, family)
        if net.prefixlen < 2 or net.is_loopback or net.is_link_local or net.is_multicast:
            raise ExportError('invalid_plan')
        nets.append(net)
    for number in ports.values():
        if number is not None and (type(number) is not int or not 0 <= number <= 65535):
            raise ExportError('invalid_plan')
    return dict(full_tunnel=value['full_tunnel'], ipv6=ipv6, prefixes=nets,
                ports={role: ports.get(role) for role in _PORT_ROLES})


def _envelope(document):
    allowed = {'version', 'os', 'routes', 'interfaces', 'system_proxy', 'plan'}
    if type(document) is not dict or document.get('version') != 1 or type(document['version']) is not int:
        raise ExportError('invalid_document')
    if (document.keys() - allowed or not isinstance(document.get('os'), str)
            or document.get('os') not in OSES or type(document.get('routes')) is not dict):
        raise ExportError('invalid_document')
    section = document['routes']
    fmt = section.get('format')
    if not isinstance(fmt, str) or fmt not in FORMATS:
        raise ExportError('unknown_format')
    if FORMATS[fmt] not in (None, document['os']):
        raise ExportError('os_format_mismatch')
    if fmt == 'linux-ip-json':
        if section.keys() - {'format', 'ipv4', 'ipv6'}:
            raise ExportError('invalid_document')
        routes = []
        for key, family in (('ipv4', 4), ('ipv6', 6)):
            if key in section:
                routes += _linux_json_items(section[key], family)
    elif fmt in ('windows-netroute-json', 'records'):
        if section.keys() != {'format', 'items'}:
            raise ExportError('invalid_document')
        routes = (_windows_netroute if fmt != 'records' else _records)(section['items'])
    else:
        if section.keys() != {'format', 'text'} or type(section['text']) is not str:
            raise ExportError('invalid_document')
        routes = _parse_routes(fmt, section['text'])
    declared = document.get('interfaces', {})
    if (type(declared) is not dict or len(declared) > MAX_DECLARED
            or any(role not in ('tunnel', 'physical', 'unknown') for role in declared.values())):
        raise ExportError('invalid_interfaces')
    proxy = _proxy(document['system_proxy']) if 'system_proxy' in document else None
    plan = _plan(document['plan']) if 'plan' in document else None
    return dict(os=document['os'], format=fmt, routes=routes, declared=declared, proxy=proxy, plan=plan)


def _raw(text, fmt):
    if fmt == 'auto':
        fmt = _detect(text)
    if fmt == 'json':
        try:
            document = json.loads(text, object_pairs_hook=_unique)
        except (ValueError, RecursionError):
            raise ExportError('invalid_json') from None
        if type(document) is dict and 'version' in document:
            return _envelope(document)
        sample = document[0] if type(document) is list and document else document
        if type(sample) is dict and 'DestinationPrefix' in sample:
            fmt = 'windows-netroute-json'
        elif type(sample) is dict and 'dst' in sample:
            fmt = 'linux-ip-json'
        else:
            raise ExportError('unknown_format')
        return _raw_json(document, fmt)
    if fmt in ('linux-ip-json', 'windows-netroute-json'):
        try:
            document = json.loads(text, object_pairs_hook=_unique)
        except (ValueError, RecursionError):
            raise ExportError('invalid_json') from None
        return _raw_json(document, fmt)
    if not isinstance(fmt, str) or fmt not in FORMATS or fmt == 'records':
        raise ExportError('unknown_format')
    return dict(os=FORMATS[fmt], format=fmt, routes=_parse_routes(fmt, text), declared={},
                proxy=None, plan=None)


def _raw_json(document, fmt):
    routes = _linux_json_items(document, None) if fmt == 'linux-ip-json' else _windows_netroute(document)
    return dict(os=FORMATS[fmt], format=fmt, routes=routes, declared={}, proxy=None, plan=None)


# ---------------------------------------------------------------- analysis

_TEXT = {
    'plan_missing': (
        ('План установки не передан; проверки выполнены для полного туннеля без решения по IPv6.',
         'No installation plan was supplied; checks assume a full tunnel with no IPv6 decision.'),
        ('Добавьте раздел plan в конверт v1, чтобы проверить ваш реальный план.',
         'Add a plan section to an envelope v1 to check your actual plan.')),
    'default_absent': (
        ('В выгрузке нет маршрута по умолчанию для IPv{f}.',
         'The export has no IPv{f} default route.'),
        ('Убедитесь, что выгрузка полная и сделана при подключённой сети.',
         'Make sure the export is complete and was taken while the network was connected.')),
    'split_default': (
        ('Интерфейсов с парой маршрутов /1, перекрывающей маршрут по умолчанию IPv{f}: {n}.',
         'Interfaces with a /1 route pair overriding the IPv{f} default: {n}.'),
        ('Пара /1 выигрывает у любого маршрута /0. Отключите другой клиент на время установки '
         'или согласуйте, какой из туннелей будет основным.',
         'A /1 pair wins over any /0 route. Disconnect the other client while installing '
         'or decide which tunnel should be primary.')),
    'half_split': (
        ('Интерфейсов только с одной половиной /1 для IPv{f}: {n}.',
         'Interfaces with only one /1 half for IPv{f}: {n}.'),
        ('Половина адресов уходит другим путём. Проверьте, не осталась ли выгрузка неполной '
         'и не сбоит ли другой клиент.',
         'Half of the address space takes another path. Check whether the export is incomplete '
         'or another client is misbehaving.')),
    'multiple_defaults': (
        ('Интерфейсов с собственным маршрутом по умолчанию IPv{f}: {n}.',
         'Interfaces with their own IPv{f} default route: {n}.'),
        ('Это бывает при нескольких подключениях или при другом VPN. Перед установкой оставьте '
         'один основной путь или проверьте метрики.',
         'This happens with several uplinks or another VPN. Keep one primary path or check the '
         'metrics before installing.')),
    'metric_tie': (
        ('Маршрутов по умолчанию IPv{f} с одинаковой наименьшей метрикой: {n}.',
         'IPv{f} default routes sharing the lowest metric: {n}.'),
        ('Выбор пути неоднозначен. Задайте разные метрики штатными настройками ОС.',
         'Path selection is ambiguous. Assign different metrics in the OS network settings.')),
    'metric_unknown': (
        ('Метрики маршрутов по умолчанию IPv{f} в выгрузке отсутствуют.',
         'The export has no metrics for the IPv{f} default routes.'),
        ('Приоритет путей по этой выгрузке не определить.',
         'Path priority cannot be determined from this export.')),
    'tunnel_capture': (
        ('Интерфейсов, которые по устройству маршрутов похожи на туннель и забирают весь трафик IPv{f}: {n}.',
         'Interfaces that look like a tunnel by route structure and capture all IPv{f} traffic: {n}.'),
        ('Возможно, активен другой VPN. Имя адаптера не используется как доказательство. '
         'Проверьте вручную и отключите другой клиент перед включением полного туннеля.',
         'Another VPN may be active. Adapter names are not used as evidence. Check manually and '
         'disconnect the other client before enabling the full tunnel.')),
    'declared_capture': (
        ('Интерфейсов, отмеченных владельцем как туннель и забирающих весь трафик IPv{f}: {n}.',
         'Interfaces declared by the owner as a tunnel and capturing all IPv{f} traffic: {n}.'),
        ('Отключите этот туннель или выберите режим без полного туннеля.',
         'Disconnect that tunnel or choose a mode without a full tunnel.')),
    'competing_tunnels': (
        ('Туннельных интерфейсов, одновременно претендующих на весь трафик IPv{f}: {n}.',
         'Tunnel interfaces simultaneously claiming all IPv{f} traffic: {n}.'),
        ('Два захвата маршрута по умолчанию ведут к непредсказуемому пути. Оставьте один.',
         'Two default captures make the path unpredictable. Keep only one.')),
    'declared_split': (
        ('Интерфейсов, отмеченных как туннель, без захвата всего трафика IPv{f}: {n}.',
         'Interfaces declared as a tunnel without capturing all IPv{f} traffic: {n}.'),
        ('Раздельный туннель другого клиента может пересекаться с вашими подсетями.',
         'The split tunnel of another client may overlap with your prefixes.')),
    'blocking_default': (
        ('Блокирующих маршрутов по умолчанию IPv{f}: {n}.',
         'Blocking IPv{f} default routes: {n}.'),
        ('Похоже на аварийный выключатель другого клиента. Отключите его штатно перед установкой.',
         'This looks like another client\'s kill switch. Turn it off through that client before installing.')),
    'policy_default': (
        ('Маршрутов по умолчанию IPv{f} в дополнительных таблицах: {n}.',
         'IPv{f} default routes in additional tables: {n}.'),
        ('Без выгрузки `ip rule` неизвестно, применяются ли они. Добавьте её для проверки вручную.',
         'Without an `ip rule` export it is unknown whether they apply. Review it manually.')),
    'policy_rules_missing': (
        ('Правила выбора таблиц маршрутизации не переданы.',
         'Routing policy rules were not supplied.'),
        ('Вывод по дополнительным таблицам предварительный.',
         'Conclusions about additional tables are preliminary.')),
    'pinned_hosts': (
        ('Маршрутов к отдельным адресам через шлюз при наличии туннельного захвата: {n}.',
         'Host routes through a gateway while a tunnel capture exists: {n}.'),
        ('Так часто закрепляют адрес сервера другого VPN. Это предположение, а не факт.',
         'This is a common way to pin another VPN server address. It is an assumption, not a fact.')),
    'duplicate_prefixes': (
        ('Одинаковых подсетей на разных интерфейсах: {n}.',
         'Identical prefixes on different interfaces: {n}.'),
        ('Адреса в этих подсетях могут уйти не тем путём. Измените подсеть VPN или локальной сети.',
         'Addresses in these prefixes may take the wrong path. Change the VPN or local subnet.')),
    'overlapping_prefixes': (
        ('Подсетей, частично перекрытых более узким маршрутом другого интерфейса: {n}.',
         'Prefixes partly covered by a narrower route of another interface: {n}.'),
        ('Часть локальной сети может стать недоступной. Сверьте адресацию сетей.',
         'Part of a local network may become unreachable. Review the address plans.')),
    'ipv6_routes_missing': (
        ('В выгрузке нет маршрутов IPv6.',
         'The export contains no IPv6 routes.'),
        ('Добавьте выгрузку IPv6 или учтите, что путь IPv6 не проверен.',
         'Add the IPv6 export or treat the IPv6 path as unverified.')),
    'ipv6_plan_unknown': (
        ('Есть маршрут по умолчанию IPv6, но план не определяет обработку IPv6.',
         'An IPv6 default route exists, but the plan has no IPv6 decision.'),
        ('Трафик IPv6 может идти мимо туннеля только для IPv4. Выберите в плане tunnel или block.',
         'IPv6 traffic may bypass an IPv4-only tunnel. Choose tunnel or block in the plan.')),
    'ipv6_bypass_planned': (
        ('План оставляет IPv6 вне полного туннеля при наличии маршрута по умолчанию IPv6.',
         'The plan leaves IPv6 outside the full tunnel while an IPv6 default route exists.'),
        ('Убедитесь, что это осознанный выбор.',
         'Make sure this is intentional.')),
    'planned_prefix_overlap': (
        ('Запланированных подсетей, пересекающихся с существующими маршрутами: {n}.',
         'Planned prefixes overlapping existing routes: {n}.'),
        ('Выберите для туннеля свободную подсеть.',
         'Choose a free prefix for the tunnel.')),
    'system_proxy_missing': (
        ('Настройки системного прокси не переданы.',
         'System proxy settings were not supplied.'),
        ('Добавьте раздел system_proxy, чтобы проверить их.',
         'Add a system_proxy section to check them.')),
    'system_proxy_auto': (
        ('Включена автоматическая настройка системного прокси.',
         'Automatic system proxy configuration is enabled.'),
        ('Сценарий автонастройки нельзя оценить офлайн. Проверьте его вручную.',
         'An auto-configuration script cannot be evaluated offline. Review it manually.')),
    'system_proxy_remote': (
        ('Системный прокси указывает на внешний узел: {n}.',
         'The system proxy points to an external host: {n}.'),
        ('Приложения, учитывающие системный прокси, будут выходить через него, а не только через туннель.',
         'Applications that honour the system proxy will exit through it, not only through the tunnel.')),
    'system_proxy_local_other': (
        ('Системный прокси указывает на локальный порт вне плана Workbench: {n}.',
         'The system proxy points to a local port outside the Workbench plan: {n}.'),
        ('Возможно, трафик перехватывает другой локальный клиент. Владелец порта не установлен.',
         'Another local client may intercept traffic. Port ownership is unverified.')),
    'system_proxy_workbench_port': (
        ('Системный прокси указывает на запланированный порт шлюза Workbench: {n}.',
         'The system proxy points to the planned Workbench gateway port: {n}.'),
        ('Владелец порта не установлен; убедитесь, что это ваш шлюз.',
         'Port ownership is unverified; make sure it is your gateway.')),
    'system_proxy_port_clash': (
        ('Системный прокси указывает на порт, запланированный для другой службы Workbench: {n}.',
         'The system proxy points to a port planned for another Workbench service: {n}.'),
        ('Назначьте разные порты, иначе прокси-запросы попадут не в шлюз.',
         'Use different ports, otherwise proxy requests reach the wrong service.')),
    'local_port_duplicate': (
        ('Один номер порта запланирован для нескольких служб: {n}.',
         'One port number is planned for several services: {n}.'),
        ('Укажите разные порты.', 'Choose different ports.')),
    'saved_port_conflict': (
        ('Конфликтов запланированных портов с сохранёнными настройками: {n}.',
         'Planned port conflicts with saved settings: {n}.'),
        ('Подробности: proxy-workbench doctor --port-details.',
         'Details: proxy-workbench doctor --port-details.')),
}


def _finding(code, basis, severity, count=None, key=None, family=None):
    summary, advice = _TEXT[key or code]
    fill = dict(n=count if count is not None else '', f=family or '')
    return dict(code=code, basis=basis, severity=severity, count=count,
                summary=tr(*summary).format(**fill), advice=tr(*advice).format(**fill))


def _special(net):
    if net.is_loopback or net.is_link_local or net.is_multicast:
        return True
    return net.version == 4 and (net.subnet_of(ipaddress.ip_network('240.0.0.0/4'))
                                 or net.subnet_of(ipaddress.ip_network('0.0.0.0/8')))


def _host(net):
    return net.prefixlen == net.max_prefixlen


_PREFIXES = ('v4:', 'v6:', 'if:', 'alias:')


def _roles(routes, declared):
    """Owner declarations match an interface identifier with or without the parser prefix."""
    roles, used = {}, set()
    for iface in {route.iface for route in routes if route.iface is not None}:
        keys = [iface] + [iface[len(p):] for p in _PREFIXES if iface.startswith(p)]
        for key in keys:
            if key in declared:
                roles[iface] = declared[key]
                used.add(key)
                break
    return roles, len(declared.keys() - used)


def _windows_vpn_routes(family, active, connections, captures, findings):
    """Classify a connected RAS VPN only on an exact, stable interface join."""
    networks = {r.iface for r in active if not _host(r.net) and not _special(r.net)}
    confirmed = set()
    totals = dict(full=0, specific=0, absent=0, unmapped=0)
    for pair in connections:
        keys = pair[0 if family == 4 else 1]
        if not active or not keys:
            totals['unmapped'] += 1
        elif keys & captures:
            confirmed.update(keys & captures)
            totals['full'] += 1
        elif keys & networks:
            totals['specific'] += 1
        else:
            totals['absent'] += 1
    if totals['full']:
        findings.append(_finding(f'ipv{family}_windows_vpn_full', 'evidence', 'conflict',
                                 totals['full'], 'windows_vpn_full', family))
    if totals['specific']:
        findings.append(_finding(f'ipv{family}_windows_vpn_specific', 'evidence', 'warning',
                                 totals['specific'], 'windows_vpn_specific', family))
    if totals['absent']:
        findings.append(_finding(f'ipv{family}_windows_vpn_absent', 'evidence', 'info',
                                 totals['absent'], 'windows_vpn_absent', family))
    if totals['unmapped']:
        findings.append(_finding(f'ipv{family}_windows_vpn_unmapped', 'missing', 'info',
                                 totals['unmapped'], 'windows_vpn_unmapped', family))
    return confirmed


def _family(routes, family, declared, plan, findings, *, windows_local=False, connections=None):
    rows = [r for r in routes if r.family == family]
    active = [r for r in rows if r.kind == 'unicast' and r.table == 'main' and not r.scoped]
    blocking = [r for r in rows if r.kind == 'blocking' and r.net == _DEFAULT[family]]
    policy = [r for r in rows if r.kind == 'unicast' and r.table == 'other' and r.net == _DEFAULT[family]]
    full = plan['full_tunnel']
    hard = 'conflict' if full else 'warning'
    defaults, halves, global6 = {}, {}, set()
    for route in active:
        if route.net == _DEFAULT[family]:
            defaults.setdefault(route.iface, []).append(route)
        elif route.net in _HALVES[family]:
            halves.setdefault(route.iface, set()).add(route.net)
        elif family == 6 and route.net == _GLOBAL6:
            global6.add(route.iface)
    pairs = {iface for iface, nets in halves.items() if len(nets) == 2}
    single = set(halves) - pairs
    captures = set(defaults) | pairs | global6
    confirmed = (_windows_vpn_routes(family, active, connections, captures, findings)
                 if windows_local and connections else set())

    def tunnel_like(iface):
        role = declared.get(iface)
        if role in ('tunnel', 'physical'):
            return role == 'tunnel'
        if iface in pairs or iface in global6:
            return True
        return any(route.gateway is None for route in defaults.get(iface, ()))

    tunnels = confirmed | {iface for iface in captures if tunnel_like(iface)}
    declared_tunnels = {iface for iface in tunnels if declared.get(iface) == 'tunnel'}
    if not captures and not blocking and (family == 4 or rows):
        findings.append(_finding(f'ipv{family}_default_absent', 'evidence', 'warning' if family == 4 else 'info',
                                 key='default_absent', family=family))
    if pairs:
        findings.append(_finding(f'ipv{family}_split_default', 'evidence', hard, len(pairs),
                                 'split_default', family))
    if single:
        findings.append(_finding(f'ipv{family}_half_split', 'evidence', 'warning', len(single),
                                 'half_split', family))
    if len(defaults) > 1:
        findings.append(_finding(f'ipv{family}_multiple_defaults', 'evidence', 'warning', len(defaults),
                                 'multiple_defaults', family))
        best = [min((r.metric for r in group if r.metric is not None), default=None)
                for group in defaults.values()]
        if None in best:
            findings.append(_finding(f'ipv{family}_default_metric_unknown', 'missing', 'info',
                                     key='metric_unknown', family=family))
        elif best.count(min(best)) > 1:
            findings.append(_finding(f'ipv{family}_default_metric_tie', 'evidence', 'warning',
                                     best.count(min(best)), 'metric_tie', family))
    if declared_tunnels:
        findings.append(_finding(f'ipv{family}_declared_tunnel_capture', 'evidence', hard,
                                 len(declared_tunnels), 'declared_capture', family))
    inferred = tunnels - declared_tunnels - confirmed
    if inferred:
        findings.append(_finding(f'ipv{family}_tunnel_like_capture', 'assumption',
                                 'warning' if windows_local else hard,
                                 len(inferred), 'tunnel_capture', family))
    if len(tunnels) > 1:
        uncertain = windows_local and len(confirmed) < 2
        findings.append(_finding(f'ipv{family}_competing_tunnel_defaults',
                                 'assumption' if uncertain else 'evidence', 'warning' if uncertain else 'conflict',
                                 len(tunnels), 'competing_tunnels', family))
    split_declared = {iface for iface, role in declared.items() if role == 'tunnel'
                      and iface not in captures and any(r.iface == iface for r in rows)}
    if split_declared:
        findings.append(_finding(f'ipv{family}_declared_split_tunnel', 'evidence', 'info',
                                 len(split_declared), 'declared_split', family))
    if blocking:
        findings.append(_finding(f'ipv{family}_blocking_default', 'evidence', hard, len(blocking),
                                 'blocking_default', family))
    if policy:
        findings.append(_finding(f'ipv{family}_policy_table_default', 'assumption', 'warning', len(policy),
                                 'policy_default', family))
        findings.append(_finding(f'ipv{family}_policy_rules_missing', 'missing', 'info',
                                 key='policy_rules_missing', family=family))
    if tunnels:
        pinned = {r.net for r in active if _host(r.net) and r.gateway is not None
                  and r.iface not in tunnels and not _special(r.net)}
        if pinned:
            findings.append(_finding(f'ipv{family}_pinned_host_routes', 'assumption', 'info', len(pinned),
                                     'pinned_hosts', family))

    # Plain prefixes: not a capture, not a host route, not a special-purpose range.
    owners = {}
    for route in active:
        if (route.net.prefixlen >= 2 and route.net != _GLOBAL6 and not _host(route.net)
                and not _special(route.net)):
            owners.setdefault(route.net, set()).add(route.iface)
    duplicates = sum(len(ifaces) > 1 for ifaces in owners.values())
    if duplicates:
        findings.append(_finding(f'ipv{family}_duplicate_prefixes', 'evidence', 'warning', duplicates,
                                 'duplicate_prefixes', family))
    overlaps = 0
    for net, ifaces in owners.items():
        for length in range(2, net.prefixlen):
            wider = owners.get(net.supernet(new_prefix=length))
            if wider and wider - ifaces:
                overlaps += 1
                break
    if overlaps:
        findings.append(_finding(f'ipv{family}_overlapping_prefixes', 'evidence', 'warning', overlaps,
                                 'overlapping_prefixes', family))
    planned = [net for net in plan['prefixes'] if net.version == family]
    clashes = sum(any(net.overlaps(other) for other in owners) for net in planned)
    if clashes:
        findings.append(_finding(f'ipv{family}_planned_prefix_overlap', 'evidence', 'conflict', clashes,
                                 'planned_prefix_overlap'))
    if family == 6:
        if not rows:
            findings.append(_finding('ipv6_routes_missing', 'missing', 'info'))
        elif set(defaults) - tunnels and full:
            if plan['ipv6'] == 'unknown':
                findings.append(_finding('ipv6_plan_unknown', 'assumption', 'warning'))
            elif plan['ipv6'] == 'leave':
                findings.append(_finding('ipv6_bypass_planned', 'evidence', 'warning'))
    return dict(routes=len(active), ignored=len(rows) - len(active))


def _loopback(host):
    if host.lower() in ('localhost', 'localhost.'):
        return True
    address = _ip(host)
    return address is not None and (getattr(address, 'ipv4_mapped', None) or address).is_loopback


def _ports(plan, proxy, data_dir, findings):
    ports = plan['ports']
    fixed = {}
    for role, number in ports.items():
        if number:
            fixed.setdefault(number, []).append(role)
    checked = 'none'
    if data_dir is not None and any(number is not None for number in ports.values()):
        from . import port_diagnostics
        result = port_diagnostics.inspect(Path(data_dir), **ports)
        checked = 'with_saved_settings'
        if result['conflicts']:
            findings.append(_finding('saved_port_conflict', 'evidence', 'conflict', result['conflicts']))
        sources = dict(result['sources'])
    else:
        sources = None
        if fixed:
            checked = 'requested_only'
        duplicates = sum(len(roles) > 1 for roles in fixed.values())
        if duplicates:
            findings.append(_finding('local_port_duplicate', 'evidence', 'conflict', duplicates))
    if proxy is None:
        findings.append(_finding('system_proxy_missing', 'missing', 'info'))
        return checked, sources
    if any(entry['kind'] == 'pac' for entry in proxy):
        findings.append(_finding('system_proxy_auto', 'assumption', 'warning'))
    remote = local_other = ours = clash = 0
    for entry in proxy:
        if entry['kind'] == 'pac':
            continue
        if not _loopback(entry['host']):
            remote += 1
        elif entry['port'] == ports['gateway_port'] and ports['gateway_port']:
            ours += 1
        elif entry['port'] in fixed:
            clash += 1
        else:
            local_other += 1
    for code, basis, severity, count in (
            ('system_proxy_remote', 'evidence', 'warning', remote),
            ('system_proxy_local_other', 'assumption', 'warning', local_other),
            ('system_proxy_workbench_port', 'assumption', 'info', ours),
            ('system_proxy_port_clash', 'evidence', 'conflict', clash)):
        if count:
            findings.append(_finding(code, basis, severity, count))
    return checked, sources


def _report(parsed, data_dir, *, windows_local=False, connections=None):
    routes = parsed['routes']
    if len(routes) > MAX_ROUTES:
        raise ExportError('too_many_routes')
    if not routes:
        raise ExportError('no_routes')
    findings = []
    if windows_local:
        if connections is None:
            findings.append(_finding('windows_vpn_unknown', 'missing', 'info'))
        elif connections:
            findings.append(_finding('windows_vpn_active', 'evidence', 'info', len(connections)))
        else:
            findings.append(_finding('windows_vpn_none', 'evidence', 'info', 0))
    plan = parsed['plan']
    if plan is None:
        findings.append(_finding('plan_missing', 'missing', 'info'))
        plan = dict(full_tunnel=True, ipv6='unknown', prefixes=[], ports=dict.fromkeys(_PORT_ROLES))
    declared, unmatched = _roles(routes, parsed['declared'])
    v4 = _family(routes, 4, declared, plan, findings, windows_local=windows_local, connections=connections)
    v6 = _family(routes, 6, declared, plan, findings, windows_local=windows_local, connections=connections)
    checked, sources = _ports(plan, parsed['proxy'], data_dir, findings)
    severities = {f['severity'] for f in findings}
    complete = not any(f['basis'] == 'missing' for f in findings)
    if 'conflict' in severities:
        verdict = 'conflict_signal'
    elif 'warning' in severities:
        verdict = 'review_needed'
    elif not complete:
        verdict = 'incomplete'
    else:
        verdict = 'no_conflict_observed'
    rank = {'conflict': 0, 'warning': 1, 'info': 2}
    findings.sort(key=lambda f: rank[f['severity']])
    counts = dict(ipv4_routes=v4['routes'], ipv6_routes=v6['routes'], ignored_routes=v4['ignored'] + v6['ignored'],
                  interfaces=len({r.iface for r in routes if r.iface is not None}),
                  declared_interfaces=len(declared), declared_unmatched=unmatched,
                  proxy_entries=None if parsed['proxy'] is None else len(parsed['proxy']))
    report = dict(version=1, verdict=verdict, complete=complete, os=parsed['os'], format=parsed['format'],
                  counts=counts, adapter_names_used=False, ports_checked=checked, findings=findings)
    if sources is not None:
        report['port_sources'] = sources
    return report


def _invalid(error):
    return dict(version=1, verdict='invalid_input', reason=error.reason, line=error.line)


def analyze(document, *, data_dir=None):
    """Analyze a decoded envelope v1 dictionary."""
    try:
        return _report(_envelope(document), data_dir)
    except ExportError as error:
        return _invalid(error)
    except RecursionError:
        return _invalid(ExportError('invalid_document'))


def analyze_bytes(raw, fmt='auto', *, data_dir=None):
    """Analyze one bounded export. ``fmt`` is 'auto', 'json' or a key of FORMATS except 'records'."""
    if type(raw) is not bytes or len(raw) > MAX_BYTES:
        return _invalid(ExportError('invalid_size'))
    try:
        return _report(_raw(_decode(raw), fmt), data_dir)
    except ExportError as error:
        return _invalid(error)
    except RecursionError:
        return _invalid(ExportError('invalid_document'))


def analyze_local():
    """Read the current routing table only when explicitly requested."""
    from . import vpn_local_routes

    try:
        document, connections = vpn_local_routes.local_evidence()
        parsed = _envelope(document)
        report = _report(parsed, None, windows_local=parsed['os'] == 'windows', connections=connections)
    except vpn_local_routes.ExportError as error:
        return _invalid(error)
    except (OSError, ValueError, RuntimeError, OverflowError):
        return _invalid(ExportError('file_unreadable'))
    if report['verdict'] == 'invalid_input':
        return report
    # Never include an unfiltered snapshot, interface name or command output.
    return dict(version=1, verdict=report['verdict'], complete=report['complete'],
                os=report['os'], format=report['format'], counts=report['counts'],
                findings=[{key: row[key] for key in ('code', 'basis', 'severity', 'count')}
                          for row in report['findings']])


def read_export(path):
    """Read one regular, unlinked file without following a final symlink."""
    path = Path(path)
    try:
        before = path.lstat()
        if not stat.S_ISREG(before.st_mode):
            raise ExportError('not_a_regular_file')
        if before.st_size > MAX_BYTES:
            raise ExportError('invalid_size')
        flags = (os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0)
                 | getattr(os, 'O_NONBLOCK', 0))
        with os.fdopen(os.open(path, flags), 'rb') as stream:
            if not os.path.samestat(before, os.fstat(stream.fileno())):
                raise ExportError('not_a_regular_file')
            raw = stream.read(MAX_BYTES + 1)
    except FileNotFoundError:
        raise ExportError('file_missing') from None
    except OSError:
        raise ExportError('file_unreadable') from None
    if len(raw) > MAX_BYTES:
        raise ExportError('invalid_size')
    return raw


# ---------------------------------------------------------------- guidance
#
# Constant, reviewed texts only: no input text, interface name, address, host
# or path is ever inserted. The only substitution is the address family
# number in the per-family codes. The UI uses ``guidance_catalog()``.

LANGUAGES = ('ru', 'en')

CATEGORIES = ('other_vpn', 'default_route', 'address_overlap', 'ipv6', 'system_proxy', 'local_ports',
              'missing_data', 'input')
CATEGORY_TITLES = {
    'other_vpn': ('Другой VPN или туннель', 'Another VPN or tunnel'),
    'default_route': ('Маршрут по умолчанию', 'Default route'),
    'address_overlap': ('Пересечение подсетей', 'Overlapping subnets'),
    'ipv6': ('Путь IPv6', 'IPv6 path'),
    'system_proxy': ('Системный прокси', 'System proxy'),
    'local_ports': ('Локальные порты', 'Local ports'),
    'missing_data': ('Недостаточно данных', 'Missing data'),
    'input': ('Файл диагностики', 'Diagnostic file'),
}

_S_RECHECK = ('Сохраните выгрузку заново и повторите проверку.',
              'Save a new export and run this check again.')
_S_RERUN = ('Повторите проверку с исправленным планом.', 'Run the check again with the corrected plan.')
_S_REEXPORT = ('Сохраните выгрузку заново штатной командой ОС и не правьте её вручную (см. подсказку для вашей ОС).',
               'Save the export again with the standard OS command and do not edit it by hand '
               '(see the hint for your OS).')
_S_CORPORATE = ('Рабочий или корпоративный VPN не отключайте без согласия администратора.',
                'Do not disconnect a work or corporate VPN without the administrator\'s consent.')
_S_PRIMARY = ('Решите, какой туннель будет основным. Если Workbench, завершите сеанс другого клиента его '
              'собственной кнопкой «Отключить», а не удалением маршрутов вручную.',
              'Decide which tunnel should be primary. If it is Workbench, end the other client\'s session with '
              'its own Disconnect button instead of deleting routes by hand.')
_S_LINE = ('Откройте файл и посмотрите строку с указанным номером: её содержимое в отчёт не выводится.',
           'Open the file and look at the line with the given number; its content is not shown in the report.')
_S_FORMAT = ('Если форма файла определилась неверно, укажите её явно флагом --format.',
             'If the file form was detected wrongly, set it explicitly with --format.')
_S_DOCS = ('Сверьте конверт v1 с описанием в docs/vpn-conflicts.md.',
           'Compare the envelope v1 with docs/vpn-conflicts.md.')

# Hints that depend on the OS of the export. Keys are referenced by the guides below.
OS_HINTS = {
    'vpn_settings': {
        'windows': ('Windows: активные VPN-подключения видны в «Параметры → Сеть и Интернет → VPN»; '
                    'сторонний клиент отключайте в его собственном окне.',
                    'Windows: active VPN connections are listed in Settings → Network & Internet → VPN; '
                    'disconnect a third-party client in its own window.'),
        'macos': ('macOS: активные VPN-подключения видны в «Системные настройки → VPN»; '
                  'сторонний клиент отключайте в его собственном меню.',
                  'macOS: active VPN connections are listed in System Settings → VPN; '
                  'disconnect a third-party client from its own menu.'),
        'linux': ('Linux: активные подключения показывают `nmcli connection show --active` или окно настроек '
                  'сети; отключайте подключение там же или в его собственном клиенте.',
                  'Linux: `nmcli connection show --active` or the network settings window lists active '
                  'connections; disconnect one there or in its own client.'),
    },
    'metric_settings': {
        'windows': ('Windows: метрика задаётся в свойствах адаптера: IP версии 4 или 6 → Дополнительно → '
                    'Метрика интерфейса.',
                    'Windows: set the metric in the adapter properties: Internet Protocol Version 4 or 6 → '
                    'Advanced → Interface metric.'),
        'macos': ('macOS: порядок подключений задаётся в «Системные настройки → Сеть → … → Задать порядок служб».',
                  'macOS: set the connection order in System Settings → Network → … → Set Service Order.'),
        'linux': ('Linux: метрику подключения NetworkManager задают параметрами ipv4.route-metric '
                  'и ipv6.route-metric.',
                  'Linux: set the metric of a NetworkManager connection with ipv4.route-metric '
                  'and ipv6.route-metric.'),
    },
    'proxy_settings': {
        'windows': ('Windows: «Параметры → Сеть и Интернет → Прокси».',
                    'Windows: Settings → Network & Internet → Proxy.'),
        'macos': ('macOS: «Системные настройки → Сеть → подключение → Подробнее → Прокси».',
                  'macOS: System Settings → Network → your connection → Details → Proxies.'),
        'linux': ('Linux (GNOME): «Настройки → Сеть → Сетевой прокси».',
                  'Linux (GNOME): Settings → Network → Network Proxy.'),
    },
    'route_export': {
        'windows': ('Windows: сохраните вывод `route print` или `Get-NetRoute | ConvertTo-Json`.',
                    'Windows: save the output of `route print` or `Get-NetRoute | ConvertTo-Json`.'),
        'macos': ('macOS: сохраните вывод `netstat -rn`.', 'macOS: save the output of `netstat -rn`.'),
        'linux': ('Linux: сохраните `ip route show` и `ip -6 route show` под строками `# ipv4` и `# ipv6`.',
                  'Linux: save `ip route show` and `ip -6 route show` under `# ipv4` and `# ipv6` lines.'),
    },
    'ipv6_export': {
        'windows': ('Windows: `route print` уже содержит IPv6; для Get-NetRoute не фильтруйте семейство адресов.',
                    'Windows: `route print` already includes IPv6; do not filter Get-NetRoute by address family.'),
        'macos': ('macOS: вывод `netstat -rn` должен содержать раздел Internet6.',
                  'macOS: the `netstat -rn` output must include the Internet6 section.'),
        'linux': ('Linux: добавьте вывод `ip -6 route show` после строки `# ipv6`.',
                  'Linux: add the `ip -6 route show` output after a `# ipv6` line.'),
    },
    'proxy_export': {
        'windows': ('Windows: сохраните `reg query "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\'
                    'Internet Settings"`.',
                    'Windows: save `reg query "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\'
                    'Internet Settings"`.'),
        'macos': ('macOS: сохраните вывод `scutil --proxy`.', 'macOS: save the output of `scutil --proxy`.'),
        'linux': ('Linux (GNOME): сохраните `gsettings list-recursively org.gnome.system.proxy`.',
                  'Linux (GNOME): save `gsettings list-recursively org.gnome.system.proxy`.'),
    },
    'policy_rules': {
        'linux': ('Linux: сохраните `ip rule show` и `ip -6 rule show` и просмотрите правила вручную.',
                  'Linux: save `ip rule show` and `ip -6 rule show` and review the rules manually.'),
    },
}

# key -> (category, title, cause, steps, os hint). Keys match ``_TEXT``; "{f}" is the family number.
_GUIDES = {
    'split_default': ('other_vpn', (
        'Другой туннель забирает весь трафик IPv{f} парой маршрутов /1',
        'Another tunnel captures all IPv{f} traffic with a /1 route pair'), (
        'Два маршрута /1 вместе покрывают все адреса и всегда выигрывают у обычного маршрута по умолчанию. '
        'Так работают многие VPN-клиенты. Второй полный туннель будет бороться с ним за тот же трафик.',
        'Two /1 routes together cover every address and always win over a normal default route. Many VPN '
        'clients work this way. A second full tunnel would compete with it for the same traffic.'), (
        ('Узнайте, какое приложение сейчас подключено к VPN: обычно это видно по его значку или окну.',
         'Find out which application is connected to a VPN right now; its icon or window usually shows this.'),
        _S_PRIMARY, _S_CORPORATE, _S_RECHECK), 'vpn_settings'),
    'half_split': ('other_vpn', (
        'Только половина адресов IPv{f} направлена на отдельный интерфейс',
        'Only half of the IPv{f} address space goes to a separate interface'), (
        'Туннель обычно ставит два маршрута /1. Если виден один, выгрузку могли сделать в момент подключения '
        'или отключения другого клиента, либо этот клиент работает неправильно.',
        'A tunnel normally adds two /1 routes. If only one is visible, the export may have been taken while '
        'another client was connecting or disconnecting, or that client is misbehaving.'), (
        ('Дождитесь, пока другой клиент полностью подключится или отключится.',
         'Wait until the other client has fully connected or disconnected.'),
        ('Если половина маршрута остаётся, перезапустите этот клиент штатно или обратитесь в его поддержку.',
         'If the half route remains, restart that client normally or contact its support.'),
        _S_RECHECK), 'vpn_settings'),
    'multiple_defaults': ('default_route', (
        'Несколько интерфейсов имеют свой маршрут по умолчанию IPv{f}',
        'Several interfaces have their own IPv{f} default route'), (
        'Так бывает при одновременных Wi-Fi и кабеле, мобильном модеме или другом VPN. Путь выбирают метрики, '
        'и после установки туннеля выбор может измениться.',
        'This happens with Wi-Fi and cable at the same time, a mobile modem or another VPN. Metrics choose '
        'the path, and the choice may change after the tunnel is installed.'), (
        ('Оставьте на время установки одно основное подключение к сети.',
         'Keep one primary network connection while installing.'),
        ('Если нужны оба подключения, задайте им разные метрики в настройках ОС.',
         'If you need both connections, give them different metrics in the OS settings.'),
        _S_RECHECK), 'metric_settings'),
    'metric_tie': ('default_route', (
        'У маршрутов по умолчанию IPv{f} одинаковая метрика',
        'IPv{f} default routes share the same metric'), (
        'При равной метрике система может выбирать путь произвольно или делить трафик между путями, '
        'поэтому соединения через туннель становятся непредсказуемыми.',
        'With equal metrics the system may pick a path arbitrarily or spread traffic across paths, '
        'so connections through the tunnel become unpredictable.'), (
        ('Задайте основному подключению меньшую метрику, чем запасному, в настройках ОС.',
         'Give the primary connection a lower metric than the backup one in the OS settings.'),
        _S_RECHECK), 'metric_settings'),
    'metric_unknown': ('missing_data', (
        'В выгрузке нет метрик маршрутов по умолчанию IPv{f}',
        'The export has no metrics for the IPv{f} default routes'), (
        'Без метрик нельзя понять, какой из нескольких путей используется первым.',
        'Without metrics it is impossible to tell which of several paths is used first.'), (
        ('Сохраните выгрузку полной командой ОС, которая показывает метрики.',
         'Save the export with the full OS command that shows metrics.'),
        _S_RECHECK), 'route_export'),
    'tunnel_capture': ('other_vpn', (
        'Похоже, другой туннель забирает весь трафик IPv{f}',
        'Another tunnel appears to capture all IPv{f} traffic'), (
        'Устройство маршрутов похоже на работающий VPN: путь по умолчанию без шлюза, пара /1 или весь '
        'глобальный IPv6. Это предположение: PPPoE и некоторые мобильные модемы выглядят так же. '
        'Имя адаптера не учитывается.',
        'The route layout resembles an active VPN: a default path without a gateway, a /1 pair or the whole '
        'global IPv6 range. This is an assumption: PPPoE and some mobile modems look the same. '
        'Adapter names are not used.'), (
        ('Проверьте, подключён ли сейчас другой VPN-клиент или рабочий доступ.',
         'Check whether another VPN client or work access is connected right now.'),
        _S_PRIMARY, _S_CORPORATE,
        ('Если это ваше обычное подключение (PPPoE, модем), отметьте интерфейс как physical в разделе '
         'interfaces конверта v1.',
         'If it is your normal connection (PPPoE, modem), mark the interface as physical in the interfaces '
         'section of an envelope v1.'),
        _S_RECHECK), 'vpn_settings'),
    'declared_capture': ('other_vpn', (
        'Отмеченный вами туннель забирает весь трафик IPv{f}',
        'A tunnel you declared captures all IPv{f} traffic'), (
        'Вы указали, что этот интерфейс — туннель, и он уже держит маршрут по умолчанию. '
        'Второй полный туннель вступит с ним в конфликт.',
        'You declared this interface a tunnel, and it already holds the default route. '
        'A second full tunnel would conflict with it.'), (
        ('Завершите сеанс этого туннеля в его приложении на время установки и работы Workbench.',
         'End that tunnel\'s session in its own application while installing and using Workbench.'),
        ('Либо выберите в плане режим без полного туннеля (full_tunnel: false) и только нужные подсети.',
         'Or choose a plan without a full tunnel (full_tunnel: false) and only the subnets you need.'),
        _S_CORPORATE, _S_RECHECK), 'vpn_settings'),
    'competing_tunnels': ('other_vpn', (
        'Несколько туннелей одновременно претендуют на весь трафик IPv{f}',
        'Several tunnels claim all IPv{f} traffic at once'), (
        'Когда два туннеля одновременно ставят маршрут по умолчанию, путь пакетов зависит от порядка '
        'подключения и метрик: возможны обрывы и трафик мимо нужного туннеля.',
        'When two tunnels set a default route at once, the packet path depends on connection order and '
        'metrics: connections may drop or traffic may miss the intended tunnel.'), (
        ('Оставьте подключённым только один туннель.', 'Keep only one tunnel connected.'),
        _S_PRIMARY, _S_CORPORATE, _S_RECHECK), 'vpn_settings'),
    'declared_split': ('other_vpn', (
        'Отмеченный вами туннель работает в раздельном режиме IPv{f}',
        'A tunnel you declared works in split mode for IPv{f}'), (
        'Этот туннель забирает только часть адресов. Полному туннелю он напрямую не мешает, '
        'но его подсети могут совпасть с вашими.',
        'This tunnel takes only some addresses. It does not block a full tunnel directly, '
        'but its subnets may coincide with yours.'), (
        ('Укажите в plan.prefixes подсети, которые планируете использовать: проверка покажет совпадения.',
         'List the subnets you plan to use in plan.prefixes; the check will show any overlap.'),
        ('Если оба туннеля нужны одновременно, согласуйте с администратором другого туннеля '
         'непересекающиеся подсети.',
         'If you need both tunnels at once, agree on non-overlapping subnets with the administrator '
         'of the other tunnel.')), None),
    'blocking_default': ('other_vpn', (
        'Блокирующий маршрут по умолчанию IPv{f}',
        'A blocking IPv{f} default route is present'), (
        'Такой маршрут обычно ставит защита от утечек другого VPN-клиента. Пока он есть, '
        'трафик нового туннеля может не пройти.',
        'Such a route is usually set by another VPN client\'s leak protection. While it exists, '
        'traffic of the new tunnel may not pass.'), (
        ('Не удаляйте этот маршрут вручную: он защищает соединение другого клиента.',
         'Do not delete this route by hand: it protects the other client\'s connection.'),
        ('Решите, какой клиент будет основным. Если Workbench, сначала штатно завершите работу другого '
         'клиента в его приложении и только потом устанавливайте Workbench.',
         'Decide which client should be primary. If it is Workbench, first close the other client normally '
         'in its own application and only then install Workbench.'),
        _S_CORPORATE, _S_RECHECK), 'vpn_settings'),
    'policy_default': ('default_route', (
        'Маршрут по умолчанию IPv{f} в дополнительной таблице маршрутизации',
        'IPv{f} default route in an additional routing table'), (
        'Дополнительные таблицы применяются по правилам выбора таблиц. Их используют WireGuard и другие '
        'клиенты; без правил нельзя сказать, какой трафик туда попадает.',
        'Additional tables apply through routing policy rules. WireGuard and other clients use them; '
        'without the rules it is impossible to say which traffic goes there.'), (
        ('Проверьте, работает ли сейчас клиент, использующий отдельные таблицы маршрутизации.',
         'Check whether a client that uses separate routing tables is running now.'),
        ('Сверьте правила вручную: эта проверка их не читает.',
         'Review the rules manually: this check does not read them.')), 'policy_rules'),
    'policy_rules_missing': ('missing_data', (
        'Правила выбора таблиц маршрутизации не переданы',
        'Routing policy rules were not supplied'), (
        'Вывод о дополнительных таблицах IPv{f} предварительный: без правил неизвестно, применяются ли они.',
        'The conclusion about additional IPv{f} tables is preliminary: without the rules it is unknown '
        'whether they apply.'), (
        ('Сохраните правила и просмотрите их вручную вместе с этим отчётом.',
         'Save the rules and review them manually together with this report.'),), 'policy_rules'),
    'pinned_hosts': ('other_vpn', (
        'Отдельные адреса IPv{f} закреплены за обычным шлюзом',
        'Individual IPv{f} addresses are pinned to the regular gateway'), (
        'Работающий VPN обычно направляет адрес своего сервера мимо туннеля. Рядом с туннельным захватом '
        'это ещё один признак другого VPN. Это предположение, а не факт.',
        'An active VPN usually routes its own server address around the tunnel. Next to a tunnel capture '
        'this is one more sign of another VPN. It is an assumption, not a fact.'), (
        ('Отдельно ничего делать не нужно: такие маршруты исчезают, когда другой клиент штатно отключается.',
         'No separate action is needed: such routes disappear when the other client disconnects normally.'),
        ('Не удаляйте их вручную, пока другой клиент подключён.',
         'Do not delete them by hand while the other client is connected.')), None),
    'duplicate_prefixes': ('address_overlap', (
        'Одна и та же подсеть IPv{f} есть на разных интерфейсах',
        'The same IPv{f} subnet exists on different interfaces'), (
        'Если одна подсеть доступна через два интерфейса, адреса из неё могут уходить не тем путём, '
        'например в туннель вместо локальной сети.',
        'When the same subnet is reachable through two interfaces, its addresses may take the wrong path, '
        'for example into a tunnel instead of the local network.'), (
        ('Выясните, какое подключение добавило вторую копию подсети: обычно это другой VPN или виртуальная '
         'машина.',
         'Find out which connection added the second copy of the subnet: usually another VPN or a virtual '
         'machine.'),
        ('Для своего туннеля выберите частную подсеть, которой нет в выгрузке.',
         'For your tunnel, choose a private subnet that does not appear in the export.'),
        _S_RECHECK), None),
    'overlapping_prefixes': ('address_overlap', (
        'Подсеть IPv{f} частично перекрыта более узким маршрутом другого интерфейса',
        'An IPv{f} subnet is partly covered by a narrower route of another interface'), (
        'Более узкий маршрут всегда выигрывает, поэтому часть адресов сети уйдёт на другой интерфейс, '
        'и устройства в этой части сети могут стать недоступны.',
        'A narrower route always wins, so part of the network goes to another interface, and devices '
        'in that part may become unreachable.'), (
        ('Сверьте адресацию локальной сети, виртуальных машин и других туннелей.',
         'Compare the address plans of the local network, virtual machines and other tunnels.'),
        ('Если перекрытие создаёт туннель, выберите для него подсеть вне локальной сети.',
         'If a tunnel creates the overlap, choose a subnet outside the local network for it.'),
        _S_RECHECK), None),
    'planned_prefix_overlap': ('address_overlap', (
        'Запланированная подсеть туннеля IPv{f} уже используется',
        'A planned IPv{f} tunnel subnet is already in use'), (
        'Подсеть из плана пересекается с существующим маршрутом. После установки часть локальной сети '
        'или другого туннеля может стать недоступной.',
        'A subnet from the plan overlaps an existing route. After installing, part of the local network '
        'or another tunnel may become unreachable.'), (
        ('Выберите в плане другую частную подсеть, которой нет в выгрузке маршрутов.',
         'Choose another private subnet in the plan that does not appear in the route export.'),
        ('Не меняйте адресацию чужой сети ради туннеля без согласия её владельца.',
         'Do not renumber someone else\'s network for the tunnel without its owner\'s consent.'),
        _S_RERUN), None),
    'default_absent': ('default_route', (
        'Нет маршрута по умолчанию IPv{f}',
        'No IPv{f} default route'), (
        'Без маршрута по умолчанию трафик IPv{f} не уходит в интернет. Обычно выгрузка сделана без '
        'подключения к сети или неполная.',
        'Without a default route IPv{f} traffic does not reach the internet. Usually the export was taken '
        'while disconnected or is incomplete.'), (
        ('Подключитесь к сети и сохраните полную выгрузку заново.',
         'Connect to the network and save a complete export again.'),
        ('Если в вашей сети нет IPv6, сведение об IPv6 можно оставить без действий.',
         'If your network has no IPv6, a note about IPv6 needs no action.')), 'route_export'),
    'ipv6_routes_missing': ('missing_data', (
        'Маршруты IPv6 не переданы', 'No IPv6 routes were supplied'), (
        'Без маршрутов IPv6 нельзя проверить, не пойдёт ли трафик IPv6 мимо туннеля.',
        'Without IPv6 routes it is impossible to check whether IPv6 traffic would go outside the tunnel.'), (
        ('Добавьте в выгрузку раздел IPv6.', 'Add the IPv6 section to the export.'),
        ('Если в вашей сети IPv6 действительно нет, это сведение можно оставить без действий.',
         'If your network really has no IPv6, this note needs no action.')), 'ipv6_export'),
    'ipv6_plan_unknown': ('ipv6', (
        'В плане не выбрано, что делать с IPv6', 'The plan does not say what to do with IPv6'), (
        'В системе есть маршрут по умолчанию IPv6. Если туннель обрабатывает только IPv4, сайты с IPv6 '
        'будут открываться напрямую, мимо туннеля.',
        'The system has an IPv6 default route. If the tunnel handles only IPv4, sites with IPv6 will be '
        'reached directly, outside the tunnel.'), (
        ('Укажите в плане ipv6: tunnel, если туннель передаёт IPv6, или block, если IPv6 не нужен, '
         'пока туннель включён.',
         'Set ipv6: tunnel in the plan if the tunnel carries IPv6, or block if IPv6 is not needed while '
         'the tunnel is on.'),
        _S_RERUN), None),
    'ipv6_bypass_planned': ('ipv6', (
        'План оставляет IPv6 вне туннеля', 'The plan keeps IPv6 outside the tunnel'), (
        'В плане выбрано ipv6: leave, а в системе есть маршрут по умолчанию IPv6. '
        'Трафик IPv6 пойдёт напрямую через обычное подключение.',
        'The plan uses ipv6: leave while the system has an IPv6 default route. '
        'IPv6 traffic will go directly through the normal connection.'), (
        ('Если это осознанный выбор, ничего менять не нужно.', 'If this is intentional, nothing needs to change.'),
        ('Иначе укажите ipv6: tunnel или block и повторите проверку.',
         'Otherwise set ipv6: tunnel or block and run the check again.')), None),
    'plan_missing': ('missing_data', (
        'План установки не передан', 'No installation plan was supplied'), (
        'Проверка исходила из полного туннеля без решения по IPv6, поэтому часть выводов может не '
        'относиться к вашему случаю.',
        'The check assumed a full tunnel with no IPv6 decision, so some conclusions may not apply to you.'), (
        ('Добавьте в конверт v1 раздел plan: full_tunnel, ipv6, prefixes и ports.',
         'Add a plan section to an envelope v1: full_tunnel, ipv6, prefixes and ports.'),
        _S_DOCS), None),
    'system_proxy_missing': ('missing_data', (
        'Настройки системного прокси не переданы', 'System proxy settings were not supplied'), (
        'Без них нельзя проверить, не уходит ли часть приложений через прокси вместо туннеля.',
        'Without them it is impossible to check whether some applications use a proxy instead of the tunnel.'), (
        ('Сохраните настройки прокси и добавьте их в раздел system_proxy конверта v1.',
         'Save the proxy settings and add them to the system_proxy section of an envelope v1.'),
        ('Если прокси не используется, укажите system_proxy с форматом none.',
         'If no proxy is used, set system_proxy with the format none.')), 'proxy_export'),
    'system_proxy_auto': ('system_proxy', (
        'Включена автоматическая настройка прокси', 'Automatic proxy configuration is enabled'), (
        'Сценарий автонастройки может направлять часть сайтов через прокси. Офлайн его не оценить.',
        'An auto-configuration script may send some sites through a proxy. It cannot be evaluated offline.'), (
        ('Узнайте, кто включил автонастройку: часто это делает работодатель или учебное заведение.',
         'Find out who enabled auto-configuration; an employer or school often does.'),
        ('На управляемом устройстве не меняйте эту настройку без согласия администратора.',
         'On a managed device do not change this setting without the administrator\'s consent.'),
        ('Если настройку сделали вы сами, решите, нужна ли она вместе с туннелем.',
         'If you set it up yourself, decide whether you need it together with the tunnel.')), 'proxy_settings'),
    'system_proxy_remote': ('system_proxy', (
        'Системный прокси ведёт на внешний сервер', 'The system proxy points to an external server'), (
        'Браузеры и другие приложения, учитывающие системный прокси, отправят трафик на этот сервер, '
        'а не только в туннель. Адрес сервера в отчёт не попадает.',
        'Browsers and other applications that honour the system proxy will send traffic to that server, '
        'not only into the tunnel. The server address is not included in the report.'), (
        ('Проверьте в настройках прокси ОС, узнаёте ли вы этот сервер.',
         'Check in the OS proxy settings whether you recognise that server.'),
        ('Если его задал работодатель или администратор, не меняйте настройку без согласия.',
         'If an employer or administrator set it, do not change it without consent.'),
        ('Если прокси настроили вы и он больше не нужен, уберите его в тех же настройках.',
         'If you set the proxy up and no longer need it, remove it in the same settings.')), 'proxy_settings'),
    'system_proxy_local_other': ('system_proxy', (
        'Системный прокси ведёт на локальную программу вне Workbench',
        'The system proxy points to a local program outside Workbench'), (
        'Порт на этом компьютере не входит в план Workbench. Обычно так работает другой прокси-клиент, '
        'антивирус или родительский контроль. Владелец порта не проверяется.',
        'The local port is not part of the Workbench plan. Usually another proxy client, an antivirus or '
        'parental control works this way. Port ownership is not verified.'), (
        ('Выясните, какая программа указала себя системным прокси.',
         'Find out which program set itself as the system proxy.'),
        ('Антивирус, родительский контроль и рабочие средства защиты ради туннеля не отключайте.',
         'Do not turn off an antivirus, parental control or work security tools for the tunnel.'),
        ('Если это другой прокси-клиент, решите, какой будет основным, и закройте лишний штатно.',
         'If it is another proxy client, decide which one is primary and close the other one normally.')),
        'proxy_settings'),
    'system_proxy_workbench_port': ('system_proxy', (
        'Системный прокси указывает на запланированный порт шлюза Workbench',
        'The system proxy points to the planned Workbench gateway port'), (
        'Обычно это ожидаемо, но проверка не устанавливает, что порт занят именно Workbench.',
        'This is usually expected, but the check does not verify that Workbench owns the port.'), (
        ('Убедитесь, что шлюз Workbench работает на этом порту: proxy-workbench doctor --port-details.',
         'Make sure the Workbench gateway runs on that port: proxy-workbench doctor --port-details.'),), None),
    'system_proxy_port_clash': ('system_proxy', (
        'Системный прокси указывает на порт другой службы Workbench',
        'The system proxy points to the port of another Workbench service'), (
        'Порт системного прокси совпадает с портом, запланированным для другой службы Workbench, '
        'поэтому запросы приложений попадут не в шлюз.',
        'The system proxy port matches a port planned for another Workbench service, so application '
        'requests will not reach the gateway.'), (
        ('Назначьте шлюзу и другим службам Workbench разные порты в плане.',
         'Give the gateway and the other Workbench services different ports in the plan.'),
        ('В настройках прокси ОС укажите порт шлюза Workbench.',
         'Set the Workbench gateway port in the OS proxy settings.')), 'proxy_settings'),
    'local_port_duplicate': ('local_ports', (
        'Один порт запланирован для нескольких служб Workbench',
        'One port is planned for several Workbench services'), (
        'Две службы не могут слушать один порт: вторая не запустится.',
        'Two services cannot listen on one port: the second one will not start.'), (
        ('Укажите в plan.ports разные номера для port, api_port и gateway_port.',
         'Set different numbers for port, api_port and gateway_port in plan.ports.'),
        _S_RERUN), None),
    'saved_port_conflict': ('local_ports', (
        'Запланированные порты противоречат сохранённым настройкам Workbench',
        'Planned ports contradict the saved Workbench settings'), (
        'Порт из плана совпадает с портом другой службы в сохранённых настройках: одна из служб может не '
        'запуститься или принимать чужие запросы.',
        'A planned port matches a port of another service in the saved settings: one service may fail to '
        'start or receive requests meant for another.'), (
        ('Посмотрите подробности: proxy-workbench doctor --port-details.',
         'See the details: proxy-workbench doctor --port-details.'),
        ('Измените порт в плане или в настройках Workbench так, чтобы номера не совпадали.',
         'Change the port in the plan or in the Workbench settings so that the numbers differ.')), None),
}

_S_WINDOWS_RECHECK = (
    'Дождитесь стабильного состояния подключения и повторите локальную проверку.',
    'Wait for the connection to settle and repeat the local check.')
_S_WINDOWS_CLIENT = (
    'Откройте настройки VPN в Windows и проверьте состояние сторонних клиентов в их собственных окнах.',
    'Open VPN settings in Windows and check any third-party clients in their own windows.')

_WINDOWS_GUIDES = {
    'windows_vpn_unknown': ('missing_data', (
        'Состояние VPN Windows неизвестно', 'Windows VPN status is unknown'), (
        'Служба удалённого доступа не дала устойчивого снимка. По одной таблице маршрутов нельзя установить, '
        'какой VPN подключён.',
        'Remote Access could not provide a stable snapshot. The route table alone cannot identify a connected VPN.'),
        (_S_WINDOWS_CLIENT, _S_WINDOWS_RECHECK), None),
    'windows_vpn_none': ('other_vpn', (
        'Windows не сообщила об активных VPN через RAS', 'Windows reported no active RAS VPN'), (
        'Отдельные VPN-клиенты используют собственные драйверы и могут отсутствовать в этом списке.',
        'Independent VPN clients may use their own drivers and may be absent from this list.'),
        (_S_WINDOWS_CLIENT,), None),
    'windows_vpn_active': ('other_vpn', (
        'Windows подтверждает активное VPN-подключение', 'Windows confirms an active VPN connection'), (
        'Служба удалённого доступа показывает подключённый VPN. Сопоставление маршрутов IPv4 и IPv6 приведено отдельно.',
        'Remote Access reports a connected VPN. IPv4 and IPv6 route matches are listed separately.'),
        (_S_WINDOWS_CLIENT, _S_CORPORATE), None),
    'windows_vpn_full': ('other_vpn', (
        'Активный VPN Windows уже имеет общий маршрут IPv{f}',
        'An active Windows VPN already has a broad IPv{f} route'), (
        'На интерфейсе VPN найден маршрут по умолчанию, пара /1 или общий префикс глобального IPv6. '
        'Второй полный туннель претендует на тот же диапазон. Какой путь Windows выберет для отдельного адреса, '
        'зависит от более точных маршрутов и метрик.',
        'The VPN interface has a default route, a pair of /1 routes or the global IPv6 prefix. '
        'A second full tunnel would claim overlapping destinations. More specific routes and metrics affect '
        'the path Windows chooses for each destination.'),
        (_S_PRIMARY, _S_CORPORATE, _S_WINDOWS_RECHECK), 'vpn_settings'),
    'windows_vpn_specific': ('other_vpn', (
        'VPN Windows имеет отдельные маршруты IPv{f}', 'Windows VPN has specific IPv{f} network routes'), (
        'Общего маршрута этого VPN не видно. Более точные маршруты могут пересекаться с будущими подсетями.',
        'No broad route was seen for this VPN. More specific routes could overlap future subnets.'), (
        ('Сравните подсети нового туннеля с рабочими сетями. Для точного сравнения укажите plan.prefixes '
         'в локальном файле плана.',
         'Compare the new tunnel subnets with work networks. Supply plan.prefixes in a local plan file '
         'to check for overlaps.'), _S_CORPORATE), None),
    'windows_vpn_absent': ('other_vpn', (
        'У VPN Windows не видно сетевых маршрутов IPv{f}', 'No IPv{f} network route seen on the Windows VPN'), (
        'Интерфейс сопоставлен. В таблице нет его общего или отдельного сетевого маршрута. '
        'Маршруты к единичным узлам и служебным диапазонам здесь не учитываются.',
        'The VPN interface was matched. The table shows no default or specific network route on it. '
        'Host-only and special-purpose routes are excluded here.'),
        (_S_WINDOWS_RECHECK,), None),
    'windows_vpn_unmapped': ('missing_data', (
        'Маршруты IPv{f} активного VPN Windows неизвестны', 'IPv{f} routes of an active Windows VPN are unknown'), (
        'Нет активной таблицы этого семейства или подключение нельзя однозначно связать с её интерфейсом. '
        'Отсутствие маршрута не подтверждено.',
        'This address family has no usable table or the connection could not be tied to a unique interface. '
        'A route may still be present.'),
        (_S_WINDOWS_CLIENT, _S_WINDOWS_RECHECK), None),
}
_GUIDES.update(_WINDOWS_GUIDES)
for _key, (_, _title, _, _steps, _) in _WINDOWS_GUIDES.items():
    _TEXT[_key] = (tuple(text + ' ({n})' for text in _title) if _key != 'windows_vpn_unknown' else _title,
                   _steps[0])


# Code emitted by ``_family`` (without the ipvN_ prefix) -> key of ``_TEXT`` and ``_GUIDES``.
_FAMILY_KEYS = {
    'default_absent': 'default_absent', 'split_default': 'split_default', 'half_split': 'half_split',
    'multiple_defaults': 'multiple_defaults', 'default_metric_unknown': 'metric_unknown',
    'default_metric_tie': 'metric_tie', 'declared_tunnel_capture': 'declared_capture',
    'tunnel_like_capture': 'tunnel_capture', 'competing_tunnel_defaults': 'competing_tunnels',
    'declared_split_tunnel': 'declared_split', 'blocking_default': 'blocking_default',
    'policy_table_default': 'policy_default', 'policy_rules_missing': 'policy_rules_missing',
    'pinned_host_routes': 'pinned_hosts', 'duplicate_prefixes': 'duplicate_prefixes',
    'overlapping_prefixes': 'overlapping_prefixes', 'planned_prefix_overlap': 'planned_prefix_overlap',
    'windows_vpn_full': 'windows_vpn_full', 'windows_vpn_specific': 'windows_vpn_specific',
    'windows_vpn_absent': 'windows_vpn_absent', 'windows_vpn_unmapped': 'windows_vpn_unmapped',
}
_SINGLE_CODES = ('ipv6_routes_missing', 'ipv6_plan_unknown', 'ipv6_bypass_planned', 'plan_missing',
                 'system_proxy_missing', 'system_proxy_auto', 'system_proxy_remote', 'system_proxy_local_other',
                 'system_proxy_workbench_port', 'system_proxy_port_clash', 'local_port_duplicate',
                 'saved_port_conflict', 'windows_vpn_active', 'windows_vpn_none', 'windows_vpn_unknown')


def _code_key(code):
    """(key, family) of a finding code, or None for an unknown code."""
    if code in _SINGLE_CODES:
        return code, 6 if code.startswith('ipv6_') else None
    if type(code) is str and code[:5] in ('ipv4_', 'ipv6_') and code[5:] in _FAMILY_KEYS:
        return _FAMILY_KEYS[code[5:]], int(code[3])
    return None


FINDING_CODES = tuple(f'ipv{f}_{base}' for f in (4, 6) for base in _FAMILY_KEYS) + _SINGLE_CODES

# Invalid input reasons: reason -> (title, cause, steps, os hint).
_REASON_GUIDES = {
    'file_missing': (('Файл не найден', 'File not found'), (
        'По указанному пути нет файла.', 'There is no file at the given path.'), (
        ('Проверьте путь и имя файла.', 'Check the path and the file name.'),), None),
    'file_unreadable': (('Файл не удалось прочитать', 'The file could not be read'), (
        'Нет прав на чтение, или файл занят другой программой.',
        'Read permission is missing, or another program holds the file.'), (
        ('Сохраните выгрузку в свою папку и проверьте права на чтение.',
         'Save the export to your own folder and check the read permission.'),), None),
    'not_a_regular_file': (('Это не обычный файл', 'This is not a regular file'), (
        'Путь ведёт на папку, ссылку или устройство. Ссылки не открываются ради безопасности.',
        'The path leads to a folder, a link or a device. Links are not followed for safety.'), (
        ('Укажите сам файл выгрузки, а не ссылку или папку.',
         'Point to the export file itself, not to a link or a folder.'),), None),
    'unsafe_path': (('Путь к файлу отклонён', 'The file path was refused'), (
        'Путь выглядит небезопасным для чтения.', 'The path does not look safe to read.'), (
        ('Положите выгрузку в обычную папку и укажите путь к самому файлу.',
         'Put the export in an ordinary folder and point to the file itself.'),), None),
    'invalid_size': (('Файл слишком большой', 'The file is too large'), (
        'Размер файла больше 2 МиБ: обычная таблица маршрутов намного меньше.',
        'The file is larger than 2 MiB; an ordinary routing table is much smaller.'), (
        ('Сохраните только таблицу маршрутов, без других данных.',
         'Save only the routing table, without other data.'),), 'route_export'),
    'invalid_encoding': (('Неподдерживаемая кодировка', 'Unsupported encoding'), (
        'Текст не удалось прочитать: файл двоичный или повреждён.',
        'The text could not be read: the file is binary or damaged.'), (
        ('Сохраняйте выгрузку как текст в UTF-8 или UTF-16, как это делает PowerShell.',
         'Save the export as UTF-8 or UTF-16 text, as PowerShell does.'),
        _S_REEXPORT), 'route_export'),
    'invalid_json': (('Повреждённый JSON', 'Damaged JSON'), (
        'Файл похож на JSON, но содержит синтаксическую ошибку или повторяющиеся ключи.',
        'The file looks like JSON but has a syntax error or duplicate keys.'), (
        ('Проверьте файл в редакторе, который подсвечивает ошибки JSON.',
         'Check the file in an editor that highlights JSON errors.'),
        _S_REEXPORT), None),
    'invalid_document': (('Конверт v1 не соответствует описанию', 'The envelope v1 does not match the format'), (
        'В нём есть неизвестные поля, неверная версия или значения неверного типа.',
        'It has unknown fields, a wrong version or values of the wrong type.'), (_S_DOCS,), None),
    'line_too_long': (('Слишком длинная строка', 'A line is too long'), (
        'Строка длиннее 4096 символов: так не выглядит обычная выгрузка маршрутов.',
        'A line is longer than 4096 characters; an ordinary route export does not look like this.'), (
        _S_REEXPORT, _S_FORMAT), 'route_export'),
    'unknown_format': (('Форма файла не распознана', 'The file form was not recognised'), (
        'Файл не похож ни на одну поддерживаемую выгрузку маршрутов.',
        'The file does not look like any supported route export.'), (_S_FORMAT, _S_REEXPORT), 'route_export'),
    'invalid_destination': (('Неверный адрес назначения', 'Invalid destination'), (
        'В строке маршрута не читается адрес или подсеть назначения.',
        'A route line has a destination address or subnet that cannot be read.'), (
        _S_LINE, _S_REEXPORT), 'route_export'),
    'invalid_gateway': (('Неверный адрес шлюза', 'Invalid gateway'), (
        'В строке маршрута не читается адрес шлюза.', 'A route line has a gateway address that cannot be read.'), (
        _S_LINE, _S_REEXPORT), 'route_export'),
    'invalid_interface': (('Неверный интерфейс', 'Invalid interface'), (
        'Имя или номер интерфейса в строке маршрута пустые или не читаются.',
        'The interface name or number in a route line is empty or cannot be read.'), (
        _S_LINE, _S_REEXPORT), 'route_export'),
    'invalid_metric': (('Неверная метрика', 'Invalid metric'), (
        'Метрика маршрута не является целым неотрицательным числом в допустимых пределах.',
        'A route metric is not a non-negative integer within the allowed range.'), (
        _S_LINE, _S_REEXPORT), 'route_export'),
    'invalid_route_row': (('Строка маршрута не распознана', 'A route line was not recognised'), (
        'Строка не соответствует форме выбранной выгрузки.', 'A line does not match the selected export form.'), (
        _S_LINE, _S_FORMAT, _S_REEXPORT), 'route_export'),
    'unknown_route_field': (('Неизвестное поле в строке маршрута', 'Unknown field in a route line'), (
        'В строке `ip route` есть ключевое слово, которое проверка не знает.',
        'An `ip route` line has a keyword that the check does not know.'), (
        _S_LINE,
        ('Сохраните маршруты в JSON: `ip -j route show`.', 'Save the routes as JSON: `ip -j route show`.')),
        None),
    'orphan_nexthop': (('Строка nexthop без маршрута', 'A nexthop line without a route'), (
        'Строка nexthop встретилась без предшествующего многопутевого маршрута.',
        'A nexthop line appears without a preceding multipath route.'), (_S_LINE, _S_REEXPORT), 'route_export'),
    'family_mismatch': (('Смешаны IPv4 и IPv6', 'IPv4 and IPv6 are mixed'), (
        'Адрес в строке не совпадает с семейством раздела или маршрута.',
        'An address in a line does not match the family of its section or route.'), (
        _S_LINE,
        ('Проверьте заголовки `# ipv4` и `# ipv6` перед разделами.',
         'Check the `# ipv4` and `# ipv6` headers before the sections.')), 'route_export'),
    'mixed_families_need_headers': (('Нужны заголовки разделов', 'Section headers are needed'), (
        'В файле есть и IPv4, и IPv6, но нет заголовков разделов.',
        'The file has both IPv4 and IPv6 but no section headers.'), (
        ('Добавьте строку `# ipv4` перед выводом `ip route` и `# ipv6` перед выводом `ip -6 route`.',
         'Add a `# ipv4` line before the `ip route` output and `# ipv6` before the `ip -6 route` output.'),),
        None),
    'invalid_netstat_header': (('Неверный заголовок столбцов netstat', 'Invalid netstat column header'), (
        'После строки раздела нет ожидаемого заголовка столбцов.',
        'The expected column header does not follow a section line.'), (
        ('Сохраните полный вывод `netstat -rn` без обрезки.', 'Save the full `netstat -rn` output, uncut.'),
        _S_FORMAT), None),
    'invalid_netstat_row': (('Строка netstat не распознана', 'A netstat line was not recognised'), (
        'Строка таблицы не соответствует столбцам `netstat -rn`.',
        'A table line does not match the `netstat -rn` columns.'), (_S_LINE, _S_REEXPORT), 'route_export'),
    'netstat_row_outside_section': (('Строка вне разделов таблицы', 'A line outside the table sections'), (
        'Строка маршрута встретилась до заголовка раздела Internet или Internet6. Часто это значит, '
        'что выбрана не та форма файла.',
        'A route line appears before the Internet or Internet6 section header. This often means the '
        'wrong file form was selected.'), (_S_FORMAT, _S_REEXPORT), 'route_export'),
    'netstat_sections_missing': (('Нет разделов Internet и Internet6', 'The Internet sections are missing'), (
        'В выгрузке netstat не найдены разделы Internet и Internet6.',
        'The netstat export has no Internet and Internet6 sections.'), (
        ('Сохраните полный вывод `netstat -rn` без обрезки.', 'Save the full `netstat -rn` output, uncut.'),
        _S_FORMAT), None),
    'route_print_structure_missing': (('Не найдена структура route print', 'route print structure not found'), (
        'Не найдены таблицы активных маршрутов.', 'The active route tables were not found.'), (
        ('Сохраните полный вывод `route print` без обрезки.', 'Save the full `route print` output, uncut.'),
        _S_FORMAT), None),
    'invalid_netroute_json': (('JSON Get-NetRoute не распознан', 'Get-NetRoute JSON was not recognised'), (
        'Ожидается массив объектов Get-NetRoute с назначением, шлюзом и метриками.',
        'An array of Get-NetRoute objects with destination, next hop and metrics is expected.'), (
        ('Сохраните `Get-NetRoute | ConvertTo-Json` без выбора отдельных полей.',
         'Save `Get-NetRoute | ConvertTo-Json` without selecting individual fields.'),), None),
    'invalid_linux_json': (('JSON ip -j route не распознан', 'ip -j route JSON was not recognised'), (
        'Ожидается массив маршрутов из `ip -j route show`, по одному семейству на массив.',
        'An array of routes from `ip -j route show` is expected, one family per array.'), (
        ('Передайте IPv4 и IPv6 отдельными файлами или полями ipv4 и ipv6 конверта v1.',
         'Pass IPv4 and IPv6 as separate files or as the ipv4 and ipv6 fields of an envelope v1.'),), None),
    'invalid_interfaces': (('Неверный раздел interfaces', 'Invalid interfaces section'), (
        'Значения должны быть tunnel, physical или unknown, а ключей не больше допустимого числа.',
        'Values must be tunnel, physical or unknown, and the number of keys is limited.'), (_S_DOCS,), None),
    'invalid_plan': (('Неверный раздел plan', 'Invalid plan section'), (
        'Нет full_tunnel, неизвестное значение ipv6, служебная или неверная подсеть либо порт вне диапазона.',
        'full_tunnel is missing, ipv6 has an unknown value, a subnet is special-purpose or invalid, '
        'or a port is out of range.'), (_S_DOCS,), None),
    'invalid_records': (('Неверные записи records', 'Invalid records'), (
        'Каждая запись должна содержать destination и только допустимые поля.',
        'Each record must contain destination and only the allowed fields.'), (_S_DOCS,), None),
    'invalid_system_proxy': (('Неверный раздел system_proxy', 'Invalid system_proxy section'), (
        'Форма настроек прокси неизвестна или выгрузка повреждена.',
        'The proxy settings form is unknown or the export is damaged.'), (_S_DOCS,), 'proxy_export'),
    'os_format_mismatch': (('Форма выгрузки не совпадает с ОС', 'The export form does not match the OS'), (
        'Поле os конверта не соответствует форме маршрутов.', 'The os field of the envelope does not match '
        'the route form.'), (
        ('Укажите в os ту систему, на которой сохранена выгрузка.',
         'Set os to the system where the export was saved.'),), None),
    'no_routes': (('Маршрутов не найдено', 'No routes found'), (
        'Файл распознан, но не содержит ни одного маршрута.', 'The file was recognised but has no routes.'), (
        _S_REEXPORT,), 'route_export'),
    'too_many_routes': (('Слишком много маршрутов', 'Too many routes'), (
        'Больше 20 000 маршрутов: такая таблица не поддерживается.',
        'More than 20,000 routes: such a table is not supported.'), (
        ('Сохраните только основную таблицу маршрутов этого компьютера.',
         'Save only the main routing table of this computer.'),), None),
}
_REASON_FALLBACK = (('Файл не принят', 'The file was not accepted'), (
    'Файл не соответствует ни одной поддерживаемой форме.', 'The file matches no supported form.'), (
    _S_FORMAT, _S_REEXPORT), 'route_export')
REASON_CODES = tuple(_REASON_GUIDES)


def _lang(lang=None):
    return lang if lang in LANGUAGES else i18n.LANG if i18n.LANG in LANGUAGES else 'en'


def _pick(pair, lang):
    return pair[0] if lang == 'ru' else pair[1]


def _build(code, category, title, cause, steps, hint, lang, os_name, family=None):
    fill = (lambda text: text.replace('{f}', str(family))) if family else (lambda text: text)
    steps = [fill(_pick(step, lang)) for step in steps]
    os_steps = OS_HINTS.get(hint, {}) if hint else {}
    if os_name in os_steps:
        steps.append(_pick(os_steps[os_name], lang))
    return dict(code=code, category=category, category_title=_pick(CATEGORY_TITLES[category], lang),
                title=fill(_pick(title, lang)), cause=fill(_pick(cause, lang)), steps=steps)


def guidance(code, lang=None, os_name=None):
    """Constant guidance for a finding code: category, title, cause and steps. None for an unknown code.

    ``os_name`` (``linux``/``macos``/``windows``) adds the matching OS hint as the last step.
    """
    found = _code_key(code)
    if found is None:
        return None
    key, family = found
    category, title, cause, steps, hint = _GUIDES[key]
    return _build(code, category, title, cause, steps, hint, _lang(lang), os_name, family)


def reason_guidance(reason, lang=None, os_name=None):
    """Constant guidance for an ``invalid_input`` reason; unknown reasons get a generic text."""
    title, cause, steps, hint = _REASON_GUIDES.get(reason, _REASON_FALLBACK)
    return _build(reason, 'input', title, cause, steps, hint, _lang(lang), os_name)


def guidance_catalog():
    """Every code and reason with its category and both languages, for the UI. Pure constants."""
    def entry(item):
        result = {'category': item['ru']['category']}
        for lang in LANGUAGES:
            text = item[lang]
            result[lang] = dict(title=text['title'], cause=text['cause'], steps=text['steps'])
        return result

    def both(make, code):
        item = {lang: make(code, lang) for lang in LANGUAGES}
        result = entry(item)
        hint = (_GUIDES[_code_key(code)[0]][4] if make is guidance
                else _REASON_GUIDES.get(code, _REASON_FALLBACK)[3])
        result['os_hint'] = hint
        return result

    return dict(
        version=1, languages=list(LANGUAGES),
        categories=[dict(id=c, ru=CATEGORY_TITLES[c][0], en=CATEGORY_TITLES[c][1]) for c in CATEGORIES],
        findings={code: both(guidance, code) for code in FINDING_CODES},
        reasons={reason: both(reason_guidance, reason) for reason in (*REASON_CODES, 'unknown')},
        os_hints={hint: {name: dict(ru=pair[0], en=pair[1]) for name, pair in by_os.items()}
                  for hint, by_os in OS_HINTS.items()},
        verdicts={verdict: dict(ru=pair[0], en=pair[1]) for verdict, pair in _VERDICT_TEXT.items()},
    )


def _seen(finding, lang):
    """The observation line in ``lang``, rebuilt from fixed texts and the count."""
    found = _code_key(finding.get('code'))
    if found is None:
        return finding.get('summary', '')
    key, family = found
    fill = dict(n=finding['count'] if finding.get('count') is not None else '', f=family or '')
    return _pick(_TEXT[key][0], lang).format(**fill)


_VERDICT_TEXT = {
    'no_conflict_observed': ('Конфликтов в переданных данных не видно.',
                             'No conflict is visible in the supplied data.'),
    'review_needed': ('Есть признаки, которые стоит проверить перед установкой.',
                      'Some signals should be reviewed before installing.'),
    'conflict_signal': ('Найдены признаки конфликта с планируемой установкой.',
                        'Signals of a conflict with the planned installation were found.'),
    'incomplete': ('Данных недостаточно для вывода.', 'The data is insufficient for a conclusion.'),
    'invalid_input': ('Файл не соответствует ни одной поддерживаемой форме.',
                      'The file matches no supported form.'),
}
_BASIS = {'evidence': ('признак', 'evidence'), 'assumption': ('предположение', 'assumption'),
          'missing': ('нет данных', 'missing')}


_SEVERITY = {'conflict': ('конфликт', 'conflict'), 'warning': ('внимание', 'warning'),
             'info': ('сведения', 'info')}


def render(report, lang=None):
    """Plain-language summary: title, observation, cause and steps per finding. Codes only as references."""
    lang = _lang(lang)
    os_name = report.get('os') if report.get('os') in OSES else None
    verdict = report['verdict']
    lines = [_pick(('Proxy Workbench — офлайн-проверка конфликтов маршрутов',
                    'Proxy Workbench — offline route conflict review'), lang),
             f"{_pick(('Итог', 'Verdict'), lang)}: {_pick(_VERDICT_TEXT[verdict], lang)} ({verdict})"]
    if verdict == 'invalid_input':
        info = reason_guidance(report.get('reason'), lang)
        where = f" {_pick(('Строка', 'Line'), lang)}: {report['line']}." if report.get('line') else ''
        lines.append(f"{_pick(('Причина', 'Reason'), lang)}: {info['title']}. {info['cause']}{where}")
        lines.append(_pick(('Что сделать:', 'What to do:'), lang))
        lines.extend(f'  - {step}' for step in info['steps'])
        hint = _REASON_GUIDES.get(report.get('reason'), _REASON_FALLBACK)[3]
        lines.extend(f'  - {_pick(pair, lang)}' for pair in OS_HINTS.get(hint, {}).values())
        lines.append(f"{_pick(('Код для поддержки', 'Code for support'), lang)}: {report.get('reason')}")
        return '\n'.join(lines)
    counts = report['counts']
    lines.append(_pick((
        f"Данные: {report['format']} ({report['os']}), маршрутов IPv4 {counts['ipv4_routes']}, "
        f"IPv6 {counts['ipv6_routes']}, интерфейсов {counts['interfaces']}.",
        f"Data: {report['format']} ({report['os']}), IPv4 routes {counts['ipv4_routes']}, "
        f"IPv6 {counts['ipv6_routes']}, interfaces {counts['interfaces']}."), lang))
    explained = [(finding, guidance(finding['code'], lang, os_name)) for finding in report['findings']]
    areas = []
    for _, info in explained:
        if info and info['category_title'] not in areas:
            areas.append(info['category_title'])
    if areas:
        lines.append(f"{_pick(('Области', 'Areas'), lang)}: {', '.join(areas)}.")
    for number, (finding, info) in enumerate(explained, 1):
        label = f"[{finding['severity']}][{finding['basis']}]" if lang == 'en' else \
            f"[{_pick(_SEVERITY[finding['severity']], lang)}][{_pick(_BASIS[finding['basis']], lang)}]"
        lines.append('')
        if info is None:
            summary = finding.get('summary') or _pick(('Неизвестный результат проверки',
                                                        'Unrecognized finding'), lang)
            advice = finding.get('advice') or _pick(('Повторите проверку в текущей версии приложения.',
                                                      'Repeat the check with the current app version.'), lang)
            lines.append(f"{number}. {summary} {label}")
            lines.append(f"   → {advice}")
        else:
            lines.append(f"{number}. {info['category_title']}: {info['title']} {label}")
            lines.append(f"   {_pick(('Что видно', 'Seen'), lang)}: {_seen(finding, lang)}")
            lines.append(f"   {_pick(('Почему это важно', 'Why it matters'), lang)}: {info['cause']}")
            lines.append(f"   {_pick(('Что сделать', 'What to do'), lang)}:")
            lines.extend(f'   - {step}' for step in info['steps'])
        lines.append(f"   {_pick(('Код для поддержки', 'Code for support'), lang)}: {finding['code']}")
    lines.append('')
    lines.append(_pick(('Имена адаптеров не считаются доказательством VPN. Владелец портов не устанавливается.',
                        'Adapter names are not treated as evidence of a VPN. Port ownership is not verified.'), lang))
    return '\n'.join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog='python -m proxy_workbench.vpn_conflicts',
        description='Review a saved route export or explicitly read local routes. See docs/vpn-conflicts.md.',
        allow_abbrev=False)
    parser.add_argument('file', nargs='?')
    parser.add_argument('--local', action='store_true',
                        help='read local routes and, on Windows, active RAS VPN status without changing settings')
    parser.add_argument('--format',
                        choices=['auto', 'json', *(name for name in FORMATS if name != 'records')])
    parser.add_argument('--json', action='store_true', help='print the JSON report')
    parser.add_argument('--data-dir', help='compare planned ports with saved Workbench settings')
    parser.add_argument('--lang', choices=LANGUAGES, help='language of the text summary')
    parser.add_argument('--guidance', action='store_true',
                        help='print the constant code -> guidance catalog as JSON and exit')
    args = parser.parse_args(argv)
    if args.local and (args.file is not None or args.format or args.data_dir is not None or args.guidance):
        parser.error('--local cannot be combined with a file, --format, --data-dir or --guidance')
    if args.guidance:
        if args.file is not None:
            parser.error('--guidance takes no file')
        print(json.dumps(guidance_catalog(), ensure_ascii=False, sort_keys=True))
        return 0
    if args.local:
        report = analyze_local()
    elif args.file is not None:
        try:
            report = analyze_bytes(read_export(args.file), args.format or 'auto', data_dir=args.data_dir)
        except ExportError as error:
            report = _invalid(error)
    else:
        parser.error('a route export file or --local is required')
    if args.json:
        print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    elif args.local and report['verdict'] == 'invalid_input':
        reason = _pick(('Не удалось прочитать локальную таблицу маршрутов. Проверьте сохранённую выгрузку.',
                        'Could not read the local routing table. Try a saved export.'), _lang(args.lang))
        print(f"{reason} (invalid_input, {report['reason']})")
    else:
        print(render(report, args.lang))
    return EXIT_CODES[report['verdict']]


if __name__ == '__main__':
    from .i18n import utf8_output
    utf8_output()
    raise SystemExit(main())

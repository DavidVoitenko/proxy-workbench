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

from proxy_workbench.base import i18n as i18n
from proxy_workbench.base.i18n import tr
from .conflict_guidance import (
    LANGUAGES, OS_HINTS, _REASON_FALLBACK, _REASON_GUIDES, _TEXT, _VERDICT_TEXT,
    _lang, _pick, _seen, guidance, guidance_catalog, reason_guidance,
)

# Keep the original import paths for catalog consumers.
from .conflict_guidance import (
    CATEGORIES as CATEGORIES, CATEGORY_TITLES as CATEGORY_TITLES,
    FINDING_CODES as FINDING_CODES, REASON_CODES as REASON_CODES,
    _FAMILY_KEYS as _FAMILY_KEYS, _GUIDES as _GUIDES, _SINGLE_CODES as _SINGLE_CODES,
    _S_CORPORATE as _S_CORPORATE, _S_DOCS as _S_DOCS, _S_FORMAT as _S_FORMAT,
    _S_LINE as _S_LINE, _S_PRIMARY as _S_PRIMARY, _S_RECHECK as _S_RECHECK,
    _S_REEXPORT as _S_REEXPORT, _S_RERUN as _S_RERUN, _S_WINDOWS_CLIENT as _S_WINDOWS_CLIENT,
    _S_WINDOWS_RECHECK as _S_WINDOWS_RECHECK, _WINDOWS_GUIDES as _WINDOWS_GUIDES,
    _build as _build, _code_key as _code_key,
)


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
        from proxy_workbench.network import port_diagnostics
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
    from . import local_routes as vpn_local_routes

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


# ---------------------------------------------------------------- rendering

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
        description='Review a saved route export or explicitly read local routes. See docs/vpn/vpn-conflicts.md.',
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
    from proxy_workbench.base.i18n import utf8_output
    utf8_output()
    raise SystemExit(main())

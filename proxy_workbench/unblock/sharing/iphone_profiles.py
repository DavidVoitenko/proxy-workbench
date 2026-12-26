"""Auto-switching, auto-updating iPhone profiles for sing-box and Clash/Mihomo.

Pure builders produce compact, fail-closed profiles backed by the most reliable
public servers (`reliable.txt` first, then `fresh.txt` or per-country lists):

* `iphone.json` / `servers/<CC>.json`: sing-box 1.12+ (compatible with 1.14),
  Karing and Hiddify, with `urltest` automatic failover, DNS inside the VPN,
  IPv6 blocked inside the TUN and `final` set to `Open` (never `DIRECT`).
* `iphone.yaml` / `servers/<CC>.yaml`: Clash / Mihomo with both `url-test`
  (`Auto`) and `fallback` (`Fallback`) groups, DNS inside the VPN, IPv6
  blocked and `#profile-update-interval: 6`.

Every input file and line is treated as untrusted and strictly bounded.
"""
from __future__ import annotations

from collections.abc import Sequence
import ipaddress
import json
import os
from pathlib import Path
import re
import tempfile
from typing import NamedTuple
from urllib.parse import urlsplit

from ..nodes import links, model, profile, profile_singbox, public_nodes
from ..nodes.model import Node, UnblockError
from . import share


ALL_MIN = 30
ALL_MAX = 60
ALL_TARGET = 48
COUNTRY_TARGET = 40
CHECK_INTERVAL = 180
TOLERANCE_MS = 50
TEST_URL = 'https://www.gstatic.com/generate_204'
PROFILE_UPDATE_HOURS = 6
MAX_PROFILE_BYTES = 128 * 1024
MAX_PROFILES_TOTAL_BYTES = 1_500_000
MAX_INPUT_BYTES = 4 * 1024 * 1024
MAX_INPUT_LINES = 5000
MAX_INPUT_LINE_BYTES = 4096
YAML_UPDATE_HEADER = f'#profile-update-interval: {PROFILE_UPDATE_HOURS}\n'.encode('ascii')

_COUNTRY_TXT_RE = re.compile(r'^([A-Z]{2})\.txt$')
_COUNTRY_PROFILE_RE = re.compile(r'^([A-Z]{2})\.(?:json|yaml)$')
_WHITESPACE_RE = re.compile(r'\s+')
_FALLBACK_GROUP = 'Fallback'


class BuiltProfile(NamedTuple):
    """Encoded profile body together with its config dict and node counts."""

    body: bytes
    config: dict
    count: int
    skipped: int


def profile_options(*, interval: int = CHECK_INTERVAL, tolerance: int = TOLERANCE_MS) -> profile.Options:
    """Shared fail-closed options for public auto-switching iPhone profiles."""
    return profile.Options(
        strategy='auto',
        mode='all',
        direct_private=True,
        allow_public=True,
        allow_plain_http=False,
        ipv6=False,
        udp=True,
        test_url=TEST_URL,
        interval=interval,
        tolerance=tolerance,
        dns=profile.DEFAULT_DNS,
        dns_upstream_via_proxy=True,
    )


def _clean_name(name: object, fallback: str) -> str:
    raw = name if isinstance(name, str) else ''
    cleaned = ''.join(ch if ch.isprintable() else ' ' for ch in raw)
    cleaned = _WHITESPACE_RE.sub(' ', cleaned).strip()
    if not cleaned:
        cleaned = fallback
    return cleaned[:model.MAX_NAME].strip() or fallback


def _canonical_server(server: str) -> str:
    text = str(server).strip().strip('[]').rstrip('.').lower()
    try:
        addr = ipaddress.ip_address(text)
    except ValueError:
        return text
    mapped = getattr(addr, 'ipv4_mapped', None)
    return (mapped or addr).compressed


def _endpoint_key(node: Node) -> tuple[str, str, int]:
    return (node.kind, _canonical_server(node.server), int(node.port))


def _normalize_node(node: Node, index: int) -> Node | None:
    """Keep only public encrypted nodes and normalize fields required by Mihomo."""
    if not isinstance(node, Node):
        return None
    if not public_nodes.public_host(node.server):
        return None
    if public_nodes.plain(node):
        return None
    opts = dict(node.options)
    if node.kind == 'vmess':
        # Mihomo v1.19.35 rejects VMess entries without an explicit alterId.
        aid = opts.get('alterId')
        if type(aid) is not int or aid < 0:
            opts['alterId'] = 0
    fallback = f'{node.kind.upper()} {index}'
    name = _clean_name(node.name, fallback)
    try:
        return Node.build(opts, name, 'public')
    except UnblockError:
        return None


def parse_public_links(text: str, *, max_lines: int = MAX_INPUT_LINES) -> list[Node]:
    """Parse untrusted share-link text into normalized public nodes."""
    if not isinstance(text, str) or not text:
        return []
    limit = max(0, int(max_lines))
    nodes: list[Node] = []
    seen = 0
    for raw_line in text.splitlines():
        if seen >= limit:
            break
        line = raw_line.strip()
        if not line or line.startswith('#'):
            continue
        seen += 1
        if len(line.encode('utf-8', errors='replace')) > MAX_INPUT_LINE_BYTES:
            continue
        if any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in line):
            continue
        try:
            parsed = links.parse_link(line)
        except UnblockError:
            continue
        normalized = _normalize_node(parsed, len(nodes) + 1)
        if normalized is not None:
            nodes.append(normalized)
    return nodes


def select_profile_nodes(
    primary: Sequence[Node],
    fallback: Sequence[Node] = (),
    *,
    limit: int = ALL_TARGET,
) -> list[Node]:
    """Select normalized unique nodes preserving `primary` priority over `fallback`."""
    cap = max(0, int(limit))
    if cap == 0:
        return []
    chosen: list[Node] = []
    seen_keys: set[str] = set()
    seen_endpoints: set[tuple[str, str, int]] = set()
    seen_wg_keys: set[str] = set()
    for node in (*primary, *fallback):
        normalized = _normalize_node(node, len(chosen) + 1)
        if normalized is None:
            continue
        if normalized.key in seen_keys:
            continue
        eid = _endpoint_key(normalized)
        if eid in seen_endpoints:
            continue
        # Duplicate WireGuard private keys disable Mihomo's Auto url-test group.
        wg_key = normalized.options.get('private-key') if normalized.kind == 'wireguard' else None
        if isinstance(wg_key, str) and wg_key:
            if wg_key in seen_wg_keys:
                continue
            seen_wg_keys.add(wg_key)
        seen_keys.add(normalized.key)
        seen_endpoints.add(eid)
        chosen.append(normalized)
        if len(chosen) >= cap:
            break
    return chosen


def _assert_singbox_invariants(config: dict) -> None:
    """Guarantee fail-closed routing, DNS inside VPN, and IPv6 blocking."""
    route = config.get('route') or {}
    if route.get('final') != profile.OPEN:
        raise UnblockError('invalid_core_config', 'final_not_open')
    rules = route.get('rules') or []
    if not any(rule.get('port') == 53 and rule.get('action') == 'hijack-dns' for rule in rules):
        raise UnblockError('invalid_core_config', 'dns_not_hijacked')
    if not any(rule.get('ip_version') == 6 and rule.get('action') == 'reject' for rule in rules):
        raise UnblockError('invalid_core_config', 'ipv6_not_rejected')

    inbounds = config.get('inbounds') or []
    tun = next((item for item in inbounds if item.get('type') == 'tun'), None)
    if tun is None or not tun.get('auto_route') or not tun.get('strict_route'):
        raise UnblockError('invalid_core_config', 'tun_missing')
    addresses = tun.get('address') or []
    if not any('.' in addr for addr in addresses) or not any(':' in addr for addr in addresses):
        raise UnblockError('invalid_core_config', 'tun_address_incomplete')

    dns = config.get('dns') or {}
    if dns.get('strategy') != 'ipv4_only':
        raise UnblockError('invalid_core_config', 'dns_not_ipv4_only')
    servers = {item.get('tag'): item for item in (dns.get('servers') or [])}
    dns_open = servers.get('dns-open')
    if dns_open is None or dns_open.get('detour') != profile.OPEN:
        raise UnblockError('invalid_core_config', 'dns_not_through_vpn')
    fake = servers.get('dns-fake')
    if fake is not None and 'inet6_range' in fake:
        raise UnblockError('invalid_core_config', 'fakeip_ipv6_enabled')

    outbounds = config.get('outbounds') or []
    open_group = next((item for item in outbounds if item.get('tag') == profile.OPEN), None)
    auto_group = next((item for item in outbounds if item.get('tag') == profile.AUTO), None)
    if open_group is None or 'DIRECT' in (open_group.get('outbounds') or ()):
        raise UnblockError('invalid_core_config', 'open_group_unsafe')
    if auto_group is not None and 'DIRECT' in (auto_group.get('outbounds') or ()):
        raise UnblockError('invalid_core_config', 'auto_group_unsafe')


def _assert_clash_invariants(config: dict) -> None:
    """Guarantee fail-closed routing, DNS inside VPN, and IPv6 blocking."""
    groups = {item.get('name'): item for item in (config.get('proxy-groups') or ())}
    open_group = groups.get(profile.OPEN)
    auto_group = groups.get(profile.AUTO)
    fallback_group = groups.get(_FALLBACK_GROUP)
    if open_group is None or auto_group is None or fallback_group is None:
        raise UnblockError('invalid_core_config', 'missing_group')
    for group in (open_group, auto_group, fallback_group):
        members = group.get('proxies') or ()
        if not members or any(name in profile.DIRECT for name in members):
            raise UnblockError('invalid_core_config', 'group_allows_direct')
        if group.get('empty-fallback') != 'REJECT':
            raise UnblockError('invalid_core_config', 'missing_empty_fallback')

    rules = config.get('rules') or []
    if 'IP-CIDR6,::/0,REJECT,no-resolve' not in rules:
        raise UnblockError('invalid_core_config', 'ipv6_not_rejected')
    if f'MATCH,{profile.OPEN}' not in rules or 'MATCH,REJECT' not in rules:
        raise UnblockError('invalid_core_config', 'match_not_closed')

    dns = config.get('dns') or {}
    nameservers = dns.get('nameserver') or []
    if not nameservers or any(not str(item).endswith(f'#{profile.OPEN}') for item in nameservers):
        raise UnblockError('invalid_core_config', 'dns_not_through_vpn')


def _encode_singbox(config: dict) -> bytes:
    return (json.dumps(config, ensure_ascii=False, separators=(',', ':')) + '\n').encode('utf-8')


def _singbox_convertible_pool(nodes: Sequence[Node], options: profile.Options, limit: int) -> tuple[list[Node], int]:
    """Filter up to `limit` sing-box-convertible nodes while counting skipped ones."""
    if not nodes or limit <= 0:
        return [], 0
    # Ask profile_singbox for the full candidate list once so duplicate-name handling matches.
    candidates = select_profile_nodes(nodes, limit=max(limit * 3, limit))
    if not candidates:
        return [], 0
    route = profile.plan(candidates, options)
    taken = {link.name for link in route.links}
    usable: list[Node] = []
    skipped = 0
    for link in route.links:
        try:
            profile_singbox._convert(link, options, set(taken))
        except UnblockError:
            skipped += 1
            continue
        usable.append(link.node)
        if len(usable) >= limit:
            break
    return usable, skipped


def build_singbox_profile(
    nodes: Sequence[Node],
    *,
    limit: int = ALL_TARGET,
    interval: int = CHECK_INTERVAL,
    tolerance: int = TOLERANCE_MS,
    max_bytes: int = MAX_PROFILE_BYTES,
) -> BuiltProfile:
    """Build a compact sing-box JSON profile with `urltest` auto-switching."""
    options = profile_options(interval=interval, tolerance=tolerance)
    usable, skipped = _singbox_convertible_pool(nodes, options, max(1, int(limit)))
    if not usable:
        raise UnblockError('nothing_supported', 'sing-box')

    batch = list(usable)
    while batch:
        rendered = profile_singbox.build(batch, options)
        if rendered.skipped:
            bad_names = {item.name for item in rendered.skipped}
            skipped += len(bad_names)
            batch = [n for n in batch if n.name not in bad_names]
            if not batch:
                raise UnblockError('nothing_supported', 'sing-box')
            continue
        _assert_singbox_invariants(rendered.config)
        body = _encode_singbox(rendered.config)
        if len(body) <= max_bytes:
            return BuiltProfile(body=body, config=rendered.config, count=len(batch), skipped=skipped)
        if len(batch) == 1:
            raise UnblockError('profile_too_large', 'sing-box')
        batch = batch[:-1]
    raise UnblockError('nothing_supported', 'sing-box')


def _attach_fallback_group(config: dict, options: profile.Options) -> None:
    """Add a `fallback` group next to `url-test` (`Auto`) without any direct exit."""
    groups = list(config.get('proxy-groups') or ())
    open_group = next((item for item in groups if item.get('name') == profile.OPEN), None)
    auto_group = next((item for item in groups if item.get('name') == profile.AUTO), None)
    if open_group is None or auto_group is None:
        raise UnblockError('invalid_core_config', 'missing_group')
    exits = [name for name in (auto_group.get('proxies') or ()) if name not in profile.DIRECT]
    if not exits:
        raise UnblockError('nothing_supported', 'clash')
    fallback_group = {
        'name': _FALLBACK_GROUP,
        'type': 'fallback',
        'proxies': list(exits),
        'url': options.test_url,
        'interval': options.interval,
        'lazy': False,
        'timeout': 8000,
        'max-failed-times': 2,
        'empty-fallback': 'REJECT',
    }
    if urlsplit(options.test_url).path.endswith('/generate_204'):
        fallback_group['expected-status'] = '204'

    clean_open = [name for name in (open_group.get('proxies') or ()) if name not in profile.DIRECT]
    if _FALLBACK_GROUP not in clean_open:
        insert_at = clean_open.index(profile.AUTO) + 1 if profile.AUTO in clean_open else 0
        clean_open.insert(insert_at, _FALLBACK_GROUP)
    open_group['proxies'] = clean_open

    groups = [item for item in groups if item.get('name') != _FALLBACK_GROUP]
    auto_pos = next((idx for idx, item in enumerate(groups) if item.get('name') == profile.AUTO), 0)
    groups.insert(auto_pos + 1, fallback_group)
    config['proxy-groups'] = groups


def build_clash_profile(
    nodes: Sequence[Node],
    *,
    limit: int = ALL_TARGET,
    interval: int = CHECK_INTERVAL,
    tolerance: int = TOLERANCE_MS,
    max_bytes: int = MAX_PROFILE_BYTES,
) -> BuiltProfile:
    """Build a compact Clash/Mihomo YAML profile with `url-test` and `fallback`."""
    options = profile_options(interval=interval, tolerance=tolerance)
    candidates = select_profile_nodes(nodes, limit=max(1, int(limit)))
    if not candidates:
        raise UnblockError('nothing_supported', 'clash')

    batch = list(candidates)
    while batch:
        config = profile.build(batch, options, mixed_port=7890)
        config.pop('tun', None)
        _attach_fallback_group(config, options)
        _assert_clash_invariants(config)
        body = YAML_UPDATE_HEADER + profile.encode(config)
        if len(body) <= max_bytes:
            return BuiltProfile(body=body, config=config, count=len(batch), skipped=0)
        if len(batch) == 1:
            raise UnblockError('profile_too_large', 'clash')
        batch = batch[:-1]
    raise UnblockError('nothing_supported', 'clash')


def singbox_import_url(url: str, name: str = share.TITLE) -> str:
    """Official sing-box remote profile import deep link."""
    return share.deeplink('sing-box', url, name)


def clash_import_url(url: str, name: str = share.TITLE) -> str:
    """Clash Mi remote profile import deep link."""
    return share.deeplink('clash-mi', url, name)


def _read_bounded(path: Path, max_bytes: int = MAX_INPUT_BYTES) -> str:
    if not path.is_file() or path.is_symlink():
        return ''
    try:
        if path.stat().st_size > max_bytes:
            return ''
        return path.read_text(encoding='utf-8')
    except (OSError, UnicodeError):
        return ''


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f'.{path.name}.', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as handle:
            handle.write(data)
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _remove_if_exists(path: Path) -> None:
    try:
        if path.is_file() or path.is_symlink():
            path.unlink()
    except OSError:
        pass


def _try_build_pair(
    primary: Sequence[Node],
    fallback: Sequence[Node],
    *,
    limit: int,
    max_file_bytes: int,
) -> tuple[BuiltProfile | None, BuiltProfile | None]:
    pool = select_profile_nodes(primary, fallback, limit=max(limit * 3, ALL_MAX))
    if not pool:
        return None, None
    sb_built = None
    cl_built = None
    try:
        sb_built = build_singbox_profile(pool, limit=limit, max_bytes=max_file_bytes)
    except UnblockError:
        sb_built = None
    try:
        cl_built = build_clash_profile(pool, limit=limit, max_bytes=max_file_bytes)
    except UnblockError:
        cl_built = None
    return sb_built, cl_built


def build_branch_profiles(
    directory: Path,
    *,
    all_limit: int = ALL_TARGET,
    country_limit: int = COUNTRY_TARGET,
    max_file_bytes: int = MAX_PROFILE_BYTES,
    max_total_bytes: int = MAX_PROFILES_TOTAL_BYTES,
) -> dict:
    """Generate global and per-country iPhone profiles inside a `servers` branch directory."""
    reliable_nodes = parse_public_links(_read_bounded(directory / 'reliable.txt'))
    fresh_nodes = parse_public_links(_read_bounded(directory / 'fresh.txt'))

    total_budget = max(0, int(max_total_bytes))
    total_bytes = 0
    sb_count = 0
    cl_count = 0

    all_sb, all_cl = _try_build_pair(reliable_nodes, fresh_nodes, limit=all_limit, max_file_bytes=max_file_bytes)
    sb_path = directory / 'iphone.json'
    cl_path = directory / 'iphone.yaml'
    if all_sb is not None and total_bytes + len(all_sb.body) <= total_budget:
        _atomic_write_bytes(sb_path, all_sb.body)
        total_bytes += len(all_sb.body)
        sb_count = all_sb.count
    else:
        _remove_if_exists(sb_path)
    if all_cl is not None and total_bytes + len(all_cl.body) <= total_budget:
        _atomic_write_bytes(cl_path, all_cl.body)
        total_bytes += len(all_cl.body)
        cl_count = all_cl.count
    else:
        _remove_if_exists(cl_path)

    written_countries: list[str] = []
    servers_dir = directory / 'servers'
    if servers_dir.is_dir() and not servers_dir.is_symlink():
        reliable_endpoints = {_endpoint_key(node) for node in reliable_nodes}
        country_entries: list[tuple[int, str, Path]] = []
        for entry in sorted(servers_dir.iterdir()):
            if not entry.is_file() or entry.is_symlink():
                continue
            match = _COUNTRY_TXT_RE.fullmatch(entry.name)
            if match is None:
                continue
            text = _read_bounded(entry)
            line_count = sum(1 for raw in text.splitlines() if raw.strip() and not raw.strip().startswith('#'))
            if line_count > 0:
                country_entries.append((line_count, match.group(1), entry))
        # Prioritize larger countries when total branch profile budget is tight.
        country_entries.sort(key=lambda item: (-item[0], item[1]))

        keep_codes: set[str] = set()
        for _, code, entry in country_entries:
            nodes = parse_public_links(_read_bounded(entry))
            if not nodes:
                continue
            rel_first = [node for node in nodes if _endpoint_key(node) in reliable_endpoints]
            others = [node for node in nodes if _endpoint_key(node) not in reliable_endpoints]
            c_sb, c_cl = _try_build_pair(rel_first, others, limit=country_limit, max_file_bytes=max_file_bytes)
            pair_size = (len(c_sb.body) if c_sb is not None else 0) + (len(c_cl.body) if c_cl is not None else 0)
            if pair_size == 0 or total_bytes + pair_size > total_budget:
                continue
            if c_sb is not None:
                _atomic_write_bytes(servers_dir / f'{code}.json', c_sb.body)
                total_bytes += len(c_sb.body)
            if c_cl is not None:
                _atomic_write_bytes(servers_dir / f'{code}.yaml', c_cl.body)
                total_bytes += len(c_cl.body)
            keep_codes.add(code)
            written_countries.append(code)

        for entry in sorted(servers_dir.iterdir()):
            match = _COUNTRY_PROFILE_RE.fullmatch(entry.name)
            if match is not None and match.group(1) not in keep_codes:
                _remove_if_exists(entry)

    written_countries.sort()
    return {
        'sing_box': sb_count,
        'clash': cl_count,
        'countries': written_countries,
        'total_bytes': total_bytes,
    }

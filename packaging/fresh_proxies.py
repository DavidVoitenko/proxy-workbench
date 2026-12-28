"""Build the pre-checked free proxy list published alongside fresh.txt on the `servers` branch.

    python packaging/fresh_proxies.py --engine BINARY --out-dir DIR

The workflow "Fresh public servers" runs this right after `packaging/fresh_servers.py` using
the engine binary built from `native/android-vpn/engine` (`--proxies` flag). It reads only the
project's own proxy catalogue (`proxy_workbench/source-catalog.json`), skips our own published
list and `socks4`-only lists, probes public global IPv4 candidates without logins through the
engine's HTTPS checker, and writes `proxies.txt` and `proxies.json`.

Every selection, validation, ordering, rendering and merge decision lives in plain functions
with no network calls.
"""
from __future__ import annotations

import argparse
import asyncio
from collections import defaultdict
from dataclasses import dataclass
import datetime
import importlib.util
import ipaddress
from itertools import zip_longest
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from proxy_workbench.proxies.sources import catalog as source_catalog  # noqa: E402
from proxy_workbench.unblock.connection import pins  # noqa: E402


def _load_fresh_servers():
    existing = sys.modules.get('fresh_servers')
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location('fresh_servers', Path(__file__).with_name('fresh_servers.py'))
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


fresh_servers = _load_fresh_servers()
public_stats = fresh_servers._load_sibling('public_stats', 'public_stats.py')

PER_COUNTRY = 30
MAX_TOTAL = 1000
PER_SUBNET = 3
MAX_CANDIDATES = 10_000
BATCH_SIZE = 1000
BUDGET_SECONDS = 540
LEAST_PROXIES = 20
PROXY_KINDS = frozenset({'http', 'socks5'})
_SERVER_SCHEMES = fresh_servers.KINDS | {'wg', 'hy2', 'hy2+realm', 'hy2+realm+http',
                                        'hysteria2+realm', 'hysteria2+realm+http'}
_SCHEME_MAP = {
    'http': 'http',
    'https': 'http',
    'socks5': 'socks5',
    'socks5h': 'socks5',
    'socks5a': 'socks5',
}
_QUICK_IDS = frozenset(source_catalog.DEFAULT_QUICK)


@dataclass(frozen=True)
class ProxyCandidate:
    """One deduplicated global IPv4 proxy candidate ready for `engine --proxies`."""

    address: str
    ip: str
    port: int
    kinds: tuple[str, ...] = ()
    country: str | None = None
    witnesses: int = 1
    quick: bool = False


@dataclass(frozen=True)
class MeasuredProxy:
    """One proxy that opened an HTTPS page twice and showed a valid exit country."""

    kind: str
    address: str
    ip: str
    port: int
    country: str
    delay: int
    exit_ip: str = ''


def parse_global_proxy(value: str, default_kind: str = '') -> tuple[str, str, int, str] | None:
    """Parse `kind://ip:port` or `ip:port` for a public global IPv4 proxy without login.

    Returns `(canonical_ip_port, ip_str, port, normalized_kind)` or `None`.
    """
    if not isinstance(value, str) or len(value) > 128 or not isinstance(default_kind, str):
        return None
    raw = value.strip()
    if not raw or '@' in raw or any(ch.isspace() or ord(ch) < 0x20 for ch in raw):
        return None
    kind = ''
    if '://' in raw:
        try:
            parsed = urlsplit(raw)
        except ValueError:
            return None
        if parsed.username is not None or parsed.password is not None:
            return None
        if parsed.path not in ('', '/') or parsed.query or parsed.fragment:
            return None
        mapped = _SCHEME_MAP.get(parsed.scheme.lower())
        if mapped is None:
            return None
        kind = mapped
        host_port = parsed.netloc
    else:
        if '/' in raw or '?' in raw or '#' in raw:
            return None
        host_port = raw
        if default_kind:
            mapped = _SCHEME_MAP.get(default_kind.strip().lower())
            if mapped is None:
                return None
            kind = mapped
    if ':' not in host_port or host_port.count(':') != 1:
        return None
    host, port_text = host_port.split(':', 1)
    if not host or not re.fullmatch(r'[0-9]{1,5}', port_text):
        return None
    port = int(port_text)
    if not 1 <= port <= 65535:
        return None
    try:
        ip = ipaddress.IPv4Address(host)
    except ValueError:
        return None
    if (not ip.is_global or ip.is_multicast or ip.is_reserved
            or ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_unspecified):
        return None
    ip_str = ip.compressed
    return f'{ip_str}:{port}', ip_str, port, kind


def upstream_proxy_sources(catalog: dict | None = None) -> tuple[dict, ...]:
    """Project catalogue sources to read, excluding our own list, the weak tail, and socks4-only lists."""
    doc = source_catalog.load_bundled() if catalog is None else catalog
    by_id = {item['id']: item for item in doc['sources']}
    last = frozenset(source_catalog.DEFAULT_LAST)
    chosen = []
    for source_id in source_catalog.default_members(doc):
        if source_id == source_catalog.FRESH_PROXIES_ID or source_id in last:
            continue
        item = by_id.get(source_id)
        if item is None:
            continue
        protocols = {str(p).lower() for p in (item.get('protocols') or ()) if p}
        if protocols and protocols <= {'socks4'}:
            continue
        chosen.append(item)
    return tuple(chosen)


def _merge_kinds(*groups) -> tuple[str, ...]:
    result: list[str] = []
    for group in groups:
        for item in group:
            mapped = _SCHEME_MAP.get(str(item).strip().lower())
            if mapped in PROXY_KINDS and mapped not in result:
                result.append(mapped)
    return tuple(result)


def order_proxy_candidates(candidates, limit: int = MAX_CANDIDATES) -> list[ProxyCandidate]:
    """Validate, deduplicate by ip:port, spread ports across IPs, and prioritize quick/multi-witness offers."""
    merged: dict[str, dict] = {}
    for row in candidates:
        parsed = parse_global_proxy(row.address)
        if parsed is None:
            continue
        address, ip_str, port, scheme_kind = parsed
        kinds = _merge_kinds((scheme_kind,) if scheme_kind else (), row.kinds)
        if row.kinds and not kinds:
            continue
        country = fresh_servers.valid_country(row.country)
        witnesses = max(1, int(row.witnesses))
        quick = bool(row.quick)
        existing = merged.get(address)
        if existing is None:
            merged[address] = {
                'ip': ip_str,
                'port': port,
                'kinds': list(kinds),
                'country': country,
                'witnesses': witnesses,
                'quick': quick,
            }
        else:
            for kind in kinds:
                if kind not in existing['kinds']:
                    existing['kinds'].append(kind)
            if existing['country'] is None and country is not None:
                existing['country'] = country
            existing['witnesses'] += witnesses
            existing['quick'] = existing['quick'] or quick

    # Build normalized candidates and assign each IP's port ordinal (first port before second port).
    ranked = sorted(
        merged.items(),
        key=lambda item: (not item[1]['quick'], -item[1]['witnesses'], item[0]),
    )
    ip_count: dict[str, int] = defaultdict(int)
    stamped: list[tuple[int, ProxyCandidate]] = []
    for address, info in ranked:
        nth = ip_count[info['ip']]
        ip_count[info['ip']] += 1
        stamped.append((
            nth,
            ProxyCandidate(
                address=address,
                ip=info['ip'],
                port=info['port'],
                kinds=tuple(info['kinds']),
                country=info['country'],
                witnesses=info['witnesses'],
                quick=info['quick'],
            ),
        ))
    stamped.sort(key=lambda item: (item[0], not item[1].quick, -item[1].witnesses, item[1].address))
    return [item[1] for item in stamped[:max(0, limit)]]


def choose_proxies_for_country(
    rows: list[MeasuredProxy],
    *,
    limit: int = PER_COUNTRY,
    per_subnet: int = PER_SUBNET,
) -> list[MeasuredProxy]:
    """Fastest proxies for one country, preferring /24 diversity without dropping rare countries."""
    best: dict[str, MeasuredProxy] = {}
    for row in rows:
        if row.delay <= 0 or row.kind not in PROXY_KINDS:
            continue
        if parse_global_proxy(row.address, row.kind) is None:
            continue
        previous = best.get(row.address)
        if previous is None or row.delay < previous.delay:
            best[row.address] = row
    candidates = sorted(best.values(), key=lambda row: (row.delay, row.kind != 'socks5', row.address))
    seen_subnet: dict[str, int] = defaultdict(int)
    diverse: list[MeasuredProxy] = []
    overflow: list[MeasuredProxy] = []
    for row in candidates:
        near = fresh_servers.subnet(row.ip)
        if seen_subnet[near] < per_subnet:
            seen_subnet[near] += 1
            diverse.append(row)
        else:
            overflow.append(row)
    chosen = (diverse + overflow)[:max(0, limit)]
    chosen.sort(key=lambda row: (row.delay, row.address))
    return chosen


def allocate_proxy_limits(by_country: dict[str, list[MeasuredProxy]], *, total: int = MAX_TOTAL) -> dict[str, int]:
    """Water-filling quota so rare countries are never cut in favour of large ones."""
    available = {code: rows for code, rows in by_country.items() if rows}
    quota = dict.fromkeys(available, 0)
    remaining = max(0, int(total))
    while remaining > 0:
        need = [code for code, count in quota.items() if count < len(available[code])]
        if not need:
            break
        if remaining >= len(need):
            for code in need:
                quota[code] += 1
            remaining -= len(need)
        else:
            need.sort(key=lambda code: (len(available[code]), available[code][quota[code]].delay, code))
            for code in need[:remaining]:
                quota[code] += 1
            break
    return quota


def select_proxies(
    measured: list[MeasuredProxy],
    *,
    per_country: int = PER_COUNTRY,
    total: int = MAX_TOTAL,
    per_subnet: int = PER_SUBNET,
) -> tuple[list[MeasuredProxy], dict[str, int]]:
    """Choose up to `per_country` per country and `total` overall, interleaved across countries."""
    by_address: dict[str, MeasuredProxy] = {}
    for row in measured:
        if row.delay <= 0 or row.kind not in PROXY_KINDS:
            continue
        code = fresh_servers.valid_country(row.country)
        parsed = parse_global_proxy(row.address, row.kind)
        if code is None or parsed is None:
            continue
        address, ip_str, port, _ = parsed
        normalized = MeasuredProxy(
            kind=row.kind,
            address=address,
            ip=ip_str,
            port=port,
            country=code,
            delay=int(row.delay),
            exit_ip=row.exit_ip.strip() if isinstance(row.exit_ip, str) else '',
        )
        previous = by_address.get(address)
        if previous is None or normalized.delay < previous.delay:
            by_address[address] = normalized

    # Deduplicate by non-empty exit IP so several ports behind one exit do not crowd out others.
    grouped: dict[str, list[MeasuredProxy]] = defaultdict(list)
    seen_exit: set[str] = set()
    for row in sorted(by_address.values(), key=lambda r: (r.delay, r.kind != 'socks5', r.address)):
        if row.exit_ip:
            if row.exit_ip in seen_exit:
                continue
            seen_exit.add(row.exit_ip)
        grouped[row.country].append(row)

    by_country = {
        code: choose_proxies_for_country(rows, limit=per_country, per_subnet=per_subnet)
        for code, rows in grouped.items()
    }
    quota = allocate_proxy_limits(by_country, total=total)
    trimmed = {code: by_country[code][:count] for code, count in quota.items() if count > 0}
    counts = {code: len(trimmed[code]) for code in sorted(trimmed)}
    ordered_codes = sorted(trimmed, key=lambda code: (trimmed[code][0].delay, code))
    chosen: list[MeasuredProxy] = []
    for turn in zip_longest(*(trimmed[code] for code in ordered_codes)):
        for row in turn:
            if row is not None:
                chosen.append(row)
    return chosen, counts


def render_proxies(chosen: list[MeasuredProxy]) -> str:
    """Render one `kind://ip:port` line per verified proxy."""
    if not chosen:
        return ''
    return '\n'.join(f'{row.kind}://{row.address}' for row in chosen) + '\n'


def build_proxy_summary(
    chosen: list[MeasuredProxy],
    *,
    asked: int,
    opened: int,
    answered: int,
    checked_at: str | None = None,
) -> dict:
    """Build the `proxies` section for `fresh.json`."""
    counts: dict[str, int] = defaultdict(int)
    kinds: dict[str, int] = {'http': 0, 'socks5': 0}
    for row in chosen:
        code = fresh_servers.valid_country(row.country)
        if code is not None:
            counts[code] += 1
        if row.kind in kinds:
            kinds[row.kind] += 1
    stamp = checked_at or datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    return {
        'checked_at': stamp,
        'asked': int(asked),
        'opened': int(opened),
        'answered': int(answered),
        'published': len(chosen),
        'kinds': kinds,
        'countries': {code: counts[code] for code in sorted(counts)},
    }


def _parse_proxy_rows(raw_output: str, batch: list[ProxyCandidate]) -> tuple[list[MeasuredProxy], int]:
    """Parse JSON stdout from `engine --proxies` into `(measured_with_country, opened_count)`."""
    parsed = json.loads(raw_output, object_pairs_hook=public_stats.unique)
    if not isinstance(parsed, list):
        raise ValueError('Engine output must be a JSON list')
    measured: list[MeasuredProxy] = []
    opened = set()
    for item in parsed:
        if not isinstance(item, dict) or item.get('forged', False) is not False:
            continue
        at = item.get('at')
        kind = item.get('kind')
        delay = item.get('delay')
        country = item.get('country', '')
        exit_ip = item.get('exit', '')
        if type(at) is not int or not 0 <= at < len(batch):
            continue
        if not isinstance(kind, str) or kind not in PROXY_KINDS:
            continue
        if type(delay) is not int or not 0 < delay <= fresh_servers.fresh_quality.MAX_SANE_DELAY_MS:
            continue
        if exit_ip != '':
            exit_ip = fresh_servers.fresh_quality.valid_global_exit_ip(exit_ip)
            if not exit_ip or '%' in exit_ip:
                continue
        candidate_addr = item.get('address', batch[at].address)
        parsed_addr = parse_global_proxy(candidate_addr, kind)
        if parsed_addr is None or parsed_addr[0] != batch[at].address or parsed_addr[3] != kind:
            continue
        address, ip_str, port, _ = parsed_addr
        if address in opened:
            continue
        opened.add(address)
        code = fresh_servers.valid_country(country)
        if code is not None:
            measured.append(MeasuredProxy(
                kind=kind,
                address=address,
                ip=ip_str,
                port=port,
                country=code,
                delay=delay,
                exit_ip=exit_ip,
            ))
    return measured, len(opened)


def run_proxy_engine(
    engine: Path,
    candidates: list[ProxyCandidate],
    *,
    batch_size: int = BATCH_SIZE,
    budget: float = BUDGET_SECONDS,
    runner=subprocess.run,
    clock=time.monotonic,
) -> tuple[list[MeasuredProxy], int, int, dict[str, int]]:
    """Check proxy candidates in batches using `engine --proxies` within the wall-clock budget."""
    measured: list[MeasuredProxy] = []
    asked = 0
    opened = 0
    tested = forged = 0
    complete = True
    deadline = clock() + budget
    for start in range(0, len(candidates), max(1, batch_size)):
        remaining = deadline - clock()
        if remaining < 30 and asked > 0:
            break
        batch = candidates[start:start + batch_size]
        payload = json.dumps([
            {'address': row.address, **({'kinds': list(row.kinds)} if row.kinds else {})}
            for row in batch
        ])
        timeout = max(30, min(600, remaining))
        try:
            answer = runner(
                [str(engine), '--proxies'],
                input=payload,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=True,
            )
        except subprocess.SubprocessError:
            if not measured:
                raise
            break  # Keep what earlier batches already verified.
        batch_measured, batch_opened = _parse_proxy_rows(answer.stdout, batch)
        # A silent host can cost several queued ports. Count only probes the engine made.
        totals = re.fullmatch(r'tested=([0-9]{1,8}) forged=([0-9]{1,8})', (getattr(answer, 'stderr', '') or '').strip())
        if totals and batch_opened + int(totals[2]) <= int(totals[1]) <= len(batch):
            tested += int(totals[1])
            forged += int(totals[2])
        else:
            complete = False
        asked += len(batch)
        opened += batch_opened
        measured.extend(batch_measured)
    stats = {'tested': tested, 'forged': forged} if complete and tested else {}
    return measured, asked, opened, stats


async def collect_upstream_proxies(*, sources=None, timeout: float = 120.0, collector=None) -> list[ProxyCandidate]:
    """Collect proxy candidates from the project's catalogue without adding new sources."""
    if collector is not None:
        return list(await collector())
    from proxy_workbench.proxies.checks import engine as proxytool

    doc = source_catalog.load_bundled()
    chosen = upstream_proxy_sources(doc) if sources is None else tuple(sources)
    if not chosen:
        return []
    groups = source_catalog.dataset_groups(doc)
    with tempfile.TemporaryDirectory(prefix='fresh-proxies-') as tmp:
        db = proxytool.open_db(Path(tmp) / 'proxies.sqlite3')
        try:
            try:
                async with asyncio.timeout(timeout):
                    await proxytool.collect(
                        db,
                        list(chosen),
                        [],
                        timeout=20,
                        max_source_bytes=2 * 1024 * 1024,
                        max_source_candidates=50_000,
                        quiet=True,
                        allow_private_sources=False,
                        allow_private_endpoints=False,
                    )
            except TimeoutError:
                pass  # Keep whatever lists finished before the collection budget ended.
            countries = {
                row[0]: row[1]
                for row in db.execute('SELECT proxy, country FROM candidate_meta')
                if row[1]
            }
            by_address: dict[str, dict] = {}
            for proxy_url, source_id in db.execute('SELECT proxy, source FROM candidate_seen'):
                parsed = parse_global_proxy(proxy_url)
                if parsed is None:
                    continue
                address, ip_str, port, kind = parsed
                entry = by_address.get(address)
                if entry is None:
                    entry = {
                        'ip': ip_str,
                        'port': port,
                        'kinds': [],
                        'country': fresh_servers.valid_country(countries.get(proxy_url)),
                        'groups': set(),
                        'quick': False,
                    }
                    by_address[address] = entry
                if kind in PROXY_KINDS and kind not in entry['kinds']:
                    entry['kinds'].append(kind)
                if entry['country'] is None:
                    entry['country'] = fresh_servers.valid_country(countries.get(proxy_url))
                entry['groups'].add(groups.get(source_id, source_id))
                if source_id in _QUICK_IDS:
                    entry['quick'] = True
        finally:
            db.close()

    return [
        ProxyCandidate(
            address=address,
            ip=info['ip'],
            port=info['port'],
            kinds=tuple(info['kinds']),
            country=info['country'],
            witnesses=max(1, len(info['groups'])),
            quick=info['quick'],
        )
        for address, info in by_address.items()
    ]


def _read_json_dict(path: Path) -> dict | None:
    limit = 256 * 1024
    text = _read_nonempty_text(path, limit)
    if text is None:
        return None
    try:
        data = json.loads(text, object_pairs_hook=public_stats.unique)
        if not isinstance(data, dict):
            return None
        # A local timestamp can overflow when converted to UTC by the history builder.
        for section in (data, data.get('proxies')):
            if isinstance(section, dict):
                fresh_servers.fresh_quality._parse_utc(section.get('checked_at'))
        # Bound the indented form too, without materialising a deeply nested expansion.
        encoder = json.JSONEncoder(ensure_ascii=False, allow_nan=False, indent=2)
        for chunk in encoder.iterencode(data):
            limit -= len(chunk.encode('utf-8'))
            if limit < 1:
                return None
    except (ValueError, RecursionError, OverflowError):
        return None
    return data


def _read_nonempty_text(path: Path, limit: int = 4 * 1024 * 1024) -> str | None:
    try:
        if path.parent.is_symlink() or path.is_symlink() or not path.is_file():
            return None
        with path.open('rb') as stream:
            raw = stream.read(limit + 1)
        if len(raw) > limit:
            return None
        text = raw.decode('utf-8')
    except (OSError, UnicodeError):
        return None
    return text if text.strip() else None


def same_json(actual, expected):
    # Python considers True, 1 and 1.0 equal even inside nested dictionaries.
    return json.dumps(actual, sort_keys=True) == json.dumps(expected, sort_keys=True)


def _read_server_list(path: Path, *, publication=False, counts=None) -> str | None:
    """Keep foreign subscription URLs and directives out of published node lists."""
    if publication:
        from fresh_iphone import iphone_profiles, matches_country, published_options, safe_public_node
    text = _read_nonempty_text(path)
    if not text:
        return None
    lines = text
    if publication and lines.startswith('# signed 1 '):
        from fresh_sign import RENEW

        lines = lines.partition('\n')[2]
        if not lines.startswith(RENEW.decode('ascii')):
            return None
        lines = lines[len(RENEW):]
    started = False
    for row in lines.splitlines():
        if not row or (not publication and not started and row.startswith('#')):
            continue
        scheme, separator, body = row.partition('://')
        if not separator or not body or len(row) > fresh_servers.links.MAX_LINK or scheme not in _SERVER_SCHEMES:
            return None
        started = True
        try:
            node = fresh_servers.links.parse_link(row)
        except fresh_servers.UnblockError:
            if publication:
                return None
            continue  # Older list entries may use fields this parser does not understand.
        hosts = pins.dial_hosts(node)
        if publication:
            if (node.kind not in fresh_servers.KINDS or not safe_public_node(node)
                    or not published_options(row, node) or not matches_country(path, node)):
                return None
            if counts is not None:
                counts[fresh_servers.valid_country(iphone_profiles._place(node))] += 1
        elif not all(fresh_servers.public_nodes.public_host(host) if pins._is_name(host)
                     else pins._literal_allowed(host) for host in hosts):
            return None
    return text if started or not publication else None


def _read_proxy_list(path: Path) -> str | None:
    """Only publish the canonical addresses produced by render_proxies."""
    text = _read_nonempty_text(path, MAX_TOTAL * 40)
    if not text:
        return None
    rows = text.removesuffix('\n').split('\n')
    if len(rows) > MAX_TOTAL:
        return None
    for row in rows:
        parsed = parse_global_proxy(row)
        if not parsed or not parsed[3] or row != f'{parsed[3]}://{parsed[0]}':
            return None
    return text


def country_export(directory, text, stats):
    """Only reuse a country index for the exact published batch, including opt-outs."""
    import fresh_proxy_countries as countries

    if not text or not stats:
        return None
    doc = _read_json_dict(directory / 'proxies' / countries.FILE_NAME)
    clean = countries.sanitize_countries_doc(doc)
    if not clean or not same_json(clean, doc) or clean['checked_at'] != stats.get('checked_at'):
        return None
    groups = clean['countries']
    counts = {code: len(rows) for code, rows in groups.items()}
    lines = ''.join(countries.render_country_proxies(rows) for rows in groups.values())
    if not same_json(counts, stats.get('countries')) or sorted(lines.splitlines()) != sorted(text.splitlines()):
        return None
    return clean


def verify_exports(directory, sizes):
    """Recreate derivative lists from the snapshot before the full job uploads it."""
    names = ('proxies/telegram.json', 'proxies/telegram.txt')
    exports = {f'proxies/{kind}.txt' for kind in PROXY_KINDS}
    text = _read_proxy_list(directory / 'proxies.txt')
    stats = _read_json_dict(directory / 'proxies.json') if 'proxies.json' in sizes else None
    if 'proxies/countries.json' in sizes:
        import fresh_proxy_countries as countries

        doc = country_export(directory, text, stats)
        if not doc:
            raise ValueError('Inconsistent proxy countries')
        exports.add('proxies/countries.json')
        for code, rows in doc['countries'].items():
            name = f'proxies/{code}.txt'
            if _read_proxy_list(directory / name) != countries.render_country_proxies(rows):
                raise ValueError('Inconsistent country proxy list')
            exports.add(name)
    if any(n.startswith('proxies/') and n not in names and n not in exports for n in sizes):
        raise ValueError('Unexpected proxy export')
    if 'proxies.txt' in sizes and not text:
        raise ValueError('Invalid proxy list')
    kinds = {}
    for kind in PROXY_KINDS:
        name = f'proxies/{kind}.txt'
        expected = ''.join(row + '\n' for row in (text or '').splitlines() if row.startswith(kind + '://'))
        kinds[kind] = expected.count('\n')
        if expected or name in sizes:
            if not expected or _read_proxy_list(directory / name) != expected:
                raise ValueError('Inconsistent proxy export')
    summary = _read_json_dict(directory / 'fresh.json') if 'fresh.json' in sizes else {}
    if summary is None:
        raise ValueError('Invalid fresh summary')
    if 'proxies.json' in sizes or 'proxies' in summary or (text and 'fresh.json' in sizes):
        if (not text or not stats or not same_json(stats.get('published'), sum(kinds.values()))
                or not same_json(stats.get('kinds'), kinds)
                or ('fresh.json' in sizes and not same_json(summary.get('proxies'), stats))):
            raise ValueError('Inconsistent proxy counts')
    if 'proxy-lists.json' in sizes:
        import fresh_proxy_lists as lists

        doc = lists._read_bounded_json(directory / lists.FILE_NAME)
        clean = lists.sanitize_proxy_lists(doc, allowed_repos=lists.allowed_github_repos(),
                                           now=datetime.datetime.now(datetime.UTC))
        if not clean or not same_json(clean, doc):
            raise ValueError('Inconsistent proxy list statistics')
    if any(name in sizes for name in names):
        import fresh_telegram

        with tempfile.TemporaryDirectory() as temp:
            copy = Path(temp)
            # The builder has taken only results of its own run. The signer can wait for a free machine for hours.
            fresh_telegram.sync(directory / 'proxies', copy, datetime.datetime.now(datetime.UTC),
                                max_age=datetime.timedelta(days=1))
            for name in names:
                if (name not in sizes or not (copy / name).is_file()
                        or (copy / name).read_bytes() != (directory / name).read_bytes()):
                    raise ValueError('Inconsistent Telegram export')


def merge_published(new_dir: Path, prev_dir: Path | None, out_dir: Path) -> dict:
    """Merge newly built server/proxy files with the previous `servers` branch snapshot.

    Each part is independent: if only one part produced new files, the other part keeps its
    previous text file and its previous section inside `fresh.json`.
    """
    prev_json = _read_json_dict(prev_dir / 'fresh.json') if prev_dir is not None else None
    new_servers_text = _read_server_list(new_dir / 'fresh.txt')
    new_servers_json = _read_json_dict(new_dir / 'fresh.json')
    new_proxies_text = _read_proxy_list(new_dir / 'proxies.txt')
    new_proxies_json = _read_json_dict(new_dir / 'proxies.json')

    prev_servers_text = _read_server_list(prev_dir / 'fresh.txt') if prev_dir is not None else None
    prev_proxies_text = _read_proxy_list(prev_dir / 'proxies.txt') if prev_dir is not None else None

    servers_updated = new_servers_text is not None and new_servers_json is not None
    proxies_updated = new_proxies_text is not None and new_proxies_json is not None

    out_dir.mkdir(parents=True, exist_ok=True)
    summary: dict = {}
    if servers_updated:
        summary = {k: v for k, v in new_servers_json.items() if k != 'proxies'}
        fresh_servers._atomic_write(out_dir / 'fresh.txt', new_servers_text)
    elif prev_servers_text is not None:
        if prev_json is not None:
            summary = {k: v for k, v in prev_json.items() if k != 'proxies'}
        fresh_servers._atomic_write(out_dir / 'fresh.txt', prev_servers_text)

    if proxies_updated:
        summary['proxies'] = new_proxies_json
        fresh_servers._atomic_write(out_dir / 'proxies.txt', new_proxies_text)
    elif prev_proxies_text is not None:
        if prev_json is not None and isinstance(prev_json.get('proxies'), dict):
            summary['proxies'] = prev_json['proxies']
        fresh_servers._atomic_write(out_dir / 'proxies.txt', prev_proxies_text)

    if not summary:
        raise ValueError('Nothing to publish')

    summary.setdefault('schema', 1)
    fresh_servers._atomic_write(out_dir / 'fresh.json', json.dumps(summary, ensure_ascii=False, indent=2) + '\n')
    return {
        'servers_updated': servers_updated,
        'proxies_updated': proxies_updated,
        'has_servers': (out_dir / 'fresh.txt').is_file(),
        'has_proxies': (out_dir / 'proxies.txt').is_file(),
    }


async def _optional_telegram(folder):
    # Fit both rounds inside the 120-second upstream collection window.
    try:
        telegram = fresh_servers._load_sibling('fresh_telegram', 'fresh_telegram.py')
        async with asyncio.timeout(100):
            await telegram.run_async(folder)
    except Exception as exc:
        print(f'Telegram check skipped ({type(exc).__name__}).', file=sys.stderr)


async def _collect_lists(collector, telegram_dir):
    if telegram_dir is None:
        return await collect_upstream_proxies(collector=collector)
    async with asyncio.TaskGroup() as group:
        group.create_task(_optional_telegram(telegram_dir))
        return await collect_upstream_proxies(collector=collector)


def main(
    argv=None,
    *,
    collector=None,
    runner=subprocess.run,
    clock=time.monotonic,
    now: str | None = None,
) -> int:
    """Entry point. Returns 0 on publish, 2 when too few proxies answered, 1 on hard failure."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--engine', type=Path, required=True, help='path to engine binary supporting --proxies')
    parser.add_argument('--out-dir', type=Path, required=True, help='directory for proxies.txt and proxies.json')
    parser.add_argument('--least', type=int, default=LEAST_PROXIES, help='keep previous list if fewer answer')
    parser.add_argument('--per-country', type=int, default=PER_COUNTRY, help='max proxies per country')
    parser.add_argument('--total', type=int, default=MAX_TOTAL, help='max proxies overall')
    parser.add_argument('--max-candidates', type=int, default=MAX_CANDIDATES, help='max upstream proxies to probe')
    parser.add_argument('--batch', type=int, default=BATCH_SIZE, help='proxies per engine invocation')
    parser.add_argument('--budget', type=int, default=BUDGET_SECONDS, help='total probe time budget in seconds')
    parser.add_argument('--telegram', action='store_true', help='also check public Telegram proxies twice (separate budget)')
    args = parser.parse_args(argv)

    try:
        collected = asyncio.run(_collect_lists(collector, args.out_dir if args.telegram else None))
    except Exception as exc:
        print(f'Upstream proxy lists unavailable ({type(exc).__name__}): keeping the previous list.', file=sys.stderr)
        return 2

    unwanted = fresh_servers.left_out.load()
    candidates = [row for row in order_proxy_candidates(collected, limit=args.max_candidates)
                  if not fresh_servers.left_out.wanted_out([row.ip], unwanted)]
    if not candidates:
        print('No eligible upstream proxies found: keeping the previous list.', file=sys.stderr)
        return 2

    try:
        measured, asked, opened, stats = run_proxy_engine(
            args.engine,
            candidates,
            batch_size=args.batch,
            budget=args.budget,
            runner=runner,
            clock=clock,
        )
    except (subprocess.SubprocessError, OSError, ValueError) as exc:
        print(f'Proxy probe failed ({type(exc).__name__}).', file=sys.stderr)
        return 1

    chosen, counts = select_proxies(measured, per_country=args.per_country, total=args.total)
    answered = len(measured)
    summary = build_proxy_summary(chosen, asked=asked, opened=opened, answered=answered, checked_at=now)
    summary.update(stats)
    if len(chosen) < args.least:
        # A rejected batch can still contribute its measurements when the server list updates.
        if stats:
            args.out_dir.mkdir(parents=True, exist_ok=True)
            fresh_servers._atomic_write(args.out_dir / 'proxy-check.json', json.dumps(summary) + '\n')
        print(
            f'Only {len(chosen)} proxies answered with a country (need at least {args.least}): '
            'keeping the previous list.',
            file=sys.stderr,
        )
        return 2

    text = render_proxies(chosen)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    fresh_servers._atomic_write(args.out_dir / 'proxies.txt', text)
    fresh_servers._atomic_write(args.out_dir / 'proxies.json', json.dumps(summary, ensure_ascii=False, indent=2) + '\n')
    spec = importlib.util.spec_from_file_location('fresh_proxy_countries', Path(__file__).with_name('fresh_proxy_countries.py'))
    proxy_countries = sys.modules.get('fresh_proxy_countries')
    if proxy_countries is None:
        proxy_countries = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = proxy_countries
        spec.loader.exec_module(proxy_countries)
    proxy_countries.write_country_proxies(
        chosen,
        args.out_dir,
        checked_at=summary['checked_at'],
        per_country=args.per_country,
        total=args.total,
    )
    print(
        f'asked={asked} opened={opened} answered={answered} '
        f'published={len(chosen)} countries={len(counts)}'
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

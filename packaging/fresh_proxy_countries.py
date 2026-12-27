"""Publish per-country live proxy files (`proxies/<CC>.txt` and `proxies/countries.json`).

    python packaging/fresh_proxy_countries.py --src-dir DIR --out-dir DIR

Keeps only the latest snapshot: stale `<CC>.txt` files from earlier runs are removed while
`proxies/http.txt` and `proxies/socks5.txt` stay untouched.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import datetime
import importlib.util
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _load_sibling(name: str, filename: str):
    existing = sys.modules.get(name)
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(filename))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


fresh_proxies = _load_sibling('fresh_proxies', 'fresh_proxies.py')
fresh_servers = _load_sibling('fresh_servers', 'fresh_servers.py')

SCHEMA = 1
FILE_NAME = 'countries.json'
MAX_FILE_BYTES = 1_000_000
MAX_MS = 60_000
_TIME_RE = re.compile(r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$')
_COUNTRY_TXT_RE = re.compile(r'^([A-Z]{2})\.txt$')


def _valid_stamp(value: str | None) -> str | None:
    if not isinstance(value, str) or _TIME_RE.fullmatch(value) is None:
        return None
    try:
        dt = datetime.datetime.fromisoformat(value[:-1] + '+00:00')
    except ValueError:
        return None
    return value if dt.strftime('%Y-%m-%dT%H:%M:%SZ') == value else None


def _finalize_groups(
    grouped: dict[str, dict[str, dict]],
    *,
    per_country: int,
    total: int,
) -> dict[str, list[dict]]:
    cap_country = max(0, int(per_country))
    cap_total = max(0, int(total))
    result: dict[str, list[dict]] = {}
    remaining = cap_total
    for code in sorted(grouped):
        if remaining <= 0:
            break
        rows = sorted(
            grouped[code].values(),
            key=lambda item: (item['ms'], item['kind'] != 'socks5', item['address']),
        )[:min(cap_country, remaining)]
        if rows:
            result[code] = rows
            remaining -= len(rows)
    return result


def group_proxies_by_country(
    chosen,
    *,
    per_country: int = fresh_proxies.PER_COUNTRY,
    total: int = fresh_proxies.MAX_TOTAL,
) -> dict[str, list[dict]]:
    """Validate, deduplicate and sort `MeasuredProxy` entries fastest-first per country."""
    grouped: dict[str, dict[str, dict]] = defaultdict(dict)
    for row in chosen:
        kind = getattr(row, 'kind', None)
        if not isinstance(kind, str) or kind not in fresh_proxies.PROXY_KINDS:
            continue
        code = fresh_servers.valid_country(getattr(row, 'country', None))
        if code is None:
            continue
        delay = getattr(row, 'delay', None)
        if type(delay) is not int or not (1 <= delay <= MAX_MS):
            continue
        parsed = fresh_proxies.parse_global_proxy(getattr(row, 'address', ''), kind)
        if parsed is None:
            continue
        address = parsed[0]
        prev = grouped[code].get(address)
        if prev is None or delay < prev['ms']:
            grouped[code][address] = {'kind': kind, 'address': address, 'ms': delay}
    return _finalize_groups(grouped, per_country=per_country, total=total)


def build_countries_doc(
    chosen,
    *,
    checked_at: str | None = None,
    per_country: int = fresh_proxies.PER_COUNTRY,
    total: int = fresh_proxies.MAX_TOTAL,
) -> dict:
    """Build the validated `proxies/countries.json` document from verified proxies."""
    stamp = _valid_stamp(checked_at) or datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    countries = group_proxies_by_country(chosen, per_country=per_country, total=total)
    return {
        'schema': SCHEMA,
        'checked_at': stamp,
        'countries': countries,
    }


def sanitize_countries_doc(
    doc,
    *,
    per_country: int = fresh_proxies.PER_COUNTRY,
    total: int = fresh_proxies.MAX_TOTAL,
) -> dict | None:
    """Validate and rebuild a `proxies/countries.json` payload from untrusted input."""
    if not isinstance(doc, dict) or type(doc.get('schema')) is not int or doc['schema'] != SCHEMA:
        return None
    stamp = _valid_stamp(doc.get('checked_at'))
    if stamp is None:
        return None
    raw_countries = doc.get('countries')
    if not isinstance(raw_countries, dict):
        return None
    grouped: dict[str, dict[str, dict]] = defaultdict(dict)
    for raw_code, raw_rows in raw_countries.items():
        code = fresh_servers.valid_country(raw_code)
        if code is None or not isinstance(raw_rows, list):
            continue
        for item in raw_rows:
            if not isinstance(item, dict):
                continue
            kind = item.get('kind')
            ms = item.get('ms')
            addr = item.get('address')
            if not isinstance(kind, str) or kind not in fresh_proxies.PROXY_KINDS:
                continue
            if type(ms) is not int or not (1 <= ms <= MAX_MS):
                continue
            parsed = fresh_proxies.parse_global_proxy(addr, kind)
            if parsed is None:
                continue
            address = parsed[0]
            prev = grouped[code].get(address)
            if prev is None or ms < prev['ms']:
                grouped[code][address] = {'kind': kind, 'address': address, 'ms': ms}
    countries = _finalize_groups(grouped, per_country=per_country, total=total)
    if not countries:
        return None
    return {
        'schema': SCHEMA,
        'checked_at': stamp,
        'countries': countries,
    }


def render_country_proxies(entries: list[dict]) -> str:
    """Render one `kind://ip:port` line per entry."""
    if not entries:
        return ''
    return '\n'.join(f"{item['kind']}://{item['address']}" for item in entries) + '\n'


def _write_sanitized_doc(doc: dict, out_dir: Path) -> int:
    proxies_dir = out_dir / 'proxies'
    proxies_dir.mkdir(parents=True, exist_ok=True)
    countries = doc['countries']
    for code, entries in sorted(countries.items()):
        fresh_servers._atomic_write(proxies_dir / f'{code}.txt', render_country_proxies(entries))
    # Keep only the latest country files; leave http.txt and socks5.txt untouched.
    for path in list(proxies_dir.iterdir()):
        if not path.is_file() or path.is_symlink():
            continue
        match = _COUNTRY_TXT_RE.fullmatch(path.name)
        if match is not None and match.group(1) not in countries:
            path.unlink()
    fresh_servers._atomic_write(
        proxies_dir / FILE_NAME,
        json.dumps(doc, ensure_ascii=False, indent=2) + '\n',
    )
    return len(countries)


def write_country_proxies(
    chosen,
    out_dir: Path,
    *,
    checked_at: str | None = None,
    per_country: int = fresh_proxies.PER_COUNTRY,
    total: int = fresh_proxies.MAX_TOTAL,
) -> dict:
    """Write `proxies/<CC>.txt` and `proxies/countries.json`, dropping stale country files."""
    doc = build_countries_doc(chosen, checked_at=checked_at, per_country=per_country, total=total)
    _write_sanitized_doc(doc, out_dir)
    return doc


def sync_country_proxies(src_dir: Path | None, out_dir: Path) -> int:
    """Copy a sanitized `proxies/countries.json` and per-country TXT files into `out_dir`."""
    if src_dir is None:
        return 0
    path = src_dir / 'proxies' / FILE_NAME
    try:
        if not path.is_file() or path.is_symlink() or path.stat().st_size > MAX_FILE_BYTES:
            return 0
        raw = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, UnicodeError, ValueError, RecursionError):
        return 0
    clean = sanitize_countries_doc(raw)
    if clean is None:
        return 0
    return _write_sanitized_doc(clean, out_dir)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--src-dir', type=Path, required=True, help='directory containing proxies/countries.json')
    parser.add_argument('--out-dir', type=Path, required=True, help='output directory for proxies/<CC>.txt')
    args = parser.parse_args(argv)
    count = sync_country_proxies(args.src_dir, args.out_dir)
    if count == 0:
        print('No valid proxies/countries.json found.', file=sys.stderr)
        return 2
    print(f'countries={count}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

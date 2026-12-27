"""Track 90-day history and 3-hour survival checks for the published `servers` branch.

    python packaging/fresh_history.py --engine BINARY --prev-dir DIR --out-dir DIR

At the start of a workflow run, up to 300 random servers from the previous `fresh.txt`
are asked again through the engine (`--placed`). Only aggregate counts are stored in
`history.json` (at most 90 days, under 200 KB). No data about users is collected.
"""
from __future__ import annotations

import argparse
import datetime
import importlib.util
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from proxy_workbench.unblock.nodes import links  # noqa: E402
from proxy_workbench.unblock.nodes.model import Node, UnblockError  # noqa: E402


def _load_sibling(name: str, filename: str):
    existing = sys.modules.get(name)
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(filename))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


fresh_servers = _load_sibling('fresh_servers', 'fresh_servers.py')

SCHEMA = 1
MAX_DAYS = 90
MAX_BYTES = 195_000
DEFAULT_SAMPLE = 300
DEFAULT_BUDGET = 90
SCHEME_TO_PROTOCOL: dict[str, str] = {
    'vless': 'vless',
    'vmess': 'vmess',
    'trojan': 'trojan',
    'ss': 'ss',
    'hysteria2': 'hysteria2',
    'hy2': 'hysteria2',
    'tuic': 'tuic',
    'wireguard': 'wireguard',
    'wg': 'wireguard',
    'anytls': 'anytls',
}
PROXY_KINDS = ('http', 'socks5')


def parse_utc(value: object) -> datetime.datetime | None:
    """Parse an ISO-8601 timestamp into UTC datetime, or return None."""
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    if text.endswith(('Z', 'z')):
        text = text[:-1] + '+00:00'
    try:
        dt = datetime.datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return dt.astimezone(datetime.timezone.utc)


def format_utc(dt: datetime.datetime) -> str:
    """Format a datetime as UTC YYYY-MM-DDTHH:MM:SSZ."""
    return dt.astimezone(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def count_server_protocols(fresh_text: str) -> dict[str, int]:
    """Count share link lines by normalized protocol kind."""
    if not isinstance(fresh_text, str):
        return {}
    counts: dict[str, int] = {}
    for raw in fresh_text.splitlines():
        line = raw.strip()
        if not line or '://' not in line:
            continue
        scheme = line.split('://', 1)[0].strip().lower()
        proto = SCHEME_TO_PROTOCOL.get(scheme)
        if proto is not None:
            counts[proto] = counts.get(proto, 0) + 1
    return {key: counts[key] for key in sorted(counts) if counts[key] > 0}


def load_previous_servers(fresh_text: str) -> list[Node]:
    """Parse deduplicated supported nodes from a previous `fresh.txt` snapshot."""
    if not isinstance(fresh_text, str):
        return []
    nodes: list[Node] = []
    seen: set[str] = set()
    for raw in fresh_text.splitlines():
        line = raw.strip()
        if not line or '://' not in line:
            continue
        try:
            node = links.parse_link(line)
        except (UnblockError, ValueError):
            continue
        if node.kind not in fresh_servers.KINDS or node.key in seen:
            continue
        seen.add(node.key)
        nodes.append(node)
    return nodes


def sample_previous_servers(
    nodes: list[Node],
    *,
    limit: int = DEFAULT_SAMPLE,
    rng=None,
) -> list[Node]:
    """Select up to `limit` random nodes from `nodes` without replacement."""
    if not nodes or limit <= 0:
        return []
    if len(nodes) <= limit:
        return list(nodes)
    chooser = random.SystemRandom() if rng is None else rng
    return chooser.sample(nodes, limit)


def sanitize_survival(raw: object) -> dict[str, int] | None:
    """Validate survival counts (`tested > 0`, `0 <= alive <= tested`), rejecting booleans."""
    if not isinstance(raw, dict):
        return None
    tested = raw.get('tested')
    alive = raw.get('alive')
    if type(tested) is not int or type(alive) is not int:
        return None
    if tested <= 0 or alive < 0 or alive > tested:
        return None
    out = {'tested': tested, 'alive': alive}
    age_min = raw.get('age_min')
    if type(age_min) is int and 1 <= age_min <= 7 * 24 * 60:
        out['age_min'] = age_min
    return out


def survival_pct(survival: object) -> int | None:
    """Rounded integer percentage (0..100) for a valid survival object, or None."""
    clean = sanitize_survival(survival)
    if clean is None:
        return None
    return round(100 * clean['alive'] / clean['tested'])


def measure_survival(
    engine: Path,
    prev_fresh_text: str,
    *,
    prev_checked_at: str | None = None,
    sample_size: int = DEFAULT_SAMPLE,
    budget: float = DEFAULT_BUDGET,
    runner=subprocess.run,
    clock=time.monotonic,
    rng=None,
    checked_at: str | None = None,
) -> dict | None:
    """Recheck up to `sample_size` random servers from the previous list through the engine."""
    nodes = load_previous_servers(prev_fresh_text)
    sample = sample_previous_servers(nodes, limit=sample_size, rng=rng)
    if not sample:
        return None
    old_budget = os.environ.get('SEEDTOOL_SPEED_BUDGET')
    os.environ['SEEDTOOL_SPEED_BUDGET'] = '0'
    try:
        measured, asked, _ = fresh_servers.run_engine(
            engine,
            sample,
            batch_size=len(sample),
            budget=budget,
            speed_budget=0,
            runner=runner,
            clock=clock,
        )
    finally:
        if old_budget is None:
            os.environ.pop('SEEDTOOL_SPEED_BUDGET', None)
        else:
            os.environ['SEEDTOOL_SPEED_BUDGET'] = old_budget
    if asked <= 0:
        return None
    alive = max(0, min(asked, len(measured)))
    pct = round(100 * alive / asked)
    stamp_dt = parse_utc(checked_at) or datetime.datetime.now(datetime.timezone.utc)
    prev_dt = parse_utc(prev_checked_at)
    return {
        'checked_at': format_utc(stamp_dt),
        'prev_checked_at': format_utc(prev_dt) if prev_dt is not None else None,
        'tested': int(asked),
        'alive': int(alive),
        'pct': int(pct),
    }


def _nonneg_int(value: object) -> int:
    return value if type(value) is int and value >= 0 else 0


def _clean_protocols(raw: object) -> dict[str, int]:
    if not isinstance(raw, dict):
        return {}
    out: dict[str, int] = {}
    for key, val in raw.items():
        if isinstance(key, str) and key in fresh_servers.KINDS and type(val) is int and val > 0:
            out[key] = val
    return {key: out[key] for key in sorted(out)}


def _clean_proxy_kinds(raw: object) -> dict[str, int]:
    if not isinstance(raw, dict):
        return {}
    out: dict[str, int] = {}
    for key, val in raw.items():
        if isinstance(key, str) and key in PROXY_KINDS and type(val) is int and val >= 0:
            out[key] = val
    return {key: out[key] for key in sorted(out)}


def sanitize_row(raw: object) -> dict | None:
    """Validate and strip one history row to the strict allowlisted schema."""
    if not isinstance(raw, dict):
        return None
    dt = parse_utc(raw.get('t'))
    if dt is None:
        return None
    row: dict = {
        't': format_utc(dt),
        'asked': _nonneg_int(raw.get('asked')),
        'opened': _nonneg_int(raw.get('opened')),
        'servers': _nonneg_int(raw.get('servers')),
        'proxies': _nonneg_int(raw.get('proxies')),
        'countries': _nonneg_int(raw.get('countries')),
        'protocols': _clean_protocols(raw.get('protocols')),
    }
    proxy_kinds = _clean_proxy_kinds(raw.get('proxy_kinds'))
    if proxy_kinds:
        row['proxy_kinds'] = proxy_kinds
    survival = sanitize_survival(raw.get('survival'))
    if survival is not None:
        row['survival'] = survival
    return row


def load_history(path: Path | None) -> list[dict]:
    """Load and sanitize history rows from disk; return [] when missing or damaged."""
    if path is None:
        return []
    try:
        raw = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, UnicodeError, ValueError):
        return []
    if not isinstance(raw, dict):
        return []
    items = raw.get('rows')
    if not isinstance(items, list):
        return []
    rows: list[dict] = []
    for item in items:
        clean = sanitize_row(item)
        if clean is not None:
            rows.append(clean)
    return rows


def build_history_row(
    fresh_summary: dict | None,
    proxies_summary: dict | None,
    *,
    protocols: dict[str, int] | None = None,
    proxy_kinds: dict[str, int] | None = None,
    survival: dict | None = None,
) -> dict | None:
    """Build one sanitized history row from the run's summary dicts."""
    srv = fresh_summary if isinstance(fresh_summary, dict) else {}
    prx = proxies_summary if isinstance(proxies_summary, dict) else {}

    stamps = [dt for dt in (parse_utc(srv.get('checked_at')), parse_utc(prx.get('checked_at'))) if dt is not None]
    if not stamps:
        return None
    stamp = format_utc(max(stamps))

    raw_countries = srv.get('countries')
    country_count = 0
    if isinstance(raw_countries, dict):
        for key, val in raw_countries.items():
            if fresh_servers.valid_country(key) is not None and type(val) is int and val > 0:
                country_count += 1

    proto_source = protocols if isinstance(protocols, dict) else srv.get('protocols')
    kind_source = proxy_kinds if isinstance(proxy_kinds, dict) else prx.get('kinds')
    surv_source = survival if survival is not None else srv.get('survival')

    return sanitize_row({
        't': stamp,
        'asked': _nonneg_int(srv.get('asked')),
        'opened': _nonneg_int(srv.get('opened')),
        'servers': _nonneg_int(srv.get('published')),
        'proxies': _nonneg_int(prx.get('published')),
        'countries': country_count,
        'protocols': proto_source,
        'proxy_kinds': kind_source,
        'survival': surv_source,
    })


def format_history(doc_or_rows: dict | list[dict]) -> str:
    """Serialize history compactly with one row per line."""
    rows = doc_or_rows.get('rows', []) if isinstance(doc_or_rows, dict) else doc_or_rows
    if not rows:
        return f'{{"schema":{SCHEMA},"rows":[]}}\n'
    lines = [json.dumps(row, ensure_ascii=False, separators=(',', ':')) for row in rows]
    return f'{{"schema":{SCHEMA},"rows":[\n' + ',\n'.join(lines) + '\n]}\n'


def merge_history(
    previous_rows: list[dict],
    new_row: dict | None,
    *,
    max_days: int = MAX_DAYS,
    max_bytes: int = MAX_BYTES,
) -> dict:
    """Merge a new row into previous rows, keeping at most `max_days` and `max_bytes`."""
    by_time: dict[str, dict] = {}
    items = list(previous_rows or [])
    if new_row is not None:
        items.append(new_row)
    for item in items:
        clean = sanitize_row(item)
        if clean is None:
            continue
        prev = by_time.get(clean['t'])
        if prev is not None and 'survival' in prev and 'survival' not in clean:
            clean['survival'] = prev['survival']
        by_time[clean['t']] = clean

    rows = sorted(by_time.values(), key=lambda r: parse_utc(r['t']))
    if rows:
        latest = parse_utc(rows[-1]['t'])
        cutoff = latest - datetime.timedelta(days=max(0, max_days))
        rows = [row for row in rows if parse_utc(row['t']) >= cutoff]

    while len(rows) > 1 and len(format_history(rows).encode('utf-8')) > max_bytes:
        rows.pop(0)

    return {'schema': SCHEMA, 'rows': rows}


def _read_prev_checked_at(prev_dir: Path) -> str | None:
    try:
        data = json.loads((prev_dir / 'fresh.json').read_text(encoding='utf-8'))
    except (OSError, UnicodeError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    dt = parse_utc(data.get('checked_at'))
    return format_utc(dt) if dt is not None else None


def main(
    argv=None,
    *,
    runner=subprocess.run,
    clock=time.monotonic,
    rng=None,
    now: str | None = None,
) -> int:
    """Run the startup survival check against `prev-dir/fresh.txt`; never fail the workflow."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--engine', type=Path, required=True, help='path to engine binary supporting --placed')
    parser.add_argument('--prev-dir', type=Path, required=True, help='directory with previous fresh.txt')
    parser.add_argument('--out-dir', type=Path, required=True, help='directory for survival.json')
    parser.add_argument('--sample', type=int, default=DEFAULT_SAMPLE, help='max random servers to recheck')
    parser.add_argument('--budget', type=int, default=DEFAULT_BUDGET, help='probe time budget in seconds')
    args = parser.parse_args(argv)

    prev_path = args.prev_dir / 'fresh.txt'
    try:
        prev_text = prev_path.read_text(encoding='utf-8')
    except (OSError, UnicodeError):
        return 0
    if not prev_text.strip():
        return 0

    prev_checked_at = _read_prev_checked_at(args.prev_dir)
    try:
        result = measure_survival(
            args.engine,
            prev_text,
            prev_checked_at=prev_checked_at,
            sample_size=args.sample,
            budget=args.budget,
            runner=runner,
            clock=clock,
            rng=rng,
            checked_at=now,
        )
    except (subprocess.SubprocessError, OSError, ValueError) as exc:
        print(f'Survival check skipped ({type(exc).__name__}).', file=sys.stderr)
        return 0

    if result is None:
        return 0

    prev_dt = parse_utc(result.get('prev_checked_at'))
    curr_dt = parse_utc(result.get('checked_at'))
    if prev_dt is not None and curr_dt is not None:
        delta_min = int(round((curr_dt - prev_dt).total_seconds() / 60))
        if 1 <= delta_min <= 7 * 24 * 60:
            result['age_min'] = delta_min

    args.out_dir.mkdir(parents=True, exist_ok=True)
    fresh_servers._atomic_write(
        args.out_dir / 'survival.json',
        json.dumps(result, ensure_ascii=False, indent=2) + '\n',
    )
    print(f"tested={result['tested']} alive={result['alive']} pct={result['pct']}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

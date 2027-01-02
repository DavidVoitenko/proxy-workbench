"""Measure the GitHub proxy lists used by the project and keep only the latest snapshot.

    python packaging/fresh_proxy_lists.py --engine BINARY --out-dir DIR [--prev-dir DIR]

Runs the existing engine binary (`--proxies` flag) once per repository from the project's
default source catalogue (`proxy_workbench/source-catalog.json`). Stores neutral counts,
content fingerprints and UTC dates in `proxy-lists.json` — no human ratings, no raw proxy addresses,
and no multi-day history.
"""
from __future__ import annotations

import argparse
import asyncio
from collections import defaultdict
import datetime
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from urllib.parse import quote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from proxy_workbench.proxies.sources import catalog as source_catalog  # noqa: E402
from proxy_workbench.proxies.sources.abandoned import (  # noqa: E402
    _parse_day, content_fingerprint, extract_github_repo, valid_repo as _valid_repo,
)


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
FILE_NAME = 'proxy-lists.json'
MAX_FILE_BYTES = 512_000
MAX_LISTS = 200
MAX_LISTED = 1_000_000
MAX_CHECKED = 10_000
DEFAULT_SAMPLE = 80
DEFAULT_BUDGET = 420.0
DEFAULT_MAX_AGE_DAYS = 7
_MIN_REPO_BUDGET = 10.0

_TIME_RE = re.compile(r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$')
_TOTALS_RE = re.compile(r'tested=([0-9]{1,8}) forged=([0-9]{1,8})')


def _parse_utc(value) -> datetime.datetime | None:
    if not isinstance(value, str) or _TIME_RE.fullmatch(value) is None:
        return None
    try:
        dt = datetime.datetime.fromisoformat(value[:-1] + '+00:00')
    except ValueError:
        return None
    if dt.strftime('%Y-%m-%dT%H:%M:%SZ') != value:
        return None
    return dt.replace(tzinfo=datetime.timezone.utc)


def _format_utc(dt: datetime.datetime) -> str:
    return dt.astimezone(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def _is_int(value, *, low: int, high: int) -> bool:
    return type(value) is int and low <= value <= high


def github_proxy_sources(catalog_doc: dict | None = None) -> list[tuple[str, list[dict]]]:
    """Group the project's default GitHub proxy sources by canonical `owner/repo`."""
    doc = source_catalog.load_bundled() if catalog_doc is None else catalog_doc
    by_id = {item['id']: item for item in doc.get('sources', ()) if isinstance(item, dict) and 'id' in item}
    grouped: dict[str, tuple[str, list[dict]]] = {}
    order: list[str] = []
    for source_id in source_catalog.default_members(doc):
        if source_id == source_catalog.FRESH_PROXIES_ID:
            continue
        item = by_id.get(source_id)
        if item is None:
            continue
        protocols = {str(p).lower() for p in (item.get('protocols') or ()) if p}
        if protocols and protocols <= {'socks4'}:
            continue
        repo = extract_github_repo(item)
        if repo is None:
            continue
        key = repo.lower()
        if key not in grouped:
            grouped[key] = (repo, [item])
            order.append(key)
        else:
            grouped[key][1].append(item)
    return [grouped[key] for key in order]


def allowed_github_repos(catalog_doc: dict | None = None) -> set[str]:
    """Canonical `owner/repo` names allowed from the project's default catalogue."""
    return {repo for repo, _ in github_proxy_sources(catalog_doc)}


async def collect_repo_candidates(
    repo_sources: list[tuple[str, list[dict]]],
    *,
    timeout: float = 120.0,
    collector=None,
) -> dict[str, list]:
    """Collect and deduplicate global IPv4 proxy candidates grouped by repository."""
    if collector is not None:
        raw_map = await collector()
        result: dict[str, list] = {}
        unwanted = fresh_servers.left_out.load()
        for repo, items in raw_map.items():
            clean_repo = _valid_repo(repo)
            if clean_repo is None:
                continue
            filtered = [
                row for row in fresh_proxies.order_proxy_candidates(items, limit=fresh_proxies.MAX_CANDIDATES)
                if not fresh_servers.left_out.wanted_out([row.ip], unwanted)
            ]
            if filtered:
                result[clean_repo] = filtered
        return result

    all_sources: list[dict] = []
    source_to_repo: dict[str, str] = {}
    for repo, sources in repo_sources:
        clean_repo = _valid_repo(repo)
        if clean_repo is None:
            continue
        for src in sources:
            sid = src.get('id')
            if isinstance(sid, str) and sid:
                source_to_repo[sid] = clean_repo
                all_sources.append(src)
    if not all_sources:
        return {}

    from proxy_workbench.proxies.checks import engine as proxytool

    by_repo_raw: dict[str, dict[str, dict]] = defaultdict(dict)
    with tempfile.TemporaryDirectory(prefix='fresh-proxy-lists-') as tmp:
        db = proxytool.open_db(Path(tmp) / 'proxies.sqlite3')
        try:
            async with asyncio.timeout(timeout):
                await proxytool.collect(
                    db,
                    all_sources,
                    [],
                    timeout=20,
                    max_source_bytes=2 * 1024 * 1024,
                    max_source_candidates=50_000,
                    quiet=True,
                    allow_private_sources=False,
                    allow_private_endpoints=False,
                )
        except TimeoutError:
            pass  # Measure whatever repositories finished before the budget ended.
        try:
            for proxy_url, source_id in db.execute('SELECT proxy, source FROM candidate_seen'):
                repo = source_to_repo.get(source_id)
                if repo is None:
                    continue
                parsed = fresh_proxies.parse_global_proxy(proxy_url)
                if parsed is None:
                    continue
                address, ip_str, port, kind = parsed
                entry = by_repo_raw[repo].get(address)
                if entry is None:
                    entry = {'ip': ip_str, 'port': port, 'kinds': [], 'sources': set()}
                    by_repo_raw[repo][address] = entry
                if kind in fresh_proxies.PROXY_KINDS and kind not in entry['kinds']:
                    entry['kinds'].append(kind)
                entry['sources'].add(source_id)
        finally:
            db.close()

    unwanted = fresh_servers.left_out.load()
    result: dict[str, list] = {}
    for repo, entries in by_repo_raw.items():
        candidates = [
            fresh_proxies.ProxyCandidate(
                address=address,
                ip=info['ip'],
                port=info['port'],
                kinds=tuple(info['kinds']),
                witnesses=max(1, len(info['sources'])),
            )
            for address, info in entries.items()
        ]
        ordered = [
            row for row in fresh_proxies.order_proxy_candidates(candidates, limit=fresh_proxies.MAX_CANDIDATES)
            if not fresh_servers.left_out.wanted_out([row.ip], unwanted)
        ]
        if ordered:
            result[repo] = ordered
    return result


def measure_repo_lists(
    engine: Path,
    by_repo: dict[str, list],
    *,
    sample: int = DEFAULT_SAMPLE,
    budget: float = DEFAULT_BUDGET,
    runner=subprocess.run,
    clock=time.monotonic,
    checked_at: str | None = None,
) -> list[dict]:
    """Probe each repository independently using `engine --proxies` and record neutral counts."""
    if type(sample) is not int or sample < 1:
        raise ValueError('sample must be a positive integer')
    stamp = checked_at or _format_utc(datetime.datetime.now(datetime.timezone.utc))
    if _parse_utc(stamp) is None:
        raise ValueError('checked_at must be YYYY-MM-DDTHH:MM:SSZ')
    deadline = clock() + max(0.0, float(budget))
    rows: list[dict] = []
    for repo, candidates in by_repo.items():
        clean_repo = _valid_repo(repo)
        if clean_repo is None or not candidates:
            continue
        remaining = deadline - clock()
        if remaining < _MIN_REPO_BUDGET:
            break
        batch = list(candidates[:sample])
        payload = json.dumps([
            {'address': row.address, **({'kinds': list(row.kinds)} if row.kinds else {})}
            for row in batch
        ])
        timeout = max(_MIN_REPO_BUDGET, min(180.0, remaining))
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
            continue
        try:
            _, alive = fresh_proxies._parse_proxy_rows(answer.stdout, batch)
        except (ValueError, TypeError):
            continue
        totals = _TOTALS_RE.fullmatch((getattr(answer, 'stderr', '') or '').strip())
        if totals is None:
            continue
        tested = int(totals.group(1))
        forged = int(totals.group(2))
        if not (0 <= tested <= len(batch) and 0 <= alive and 0 <= forged and alive + forged <= tested):
            continue
        if tested == 0:
            continue
        listed = min(len(candidates), MAX_LISTED)
        addresses = '\n'.join(sorted({row.address for row in candidates}))
        fingerprint = hashlib.sha256(addresses.encode('utf-8')).hexdigest()
        rows.append({
            'repo': clean_repo,
            'listed': listed,
            'checked': tested,
            'alive': alive,
            'forged': forged,
            'checked_at': stamp,
            'fingerprint': fingerprint,
            'last_changed': stamp[:10],
        })
        if len(rows) >= MAX_LISTS:
            break
    rows.sort(key=lambda item: (-item['alive'], item['forged'], item['repo'].lower()))
    return rows


_ENTRY_DAY = re.compile(r'<entry>.*?<updated>([0-9]{4}-[0-9]{2}-[0-9]{2})T', re.S)
_DATES_BUDGET = 40.0


class _SameSite(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith('https://github.com/'):
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _read_feed(url):
    request = urllib.request.Request(url, headers={'User-Agent': 'proxy-workbench'})
    with urllib.request.build_opener(_SameSite).open(request, timeout=10) as answer:
        return answer.read(200_000).decode('utf-8', 'replace')


def commit_day(sources, *, read=_read_feed) -> str | None:
    """The day of the last commit to the files of one repository, from its public feeds.

    A first look at a list knows nothing about the days before it, but the repository does. Without an answer for
    every file there is no day: a list that did change would be called still.
    """
    days = []
    for source in sources:
        for url in source.get('data_urls') or ():
            parsed = urlsplit(url)
            parts = [part for part in parsed.path.split('/') if part]
            if parsed.netloc.lower() != 'raw.githubusercontent.com' or len(parts) < 4 or parts[0] == 'wiki':
                return None
            owner, name, *rest = parts
            if rest[:2] == ['refs', 'heads']:
                rest = rest[2:]
            try:
                found = _ENTRY_DAY.search(read(f'https://github.com/{owner}/{name}/commits/{quote("/".join(rest))}.atom'))
            except (OSError, ValueError):
                return None
            if not found or _parse_day(found[1]) is None:
                return None
            days.append(found[1])
    return max(days, default=None)


def date_rows(rows, repo_sources, *, clock=time.monotonic, read=_read_feed):
    """Put the day of the last commit into the rows that were just measured, as far as the time allows."""
    sources = {repo.lower(): items for repo, items in repo_sources}
    deadline = clock() + _DATES_BUDGET
    for row in rows:
        if clock() >= deadline:
            break
        day = commit_day(sources.get(row['repo'].lower(), ()), read=read)
        if day is not None:
            row['last_changed'] = min(day, row['last_changed'])
    return rows


def _sanitize_row(raw, *, allowed_map: dict[str, str] | None, max_dt: datetime.datetime | None) -> dict | None:
    if not isinstance(raw, dict):
        return None
    repo = _valid_repo(raw.get('repo'))
    if repo is None:
        return None
    if allowed_map is not None:
        canonical = allowed_map.get(repo.lower())
        if canonical is None:
            return None
        repo = canonical
    listed = raw.get('listed')
    checked = raw.get('checked')
    alive = raw.get('alive')
    forged = raw.get('forged')
    stamp = raw.get('checked_at')
    dt = _parse_utc(stamp)
    if dt is None:
        return None
    if max_dt is not None and dt > max_dt + datetime.timedelta(minutes=5):
        return None
    if not (_is_int(listed, low=0, high=MAX_LISTED)
            and _is_int(checked, low=0, high=MAX_CHECKED)
            and _is_int(alive, low=0, high=checked)
            and _is_int(forged, low=0, high=checked)
            and alive + forged <= checked):
        return None
    row = {
        'repo': repo,
        'listed': listed,
        'checked': checked,
        'alive': alive,
        'forged': forged,
        'checked_at': stamp,
    }
    if 'fingerprint' in raw:
        fingerprint = content_fingerprint(body_sha256=raw['fingerprint'])
        if fingerprint is None:
            return None
        row['fingerprint'] = fingerprint
    if 'last_changed' in raw:
        day = _parse_day(raw['last_changed'])
        if day is None or (max_dt is not None and (day - max_dt.date()).days > 1):
            return None
        row['last_changed'] = day.isoformat()
    return row


def _normalize_now(now) -> datetime.datetime | None:
    if now is None:
        return None
    if isinstance(now, datetime.datetime):
        if now.tzinfo is None:
            return now.replace(tzinfo=datetime.timezone.utc)
        return now.astimezone(datetime.timezone.utc)
    if isinstance(now, str):
        return _parse_utc(now)
    return None


def sanitize_proxy_lists(
    doc,
    *,
    allowed_repos: set[str] | frozenset[str] | None = None,
    now: datetime.datetime | str | None = None,
) -> dict | None:
    """Validate and rebuild a `proxy-lists.json` payload with neutral numbers only."""
    if not isinstance(doc, dict) or type(doc.get('schema')) is not int or doc['schema'] != SCHEMA:
        return None
    raw_checked = doc.get('checked_at')
    doc_dt = _parse_utc(raw_checked)
    if doc_dt is None:
        return None
    now_dt = _normalize_now(now)
    if now_dt is not None and doc_dt > now_dt + datetime.timedelta(minutes=5):
        return None
    raw_lists = doc.get('lists')
    if not isinstance(raw_lists, list) or len(raw_lists) > MAX_LISTS:
        return None
    allowed_map = (
        {r.lower(): r for r in allowed_repos if _valid_repo(r) is not None}
        if allowed_repos is not None else None
    )
    by_key: dict[str, dict] = {}
    for item in raw_lists:
        clean = _sanitize_row(item, allowed_map=allowed_map, max_dt=now_dt)
        if clean is None:
            continue
        key = clean['repo'].lower()
        prev = by_key.get(key)
        if prev is None or clean['checked_at'] > prev['checked_at']:
            by_key[key] = clean
    lists = sorted(by_key.values(), key=lambda row: (-row['alive'], row['forged'], row['repo'].lower()))
    if not lists:
        return None
    return {
        'schema': SCHEMA,
        'checked_at': raw_checked,
        'lists': lists,
    }


def merge_proxy_lists(
    new_doc: dict | None,
    prev_doc: dict | None,
    *,
    allowed_repos: set[str] | frozenset[str] | None = None,
    now: datetime.datetime | str | None = None,
    max_age_days: int = DEFAULT_MAX_AGE_DAYS,
) -> dict | None:
    """Merge newly measured rows with recent previous rows without keeping history."""
    clean_new = sanitize_proxy_lists(new_doc, allowed_repos=allowed_repos, now=now) if new_doc is not None else None
    clean_prev = sanitize_proxy_lists(prev_doc, allowed_repos=allowed_repos, now=now) if prev_doc is not None else None
    if clean_new is None and clean_prev is None:
        return None
    ref_dt = _normalize_now(now)
    if ref_dt is None:
        stamps = [_parse_utc(d['checked_at']) for d in (clean_new, clean_prev) if d is not None]
        stamps = [dt for dt in stamps if dt is not None]
        ref_dt = max(stamps) if stamps else datetime.datetime.now(datetime.timezone.utc)
    cutoff = ref_dt - datetime.timedelta(days=max(0, int(max_age_days)))

    previous = {row['repo'].lower(): row for row in clean_prev['lists']} if clean_prev else {}
    # Expire unmeasured rows, but a newly confirmed fingerprint can carry an older change date.
    merged = {key: row for key, row in previous.items() if _parse_utc(row['checked_at']) >= cutoff}
    if clean_new is not None:
        for row in clean_new['lists']:
            key = row['repo'].lower()
            prev = previous.get(key, {})
            if row.get('fingerprint'):
                row.setdefault('last_changed', row['checked_at'][:10])
                if row['fingerprint'] == prev.get('fingerprint') and prev.get('last_changed'):
                    row['last_changed'] = min(row['last_changed'], prev['last_changed'])
            merged[key] = row
    if not merged:
        return None

    ordered = sorted(merged.values(), key=lambda row: (-row['alive'], row['forged'], row['repo'].lower()))
    latest_stamp = max(row['checked_at'] for row in ordered)
    return {
        'schema': SCHEMA,
        'checked_at': clean_new['checked_at'] if clean_new is not None else latest_stamp,
        'lists': ordered[:MAX_LISTS],
    }


def _read_bounded_json(path: Path) -> dict | None:
    try:
        if not path.is_file() or path.is_symlink() or path.stat().st_size > MAX_FILE_BYTES:
            return None
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, UnicodeError, ValueError, RecursionError):
        return None
    return data if isinstance(data, dict) else None


def sync_proxy_lists(
    new_dir: Path | None,
    prev_dir: Path | None,
    out_dir: Path,
    *,
    allowed_repos: set[str] | frozenset[str] | None = None,
    now: datetime.datetime | str | None = None,
) -> bool:
    """Merge `proxy-lists.json` from new and previous dirs and atomically write into `out_dir`."""
    new_doc = _read_bounded_json(new_dir / FILE_NAME) if new_dir is not None else None
    prev_doc = _read_bounded_json(prev_dir / FILE_NAME) if prev_dir is not None else None
    if new_doc is None and prev_doc is None:
        return False
    allowed = allowed_github_repos() if allowed_repos is None else allowed_repos
    merged = merge_proxy_lists(new_doc, prev_doc, allowed_repos=allowed, now=now)
    if merged is None:
        return False
    out_dir.mkdir(parents=True, exist_ok=True)
    fresh_servers._atomic_write(out_dir / FILE_NAME, json.dumps(merged, ensure_ascii=False, indent=2) + '\n')
    return True


def main(
    argv=None,
    *,
    collector=None,
    runner=subprocess.run,
    clock=time.monotonic,
    now: str | None = None,
    read=_read_feed,
) -> int:
    """Entry point. Returns 0 on write, 2 when no lists answered, 1 on hard failure."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--engine', type=Path, required=True, help='path to engine binary supporting --proxies')
    parser.add_argument('--out-dir', type=Path, required=True, help='directory for proxy-lists.json')
    parser.add_argument('--prev-dir', type=Path, default=None, help='optional previous snapshot directory')
    parser.add_argument('--sample', type=int, default=DEFAULT_SAMPLE, help='max candidates checked per repo')
    parser.add_argument('--budget', type=float, default=DEFAULT_BUDGET, help='total time budget in seconds')
    parser.add_argument('--least', type=int, default=1, help='minimum measured repos required to publish')
    args = parser.parse_args(argv)

    if args.sample < 1 or args.least < 1:
        print('Invalid --sample or --least value.', file=sys.stderr)
        return 1

    repo_sources = github_proxy_sources()
    allowed = {repo for repo, _ in repo_sources}
    try:
        by_repo = asyncio.run(collect_repo_candidates(repo_sources, collector=collector))
    except Exception as exc:
        print(f'GitHub proxy lists unavailable ({type(exc).__name__}).', file=sys.stderr)
        return 2
    if not by_repo:
        print('No eligible GitHub proxy candidates found.', file=sys.stderr)
        return 2

    stamp = now or _format_utc(datetime.datetime.now(datetime.timezone.utc))
    try:
        rows = measure_repo_lists(
            args.engine,
            by_repo,
            sample=args.sample,
            budget=args.budget,
            runner=runner,
            clock=clock,
            checked_at=stamp,
        )
    except (subprocess.SubprocessError, OSError, ValueError) as exc:
        print(f'GitHub proxy list probe failed ({type(exc).__name__}).', file=sys.stderr)
        return 1

    if len(rows) < args.least:
        print(f'Only {len(rows)} GitHub lists produced verified counts (need {args.least}).', file=sys.stderr)
        return 2

    date_rows(rows, repo_sources, clock=clock, read=read)
    new_doc = {'schema': SCHEMA, 'checked_at': stamp, 'lists': rows}
    prev_doc = _read_bounded_json(args.prev_dir / FILE_NAME) if args.prev_dir is not None else None
    merged = merge_proxy_lists(new_doc, prev_doc, allowed_repos=allowed, now=stamp)
    if merged is None:
        return 2

    args.out_dir.mkdir(parents=True, exist_ok=True)
    fresh_servers._atomic_write(args.out_dir / FILE_NAME, json.dumps(merged, ensure_ascii=False, indent=2) + '\n')
    print(f'lists={len(merged["lists"])} measured={len(rows)}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

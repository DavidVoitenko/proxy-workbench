"""Discover candidate open proxy lists and save them as proposals only.

Proposed lists are never enabled automatically and ``sources.json`` is never
modified. Every candidate records its source URL, detected license (or
``unknown``), sampled alive count and forgery count so the owner can decide.
"""
from __future__ import annotations

import argparse
import asyncio
import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat
import sys
import time
from urllib.parse import urlsplit

import httpx

from proxy_workbench.base import maintenance, paths, route_policy
from proxy_workbench.base.held import BRIEF, patiently
from proxy_workbench.base.i18n import tr
from . import catalog, http as source_http
from .collection_inputs import _local_address, _local_normalizer, load_local_denylist
from .polite import MAX_ROBOTS_BYTES, PolitePolicy

PROPOSALS_FILE = 'source-proposals.json'
MAX_PROPOSALS = 200
MAX_PROPOSALS_BYTES = 2 * 1024 * 1024
MAX_RAW_CANDIDATES = 50_000
MAX_SAMPLE_SIZE = 50
DEFAULT_SAMPLE_SIZE = 30
DEFAULT_MAX_BYTES = 2 * 1024 * 1024

_LICENSE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ('MIT', re.compile(r'\bMIT\s+License\b|\bSPDX-License-Identifier:\s*MIT\b', re.IGNORECASE)),
    ('Apache-2.0', re.compile(r'\bApache\s+License(?:\s+Version\s+2\.0)?\b|\bApache-2\.0\b', re.IGNORECASE)),
    ('BSD-3-Clause', re.compile(r'\bBSD-3-Clause\b|\b3-Clause\s+BSD\b', re.IGNORECASE)),
    ('BSD-2-Clause', re.compile(r'\bBSD-2-Clause\b|\b2-Clause\s+BSD\b', re.IGNORECASE)),
    ('CC0-1.0', re.compile(r'\bCC0[\s-]1\.0\b|\bCreative\s+Commons\s+Zero\b', re.IGNORECASE)),
    ('ISC', re.compile(r'\bISC\s+License\b|\bSPDX-License-Identifier:\s*ISC\b', re.IGNORECASE)),
    ('MPL-2.0', re.compile(r'\bMozilla\s+Public\s+License\b|\bMPL-2\.0\b', re.IGNORECASE)),
    ('GPL-3.0', re.compile(r'\bGNU\s+General\s+Public\s+License\b(?:\s+Version)?\s+3(?:\.0)?\b|\bGPL-3\.0\b', re.IGNORECASE)),
    ('LGPL-3.0', re.compile(r'\bLGPL-3\.0\b|\bLesser\s+General\s+Public\s+License\b', re.IGNORECASE)),
    ('Unlicense', re.compile(r'\bThe\s+Unlicense\b|\bUnlicense\b', re.IGNORECASE)),
)
_KNOWN_SPDX = frozenset(name for name, _ in _LICENSE_PATTERNS)


def detect_license(text_or_meta) -> str:
    """Return a known SPDX license id from explicit metadata or header text, else ``'unknown'``."""
    if isinstance(text_or_meta, dict):
        meta = str(text_or_meta.get('license') or '').strip()
        if meta in _KNOWN_SPDX:
            return meta
        for spdx, pattern in _LICENSE_PATTERNS:
            if pattern.search(meta):
                return spdx
        text_or_meta = str(text_or_meta.get('text') or text_or_meta.get('header') or '')
    text = str(text_or_meta or '')[:8192]
    for spdx, pattern in _LICENSE_PATTERNS:
        if pattern.search(text):
            return spdx
    return 'unknown'


def _proposal_id(url: str) -> str:
    return 'prop-' + hashlib.sha256(url.encode('utf-8')).hexdigest()[:12]


def known_catalog_urls() -> set[str]:
    """URLs already present in the bundled source catalog."""
    urls: set[str] = set()
    try:
        loaded = catalog.load_bundled()
    except Exception:
        return urls
    sources = loaded.get('sources') if isinstance(loaded, dict) else ()
    for item in sources if isinstance(sources, (list, tuple)) else ():
        if not isinstance(item, dict):
            continue
        for field in ('data_urls', 'fallback_urls'):
            urls.update(item.get(field) or ())
    return urls


def _proposals_path(data: Path | str) -> Path:
    return Path(data) / PROPOSALS_FILE


@contextlib.contextmanager
def _edit_proposals(data):
    # Read again under the lock after sampling. Decisions may have changed.
    with maintenance.exclusive_lock(_proposals_path(data).with_suffix('.lock')):
        items = _load_proposals(data)
        yield items
        _save_proposals(data, items)


def _load_proposals(data: Path | str) -> list[dict]:
    path = _proposals_path(data)
    try:
        info = path.lstat()
    except FileNotFoundError:
        return []
    if not paths.regular_file(info):
        raise ValueError('proposals_symlink')
    if info.st_size > MAX_PROPOSALS_BYTES:
        raise ValueError('proposals_too_large')
    flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0)
    try:
        with os.fdopen(os.open(path, flags), 'rb') as stream:
            opened = os.fstat(stream.fileno())
            if not paths.regular_file(opened):
                raise ValueError('proposals_symlink')
            if opened.st_size > MAX_PROPOSALS_BYTES:
                raise ValueError('proposals_too_large')
            raw = stream.read(MAX_PROPOSALS_BYTES + 1)
    except OSError:
        raise ValueError('proposals_symlink') from None
    if len(raw) > MAX_PROPOSALS_BYTES:
        raise ValueError('proposals_too_large')
    try:
        doc = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
    except (UnicodeError, ValueError, RecursionError):
        raise ValueError('proposals_corrupt') from None
    items = doc.get('proposals') if isinstance(doc, dict) else None
    if not isinstance(items, list):
        raise ValueError('proposals_corrupt')
    return [dict(item) for item in items if isinstance(item, dict) and isinstance(item.get('url'), str)]


def _save_proposals(data: Path | str, items: list[dict]) -> None:
    path = _proposals_path(data)
    path.parent.mkdir(parents=True, exist_ok=True)
    bounded = items[-MAX_PROPOSALS:]
    raw = json.dumps({'schema_version': 1, 'proposals': bounded}, ensure_ascii=False, indent=2).encode('utf-8')
    if len(raw) > MAX_PROPOSALS_BYTES:
        raise ValueError('proposals_too_large')
    stage = path.with_name(f'.{path.name}.{secrets.token_hex(6)}')
    try:
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0)
        descriptor = os.open(stage, flags, 0o600)
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(raw)
        patiently(lambda: os.replace(stage, path), BRIEF)
    except OSError:
        with contextlib.suppress(OSError):
            stage.unlink()
        raise


def _parse_proxy_lines(body: bytes, *, allow_private_endpoints: bool) -> list[str]:
    normalizer = _local_normalizer(allow_private_endpoints, cache_canonical=False)
    seen: dict[str, None] = {}
    count = 0
    for raw_line in body.splitlines():
        if len(raw_line) > source_http.DEFAULT_SOURCE_MAX_LINE_BYTES:
            continue
        try:
            text = raw_line.decode('utf-8-sig' if count == 0 else 'utf-8', errors='strict')
        except UnicodeError:
            continue
        value = _local_address(text)
        if not value:
            continue
        count += 1
        if count > MAX_RAW_CANDIDATES:
            break
        proxy = normalizer(value)
        if proxy and proxy not in seen:
            seen[proxy] = None
    return list(seen)


def _deterministic_sample(proxies: list[str], sample_size: int) -> list[str]:
    limit = max(0, min(int(sample_size), MAX_SAMPLE_SIZE))
    if not limit or not proxies:
        return []
    ranked = sorted(proxies, key=lambda p: hashlib.sha256(p.encode('utf-8')).hexdigest())
    return ranked[:limit]


async def _fetch_text(client: httpx.AsyncClient, url: str, *, max_bytes: int,
                      allow_private_sources: bool) -> tuple[int, dict[str, str], bytes]:
    async with asyncio.timeout(20), source_http._source_stream(client, url, allow_private_sources) as resp:
        body = b''
        if 200 <= resp.status_code < 300:
            body = await source_http._read_bounded_body(resp, {'used': 0}, max_bytes)
        return resp.status_code, dict(resp.headers), body


async def _default_probe(proxy: str) -> dict:
    from proxy_workbench.proxies.checks import engine
    parsed = engine.parser().parse_args(['test', '--url', 'https://example.com/'])
    parsed.data = None
    parsed.timeout = 8.0
    parsed.attempts = 1
    parsed.check_certificates = True
    cfg = engine.target_config(parsed)
    rate = engine._CheckRun(10.0, cfg, min_success=1.0)
    rate.check_certificates_allowed = True
    rate.cert_forgery_warn_only = False
    row = await engine.check_proxy(proxy, cfg, rate)
    forged = (
        row.get('error') == 'TLS_CERT_FORGED'
        or row.get('cert_check') == 'forged'
        or row.get('cert_warning') == 'TLS_CERT_FORGED'
        or 'TLS_CERT_FORGED' in (row.get('warnings') or ())
    )
    alive = bool(row.get('is_working')) and not forged
    return {'alive': alive, 'forged': forged}


async def discover_candidates(
    data: Path | str,
    candidates,
    *,
    sample_size: int = DEFAULT_SAMPLE_SIZE,
    probe=None,
    polite: PolitePolicy | None = None,
    allow_private_sources: bool = False,
    allow_private_endpoints: bool = False,
    max_bytes: int = DEFAULT_MAX_BYTES,
    known_urls: set[str] | None = None,
) -> list[dict]:
    """Fetch, sample and propose new open proxy lists without enabling any source."""
    if not 1 <= max_bytes <= source_http.MAX_SOURCE_BYTES:
        raise ValueError('max_bytes out of range')
    existing = _load_proposals(data)
    existing_urls = {item['url'] for item in existing}
    catalog_urls = known_catalog_urls() if known_urls is None else set(known_urls)
    skip_urls = existing_urls | catalog_urls
    denylist = load_local_denylist(data)
    if denylist.error:
        raise ValueError('denylist_unreadable')
    policy = polite if polite is not None else PolitePolicy()
    probe_fn = probe or _default_probe
    created: list[dict] = []

    async with httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=20.0) as client:
        async def fetch_robots(robots_url: str):
            return await _fetch_text(
                client, robots_url, max_bytes=MAX_ROBOTS_BYTES,
                allow_private_sources=allow_private_sources,
            )

        for raw in candidates:
            entry = {'url': raw} if isinstance(raw, str) else dict(raw)
            url = str(entry.get('url') or '').strip()
            if not url or url in skip_urls:
                continue
            try:
                async with asyncio.timeout(20):
                    await source_http._validate_source_destination(url, allow_private=allow_private_sources)
            except (source_http.SourceFetchError, TimeoutError):
                continue
            try:
                async with policy.request(url, fetch_robots=fetch_robots):
                    status, headers, body = await _fetch_text(
                        client, url, max_bytes=max_bytes,
                        allow_private_sources=allow_private_sources,
                    )
                    policy.observe_response(url, status, headers)
            except (source_http.SourceFetchError, httpx.HTTPError, httpx.InvalidURL, OSError):
                continue
            if not 200 <= status < 300:
                continue
            license_id = detect_license({
                'license': entry.get('license', ''),
                'text': body[:8192].decode('utf-8', errors='replace'),
            })
            proxies = _parse_proxy_lines(body, allow_private_endpoints=allow_private_endpoints)
            sample = _deterministic_sample([p for p in proxies if not denylist.match(p)], sample_size)
            alive = forged = 0
            for proxy in sample:
                try:
                    verdict = await probe_fn(proxy)
                except Exception:
                    verdict = {'alive': False, 'forged': False}
                if not isinstance(verdict, dict):
                    verdict = {'alive': False, 'forged': False}
                if verdict.get('forged'):
                    forged += 1
                elif verdict.get('alive'):
                    alive += 1
            origin = f'{urlsplit(url).scheme}://{urlsplit(url).netloc}'
            proposal = {
                'id': _proposal_id(url),
                'url': url,
                'name': str(entry.get('name') or urlsplit(url).netloc)[:120],
                'origin': origin,
                'license': license_id,
                'unique_candidates': len(proxies),
                'sampled': len(sample),
                'alive': alive,
                'forged': forged,
                'checked_at': int(time.time()),
                'status': 'proposed',
                'enabled': False,
            }
            created.append(proposal)
            skip_urls.add(url)

    if created:
        with _edit_proposals(data) as items:
            current_urls = {item['url'] for item in items}
            created = [item for item in created if item['url'] not in current_urls]
            items.extend(created)
    return created


def list_proposals(data: Path | str, *, status: str | None = None) -> list[dict]:
    items = _load_proposals(data)
    if status is None:
        return items
    return [item for item in items if item.get('status') == status]


def _decide(data, proposal_id, status):
    with _edit_proposals(data) as items:
        for item in items:
            if item.get('id') == proposal_id:
                item.update(status=status, enabled=False)
                return dict(item)
        raise ValueError('proposal_not_found')


def dismiss_proposal(data: Path | str, proposal_id: str) -> dict:
    return _decide(data, proposal_id, 'dismissed')


def approve_proposal(data: Path | str, proposal_id: str) -> dict:
    """Mark a proposal approved and return a ready source dict (still disabled)."""
    item = _decide(data, proposal_id, 'approved')
    return {
        'proposal': item,
        'source': {
            'id': item['id'],
            'name': item.get('name') or item['id'],
            'url': item['url'],
            'license': item.get('license', 'unknown'),
            'enabled': False,
        },
    }


def _parser():
    p = argparse.ArgumentParser(
        prog='python -m proxy_workbench.proxies.sources.discovery',
        description=tr(
            'Поиск и оценка новых открытых списков прокси (только предложения, без автовключения).',
            'Discover and evaluate open proxy lists as proposals only (never auto-enabled).',
        ),
    )
    p.add_argument('--data', type=Path, default=paths.default_data())
    sub = p.add_subparsers(dest='action', required=True)
    p_list = sub.add_parser('list')
    p_list.add_argument('--status', choices=('proposed', 'approved', 'dismissed'), default=None)
    p_approve = sub.add_parser('approve')
    p_approve.add_argument('id')
    p_dismiss = sub.add_parser('dismiss')
    p_dismiss.add_argument('id')
    p_check = sub.add_parser('check')
    p_check.add_argument('urls', nargs='+')
    p_check.add_argument('--sample', type=int, default=DEFAULT_SAMPLE_SIZE)
    p_check.add_argument('--allow-private-sources', action='store_true')
    p_check.add_argument('--allow-private-endpoints', action='store_true')
    return p


def main(argv=None):
    args = _parser().parse_args(argv)
    try:
        if args.action == 'list':
            result = list_proposals(args.data, status=args.status)
        elif args.action == 'approve':
            result = approve_proposal(args.data, args.id)
        elif args.action == 'dismiss':
            result = dismiss_proposal(args.data, args.id)
        else:
            result = asyncio.run(discover_candidates(
                args.data,
                args.urls,
                sample_size=args.sample,
                allow_private_sources=args.allow_private_sources,
                allow_private_endpoints=args.allow_private_endpoints,
            ))
    except (OSError, ValueError, maintenance.DataBusy) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

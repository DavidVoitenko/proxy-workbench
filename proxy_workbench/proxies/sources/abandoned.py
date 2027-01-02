"""Offline change dates for proxy lists. Freshness never changes source selection."""
from __future__ import annotations

import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import tempfile
import threading
import time
from urllib.parse import urlsplit

from proxy_workbench.base.paths import regular_file

ABANDONED_DAYS = 30
STATE_FILE = 'source-freshness.json'
MAX_STATE_BYTES = 2_000_000
MAX_LIST_FILE_BYTES = 512_000

_STATE_LOCKS_GUARD = threading.Lock()
_STATE_LOCKS: dict[Path, threading.Lock] = {}


def _state_lock(path: Path) -> threading.Lock:
    key = path.parent.resolve(strict=False) / path.name
    with _STATE_LOCKS_GUARD:
        lock = _STATE_LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            _STATE_LOCKS[key] = lock
        return lock

_REPO_RE = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,38}/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}')
_GITHUB_HOSTS = frozenset({'github.com', 'raw.githubusercontent.com'})


def content_fingerprint(values=None, body_sha256=None) -> str | None:
    """Prefer the delivered set so reordering or reformatting doesn't reset its age."""
    if values is not None:
        unique = {v.strip() for v in values if isinstance(v, str) and v.strip()}
        if unique:
            return hashlib.sha256('\n'.join(sorted(unique)).encode('utf-8')).hexdigest()
    if isinstance(body_sha256, str) and re.fullmatch(r'[0-9a-fA-F]{16,64}', body_sha256):
        return body_sha256.lower()
    return None


def utc_day(ts) -> str:
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).date().isoformat()


def _parse_day(text) -> datetime.date | None:
    if not isinstance(text, str) or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', text):
        return None
    try:
        return datetime.date.fromisoformat(text)
    except ValueError:
        return None


def _read_snapshot(path, limit):
    try:
        info = path.lstat()
        if not regular_file(info) or info.st_size > limit:
            return None
        with path.open('rb') as stream:
            if not os.path.samestat(info, os.fstat(stream.fileno())):
                return None
            raw = stream.read(limit + 1)
        if len(raw) > limit:
            return None
        doc = json.loads(raw.decode('utf-8'))
    except (OSError, ValueError, RecursionError):
        return None
    if isinstance(doc, dict) and type(doc.get('schema')) is int and doc['schema'] == 1:
        return doc
    return None


def load_local_state(data_dir) -> dict[str, dict]:
    doc = _read_snapshot(Path(data_dir) / STATE_FILE, MAX_STATE_BYTES)
    if not doc or not isinstance(doc.get('sources'), dict):
        return {}
    return {key: entry for key, entry in doc['sources'].items() if isinstance(entry, dict)}


def record_change(data_dir, source_id, *, values=None, body_sha256=None, delivered=False,
                  not_modified=False, now=None):
    """Update the sidecar alongside collection, without persisting any addresses."""
    try:
        ts = time.time() if now is None else now
        path = Path(data_dir) / STATE_FILE
        with _state_lock(path):
            if path.is_symlink():
                return
            sources = load_local_state(data_dir)
            entry = sources.setdefault(source_id, {})
            if not not_modified and (delivered or body_sha256):
                fp = content_fingerprint(values, body_sha256)
                if fp and (fp != entry.get('fingerprint') or not _parse_day(entry.get('last_changed_day'))):
                    entry.update(fingerprint=fp, last_changed_at=ts, last_changed_day=utc_day(ts))
            entry['last_checked_at'] = ts
            raw = json.dumps({'schema': 1, 'sources': sources}, allow_nan=False).encode('utf-8')
            if len(raw) > MAX_STATE_BYTES:
                return
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = tempfile.NamedTemporaryFile(dir=path.parent, prefix=path.name, delete=False)
            try:
                with tmp:
                    tmp.write(raw)
                os.replace(tmp.name, path)
            except OSError:
                Path(tmp.name).unlink(missing_ok=True)
                raise
    except (OSError, ValueError, TypeError, OverflowError, RecursionError):
        # The database is authoritative. A failed sidecar write must not interrupt a fetch.
        return


def db_change_fallback(db, source_ids=None) -> dict[str, dict]:
    """Recover the current body run for sources without a local change date.

    A 304 or failed request has no body and gives no evidence of a change.
    The (source_id, id DESC) index lets us stop at the first different body.
    """
    if db is None:
        return {}
    result = {}
    try:
        columns = {row[1] if not isinstance(row, dict) else row['name']
                   for row in db.execute('PRAGMA table_info(source_observation)')}
        has_outcome = 'outcome' in columns
        if source_ids is None:
            source_ids = [row['source_id'] if isinstance(row, dict) else row[0]
                          for row in db.execute('SELECT DISTINCT source_id FROM source_observation')]
        for source_id in source_ids:
            if has_outcome:
                rows = db.execute(
                    'SELECT source_id, body_sha256, ended_at FROM source_observation '
                    "WHERE source_id=? AND body_sha256 IS NOT NULL "
                    "AND outcome IN ('delivered', 'partial') ORDER BY id DESC", (source_id,))
            else:
                rows = db.execute(
                    'SELECT source_id, body_sha256, ended_at FROM source_observation '
                    'WHERE source_id=? AND body_sha256 IS NOT NULL ORDER BY id DESC', (source_id,))
            newest = None
            for row in rows:
                if isinstance(row, dict):
                    row = (row['source_id'], row['body_sha256'], row['ended_at'])
                _, body, ended = row
                if newest is None:
                    newest = body
                elif body != newest:
                    break
                if type(ended) not in (int, float):
                    continue
                entry = result.get(source_id)
                if entry and ended >= entry['last_changed_at']:
                    continue
                try:
                    day = utc_day(ended)
                except (OSError, ValueError, OverflowError):
                    continue
                if entry is None:
                    result[source_id] = {'fingerprint': body, 'last_changed_at': ended,
                                         'last_changed_day': day, 'last_checked_at': ended}
                else:
                    entry.update(last_changed_at=ended, last_changed_day=day)
    except sqlite3.Error:
        return {}
    return result


def valid_repo(value) -> str | None:
    if not isinstance(value, str):
        return None
    repo = value.strip()
    return repo if '..' not in repo and _REPO_RE.fullmatch(repo) else None


def extract_github_repo(source) -> str | None:
    """Use the same GitHub identity for a packaged snapshot and its local sources."""
    if not isinstance(source, dict):
        return None
    urls = [source.get('homepage')]
    endpoints = source.get('endpoints')
    if isinstance(endpoints, (list, tuple)):
        urls.extend(item.get('url') for item in endpoints if isinstance(item, dict))
    for field in ('data_urls', 'fallback_urls'):
        items = source.get(field)
        if isinstance(items, (list, tuple)):
            urls.extend(items)
    for url in urls:
        if not isinstance(url, str):
            continue
        try:
            parsed = urlsplit(url.strip())
        except ValueError:
            continue
        host = parsed.netloc.lower()
        if parsed.scheme not in ('http', 'https') or host not in _GITHUB_HOSTS:
            continue
        parts = [part for part in parsed.path.split('/') if part]
        if len(parts) < 2:
            continue
        owner, name = parts[:2]
        if host == 'github.com' and name.lower().endswith('.git'):
            name = name[:-4]
        repo = valid_repo(f'{owner}/{name}')
        if repo:
            return repo
    return None


def load_github_dates(data_dir) -> dict[str, dict]:
    root = Path(data_dir)
    for folder in (root, root / 'fresh'):
        if folder.is_symlink():
            continue
        doc = _read_snapshot(folder / 'proxy-lists.json', MAX_LIST_FILE_BYTES)
        if not doc or not isinstance(doc.get('lists'), list):
            continue
        dates = {}
        for row in doc['lists']:
            if not isinstance(row, dict):
                continue
            repo = valid_repo(row.get('repo'))
            if repo and _parse_day(row.get('last_changed')):
                dates[repo.lower()] = {
                    'last_changed': row['last_changed'],
                    'checked_at': row.get('checked_at', doc.get('checked_at')),
                    'fingerprint': content_fingerprint(body_sha256=row.get('fingerprint')),
                }
        return dates
    return {}


def assess_source(source, *, local_entry=None, github_entry=None, now=None,
                  threshold_days=ABANDONED_DAYS) -> dict:
    local = _parse_day((local_entry or {}).get('last_changed_day'))
    github = _parse_day((github_entry or {}).get('last_changed'))
    if not local and not github:
        return {'last_changed_day': None, 'unchanged_days': None,
                'abandoned': False, 'freshness_source': None}
    if local and github:
        chosen, origin = max(local, github), 'both'
    else:
        chosen, origin = (local, 'local') if local else (github, 'github')
    ts = time.time() if now is None else now
    today = datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).date()
    days = max(0, (today - chosen).days)
    return {'last_changed_day': chosen.isoformat(), 'unchanged_days': days,
            'abandoned': days >= threshold_days, 'freshness_source': origin}


def build_freshness_map(catalog, settings, data_dir, db=None, *, now=None,
                        threshold_days=ABANDONED_DAYS) -> dict[str, dict]:
    sources = {item['id']: item for item in catalog.get('sources', [])}
    settings = settings or {}
    selection = settings.get('source_selection') or settings
    for item in selection.get('custom_sources', []):
        if isinstance(item, dict) and item.get('id'):
            sources[item['id']] = dict(item, data_urls=item.get('data_urls') or [item.get('url')])

    local = load_local_state(data_dir)
    missing = [sid for sid in sources if not _parse_day(local.get(sid, {}).get('last_changed_day'))]
    local.update(db_change_fallback(db, missing))
    github = load_github_dates(data_dir)
    ts = time.time() if now is None else now
    result = {}
    for sid, source in sources.items():
        repo = extract_github_repo(source) if github else None
        result[sid] = assess_source(source, local_entry=local.get(sid),
                                    github_entry=github.get(repo.lower()) if repo else None,
                                    now=ts, threshold_days=threshold_days)
    return result

"""Track consecutive checks and first-seen timestamps for published servers.

Keys are the first 16 lowercase hex characters of the node key (SHA-256 of the
validated outbound with prefix `pwb-unblock-node-v1`). No account data, link,
or address is stored. An unknown or broken file starts fresh.

Rule on each run:
- Passing server: count increases by 1, `since` stays, `misses` resets to 0.
- First missed check: count is halved (`count // 2`), `misses` becomes 1.
  If the halved count is 0, the server is removed.
- Second missed check in a row: the server is removed.

A fourth number is there only while no open list names the server: since when. See fresh_known.py.
"""
from __future__ import annotations

import bisect
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import tempfile

SCHEMA = 1
MAX_ENTRIES = 12_000
MAX_BYTES = 500_000
STEP_HOURS = 3
MAX_CHECKS = 100_000
_KEY_RE = re.compile(r'^[0-9a-f]{16}$')


@dataclass(frozen=True)
class LifeEntry:
    """Stored survival state for one hashed server key."""

    checks: int
    since: int
    misses: int = 0
    gone: int = 0           # no open list names it since then


def server_key(node) -> str:
    """Short SHA-256 identity prefix matching model.py and countries.py."""
    return node.key[:16]


def _is_strict_int(value: object) -> bool:
    return type(value) is int


def load_life(path: Path | None, *, now_ts: int | None = None) -> dict[str, LifeEntry]:
    """Load and validate life.json. Missing, oversized, unknown or broken files return {}."""
    if path is None:
        return {}
    try:
        stat = path.stat()
        if not path.is_file() or stat.st_size > 2 * MAX_BYTES:
            return {}
        raw_text = path.read_text(encoding='utf-8')
    except (OSError, UnicodeError):
        return {}
    try:
        doc = json.loads(raw_text)
    except ValueError:
        return {}
    if not isinstance(doc, dict) or doc.get('schema') != SCHEMA or type(doc.get('schema')) is not int:
        return {}
    raw_entries = doc.get('entries')
    if not isinstance(raw_entries, dict):
        return {}

    max_since = (int(now_ts) + 86_400) if now_ts is not None else 4_102_444_800
    entries: dict[str, LifeEntry] = {}
    for key, val in raw_entries.items():
        if not isinstance(key, str) or not _KEY_RE.fullmatch(key):
            continue
        if not isinstance(val, list) or len(val) not in (3, 4) or not all(map(_is_strict_int, val)):
            continue
        checks, since, misses, gone = (*val, 0)[:4]
        if not (1 <= checks <= MAX_CHECKS):
            continue
        if not (0 <= since <= max_since):
            continue
        if misses not in (0, 1) or not 0 <= gone <= max_since:
            continue
        entries[key] = LifeEntry(checks=checks, since=since, misses=misses, gone=gone)
    return entries


def life_hours(checks: int, since: int, now_ts: int) -> int:
    """Whole hours a server has passed checks, capped by (checks - 1) * STEP_HOURS."""
    if checks < 2 or now_ts <= since:
        return 0
    elapsed_hours = int(round((now_ts - since) / 3600))
    return max(0, min(elapsed_hours, (checks - 1) * STEP_HOURS))


def prospective(prev: dict[str, LifeEntry], key: str, now_ts: int) -> tuple[int, int, int]:
    """Return (checks, since, hours) if `key` passes the current run."""
    old = prev.get(key)
    if old is None:
        return 1, int(now_ts), 0
    checks = min(MAX_CHECKS, old.checks + 1)
    since = min(old.since, int(now_ts))
    return checks, since, life_hours(checks, since, int(now_ts))


def _trim_entries(
    entries: dict[str, LifeEntry],
    *,
    max_entries: int,
    max_bytes: int,
    updated_at: str = '',
) -> dict[str, LifeEntry]:
    if max_entries <= 0:
        return {}
    if len(entries) <= max_entries and len(format_life(entries, updated_at).encode('utf-8')) <= max_bytes:
        return dict(sorted(entries.items()))

    # Lowest priority first: missed once before active, lower check count, newer since, higher key.
    ranked = sorted(
        entries.items(),
        key=lambda item: (-item[1].misses, item[1].checks, -item[1].since, item[0]),
    )
    # The whole file was written anew for every row too many, and that took minutes of each run.
    ranked = ranked[max(0, len(ranked) - max_entries):]
    first = bisect.bisect_left(range(len(ranked)), True, key=lambda at: len(
        format_life(dict(ranked[at:]), updated_at).encode('utf-8')) <= max_bytes)
    return dict(sorted(ranked[first:]))


def update_life(
    prev: dict[str, LifeEntry],
    passed_keys: set[str],
    now_ts: int,
    *,
    unlisted=frozenset(),
    max_entries: int = MAX_ENTRIES,
    max_bytes: int = MAX_BYTES,
) -> dict[str, LifeEntry]:
    """Advance life state by one run and enforce entry and byte bounds. `unlisted`: no open list names these now."""
    ts = int(now_ts)
    updated: dict[str, LifeEntry] = {}
    for key in passed_keys:
        if not isinstance(key, str) or not _KEY_RE.fullmatch(key):
            continue
        old = prev.get(key)
        gone = (old.gone if old else 0) or ts if key in unlisted else 0
        if old is None:
            updated[key] = LifeEntry(checks=1, since=ts, misses=0, gone=gone)
        else:
            updated[key] = LifeEntry(
                checks=min(MAX_CHECKS, old.checks + 1),
                since=min(old.since, ts),
                misses=0,
                gone=gone,
            )
    for key, old in prev.items():
        if key in updated or not _KEY_RE.fullmatch(key):
            continue
        if old.misses == 0:
            halved = old.checks // 2
            if halved >= 1:
                updated[key] = LifeEntry(checks=halved, since=old.since, misses=1, gone=old.gone)
    return _trim_entries(updated, max_entries=max_entries, max_bytes=max_bytes)


def format_life(entries: dict[str, LifeEntry], updated_at: str = '') -> str:
    """Compact deterministic JSON representation of life state."""
    payload = {
        'schema': SCHEMA,
        'updated_at': updated_at,
        'entries': {
            key: [entry.checks, entry.since, entry.misses, *([entry.gone] if entry.gone else [])]
            for key, entry in sorted(entries.items())
        },
    }
    return json.dumps(payload, ensure_ascii=True, separators=(',', ':')) + '\n'


def _atomic_write(path: Path, text: str) -> None:
    fd, tmp_name = tempfile.mkstemp(prefix=f'.{path.name}.', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as handle:
            handle.write(text)
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def save_life(path: Path, entries: dict[str, LifeEntry], updated_at: str) -> None:
    """Atomically write life.json inside the target directory."""
    path.parent.mkdir(parents=True, exist_ok=True)
    _atomic_write(path, format_life(entries, updated_at))

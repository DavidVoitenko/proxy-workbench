"""Profile selection and bounded, read-only diagnostic records for CLI and GUI."""
from __future__ import annotations

import json
from pathlib import Path

from proxy_workbench.base.storage import db


def select_profile(conn, data: Path, status: dict | None) -> str | None:
    """Prefer the published profile. A broken publication must not fall through."""
    if status is None or status.get('reader_state') == 'broken':
        return None
    if 'profile' in status or status.get('published'):
        profile = status.get('profile')
        return profile if isinstance(profile, str) and profile.strip() else None
    try:
        selected = (Path(data) / 'last-profile.txt').read_text(encoding='utf-8').strip()
    except FileNotFoundError:
        selected = ''
    except (OSError, UnicodeError):
        return None
    if selected:
        return selected
    if conn is None:
        return None
    profiles = conn.execute('SELECT DISTINCT profile FROM results LIMIT 2').fetchall()
    return profiles[0][0] if len(profiles) == 1 else None


def _parse(proxy, raw):
    try:
        row = json.loads(raw.decode('utf-8')) if isinstance(raw, bytes) else None
        if not isinstance(row, dict) or not isinstance(proxy, str) or not proxy or row.get('proxy') != proxy:
            return None
        if row.get('samples') is not None and not isinstance(row['samples'], list):
            return None
        reputation = row.get('reputation')
        if isinstance(reputation, dict) and not isinstance(reputation.get('dnsbl') or [], list):
            return None
        return row
    except (ValueError, RecursionError):
        return None


def iter_latest(conn, profile: str | None, limit=None):
    """Choose one observation per address before decoding its payload.

    The caller owns the read transaction. Rank just the keys on current schemas,
    so a sort need not materialize every attempt from every stored measurement.
    A damaged latest record yields None instead of reviving an older version.
    """
    if not profile or conn is None or (limit is not None and limit <= 0):
        return
    columns = db.columns(conn, 'results')
    table = conn.execute("SELECT type,sql FROM sqlite_master WHERE name='results'").fetchone()
    by_id = table and table[0] == 'table' and 'WITHOUT ROWID' not in (table[1] or '').upper()
    checked = 'checked_at' if 'checked_at' in columns else 'NULL'
    revision = 'access_revision' if 'access_revision' in columns else 'NULL'
    record = 'rowid' if by_id else 'CAST(payload AS BLOB)'
    tie = ',rowid DESC' if by_id else ',payload DESC'
    sql = f"""SELECT proxy, record FROM (
                SELECT proxy, {record} AS record, {checked} AS measured,
                       ROW_NUMBER() OVER (PARTITION BY proxy ORDER BY {checked} DESC, {revision} DESC{tie}) AS seq
                FROM results WHERE profile=?
              ) WHERE seq=1 ORDER BY measured DESC, proxy LIMIT ?"""
    cursor = conn.execute(sql, (profile, -1 if limit is None else limit))
    if not by_id:
        for proxy, raw in cursor:
            yield _parse(proxy, raw)
        return
    while batch := cursor.fetchmany(128):
        marks = ','.join('?' * len(batch))
        payloads = dict(conn.execute(
            f'SELECT rowid,CAST(payload AS BLOB) FROM results WHERE profile=? AND rowid IN ({marks})',
            (profile, *(item[1] for item in batch))))
        for proxy, rid in batch:
            yield _parse(proxy, payloads.get(rid))

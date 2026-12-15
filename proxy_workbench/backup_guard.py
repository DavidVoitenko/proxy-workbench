"""Recognize legacy plaintext credentials before copying a SQLite database.

A proxy URL can be a primary key in several historical tables. Never edit it
in a backup or silently discard its rows. The caller refuses the snapshot and
leaves the source in place for credential migration.
"""
from __future__ import annotations

import json
import re
from urllib.parse import unquote


# Match values, not field names in schema documentation, access references,
# verifier hashes, labels, or the public prefix of an issued workbench key.
_CREDENTIAL = re.compile(
    r'(?:^pass|password|passwd|pwd|token|secret|apikey|providerkey|authorization|cookie|signature)$')
_REFERENCE = re.compile(r'(?:sec_[0-9a-f]{32}|(?:ref|href|url|auth)-[0-9a-f]{16})\Z')
_IN_TEXT = re.compile(
    r'://[^/@\s"<>]+@'
    r'|\bpwk_[A-Za-z0-9_-]{12}_[A-Za-z0-9_-]+'
    r'|\bBearer[ \t]+[A-Za-z0-9_+./=-]+'
    r'|\bBasic[ \t]+[A-Za-z0-9+/]{12,}={0,2}'
    r'|https?://(?:hooks\.[^/\s"]+/|[^/\s"]+/(?:[^/\s"]+/)*(?:web)?hooks?/)[^\s"<>]+',
    re.IGNORECASE)
_QUERY = re.compile(r'[?&;]([^?&;=\s]+)=([^&;#\s"<>]+)')
_HINT = re.compile(r'pass|pwd|token|secret|key|auth|cookie|signature|hook|pwk_|basic\s|bearer\s|@|\\',
                   re.IGNORECASE)


def _key(name):
    return name.lower().replace('_', '').replace('-', '')


def _plaintext(value):
    return (value.strip().lower() not in ('', '<redacted>', '[redacted]', '…', '...')
            and bool(value.strip('*'))
            and not value.startswith(('vault://', 'keyring://'))
            and not _REFERENCE.fullmatch(value))


def contains_credential(value, *, field='', webhook=False):
    """Check values recursively, including old JSON profiles and notification targets."""
    webhook = webhook or 'webhook' in field
    if isinstance(value, dict):
        for key, item in value.items():
            name = _key(key)
            if field == 'provider' and name == 'key':
                name = 'providerkey'
            if contains_credential(item, field=name, webhook=webhook):
                return True
        return False
    if isinstance(value, list):
        return any(contains_credential(item, field=field, webhook=webhook) for item in value)
    if isinstance(value, bytes):
        value = value.decode('utf-8', 'replace')
    if not isinstance(value, str) or not value:
        return False
    if _CREDENTIAL.search(field) and _plaintext(value):
        return True
    if webhook and '://' in value and _plaintext(value):
        return True
    if '@' not in value and '?' not in value and not _HINT.search(value):
        return False
    if value.lstrip().startswith(('{', '[')):
        try:
            parsed = json.loads(value)
        except ValueError:
            pass
        else:
            return contains_credential(parsed, webhook=webhook)
    if _IN_TEXT.search(value):
        return True
    for match in _QUERY.finditer(value):
        name, item = match.groups()
        name = _key(unquote(name))
        if (name in ('key', 'auth', 'sig') or _CREDENTIAL.search(name)) and _plaintext(unquote(item)):
            return True
    return False


def database_contains_credentials(conn):
    """Stream rows, including WITHOUT ROWID tables and pre-versioning schemas."""
    for (table,) in conn.execute(
            "SELECT name FROM main.sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"):
        identifier = '"' + table.replace('"', '""') + '"'
        cursor = conn.execute(f'SELECT * FROM main.{identifier}')
        fields = [_key(column[0]) for column in cursor.description]
        for row in cursor:
            for field, value in zip(fields, row):
                if contains_credential(value, field=field):
                    return True
    return False

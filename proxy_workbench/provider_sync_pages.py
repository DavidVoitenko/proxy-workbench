"""One private Webshare checkpoint inside an unlocked encrypted file only."""
from __future__ import annotations

import hmac
import json
import secrets

from . import personal, providers


def _exists(conn):
    return conn.execute("""SELECT 1 FROM sqlite_master
        WHERE type='table' AND name='provider_webshare_pages'""").fetchone() is not None


def clear(conn):
    if _exists(conn):
        conn.execute("DELETE FROM provider_webshare_pages WHERE source='webshare'")


def _metadata(conn):
    if _exists(conn):
        return conn.execute("""SELECT page, pages, records, expected, nonce
            FROM provider_webshare_pages WHERE source='webshare'""").fetchone()


def _counts(row):
    page, pages, records, expected, nonce = row
    if (any(type(n) is not int for n in (page, pages, records, expected))
            or not 1 <= pages <= 40 or not 1 <= page <= min(40, pages + 1)
            or not pages <= records <= min(100 * pages, expected) or expected > personal.MAX_ROWS
            or type(nonce) is not bytes or len(nonce) != 12):
        return None
    return dict(page=page, pages=pages, records=records, expected=expected)


def public(conn, unlock_id, attempt):
    row = _metadata(conn)
    status = _counts(row) if row else None
    if status:
        # Never accept a stale reset, even after an unsuccessful retry
        # of the same page or another unlock of the same file.
        token = hmac.digest(unlock_id, attempt + row['nonce'], 'sha256').hex()[:32]
        return dict(status, progress_id=token, state='paused')
    return None


def _aad(status):
    return repr(('webshare/pages/1', status['page'], status['pages'],
                 status['records'], status['expected'])).encode()


def save(conn, pages):
    # Keep even temporary rows opaque to SQLite queries, dumps and tracing.
    # The per-account key is derived again only on an authorized refresh.
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    status = pages.public()
    rows = [(count, proof.hex(), pages.cache.get(i))
            for i, (count, proof) in sorted(pages._pages.items())]
    raw = json.dumps([pages._secret.hex(), rows], separators=(',', ':'), ensure_ascii=False).encode()
    nonce = secrets.token_bytes(12)
    sealed = AESGCM(pages.binding).encrypt(nonce, raw, _aad(status))
    conn.execute("""CREATE TABLE IF NOT EXISTS provider_webshare_pages(
        source TEXT PRIMARY KEY REFERENCES provider_account(source) ON DELETE CASCADE,
        page INTEGER NOT NULL, pages INTEGER NOT NULL, records INTEGER NOT NULL,
        expected INTEGER NOT NULL, nonce BLOB NOT NULL, sealed BLOB NOT NULL)""")
    conn.execute("""INSERT OR REPLACE INTO provider_webshare_pages
        VALUES('webshare', ?, ?, ?, ?, ?, ?)""",
                 (status['page'], status['pages'], status['records'], status['expected'], nonce, sealed))


def restore(store, binding, account_id):
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    pages = providers.WebsharePages(binding, account_id)
    conn = store.conn
    row = _metadata(conn)
    if row is None:
        return pages
    try:
        status = _counts(row)
        if not status:
            raise ValueError
        sealed, = conn.execute("SELECT sealed FROM provider_webshare_pages WHERE source='webshare'").fetchone()
        raw = AESGCM(binding).decrypt(row['nonce'], sealed, _aad(status))
        secret, rows = json.loads(raw)
        pages._secret = bytes.fromhex(secret)
        pages.page, pages.expected = status['page'], status['expected']
        for index, (length, proof, cached) in enumerate(rows, 1):
            pages._pages[index] = (length, bytes.fromhex(proof))
            if cached:
                pages.cache[index] = cached
        return pages
    except (InvalidTag, ValueError, TypeError, RecursionError):
        # A stale credential, managed set, vault or format never grants
        # permission to send a request. A later fresh attempt is possible.
        clear(conn)
        raise personal.PersonalError('provider_conflict') from None

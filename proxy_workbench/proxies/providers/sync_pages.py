"""Private provider checkpoints inside an unlocked encrypted file only."""
from __future__ import annotations

import hmac
import json
import secrets

from ..own import desk as personal
from . import decodo as provider_decodo, lists as provider_lists, oxylabs as provider_oxylabs, adapters as providers
from . import webshare_dedicated as dedicated


def _exists(conn):
    return conn.execute("""SELECT 1 FROM sqlite_master
        WHERE type='table' AND name='provider_webshare_pages'""").fetchone() is not None


def clear(conn, source):
    if _exists(conn):
        conn.execute("DELETE FROM provider_webshare_pages WHERE source=?", (source,))


def _metadata(conn, source):
    if _exists(conn):
        return conn.execute("""SELECT page, pages, records, expected, nonce
            FROM provider_webshare_pages WHERE source=?""", (source,)).fetchone()


def _counts(row):
    page, pages, records, expected, nonce = row
    if (any(type(n) is not int for n in (page, pages, records, expected))
            or not 1 <= pages <= 40 or not 1 <= page <= min(40, pages + 1)
            or not pages <= records <= min(100 * pages, expected) or expected > personal.MAX_ROWS
            or type(nonce) is not bytes or len(nonce) != 12):
        return None
    return dict(page=page, pages=pages, records=records, expected=expected)


def public(conn, source, unlock_id, attempt):
    row = _metadata(conn, source)
    status = _counts(row) if row else None
    if status:
        # Never accept a stale reset, even after an unsuccessful retry
        # of the same page or another unlock of the same file.
        token = hmac.digest(unlock_id, source.encode() + attempt + row['nonce'], 'sha256').hex()[:32]
        return dict(status, progress_id=token, state='paused')
    return None


def _aad(source, status):
    return repr((source + '/pages/1', status['page'], status['pages'],
                 status['records'], status['expected'])).encode()


def save(conn, source, pages):
    # Keep even temporary rows opaque to SQLite queries, dumps and tracing.
    # The per-account key is derived again only on an authorized refresh.
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    status = pages.public()
    rows = [(count, proof.hex(), pages.cache.get(i))
            for i, (count, proof) in sorted(pages._pages.items())]
    record = [pages._secret.hex(), rows]
    if pages.plan_proof is not None:
        record.append(pages.plan_proof.hex())
    raw = json.dumps(record, separators=(',', ':'), ensure_ascii=False).encode()
    nonce = secrets.token_bytes(12)
    sealed = AESGCM(pages.binding).encrypt(nonce, raw, _aad(source, status))
    conn.execute("""CREATE TABLE IF NOT EXISTS provider_webshare_pages(
        source TEXT PRIMARY KEY REFERENCES provider_account(source) ON DELETE CASCADE,
        page INTEGER NOT NULL, pages INTEGER NOT NULL, records INTEGER NOT NULL,
        expected INTEGER NOT NULL, nonce BLOB NOT NULL, sealed BLOB NOT NULL)""")
    conn.execute("""INSERT OR REPLACE INTO provider_webshare_pages
        VALUES(?, ?, ?, ?, ?, ?, ?)""",
                 (source, status['page'], status['pages'], status['records'], status['expected'], nonce, sealed))


def restore(store, source, binding, account_id):
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    pages = providers.WebsharePages(binding, account_id)
    conn = store.conn
    row = _metadata(conn, source)
    if row is None:
        return pages
    try:
        status = _counts(row)
        if not status:
            raise ValueError
        sealed, = conn.execute("SELECT sealed FROM provider_webshare_pages WHERE source=?", (source,)).fetchone()
        raw = AESGCM(binding).decrypt(row['nonce'], sealed, _aad(source, status))
        record = json.loads(raw)
        if source == dedicated.SOURCE:
            secret, rows, proof = record
            pages.plan_proof = bytes.fromhex(proof)
        else:
            secret, rows = record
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
        clear(conn, source)
        raise personal.PersonalError('provider_conflict') from None


def _has_gateway(conn):
    return conn.execute("""SELECT 1 FROM sqlite_master
        WHERE type='table' AND name='provider_decodo_gateway'""").fetchone() is not None


def clear_gateway(conn):
    if _has_gateway(conn):
        conn.execute("DELETE FROM provider_decodo_gateway WHERE source='decodo'")


def save_gateway(conn, retry):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    # A partial set of validated IDs must never become a successful
    # gateway reading. Keep the existing completed-list format unchanged.
    if retry.prefix:
        record = {'users': vars(retry.prefix), 'settings': retry.settings}
    elif retry.pending:
        record = [retry.tag, retry.reading, retry.size]
    else:
        clear_gateway(conn)
        return
    data = json.dumps(record, allow_nan=False, separators=(',', ':')).encode()
    nonce = secrets.token_bytes(12)
    sealed = AESGCM(retry.binding).encrypt(nonce, data, b'decodo/gateway/1')
    conn.execute("""CREATE TABLE IF NOT EXISTS provider_decodo_gateway(
        source TEXT PRIMARY KEY REFERENCES provider_account(source) ON DELETE CASCADE,
        nonce BLOB NOT NULL, sealed BLOB NOT NULL)""")
    conn.execute("INSERT OR REPLACE INTO provider_decodo_gateway VALUES('decodo', ?, ?)", (nonce, sealed))


def _account_binding(store, account, payload, purpose):
    store.vault.require_current(store.vault.unlock_id)
    binding = hmac.new(payload.password.encode(), purpose + store.vault.header, 'sha256')
    binding.update(repr((payload.verifier, payload.revision, account['ref'], account['last_sync'])).encode())
    for record in store.conn.execute("""SELECT l.row_key,l.access_id,p.revision,a.access_revision,
            a.endpoint_id,a.secret_ref FROM provider_link l JOIN personal p ON p.id=l.access_id
            JOIN accesses a ON a.id=l.access_id WHERE l.row_key GLOB ? ORDER BY l.row_key""",
            (account['source'] + ':*',)):
        binding.update(repr(tuple(record)).encode())
    return binding.digest()


def _has_list_retry(conn):
    return conn.execute("""SELECT 1 FROM sqlite_master
        WHERE type='table' AND name='provider_list_retry'""").fetchone() is not None


def _has_list_prefix(conn):
    return conn.execute("""SELECT 1 FROM sqlite_master
        WHERE type='table' AND name='provider_list_prefix'""").fetchone() is not None


def clear_list_prefix(conn, source):
    if _has_list_prefix(conn):
        conn.execute('DELETE FROM provider_list_prefix WHERE source=?', (source,))


def clear_list_retry(conn, source):
    clear_list_prefix(conn, source)
    if _has_list_retry(conn):
        conn.execute('DELETE FROM provider_list_retry WHERE source=?', (source,))


def save_list_retry(conn, source, proof):
    # The account already holds the deadline. A full-list retry needs only
    # proof of the pre-request revisions, never a response body or an ETag.
    conn.execute("""CREATE TABLE IF NOT EXISTS provider_list_retry(
        source TEXT PRIMARY KEY REFERENCES provider_account(source) ON DELETE CASCADE,
        proof BLOB NOT NULL)""")
    conn.execute('INSERT OR REPLACE INTO provider_list_retry VALUES(?, ?)', (source, proof))


def _prefix_binding(store, account, payload):
    # The full-list proof is visible in the unlocked index. Derive a
    # separate key for the encrypted bytes and refresh settings.
    settings = (account['source'], account['automatic'], account['interval_minutes'])
    if account['source'] == provider_oxylabs.SOURCE:
        settings += (provider_oxylabs.LISTS,)
    return _account_binding(store, account, payload, b'list/prefix/1' + repr(settings).encode())


def save_list_prefix(store, account, payload, proof, prefix):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    conn, source = store.conn, account['source']
    if prefix is None:
        clear_list_prefix(conn, source)
        return
    binding = _prefix_binding(store, account, payload)
    nonce = secrets.token_bytes(12)
    # A strong tag cannot contain a newline. Keep arbitrary binary data
    # after the two fields, including a possible torn UTF-8 character.
    # Bind to the exact URL used on the wire by sealing only its digest.
    data = prefix.target + f'{prefix.total}\n{prefix.tag}\n'.encode('ascii') + prefix.raw
    sealed = AESGCM(binding).encrypt(nonce, data, proof)
    with conn:
        conn.execute('BEGIN IMMEDIATE')
        save_list_retry(conn, source, proof)
        conn.execute("""CREATE TABLE IF NOT EXISTS provider_list_prefix(
            source TEXT PRIMARY KEY REFERENCES provider_account(source) ON DELETE CASCADE,
            nonce BLOB NOT NULL, sealed BLOB NOT NULL)""")
        conn.execute('INSERT OR REPLACE INTO provider_list_prefix VALUES(?, ?, ?)', (source, nonce, sealed))


def begin_list(store, account, payload):
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    source = account['source']
    proof = _account_binding(store, account, payload, source.encode() + b'/list/1')
    conn = store.conn
    pending = False
    if _has_list_retry(conn):
        row = conn.execute('SELECT proof FROM provider_list_retry WHERE source=?', (source,)).fetchone()
        if row is not None:
            if type(row[0]) is not bytes or not hmac.compare_digest(row[0], proof):
                clear_list_retry(conn, source)
                raise personal.PersonalError('provider_conflict')
            pending = True
    prefix = None
    if _has_list_prefix(conn):
        row = conn.execute('SELECT nonce,sealed FROM provider_list_prefix WHERE source=?', (source,)).fetchone()
        if row is not None:
            try:
                nonce, sealed = row
                if (not pending or type(nonce) is not bytes or len(nonce) != 12
                        or type(sealed) is not bytes or len(sealed) > provider_lists._LIMIT + 512):
                    raise ValueError
                binding = _prefix_binding(store, account, payload)
                data = AESGCM(binding).decrypt(nonce, sealed, proof)
                length, tag, raw = data[32:].split(b'\n', 2)
                tag, total = tag.decode('ascii'), int(length)
                if (not 0 < len(raw) < total <= provider_lists._LIMIT
                        or provider_lists.strong_etag({'etag': tag}) != tag
                        or any(key in tag for key in payload.password.split('\n'))):
                    raise ValueError
                prefix = provider_lists.ListPrefix(tag, total, raw, data[:32])
            except (InvalidTag, ValueError, TypeError):
                clear_list_prefix(conn, source)
                raise personal.PersonalError('provider_conflict') from None
    return proof, pending, prefix


def restore_gateway(store, account, payload):
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    conn = store.conn
    retry = provider_decodo.GatewayRetry(_account_binding(store, account, payload, b'decodo/gateway/1'))
    retry.settings = (provider_decodo._USERS, account['automatic'], account['interval_minutes'])
    if _has_gateway(conn):
        row = conn.execute("SELECT nonce,sealed FROM provider_decodo_gateway WHERE source='decodo'").fetchone()
        if row is not None:
            try:
                nonce, sealed = row
                if type(nonce) is not bytes or len(nonce) != 12 or type(sealed) is not bytes or len(sealed) > 96 * 1024:
                    raise ValueError
                data = AESGCM(retry.binding).decrypt(nonce, sealed, b'decodo/gateway/1')
                record = json.loads(data)
                if isinstance(record, dict):
                    prefix = provider_decodo.UserPrefix(**record['users'])
                    if (record['settings'] != list(retry.settings)
                            or not 0 < prefix.offset < prefix.total <= provider_lists._LIMIT
                            or not 0 < len(prefix.ids) == len(prefix.names) < personal.MAX_ROWS
                            or provider_lists.strong_etag({'etag': prefix.tag}) != prefix.tag
                            or any(value in prefix.tag for value in payload.password.split('\n'))):
                        raise ValueError
                    retry.prefix = prefix
                else:
                    retry.tag, retry.reading, retry.size = record
                    retry.pending = True
            except (InvalidTag, ValueError, TypeError, RecursionError, KeyError):
                clear_gateway(conn)
                raise personal.PersonalError('provider_conflict') from None
    return retry

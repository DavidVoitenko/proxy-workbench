"""Append committed public feed fingerprints without changing the checkpoint format."""
from __future__ import annotations

import hashlib
import re
import sqlite3

_DIGEST = re.compile('[a-f0-9]{64}')
_INLINE = 64
_PREFIX = b'{"completed_feeds":['


class CompletedFeeds:
    """One collection segment. SQLite still stores a complete, ordinary JSON array.

    The only mutations the collector needs are plan intersection and append.
    A new segment rebuilds the order once from the last committed checkpoint.
    """

    def __init__(self, saved=()):
        self._known = {s for s in saved if type(s) is str and _DIGEST.fullmatch(s)}
        self._order = sorted(self._known)
        self._record = None

    def __len__(self):
        return len(self._order)

    def __iter__(self):
        return iter(self._order)

    def __contains__(self, digest):
        return digest in self._known

    def add(self, digest):
        if type(digest) is not str or not _DIGEST.fullmatch(digest):
            raise ValueError('invalid feed fingerprint')
        if digest not in self._known:
            self._known.add(digest)
            self._order.append(digest)

    def intersection_update(self, plan):
        self._known.intersection_update(plan)
        if len(self._known) != len(self._order):
            self._order = sorted(self._known)
            self._record = None

    def checkpoint(self):
        return sorted(self._known) if len(self) <= _INLINE else self

    def _append(self, conn, job, name, stamp, version, suffix):
        if self._record is None:
            return False
        key, rowid, previous, count, offset, used, capacity, checksum = self._record
        if key != (conn, job, name, version):
            return False
        extra = b''.join(b',"' + value.encode('ascii') + b'"' for value in self._order[count:])
        size = offset + len(extra) + len(suffix)
        if size > capacity:
            return False
        # A rollback, deletion or a different writer can invalidate the saved
        # offset. Check the exact old prefix and counters before updating.
        found = conn.execute('''SELECT rowid FROM checkpoint WHERE job_id=? AND name=? AND rowid=?
                                AND at=? AND typeof(state_json)='text' ''', (job, name, rowid, previous)).fetchone()
        if not found:
            return False
        with conn.blobopen('checkpoint', 'state_json', rowid) as blob:
            if len(blob) != capacity:
                return False
            prefix = blob.read(offset)
            proof = hashlib.sha256(prefix)
            old = proof.copy()
            old.update(blob.read(used-offset))
            if old.digest() != checksum or blob.read().strip(b' '):
                return False
            blob.seek(offset)
            blob.write(extra + suffix + b' ' * max(0, used-size))
            proof.update(extra)
            proof.update(suffix)
        conn.execute('UPDATE checkpoint SET at=? WHERE rowid=?', (stamp, rowid))
        self._record = key, rowid, stamp, len(self), offset + len(extra), size, capacity, proof.digest()
        return True

    def store(self, conn, job, name, stamp, counters):
        """Called inside the same writer transaction as the measurements.

        Counters have already passed the normal secret checks and encoder.
        The padded UTF-8 TEXT value stays valid for older readers at every
        commit. Triggers must see the standard UPSERT, never an incremental
        write. Read-only and nonstandard schemas take the ordinary path.
        """
        if not conn.in_transaction or not hasattr(conn, 'blobopen'):
            return False
        if conn.execute('PRAGMA encoding').fetchone()[0] != 'UTF-8':
            return False
        # Incremental I/O cannot update indexed values, generated columns or
        # constraints. Accept just the DDL installed by both DB initializers.
        ddl = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='checkpoint'").fetchone()
        if not ddl or ''.join(ddl[0].lower().split()) != (
                'createtablecheckpoint(job_idtext,nametext,atreal,state_jsontext,primarykey(job_id,name))'):
            self._record = None
            return False
        if conn.execute("""SELECT 1 FROM sqlite_master WHERE lower(tbl_name)='checkpoint'
                           AND (type='trigger' OR (type='index' AND sql IS NOT NULL))
                           UNION ALL SELECT 1 FROM sqlite_temp_master
                           WHERE lower(tbl_name)='checkpoint' LIMIT 1""").fetchone():
            self._record = None
            return False
        version = conn.execute('PRAGMA data_version').fetchone()[0]
        suffix = b']' + (b'}' if counters == '{}' else b',' + counters[1:].encode('ascii'))
        if self._append(conn, job, name, stamp, version, suffix):
            return True

        encoded = b','.join(b'"' + value.encode('ascii') + b'"' for value in self._order)
        content = _PREFIX + encoded + suffix
        size = len(content)
        capacity = 1 << (size-1).bit_length()
        if capacity > conn.getlimit(sqlite3.SQLITE_LIMIT_LENGTH):
            return False
        conn.execute('''INSERT INTO checkpoint(job_id,name,at,state_json) VALUES(?,?,?,?)
                        ON CONFLICT(job_id,name) DO UPDATE SET at=excluded.at,state_json=excluded.state_json''',
                     (job, name, stamp, content.decode('ascii').ljust(capacity)))
        rowid = conn.execute('SELECT rowid FROM checkpoint WHERE job_id=? AND name=?', (job, name)).fetchone()[0]
        self._record = ((conn, job, name, version), rowid, stamp, len(self), len(_PREFIX)+len(encoded),
                        size, capacity, hashlib.sha256(content).digest())
        return True

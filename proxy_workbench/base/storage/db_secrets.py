"""Read and rebind the vault references stored in access rows."""
from __future__ import annotations

from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
import sqlite3

from .backup_guard import contains_credential
from .db_connection import (
    BackupError, DbCorruptError, DbError, E_BACKUP_FAILED, E_DB_CORRUPT, E_MIGRATION_FAILED,
    E_PATH_CONFLICT, _now, _table_exists, columns,
)


@dataclass(frozen=True)
class SecretBinding:
    """An access identity pointing at a vault entry. The reference is not a secret."""

    access_id: str
    endpoint_id: str
    mode: str
    secret_ref: str

    def to_dict(self):
        return {"access_id": self.access_id, "endpoint_id": self.endpoint_id,
                "mode": self.mode, "secret_ref": self.secret_ref}


@dataclass(frozen=True)
class RebindReport:
    """Result of remapping secret references. Values are references, never secrets."""

    dry_run: bool
    changed: tuple = ()                 # ((access_id, old_ref, new_ref), ...)
    unresolved: tuple = ()              # refs offered for remapping that no access uses
    skipped: tuple = ()                 # ((access_id, reason), ...)
    revisions: tuple = ()               # ((access_id, from_revision, to_revision, at), ...)

    def to_dict(self):
        return {
            "dry_run": self.dry_run,
            "changed": [{"access_id": a, "from": o, "to": n} for a, o, n in self.changed],
            "unresolved": list(self.unresolved),
            "skipped": [{"access_id": a, "reason": r} for a, r in self.skipped],
            "revisions": [{"access_id": a, "from": old, "to": new, "rotated_at": at}
                          for a, old, new, at in self.revisions],
        }


def _secret_bindings(conn):
    if not _table_exists(conn, "accesses"):
        return ()
    rows = conn.execute(
        "SELECT id, endpoint_id, mode, secret_ref FROM accesses"
        " WHERE secret_ref IS NOT NULL AND secret_ref != '' ORDER BY id").fetchall()
    if any(_looks_like_credential(row["secret_ref"]) for row in rows):
        raise BackupError(E_BACKUP_FAILED, "plaintext credentials found instead of vault references")
    return tuple(SecretBinding(row["id"], row["endpoint_id"], row["mode"], row["secret_ref"])
                 for row in rows)


def secret_bindings(source):
    """Every access identity that points at a vault entry, read from the database."""
    from .db import connect

    if isinstance(source, (str, Path)):
        try:
            conn = connect(source, read_only=True)
        except sqlite3.Error as exc:
            raise DbCorruptError(E_DB_CORRUPT, str(exc), path=source) from exc
        try:
            return _secret_bindings(conn)
        finally:
            conn.close()
    return _secret_bindings(source)


def _looks_like_credential(value):
    """Userinfo, or anything that carries a secret in the reference position."""
    text = str(value)
    return ("@" in text and "://" in text.split("@", 1)[0]) or contains_credential(text)


def _access_rows(conn):
    """(access_id, secret_ref, access_revision) for every bound access, in id order."""
    if not _table_exists(conn, "accesses"):
        return ()
    return tuple((row["id"], row["secret_ref"], row["access_revision"]) for row in conn.execute(
        "SELECT id, secret_ref, access_revision FROM accesses"
        " WHERE secret_ref IS NOT NULL AND secret_ref != '' ORDER BY id"))


def rebind_secrets(source, mapping, *, dry_run=True, now=None):
    """Point access identities at another vault reference. Data and secrets stay apart.

    ``mapping`` is ``{old_secret_ref: new_secret_ref}``; both sides are references. A
    value that looks like a credential is refused, so a secret cannot reach the
    database through this door (§5.1).

    A rebind is a rotation in meaning, and it moves the row the same way
    :meth:`secrets.Coordinator.rotate` does: ``access_revision`` goes up by one and
    ``rotated_at`` gets the moment.  Admission is keyed on the exact
    ``(access_id, access_revision)`` pair, so without the bump every result
    measured with the credential the access used *before* the rebind stayed
    admissible afterwards -- the restored password inherited a successful check it
    had never earned.  A restore that pointed an access back at a different vault
    entry is exactly that case, and nothing else in this module could have caught
    it: a rebind rewrites no measurement, so nothing but the revision says the
    evidence is stale.

    The new vault entry has to carry the revision this returns
    (``report.revisions``), or ``secrets.Coordinator.resolve()`` refuses the access
    with ``E_CONFLICT`` and it stays unusable until that entry is re-staged at the
    reported revision.  That is the intended direction: an access that cannot be
    resolved is visibly broken, while an access that resolves against a superseded
    revision silently keeps trusting measurements taken with a password the user
    has replaced.  Note that ``reconcile()`` does not fix it -- it finalises a
    *staged* entry and leaves a ready one at its own revision alone.
    """
    from .db import connect

    mapping = dict(mapping)
    for old_ref, new_ref in mapping.items():
        if not isinstance(new_ref, str) or not new_ref.strip():
            raise DbError(E_PATH_CONFLICT, "secret reference is empty")
        if _looks_like_credential(new_ref) or _looks_like_credential(old_ref):
            raise DbError(E_PATH_CONFLICT,
                          "refusing to store a credential value; pass a vault reference")
    conn = connect(source) if isinstance(source, (str, Path)) else source
    owned = isinstance(source, (str, Path))
    try:
        rows = _access_rows(conn)
        known = {secret_ref for _id, secret_ref, _revision in rows}
        changed = [(access_id, secret_ref, mapping[secret_ref], revision)
                   for access_id, secret_ref, revision in rows
                   if mapping.get(secret_ref) not in (None, secret_ref)]
        moment = _now(now)
        revisions = tuple((access_id, revision, revision + 1, moment)
                          for access_id, _old, _new, revision in changed)
        if not dry_run and changed:
            if not {"access_revision", "rotated_at"} <= set(columns(conn, "accesses")):
                raise DbError(E_MIGRATION_FAILED,
                              "table accesses has no access_revision/rotated_at to rotate")
            try:
                conn.execute("BEGIN IMMEDIATE")
                for access_id, old_ref, new_ref, revision in changed:
                    moved = conn.execute(
                        "UPDATE accesses SET secret_ref = ?, access_revision = ?,"
                        " rotated_at = ? WHERE id = ? AND secret_ref = ? AND access_revision = ?",
                        (new_ref, revision + 1, moment, access_id, old_ref, revision)).rowcount
                    if not moved:
                        # Somebody rotated or rebound the row between the read and the
                        # write.  Half a rotation -- a new reference at the old revision --
                        # is the one outcome that is worse than not doing it at all.
                        conn.execute("ROLLBACK")
                        raise DbError(
                            E_MIGRATION_FAILED,
                            f"access {access_id!r} was changed by someone else;"
                            f" re-read the bindings and repeat the rebind")
                conn.execute("COMMIT")
            except sqlite3.Error as exc:
                # SQLITE_FULL may have already rolled back the transaction.
                if conn.in_transaction:
                    with suppress(sqlite3.Error):
                        conn.execute("ROLLBACK")
                raise DbError(E_MIGRATION_FAILED, str(exc)) from exc
        return RebindReport(dry_run,
                            tuple((access_id, old_ref, new_ref) for access_id, old_ref, new_ref, _r in changed),
                            tuple(ref for ref in mapping if ref not in known), (), revisions)
    finally:
        if owned:
            conn.close()

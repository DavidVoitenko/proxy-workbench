"""Endpoints, collection membership and exclusions in one working scope."""
from __future__ import annotations

import hashlib

from .db_connection import (
    DbError, E_PATH_CONFLICT, _ident, _now, _sql_literal, _table_exists, columns, endpoint_id,
)

PUBLIC_COLLECTION_ID = "public-base"
LEGACY_COLLECTION_ID = "legacy-collected"
#: The credential-free access identity.  A measurement made without a credential is
#: attributed to it, and a legacy file that has no `accesses` rows at all measured
#: nothing else.  `proxytool.PUBLIC_ACCESS_ID` names the same identity.
PUBLIC_ACCESS_ID = "default"
PUBLIC_COLLECTION_NAME = "Публичная база"
LEGACY_COLLECTION_NAME = "Ранее собранные"
COLLECTION_KINDS = ("public", "private")
COLLECTION_ORIGINS = ("legacy", "public", "manual", "import", "gateway")


def upsert_endpoint(conn, canonical, **fields):
    """Insert or update one endpoint and return its id.

    Only columns that exist in `endpoints` are written, and every write names its
    columns, so a later migration cannot break this call.
    """
    identifier = endpoint_id(canonical)
    known = set(columns(conn, "endpoints")) - {"id", "canonical"} if fields else set()
    written = {name: value for name, value in fields.items() if name in known}
    conn.execute("INSERT OR IGNORE INTO endpoints(id, canonical) VALUES (?,?)",
                 (identifier, canonical))
    if written:
        names = sorted(written)
        assignments = ", ".join(f"{_ident(name)} = ?" for name in names)
        conn.execute(f"UPDATE endpoints SET {assignments} WHERE id = ?",
                     [written[name] for name in names] + [identifier])
    return identifier


def create_collection(conn, name, *, kind="private", collection_id=None, now=None):
    """Create a collection. A personal list starts empty -- never seeded from public data.

    That is the whole of defect 11 in one function: the public base and personal
    collections are different rows, and creating one has no effect on the other.
    """
    if kind not in COLLECTION_KINDS:
        raise DbError(E_PATH_CONFLICT, f"unknown collection kind: {kind!r}")
    name = str(name).strip()
    if not name:
        raise DbError(E_PATH_CONFLICT, "collection name must not be empty")
    now = _now(now)
    identifier = collection_id or "col-" + hashlib.sha256(
        f"{kind}\0{name}\0{now!r}".encode("utf-8")).hexdigest()[:12]
    conn.execute("INSERT INTO collections(id, name, kind, created_at) VALUES (?,?,?,?)",
                 (identifier, name, kind, now))
    return identifier


def _revision_bump(conn):
    """The SET clause that moves a collection revision, when the column exists."""
    return ", revision = revision + 1" if "revision" in columns(conn, "collections") else ""


def rename_collection(conn, collection_id, name):
    name = str(name).strip()
    if not name:
        raise DbError(E_PATH_CONFLICT, "collection name must not be empty")
    if not conn.execute("UPDATE collections SET name = ?" + _revision_bump(conn) + " WHERE id = ?",
                        (name, collection_id)).rowcount:
        raise DbError(E_PATH_CONFLICT, f"unknown collection: {collection_id!r}")
    return collection_id


def archive_collection(conn, collection_id, *, now=None):
    if not conn.execute("UPDATE collections SET archived_at = ?" + _revision_bump(conn)
                        + " WHERE id = ?", (_now(now), collection_id)).rowcount:
        raise DbError(E_PATH_CONFLICT, f"unknown collection: {collection_id!r}")
    return collection_id


def unarchive_collection(conn, collection_id):
    if not conn.execute("UPDATE collections SET archived_at = NULL" + _revision_bump(conn)
                        + " WHERE id = ?", (collection_id,)).rowcount:
        raise DbError(E_PATH_CONFLICT, f"unknown collection: {collection_id!r}")
    return collection_id


def get_collection(conn, collection_id):
    row = conn.execute(
        "SELECT id, name, kind, created_at, archived_at FROM collections WHERE id = ?",
        (collection_id,)).fetchone()
    return dict(row) if row else None


def list_collections(conn, *, include_archived=False):
    where = "" if include_archived else " WHERE archived_at IS NULL"
    return [dict(row) for row in conn.execute(
        "SELECT id, name, kind, created_at, archived_at FROM collections" + where
        + " ORDER BY kind, name")]


def add_member(conn, collection_id, endpoint_id, *, origin="manual", now=None):
    """Add an endpoint to a collection. The endpoint itself is never removed here."""
    if origin not in COLLECTION_ORIGINS:
        raise DbError(E_PATH_CONFLICT, f"unknown membership origin: {origin!r}")
    conn.execute(
        "INSERT OR IGNORE INTO membership(collection_id, endpoint_id, added_at, origin)"
        " VALUES (?,?,?,?)", (collection_id, endpoint_id, _now(now), origin))
    return endpoint_id


def remove_member(conn, collection_id, endpoint_id):
    """Remove one membership. The address stays in every other list it belongs to."""
    return bool(conn.execute("DELETE FROM membership WHERE collection_id = ? AND endpoint_id = ?",
                             (collection_id, endpoint_id)).rowcount)


def collection_members(conn, collection_id):
    """Members of exactly one collection, with the origin that put them there."""
    rows = conn.execute(
        "SELECT e.id AS id, e.canonical AS canonical, m.origin AS origin, m.added_at AS added_at"
        " FROM membership m JOIN endpoints e ON e.id = m.endpoint_id"
        " WHERE m.collection_id = ? ORDER BY e.canonical", (collection_id,)).fetchall()
    return [dict(row) for row in rows]


def endpoint_collections(conn, endpoint_id):
    return [row[0] for row in conn.execute(
        "SELECT collection_id FROM membership WHERE endpoint_id = ? ORDER BY collection_id",
        (endpoint_id,))]


# ---------------------------------------------------------------------------
# scope exclusions
# ---------------------------------------------------------------------------

#: The scope an exclusion applies to when the caller names none.  An empty digest
#: is the user's ordinary working scope, which is what the GUI sidecar held: the
#: exclusion is "not in what I am looking at now", never a global denylist
#: (source-system-design §12.3).  Naming a scope keeps two scopes of the same
#: database independent -- one row per (address, scope).
DEFAULT_SCOPE = ""


def add_scope_exclusion(conn, proxy, *, source_id=None, scope_digest=DEFAULT_SCOPE,
                        as_seen=None, reason="source_scope", shared=False,
                        expires_at=None, now=None):
    """Exclude one address from one scope, and remove nothing.

    The row is a statement about the scope, not about the address: no row of
    `candidates`, `membership` or `membership_source` is touched, so undo is a
    delete and an address another source still contributes keeps its
    membership.  Re-excluding the same address in the same scope updates the
    row instead of duplicating it, so the count a caller reports stays a count
    of addresses.
    """
    proxy = str(proxy or "").strip()
    if not proxy:
        raise DbError(E_PATH_CONFLICT, "scope exclusion needs an address")
    exclusive = 0 if shared else 1
    conn.execute(
        "INSERT INTO candidate_scope_exclusion"
        "(proxy, reason, source_id, scope_digest, created_at, expires_at, as_seen, exclusive, shared)"
        " VALUES (?,?,?,?,?,?,?,?,?)"
        " ON CONFLICT(proxy, scope_digest) DO UPDATE SET"
        " reason=excluded.reason, source_id=excluded.source_id, expires_at=excluded.expires_at,"
        " as_seen=excluded.as_seen, exclusive=excluded.exclusive, shared=excluded.shared",
        (proxy, reason, source_id, str(scope_digest or ""), _now(now), expires_at, as_seen,
         exclusive, int(bool(shared))))
    return proxy


def scope_exclusions(conn, *, scope_digest=DEFAULT_SCOPE, source_id=None, now=None,
                     include_expired=True):
    """Every exclusion of one scope, as plain rows.

    `include_expired=False` drops the rows whose `expires_at` has passed: an
    exclusion that has run out is not stored away, it simply stops applying,
    which is what the column is for.  The order is stable (`created_at`, then
    the address) so two calls return the same list.
    """
    clauses, params = ["scope_digest = ?"], [str(scope_digest or "")]
    if source_id is not None:
        clauses.append("source_id = ?")
        params.append(source_id)
    if not include_expired:
        clauses.append("(expires_at IS NULL OR expires_at > ?)")
        params.append(_now(now))
    return [dict(row) for row in conn.execute(
        "SELECT proxy, reason, source_id, scope_digest, created_at, expires_at, as_seen,"
        " exclusive, shared FROM candidate_scope_exclusion WHERE "
        + " AND ".join(clauses) + " ORDER BY created_at, proxy", params)]


def excluded_addresses(conn, *, scope_digest=DEFAULT_SCOPE, now=None, include_expired=True):
    """Just the addresses one scope hides, as a set a result read can test against.

    This is the primitive the exclusion is applied with: a caller that reads
    `results` or exports it drops these canonical addresses and nothing else,
    so an exclusion cannot remove an address the user did not exclude and
    cannot touch one belonging to another source.
    """
    return frozenset(row["proxy"] for row in scope_exclusions(
        conn, scope_digest=scope_digest, now=now, include_expired=include_expired))


def clear_scope_exclusions(conn, *, source_id=None, scope_digest=DEFAULT_SCOPE):
    """Drop the exclusions of one scope, or of one source inside it.

    Returns how many rows went.  A source that excluded nothing is not an error:
    clearing an exclusion is an undo, and an undo with nothing to undo changed
    nothing.
    """
    clause = "scope_digest = ?"
    params = [str(scope_digest or "")]
    if source_id is not None:
        clause += " AND source_id = ?"
        params.append(source_id)
    return conn.execute(
        f"DELETE FROM candidate_scope_exclusion WHERE {clause}", params).rowcount


def legacy_summary(conn):
    """What the migration moved out of the pre-versioning tables, for the report."""
    def count(table, where="1"):
        if not _table_exists(conn, table):
            return 0
        return int(conn.execute(
            f"SELECT count(*) FROM {_ident(table)} WHERE {where}").fetchone()[0])
    return {
        "candidates": count("candidates"),
        "candidate_seen": count("candidate_seen"),
        "results": count("results"),
        "endpoints": count("endpoints"),
        "legacy_members": count("membership", "origin = 'legacy'"),
        "public_base_members": count("membership", f"collection_id = {_sql_literal(PUBLIC_COLLECTION_ID)}"),
    }

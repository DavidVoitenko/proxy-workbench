"""Device grants for a private subscription: issue, renew, revoke, authorize.

The module keeps an isolated SQLite file at <data>/vpn-grants/grants.sqlite3.
It opens no socket and implements no HTTP server. Integration contract for the
HTTP adapter (everything below raises only VpnError with a fixed code):

    store = GrantStore(data_dir)              # clock=time.time may be injected
    issued = store.issue(selection, available=pool.candidates(), ttl=..., confirm=True)
    token = issued.take()                     # plaintext exists only here, once
    exits = pool.resolve_grant(store, token)  # isolated, every request
    store.status()                            # JSON-safe, no token, no addresses
    store.renew(grant_id, available=pool.candidates(), ttl=...)
    store.revoke(grant_id); store.revoke_all(); store.journal(limit)
    store.activity()                          # per-grant summary, read-only
    store.set_label(grant_id, label, confirm=True)  # local owner only, '' clears
    store.labels()                            # private {grant_id: label}, never log
    store.reset_clock(confirm=True)           # revokes every grant after a clock fault

`selection` uses the vpn_personal shape: [{'id', 'revision', 'storage'}].
`available` is the current candidate list (extra keys ignored). authorize()
raises VpnError('denied') for every refusal; the reason goes to the journal
only. The adapter must rate-limit failed requests and never log the token or
the request URL. The maintenance CLI never accepts or prints a token.
"""
from __future__ import annotations

import argparse
from contextlib import closing, contextmanager, ExitStack
from datetime import datetime, timezone
import hashlib
import hmac
import json
import math
import os
from pathlib import Path
import re
import secrets
import sqlite3
import stat
import threading
import time

from proxy_workbench.base import route_policy
from .. import personal as vpn_personal
from ..exits import VpnError


DAY = 86400
DEFAULT_TTL = 30 * DAY
MIN_TTL = 60
MAX_TTL = 90 * DAY
MAX_ACTIVE = 32
MAX_LABEL = 40
MAX_AVAILABLE = 10_000
JOURNAL_MAX = 256
RETAIN = 30 * DAY
CLOCK_SKEW = 5.0
BUSY_TIMEOUT = 10.0
TOKEN_BYTES = 32
QUIET_AFTER = 3 * DAY

_SCHEMA = 1
_POLICY_SCHEMA = 2
_HOURS_SCHEMA = 3
_DIR = 'vpn-grants'
_FILE = 'grants.sqlite3'
_PREFIX = 'pwg_'
_DOMAIN = b'pwb-vpn-grant-v1\0'
# A v1 writer already running during the migration looks up 32-byte verifiers.
# Keep restricted tokens invisible even to that older lookup.
_RESTRICTED = b'\x02'
_TOKEN = re.compile(r'pwg_[A-Za-z0-9_-]{43}')
_GRANT_ID = re.compile('grt_[0-9a-f]{24}')
# Exclude credential hints and opaque keys even if they use only name characters.
_PRIVATE_LABEL = re.compile(
    r'[a-z0-9-]{24,}|\b(?:localhost|bearer|basic|pwd|sk-)|api[ -]?key|password|passwd|secret|token|парол|токен',
    re.IGNORECASE)
_FIELDS = ('id', 'revision', 'storage')
_REPARSE = getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400)
_DDL = (
    'CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value NOT NULL)',
    """CREATE TABLE IF NOT EXISTS grants(
        id TEXT PRIMARY KEY,
        verifier BLOB NOT NULL UNIQUE,
        selection TEXT NOT NULL,
        state TEXT NOT NULL CHECK (state IN ('active', 'revoked', 'stale')),
        created_at REAL NOT NULL,
        expires_at REAL NOT NULL,
        ended_at REAL,
        renewals INTEGER NOT NULL DEFAULT 0,
        uses INTEGER NOT NULL DEFAULT 0,
        last_used_at REAL)""",
    """CREATE TABLE IF NOT EXISTS grant_labels(
        grant_id TEXT PRIMARY KEY NOT NULL REFERENCES grants(id) ON DELETE CASCADE,
        label TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS journal(
        seq INTEGER PRIMARY KEY AUTOINCREMENT,
        at INTEGER NOT NULL,
        grant_id TEXT,
        event TEXT NOT NULL,
        count INTEGER NOT NULL DEFAULT 1)""",
)
_REASONS = ('owner', 'lost', 'retired', 'expiry')
# Journal rows hold only a time, an opaque grant ID and one of these codes.
EVENTS = frozenset({
    'replaced', 'not_modified', 'write_failed', 'refresh_pending',
    'hours_set', 'hours_cleared',
    'issued', 'renewed', 'revoked', 'revoked_all', 'used', 'sent', 'stale', 'clock_rollback', 'clock_reset',
    'denied_unknown', 'denied_revoked', 'denied_stale', 'denied_expired', 'denied_unavailable',
}) | frozenset(f'{event}_{reason}' for event in ('revoked', 'shortened') for reason in _REASONS)

# Journal codes that mean a device request was refused, with the reported reason.
# 'stale' is logged once, by the request or renewal that saw the changed access.
_DENIALS = {
    'denied_revoked': 'revoked', 'denied_stale': 'stale', 'denied_expired': 'expired',
    'denied_unavailable': 'unavailable', 'stale': 'access_changed',
}


def _verifier(token: str) -> bytes:
    return hashlib.sha256(_DOMAIN + token.encode('ascii')).digest()


def _policy_text(document):
    if document is None:
        return None
    if type(document) is not dict:
        raise VpnError('invalid_policy')
    try:
        normalized = route_policy.Policy(document).document()
        return json.dumps(normalized, separators=(',', ':'))
    except (ValueError, TypeError, RecursionError):
        raise VpnError('invalid_policy') from None


def _policy_digest(grant_id, text, *, direct_proof=None, selection=None):
    data = grant_id.encode('ascii') + b'\0' + text.encode('ascii')
    if direct_proof is not None:
        # A plain destination allowlist cannot represent DIRECT. Bind the grant
        # to its in-memory country plan and exact accesses, including vault proofs.
        # Older readers and ordinary renewals cannot validate this digest.
        if type(direct_proof) is not bytes or len(direct_proof) != 32 or type(selection) is not str:
            raise VpnError('invalid_policy')
        data += b'\0direct-v1\0' + direct_proof + selection.encode('utf-8')
    return hashlib.sha256(data).digest()


def _unrestricted(row):
    return (type(row['verifier']) is bytes and len(row['verifier']) == 32
            and ('destination_policy' not in row.keys() or
                 (row['destination_policy'] is None and row['destination_digest'] is None)))


def _checked_policy(row, *, direct_proof=None):
    if _unrestricted(row):
        if direct_proof is not None:
            raise VpnError('invalid_policy')
        return None
    verifier = row['verifier']
    if (type(verifier) is not bytes or len(verifier) != 33 or not verifier.startswith(_RESTRICTED)
            or 'destination_policy' not in row.keys()):
        raise VpnError('invalid_policy')
    text, digest = row['destination_policy'], row['destination_digest']
    try:
        if (type(digest) is not bytes or type(text) is not str or len(text) > route_policy.MAX_BYTES
                or not hmac.compare_digest(digest, _policy_digest(
                    row['id'], text, direct_proof=direct_proof, selection=row['selection']))):
            raise ValueError
        return route_policy.Policy(text)
    except (ValueError, RecursionError):
        raise VpnError('invalid_policy') from None


def _schema(conn):
    version = conn.execute("SELECT value FROM meta WHERE key='schema'").fetchone()
    columns = {row[1] for row in conn.execute('PRAGMA table_info(grants)')}
    policy = {'destination_policy', 'destination_digest'}
    hours = {'hours_policy', 'hours_revision', 'hours_digest'}
    if version is not None:
        if version[0] == _SCHEMA and columns.isdisjoint(policy | hours):
            return _SCHEMA
        if version[0] == _POLICY_SCHEMA and policy <= columns and columns.isdisjoint(hours):
            return _POLICY_SCHEMA
        if version[0] == _HOURS_SCHEMA and policy | hours <= columns:
            return _HOURS_SCHEMA
    raise VpnError('unsupported_store')


def _upgrade_policies(conn):
    # The first restricted issue upgrades the store in the same transaction.
    # A v1 application must refuse to open grants whose rules it cannot enforce.
    conn.execute('ALTER TABLE grants ADD COLUMN destination_policy TEXT')
    conn.execute('ALTER TABLE grants ADD COLUMN destination_digest BLOB')
    conn.execute("UPDATE meta SET value=? WHERE key='schema'", (_POLICY_SCHEMA,))


def _ttl(value):
    if type(value) not in (int, float) or not MIN_TTL <= value <= MAX_TTL:
        raise VpnError('invalid_ttl')
    return float(value)


def _grant_id(value):
    if type(value) is not str or not _GRANT_ID.fullmatch(value):
        raise VpnError('unknown_grant')
    return value


def _valid_label(value):
    # No URL, IP, email, token separators, controls or invisible formatting.
    return (type(value) is str and 1 <= len(value) <= MAX_LABEL
            and any(c.isalpha() for c in value)
            and all(c.isalpha() or c.isdecimal() or c in ' ()-' for c in value)
            and not _PRIVATE_LABEL.search(value))


def _current(available):
    """Live snapshots carry an extra opaque proof outside the JSON rows."""
    if type(available) not in (list, tuple, vpn_personal._Candidates) or len(available) > MAX_AVAILABLE:
        raise VpnError('invalid_selection')
    current = {}
    for row in available:
        if type(row) is not dict or not row.keys() >= set(_FIELDS):
            raise VpnError('invalid_selection')
        ((key, revision, storage),) = vpn_personal._selection([{name: row[name] for name in _FIELDS}])
        binding = (revision, storage)
        if isinstance(available, vpn_personal._Candidates):
            identity = available.identities.get((key, revision, storage))
            if not identity:
                raise VpnError('invalid_selection')
            binding += (identity,)
        if current.setdefault(key, binding) != binding:
            raise VpnError('invalid_selection')
    return current


def _binding(keys, current):
    """None when every bound access is live, else 'stale' or 'unavailable'."""
    missing = False
    for entry in keys:
        found = current.get(entry[0])
        if found is None:
            missing = True
        elif found != entry[1:]:
            # Also reject old, unbound grants against a live personal pool.
            # Restoring a vault can reuse the same integer revision.
            return 'stale'
    return 'unavailable' if missing else None


def _keys(text):
    return [tuple(row) for row in json.loads(text)]


def _check_dir(path, *, private):
    info = os.lstat(path)
    if not stat.S_ISDIR(info.st_mode) or getattr(info, 'st_file_attributes', 0) & _REPARSE:
        raise VpnError('unsafe_path')
    if os.name == 'posix' and (info.st_uid != os.geteuid() or info.st_mode & (0o077 if private else 0o022)):
        raise VpnError('unsafe_permissions')


@contextmanager
def _database(path, *, create=False, missing_dir='store_unavailable', missing_file='store_unavailable'):
    """Both device stores use the same path and permission checks."""
    if os.name == 'nt':
        from proxy_workbench.base.storage import private_windows as private_storage_windows
        with private_storage_windows.database(
                path, create=create, missing_dir=missing_dir, missing_file=missing_file):
            yield
        return

    root, data = path.parent, path.parent.parent
    missing = missing_dir
    try:
        if create:
            data.mkdir(mode=0o700, parents=True, exist_ok=True)
        _check_dir(data, private=False)
        if create:
            try:
                root.mkdir(mode=0o700)
            except FileExistsError:
                pass
        _check_dir(root, private=True)
        missing = missing_file
        if create:
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0)
            try:
                os.close(os.open(path, flags, 0o600))
            except FileExistsError:
                pass
        info = os.lstat(path)
    except FileNotFoundError:
        raise VpnError(missing) from None
    except OSError:
        raise VpnError('store_unavailable') from None
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or getattr(info, 'st_file_attributes', 0) & _REPARSE):
        raise VpnError('unsafe_path')
    if os.name == 'posix' and (info.st_uid != os.geteuid() or info.st_mode & 0o077):
        raise VpnError('unsafe_permissions')
    yield


def _check_file(path, **options):
    with _database(path, **options):
        pass


@contextmanager
def _connection(path, mode, timeout, *, initialize=False, meter=None):
    with ExitStack() as stack:
        stack.enter_context(_database(path, create=initialize))
        if meter is not None:
            stack.enter_context(_database(meter))
        try:
            conn = sqlite3.connect(path.as_uri() + mode, uri=True, timeout=timeout, isolation_level=None)
        except sqlite3.Error:
            raise VpnError('store_unavailable') from None
        with closing(conn):
            yield conn


class IssuedGrant:
    """The only holder of a plaintext token. take() succeeds exactly once."""

    __slots__ = ('grant', '_token', '_lock')

    def __init__(self, grant: dict, token: str):
        self.grant = grant
        self._token = token
        self._lock = threading.Lock()

    def take(self) -> str:
        with self._lock:
            token, self._token = self._token, None
        if token is None:
            raise VpnError('token_taken')
        return token

    def __repr__(self):
        return f'IssuedGrant(id={self.grant["id"]!r}, token=<hidden>)'

    def __reduce__(self):
        raise TypeError('IssuedGrant cannot be copied or serialized')


class Authorization:
    """A successful check. rows() feeds PersonalPool.approve(); never log it."""

    __slots__ = ('grant_id', 'expires_at', '_keys', '_policy')

    def __init__(self, grant_id, expires_at, keys, policy=None):
        self.grant_id = grant_id
        self.expires_at = expires_at
        self._keys = tuple(keys)
        self._policy = policy

    @property
    def destination_restricted(self) -> bool:
        return self._policy is not None

    def destination_policy(self) -> route_policy.Policy | None:
        """A fresh copy of the exact policy at authorization time, not a liveness check."""
        return route_policy.Policy(self._policy) if self._policy is not None else None

    def rows(self) -> list[dict]:
        return [dict(zip(_FIELDS, key)) for key in self._keys]

    def __repr__(self):
        return f'Authorization(grant_id={self.grant_id!r})'


class GrantStore:
    """Grants for the owner's own devices. Each call opens and commits its own
    SQLite transaction, so revocation by any thread, process or earlier run is
    seen by the very next authorize()."""

    def __init__(self, data, *, clock=time.time, read_only=False, existing_only=False):
        data = Path(data).absolute()
        if '..' in data.parts or str(data).startswith(('//', '\\\\')):
            raise VpnError('unsafe_path')
        self._clock = clock
        self._read_only = read_only
        self._path = data / _DIR / _FILE
        if read_only or existing_only:
            _check_file(self._path, missing_dir='not_created')
            return
        with self._transaction(initialize=True) as conn:
            for statement in _DDL:
                conn.execute(statement)
            conn.execute("INSERT OR IGNORE INTO meta(key, value) VALUES ('schema', ?), ('clock_high', 0.0)",
                         (_SCHEMA,))
            _schema(conn)

    def __repr__(self):
        return 'GrantStore(<private>)'

    def __reduce__(self):
        raise TypeError('GrantStore cannot be serialized')

    # -- storage ---------------------------------------------------------

    @contextmanager
    def _transaction(self, *, write=True, initialize=False, usage=None):
        if self._read_only and write:
            raise VpnError('read_only')
        path = None
        if usage is not None:
            # The only extra database allowed in this transaction is
            # the same workspace's private device accounting ledger.
            from . import usage as device_usage
            path = self._path.parent.parent / device_usage._DIR / device_usage._FILE
            if usage._path != path or write and usage._read_only:
                raise VpnError('unsupported_meter')
        mode = '?mode=ro' if self._read_only else '?mode=rw'
        with _connection(self._path, mode, BUSY_TIMEOUT, initialize=initialize, meter=path) as conn:
            try:
                conn.row_factory = sqlite3.Row
                conn.execute('PRAGMA synchronous=FULL')
                conn.execute('PRAGMA trusted_schema=OFF')
                conn.execute('PRAGMA foreign_keys=ON')
                if usage is not None:
                    before = path.lstat()
                    if before.st_dev != self._path.lstat().st_dev:
                        raise VpnError('unsupported_meter')
                    conn.execute('ATTACH DATABASE ? AS meter', (path.as_uri() + mode,))
                    conn.execute('PRAGMA meter.synchronous=FULL')
                    if not os.path.samestat(before, path.lstat()):
                        raise VpnError('unsupported_meter')
                conn.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
                try:
                    if not initialize:
                        _schema(conn)
                    if usage is not None:
                        # Atomic commits across attached files require disk
                        # rollback journals. Never change a user's journal mode.
                        for database in ('main', 'meter'):
                            if conn.execute(f'PRAGMA {database}.journal_mode').fetchone()[0] not in (
                                    'delete', 'truncate', 'persist'):
                                raise VpnError('unsupported_meter')
                        if (conn.execute("SELECT value FROM meter.meta WHERE key='schema'").fetchone()[0]
                                != device_usage._SCHEMA or conn.execute(
                                    "SELECT 1 FROM main.sqlite_master WHERE lower(name) IN "
                                    "('device_policies','device_journal','sessions','usage_segments')").fetchone()):
                            raise VpnError('unsupported_meter')
                    yield conn
                except BaseException:
                    conn.execute('ROLLBACK')
                    raise
                conn.execute('COMMIT')
            except sqlite3.Error:
                raise VpnError('store_unavailable') from None

    def _now(self):
        value = self._clock()
        if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
            raise VpnError('clock_unavailable')
        return float(value)

    def _tick(self, conn, *, write=True):
        """Effective time never moves backwards, including across restarts."""
        now = self._now()
        high = float(conn.execute("SELECT value FROM meta WHERE key='clock_high'").fetchone()[0])
        if write and now > high:
            conn.execute("UPDATE meta SET value=? WHERE key='clock_high'", (now,))
        return max(now, high), now < high - CLOCK_SKEW

    def _log(self, conn, at, grant_id, event):
        if event not in EVENTS:
            raise VpnError('invalid_event')
        last = conn.execute('SELECT seq, grant_id, event FROM journal ORDER BY seq DESC LIMIT 1').fetchone()
        if last is not None and last['grant_id'] == grant_id and last['event'] == event and event != 'issued':
            # Coalesce repeats so a burst cannot flush the recent history.
            conn.execute('UPDATE journal SET count=count+1, at=? WHERE seq=?', (int(at), last['seq']))
        else:
            conn.execute('INSERT INTO journal(at, grant_id, event) VALUES (?, ?, ?)', (int(at), grant_id, event))
            conn.execute('DELETE FROM journal WHERE seq <= (SELECT MAX(seq) FROM journal) - ?', (JOURNAL_MAX,))

    def _prune(self, conn, now):
        conn.execute("DELETE FROM grants WHERE (state != 'active' AND ended_at < ?) "
                     "OR (state = 'active' AND expires_at < ?)", (now - RETAIN, now - RETAIN))

    @staticmethod
    def _public(row, now):
        state = row['state']
        if state == 'active' and now >= row['expires_at']:
            state = 'expired'
        stamp = (lambda value: None if value is None else int(value))
        result = dict(id=row['id'], state=state, created_at=int(row['created_at']),
                    expires_at=int(row['expires_at']), ended_at=stamp(row['ended_at']),
                    renewals=row['renewals'], uses=row['uses'], last_used_at=stamp(row['last_used_at']),
                    selection=[dict(zip(_FIELDS, key)) for key in _keys(row['selection'])])
        if not _unrestricted(row):
            result['destination_restricted'] = True
        return result

    def _end(self, conn, row, now, state):
        conn.execute("UPDATE grants SET state=?, ended_at=? WHERE id=? AND state='active'", (state, now, row['id']))

    # -- application API -------------------------------------------------

    def issue(self, selection, *, available, ttl=DEFAULT_TTL, confirm=False, destination_policy=None,
              listener_hours=None, direct_proof=None) -> IssuedGrant:
        """Bind a new device token to the exact access IDs and revisions."""
        if confirm is not True:
            raise VpnError('confirmation_required')
        policy = _policy_text(destination_policy)
        keys = vpn_personal._selection(selection)
        if direct_proof is not None and (policy is None or len(keys) < 2):
            raise VpnError('invalid_policy')
        ttl = _ttl(ttl)
        current = _current(available)
        if any(key not in current or current[key][:2] != (rev, storage) for key, rev, storage in keys):
            raise VpnError('invalid_selection')
        keys = [(key, *current[key]) for key, _, _ in keys]
        if listener_hours is not None:
            from . import grant_hours
            if len(keys) != 1 or len(keys[0]) != 4:
                raise VpnError('invalid_selection')
            listener_hours = grant_hours.normalize(listener_hours)
        token = _PREFIX + secrets.token_urlsafe(TOKEN_BYTES)
        grant_id = 'grt_' + secrets.token_hex(12)
        error = None
        with self._transaction() as conn:
            now, rolled = self._tick(conn)
            self._prune(conn, now)
            active = conn.execute("SELECT COUNT(*) FROM grants WHERE state='active' AND expires_at > ?",
                                  (now,)).fetchone()[0]
            if rolled:
                error = 'clock_rollback'
                self._log(conn, now, None, 'clock_rollback')
            elif active >= MAX_ACTIVE:
                error = 'too_many_grants'
            else:
                verifier = _verifier(token)
                if policy is not None:
                    if _schema(conn) == _SCHEMA:
                        _upgrade_policies(conn)
                    verifier = _RESTRICTED + verifier
                selected = json.dumps(sorted(keys))
                conn.execute('INSERT INTO grants(id, verifier, selection, state, created_at, expires_at) '
                             "VALUES (?, ?, ?, 'active', ?, ?)",
                             (grant_id, verifier, selected, now, now + ttl))
                if policy is not None:
                    conn.execute('UPDATE grants SET destination_policy=?, destination_digest=? WHERE id=?',
                                 (policy, _policy_digest(grant_id, policy, direct_proof=direct_proof,
                                                         selection=selected), grant_id))
                if listener_hours is not None:
                    grant_hours.store(conn, grant_id, 0, listener_hours)
                self._log(conn, now, grant_id, 'issued')
                if listener_hours is not None:
                    self._log(conn, now, grant_id, 'hours_set')
                row = conn.execute('SELECT * FROM grants WHERE id=?', (grant_id,)).fetchone()
                public = self._public(row, now)
        if error:
            raise VpnError(error)
        return IssuedGrant(public, token)

    def _active_grant(self, grant_id):
        """One checked row from a fresh transaction. Keep the verifier inside this store."""
        grant_id = _grant_id(grant_id)
        with self._transaction(write=not self._read_only) as conn:
            now, rolled = self._tick(conn, write=not self._read_only)
            row = conn.execute('SELECT * FROM grants WHERE id=?', (grant_id,)).fetchone()
        if row is None:
            raise VpnError('unknown_grant')
        expiry = row['expires_at']
        if (rolled or row['state'] != 'active' or type(expiry) not in (int, float)
                or not math.isfinite(expiry) or now >= expiry):
            raise VpnError('not_active')
        return row

    def listener_snapshot(self, grant_id, expected_key, *, include_hours=False):
        """Read the exact single-access binding and destination rules from the same row."""
        try:
            row = self._active_grant(grant_id)
        except VpnError as exc:
            if exc.code in ('unknown_grant', 'not_active'):
                raise VpnError('denied') from None
            raise
        if _keys(row['selection']) != [expected_key]:
            raise VpnError('denied')
        if include_hours:
            from . import grant_hours
            return float(row['expires_at']), _checked_policy(row), grant_hours.read(row)
        return float(row['expires_at']), _checked_policy(row)

    def destination_policy(self, grant_id, *, direct_proof=None) -> route_policy.Policy | None:
        """Resolve the current rules for an active grant. Only an unrestricted grant returns None."""
        return _checked_policy(self._active_grant(grant_id), direct_proof=direct_proof)

    def authorize(self, token, *, available, direct_proof=None) -> Authorization:
        """Check revocation, expiry and binding on every request; count the use."""
        current = _current(available)
        verifier = _verifier(token) if type(token) is str and _TOKEN.fullmatch(token) else None
        result = None
        with self._transaction() as conn:
            now, rolled = self._tick(conn)
            row = None
            if verifier is not None:
                matches = conn.execute('SELECT * FROM grants WHERE verifier IN (?, ?)',
                                       (verifier, _RESTRICTED + verifier)).fetchall()
                if len(matches) == 1:
                    row = matches[0]
            if row is None or not hmac.compare_digest(row['verifier'][-32:], verifier):
                grant_id, event = None, 'denied_unknown'
            else:
                grant_id = row['id']
                keys = _keys(row['selection'])
                if row['state'] != 'active':
                    event = 'denied_' + row['state']
                elif now >= row['expires_at']:
                    event = 'denied_expired'
                elif rolled:
                    event = 'denied_unavailable'
                else:
                    binding = _binding(keys, current)
                    if binding == 'stale':
                        self._end(conn, row, now, 'stale')
                        event = 'stale'
                    elif binding == 'unavailable':
                        event = 'denied_unavailable'
                    else:
                        try:
                            policy = _checked_policy(row, direct_proof=direct_proof)
                        except VpnError:
                            event = 'denied_unavailable'
                        else:
                            conn.execute('UPDATE grants SET uses=uses+1, last_used_at=? WHERE id=?', (now, grant_id))
                            event = 'used'
                            text = row['destination_policy'] if policy is not None else None
                            result = Authorization(grant_id, int(row['expires_at']), keys, text)
            self._log(conn, now, grant_id, event)
        if result is None:
            raise VpnError('denied')
        return result

    def _still_active(self, grant: Authorization, *, direct_proof=None) -> bool:
        """Check the exact authorization again without recording another use."""
        with self._transaction(write=False) as conn:
            now, rolled = self._tick(conn, write=False)
            row = conn.execute("SELECT * FROM grants WHERE id=? AND state='active' AND expires_at>?",
                               (grant.grant_id, now)).fetchone()
            try:
                if rolled or row is None or tuple(_keys(row['selection'])) != grant._keys:
                    return False
                policy = _checked_policy(row, direct_proof=direct_proof)
                text = row['destination_policy'] if policy is not None else None
                return text == grant._policy
            except VpnError:
                return False

    def renew(self, grant_id, *, available, ttl=DEFAULT_TTL, direct_proof=None) -> dict:
        """Extend an active, unexpired grant to now + ttl. Refused after a clock rollback."""
        grant_id = _grant_id(grant_id)
        ttl = _ttl(ttl)
        current = _current(available)
        error = public = None
        with self._transaction() as conn:
            now, rolled = self._tick(conn)
            row = conn.execute('SELECT * FROM grants WHERE id=?', (grant_id,)).fetchone()
            if rolled:
                error = 'clock_rollback'
                self._log(conn, now, None, 'clock_rollback')
            elif row is None:
                error = 'unknown_grant'
            elif row['state'] != 'active':
                error = 'not_active'
            elif now >= row['expires_at']:
                error = 'expired'
            else:
                _checked_policy(row, direct_proof=direct_proof)
                binding = _binding(_keys(row['selection']), current)
                if binding == 'stale':
                    self._end(conn, row, now, 'stale')
                    self._log(conn, now, grant_id, 'stale')
                    error = 'selection_changed'
                elif binding == 'unavailable':
                    error = 'unavailable'
                else:
                    conn.execute('UPDATE grants SET expires_at=?, renewals=renewals+1 WHERE id=?',
                                 (now + ttl, grant_id))
                    self._log(conn, now, grant_id, 'renewed')
                    public = self._public(conn.execute('SELECT * FROM grants WHERE id=?', (grant_id,)).fetchone(),
                                          now)
        if error:
            raise VpnError(error)
        return public

    def revoke(self, grant_id) -> dict:
        """Idempotent. Once this returns, no authorize() call can succeed."""
        grant_id = _grant_id(grant_id)
        with self._transaction() as conn:
            now, _ = self._tick(conn)
            row = conn.execute('SELECT * FROM grants WHERE id=?', (grant_id,)).fetchone()
            if row is None:
                public = None
            else:
                if row['state'] == 'active':
                    self._end(conn, row, now, 'revoked')
                    self._log(conn, now, grant_id, 'revoked')
                public = self._public(conn.execute('SELECT * FROM grants WHERE id=?', (grant_id,)).fetchone(), now)
        if public is None:
            raise VpnError('unknown_grant')
        return public

    def revoke_all(self) -> int:
        with self._transaction() as conn:
            now, _ = self._tick(conn)
            count = conn.execute("UPDATE grants SET state='revoked', ended_at=? WHERE state='active'",
                                 (now,)).rowcount
            self._log(conn, now, None, 'revoked_all')
        return count

    def batch(self, action, *, reason, ids=None, expires_within_hours=None, until=None, confirm=None):
        """Preview or atomically apply a restriction to exactly the reviewed active grants."""
        return self._batch(action, reason=reason, ids=ids, expires_within_hours=expires_within_hours,
                           until=until, confirm=confirm)

    def _batch(self, action, *, reason, ids=None, expires_within_hours=None, until=None, confirm=None,
               before_commit=None):
        """A local owner panel can also require the same live review at commit time."""
        if (type(action) is not str or action not in ('revoke-batch', 'shorten')
                or type(reason) is not str or reason not in _REASONS):
            raise VpnError('invalid_request')
        applying = confirm is not None
        if applying and (type(confirm) is not str or not re.fullmatch('[0-9a-f]{64}', confirm)):
            raise VpnError('invalid_confirmation')
        if (ids is None) == (expires_within_hours is None):
            raise VpnError('invalid_selection')
        if ids is not None:
            if type(ids) not in (list, tuple) or not 1 <= len(ids) <= MAX_ACTIVE:
                raise VpnError('invalid_selection')
            selected = {_grant_id(key) for key in ids}
            if len(selected) != len(ids):
                raise VpnError('invalid_selection')
        elif (type(expires_within_hours) is not int or
              not 1 <= expires_within_hours <= MAX_TTL // 3600):
            raise VpnError('invalid_threshold')
        if action == 'shorten':
            if ids is None or type(until) is not int:
                raise VpnError('invalid_lifetime')
        elif until is not None:
            raise VpnError('invalid_request')

        # Applying reselects from scratch under BEGIN IMMEDIATE. No journal entry
        # or clock update can commit on a stale preview or partial write.
        with self._transaction(write=applying) as conn:
            now, rolled = self._tick(conn, write=applying)
            if rolled:
                raise VpnError('clock_rollback')
            rows = conn.execute("SELECT * FROM grants WHERE state='active' AND expires_at>? "
                                "ORDER BY id LIMIT ?", (now, MAX_ACTIVE + 1)).fetchall()
            if len(rows) > MAX_ACTIVE:
                raise VpnError('store_unavailable')
            if any(type(row['expires_at']) not in (int, float) or not math.isfinite(row['expires_at'])
                   for row in rows):
                raise VpnError('store_unavailable')
            if ids is not None:
                rows = [row for row in rows if row['id'] in selected]
                if len(rows) != len(selected):
                    raise VpnError('plan_changed' if applying else 'not_active')
            else:
                cutoff = now + expires_within_hours * 3600
                rows = [row for row in rows if row['expires_at'] <= cutoff]

            plan = dict(action=action, reason=reason, expires_within_hours=expires_within_hours,
                        until=until, count=len(rows), grants=[])
            # Include the private binding in the fingerprint, never in the
            # preview. Do not bind unrelated device activity or the wall clock.
            digest = hashlib.sha256(b'pwb-device-restriction-v1\0' + os.fsencode(self._path) + b'\0')
            for row in rows:
                key = _grant_id(row['id'])
                expiry = row['expires_at']
                if (type(row['verifier']) is not bytes or type(row['selection']) is not str
                        or any(type(row[field]) is not int or row[field] < 0 for field in ('uses', 'renewals'))
                        or any(type(row[field]) not in (int, float) or not math.isfinite(row[field])
                               for field in ('created_at', 'last_used_at') if row[field] is not None)):
                    raise VpnError('store_unavailable')
                if until is not None and not now + MIN_TTL <= until < expiry:
                    raise VpnError('plan_changed' if applying else 'invalid_lifetime')
                plan['grants'].append(dict(id=key, expires_at=int(expiry), renewals=row['renewals'],
                                           uses=row['uses'], destination_restricted=not _unrestricted(row)))
                digest.update(hashlib.sha256(row['verifier']).digest())
                digest.update(hashlib.sha256(row['selection'].encode('utf-8')).digest())
                if 'hours_revision' in row.keys():
                    digest.update(str(row['hours_revision']).encode('ascii'))
                if 'destination_policy' in row.keys():
                    for field in ('destination_policy', 'destination_digest'):
                        value = row[field]
                        if type(value) is str:
                            value = value.encode('utf-8')
                        if value is not None and type(value) is not bytes:
                            raise VpnError('store_unavailable')
                        digest.update(hashlib.sha256(value or b'').digest())
                digest.update(json.dumps([row['created_at'], expiry, row['last_used_at']]).encode('ascii'))
            digest.update(json.dumps(plan, sort_keys=True, separators=(',', ':')).encode('ascii'))
            fingerprint = digest.hexdigest()
            if not applying:
                return dict(plan, ok=True, applied=False, confirmation=fingerprint if rows else None)
            if not rows or not hmac.compare_digest(fingerprint, confirm):
                raise VpnError('plan_changed')
            for row in rows:
                if action == 'revoke-batch':
                    self._end(conn, row, now, 'revoked')
                    self._log(conn, now, row['id'], 'revoked_' + reason)
                else:
                    conn.execute('UPDATE grants SET expires_at=? WHERE id=?', (until, row['id']))
                    self._log(conn, now, row['id'], 'shortened_' + reason)
            if before_commit is not None:
                # The SQLite writer lock or a slow journal write can outlast
                # the owner's confirmation. Refusal rolls the whole batch back.
                before_commit()
            return dict(plan, ok=True, applied=True)

    def reset_clock(self, *, confirm=False) -> int:
        """Recover from a wrong future clock: revoke every grant, then trust the current time."""
        if confirm is not True:
            raise VpnError('confirmation_required')
        with self._transaction() as conn:
            now = self._now()
            high = float(conn.execute("SELECT value FROM meta WHERE key='clock_high'").fetchone()[0])
            count = conn.execute("UPDATE grants SET state='revoked', ended_at=? WHERE state='active'",
                                 (max(now, high),)).rowcount
            conn.execute("UPDATE meta SET value=? WHERE key='clock_high'", (now,))
            self._log(conn, now, None, 'clock_reset')
        return count

    def set_label(self, grant_id, label, *, confirm) -> None:
        """Name a retained grant for the local owner. An empty string clears its name."""
        if confirm is not True:
            raise VpnError('confirmation_required')
        grant_id = _grant_id(grant_id)
        if type(label) is not str or (label and not _valid_label(label)):
            raise VpnError('invalid_label')
        with self._transaction() as conn:
            if not conn.execute('SELECT 1 FROM grants WHERE id=?', (grant_id,)).fetchone():
                raise VpnError('unknown_grant')
            if label:
                conn.execute('INSERT INTO grant_labels(grant_id, label) VALUES (?, ?) '
                             'ON CONFLICT(grant_id) DO UPDATE SET label=excluded.label', (grant_id, label.strip(' ')))
            else:
                conn.execute('DELETE FROM grant_labels WHERE grant_id=?', (grant_id,))

    def labels(self) -> dict[str, str]:
        """Private names for the local owner only, including retained inactive grants."""
        with self._transaction(write=False) as conn:
            # Read-only access to an older v1 store must not create a table.
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='grant_labels'").fetchone():
                return {}
            rows = conn.execute('SELECT id, label FROM grants JOIN grant_labels ON id=grant_id')
            return {key: label for key, label in rows
                    if type(key) is str and _GRANT_ID.fullmatch(key) and _valid_label(label)}

    def status(self) -> dict:
        """Ready-made, JSON-safe status: no token, verifier, address or name."""
        with self._transaction(write=False) as conn:
            now, rolled = self._tick(conn, write=False)
            rows = conn.execute('SELECT * FROM grants ORDER BY created_at, id').fetchall()
            grants = [self._public(row, now) for row in rows]
        return dict(grants=grants, active=sum(item['state'] == 'active' for item in grants),
                    limit=MAX_ACTIVE, clock_rollback=rolled)

    def journal(self, limit=50) -> list[dict]:
        if type(limit) is not int or not 1 <= limit <= JOURNAL_MAX:
            raise VpnError('invalid_limit')
        with self._transaction(write=False) as conn:
            rows = conn.execute('SELECT at, grant_id, event, count FROM journal ORDER BY seq DESC LIMIT ?',
                                (limit,)).fetchall()
        return [dict(at=row['at'], grant=row['grant_id'], event=row['event'], count=row['count']) for row in rows]

    def record_delivery(self, grant_id):
        """Record a full HTTP write. Authorization alone is not a delivery."""
        self._record_exchange(grant_id, 'sent')

    def _record_exchange(self, grant_id, event):
        if event not in ('sent', 'not_modified', 'write_failed', 'refresh_pending'):
            raise VpnError('invalid_event')
        if not isinstance(grant_id, str) or not _GRANT_ID.fullmatch(grant_id):
            raise VpnError('invalid_grant')
        with self._transaction() as conn:
            if not conn.execute('SELECT 1 FROM grants WHERE id=? AND uses>0', (grant_id,)).fetchone():
                raise VpnError('invalid_grant')
            now, _ = self._tick(conn)
            self._log(conn, now, grant_id, event)

    def activity(self, *, quiet_after=QUIET_AFTER, deliveries=False) -> dict:
        """Read-only, JSON-safe summary per grant: last success, refusals by reason,
        expiry and whether the bounded journal still covers the whole grant.
        No token, verifier, access ID, revision, storage or address is returned."""
        if type(quiet_after) not in (int, float) or not MIN_TTL <= quiet_after <= MAX_TTL:
            raise VpnError('invalid_threshold')
        with self._transaction(write=False) as conn:
            now, rolled = self._tick(conn, write=False)
            grants = conn.execute('SELECT id, state, created_at, expires_at, ended_at, renewals, uses, last_used_at '
                                  'FROM grants ORDER BY created_at, id').fetchall()
            journal = conn.execute('SELECT seq, at, grant_id, event, count FROM journal ORDER BY seq').fetchall()
        seen = {}
        unknown = dict(count=0, last_at=None)
        for entry in journal:
            if entry['grant_id'] is None:
                if entry['event'] == 'denied_unknown':
                    unknown['count'] += entry['count']
                    unknown['last_at'] = entry['at']
                continue
            history = seen.setdefault(entry['grant_id'], dict(issued=False, denials={}, last_at=None, last=None))
            if entry['event'] == 'issued':
                history['issued'] = True
            if entry['event'] == 'sent':
                history['sent'] = history.get('sent', 0) + entry['count']
                history['sent_at'] = entry['at']
            reason = _DENIALS.get(entry['event'])
            if reason:
                history['denials'][reason] = history['denials'].get(reason, 0) + entry['count']
                # Later sequence numbers are later events, even across a clock reset.
                history['last_at'], history['last'] = entry['at'], reason
        report = []
        for row in grants:
            history = seen.get(row['id'], dict(issued=False, denials={}, last_at=None, last=None))
            expired = now >= row['expires_at']
            state = 'expired' if row['state'] == 'active' and expired else row['state']
            last_used = row['last_used_at']
            idle = int(now - (row['created_at'] if last_used is None else last_used))
            report.append(dict(
                id=row['id'], state=state, created_at=int(row['created_at']), expires_at=int(row['expires_at']),
                ended_at=None if row['ended_at'] is None else int(row['ended_at']), expired=expired,
                renewals=row['renewals'], uses=row['uses'],
                last_success_at=None if last_used is None else int(last_used), idle_for=idle,
                quiet=state == 'active' and idle >= quiet_after,
                denials=dict(sorted(history['denials'].items())), denied=sum(history['denials'].values()),
                last_denied_at=history['last_at'], last_denial=history['last'],
                history_complete=history['issued']))
            if deliveries:
                # The retained log is bounded. An old grant's lifetime uses
                # must never be shown as completed transfers.
                at = history.get('sent_at')
                report[-1].update(sent=int(history.get('sent', 0)), last_sent_at=None if at is None else int(at))
        window = dict(since=journal[0]['at'] if journal else None, entries=len(journal), limit=JOURNAL_MAX,
                      truncated=bool(journal) and journal[0]['seq'] > 1)
        return dict(at=int(now), grants=report, unknown_denials=unknown['count'],
                    last_unknown_denial_at=unknown['last_at'], quiet_after=int(quiet_after),
                    window=window, clock_rollback=rolled)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, '{"code":"invalid_arguments","ok":false}\n')


class _Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest, None) is not None:
            parser.error('duplicate option')
        setattr(namespace, self.dest, values)


def _deadline(value):
    if not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z', value):
        raise ValueError
    return int(datetime.strptime(value, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc).timestamp())


def main(argv=None):
    """Owner maintenance and read-only delivery attention reports."""
    parser = _Parser(description='Device grant maintenance', allow_abbrev=False)
    parser.add_argument('--data', required=True, type=Path)
    commands = parser.add_subparsers(dest='command', required=True, parser_class=_Parser)
    commands.add_parser('status')
    commands.add_parser('activity')
    attention = commands.add_parser('attention', allow_abbrev=False, help='review active device profile deliveries')
    attention.add_argument('--days', type=int, default=3, help='whole days without delivery (1 to 90, default 3)')
    commands.add_parser('journal')
    commands.add_parser('revoke').add_argument('grant_id')
    commands.add_parser('revoke-all')
    hours = commands.add_parser('hours', allow_abbrev=False, help='review and limit one metered personal port')
    hours.add_argument('--id', action=_Once, required=True, help='one active single-access grant ID')
    hours.add_argument('--timezone', action=_Once, help='IANA time zone, required when setting a schedule')
    hours.add_argument('--days', action=_Once, help='all, weekdays, weekend or comma-separated mon through sun')
    hours.add_argument('--window', action=_Once, help='local HH:MM-HH:MM, default 00:00-24:00')
    hours.add_argument('--minutes', action=_Once, type=int, help='total port-open minutes per window, 1 to 1440')
    hours.add_argument('--clear', action='store_true', help='explicitly remove the time restriction')
    hours.add_argument('--confirm', action=_Once, help='apply this exact preview within 120 seconds')
    batch = commands.add_parser('revoke-batch', allow_abbrev=False,
                                help='preview selected revocations or apply the exact preview')
    scope = batch.add_mutually_exclusive_group(required=True)
    scope.add_argument('--id', dest='ids', action='append', help='active grant ID, repeat to select more')
    scope.add_argument('--expires-within-hours', type=int, help='active grants expiring in 1 to 2160 hours')
    shorten = commands.add_parser('shorten', allow_abbrev=False, help='bring active grant deadlines forward')
    shorten.add_argument('--id', dest='ids', action='append', required=True, help='active grant ID, repeatable')
    shorten.add_argument('--until', type=_deadline, required=True, metavar='YYYY-MM-DDTHH:MM:SSZ')
    for sub in (batch, shorten):
        sub.add_argument('--reason', required=True, help='one of ' + ', '.join(_REASONS))
        sub.add_argument('--confirm', metavar='SHA256', help='apply using the confirmation from the preview')
    args = parser.parse_args(argv)
    try:
        if args.command == 'attention':
            from . import device_attention
            result = device_attention.report(args.data, days=args.days)
        elif args.command == 'hours':
            from . import grant_hours
            result = grant_hours.action(args)
        elif args.command in ('revoke-batch', 'shorten'):
            store = GrantStore(args.data, read_only=args.confirm is None, existing_only=True)
            result = store.batch(args.command, reason=args.reason, ids=args.ids, confirm=args.confirm,
                                 expires_within_hours=getattr(args, 'expires_within_hours', None),
                                 until=getattr(args, 'until', None))
        else:
            store = GrantStore(args.data)
            if args.command == 'status':
                result = dict(ok=True, **store.status())
            elif args.command == 'activity':
                result = dict(ok=True, **store.activity())
            elif args.command == 'journal':
                result = dict(ok=True, journal=store.journal(JOURNAL_MAX))
            elif args.command == 'revoke':
                result = dict(ok=True, grant=store.revoke(args.grant_id))
            else:
                result = dict(ok=True, revoked=store.revoke_all())
    except VpnError as exc:
        result = dict(ok=False, code=exc.code)
    print(json.dumps(result, sort_keys=True))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())

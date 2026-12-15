"""One read-only, scope-bound history snapshot for local public listeners."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import threading
import time
from types import SimpleNamespace
import weakref

from . import db, result_stability


REFRESH_SECONDS = 2.0
_shared = weakref.WeakValueDictionary()
_lock = threading.Lock()


def for_folder(data):
    """Reuse work across pool and group refreshes, never across data folders."""
    path = Path(data).absolute() / db.DB_FILENAME
    with _lock:
        cache = _shared.get(path)
        if cache is None:
            cache = _shared[path] = _Cache(path)
        return cache


def _scope(status):
    generation = status.get('generation')
    collection = status.get('collection_id')
    profile = status.get('profile_id') or status.get('profile')
    revision = status.get('profile_revision')
    network = status.get('request_profile_digest') or status.get('network_id') or 'default'
    if (status.get('kind') != 'published' or status.get('reader_state') != 'ok'
            or status.get('state') not in ('complete', 'partial')
            or any(type(value) is not str or not value.strip() for value in (generation, collection, profile, network))
            or type(revision) is not int or not 1 <= revision < 2**63
            or status.get('network_id') not in (None, '', network)
            or status.get('profile') not in (None, profile)):
        return None
    return generation, collection, profile, revision, network


def _read(path, scope, now):
    from . import public_quarantine
    _, collection, profile, revision, network = scope
    wal, shm, journal = (Path(str(path) + suffix) for suffix in ('-wal', '-shm', '-journal'))
    live = wal.is_file()
    if (not path.is_file() or any(item.is_symlink() for item in (path, wal, shm, journal))
            or live != shm.is_file() or journal.exists()):
        return None
    # Match the doctor's read-only policy: immutable only on a settled DB,
    # never ignore committed rows in a live WAL or create missing sidecars.
    uri = path.as_uri() + '?mode=ro' + ('' if live else '&immutable=1')
    with closing(sqlite3.connect(uri, uri=True, timeout=.1)) as conn:
        conn.execute('PRAGMA trusted_schema=OFF')
        conn.execute('PRAGMA query_only=ON')
        conn.execute('BEGIN')
        if db.read_header(conn) != (db.SCHEMA_VERSION, db.APPLICATION_ID):
            return None
        row = conn.execute(
            "SELECT config, id FROM profiles WHERE id IN (?,?) AND revision=? ORDER BY id DESC LIMIT 1",
            (profile, f'{profile}@{revision}', revision)).fetchone()
        config = json.loads(row[0]) if row else None
        if not isinstance(config, dict):
            return None
        if row[1] != profile:
            from . import jobrunner
            config, _, _ = jobrunner._scan_config(SimpleNamespace(data=path.parent), config)
        if not result_stability._transfer(config) or config.get('request_profile_digest') not in (None, '', network):
            return None
        return public_quarantine.deferred_until(
            conn, collection_id=collection, profile_id=profile, profile_revision=revision,
            network_id=network, config=config, now=now)


class _Cache:
    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()
        self.scope = None
        self.deadlines = {}
        self.read_at = None
        self.last_attempt = None
        self.blocked = frozenset()
        self.next_expiry = None
        self.state = 'unavailable'

    def snapshot(self, status):
        """Return immutable addresses, observation state and wall-clock sample time."""
        scope = _scope(status)
        if scope is None:
            return frozenset(), 'unavailable', None
        with self.lock:
            now, elapsed = time.time(), time.monotonic()
            changed = scope != self.scope
            if (changed or self.last_attempt is None or elapsed - self.last_attempt >= REFRESH_SECONDS
                    or self.read_at is not None and now < self.read_at):
                try:
                    deadlines = _read(self.path, scope, now)
                except (sqlite3.Error, OSError, TypeError, ValueError, RecursionError, OverflowError,
                        KeyError, AttributeError):
                    deadlines = None
                if deadlines is not None:
                    self.deadlines, self.read_at = deadlines, now
                    self.state = 'checked'
                else:
                    # An interrupted read cannot lift a known pause early.
                    # Never carry a result across publication boundaries.
                    if changed:
                        self.deadlines, self.read_at = {}, None
                    self.state = 'unavailable'
                self.last_attempt = time.monotonic()
                self.scope = scope
                self.next_expiry = None
                now = time.time()
            if self.next_expiry is None or now >= self.next_expiry:
                self.deadlines = {proxy: until for proxy, until in self.deadlines.items() if until > now}
                self.blocked = frozenset(self.deadlines)
                self.next_expiry = min(self.deadlines.values(), default=float('inf'))
            return self.blocked, self.state, self.read_at

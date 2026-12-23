"""One read-only, scope-bound history snapshot for local public listeners."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import threading
import time
from types import SimpleNamespace
import weakref

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.results import result_stability


REFRESH_SECONDS = 2.0
#: An unchanged history is not read again before this. Only time can change its deadlines, and `snapshot` sees to that.
FULL_SECONDS = 60.0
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


def _read(path, scope, now, known=None):
    """The deadlines and a mark of the history they came from, or no deadlines when it still has the mark `known`."""
    from proxy_workbench.proxies.results import public_quarantine
    _, collection, profile, revision, network = scope
    wal, shm, journal = (Path(str(path) + suffix) for suffix in ('-wal', '-shm', '-journal'))
    live = wal.is_file()
    if (not path.is_file() or any(item.is_symlink() for item in (path, wal, shm, journal))
            or live != shm.is_file() or journal.exists()):
        return None, None
    # Match the doctor's read-only policy: immutable only on a settled DB,
    # never ignore committed rows in a live WAL or create missing sidecars.
    uri = path.as_uri() + '?mode=ro' + ('' if live else '&immutable=1')
    with closing(sqlite3.connect(uri, uri=True, timeout=.1)) as conn:
        conn.execute('PRAGMA trusted_schema=OFF')
        conn.execute('PRAGMA query_only=ON')
        conn.execute('BEGIN')
        if db.read_header(conn) != (db.SCHEMA_VERSION, db.APPLICATION_ID):
            return None, None
        row = conn.execute(
            "SELECT config, id FROM profiles WHERE id IN (?,?) AND revision=? ORDER BY id DESC LIMIT 1",
            (profile, f'{profile}@{revision}', revision)).fetchone()
        # A measurement is added or removed, never changed.
        mark = scope, row, conn.execute('SELECT count(*), max(rowid) FROM observations').fetchone()
        if mark == known:
            return None, mark
        config = json.loads(row[0]) if row else None
        if not isinstance(config, dict):
            return None, None
        if row[1] != profile:
            from proxy_workbench.proxies.jobs import runner as jobrunner
            config, _, _ = jobrunner._scan_config(SimpleNamespace(data=path.parent), config)
        if not result_stability._transfer(config) or config.get('request_profile_digest') not in (None, '', network):
            return None, None
        return public_quarantine.deferred_until(
            conn, collection_id=collection, profile_id=profile, profile_revision=revision,
            network_id=network, config=config, now=now), mark


class _Cache:
    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()
        self.scope = None
        self.deadlines = {}
        self.read_at = None
        self.last_attempt = None
        self.mark, self.full_at = None, float('-inf')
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
            back = self.read_at is not None and now < self.read_at
            if changed or self.last_attempt is None or elapsed - self.last_attempt >= REFRESH_SECONDS or back:
                # A clock set back brings back deadlines that have already been dropped.
                known = self.mark if elapsed - self.full_at < FULL_SECONDS and not back else None
                try:
                    deadlines, mark = _read(self.path, scope, now, known)
                except (sqlite3.Error, OSError, TypeError, ValueError, RecursionError, OverflowError,
                        KeyError, AttributeError):
                    deadlines = mark = None
                if deadlines is not None:
                    self.deadlines, self.read_at = deadlines, now
                    self.state = 'checked'
                    self.mark, self.full_at = mark, elapsed
                elif mark is not None:
                    self.read_at, self.state = now, 'checked'
                else:
                    # An interrupted read cannot lift a known pause early.
                    # Never carry a result across publication boundaries.
                    if changed:
                        self.deadlines, self.read_at, self.mark = {}, None, None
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

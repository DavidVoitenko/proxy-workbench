"""One opt-in account per provider and storage mode. All SQL runs under the desk lock."""
from __future__ import annotations

from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass, field
import hashlib
import hmac
import re
import secrets
import sqlite3
import threading
import time

import httpx

from proxy_workbench.base.storage import db
from ..own import desk as personal
from . import (
    decodo as provider_decodo, iproyal as provider_iproyal, lists as provider_lists,
    sync_pages as provider_sync_pages, adapters as providers,
)
from . import iproyal_residential as royal
from . import oxylabs as oxy
from . import webshare_dedicated as dedicated
from proxy_workbench.base import secrets as vaults


SOURCE = 'webshare'
LABELS = {'webshare': 'Webshare', 'proxycheap': 'Proxy-Cheap', 'proxyseller': 'Proxy-Seller',
          'decodo': 'Decodo', 'iproyal': 'IPRoyal Datacenter', royal.SOURCE: 'IPRoyal Residential',
          oxy.SOURCE: 'Oxylabs', dedicated.SOURCE: 'Webshare Dedicated'}
INTERVAL = 3600
DEFAULT_MINUTES = INTERVAL // 60
MIN_MINUTES = 15
MAX_MINUTES = 1440
STORES = ('session', 'system', 'file')
_FILE_LISTS = ('proxycheap', 'proxyseller', oxy.SOURCE)
_RETRY_CODES = frozenset({'provider_unavailable', 'provider_rate', 'provider_format', 'provider_limit', 'provider_empty'})
_FETCH_CODES = frozenset({
    'provider_format', 'provider_key', 'provider_limit', 'provider_empty', 'provider_rate',
    'decodo_unavailable', 'decodo_exhausted',
    'provider_unavailable', 'provider_conflict', 'invalid_credentials', 'vault_unavailable',
    'preview_expired', 'disconnect_first', 'busy', 'unavailable', 'provider_reduced',
})


def _provider(source):
    # Different list selectors can use the same Webshare API key and quota.
    return SOURCE if source == dedicated.SOURCE else source


def _supports_pages(storage, source):
    return source == SOURCE or (storage == 'file' and source == dedicated.SOURCE)


def _failure(exc):
    if isinstance(exc, personal.PersonalError) and type(exc.code) is str and exc.code in _FETCH_CODES:
        return exc.code
    return 'vault_unavailable' if isinstance(exc, vaults.SecretError) else 'provider_unavailable'


def _timestamp(value):
    return value if type(value) in (int, float) and 0 < value <= 253402300799 else None


def _account_id(storage, source, ref):
    # A connection gets a fresh random local reference on each approval.
    # Never derive a public selector from the credential or expose the reference.
    if type(ref) is str and re.fullmatch(r'sec_[0-9a-f]{32}', ref):
        return hashlib.sha256(f'provider-account/1:{storage}:{source}:{ref}'.encode()).hexdigest()[:32]
    return None


def _rate_deadline(account, now):
    if account and account['failure'] == 'provider_rate':
        until = _timestamp(account['next_sync'])
        if until is not None and until > now:
            return until
    return None


def _rate_error(until):
    error = personal.PersonalError('provider_rate')
    error.retry_at = until
    return error


def _exists(conn):
    return conn is not None and conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='provider_account'").fetchone() is not None


def _setup(conn):
    # Additive extension to the separate private index. No public DB writes.
    if _exists(conn):
        return
    with conn:
        conn.execute('BEGIN IMMEDIATE')
        conn.execute("""CREATE TABLE provider_account(
            source TEXT PRIMARY KEY, ref TEXT UNIQUE NOT NULL, automatic INTEGER NOT NULL,
            last_sync REAL NOT NULL, next_sync REAL NOT NULL, failure TEXT NOT NULL DEFAULT '')""")
        conn.execute("""CREATE TABLE provider_link(
            row_key TEXT PRIMARY KEY, access_id TEXT UNIQUE NOT NULL REFERENCES personal(id) ON DELETE CASCADE,
            provider_country TEXT)""")
        conn.execute('CREATE TABLE provider_cleanup(ref TEXT PRIMARY KEY)')


def _has_schedule(conn):
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='provider_schedule'").fetchone() is not None


def _has_reviews(conn):
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='provider_review'").fetchone() is not None


def _awaiting_review(conn, account):
    # Older indexes record a pending review only as the last error.
    return account['failure'] == 'provider_reduced' or (_has_reviews(conn) and conn.execute(
        'SELECT 1 FROM provider_review WHERE source=?', (account['source'],)).fetchone() is not None)


def _require_review(conn, source):
    conn.execute("""CREATE TABLE IF NOT EXISTS provider_review(
        source TEXT PRIMARY KEY REFERENCES provider_account(source) ON DELETE CASCADE)""")
    conn.execute('INSERT OR IGNORE INTO provider_review VALUES(?)', (source,))


def _accounts(conn, source=None):
    # Keep the original account table readable by existing installations.
    # Passive calendar reads never create the optional settings table.
    if not _exists(conn):
        return iter(())
    columns = 'a.source, a.automatic, a.last_sync, a.next_sync, a.failure, a.ref'
    if _has_schedule(conn):
        query = (f'SELECT {columns}, COALESCE(s.interval_minutes, {DEFAULT_MINUTES}) AS interval_minutes, '
                 's.rate_floor FROM provider_account a LEFT JOIN provider_schedule s ON s.source=a.source')
    else:
        query = f'SELECT {columns}, {DEFAULT_MINUTES} AS interval_minutes, NULL AS rate_floor FROM provider_account a'
    if source is not None:
        return conn.execute(query + ' WHERE a.source=?', (source,))
    return conn.execute(query)


def _account(conn, source=SOURCE):
    return next(_accounts(conn, source), None)


def _minutes(value):
    if type(value) is not int or not MIN_MINUTES <= value <= MAX_MINUTES:
        raise personal.PersonalError('invalid_request')
    return value


def _save_schedule(conn, source, minutes, rate_floor=None):
    # Called inside the same transaction as the corresponding account write.
    conn.execute("""CREATE TABLE IF NOT EXISTS provider_schedule(
        source TEXT PRIMARY KEY REFERENCES provider_account(source) ON DELETE CASCADE,
        interval_minutes INTEGER NOT NULL CHECK(interval_minutes BETWEEN 15 AND 1440),
        rate_floor REAL)""")
    conn.execute("""INSERT INTO provider_schedule(source, interval_minutes, rate_floor) VALUES(?,?,?)
        ON CONFLICT(source) DO UPDATE SET interval_minutes=excluded.interval_minutes,
        rate_floor=excluded.rate_floor""", (source, _minutes(minutes), rate_floor))


def _scheduled_at(account):
    # The original column remains the exact manual retry deadline.
    # A longer chosen interval only postpones the automatic attempt.
    at = account['next_sync']
    if account['failure'] == 'provider_rate' and _timestamp(account['rate_floor']):
        at = max(at, account['rate_floor'])
    return at


def _stamp(conn):
    if conn is None:
        return None
    return conn.total_changes, conn.execute('PRAGMA data_version').fetchone()[0]


def linked(conn):
    if not _exists(conn):
        return {}
    # A user can rename the provider label for grouping or limiting.
    # Only the ownership prefix identifies the adapter, never expose the row key.
    return {access: (country, LABELS.get(key.rpartition(':')[0] or SOURCE))
            for access, country, key in conn.execute(
                'SELECT access_id, provider_country, row_key FROM provider_link')}


def _cleanup(store):
    """Retry failed cleanup on subsequent account operations, never touch live references."""
    conn, vault = store.conn, store.vault
    refs = list(conn.execute("""SELECT ref FROM provider_cleanup c
        WHERE NOT EXISTS (SELECT 1 FROM accesses WHERE secret_ref=c.ref)
        AND NOT EXISTS (SELECT 1 FROM provider_account WHERE ref=c.ref)"""))
    for (ref,) in refs:
        if not re.fullmatch('sec_[0-9a-f]{32}', ref):
            continue
        try:
            if vault.state(ref) is None or vault.delete(ref):
                conn.execute('DELETE FROM provider_cleanup WHERE ref=?', (ref,))
        except vaults.SecretError:
            continue
    return conn.execute('SELECT count(*) FROM provider_cleanup').fetchone()[0]


@dataclass(repr=False)
class _Plan:
    keep: int = 0
    countries: list = field(default_factory=list)
    create: list = field(default_factory=list)
    remove: list = field(default_factory=list)
    skipped: int = 0
    collision_removals: int = 0
    password_only: int = 0
    parameters_only: int = 0
    both: int = 0
    replacement_review: str | None = None
    usage_gb: tuple[float, float | None] | None = None
    require_current: Callable[[], None] | None = None

    def summary(self):
        replaced = sum(bool(old) for _, old in self.create)
        return dict(added=len(self.create) - replaced, changed=replaced, unchanged=self.keep,
                    removed=len(self.remove) - replaced, skipped=self.skipped)

    def review_counts(self, summary):
        # The legacy summary counts unchanged accesses, including label edits.
        # Split those edits out for review without changing sync decisions.
        return dict(before=self.keep + len(self.remove), after=self.keep + len(self.create),
                    missing=summary['removed'] - self.collision_removals,
                    collision_removals=self.collision_removals, password_only=self.password_only,
                    parameters_only=self.parameters_only, both=self.both,
                    country_only=len(self.countries), unchanged=self.keep - len(self.countries))


def _link_key(source, identity):
    # Legacy Webshare keys are SHA-256 hex. Other providers use an explicit
    # prefix so existing vaults need no rewrite or schema migration.
    return identity if source == SOURCE else f'{source}:{identity}'


def _links(conn, source):
    links = {}
    query = 'SELECT row_key,access_id,provider_country FROM provider_link WHERE row_key GLOB ?'
    if source == SOURCE:
        # Legacy Webshare links have no owner prefix.
        query += " OR instr(row_key, ':') <= 1"
    for key, access, country in conn.execute(query, (source + ':*',)):
        owner, _, identity = key.rpartition(':')
        if (owner or SOURCE) == source:
            links[identity] = (access, country)
    return links


def _meter_snapshot(conn, plan):
    """Keep usage and unresolved reservations when a provider rotates credentials."""
    replaced = {prior['id'] for _, prior in plan.create if prior}
    if not replaced:
        return []
    saved = []
    for table, column in (('private_traffic', 'bytes'), ('private_holds', 'ceiling'),
                         ('private_login_identity', 'account_id')):
        if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
            saved.append((table, column, {key: value for key, value in conn.execute(
                f'SELECT id,{column} FROM {table}') if key in replaced}))
    return saved


def _plan_records(conn, wanted, managed):
    # The canonical address index finds every possible login collision,
    # including manual imports and entries owned by other providers. Only
    # moved or missing managed rows still need a lookup by access ID.
    remaining = set(managed)
    size = min(500, conn.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER))
    for column, candidates in (('e.canonical', wanted), ('p.id', remaining)):
        values = list(candidates)
        for offset in range(0, len(values), size):
            batch = values[offset:offset + size]
            marks = ','.join('?' for _ in batch)
            # Finish the SQLite read before any potentially slow keychain
            # call. The enclosing refresh checks the index stamp again.
            records = conn.execute(f'''SELECT p.*, a.mode, a.endpoint_id, a.access_revision,
                    a.secret_ref, e.canonical AS proxy FROM personal p JOIN accesses a ON a.id=p.id
                    JOIN endpoints e ON e.id=a.endpoint_id WHERE {column} IN ({marks})''', batch).fetchall()
            for record in records:
                remaining.discard(record['id'])
                yield record


def _plan(store, rows, source=SOURCE):
    conn = store.conn
    by_key = _links(conn, source)
    managed = {access: key for key, (access, _) in by_key.items()}
    old, manual = {}, set()
    incoming = {row.identity: row.entry for row in rows}
    wanted = {row.entry.endpoint.canonical for row in rows}
    expected = {proxy: db.endpoint_id(proxy) for proxy in wanted}
    for record in _plan_records(conn, wanted, managed):
        # Adapters already normalized each incoming address. Reuse that
        # validation only on an exact canonical string and endpoint ID match.
        # Keep the desk's expiry and revision rules for all other cases.
        status = record['status']
        if (expected.get(record['proxy']) != record['endpoint_id'] or record['expires']
                or record['revision'] != record['access_revision']):
            status = personal._public(record, 'system')['status']
        ref = record['secret_ref']
        if not ref:
            continue
        if status in ('delete_pending', 'unavailable'):
            raise personal.PersonalError('provider_conflict')
        secret = store.vault.get(ref)
        if secret.revision != record['access_revision']:
            raise personal.PersonalError('provider_conflict')
        identity = (record['proxy'], secret.username)
        if record['id'] in managed:
            key = managed[record['id']]
            item = incoming.get(key)
            parameters_changed = item is not None and item.key != identity
            password_changed = item is not None and not hmac.compare_digest(
                secret.password.encode(), item.password.encode())
            old[key] = (record, parameters_changed, password_changed)
        else:
            manual.add(identity)
    if set(by_key) != set(old):
        raise personal.PersonalError('provider_conflict')
    plan = _Plan()
    if source == 'decodo':
        if len(rows) != 1 or rows[0].usage_gb is None:
            raise personal.PersonalError('provider_format')
        if by_key and set(by_key) != set(incoming):
            # A deleted login can be recreated with the same spelling.
            # Do not silently link the old password to a new sub-user.
            raise personal.PersonalError('provider_conflict')
        plan.usage_gb = rows[0].usage_gb
    for row in rows:
        prior = old.get(row.identity)
        if row.entry.key in manual:
            plan.skipped += 1
            if prior:
                plan.collision_removals += 1
        elif prior and not (prior[1] or prior[2]):
            plan.keep += 1
            if row.country != by_key[row.identity][1]:
                plan.countries.append((row.country, _link_key(source, row.identity)))
            del old[row.identity]
        else:
            previous = None
            if prior:
                record, parameters_changed, password_changed = prior
                previous = personal._public(record, 'system')
                if parameters_changed and password_changed:
                    plan.both += 1
                elif parameters_changed:
                    plan.parameters_only += 1
                else:
                    plan.password_only += 1
            plan.create.append((row, previous))
    if not plan.create and not plan.keep:
        raise personal.PersonalError('provider_conflict')
    plan.remove = [(item['id'], item['secret_ref']) for item, _, _ in old.values()]
    return plan


def _apply(store, plan, *, stamp, token=None, automatic=False, credential=None, source=SOURCE,
           interval_minutes=DEFAULT_MINUTES):
    """Stage fresh references before replacing any old identity. No in-place rotation."""
    conn, vault = store.conn, store.vault
    refs = [vaults.new_reference() for _ in plan.create]
    if token is not None:
        key = vaults.new_reference()
        refs.append(key)
    # Durable intent BEFORE writing to an OS store that cannot enumerate its
    # entries. On rollback/crash the next operation can collect orphaned refs.
    staged_stamp = stamp
    if refs:
        with conn:
            conn.execute('BEGIN IMMEDIATE')
            if _stamp(conn) != stamp:
                raise personal.PersonalError('preview_expired')
            conn.executemany('INSERT INTO provider_cleanup VALUES(?)', ((ref,) for ref in refs))
            staged_stamp = _stamp(conn)
    now = time.time()
    try:
        with conn:
            conn.execute('BEGIN IMMEDIATE')
            # A second writer could have committed after the durable intent.
            # The keychain can also change without touching SQLite at all.
            if _stamp(conn) != staged_stamp:
                raise personal.PersonalError('preview_expired')
            if credential is not None:
                account = _account(conn, source)
                if not account or vault.get(account['ref']) != credential:
                    raise personal.PersonalError('provider_conflict')
                interval_minutes = _minutes(account['interval_minutes'])
            next_sync = now + interval_minutes * 60
            if token is not None:
                vault.stage(key, vaults.SecretPayload(source, token, vaults.make_verifier(token)))
                vault.mark_ready(key)
                conn.execute('INSERT INTO provider_account(source,ref,automatic,last_sync,next_sync) VALUES(?,?,?,?,?)',
                             (source, key, automatic, now, next_sync))
                if interval_minutes != DEFAULT_MINUTES:
                    _save_schedule(conn, source, interval_minutes)
            else:
                conn.execute("UPDATE provider_account SET last_sync=?, next_sync=?, failure='' WHERE source=?",
                             (now, next_sync, source))
                if _has_reviews(conn):
                    conn.execute('DELETE FROM provider_review WHERE source=?', (source,))
                if source in _FILE_LISTS and vault.name == 'file':
                    provider_sync_pages.clear_list_retry(conn, source)
            if plan.usage_gb is not None:
                # The last successful reading shares the account transaction.
                # No name, credential, provider ID or response is persisted here.
                conn.execute("""CREATE TABLE IF NOT EXISTS provider_usage_snapshot(
                    source TEXT PRIMARY KEY REFERENCES provider_account(source) ON DELETE CASCADE,
                    used_gb REAL NOT NULL, limit_gb REAL)""")
                conn.execute('INSERT OR REPLACE INTO provider_usage_snapshot VALUES(?,?,?)',
                             (source, *plan.usage_gb))
            if plan.countries:
                conn.executemany('UPDATE provider_link SET provider_country=? WHERE row_key=?', plan.countries)
            if not plan.create and not plan.remove:
                if plan.require_current:
                    plan.require_current()
                return
            pending = vaults.AccessStore(conn, vault, commit=False, ref_factory=iter(refs).__next__)
            meters = _meter_snapshot(conn, plan)
            for access, ref in plan.remove:
                conn.execute('INSERT INTO provider_cleanup VALUES(?)', (ref,))
                conn.execute('DELETE FROM personal WHERE id=?', (access,))
                conn.execute('DELETE FROM accesses WHERE id=?', (access,))
            for record, prior in plan.create:
                item = record.entry
                endpoint_id = db.upsert_endpoint(conn, item.endpoint.canonical)
                access = pending.create(endpoint_id, item.endpoint.scheme, username=item.username,
                                        password=item.password)
                metadata = ((prior['provider'], prior['note'], prior['expires'], prior['limit_mb'])
                            if prior else (LABELS[source], '', '', 0))
                conn.execute('INSERT INTO personal(id,revision,provider,note,expires,limit_mb) VALUES(?,?,?,?,?,?)',
                             (access.id, access.access_revision, *metadata))
                if prior:
                    for table, field, amounts in meters:
                        if prior['id'] in amounts:
                            conn.execute(f'INSERT INTO {table}(id,{field}) VALUES(?,?)',
                                         (access.id, amounts[prior['id']]))
                conn.execute('INSERT INTO provider_link VALUES(?,?,?)', (_link_key(source, record.identity), access.id, record.country))
                if plan.replacement_review:
                    from . import replacement as provider_replacement
                    provider_replacement.observe_change(conn, plan.replacement_review, record, access, now)
            if plan.require_current:
                plan.require_current()
            pending.finish_pending()
            conn.executemany('DELETE FROM provider_cleanup WHERE ref=?', ((ref,) for ref in refs))
            conn.execute('DELETE FROM endpoints WHERE NOT EXISTS (SELECT 1 FROM accesses WHERE endpoint_id=endpoints.id)')
    finally:
        _cleanup(store)


@dataclass(repr=False)
class _Preview:
    ticket: str
    deadline: float
    storage: str
    source: str
    token: str | None
    stamp: tuple
    plan: _Plan
    credential: vaults.SecretPayload | None = None


@dataclass
class _Batch:
    run: int
    total: int
    state: str = 'running'
    updated: int = 0
    review: int = 0
    failed: int = 0
    skipped: int = 0
    retry: bool = False
    failures: dict = field(default_factory=dict, repr=False)
    cancel: threading.Event = field(default_factory=threading.Event, repr=False)

    def public(self):
        return dict(run=self.run, state=self.state, total=self.total, updated=self.updated,
                    review=self.review, failed=self.failed, skipped=self.skipped)


@dataclass
class _ScheduledReads:
    deadline: float
    stamps: dict
    failures: dict = field(default_factory=dict, repr=False)

    def check_time(self):
        # Use the adapters' transport timeout path so interrupted encrypted
        # downloads can still save an eligible prefix.
        if time.monotonic() >= self.deadline:
            raise httpx.ReadTimeout('deadline')


class Sync:
    def __init__(self, desk, *, transport=None):
        self.desk = desk
        self.transport = transport
        self.preview = self.expiry = self.timer = None
        self.busy = False
        self._batch = None
        self._scheduled_reads = None
        # A timer can contribute failures without replacing the last manual
        # batch in the calendar. Keep only the latest offer per account.
        self._retry_run = 0
        self._failures = {}
        self._selection_nonce = secrets.token_bytes(32)
        self._pages = {}
        self._decodo_retries = {}
        self._file_attempt = {source: secrets.token_bytes(16) for source in (SOURCE, dedicated.SOURCE)}
        # A preview has no saved account. Match retries in this desk only,
        # without retaining the submitted API key or a reusable fingerprint.
        self._pause_secret = secrets.token_bytes(32)
        self._pauses = {}

    def _forget(self):
        if 'file' not in self.desk._db:
            self._discard_pages('file')
            self._decodo_retries.pop('file', None)
        if self.expiry:
            self.expiry.cancel()
        self.expiry = self.preview = None

    def _expire(self, ticket):
        with self.desk.lock:
            if self.preview and self.preview.ticket == ticket:
                self._forget()

    def close(self):
        if self._batch:
            self._batch.cancel.set()
        for storage in tuple(self._pages):
            self._discard_pages(storage)
        self._forget()
        self._pauses.clear()
        self._failures.clear()
        self._decodo_retries.clear()
        if self.timer:
            self.timer.cancel()
            self.timer = None

    def start(self):
        with self.desk.lock:
            # Loading configuration does not request the OS vault.
            if self.desk.path.exists() and 'system' not in self.desk._db:
                self.desk._db['system'] = personal._connect(self.desk.path)
            self._schedule()

    def _due(self, account, storage, now):
        # Even another provider's write to this index invalidates a review
        # ticket. Let the user decide before starting a background refresh.
        at = _scheduled_at(account)
        if self.preview and self.preview.storage == storage:
            at = max(at, now + self.preview.deadline - time.monotonic())
        return at

    def _scheduled(self, now):
        for storage, conn in self.desk._db.items():
            for account in _accounts(conn):
                source = account['source']
                if (source in LABELS and account['automatic'] == 1 and _timestamp(account['next_sync'])
                        and type(account['interval_minutes']) is int
                        and MIN_MINUTES <= account['interval_minutes'] <= MAX_MINUTES):
                    yield self._due(account, storage, now), storage, source, account

    def _schedule(self):
        if self.timer:
            self.timer.cancel()
            self.timer = None
        if self.desk.closed or self.busy:
            return
        now = time.time()
        at = min((item[0] for item in self._scheduled(now)), default=None)
        if at is not None:
            delay = min(MAX_MINUTES * 60, max(2, at - now))
            self.timer = threading.Timer(delay, self._tick, args=())
            self.timer.daemon = True
            self.timer.start()

    def _tick(self):
        with self.desk.lock:
            if self.desk.closed or threading.current_thread() is not self.timer:
                return
            self.timer = None
            if self.busy:
                return
            now = time.time()
            # The timer can wake long after its original deadline. Take at
            # most one account per provider, even across storage modes, so
            # a shared API key cannot race its own Retry-After.
            due = {}
            for at, mode, name, account in sorted(self._scheduled(now)):
                if at <= now:
                    due.setdefault(_provider(name), (mode, name, account))
            queue = list(due.values())
            group = self._begin_parallel(queue)

        def refresh(mode, name, account):
            try:
                self._fetch(mode, None, scheduled=True, source=name, expected=account, group=group)
            except Exception:
                # No exception from the HTTP stack or vault may reach stderr.
                pass

        try:
            if group:
                self._read_parallel(queue, refresh)
            elif queue:
                refresh(*queue[0])
        finally:
            with self.desk.lock:
                if group:
                    if group.failures and not self.desk.closed:
                        self._retry_run += 1
                        self._failures.update(group.failures)
                    self._scheduled_reads = None
                    self.busy = False
                if not self.desk.closed and not self.timer:
                    self._schedule()

    def _begin_parallel(self, queue):
        # Called under the desk lock. Keep same-provider accounts serial
        # even across storage modes, since they can share a provider hold.
        if (len(queue) < 2 or self.desk.running or self.desk.closed
                or len({_provider(source) for _, source, _ in queue}) != len(queue)):
            return None
        stores = {self.desk._db[mode] for mode, _, _ in queue if mode in self.desk._db}
        group = _ScheduledReads(time.monotonic() + 30, {conn: _stamp(conn) for conn in stores})
        self._scheduled_reads = group
        self.busy = True
        return group

    @staticmethod
    def _read_parallel(queue, refresh):
        """One worker per distinct provider, including this thread."""
        workers = []
        try:
            for item in queue[1:]:
                worker = threading.Thread(target=refresh, args=item, daemon=True)
                try:
                    worker.start()
                except RuntimeError:
                    # The untouched account keeps its existing schedule.
                    continue
                workers.append(worker)
            refresh(*queue[0])
        finally:
            for worker in workers:
                worker.join()

    @contextmanager
    def _writing(self, storage):
        with self.desk.lock:
            group = self._scheduled_reads
            conn = self.desk._db.get(storage)
            if not group or conn not in group.stamps:
                yield
                return
            # Only credit changes made inside this locked provider operation.
            # Preserve the original PRAGMA data_version and any mismatch in
            # total_changes from a non-provider write between operations.
            before = conn.total_changes
            try:
                yield
            finally:
                if self.desk._db.get(storage) is conn:
                    total, version = group.stamps[conn]
                    group.stamps[conn] = total + (conn.total_changes - before), version

    def _discard_pages(self, storage):
        pages = self._pages.pop(storage, None)
        if pages is not None:
            pages.cancel.set()

    def _begin_pages(self, storage, store, account, payload, key_proof):
        # File checkpoints belong to the encrypted file and credential,
        # independent of this unlock. Other stores remain session-only.
        source = account['source']
        if storage == 'file' and source == dedicated.SOURCE:
            proof = provider_sync_pages._account_binding(store, account, payload, b'websharededicated/pages/1')
            return self._restore_pages(store, account, proof)
        if storage == 'file':
            store.vault.require_current(store.vault.unlock_id)
            binding = hmac.new(payload.password.encode(), b'webshare/pages/1' + store.vault.header, 'sha256')
            binding.update(repr((payload.verifier, payload.revision)).encode())
        else:
            binding = hmac.new(self._pause_secret, key_proof, 'sha256')
            binding.update(repr((id(store.conn), id(store.vault), getattr(store.vault, 'unlock_id', None),
                                 getattr(payload, 'revision', None))).encode())
        binding.update(repr((storage, account['ref'], account['last_sync'])).encode())
        for record in store.conn.execute("""SELECT l.row_key,l.access_id,p.revision,a.access_revision,
                a.endpoint_id,a.secret_ref FROM provider_link l JOIN personal p ON p.id=l.access_id
                JOIN accesses a ON a.id=l.access_id WHERE instr(l.row_key, ':')=0 ORDER BY l.row_key"""):
            binding.update(repr(tuple(record)).encode())
        proof = binding.digest()
        if storage == 'file':
            return self._restore_pages(store, account, proof)
        pages = self._pages.get(storage)
        if pages is not None and not hmac.compare_digest(pages.binding, proof):
            self._discard_pages(storage)
            raise personal.PersonalError('provider_conflict')
        if pages is None:
            pages = providers.WebsharePages(proof, _account_id(storage, SOURCE, account['ref']))
            self._pages[storage] = pages
        else:
            pages.begin()
        return pages

    def _restore_pages(self, store, account, proof):
        source = account['source']
        pages = provider_sync_pages.restore(store, source, proof, _account_id('file', source, account['ref']))
        self._file_attempt[source] = secrets.token_bytes(16)
        # Webshare accounts always download serially, even in a parallel batch.
        self._pages['file'] = pages
        return pages

    def _page_status(self, storage, source, ref):
        if not _supports_pages(storage, source):
            return None
        pages = self._pages.get(storage)
        if pages and pages.account_id == _account_id(storage, source, ref):
            return pages.public()
        if storage == 'file' and self.desk._file:
            return provider_sync_pages.public(self.desk._db['file'], source, self.desk._file.unlock_id,
                                              self._file_attempt[source])
        return None

    def _show_progress(self, item, ref):
        progress = self._page_status(item['storage'], item['source'], ref)
        if progress:
            if progress['state'] == 'paused':
                progress['can_discard'] = not (self.busy or self.desk.running)
                progress['can_resume'] = progress['can_discard'] and not item.get('rate_limited_until')
            item['sync_progress'] = progress

    def _reset_pages(self, storage, source, body):
        if (not _supports_pages(storage, source) or set(body) != {'source', 'storage', 'progress_id', 'confirm'}
                or body['confirm'] is not True or type(body['progress_id']) is not str):
            raise personal.PersonalError('invalid_request')
        with self._writing(storage):
            pages = self._pages.get(storage)
            account = _account(self.desk._db.get(storage), source)
            current = account and self._page_status(storage, source, account['ref'])
            if (self.desk.closed or not current or current['state'] == 'cancelling'
                    or body['progress_id'] != current['progress_id']):
                raise personal.PersonalError('preview_expired')
            if current['state'] == 'paused':
                # A refresh may already have claimed this checkpoint before
                # opening the vault. Never let a reset turn it into a fresh run.
                if self.busy or self.desk.running:
                    raise personal.PersonalError('busy')
                self._discard_pages(storage)
            else:
                # Keep the stop visible until the in-flight response closes.
                pages.cancel.set()
            if storage == 'file':
                provider_sync_pages.clear(self.desk._db[storage], source)
                self.desk._save_file()
            self._failures.pop((storage, source), None)
            return dict(reset=True)

    def _status(self, storage, source=SOURCE):
        conn = self.desk._db.get(storage)
        account = _account(conn, source)
        status = dict(storage=storage, source=source, connected=bool(account), busy=self.busy,
                      file_unlocked=self.desk._file is not None,
                      system_available=self.desk._vault('system') is not None, pending_cleanup=0)
        if _exists(conn):
            status['pending_cleanup'] = conn.execute('SELECT COUNT(*) FROM provider_cleanup').fetchone()[0]
        if account:
            links = _links(conn, source)
            if source == 'iproyal':
                protocol = next(iter(links), '').partition('.')[0]
                if protocol in provider_iproyal.PROTOCOLS:
                    status['protocol'] = protocol
            status.update(automatic=bool(account['automatic']), last_sync=account['last_sync'],
                          interval_minutes=_minutes(account['interval_minutes']),
                          next_sync=_scheduled_at(account) if account['automatic'] else None,
                          error=account['failure'] if account['failure'] in _FETCH_CODES else '',
                          count=len(links))
            if status['error'] == 'provider_rate':
                until = _rate_deadline(account, time.time())
                if until is None:
                    status['error'] = ''
                else:
                    status['rate_limited_until'] = until
            if source == royal.SOURCE:
                protocol = next(iter(links), '').partition('.')[0]
                if protocol in royal.PORTS:
                    status['gateway'] = f'{protocol}://{royal.GATEWAY}:{royal.PORTS[protocol]}'
            if source == 'decodo' and conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='provider_usage_snapshot'").fetchone():
                usage = conn.execute('SELECT used_gb,limit_gb FROM provider_usage_snapshot WHERE source=?',
                                     (source,)).fetchone()
                if usage:
                    status['usage_gb'] = dict(used=usage[0], limit=usage[1])
            self._show_progress(status, account['ref'])
        return status

    def _selection_id(self, accounts):
        # A read-only calendar doesn't allocate tickets. The same eligible
        # snapshot is valid across tabs until a batch consumes it.
        eligible = sorted((key, due) for key, due in accounts if key)
        if eligible:
            return hmac.digest(self._selection_nonce, repr(eligible).encode(), 'sha256').hex()
        return None

    def calendar(self, connections):
        """One passive snapshot under the desk lock. Never resolve a vault reference."""
        now = time.time()
        busy = self.busy or self.desk.running
        items = []
        for storage in STORES:
            conn = connections.get(storage)
            if not _exists(conn):
                continue
            # A passive read may use a separate read-only tuple connection.
            for source, automatic, last, due, failure, ref, minutes, rate_floor in _accounts(conn):
                if source not in LABELS:
                    continue
                automatic = automatic == 1
                due = _timestamp(due)
                error = failure if failure in _FETCH_CODES else ''
                account = dict(next_sync=due, failure=error, rate_floor=rate_floor)
                until = _rate_deadline(account, now)
                if error == 'provider_rate' and due and until is None:
                    error = ''
                manual = None if busy else now
                if error == 'provider_rate':
                    manual = until
                scheduled = self._due(account, storage, now) if automatic and due else None
                items.append(dict(source=source, storage=storage, connected=True, automatic=automatic,
                                  interval_minutes=_minutes(minutes),
                                  account_id=_account_id(storage, source, ref),
                                  last_sync=_timestamp(last), next_sync=scheduled, manual_at=manual,
                                  available_now=manual == now, overdue=scheduled is not None and scheduled < now,
                                  rate_limited_until=until, error=error))
                self._show_progress(items[-1], ref)
        # Never publish a key identifier, even for an unsaved preview. A
        # rejected retry does not add a row or move the original deadline.
        for until, storage, source in self._pauses.values():
            if storage is None or until <= now or storage not in connections:
                continue
            items.append(dict(source=source, storage=storage, connected=False, automatic=False,
                              last_sync=None, next_sync=None, manual_at=until, available_now=False,
                              overdue=False, rate_limited_until=until, error='provider_rate'))

        def earliest(field):
            return min((r[field] for r in items if r[field] is not None), default=None)

        items.sort(key=lambda r: (r['next_sync'] or r['manual_at'] or float('inf'), r['source'], r['storage']))
        selection_id = None if busy else self._selection_id(
            (r['account_id'], r['next_sync']) for r in items if r['overdue'])
        retry = None if busy else self._retry_offer(self._retry_queue(connections, now))
        return dict(as_of=now, busy=busy, items=items, next_manual_at=earliest('manual_at'), retry=retry,
                    selection_id=selection_id,
                    batch=self._batch.public() if self._batch else None,
                    next_sync=earliest('next_sync'), available_now=sum(r['available_now'] for r in items),
                    overdue=sum(r['overdue'] for r in items),
                    paused=sum(r['rate_limited_until'] is not None for r in items),
                    file_locked=self.desk._file is None and self.desk._file_status()['exists'])

    def _retryable(self, account, storage, now):
        # A manual retry can precede the next hourly tick, never a provider
        # hold or an open review of the same store.
        return (account is not None and account['automatic'] == 1
                and account['failure'] in _RETRY_CODES and _timestamp(account['next_sync']) is not None
                and _rate_deadline(account, now) is None
                and not (self.preview and self.preview.storage == storage
                         and self.preview.deadline > time.monotonic()))

    def _retry_queue(self, connections, now):
        queue = []
        for (storage, source), previous in self._failures.items():
            conn = connections.get(storage)
            account = _account(conn, source)
            if (self._retryable(account, storage, now) and previous == (
                    _account_id(storage, source, account['ref']), account['last_sync'],
                    account['next_sync'], account['failure']) and not _awaiting_review(conn, account)):
                queue.append((storage, source, account))
        return queue

    def _retry_offer(self, queue):
        if not queue:
            return None
        ids = [self._failures[storage, source][0] for storage, source, _ in queue]
        return dict(run=self._retry_run, account_ids=ids,
                    retry_id=self._selection_id((key, ('retry', self._retry_run)) for key in ids))

    def _overdue(self, account, storage, now):
        return (account is not None and account['automatic'] == 1
                and _timestamp(account['next_sync']) is not None and self._due(account, storage, now) < now)

    def _batch_action(self, action, body):
        with self.desk.lock:
            if self.desk.closed:
                raise personal.PersonalError('unavailable')
            if action == 'provider-cancel-overdue':
                batch = self._batch
                if (set(body) != {'run'} or type(body['run']) is not int
                        or not batch or body['run'] != batch.run):
                    raise personal.PersonalError('invalid_request')
                if batch.state == 'running':
                    batch.state = 'cancelling'
                    batch.cancel.set()
                return batch.public()
            retry = action == 'provider-retry-failed'
            selected = None
            if retry:
                if (set(body) - {'confirm', 'run', 'retry_id'} or type(body.get('run')) is not int
                        or type(body.get('retry_id')) is not str or not re.fullmatch('[0-9a-f]{64}', body['retry_id'])):
                    raise personal.PersonalError('invalid_selection')
            elif action == 'provider-refresh-selected':
                requested = body.get('account_ids')
                snapshot = body.get('selection_id')
                if (set(body) - {'confirm', 'account_ids', 'selection_id'}
                        or type(snapshot) is not str or not re.fullmatch('[0-9a-f]{64}', snapshot)
                        or type(requested) is not list or not 1 <= len(requested) <= len(STORES) * len(LABELS)):
                    raise personal.PersonalError('invalid_selection')
                selected = tuple(requested)
                if (not selected or any(type(key) is not str or not re.fullmatch('[0-9a-f]{32}', key)
                                        for key in selected)
                        or len(set(selected)) != len(selected)):
                    raise personal.PersonalError('invalid_selection')
            elif set(body) - {'confirm'}:
                raise personal.PersonalError('invalid_request')
            if body.get('confirm') is not True:
                raise personal.PersonalError('confirmation_required')
            if self.busy or self.desk.running:
                raise personal.PersonalError('busy')
            if retry:
                queue = self._retry_queue(self.desk._db, time.time())
                offer = self._retry_offer(queue)
                if (not offer or body['run'] != offer['run']
                        or not hmac.compare_digest(body['retry_id'], offer['retry_id'])):
                    raise personal.PersonalError('invalid_selection')
                return self._start_batch(queue, retry=True)
            if 'system' not in self.desk._db and self.desk.path.exists():
                if selected is not None:
                    # Reject stale requests on a cold desk without arming timers.
                    view = self.desk.handle('provider-calendar', {})
                    if (snapshot != view['selection_id'] or
                            not set(selected) <= {r['account_id'] for r in view['items'] if r['overdue']}):
                        raise personal.PersonalError('invalid_selection')
                self.start()
            # Freeze only the existing scheduled accounts. Recheck each row
            # just before use, including its private reference and deadline.
            now = time.time()
            queue = []
            for storage, conn in self.desk._db.items():
                for source in LABELS:
                    account = _account(conn, source)
                    if self._overdue(account, storage, now):
                        queue.append((storage, source, account))
            if selected is not None:
                eligible = {_account_id(s, p, a['ref']): (s, p, a) for s, p, a in queue}
                current = self._selection_id((key, self._due(row[2], row[0], now)) for key, row in eligible.items())
                if not current or not hmac.compare_digest(snapshot, current) or not set(selected) <= eligible.keys():
                    raise personal.PersonalError('invalid_selection')
                queue = [eligible[key] for key in selected]
            return self._start_batch(queue)

    def _start_batch(self, queue, *, retry=False):
        """Start under the desk lock, consuming either kind of confirmation."""
        queue.sort(key=lambda item: (_scheduled_at(item[2]), item[0], item[1]))
        self._selection_nonce = secrets.token_bytes(32)
        self._retry_run += 1
        batch = self._batch = _Batch(self._retry_run, len(queue), retry=retry)
        if not queue:
            batch.state = 'completed'
            return batch.public()
        self.busy = True
        self._schedule()  # Disarm the timer for the entire batch.
        try:
            threading.Thread(target=self._refresh_overdue, args=(batch, queue), daemon=True).start()
        except RuntimeError:
            self.busy = False
            self._batch = None
            self._schedule()
            raise personal.PersonalError('unavailable') from None
        return batch.public()

    def _refresh_overdue(self, batch, queue):
        group = None

        def refresh(storage, source, account):
            try:
                result = self._fetch(storage, None, scheduled=True, source=source, batch=batch,
                                     expected=account, group=group)
                outcome = 'updated' if result is not None else 'skipped'
            except Exception as exc:
                code = _failure(exc)
                outcome = 'review' if code == 'provider_reduced' else 'failed'
            with self.desk.lock:
                setattr(batch, outcome, getattr(batch, outcome) + 1)

        try:
            if batch.retry:
                with self.desk.lock:
                    group = self._begin_parallel(queue)
            if group:
                self._read_parallel(queue, refresh)
            else:
                for item in queue:
                    if batch.cancel.is_set():
                        break
                    refresh(*item)
        finally:
            with self.desk.lock:
                if group:
                    self._scheduled_reads = None
                batch.skipped = batch.total - batch.updated - batch.review - batch.failed
                batch.state = 'cancelled' if batch.cancel.is_set() else 'completed'
                if batch.state == 'completed' and not self.desk.closed:
                    self._failures.update(batch.failures)
                self.busy = False
                self._schedule()

    def _ready(self, plan):
        if self.desk.running:
            raise personal.PersonalError('busy')
        if self.desk.listener and any(k == self.desk.listener.access_id for k, _ in plan.remove):
            raise personal.PersonalError('disconnect_first')

    def _fetch(self, storage, key, *, scheduled=False, source=SOURCE, batch=None, expected=None, progress_id=None,
               group=None):
        with self.desk.lock:
            if self.desk.closed:
                raise personal.PersonalError('unavailable')
            conn = self.desk._db.get(storage)
            account = _account(conn, source)
            # A running fetch re-arms the timer in its finally block. Updating
            # next_sync here would make its own database snapshot stale.
            now = time.time()
            if group:
                if conn not in group.stamps or _stamp(conn) != group.stamps[conn]:
                    return
                group.check_time()
            if batch is not None:
                eligible = self._retryable if batch.retry else self._overdue
                if (batch is not self._batch or batch.cancel.is_set() or self.desk.running
                        or account != expected or not eligible(account, storage, now)
                        or (batch.retry and _awaiting_review(conn, account))):
                    return
            elif group:
                if self.desk.running or account != expected or self._due(account, storage, now) > now:
                    return
            elif scheduled and (self.busy or not account or not account['automatic']
                                or self._due(account, storage, now) > now):
                return
            elif self.busy or self.desk.running:
                if scheduled:
                    # A local reschedule after a provider pause must not turn
                    # the extra minute into a new provider-imposed pause.
                    conn.execute("""UPDATE provider_account SET next_sync=?,
                        failure=CASE WHEN failure='provider_rate' THEN '' ELSE failure END
                        WHERE source=?""", (now + 60, source))
                raise personal.PersonalError('busy')
            if progress_id is not None:
                current = account and self._page_status(storage, source, account['ref'])
                if (not current or current['state'] != 'paused' or current['progress_id'] != progress_id
                        or providers.ADAPTERS[source] not in (providers.webshare, dedicated.dedicated)):
                    raise personal.PersonalError('preview_expired')
            if bool(account) != (key is None):
                raise personal.PersonalError('provider_conflict')
            until = _rate_deadline(account, now)
            if until is not None:
                raise _rate_error(until)
            period = _minutes(account['interval_minutes']) * 60 if account else INTERVAL
            if account:
                # A subsequent manual or scheduled attempt supersedes the
                # old failure even if its own result has the same timestamp.
                self._failures.pop((storage, source), None)
            self.busy = True
        pause_key = pause_until = None
        contacted = False
        pages = decodo_retry = list_proof = list_prefix = None
        resuming_list = False
        try:
            with self._writing(storage):
                if self.desk.closed:
                    raise personal.PersonalError('unavailable')
                store = self.desk._store(storage)
                conn = store.conn
                if (batch or group) and (store.vault.locked or getattr(store.vault, 'expired', False)):
                    raise personal.PersonalError('vault_unavailable')
                if group and (conn not in group.stamps or _stamp(conn) != group.stamps[conn]
                              or _account(conn, source) != expected):
                    return
                _setup(conn)
                _cleanup(store)
                if account:
                    payload = store.vault.get(account['ref'])
                    if payload.username != source or not payload.matches(payload.password):
                        if storage == 'file' and _supports_pages(storage, source):
                            provider_sync_pages.clear(conn, source)
                        raise personal.PersonalError('provider_conflict')
                    key = payload.password
                    if storage == 'file' and source in _FILE_LISTS:
                        if _account(conn, source) != account:
                            raise personal.PersonalError('provider_conflict')
                        list_proof, resuming_list, list_prefix = provider_sync_pages.begin_list(store, account, payload)
                # Share the hold across proxy logins using the same API key.
                composite = source in ('proxycheap', 'decodo', royal.SOURCE, oxy.SOURCE, dedicated.SOURCE)
                api_key = key.partition('\n')[0] if composite else key
                key_bytes = api_key.encode('utf-8', 'surrogatepass')
                pause_key = _provider(source), hmac.digest(self._pause_secret, key_bytes, 'sha256')
                now = time.time()
                self._pauses = {k: pause for k, pause in self._pauses.items() if pause[0] > now}
                # A restart clears the in-memory hold. Check the other saved
                # Webshare plan only on an authorized read of this same file.
                if storage == 'file' and _provider(source) == SOURCE and pause_key not in self._pauses:
                    peer = _account(conn, dedicated.SOURCE if source == SOURCE else SOURCE)
                    until = _rate_deadline(peer, now)
                    if until:
                        peer_key = store.vault.get(peer['ref']).password.partition('\n')[0]
                        if hmac.compare_digest(peer_key.encode(), key_bytes):
                            self._pauses[pause_key] = (until, None, peer['source'])
                if pause_key in self._pauses:
                    pause_until, preview_storage, _ = self._pauses[pause_key]
                    if not account and preview_storage is None:
                        self._pauses[pause_key] = (pause_until, storage, source)
                    raise personal.PersonalError('provider_rate')
                if group and not batch and (_account(conn, source) != expected or self._due(account, storage, now) > now):
                    return
                if batch and (batch.cancel.is_set() or _account(conn, source) != expected
                              or not eligible(account, storage, time.time())):
                    return
                stamp = _stamp(conn)
                # Only network adapters receive the HTTP transport.
                adapter = provider_iproyal.iproyal if source == 'iproyal' else providers.ADAPTERS[source]
                if progress_id is not None and _account(conn, source) != account:
                    raise personal.PersonalError('preview_expired')
                if account and _supports_pages(storage, source) and adapter in (providers.webshare, dedicated.dedicated):
                    if _account(conn, source) != account:
                        raise personal.PersonalError('provider_conflict')
                    if storage != 'file' and batch and batch.retry:
                        self._discard_pages(storage)
                    pages = self._begin_pages(storage, store, account, payload, pause_key[1])
                elif source == 'decodo' and account and adapter is provider_decodo.decodo:
                    # Bind to this connection and the entire credential, including
                    # the chosen sub-user. A key alone may cover several logins.
                    if storage == 'file':
                        if _account(conn, source) != account:
                            raise personal.PersonalError('provider_conflict')
                        decodo_retry = provider_sync_pages.restore_gateway(store, account, payload)
                    else:
                        context = (storage, account['ref'], account['last_sync'], payload.revision, key)
                        binding = hmac.digest(self._pause_secret, repr(context).encode(), 'sha256')
                        decodo_retry = self._decodo_retries.pop(storage, None)
                        if decodo_retry is None or not hmac.compare_digest(decodo_retry.binding, binding):
                            decodo_retry = provider_decodo.GatewayRetry(binding)
            # Do not keep the GUI lock while waiting for an external service.
            options = {'data': self.desk.path.parent} if source == 'iproyal' else {'transport': self.transport}

            def is_cancelled():
                return (self.desk.closed or (batch is not None and batch.cancel.is_set())
                        or (pages is not None and pages.cancel.is_set()))

            def stop_reading():
                if is_cancelled():
                    return True
                if group:
                    group.check_time()
                return False

            if adapter in (providers.webshare, provider_lists.proxycheap, provider_lists.proxyseller,
                           provider_decodo.decodo, provider_iproyal.iproyal, royal.residential, oxy.oxylabs,
                           dedicated.dedicated):
                options['cancelled'] = stop_reading
            if decodo_retry or (list_proof is not None and adapter in (
                    provider_lists.proxycheap, provider_lists.proxyseller, oxy.oxylabs)):
                def checkpoint_list_state(prefix=None, *, save=True):
                    nonlocal stamp
                    with self._writing(storage):
                        if (is_cancelled() or self.desk._db.get(storage) is not conn
                                or _stamp(conn) != (group.stamps[conn] if group else stamp)):
                            raise personal.PersonalError('preview_expired')
                        if store.vault.get(account['ref']) != payload:
                            raise personal.PersonalError('provider_conflict')
                        if storage == 'file':
                            store.vault.require_current(store.vault.unlock_id)
                            if save:
                                if decodo_retry:
                                    provider_sync_pages.save_gateway(conn, decodo_retry)
                                else:
                                    provider_sync_pages.save_list_prefix(store, account, payload, list_proof, prefix)
                                stamp = _stamp(conn)
                                self.desk._save_file()

                if decodo_retry:
                    options['retry'] = decodo_retry
                else:
                    options['prefix'] = list_prefix
                options['checkpoint'] = checkpoint_list_state
            if pages:
                options['resume'] = pages
                if storage == 'file':
                    def checkpoint(*, save=True):
                        nonlocal stamp
                        with self._writing(storage):
                            if (is_cancelled() or self.desk._db.get(storage) is not conn
                                    or _stamp(conn) != (group.stamps[conn] if group else stamp)):
                                raise personal.PersonalError('preview_expired')
                            if store.vault.get(account['ref']) != payload:
                                raise personal.PersonalError('provider_conflict')
                            if not save:
                                store.vault.require_current(store.vault.unlock_id)
                                return
                            provider_sync_pages.save(conn, source, pages)
                            stamp = _stamp(conn)
                            self.desk._save_file()

                    pages.checkpoint = checkpoint
            try:
                if group:
                    group.check_time()
                contacted = True
                rows = adapter(key, **options)
            finally:
                if pages:
                    pages.checkpoint = None
            with self._writing(storage):
                if (batch and batch.cancel.is_set()) or (pages and pages.cancel.is_set()):
                    raise personal.PersonalError('unavailable')
                if group:
                    group.check_time()
                    stamp = group.stamps[conn]
                if self.desk.closed or self.desk._db.get(storage) is not conn or _stamp(conn) != stamp:
                    raise personal.PersonalError('preview_expired')
                if pages and self._pages.get(storage) is pages:
                    del self._pages[storage]
                if pages and storage == 'file':
                    provider_sync_pages.clear(conn, source)
                    stamp = _stamp(conn)
                if list_prefix:
                    provider_sync_pages.clear_list_prefix(conn, source)
                    stamp = _stamp(conn)
                if decodo_retry and storage == 'file':
                    provider_sync_pages.clear_gateway(conn)
                    stamp = _stamp(conn)
                require_current = None
                if source == 'iproyal':
                    rows, require_current = rows
                residential = None
                if source == royal.SOURCE:
                    residential = dict(count=len(rows.rows), empty=rows.exhausted)
                    rows = rows.rows
                plan = _plan(store, rows, source)
                plan.require_current = require_current
                self._ready(plan)
                # Only a complete, validated direct list can link a submission
                # to a single change. Never use a prefix or skipped records.
                if (storage == 'system' and pages and pages.expected == len(rows) and not plan.skipped
                        and len(plan.remove) == len(plan.create) == 1):
                    from . import replacement as provider_replacement
                    plan.replacement_review = provider_replacement.pending_review(conn, plan.remove[0][0])
                # Reject stale previews too, before displaying proposed
                # changes. The in-transaction check in _apply is still needed.
                if _stamp(conn) != stamp:
                    raise personal.PersonalError('preview_expired')
                if account and store.vault.get(account['ref']) != payload:
                    raise personal.PersonalError('provider_conflict')
                # Without a declared count even a well-formed response can
                # drop an ID and add another, leaving the total unchanged.
                summary = plan.summary()
                review = account and summary['removed'] > 0 and (
                    batch is not None or _awaiting_review(conn, account)
                    or (pages and pages.public()['pages'] > 1)
                    or source in ('proxycheap', 'proxyseller', 'iproyal', royal.SOURCE) or summary['removed'] > summary['added'])
                # A reused ID can point to a new endpoint or login. Those
                # changes replace local accesses even with zero missing IDs.
                if account and summary['changed'] and (
                        source in ('proxyseller', 'decodo', royal.SOURCE)
                        or (source == 'proxycheap' and storage == 'file'
                            and (resuming_list or account['failure'] == 'provider_rate' or _awaiting_review(conn, account)))):
                    review = True
                # Oxylabs proxy logins are supplied locally. Even an addition
                # would send one to a new address the owner has not approved.
                # Dedicated plans also require approval for every change.
                if account and source in (oxy.SOURCE, dedicated.SOURCE) and (plan.create or plan.remove or plan.countries):
                    review = True
                if review and scheduled:
                    raise personal.PersonalError('provider_reduced')
                if review and not _awaiting_review(conn, account):
                    # Closing the manual review or losing its ticket must not
                    # let a later single-page refresh silently remove an ID.
                    with conn:
                        conn.execute('BEGIN IMMEDIATE')
                        if _stamp(conn) != stamp:
                            raise personal.PersonalError('preview_expired')
                        _require_review(conn, source)
                        stamp = _stamp(conn)
                if account and not review:
                    _apply(store, plan, stamp=stamp, credential=payload, source=source)
                    if batch or group:
                        return summary
                    return dict(self._status(storage, source), busy=False, **summary)
                self._forget()
                ticket = secrets.token_urlsafe(32)
                ttl = personal.PREVIEW_SECONDS
                self.preview = _Preview(ticket, time.monotonic() + ttl, storage, source,
                                        None if account else key, stamp, plan, payload if account else None)
                self.expiry = threading.Timer(ttl, self._expire, args=(ticket,))
                self.expiry.daemon = True
                self.expiry.start()
                if review:
                    summary['review_counts'] = plan.review_counts(summary)
                if residential is not None:
                    summary['residential'] = residential
                return dict(ticket=ticket, review=bool(review), **summary)
        except Exception as exc:
            code = _failure(exc)
            with self._writing(storage):
                if storage == 'file' and self.desk._db.get(storage) is not conn:
                    # A failed seal relocks the file. Do not write to a closed
                    # connection or a later unlock from this in-flight fetch.
                    if isinstance(exc, personal.PersonalError) and exc.code in (
                            'vault_changed', 'vault_size', 'vault_write', 'invalid_record', 'invalid_storage'):
                        raise personal.PersonalError(exc.code) from None
                    raise personal.PersonalError('vault_unavailable') from None
                cancelled = (batch and batch.cancel.is_set()) or (pages and pages.cancel.is_set())
                if cancelled or code not in ('provider_unavailable', 'provider_rate'):
                    if decodo_retry and storage == 'file':
                        provider_sync_pages.clear_gateway(conn)
                    if list_prefix:
                        provider_sync_pages.clear_list_prefix(conn, source)
                if pages and self._pages.get(storage) is pages:
                    paused = not cancelled and code in ('provider_unavailable', 'provider_rate') and pages.pause()
                    if not paused or storage == 'file':
                        del self._pages[storage]
                    else:
                        # An in-flight stop must not double as consent to discard or resume.
                        pages.progress_id = secrets.token_hex(16)
                    if not paused and storage == 'file':
                        provider_sync_pages.clear(conn, source)
                if cancelled and code != 'provider_rate':
                    # Do not let the timer immediately repeat a request that
                    # was already sent. Untouched accounts keep their dates.
                    if contacted and not self.desk.closed:
                        conn.execute("""UPDATE provider_account SET next_sync=max(next_sync, ?),
                            failure=CASE WHEN failure='provider_rate' THEN '' ELSE failure END
                            WHERE ref=? AND next_sync=? AND automatic=1 AND failure=?""",
                            (time.time() + period, account['ref'], account['next_sync'], account['failure']))
                    if batch:
                        return
                    if self.desk.closed:
                        raise personal.PersonalError('unavailable') from None
                    return dict(self._status(storage, source), busy=False, cancelled=True)
                if not self.desk.closed:
                    # An existing pause is absolute. A blocked attempt must
                    # never restart the hour or erase a longer server delay.
                    failed_at = time.time()
                    next_sync = pause_until if pause_until is not None else failed_at + period
                    if pause_key is not None and isinstance(exc, provider_lists.ProviderRate):
                        # Only HTTP 429 carries a local minimum. A 503 pause
                        # always has an explicit deadline from the provider.
                        failed_at = max(failed_at, exc.received_at)
                        next_sync = exc.retry_at
                        if exc.status_code == 429:
                            next_sync = max(failed_at + INTERVAL, next_sync or 0)
                        pause_until = next_sync
                        self._pauses[pause_key] = (next_sync, None if account else storage, source)
                    if account:
                        # Another desk can write a newer schedule while the
                        # controller lock is released for the request. A stale
                        # result may only extend an existing provider wait.
                        with conn:
                            conn.execute('BEGIN IMMEDIATE')
                            current = _account(conn, source)
                            saved = conn.execute("""UPDATE provider_account SET failure=?,next_sync=?
                                WHERE ref=? AND (? OR
                                    (?='provider_rate' AND (failure!='provider_rate' OR next_sync<?)))""",
                                (code, next_sync, account['ref'], current == account, code, next_sync))
                            # A later outage must not turn a pending removal into
                            # an automatic replacement. Preserve it independently
                            # of the latest error and any provider retry deadline.
                            if saved.rowcount and current['failure'] == 'provider_reduced' and code != 'provider_reduced':
                                _require_review(conn, source)
                            if saved.rowcount and code == 'provider_rate':
                                if list_proof is not None:
                                    provider_sync_pages.save_list_retry(conn, source, list_proof)
                                # Even the default interval can outlast a short
                                # outage. A locally blocked attempt starts no new period.
                                minutes = current['interval_minutes']
                                floor = failed_at + minutes * 60
                                if isinstance(exc, provider_lists.ProviderRate) and floor > next_sync:
                                    _save_schedule(conn, source, minutes, floor)
                                elif _has_schedule(conn):
                                    conn.execute('UPDATE provider_schedule SET rate_floor=NULL WHERE source=?', (source,))
                        if (storage != 'file' and decodo_retry and decodo_retry.pending and saved.rowcount and not cancelled
                                and current == account and code in ('provider_unavailable', 'provider_rate')):
                            self._decodo_retries[storage] = decodo_retry
                        if ((batch or group) and not cancelled and contacted and saved.rowcount and current == account
                                and code in _RETRY_CODES
                                and not _awaiting_review(conn, account)):
                            key_id = _account_id(storage, source, account['ref'])
                            if key_id:
                                failures = batch.failures if batch else group.failures
                                failures[storage, source] = (key_id, account['last_sync'], next_sync, code)
                        if not saved.rowcount and pause_key is not None:
                            current = _account(conn, source)
                            until = _rate_deadline(current, time.time())
                            if until and current['ref'] == account['ref']:
                                pause_until = until
                                self._pauses[pause_key] = (until, None, source)
            if code == 'provider_rate' and pause_until is not None:
                raise _rate_error(pause_until) from None
            raise personal.PersonalError(code) from None
        finally:
            with self.desk.lock:
                if batch is None and not group:
                    self.busy = False
                if storage == 'file' and not self.desk.closed and self.desk._db.get(storage) is conn:
                    self.desk._save_file()
                if batch is None and not group:
                    self._schedule()

    def _configure(self, conn, source, account, body):
        previous = _minutes(account['interval_minutes'])
        minutes = _minutes(body.get('interval_minutes', previous))
        automatic = body.get('automatic', bool(account['automatic']))
        if automatic == bool(account['automatic']) and minutes == previous:
            return
        with conn:
            conn.execute('BEGIN IMMEDIATE')
            if _account(conn, source) != account:
                raise personal.PersonalError('provider_conflict')
            if minutes != previous:
                now = time.time()
                next_sync = now + minutes * 60
                # Preserve the real provider deadline independently of a
                # shorter or longer schedule chosen during its hold.
                limited = _rate_deadline(account, now) is not None
                _save_schedule(conn, source, minutes, next_sync if limited else None)
                if not limited:
                    conn.execute("""UPDATE provider_account SET next_sync=?,
                        failure=CASE WHEN failure='provider_rate' THEN '' ELSE failure END
                        WHERE source=?""", (next_sync, source))
            if automatic != bool(account['automatic']):
                conn.execute('UPDATE provider_account SET automatic=? WHERE source=?', (automatic, source))
        self._selection_nonce = secrets.token_bytes(32)
        self._failures.pop((body['storage'], source), None)

    def handle(self, action, body):
        if 'interval_minutes' in body:
            if action not in ('provider-connect', 'provider-configure'):
                raise personal.PersonalError('invalid_request')
            _minutes(body['interval_minutes'])
        if action in ('provider-refresh-overdue', 'provider-refresh-selected', 'provider-cancel-overdue',
                      'provider-retry-failed'):
            return self._batch_action(action, body)
        source = body.get('source', SOURCE)
        if not isinstance(source, str) or source not in LABELS:
            raise personal.PersonalError('invalid_request')
        storage = body.get('storage')
        if storage not in STORES:
            raise personal.PersonalError('select_storage')
        if action == 'provider-reset-pages':
            return self._reset_pages(storage, source, body)
        if action == 'provider-preview':
            # A replacement preview invalidates the first approval even if
            # the new key is malformed or its request never succeeds.
            with self.desk.lock:
                if self.busy:
                    raise personal.PersonalError('busy')
                self._forget()
            if source == 'iproyal':
                if set(body) != {'storage', 'source', 'protocol'}:
                    raise personal.PersonalError('invalid_request')
                return self._fetch(storage, provider_iproyal.binding(body['protocol']), source=source)
            if source == dedicated.SOURCE:
                if set(body) != {'storage', 'source', 'key', 'plan_id'}:
                    raise personal.PersonalError('invalid_request')
                return self._fetch(storage, dedicated.credentials(body['key'], body['plan_id']), source=source)
            if 'plan_id' in body:
                raise personal.PersonalError('invalid_request')
            if source == oxy.SOURCE:
                if set(body) != {'storage', 'source', *oxy.FIELDS}:
                    raise personal.PersonalError('invalid_request')
                key = oxy.credentials(*(body[name] for name in oxy.FIELDS))
                return self._fetch(storage, key, source=source)
            if not isinstance(body.get('key'), str):
                raise personal.PersonalError('provider_key')
            key = body['key']
            if source == royal.SOURCE:
                if set(body) != {'storage', 'source', 'key', 'protocol'}:
                    raise personal.PersonalError('invalid_request')
                key = royal.credentials(key, body['protocol'])
            elif source == 'decodo':
                if set(body) != {'storage', 'source', 'key', 'username', 'secret'}:
                    raise personal.PersonalError('invalid_request')
                key = provider_decodo.credentials(key, body['username'], body['secret'])
            elif 'username' in body:
                raise personal.PersonalError('invalid_request')
            elif source == 'proxycheap':
                key = provider_lists.credentials(key, body.get('secret'))
            elif 'secret' in body:
                raise personal.PersonalError('invalid_request')
            return self._fetch(storage, key, source=source)
        if action == 'provider-refresh':
            if set(body) - {'source', 'storage'}:
                if (not _supports_pages(storage, source) or set(body) != {'source', 'storage', 'progress_id', 'confirm'}
                        or body['confirm'] is not True or type(body['progress_id']) is not str
                        or not re.fullmatch('[0-9a-f]{32}', body['progress_id'])):
                    raise personal.PersonalError('invalid_request')
                return self._fetch(storage, None, source=source, progress_id=body['progress_id'])
            return self._fetch(storage, None, source=source)
        if ('key' in body or 'secret' in body or 'username' in body or 'protocol' in body or 'plan_id' in body
                or (source in ('iproyal', royal.SOURCE, oxy.SOURCE, dedicated.SOURCE) and set(body) - {
                    'source', 'storage', 'confirm', 'ticket', 'automatic', 'interval_minutes'})):
            # Confirmation consumes exactly the key bound to its ticket.
            if action in ('provider-connect', 'provider-apply'):
                with self.desk.lock:
                    self._expire(body.get('ticket'))
            raise personal.PersonalError('invalid_request')
        with self.desk.lock:
            if self.desk.closed:
                raise personal.PersonalError('unavailable')
            if action == 'provider-status':
                return self._status(storage, source)
            if action == 'provider-discard':
                if self.preview and self.preview.storage == storage and self.preview.source == source:
                    self._expire(body.get('ticket'))
                return {}
            if self.busy or self.desk.running:
                raise personal.PersonalError('busy')
            automatic = body.get('automatic', False)
            if type(automatic) is not bool or body.get('confirm') is not True:
                raise personal.PersonalError('confirmation_required')
            if action in ('provider-connect', 'provider-apply'):
                pending, ticket = self.preview, body.get('ticket')
                updating = action == 'provider-apply'
                if (not pending or storage != pending.storage or pending.source != source
                        or updating != (pending.credential is not None)
                        or not isinstance(ticket, str)
                        or not ticket.isascii() or not hmac.compare_digest(ticket, pending.ticket)):
                    raise personal.PersonalError('preview_expired')
                self._forget()
                store = self.desk._store(storage)
                if (time.monotonic() >= pending.deadline or _stamp(store.conn) != pending.stamp
                        or bool(_account(store.conn, source)) != updating):
                    raise personal.PersonalError('preview_expired')
                self._ready(pending.plan)
                if pending.plan.require_current:
                    pending.plan.require_current()
                try:
                    _apply(store, pending.plan, stamp=pending.stamp, token=pending.token, automatic=automatic,
                           source=source, credential=pending.credential,
                           interval_minutes=body.get('interval_minutes', DEFAULT_MINUTES))
                except Exception as exc:
                    raise personal.PersonalError(_failure(exc)) from None
                if storage == 'file':
                    self.desk._save_file()
                self._schedule()
                return dict(self._status(storage, source), **pending.plan.summary())
            conn = self.desk._db.get(storage)
            account = _account(conn, source)
            if action == 'provider-cleanup' and _exists(conn):
                _cleanup(self.desk._store(storage))
                if storage == 'file':
                    self.desk._save_file()
                return self._status(storage, source)
            if not account:
                raise personal.PersonalError('provider_conflict')
            if action == 'provider-disconnect':
                with conn:
                    conn.execute('BEGIN IMMEDIATE')
                    if _account(conn, source) != account:
                        raise personal.PersonalError('provider_conflict')
                    conn.execute('INSERT INTO provider_cleanup VALUES(?)', (account['ref'],))
                    conn.executemany('DELETE FROM provider_link WHERE access_id=?',
                                     ((access,) for access, _ in _links(conn, source).values()))
                    conn.execute('DELETE FROM provider_account WHERE source=?', (source,))
                self._failures.pop((storage, source), None)
                if source == SOURCE:
                    self._discard_pages(storage)
                if source == 'decodo':
                    self._decodo_retries.pop(storage, None)
                if self.desk._vault(storage):
                    _cleanup(self.desk._store(storage))
            elif action == 'provider-configure':
                self._configure(conn, source, account, body)
            else:
                raise personal.PersonalError('invalid_request')
            if storage == 'file':
                self.desk._save_file()
            self._schedule()
            return self._status(storage, source)

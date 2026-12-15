"""One opt-in Webshare account per storage mode. All SQL runs under the desk lock."""
from __future__ import annotations

from dataclasses import dataclass, field
import hmac
import re
import secrets
import threading
import time

from . import db, personal, providers, secrets as vaults


SOURCE = 'webshare'
INTERVAL = 3600
STORES = ('session', 'system', 'file')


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


def _account(conn):
    return conn.execute('SELECT * FROM provider_account WHERE source=?', (SOURCE,)).fetchone() if _exists(conn) else None


def _stamp(conn):
    if conn is None:
        return None
    return conn.total_changes, conn.execute('PRAGMA data_version').fetchone()[0]


def linked(conn):
    if not _exists(conn):
        return {}
    return dict(conn.execute('SELECT access_id, provider_country FROM provider_link'))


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
    keep: list = field(default_factory=list)
    create: list = field(default_factory=list)
    remove: list = field(default_factory=list)
    skipped: int = 0

    def summary(self):
        replaced = sum(bool(old) for _, old in self.create)
        return dict(added=len(self.create) - replaced, changed=replaced, unchanged=len(self.keep),
                    removed=len(self.remove) - replaced, skipped=self.skipped)


def _plan(store, rows):
    conn = store.conn
    by_key = dict(conn.execute('SELECT row_key,access_id FROM provider_link'))
    managed = {access: key for key, access in by_key.items()}
    old, manual = {}, set()
    wanted = {row.entry.endpoint.canonical for row in rows}
    for record in personal._records(conn):
        if record['id'] not in managed and record['proxy'] not in wanted:
            continue
        entry = personal._public(record, 'system')
        access = store.require(entry['id'])
        if not access.secret_ref:
            continue
        if entry['status'] in ('delete_pending', 'unavailable'):
            raise personal.PersonalError('provider_conflict')
        secret = store.vault.get(access.secret_ref)
        if secret.revision != access.access_revision:
            raise personal.PersonalError('provider_conflict')
        identity = (entry['proxy'], secret.username)
        if access.id in managed:
            old[managed[access.id]] = (entry, identity, secret.password, access.secret_ref)
        else:
            manual.add(identity)
    if set(by_key) != set(old):
        raise personal.PersonalError('provider_conflict')
    plan = _Plan()
    for row in rows:
        prior = old.get(row.identity)
        if row.entry.key in manual:
            plan.skipped += 1
        elif (prior and row.entry.key == prior[1] and
              hmac.compare_digest(prior[2].encode(), row.entry.password.encode())):
            plan.keep.append((row.country, row.identity))
            del old[row.identity]
        else:
            plan.create.append((row, prior[0] if prior else None))
    if not plan.create and not plan.keep:
        raise personal.PersonalError('provider_conflict')
    plan.remove = [(item['id'], ref) for item, _, _, ref in old.values()]
    return plan


def _apply(store, plan, *, token=None, automatic=False):
    """Stage fresh references before replacing any old identity. No in-place rotation."""
    conn, vault = store.conn, store.vault
    _cleanup(store)
    refs = [vaults.new_reference() for _ in plan.create]
    if token is not None:
        key = vaults.new_reference()
        refs.append(key)
    # Durable intent BEFORE writing to an OS store that cannot enumerate its
    # entries. On rollback/crash the next operation can collect orphaned refs.
    with conn:
        conn.execute('BEGIN IMMEDIATE')
        conn.executemany('INSERT INTO provider_cleanup VALUES(?)', ((ref,) for ref in refs))
    pending = vaults.AccessStore(conn, vault, commit=False, ref_factory=iter(refs).__next__)
    now = time.time()
    try:
        with conn:
            conn.execute('BEGIN IMMEDIATE')
            if token is not None:
                vault.stage(key, vaults.SecretPayload(SOURCE, token, vaults.make_verifier(token)))
                vault.mark_ready(key)
                conn.execute('INSERT INTO provider_account(source,ref,automatic,last_sync,next_sync) VALUES(?,?,?,?,?)',
                             (SOURCE, key, automatic, now, now + INTERVAL))
            else:
                conn.execute("UPDATE provider_account SET last_sync=?, next_sync=?, failure='' WHERE source=?",
                             (now, now + INTERVAL, SOURCE))
            for access, ref in plan.remove:
                conn.execute('INSERT INTO provider_cleanup VALUES(?)', (ref,))
                conn.execute('DELETE FROM personal WHERE id=?', (access,))
                conn.execute('DELETE FROM accesses WHERE id=?', (access,))
            conn.executemany('UPDATE provider_link SET provider_country=? WHERE row_key=?', plan.keep)
            for record, prior in plan.create:
                item = record.entry
                endpoint_id = db.upsert_endpoint(conn, item.endpoint.canonical)
                access = pending.create(endpoint_id, item.endpoint.scheme, username=item.username,
                                        password=item.password)
                metadata = ((prior['provider'], prior['note'], prior['expires'], prior['limit_mb'])
                            if prior else ('Webshare', '', '', 0))
                conn.execute('INSERT INTO personal(id,revision,provider,note,expires,limit_mb) VALUES(?,?,?,?,?,?)',
                             (access.id, access.access_revision, *metadata))
                conn.execute('INSERT INTO provider_link VALUES(?,?,?)', (record.identity, access.id, record.country))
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
    token: str
    stamp: tuple
    plan: _Plan

class Sync:
    def __init__(self, desk, *, transport=None):
        self.desk = desk
        self.transport = transport
        self.preview = self.expiry = self.timer = None
        self.busy = False

    def _forget(self):
        if self.expiry:
            self.expiry.cancel()
        self.expiry = self.preview = None

    def _expire(self, ticket):
        with self.desk.lock:
            if self.preview and self.preview.ticket == ticket:
                self._forget()

    def close(self):
        self._forget()
        if self.timer:
            self.timer.cancel()
            self.timer = None

    def start(self):
        with self.desk.lock:
            # Loading configuration does not request the OS vault.
            if self.desk.path.exists() and 'system' not in self.desk._db:
                self.desk._db['system'] = personal._connect(self.desk.path)
            self._schedule()

    def _schedule(self):
        if self.timer:
            self.timer.cancel()
            self.timer = None
        if self.desk.closed:
            return
        due = []
        for storage, conn in self.desk._db.items():
            account = _account(conn)
            if account and account['automatic']:
                due.append((account['next_sync'], storage))
        if due:
            at, storage = min(due)
            delay = min(INTERVAL, max(2, at - time.time()))
            self.timer = threading.Timer(delay, self._tick, args=(storage,))
            self.timer.daemon = True
            self.timer.start()

    def _tick(self, storage):
        with self.desk.lock:
            if self.desk.closed or threading.current_thread() is not self.timer:
                return
            self.timer = None
        try:
            self._fetch(storage, None, scheduled=True)
        except Exception:
            # No exception from the HTTP stack or vault may reach stderr.
            pass
        finally:
            with self.desk.lock:
                if not self.desk.closed and not self.timer:
                    self._schedule()

    def _status(self, storage):
        conn = self.desk._db.get(storage)
        account = _account(conn)
        status = dict(storage=storage, connected=bool(account), busy=self.busy,
                      file_unlocked=self.desk._file is not None,
                      system_available=self.desk._vault('system') is not None, pending_cleanup=0)
        if _exists(conn):
            status['pending_cleanup'] = conn.execute('SELECT COUNT(*) FROM provider_cleanup').fetchone()[0]
        if account:
            status.update(automatic=bool(account['automatic']), last_sync=account['last_sync'],
                          next_sync=account['next_sync'] if account['automatic'] else None,
                          error=account['failure'], count=conn.execute('SELECT COUNT(*) FROM provider_link').fetchone()[0])
        return status

    def _ready(self, plan):
        if self.desk.running:
            raise personal.PersonalError('busy')
        if self.desk.listener and any(k == self.desk.listener.access_id for k, _ in plan.remove):
            raise personal.PersonalError('disconnect_first')

    def _fetch(self, storage, key, *, scheduled=False):
        with self.desk.lock:
            if self.desk.closed:
                raise personal.PersonalError('unavailable')
            conn = self.desk._db.get(storage)
            account = _account(conn)
            if scheduled and (not account or not account['automatic'] or account['next_sync'] > time.time()):
                return
            if self.busy or self.desk.running:
                if scheduled:
                    conn.execute('UPDATE provider_account SET next_sync=?', (time.time() + 60,))
                raise personal.PersonalError('busy')
            if bool(account) != (key is None):
                raise personal.PersonalError('provider_conflict')
            if account and account['failure'] == 'provider_rate' and time.time() < account['next_sync']:
                raise personal.PersonalError('provider_rate')
            self.busy = True
        try:
            with self.desk.lock:
                if self.desk.closed:
                    raise personal.PersonalError('unavailable')
                store = self.desk._store(storage)
                conn = store.conn
                _setup(conn)
                _cleanup(store)
                if account:
                    payload = store.vault.get(account['ref'])
                    if payload.username != SOURCE:
                        raise personal.PersonalError('provider_conflict')
                    key = payload.password
                else:
                    self._forget()
                stamp = _stamp(conn)
            # Do not keep the GUI lock while waiting for an external service.
            rows = providers.ADAPTERS[SOURCE](key, transport=self.transport)
            with self.desk.lock:
                if self.desk.closed or _stamp(conn) != stamp:
                    raise personal.PersonalError('preview_expired')
                plan = _plan(store, rows)
                self._ready(plan)
                if account:
                    _apply(store, plan)
                    return dict(self._status(storage), busy=False, **plan.summary())
                ticket = secrets.token_urlsafe(32)
                ttl = personal.PREVIEW_SECONDS
                self.preview = _Preview(ticket, time.monotonic() + ttl, storage, key, stamp, plan)
                self.expiry = threading.Timer(ttl, self._expire, args=(ticket,))
                self.expiry.daemon = True
                self.expiry.start()
                return dict(ticket=ticket, **plan.summary())
        except Exception as exc:
            code = exc.code if isinstance(exc, personal.PersonalError) else (
                'vault_unavailable' if isinstance(exc, vaults.SecretError) else 'provider_unavailable')
            with self.desk.lock:
                if account and not self.desk.closed:
                    conn.execute('UPDATE provider_account SET failure=?,next_sync=? WHERE ref=?',
                                 (code, time.time() + INTERVAL, account['ref']))
            raise personal.PersonalError(code) from None
        finally:
            with self.desk.lock:
                self.busy = False
                if storage == 'file' and not self.desk.closed:
                    self.desk._save_file()
                self._schedule()

    def handle(self, action, body):
        storage = body.get('storage')
        if storage not in STORES:
            raise personal.PersonalError('select_storage')
        if action == 'provider-preview':
            if not isinstance(body.get('key'), str):
                raise personal.PersonalError('provider_key')
            return self._fetch(storage, body['key'])
        if action == 'provider-refresh':
            return self._fetch(storage, None)
        with self.desk.lock:
            if self.desk.closed:
                raise personal.PersonalError('unavailable')
            if action == 'provider-status':
                return self._status(storage)
            if action == 'provider-discard':
                self._expire(body.get('ticket'))
                return {}
            if self.busy or self.desk.running:
                raise personal.PersonalError('busy')
            automatic = body.get('automatic', False)
            if type(automatic) is not bool or body.get('confirm') is not True:
                raise personal.PersonalError('confirmation_required')
            if action == 'provider-connect':
                pending, ticket = self.preview, body.get('ticket')
                if (not pending or storage != pending.storage or not isinstance(ticket, str)
                        or not ticket.isascii() or not hmac.compare_digest(ticket, pending.ticket)):
                    raise personal.PersonalError('preview_expired')
                self._forget()
                store = self.desk._store(storage)
                if (time.monotonic() >= pending.deadline or _stamp(store.conn) != pending.stamp
                        or _account(store.conn)):
                    raise personal.PersonalError('preview_expired')
                self._ready(pending.plan)
                _apply(store, pending.plan, token=pending.token, automatic=automatic)
                self.desk._save_file()
                self._schedule()
                return dict(self._status(storage), **pending.plan.summary())
            conn = self.desk._db.get(storage)
            account = _account(conn)
            if action == 'provider-cleanup' and _exists(conn):
                _cleanup(self.desk._store(storage))
                self.desk._save_file()
                return self._status(storage)
            if not account:
                raise personal.PersonalError('provider_conflict')
            if action == 'provider-disconnect':
                with conn:
                    conn.execute('BEGIN IMMEDIATE')
                    conn.execute('INSERT INTO provider_cleanup VALUES(?)', (account['ref'],))
                    conn.execute('DELETE FROM provider_link')
                    conn.execute('DELETE FROM provider_account')
                if self.desk._vault(storage):
                    _cleanup(self.desk._store(storage))
            elif action == 'provider-configure':
                conn.execute('UPDATE provider_account SET automatic=?', (automatic,))
            else:
                raise personal.PersonalError('invalid_request')
            self.desk._save_file()
            self._schedule()
            return self._status(storage)

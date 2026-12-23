"""The private list is a set of accesses, not a set of public endpoints.

A session is entirely in memory. A persistent desk has a separate, local
index with opaque vault handles. Neither is a public scan or public pool input.
"""
from __future__ import annotations

import asyncio
from collections import Counter, defaultdict, deque
from contextlib import closing, suppress
from dataclasses import dataclass, field
from datetime import date
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import threading
import time
import unicodedata

from proxy_workbench.base import paths as storage_paths
from proxy_workbench.base.storage import db
from proxy_workbench.base import file_vault, secrets as vaults
from . import history as personal_history
from ..checks import engine
from .check_run import PersonalChecksMixin
from .listener import PersonalListenerMixin


MAX_ROWS = 1000
CHECK_WORKERS = 8
CHECK_RATE = 10
CHECK_SLOT_TIMEOUT = 15
MAX_INPUT = 2 * 1024 * 1024
PREVIEW_SECONDS = 120
PRIVATE_DB = storage_paths.PRIVATE_DB
APP_ID = 0x50575052
_FOUR_FIELDS = re.compile(r'(\[[^\]]+\]|[^:@/\s]+):([0-9]{1,5}):([^:@]+):(.+)')


class PersonalError(Exception):
    """Only fixed error codes may cross the local HTTP boundary."""

    def __init__(self, code):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class Entry:
    endpoint: vaults.Endpoint
    username: str | None = field(repr=False)
    password: str | None = field(repr=False)

    @property
    def key(self):
        return self.endpoint.canonical, self.username


def _credential(value, scheme, *, login=False):
    if (not isinstance(value, str) or not value or any(ord(c) < 32 or ord(c) == 127 for c in value)
            or len(value.encode('utf-8')) > (255 if scheme.startswith('socks') else 1024)
            or (login and ':' in value)):
        raise PersonalError('invalid_credentials')
    return value


def parse_entry(raw):
    """Never include the input, even a truncated sample, in an exception."""
    if len(raw) > 4096:
        raise PersonalError('too_long')
    if any(ord(c) < 32 for c in raw):
        raise PersonalError('invalid_address')
    match = _FOUR_FIELDS.fullmatch(raw)
    if match:
        host, port, user, password = match.groups()
        if '@' in password and vaults.split_userinfo(raw):
            # Both host:port:user:pass and user:pass@host:port would fit.
            raise PersonalError('invalid_credentials')
        bare = f'http://{host}:{port}'
        authority = f'{host}:{port}'
    else:
        if raw.count('@') > 1 or re.search(r'%(?![0-9a-fA-F]{2})', raw):
            raise PersonalError('invalid_credentials')
        # Inspect the original authority before urlsplit normalizes the host.
        # Bracket suffixes and IPv6 zone IDs must never reach a client export.
        authority = raw.split('://', 1)[-1].rpartition('@')[2].removesuffix('/')
        parts = vaults.split_userinfo(raw)
        if not parts:
            raise PersonalError('invalid_address')
        bare, user, password = parts
    if not re.fullmatch(r'(?:[A-Za-z0-9.-]+|\[[0-9A-Fa-f:.]+\]):[0-9]{1,5}', authority):
        raise PersonalError('invalid_address')
    if bare.partition(':')[0] not in ('http', 'https', 'socks5', 'socks5h'):
        raise PersonalError('unsupported_scheme')
    try:
        endpoint = vaults.parse_endpoint(bare, normalizer=engine.normalize_custom)
    except (ValueError, vaults.SecretError):
        raise PersonalError('invalid_address') from None
    if user is not None or password is not None:
        if any('\ufffd' in (v or '') for v in (user, password)):
            raise PersonalError('invalid_credentials')
        _credential(user, endpoint.scheme, login=True)
        _credential(password, endpoint.scheme)
    return Entry(endpoint, user, password)


def parse_list(text, *, order=None):
    from .imports import FormatError, MixedRows

    if not isinstance(text, str) or len(text) > MAX_INPUT or re.search(r'[\ud800-\udfff]', text):
        raise PersonalError('invalid_size')
    if len(text.encode('utf-8')) > MAX_INPUT:
        raise PersonalError('invalid_size')
    # Only CR and LF separate records. Other control characters must not
    # turn a malformed credential into a new standalone address.
    lines = text.lstrip('\ufeff').replace('\r\n', '\n').replace('\r', '\n').split('\n', MAX_ROWS + 1)
    if not lines[-1]:
        lines.pop()
    if len(lines) > MAX_ROWS:
        raise PersonalError('too_many_rows')
    try:
        parser = MixedRows(order)
    except FormatError:
        raise PersonalError('invalid_table') from None
    unique, issues, duplicates = {}, [], 0
    for line, record, problem in parser.records(lines):
        try:
            if problem:
                raise PersonalError(problem)
            item = parse_entry(record.address)
            if record.user is not None:
                if item.username is not None or any('\ufffd' in part for part in (record.user, record.password)):
                    raise PersonalError('invalid_credentials')
                scheme = item.endpoint.scheme
                item = Entry(item.endpoint, _credential(record.user, scheme, login=True),
                             _credential(record.password, scheme))
            prior = unique.get(item.key)
            if prior is None:
                unique[item.key] = item
            elif prior.password != item.password:
                raise PersonalError('conflicting_password')
            else:
                duplicates += 1
        except PersonalError as exc:
            issues.append(dict(line=line, code=exc.code))
    entries = list(unique.values())
    return entries, dict(valid=len(entries), authenticated=sum(item.username is not None for item in entries),
                         rejected=len(issues), duplicates=duplicates, issues=issues[:50],
                         ambiguous=any(issue['code'] == 'ambiguous_columns' for issue in issues))


def _system_vault():
    """Never accept plaintext or fallback file backends as an OS vault."""
    keyring = vaults._import_keyring()
    if not keyring:
        return None
    try:
        backend = keyring.get_keyring()
        for candidate in getattr(backend, 'backends', [backend]):
            if type(candidate).__module__ in ('keyring.backends.macOS', 'keyring.backends.Windows',
                                              'keyring.backends.SecretService', 'keyring.backends.kwallet'):
                if candidate.priority > 0:
                    return vaults.OsVault(service='proxy-workbench.personal', keyring_module=candidate)
    except Exception:
        return None
    return None


def _connect(path):
    if path != ':memory:':
        if path.is_symlink():
            raise PersonalError('invalid_storage')
        if not path.exists():
            path.touch(mode=0o600, exist_ok=True)
    conn = sqlite3.connect(path, isolation_level=None, check_same_thread=False, timeout=3)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute('PRAGMA foreign_keys=ON')
        version = conn.execute('PRAGMA user_version').fetchone()[0]
        identity = conn.execute('PRAGMA application_id').fetchone()[0]
        if version == 1 and identity == APP_ID:
            return conn
        if version or identity or conn.execute("SELECT 1 FROM sqlite_master WHERE type='table'").fetchone():
            raise PersonalError('invalid_storage')
        conn.execute('BEGIN IMMEDIATE')
        conn.execute('CREATE TABLE endpoints(id TEXT PRIMARY KEY, canonical TEXT UNIQUE NOT NULL)')
        db._m3(conn, None)
        conn.execute('CREATE INDEX private_accesses ON accesses(endpoint_id)')
        conn.execute('CREATE UNIQUE INDEX private_refs ON accesses(secret_ref) WHERE secret_ref IS NOT NULL')
        conn.execute("""CREATE TABLE personal(
            id TEXT PRIMARY KEY REFERENCES accesses(id), revision INTEGER NOT NULL,
            provider TEXT NOT NULL, note TEXT NOT NULL, expires TEXT NOT NULL, limit_mb INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'unchecked', checked_at REAL, latency_ms REAL, country TEXT)""")
        conn.execute(f'PRAGMA application_id={APP_ID}')
        conn.execute('PRAGMA user_version=1')
        conn.commit()
        return conn
    except BaseException:
        conn.close()
        raise


def _meta(body):
    values = []
    for key, maximum in [('provider', 80), ('note', 500), ('expires', 10)]:
        value = body.get(key, '')
        if (not isinstance(value, str) or len(value) > maximum or any(ord(c) < 32 for c in value)
                or vaults.split_userinfo(value) or '://' in value or _FOUR_FIELDS.fullmatch(value)):
            raise PersonalError('invalid_metadata')
        values.append(value.strip())
    if values[2]:
        try:
            values[2] = date.fromisoformat(values[2]).isoformat()
        except ValueError:
            raise PersonalError('invalid_date') from None
    limit = body.get('limit_mb', 0)
    if type(limit) is not int or not 0 <= limit <= 10**12:
        raise PersonalError('invalid_limit')
    return (*values, limit)


def _import_endpoints(store, entries):
    """Prepare distinct endpoints under the import's writer lock, before staging secrets."""
    conn = store.conn
    names = dict.fromkeys(item.endpoint.canonical for item in entries)
    identities = {name: db.endpoint_id(name) for name in names}
    if len(set(identities.values())) != len(identities):
        raise PersonalError('invalid_record')
    existing = {}
    pairs = list(identities.items())
    size = max(1, min(500, conn.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER) // 2))
    for offset in range(0, len(pairs), size):
        batch = pairs[offset:offset + size]
        marks = ','.join('?' for _ in batch)
        rows = conn.execute(
            'SELECT e.id,e.canonical,a.endpoint_id,a.secret_ref FROM endpoints e '
            'LEFT JOIN accesses a ON a.endpoint_id=e.id '
            f'WHERE e.id IN ({marks})', [identifier for _, identifier in batch])
        for identifier, canonical, access_endpoint, ref in rows:
            if identities.get(canonical) != identifier:
                raise PersonalError('invalid_record')
            logins = existing.setdefault(identifier, set())
            if access_endpoint is not None:
                logins.add(store.vault.get(ref).username if ref else None)
        missing = [pair for pair in batch if pair[1] not in existing]
        if missing:
            values = ','.join('(?,?)' for _ in missing)
            conn.execute(f'INSERT INTO endpoints(canonical,id) VALUES {values}',
                         [value for pair in missing for value in pair])
    return identities, existing


def _records(conn, *, access_ids=None):
    sql = """SELECT p.*, a.mode, a.endpoint_id, a.access_revision, e.canonical AS proxy
             FROM personal p JOIN accesses a ON a.id=p.id
             JOIN endpoints e ON e.id=a.endpoint_id"""
    if access_ids is not None:
        sql += ' WHERE p.id IN (' + ','.join('?' for _ in access_ids) + ')'
    return conn.execute(sql + ' ORDER BY a.created_at, a.rowid', access_ids or ())


def _public(row, storage):
    result = {k: row[k] for k in ('id', 'proxy', 'provider', 'note', 'expires', 'limit_mb', 'status',
                                  'checked_at', 'latency_ms', 'country', 'revision')}
    if db.endpoint_id(row['proxy']) != row['endpoint_id'] or engine.normalize_custom(row['proxy']) != row['proxy']:
        raise PersonalError('invalid_record')
    days = (date.fromisoformat(row['expires']) - date.today()).days if row['expires'] else None
    result.update(auth=row['mode'] != vaults.MODE_NONE, storage=storage, days_left=days,
                  expiring=days is not None and 0 <= days <= 3 and row['status'] != 'delete_pending'
                  and row['access_revision'] == row['revision'])
    if result['status'] != 'delete_pending':
        if row['access_revision'] != row['revision']:
            result.update(status='unavailable', checked_at=None, latency_ms=None)
        elif days is not None and days < 0:
            result['status'] = 'expired'
    return result


def _manual_items(conn, storage, ids):
    # Read only explicitly selected accounts, even above SQLite's portable
    # binding budget. The caller restores input order across stores and chunks.
    now = time.time()
    tables = personal_history._history_tables(conn)
    for offset in range(0, len(ids), 500):
        chunk = ids[offset:offset + 500]
        history = personal_history.check_history(conn, now, chunk, tables)
        for row in _records(conn, access_ids=chunk):
            item = _public(row, storage)
            item['history'] = history.get(row['id'])
            yield item


def _provider_name(value):
    return ' '.join(unicodedata.normalize('NFKC', value).split())


def _provider_labels(conn):
    from ..providers import report as provider_report
    # Reading the queue must not resolve credentials or load every
    # account's history. Hide labels from locked or removed stores.
    names = {}
    for (provider,) in conn.execute(
            "SELECT DISTINCT p.provider FROM personal p JOIN accesses a ON a.id=p.id "
            "WHERE p.status!='delete_pending' AND p.revision=a.access_revision "
            "AND (p.expires='' OR p.expires>=?)", (date.today().isoformat(),)):
        try:
            label = provider_report._provider_label(_provider_name(provider))
        except provider_report.ReportError:
            continue
        key = label.casefold()
        if label.isprintable() and key not in ('__proto__', 'constructor', 'prototype'):
            names[key] = min(label, names.get(key, label))
    return names


def _limit_digest(key):
    return hashlib.sha256(key.encode('utf-8')).digest()


def _file_limits(conn, labels):
    """Read only from the unlocked in-memory index. None means damaged settings."""
    try:
        table = conn.execute("SELECT type FROM sqlite_master WHERE name='private_provider_limits'").fetchone()
        if table is None:
            return {}
        if table[0] != 'table':
            return None
        saved = {}
        for digest, ceiling in conn.execute(
                'SELECT digest, ceiling FROM private_provider_limits LIMIT ?', (MAX_ROWS + 1,)):
            if (not isinstance(digest, bytes) or len(digest) != 32 or digest in saved or len(saved) >= MAX_ROWS
                    or type(ceiling) is not int or not 1 <= ceiling <= CHECK_WORKERS):
                return None
            saved[digest] = ceiling
        return {key: saved[digest] for key in labels if (digest := _limit_digest(key)) in saved}
    except (sqlite3.Error, UnicodeError):
        return None


def _effective_limits(session, stored):
    limits = session.copy()
    for key, count in stored.items():
        limits[key] = min(count, limits.get(key, count))
    return limits


def _skip_checks(progress, reason, count=1):
    progress['skipped'] += count
    progress['total'] -= count
    progress[reason] = progress.get(reason, 0) + count


class _PrivateCheckRun(engine._CheckRun):
    """Keep admission decisions local to this one private check."""

    def __init__(self, rate, config, stop, items):
        super().__init__(rate, config)
        self._stop = stop
        self.on_delay = None
        self.scheduled = None
        # Only repeated endpoints need the extra task for concurrent waiters.
        uses = Counter(item['proxy'] for item in items)
        self.pending_dns = {proxy: None for proxy, count in uses.items() if count > 1}

    def check(self):
        # A DNS lookup or a pacing wait can finish before the desk's
        # cancellation loop wakes. Check again at the actual HTTP handoff.
        if self.scheduled and not self.scheduled.permitted():
            self._stop.set()
        if self._stop.is_set():
            raise asyncio.CancelledError
        super().check()

    def defer(self, target, status, headers, *, require_pause=False):
        # The desk already reports a target 503 as unavailable. Stop new
        # requests as soon as its headers arrive, even without Retry-After.
        try:
            super().defer(target, status, headers, require_pause=require_pause or status == 503)
        finally:
            if self.on_delay and self.backoff.get('next_attempt_at'):
                self.on_delay(self.backoff['next_attempt_at'])

    def pause_window(self, refusal):
        if not self.backoff:
            self.backoff = (dict(stop_reason='NETWORK_UNCERTAIN') if refusal is None else
                            dict(stop_reason='TARGET_UNAVAILABLE', target_status=refusal))
            self.control.pause()
            self.want_reached()


class _CheckQueue:
    """One finite selection. All mutations and status reads hold the desk lock."""

    def __init__(self, items, limits, slots=None, *, launch_limits=None, manual=False):
        self.limits = limits
        self.workers = CHECK_WORKERS if launch_limits is None else launch_limits['workers']
        self.rate = CHECK_RATE if launch_limits is None else launch_limits['rate']
        self.slots = slots
        self.blocked_since = None
        self.active = Counter()
        self.pending = defaultdict(deque)
        keys = [_provider_name(item['provider']).casefold() for item in items]
        for key, item in zip(keys, items):
            self.pending[key].append(item)
        # A long run of one provider can otherwise occupy every worker
        # before the next provider gets even its first check.
        self.share = (manual and self.workers > 1 and len(self.pending) > 1
                      and any(len(group) >= self.workers for group in self.pending.values()))
        self.fair = self.share or not limits.keys().isdisjoint(self.pending)
        self.ready = deque(self.pending if self.fair else keys)

    def take(self, progress):
        # Round robin alone can still fill all slots with slow checks as
        # fast ones finish. Give a waiting peer first try at the last slot.
        # If the gateway blocks it, the usual scan still uses the slot.
        if self.share and len(self.ready) > 1 and self.active[self.ready[0]] == self.workers - 1:
            self.ready.rotate(-1)
        for _ in range(len(self.ready)):
            key = self.ready.popleft()
            if self.slots is None or self.slots.key != key:
                break
            if self.slots.take_check():
                self.blocked_since = None
                break
            # One listener can block only its own provider. Give that provider
            # a single wait budget, never one timeout per worker or entry.
            if not self.active[key]:
                now = time.monotonic()
                if self.blocked_since is None:
                    self.blocked_since = now
                elif now - self.blocked_since >= CHECK_SLOT_TIMEOUT:
                    _skip_checks(progress, 'gateway_wait_skipped', len(self.pending[key]))
                    self.pending[key].clear()
                    continue
            self.ready.append(key)
        else:
            return None
        item = self.pending[key].popleft()
        self.active[key] += 1
        if self.fair and self.pending[key] and (key not in self.limits or self.active[key] < self.limits[key]):
            self.ready.append(key)
        return key, item

    def release(self, key):
        if self.slots is not None and self.slots.key == key:
            self.slots.release_check()
        if self.pending[key] and self.active[key] == self.limits.get(key):
            self.ready.append(key)
        self.active[key] -= 1


def active_listener(listener, access_id):
    """Return the meter for this particular account on a shared or dedicated port."""
    members = getattr(listener, 'scrapoxy_members', None)
    if members is not None:
        return members.get(access_id)
    return listener if listener and listener.access_id == access_id else None


def in_use(listener, access_id):
    # Only the first access has an account meter. Both belong to the open route.
    return (active_listener(listener, access_id) is not None
            or getattr(getattr(listener, 'via', None), 'exit_id', None) == access_id)


class PersonalDesk(PersonalChecksMixin, PersonalListenerMixin):
    def __init__(self, data, *, system_vault_factory=_system_vault, file_only=False):
        from ..providers.sync import Sync
        from .schedule import Schedule
        from ..providers.trial import Trial
        self.path = Path(data) / PRIVATE_DB
        self._file_only = file_only
        self._factory = system_vault_factory
        self._system = None
        self._session = None
        self._file = None
        self._db = {}
        self.lock = threading.RLock()
        # Notify live private pools only after their own measured row commits.
        # These events carry no account details or references to a controller.
        self._pool_wakes = {}
        self._udp_observations = {}
        self.ticket = None
        self.scrapoxy_lines = ()
        self.scrapoxy_batch = None
        self.timer = None
        self.worker = None
        self._provider_limits = {}
        self._check_queue = None
        self.listener = None
        self._listener_usage = None
        self.stop = threading.Event()
        self.progress = {}
        self._remaining = None
        self._family_preview = None
        self._telegram_preview = None
        self._selection_preview = None
        self._check_seed = secrets.token_bytes(32)
        self._check_waits = {}
        self.closed = False
        self.sync = Sync(self)
        self.schedule = Schedule(self)
        self.trial = Trial(self)

    def _vault(self, storage):
        if storage == 'file':
            return self._file
        if storage == 'session':
            if self._session is None:
                self._session = vaults.SessionVault()
            return self._session
        if storage != 'system':
            raise PersonalError('select_storage')
        if self._file_only:
            return None
        if self._system is None:
            self._system = self._factory()
        return self._system

    def _store(self, storage):
        vault = self._vault(storage)
        if vault is None:
            raise PersonalError('vault_unavailable')
        if storage not in self._db:
            self._db[storage] = _connect(':memory:' if storage == 'session' else self.path)
        return vaults.AccessStore(self._db[storage], vault)

    def _forget(self):
        if self.timer is not None:
            self.timer.cancel()
        self.timer = self.ticket = None
        self.scrapoxy_lines = ()
        self.scrapoxy_batch = None

    def _expire(self, ticket):
        with self.lock:
            if self.ticket and self.ticket[0] == ticket:
                self._forget()

    def preview(self, body):
        self._forget()
        text = body.get('text')
        # Never pass fragmented provider JSON through the line parser.
        if (body.get('format') == 'provider-json' or
                isinstance(text, str) and re.match(r'^\ufeff?\s*(?:\{|\[\s*\{)', text)):
            from ..providers import lists as provider_lists
            entries, result = provider_lists.preview(text)
        else:
            entries, result = parse_list(text, order=body.get('order'))
        ticket = secrets.token_urlsafe(32)
        if entries:
            self.ticket = (ticket, time.monotonic() + PREVIEW_SECONDS, entries)
            self.timer = threading.Timer(PREVIEW_SECONDS, self._expire, args=(ticket,))
            self.timer.daemon = True
            self.timer.start()
        return dict(result, ticket=ticket if entries else None, system_available=self._vault('system') is not None,
                    file_unlocked=self._file is not None)

    def add(self, body):
        token = body.get('ticket')
        if (not self.ticket or not isinstance(token, str) or not token.isascii()
                or not hmac.compare_digest(token, self.ticket[0]) or time.monotonic() >= self.ticket[1]):
            raise PersonalError('preview_expired')
        meta = _meta(body)
        store = self._store(body.get('storage'))
        entries = self.ticket[2]
        lines = self.scrapoxy_lines
        self._forget()
        result = self._add_entries(store, entries, meta, lines)
        # Seal the committed batch before building the response. A failed
        # listing or a disconnected client must not leave a RAM-only import.
        self._save_file()
        return dict(self.listing(), **result)

    def _add_entries(self, store, entries, meta, lines=()):
        created = {}
        conn = store.conn
        store = vaults.AccessStore(conn, store.vault, commit=False)
        added = skipped = 0
        staged = []
        try:
            conn.execute('BEGIN IMMEDIATE')
            identities, existing = _import_endpoints(store, entries)
            rows, indices = [], []
            for index, item in enumerate(entries):
                endpoint = identities[item.endpoint.canonical]
                if item.username in existing.get(endpoint, ()):
                    skipped += 1
                    continue
                rows.append((endpoint, item.endpoint.scheme, item.username, item.password))
                indices.append(index)
            with closing(store.create_many(rows)) as accesses:
                for index, access in zip(indices, accesses, strict=True):
                    if access.secret_ref:
                        staged.append(access.secret_ref)
                    conn.execute('INSERT INTO personal(id,revision,provider,note,expires,limit_mb) VALUES(?,?,?,?,?,?)',
                                 (access.id, access.access_revision, *meta))
                    if lines:
                        created[lines[index]] = (access.id, access.access_revision)
                    added += 1
            store.finish_pending()
            conn.commit()
        except BaseException:
            conn.rollback()
            # A ready transition can fail halfway through a batch. Include
            # references already removed from AccessStore's pending list.
            for ref in staged:
                try:
                    store.vault.delete(ref)
                except vaults.SecretError:
                    continue
            raise
        result = dict(added=added, skipped=skipped)
        if lines:
            result['_scrapoxy_created'] = created
        return result

    def _items(self, *, access_ids=None, manual_check=False):
        from ..providers.sync import linked
        for storage in ('session', 'system', 'file'):
            if self._file_only and storage != 'file':
                continue
            if storage == 'system' and storage not in self._db and self.path.exists():
                self._db[storage] = _connect(self.path)
            if storage in self._db:
                conn = self._db[storage]
                if manual_check:
                    yield from _manual_items(conn, storage, access_ids)
                    continue
                managed = linked(conn)
                history = personal_history.summary(conn, access_ids=access_ids)
                usage = {}
                if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='private_traffic'").fetchone():
                    usage = dict(conn.execute('SELECT id,bytes FROM private_traffic'))
                held = {}
                if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='private_holds'").fetchone():
                    held = dict(conn.execute('SELECT id,ceiling FROM private_holds'))
                for row in _records(conn, access_ids=access_ids):
                    result = _public(row, storage)
                    result['history'] = history.get(row['id'])
                    used = usage.get(row['id'], 0)
                    meter = active_listener(self.listener, row['id'])
                    if meter:
                        used += max(0, meter.total_bytes() - meter.accounted_bytes)
                    elif row['id'] in held:
                        result['reserved_bytes'] = held[row['id']]
                    charged = max(used, result.get('reserved_bytes', 0))
                    result.update(traffic_bytes=used, over_limit=bool(row['limit_mb'] and charged >= row['limit_mb']*1_000_000))
                    if row['id'] in managed:
                        country, account = managed[row['id']]
                        result.update(managed=True, provider_country=country, managed_by=account)
                    yield result

    def _listener_info(self):
        if self.listener is None:
            return None
        udp = getattr(self.listener, '_udp_associate', None)
        return udp.describe(self.listener) if udp is not None else self.listener.info()

    def listing(self):
        from . import (
            history_family as personal_history_family, pair_default as personal_pair_default,
            pair_resume as personal_pair_resume, recovery as personal_recovery,
        )
        from .search import selection_personal
        from proxy_workbench.vpn import udp as vpn_udp
        items = list(self._items())
        if self._udp_observations:
            from . import udp_desktop as personal_udp_desktop
            personal_udp_desktop.decorate(self, items)
        status = Counter(item['status'] for item in items)
        profiles = personal_pair_default.profiles(self)
        for profile in profiles:
            if personal_history_family.ipv6_history_profile(profile['spec']):
                profile['ipv6_history'] = True
        return dict(items=items, system_available=self._vault('system') is not None,
                    profiles=profiles, file_unlocked=self._file is not None,
                    summary=dict(total=len(items), passed=status['passed'],
                                 errors=len(items) - status['passed'] - status['unchecked'],
                                 expiring=sum(i['expiring'] for i in items)),
                    running=self.running, progress=dict(self.progress),
                    remaining=self._remaining.summary() if self._remaining and not self.running else None,
                    check_lists=selection_personal.lists(self),
                    family_pending=[] if self.running else personal_pair_resume.pending(self, items),
                    saved_checks=[] if self.running else personal_recovery.saved_summaries(self, profiles),
                    udp_probe_ready=vpn_udp.Measurements.configured(),
                    listener=self._listener_info())

    @property
    def running(self):
        return self.worker is not None and self.worker.is_alive()

    def _selected(self, body, *, manual_check=False):
        ids = body.get('ids')
        if not isinstance(ids, list) or not ids or any(type(i) is not str for i in ids):
            raise PersonalError('invalid_selection')
        wanted = set(ids)
        if len(wanted) != len(ids):
            raise PersonalError('invalid_selection')
        # Small selections are common for checks and provider trials. Keep
        # the full read for large operations above the SQLite binding budget.
        # Visit every open storage to catch duplicate cache/device identities.
        selected = tuple(ids) if manual_check or len(ids) <= 500 else None
        records = {}
        pin_identity = (body.get('keep_remaining') is True or
                        any(k in body for k in ('expected_accesses', 'asset_cache_origins',
                                               'device_id', 'local_change_urls')))
        for row in self._items(access_ids=selected, manual_check=manual_check):
            key = row['id']
            if pin_identity and key in wanted and key in records:
                # A saved selection must identify exactly one access across open stores.
                raise PersonalError('invalid_selection')
            records[key] = row
        if any(i not in records for i in ids):
            raise PersonalError('invalid_selection')
        # A second local window can replace credentials after selection.
        # Reject the entire edit before touching any new revision.
        if 'expected_accesses' in body:
            expected = body['expected_accesses']
            if (not isinstance(expected, list) or len(expected) != len(ids)
                    or any(type(pair) is not list or len(pair) != 2 or type(pair[1]) is not int
                           or pair != [records[key]['storage'], records[key]['revision']]
                           for key, pair in zip(ids, expected))):
                raise PersonalError('check_selection_changed')
        return [records[i] for i in ids]

    @staticmethod
    def _access(store, item, *, deleting=False):
        access = store.require(item['id'])
        if ((item['status'] == 'delete_pending' and not deleting) or access.endpoint_id != db.endpoint_id(item['proxy'])
                or access.access_revision != item['revision']):
            raise PersonalError('invalid_record')
        vaults.check_mode_scheme(access.mode, item['proxy'].partition(':')[0])
        if ((access.secret_ref is None) != (access.mode == vaults.MODE_NONE)
                or (access.secret_ref is not None and not re.fullmatch('sec_[0-9a-f]{32}', access.secret_ref))):
            raise PersonalError('invalid_record')
        return access

    def update(self, items, body):
        meta = _meta(body)
        for item in items:
            conn = self._store(item['storage']).conn
            conn.execute('UPDATE personal SET provider=?,note=?,expires=?,limit_mb=? WHERE id=?', (*meta, item['id']))
        return self.listing()

    def rotate(self, items, body):
        if any(item.get('managed') for item in items):
            raise PersonalError('provider_conflict')
        if not all(item['auth'] for item in items):
            raise PersonalError('invalid_selection')
        for item in items:
            _credential(body.get('password'), item['proxy'].partition(':')[0])
        changed, failed = [], []
        for item in items:
            try:
                store = self._store(item['storage'])
                access = self._access(store, item)
                new = store.rotate(access.id, password=body['password'], expect_revision=item['revision'])
                store.conn.execute("UPDATE personal SET revision=?,status='unchecked',checked_at=NULL,"
                                   "latency_ms=NULL,country=NULL WHERE id=?", (new.access_revision, item['id']))
                changed.append(item['id'])
            except (PersonalError, vaults.SecretError, sqlite3.Error):
                failed.append(item['id'])
        return dict(self.listing(), changed=changed, failed=failed)

    def delete(self, items):
        failed = []
        for item in items:
            try:
                store = self._store(item['storage'])
                access = self._access(store, item, deleting=True)
            except (PersonalError, vaults.SecretError):
                failed.append(item['id'])
                continue
            conn = store.conn
            conn.execute("UPDATE personal SET status='delete_pending',checked_at=NULL,latency_ms=NULL WHERE id=?",
                         (access.id,))
            if access.secret_ref:
                try:
                    if store.vault.state(access.secret_ref) is not None and not store.vault.delete(access.secret_ref):
                        failed.append(access.id)
                        continue
                except vaults.SecretError:
                    failed.append(access.id)
                    continue
            with conn:
                conn.execute('BEGIN IMMEDIATE')
                conn.execute('DELETE FROM personal WHERE id=?', (access.id,))
                conn.execute('DELETE FROM accesses WHERE id=?', (access.id,))
                conn.execute('DELETE FROM endpoints WHERE id=? AND NOT EXISTS (SELECT 1 FROM accesses WHERE endpoint_id=?)',
                             (access.endpoint_id, access.endpoint_id))
        return dict(self.listing(), failed=failed)

    def export(self, items, body):
        family = body.get('exit_family')
        if family is not None and (type(family) is not int or family not in (4, 6)):
            raise PersonalError('invalid_selection')
        stable = body.get('stable_only', False)
        task = body.get('profile_id', '')
        if type(stable) is not bool or not isinstance(task, str) or (task and not re.fullmatch('[a-f0-9]{24}', task)):
            raise PersonalError('invalid_selection')
        target_family = body.get('target_family')
        if 'target_family' in body and (not task or type(target_family) is not int or target_family not in (4, 6)):
            raise PersonalError('invalid_selection')
        profile_exit = body.get('profile_exit_family')
        if 'profile_exit_family' in body and (not task or type(profile_exit) is not int or profile_exit != 6):
            raise PersonalError('invalid_selection')
        ipv6_window = body.get('ipv6_window', 'last_7d')
        if 'ipv6_window' in body and ((target_family != 6 and not profile_exit)
                                     or ipv6_window not in ('last_24h', 'last_7d', 'two_24h', 'two_7d')):
            raise PersonalError('invalid_selection')
        now = time.time()
        comparison = body.get('reference_status')
        if 'reference_status' in body and (comparison not in ('matched', 'changed') or not task):
            raise PersonalError('invalid_selection')
        latest = body.get('latest_reference_status')
        if 'latest_reference_status' in body and (task or latest not in ('matched', 'changed', 'unverified')):
            raise PersonalError('invalid_selection')
        fmt = body.get('format', 'txt')
        template = None
        if fmt == 'template':
            from .export_templates import ExportTemplate
            template = ExportTemplate(body.get('template'))
            fmt = 'txt'
        if fmt not in ('txt', 'clash', 'sing-box'):
            raise PersonalError('invalid_format')
        include = body.get('include_credentials', False)
        if type(include) is not bool or (include and body.get('confirm') is not True):
            raise PersonalError('confirmation_required')
        if 'change_urls' in body or 'change_url' in body:
            raise PersonalError('invalid_request')
        if template and template.needs_local_link:
            if body.get('local_change_urls') is not True or body.get('confirm') is not True:
                raise PersonalError('confirmation_required')
        elif 'local_change_urls' in body:
            raise PersonalError('invalid_request')
        if template:
            if template.needs_credentials and not include:
                raise PersonalError('confirmation_required')
            include = template.needs_credentials
        data = []
        for item in items:
            if item['status'] in ('expired', 'delete_pending'):
                continue
            history = item.get('history') or {}
            if family is not None and history.get('exit_family') != family:
                continue
            if stable and not history.get('stable'):
                continue
            if latest:
                sites = history.get('sites')
                if (not sites or sites[0]['checked_at'] != item['checked_at']
                        or history.get('reference_status') != latest or sites[0].get('reference_status') != latest
                        or (latest == 'matched' and (item['status'] != 'passed' or sites[0]['status'] != 'passed'))):
                    continue
            if task:
                site = next((s for s in history.get('sites', ()) if s['profile_id'] == task), None)
                if (not site or (comparison and site.get('reference_status') != comparison)
                        or (target_family and site.get('target_family') != target_family)
                        or ((target_family == 6 or profile_exit) and not personal_history.matches_ipv6(
                            site, ipv6_window, now, target=target_family == 6, exit_required=profile_exit == 6))
                        or (comparison != 'changed' and site['status'] != 'passed')):
                    continue
            endpoint = vaults.parse_endpoint(item['proxy'], normalizer=engine.normalize_custom)
            if fmt == 'txt' and not (include and item['auth']):
                data.append(template.render(endpoint, item) if template else endpoint.canonical)
                continue
            name = 'personal-' + item['id'][-12:]
            socks = endpoint.scheme.startswith('socks')
            if fmt == 'clash':
                record = dict(name=name, type='socks5' if socks else 'http', server=endpoint.host, port=endpoint.port)
                if endpoint.scheme == 'https':
                    record['tls'] = True
            elif fmt == 'sing-box':
                record = dict(tag=name, type='socks' if socks else 'http', server=endpoint.host,
                              server_port=endpoint.port)
                if socks:
                    record['version'] = '5'
                if endpoint.scheme == 'https':
                    record['tls'] = dict(enabled=True, server_name=endpoint.host)
            if include and item['auth']:
                store = self._store(item['storage'])
                access = self._access(store, item)
                with store.resolve(access.id, access_revision=access.access_revision) as resolved:
                    if fmt == 'txt':
                        data.append(template.render(endpoint, item, resolved) if template else endpoint.url(resolved))
                        continue
                    record.update(username=resolved.username, password=resolved.password)
            data.append(record)
        if template and template.needs_local_link:
            return dict(fragments=data, filename='my-proxies.txt', skipped=len(items) - len(data))
        if fmt == 'txt':
            content = ''.join(line + '\n' for line in data)
        else:
            # JSON is a valid YAML document. Never interpolate unchecked
            # credentials into a YAML scalar.
            content = json.dumps({'proxies' if fmt == 'clash' else 'outbounds': data},
                                 ensure_ascii=False, indent=2) + '\n'
        suffix = {'txt': 'txt', 'clash': 'yaml', 'sing-box': 'json'}[fmt]
        return dict(content=content, filename=f'my-proxies.{suffix}', skipped=len(items) - len(data))

    def _file_status(self):
        return dict(supported=file_vault.supported(), exists=self.path.with_name(file_vault.FILENAME).exists(),
                    unlocked=self._file is not None)

    def _lock_file(self):
        if self._file is None:
            return
        if self._check_queue and self._check_queue.batch:
            self.stop.set()
            self._check_queue.batch.drain()
        if self._remaining and any(value[0] == 'file' for value in self._remaining.pending.values()):
            self._remaining = None
        self._family_preview = None
        self._telegram_preview = None
        self._selection_preview = None
        self._udp_observations.clear()
        self._file.close()
        self._file = None
        self._db.pop('file').close()
        self._refresh_listener_limit()
        self._forget()
        self.trial.on_vault_lock()
        self.sync._forget()
        self.sync._schedule()

    def _save_file(self):
        if self._file is None:
            return
        try:
            if self._check_queue and self._check_queue.scheduled:
                self._check_queue.scheduled.checkpoint(self)
            self._file.save(self._db['file'])
        except Exception as exc:
            self._discard_file(exc)
        self._refresh_listener_limit()

    def _discard_file(self, exc):
        # A failed save must not look like a committed update. Relocking
        # discards the in-memory copy, so reopening reads the last good one.
        try:
            if self.listener and self.listener.gateway.vault is self._file:
                with suppress(PersonalError, OSError, RuntimeError, sqlite3.Error):
                    self._close_listener()
        finally:
            self._lock_file()
        code = str(exc) if isinstance(exc, file_vault.VaultError) else 'vault_write'
        raise PersonalError(code) from None

    def _file_action(self, action, body):
        if action == 'vault-lock':
            if self.listener and self.listener.gateway.vault is self._file:
                raise PersonalError('disconnect_first')
            self._save_file()
            self._lock_file()
        elif action in ('vault-create', 'vault-unlock'):
            if self._file is not None:
                raise PersonalError('vault_exists')
            if action == 'vault-create' and body.get('confirm') is not True:
                raise PersonalError('confirmation_required')
            conn = _connect(':memory:')
            try:
                conn.execute('PRAGMA temp_store=MEMORY')
                conn.execute('PRAGMA secure_delete=ON')
                self._file = file_vault.FileVault(self.path.with_name(file_vault.FILENAME), conn,
                                                  body.get('password'), create=action == 'vault-create')
            except Exception as exc:
                conn.close()
                code = str(exc) if isinstance(exc, file_vault.VaultError) else 'vault_write'
                raise PersonalError(code) from None
            self._db['file'] = conn
            self._refresh_listener_limit()
            if not self._file_only:
                self.sync._schedule()
        else:
            raise PersonalError('invalid_request')
        return self._file_status()

    def handle(self, action, body, *, launch_limits=None, public_conn=None, asn_lookup=None,
               apply_saved_reference=True, scheduled=None):
        if type(body) is not dict:
            raise PersonalError('invalid_request')
        if action == 'check-via':
            from . import via as personal_via
            return personal_via.check(self, body)
        if action in ('connect-udp', 'extend-udp'):
            from . import udp_desktop as personal_udp_desktop
            if action == 'extend-udp':
                return personal_udp_desktop.extend(self, body)
            return personal_udp_desktop.start(self, body)
        if action == 'device-options':
            from proxy_workbench.gateway import listener_usage
            return dict(grants=listener_usage.options(self, body))
        if action == 'asset-replay':
            # Bind confirmation to this instance, even after the same
            # account restarts on a recycled port. Do not wait on a listener
            # while holding the desk lock.
            if (set(body) != {'binding', 'confirm'} or body.get('confirm') is not True
                    or type(body.get('binding')) is not str
                    or not re.fullmatch('[a-f0-9]{32}', body['binding'])):
                raise PersonalError('invalid_request')
            with self.lock:
                listener = self.listener
                if self.closed or listener is None or listener.replay_binding != body['binding']:
                    raise PersonalError('unavailable')
            try:
                entered = listener.enter_replay()
            except (TimeoutError, RuntimeError, OSError):
                raise PersonalError('unavailable') from None
            with self.lock:
                if self.closed or self.listener is not listener:
                    raise PersonalError('unavailable')
                return dict(entered=entered, listener=listener.info())
        if action == 'blocklist-review':
            with self.lock:
                if self.closed:
                    raise PersonalError('unavailable')
            if body:
                raise PersonalError('invalid_request')
            from . import blocklist as personal_blocklist
            return personal_blocklist.review()
        # Plans own a lock and re-enter the desk to verify a saved profile.
        # Never acquire that lock while holding the SQLite/desk lock.
        if action == 'schedule':
            if body.get('action') not in ('list', 'create', 'delete'):
                raise PersonalError('invalid_request')
            return self.schedule.action(body)
        if action == 'provider-limits':
            with self.lock:
                return self._limits(body)
        if action == 'provider-trial':
            return self.trial.action(body)
        if action.startswith('provider-') and action not in (
                'provider-report', 'provider-usage', 'provider-budget', 'provider-calendar'):
            return self.sync.handle(action, body)
        with self.lock:
            if action in ('check', 'check-resume') and apply_saved_reference:
                from . import check as personal_check
                try:
                    body = personal_check.with_saved_reference(self.path.parent, body, self._db)
                except ValueError:
                    raise PersonalError('invalid_target') from None
            if action == 'purchase-history':
                return self._dispatch(action, body, public_conn=public_conn, asn_lookup=asn_lookup)
            result = self._dispatch(action, body, launch_limits=launch_limits,
                                    manual=action == 'check' and apply_saved_reference, scheduled=scheduled)
            if action in ('update', 'delete', 'rotate', 'disconnect', 'profile-save', 'profile-delete'):
                self._save_file()
            return result

    def _dispatch(self, action, body, *, launch_limits=None, public_conn=None, asn_lookup=None, manual=False,
                  scheduled=None):
        if self.closed:
            raise PersonalError('unavailable')
        if action == 'attempt-report':
            from proxy_workbench.reports import attempt_report
            return attempt_report.private_action(self, body)
        if action == 'check-progress':
            if body:
                raise PersonalError('invalid_request')
            return dict(running=self.running, progress=dict(self.progress))
        if action == 'pair-default':
            from . import pair_default as personal_pair_default
            return personal_pair_default.action(self, body)
        if action == 'ipv6-history':
            from . import history_family as personal_history_family
            return personal_history_family.desktop_history(self, body)
        if action == 'reference-store':
            from proxy_workbench.sites import reference_store
            return reference_store.action(self.path.parent, body)
        if action == 'vault-status':
            return self._file_status()
        if action == 'listener-status':
            if body:
                raise PersonalError('invalid_request')
            return dict(listener=self._listener_info())
        if action == 'list':
            return self.listing()
        if action == 'scrapoxy-selection':
            from proxy_workbench.integrations.scrapoxy import migration as scrapoxy_import
            return scrapoxy_import.selection(self, body)
        if action in ('provider-usage', 'provider-budget'):
            storage = body.get('storage')
            if storage not in ('session', 'system', 'file'):
                raise PersonalError('invalid_request')
            if storage == 'system' and storage not in self._db and self.path.exists():
                self._db[storage] = _connect(self.path)
            if action == 'provider-budget':
                from ..providers import budget as provider_budget
                return provider_budget.action(self, body)
            from . import usage as personal_usage
            return personal_usage.summary(self._db.get(storage), body)
        if action == 'integrity-site':
            import base64
            from proxy_workbench.sites import integrity
            from . import reference as personal_reference
            if set(body) != {'origin'} or type(body['origin']) is not str:
                raise PersonalError('invalid_request')
            try:
                package = integrity.site_files(body['origin'])
            except integrity.IntegrityError:
                raise PersonalError('invalid_target') from None
            return dict(paths=list(personal_reference.SITE_FILES),
                        archive=base64.b64encode(package).decode('ascii'))
        if action in ('renewal-alerts', 'provider-calendar'):
            if action == 'provider-calendar':
                if body:
                    raise PersonalError('invalid_request')
                summarize = self.sync.calendar
            else:
                from functools import partial
                from ..providers import renewal_alerts
                days = body.get('days', 7)
                if set(body) - {'days'} or type(days) is not int or not 1 <= days <= 366:
                    raise PersonalError('invalid_request')
                summarize = partial(renewal_alerts.summarize, days=days)
            try:
                if 'system' in self._db or not self.path.exists():
                    return summarize(self._db)
                # A passive report must not initialize a private
                # database, prompt for a key or change the desk's open stores.
                if self.path.is_symlink() or not self.path.is_file():
                    raise PersonalError('invalid_storage')
                from contextlib import closing
                uri = self.path.absolute().as_uri() + '?mode=ro'
                with closing(sqlite3.connect(uri, uri=True, timeout=1)) as conn:
                    conn.execute('PRAGMA trusted_schema=OFF')
                    conn.execute('PRAGMA query_only=ON')
                    if (conn.execute('PRAGMA application_id').fetchone()[0] != APP_ID or
                            conn.execute('PRAGMA user_version').fetchone()[0] != 1):
                        raise PersonalError('invalid_storage')
                    return summarize(dict(self._db, system=conn))
            except (ValueError, sqlite3.Error, OSError):
                raise PersonalError('unavailable') from None
        if action in ('compare', 'provider-report', 'purchase-history', 'purchase-providers'):
            if action in ('compare', 'purchase-providers') and body:
                raise PersonalError('invalid_request')
            if 'system' not in self._db and self.path.exists():
                self._db['system'] = _connect(self.path)
            if action in ('purchase-history', 'purchase-providers'):
                from ..providers import purchase_history
                if action == 'purchase-providers':
                    return dict(providers=purchase_history.providers(self._db))
                denylist_path = None
                if isinstance(body, dict) and body.get('blacklist_overlap') is True:
                    from ..providers import purchase_denylist
                    if not os.environ.get(purchase_denylist.ENV_NAME):
                        # Session and unlocked file storage both use in-memory SQLite.
                        denylist_path = self.path.parent / purchase_denylist.DEFAULT_FILENAME
                try:
                    return purchase_history.build(self._db, body, public_conn=public_conn,
                                                  asn_lookup=asn_lookup, denylist_path=denylist_path)
                except purchase_history.PurchaseError as exc:
                    raise PersonalError(exc.code) from None
            if action == 'provider-report':
                from ..providers import report as provider_report
                try:
                    return provider_report.build(self._db, body)
                except provider_report.ReportError as exc:
                    raise PersonalError(exc.code) from None
            return dict(providers=personal_history.compare_many(self._db))
        if action == 'preview':
            return self.preview(body)
        if action == 'discard':
            if self.ticket and body.get('ticket') == self.ticket[0]:
                self._forget()
            return {}
        if action == 'stop':
            self.stop.set()
            self.trial.on_stop()
            if self._check_queue:
                self._flush_checks(self._check_queue)
            return {}
        if action == 'disconnect':
            try:
                self._close_listener()
            finally:
                self._save_file()
            return self.listing()
        if self.running or self.sync.busy:
            raise PersonalError('busy')
        if action == 'check-selection':
            from .search import selection_personal
            return selection_personal.action(self, body, launch_limits=launch_limits)
        if action == 'check-save':
            from . import recovery as personal_recovery
            if set(body) != {'token', 'confirm'} or body['confirm'] is not True:
                raise PersonalError('confirmation_required')
            remaining = self._remaining
            if not remaining or body['token'] != remaining.token:
                raise PersonalError('check_selection_changed')
            if not remaining.storage:
                raise PersonalError('check_plan_storage')
            rows = remaining.rows(self)
            limits = _effective_limits(self._admission_limits(rows), remaining.ceilings)
            plan = personal_recovery.Saved.create(self, rows, remaining, limits)
            self._remaining = None
            return plan.summary(self)
        if action in ('check-resume', 'check-forget'):
            remaining = self._remaining
            if not remaining or body.get('token') != remaining.token:
                from . import recovery as personal_recovery
                remaining = personal_recovery.resolve(self, body.get('token'))
                if action == 'check-forget':
                    if set(body) != {'token', 'confirm'} or body.get('confirm') is not True:
                        raise PersonalError('confirmation_required')
                    remaining.forget(self)
                    return dict(forgotten=True)
            if action == 'check-forget':
                if set(body) != {'token'}:
                    raise PersonalError('invalid_request')
                self._remaining = None
                return dict(forgotten=True)
            selected = remaining.select(self, body)
            from .search import selection_personal
            if selection_personal.exhausted(self, selected):
                raise PersonalError('budget_exhausted')
            return self.start(selected, body, launch_limits=launch_limits, manual=True, original=remaining)
        if action.startswith('vault-'):
            return self._file_action(action, body)
        if action in ('profile-save', 'profile-delete'):
            from . import profiles as personal_profiles
            personal_profiles.change(self, action, body)
            return self.listing()
        if action == 'import':
            return self.add(body)
        if action in ('telegram-read', 'telegram-import'):
            from proxy_workbench.integrations.telegram import receive as telegram_receive
            return telegram_receive.desktop(self, action, body)
        if action in ('telegram-preview', 'telegram-export'):
            from proxy_workbench.integrations.telegram import profile as telegram_profile
            return telegram_profile.desktop(self, action, body)
        if action == 'export-templates':
            from .export_templates import library
            return library(self.path.parent, body)
        batch = None
        if action == 'check' and 'scrapoxy_batch' in body:
            from proxy_workbench.integrations.scrapoxy import migration as scrapoxy_import
            batch, items = scrapoxy_import.check_items(self, body)
        else:
            items = self._selected(body, manual_check=manual)
        if (self.listener and action in ('rotate', 'update', 'delete', 'check', 'family-check')
                and any(in_use(self.listener, item['id']) for item in items)):
            raise PersonalError('disconnect_first')
        if action == 'family-export':
            from proxy_workbench.sites import ipv6_pair_export
            return ipv6_pair_export.desktop_export(self, items, body)
        if action in ('family-check', 'family-history'):
            from . import family_check as personal_family_check
            result = personal_family_check.action(self, items, action, body)
            if action == 'family-history':
                from proxy_workbench.sites import ipv6_pair_export
                ipv6_pair_export.desktop_tokens(self, items, result['runs'])
            return result
        if action == 'family-report':
            from . import history_family as personal_history_family
            return personal_history_family.report(self._db, items, body)
        if (action in ('rotate', 'update', 'delete') and any(i['storage'] == 'file' for i in items)
                and any(i['storage'] != 'file' for i in items)):
            raise PersonalError('mixed_storage')
        if action == 'connect':
            if ({'confirm_udp', 'confirm_dns', 'binding_sha256', 'ca_file', 'upstream_dns'} & body.keys()
                    or {'pac', 'confirm_sha256', 'approved_proxy', 'confirm_owned_host', 'preview_pac'} & body.keys()
                    or any(key.startswith(('udp_', 'dns_', 'pac_')) for key in body)):
                raise PersonalError('invalid_request')
            return self._open_listener(items, body)
        if action == 'rotate':
            return self.rotate(items, body)
        if action == 'delete':
            return self.delete(items)
        if action == 'update':
            return self.update(items, body)
        if action == 'check':
            result = self.start(items, body, launch_limits=launch_limits, manual=manual, scheduled=scheduled)
            if batch:
                batch.progress, batch.outcomes = self.progress, self.outcomes
            return result
        if action == 'export':
            return self.export(items, body)
        raise PersonalError('invalid_request')

    def close(self):
        self.schedule.close()
        with self.lock:
            self.closed = True
            self._remaining = None
            for wake in self._pool_wakes:
                wake.set()
            self._provider_limits = {}
            self.sync.close()
            self._forget()
            self.trial.close()
            self.stop.set()
            worker = self.worker
            # A pending DNS operation may outlive join(timeout). Seal the
            # already received group while this unlock is still available.
            if self._check_queue:
                with suppress(PersonalError, OSError, RuntimeError, sqlite3.Error, ValueError):
                    self._flush_checks(self._check_queue)
            with suppress(PersonalError, OSError, RuntimeError, sqlite3.Error):
                self._close_listener()
        if worker and worker.is_alive():
            worker.join(timeout=3)
        with self.lock:
            # Worker cancellation can outlive the join timeout (for example
            # a pending DNS lookup). It may no longer mutate this index.
            with suppress(PersonalError):
                self._save_file()
            self._lock_file()
            for conn in self._db.values():
                conn.close()
            self._db.clear()
            if self._session:
                self._session.close()

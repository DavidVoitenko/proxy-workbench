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

from . import paths as storage_paths
from . import db, file_vault, personal_history, proxytool as engine, secrets as vaults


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
    from .personal_import import FormatError, MixedRows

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
    return conn.execute(sql + ' ORDER BY a.created_at, p.id', access_ids or ())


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
    from . import provider_report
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


class PersonalDesk:
    def __init__(self, data, *, system_vault_factory=_system_vault, file_only=False):
        from .provider_sync import Sync
        from .personal_schedule import Schedule
        from .provider_trial import Trial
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
            from . import provider_lists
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
        from .provider_sync import linked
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
        from . import personal_history_family, personal_pair_default, personal_pair_resume, personal_recovery, selection_personal, vpn_udp
        items = list(self._items())
        if self._udp_observations:
            from . import personal_udp_desktop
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
                    saved_checks=[] if self.running else [p.summary(self) for p in personal_recovery.saved_checks(self)],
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

    def _save_provider_limits(self, limits):
        # The file vault serializes the whole RAM database. Its normal save
        # path re-locks on failure and discards the unsaved in-memory copy.
        conn = self._db['file']
        try:
            with conn:
                conn.execute('BEGIN IMMEDIATE')
                conn.execute('CREATE TABLE IF NOT EXISTS private_provider_limits('
                             'digest BLOB PRIMARY KEY NOT NULL, ceiling INTEGER NOT NULL)')
                # An incompatible schema must not be reported as a successful reset.
                conn.execute('SELECT digest, ceiling FROM private_provider_limits LIMIT 0')
                conn.execute('DELETE FROM private_provider_limits')
                conn.executemany('INSERT INTO private_provider_limits(digest, ceiling) VALUES(?,?)',
                                 ((_limit_digest(key), count) for key, count in limits.items()))
        except sqlite3.Error:
            raise PersonalError('vault_write') from None
        self._save_file()

    def _limits(self, body):
        if self.closed:
            raise PersonalError('unavailable')
        storage = body.get('storage', 'session')
        if body:
            if 'limits' not in body or set(body) - {'limits', 'storage'}:
                raise PersonalError('invalid_request')
            if self.running or self.sync.busy:
                raise PersonalError('busy')
            if storage not in ('session', 'file'):
                raise PersonalError('select_storage')
            if storage == 'file' and self._file is None:
                raise PersonalError('vault_locked')
            if type(body['limits']) is not dict or len(body['limits']) > MAX_ROWS:
                raise PersonalError('invalid_limits')
        if 'system' not in self._db and self.path.exists():
            self._db['system'] = _connect(self.path)
        names, file_names = {}, {}
        for store, conn in self._db.items():
            labels = _provider_labels(conn)
            if store == 'file':
                file_names = labels
            for key, label in labels.items():
                names[key] = min(label, names.get(key, label))
        saved = _file_limits(self._db['file'], file_names) if self._file is not None else {}
        if body:
            replacement = {}
            allowed = file_names if storage == 'file' else names
            for name, count in body['limits'].items():
                if (type(name) is not str or not 1 <= len(name) <= 80 or not name.isprintable()
                        or type(count) is not int or not 1 <= count <= CHECK_WORKERS):
                    raise PersonalError('invalid_limits')
                key = _provider_name(name).casefold()
                if key not in allowed:
                    raise PersonalError('unknown_provider')
                if key in replacement:
                    raise PersonalError('invalid_limits')
                replacement[key] = count
            if storage == 'file':
                if saved is None and replacement:
                    raise PersonalError('invalid_limits')
                self._save_provider_limits(replacement)
                saved = replacement
            else:
                self._provider_limits = replacement
        limits = _effective_limits(self._provider_limits, saved or {})
        if body and storage == 'session' and self.listener:
            self._refresh_listener_limit()
        queue = self._check_queue
        active, queued, limited = {}, {}, []
        if queue is not None:
            for key, pending in queue.pending.items():
                if key not in names:
                    continue
                if queue.active[key]:
                    active[names[key]] = queue.active[key]
                if pending:
                    queued[names[key]] = len(pending)
                    shared_full = (queue.slots is not None and queue.slots.key == key
                                   and queue.slots.snapshot()['limited'])
                    if shared_full or queue.active[key] == queue.limits.get(key):
                        limited.append(names[key])
        result = dict(providers=sorted(names.values(), key=str.casefold),
                      limits={names[k]: n for k, n in limits.items() if k in names},
                      global_limit=CHECK_WORKERS, running=self.running, active=active, queued=queued,
                      limited=limited)
        if self._file is not None:
            result.update(file_unlocked=True, file_limits_invalid=saved is None,
                          file_providers=sorted((names[key] for key in file_names), key=str.casefold),
                          file_limits={names[k]: n for k, n in (saved or {}).items()},
                          session_limits={names[k]: n for k, n in self._provider_limits.items() if k in names})
        return result

    def _admission_limits(self, items):
        # Checks and listener creation can both be the first action after unlock.
        if self._file is None:
            return self._provider_limits
        conn = self._db['file']
        labels = _provider_labels(conn)
        saved = _file_limits(conn, labels)
        if saved is None and any(item['storage'] == 'file' or _provider_name(item['provider']).casefold() in labels
                                 for item in items):
            raise PersonalError('invalid_limits')
        return _effective_limits(self._provider_limits, saved or {})

    def _refresh_listener_limit(self):
        listener = self.listener
        if listener is None:
            return
        key = listener.slots.key
        try:
            limits = self._admission_limits([dict(storage=listener.storage, provider=key)])
        except (PersonalError, sqlite3.Error):
            listener.slots.set_limit(0)
        else:
            listener.slots.set_limit(limits.get(key))

    def start(self, items, body, *, launch_limits=None, manual=False, original=None, scheduled=None,
              reviewed_task=None):
        from . import personal_profiles, personal_recovery
        if (getattr(self.listener, 'scrapoxy_members', None) or getattr(self.listener, 'via', None)) and any(
                in_use(self.listener, row['id']) for row in items):
            raise PersonalError('disconnect_first')
        keep = body.get('keep_remaining', False)
        if type(keep) is not bool or (keep and (not manual or original is not None)):
            raise PersonalError('invalid_request')
        stores = {row['storage'] for row in items}
        savable = stores in ({'system'}, {'file'})
        if keep and not savable:
            raise PersonalError('check_plan_storage')
        try:
            task, config, minutes = personal_profiles.validate(body)
            if manual:
                from . import personal_check
                task = personal_check.bind_manual_ca(self.path.parent, task, config)
                if reviewed_task is not None and task != reviewed_task:
                    raise PersonalError('check_profile_changed')
                if original is not None and (task, config['exit_lookup'], minutes) != original.spec:
                    raise PersonalError('check_profile_changed')
        except (ValueError, KeyError, TypeError):
            raise PersonalError('invalid_target') from None
        personal_recovery.check_delay(self, items, config)
        rules = engine.load_local_denylist(self.path.parent)
        engine._require_readable_denylist(rules)
        if any(item['status'] in ('expired', 'delete_pending') for item in items):
            raise PersonalError('invalid_selection')
        retry = body.get('retry_quarantined', False)
        if type(retry) is not bool:
            raise PersonalError('invalid_request')
        count = len(items)
        items = list(personal_profiles.eligible(items, task, minutes, retry, time.time()))
        if not items:
            raise PersonalError('interval_active')
        # File labels may have expired since the last listener update.
        # Validate its own provider even when the selection is unrelated.
        self._refresh_listener_limit()
        limits = self._admission_limits(items)
        remaining = None
        if manual or scheduled:
            remaining = personal_recovery.Remaining(items, task, config, minutes, retry, original=original)
        if scheduled:
            limits = scheduled.begin(remaining, items, limits)
        if keep:
            remaining.saved = personal_recovery.Saved.create(self, items, remaining, limits)
        elif isinstance(original, personal_recovery.Saved):
            remaining.saved = original
            limits = _effective_limits(limits, original.ceilings)
        elif manual and savable and (original is None or original.storage):
            if original:
                limits = _effective_limits(limits, original.ceilings)
            remaining.pin(self, items, config, limits, original)
        self.stop.clear()
        self.progress = dict(checked=0, total=len(items), skipped=count - len(items))
        # A schedule can still be collecting the previous job's result when
        # a new manual check starts. Each worker owns a fresh pair of counters.
        self.outcomes = Counter()
        self._check_queue = _CheckQueue(items, limits, self.listener.slots if self.listener else None,
                                       launch_limits=launch_limits, manual=manual)
        self._check_queue.remaining = remaining
        self._check_queue.scheduled = scheduled
        resuming = original is not None or bool(scheduled and scheduled.resuming)
        self._check_queue.network = (personal_recovery.NetworkWindow(items, task, resuming=resuming)
                                     if remaining else None)
        self._check_queue.batch = (personal_recovery.EncryptedBatch(self._file, config)
                                   if remaining and remaining.saved and remaining.saved.storage == 'file' else None)
        self.worker = threading.Thread(target=self._worker, args=(items, config, rules), daemon=True,
                                       name='personal-check')
        try:
            self.worker.start()
        except RuntimeError:
            self.worker = self._check_queue = None
            raise PersonalError('unavailable') from None
        # The desk lock still excludes the worker's first admission and save.
        if self._check_queue.batch:
            self._file.reuse_check_credentials(True)
        if manual:
            self._remaining = None if remaining.saved else remaining
        return dict(started=True)

    def _require_batch_vault(self, batch):
        if self._file is None or self._file.unlock_id != batch.unlock_id:
            self.stop.set()
            self.progress['error'] = 'vault_locked'
            raise PersonalError('vault_locked')
        try:
            self._file.require_current(batch.unlock_id)
        except Exception as exc:
            self.stop.set()
            self.progress['error'] = 'vault_locked'
            self._discard_file(exc)

    def _flush_checks(self, queue):
        """One short private transaction and one complete seal before acknowledging any row."""
        batch = queue.batch
        if not batch or not batch.rows:
            return
        rows = batch.drain()
        try:
            self._require_batch_vault(batch)
            self._commit_checks(queue, batch.config, rows)
        except Exception:
            self.stop.set()
            self.progress['error'] = 'vault_locked' if self._file is None else 'unavailable'
            raise

    def _commit_checks(self, queue, config, rows):
        """Called under the desk lock. Ordinary checks supply a single receipt."""
        from . import personal_check
        saved = queue.remaining.saved if queue.remaining else None
        conn = self._db[rows[0].storage]
        confirmed = []
        with conn:
            conn.execute('BEGIN IMMEDIATE')
            for row in rows:
                if row.status is not None:
                    if not personal_history.record(conn, row.identifier, row.revision, config['targets'][0],
                                                   row.observation, row.latency, row.stamp, country=row.country,
                                                   **row.facts):
                        if queue.batch:
                            raise PersonalError('check_selection_changed')
                        continue
                    changed = conn.execute('UPDATE personal SET checked_at=?,latency_ms=?,status=?,country=? '
                                           'WHERE id=? AND revision=?',
                                           (row.stamp, row.latency, row.status, row.country,
                                            row.identifier, row.revision))
                    if changed.rowcount != 1:
                        raise PersonalError('check_selection_changed')
                if saved:
                    saved.consume_id(conn, row.identifier)
                confirmed.append(row)
            # Approval may have changed between the reply and the group
            # boundary. Reject the entire unsealed group in that case.
            if queue.batch and '_manual_ca' in config:
                personal_check.require_current_ca(config)
        if queue.batch:
            # A SQLite commit in this vault is still RAM only. No reader,
            # pool or progress callback sees it before durable replacement.
            self._save_file()
        for row in confirmed:
            if queue.remaining:
                queue.remaining.finished(row.identifier)
            if row.status is None:
                _skip_checks(self.progress, 'expired_skipped')
                continue
            comparison = row.facts.get('reference_status')
            if comparison in ('matched', 'changed', 'unverified'):
                counter = 'reference_skipped' if comparison == 'unverified' else 'reference_' + comparison
                self.progress[counter] = self.progress.get(counter, 0) + 1
            self.progress['checked'] += 1
            self.outcomes[row.status] += 1
            for wake, identities in self._pool_wakes.items():
                if (row.identifier, row.revision, row.storage) in identities:
                    wake.set()
            self.trial.on_recorded(row.identifier, row.stamp)

    def _worker(self, items, config, rules, *, check=None):
        try:
            asyncio.run((check or self._check)(items, config, rules))
        except Exception:
            # Never carry a raw transport exception out of this thread.
            with self.lock:
                if self.progress.get('error') != 'vault_locked':
                    self.progress['error'] = 'unavailable'
        finally:
            with self.lock:
                remaining = self._check_queue.remaining
                if remaining is not None and remaining is self._remaining:
                    remaining.settle(self.progress)
                    if not remaining.pending:
                        self._remaining = None
                try:
                    if self._check_queue.batch:
                        self._flush_checks(self._check_queue)
                    else:
                        self._save_file()
                except PersonalError:
                    self.progress['error'] = 'vault_locked'
                except Exception:
                    self.progress['error'] = 'unavailable'
                finally:
                    if self._check_queue.batch and self._file is not None:
                        self._file.reuse_check_credentials(False)
                    self._check_queue = None
                    self.trial.on_finished()

    async def _check(self, items, config, rules):
        from . import personal_check, personal_recovery
        queue = self._check_queue
        reference = personal_check.content_reference(config)
        limiter = _PrivateCheckRun(queue.rate, config, self.stop, items)
        network = queue.network
        limiter.scheduled = queue.scheduled

        def record(rows):
            for row in rows:
                if queue.batch:
                    queue.batch.add(row)
                    if queue.batch.due():
                        self._flush_checks(queue)
                else:
                    self._commit_checks(queue, config, (row,))

        saved = queue.remaining.saved if queue.remaining is not None else None
        if queue.remaining is not None:
            def remember_delay(when):
                # Persist the header immediately, even when stopping the
                # response races the completion of a different worker.
                with self.lock:
                    self.progress['retry_at'] = when
                    if queue.scheduled:
                        queue.scheduled.delay(self, config, when)
                    if saved and saved.storage in self._db:
                        if queue.batch:
                            self._require_batch_vault(queue.batch)
                        saved.delay(self, config, when)
            limiter.on_delay = remember_delay
        countries = quality = run = None
        if config.get('exit_lookup'):
            from .exit_country import ExitCountries
            from .trial_exit_quality import Snapshot
            # The trial pins its sources before launching this worker. Never
            # take a second snapshot or inherit a previous worker's tags.
            with self.lock:
                run = self.trial._worker_run()
            quality = Snapshot.configured() if run is None else run.get('exit_quality')
            countries = ExitCountries(self.path.parent)
            if countries.problem:
                with self.lock:
                    self.progress['error'] = 'geo_unavailable'

        async def consume():
            while True:
                with self.lock:
                    if queue.scheduled and not queue.scheduled.permitted():
                        self.stop.set()
                    if self.closed or self.stop.is_set() or limiter.backoff:
                        return
                    if queue.batch and queue.batch.due():
                        self._flush_checks(queue)
                    selected = queue.take(self.progress)
                    if selected is None and not queue.ready:
                        return
                if selected is None:
                    await asyncio.sleep(.05)
                    continue
                key, item = selected
                measurement = None
                try:
                    with self.lock:
                        if self.closed or self.stop.is_set():
                            return
                        if queue.batch:
                            self._require_batch_vault(queue.batch)
                        if item['expires'] and date.fromisoformat(item['expires']) < date.today():
                            if queue.batch:
                                queue.batch.add(personal_recovery.Receipt(
                                    item['id'], item['revision'], item['storage'], time.time()))
                                continue
                            if saved:
                                conn = self._db[saved.storage]
                                with conn:
                                    conn.execute('BEGIN IMMEDIATE')
                                    saved.consume(conn, item)
                            if queue.remaining is not None:
                                queue.remaining.finished(item['id'])
                            _skip_checks(self.progress, 'expired_skipped')
                            continue
                        store = self._store(item['storage'])
                        access = self._access(store, item)
                        options = {'countries': countries} if countries else {}
                        if run is not None:
                            self.trial.prepare_exit_observer(options)
                        elif quality is not None:
                            options['exit_observer'] = quality.observe
                    endpoint = vaults.parse_endpoint(item['proxy'], normalizer=engine.normalize_custom)
                    measurement = await personal_check.check_one(
                        store, access, endpoint, config, limiter, rules, **options)
                    status, latency, country, observation, transferred, family = measurement
                    # A trace locates the TCP deadline but cannot distinguish
                    # a lost route from a dead proxy. Keep the raw lesson and
                    # no_reply signal even when the outage window never fills.
                    if observation == 'proxy_timeout':
                        observation = 'timeout'
                except (PersonalError, vaults.SecretError):
                    status, latency, country, observation, transferred, family = 'vault_locked', None, None, 'vault_locked', 0, None
                finally:
                    with self.lock:
                        queue.release(key)
                with self.lock:
                    if self.closed or self.stop.is_set():
                        return
                    if '_manual_ca' in config:
                        personal_check.require_current_ca(config)
                    comparison = None
                    if reference is not None:
                        comparison = getattr(measurement, 'reference_status', None)
                        if comparison not in ('matched', 'changed'):
                            comparison = 'unverified'
                    # A companion file can request a pause after the primary GET
                    # succeeded. Keep the service result and stop future dispatch.
                    pause = getattr(measurement, 'reference_pause', None)
                    if network and (limiter.backoff or status == 'network_down' or pause == 'network_down'):
                        # The first explicit pause also protects pending
                        # observations and later errors already in flight.
                        network.pause()
                        if (not limiter.backoff.get('proxy_status') and limiter.backoff.get('target_status')
                                and config['targets'][0]['url'].lower().startswith('https://')):
                            self.progress['target_pause'] = limiter.backoff['target_status']
                    if limiter.backoff.get('proxy_status'):
                        self.progress['proxy_pause'] = limiter.backoff['proxy_status']
                    else:
                        self.progress.pop('proxy_pause', None)
                    if pause and limiter.backoff:
                        self.progress['error'] = pause
                        if limiter.backoff.get('next_attempt_at'):
                            self.progress['retry_at'] = limiter.backoff['next_attempt_at']
                    if status in ('target_unavailable', 'network_down', 'network_uncertain'):
                        self.progress['error'] = status
                        if status == 'network_down' and limiter.backoff.get('local_resource'):
                            self.progress['local_resource'] = limiter.backoff['local_resource']
                        else:
                            self.progress.pop('local_resource', None)
                        if limiter.backoff:
                            # No receipt is committed during service backoff.
                            if reference is not None:
                                self.progress['reference_skipped'] = self.progress.get('reference_skipped', 0) + 1
                            if limiter.backoff.get('next_attempt_at'):
                                self.progress['retry_at'] = limiter.backoff['next_attempt_at']
                                if saved:
                                    remember_delay(self.progress['retry_at'])
                            return
                    labels = None
                    if quality is not None and observation == 'passed' and family:
                        tag = item['id'] if run is None else run.get('exit_tags', {}).get(item['id'])
                        labels = quality.observation(tag)
                    if saved and saved.storage not in self._db:
                        return
                    receipt = personal_recovery.Receipt(
                        item['id'], item['revision'], item['storage'], time.time(), status, observation, latency,
                        country, dict(traffic_bytes=transferred, family=family, exit_quality=labels,
                                      lesson=getattr(measurement, 'lesson', None),
                                      country_evidence=getattr(measurement, 'country_evidence', None),
                                      reference_status=comparison,
                                      reference_parts=getattr(measurement, 'reference_parts', None),
                                      reference_encoding=getattr(measurement, 'reference_encoding', None),
                                      https_connect=getattr(measurement, 'https_connect', None)))
                    rows = [receipt]
                    if network:
                        no_reply = getattr(measurement, 'no_reply', status in ('timeout', 'dns_error'))
                        refusal = getattr(measurement, 'target_refusal', None)
                        host = endpoint.host if no_reply or refusal else None
                        rows = network.observe(host, receipt, no_reply, refusal)
                        if network.paused and not limiter.backoff:
                            limiter.pause_window(refusal)
                            if refusal is None:
                                self.progress['error'] = 'network_uncertain'
                            else:
                                self.progress.update(error='target_unavailable', target_pause=refusal,
                                                     repeated_status=refusal)
                    record(rows)

        async with asyncio.TaskGroup() as group:
            workers = [group.create_task(consume()) for _ in range(min(queue.workers, len(items)))]
            while workers:
                if self.stop.is_set():
                    for task in workers:
                        task.cancel()
                    break
                _, workers = await asyncio.wait(workers, timeout=.1)
                # Even a single fast result before a stalled reply is sealed
                # on time. No timer thread, extra writer or background key.
                if queue.batch:
                    with self.lock:
                        if queue.batch.due():
                            self._flush_checks(queue)
        with self.lock:
            if reference is not None and network and network.deferred_replies:
                self.progress['reference_skipped'] = (self.progress.get('reference_skipped', 0)
                                                       + network.deferred_replies)
            if network and network.held and not self.closed and not self.stop.is_set():
                if '_manual_ca' in config:
                    personal_check.require_current_ca(config)
                record(network.release())

    def _open_listener(self, items, body, *, port=0, upstream_dns=None, network_handoff=None,
                       udp_associate=None, pac_guard=None, protected=False, client_timeout=None, client_limit=None, via=None):
        from . import personal_blocklist, personal_usage, provider_budget
        from .personal_gateway import MediaFilter, PersonalListener, asset_cache_from_request
        if self.listener or len(items) != 1 or body.get('confirm') is not True:
            raise PersonalError('confirmation_required')
        if self._listener_usage is not None:
            raise PersonalError('device_usage_unavailable')
        if pac_guard is not None and ('device_id' in body or 'asset_cache_origins' in body
                                      or udp_associate is not None or upstream_dns is not None
                                      or network_handoff is not None):
            raise PersonalError('invalid_request')
        if {'blocklist', 'blocklist_path', 'path', 'file'} & body.keys():
            raise PersonalError('invalid_request')
        try:
            media_filter = MediaFilter.from_request(body)
        except ValueError:
            raise PersonalError('invalid_request') from None
        try:
            domain_blocklist = personal_blocklist.from_request(body)
        except personal_blocklist.BlocklistChanged:
            raise PersonalError('blocklist_changed') from None
        item = items[0]
        if not item['auth'] or item['status'] != 'passed' or (item.get('history') or {}).get('quarantined'):
            raise PersonalError('check_first')
        listener_options = {}
        if via is not None:
            if not protected or set(body) != {'confirm'}:
                raise PersonalError('invalid_request')
            listener_options['via'] = via
        if 'backlog' in body or 'prefer_connect' in body or 'broker_limits' in body:
            backlog = body.get('backlog', 100)
            prefer_connect = body.get('prefer_connect', False)
            if (type(backlog) is not int or not 1 <= backlog <= 100 or type(prefer_connect) is not bool
                    or protected or network_handoff is not None or udp_associate is not None or pac_guard is not None
                    or 'device_id' in body or 'asset_cache_origins' in body
                    or prefer_connect and not item['proxy'].startswith(('http://', 'https://'))):
                raise PersonalError('invalid_request')
            listener_options = dict(backlog=backlog, prefer_connect=prefer_connect)
            if 'broker_limits' in body:
                from .broker_limits import Limits
                try:
                    listener_options['broker_limits'] = Limits.parse(body['broker_limits'])
                except ValueError:
                    raise PersonalError('invalid_request') from None
        provider_key = _provider_name(item['provider']).casefold()
        provider_limit = self._admission_limits(items).get(provider_key)
        from .traffic_budget import TrafficBudget
        budget = None
        enforce = body.get('hard_limit', True)
        if type(enforce) is not bool:
            raise PersonalError('invalid_request')
        if enforce and item['limit_mb']:
            charged = max(item['traffic_bytes'], item.get('reserved_bytes', 0))
            budget = TrafficBudget(item['limit_mb'] * 1_000_000, used_bytes=charged)
            if budget.exhausted:
                raise PersonalError('budget_exhausted')
        store = self._store(item['storage'])
        access = self._access(store, item)
        endpoint = vaults.parse_endpoint(item['proxy'], normalizer=engine.normalize_custom)
        try:
            asset_cache = asset_cache_from_request(body, endpoint, access, item.get('country'))
        except ValueError:
            raise PersonalError('invalid_request') from None
        rules = engine.load_local_denylist(self.path.parent)
        if rules.error or rules.match(endpoint.canonical):
            raise PersonalError('blocked')
        store.conn.execute('CREATE TABLE IF NOT EXISTS private_traffic('
                           'id TEXT PRIMARY KEY REFERENCES personal(id) ON DELETE CASCADE, bytes INTEGER NOT NULL)')
        store.conn.execute('CREATE TABLE IF NOT EXISTS private_holds('
                           'id TEXT PRIMARY KEY REFERENCES personal(id) ON DELETE CASCADE, ceiling INTEGER NOT NULL)')
        with store.resolve(access.id, access_revision=item['revision']):
            pinned = None
            with store.conn:
                store.conn.execute('BEGIN IMMEDIATE')
                if 'device_id' in body:
                    from . import listener_usage
                    pinned = listener_usage.binding(self, body, item, store, access)
                reservation = provider_budget.reserve(
                    self, item['storage'], provider_key, budget, access_id=access.id, revision=item['revision'])
                usage_id = personal_usage.begin(
                    store.conn, item['provider'], access_id=access.id, revision=item['revision'], storage=item['storage'])
                if budget:
                    # Reservations are liabilities, not observed traffic.
                    store.conn.execute('INSERT OR REPLACE INTO private_holds VALUES(?,?)',
                                       (access.id, item['limit_mb'] * 1_000_000))
            if item['storage'] == 'file':
                self._save_file()
            try:
                if pinned is not None:
                    self._listener_usage = listener_usage.start(self.path.parent, pinned)
                self.listener = PersonalListener(self.path.parent, endpoint, access, store.vault, item['expires'], port=port,
                                                 device_limit=self._listener_usage.limit if self._listener_usage else None,
                                                 grant_guard=(self._listener_usage.guard if self._listener_usage
                                                              else pac_guard),
                                                 traffic_budget=budget, provider_budget=reservation, provider_key=provider_key,
                                                 provider_limit=provider_limit, media_filter=media_filter,
                                                 domain_blocklist=domain_blocklist, asset_cache=asset_cache,
                                                 upstream_dns=upstream_dns, **listener_options,
                                                 **({'client_timeout': client_timeout, 'client_limit': client_limit}
                                                    if client_timeout is not None or client_limit is not None else {}),
                                                 **({'protected': True} if protected else {}),
                                                 **({'udp_associate': udp_associate}
                                                    if udp_associate is not None else {}),
                                                 **({'network_handoff': network_handoff}
                                                    if network_handoff is not None else {}))
            except Exception:
                with store.conn:
                    store.conn.execute('BEGIN IMMEDIATE')
                    personal_usage.cancel(store.conn, usage_id)
                    if reservation is not None:
                        reservation.settle()
                    if budget:
                        self._settle_hold(store.conn, access.id, item.get('reserved_bytes'))
                if item['storage'] == 'file':
                    self._save_file()
                self._settle_listener_usage()
                raise
            self.listener.storage = item['storage']
            self.listener.usage_id = usage_id
            self.listener.accounted_bytes = 0
            self.listener.prior_hold = item.get('reserved_bytes')
            if self.listener.prior_hold is not None:
                self.listener.prior_hold = max(item['traffic_bytes'], self.listener.prior_hold)
        # PAC callers publish only after their readiness probe. A full
        # listing would also initialize the OS vault for a file-only job.
        if pac_guard is None and not protected:
            return self.listing()

    @staticmethod
    def _settle_hold(conn, access_id, prior):
        if prior is None:
            conn.execute('DELETE FROM private_holds WHERE id=?', (access_id,))
        else:
            conn.execute('INSERT OR REPLACE INTO private_holds VALUES(?,?)', (access_id, prior))

    def _settle_listener_usage(self):
        if self._listener_usage is not None:
            self._listener_usage.finish()
            self._listener_usage = None

    def _close_listener(self):
        listener = self.listener
        if listener is None:
            self._settle_listener_usage()
            return
        # A Windows PAC port has no stored account, usage row or budget hold.
        from .corporate_pac_port import KerberosListener
        if isinstance(listener, KerberosListener):
            listener.close()
            if listener.thread.is_alive():
                raise PersonalError('busy')
            self.listener = None
            return
        if getattr(listener, 'scrapoxy_members', None):
            listener.close()
            if listener.thread.is_alive():
                raise PersonalError('busy')
            listener.settle(self)
            self.listener = None
            return
        udp = getattr(listener, '_udp_associate', None)
        if udp is not None:
            udp.stop()
        stopped = False
        try:
            listener.close()
            if listener.thread.is_alive():
                raise PersonalError('busy')
            stopped = True
        finally:
            conn = self._db[listener.storage]
            observed = listener.total_bytes()
            delta = max(0, observed - listener.accounted_bytes)
            with conn:
                conn.execute('BEGIN IMMEDIATE')
                conn.execute('INSERT INTO private_traffic(id,bytes) VALUES(?,?) '
                             'ON CONFLICT(id) DO UPDATE SET bytes=bytes+excluded.bytes',
                             (listener.access_id, delta))
                if stopped:
                    if listener.provider_budget is not None:
                        listener.provider_budget.settle()
                    if listener.usage_id is not None or self._listener_usage is not None:
                        counts = listener.final_usage()
                        if self._listener_usage is not None:
                            self._listener_usage.capture(counts, observed)
                        if listener.usage_id is not None:
                            from . import personal_usage
                            personal_usage.settle(conn, listener.usage_id, counts, observed)
                    prior = listener.prior_hold
                    self._settle_hold(conn, listener.access_id, None if prior is None else prior + observed)
            listener.accounted_bytes += delta
            if stopped:
                self.listener = None
                self._settle_listener_usage()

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
            from . import personal_via
            return personal_via.check(self, body)
        if action in ('connect-udp', 'extend-udp'):
            from . import personal_udp_desktop
            if action == 'extend-udp':
                return personal_udp_desktop.extend(self, body)
            return personal_udp_desktop.start(self, body)
        if action == 'device-options':
            from . import listener_usage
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
            from . import personal_blocklist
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
                from . import personal_check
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
            from . import attempt_report
            return attempt_report.private_action(self, body)
        if action == 'check-progress':
            if body:
                raise PersonalError('invalid_request')
            return dict(running=self.running, progress=dict(self.progress))
        if action == 'pair-default':
            from . import personal_pair_default
            return personal_pair_default.action(self, body)
        if action == 'ipv6-history':
            from . import personal_history_family
            return personal_history_family.desktop_history(self, body)
        if action == 'reference-store':
            from . import reference_store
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
            from . import scrapoxy_import
            return scrapoxy_import.selection(self, body)
        if action in ('provider-usage', 'provider-budget'):
            storage = body.get('storage')
            if storage not in ('session', 'system', 'file'):
                raise PersonalError('invalid_request')
            if storage == 'system' and storage not in self._db and self.path.exists():
                self._db[storage] = _connect(self.path)
            if action == 'provider-budget':
                from . import provider_budget
                return provider_budget.action(self, body)
            from . import personal_usage
            return personal_usage.summary(self._db.get(storage), body)
        if action == 'integrity-site':
            import base64
            from . import integrity, personal_reference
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
                from . import renewal_alerts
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
                from . import purchase_history
                if action == 'purchase-providers':
                    return dict(providers=purchase_history.providers(self._db))
                denylist_path = None
                if isinstance(body, dict) and body.get('blacklist_overlap') is True:
                    from . import purchase_denylist
                    if not os.environ.get(purchase_denylist.ENV_NAME):
                        # Session and unlocked file storage both use in-memory SQLite.
                        denylist_path = self.path.parent / purchase_denylist.DEFAULT_FILENAME
                try:
                    return purchase_history.build(self._db, body, public_conn=public_conn,
                                                  asn_lookup=asn_lookup, denylist_path=denylist_path)
                except purchase_history.PurchaseError as exc:
                    raise PersonalError(exc.code) from None
            if action == 'provider-report':
                from . import provider_report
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
            from . import selection_personal
            return selection_personal.action(self, body, launch_limits=launch_limits)
        if action == 'check-save':
            from . import personal_recovery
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
                from . import personal_recovery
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
            from . import selection_personal
            if selection_personal.exhausted(self, selected):
                raise PersonalError('budget_exhausted')
            return self.start(selected, body, launch_limits=launch_limits, manual=True, original=remaining)
        if action.startswith('vault-'):
            return self._file_action(action, body)
        if action in ('profile-save', 'profile-delete'):
            from . import personal_profiles
            personal_profiles.change(self, action, body)
            return self.listing()
        if action == 'import':
            return self.add(body)
        if action in ('telegram-read', 'telegram-import'):
            from . import telegram_receive
            return telegram_receive.desktop(self, action, body)
        if action in ('telegram-preview', 'telegram-export'):
            from . import telegram_profile
            return telegram_profile.desktop(self, action, body)
        if action == 'export-templates':
            from .export_templates import library
            return library(self.path.parent, body)
        batch = None
        if action == 'check' and 'scrapoxy_batch' in body:
            from . import scrapoxy_import
            batch, items = scrapoxy_import.check_items(self, body)
        else:
            items = self._selected(body, manual_check=manual)
        if (self.listener and action in ('rotate', 'update', 'delete', 'check', 'family-check')
                and any(in_use(self.listener, item['id']) for item in items)):
            raise PersonalError('disconnect_first')
        if action == 'family-export':
            from . import ipv6_pair_export
            return ipv6_pair_export.desktop_export(self, items, body)
        if action in ('family-check', 'family-history'):
            from . import personal_family_check
            result = personal_family_check.action(self, items, action, body)
            if action == 'family-history':
                from . import ipv6_pair_export
                ipv6_pair_export.desktop_tokens(self, items, result['runs'])
            return result
        if action == 'family-report':
            from . import personal_history_family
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

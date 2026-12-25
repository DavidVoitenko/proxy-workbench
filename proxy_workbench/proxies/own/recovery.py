"""Manual remainders and service holds shared with confirmed private schedules."""
from __future__ import annotations

import math
import hashlib
import hmac
import json
from dataclasses import dataclass
import secrets
import time

from .desk import PersonalError
from ..checks.engine import TARGET_OUTAGE_HOSTS, TARGET_OUTAGE_WINDOW_S


@dataclass(frozen=True, repr=False)
class Receipt:
    """Only fields needed for history and notification. No transport or response body."""
    identifier: str
    revision: int
    storage: str
    stamp: float
    status: str | None = None  # None means it expired before admission.
    observation: str | None = None
    latency: float | None = None
    country: str | None = None
    facts: dict | None = None


class NetworkWindow:
    """One bounded streak of silence or matching HTTPS errors per check."""

    def __init__(self, items, task, *, resuming):
        from . import history as personal_history
        # A resumed selection may no longer contain the successful entry.
        since = time.time() - personal_history.DAY
        self.armed = resuming or any(
            site['profile_id'] == task and (site.get('last_ok') or 0) >= since
            for item in items for site in (item.get('history') or {}).get('sites', ()))
        self.held = []
        self.refusal = None
        self.deferred_replies = 0
        self.paused = False

    def release(self):
        ready = [row for _, _, row in self.held]
        self.held.clear()
        return ready

    def pause(self):
        # Uncommitted entries are already in the original remainder.
        self.paused = True
        if self.refusal is not None:
            self.deferred_replies += len(self.held)
        self.held.clear()

    def observe(self, host, receipt, no_reply, refusal=None):
        if not no_reply and refusal is None:
            if receipt.status == 'passed':
                self.armed = True
            return self.release() + [receipt]
        if self.paused:
            if refusal is not None:
                self.deferred_replies += 1
            return []
        # A target that answers over TLS supplies evidence even on the first
        # run. Silence still requires earlier success or a manual resume.
        ready = self.release() if self.refusal != refusal else []
        self.refusal = refusal
        if no_reply and not self.armed:
            return ready + [receipt]
        now = time.monotonic()
        while self.held and (now - self.held[0][0] > TARGET_OUTAGE_WINDOW_S or len(self.held) >= 16):
            ready.append(self.held.pop(0)[2])
        self.held.append((now, host, receipt))
        # Credentials, ports and protocols on the same host count once.
        if len({key for _, key, _ in self.held}) >= TARGET_OUTAGE_HOSTS:
            self.pause()
        return ready


class EncryptedBatch:
    """Bounded staging only. The desk holds its lock for staging and draining."""

    MAX_ROWS = 16
    MAX_WAIT_S = 1.0

    def __init__(self, vault, config):
        self.unlock_id = vault.unlock_id
        self.config = config
        self.rows = []
        self.due_at = None

    def add(self, receipt):
        if not self.rows:
            self.due_at = time.monotonic() + self.MAX_WAIT_S
        self.rows.append(receipt)

    def due(self):
        return bool(self.rows) and (len(self.rows) >= self.MAX_ROWS or time.monotonic() >= self.due_at)

    def drain(self):
        # Do not retry a failed transaction from cleanup. Only the durable
        # plan in the last successfully sealed file may be resumed.
        rows, self.rows = self.rows, []
        self.due_at = None
        return rows


class Remaining:
    """All calls are under the PersonalDesk lock. No URL, passwords or bodies are retained."""

    def __init__(self, items, task, config, minutes, retry, *, original=None):
        self.token = secrets.token_hex(16)
        self.spec = task, config['exit_lookup'], minutes
        self.retry = retry
        self.pending = {row['id']: self.identity(row) for row in items}
        self.total = len(items) if original is None else original.total
        self.retry_at = None
        self.until = None
        self.saved = None
        self.storage = None
        self.keys = {}
        self.ceilings = {}

    def pin(self, desk, items, config, limits, original):
        """Keep enough evidence in RAM to save this selection later by consent."""
        from .desk import _provider_name
        self.storage = items[0]['storage']
        self.salt = original.salt if original else secrets.token_bytes(16)
        self.site = _digest(self.salt, 'site', _origin(config))
        providers = {_provider_name(row['provider']).casefold() for row in items}
        self.ceilings = {key: limits[key] for key in providers & limits.keys()}
        self.keys = dict(_bindings(desk._db[self.storage], self.salt, tuple(self.pending)))
        if (len(self.keys) != len(items) or
                original and any(original.keys[key] != tag for key, tag in self.keys.items())):
            raise PersonalError('check_selection_changed')

    @staticmethod
    def identity(row):
        return row['storage'], row['revision'], row['checked_at']

    def finished(self, identifier):
        self.pending.pop(identifier, None)
        self.keys.pop(identifier, None)

    def settle(self, progress):
        when = progress.get('retry_at')
        if type(when) in (float, int) and math.isfinite(when) and when > time.time():
            self.retry_at = when
            self.until = time.monotonic() + (when - time.time())

    def waiting(self):
        return self.until is not None and (time.monotonic() < self.until or time.time() < self.retry_at)

    def summary(self):
        result = dict(token=self.token, pending=len(self.pending), total=self.total, retry=self.retry)
        if self.storage:
            result['save_storage'] = self.storage
        if self.waiting():
            result['retry_at'] = min(253402300799, max(self.retry_at, time.time() + self.until - time.monotonic()))
        return result

    def select(self, desk, body):
        if self.waiting():
            raise PersonalError('check_cooldown')
        if (body.get('confirm') is not True or body.get('retry_quarantined', False) is not self.retry or
                set(body) - {'token', 'confirm', 'retry_quarantined', 'target', 'expected_status',
                             'reference', 'reference_pair', 'ipv6_pin', 'contains', 'interval_min', 'exit_lookup',
                             'check_certificates'}):
            raise PersonalError('invalid_request')
        if _manual_spec(desk, body) != self.spec:
            raise PersonalError('check_profile_changed')
        return self.rows(desk)

    def rows(self, desk):
        # An interrupted check never expands to newly imported, replaced or moved accounts.
        # Another run or a provider edit can invalidate an old selection between clicks.
        records = {}
        wanted = tuple(self.pending)
        for row in desk._items(access_ids=wanted, manual_check=True):
            key = row['id']
            if key not in self.pending:
                continue
            if (key in records or self.identity(row) != self.pending[key] or
                    row['status'] in ('expired', 'delete_pending')):
                raise PersonalError('check_selection_changed')
            records[key] = row
        if len(records) != len(wanted):
            raise PersonalError('check_selection_changed')
        if desk.listener and desk.listener.access_id in records:
            raise PersonalError('disconnect_first')
        return [records[key] for key in wanted]


def _manual_spec(desk, body):
    from . import check as personal_check, profiles as personal_profiles
    try:
        task, config, minutes = personal_profiles.validate(body)
        task = personal_check.bind_manual_ca(desk.path.parent, task, config)
    except (ValueError, KeyError, TypeError):
        raise PersonalError('invalid_target') from None
    return task, config['exit_lookup'], minutes


def _digest(salt, *values):
    return hashlib.sha256(salt + json.dumps(values, separators=(',', ':'), allow_nan=False).encode()).digest()


def _bindings(conn, salt, ids=None):
    # The opaque access handle alone would not detect a replaced endpoint,
    # credential rotation, metadata edit or a measurement made in another run.
    sql = """SELECT p.id,p.revision,p.checked_at,p.status,p.expires,p.provider,p.limit_mb,
                    a.endpoint_id,a.mode,a.secret_ref,a.access_revision,a.created_at,a.rotated_at,
                    e.canonical
             FROM personal p JOIN accesses a ON a.id=p.id
             JOIN endpoints e ON e.id=a.endpoint_id"""
    # On creation the IDs are known. A restored plan has only salted tags
    # and must still match them against all current records.
    if ids is None:
        for row in conn.execute(sql):
            yield row[0], _digest(salt, 'access', *row)
        return
    for offset in range(0, len(ids), 500):
        chunk = ids[offset:offset + 500]
        marks = ','.join('?' for _ in chunk)
        for row in conn.execute(sql + f' WHERE p.id IN ({marks})', chunk):
            yield row[0], _digest(salt, 'access', *row)


def _has(conn, table):
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()


def _origin(config):
    from . import history as personal_history
    return personal_history._profile(config['targets'][0])[0]


def check_delay(desk, items, config):
    """Forgetting a selection must not cancel a service's Retry-After."""
    origin = None
    for storage in {item['storage'] for item in items}:
        conn = desk._db[storage]
        if not _has(conn, 'private_check_delay'):
            continue
        if origin is None:
            origin = _origin(config)
        for salt, tag, retry_at in conn.execute('SELECT salt,site,retry_at FROM private_check_delay'):
            if (not isinstance(salt, bytes) or len(salt) != 16 or not isinstance(tag, bytes)
                    or type(retry_at) not in (int, float) or not 0 < retry_at <= 253402300799):
                raise PersonalError('invalid_record')
            wait = desk._check_waits.get(tag, 0) - desk.schedule._elapsed()
            if (retry_at > time.time() or wait > 0) and hmac.compare_digest(_digest(salt, 'site', origin), tag):
                error = PersonalError('check_cooldown')
                error.retry_at = max(retry_at, time.time() + wait)
                raise error


def _insert_delay(desk, conn, salt, tag, when):
    conn.execute("""CREATE TABLE IF NOT EXISTS private_check_delay(
        salt BLOB NOT NULL,site BLOB PRIMARY KEY,retry_at REAL NOT NULL)""")
    elapsed = desk.schedule._elapsed()
    for old, in conn.execute('SELECT site FROM private_check_delay WHERE retry_at<=?', (time.time(),)).fetchall():
        if desk._check_waits.get(old, 0) <= elapsed:
            conn.execute('DELETE FROM private_check_delay WHERE site=?', (old,))
            desk._check_waits.pop(old, None)
    conn.execute('INSERT OR REPLACE INTO private_check_delay VALUES(?,?,?)', (salt, tag, when))


def record_delay(desk, storage, salt, config, when, *, manual=False):
    """Save a site hold independently of either kind of private queue."""
    conn = desk._db[storage]
    tag = _digest(salt, 'site', _origin(config))
    elapsed = desk.schedule._elapsed()
    with conn:
        conn.execute('BEGIN IMMEDIATE')
        _insert_delay(desk, conn, salt, tag, when)
        if manual:
            conn.execute('UPDATE private_check_plan SET retry_at=? WHERE slot=1 AND salt=?', (when, salt))
    desk._check_waits[tag] = elapsed + max(0, when - time.time())
    if storage == 'file':
        desk._save_file()


def _require_ready(store, access):
    from proxy_workbench.base import secrets as vaults
    if access.secret_ref:
        try:
            if store.vault.state(access.secret_ref) == vaults.STATE_READY:
                return
        except vaults.SecretError:
            pass
        raise PersonalError('vault_unavailable')


class Saved:
    """One private queue. Only salted identities and scheduling facts reach SQLite."""

    def __init__(self, storage, salt, profile, total, retry, retry_at, count):
        self.storage = storage
        self.salt = salt
        self.profile = profile
        self.total = total
        self.retry = bool(retry)
        self.retry_at = retry_at
        self.count = count
        self.keys = {}
        self.ceilings = {}
        self.spec = None

    @classmethod
    def load(cls, desk, storage):
        conn = desk._db.get(storage)
        if conn is None or not _has(conn, 'private_check_plan'):
            return None
        row = conn.execute("""SELECT salt,profile,total,retry,retry_at,
                              (SELECT count(*) FROM private_check_tail) FROM private_check_plan WHERE slot=1""").fetchone()
        if row is None:
            return None
        salt, profile, total, retry, when, count = row
        if (not isinstance(salt, bytes) or len(salt) != 16 or not isinstance(profile, bytes) or len(profile) != 32
                or type(total) is not int or not 0 < count <= total or retry not in (0, 1)
                or when is not None and (type(when) not in (int, float) or not 0 < when <= 253402300799)):
            raise PersonalError('invalid_record')
        return cls(storage, *row)

    def matches(self, spec):
        return hmac.compare_digest(self.profile, _digest(self.salt, 'profile', spec, self.retry))

    def summary(self, desk):
        # A browser token cannot outlive this process or the current file unlock.
        key = desk._check_seed if self.storage == 'system' else desk._file.unlock_id
        message = _digest(self.salt, self.storage, self.count, self.total, self.retry, self.retry_at)
        token = hmac.new(key, self.profile + message, hashlib.sha256).hexdigest()[:32]
        result = dict(saved=True, storage=self.storage, total=self.total, pending=self.count,
                      retry=self.retry, token=token)
        if self.retry_at and self.retry_at > time.time():
            result['retry_at'] = self.retry_at
        return result

    @classmethod
    def create(cls, desk, items, remaining, limits):
        from .desk import _provider_name
        storage = items[0]['storage']
        store = desk._store(storage)
        conn = store.conn
        salt = remaining.salt if remaining.storage else secrets.token_bytes(16)
        when = remaining.summary().get('retry_at')
        plan = cls(storage, salt, _digest(salt, 'profile', remaining.spec, remaining.retry),
                   remaining.total, remaining.retry, when, len(items))
        with conn:
            conn.execute('BEGIN IMMEDIATE')
            if cls.load(desk, storage) is not None:
                raise PersonalError('check_plan_exists')
            conn.execute("""CREATE TABLE IF NOT EXISTS private_check_plan(
                slot INTEGER PRIMARY KEY CHECK(slot=1),salt BLOB NOT NULL,profile BLOB NOT NULL,
                total INTEGER NOT NULL,retry INTEGER NOT NULL,retry_at REAL)""")
            conn.execute("""CREATE TABLE IF NOT EXISTS private_check_tail(
                position INTEGER PRIMARY KEY,identity BLOB UNIQUE NOT NULL,ceiling INTEGER)""")
            if conn.execute('SELECT 1 FROM private_check_tail LIMIT 1').fetchone():
                raise PersonalError('invalid_record')
            conn.execute('INSERT INTO private_check_plan VALUES(1,?,?,?,?,?)',
                         (salt, plan.profile, plan.total, int(plan.retry), when))
            # The site hold must survive deleting the plan, even if Desktop
            # exits immediately after saving an interrupted manual check.
            if when:
                _insert_delay(desk, conn, salt, remaining.site, when)
            plan.keys = dict(_bindings(conn, salt, tuple(remaining.pending)))
            if len(plan.keys) != len(items):
                raise PersonalError('check_selection_changed')
            for pos, item in enumerate(items):
                if remaining.storage and remaining.keys[item['id']] != plan.keys[item['id']]:
                    raise PersonalError('check_selection_changed')
                access = desk._access(store, item)
                if remaining.storage:
                    _require_ready(store, access)
                ceiling = limits.get(_provider_name(item['provider']).casefold())
                conn.execute('INSERT INTO private_check_tail VALUES(?,?,?)', (pos, plan.keys[item['id']], ceiling))
        if storage == 'file':
            desk._save_file()
        if when:
            desk._check_waits[remaining.site] = desk.schedule._elapsed() + max(0, when - time.time())
        return plan

    def select(self, desk, body):
        from .desk import CHECK_WORKERS, _provider_name
        if self.retry_at and self.retry_at > time.time():
            raise PersonalError('check_cooldown')
        if (body.get('confirm') is not True or body.get('retry_quarantined', False) is not self.retry or
                set(body) - {'token', 'confirm', 'retry_quarantined', 'target', 'expected_status',
                             'reference', 'reference_pair', 'ipv6_pin', 'contains', 'interval_min', 'exit_lookup',
                             'check_certificates'}):
            raise PersonalError('invalid_request')
        self.spec = _manual_spec(desk, body)
        if not self.matches(self.spec):
            raise PersonalError('check_profile_changed')
        store = desk._store(self.storage)
        queue = list(store.conn.execute('SELECT identity,ceiling FROM private_check_tail ORDER BY position'))
        wanted = {tag for tag, _ in queue}
        by_tag = {tag: key for key, tag in _bindings(store.conn, self.salt) if tag in wanted}
        if len(by_tag) != self.count or len(queue) != self.count:
            raise PersonalError('check_selection_changed')
        rows = desk._selected(dict(ids=[by_tag[tag] for tag, _ in queue], keep_remaining=True),
                              manual_check=True)
        for item, (tag, old) in zip(rows, queue):
            if item['storage'] != self.storage or item['status'] in ('expired', 'delete_pending'):
                raise PersonalError('check_selection_changed')
            _require_ready(store, desk._access(store, item))
            if desk.listener and item['id'] == desk.listener.access_id:
                raise PersonalError('disconnect_first')
            self.keys[item['id']] = tag
            if old is not None:
                if type(old) is not int or not 1 <= old <= CHECK_WORKERS:
                    raise PersonalError('invalid_record')
                provider = _provider_name(item['provider']).casefold()
                self.ceilings[provider] = min(old, self.ceilings.get(provider, old))
        return rows

    def consume(self, conn, item):
        self.consume_id(conn, item['id'])

    def consume_id(self, conn, identifier):
        # Called in the same transaction as the personal history insert.
        if conn.execute('DELETE FROM private_check_tail WHERE identity=? AND EXISTS '
                        '(SELECT 1 FROM private_check_plan WHERE slot=1 AND salt=?)',
                        (self.keys[identifier], self.salt)).rowcount != 1:
            raise PersonalError('check_selection_changed')
        conn.execute('DELETE FROM private_check_plan WHERE slot=1 AND NOT EXISTS '
                     '(SELECT 1 FROM private_check_tail)')

    def delay(self, desk, config, when):
        if not when or when <= time.time() or (self.retry_at and when <= self.retry_at):
            return
        record_delay(desk, self.storage, self.salt, config, when, manual=True)
        self.retry_at = when

    def forget(self, desk):
        conn = desk._db[self.storage]
        with conn:
            conn.execute('BEGIN IMMEDIATE')
            if conn.execute('DELETE FROM private_check_plan WHERE slot=1 AND salt=?', (self.salt,)).rowcount != 1:
                raise PersonalError('check_selection_changed')
            conn.execute('DELETE FROM private_check_tail')
        if self.storage == 'file':
            desk._save_file()


def saved_checks(desk):
    for storage in ('system', 'file'):
        plan = Saved.load(desk, storage)
        if plan is not None:
            yield plan


def saved_summaries(desk, profiles):
    """Only link to positions in this listing. Never export or persist the comparison keys."""
    from . import check as personal_check
    plans = list(saved_checks(desk))
    summaries = [plan.summary(desk) for plan in plans]
    if not plans:
        return summaries
    for index, entry in enumerate(profiles):
        body = entry['spec']
        try:
            # Visible pairs already contain the approved local snapshot. For
            # ordinary profiles resolve the same defaults as check-resume.
            if 'reference_pair' not in body:
                body = personal_check.with_saved_reference(desk.path.parent, body, desk._db)
            spec = _manual_spec(desk, body)
        except (PersonalError, ValueError):
            # An unavailable local reference or CA must not hide the plan.
            continue
        for plan, summary in zip(plans, summaries):
            if plan.matches(spec):
                summary.setdefault('matching_profiles', []).append(index)
    return summaries


def resolve(desk, token):
    if isinstance(token, str) and token.isascii():
        for plan in saved_checks(desk):
            if hmac.compare_digest(plan.summary(desk)['token'], token):
                return plan
    raise PersonalError('check_selection_changed')

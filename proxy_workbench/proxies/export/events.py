"""Preview completed publications, archive counts locally or post them to a loopback webhook."""
from __future__ import annotations

import argparse
from contextlib import closing
import hashlib
from http.client import HTTPConnection, HTTPException, HTTPResponse, HTTPSConnection
import io
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import sqlite3
import ssl
import stat
import sys
import threading
import time
from time import monotonic

from . import service as exportsvc
from proxy_workbench.base.maintenance import exclusive_lock


WEBHOOK_ENV = 'PROXY_WORKBENCH_EXPORT_WEBHOOK'
JOURNAL = 'export-events.sqlite3'
LOCK = 'export-events.lock'
INBOX = 'export-inbox.sqlite3'
INBOX_LOCK = 'export-inbox.lock'
COMMANDS_JOURNAL = 'export-commands.sqlite3'
COMMANDS_LOCK = 'export-commands.lock'
POLL_SECONDS = 3
TIMEOUT = 5
MAX_REPLY_BYTES = 64 * 1024
# A stuck system resolver must not accumulate threads in watch mode.
_LOOKUPS = threading.BoundedSemaphore(3)
# Journal schema 2 adds the last confirmed summary, a receiver backoff and a
# bounded outcome log. Version 0/1 files (one delivery table) migrate in place.
SCHEMA = 2
OUTCOME_LIMIT = 500
STATUS_LIMIT = 20
# After a failed delivery cycle the watcher waits 60 s, doubling to an hour.
# A 429 Retry-After in seconds is honored up to one day.
BACKOFF_BASE = 60
BACKOFF_MAX = 3600
RETRY_AFTER_MAX = 86400
# A restricted origin-form request target. No URL join,
# credentials, arbitrary authority, encoded separators or ambiguous whitespace.
_TARGET = (
    r'(?:/[a-zA-Z0-9._~-]+)+/?'
    r'(?:\?[a-zA-Z0-9._~-]+=[a-zA-Z0-9._~-]+(?:&[a-zA-Z0-9._~-]+=[a-zA-Z0-9._~-]+)*)?'
)
_LOCAL_URL = re.compile(r'http://127\.0\.0\.1:([1-9][0-9]{0,4})(' + _TARGET + r')')
_REMOTE_URL = re.compile(
    r'https://([a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?'
    r'(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)*)'
    r'(?::([1-9][0-9]{0,4}))?(' + _TARGET + r')'
)
_FINISHED = {'complete', 'want_reached', 'want_short_endpoint', 'want_short_ip', 'want_short_exit',
             'want_unreachable_endpoint', 'want_unreachable_ip', 'want_unreachable_exit'}


def _endpoint(value, allow_remote=False):
    if not value or len(value) > 2048:
        return None
    match = _LOCAL_URL.fullmatch(value)
    if match:
        port, target = int(match[1]), match[2]
        if port > 65535 or set(target.partition('?')[0].split('/')) & {'.', '..'}:
            return None
        return 'http', '127.0.0.1', port, target
    if not allow_remote:
        return None
    match = _REMOTE_URL.fullmatch(value)
    if not match:
        return None
    host, raw_port, target = match[1], match[2], match[3]
    port = int(raw_port) if raw_port else 443
    if len(host) > 253 or port > 65535 or set(target.partition('?')[0].split('/')) & {'.', '..'}:
        return None
    # Resolvers may interpret shortened, octal or hex spellings as an IP
    # while TLS treats the same string as a DNS name. Require dotted decimal.
    if all(re.fullmatch(r'[0-9]+|0[xX][a-fA-F0-9]*', label) for label in host.split('.')):
        try:
            ipaddress.IPv4Address(host)
        except ValueError:
            return None
    return 'https', host, port, target


def _pointer(root):
    if root.is_symlink() or (root / 'generations').is_symlink():
        raise ValueError
    try:
        pointer = exportsvc._report_json(root / exportsvc.POINTER_NAME)
    except FileNotFoundError:
        return None
    if (not isinstance(pointer, dict) or pointer.get('kind') != 'published'
            or not exportsvc.valid_generation_name(pointer.get('generation')) or len(pointer['generation']) > 128):
        raise ValueError
    return pointer


def _status(root, pointer, generation=None):
    """Return the generation folder and its status, which must match the pointer."""
    name = generation or pointer['generation']
    proofs = exportsvc._publication_window(pointer)
    if name != pointer['generation'] and name not in proofs:
        raise ValueError
    folder = root / 'generations' / name
    if folder.is_symlink():
        raise ValueError
    status = exportsvc._report_json(folder / 'status.json')
    if (not isinstance(status, dict) or type(status.get('schema_version')) is not int
            or status['schema_version'] not in exportsvc.SUPPORTED_SCHEMA_VERSIONS
            or type(status.get('exported')) is not int or not 0 <= status['exported'] < 2**53
            or type(status.get('published_at')) not in (int, float) or not 0 < status['published_at'] < 8.64e12
            or status.get('generation') != name or status.get('kind') != 'published'):
        raise ValueError
    if name == pointer['generation']:
        if any(status.get(k) != pointer.get(k) for k in
               ('state', 'published_at', 'expires_at', 'schema_version', 'manifest')):
            raise ValueError
    if proofs and proofs.get(name) != exportsvc._publication_digest(status):
        raise ValueError
    return folder, status


def _verify_files(folder, status, *, protocols=None):
    """Check every manifest file's type, size and checksum. Raise ValueError on a mismatch."""
    # Hash in bounded blocks, only once per new publication. A malformed
    # manifest must not turn a filename into an arbitrary path to read.
    manifest = status['manifest']
    allowed = exportsvc._REPORT_FILES
    if not isinstance(manifest, dict) or not allowed <= manifest.keys() <= allowed | {'singbox.json'}:
        raise ValueError
    buckets = {v: k for k, v in exportsvc.PROTOCOL_EXPORTS.items()} if protocols is not None else {}
    for name, entry in manifest.items():
        path = folder / name
        info = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or not isinstance(entry, dict)
                or type(entry.get('bytes')) is not int or info.st_size != entry['bytes']):
            raise ValueError
        with path.open('rb') as handle:
            if name == 'proxies.txt' or name in buckets:
                # status.json is outside its own manifest. Check exported
                # against the exact bytes being hashed, one address per line.
                digest = hashlib.sha256()
                lines, at_start = 0, True
                while block := handle.read(256 * 1024):
                    if (at_start and block.startswith(b'\n')) or b'\n\n' in block:
                        raise ValueError
                    digest.update(block)
                    lines += block.count(b'\n')
                    at_start = block.endswith(b'\n')
                if not at_start or (name == 'proxies.txt' and lines != status['exported']):
                    raise ValueError
                if name in buckets:
                    protocols[buckets[name]] = lines
            else:
                digest = hashlib.file_digest(handle, 'sha256')
            if digest.hexdigest() != entry.get('sha256'):
                raise ValueError


def _event(root, pointer, generation=None, *, protocols=None):
    """Read only fixed fields of a committed generation. Never read legacy root files."""
    folder, status = _status(root, pointer, generation)
    if protocols is not None and status['collection_id'] != pointer['collection_id']:
        raise ValueError
    reason = status.get('stop_reason')
    if (status['state'] not in ('complete', 'partial', 'empty') or reason not in _FINISHED
            or status.get('selection_requested') != 0):
        return None
    counts = {name: status.get(name) for name in ('checked', 'passed', 'exported', 'scope_candidates')}
    at = status['published_at']
    if (any(type(v) is not int or not 0 <= v < 2**53 for v in counts.values())
            or counts['passed'] > counts['checked']):
        raise ValueError
    if reason != 'want_reached' and counts['checked'] < counts['scope_candidates']:
        return None
    _verify_files(folder, status, protocols=protocols)
    if protocols is not None and sum(protocols.values()) != counts['exported']:
        raise ValueError
    return dict(published_at=at, **counts)


def _remaining(deadline):
    left = deadline - monotonic()
    if left <= 0:
        raise TimeoutError
    return left


def _prepare_https(host, port, deadline):
    """Bound trust store loading and DNS. A late worker can never make a POST."""
    result = []

    def prepare():
        try:
            context = ssl.create_default_context()
            if not context.check_hostname or context.verify_mode != ssl.CERT_REQUIRED:
                return
            _remaining(deadline)
            addresses = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
            result.append((context, addresses))
        except Exception:
            # Never let the thread's exception hook print the configured host.
            return
        finally:
            _LOOKUPS.release()

    worker = threading.Thread(target=prepare, daemon=True)
    if not _LOOKUPS.acquire(blocking=False):
        raise TimeoutError
    try:
        worker.start()
    except BaseException:
        _LOOKUPS.release()
        raise
    worker.join(_remaining(deadline))
    if worker.is_alive() or not result:
        raise OSError
    return result[0]


class _ReplyStream(io.RawIOBase):
    """Apply one budget below HTTPResponse's buffering, including all 100 replies."""
    def __init__(self, sock, deadline):
        self.sock = sock
        self.deadline = deadline
        self.left = MAX_REPLY_BYTES

    def makefile(self, mode):
        return io.BufferedReader(self)

    def readable(self):
        return True

    def readinto(self, buffer):
        if not self.left:
            raise HTTPException
        self.sock.settimeout(_remaining(self.deadline))
        size = self.sock.recv_into(buffer, min(self.left, len(buffer)))
        _remaining(self.deadline)
        if not size:  # EOF before the blank line is not a complete response.
            raise HTTPException
        self.left -= size
        return size


class _WebhookHTTPS(HTTPSConnection):
    """Share one deadline across all addresses, TLS, writes and header reads."""
    def __init__(self, host, port):
        self.deadline = monotonic() + TIMEOUT
        context, self.addresses = _prepare_https(host, port, self.deadline)
        super().__init__(host, port, timeout=_remaining(self.deadline), context=context)

    def connect(self):
        for family, kind, proto, _, address in self.addresses:
            remaining = _remaining(self.deadline)
            try:
                raw = socket.socket(family, kind, proto)
            except OSError:  # This address family may be unavailable.
                continue
            with raw:
                raw.settimeout(remaining)
                try:
                    raw.connect(address)
                except OSError:
                    continue
                raw.settimeout(_remaining(self.deadline))
                self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
                return
        raise OSError

    def send(self, data):
        if self.sock is None:
            self.connect()
        self.sock.settimeout(_remaining(self.deadline))
        super().send(data)

    def response_class(self, sock, **kwargs):
        return HTTPResponse(_ReplyStream(sock, self.deadline), **kwargs)


def _request(connection, target, event, key, reply):
    # HTTP(S)Connection ignores ambient proxy settings and never follows a redirect.
    with closing(connection):
        connection.set_debuglevel(0)
        connection.request('POST', target, body=json.dumps(event).encode('ascii'),
                           headers={'Content-Type': 'application/json', 'Idempotency-Key': key,
                                    'Connection': 'close'})
        with connection.getresponse() as response:
            # Never read the body or copy response text into the journal.
            if reply is not None:
                value = (response.getheader('Retry-After') or '').strip()
                if value.isascii() and value.isdigit() and len(value) <= 9:
                    reply['retry_after'] = int(value)
            return response.status


def _post(endpoint, event, key, reply=None):
    scheme, host, port, target = endpoint
    if scheme == 'http':
        return _request(HTTPConnection(host, port, timeout=TIMEOUT), target, event, key, reply)
    counts = {name: event[name] for name in _COUNTS}
    try:
        return _request(_WebhookHTTPS(host, port), target, counts, key, reply)
    except (HTTPException, OSError, ValueError, RuntimeError):
        # A certificate error or a malformed status line can contain the URL.
        return 0


def _log(result, **fields):
    print(json.dumps(dict(result=result, **fields)), flush=True)


def _record(db, result, key, status=None, attempt=None, retry_at=None):
    """Append one outcome and keep only the newest OUTCOME_LIMIT rows. No URL or body."""
    db.execute('INSERT INTO outcome(at, event_id, result, http_status, attempt, retry_at) VALUES(?,?,?,?,?,?)',
               (int(time.time()), key, result, status, attempt, retry_at))
    db.execute('DELETE FROM outcome WHERE seq <= (SELECT MAX(seq) FROM outcome) - ?', (OUTCOME_LIMIT,))


def _backoff(db):
    """Return (failures, next_attempt_at), repairing a damaged or skewed row."""
    row = db.execute('SELECT failures, next_attempt_at FROM backoff WHERE id=1').fetchone()
    failures, at = row if row else (0, 0)
    if type(failures) is not int or type(at) is not int or not 0 <= failures < 2**31 or at < 0:
        return 0, 0
    # A clock moved backwards or a tampered row must not stall delivery for longer
    # than the largest delay the sender itself could have chosen.
    return failures, min(at, int(time.time()) + RETRY_AFTER_MAX)


class _Withdrawn(Exception):
    """A previously committed generation can no longer be verified."""


def _read_event(root, pointer, name):
    current = name == pointer['generation']
    if not current:
        # A damaged current pointer cannot authorize historical sends.
        _status(root, pointer)
    try:
        return _event(root, pointer, name)
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        if current and _pointer(root) == pointer:
            raise
        # Old files can disappear at any point, including during retry sleep.
        raise _Withdrawn from None


def _deliver(db, root, pointer, event, endpoint, key, generation, once):
    """Return True on success, False on failure, None if no longer authorized."""
    proof = exportsvc._publication_window(pointer).get(generation)
    # Commit a restart point before the receiver can apply the first request.
    # A crash while recording its response must not look like first opt-in
    # when newer publications have arrived. Recheck the pointer after commit.
    with db:
        started = db.execute('''INSERT INTO delivery VALUES(?,?,?,1,NULL,NULL)
            ON CONFLICT(event_id) DO UPDATE SET attempted_at=excluded.attempted_at,
                attempt=1, http_status=NULL
            WHERE delivery.delivered_at IS NULL AND delivery.published_at=excluded.published_at''',
                             (key, event['published_at'], int(time.time())))
        if not started.rowcount:
            raise ValueError  # The journal changed since the watcher checked it.
    for attempt in range(1, 4):
        latest = _pointer(root)
        if latest != pointer:
            # A newer commit must not reset the attempt budget for a retained
            # release. A manual --once call is pinned to the original pointer.
            if (once or latest is None or not proof
                    or exportsvc._publication_window(latest).get(generation) != proof):
                return None
        if attempt > 1 or latest != pointer:
            pointer = latest
            if _read_event(root, pointer, generation) != event or _pointer(root) != pointer:
                return None
        reply = {}
        try:
            status = _post(endpoint, event, key, reply)
        except (HTTPException, OSError):
            status = 0
        success = 200 <= status < 300
        now = int(time.time())
        final = success or status == 429 or (status and status < 500) or attempt == 3
        result = ('delivered' if success else 'rate_limited' if status == 429
                  else 'delivery_failed' if final else 'retry')
        retry_at = None
        with db:
            # A success receipt is never replaced, even by a concurrent stale row.
            receipt = db.execute('''UPDATE delivery SET attempted_at=?, attempt=?, http_status=?, delivered_at=?
                WHERE event_id=? AND published_at=? AND delivered_at IS NULL''',
                                 (now, attempt, status, now if success else None, key, event['published_at']))
            if not receipt.rowcount:
                # Do not let a stale response replace a newer confirmation or backoff.
                raise ValueError
            if success:
                db.execute('INSERT OR REPLACE INTO confirmed VALUES(1,?,?,?,?)',
                           (key, now, status, json.dumps(event, sort_keys=True)))
                db.execute('INSERT OR REPLACE INTO backoff VALUES(1,0,0,?)', (status,))
            elif final:
                failures = _backoff(db)[0] + 1
                delay = min(BACKOFF_MAX, BACKOFF_BASE * 2 ** min(failures - 1, 16))
                if status == 429 and 'retry_after' in reply:
                    delay = max(delay, min(reply['retry_after'], RETRY_AFTER_MAX))
                retry_at = now + delay
                db.execute('INSERT OR REPLACE INTO backoff VALUES(1,?,?,?)', (failures, retry_at, status))
            _record(db, result, key, status, attempt, retry_at)
        if success:
            _log('delivered', status=status, attempt=attempt)
            return True
        if final:
            _log(result, status=status, attempt=attempt, retry_at=retry_at)
            return False
        _log('retry', status=status, attempt=attempt)
        time.sleep(attempt)
    return False


def _event_id(name):
    return hashlib.sha256(name.encode('ascii')).hexdigest()


def _superseded(db, name):
    if db is not None:
        with db:
            _record(db, 'superseded', _event_id(name))
    _log('superseded')


def _resume(db, names, now, *, legacy=False):
    """Only resume a recent sender. First opt-in starts at the active release."""
    for index in range(len(names) - 1, -1, -1):
        key = _event_id(names[index])
        row = db.execute('SELECT attempted_at, delivered_at FROM delivery WHERE event_id=?', (key,)).fetchone()
        if row:
            attempted, delivered = row
            if type(attempted) is int and 0 <= now - attempted <= BACKOFF_MAX:
                if delivered is not None:
                    return names[index + 1:] or names[-1:]
                if legacy:  # No outcome table before journal version 2.
                    return names[index:]
                latest = db.execute('SELECT result FROM outcome WHERE event_id=? ORDER BY seq DESC LIMIT 1',
                                    (key,)).fetchone()
                if latest != ('superseded',):
                    return names[index:]
            break
    return names[-1:]


_COMMANDS_SCHEMA = """CREATE TABLE commands(
    seq INTEGER PRIMARY KEY,
    event_id TEXT NOT NULL UNIQUE,
    result TEXT NOT NULL,
    exit_code INTEGER,
    at INTEGER NOT NULL)"""


def _check_commands(db, *, create=False):
    try:
        schema = db.execute("SELECT sql FROM sqlite_master WHERE sql IS NOT NULL").fetchall()
        if not schema and create:
            db.execute(_COMMANDS_SCHEMA)
        elif schema != [(_COMMANDS_SCHEMA,)] or db.execute('PRAGMA quick_check').fetchall() != [('ok',)]:
            raise _JournalError('journal_corrupt')
    except sqlite3.OperationalError:
        raise
    except sqlite3.DatabaseError:
        raise _JournalError('journal_corrupt') from None


def _resume_commands(db, names):
    # The receipt is the row itself, committed before launching. Catch up only
    # from a known generation in the current publication window.
    for index in range(len(names) - 1, -1, -1):
        if db.execute('SELECT 1 FROM commands WHERE event_id=?', (_event_id(names[index]),)).fetchone():
            return names[index + 1:] or names[-1:]
    return names[-1:]


def _run_hook(db, data, command_id, key, event):
    """Validate first, commit event_id before launching, then record outcome. Keep all rows."""
    from . import post_export

    post_export.validate_hook_command(data, command_id)
    now = int(time.time())
    with db:
        db.execute('BEGIN IMMEDIATE')
        inserted = db.execute(
            'INSERT OR IGNORE INTO commands(event_id, result, exit_code, at) VALUES(?,?,?,?)',
            (key, 'started', None, now),
        )
        if not inserted.rowcount:
            _log('already_ran')
            return True
    try:
        outcome = post_export.run_hook_command(data, command_id, event)
    except post_export.PostExportError:
        with db:
            db.execute("DELETE FROM commands WHERE event_id=? AND result='started'", (key,))
        raise
    except KeyboardInterrupt:
        with db:
            db.execute('UPDATE commands SET result=?, exit_code=?, at=? WHERE event_id=?',
                       ('interrupted', None, int(time.time()), key))
        raise
    with db:
        db.execute('UPDATE commands SET result=?, exit_code=?, at=? WHERE event_id=?',
                   (outcome['status'], outcome['returncode'], int(time.time()), key))
    _log('command', status=outcome['status'], returncode=outcome['returncode'])
    return outcome['status'] == 'ok'


def _pending(db, pointer, previous, pending, first, inbox=None, *, commands=None):
    """Keep the unsent suffix in publication order, bounded by the current pointer."""
    now = time.time()
    names = list(exportsvc._publication_window(pointer)) or [pointer['generation']]
    if first:
        if commands is not None:
            names = _resume_commands(commands, names)
        elif inbox is not None:
            names = _resume_inbox(inbox, names)
        else:
            names = _resume(db, names, now)
    elif previous in names:
        start = names.index(previous) + 1
        names = [name for name in names[:start] if name in pending] + names[start:]
    for name in pending:
        if name not in names:
            _superseded(db, name)
    return {name: pending.get(name, now) for name in names}


def _watch(root, once, db=None, endpoint=None, *, inbox=None, commands=None, command_id=None, data=None):
    """Replay only the bounded, still committed window when sending, collecting or running a hook."""
    first, waiting = True, False
    seen, pending = None, {}
    while True:
        pointer = _pointer(root)
        if pointer is None:
            if once:
                _log('no_publication')
            for name in pending:
                _superseded(db, name)
            pending.clear()
        elif pointer != seen:
            active = pointer['generation']
            if once or (db is None and inbox is None and commands is None):
                pending = {active: time.time()}
            else:
                pending = _pending(db, pointer, seen and seen['generation'], pending, first, inbox,
                                   commands=commands)
            waiting = False
        first, seen = False, pointer
        while pending:
            name = next(iter(pending))
            key = _event_id(name)
            current = name == pointer['generation']
            if not current and not 0 <= time.time() - pending[name] <= BACKOFF_MAX:
                _superseded(db, name)
                del pending[name]
                continue
            if db is not None and db.execute(
                    'SELECT 1 FROM delivery WHERE event_id=? AND delivered_at IS NOT NULL', (key,)).fetchone():
                _log('already_delivered')
                del pending[name]
                continue
            if commands is not None and commands.execute(
                    'SELECT 1 FROM commands WHERE event_id=?', (key,)).fetchone():
                _log('already_ran')
                del pending[name]
                continue
            retry_at = _backoff(db)[1] if db is not None and not once else 0
            if retry_at > time.time():
                if not waiting:
                    _log('backoff', retry_at=retry_at)
                    waiting = True
                break
            try:
                event = _read_event(root, pointer, name)
                if event is None:
                    _log('incomplete')
                elif inbox is not None:
                    if _pointer(root) != pointer:
                        if once:
                            _superseded(None, name)
                        break
                    result, seq = _collect(inbox, key, event)
                    _log(result, seq=seq, event_id=key)
                elif commands is not None:
                    if _pointer(root) != pointer:
                        if once:
                            _superseded(None, name)
                        break
                    if not _run_hook(commands, data, command_id, key, event) and once:
                        return 1
                elif db is None:
                    _log('preview', event=event)
                else:
                    result = _deliver(db, root, pointer, event, endpoint, key, name, once)
                    if result is None:
                        if once:
                            _superseded(db, name)
                        break  # Reconcile the changed pointer before retrying.
                    if not result:
                        if once:
                            return 1
                        waiting = True
                        break
            except _Withdrawn:
                _superseded(db, name)
            del pending[name]
        if once:
            return 0
        time.sleep(POLL_SECONDS)


_TABLES = {
    'delivery': ('event_id', 'published_at', 'attempted_at', 'attempt', 'http_status', 'delivered_at'),
    'confirmed': ('id', 'event_id', 'delivered_at', 'http_status', 'event'),
    'backoff': ('id', 'failures', 'next_attempt_at', 'last_status'),
    'outcome': ('seq', 'at', 'event_id', 'result', 'http_status', 'attempt', 'retry_at'),
}
_CREATE = (
    '''CREATE TABLE IF NOT EXISTS delivery(
        event_id TEXT PRIMARY KEY, published_at REAL, attempted_at INTEGER,
        attempt INTEGER, http_status INTEGER, delivered_at INTEGER)''',
    '''CREATE TABLE IF NOT EXISTS confirmed(
        id INTEGER PRIMARY KEY CHECK(id = 1), event_id TEXT, delivered_at INTEGER, http_status INTEGER, event TEXT)''',
    '''CREATE TABLE IF NOT EXISTS backoff(
        id INTEGER PRIMARY KEY CHECK(id = 1), failures INTEGER, next_attempt_at INTEGER, last_status INTEGER)''',
    '''CREATE TABLE IF NOT EXISTS outcome(
        seq INTEGER PRIMARY KEY AUTOINCREMENT, at INTEGER, event_id TEXT, result TEXT,
        http_status INTEGER, attempt INTEGER, retry_at INTEGER)''',
)
_RESULTS = {'delivered', 'retry', 'delivery_failed', 'rate_limited', 'superseded'}
_COUNTS = ('scope_candidates', 'checked', 'passed', 'exported')


class _JournalError(Exception):
    """A damaged or newer journal. The sender fails closed and never rewrites it."""


def _check(db):
    """Return the journal schema version after validating the file and its tables."""
    try:
        if db.execute('PRAGMA quick_check').fetchall() != [('ok',)]:
            raise _JournalError('journal_corrupt')
        version = db.execute('PRAGMA user_version').fetchone()[0]
        if version > SCHEMA:
            raise _JournalError('journal_unsupported')
        empty = db.execute('SELECT 1 FROM sqlite_master').fetchone() is None
        for name, columns in _TABLES.items():
            info = db.execute(f'PRAGMA table_info({name})').fetchall()
            if info:
                # Exact column order and the primary key, as every write relies on both.
                if tuple(row[1] for row in info) != columns or info[0][5] != 1:
                    raise _JournalError('journal_corrupt')
            elif version == SCHEMA or (name == 'delivery' and not empty):
                # Version 2 has every table. An older file always had delivery
                # unless it is brand new.
                raise _JournalError('journal_corrupt')
        return version
    except sqlite3.OperationalError:
        raise
    except sqlite3.DatabaseError:
        raise _JournalError('journal_corrupt') from None


def _open_journal(db):
    """Validate, then migrate a version 0/1 journal in one transaction. Delivered receipts are kept."""
    if _check(db) == SCHEMA:
        return
    db.execute('BEGIN IMMEDIATE')
    try:
        for statement in _CREATE:
            db.execute(statement)
        # Keep the newest confirmed receipt from an older sender. Its counts were
        # never stored, so only the identifiers and times are carried over.
        db.execute('''INSERT OR IGNORE INTO confirmed SELECT 1, event_id, delivered_at, http_status, NULL
            FROM delivery WHERE delivered_at IS NOT NULL ORDER BY delivered_at DESC, attempted_at DESC LIMIT 1''')
        db.execute(f'PRAGMA user_version = {SCHEMA}')
        db.commit()
    except BaseException:
        db.rollback()
        raise


def _int(value):
    return value if type(value) is int and -2**53 < value < 2**53 else None


def _summary(raw):
    """Parse a stored confirmed body. Damaged text yields None instead of an error."""
    try:
        event = json.loads(raw) if isinstance(raw, str) and len(raw) <= 4096 else None
    except (ValueError, RecursionError):
        return None
    if (not isinstance(event, dict) or event.keys() != {'published_at', *_COUNTS}
            or any(_int(event[name]) is None or event[name] < 0 for name in _COUNTS)
            or type(event['published_at']) not in (int, float) or not 0 < event['published_at'] < 8.64e12):
        return None
    return event


def _queue(root, db, confirmed, backoff, legacy=False):
    """Project a watcher restart without consuming events or repairing the journal."""
    now = time.time()
    pointer = _pointer(root)
    names = []
    pending = 0
    recorded = db is not None and not legacy and db.execute(
        "SELECT 1 FROM outcome WHERE result='superseded' LIMIT 1").fetchone() is not None
    if pointer:
        names = list(exportsvc._publication_window(pointer)) or [pointer['generation']]
        candidates = names[-1:]
        if db is not None:
            candidates = [name for name in _resume(db, names, now, legacy=legacy) if not db.execute(
                'SELECT 1 FROM delivery WHERE event_id=? AND delivered_at IS NOT NULL',
                (_event_id(name),)).fetchone()]
            db.rollback()  # Release the read transaction before verifying large exports.
        _status(root, pointer)
        for name in candidates:
            try:
                if _read_event(root, pointer, name) is not None:
                    pending += 1
            except _Withdrawn:
                continue
        if _pointer(root) != pointer:
            raise ValueError
    keys = [_event_id(name) for name in names]
    newer = gap = None
    if confirmed and keys:
        key = confirmed['event_id']
        gap = key not in keys
        if not gap:
            newer = len(keys) - keys.index(key) - 1
    retry = backoff['retry_at'] if backoff and backoff['retry_at'] > now else None
    return dict(retained=len(names), newer=newer, pending=pending, window_gap=gap,
                gap_recorded=recorded, retry_at=retry)


def _safe_key(key):
    return key if isinstance(key, str) and re.fullmatch('[0-9a-f]{64}', key) else None


_INBOX_SCHEMA = """CREATE TABLE inbox(
    seq INTEGER PRIMARY KEY, event_id TEXT NOT NULL UNIQUE,
    received_at INTEGER NOT NULL, summary TEXT NOT NULL)"""


def _check_inbox(db, *, create=False):
    schema = db.execute("SELECT sql FROM sqlite_master WHERE sql IS NOT NULL").fetchall()
    if not schema and create:
        db.execute(_INBOX_SCHEMA)
    elif schema != [(_INBOX_SCHEMA,)] or db.execute('PRAGMA quick_check').fetchall() != [('ok',)]:
        raise ValueError


def _resume_inbox(db, names):
    # The receipt is the row itself. Catch up only from a known generation in
    # the current publication window, even if several have identical times.
    for index in range(len(names) - 1, -1, -1):
        if db.execute('SELECT 1 FROM inbox WHERE event_id=?', (_event_id(names[index]),)).fetchone():
            return names[index + 1:] or names[-1:]
    return names[-1:]


def _collect(db, key, event):
    """Commit summary, receipt and retention together before reporting success."""
    raw = json.dumps(event, sort_keys=True)
    if not _safe_key(key) or _summary(raw) is None:
        raise ValueError
    with db:
        db.execute('BEGIN IMMEDIATE')
        existing = db.execute('SELECT seq, summary FROM inbox WHERE event_id=?', (key,)).fetchone()
        if existing:
            if _summary(existing[1]) != event:
                raise ValueError
            return 'already_collected', existing[0]
        seq = db.execute('INSERT INTO inbox(event_id, received_at, summary) VALUES(?,?,?)',
                         (key, int(time.time()), raw)).lastrowid
        db.execute('DELETE FROM inbox WHERE seq <= ?', (seq - OUTCOME_LIMIT,))
    return 'collected', seq


def _inbox_report(path, limit):
    if not path.exists():
        return dict(result='inbox', retained=0, latest_seq=None, events=[])
    with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as db:
        db.execute('BEGIN')
        _check_inbox(db)
        count, latest = db.execute('SELECT COUNT(*), MAX(seq) FROM inbox').fetchone()
        events = []
        for seq, key, at, raw in db.execute(
                'SELECT seq, event_id, received_at, summary FROM inbox ORDER BY seq DESC LIMIT ?', (limit,)):
            event = _summary(raw)
            if not _safe_key(key) or _int(at) is None or event is None:
                raise ValueError
            events.append(dict(seq=seq, event_id=key, received_at=at, summary=event))
        return dict(result='inbox', retained=count, latest_seq=latest, events=events[::-1])


def _report(data, limit, *, diagnose=False):
    """Read the journal without creating, locking or changing it. Never prints the webhook."""
    journal = data / JOURNAL
    if journal.is_symlink() or not data.is_dir():
        raise ValueError
    result = 'diagnose' if diagnose else 'status'
    if not journal.exists():
        if diagnose:
            return dict(result=result, journal='missing', confirmed=None,
                        queue=_queue(data / 'exports', None, None, None))
        return dict(result='status', journal='missing', confirmed=None, backoff=None, outcomes=[])
    uri = journal.resolve().as_uri() + '?mode=ro'
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute('BEGIN')
        try:
            version = _check(db)
        except _JournalError as exc:
            return dict(result=result, journal=exc.args[0])
        legacy = version < SCHEMA
        if legacy:
            row = db.execute('''SELECT event_id, delivered_at, http_status, NULL, published_at FROM delivery
                WHERE delivered_at IS NOT NULL ORDER BY delivered_at DESC, attempted_at DESC LIMIT 1''').fetchone()
            backoff, outcomes = None, []
        else:
            row = db.execute('''SELECT c.event_id, c.delivered_at, c.http_status, c.event, d.published_at
                FROM confirmed c LEFT JOIN delivery d ON d.event_id=c.event_id
                AND d.delivered_at=c.delivered_at AND d.http_status=c.http_status WHERE c.id = 1''').fetchone()
            failures, retry_at = _backoff(db)
            last = db.execute('SELECT last_status FROM backoff WHERE id=1').fetchone()
            backoff = (dict(failures=failures, retry_at=retry_at, last_status=_int(last[0]))
                       if failures else None)
            outcomes = [dict(at=_int(at), event_id=_safe_key(key),
                             result=result if result in _RESULTS else 'unknown', status=_int(status),
                             attempt=_int(attempt), retry_at=_int(retry))
                        for at, key, result, status, attempt, retry in reversed(db.execute(
                            '''SELECT at, event_id, result, http_status, attempt, retry_at FROM outcome
                            ORDER BY seq DESC LIMIT ?''', (limit,)).fetchall())]
        confirmed = None
        if row is not None:
            key, at, status, raw, published = row
            summary = _summary(raw)
            confirmed = dict(event_id=_safe_key(key),
                             delivered_at=_int(at), status=_int(status),
                             published_at=published if type(published) in (int, float) and 0 < published < 8.64e12 else None,
                             summary=summary)
            if raw is not None and summary is None:
                confirmed['summary_damaged'] = True
        if diagnose:
            if confirmed and (not confirmed['event_id'] or confirmed['published_at'] is None
                              or confirmed['delivered_at'] is None or not 200 <= (confirmed['status'] or 0) < 300):
                return dict(result=result, journal='journal_corrupt')
            return dict(result=result, journal='legacy' if legacy else 'ok', confirmed=confirmed,
                        queue=_queue(data / 'exports', db, confirmed, backoff, legacy))
        return dict(result='status', journal='legacy' if legacy else 'ok', confirmed=confirmed,
                    backoff=backoff, outcomes=outcomes)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # Even an accidental --url argument must not get echoed to stderr.
        super().error('Invalid arguments. Use --help. Never put the webhook URL on the command line.')


def _limit(value):
    number = int(value)
    if not 0 <= number <= OUTCOME_LIMIT:
        raise ValueError
    return number


def _archive_once(args, inbox):
    from .events_archive import update

    root = args.data / 'exports'
    pointer = _pointer(root)
    if pointer is None:
        return _log('no_publication')
    if pointer['collection_id'] != args.collection:
        return _log('other_collection')
    protocols = {}
    event = _event(root, pointer, protocols=protocols)
    if event is None:
        return _log('incomplete')
    if _pointer(root) != pointer:
        return _log('superseded')
    _, seq = _collect(inbox, _event_id(pointer['generation']), event)
    result = update(args, event, protocols)
    _log(result, seq=seq)


def _parser(*, show_remote=True):
    parser = _Parser(prog='proxy-workbench export-events', description=__doc__, allow_abbrev=False,
                     epilog='Use publish --help for a private GitHub snapshot and scheduled workflow. '
                            'For workflow only use github-workflow or gitea-workflow --help.')
    parser.add_argument('--data', type=Path, required=True, help='existing Workbench data directory')
    parser.add_argument('--once', action='store_true', help='inspect the current publication once and exit')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--send', action='store_true', help=f'opt in to local delivery using {WEBHOOK_ENV}')
    parser.add_argument('--allow-remote', action='store_true',
                        help=(f'with --send: also allow an HTTPS webhook in {WEBHOOK_ENV}'
                              if show_remote else argparse.SUPPRESS))
    mode.add_argument('--collect', action='store_true', help='save verified summaries to the local inbox')
    mode.add_argument('--archive', metavar='DIR',
                      help='archive aggregate reports or selected local group ports')
    parser.add_argument('--local-port', action='append', metavar='PORT',
                        help='select a saved loopback group port for --archive (repeat to select more)')
    parser.add_argument('--watch-local', action='store_true',
                        help='preview or run a time-limited archive of running local ports (macOS, Linux, Windows with Python 3.13+)')
    parser.add_argument('--local-repo', action='store_true',
                        help='preview a new or continuing private Git history for --watch-local, or run with both confirmations')
    parser.add_argument('--local-bundle', action='store_true',
                        help='preview or create one private Git bundle of running ports (--once and --local-until)')
    parser.add_argument('--local-until', type=int, metavar='UNIX',
                        help='exclusive Unix deadline for --watch-local or --local-bundle, up to 24 hours ahead')
    parser.add_argument('--confirm-local', metavar='SHA256',
                        help='write exactly the private files approved in the --local-port preview')
    parser.add_argument('--collection', help='required collection ID for aggregate reports')
    parser.add_argument('--confirm-commit', action='store_true',
                        help='allow local Git commits of reports or approved --local-repo or --local-bundle snapshots')
    parser.add_argument('--publish-local', metavar='DIR',
                        help='publish reports to a dedicated local bare Git repository (requires --confirm-commit)')
    parser.add_argument('--interval', type=int, metavar='SECONDS',
                        help='--archive refresh interval in seconds (1–86400, default 3600)')
    mode.add_argument('--inbox', action='store_true', help='read recent local summaries as JSON and exit')
    mode.add_argument('--status', action='store_true',
                      help='print the last confirmed summary, backoff and recent outcomes, then exit')
    mode.add_argument('--diagnose', action='store_true',
                      help='inspect the last confirmation and local delivery queue without sending')
    mode.add_argument('--on-export', metavar='ID',
                      help='run one allowlisted command from export-commands.json for each new verified publication')
    parser.add_argument('--limit', type=_limit, default=STATUS_LIMIT,
                        metavar=f'0..{OUTCOME_LIMIT}', help='recent entries shown by --status or --inbox')
    parser.add_argument('--run-command', metavar='ID',
                        help='run one allowlisted command from export-commands.json after a verified publication')
    return parser


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in ('publish', 'github-workflow', 'publish-github', 'gitea-workflow', 'publish-gitea'):
        from . import events_github as export_events_github
        return export_events_github.main(argv)
    # Keep even usage and error output stable for the original local command.
    parser = _parser(show_remote='--allow-remote' in argv)
    args = parser.parse_args(argv)
    if args.allow_remote and (not args.send or args.run_command is not None):
        parser.error('--allow-remote requires --send')
    if args.on_export is not None and args.run_command is not None:
        parser.error('--on-export cannot be combined with --run-command')
    if args.publish_local is not None and (not args.publish_local.strip() or not args.confirm_commit):
        parser.error('local report publication requires a destination and confirmed commits')
    local_git = args.local_repo or args.local_bundle
    if local_git and (args.local_repo != args.watch_local or args.local_bundle != args.once
                      or args.publish_local is not None or args.confirm_commit != (args.confirm_local is not None)):
        parser.error('local Git requires matching mode and confirmations')
    if local_git or args.local_port or args.confirm_local is not None or args.watch_local or args.local_until is not None:
        if (not args.local_port or not (args.archive or '').strip() or args.once == args.watch_local
                or args.collection is not None or (args.confirm_commit and not local_git)):
            parser.error('local ports require a separate archive')
        if args.watch_local:
            if args.local_until is None or not 1 <= (args.interval or 0) <= 86400:
                parser.error('missing deadline or invalid interval')
        elif args.interval is not None or args.local_bundle != (args.local_until is not None):
            parser.error('one-shot archives require a deadline only for bundles and no interval')
    elif args.archive is not None:
        if not (args.collection or '').strip() or not args.archive.strip():
            parser.error('missing archive path or collection')
        if args.interval is not None and (args.once or not 1 <= args.interval <= 86400):
            parser.error('invalid archive interval')
    elif args.collection is not None or args.confirm_commit or args.interval is not None:
        parser.error('archive mode required')
    root = args.data / 'exports'
    try:
        if args.watch_local:
            from .events_local import watch_ports

            watch_ports(args, _log)
            return 0
        if args.local_bundle:
            from .events_bundle import bundle_ports

            _log(**bundle_ports(args))
            return 0
        if args.local_port:
            from .events_local import archive_ports

            _log(**archive_ports(args.data, args.archive, args.local_port, args.confirm_local))
            return 0
        if args.status or args.diagnose:
            report = _report(args.data, 0 if args.diagnose else args.limit, diagnose=args.diagnose)
            print(json.dumps(report), flush=True)
            return 0 if report['journal'] in ('ok', 'missing', 'legacy') else 2
        if not args.data.is_dir():
            raise ValueError
        if args.collect or args.inbox or args.archive is not None:
            path, lock = args.data / INBOX, args.data / INBOX_LOCK
            if path.is_symlink() or lock.is_symlink():
                raise ValueError
            if args.inbox:
                print(json.dumps(_inbox_report(path, args.limit)), flush=True)
                return 0
            with exclusive_lock(lock), closing(sqlite3.connect(path)) as inbox:
                _check_inbox(inbox, create=True)
                if args.archive is not None:
                    while True:
                        _archive_once(args, inbox)
                        if args.once:
                            return 0
                        time.sleep(args.interval or 3600)
                return _watch(root, args.once, inbox=inbox)
        if args.on_export is not None:
            from . import post_export

            try:
                post_export.validate_hook_command(args.data, args.on_export)
            except post_export.PostExportError as exc:
                _log('command', status=exc.code)
                return 2
            path, lock = args.data / COMMANDS_JOURNAL, args.data / COMMANDS_LOCK
            if path.is_symlink() or lock.is_symlink():
                raise ValueError
            with exclusive_lock(lock), closing(sqlite3.connect(path)) as cmd_db:
                _check_commands(cmd_db, create=True)
                try:
                    return _watch(root, args.once, commands=cmd_db, command_id=args.on_export, data=args.data)
                except post_export.PostExportError as exc:
                    _log('command', status=exc.code)
                    return 2
        if args.run_command is not None:
            from . import post_export
            pointer = _pointer(root)
            if pointer is None:
                _log('no_publication')
                return 0
            event = _event(root, pointer)
            if event is None:
                _log('incomplete')
                return 0
            generation = pointer['generation']
            csv_candidate = root / 'generations' / generation / 'ranked.csv'
            csv_path = csv_candidate if not csv_candidate.is_symlink() and csv_candidate.is_file() else None
            try:
                outcome = post_export.run_allowed_command(
                    args.data, args.run_command, export_dir=root,
                    generation=generation, exported=event['exported'], csv_path=csv_path,
                )
            except post_export.PostExportError as exc:
                _log('command', status=exc.code)
                return 2
            _log('command', **outcome)
            return 0 if outcome['status'] == 'ok' else 2
        if not args.send:
            return _watch(root, args.once)
        endpoint = _endpoint(os.environ.get(WEBHOOK_ENV), allow_remote=args.allow_remote)
        if endpoint is None:
            _log('invalid_webhook')
            return 2
        journal, lock = args.data / JOURNAL, args.data / LOCK
        if journal.is_symlink() or lock.is_symlink():
            raise ValueError
        with exclusive_lock(lock), closing(sqlite3.connect(journal)) as db:
            _open_journal(db)
            return _watch(root, args.once, db, endpoint)
    except KeyboardInterrupt as stop:
        return 128 + getattr(stop, 'signum', 2)
    except _JournalError as exc:
        _log(exc.args[0])
        return 2
    except (OSError, sqlite3.Error, RuntimeError, ValueError, TypeError, KeyError, OverflowError):
        _log('local_state_error')
        return 2


if __name__ == '__main__':
    sys.exit(main())

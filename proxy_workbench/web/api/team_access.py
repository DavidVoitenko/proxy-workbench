"""Team guest read-only access for selected public collections and pools."""
from __future__ import annotations

import argparse
from contextlib import closing, contextmanager
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import time

from . import keys as apikeys, v1 as apiv1
from proxy_workbench.base.storage import db

GUEST_KEY_KIND = 'team_guest'
PURPOSE_PREFIX = 'team_guest:v1:'
SECRET_FILE_FORMAT = 'proxy-workbench-team-guest-key/v1'

COLLECTION_READ_PERMISSIONS = ('collections.read', 'read.results')
POOL_READ_PERMISSIONS = ('pools.read',)
GUEST_ALLOWED_PERMISSIONS = frozenset({'collections.read', 'read.results', 'pools.read'})

DEFAULT_TTL_SECONDS = 86400
MIN_TTL_SECONDS = 60
MAX_TTL_SECONDS = 30 * 86400

DEFAULT_RATE_LIMIT_REQUESTS = 60
MAX_RATE_LIMIT_REQUESTS = 600
DEFAULT_RATE_LIMIT_WINDOW_S = 60
MAX_RATE_LIMIT_WINDOW_S = 3600

DEFAULT_MAX_CONCURRENCY = 2
MAX_CONCURRENCY = 16

MAX_GUEST_NAME_LENGTH = 48
MAX_SCOPE_ITEMS = 64

_REQUIRED_TABLES = frozenset({
    'collections', 'pools', 'api_keys', 'audit_log',
    'endpoints', 'membership', 'pool_member', 'accesses',
})
_CREDENTIAL_HINT_RE = re.compile(
    r'(?:pwk_|pwg_|sk-|://|@|/|\\|'
    r'(?<![a-z0-9])(?:bearer|basic|password|passwd|secret|token|api[_ -]?key|парол|токен)(?![a-z0-9]))',
    re.IGNORECASE,
)
_CONFIRM_RE = re.compile(r'^[0-9a-f]{64}$')
_KEY_ID_RE = re.compile(r'^[0-9a-fA-F_-]{4,64}$')
_WILDCARD_VALUES = frozenset({'*', '**', 'all', '%', '?'})
_VALID_LIST_STATES = frozenset({'all', 'active', 'expired', 'revoked', 'disabled'})

_EXPECTED_ALLOWED_OPERATIONS = {
    'collections.read': frozenset({'collections.list', 'collections.get', 'collections.members'}),
    'read.results': frozenset({'results.list', 'results.random', 'results.top'}),
    'pools.read': frozenset({
        'pools.list', 'pools.get', 'pools.members', 'pools.status',
    }),
}


class TeamAccessError(Exception):
    """Fail-closed domain error for team guest access operations."""

    def __init__(self, code: str, detail: str = '', **extra):
        self.code = str(code)
        self.detail = apikeys.redact(str(detail or code))
        self.extra = {
            k: apikeys.redact(v) if isinstance(v, str) else v
            for k, v in extra.items()
        }
        super().__init__(f'{self.code}: {self.detail}')

    def as_dict(self) -> dict:
        out = {'ok': False, 'code': self.code, 'detail': self.detail}
        out.update(self.extra)
        return out


def _clock_now(clock=None) -> float:
    fn = time.time if clock is None else clock
    return float(fn())


def _canonical_json(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def _sha256_json(value) -> str:
    return hashlib.sha256(_canonical_json(value).encode('utf-8')).hexdigest()


def _validate_data_dir(directory) -> tuple[Path, Path]:
    if not isinstance(directory, (str, os.PathLike)):
        raise TeamAccessError('invalid_data_dir', 'Data directory path is required.')
    raw = str(directory)
    if not raw.strip() or raw.startswith(('//', '\\\\')):
        raise TeamAccessError('invalid_data_dir', 'Data directory must be a local path.')
    path = Path(raw)
    if '..' in path.parts:
        raise TeamAccessError('invalid_data_dir', 'Data directory must not contain parent traversal.')
    abs_path = path.absolute()
    try:
        info = os.lstat(abs_path)
    except FileNotFoundError:
        raise TeamAccessError('data_dir_not_found', 'Data directory does not exist.') from None
    except OSError:
        raise TeamAccessError('invalid_data_dir', 'Cannot inspect data directory.') from None
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
        raise TeamAccessError('invalid_data_dir', 'Data directory must be a real directory, not a symlink.')
    canonical_dir = abs_path.resolve()
    db_path = canonical_dir / db.DB_FILENAME
    try:
        db_info = os.lstat(db_path)
    except FileNotFoundError:
        raise TeamAccessError('database_not_found', 'Workbench database was not found in the data directory.') from None
    except OSError:
        raise TeamAccessError('database_unavailable', 'Cannot inspect the Workbench database.') from None
    if stat.S_ISLNK(db_info.st_mode) or not stat.S_ISREG(db_info.st_mode):
        raise TeamAccessError('invalid_database', 'Workbench database must be a regular file, not a symlink.')
    return canonical_dir, db_path


class _GuestTransaction(sqlite3.Connection):
    """Only guest management owns this connection and its transaction boundary."""

    def commit(self):
        # ApiKeyManager commits each change and its audit separately. Keep both
        # invisible to other connections until the secret has been delivered.
        if not self.in_transaction:
            raise sqlite3.ProgrammingError('Missing guest transaction')

    def publish(self):
        super().commit()


def _open_db(db_path: Path, *, writable: bool = False) -> sqlite3.Connection:
    try:
        if writable:
            conn = sqlite3.connect(db_path.as_uri() + '?mode=rw', uri=True, timeout=10.0,
                                   isolation_level=None, factory=_GuestTransaction)
        else:
            uri = db_path.absolute().as_uri() + '?mode=ro'
            conn = sqlite3.connect(uri, uri=True, timeout=5.0)
    except sqlite3.Error:
        raise TeamAccessError('database_unavailable', 'Cannot open the Workbench database.') from None
    try:
        conn.row_factory = sqlite3.Row
        if not writable:
            conn.execute('PRAGMA query_only = ON')
        conn.execute('PRAGMA trusted_schema = OFF')
        if writable:
            conn.execute('PRAGMA foreign_keys = ON')
            conn.execute('BEGIN IMMEDIATE')
        else:
            conn.execute('BEGIN')
        header = db.read_header(conn)
        if header != (db.SCHEMA_VERSION, db.APPLICATION_ID):
            raise TeamAccessError('unsupported_database', 'Database schema version is not supported.')
        tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        missing = sorted(_REQUIRED_TABLES - tables)
        if missing:
            raise TeamAccessError(
                'unsupported_database',
                f'Database is missing required tables: {", ".join(missing)}.',
            )
    except TeamAccessError:
        conn.close()
        raise
    except sqlite3.Error:
        conn.close()
        raise TeamAccessError('database_unavailable', 'Cannot validate the Workbench database.') from None
    return conn


def _validate_guest_name(value) -> str:
    if not isinstance(value, str):
        raise TeamAccessError('invalid_guest_name', 'Guest name must be a non-empty string.')
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        raise TeamAccessError('invalid_guest_name', 'Guest name must not contain control characters.')
    cleaned = ' '.join(value.strip().split())
    if not cleaned or len(cleaned) > MAX_GUEST_NAME_LENGTH:
        raise TeamAccessError(
            'invalid_guest_name',
            f'Guest name must be 1..{MAX_GUEST_NAME_LENGTH} characters.',
        )
    if not any(ch.isalnum() for ch in cleaned):
        raise TeamAccessError('invalid_guest_name', 'Guest name must contain letters or digits.')
    if not all(ch.isalpha() or ch.isdecimal() or ch in ' ._-' for ch in cleaned):
        raise TeamAccessError('invalid_guest_name', 'Guest name contains unsupported characters.')
    if _CREDENTIAL_HINT_RE.search(cleaned):
        raise TeamAccessError('invalid_guest_name', 'Guest name must not look like a secret or URI.')
    return cleaned


def _validate_scope_ids(values, kind: str) -> tuple[str, ...]:
    if values is None:
        return ()
    if isinstance(values, str) or not isinstance(values, (list, tuple)):
        raise TeamAccessError('invalid_scope', f'{kind} must be a list of identifiers.')
    seen = []
    for raw in values:
        if not isinstance(raw, str):
            raise TeamAccessError('invalid_scope', f'{kind} identifier must be a string.')
        if not raw or raw != raw.strip():
            raise TeamAccessError('invalid_scope', f'{kind} identifier must not be blank or padded.')
        lowered = raw.lower()
        if raw in _WILDCARD_VALUES or lowered in _WILDCARD_VALUES:
            raise TeamAccessError('wildcard_scope_forbidden', 'Wildcard scope is forbidden.')
        if any(sep in raw for sep in ('/', '\\', '*', '?', '%', '..')):
            raise TeamAccessError('invalid_scope', f'{kind} identifier contains forbidden characters.')
        if _CREDENTIAL_HINT_RE.search(raw) or not apiv1.ID_PATTERN.fullmatch(raw):
            raise TeamAccessError('invalid_scope', f'{kind} identifier does not match allowed format.')
        if raw not in seen:
            seen.append(raw)
    if len(seen) > MAX_SCOPE_ITEMS:
        raise TeamAccessError('invalid_scope', f'Too many {kind} items (max {MAX_SCOPE_ITEMS}).')
    return tuple(sorted(seen))


def _validate_int_bound(value, *, name: str, code: str, minimum: int, maximum: int) -> int:
    if type(value) is not int or value < minimum or value > maximum:
        raise TeamAccessError(code, f'{name} must be an integer between {minimum} and {maximum}.')
    return value


def _validate_limits(ttl_seconds, rate_limit_requests, rate_limit_window, max_concurrency):
    ttl = _validate_int_bound(
        ttl_seconds,
        name='ttl_seconds',
        code='invalid_ttl',
        minimum=MIN_TTL_SECONDS,
        maximum=MAX_TTL_SECONDS,
    )
    req = _validate_int_bound(
        rate_limit_requests,
        name='rate_limit_requests',
        code='invalid_rate_limit',
        minimum=1,
        maximum=MAX_RATE_LIMIT_REQUESTS,
    )
    win = _validate_int_bound(
        rate_limit_window,
        name='rate_limit_window',
        code='invalid_rate_limit',
        minimum=1,
        maximum=MAX_RATE_LIMIT_WINDOW_S,
    )
    conc = _validate_int_bound(
        max_concurrency,
        name='max_concurrency',
        code='invalid_concurrency',
        minimum=1,
        maximum=MAX_CONCURRENCY,
    )
    return ttl, {'requests': req, 'window_s': win}, {'max_active': conc}


def _check_collection_privacy(conn: sqlite3.Connection, collection_id: str, *, error_prefix: str):
    personal_row = conn.execute(
        'SELECT 1 FROM membership m '
        'JOIN accesses a ON a.endpoint_id = m.endpoint_id '
        "WHERE m.collection_id = ? AND (a.secret_ref IS NOT NULL OR LOWER(COALESCE(a.mode, 'none')) != 'none') "
        'LIMIT 1',
        (collection_id,),
    ).fetchone()
    if personal_row is not None:
        raise TeamAccessError(
            f'{error_prefix}_has_personal_access',
            'Selected object contains endpoints backed by personal or credentialed access.',
        )
    cred_row = conn.execute(
        'SELECT 1 FROM membership m '
        'JOIN endpoints e ON e.id = m.endpoint_id '
        "WHERE m.collection_id = ? AND instr(COALESCE(e.canonical, ''), '@') > 0 "
        'LIMIT 1',
        (collection_id,),
    ).fetchone()
    if cred_row is not None:
        raise TeamAccessError(
            f'{error_prefix}_has_credentials',
            'Selected object contains credential-bearing endpoints.',
        )


def _check_pool_privacy(conn: sqlite3.Connection, pool_id: str, collection_id: str):
    personal_row = conn.execute(
        'SELECT 1 FROM pool_member pm '
        'JOIN accesses a ON a.endpoint_id = pm.endpoint_id '
        "WHERE pm.pool_id = ? AND (a.secret_ref IS NOT NULL OR LOWER(COALESCE(a.mode, 'none')) != 'none') "
        'LIMIT 1',
        (pool_id,),
    ).fetchone()
    if personal_row is not None:
        raise TeamAccessError(
            'pool_has_personal_access',
            'Selected pool contains members backed by personal or credentialed access.',
        )
    cred_row = conn.execute(
        'SELECT 1 FROM pool_member pm '
        'JOIN endpoints e ON e.id = pm.endpoint_id '
        "WHERE pm.pool_id = ? AND instr(COALESCE(e.canonical, ''), '@') > 0 "
        'LIMIT 1',
        (pool_id,),
    ).fetchone()
    if cred_row is not None:
        raise TeamAccessError(
            'pool_has_credentials',
            'Selected pool contains credential-bearing endpoints.',
        )
    _check_collection_privacy(conn, collection_id, error_prefix='pool')


def _inspect_scope_objects(
    conn: sqlite3.Connection,
    collections: tuple[str, ...],
    pools_ids: tuple[str, ...],
) -> tuple[list[dict], list[dict], tuple[str, ...]]:
    col_columns = {row[1] for row in conn.execute('PRAGMA table_info(collections)').fetchall()}
    has_revision = 'revision' in col_columns
    col_snapshots = []
    for cid in collections:
        row = conn.execute('SELECT * FROM collections WHERE id = ?', (cid,)).fetchone()
        if row is None:
            raise TeamAccessError('unknown_collection', f'Collection {cid!r} does not exist.')
        if row['kind'] != 'public':
            raise TeamAccessError('collection_not_public', f'Collection {cid!r} is not public.')
        if row['archived_at'] is not None:
            raise TeamAccessError('collection_archived', f'Collection {cid!r} is archived.')
        _check_collection_privacy(conn, cid, error_prefix='collection')
        members = conn.execute(
            'SELECT m.endpoint_id, m.origin, e.canonical FROM membership m '
            'JOIN endpoints e ON e.id = m.endpoint_id WHERE m.collection_id = ? ORDER BY m.endpoint_id, m.origin',
            (cid,),
        ).fetchall()
        member_pairs = [[m['endpoint_id'], m['origin'], m['canonical']] for m in members]
        rev = int(row['revision'] or 1) if has_revision else 1
        col_snapshots.append({
            'id': row['id'],
            'name': row['name'],
            'kind': row['kind'],
            'revision': rev,
            'member_count': len(member_pairs),
            'member_digest': _sha256_json(member_pairs),
        })

    pool_snapshots = []
    for pid in pools_ids:
        pool_row = conn.execute('SELECT * FROM pools WHERE id = ?', (pid,)).fetchone()
        if pool_row is None:
            raise TeamAccessError('unknown_pool', f'Pool {pid!r} does not exist.')
        backing_cid = pool_row['collection_id']
        backing_col = conn.execute('SELECT * FROM collections WHERE id = ?', (backing_cid,)).fetchone()
        if backing_col is None or backing_col['kind'] != 'public':
            raise TeamAccessError('pool_not_public', f'Pool {pid!r} is not backed by a public collection.')
        if backing_col['archived_at'] is not None:
            raise TeamAccessError('pool_collection_archived', f'Backing collection for pool {pid!r} is archived.')
        if collections and backing_cid not in collections:
            raise TeamAccessError(
                'pool_collection_not_in_scope',
                'Pool backing collection is not selected.',
            )
        _check_pool_privacy(conn, pid, backing_cid)
        members = conn.execute(
            'SELECT m.endpoint_id, m.state, e.canonical FROM pool_member m '
            'JOIN endpoints e ON e.id = m.endpoint_id WHERE m.pool_id = ? ORDER BY m.endpoint_id, m.state',
            (pid,),
        ).fetchall()
        member_pairs = [[m['endpoint_id'], m['state'], m['canonical']] for m in members]
        col_rev = int(backing_col['revision'] or 1) if has_revision else 1
        pool_snapshots.append({
            'id': pool_row['id'],
            'collection_id': backing_cid,
            'collection_kind': backing_col['kind'],
            'collection_revision': col_rev,
            'profile_id': pool_row['profile_id'],
            'profile_revision': int(pool_row['profile_revision'] or 1),
            'desired': int(pool_row['desired'] or 0),
            'minimum': int(pool_row['minimum'] or 0),
            'reserve': int(pool_row['reserve'] or 0),
            'policy_json': pool_row['policy_json'] or '{}',
            'state': pool_row['state'],
            'member_count': len(member_pairs),
            'member_digest': _sha256_json(member_pairs),
        })

    perms = []
    if collections:
        perms.extend(COLLECTION_READ_PERMISSIONS)
    if pools_ids:
        perms.extend(POOL_READ_PERMISSIONS)
    permissions = tuple(sorted(set(perms)))
    if not permissions:
        raise TeamAccessError('empty_scope', 'Select at least one public collection or pool.')
    return col_snapshots, pool_snapshots, permissions


def parse_guest_purpose(purpose: str | None) -> dict | None:
    """Decode structured team-guest metadata from ``api_keys.purpose`` or return None."""
    if not isinstance(purpose, str) or not purpose.startswith(PURPOSE_PREFIX):
        return None
    raw = purpose[len(PURPOSE_PREFIX):]
    try:
        parsed = json.loads(raw)
    except (TypeError, ValueError):
        return None
    if not isinstance(parsed, dict) or set(parsed) != {'v', 'kind', 'guest', 'confirm', 'scope_revision'}:
        return None
    if parsed.get('v') != 1 or parsed.get('kind') != GUEST_KEY_KIND:
        return None
    try:
        guest = _validate_guest_name(parsed.get('guest'))
    except TeamAccessError:
        return None
    confirm = parsed.get('confirm')
    if not isinstance(confirm, str) or not _CONFIRM_RE.fullmatch(confirm):
        return None
    revision = parsed['scope_revision']
    if not isinstance(revision, str) or not _CONFIRM_RE.fullmatch(revision):
        return None
    return {'v': 1, 'kind': GUEST_KEY_KIND, 'guest': guest, 'confirm': confirm, 'scope_revision': revision}


def is_team_guest_key(info: apikeys.KeyInfo) -> bool:
    """True strictly for keys issued and bounded by ``team_access``."""
    meta = parse_guest_purpose(info.purpose)
    if meta is None or info.name != 'team-guest:' + meta['guest'] or info.expires_at is None:
        return False
    try:
        cols = _validate_scope_ids(info.scope.collections, 'collections')
        pools = _validate_scope_ids(info.scope.pools, 'pools')
    except TeamAccessError:
        return False
    expected = set(COLLECTION_READ_PERMISSIONS if cols else ())
    if pools:
        expected.update(POOL_READ_PERMISSIONS)
    return bool(expected) and set(info.permissions) == expected


def _build_guest_purpose(guest: str, confirm: str, scope_revision: str) -> str:
    return PURPOSE_PREFIX + _canonical_json({
        'v': 1,
        'kind': GUEST_KEY_KIND,
        'guest': guest,
        'confirm': confirm,
        'scope_revision': scope_revision,
    })


def _load_all_key_infos(conn: sqlite3.Connection, now: float) -> list[apikeys.KeyInfo]:
    rows = conn.execute('SELECT * FROM api_keys ORDER BY created_at, id').fetchall()
    columns = {row[1] for row in conn.execute('PRAGMA table_info(api_keys)').fetchall()}
    out = []
    for row in rows:
        record = {name: row[name] for name in columns if name in row.keys()}
        for col in apikeys.API_KEYS_COLUMNS:
            record.setdefault(col, None)
        out.append(apikeys.KeyInfo(record, now))
    return out


def _guest_history(infos: list[apikeys.KeyInfo], guest: str) -> list[list[str]]:
    target = guest.casefold()
    items = []
    for info in infos:
        if not is_team_guest_key(info):
            continue
        meta = parse_guest_purpose(info.purpose)
        if meta and meta['guest'].casefold() == target:
            items.append([info.id, info.state])
    items.sort()
    return items


def _scope_revision(schema_header: tuple[int, int], col_snapshots: list[dict], pool_snapshots: list[dict]) -> str:
    return _sha256_json({
        'schema': list(schema_header),
        'collections': col_snapshots,
        'pools': pool_snapshots,
    })


def _confirm_token(
    *,
    canonical_dir: Path,
    schema_header: tuple[int, int],
    guest: str,
    col_snapshots: list[dict],
    pool_snapshots: list[dict],
    permissions: tuple[str, ...],
    ttl_seconds: int,
    rate_limit: dict,
    concurrency: dict,
    guest_history: list[list[str]],
) -> str:
    return _sha256_json({
        'v': 1,
        'kind': GUEST_KEY_KIND,
        'data_dir': str(canonical_dir),
        'schema': list(schema_header),
        'guest': guest,
        'guest_fold': guest.casefold(),
        'collections': col_snapshots,
        'pools': pool_snapshots,
        'permissions': list(permissions),
        'ttl_seconds': ttl_seconds,
        'rate_limit': rate_limit,
        'concurrency': concurrency,
        'guest_history': guest_history,
    })


def _public_key_dict(info: apikeys.KeyInfo, now: float) -> dict:
    meta = parse_guest_purpose(info.purpose)
    data = info.as_dict(now)
    return {
        'id': data['id'],
        'prefix': data['prefix'],
        'guest': meta['guest'] if meta else data['name'],
        'name': data['name'],
        'state': data['state'],
        'created_at': data['created_at'],
        'expires_at': data['expires_at'],
        'expires_in_s': data['expires_in_s'],
        'last_used_at': data['last_used_at'],
        'revoked_at': data['revoked_at'],
        'permissions': data['permissions'],
        'scope': data['scope'],
        'rate_limit': data['rate_limit'],
        'concurrency': data['concurrency'],
    }


def _verify_server_scope():
    """Check declared guest routes without dispatching even a single request."""
    expected = {op: perm for perm, operations in _EXPECTED_ALLOWED_OPERATIONS.items() for op in operations}
    if set(expected) != getattr(apiv1, 'TEAM_GUEST_OPERATIONS', None):
        raise TeamAccessError('server_scope_violation', 'Guest operation allowlist does not match.')
    for route in apiv1.ROUTES:
        if route.operation not in apiv1.TEAM_GUEST_OPERATIONS:
            continue
        if (route.method != 'GET' or route.mutating or route.async_job
                or route.permission != expected.get(route.operation)):
            raise TeamAccessError('server_scope_violation', 'Unsafe guest route.')
        del expected[route.operation]
    if expected:
        raise TeamAccessError('server_scope_violation', 'Missing guest route.')


def _validate_secret_out(secret_out, canonical_dir: Path, *, check_absent: bool = True) -> Path:
    if not isinstance(secret_out, (str, os.PathLike)):
        raise TeamAccessError('invalid_secret_path', 'A new secret output file path is required.')
    raw = str(secret_out)
    if not raw.strip() or raw.strip() == '-' or raw.startswith(('//', '\\\\')):
        raise TeamAccessError('invalid_secret_path', 'Secret output path must be a new regular local file.')
    candidate = Path(raw)
    if '..' in candidate.parts:
        raise TeamAccessError('invalid_secret_path', 'Secret output path must not contain parent traversal.')
    abs_target = candidate.absolute()
    if str(abs_target).startswith('/dev/') or str(abs_target) == '/dev':
        raise TeamAccessError('invalid_secret_path', 'Secret output path must not target a device file.')
    parent = abs_target.parent
    try:
        parent_info = os.lstat(parent)
    except FileNotFoundError:
        raise TeamAccessError('invalid_secret_path', 'Parent directory of secret output file does not exist.') from None
    except OSError:
        raise TeamAccessError('invalid_secret_path', 'Cannot inspect parent directory of secret output file.') from None
    if stat.S_ISLNK(parent_info.st_mode) or not stat.S_ISDIR(parent_info.st_mode):
        raise TeamAccessError('invalid_secret_path', 'Secret output parent directory must not be a symlink.')
    resolved_target = parent.resolve() / abs_target.name
    if str(resolved_target).startswith('/dev/'):
        raise TeamAccessError('invalid_secret_path', 'Secret output path must not resolve into /dev.')
    if any(os.path.samefile(folder, canonical_dir) for folder in resolved_target.parents):
        raise TeamAccessError('invalid_secret_path', 'Keep guest files outside the data directory.')
    if os.name == 'nt' and (any(':' in part for part in abs_target.parts[1:])
                            or any(getattr(os.path, 'isjunction', lambda p: False)(p) for p in abs_target.parents)
                            or abs_target.is_reserved()):
        raise TeamAccessError('invalid_secret_path', 'Invalid Windows secret path.')
    if check_absent and os.path.lexists(resolved_target):
        raise TeamAccessError('secret_file_exists', 'Secret output file already exists; choose a new file.')
    return resolved_target


def _windows_file(target):
    """Create an exclusive local file with a protected, current-user-only DACL."""
    import ctypes as c
    from ctypes import wintypes as w
    import msvcrt

    kernel = c.WinDLL('kernel32', use_last_error=True)
    advapi = c.WinDLL('advapi32', use_last_error=True)
    ptr = c.c_void_p

    class Attributes(c.Structure):
        _fields_ = [('size', w.DWORD), ('descriptor', ptr), ('inherit', w.BOOL)]

    def check(result):
        if not result:
            raise c.WinError(c.get_last_error())

    # TokenUser starts with a pointer to the actual user SID. A process
    # running elevated may otherwise have a group as its default owner.
    token, size = w.HANDLE(), w.DWORD()
    check(advapi.OpenProcessToken(w.HANDLE(-1), 8, c.byref(token)))  # TOKEN_QUERY
    try:
        advapi.GetTokenInformation(token, 1, None, 0, c.byref(size))
        user = c.create_string_buffer(size.value)
        check(advapi.GetTokenInformation(token, 1, user, len(user), c.byref(size)))
        sid = w.LPWSTR()
        check(advapi.ConvertSidToStringSidW(ptr.from_buffer(user), c.byref(sid)))
        try:
            from proxy_workbench.proxies.export.events_live_windows import _owner_sddl
            dacl = f'D:P(A;;FA;;;{_owner_sddl(kernel, advapi, sid.value)})'
        finally:
            kernel.LocalFree(sid)
    finally:
        kernel.CloseHandle(token)

    sd = ptr()
    check(advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW(dacl, 1, c.byref(sd), None))
    try:
        attrs = Attributes(c.sizeof(Attributes), sd, False)
        create = kernel.CreateFileW
        create.restype = w.HANDLE
        create.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, ptr, w.DWORD, w.DWORD, w.HANDLE]
        # GENERIC_READ | GENERIC_WRITE | DELETE, no sharing, CREATE_NEW.
        handle = w.HANDLE(create(str(target), 0xC0010000, 0, c.byref(attrs), 1, 0x80, None))
        if handle.value == w.HANDLE(-1).value:
            raise c.WinError(c.get_last_error())
    finally:
        kernel.LocalFree(sd)

    def discard():
        # FileDispositionInfo deletes exactly this file on close.
        delete = w.BOOL(True)
        check(kernel.SetFileInformationByHandle(handle, 4, c.byref(delete), c.sizeof(delete)))

    def verify():
        # Non-ACL filesystems may silently ignore a security descriptor.
        actual, text = c.create_string_buffer(65536), w.LPWSTR()
        check(advapi.GetKernelObjectSecurity(handle, 4, actual, len(actual), c.byref(size)))
        check(advapi.ConvertSecurityDescriptorToStringSecurityDescriptorW(
            actual, 1, 4, c.byref(text), None))
        try:
            if text.value != dacl:
                raise TeamAccessError('invalid_secret_path', 'Private Windows DACL required.')
        finally:
            kernel.LocalFree(text)
        name = c.create_unicode_buffer(32768)
        length = kernel.GetFinalPathNameByHandleW(handle, name, len(name), 0)
        if not 0 < length < len(name) or Path(name.value.removeprefix('\\\\?\\')) != target:
            raise TeamAccessError('invalid_secret_path', 'Secret output path changed.')

    try:
        fd = msvcrt.open_osfhandle(handle.value, os.O_RDWR | os.O_BINARY)
    except BaseException:
        try:
            discard()
        finally:
            kernel.CloseHandle(handle)
        raise
    return fd, verify, discard


@contextmanager
def _private_file(target, canonical_dir):
    """Pin the destination directory and keep the new file open through commit."""
    fd = directory = None
    try:
        if os.name == 'nt':
            fd, verify, discard = _windows_file(target)
        elif os.name == 'posix':
            directory = os.open(target.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            parent = os.fstat(directory)
            if parent.st_uid != os.geteuid() or parent.st_mode & 0o022:
                raise TeamAccessError('invalid_secret_path', 'Choose a directory only you can modify.')

            def verify():
                info = os.fstat(fd)
                if (not os.path.samestat(info, target.lstat())
                        or not os.path.samestat(parent, target.parent.lstat())
                        or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o600):
                    raise TeamAccessError('invalid_secret_path', 'Secret file or permissions changed.')

            def discard():
                current = os.stat(target.name, dir_fd=directory, follow_symlinks=False)
                if os.path.samestat(current, os.fstat(fd)):
                    os.unlink(target.name, dir_fd=directory)

            fd = os.open(target.name, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                         0o600, dir_fd=directory)
        else:
            raise TeamAccessError('invalid_secret_path', 'Private file protection unavailable.')

        def validate():
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise TeamAccessError('invalid_secret_path', 'Expected a new regular file.')
            if _validate_secret_out(target, canonical_dir, check_absent=False) != target:
                raise TeamAccessError('invalid_secret_path', 'Secret path changed.')
            verify()

        try:
            if os.name == 'posix':
                os.fchmod(fd, 0o600)
            validate()
            yield fd, validate
        except BaseException:
            try:
                discard()
            except OSError:
                pass  # Transaction still rolls back. Never remove by an unverified path.
            raise
    except FileExistsError:
        raise TeamAccessError('secret_file_exists', 'Secret output file already exists.') from None
    except (OSError, sqlite3.Error, apikeys.ApiKeyError):
        raise TeamAccessError('secret_write_failed', 'Could not deliver a private guest file.') from None
    finally:
        if fd is not None:
            os.close(fd)
        if directory is not None:
            os.close(directory)


def _write_secret_fd(fd: int, payload: bytes):
    view = memoryview(payload)
    written = 0
    while written < len(view):
        chunk = os.write(fd, view[written:])
        if chunk <= 0:
            raise OSError('short write to secret file')
        written += chunk


def _local_owner_actor(now: float) -> apikeys.Principal:
    # The local CLI has no authenticated API key. Never attribute owner
    # operations to another principal just because it has admin permissions.
    row = {
        'id': 'local-owner',
        'prefix': 'localowner00',
        'name': 'local-owner',
        'purpose': 'local CLI owner',
        'created_at': now,
        'expires_at': None,
        'last_used_at': None,
        'revoked_at': None,
        'disabled_at': None,
        'permissions_json': json.dumps(['admin.keys', 'admin.audit']),
        'resource_scope_json': json.dumps({'collections': [], 'pools': []}),
        'rate_limit_json': None,
        'concurrency_json': None,
        'rotation_grace_until': None,
    }
    return apikeys.Principal(apikeys.KeyInfo(row, now))


def preview(
    data,
    *,
    guest: str,
    collections=(),
    pools_ids=(),
    ttl_seconds: int = DEFAULT_TTL_SECONDS,
    rate_limit_requests: int = DEFAULT_RATE_LIMIT_REQUESTS,
    rate_limit_window: int = DEFAULT_RATE_LIMIT_WINDOW_S,
    max_concurrency: int = DEFAULT_MAX_CONCURRENCY,
    now=None,
) -> dict:
    """Read-only preview of a team guest key grant and its bound confirmation token."""
    canonical_dir, db_path = _validate_data_dir(data)
    guest_name = _validate_guest_name(guest)
    cols = _validate_scope_ids(collections, 'collections')
    pool_ids = _validate_scope_ids(pools_ids, 'pools')
    if not cols and not pool_ids:
        raise TeamAccessError('empty_scope', 'Select at least one public collection or pool.')
    ttl, rate_limit, concurrency = _validate_limits(
        ttl_seconds, rate_limit_requests, rate_limit_window, max_concurrency,
    )
    moment = _clock_now(now)
    with closing(_open_db(db_path, writable=False)) as conn:
        schema_header = db.read_header(conn)
        infos = _load_all_key_infos(conn, moment)
        for info in infos:
            if not is_team_guest_key(info):
                continue
            meta = parse_guest_purpose(info.purpose)
            if meta and meta['guest'].casefold() == guest_name.casefold() and info.state == 'active':
                raise TeamAccessError(
                    'active_guest_key_exists',
                    f'Guest {guest_name!r} already has active key {info.id}.',
                    existing_key_id=info.id,
                )
        col_snapshots, pool_snapshots, permissions = _inspect_scope_objects(conn, cols, pool_ids)
        _verify_server_scope()
        history = _guest_history(infos, guest_name)
        scope_rev = _scope_revision(schema_header, col_snapshots, pool_snapshots)
        confirm = _confirm_token(
            canonical_dir=canonical_dir,
            schema_header=schema_header,
            guest=guest_name,
            col_snapshots=col_snapshots,
            pool_snapshots=pool_snapshots,
            permissions=permissions,
            ttl_seconds=ttl,
            rate_limit=rate_limit,
            concurrency=concurrency,
            guest_history=history,
        )
    return {
        'ok': True,
        'action': 'preview',
        'mode': 'preview_only',
        'guest': guest_name,
        'scope': {'collections': list(cols), 'pools': list(pool_ids)},
        'objects': {
            'collections': [{k: row[k] for k in ('id', 'revision', 'member_count')} for row in col_snapshots],
            'pools': [{k: row[k] for k in ('id', 'collection_revision', 'member_count')} for row in pool_snapshots],
        },
        'permissions': list(permissions),
        'ttl_seconds': ttl,
        'expires_at': moment + ttl,
        'rate_limit': rate_limit,
        'concurrency': concurrency,
        'scope_revision': scope_rev,
        'confirm': confirm,
    }


def issue(
    data,
    *,
    guest: str,
    collections=(),
    pools_ids=(),
    ttl_seconds: int = DEFAULT_TTL_SECONDS,
    rate_limit_requests: int = DEFAULT_RATE_LIMIT_REQUESTS,
    rate_limit_window: int = DEFAULT_RATE_LIMIT_WINDOW_S,
    max_concurrency: int = DEFAULT_MAX_CONCURRENCY,
    confirm: str,
    secret_out,
    now=None,
) -> dict:
    """Issue a scoped team guest key and write its secret once to a new 0600 file."""
    if not isinstance(confirm, str) or not _CONFIRM_RE.fullmatch(confirm.strip()):
        raise TeamAccessError('confirmation_required', 'A valid 64-hex --confirm token from preview is required.')
    confirm_token = confirm.strip()
    canonical_dir, db_path = _validate_data_dir(data)
    guest_name = _validate_guest_name(guest)
    cols = _validate_scope_ids(collections, 'collections')
    pool_ids = _validate_scope_ids(pools_ids, 'pools')
    if not cols and not pool_ids:
        raise TeamAccessError('empty_scope', 'Select at least one public collection or pool.')
    ttl, rate_limit, concurrency = _validate_limits(
        ttl_seconds, rate_limit_requests, rate_limit_window, max_concurrency,
    )
    _validate_secret_out(secret_out, canonical_dir, check_absent=False)
    moment = _clock_now(now)
    clock = (lambda: moment) if now is not None else time.time

    with closing(_open_db(db_path, writable=True)) as conn:
        schema_header = db.read_header(conn)
        infos = _load_all_key_infos(conn, moment)

        for info in infos:
            if not is_team_guest_key(info):
                continue
            meta = parse_guest_purpose(info.purpose)
            if meta and hmac.compare_digest(meta['confirm'], confirm_token):
                expected_perms = []
                if cols:
                    expected_perms.extend(COLLECTION_READ_PERMISSIONS)
                if pool_ids:
                    expected_perms.extend(POOL_READ_PERMISSIONS)
                stored_ttl = (
                    round(info.expires_at - info.created_at)
                    if info.expires_at is not None and info.created_at is not None
                    else None
                )
                same_selection = (
                    meta['guest'].casefold() == guest_name.casefold()
                    and info.scope == apikeys.Scope(cols, pool_ids)
                    and set(info.permissions) == set(expected_perms)
                    and info.rate_limit == apikeys.RateLimit.of(rate_limit)
                    and info.concurrency == apikeys.Concurrency.of(concurrency)
                    and stored_ttl == ttl
                )
                if not same_selection:
                    raise TeamAccessError(
                        'confirmation_mismatch',
                        'Confirmation token belongs to another guest, scope or limit set.',
                    )
                if info.state == 'revoked':
                    raise TeamAccessError(
                        'confirmation_already_used',
                        'This confirmation token was used for a key that is now revoked; run preview again.',
                    )
                return {
                    'ok': True,
                    'action': 'issue',
                    'created': False,
                    'already_issued': True,
                    'secret_already_shown': True,
                    'key': _public_key_dict(info, moment),
                }

        for info in infos:
            if not is_team_guest_key(info):
                continue
            meta = parse_guest_purpose(info.purpose)
            if meta and meta['guest'].casefold() == guest_name.casefold() and info.state == 'active':
                raise TeamAccessError(
                    'active_guest_key_exists',
                    f'Guest {guest_name!r} already has active key {info.id}.',
                    existing_key_id=info.id,
                )

        col_snapshots, pool_snapshots, permissions = _inspect_scope_objects(conn, cols, pool_ids)
        _verify_server_scope()
        history = _guest_history(infos, guest_name)
        scope_rev = _scope_revision(schema_header, col_snapshots, pool_snapshots)
        expected_confirm = _confirm_token(
            canonical_dir=canonical_dir,
            schema_header=schema_header,
            guest=guest_name,
            col_snapshots=col_snapshots,
            pool_snapshots=pool_snapshots,
            permissions=permissions,
            ttl_seconds=ttl,
            rate_limit=rate_limit,
            concurrency=concurrency,
            guest_history=history,
        )
        if not hmac.compare_digest(expected_confirm, confirm_token):
            raise TeamAccessError(
                'confirmation_mismatch',
                'Confirmation token does not match the current data folder, selection, revision or limits.',
            )

        target = _validate_secret_out(secret_out, canonical_dir)
        manager = apikeys.ApiKeyManager(conn, now=clock)
        actor = _local_owner_actor(moment)

        with _private_file(target, canonical_dir) as (fd, validate):
            purpose = _build_guest_purpose(guest_name, confirm_token, scope_rev)
            issued = manager.create(
                actor=actor,
                name=f'team-guest:{guest_name}',
                purpose=purpose,
                ttl_s=ttl,
                permissions=list(permissions),
                scope={'collections': list(cols), 'pools': list(pool_ids)},
                rate_limit=rate_limit,
                concurrency=concurrency,
            )
            secret_doc = {
                'format': SECRET_FILE_FORMAT,
                'guest': guest_name,
                'key_id': issued.key_id,
                'prefix': issued.info.prefix,
                'secret': issued.secret,
                'created_at': issued.info.created_at,
                'expires_at': issued.info.expires_at,
                'permissions': list(issued.info.permissions),
                'scope': issued.info.scope.as_json(),
                'rate_limit': issued.info.rate_limit.as_json() if issued.info.rate_limit else None,
                'concurrency': issued.info.concurrency.as_json() if issued.info.concurrency else None,
                'scope_revision': scope_rev,
            }
            raw_bytes = (json.dumps(secret_doc, ensure_ascii=False, indent=2, sort_keys=True) + '\n').encode('utf-8')
            _write_secret_fd(fd, raw_bytes)
            os.fsync(fd)
            os.lseek(fd, 0, os.SEEK_SET)
            if os.read(fd, len(raw_bytes) + 1) != raw_bytes:
                raise TeamAccessError('secret_write_failed', 'Secret file verification failed.')
            validate()
            conn.publish()

    return {
        'ok': True,
        'action': 'issue',
        'created': True,
        'already_issued': False,
        'scope_revision': scope_rev,
        'key': _public_key_dict(issued.info, moment),
        'warnings': list(issued.warnings),
    }


def list_guests(
    data,
    *,
    guest: str | None = None,
    state: str = 'all',
    limit: int = 200,
    now=None,
) -> dict:
    """List only team-guest keys from the standard ``api_keys`` table."""
    canonical_dir, db_path = _validate_data_dir(data)
    del canonical_dir
    if state not in _VALID_LIST_STATES:
        raise TeamAccessError('invalid_state', f'state must be one of {sorted(_VALID_LIST_STATES)}.')
    bounded_limit = _validate_int_bound(limit, name='limit', code='invalid_limit', minimum=1, maximum=500)
    guest_filter = _validate_guest_name(guest).casefold() if guest is not None else None
    moment = _clock_now(now)
    with closing(_open_db(db_path, writable=False)) as conn:
        infos = _load_all_key_infos(conn, moment)
    items = []
    for info in infos:
        if not is_team_guest_key(info):
            continue
        meta = parse_guest_purpose(info.purpose)
        if guest_filter is not None and meta['guest'].casefold() != guest_filter:
            continue
        if state != 'all' and info.state != state:
            continue
        items.append(_public_key_dict(info, moment))
        if len(items) >= bounded_limit:
            break
    return {
        'ok': True,
        'action': 'list',
        'count': len(items),
        'items': items,
    }


def revoke(data, *, key_id: str, now=None) -> dict:
    """Idempotently revoke a team-guest key; refuses non-team-guest keys."""
    if not isinstance(key_id, str) or not _KEY_ID_RE.fullmatch(key_id.strip()):
        raise TeamAccessError('unknown_key', 'Key identifier is invalid or unknown.')
    target_id = key_id.strip()
    canonical_dir, db_path = _validate_data_dir(data)
    del canonical_dir
    moment = _clock_now(now)
    clock = (lambda: moment) if now is not None else time.time
    with closing(_open_db(db_path, writable=True)) as conn:
        manager = apikeys.ApiKeyManager(conn, now=clock)
        try:
            info = manager.get_key(target_id)
        except apikeys.ApiKeyError:
            raise TeamAccessError('unknown_key', f'Key {target_id!r} was not found.') from None
        if not is_team_guest_key(info):
            raise TeamAccessError(
                'not_team_guest_key',
                f'Key {target_id!r} is not a team guest key and cannot be revoked by team-access.',
            )
        if info.revoked_at is not None:
            return {
                'ok': True,
                'action': 'revoke',
                'already_revoked': True,
                'key': _public_key_dict(info, moment),
            }
        actor = _local_owner_actor(moment)
        updated = manager.revoke(target_id, actor=actor)
        conn.publish()
    return {
        'ok': True,
        'action': 'revoke',
        'already_revoked': False,
        'key': _public_key_dict(updated, moment),
    }


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, json.dumps({'ok': False, 'code': 'invalid_arguments', 'detail': 'Invalid team-access arguments.'}) + '\n')


def _add_scope_and_limit_args(parser: argparse.ArgumentParser):
    parser.add_argument('--data', required=True, type=Path, help='Workbench data directory')
    parser.add_argument('--guest', required=True, help='Named guest identifier')
    parser.add_argument('--collection', action='append', default=[], dest='collections',
                        help='Allowed public collection id (repeatable)')
    parser.add_argument('--pool', action='append', default=[], dest='pools',
                        help='Allowed pool id backed by a public collection (repeatable)')
    parser.add_argument('--ttl-seconds', type=int, default=DEFAULT_TTL_SECONDS,
                        help=f'Key lifetime in seconds ({MIN_TTL_SECONDS}..{MAX_TTL_SECONDS})')
    parser.add_argument('--rate-limit-requests', type=int, default=DEFAULT_RATE_LIMIT_REQUESTS,
                        help=f'Max requests per rate window (1..{MAX_RATE_LIMIT_REQUESTS})')
    parser.add_argument('--rate-limit-window', type=int, default=DEFAULT_RATE_LIMIT_WINDOW_S,
                        help=f'Rate window in seconds (1..{MAX_RATE_LIMIT_WINDOW_S})')
    parser.add_argument('--max-concurrency', type=int, default=DEFAULT_MAX_CONCURRENCY,
                        help=f'Max concurrent requests (1..{MAX_CONCURRENCY})')


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog='proxy-workbench team-access',
        description='Manage read-only guest API keys for selected public collections and pools.',
        allow_abbrev=False,
    )
    commands = parser.add_subparsers(dest='command', required=True, parser_class=_Parser)

    preview_cmd = commands.add_parser('preview', help='Preview guest key scope and get confirmation token',
                                      allow_abbrev=False)
    _add_scope_and_limit_args(preview_cmd)

    issue_cmd = commands.add_parser('issue', help='Issue a scoped guest key into a new 0600 file',
                                    allow_abbrev=False)
    _add_scope_and_limit_args(issue_cmd)
    issue_cmd.add_argument('--confirm', required=True, help='Confirmation token from preview')
    issue_cmd.add_argument('--secret-out', required=True, type=Path,
                           help='Path to a new private 0600 file for one-time secret delivery')

    list_cmd = commands.add_parser('list', help='List issued team guest keys', allow_abbrev=False)
    list_cmd.add_argument('--data', required=True, type=Path, help='Workbench data directory')
    list_cmd.add_argument('--guest', default=None, help='Filter by guest name')
    list_cmd.add_argument('--state', choices=sorted(_VALID_LIST_STATES), default='all',
                          help='Filter by key state')
    list_cmd.add_argument('--limit', type=int, default=200, help='Maximum rows to return (1..500)')

    revoke_cmd = commands.add_parser('revoke', help='Revoke a team guest key by key id', allow_abbrev=False)
    revoke_cmd.add_argument('--data', required=True, type=Path, help='Workbench data directory')
    revoke_cmd.add_argument('--key-id', required=True, help='Team guest key id to revoke')

    return parser


def main(argv=None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        if args.command == 'preview':
            result = preview(
                args.data,
                guest=args.guest,
                collections=args.collections,
                pools_ids=args.pools,
                ttl_seconds=args.ttl_seconds,
                rate_limit_requests=args.rate_limit_requests,
                rate_limit_window=args.rate_limit_window,
                max_concurrency=args.max_concurrency,
            )
        elif args.command == 'issue':
            result = issue(
                args.data,
                guest=args.guest,
                collections=args.collections,
                pools_ids=args.pools,
                ttl_seconds=args.ttl_seconds,
                rate_limit_requests=args.rate_limit_requests,
                rate_limit_window=args.rate_limit_window,
                max_concurrency=args.max_concurrency,
                confirm=args.confirm,
                secret_out=args.secret_out,
            )
        elif args.command == 'list':
            result = list_guests(
                args.data,
                guest=args.guest,
                state=args.state,
                limit=args.limit,
            )
        else:
            result = revoke(args.data, key_id=args.key_id)
    except TeamAccessError as exc:
        print(json.dumps(exc.as_dict(), ensure_ascii=False, indent=2, sort_keys=True))
        return 1
    except (OSError, sqlite3.Error, apikeys.ApiKeyError, ValueError):
        print(json.dumps({'ok': False, 'code': 'operation_failed'}))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

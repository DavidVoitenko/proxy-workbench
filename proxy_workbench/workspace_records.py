"""Pure schema, strict validation, credential checks, and SQLite projection for workspace transfer."""
from __future__ import annotations

from contextlib import closing
import hashlib
import ipaddress
import json
import math
import time
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlsplit

from . import backup_guard, db, file_vault, gui, http_outcomes, proxytool, settings_transfer
from .branding import PRODUCT_VERSION


FORMAT_VERSION = 1
MANIFEST_KIND = 'proxy-workbench-workspace'

MAX_SETTINGS_BYTES = 8 * 1024 * 1024
MAX_DENYLIST_BYTES = 2 * 1024 * 1024
MAX_VIEWS_BYTES = 8 * 1024 * 1024
MAX_MANIFEST_BYTES = 16 * 1024 * 1024
MAX_DB_BYTES = 256 * 1024 * 1024
MAX_VAULT_BYTES = file_vault.MAX_SIZE

MAX_COLLECTIONS = 1000
MAX_ENDPOINTS = 100_000
MAX_MEMBERSHIPS = 200_000
MAX_VIEWS = 1000
MAX_COLLECTION_NAME = 160

COLLECTION_ID_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$')
VIEW_ID_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$')
SHA256_RE = re.compile(r'^[0-9a-f]{64}$')

_COLLECTION_COLUMNS = frozenset({'id', 'name', 'kind', 'archived_at', 'created_at', 'revision'})
_MEMBERSHIP_COLUMNS = frozenset({'collection_id', 'endpoint_id', 'added_at', 'origin'})
_ENDPOINT_ENRICHMENT_COLUMNS = (
    'country', 'country_source', 'country_at', 'asn', 'provider', 'hosting', 'hosting_basis', 'cidr',
    'first_seen_at', 'last_seen_at'
)
_VIEW_KEYS = frozenset({'id', 'name', 'query', 'columns', 'created_at'})
_VIEW_REQUIRED_KEYS = frozenset({'id', 'name', 'query', 'columns'})
_MANIFEST_KEYS = frozenset({
    'kind',
    'format_version',
    'settings',
    'has_denylist_file',
    'views',
    'database',
    'personal_vault',
    'omitted_fields',
    'excluded_files',
    'excluded_database_tables',
    'warnings',
})
_DB_KEYS = frozenset({'schema_version', 'collections', 'memberships'})
_COLLECTION_RECORD_KEYS = frozenset({'id', 'name', 'kind', 'created_at', 'archived_at', 'revision'})
_MEMBERSHIP_RECORD_KEYS = frozenset({'collection_id', 'endpoint_id', 'canonical', 'origin', 'added_at'})
_VAULT_RECORD_KEYS = frozenset({'filename', 'bytes', 'sha256'})

EXCLUDED_TABLE_REASONS = {
    'results': 'measurements_and_admission_excluded',
    'observations': 'measurements_and_admission_excluded',
    'accesses': 'credentials_and_access_bindings_excluded',
    'api_keys': 'api_tokens_excluded',
    'schedules': 'active_schedules_and_services_excluded',
    'schedule_run': 'active_schedules_and_services_excluded',
    'pools': 'active_pools_and_services_excluded',
    'pool_member': 'active_pools_and_services_excluded',
    'job': 'jobs_and_runtime_history_excluded',
    'job_item': 'jobs_and_runtime_history_excluded',
    'job_event': 'jobs_and_runtime_history_excluded',
    'checkpoint': 'jobs_and_runtime_history_excluded',
    'audit_log': 'audit_logs_excluded',
    'export_artifact': 'exports_excluded',
    'import_batch': 'import_history_excluded',
    'candidates': 'legacy_candidates_excluded',
    'candidate_meta': 'legacy_candidates_excluded',
    'candidate_seen': 'legacy_candidates_excluded',
    'candidate_scope_exclusion': 'scope_exclusions_excluded',
    'profiles': 'check_profiles_excluded',
    'source_observation': 'source_fetch_measurements_excluded',
    'source_generation': 'source_fetch_history_excluded',
    'source_generation_entry': 'source_fetch_history_excluded',
    'source_state': 'source_fetch_state_excluded',
    'source_identity': 'source_fetch_metadata_excluded',
    'source_feed': 'source_feed_bindings_excluded',
    'membership_source': 'source_membership_history_excluded',
}

_EXCLUDED_ENTRY_REASONS = {
    'personal.sqlite3': 'personal_sqlite_not_portable',
    'personal.sqlite3-wal': 'personal_sqlite_not_portable',
    'personal.sqlite3-shm': 'personal_sqlite_not_portable',
    'personal.sqlite3-journal': 'personal_sqlite_not_portable',
    'gui-schedules.json': 'service_or_schedule_excluded',
    'gui-gateway.json': 'service_or_schedule_excluded',
    'gui-annotations.json': 'annotations_excluded',
    'gui-service-sets.json': 'service_sets_excluded',
    'gui-scope-exclusions.json': 'scope_exclusions_excluded',
    'gui-history.json': 'logs_and_runtime_excluded',
    'gui-events.jsonl': 'logs_and_runtime_excluded',
    'gui-run.log': 'logs_and_runtime_excluded',
    'gui-job.json': 'logs_and_runtime_excluded',
    'gui-progress.json': 'logs_and_runtime_excluded',
    'gui-address.json': 'logs_and_runtime_excluded',
    'gui-stop': 'logs_and_runtime_excluded',
    'gui-targets.json': 'logs_and_runtime_excluded',
    'gui-sources.json': 'logs_and_runtime_excluded',
    'gui-input.txt': 'logs_and_runtime_excluded',
    'gui-selection.json': 'logs_and_runtime_excluded',
    'sources-report.json': 'logs_and_runtime_excluded',
    'last-profile.txt': 'logs_and_runtime_excluded',
    'source-catalog.json': 'catalog_cache_excluded',
    'source-catalog-state.json': 'catalog_cache_excluded',
    'desktop-preferences.json': 'desktop_runtime_excluded',
    'desktop-journal.jsonl': 'logs_and_runtime_excluded',
    'update-state.json': 'desktop_runtime_excluded',
    'exports': 'backups_and_exports_excluded',
    'backups': 'backups_and_exports_excluded',
    'vpn-core': 'os_binaries_excluded',
    'secrets.json': 'raw_secret_file_excluded',
    'secrets.vault': 'raw_secret_file_excluded',
    'credentials.json': 'raw_secret_file_excluded',
    'vault': 'raw_secret_file_excluded',
}

ERROR_MESSAGES = {
    'invalid_path': 'Invalid local path.',
    'unsafe_path': 'Refusing symlink, reparse point, or unsafe path.',
    'hardlink_refused': 'Refusing file with multiple hard links.',
    'source_missing': 'Source workspace directory does not exist.',
    'source_changed': 'Source workspace changed during transfer.',
    'instance_running': 'Stop all Proxy Workbench instances and services before transferring.',
    'pending_wal_changes': 'Source database has pending WAL or rollback journal changes.',
    'pending_changes': 'Source directory has unfinished temporary writes.',
    'empty_workspace': 'Source workspace contains no portable settings, views, collections, or vault.',
    'too_large': 'File exceeds the workspace transfer size limit.',
    'invalid_format': 'Unsupported or invalid encrypted workspace archive.',
    'wrong_passphrase_or_damaged': 'Wrong passphrase or damaged workspace archive.',
    'invalid_passphrase': 'Passphrase must be 12 to 1024 non-blank characters without line breaks.',
    'passphrase_mismatch': 'Passphrases do not match.',
    'unsafe_stdin': 'Standard input for passphrase must be a non-interactive pipe or file.',
    'confirmation_required': 'Explicit confirmation flag is required for this operation.',
    'pin_mismatch': 'Archive SHA-256 confirmation does not match the file.',
    'output_exists': 'Output archive already exists. Choose a new path.',
    'reserved_output': 'Output archive cannot use a reserved workspace filename or live inside the source directory.',
    'target_missing': 'Restored workspace directory does not exist.',
    'target_schema_mismatch': 'The restored database does not have the current Workbench schema.',
    'target_exists': 'Target directory already exists. Restore requires a new empty destination path.',
    'credentials_detected': 'Refusing transfer: plaintext credentials or secret tokens were detected.',
    'invalid_settings': 'Settings contain unsupported fields or invalid values.',
    'unsupported_settings_version': 'Only settings version 3 is supported for workspace transfer.',
    'invalid_views': 'Saved views contain invalid or unsupported fields.',
    'unportable_view': 'Saved views contain non-portable filters such as note search or unknown parameters.',
    'foreign_database': 'Database belongs to another application.',
    'db_version_ahead': 'Database schema version is newer than this program supports.',
    'invalid_database': 'Database structure is invalid or missing required schema.',
    'unsupported_database_schema': 'Database table contains unsupported columns that cannot be transferred safely.',
    'corrupt_database': 'Database failed integrity verification.',
    'invalid_vault': 'Encrypted personal.pwv vault file is invalid or damaged.',
    'crypto_unavailable': 'Required authenticated encryption or SQLite serialization support is unavailable.',
    'io_error': 'Filesystem operation failed during workspace transfer.',
}


class WorkspaceTransferError(Exception):
    """Fixed error code and message; never embeds user input, paths, or secrets."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(self.message)

    @property
    def message(self) -> str:
        return ERROR_MESSAGES.get(self.code, 'Workspace transfer failed.')


def _finite_float(token):
    number = float(token)
    if not math.isfinite(number):
        raise ValueError
    return number


def _reject_non_finite(token: str):
    raise ValueError(f'non-finite JSON constant: {token}')


def strict_json_loads(raw: bytes, *, limit: int, error_code: str = 'invalid_format'):
    """Decode bounded UTF-8 JSON with duplicate-key and NaN/Infinity rejection."""
    if not isinstance(raw, (bytes, bytearray)) or not 0 < len(raw) <= limit:
        raise WorkspaceTransferError(error_code)
    try:
        text = bytes(raw).decode('utf-8')
        return json.loads(
            text,
            object_pairs_hook=backup_guard.unique_members,
            parse_constant=_reject_non_finite,
            parse_float=_finite_float,
        )
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise WorkspaceTransferError(error_code) from None


def check_no_credentials(value) -> None:
    """Reject recognizable credentials, tokens, and session secrets anywhere in a structure."""
    try:
        found = backup_guard.contains_credential(value, extra_check=settings_transfer._private_text)
    except RecursionError:
        raise WorkspaceTransferError('invalid_format') from None
    if found:
        raise WorkspaceTransferError('credentials_detected')


def _is_finite_number(value) -> bool:
    return type(value) in (int, float) and math.isfinite(value)


def _check_printable_text(value: str, *, max_len: int, error_code: str) -> str:
    if (not isinstance(value, str) or len(value) > max_len or '\x00' in value
            or re.search(r'[\ud800-\udfff]', value) or not value.isprintable()):
        raise WorkspaceTransferError(error_code)
    return value


def extract_settings(
    settings_raw: bytes | None,
    denylist_raw: bytes | None,
) -> tuple[dict | None, bool, list[dict], list[dict]]:
    """Validate local settings and denylist sidecar for portable workspace export."""
    denylist_text = None
    if denylist_raw is not None:
        if len(denylist_raw) > MAX_DENYLIST_BYTES:
            raise WorkspaceTransferError('too_large')
        try:
            denylist_text = denylist_raw.decode('utf-8')
        except UnicodeDecodeError:
            raise WorkspaceTransferError('invalid_settings') from None
        check_no_credentials(denylist_text)

    if settings_raw is None and denylist_text is None:
        return None, False, [], []

    omitted_fields: list[dict] = []
    warnings: list[dict] = []

    if settings_raw is None:
        working = dict(gui.defaults(), denylist=denylist_text)
        doc_has_denylist = False
    else:
        doc = strict_json_loads(settings_raw, limit=MAX_SETTINGS_BYTES, error_code='invalid_settings')
        if not isinstance(doc, dict):
            raise WorkspaceTransferError('invalid_settings')
        if type(doc.get('settings_version')) is not int or doc.get('settings_version') != 3:
            raise WorkspaceTransferError('unsupported_settings_version')
        default_keys = set(gui.defaults().keys())
        if set(doc.keys()) - default_keys:
            raise WorkspaceTransferError('invalid_settings')
        doc_has_denylist = 'denylist' in doc
        working = dict(doc)
        if not doc_has_denylist:
            working['denylist'] = denylist_text if denylist_text is not None else ''
        if set(working.keys()) != default_keys:
            raise WorkspaceTransferError('invalid_settings')

    if denylist_text is not None and doc_has_denylist and denylist_text != working['denylist']:
        # Runtime checks use the file even when GUI settings hold an older
        # list. Do not silently drop either set of local restrictions.
        if not isinstance(working['denylist'], str):
            raise WorkspaceTransferError('invalid_settings')
        rules = dict.fromkeys(working['denylist'].splitlines())
        rules.update(dict.fromkeys(denylist_text.splitlines()))
        working['denylist'] = '\n'.join(rules)
        if len(working['denylist'].encode('utf-8')) > MAX_DENYLIST_BYTES:
            raise WorkspaceTransferError('too_large')
        warnings.append({
            'code': 'denylist_sidecar_differs',
            'field': 'denylist.txt',
            'detail': 'Exported the combined local rules from the settings and denylist file.',
        })

    check_no_credentials(working)
    validated = _validate_settings_common(working, enforce_watch_zero=False)
    if validated['watch'] != 0:
        omitted_fields.append({
            'field': 'settings.watch',
            'reason': 'automatic_watch_disabled',
            'detail': 'Automatic watch interval was reset to 0 so no background polling runs.',
        })
        validated['watch'] = 0

    validated = _validate_settings_common(validated, enforce_watch_zero=True)
    check_no_credentials(validated)
    encoded = json.dumps(validated, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode('utf-8')
    if len(encoded) > MAX_SETTINGS_BYTES:
        raise WorkspaceTransferError('too_large')
    has_denylist_file = bool(validated['denylist']) or (denylist_text is not None)
    return validated, has_denylist_file, omitted_fields, warnings


def validate_settings_payload(settings: dict | None) -> dict | None:
    """Strictly validate a settings payload read from an archive manifest."""
    if settings is None:
        return None
    if not isinstance(settings, dict):
        raise WorkspaceTransferError('invalid_settings')
    check_no_credentials(settings)
    validated = _validate_settings_common(settings, enforce_watch_zero=True)
    if validated != settings:
        raise WorkspaceTransferError('invalid_settings')
    if (len(json.dumps(validated, ensure_ascii=False, indent=2).encode('utf-8')) + 1 > MAX_SETTINGS_BYTES
            or len(validated['denylist'].encode('utf-8')) > MAX_DENYLIST_BYTES):
        raise WorkspaceTransferError('too_large')
    return validated


def _validate_settings_common(doc: dict, *, enforce_watch_zero: bool) -> dict:
    default_keys = set(gui.defaults().keys())
    if set(doc.keys()) != default_keys:
        raise WorkspaceTransferError('invalid_settings')
    if type(doc.get('settings_version')) is not int or doc['settings_version'] != 3:
        raise WorkspaceTransferError('unsupported_settings_version')
    if enforce_watch_zero and (type(doc.get('watch')) not in (int, float) or doc['watch'] != 0):
        raise WorkspaceTransferError('invalid_settings')
    for key in ('anonymity', 'speedtest', 'reputation'):
        allowed = set(gui.defaults()[key])
        if key == 'speedtest':
            allowed.add('timeout_s')
        if not isinstance(doc[key], dict) or set(doc[key]) - allowed:
            raise WorkspaceTransferError('invalid_settings')
    targets = doc.get('targets')
    if not isinstance(targets, list) or any(
        not isinstance(item, dict) or bool(set(item.keys()) - set(gui._TARGET_FIELDS))
        for item in targets
    ):
        raise WorkspaceTransferError('invalid_settings')
    sources = doc.get('sources')
    if not isinstance(sources, list) or any(not isinstance(item, str) for item in sources):
        raise WorkspaceTransferError('invalid_settings')
    try:
        settings_transfer._selection(doc['source_selection'])
        validated = gui.validate(doc)
        settings_transfer._selection(validated['source_selection'])
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, RecursionError, OverflowError):
        raise WorkspaceTransferError('invalid_settings') from None
    return validated


def _validate_view_entry(item) -> tuple[dict, list[dict]]:
    if not isinstance(item, dict):
        raise WorkspaceTransferError('invalid_views')
    if not _VIEW_REQUIRED_KEYS <= set(item.keys()) or set(item.keys()) - _VIEW_KEYS:
        raise WorkspaceTransferError('invalid_views')
    view_id = item.get('id')
    if not isinstance(view_id, str) or not VIEW_ID_RE.fullmatch(view_id):
        raise WorkspaceTransferError('invalid_views')
    name = item.get('name')
    if not isinstance(name, str) or name != name.strip() or not 1 <= len(name) <= 80:
        raise WorkspaceTransferError('invalid_views')
    _check_printable_text(name, max_len=80, error_code='invalid_views')

    raw_query = item.get('query')
    if not isinstance(raw_query, dict):
        raise WorkspaceTransferError('invalid_views')
    if 'note_q' in raw_query or set(raw_query.keys()) - gui.VIEW_FILTERS:
        raise WorkspaceTransferError('unportable_view')
    query: dict = {}
    for key, value in raw_query.items():
        if isinstance(value, str):
            _check_printable_text(value, max_len=1000, error_code='invalid_views')
        elif key in ('min_success', 'max_latency') and _is_finite_number(value):
            pass
        else:
            raise WorkspaceTransferError('unportable_view')
        query[key] = value

    if len(query.get('q', '')) > 100:
        raise WorkspaceTransferError('unportable_view')
    if query.get('filter_chip', 'all') not in ('all', 'fast', 'elite', 'socks5', *http_outcomes.QUICK_FILTERS[1:]):
        raise WorkspaceTransferError('invalid_views')
    if len(query.get('country', '')) > 1000:
        raise WorkspaceTransferError('invalid_views')
    collection = query.get('collection', '')
    if collection and not COLLECTION_ID_RE.fullmatch(collection):
        raise WorkspaceTransferError('invalid_views')
    try:
        gui.App.parse_results_query(None, gui.App.query_of(query))
    except (ValueError, TypeError, OverflowError):
        raise WorkspaceTransferError('unportable_view') from None

    columns = item.get('columns')
    if (not isinstance(columns, list) or not columns
            or any(not isinstance(col, str) or col not in gui.ALL_COLUMNS for col in columns)
            or len(set(columns)) != len(columns)):
        raise WorkspaceTransferError('invalid_views')

    created_at = item.get('created_at')
    if created_at is not None and (not _is_finite_number(created_at) or created_at < 0):
        raise WorkspaceTransferError('invalid_views')

    warnings: list[dict] = []
    if query.get('tag') or query.get('mark'):
        warnings.append({
            'code': 'view_uses_local_annotation_filter',
            'field': 'views',
            'detail': 'A saved view filters by local annotations/tags which are not transferred.',
        })
    normalized = {
        'id': view_id,
        'name': name,
        'query': query,
        'columns': list(columns),
        'created_at': float(created_at) if created_at is not None else None,
    }
    return normalized, warnings


def _validate_views_list(raw_views) -> tuple[list[dict], list[dict]]:
    if not isinstance(raw_views, list) or len(raw_views) > MAX_VIEWS:
        raise WorkspaceTransferError('invalid_views')
    views: list[dict] = []
    seen_ids: set[str] = set()
    seen_names: set[str] = set()
    warnings: list[dict] = []
    seen_warning_codes: set[str] = set()
    for item in raw_views:
        normalized, item_warnings = _validate_view_entry(item)
        folded = normalized['name'].casefold()
        if normalized['id'] in seen_ids or folded in seen_names:
            raise WorkspaceTransferError('invalid_views')
        seen_ids.add(normalized['id'])
        seen_names.add(folded)
        views.append(normalized)
        for warning in item_warnings:
            if warning['code'] not in seen_warning_codes:
                seen_warning_codes.add(warning['code'])
                warnings.append(warning)
    return views, warnings


def extract_views(views_raw: bytes | None) -> tuple[dict | None, list[dict]]:
    """Validate gui-views.json into a portable manifest views section."""
    if views_raw is None:
        return None, []
    doc = strict_json_loads(views_raw, limit=MAX_VIEWS_BYTES, error_code='invalid_views')
    if not isinstance(doc, dict) or set(doc.keys()) != {'views'}:
        raise WorkspaceTransferError('invalid_views')
    views, warnings = _validate_views_list(doc['views'])
    payload = {'kind': gui.VIEWS_KIND, 'version': 1, 'views': views}
    check_no_credentials(payload)
    encoded = json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode('utf-8')
    if len(encoded) > MAX_VIEWS_BYTES:
        raise WorkspaceTransferError('too_large')
    return payload, warnings


def validate_views_payload(views_payload: dict | None) -> dict | None:
    """Strictly validate a views payload read from an archive manifest."""
    if views_payload is None:
        return None
    if (not isinstance(views_payload, dict)
            or set(views_payload.keys()) != {'kind', 'version', 'views'}
            or views_payload.get('kind') != gui.VIEWS_KIND
            or type(views_payload.get('version')) is not int
            or views_payload['version'] != 1):
        raise WorkspaceTransferError('invalid_views')
    views, _warnings = _validate_views_list(views_payload['views'])
    normalized = {'kind': gui.VIEWS_KIND, 'version': 1, 'views': views}
    check_no_credentials(normalized)
    encoded = json.dumps(normalized, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode('utf-8')
    if len(encoded) > MAX_VIEWS_BYTES:
        raise WorkspaceTransferError('too_large')
    return normalized


def _validate_canonical_endpoint(canonical: str, endpoint_id: str | None = None) -> str:
    if isinstance(canonical, str):
        check_no_credentials(canonical)
    if (not isinstance(canonical, str) or not 1 <= len(canonical) <= 512
            or not canonical.isascii() or not canonical.isprintable()
            or '@' in canonical or proxytool.normalize_custom(canonical) != canonical):
        raise WorkspaceTransferError('invalid_database')
    if endpoint_id is not None and db.endpoint_id(canonical) != endpoint_id:
        raise WorkspaceTransferError('invalid_database')
    return canonical


def _validate_collection_record(item: dict) -> dict:
    if not isinstance(item, dict) or set(item.keys()) != _COLLECTION_RECORD_KEYS:
        raise WorkspaceTransferError('invalid_database')
    cid = item.get('id')
    if not isinstance(cid, str) or not COLLECTION_ID_RE.fullmatch(cid):
        raise WorkspaceTransferError('invalid_database')
    check_no_credentials(cid)
    name = item.get('name')
    if not isinstance(name, str) or name != name.strip() or not 1 <= len(name) <= MAX_COLLECTION_NAME:
        raise WorkspaceTransferError('invalid_database')
    _check_printable_text(name, max_len=MAX_COLLECTION_NAME, error_code='invalid_database')
    check_no_credentials(name)
    kind = item.get('kind')
    if not isinstance(kind, str) or kind not in db.COLLECTION_KINDS:
        raise WorkspaceTransferError('invalid_database')
    created_at = item.get('created_at')
    if created_at is not None and not _is_finite_number(created_at):
        raise WorkspaceTransferError('invalid_database')
    archived_at = item.get('archived_at')
    if archived_at is not None and not _is_finite_number(archived_at):
        raise WorkspaceTransferError('invalid_database')
    revision = item.get('revision')
    if type(revision) is not int or not 1 <= revision < 2**63:
        raise WorkspaceTransferError('invalid_database')
    return {
        'id': cid,
        'name': name,
        'kind': kind,
        'created_at': float(created_at) if created_at is not None else None,
        'archived_at': float(archived_at) if archived_at is not None else None,
        'revision': revision,
    }


def _check_restored_schema(conn: sqlite3.Connection, version: int) -> None:
    """A transfer creates the current schema, even when the archive came from v20."""
    if version != db.SCHEMA_VERSION:
        raise WorkspaceTransferError('target_schema_mismatch')
    # A version stamp alone can hide a missing table, key or column. Build
    # only a local schema reference, never run migrations on the target.
    query = ("SELECT type, name, sql FROM sqlite_master "
             "WHERE name NOT GLOB 'sqlite_*' ORDER BY type, name")
    with closing(sqlite3.connect(':memory:', isolation_level=None)) as reference:
        reference.row_factory = sqlite3.Row
        reference.execute('PRAGMA temp_store=MEMORY')
        context = db._MigrationContext(now=0, app_version=PRODUCT_VERSION)
        for migration in db.MIGRATIONS:
            migration.apply(reference, context)
        expected = reference.execute(query).fetchall()
    if conn.execute(query).fetchmany(len(expected) + 1) != expected:
        raise WorkspaceTransferError('target_schema_mismatch')


def extract_database_records(
    db_path: Path, *, restored: bool = False,
) -> tuple[dict, list[dict], list[dict], list[dict]]:
    """Read collections and credential-free memberships from a stopped SQLite DB."""
    if not db_path.is_file():
        raise WorkspaceTransferError('invalid_database')
    uri = f'{db_path.absolute().as_uri()}?mode=ro&immutable=1'
    try:
        conn = sqlite3.connect(uri, uri=True, isolation_level=None)
    except sqlite3.Error:
        raise WorkspaceTransferError('corrupt_database') from None
    try:
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA query_only=ON')
        conn.execute('PRAGMA trusted_schema=OFF')
        conn.execute('PRAGMA temp_store=MEMORY')
        try:
            conn.execute('SELECT count(*) FROM sqlite_master').fetchone()
            user_version, application_id = db.read_header(conn)
        except sqlite3.DatabaseError:
            raise WorkspaceTransferError('corrupt_database') from None
        if application_id != db.APPLICATION_ID:
            raise WorkspaceTransferError('foreign_database')
        if user_version > db.SCHEMA_VERSION:
            raise WorkspaceTransferError('db_version_ahead')
        if restored:
            _check_restored_schema(conn, user_version)
        if user_version < 2:
            raise WorkspaceTransferError('invalid_database')
        try:
            integrity = conn.execute('PRAGMA integrity_check').fetchone()
        except sqlite3.DatabaseError:
            raise WorkspaceTransferError('corrupt_database') from None
        if not integrity or integrity[0] != 'ok' or conn.execute('PRAGMA foreign_key_check').fetchone():
            raise WorkspaceTransferError('corrupt_database')

        present_tables = set(db.tables(conn))
        if not {'collections', 'endpoints', 'membership'} <= present_tables:
            raise WorkspaceTransferError('invalid_database')

        col_fields = set(db.columns(conn, 'collections'))
        if not {'id', 'name', 'kind', 'archived_at', 'created_at'} <= col_fields:
            raise WorkspaceTransferError('invalid_database')
        if col_fields - _COLLECTION_COLUMNS:
            raise WorkspaceTransferError('unsupported_database_schema')

        mem_fields = set(db.columns(conn, 'membership'))
        if mem_fields != _MEMBERSHIP_COLUMNS:
            raise WorkspaceTransferError('unsupported_database_schema')

        rev_expr = 'revision' if 'revision' in col_fields else '1 AS revision'
        collection_rows = conn.execute(
            f'SELECT id, name, kind, created_at, archived_at, {rev_expr} FROM collections ORDER BY id LIMIT ?', (MAX_COLLECTIONS + 1,)
        ).fetchall()
        if len(collection_rows) > MAX_COLLECTIONS:
            raise WorkspaceTransferError('too_large')

        collections: list[dict] = []
        collection_ids: set[str] = set()
        active_names: set[str] = set()
        warnings: list[dict] = []
        duplicate_name_warned = False
        for row in collection_rows:
            record = _validate_collection_record({
                'id': row['id'],
                'name': row['name'],
                'kind': row['kind'],
                'created_at': row['created_at'],
                'archived_at': row['archived_at'],
                'revision': row['revision'],
            })
            if record['id'] in collection_ids:
                raise WorkspaceTransferError('corrupt_database')
            collection_ids.add(record['id'])
            if record['archived_at'] is None:
                folded = record['name'].casefold()
                if folded in active_names and not duplicate_name_warned:
                    duplicate_name_warned = True
                    warnings.append({
                        'code': 'duplicate_collection_name',
                        'field': 'database.collections',
                        'detail': 'Multiple active collections share the same case-insensitive name.',
                    })
                active_names.add(folded)
            collections.append(record)

        dangling_collection = conn.execute(
            'SELECT 1 FROM membership m LEFT JOIN collections c ON c.id = m.collection_id '
            'WHERE c.id IS NULL LIMIT 1'
        ).fetchone()
        dangling_endpoint = conn.execute(
            'SELECT 1 FROM membership m LEFT JOIN endpoints e ON e.id = m.endpoint_id '
            'WHERE e.id IS NULL LIMIT 1'
        ).fetchone()
        if dangling_collection is not None or dangling_endpoint is not None:
            raise WorkspaceTransferError('corrupt_database')

        memberships: list[dict] = []
        unique_endpoints: set[str] = set()
        parts = ', e.scheme, e.host, e.port, e.ip_version' if restored else ''
        cursor = conn.execute(
            f'SELECT m.collection_id, m.endpoint_id, e.canonical, m.origin, m.added_at{parts} '
            'FROM membership m JOIN endpoints e ON e.id = m.endpoint_id '
            'ORDER BY m.collection_id, e.canonical'
        )
        for row in cursor:
            if len(memberships) >= MAX_MEMBERSHIPS:
                raise WorkspaceTransferError('too_large')
            cid = row['collection_id']
            eid = row['endpoint_id']
            canonical = _validate_canonical_endpoint(row['canonical'], eid)
            if restored and row[5:] != _endpoint_parts(canonical):
                raise WorkspaceTransferError('invalid_database')
            origin = row['origin']
            if origin not in db.COLLECTION_ORIGINS:
                raise WorkspaceTransferError('invalid_database')
            added_at = row['added_at']
            if added_at is not None and not _is_finite_number(added_at):
                raise WorkspaceTransferError('invalid_database')
            unique_endpoints.add(eid)
            if len(unique_endpoints) > MAX_ENDPOINTS:
                raise WorkspaceTransferError('too_large')
            memberships.append({
                'collection_id': cid,
                'endpoint_id': eid,
                'canonical': canonical,
                'origin': origin,
                'added_at': float(added_at) if added_at is not None else None,
            })

        projection = {
            'schema_version': db.SCHEMA_VERSION,
            'collections': collections,
            'memberships': memberships,
        }
        if restored:
            # Excluded data is irrelevant to the comparison. Do not query
            # private records or count the contents of other tables.
            return projection, [], [], warnings

        excluded_tables: list[dict] = []
        for table in db.tables(conn):
            if table in ('collections', 'endpoints', 'membership', 'schema_migrations', 'sqlite_sequence'):
                continue
            if table not in EXCLUDED_TABLE_REASONS:
                excluded_tables.append({'table': '<other>', 'reason': 'non_portable_table_excluded'})
                continue
            count = int(conn.execute(f'SELECT COUNT(*) FROM {db._ident(table)}').fetchone()[0])
            if count > 0:
                excluded_tables.append({
                    'table': table,
                    'rows': count,
                    'reason': EXCLUDED_TABLE_REASONS.get(table, 'non_portable_table_excluded'),
                })

        omitted_fields: list[dict] = []
        unreferenced = int(conn.execute(
            'SELECT COUNT(*) FROM endpoints e WHERE NOT EXISTS '
            '(SELECT 1 FROM membership m WHERE m.endpoint_id = e.id)'
        ).fetchone()[0])
        if unreferenced > 0:
            omitted_fields.append({
                'field': 'database.unreferenced_endpoints',
                'count': unreferenced,
                'reason': 'unreferenced_endpoints_excluded',
                'detail': 'Endpoints outside any collection are not transferred.',
            })

        endpoint_cols = set(db.columns(conn, 'endpoints'))
        enrichment_present = [col for col in _ENDPOINT_ENRICHMENT_COLUMNS if col in endpoint_cols]
        if enrichment_present and unique_endpoints:
            non_null_expr = ' OR '.join(f'e.{db._ident(col)} IS NOT NULL' for col in enrichment_present)
            enriched = int(conn.execute(
                'SELECT COUNT(DISTINCT e.id) FROM endpoints e '
                'JOIN membership m ON m.endpoint_id = e.id '
                f'WHERE {non_null_expr}'
            ).fetchone()[0])
            if enriched > 0:
                omitted_fields.append({
                    'field': 'database.endpoints_enrichment',
                    'count': enriched,
                    'reason': 'network_and_geo_enrichment_excluded',
                    'detail': 'Measured GeoIP, ASN, provider, and seen timestamps are excluded.',
                })

        return projection, excluded_tables, omitted_fields, warnings
    finally:
        conn.close()


def validate_database_payload(payload: dict | None) -> dict | None:
    """Strictly validate the database section of an archive manifest."""
    if payload is None:
        return None
    if not isinstance(payload, dict) or set(payload.keys()) != _DB_KEYS:
        raise WorkspaceTransferError('invalid_database')
    # Migration 21 changed only enrichment, quota and historical columns.
    # None belongs to this strictly allowlisted collection-only projection.
    version = payload.get('schema_version')
    if type(version) is not int or version not in (20, 21) or version > db.SCHEMA_VERSION:
        raise WorkspaceTransferError('invalid_database')
    raw_collections = payload.get('collections')
    raw_memberships = payload.get('memberships')
    if not isinstance(raw_collections, list) or not isinstance(raw_memberships, list):
        raise WorkspaceTransferError('invalid_database')
    if len(raw_collections) > MAX_COLLECTIONS or len(raw_memberships) > MAX_MEMBERSHIPS:
        raise WorkspaceTransferError('too_large')

    collections: list[dict] = []
    collection_ids: set[str] = set()
    for item in raw_collections:
        record = _validate_collection_record(item)
        if record['id'] in collection_ids:
            raise WorkspaceTransferError('invalid_database')
        collection_ids.add(record['id'])
        collections.append(record)

    memberships: list[dict] = []
    seen_pairs: set[tuple[str, str]] = set()
    endpoint_canonicals: dict[str, str] = {}
    for item in raw_memberships:
        if not isinstance(item, dict) or set(item.keys()) != _MEMBERSHIP_RECORD_KEYS:
            raise WorkspaceTransferError('invalid_database')
        cid = item.get('collection_id')
        eid = item.get('endpoint_id')
        if not isinstance(cid, str) or cid not in collection_ids or not isinstance(eid, str):
            raise WorkspaceTransferError('invalid_database')
        canonical = _validate_canonical_endpoint(item.get('canonical'), eid)
        if eid in endpoint_canonicals and endpoint_canonicals[eid] != canonical:
            raise WorkspaceTransferError('invalid_database')
        endpoint_canonicals[eid] = canonical
        if len(endpoint_canonicals) > MAX_ENDPOINTS:
            raise WorkspaceTransferError('too_large')
        pair = (cid, eid)
        if pair in seen_pairs:
            raise WorkspaceTransferError('invalid_database')
        seen_pairs.add(pair)
        origin = item.get('origin')
        if origin not in db.COLLECTION_ORIGINS:
            raise WorkspaceTransferError('invalid_database')
        added_at = item.get('added_at')
        if added_at is not None and not _is_finite_number(added_at):
            raise WorkspaceTransferError('invalid_database')
        memberships.append({
            'collection_id': cid,
            'endpoint_id': eid,
            'canonical': canonical,
            'origin': origin,
            'added_at': float(added_at) if added_at is not None else None,
        })

    return {
        'schema_version': db.SCHEMA_VERSION,
        'collections': collections,
        'memberships': memberships,
    }


def _endpoint_parts(canonical: str) -> tuple[str, str, int, int | None]:
    parsed = urlsplit(canonical)
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or '').lower()
    port = parsed.port
    if not scheme or not host or port is None:
        raise WorkspaceTransferError('invalid_database')
    ip_version = None
    try:
        ip_version = ipaddress.ip_address(host).version
    except ValueError:
        pass
    return scheme, host, int(port), ip_version


def database_bytes(database_payload: dict) -> bytes:
    """Build only in memory. Never open a destination pathname as a writable database."""
    with closing(sqlite3.connect(':memory:', isolation_level=None)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA foreign_keys = ON')
        conn.execute('PRAGMA trusted_schema = OFF')
        conn.execute('PRAGMA temp_store = MEMORY')
        context = db._MigrationContext(now=time.time(), app_version=PRODUCT_VERSION)
        for migration in db.MIGRATIONS:
            migration.apply(conn, context)
            conn.execute('INSERT INTO schema_migrations(version, applied_at, app_version) VALUES (?,?,?)',
                         (migration.version, context.now, PRODUCT_VERSION))
            conn.execute(f'PRAGMA user_version={migration.version}')
        conn.execute('BEGIN IMMEDIATE')
        try:
            # Replace default rows with the exact exported collections (preserving IDs,
            # names, archived status, created_at, and revision).
            conn.execute('DELETE FROM collections')
            conn.executemany(
                'INSERT INTO collections(id, name, kind, created_at, archived_at, revision) VALUES (?,?,?,?,?,?)',
                [
                    (
                        item['id'],
                        item['name'],
                        item['kind'],
                        item['created_at'],
                        item['archived_at'],
                        item['revision'],
                    )
                    for item in database_payload['collections']
                ],
            )
            seen_endpoints: set[str] = set()
            endpoint_rows = []
            membership_rows = []
            for item in database_payload['memberships']:
                eid = item['endpoint_id']
                if eid not in seen_endpoints:
                    seen_endpoints.add(eid)
                    scheme, host, port, ip_version = _endpoint_parts(item['canonical'])
                    endpoint_rows.append((eid, item['canonical'], host, port, scheme, ip_version))
                membership_rows.append((item['collection_id'], eid, item['added_at'], item['origin']))
            conn.executemany(
                'INSERT INTO endpoints(id, canonical, host, port, scheme, ip_version) VALUES (?,?,?,?,?,?)',
                endpoint_rows,
            )
            conn.executemany(
                'INSERT INTO membership(collection_id, endpoint_id, added_at, origin) VALUES (?,?,?,?)',
                membership_rows,
            )
            conn.execute('COMMIT')
        except BaseException:
            if conn.in_transaction:
                conn.execute('ROLLBACK')
            raise

        if db.assert_current(conn) != db.SCHEMA_VERSION:
            raise WorkspaceTransferError('invalid_database')
        if conn.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            raise WorkspaceTransferError('corrupt_database')
        if conn.execute('PRAGMA foreign_key_check').fetchone() is not None:
            raise WorkspaceTransferError('corrupt_database')
        if backup_guard.database_contains_credentials(conn):
            raise WorkspaceTransferError('credentials_detected')

        return conn.serialize()


def validate_opaque_vault(raw: bytes) -> dict:
    """Validate an encrypted personal.pwv header/size without decrypting it."""
    min_size = len(file_vault.MAGIC) + file_vault.SALT + file_vault.NONCE + 16
    if not isinstance(raw, (bytes, bytearray)) or not min_size < len(raw) <= MAX_VAULT_BYTES:
        raise WorkspaceTransferError('invalid_vault')
    if not bytes(raw).startswith(file_vault.MAGIC):
        raise WorkspaceTransferError('invalid_vault')
    return {
        'filename': file_vault.FILENAME,
        'bytes': len(raw),
        'sha256': hashlib.sha256(raw).hexdigest(),
    }


def classify_excluded_entry(name: str, *, is_dir: bool = False) -> dict:
    """Return a structured, secret-safe description of an excluded source directory entry."""
    if name in _EXCLUDED_ENTRY_REASONS:
        return {'entry': name + ('/' if is_dir else ''), 'reason': _EXCLUDED_ENTRY_REASONS[name]}
    if name.endswith('.lock'):
        return {'entry': '<other>', 'reason': 'lock_file_excluded'}
    if name.endswith(('.bak', '.manifest.json')):
        return {'entry': '<other>', 'reason': 'backups_and_exports_excluded'}
    return {'entry': '<other>', 'reason': 'unknown_entry_excluded'}


def _validate_metadata_entries(items, *, allowed_keys: set[str], error_code: str) -> list[dict]:
    if not isinstance(items, list) or len(items) > 1024:
        raise WorkspaceTransferError(error_code)
    out = []
    for item in items:
        if not isinstance(item, dict) or not set(item.keys()) <= allowed_keys:
            raise WorkspaceTransferError(error_code)
        out.append(dict(item))
    return out


def check_cross_references(settings: dict | None, views_payload: dict | None, database_payload: dict | None) -> list[dict]:
    """Warn when settings or saved views reference a collection absent or archived in the database."""
    warnings: list[dict] = []
    by_id = {item['id']: item for item in database_payload['collections']} if database_payload else {}

    def missing_or_archived(cid: str) -> bool:
        col = by_id.get(cid)
        return col is None or col['archived_at'] is not None

    if settings and settings.get('collection'):
        if missing_or_archived(settings['collection']):
            warnings.append({
                'code': 'dangling_collection_reference',
                'field': 'settings.collection',
                'detail': 'Default collection in settings is missing or archived in the database.',
            })
    if views_payload:
        for view in views_payload['views']:
            cid = view['query'].get('collection', '')
            if cid and missing_or_archived(cid):
                warnings.append({
                    'code': 'dangling_collection_reference',
                    'field': 'views.query.collection',
                    'detail': 'A saved view references a collection that is missing or archived in the database.',
                })
                break
    return warnings


def validate_manifest(manifest, *, vault_bytes: bytes) -> dict:
    """Validate an unpacked manifest and cross-check the accompanying opaque personal.pwv bytes."""
    if not isinstance(manifest, dict) or set(manifest.keys()) != _MANIFEST_KEYS:
        raise WorkspaceTransferError('invalid_format')
    if manifest.get('kind') != MANIFEST_KIND or type(manifest.get('format_version')) is not int:
        raise WorkspaceTransferError('invalid_format')
    if manifest['format_version'] != FORMAT_VERSION:
        raise WorkspaceTransferError('invalid_format')
    if type(manifest.get('has_denylist_file')) is not bool:
        raise WorkspaceTransferError('invalid_format')

    settings = validate_settings_payload(manifest['settings'])
    if manifest['has_denylist_file'] and settings is None:
        raise WorkspaceTransferError('invalid_settings')
    views = validate_views_payload(manifest['views'])
    database = validate_database_payload(manifest['database'])

    vault_meta = manifest['personal_vault']
    if vault_meta is None:
        if vault_bytes:
            raise WorkspaceTransferError('invalid_vault')
        validated_vault = None
    else:
        if not isinstance(vault_meta, dict) or set(vault_meta.keys()) != _VAULT_RECORD_KEYS:
            raise WorkspaceTransferError('invalid_vault')
        if vault_meta.get('filename') != file_vault.FILENAME:
            raise WorkspaceTransferError('invalid_vault')
        expected_meta = validate_opaque_vault(vault_bytes)
        if (type(vault_meta.get('bytes')) is not int
                or vault_meta['bytes'] != expected_meta['bytes']
                or not isinstance(vault_meta.get('sha256'), str)
                or not SHA256_RE.fullmatch(vault_meta['sha256'])
                or vault_meta['sha256'] != expected_meta['sha256']):
            raise WorkspaceTransferError('invalid_vault')
        validated_vault = expected_meta

    if settings is None and views is None and database is None and validated_vault is None:
        raise WorkspaceTransferError('empty_workspace')

    omitted_fields = _validate_metadata_entries(
        manifest['omitted_fields'],
        allowed_keys={'field', 'reason', 'detail', 'count'},
        error_code='invalid_format',
    )
    excluded_files = _validate_metadata_entries(
        manifest['excluded_files'],
        allowed_keys={'entry', 'reason'},
        error_code='invalid_format',
    )
    excluded_tables = _validate_metadata_entries(
        manifest['excluded_database_tables'],
        allowed_keys={'table', 'rows', 'reason'},
        error_code='invalid_format',
    )
    warnings = _validate_metadata_entries(
        manifest['warnings'],
        allowed_keys={'code', 'field', 'detail'},
        error_code='invalid_format',
    )

    check_no_credentials(manifest)
    return {
        'kind': MANIFEST_KIND,
        'format_version': FORMAT_VERSION,
        'settings': settings,
        'has_denylist_file': manifest['has_denylist_file'],
        'views': views,
        'database': database,
        'personal_vault': validated_vault,
        'omitted_fields': omitted_fields,
        'excluded_files': excluded_files,
        'excluded_database_tables': excluded_tables,
        'warnings': warnings,
    }


def summarize_manifest(manifest: dict) -> dict:
    """Produce a secret-free summary report from a validated manifest."""
    settings = manifest['settings']
    views_doc = manifest['views']
    database = manifest['database']
    vault_meta = manifest['personal_vault']

    denylist_lines = len(settings['denylist'].splitlines()) if settings and settings['denylist'] else 0
    # Even authenticated input may have been produced on another computer.
    # Only public field names, known reason codes and counts may enter stdout.
    views_count = len(views_doc['views']) if views_doc else 0
    collections = database['collections'] if database else []
    memberships = database['memberships'] if database else []
    known = {
        *EXCLUDED_TABLE_REASONS, *EXCLUDED_TABLE_REASONS.values(),
        *_EXCLUDED_ENTRY_REASONS, *_EXCLUDED_ENTRY_REASONS.values(),
        *(name + '/' for name in _EXCLUDED_ENTRY_REASONS),
        'automatic_watch_disabled', 'settings.watch', 'database.unreferenced_endpoints',
        'database.endpoints_enrichment', 'unreferenced_endpoints_excluded',
        'network_and_geo_enrichment_excluded', 'lock_file_excluded', 'unknown_entry_excluded',
        'non_portable_table_excluded', 'view_uses_local_annotation_filter', 'views',
        'duplicate_collection_name', 'database.collections', 'dangling_collection_reference',
        'settings.collection', 'views.query.collection', 'denylist_sidecar_differs', 'denylist.txt',
    }

    def summary(key):
        result = []
        for record in manifest[key]:
            safe = {}
            for name, value in record.items():
                if name in ('count', 'rows') and type(value) is int and 0 <= value <= MAX_DB_BYTES:
                    safe[name] = value
                elif name != 'detail':
                    safe[name] = value if isinstance(value, str) and value in known else '<other>'
            result.append(safe)
        return result

    return {
        'format_version': manifest['format_version'],
        'settings_present': settings is not None,
        'has_denylist_file': manifest['has_denylist_file'],
        'denylist_lines': denylist_lines,
        'views_count': views_count,
        'views': {'total': views_count},
        'database_present': database is not None,
        'collections_count': len(collections),
        'collections': {'archived': sum(c['archived_at'] is not None for c in collections)},
        'endpoints_count': len({item['endpoint_id'] for item in memberships}),
        'memberships_count': len(memberships),
        'personal_vault': (
            {'present': True, 'bytes': vault_meta['bytes'], 'sha256': vault_meta['sha256']}
            if vault_meta is not None else {'present': False}
        ),
        'omitted_fields': summary('omitted_fields'),
        'excluded_files': summary('excluded_files'),
        'excluded_database_tables': summary('excluded_database_tables'),
        'warnings': summary('warnings'),
    }

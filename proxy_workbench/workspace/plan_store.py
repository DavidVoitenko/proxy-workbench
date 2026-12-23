"""Private staged creation, read-back verification, and atomic publish for workspace plans.

This module never modifies, migrates, or overwrites an existing user data
directory. A new workspace is built completely inside a private sibling staging
directory (``0o700``), written through the application's standard writers
(``source_management.write_settings``, ``db.migrate``, ``profile_gallery.install``,
``pools.PoolStore``, ``scheduler.SqliteScheduleStore``, and
``group_plan._create_group``), verified by read-back, and published with an
atomic no-replace directory rename.
"""
from __future__ import annotations

from contextlib import closing, contextmanager, suppress
import ctypes
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat
import sys
from typing import Any

from proxy_workbench.base.storage import backup_guard, db
from proxy_workbench.gateway import group_plan, group_ports
from proxy_workbench.web import app as gui
from proxy_workbench.gateway.rotation import pools
from proxy_workbench.integrations.gallery import profiles as profile_gallery
from proxy_workbench.proxies.checks import profiles
from proxy_workbench.base import route_policy
from proxy_workbench.proxies.jobs import schedule as scheduler
from proxy_workbench.proxies.sources import catalog as source_catalog, management as source_management

STATE_FILENAME = 'workspace-plan.state.json'
STATE_SCHEMA = 1
GROUP_PORTS_FILENAME = group_ports.CONFIG
MANAGED_FILES_BASE = ('gui-settings.json', db.DB_FILENAME, STATE_FILENAME)
_DB_SIDECARS = (f'{db.DB_FILENAME}-wal', f'{db.DB_FILENAME}-shm')


class WorkspaceStoreError(ValueError):
    """Storage, path, verification, or conflict refusal without echoing sensitive values."""

    def __init__(self, code: str, *, section: str | None = None, details: dict[str, Any] | None = None):
        self.code = code
        self.section = section
        self.details = dict(details or {})
        super().__init__(code)

    def payload(self) -> dict[str, Any]:
        out: dict[str, Any] = {'error': self.code}
        if self.section is not None:
            out['section'] = self.section
        if self.details:
            out.update(self.details)
        return out


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def canonical_sha256(value: Any) -> str:
    return hashlib.sha256(_canonical_json(value).encode('utf-8')).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0)
    with os.fdopen(os.open(path, flags), 'rb') as handle:
        for chunk in iter(lambda: handle.read(65536), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _real_directory(info: os.stat_result) -> bool:
    return stat.S_ISDIR(info.st_mode) and not (
        getattr(info, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0)
    )


def _is_private_parent(info: os.stat_result) -> bool:
    if os.name == 'nt':
        return True
    if info.st_mode & stat.S_ISVTX:
        return True
    return info.st_uid == os.geteuid() and not (info.st_mode & 0o022)


def _is_private_dir(info: os.stat_result) -> bool:
    if os.name == 'nt':
        return True
    return info.st_uid == os.geteuid() and not (info.st_mode & 0o022)


def resolve_target_dir(raw_path: Any) -> Path:
    """Validate and resolve a new target data directory path without following symlinks."""
    if isinstance(raw_path, Path):
        text = os.fspath(raw_path)
    elif isinstance(raw_path, str):
        text = raw_path
    else:
        raise WorkspaceStoreError('invalid_data_path')
    if not text or '\x00' in text or not text.isprintable():
        raise WorkspaceStoreError('invalid_data_path')
    if text.startswith(('//', '\\\\')) or '://' in text:
        raise WorkspaceStoreError('invalid_data_path')
    path = Path(text)
    if '..' in path.parts:
        raise WorkspaceStoreError('invalid_data_path')
    path = path.absolute()
    if sys.platform == 'darwin' and path.parts[1:2] in (('tmp',), ('var',)):
        path = Path('/private', *path.parts[1:])
    if str(path).startswith(('//', '\\\\')) or not path.name:
        raise WorkspaceStoreError('invalid_data_path')
    for ancestor in reversed(path.parents):
        try:
            info = ancestor.lstat()
        except FileNotFoundError:
            continue
        except OSError:
            raise WorkspaceStoreError('invalid_data_path') from None
        if not _real_directory(info):
            raise WorkspaceStoreError('invalid_data_path')
    try:
        parent_info = path.parent.lstat()
    except OSError:
        raise WorkspaceStoreError('invalid_data_path') from None
    if not _real_directory(parent_info):
        raise WorkspaceStoreError('invalid_data_path')
    if not _is_private_parent(parent_info):
        raise WorkspaceStoreError('data_not_private')
    return path


@contextmanager
def _open_directory_fd(path: Path, parent_fd: int | None = None):
    if os.name == 'nt':
        yield None
        return
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    descriptor = os.open(path, flags, dir_fd=parent_fd)
    try:
        yield descriptor
    finally:
        os.close(descriptor)


def _publish_dir_noreplace(parent_fd: int | None, source_name: str, target_name: str, parent: Path) -> None:
    """Atomically publish a staged directory without replacing an existing target."""
    if os.name == 'nt':
        try:
            os.rename(parent / source_name, parent / target_name)
        except FileExistsError:
            raise WorkspaceStoreError('target_conflict') from None
        return
    if sys.platform == 'darwin':
        operation, exclusive = 'renameatx_np', 4  # RENAME_EXCL
    elif sys.platform.startswith('linux'):
        operation, exclusive = 'renameat2', 1  # RENAME_NOREPLACE
    else:
        raise WorkspaceStoreError('unsupported_platform')
    rename = getattr(ctypes.CDLL(None, use_errno=True), operation, None)
    if rename is None:
        raise WorkspaceStoreError('unsupported_platform')
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    if rename(parent_fd, os.fsencode(source_name), parent_fd, os.fsencode(target_name), exclusive):
        err = ctypes.get_errno()
        if err in (getattr(os, 'EEXIST', 17), getattr(os, 'ENOTEMPTY', 66), 17, 66):
            raise WorkspaceStoreError('target_conflict') from None
        raise OSError(err, os.strerror(err))
    with suppress(OSError):
        os.fsync(parent_fd)


def _write_private_json(directory_fd: int | None, directory: Path, filename: str, payload: Any) -> None:
    raw = (json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + '\n').encode('utf-8')
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0)
    target = filename if directory_fd is not None else directory / filename
    fd = os.open(target, flags, 0o600, dir_fd=directory_fd)
    with os.fdopen(fd, 'wb') as stream:
        if stream.write(raw) != len(raw):
            raise OSError('incomplete write')
        stream.flush()
        os.fsync(stream.fileno())


def _secure_regular_file(path: Path) -> None:
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise WorkspaceStoreError('verification_failed')
    if os.name != 'nt':
        flags = os.O_RDONLY | os.O_NONBLOCK | getattr(os, 'O_NOFOLLOW', 0)
        fd = os.open(path, flags)
        try:
            opened = os.fstat(fd)
            if not os.path.samestat(info, opened) or opened.st_nlink != 1:
                raise WorkspaceStoreError('verification_failed')
            os.fchmod(fd, 0o600)
            os.fsync(fd)
        finally:
            os.close(fd)


def _build_expected_settings(plan_model: Any, source_catalog_doc: dict[str, Any]) -> dict[str, Any]:
    sources_cfg = plan_model.sources
    settings = gui.defaults()
    settings['use_sources'] = bool(sources_cfg['use_sources'])
    settings['source_selection'] = {
        'schema_version': 1,
        'catalog_revision': source_catalog_doc['revision'],
        'selected_ids': list(sources_cfg['selected_ids']),
        'download_disabled_ids': list(sources_cfg['disabled_ids']),
        'sets': list(sources_cfg['sets']),
        'specs': {},
        'custom_sources': [],
    }
    migrated = source_catalog.migrate_settings(settings, source_catalog_doc, upgrade_defaults=False)
    return gui.validate(migrated)


def _profile_comparable(document: dict[str, Any]) -> dict[str, Any]:
    head = document['revisions'][-1]
    return {
        'name': document['name'],
        'digest': document['digest'],
        'revision_digest': head['digest'],
        'config': head['config'],
    }


def _verify_sources(
    folder: Path,
    plan_model: Any,
    source_catalog_doc: dict[str, Any],
) -> dict[str, Any]:
    settings_path = folder / 'gui-settings.json'
    try:
        if settings_path.is_symlink() or not settings_path.is_file():
            raise WorkspaceStoreError('verification_failed', section='sources')
        raw_doc = json.loads(settings_path.read_text(encoding='utf-8'), object_pairs_hook=route_policy.unique_fields)
    except (OSError, UnicodeError, ValueError):
        raise WorkspaceStoreError('verification_failed', section='sources') from None
    if backup_guard.contains_credential(raw_doc):
        raise WorkspaceStoreError('verification_failed', section='sources')
    loaded = source_management.read_settings(folder, persist_migration=False)
    if loaded is None:
        raise WorkspaceStoreError('verification_failed', section='sources')
    expected = _build_expected_settings(plan_model, source_catalog_doc)
    if loaded != expected:
        raise WorkspaceStoreError('verification_failed', section='sources')
    sel = loaded['source_selection']
    if sel.get('custom_sources') or sel.get('specs'):
        raise WorkspaceStoreError('verification_failed', section='sources')
    return {
        'use_sources': loaded['use_sources'],
        'catalog_revision': sel['catalog_revision'],
        'selected_ids': list(sel['selected_ids']),
        'disabled_ids': list(sel['download_disabled_ids']),
        'sources_count': len(loaded['sources']),
    }


def _connect_immutable_ro(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(
        f'{db_path.absolute().as_uri()}?mode=ro&immutable=1',
        uri=True,
        isolation_level=None,
    )
    try:
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA trusted_schema=OFF')
        conn.execute('PRAGMA query_only=ON')
        conn.create_function('endpoint_id', 1, db.endpoint_id, deterministic=True)
        conn.execute('SELECT count(*) FROM sqlite_master').fetchone()
        conn.execute('PRAGMA foreign_keys=ON')
    except sqlite3.Error:
        conn.close()
        raise
    return conn


def _verify_database(
    folder: Path,
    plan_model: Any,
    expected_profile_refs: dict[str, dict[str, Any]] | None = None,
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    db_path = folder / db.DB_FILENAME
    if db_path.is_symlink() or not db_path.is_file():
        raise WorkspaceStoreError('verification_failed', section='database')
    for sidecar in _DB_SIDECARS:
        if (folder / sidecar).exists():
            raise WorkspaceStoreError('verification_failed', section='database')
    try:
        conn = _connect_immutable_ro(db_path)
    except (db.DbError, sqlite3.Error, OSError):
        raise WorkspaceStoreError('verification_failed', section='database') from None
    try:
        if backup_guard.database_contains_credentials(conn):
            raise WorkspaceStoreError('verification_failed', section='database')
        user_version, app_id = db.read_header(conn)
        if app_id != db.APPLICATION_ID or user_version != db.SCHEMA_VERSION:
            raise WorkspaceStoreError('verification_failed', section='database')
        db.assert_current(conn)
        profiles.verify_schema(conn)

        # 1. Verify profiles
        pstore = profiles.ProfileStore(conn, verify=False)
        installed_profiles = pstore.list(include_archived=True)
        if len(installed_profiles) != len(plan_model.profiles):
            raise WorkspaceStoreError('verification_failed', section='profiles')
        by_name = {rec.name: rec for rec in installed_profiles}
        if len(by_name) != len(installed_profiles):
            raise WorkspaceStoreError('verification_failed', section='profiles')
        logical_by_row: dict[tuple[str, int], str] = {}
        resolved_refs: dict[str, dict[str, Any]] = {}
        canonical_profiles: list[dict[str, Any]] = []
        for item in plan_model.profiles:
            rec = by_name.get(item.entry.name)
            if rec is None or rec.archived:
                raise WorkspaceStoreError('verification_failed', section='profiles')
            if rec.digest != item.entry.digest or rec.spec.as_dict() != item.entry.spec.as_dict():
                raise WorkspaceStoreError('verification_failed', section='profiles')
            # A fresh install starts at revision 1. An offline upgrade can
            # legitimately advance it; pin that revision to the receipt below.
            if rec.is_default != item.is_default or (expected_profile_refs is None and rec.revision != 1):
                raise WorkspaceStoreError('verification_failed', section='profiles')
            if expected_profile_refs is not None:
                expected_ref = expected_profile_refs.get(item.logical_id)
                if (not isinstance(expected_ref, dict)
                        or rec.profile_id != expected_ref.get('profile_id')
                        or type(expected_ref.get('profile_revision')) is not int
                        or rec.revision != expected_ref.get('profile_revision')):
                    raise WorkspaceStoreError('verification_failed', section='profiles')
            exported = profiles.export_profile(pstore, rec.profile_id, at=0.0)
            expected_doc = profile_gallery.to_import_document(item.entry)
            if _profile_comparable(exported) != _profile_comparable(expected_doc):
                raise WorkspaceStoreError('verification_failed', section='profiles')
            logical_by_row[(rec.profile_id, rec.revision)] = item.logical_id
            resolved_refs[item.logical_id] = {
                'profile_id': rec.profile_id,
                'profile_revision': rec.revision,
                'name': rec.name,
                'digest': rec.digest,
            }
            canonical_profiles.append({
                'id': item.logical_id,
                'name': rec.name,
                'digest': rec.digest,
                'is_default': rec.is_default,
            })

        # 2. Verify pools
        pool_store = pools.PoolStore(conn)
        pool_store.require_schema()
        installed_pools = pool_store.list()
        if len(installed_pools) != len(plan_model.pools):
            raise WorkspaceStoreError('verification_failed', section='pools')
        pools_by_id = {spec.id: spec for spec in installed_pools}
        canonical_pools: list[dict[str, Any]] = []
        for expected_pool in plan_model.pools:
            spec = pools_by_id.get(expected_pool.id)
            if spec is None:
                raise WorkspaceStoreError('verification_failed', section='pools')
            if (spec.collection_id != expected_pool.collection_id
                    or logical_by_row.get((spec.profile_id, spec.profile_revision)) != expected_pool.profile
                    or spec.desired != expected_pool.desired
                    or spec.minimum != expected_pool.minimum
                    or spec.reserve != expected_pool.reserve
                    or spec.policy.to_dict() != expected_pool.policy_dict
                    or spec.state != pools.STATE_EMPTY):
                raise WorkspaceStoreError('verification_failed', section='pools')
            if pool_store.members(spec.id):
                raise WorkspaceStoreError('verification_failed', section='pools')
            canonical_pools.append({
                'id': spec.id,
                'collection_id': spec.collection_id,
                'profile': expected_pool.profile,
                'desired': spec.desired,
                'minimum': spec.minimum,
                'reserve': spec.reserve,
                'policy': spec.policy.to_dict(),
            })

        # 3. Verify schedules (must all be disabled, zero runs)
        sched_store = scheduler.SqliteScheduleStore(conn)
        installed_scheds = sched_store.load_specs()
        if len(installed_scheds) != len(plan_model.schedules):
            raise WorkspaceStoreError('verification_failed', section='schedules')
        scheds_by_id = {spec.id: spec for spec in installed_scheds}
        canonical_schedules: list[dict[str, Any]] = []
        for expected_sched in plan_model.schedules:
            spec = scheds_by_id.get(expected_sched.id)
            if spec is None or spec.enabled is not False:
                raise WorkspaceStoreError('verification_failed', section='schedules')
            if spec.to_dict() != expected_sched.spec.to_dict():
                raise WorkspaceStoreError('verification_failed', section='schedules')
            if sched_store.recent_runs(spec.id, limit=1):
                raise WorkspaceStoreError('verification_failed', section='schedules')
            canonical_schedules.append(spec.to_dict())

        # Ensure runtime tables have no accidental runs/members
        member_count = conn.execute('SELECT COUNT(*) FROM pool_member').fetchone()[0]
        run_count = conn.execute('SELECT COUNT(*) FROM schedule_run').fetchone()[0]
        queued = conn.execute('SELECT 1 FROM job LIMIT 1').fetchone()
        active = conn.execute('SELECT 1 FROM schedules WHERE enabled IS NOT 0 OR next_run_at IS NOT NULL LIMIT 1').fetchone()
        if member_count != 0 or run_count != 0 or queued or active:
            raise WorkspaceStoreError('verification_failed', section='database')
    except WorkspaceStoreError:
        raise
    except (db.DbError, profiles.ProfileError, pools.PoolError, scheduler.ScheduleError,
            sqlite3.Error, ValueError, KeyError):
        raise WorkspaceStoreError('verification_failed', section='database') from None
    finally:
        conn.close()

    return {
        'profiles': canonical_profiles,
        'pools': canonical_pools,
        'schedules': canonical_schedules,
    }, resolved_refs


def _verify_groups(folder: Path, plan_model: Any) -> list[dict[str, Any]]:
    gp_path = folder / GROUP_PORTS_FILENAME
    if not plan_model.groups:
        if gp_path.exists():
            raise WorkspaceStoreError('verification_failed', section='groups')
        return []
    if gp_path.is_symlink() or not gp_path.is_file():
        raise WorkspaceStoreError('verification_failed', section='groups')
    try:
        raw_doc = json.loads(gp_path.read_text(encoding='utf-8'), object_pairs_hook=route_policy.unique_fields)
    except (OSError, UnicodeError, ValueError):
        raise WorkspaceStoreError('verification_failed', section='groups') from None
    if not isinstance(raw_doc, dict) or raw_doc.get('schema') != 1 or raw_doc.get('reserved') != []:
        raise WorkspaceStoreError('verification_failed', section='groups')
    if backup_guard.contains_credential(raw_doc):
        raise WorkspaceStoreError('verification_failed', section='groups')
    manager = group_ports.GroupPorts(folder)
    try:
        if manager._damaged or manager._listeners or manager._held:
            raise WorkspaceStoreError('verification_failed', section='groups')
        if len(manager._groups) != len(plan_model.groups):
            raise WorkspaceStoreError('verification_failed', section='groups')
        canonical_groups: list[dict[str, Any]] = []
        for expected_group in plan_model.groups:
            actual = manager._groups.get(expected_group['id'])
            if actual != expected_group:
                raise WorkspaceStoreError('verification_failed', section='groups')
            canonical_groups.append(actual)
        return canonical_groups
    except WorkspaceStoreError:
        raise
    except (group_ports.GroupPortError, OSError, ValueError, KeyError):
        raise WorkspaceStoreError('verification_failed', section='groups') from None
    finally:
        manager.close()


def _verify_all_sections(
    folder: Path,
    plan_model: Any,
    source_catalog_doc: dict[str, Any],
    *,
    expected_profile_refs: dict[str, dict[str, Any]] | None = None,
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    sources_snapshot = _verify_sources(folder, plan_model, source_catalog_doc)
    db_snapshot, resolved_refs = _verify_database(folder, plan_model, expected_profile_refs=expected_profile_refs)
    groups_snapshot = _verify_groups(folder, plan_model)
    canonical_state = {
        'schema': STATE_SCHEMA,
        'sources': sources_snapshot,
        'profiles': db_snapshot['profiles'],
        'pools': db_snapshot['pools'],
        'schedules': db_snapshot['schedules'],
        'groups': groups_snapshot,
    }
    return canonical_state, resolved_refs


def _expected_managed_files(plan_model: Any) -> set[str]:
    names = set(MANAGED_FILES_BASE)
    if plan_model.groups:
        names.add(GROUP_PORTS_FILENAME)
    return names


def stage_and_publish(
    target: Path,
    plan_model: Any,
    *,
    source_catalog_doc: dict[str, Any],
    service_catalog_obj: Any,
    expected_parent: tuple[int, int] | None = None,
) -> dict[str, Any]:
    """Build a verified installation in a private sibling directory and publish it atomically."""
    parent = target.parent
    before_parent = parent.lstat()
    if expected_parent is not None and (
        expected_parent != (before_parent.st_dev, before_parent.st_ino) or not _is_private_dir(before_parent)
    ):
        raise WorkspaceStoreError('target_conflict')
    if not _real_directory(before_parent) or not _is_private_parent(before_parent):
        raise WorkspaceStoreError('data_not_private')

    with _open_directory_fd(parent) as parent_fd:
        if parent_fd is not None and not os.path.samestat(before_parent, os.fstat(parent_fd)):
            raise WorkspaceStoreError('invalid_data_path')
        destination = target if parent_fd is None else target.name
        try:
            os.stat(destination, dir_fd=parent_fd, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise WorkspaceStoreError('target_conflict')

        stage_name = '.pwb-ws-' + os.urandom(16).hex()
        stage_arg = parent / stage_name if parent_fd is None else stage_name
        stage_path = parent / stage_name
        os.mkdir(stage_arg, 0o700, dir_fd=parent_fd)
        made_stat = os.stat(stage_arg, dir_fd=parent_fd, follow_symlinks=False)

        try:
            if not _real_directory(made_stat):
                raise WorkspaceStoreError('storage_failed')

            # 1. Sources -> gui-settings.json via standard source_management.write_settings
            settings = _build_expected_settings(plan_model, source_catalog_doc)
            source_management.write_settings(stage_path, settings)
            lock_file = stage_path / 'gui-settings.lock'
            if lock_file.exists() and not lock_file.is_symlink():
                lock_file.unlink()

            # 2. Profiles, pools, disabled schedules -> proxies.sqlite3 via standard stores
            db.migrate(stage_path)
            profile_refs: dict[str, profiles.ProfileRef] = {}
            conn = db.connect(stage_path)
            try:
                conn.execute('PRAGMA foreign_keys = ON')
                pstore = profiles.ProfileStore(conn, verify=True)
                for item in plan_model.profiles:
                    ref = profile_gallery.install(
                        pstore, item.entry, on_conflict='fail', catalog=service_catalog_obj
                    )
                    profile_refs[item.logical_id] = ref
                    if item.is_default:
                        pstore.set_default(ref.profile_id)

                pool_store = pools.PoolStore(conn)
                pool_store.require_schema()
                for pool in plan_model.pools:
                    ref = profile_refs[pool.profile]
                    pool_store.create(
                        pool.id,
                        collection_id=pool.collection_id,
                        profile_id=ref.profile_id,
                        profile_revision=ref.revision,
                        desired=pool.desired,
                        minimum=pool.minimum,
                        reserve=pool.reserve,
                        policy=pool.policy_dict,
                    )

                sched_store = scheduler.SqliteScheduleStore(conn)
                for sched in plan_model.schedules:
                    if sched.spec.enabled is not False:
                        raise WorkspaceStoreError('activation_forbidden', section='schedules')
                    sched_store.save_spec(sched.spec)

                conn.execute('PRAGMA wal_checkpoint(TRUNCATE)')
            finally:
                conn.close()

            # 3. Stopped groups -> group-ports.json via group_plan._create_group + GroupPorts
            if plan_model.groups:
                manager = group_ports.GroupPorts(stage_path)
                try:
                    for group_candidate in plan_model.groups:
                        group_plan._create_group(manager, group_candidate)
                finally:
                    manager.close()

            # 4. Full read-back verification before writing receipt & publishing
            canonical_state, resolved_refs = _verify_all_sections(
                stage_path, plan_model, source_catalog_doc
            )
            canonical_state_sha256 = canonical_sha256(canonical_state)

            data_files = [name for name in ('gui-settings.json', db.DB_FILENAME, GROUP_PORTS_FILENAME)
                          if name != GROUP_PORTS_FILENAME or plan_model.groups]
            for name in data_files:
                _secure_regular_file(stage_path / name)

            file_hashes = {name: _sha256_file(stage_path / name) for name in sorted(data_files)}
            receipt = {
                'schema': STATE_SCHEMA,
                **({'account_plans': plan_model.normalized_doc['account_plans']}
                   if 'account_plans' in plan_model.normalized_doc else {}),
                'normalized_sha256': plan_model.normalized_sha256,
                'source_sha256': plan_model.source_sha256,
                'catalog_revision': source_catalog_doc['revision'],
                'catalog_sha256': plan_model.catalog_sha256,
                'service_catalog_sha256': plan_model.service_catalog_sha256,
                'profile_refs': resolved_refs,
                'files': file_hashes,
                'canonical_state_sha256': canonical_state_sha256,
            }
            with _open_directory_fd(stage_arg, parent_fd) as stage_fd:
                _write_private_json(stage_fd, stage_path, STATE_FILENAME, receipt)
                if stage_fd is not None:
                    with suppress(OSError):
                        os.fsync(stage_fd)

            # Run the same check as the next 'plan' before committing. Once
            # renamed, the workspace belongs to the user and may already be open.
            if _read_receipt(stage_path) != receipt:
                raise WorkspaceStoreError('verification_failed')
            inspection = inspect_existing(
                stage_path, plan_model, source_catalog_doc=source_catalog_doc,
                service_catalog_obj=service_catalog_obj,
            )
            if inspection['status'] != 'noop':
                raise WorkspaceStoreError('verification_failed', details={'conflicts': inspection['conflicts']})

            if not os.path.samestat(before_parent, parent.lstat()) or not os.path.samestat(
                made_stat, os.stat(stage_arg, dir_fd=parent_fd, follow_symlinks=False)
            ):
                raise WorkspaceStoreError('storage_failed')

            _publish_dir_noreplace(parent_fd, stage_name, target.name, parent)
        except BaseException:
            # Safe bounded cleanup of our own staging directory only; never recursive rmtree.
            with suppress(OSError):
                current_stage = os.stat(stage_arg, dir_fd=parent_fd, follow_symlinks=False)
                if (os.path.samestat(made_stat, current_stage)
                        and os.path.samestat(before_parent, parent.lstat())
                        and os.path.samestat(made_stat, stage_path.lstat())):
                    for candidate in (
                        'gui-settings.json',
                        'gui-settings.json.tmp',
                        'gui-settings.lock',
                        db.DB_FILENAME,
                        *_DB_SIDECARS,
                        f'{db.DB_FILENAME}-journal',
                        GROUP_PORTS_FILENAME,
                        STATE_FILENAME,
                    ):
                        item_path = stage_path / candidate
                        with suppress(OSError):
                            if not item_path.is_symlink() and item_path.is_file():
                                item_path.unlink()
                    os.rmdir(stage_arg, dir_fd=parent_fd)
            raise

    return {
        'data': str(target),
        'files': {name: file_hashes[name] for name in sorted(file_hashes)},
        'state_file': STATE_FILENAME,
        'canonical_state_sha256': canonical_state_sha256,
        'profile_refs': resolved_refs,
    }


def _read_receipt(target: Path) -> dict[str, Any] | None:
    receipt_path = target / STATE_FILENAME
    try:
        info = receipt_path.lstat()
    except OSError:
        return None
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or os.name != 'nt' and (info.st_uid != os.geteuid() or info.st_mode & 0o077)):
        return None
    if info.st_size > 256 * 1024:
        return None
    try:
        flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0)
        with os.fdopen(os.open(receipt_path, flags), 'rb') as handle:
            raw = handle.read(256 * 1024 + 1)
        if len(raw) > 256 * 1024:
            return None
        doc = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
    except (OSError, UnicodeError, ValueError, RecursionError):
        return None
    if not isinstance(doc, dict):
        return None
    required = {'schema', 'normalized_sha256', 'source_sha256', 'catalog_revision',
                'catalog_sha256', 'service_catalog_sha256', 'profile_refs', 'files', 'canonical_state_sha256'}
    if 'account_plans' in doc:
        from . import accounts as workspace_accounts
        try:
            workspace_accounts.validate(doc['account_plans'])
        except WorkspaceStoreError:
            return None
        required.add('account_plans')
    if (set(doc) != required or type(doc['schema']) is not int or doc['schema'] != STATE_SCHEMA
            or type(doc['catalog_revision']) is not int):
        return None
    if not isinstance(doc.get('files'), dict) or not isinstance(doc.get('profile_refs'), dict):
        return None
    return doc


def require_runtime_receipt(data: Any, model: Any) -> None:
    """Bind the API startup to the applied plan, allowing normal post-install DB changes."""
    target = resolve_target_dir(data)
    try:
        info = target.lstat()
    except OSError:
        raise WorkspaceStoreError('invalid_data_path') from None
    if not _real_directory(info) or not _is_private_dir(info):
        raise WorkspaceStoreError('data_not_private')
    receipt = _read_receipt(target)
    if (receipt is None or receipt['source_sha256'] != model.source_sha256
            or receipt['normalized_sha256'] != model.normalized_sha256):
        raise WorkspaceStoreError('runtime_plan_mismatch')


def inspect_existing(
    target: Path,
    plan_model: Any,
    *,
    source_catalog_doc: dict[str, Any],
    service_catalog_obj: Any,
) -> dict[str, Any]:
    """Strictly read-only check of an existing directory: returns status 'noop' or 'conflict'."""
    del service_catalog_obj  # catalog checked via plan_model + read-only verification
    try:
        info = target.lstat()
    except OSError:
        raise WorkspaceStoreError('invalid_data_path') from None

    if not _real_directory(info):
        return {'status': 'conflict', 'conflicts': [{'code': 'target_not_directory'}]}
    if not _is_private_dir(info):
        raise WorkspaceStoreError('data_not_private')

    receipt = _read_receipt(target)
    if receipt is None:
        return {'status': 'conflict', 'conflicts': [{'code': 'existing_directory_unmanaged'}]}

    conflicts: list[dict[str, Any]] = []
    if receipt.get('normalized_sha256') != plan_model.normalized_sha256:
        conflicts.append({'code': 'plan_mismatch'})
    if receipt.get('account_plans') != plan_model.normalized_doc.get('account_plans'):
        conflicts.append({'code': 'account_plan_mismatch', 'section': 'account_plans'})
    if receipt['source_sha256'] != plan_model.source_sha256:
        conflicts.append({'code': 'source_mismatch'})
    if (receipt['catalog_sha256'] != plan_model.catalog_sha256
            or receipt['service_catalog_sha256'] != plan_model.service_catalog_sha256):
        conflicts.append({'code': 'catalog_mismatch'})
    if receipt.get('catalog_revision') != source_catalog_doc['revision']:
        conflicts.append({'code': 'catalog_revision_mismatch'})

    expected_names = _expected_managed_files(plan_model)
    try:
        actual_names = set(os.listdir(target))
    except OSError:
        return {'status': 'conflict', 'conflicts': [{'code': 'unreadable_directory'}]}
    if actual_names != expected_names:
        extra = sorted(actual_names - expected_names)
        missing = sorted(expected_names - actual_names)
        entry: dict[str, Any] = {'code': 'unexpected_directory_contents'}
        if extra:
            entry['extra_count'] = len(extra)
        if missing:
            entry['missing'] = missing
        conflicts.append(entry)

    expected_data_files = expected_names - {STATE_FILENAME}
    receipt_files = receipt.get('files', {})
    if set(receipt_files) != expected_data_files:
        conflicts.append({'code': 'receipt_files_mismatch'})
    else:
        for name in sorted(expected_data_files):
            file_path = target / name
            try:
                finfo = file_path.lstat()
                if (not stat.S_ISREG(finfo.st_mode) or finfo.st_nlink != 1
                        or os.name != 'nt' and (finfo.st_uid != os.geteuid() or finfo.st_mode & 0o077)):
                    conflicts.append({'code': 'file_modified', 'file': name})
                    continue
                if _sha256_file(file_path) != receipt_files.get(name):
                    conflicts.append({'code': 'file_modified', 'file': name})
            except OSError:
                conflicts.append({'code': 'file_modified', 'file': name})

    if not conflicts:
        try:
            canonical_state, resolved = _verify_all_sections(
                target,
                plan_model,
                source_catalog_doc,
                expected_profile_refs=receipt.get('profile_refs'),
            )
            if canonical_sha256(canonical_state) != receipt.get('canonical_state_sha256'):
                conflicts.append({'code': 'state_drift', 'section': 'canonical_state'})
            if _canonical_json(receipt['profile_refs']) != _canonical_json(resolved):
                conflicts.append({'code': 'state_drift', 'section': 'profiles'})
        except WorkspaceStoreError as exc:
            conflicts.append({'code': 'state_drift', 'section': exc.section or 'unknown'})

    if conflicts:
        return {'status': 'conflict', 'conflicts': conflicts}

    return {
        'status': 'noop',
        'conflicts': [],
        'files': dict(receipt_files),
        'profile_refs': dict(receipt['profile_refs']),
        'canonical_state_sha256': receipt['canonical_state_sha256'],
    }

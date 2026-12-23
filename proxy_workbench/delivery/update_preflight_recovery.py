"""Private, offline recovery of the previous desktop version's data."""
from __future__ import annotations

import getpass
import hashlib
import json
import os
import re
import secrets
import sqlite3
import stat
from contextlib import ExitStack, closing

from cryptography.exceptions import InvalidTag

from proxy_workbench.base.storage import backup_guard, db
from proxy_workbench.base import local_files as corporate_bundle, file_vault
from proxy_workbench.desktop import host as desktop
from . import update_preflight as check
from proxy_workbench.workspace import records
from proxy_workbench.workspace import transfer
from .update_preflight import Refusal

_PROGRAM_VERSION = re.compile(r'[0-9]{1,9}(?:\.[0-9]{1,9}){2}(?:(?:a|b|rc)[0-9]{1,9})?')
_MAGIC = b'PWBUPDATEBACKUP\x01'
_HEADER = len(_MAGIC) + file_vault.SALT
_LIMITS = {
    'gui-settings.json': records.MAX_SETTINGS_BYTES,
    'denylist.txt': records.MAX_DENYLIST_BYTES,
    'gui-views.json': records.MAX_VIEWS_BYTES,
    db.DB_FILENAME: records.MAX_DB_BYTES,
}
_MAX_POINT = _HEADER + file_vault.NONCE + 16 + 4 + check.MAX_MANIFEST + sum(_LIMITS.values())


def _check_settings(files):
    for name, raw in files.items():
        if name == db.DB_FILENAME:
            continue
        if name == 'denylist.txt':
            try:
                doc = raw.decode('utf-8')
            except UnicodeError:
                raise Refusal('invalid_settings') from None
        else:
            doc = records.strict_json_loads(raw, limit=_LIMITS[name], error_code='invalid_settings')
            if not isinstance(doc, dict):
                raise Refusal('invalid_settings')
        records.check_no_credentials(doc)


def _read_settings(data):
    """Validate the files the stopped workspace would contribute to a recovery point."""
    files = {name: transfer._read_regular_file(data / name, limit)[0]
             for name, limit in _LIMITS.items() if name != db.DB_FILENAME and os.path.lexists(data / name)}
    _check_settings(files)
    return files


def _check_database(conn):
    conn.execute('PRAGMA trusted_schema=OFF')
    conn.execute('PRAGMA temp_store=MEMORY')
    schema, identity = db.read_header(conn)
    if (identity != db.APPLICATION_ID or not 1 <= schema <= db.SCHEMA_VERSION
            or not {'endpoints', 'results'} <= set(db.tables(conn))
            or conn.execute('PRAGMA integrity_check(1)').fetchone() != ('ok',)):
        raise Refusal('database_not_verified')
    if backup_guard.database_contains_credentials(conn):
        raise Refusal('credentials_detected')
    return schema


def _snapshot(path, expected_schema):
    info = path.lstat()
    if info.st_nlink != 1:
        raise Refusal('hardlink_refused')
    if info.st_size > records.MAX_DB_BYTES:
        raise Refusal('too_large')
    uri = path.as_uri()
    with ExitStack() as stack:
        # A writer in rollback journal mode can hold a reservation before
        # creating a journal. Do not open a stopped WAL database read/write:
        # even an idle connection could create sidecars in the source.
        with check._checked_open(path, check._stamp(path)) as stream:
            wal = stream.read(20)[18:20] == b'\x02\x02'
        if not wal:
            guard = stack.enter_context(closing(sqlite3.connect(uri + '?mode=rw', uri=True, timeout=0)))
            try:
                guard.execute('BEGIN EXCLUSIVE')
            except sqlite3.Error:
                raise Refusal('close_database_first') from None
        reader = stack.enter_context(closing(sqlite3.connect(uri + '?mode=ro&immutable=1', uri=True)))
        if _check_database(reader) != expected_schema:
            raise Refusal('database_changed')
        # Rebuild in RAM to discard deleted material. Never stage raw SQLite
        # pages or temporary plaintext snapshots on disk.
        copy = stack.enter_context(closing(sqlite3.connect(':memory:')))
        copy.execute('PRAGMA trusted_schema=OFF')
        copy.execute('PRAGMA temp_store=MEMORY')
        reader.backup(copy)
        copy.execute('VACUUM')
        if not db._matching_snapshot(reader, copy):
            raise Refusal('database_not_verified')
        raw = copy.serialize()
        if len(raw) > records.MAX_DB_BYTES:
            raise Refusal('too_large')
        return raw


def _seal(files, pointer, password, *, previous_gui=None):
    # The authenticated payload has a bounded JSON index and a fixed file
    # order. No archive member can supply a destination path.
    fields = {'previous': check.PRODUCT_VERSION, 'pointer': pointer, 'sizes': {k: len(v) for k, v in files.items()}}
    if previous_gui is not None:
        fields['previous_gui_sha256'] = previous_gui
    index = json.dumps(fields, separators=(',', ':')).encode()
    if len(index) > check.MAX_MANIFEST:
        raise Refusal('too_large')
    payload = b''.join([len(index).to_bytes(4, 'big'), index, *(files[k] for k in _LIMITS if k in files)])
    salt, nonce = secrets.token_bytes(file_vault.SALT), secrets.token_bytes(file_vault.NONCE)
    header = _MAGIC + salt
    return header + nonce + file_vault._cipher(password, salt).encrypt(nonce, payload, header)


def _missing_point(path):
    # exists() can hide access failures and follows dangling links.
    try:
        path.lstat()
    except FileNotFoundError:
        return True
    return False


def _retry_backup(marker, parent):
    """Keep every approved hint. Only a missing point permits a new backup."""
    from proxy_workbench.desktop.updates import desktop_receipt as receipt

    missing = {}
    # Bound work on untrusted local hints. Never enumerate unrelated backups.
    for _ in range(32):
        retry = receipt.retry_point(transfer._local_path(marker))
        if retry is None:
            return marker, None, missing
        suffix, digest = retry
        point = parent / f'pre-update-{check.PRODUCT_VERSION}-{suffix}.pwr'
        if not _missing_point(point):
            return marker, retry, missing
        if point in missing:
            raise Refusal('recovery_changed')
        missing[point] = (marker, retry)
        # An interruption while saving the replacement inventory must find
        # the same replacement on restart, without replacing the first hint.
        key = hashlib.sha256((marker.name + suffix + digest).encode('ascii')).hexdigest()
        marker = marker.with_name('.retry-' + key)
    raise Refusal('recovery_changed')


def _open(raw, password, publisher_key, *, rehearse=False, expected_pointer=None, running_gui=None):
    header = raw[:_HEADER]
    nonce = raw[_HEADER:_HEADER + file_vault.NONCE]
    if not header.startswith(_MAGIC) or len(nonce) != file_vault.NONCE:
        raise Refusal('invalid_recovery')
    try:
        cipher = file_vault._cipher(password, header[len(_MAGIC):])
        payload = cipher.decrypt(nonce, raw[_HEADER + file_vault.NONCE:], header)
    except InvalidTag:
        raise Refusal('wrong_passphrase_or_damaged') from None
    offset = 4 + int.from_bytes(payload[:4], 'big')
    if offset > 4 + check.MAX_MANIFEST or offset > len(payload):
        raise Refusal('invalid_recovery')
    index = records.strict_json_loads(payload[4:offset], limit=check.MAX_MANIFEST, error_code='invalid_recovery')
    required = {'previous', 'pointer', 'sizes'}
    if (not isinstance(index, dict) or set(index) not in (required, required | {'previous_gui_sha256'})
            or not isinstance(index['sizes'], dict) or not set(index['sizes']) <= _LIMITS.keys()
            or db.DB_FILENAME not in index['sizes']):
        raise Refusal('invalid_recovery')
    if expected_pointer is not None and index['pointer'] != expected_pointer:
        raise Refusal('invalid_recovery')
    # A local receipt can be edited. Check the original GUI identity inside
    # the encrypted point too. Legacy points and CLI restores have no GUI pin.
    if 'previous_gui_sha256' in index:
        previous_gui = index['previous_gui_sha256']
        if (not isinstance(previous_gui, str) or not re.fullmatch('[0-9a-f]{64}', previous_gui)
                or (running_gui is not None and previous_gui != running_gui)):
            raise Refusal('invalid_recovery')
    previous = index['previous']
    if not rehearse and previous != check.PRODUCT_VERSION:
        raise Refusal('previous_version_required')
    candidate = check._verify_pointer(index['pointer'], publisher_key, require_newer=not rehearse)
    if rehearse:
        if (not isinstance(previous, str) or not _PROGRAM_VERSION.fullmatch(previous)
                or desktop.compare_versions(candidate.version, previous) <= 0
                or check.PRODUCT_VERSION not in (previous, candidate.version)):
            raise Refusal('incompatible_rehearsal_version')
        if candidate.extra['target_data_schema'] != db.SCHEMA_VERSION:
            raise Refusal('incompatible_rehearsal_schema')
    name = check._target(candidate.version)
    if candidate.url != f'{check.PROJECT_URL}/releases/download/v{candidate.version}/{name}':
        raise Refusal('wrong_artifact_pointer')
    files = {}
    for key, limit in _LIMITS.items():
        if key in index['sizes']:
            size = index['sizes'][key]
            if type(size) is not int or not 0 <= size <= limit:
                raise Refusal('invalid_recovery')
            files[key] = payload[offset:offset + size]
            offset += size
    if offset != len(payload) or not files[db.DB_FILENAME].startswith(b'SQLite format 3\x00'):
        raise Refusal('invalid_recovery')
    _check_settings(files)
    with closing(sqlite3.connect(':memory:')) as conn:
        conn.deserialize(files[db.DB_FILENAME])
        if rehearse:
            from .update_preflight_rehearsal import require_passive_schema
            require_passive_schema(conn)
        schema = _check_database(conn)
    check._check_schema(candidate, schema)
    return files, schema, candidate.version


def _create(args, pointer, schema, check_release):
    if schema is None:
        raise Refusal('database_required')
    source = transfer._local_path(args.data)
    output = transfer._local_path(args.create_recovery)
    parent = output.parent.lstat()
    if (output.name.casefold() in transfer._RESERVED_OUTPUT_NAMES
            or output.name.rstrip(' .').casefold().endswith(('-journal', '-wal', '-shm'))
            or any(os.path.samestat(source.lstat(), p.lstat()) for p in output.parents)):
        raise Refusal('reserved_output')
    if os.path.lexists(output):
        raise Refusal('output_exists')
    with transfer._stopped_source_guard(source) as (_entries, check_source):
        def recheck():
            check_release()
            check_source()

        if os.path.lexists(source / (desktop.UPDATE_STATE_NAME + '.pending')):
            raise Refusal('pending_update')
        files = _read_settings(source)
        files[db.DB_FILENAME] = _snapshot(source / db.DB_FILENAME, schema)
        password = transfer._read_passphrase(confirm=True, use_stdin=args.passphrase_stdin)
        recheck()
        raw = _seal(files, pointer, password)
        digest = hashlib.sha256(raw).hexdigest()
        transfer._publish_file(output, raw, parent, recheck)
        if transfer._read_regular_file(output, _MAX_POINT)[0] != raw:
            raise Refusal('recovery_changed')
        recheck()
    return {'ok': True, 'code': 'recovery_created', 'backup_created': True, 'recovery_sha256': digest, 'files': sorted(files)}


def _private(info):
    return os.name == 'nt' or (info.st_uid == os.geteuid() and not info.st_mode & 0o077)


def _verify_prefix(stream, before, content):
    stream.seek(0)
    stamp = transfer._stat_stamp(before)
    expected = hashlib.sha256(memoryview(content)[:before.st_size]).digest()
    if (transfer._stat_stamp(os.fstat(stream.fileno())) != stamp
            or hashlib.file_digest(stream, 'sha256').digest() != expected
            or transfer._stat_stamp(os.fstat(stream.fileno())) != stamp):
        raise Refusal('restore_conflict')


def _resume_files(stage_fd, directory, files, recheck, *, published):
    """Only the final file in an unpublished directory can be a short write."""
    listing = set(os.listdir(directory if stage_fd is None else stage_fd))
    names = list(files) if published else list(files)[:len(listing)]
    if listing != set(names):
        raise Refusal('restore_conflict')
    checked = {}
    flags = os.O_RDONLY if published else os.O_RDWR | os.O_APPEND
    flags |= getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    for name in names:
        ref = directory / name if stage_fd is None else name
        before = os.stat(ref, dir_fd=stage_fd, follow_symlinks=False)
        content = files[name]
        if (not stat.S_ISREG(before.st_mode) or transfer._is_reparse_point(before)
                or before.st_nlink != 1 or not _private(before) or before.st_size > len(content)
                or (before.st_size != len(content) and (published or name != names[-1]))):
            raise Refusal('restore_conflict')
        with os.fdopen(os.open(ref, flags, dir_fd=stage_fd), 'rb' if published else 'r+b') as stream:
            _verify_prefix(stream, before, content)
            if before.st_size < len(content):
                # Every earlier file and the whole existing prefix matched.
                recheck()
                stream.seek(before.st_size)
                tail = memoryview(content)[before.st_size:]
                if stream.write(tail) != len(tail):
                    raise Refusal('io_error')
                stream.flush()
                before = os.fstat(stream.fileno())
                if before.st_size != len(content) or before.st_nlink != 1:
                    raise Refusal('restore_conflict')
                _verify_prefix(stream, before, content)
            if not published:
                # The previous process may have stopped just before its fsync.
                file_vault._durable_file(stream.fileno())
        checked[name] = before
    return checked


def _publish(target, files, recheck, digest, *, resume):
    """Resume only the staging directory for this exact destination and point."""
    parent = target.parent
    info = parent.lstat()
    token = hashlib.sha256(bytes.fromhex(digest) + os.fsencode(target.name)).hexdigest()
    stage = parent / ('.pwb-recovery-' + token)
    published = resume and os.path.lexists(target)
    if published:
        if os.path.lexists(stage):
            raise Refusal('target_exists')
        # A crash can happen after the exclusive rename but before the report.
        # In this case only inspect the target, even if a file is missing.
        stage = target
    with corporate_bundle._directory(parent) as fd:
        if fd is not None and not os.path.samestat(info, os.fstat(fd)):
            raise Refusal('unsafe_path')
        ref = stage if fd is None else stage.name
        if not resume:
            try:
                os.mkdir(ref, 0o700, dir_fd=fd)
            except FileExistsError:
                raise Refusal('restore_interrupted') from None
        try:
            made = os.stat(ref, dir_fd=fd, follow_symlinks=False)
        except FileNotFoundError:
            raise Refusal('restore_not_found') from None
        if not transfer._real_directory(made) or (resume and not _private(made)):
            raise Refusal('restore_conflict')
        created = {}
        try:
            with corporate_bundle._directory(ref, fd) as stage_fd:
                if stage_fd is not None and not os.path.samestat(made, os.fstat(stage_fd)):
                    raise Refusal('unsafe_path')
                if resume:
                    created = _resume_files(stage_fd, stage, files, recheck, published=published)
                    recheck()
                if not published:
                    for name, content in files.items():
                        if name not in created:
                            transfer._write_exclusive(stage_fd, stage, name, content, created)
                    if stage_fd is not None:
                        os.fsync(stage_fd)
                recheck()
                if set(os.listdir(stage if stage_fd is None else stage_fd)) != set(files):
                    raise Refusal('recovery_changed')
                for name, stamp in created.items():
                    path = stage / name if stage_fd is None else name
                    if transfer._stat_stamp(stamp) != transfer._stat_stamp(
                            os.stat(path, dir_fd=stage_fd, follow_symlinks=False)):
                        raise Refusal('recovery_changed')
            if (not os.path.samestat(info, transfer._local_path(target).parent.lstat())
                    or not os.path.samestat(made, os.stat(ref, dir_fd=fd, follow_symlinks=False))):
                raise Refusal('unsafe_path')
            if published:
                return 'target_verified'
            try:
                corporate_bundle._publish(fd, ref, target if fd is None else target.name)
            except FileExistsError:
                raise Refusal('target_exists') from None
        except BaseException:
            if not resume:
                transfer._cleanup_stage(fd, ref, stage, made, created)
            raise
    file_vault._sync_directory(parent)
    return 'resumed' if resume else 'restored'


def _compare_database(path, saved, schema):
    """Compare logical data. The recovery database was rebuilt by VACUUM."""
    from proxy_workbench.desktop.updates import desktop_database as inventory
    from .update_preflight_rehearsal import _check_contract, require_passive_schema

    try:
        info = path.lstat()
    except FileNotFoundError:
        raise Refusal('database_required') from None
    if info.st_nlink != 1:
        raise Refusal('hardlink_refused')
    if info.st_size > records.MAX_DB_BYTES:
        raise Refusal('too_large')
    uri = path.as_uri() + '?mode=ro&immutable=1'
    with check._checked_open(path, check._file_stamp(info)), closing(sqlite3.connect(uri, uri=True)) as live:
        live.execute('PRAGMA trusted_schema=OFF')
        current, identity = db.read_header(live)
        if identity != db.APPLICATION_ID or current < 1:
            raise Refusal('database_not_verified')
        # Only the reviewed, additive transitions after the last results
        # rebuild preserve these projections. Never scan an unknown version.
        unknown = dict(user_data={'status': 'unknown'}, schedules={'status': 'unknown'})
        same = current == schema
        if not same and (not schema < current <= db.SCHEMA_VERSION
                         or any(schema < v <= current for v in db.DESTRUCTIVE_MIGRATIONS)):
            return current, False, unknown

        with closing(sqlite3.connect(':memory:')) as original:
            original.deserialize(saved)
            original.execute('PRAGMA temp_store=MEMORY')
            matches = False
            try:
                require_passive_schema(live)
                _check_database(live)
                require_passive_schema(original)
                if same:
                    matches = db._matching_snapshot(live, original)
            except (Refusal, sqlite3.Error, db.DbError, ValueError):
                if same:
                    raise
                return current, False, unknown

            # Extra diagnostics cannot promote a partial comparison to an
            # exact match or replace an existing workspace_changed result.
            try:
                for conn, version in ((original, schema), (live, current)):
                    _check_contract(conn, version)
                    if conn.execute('PRAGMA foreign_key_check').fetchone() is not None:
                        raise Refusal('database_not_verified')
            except (Refusal, sqlite3.Error, db.DbError, ValueError):
                return current, matches, unknown

            def diagnostic(compare):
                try:
                    return compare(original, live)
                except (Refusal, sqlite3.Error, db.DbError, ValueError):
                    return {'status': 'unknown'}

            return current, matches, dict(user_data=diagnostic(inventory.compare_user_data),
                                          schedules=diagnostic(inventory.compare_schedules))


def _compare(data, files, schema):
    source = transfer._local_path(data)
    with transfer._stopped_source_guard(source) as (_, unchanged):
        if os.path.lexists(source / (desktop.UPDATE_STATE_NAME + '.pending')):
            raise Refusal('pending_update')
        settings = _read_settings(source)
        changed = [name for name in _LIMITS if name != db.DB_FILENAME and settings.get(name) != files.get(name)]
        current, matches, details = _compare_database(source / db.DB_FILENAME, files[db.DB_FILENAME], schema)
        if not matches:
            changed.append(db.DB_FILENAME)
        unchanged()
    return dict(ok=not changed, code='workspace_changed' if changed else 'workspace_matches_recovery',
                workspace_schema=current, changed_files=sorted(changed), **details,
                next_action='preserve_data_and_restore_separately' if changed else 'verify_installed_version_and_publisher')


def _recover(args):
    rehearse = bool(args.rehearse_recovery)
    archive = transfer._local_path(args.verify_recovery or args.restore_recovery or args.rehearse_recovery
                                   or args.compare_recovery)
    target = transfer._local_path(args.restore_to) if args.restore_to else None
    if target:
        if os.path.lexists(target) and not args.resume_restore:
            raise Refusal('target_exists')
        if any(os.path.lexists(parent / db.DB_FILENAME) for parent in target.parents):
            raise Refusal('reserved_output')
    raw, info = transfer._read_regular_file(archive, _MAX_POINT)
    digest = hashlib.sha256(raw).hexdigest()
    if (target or rehearse or args.compare_recovery) and args.confirm_sha256.lower() != digest:
        raise Refusal('pin_mismatch')
    password = transfer._read_passphrase(confirm=False, use_stdin=args.passphrase_stdin)
    files, schema, version = _open(raw, password, args.publisher_key, rehearse=rehearse)
    del raw

    def recheck():
        if transfer._stat_stamp(info) != transfer._stat_stamp(transfer._local_path(archive).lstat()):
            raise Refusal('recovery_changed')

    recheck()
    result = {'ok': True, 'code': 'recovery_restored' if target else 'recovery_verified', 'recovery_sha256': digest,
              'version': version, 'current_version': check.PRODUCT_VERSION, 'data_schema': schema, 'files': sorted(files),
              'applied': False, 'publisher_verified': True, 'package_verified': False, 'backup_created': False}
    if target:
        result['restore_status'] = _publish(target, files, recheck, digest, resume=args.resume_restore)
    if args.compare_recovery:
        result.update(_compare(args.data, files, schema))
        recheck()
    if rehearse:
        from .update_preflight_rehearsal import rehearse_open
        result.update(rehearse_open(files, schema), code='recovery_rehearsed',
                      tested_build='target' if version == check.PRODUCT_VERSION else 'previous')
        recheck()
    return result


def run(args):
    try:
        transfer._require_crypto()
        if not args.publisher_key or not records.SHA256_RE.fullmatch(args.publisher_key.lower()):
            raise Refusal('trusted_public_key_required')
        if args.create_recovery:
            transfer._local_path(args.data)
            return check._preview(args.catalog or args.manifest, args.release_dir or args.artifact, args.data,
                                  publisher_key=args.publisher_key, catalog=bool(args.catalog),
                                  create=lambda *values: _create(args, *values))
        return _recover(args)
    except Refusal as exc:
        code = str(exc)
    except records.WorkspaceTransferError as exc:
        code = exc.code
    except (getpass.GetPassWarning, EOFError, KeyboardInterrupt):
        code = 'cancelled'
    except (sqlite3.Error, db.DbError):
        code = 'database_not_verified'
    except (ValueError, RecursionError, desktop.UpdateError):
        code = 'invalid_recovery'
    except (OSError, NotImplementedError):
        code = 'io_error'
    result = {'ok': False, 'code': code, 'applied': False, 'backup_created': False}
    if args.rehearse_recovery:
        result['ready'] = False
    if args.compare_recovery:
        result['next_action'] = 'keep_apps_closed_and_review'
    return result

"""Checked upgrade, cold backup and recovery of a Windows kit. Never run a kit."""
from __future__ import annotations

from contextlib import ExitStack
import ctypes
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import zipfile
import zlib

import build_portable as kit
import windows_signing as signing
from proxy_workbench import db, desktop, portable_profile as profile, update_preflight as check
from proxy_workbench import dns_lab_windows as storage, vpn_core_windows, wireguard_port_windows as win
from proxy_workbench import workspace_plan_store as store, workspace_upgrade as workspace
from proxy_workbench.workspace_plan_store import WorkspaceStoreError as Refusal


def _platform(current, into, old, archive):
    if not vpn_core_windows.supported() or ctypes.sizeof(ctypes.c_void_p) != 8:
        raise Refusal('windows_python_313_x64_required')
    win._identity()
    win._local_paths(current, into)
    win._local_paths(old, archive)
    for path in (current, into, old, archive):
        if not vpn_core_windows._supports_acls(Path(path).anchor):
            raise Refusal('persistent_acls_required')
    if not check._windows_x64_available():
        raise Refusal('unsupported_desktop_target')


def _programs(stack, root, source, publisher):
    """Keep the original or staged program files pinned through verification."""
    pins = {}
    for name in (*kit.MEMBERS, kit.INSTALL_RECEIPT):
        path = root / name
        if name == kit.INSTALL_RECEIPT and not os.path.lexists(path):
            continue
        acl = stack.enter_context(storage._pin(path, directory=False))
        stamp = workspace._stat_stamp(path.lstat())
        digest = workspace._hash_file_checked(path, stamp, kit.MAX_MEMBER_BYTES)
        if name != kit.INSTALL_RECEIPT and digest != source['members'][name]['sha256']:
            raise Refusal('installed_kit_mismatch')
        pins[name] = (stamp, digest, acl)
    state = kit._inspect_target(root, update=True)
    if not state['marker'] or state['previous_version'] not in (None, source['version']):
        raise Refusal('installed_kit_mismatch')
    for name in kit.SUBSYSTEMS:
        path = root / name
        info = desktop.signature_of(path, platform='win32', runner=signing.sdk_runner, finder=signing.find_sdk)
        if not info.signed or info.kind != 'authenticode':
            raise Refusal('windows_signature_failed')
        signing.check_publisher(path, publisher, pins[name][1], timestamp=True)
    return pins, state['folders']


def _tree(folder, *, stopped=False):
    """Bind each regular file, empty directory and ACL to the review."""
    root, entries, stamps = workspace._scan_source_tree(folder)
    contents, security = {}, {}
    for rel, directory, size in entries:
        # Windows locks byte zero exclusively. Never copy a runtime lock into
        # the new instance or try to read it through a second handle.
        if stopped and rel in workspace._LOCK_SET:
            if directory:
                raise Refusal('unsafe_path')
            continue
        path = folder / rel
        with storage._pin(path, directory=directory) as acl:
            security[rel] = acl
            contents[rel] = None if directory else workspace._hash_file_checked(path, stamps[rel], size)
    return dict(root=workspace._stat_stamp(root), entries=entries, stamps=stamps,
                contents=contents, security=security)


def _copy(source, stage, trees):
    for name, tree in trees.items():
        fresh = stage / name
        fresh.mkdir(mode=0o700)
        with storage._pin(fresh):
            for rel, digest in tree['contents'].items():
                leaf = fresh / rel
                if digest is None:
                    leaf.mkdir(mode=0o700)
                    with storage._pin(leaf):
                        profile._check_folder(leaf)
                else:
                    path = source / name / rel
                    stamp = tree['stamps'][rel]
                    with storage._pin(path, directory=False), storage._pin(leaf.parent):
                        workspace._copy_checked_file(path, leaf, stamp, digest, stamp[3])
    profile._storage_probe(stage / 'data')


def _save_archive(stack, archive, stage, stamp):
    # Stream the original ZIP intact. No unpacked programs in a cold backup.
    saved = stage / archive.name
    with check._checked_open(archive, stamp) as src, saved.open('xb') as dst:
        remaining = stamp[2]
        while remaining:
            block = src.read(min(kit.READ_CHUNK, remaining))
            if not block or dst.write(block) != len(block):
                raise Refusal('verification_failed')
            remaining -= len(block)
        dst.flush()
        os.fsync(dst.fileno())
    stack.enter_context(storage._pin(saved, directory=False))
    return workspace._stat_stamp(saved.lstat())


def _backup_folders(source, archive):
    names = set()
    for path in source.iterdir():
        if path.name not in (archive.name, *kit.DATA_DIRS):
            raise Refusal('unexpected_backup_contents')
        names.add(path.name)
    if archive.name not in names:
        raise Refusal('unexpected_backup_contents')
    return sorted(names - {archive.name})


def _backup_id(release, publisher, trees):
    # Unlike the confirmation plan, the recovery ID must survive relocation.
    return store.canonical_sha256(dict(
        format='windows-kit-backup-v1', archive=release['archive'], sha256=release['sha256'],
        publisher=publisher, folders={name: tree['contents'] for name, tree in trees.items()}))


def _prepare(args):
    upgrading = args.command == 'upgrade'
    restoring = args.command == 'restore'
    current = Path(args.archive).parent if restoring else args.current
    original = args.current_kit if upgrading else args.archive
    _platform(current, args.into, original, args.archive)
    publisher = signing.thumbprint(args.publisher)
    source = workspace.resolve_source_dir(current)
    target = workspace.resolve_target_dir_for_upgrade(args.into, source)
    if os.path.lexists(target):
        raise Refusal('target_conflict')
    old, archive = map(store.resolve_target_dir, (original, args.archive))
    with ExitStack() as stack:
        paths = {source: True, target.parent: True, old: False, archive: False}
        pins = {str(p): stack.enter_context(storage._pin(p, directory=d)) for p, d in paths.items()}
        if profile._incomplete_windows_copy(source):
            raise Refusal('incomplete_installation')
        parent = target.parent.lstat()
        archives = {str(p): check._stamp(p) for p in (old, archive)}
        release = kit.inspect_archive(archive, sha256=args.sha256)
        if upgrading:
            previous = kit.inspect_archive(old, sha256=args.current_sha256)
            if (previous['format'] != 'kit' or release['format'] != 'kit'
                    or desktop.compare_versions(release['version'], previous['version']) <= 0):
                raise Refusal('newer_marked_kit_required')
        else:
            if release['format'] != 'kit':
                raise Refusal('marked_kit_required')
            previous = release
        root = workspace._stat_stamp(source.lstat())
        if restoring:
            programs, folders = {}, _backup_folders(source, archive)
        else:
            programs, folders = _programs(stack, source, previous, publisher)
        if 'data' not in folders:
            raise Refusal('invalid_profile')
        for name in folders:
            pins[name] = stack.enter_context(storage._pin(source / name))
        data = source / 'data'
        for name in workspace._LOCK_FILES:
            if os.path.lexists(data / name):
                if restoring:
                    raise Refusal('unexpected_backup_contents')
                with storage._pin(data / name, directory=False) as acl:
                    pins[name] = acl
        _, recheck = stack.enter_context(workspace._stopped_source_guard(data))
        trees = {name: _tree(source / name, stopped=name == 'data') for name in folders}
        if (trees['data']['contents'].get(desktop.PORTABLE_PROFILE_ID)
                != hashlib.sha256(profile.PROFILE_CONTENT).hexdigest()):
            raise Refusal('invalid_profile')
        report = dict(archive=str(archive), sha256=release['sha256'], version=release['version'],
                      publisher=publisher, profile_bytes=sum(
                          size for tree in trees.values() for rel, _, size in tree['entries']
                          if rel in tree['contents']))
        if upgrading:
            report.update(current=str(source), current_kit=str(old), current_sha256=previous['sha256'],
                          previous_version=previous['version'], rollback=str(source / kit.GUI_EXE))
        else:
            identity = _backup_id(release, publisher, trees)
            if restoring and args.backup_id != identity:
                raise Refusal('backup_id_mismatch')
            report.update(action=args.command, backup_id=identity, current=str(source), destination=str(target))
        if args.command == 'backup':
            report['backup_archive'] = str(target / archive.name)
        else:
            report['launch'] = str(target / kit.GUI_EXE)
        schema = check._database(data)
        if not upgrading and (schema is None or db.DB_FILENAME not in trees['data']['contents']):
            raise Refusal('profile_database_required')
        report['schema'] = schema
        plan = store.canonical_sha256(dict(action=f'portable-windows-{args.command}-v1', report=report,
                                           parent=(parent.st_dev, parent.st_ino), root=root, pins=pins,
                                           programs=programs, trees=trees, archives=archives))

        def unchanged():
            recheck()
            for path, stamp in archives.items():
                check._require_unchanged(Path(path), stamp)
            if (workspace._stat_stamp(source.lstat()) != root
                    or any(_tree(source / name, stopped=name == 'data') != tree for name, tree in trees.items())
                    or any(workspace._stat_stamp((source / name).lstat()) != pin[0] for name, pin in programs.items())):
                raise Refusal('source_changed')
            with storage._pin(target.parent) as acl:
                if (acl != pins[str(target.parent)] or not os.path.samestat(parent, target.parent.lstat())
                        or os.path.lexists(target)):
                    raise Refusal('target_conflict')

        unchanged()
        if args.confirm is None:
            return dict(report, status='preview', plan_id=plan)
        if args.confirm != plan:
            raise Refusal('stale_plan')
        with store._open_directory_fd(target.parent) as fd, tempfile.TemporaryDirectory(
                dir=target.parent, prefix=profile.UPGRADE_STAGE_PREFIX) as tmp:
            stage = Path(tmp) / 'copy'
            stage.mkdir(mode=0o700)
            with storage._pin(stage), ExitStack() as staged:
                if args.command == 'backup':
                    saved = _save_archive(staged, archive, stage, archives[str(archive)])
                    expected = {archive.name}
                else:
                    kit.install_kit(archive, stage, sha256=release['sha256'])
                    _programs(staged, stage, release, publisher)
                    expected = {*kit.MEMBERS, kit.INSTALL_RECEIPT}
                    # Preserve the refusal across a move of an interrupted
                    # stage, even if its temporary parent is left behind.
                    pending = stage / profile.INCOMPLETE_PROFILE
                    with pending.open('xb') as flag:
                        os.fsync(flag.fileno())
                        flag_stat = os.fstat(flag.fileno())
                    expected.add(pending.name)
                _copy(source, stage, trees)
                if check._database(stage / 'data') != schema:
                    raise Refusal('verification_failed')
                unchanged()
                if args.command == 'backup':
                    digest = workspace._hash_file_checked(stage / archive.name, saved, kit.MAX_KIT_BYTES)
                    if digest != release['sha256']:
                        raise Refusal('verification_failed')
                if {path.name for path in stage.iterdir()} != expected | set(trees):
                    raise Refusal('verification_failed')
                for name, tree in trees.items():
                    with storage._pin(stage / name):
                        if _tree(stage / name)['contents'] != tree['contents']:
                            raise Refusal('verification_failed')
                if args.command != 'backup':
                    if not os.path.samestat(flag_stat, pending.lstat()):
                        raise Refusal('verification_failed')
                    pending.unlink()
            store._publish_dir_noreplace(fd, str(stage.relative_to(target.parent)), target.name, target.parent)
        return dict(report, status='ready', plan_id=plan)


def main(args):
    try:
        report = _prepare(args)
    except Refusal as exc:
        error = exc.code
    except check.Refusal as exc:
        error = str(exc)
    except signing.SigningError:
        error = 'windows_signature_failed'
    except kit.PortableError:
        error = 'kit_verification_failed'
    except (OSError, sqlite3.Error, ValueError, RecursionError, ctypes.ArgumentError, zipfile.BadZipFile, zlib.error):
        error = 'portable_upgrade_failed'
    else:
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0
    print(json.dumps(dict(error=error)), file=sys.stderr)
    return 2

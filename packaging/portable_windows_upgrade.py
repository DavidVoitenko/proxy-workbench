"""Checked upgrade, cold backup and recovery of a Windows kit. Never run a kit."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
import ctypes
from ctypes import wintypes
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
from proxy_workbench.base.storage import db
from proxy_workbench.desktop import host as desktop
from proxy_workbench.desktop.updates import portable_profile as profile
from proxy_workbench.delivery import update_preflight as check
from proxy_workbench.network.dns import lab_windows as storage
from proxy_workbench.vpn.windows import core as vpn_core_windows
from proxy_workbench.vpn.wireguard import port_windows as win
from proxy_workbench.workspace import plan_store as store, upgrade as workspace
from proxy_workbench.workspace.plan_store import WorkspaceStoreError as Refusal


def _platform(current, archive, into=None, old=None):
    if not vpn_core_windows.supported() or ctypes.sizeof(ctypes.c_void_p) != 8:
        raise Refusal('windows_python_313_x64_required')
    win._identity()
    win._local_paths(current, archive)
    if into is not None:
        win._local_paths(into, old)
    for path in (current, archive, into, old):
        if path is not None and not vpn_core_windows._supports_acls(Path(path).anchor):
            raise Refusal('persistent_acls_required')
    if not check._windows_x64_available():
        raise Refusal('unsupported_desktop_target')


def _signature(path, publisher, digest):
    info = desktop.signature_of(path, platform='win32', runner=signing.sdk_runner, finder=signing.find_sdk)
    if not info.signed or info.kind != 'authenticode':
        raise Refusal('windows_signature_failed')
    signing.check_publisher(path, publisher, digest, timestamp=True)


def _pin_cli(stack, publisher):
    """Verify the already trusted console tool without opening its profile."""
    host = Path(sys.executable)
    if (sys.platform != 'win32' or not host.is_absolute() or host.name.casefold() != kit.CLI_EXE
            or any(part.casefold().startswith(profile.UPGRADE_STAGE_PREFIX) for part in host.parts)):
        raise Refusal('windows_signed_cli_required')
    _platform(host.parent, host)
    stack.enter_context(storage._pin(host.parent))
    if profile._incomplete_windows_copy(host.parent):
        raise Refusal('incomplete_installation')
    # A separate recovery CLI may be unmarked. A damaged portable copy
    # must still stop here, as it would during a normal Windows launch.
    marker = host.parent / kit.MARKER
    try:
        marker.lstat()
    except FileNotFoundError:
        pass
    else:
        stack.enter_context(storage._pin(marker, directory=False))
        kit._check_marker(profile._regular(marker, kit.MAX_TEXT_BYTES))
    stack.enter_context(storage._pin(host, directory=False))
    with kit._open_regular(host, kit.CLI_EXE) as stream:
        if kit.pe_info(stream.read(kit.PE_HEAD)) != (kit.PE_MACHINE_AMD64, kit.SUBSYSTEMS[kit.CLI_EXE]):
            raise Refusal('windows_signed_cli_required')
    stamp = workspace._stat_stamp(host.lstat())
    _signature(host, signing.thumbprint(publisher), workspace._hash_file_checked(host, stamp, kit.MAX_MEMBER_BYTES))


def _programs(stack, root, source, publisher):
    """Keep the original or staged program files pinned through verification."""
    pins = {}
    for name in (*source['members'], kit.INSTALL_RECEIPT):
        path = root / name
        # An antivirus may have taken the network component away. The profile can still move.
        if (name == kit.INSTALL_RECEIPT or kit.CORE_FILE.fullmatch(name)) and not os.path.lexists(path):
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
        _signature(root / name, publisher, pins[name][1])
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


def _profile_trees(source, folders):
    trees = {name: _tree(source / name, stopped=name == 'data') for name in folders}
    if (trees['data']['contents'].get(desktop.PORTABLE_PROFILE_ID)
            != hashlib.sha256(profile.PROFILE_CONTENT).hexdigest()):
        raise Refusal('invalid_profile')
    return trees


def _profile_bytes(trees):
    return sum(size for tree in trees.values() for rel, _, size in tree['entries']
               if rel in tree['contents'])


def _require_access(path, rights):
    """Ask the current token for access to an existing object. Never create or write."""
    kernel = ctypes.WinDLL('kernel32.dll', winmode=0x800)
    kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                                   wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel.CreateFileW.restype = wintypes.HANDLE
    # OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS | FILE_FLAG_OPEN_REPARSE_POINT.
    handle = wintypes.HANDLE(kernel.CreateFileW(str(path), rights, 7, None, 3, 0x02200000, None))
    if not handle.value or handle.value == wintypes.HANDLE(-1).value:
        raise Refusal('required_access_denied')
    if not kernel.CloseHandle(handle):
        raise Refusal('access_check_failed')


def _verify_restored(args):
    """Rebuild the v1 backup identity from the installed tree and independent ZIP."""
    _platform(args.current, args.archive)
    publisher = signing.thumbprint(args.publisher)
    source = workspace.resolve_source_dir(args.current)
    archive = store.resolve_target_dir(args.archive)
    if any(part.casefold().startswith(profile.UPGRADE_STAGE_PREFIX) for part in source.parts):
        raise Refusal('incomplete_installation')
    with ExitStack() as stack:
        pins = {}

        def pin(path, directory=True):
            pins[path, directory] = stack.enter_context(storage._pin(path, directory=directory))

        pin(source.parent)
        pin(source)
        pin(archive, False)
        root = workspace._stat_stamp(source.lstat())
        if profile._incomplete_windows_copy(source):
            raise Refusal('incomplete_installation')
        stamp = check._stamp(archive)
        release = kit.inspect_archive(archive, sha256=args.sha256)
        if release['format'] != 'kit':
            raise Refusal('marked_kit_required')
        programs, folders = _programs(stack, source, release, publisher)
        expected = kit._receipt_bytes(release, release['members'], 'installed')
        if (kit.INSTALL_RECEIPT not in programs
                or programs[kit.INSTALL_RECEIPT][1] != hashlib.sha256(expected).hexdigest()):
            raise Refusal('install_receipt_mismatch')
        for name, (_, _, acl) in programs.items():
            pins[source / name, False] = acl
        for name in kit.SUBSYSTEMS:
            _require_access(source / name, 0x20)  # FILE_EXECUTE
        if 'data' not in folders:
            raise Refusal('invalid_profile')
        # FILE_ADD_FILE | FILE_ADD_SUBDIRECTORY
        _require_access(source, 0x06)
        for name in folders:
            pin(source / name)
            _require_access(source / name, 0x06)
        data = source / 'data'
        # Recovery omits runtime locks entirely. They are outside the saved
        # identity, so even a new empty lock invalidates a pre-launch check.
        if any(path.name.casefold() in workspace._LOCK_SET for path in data.iterdir()):
            raise Refusal('unexpected_runtime_lock')
        _, recheck = stack.enter_context(workspace._stopped_source_guard(data))
        trees = _profile_trees(source, folders)
        for rel, _, _ in trees['data']['entries']:
            name = Path(rel).name.casefold()
            if rel.casefold() in workspace._LOCK_SET:
                raise Refusal('unexpected_runtime_lock')
            if (name.startswith(('.pw-store-', '.pw-write-', *workspace._PENDING_TEMP_PREFIXES))
                    or name.endswith(('.tmp', *workspace._WAL_SUFFIXES))):
                raise Refusal('pending_changes')
        identity = _backup_id(release, publisher, trees)
        if args.backup_id != identity:
            raise Refusal('backup_id_mismatch')
        if not trees['data']['contents'].get(db.DB_FILENAME):
            raise Refusal('profile_database_required')
        _require_access(data / db.DB_FILENAME, 0xC0000000)  # GENERIC_READ | GENERIC_WRITE
        schema = check._database(data)
        if schema is None:
            raise Refusal('profile_database_required')
        if any(_tree(source / name) != tree for name, tree in trees.items()):
            raise Refusal('source_changed')
        for (path, directory), acl in pins.items():
            with storage._pin(path, directory=directory) as current:
                if current != acl:
                    raise Refusal('source_changed')
        recheck()
        check._require_unchanged(archive, stamp)
        if (workspace._stat_stamp(source.lstat()) != root
                or any(workspace._stat_stamp((source / name).lstat()) != pin[0] for name, pin in programs.items())):
            raise Refusal('source_changed')
    return dict(action=args.command, status='verified', current=str(source), data=str(data),
                archive=str(archive), sha256=release['sha256'], version=release['version'],
                schema=schema, publisher=publisher, backup_id=identity, profile_bytes=_profile_bytes(trees))


def _prepare(args):
    upgrading = args.command == 'upgrade'
    restoring = args.command == 'restore'
    current = Path(args.archive).parent if restoring else args.current
    original = args.current_kit if upgrading else args.archive
    _platform(current, args.archive, args.into, original)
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
        trees = _profile_trees(source, folders)
        report = dict(archive=str(archive), sha256=release['sha256'], version=release['version'],
                      publisher=publisher, profile_bytes=_profile_bytes(trees))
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
                    expected = {*release['members'], kit.INSTALL_RECEIPT}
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


def frozen_main(argv):
    parser = argparse.ArgumentParser(
        prog=f'{kit.CLI_EXE} portable-kit', allow_abbrev=False,
        description='Recover signed Windows x64 portable kits without starting Desktop or its profile. '
                    'Use a separate trusted CLI signed by the same publisher, Windows PowerShell '
                    'and the Windows SDK x64 SignTool.',
        epilog='Stop all writers. Use absolute paths on private fixed local drives. '
               'Review each preview and repeat with --confirm PLAN_ID. Save backup_id separately. '
               'Run verify-restored before first launch, without --confirm.')
    kit.recovery_commands(parser.add_subparsers(dest='command', required=True))
    flags = [value.partition('=')[0] for value in argv if value.startswith('--')]
    if len(flags) != len(set(flags)):
        parser.error('specify each option only once')
    return main(parser.parse_args(argv))


def main(args):
    try:
        with ExitStack() as stack:
            if desktop.frozen():
                _pin_cli(stack, args.publisher)
            report = _verify_restored(args) if args.command == 'verify-restored' else _prepare(args)
    except Refusal as exc:
        error = exc.code
    except check.Refusal as exc:
        error = str(exc)
    except signing.SigningError:
        error = 'windows_signature_failed'
    except kit.PortableError:
        error = 'kit_verification_failed'
    except (OSError, sqlite3.Error, ValueError, RecursionError, ctypes.ArgumentError, zipfile.BadZipFile, zlib.error):
        error = 'restore_verification_failed' if args.command == 'verify-restored' else 'portable_upgrade_failed'
    else:
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0
    print(json.dumps(dict(error=error)), file=sys.stderr)
    return 2

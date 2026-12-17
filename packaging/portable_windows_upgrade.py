"""Checked side-by-side upgrade of a stopped Windows portable kit. Never run either kit."""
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
from proxy_workbench import desktop, portable_profile as profile, update_preflight as check
from proxy_workbench import dns_lab_windows as storage, vpn_core_windows, wireguard_port_windows as win
from proxy_workbench import workspace_plan_store as store, workspace_upgrade as workspace
from proxy_workbench.workspace_plan_store import WorkspaceStoreError as Refusal


def _platform(args):
    if not vpn_core_windows.supported() or ctypes.sizeof(ctypes.c_void_p) != 8:
        raise Refusal('windows_python_313_x64_required')
    win._identity()
    win._local_paths(args.current, args.into)
    win._local_paths(args.current_kit, args.archive)
    for path in (args.current, args.into, args.current_kit, args.archive):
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
    for name, tree in trees.items():
        with storage._pin(stage / name):
            if _tree(stage / name)['contents'] != tree['contents']:
                raise Refusal('verification_failed')


def _upgrade(args):
    _platform(args)
    publisher = signing.thumbprint(args.publisher)
    source = workspace.resolve_source_dir(args.current)
    target = workspace.resolve_target_dir_for_upgrade(args.into, source)
    if os.path.lexists(target):
        raise Refusal('target_conflict')
    old, new = map(store.resolve_target_dir, (args.current_kit, args.archive))
    with ExitStack() as stack:
        paths = {source: True, target.parent: True, old: False, new: False}
        pins = {str(p): stack.enter_context(storage._pin(p, directory=d)) for p, d in paths.items()}
        parent = target.parent.lstat()
        previous = kit.inspect_archive(old, sha256=args.current_sha256)
        release = kit.inspect_archive(new, sha256=args.sha256)
        if (previous['format'] != 'kit' or release['format'] != 'kit'
                or desktop.compare_versions(release['version'], previous['version']) <= 0):
            raise Refusal('newer_marked_kit_required')
        root = workspace._stat_stamp(source.lstat())
        programs, folders = _programs(stack, source, previous, publisher)
        if 'data' not in folders:
            raise Refusal('invalid_profile')
        for name in folders:
            pins[name] = stack.enter_context(storage._pin(source / name))
        data = source / 'data'
        for name in workspace._LOCK_FILES:
            if os.path.lexists(data / name):
                with storage._pin(data / name, directory=False) as acl:
                    pins[name] = acl
        _, recheck = stack.enter_context(workspace._stopped_source_guard(data))
        trees = {name: _tree(source / name, stopped=name == 'data') for name in folders}
        if (trees['data']['contents'].get(desktop.PORTABLE_PROFILE_ID)
                != hashlib.sha256(profile.PROFILE_CONTENT).hexdigest()):
            raise Refusal('invalid_profile')
        schema = check._database(data)
        report = dict(current=str(source), current_kit=str(old), current_sha256=previous['sha256'],
                      previous_version=previous['version'], archive=str(new), sha256=release['sha256'],
                      version=release['version'], publisher=publisher, schema=schema,
                      launch=str(target / kit.GUI_EXE), rollback=str(source / kit.GUI_EXE),
                      profile_bytes=sum(size for tree in trees.values() for rel, _, size in tree['entries']
                                        if rel in tree['contents']))
        plan = store.canonical_sha256(dict(action='portable-windows-upgrade-v1', report=report,
                                           parent=(parent.st_dev, parent.st_ino), root=root, pins=pins,
                                           programs=programs, trees=trees, archives=[check._stamp(p) for p in (old, new)]))

        def unchanged():
            recheck()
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
                dir=target.parent, prefix='.pwb-upgrade-') as tmp:
            stage = Path(tmp) / 'copy'
            stage.mkdir(mode=0o700)
            with storage._pin(stage), ExitStack() as staged:
                kit.install_kit(new, stage, sha256=release['sha256'])
                _programs(staged, stage, release, publisher)
                _copy(source, stage, trees)
                if check._database(stage / 'data') != schema:
                    raise Refusal('verification_failed')
                unchanged()
            store._publish_dir_noreplace(fd, str(stage.relative_to(target.parent)), target.name, target.parent)
        return dict(report, status='ready', plan_id=plan)


def main(args):
    try:
        report = _upgrade(args)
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

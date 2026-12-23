"""Offline AppImage upgrade into an unused folder. Never launch either image."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import stat
import struct
import tempfile

from .. import host as desktop
from . import portable_profile as profile
from proxy_workbench.delivery import update_preflight as check
from proxy_workbench.workspace import plan_store as store, upgrade as workspace
from proxy_workbench.workspace.plan_store import WorkspaceStoreError as Refusal


def _image(path, expected):
    info = path.lstat()
    stamp = check._file_stamp(info)
    if info.st_nlink != 1 or info.st_uid != os.geteuid() or info.st_mode & 0o022:
        raise Refusal('unsafe_image')
    with check._checked_open(path, stamp) as stream:
        if check._digest(stream, info.st_size) != expected:
            raise Refusal('sha256_mismatch')
        # Match the type-2 layout emitted by build_linux_appimage. The trusted
        # whole-file digest is essential: a header cannot identify a publisher.
        stream.seek(0)
        header = stream.read(64)
        if (len(header) != 64 or header[:7] != b'\x7fELF\x02\x01\x01' or header[8:11] != b'AI\x02'
                or int.from_bytes(header[16:18], 'little') not in (2, 3)):
            raise Refusal('unexpected_container')
        arch = {62: 'x86_64', 183: 'aarch64'}.get(int.from_bytes(header[18:20], 'little'))
        offset, = struct.unpack_from('<Q', header, 40)
        stride, count = struct.unpack_from('<HH', header, 58)
        end = offset + stride * count
        if not arch or stride != 64 or not count or offset < 64 or end + 96 > info.st_size:
            raise Refusal('unexpected_container')
        stream.seek(end)
        if stream.read(4) != b'hsqs':
            raise Refusal('unexpected_container')
    return stamp, arch


def _copy(path, destination, stamp, digest, mode):
    with destination.open('xb') as target:
        # The update artifact reader requires nonempty files. A cleanly
        # stopped desktop leaves zero-length lock files in its profile.
        if stamp is not None:
            with check._checked_open(path, stamp) as source:
                shutil.copyfileobj(source, target)
        target.flush()
        os.fchmod(target.fileno(), mode)
        os.fsync(target.fileno())
    if store._sha256_file(destination) != digest:
        raise Refusal('verification_failed')


def _profile_state(data, snapshot):
    marker = desktop.PORTABLE_PROFILE_ID
    files = {}
    for rel, directory, size in snapshot['entries']:
        if directory:
            continue
        path = data / rel
        stamp = snapshot['stamps'][rel]
        info = path.lstat()
        if info.st_mode & (stat.S_ISUID | stat.S_ISGID):
            raise Refusal('unsafe_path')
        digest = workspace._hash_file_checked(path, stamp, size)
        files[rel] = (check._file_stamp(info) if size else None, digest, info.st_mode & 0o700)
    if (marker not in files or
            profile._regular(data / marker, len(profile.PROFILE_CONTENT)) != profile.PROFILE_CONTENT):
        raise Refusal('invalid_profile')
    return files


def upgrade(current, image, into, current_sha256, sha256, confirm=None):
    if os.name != 'posix' or os.geteuid() == 0:
        raise Refusal('ordinary_posix_user_required')
    current = store.resolve_target_dir(current)
    image = store.resolve_target_dir(image)
    source = workspace.resolve_source_dir(current.with_name(current.name + '.profile'))
    profile._check_folder(source)
    if set(source.iterdir()) != {source / 'data'}:
        raise Refusal('unexpected_profile_contents')
    source_stamp = workspace._stat_stamp(source.lstat())
    data = workspace.resolve_source_dir(source / 'data')
    profile._check_folder(data)
    target = workspace.resolve_target_dir_for_upgrade(into, source)
    if os.path.lexists(target):
        raise Refusal('target_conflict')
    parent = target.parent.lstat()
    if not store._is_private_dir(parent):
        raise Refusal('data_not_private')
    old_stamp, arch = _image(current, current_sha256)
    new_stamp, new_arch = _image(image, sha256)
    if arch != new_arch or current_sha256 == sha256:
        raise Refusal('incompatible_or_same_image')

    with workspace._stopped_source_guard(data) as (snapshot, recheck):
        files = _profile_state(data, snapshot)
        schema = check._database(data)
        report = dict(current=str(current), current_sha256=current_sha256,
                      image=str(image), sha256=sha256, arch=arch, schema=schema,
                      launch=str(target / current.name), profile_files=len(files),
                      profile_bytes=sum(size for _, _, size in snapshot['entries']))
        plan = store.canonical_sha256(dict(action='portable-appimage-upgrade-v1', report=report,
                                           parent=(parent.st_dev, parent.st_ino), source=source_stamp,
                                           images=[old_stamp, new_stamp], root=workspace._stat_stamp(snapshot['dir_stat']),
                                           entries=snapshot['stamps'], files=files))

        def unchanged():
            recheck()
            check._require_unchanged(current, old_stamp)
            check._require_unchanged(image, new_stamp)
            if (source_stamp != workspace._stat_stamp(source.lstat())
                    or not os.path.samestat(parent, target.parent.lstat())
                    or not store._is_private_dir(target.parent.lstat())):
                raise Refusal('source_changed')

        unchanged()
        if confirm is None:
            return dict(report, status='preview', plan_id=plan)
        if confirm != plan:
            raise Refusal('stale_plan')
        with store._open_directory_fd(target.parent) as fd:
            if not os.path.samestat(parent, os.fstat(fd)):
                raise Refusal('target_conflict')
            with tempfile.TemporaryDirectory(prefix='.pwb-upgrade-', dir=target.parent) as tmp:
                stage = Path(tmp) / 'copy'
                fresh = stage / source.name / 'data'
                for folder in (stage, fresh.parent, fresh):
                    folder.mkdir(mode=0o700)
                _copy(image, stage / current.name, new_stamp, sha256, 0o700)
                for rel, directory, _ in snapshot['entries']:
                    if directory:
                        (fresh / rel).mkdir(mode=0o700)
                    else:
                        _copy(data / rel, fresh / rel, *files[rel])
                profile._storage_probe(fresh)
                if check._database(fresh) != schema:
                    raise Refusal('verification_failed')
                unchanged()
                store._publish_dir_noreplace(fd, str(stage.relative_to(target.parent)), target.name, target.parent)
        return dict(report, status='ready', plan_id=plan)

"""Fetch signed Desktop packages together or stage the verified local target without launching it."""
from __future__ import annotations

from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
import hashlib
from http.client import HTTPException, IncompleteRead
import json
import os
from pathlib import Path
import re
import ssl
import sys

from .catalog import mirrors
from proxy_workbench.base.storage import db
from proxy_workbench.desktop import host as desktop
from . import offline_kit as kit, rollout, update_preflight as check
from proxy_workbench.vpn import distribution as dist
from .pipx_update import _json, _sha
from proxy_workbench.vpn.exits import VpnError


_CATALOG = 'updates.json'
_CACHE = '.proxy-workbench-desktop-updates'
_PIN = 'updates.json.sha256'
_PART = re.compile(r'\.pwb-[0-9a-f]{64}\.(?:part|resume)')
_MAX_RESUME = 2048


def _desktop_cache():
    home = Path.home()
    if not home.is_absolute():
        raise check.Refusal('unsafe_path')
    return home / _CACHE


def _reset(output):
    try:
        output.seek(0)
        output.truncate()
    except OSError:
        raise check.Refusal('storage_error') from None


def _transfer(response, output, size, deadline, offset=0):
    if 300 <= response.status < 400:
        raise check.Refusal('download_refused')
    mismatch = 'catalog_mismatch' if size is None else 'artifact_mismatch'
    span = response.getheader('Content-Range')
    if response.status == 206:
        if not offset or span != f'bytes {offset}-{size - 1}/{size}':
            raise check.Refusal(mismatch)
    elif span is not None:
        raise check.Refusal(mismatch)
    elif response.status in (404, 408, 410, 429, 500, 502, 503, 504):
        raise VpnError('download_failed')
    elif response.status != 200:
        raise check.Refusal('download_refused')
    else:
        # A mirror may ignore Range. Validate the full response before resetting.
        offset = 0
    limit = check.MAX_MANIFEST if size is None else size - offset
    length = response.getheader('Content-Length')
    transfer = response.getheader('Transfer-Encoding', '').lower()
    if (response.getheader('Content-Encoding', 'identity').lower() != 'identity'
            or transfer not in ('', 'chunked') or transfer and length is not None):
        raise check.Refusal(mismatch)
    if length is not None:
        if size is not None and length != str(limit):
            raise check.Refusal(mismatch)
        if size is None and (not re.fullmatch('[1-9][0-9]{0,4}', length) or int(length) > limit):
            raise check.Refusal(mismatch)
    if not offset:
        _reset(output)
    count = 0
    while True:
        try:
            block = response.read(min(limit + 1 - count, desktop.READ_CHUNK))
        except IncompleteRead:
            if size is not None:
                raise VpnError('download_failed') from None
            raise check.Refusal(mismatch) from None
        dist._remaining(deadline)
        if not block:
            break
        count += len(block)
        if count > limit:
            raise check.Refusal(mismatch)
        try:
            if output.write(block) != len(block):
                raise check.Refusal('storage_error')
        except OSError:
            raise check.Refusal('storage_error') from None
    if size is not None and count < limit and (length is not None or offset):
        raise VpnError('download_failed')
    if not count or length not in (None, str(count)) or size is not None and count != limit:
        raise check.Refusal(mismatch)


@dataclass
class _InstallerPrefix:
    source: str | None = None
    tag: str | None = None

    def restore(self, path, stage, identity, stream, size, total):
        from .catalog.core import _strong

        saved = dist._destination(path)
        if saved is None:
            # Older clients and killed writers leave untrusted bytes without a validator.
            stream.seek(0, os.SEEK_END)
            return
        with dist._read(path) as (record, _):
            raw = record.read(_MAX_RESUME + 1)
        if saved != dist._destination(path):
            raise check.Refusal('changed_during_check')
        name, directory = stage._entry(path)
        os.unlink(name, dir_fd=directory)  # Never leave stale metadata while extending the file.
        if len(raw) > _MAX_RESUME or not 0 < size < total:
            raise check.Refusal('artifact_mismatch')
        try:
            doc = json.loads(raw.decode('ascii'), object_pairs_hook=dist._unique)
        except (ValueError, RecursionError):
            raise check.Refusal('artifact_mismatch') from None
        if (type(doc) is not dict or doc.keys() != {'installer', 'size', 'sha256', 'source', 'tag'}
                or doc['installer'] != identity or type(doc['size']) is not int or doc['size'] != size
                or type(doc['source']) is not str or not re.fullmatch('[0-9a-f]{64}', doc['source'])
                or doc['tag'] is not None and not _strong(doc['tag'])):
            raise check.Refusal('artifact_mismatch')
        dist._verify(stream, size, doc['sha256'], 'artifact_mismatch')
        self.source, self.tag = doc['source'], doc['tag']

    def save(self, path, stage, identity, partial, opened, output):
        from proxy_workbench.base import local_files as corporate_bundle

        output.flush()
        os.fsync(output.fileno())
        size = output.tell()
        with dist._read(partial) as (stream, info):
            if not os.path.samestat(opened, info) or info.st_size != size:
                raise check.Refusal('changed_during_check')
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        stage.check()
        if self.source is not None:
            raw = _json(dict(installer=identity, size=size, sha256=digest, source=self.source, tag=self.tag))
            parent, _ = stage.directories[stage.parent]
            corporate_bundle.publish_private_file(path, raw, expected_parent=parent)

    def transfer(self, response, output, size, until, offset, origin, validator):
        from .catalog.core import _strong

        if response.status == 200:
            tag = response.getheader('ETag')
            ranged = response.getheader('Accept-Ranges', '').lower() == 'bytes'
            self.source, self.tag = origin, tag if ranged and _strong(tag) else None
        elif response.status == 206 and validator is not None and response.getheader('ETag') != validator:
            raise check.Refusal('artifact_mismatch')
        try:
            _transfer(response, output, size, until, offset)
        finally:
            # A suffix alone cannot establish a validator for the entire prefix.
            # A mirror that supplied no bytes did not change the existing prefix.
            if response.status == 206 and output.tell() > offset:
                self.source, self.tag = origin, validator


def _download(sources, version, name, output, deadline, *, size=None, guard=None, prefix=None):
    """Retry only unavailable objects. Never change the pinned catalog on failover."""
    resource = f'/proxy-workbench/desktop/v{version}/{name}'
    for index, source in enumerate(sources):
        remaining = len(sources) - index
        until = deadline - dist._remaining(deadline) * (remaining - 1) / remaining
        origin = _sha(_json([source, resource]))
        while True:
            if guard:
                guard()
            offset = output.tell() if prefix else 0
            if offset == size:
                return  # Complete but untrusted file left by a previous process.
            validator = prefix.tag if offset and prefix.source == origin else None
            try:
                with mirrors.response(source, resource, until, offset=offset, if_range=validator) as response:
                    if prefix is None:
                        _transfer(response, output, size, until)
                    elif response.status == 416:
                        if not offset or response.getheader('Content-Range') not in (None, f'bytes */{size}'):
                            raise check.Refusal('artifact_mismatch')
                        _reset(output)
                        prefix.source = prefix.tag = None
                        continue  # One unconditional retry within this mirror's budget.
                    else:
                        prefix.transfer(response, output, size, until, offset, origin, validator)
                return
            except VpnError as exc:
                if exc.code not in ('download_failed', 'download_timeout') or remaining == 1:
                    raise
            except ssl.SSLError:
                raise check.Refusal('download_refused') from None
            except OSError:
                if remaining == 1:
                    raise VpnError('download_failed') from None
            except (HTTPException, ValueError):
                raise check.Refusal('download_refused') from None
            break


def _installer(sources, candidate, pin, artifact, stage, deadline, guard):
    """Only a signed target can select a reusable prefix. Never publish that file directly."""
    identity = hashlib.sha256(f'{pin}:{artifact.name}:{candidate.sha256}'.encode('ascii')).hexdigest()
    partial = stage.parent / f'.pwb-{identity}.part'
    name, directory = stage._entry(partial)
    previous = dist._destination(partial)
    checkpoint = partial.with_suffix('.resume')
    flags = os.O_RDWR | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    if previous is None:
        flags |= os.O_CREAT | os.O_EXCL
    opened = None
    keep = False

    def current_file():
        ref, fd = stage._entry(partial)
        current = os.stat(ref, dir_fd=fd, follow_symlinks=False)
        dist._safe(current)
        if not os.path.samestat(opened, current):
            raise check.Refusal('changed_during_check')
        return current

    def after_publish(exc_type, exc, traceback):
        # The stage's ExitStack still holds the cache directory open here.
        if exc_type is None:
            if check._file_stamp(current_file()) != verified:
                raise check.Refusal('changed_during_check')
            os.unlink(name, dir_fd=directory)

    try:
        with os.fdopen(os.open(name, flags, 0o600, dir_fd=directory), 'r+b') as output:
            info = os.fstat(output.fileno())
            dist._safe(info)
            if previous is not None and (info.st_dev, info.st_ino) != previous[:2]:
                raise check.Refusal('changed_during_check')
            opened = info
            prefix = _InstallerPrefix()
            prefix.restore(checkpoint, stage, identity, output, opened.st_size, candidate.size)
            if opened.st_size > candidate.size:
                raise check.Refusal('artifact_mismatch')
            try:
                _download(sources, candidate.version, artifact.name, output, deadline, size=candidate.size,
                          guard=guard, prefix=prefix)
            except (VpnError, KeyboardInterrupt) as exc:
                if (0 < output.tell() < candidate.size and (isinstance(exc, KeyboardInterrupt)
                        or exc.code in ('download_failed', 'download_timeout', 'download_cancelled'))):
                    prefix.save(checkpoint, stage, identity, partial, opened, output)
                    keep = True
                raise
            output.flush()
            os.fsync(output.fileno())
        stage.check()
        try:
            with dist._read(partial) as (source, info), stage.write(artifact) as target:
                if not os.path.samestat(opened, info):
                    raise check.Refusal('changed_during_check')
                dist._verify(source, candidate.size, candidate.sha256, 'artifact_mismatch', target)
        except (OSError, KeyboardInterrupt):
            # A failed second copy can be retried after freeing disk space.
            keep = True
            raise
        stage.check()
        original = check._verify_package(artifact, candidate)
        verified = check._file_stamp(info)
        # Keep the complete, separately verified input until the atomic rename.
        # A retry authenticates the catalog again and hashes this file from zero.
        stage.stack.push(after_publish)
        keep = True
        return original
    finally:
        if opened is not None:
            current_file()
            if not keep:
                os.unlink(name, dir_fd=directory)


def _interrupted_folder(folder):
    """Recognize only private scratch layouts. Never open or publish their contents."""
    dist._safe(folder.lstat(), directory=True)
    names = {path.name for path in folder.iterdir()}
    if names and names != {_CATALOG}:
        packages = names - {_CATALOG, _PIN}
        if (_CATALOG not in names or not 1 <= len(packages) <= len(check.TARGETS)
                or _PIN in names and len(packages) != 1):
            return False
        version = next(iter(packages)).removeprefix('proxy-workbench-').partition('-')[0]
        if (not check.VERSION.fullmatch(version)
                or not packages.issubset({f'proxy-workbench-{version}-{suffix}' for suffix in check.TARGETS})):
            return False
    for name in names:
        dist._safe((folder / name).lstat())
    return True


def _highest(cache, stage=None):
    highest = None
    for folder in cache.iterdir():
        if folder.name == '.lock' or folder == stage:
            continue
        if _PART.fullmatch(folder.name):
            dist._safe(folder.lstat())
            continue
        if re.fullmatch(r'\.pwb-write-[0-9a-f]{32}', folder.name):
            # An interrupted exclusive checkpoint publication can leave a private sibling.
            info = folder.lstat()
            dist._safe(info)
            if info.st_size <= _MAX_RESUME:
                continue
        if re.fullmatch(r'\.pwb-kit-[0-9a-f]{32}', folder.name) and _interrupted_folder(folder):
            continue
        saved = folder.name.removeprefix('v')
        if not folder.name.startswith('v') or not check.VERSION.fullmatch(saved):
            raise check.Refusal('invalid_cache')
        dist._safe(folder.lstat(), directory=True)
        if highest is None or desktop.compare_versions(saved, highest) > 0:
            highest = saved
    return highest


def _history(cache, public, version, stage=None):
    highest = _highest(cache, stage)
    if highest is None:
        return None
    catalog = cache / ('v' + highest) / _CATALOG
    dist._safe(catalog.lstat())
    stamp, payload = check._read_pointer(catalog)
    check._verify_catalog(payload, public, require_newer=False)
    if payload['version'] != highest:
        raise check.Refusal('invalid_cache')
    if desktop.compare_versions(version, highest) <= 0:
        raise check.Refusal('version_not_newer')
    return highest, stamp


def _artifact_name(version, pin, target=None):
    if not check.VERSION.fullmatch(version) or desktop.compare_versions(version, check.PRODUCT_VERSION) <= 0:
        raise check.Refusal('newer_stable_version_required')
    if not re.fullmatch('[a-f0-9]{64}', pin):
        raise check.Refusal('invalid_digest')
    name = check._target(version) if target is None else f'proxy-workbench-{version}-{check.FETCH_TARGETS[target]}'
    return name


def _request(version, pin, target=None):
    name = _artifact_name(version, pin, target)
    if os.name == 'nt' and sys.version_info < (3, 13):
        raise check.Refusal('private_storage_unavailable')
    return name


def _fetch(args, *, guard=None):
    sources = mirrors.sources(args.mirror)
    version, public = args.fetch_version, check._publisher_key(args.publisher_key)
    targets = args.fetch_target or (None,)
    if isinstance(targets, str):
        targets = (targets,)
    names = [_request(version, args.confirm_sha256, target) for target in targets]
    cache = dist._local(args.cache)
    if args.fetch_target and any(part.casefold() == _CACHE for part in cache.parts):
        raise check.Refusal('separate_cache_required')
    cache.mkdir(mode=0o700, exist_ok=True)
    parent = cache.lstat()
    dist._safe(parent, directory=True)
    with dist._writer(cache):
        history = _history(cache, public, version)
        with kit._staged_folder(cache / ('v' + version), parent, 'destination_exists') as (root, stage):
            deadline = dist.monotonic() + dist._DOWNLOAD_SECONDS
            catalog = root / _CATALOG
            with stage.write(catalog) as output:
                _download(sources, version, _CATALOG, output, deadline, guard=guard)
            stage.check()
            stamp, payload = check._read_pointer(catalog, expected_sha256=args.confirm_sha256)
            candidates = check._verify_catalog(payload, public, require_newer=True)
            if payload['version'] != version:
                raise check.Refusal('version_mismatch')
            # One approval covers this exact set. No installer is requested
            # until every selected pointer and schema is eligible.
            for name in names:
                if name not in candidates:
                    raise check.Refusal('target_not_in_catalog')
                check._check_schema(candidates[name], db.SCHEMA_VERSION)
            verified = {}
            for name in names:
                artifact = root / name
                verified[artifact] = _installer(sources, candidates[name], args.confirm_sha256, artifact,
                                                stage, deadline, guard)
            # Authenticate the catalog again and recheck every file before
            # publishing a single version directory for all selected hosts.
            _, final = check._read_pointer(catalog, expected_sha256=args.confirm_sha256)
            check._verify_catalog(final, public, require_newer=True)
            # Only the dedicated Desktop cache carries the independently supplied
            # digest into the UI. Publish it atomically with the checked release.
            if cache.name == _CACHE and cache == dist._local(_desktop_cache()):
                kit._write_new(root / _PIN, args.confirm_sha256.encode('ascii'), stage)
            if history != _history(cache, public, version, root):
                raise check.Refusal('changed_during_check')
            check._require_unchanged(catalog, stamp)
            for artifact, original in verified.items():
                check._require_unchanged(artifact, original)
            if guard:
                guard()
    if len(names) == 1:
        name, = names
        candidate = candidates[name]
        return dict(ok=True, code='update_fetched', version=version, artifact=name, size=candidate.size,
                    sha256=candidate.sha256, catalog_sha256=args.confirm_sha256, key_id=candidate.key_id,
                    publisher_verified=True, package_verified=True, applied=False)
    artifacts = [dict(target=target, artifact=name, size=candidates[name].size, sha256=candidates[name].sha256)
                 for target, name in zip(targets, names, strict=True)]
    return dict(ok=True, code='updates_fetched', version=version, artifacts=artifacts,
                total_size=sum(row['size'] for row in artifacts), catalog_sha256=args.confirm_sha256,
                key_id=candidates[names[0]].key_id, publisher_verified=True, package_verified=True, applied=False)


@contextmanager
def _local_copy(target, pending, recheck):
    """Link an independently verified temporary copy and track only our own new links."""
    folder = target.parent
    parent, fd = pending.directories[folder]
    stage = kit._Stage(folder, parent, fd, pending.stack)
    tmp = folder / ('.pwb-kit-' + os.urandom(16).hex()) / target.name
    try:
        stage.mkdir(tmp.parent)
        yield tmp, stage
        stamp = check._file_stamp(stage.files[tmp])
        recheck()
        stage.check()
        src, src_fd = stage._entry(tmp)
        dst, dst_fd = stage._entry(target)
        try:
            os.link(src, dst, src_dir_fd=src_fd, dst_dir_fd=dst_fd)
        except FileExistsError:
            raise check.Refusal('output_exists') from None
        pending.files[target] = stage.files[tmp]
    finally:
        stage.cleanup()
    if check._stamp(target)[:4] != stamp[:4]:  # Link count changes ctime.
        raise check.Refusal('changed_during_check')


def _publish(artifact, folder, candidate, pin, recheck, stack, *, require_origin):
    """Publish the catalog last. An interrupted copy can reuse only exact, verified files."""
    from proxy_workbench.base import local_files as corporate_bundle
    from proxy_workbench.workspace import transfer

    parent = folder.lstat()
    dist._safe(parent, directory=True)
    fd = stack.enter_context(corporate_bundle._directory(folder))
    if fd is not None and not os.path.samestat(parent, os.fstat(fd)):
        raise check.Refusal('changed_during_check')
    pending = kit._Stage(folder, parent, fd, stack)
    if require_origin:
        # A late refusal must also withdraw the installer if the catalog link fails.
        stack.callback(pending.cleanup)
    package, catalog = folder / artifact.name, folder / _CATALOG
    existing = {}
    if os.path.lexists(catalog):
        dist._safe(catalog.lstat())
        existing[catalog], _ = check._read_pointer(catalog, expected_sha256=pin)

    def unchanged():
        recheck()
        if not os.path.samestat(parent, dist._local(folder).lstat()):
            raise check.Refusal('changed_during_check')
        for path, stamp in existing.items():
            check._require_unchanged(path, stamp)

    if not os.path.lexists(package):
        with _local_copy(package, pending, unchanged) as (tmp, stage):
            with dist._read(artifact) as (stream, _), stage.write(tmp) as output:
                dist._verify(stream, candidate.size, candidate.sha256, 'artifact_mismatch', output)
            check._verify_package(tmp, candidate)
    dist._safe(package.lstat())
    existing[package] = check._verify_package(package, candidate)
    unchanged()
    if catalog not in existing:
        raw, _ = transfer._read_regular_file(artifact.parent / _CATALOG, check.MAX_MANIFEST)
        if hashlib.sha256(raw).hexdigest() != pin:
            raise check.Refusal('catalog_mismatch')
        if require_origin:
            with _local_copy(catalog, pending, unchanged) as (tmp, stage):
                kit._write_new(tmp, raw, stage)
                check._read_pointer(tmp, expected_sha256=pin)
            if fd is not None:
                os.fsync(fd)
        else:
            transfer._publish_file(catalog, raw, parent, unchanged)
        dist._safe(catalog.lstat())
        existing[catalog], _ = check._read_pointer(catalog, expected_sha256=pin)
    unchanged()
    return pending


def _trusted_paths(cache, data, *, creating=False):
    from proxy_workbench.desktop.updates import desktop as updates

    cache, data = dist._local(cache), dist._local(data)
    if cache == data or cache in data.parents or data in cache.parents:
        raise check.Refusal('unsafe_path')
    if not creating or os.path.lexists(cache):
        dist._safe(cache.lstat(), directory=True)
    info = data.lstat()
    dist._safe(info, directory=True, private=False)
    if os.name == 'posix' and (info.st_uid != os.geteuid() or info.st_mode & 0o022):
        raise check.Refusal('unsafe_permissions')
    key_path = data / updates.PUBLIC_KEY
    key_stamp, public = updates._read_key(key_path)
    if key_stamp is not None:
        _trusted_file(key_path)
    return cache, data, key_stamp, public


def _trusted_file(path):
    info = path.lstat()
    dist._safe(info, private=False)
    if os.name == 'posix' and (info.st_uid != os.geteuid() or info.st_mode & 0o022):
        raise check.Refusal('unsafe_permissions')


def _require_history(version, state_path):
    from proxy_workbench.desktop.updates import desktop as updates

    highest = updates._load(state_path, strict=True)['highest']
    if highest and desktop.compare_versions(version, highest) < 0:
        raise check.Refusal('catalog_rollback')
    rollout.require_available(state_path.parent, version)


def _desktop_plan(data):
    """Only local, independently saved values may authorize a mirror request."""
    from proxy_workbench.desktop.updates import desktop as updates

    _, data, key_stamp, public = _trusted_paths(_desktop_cache(), data, creating=True)
    path = data / 'update-mirrors.json'
    if not os.path.lexists(path):
        raise check.Refusal('mirror_plan_required')
    _trusted_file(path)
    stamp, plan = check._read_pointer(path)
    if (type(plan) is not dict or set(plan) != {'version', 'catalog_sha256', 'mirrors'}
            or type(plan['version']) is not str or type(plan['catalog_sha256']) is not str):
        raise check.Refusal('invalid_mirror_plan')
    mirrors.sources(plan['mirrors'])
    # Bind approval to the exact reviewed spelling, before bucket expansion.
    plan['mirrors'] = tuple(plan['mirrors'])
    name = _request(plan['version'], plan['catalog_sha256'])
    _require_history(plan['version'], dist._local(data / updates.STATE_NAME))
    check._require_unchanged(path, stamp)
    updates._require_key(data / updates.PUBLIC_KEY, key_stamp)
    key_id = hashlib.sha256(bytes.fromhex(public)).hexdigest()
    return dict(plan, artifact=name, key_id=key_id), public


def desktop_download(data, approved, active):
    """Preview offline or fetch the reviewed release and recheck the published cache."""
    from argparse import Namespace

    try:
        with kit._errors('file_unavailable'):
            plan, public = _desktop_plan(data)
            if approved is None:
                return plan

            def guard():
                active()
                if _desktop_plan(data)[0] != approved:
                    raise check.Refusal('changed_during_check')

            if plan != approved:
                raise check.Refusal('changed_during_check')
            active()
            args = Namespace(fetch_version=plan['version'], fetch_target=None, confirm_sha256=plan['catalog_sha256'],
                             mirror=plan['mirrors'], publisher_key=public, cache=_desktop_cache())
            fetched = _fetch(args, guard=guard)
            guard()
            result = _inspect_cache(data)
            if any(result[key] != fetched[key] for key in result):
                raise check.Refusal('changed_during_check')
            return result
    except (check.Refusal, VpnError) as exc:
        return dict(code=str(exc))
    except desktop.UpdateError:
        return dict(code='invalid_manifest')


def staged_digest(data, version):
    """Recognize the latest private Desktop mirror pin without touching any live database."""
    from proxy_workbench.desktop.updates import desktop as updates

    try:
        cache, data, _, _ = _trusted_paths(_desktop_cache(), data)
        if _highest(cache) != version:
            return None
        _require_history(version, dist._local(data / updates.STATE_NAME))
        with dist._read(cache / ('v' + version) / _PIN) as (stream, _):
            pin = stream.read(65).decode('ascii')
        name = _request(version, pin)
        folder = dist._local(data / updates.DIRECTORY)
        dist._safe(folder.lstat(), directory=True)
        dist._safe((folder / name).lstat())
        dist._safe((folder / _CATALOG).lstat())
        check._read_pointer(folder / _CATALOG, expected_sha256=pin)
        return pin
    except (OSError, ValueError, VpnError, check.Refusal, desktop.UpdateError):
        # A normal local signature check is still available without a mirror.
        return None


def _inspect_cache(data):
    """Check only files for the running host. Never inspect a live database."""
    from proxy_workbench.desktop.updates import desktop as updates

    cache, data, key_stamp, public = _trusted_paths(_desktop_cache(), data)
    with dist._writer(cache):
        version = _highest(cache)
        if not version:
            raise check.Refusal('invalid_cache')
        source = cache / ('v' + version)
        with dist._read(source / _PIN) as (stream, _):
            pin = stream.read(65).decode('ascii')
        name = _request(version, pin)
        _require_history(version, dist._local(data / updates.STATE_NAME))
        catalog = source / _CATALOG
        dist._safe(catalog.lstat())
        stamp, signed = check._read_pointer(catalog, expected_sha256=pin)
        selected, candidate = check._select_catalog(signed, public, require_newer=True)
        if selected != name or candidate.version != version:
            raise check.Refusal('version_mismatch')
        check._check_schema(candidate, db.SCHEMA_VERSION)
        folder = dist._local(data / updates.DIRECTORY)
        if os.path.lexists(folder):
            dist._safe(folder.lstat(), directory=True)
            if os.path.lexists(folder / _CATALOG):
                dist._safe((folder / _CATALOG).lstat())
                check._read_pointer(folder / _CATALOG, expected_sha256=pin)
            if os.path.lexists(folder / name):
                dist._safe((folder / name).lstat())
                check._verify_package(folder / name, candidate)
        dist._safe((source / name).lstat())
        check._verify_package(source / name, candidate)
        check._require_unchanged(catalog, stamp)
        updates._require_key(data / updates.PUBLIC_KEY, key_stamp)
        if version != _highest(cache):
            raise check.Refusal('changed_during_check')
        return dict(version=version, artifact=name, size=candidate.size, sha256=candidate.sha256,
                    catalog_sha256=pin, key_id=candidate.key_id, publisher_verified=True, package_verified=True)


def inspect_cache(data):
    try:
        with kit._errors('file_unavailable'):
            return _inspect_cache(data)
    except (check.Refusal, VpnError) as exc:
        return dict(code=str(exc))
    except desktop.UpdateError:
        return dict(code='invalid_manifest')


def _check_origin(args, artifact, candidate):
    """Run the single-file offline verifier. Keep its inputs pinned until publication."""
    from argparse import Namespace
    from . import release_proof as proof, release_provenance as origin

    tag = 'v' + candidate.version
    report = {}
    try:
        evidence = dist._local(args.proof)
        index = dist._local(args.checksums) if args.checksums else artifact.with_name(origin.INDEX)
        stamps = {path: proof.file_stamp(path) for path in (evidence, index)}
        request = Namespace(action='check', tag=tag, file=[artifact], commit=args.commit,
                            proof=evidence, proof_sha256=args.proof_sha256, checksums=index)
        pin, verified = proof.verify(request, report=report)
    except proof.InvalidProof:
        raise check.Refusal('origin_invalid_proof') from None
    except origin.VerificationError as exc:
        raise check.Refusal('origin_' + exc.code) from None
    except (OSError, ValueError, RecursionError, check.Refusal, VpnError):
        raise check.Refusal('origin_local_files') from None
    if (verified != sorted((origin.INDEX, artifact.name))
            or report['digests'][artifact.name] != candidate.sha256):
        raise check.Refusal('origin_mismatch')

    def unchanged():
        try:
            if all(proof.file_stamp(dist._local(path)) == stamp for path, stamp in stamps.items()):
                return
        except (OSError, VpnError, check.Refusal):
            pass
        raise check.Refusal('changed_during_check')

    details = dict(offline=True, repository=origin.REPOSITORY, workflow=origin.WORKFLOW,
                   tag=tag, commit=args.commit, proof_sha256=pin, verified_files=verified,
                   checksums_sha256=report['digests'][origin.INDEX])
    return details, unchanged


def _stage(args):
    from proxy_workbench.desktop.updates import desktop as updates
    from . import update_preflight_recovery as recovery
    from proxy_workbench.workspace import transfer

    version, pin = args.stage_version, args.confirm_sha256
    name = _request(version, pin)
    cache, data, key_stamp, public = _trusted_paths(args.cache, args.data)
    key_path = data / updates.PUBLIC_KEY
    if args.publisher_key is not None and args.publisher_key.lower() != public.lower():
        raise check.Refusal('publisher_key_mismatch')
    source = cache / ('v' + version)
    artifact = source / name
    folder = dist._local(data / updates.DIRECTORY)
    state_path = dist._local(data / updates.STATE_NAME)
    state_stamp = check._stamp(state_path) if os.path.lexists(state_path) else None
    _require_history(version, state_path)
    database = data / db.DB_FILENAME
    if not os.path.lexists(database):
        raise check.Refusal('database_required')
    db_stamp = check._stamp(database)
    require_origin = getattr(args, 'proof', None) is not None
    origin = guard = pending = None

    def publish(pointer, current, unchanged):
        nonlocal origin, guard, pending
        candidate = desktop.read_manifest(pointer)
        if candidate.version != version:
            raise check.Refusal('version_mismatch')
        if candidate.url.rsplit('/', 1)[-1] != name:
            raise check.Refusal('wrong_artifact_pointer')
        if current is None:
            raise check.Refusal('database_required')
        check._check_schema(candidate, db.SCHEMA_VERSION)
        if require_origin:
            origin, guard = _check_origin(args, artifact, candidate)

        def recheck():
            unchanged()
            rollout.require_available(data, version)
            if guard:
                guard()
            updates._require_key(key_path, key_stamp)
            check._require_unchanged(database, db_stamp)
            if os.path.lexists(data / (desktop.UPDATE_STATE_NAME + '.pending')):
                raise check.Refusal('pending_update')
            if state_stamp is not None:
                check._require_unchanged(state_path, state_stamp)
            elif os.path.lexists(state_path):
                raise check.Refusal('changed_during_check')
            if _highest(cache) != version:
                raise check.Refusal('changed_during_check')

        try:
            if not os.path.lexists(folder):
                # Creating updates/ changes the workspace inventory. Take a fresh guard afterwards.
                with transfer._stopped_source_guard(data) as (_, stopped):
                    recovery._read_settings(data)
                    stopped()
                    recheck()
                    folder.mkdir(mode=0o700)
            with transfer._stopped_source_guard(data) as (_, stopped):
                def ready():
                    stopped()
                    recheck()

                recovery._read_settings(data)
                ready()
                pending = _publish(artifact, folder, candidate, pin, ready, stack, require_origin=require_origin)
        except (VpnError, transfer.WorkspaceTransferError) as exc:
            raise check.Refusal(exc.code) from None
        return dict(ok=True, code='update_staged', sha256=candidate.sha256, size=candidate.size,
                    key_id=candidate.key_id, catalog_sha256=pin, next_action='verify_local_package')

    with dist._writer(cache), ExitStack() as stack:
        if _highest(cache) != version:
            raise check.Refusal('latest_cached_version_required')
        dist._safe((source / _CATALOG).lstat())
        dist._safe(artifact.lstat())
        result = check._preview(source / _CATALOG, source, data, publisher_key=public, catalog=True,
                                create=publish, expected_sha256=pin)
        if require_origin:
            result['origin_verified'] = result['ok']
            if result['ok']:
                guard()
                result['origin'] = origin
                pending.files.clear()  # Commit our links, still close every handle.
        return result


def stage_desktop(data, selection):
    """Use the same stopped-data path and the digest pinned before shutdown."""
    from argparse import Namespace

    if check._target(selection['version']) != selection['artifact']:
        raise check.Refusal('changed_during_check')
    return run(Namespace(stage_version=selection['version'], confirm_sha256=selection['catalog_sha256'],
                         cache=_desktop_cache(), data=data, publisher_key=None))


def run(args):
    try:
        with kit._errors('file_unavailable'):
            if args.stage_version is not None:
                return _stage(args)
            return _fetch(args)
    except (check.Refusal, VpnError) as exc:
        return dict(ok=False, code=str(exc), applied=False)
    except desktop.UpdateError:
        return dict(ok=False, code='invalid_manifest', applied=False)

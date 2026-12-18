"""Fetch or stage one pinned Desktop catalog and its local target without launching it."""
from __future__ import annotations

from contextlib import ExitStack
import hashlib
from http.client import HTTPException, IncompleteRead
import os
from pathlib import Path
import re
import ssl
import sys

from . import asset_catalog_mirrors as mirrors
from . import db, desktop, offline_kit as kit, update_preflight as check, vpn_distribution as dist
from .vpn_exits import VpnError


_CATALOG = 'updates.json'
_CACHE = '.proxy-workbench-desktop-updates'
_PIN = 'updates.json.sha256'
_PART = re.compile(r'\.pwb-[0-9a-f]{64}\.part')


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
    elif response.status != 200:
        raise VpnError('download_failed')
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


def _download(sources, version, name, output, deadline, *, size=None, guard=None):
    """Retry only unavailable objects. Never change the pinned catalog on failover."""
    resource = f'/proxy-workbench/desktop/v{version}/{name}'
    custom = any(item.startswith('https://') for item in sources)
    for index, source in enumerate(sources):
        if guard:
            guard()
        remaining = len(sources) - index
        until = deadline - dist._remaining(deadline) * (remaining - 1) / remaining
        offset = output.tell() if size is not None else 0
        if offset == size:
            return  # Complete but untrusted file left by a previous process.
        try:
            if custom and not source.startswith('https://'):
                # In a mixed plan, pin public addresses for the bucket hops too.
                provider, _, bucket = source.partition(':')
                request = mirrors._https(dist._BUCKET_HOSTS[provider], '/' + bucket + resource, until, offset)
            else:
                request = mirrors.response(source, resource, until, offset=offset)
            with request as response:
                _transfer(response, output, size, until, offset)
            return
        except VpnError as exc:
            if exc.code not in ('download_failed', 'download_timeout') or remaining == 1:
                raise
        except ssl.SSLError:
            raise check.Refusal('download_refused') from None
        except (OSError, HTTPException, ValueError):
            if remaining == 1:
                raise VpnError('download_failed') from None


def _installer(sources, candidate, pin, artifact, stage, deadline, guard):
    """Only a signed target can select a reusable prefix. Never publish that file directly."""
    identity = hashlib.sha256(f'{pin}:{artifact.name}:{candidate.sha256}'.encode('ascii')).hexdigest()
    partial = stage.parent / f'.pwb-{identity}.part'
    name, directory = stage._entry(partial)
    previous = dist._destination(partial)
    flags = os.O_WRONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    if previous is None:
        flags |= os.O_CREAT | os.O_EXCL
    opened = None
    keep = False
    try:
        with os.fdopen(os.open(name, flags, 0o600, dir_fd=directory), 'wb') as output:
            info = os.fstat(output.fileno())
            dist._safe(info)
            if previous is not None and (info.st_dev, info.st_ino) != previous[:2]:
                raise check.Refusal('changed_during_check')
            opened = info
            if opened.st_size > candidate.size:
                raise check.Refusal('artifact_mismatch')
            output.seek(0, os.SEEK_END)
            try:
                _download(sources, candidate.version, artifact.name, output, deadline, size=candidate.size,
                          guard=guard)
            except (VpnError, KeyboardInterrupt):
                output.flush()
                os.fsync(output.fileno())
                keep = 0 < output.tell() < candidate.size
                raise
        stage.check()
        with dist._read(partial) as (source, info), stage.write(artifact) as target:
            if not os.path.samestat(opened, info):
                raise check.Refusal('changed_during_check')
            dist._verify(source, candidate.size, candidate.sha256, 'artifact_mismatch', target)
    finally:
        if opened is not None:
            current = os.stat(name, dir_fd=directory, follow_symlinks=False)
            dist._safe(current)
            if not os.path.samestat(opened, current):
                raise check.Refusal('changed_during_check')
            if not keep:
                os.unlink(name, dir_fd=directory)


def _highest(cache, stage=None):
    highest = None
    for folder in cache.iterdir():
        if folder.name == '.lock' or folder == stage:
            continue
        if _PART.fullmatch(folder.name):
            dist._safe(folder.lstat())
            continue
        if re.fullmatch(r'\.pwb-kit-[0-9a-f]{32}', folder.name):
            # A killed worker can leave its catalog behind during the transfer.
            # Never follow links, consume that catalog or treat it as a release.
            dist._safe(folder.lstat(), directory=True)
            if {p.name for p in folder.iterdir()} == {_CATALOG}:
                dist._safe((folder / _CATALOG).lstat())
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


def _request(version, pin, target=None):
    if not check.VERSION.fullmatch(version) or desktop.compare_versions(version, check.PRODUCT_VERSION) <= 0:
        raise check.Refusal('newer_stable_version_required')
    if not re.fullmatch('[a-f0-9]{64}', pin):
        raise check.Refusal('invalid_digest')
    name = check._target(version) if target is None else f'proxy-workbench-{version}-{check.FETCH_TARGETS[target]}'
    if os.name == 'nt' and sys.version_info < (3, 13):
        raise check.Refusal('private_storage_unavailable')
    return name


def _fetch(args, *, guard=None):
    sources = mirrors.sources(args.mirror)
    version, public = args.fetch_version, args.publisher_key
    if not re.fullmatch('[a-fA-F0-9]{64}', public):
        raise check.Refusal('trusted_public_key_required')
    name = _request(version, args.confirm_sha256, args.fetch_target)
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
            if name not in candidates:
                raise check.Refusal('target_not_in_catalog')
            candidate = candidates[name]
            check._check_schema(candidate, db.SCHEMA_VERSION)
            artifact = root / name
            _installer(sources, candidate, args.confirm_sha256, artifact, stage, deadline, guard)
            stage.check()
            original = check._verify_package(artifact, candidate)
            # Authenticate the final on-disk catalog again after assembling the installer.
            _, final = check._read_pointer(catalog, expected_sha256=args.confirm_sha256)
            check._verify_catalog(final, public, require_newer=True)
            # Only the dedicated Desktop cache carries the independently supplied
            # digest into the UI. Publish it atomically with the checked release.
            if cache.name == _CACHE and cache == dist._local(_desktop_cache()):
                kit._write_new(root / _PIN, args.confirm_sha256.encode('ascii'), stage)
            if history != _history(cache, public, version, root):
                raise check.Refusal('changed_during_check')
            check._require_unchanged(catalog, stamp)
            check._require_unchanged(artifact, original)
            if guard:
                guard()
    return dict(ok=True, code='update_fetched', version=version, artifact=name, size=candidate.size,
                sha256=candidate.sha256, catalog_sha256=args.confirm_sha256, key_id=candidate.key_id,
                publisher_verified=True, package_verified=True, applied=False)


def _copy_package(source, package, parent, candidate, recheck):
    """Stream through private local storage, then link exclusively within the destination volume."""
    from . import corporate_bundle

    folder = package.parent
    with ExitStack() as stack:
        fd = stack.enter_context(corporate_bundle._directory(folder))
        if fd is not None and not os.path.samestat(parent, os.fstat(fd)):
            raise check.Refusal('changed_during_check')
        stage = kit._Stage(folder, parent, fd, stack)
        tmp = folder / ('.pwb-kit-' + os.urandom(16).hex()) / package.name
        try:
            stage.mkdir(tmp.parent)
            with dist._read(source) as (stream, _), stage.write(tmp) as output:
                dist._verify(stream, candidate.size, candidate.sha256, 'artifact_mismatch', output)
            stamp = check._verify_package(tmp, candidate)
            recheck()
            stage.check()
            src, src_fd = stage._entry(tmp)
            dst, dst_fd = stage._entry(package)
            try:
                os.link(src, dst, src_dir_fd=src_fd, dst_dir_fd=dst_fd)
            except FileExistsError:
                raise check.Refusal('output_exists') from None
        finally:
            stage.cleanup()
    if check._stamp(package)[:4] != stamp[:4]:  # Link count changes ctime.
        raise check.Refusal('changed_during_check')


def _publish(source, folder, candidate, pin, recheck):
    """Publish the catalog last. An interrupted copy can reuse only exact, verified files."""
    from . import workspace_transfer as transfer

    parent = folder.lstat()
    dist._safe(parent, directory=True)
    package, catalog = folder / check._target(candidate.version), folder / _CATALOG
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
        _copy_package(source / package.name, package, parent, candidate, unchanged)
    dist._safe(package.lstat())
    existing[package] = check._verify_package(package, candidate)
    unchanged()
    if catalog not in existing:
        raw, _ = transfer._read_regular_file(source / _CATALOG, check.MAX_MANIFEST)
        if hashlib.sha256(raw).hexdigest() != pin:
            raise check.Refusal('catalog_mismatch')
        transfer._publish_file(catalog, raw, parent, unchanged)
        dist._safe(catalog.lstat())
        existing[catalog], _ = check._read_pointer(catalog, expected_sha256=pin)
    unchanged()


def _trusted_paths(cache, data, *, creating=False):
    from . import desktop_updates as updates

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
    _trusted_file(key_path)
    return cache, data, key_stamp, public


def _trusted_file(path):
    info = path.lstat()
    dist._safe(info, private=False)
    if os.name == 'posix' and (info.st_uid != os.geteuid() or info.st_mode & 0o022):
        raise check.Refusal('unsafe_permissions')


def _require_history(version, state_path):
    from . import desktop_updates as updates

    highest = updates._load(state_path, strict=True)['highest']
    if highest and desktop.compare_versions(version, highest) < 0:
        raise check.Refusal('catalog_rollback')


def _desktop_plan(data):
    """Only local, independently saved values may authorize a mirror request."""
    from . import desktop_updates as updates

    _, data, key_stamp, public = _trusted_paths(_desktop_cache(), data, creating=True)
    path = data / 'update-mirrors.json'
    if not os.path.lexists(path):
        raise check.Refusal('mirror_plan_required')
    _trusted_file(path)
    stamp, plan = check._read_pointer(path)
    if (type(plan) is not dict or set(plan) != {'version', 'catalog_sha256', 'mirrors'}
            or type(plan['version']) is not str or type(plan['catalog_sha256']) is not str):
        raise check.Refusal('invalid_mirror_plan')
    plan['mirrors'] = mirrors.sources(plan['mirrors'])
    name = _request(plan['version'], plan['catalog_sha256'])
    _require_history(plan['version'], dist._local(data / updates.STATE_NAME))
    check._require_unchanged(path, stamp)
    check._require_unchanged(data / updates.PUBLIC_KEY, key_stamp)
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
    from . import desktop_updates as updates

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
    from . import desktop_updates as updates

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
        check._require_unchanged(data / updates.PUBLIC_KEY, key_stamp)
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


def _stage(args):
    from . import desktop_updates as updates, workspace_transfer as transfer

    version, pin = args.stage_version, args.confirm_sha256
    name = _request(version, pin)
    cache, data, key_stamp, public = _trusted_paths(args.cache, args.data)
    key_path = data / updates.PUBLIC_KEY
    if args.publisher_key is not None and args.publisher_key.lower() != public.lower():
        raise check.Refusal('publisher_key_mismatch')
    source = cache / ('v' + version)
    folder = dist._local(data / updates.DIRECTORY)
    state_path = dist._local(data / updates.STATE_NAME)
    state_stamp = check._stamp(state_path) if os.path.lexists(state_path) else None
    _require_history(version, state_path)
    database = data / db.DB_FILENAME
    if not os.path.lexists(database):
        raise check.Refusal('database_required')
    db_stamp = check._stamp(database)

    def publish(pointer, current, unchanged):
        candidate = desktop.read_manifest(pointer)
        if candidate.version != version:
            raise check.Refusal('version_mismatch')
        if current is None:
            raise check.Refusal('database_required')
        check._check_schema(candidate, db.SCHEMA_VERSION)

        def recheck():
            unchanged()
            check._require_unchanged(key_path, key_stamp)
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
                    stopped()
                    recheck()
                    folder.mkdir(mode=0o700)
            with transfer._stopped_source_guard(data) as (_, stopped):
                def ready():
                    stopped()
                    recheck()

                ready()
                _publish(source, folder, candidate, pin, ready)
        except (VpnError, transfer.WorkspaceTransferError) as exc:
            raise check.Refusal(exc.code) from None
        return dict(ok=True, code='update_staged', sha256=candidate.sha256, size=candidate.size,
                    key_id=candidate.key_id, catalog_sha256=pin, next_action='verify_local_package')

    with dist._writer(cache):
        if _highest(cache) != version:
            raise check.Refusal('latest_cached_version_required')
        dist._safe((source / _CATALOG).lstat())
        dist._safe((source / name).lstat())
        return check._preview(source / _CATALOG, source, data, publisher_key=public, catalog=True,
                              create=publish, expected_sha256=pin)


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

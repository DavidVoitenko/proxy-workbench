"""Fetch one pinned Desktop catalog and its local target without launching it."""
from __future__ import annotations

from http.client import HTTPException, IncompleteRead
import os
import re
import sys

from . import db, desktop, offline_kit as kit, update_preflight as check, vpn_distribution as dist
from .vpn_exits import VpnError


_CATALOG = 'updates.json'


def _transfer(response, output, size, deadline):
    if 300 <= response.status < 400:
        raise check.Refusal('download_refused')
    mismatch = 'catalog_mismatch' if size is None else 'artifact_mismatch'
    if response.status == 206 or response.getheader('Content-Range') is not None:
        raise check.Refusal(mismatch)
    if response.status != 200:
        raise VpnError('download_failed')
    limit = check.MAX_MANIFEST if size is None else size
    length = response.getheader('Content-Length')
    transfer = response.getheader('Transfer-Encoding', '').lower()
    if (response.getheader('Content-Encoding', 'identity').lower() != 'identity'
            or transfer not in ('', 'chunked') or transfer and length is not None):
        raise check.Refusal(mismatch)
    if length is not None:
        if size is not None and length != str(size):
            raise check.Refusal(mismatch)
        if size is None and (not re.fullmatch('[1-9][0-9]{0,4}', length) or int(length) > limit):
            raise check.Refusal(mismatch)
    count = 0
    while True:
        try:
            block = response.read(min(limit + 1 - count, desktop.READ_CHUNK))
        except IncompleteRead:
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
    if not count or length not in (None, str(count)) or size not in (None, count):
        raise check.Refusal(mismatch)


def _download(sources, version, path, stage, deadline, *, size=None):
    """Retry only unavailable objects. Never change the pinned catalog on failover."""
    with stage.write(path) as output:
        while sources:
            provider, _, bucket = sources[0].partition(':')
            resource = f'/{bucket}/proxy-workbench/desktop/v{version}/{path.name}'
            until = deadline - dist._remaining(deadline) * (len(sources) - 1) / len(sources)
            try:
                with dist._response(dist._BUCKET_HOSTS[provider], resource, until) as response:
                    _transfer(response, output, size, until)
                return
            except VpnError as exc:
                if exc.code not in ('download_failed', 'download_timeout') or len(sources) == 1:
                    raise
            except (OSError, HTTPException, ValueError):
                if len(sources) == 1:
                    raise check.Refusal('download_failed') from None
            sources.pop(0)
            output.seek(0)
            output.truncate()


def _history(cache, public, version, stage=None):
    highest = None
    for folder in cache.iterdir():
        if folder.name == '.lock' or folder == stage:
            continue
        saved = folder.name.removeprefix('v')
        if not folder.name.startswith('v') or not check.VERSION.fullmatch(saved):
            raise check.Refusal('invalid_cache')
        dist._safe(folder.lstat(), directory=True)
        if highest is None or desktop.compare_versions(saved, highest) > 0:
            highest = saved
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


def _fetch(args):
    sources = list(dist._sources(args.mirror))
    if 'github' in sources:
        raise check.Refusal('invalid_mirrors')
    version, public = args.fetch_version, args.publisher_key
    if not check.VERSION.fullmatch(version) or desktop.compare_versions(version, check.PRODUCT_VERSION) <= 0:
        raise check.Refusal('newer_stable_version_required')
    if not re.fullmatch('[a-fA-F0-9]{64}', public):
        raise check.Refusal('trusted_public_key_required')
    if not re.fullmatch('[a-f0-9]{64}', args.confirm_sha256):
        raise check.Refusal('invalid_digest')
    name = check._target(version)
    if os.name == 'nt' and sys.version_info < (3, 13):
        raise check.Refusal('private_storage_unavailable')
    cache = dist._local(args.cache)
    cache.mkdir(mode=0o700, exist_ok=True)
    parent = cache.lstat()
    dist._safe(parent, directory=True)
    with dist._writer(cache):
        history = _history(cache, public, version)
        with kit._staged_folder(cache / ('v' + version), parent, 'destination_exists') as (root, stage):
            deadline = dist.monotonic() + dist._DOWNLOAD_SECONDS
            catalog = root / _CATALOG
            _download(sources, version, catalog, stage, deadline)
            stage.check()
            stamp, payload = check._read_pointer(catalog, expected_sha256=args.confirm_sha256)
            selected, candidate = check._select_catalog(payload, public, require_newer=True)
            if candidate.version != version or selected != name:
                raise check.Refusal('version_mismatch')
            check._check_schema(candidate, db.SCHEMA_VERSION)
            artifact = root / name
            _download(sources, version, artifact, stage, deadline, size=candidate.size)
            stage.check()
            original = check._verify_package(artifact, candidate)
            if history != _history(cache, public, version, root):
                raise check.Refusal('changed_during_check')
            check._require_unchanged(catalog, stamp)
            check._require_unchanged(artifact, original)
    return dict(ok=True, code='update_fetched', version=version, artifact=name, size=candidate.size,
                sha256=candidate.sha256, catalog_sha256=args.confirm_sha256, key_id=candidate.key_id,
                publisher_verified=True, package_verified=True, applied=False)


def run(args):
    try:
        with kit._errors('file_unavailable'):
            return _fetch(args)
    except (check.Refusal, VpnError) as exc:
        return dict(ok=False, code=str(exc), applied=False)
    except desktop.UpdateError:
        return dict(ok=False, code='invalid_manifest', applied=False)

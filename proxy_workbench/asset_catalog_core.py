"""Install only the local package's current Mihomo pin from a signed release."""
from __future__ import annotations

from dataclasses import asdict
from http.client import HTTPException
import json
import os
from types import SimpleNamespace

from . import asset_catalog as catalog, asset_catalog_bundles as bundles, corporate_bundle as files
from . import offline_kit as kit, pipx_mirror, vpn_distribution as dist
from .asset_catalog_geoip import _stamp
from .pipx_update import _json, _require, _sha
from .vpn_exits import VpnError


def parse(raw):
    """Validate metadata independently of the installed package for offline review."""
    doc = json.loads(raw.decode('ascii'), object_pairs_hook=dist._unique)
    _require(type(doc) is dict and doc.keys() <= {'version', 'targets', 'previous'}, 'invalid_asset')
    for release in (doc, doc.get('previous')):
        if release is None:
            continue
        _require(type(release) is dict and (release is doc or release.keys() == {'version', 'targets'})
                 and type(release.get('version')) is str and dist._VERSION.fullmatch(release['version'])
                 and type(release.get('targets')) is dict and release['targets']
                 and release['targets'].keys() <= set(kit.PLATFORMS), 'invalid_asset')
        for target, row in release['targets'].items():
            win = target.startswith('windows-')
            archive = f"mihomo-{target}-{release['version']}." + ('zip' if win else 'gz')
            _require(type(row) is dict and row.keys() == {'archive', 'member', 'size', 'sha256',
                                                        'archive_size', 'archive_sha256'}
                     and row['archive'] == archive
                     and row['member'] == (f'mihomo-{target}.exe' if win else None)
                     and type(row['size']) is int and 0 < row['size'] <= 256 * 1024**2
                     and type(row['archive_size']) is int and 0 < row['archive_size'] <= 64 * 1024**2
                     and bundles._digest(row['sha256']) and bundles._digest(row['archive_sha256']), 'invalid_asset')
    return doc


def _request(source, until, pin, output):
    # Share Desktop's strict Range handling, including a full 200 restart.
    from . import update_preflight_mirrors as transfer

    provider, _, bucket = source.partition(':')
    path = f'/{bucket}/mihomo/{pin.version}/{pin.archive}'
    offset = output.tell()
    if offset == pin.archive_size:
        return
    try:
        options = dict(offset=offset) if offset else {}
        with dist._response(dist._BUCKET_HOSTS[provider], path, until, **options) as response:
            transfer._transfer(response, output, pin.archive_size, until, offset)
    except VpnError:
        raise
    except transfer.check.Refusal as exc:
        code = str(exc)
        raise VpnError(code if code in ('download_refused', 'storage_error') else 'archive_mismatch') from None
    except (OSError, HTTPException, ValueError):
        raise VpnError('download_failed') from None


def _check(path, pin):
    with dist._read(dist._local(path)) as (stream, info):
        _require(info.st_size == pin.archive_size, 'archive_mismatch')
        dist._unpack(dist._archive_bytes(stream, pin), pin, kit._Discard())
        return info


def _download(args, archive, pin, unchanged):
    """Retain untrusted prefixes only for this exact catalog, archive and target."""
    partial = archive.with_suffix('.part')
    parent = archive.parent.lstat()
    before = dist._destination(partial)
    flags = os.O_WRONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    if before is None:
        flags |= os.O_CREAT | os.O_EXCL
    with files._directory(archive.parent) as fd:
        if fd is not None:
            _require(os.path.samestat(parent, os.fstat(fd)), 'changed_file')
        name = partial if fd is None else partial.name
        opened = None
        keep = False
        try:
            with os.fdopen(os.open(name, flags, 0o600, dir_fd=fd), 'wb') as output:
                info = os.fstat(output.fileno())
                dist._safe(info)
                _require(before is None or before[:2] == (info.st_dev, info.st_ino), 'changed_file')
                opened = info
                if args.resume:
                    _require(info.st_size <= pin.archive_size, 'archive_mismatch')
                    output.seek(0, os.SEEK_END)
                else:
                    output.truncate(0)
                offset = output.tell()
                try:
                    args.mirrors.request(lambda source, until: _request(source, until, pin, output))
                except (VpnError, KeyboardInterrupt) as exc:
                    keep = args.resume and (isinstance(exc, KeyboardInterrupt)
                                            or exc.code in ('download_failed', 'download_timeout'))
                    raise
                finally:
                    output.flush()
                    os.fsync(output.fileno())
            _require(os.path.samestat(opened, _check(partial, pin)), 'changed_file')
            unchanged()
            _require(os.path.samestat(parent, dist._local(archive.parent).lstat()), 'changed_file')
            files._publish(fd, name, archive if fd is None else archive.name)
            opened = None
            return offset
        finally:
            if opened is not None and not keep:
                try:
                    if os.path.samestat(opened, os.stat(name, dir_fd=fd, follow_symlinks=False)):
                        os.unlink(name, dir_fd=fd)
                except FileNotFoundError:
                    pass


def _current(core):
    target = dist._target()
    pin = next(iter(dist._pins(target).values()))
    _require(core['version'] == pin.version, 'version_mismatch')
    _require(target in core['targets'], 'platform_mismatch')
    _require(dict(core['targets'][target], target=target, version=core['version']) == asdict(pin),
             'core_pin_mismatch')
    return pin


def prepare(args, core, unchanged):
    pin = _current(core)
    cache = dist._local(args.data / 'signed-core')
    if args.mirrors:
        cache.mkdir(mode=0o700, exist_ok=True)
    dist._safe(cache.lstat(), directory=True)
    identity = _sha(_json([args.confirm_sha256, pin.target, pin.archive_sha256]))
    archive = cache / (identity + '.archive')
    offset = 0
    if dist._destination(archive) is None:
        _require(args.mirrors, 'archive_unavailable')
        offset = _download(args, archive, pin, unchanged)
    else:
        _check(archive, pin)
    selection = args.data / 'vpn-core' / 'active.json'
    stamp = _stamp(selection)
    state = dist.status(args.data)
    _require(state['code'] in ('ok', 'not_installed', 'binary_mismatch'), state['code'])
    unchanged()
    _require(_current(core) == pin and stamp == _stamp(selection), 'changed_file')
    plan = _sha(_json(dict(action='install-core-v1', catalog=args.confirm_sha256, pin=asdict(pin),
                           workspace=_stamp(args.data, folder=True), selection=stamp, current=state)))
    if args.preview:
        return dict(code='core_planned', applied=False, core=asdict(pin), current=state,
                    install_sha256=plan, resume_offset=offset)
    _require(args.install_core == plan, 'install_plan_mismatch')
    status = dist.install(args.data, archive=archive)
    _require(status['ok'], status['code'])
    _require((status['platform'], status['version']) == (pin.target, pin.version), 'changed_file')
    return dict(code='core_installed', applied=True, current=status)


def update(args, *, check=None):
    _require(args.confirm_sha256 is not None, 'catalog_pin_required')
    if not args.preview:
        _require(not args.mirror and not args.resume, 'preview_required')
        _require(bundles._digest(args.install_core), 'invalid_digest')
    _require(not args.resume or args.mirror, 'invalid_mirrors')
    sources = dist._sources(args.mirror) if args.mirror else ()
    _require('github' not in sources, 'invalid_mirrors')
    args.mirrors = catalog._Mirrors(sources, args.version, before_request=check) if sources else None
    cache, key, _ = bundles._locations(args.data, allow_missing_cache=True)
    args.public_key_file = key
    args.data = cache.parent
    args.target = args.country = None
    workspace = _stamp(args.data, folder=True)
    public = pipx_mirror._key(cache, key)
    root = dist._local(cache / f'v{args.version}')
    if args.mirrors and not root.exists():
        fetch = SimpleNamespace(command='fetch', preview=False, cache=cache, mirror=args.mirror,
                                public_key_file=key, version=args.version, confirm_sha256=args.confirm_sha256)
        catalog._fetch(fetch, required=('mihomo',), resume=args.resume, mirrors=args.mirrors)

    def guard():
        if check is not None:
            check()
        _require(workspace == _stamp(args.data, folder=True) and _stamp(key), 'changed_file')
        for folder in (cache, root):
            dist._safe(dist._local(folder).lstat(), directory=True)
        catalog._history(cache, public, args.version, allow_current=True)

    guard()
    with dist._writer(cache):
        return catalog._verify(root, public, args, guard=guard)

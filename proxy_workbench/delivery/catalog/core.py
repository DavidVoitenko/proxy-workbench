"""Install only the local package's current Mihomo pin from a signed release."""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace
import hashlib
from http.client import HTTPException
import json
import os
import re
from types import SimpleNamespace

from . import mirrors as asset_catalog_mirrors
from . import releases as catalog, bundles
from proxy_workbench.base import local_files as files
from .. import offline_kit as kit
from proxy_workbench.vpn import distribution as dist
from .geoip import _stamp
from ..pipx_update import _json, _require, _sha
from proxy_workbench.vpn.exits import VpnError


def parse(raw):
    """Validate metadata independently of the installed package for offline review."""
    doc = json.loads(raw.decode('ascii'), object_pairs_hook=dist._unique)
    fields = {'version', 'targets', 'compatible'}
    _require(type(doc) is dict and doc.keys() <= fields | {'previous'}, 'invalid_asset')
    for release in (doc, doc.get('previous')):
        if release is None:
            continue
        _require(type(release) is dict and (release is doc or release.keys() <= fields)
                 and type(release.get('version')) is str and dist._VERSION.fullmatch(release['version'])
                 and type(release.get('targets')) is dict and release['targets']
                 and release['targets'].keys() <= set(kit.PLATFORMS) - set(dist.COMPATIBLE_TARGETS), 'invalid_asset')
        compatible = release.get('compatible', {})
        _require(type(compatible) is dict and ('compatible' not in release or compatible)
                 and compatible.keys() <= set(dist.COMPATIBLE_TARGETS), 'invalid_asset')
        for target, row in (release['targets'] | compatible).items():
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


def _strong(tag):
    return type(tag) is str and re.fullmatch(r'"[!#-~]{1,256}"', tag)


@dataclass
class _Prefix:
    # An ETag is meaningful only for the issuing mirror and this exact object.
    source: str | None = None
    tag: str | None = None

    def restore(self, raw, stream, identity, size):
        try:
            record = json.loads(raw.decode('ascii'), object_pairs_hook=dist._unique)
        except (ValueError, RecursionError):
            raise VpnError('archive_mismatch') from None
        _require(type(record) is dict and record.keys() == {'archive', 'source', 'tag', 'size', 'sha256'}
                 and record['archive'] == identity and type(record['size']) is int and record['size'] == size
                 and bundles._digest(record['sha256'])
                 and ((record['tag'] is None and record['source'] is None)
                      or _strong(record['tag']) and bundles._digest(record['source'])), 'archive_mismatch')
        dist._verify(stream, size, record['sha256'], 'archive_mismatch')
        self.source, self.tag = record['source'], record['tag']

    def checkpoint(self, stream, identity):
        size = stream.tell()
        digest = hashlib.sha256()
        stream.seek(0)
        while stream.tell() < size:
            block = stream.read(min(dist._CHUNK, size - stream.tell()))
            _require(block, 'changed_file')
            digest.update(block)
        _require(not stream.read(1), 'changed_file')
        return _json(dict(archive=identity, source=self.source, tag=self.tag, size=size, sha256=digest.hexdigest()))

    def request(self, source, until, pin, output, unchanged):
        from .. import update_preflight_mirrors as transfer

        path = f'/mihomo/{pin.version}/{pin.archive}'
        origin = _sha(_json([source, path]))
        offset = output.tell()
        if offset == pin.archive_size:
            return
        while True:
            unchanged()
            try:
                options = dict(offset=offset)
                if offset and origin == self.source:
                    options['if_range'] = self.tag
                with asset_catalog_mirrors.response(source, path, until, **options) as response:
                    if response.status == 416:
                        # One unconditional GET, within this mirror's existing budget.
                        _require(offset and response.getheader('Content-Range') in
                                 (None, f'bytes */{pin.archive_size}'), 'archive_mismatch')
                        transfer._reset(output)
                        self.source = self.tag = None
                        offset = 0
                        continue
                    if response.status == 200:
                        self.source = self.tag = None
                        tag = response.getheader('ETag')
                        if _strong(tag) and response.getheader('Accept-Ranges', '').lower() == 'bytes':
                            self.source, self.tag = origin, tag
                    elif response.status == 206:
                        if 'if_range' in options:
                            _require(response.getheader('ETag') == self.tag, 'archive_mismatch')
                        else:
                            # Cross-mirror prefixes rely on the signed full digest alone.
                            self.source = self.tag = None
                    transfer._transfer(response, output, pin.archive_size, until, offset)
                    return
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
    checkpoint = archive.with_suffix('.resume')
    saved = dist._destination(checkpoint)
    parent = archive.parent.lstat()
    before = dist._destination(partial)
    flags = os.O_RDWR | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    if before is None:
        flags |= os.O_CREAT | os.O_EXCL
    with files._directory(archive.parent) as fd:
        if fd is not None:
            _require(os.path.samestat(parent, os.fstat(fd)), 'changed_file')
        name = partial if fd is None else partial.name
        opened = None
        keep = False
        try:
            with os.fdopen(os.open(name, flags, 0o600, dir_fd=fd), 'r+b') as output:
                info = os.fstat(output.fileno())
                dist._safe(info)
                _require(before is None or before[:2] == (info.st_dev, info.st_ino), 'changed_file')
                opened = info
                prefix = _Prefix()
                raw = None
                if saved is not None:
                    with dist._read(checkpoint) as (stream, _):
                        raw = stream.read(2049)
                    _require(saved == dist._destination(checkpoint), 'changed_file')
                    os.unlink(checkpoint if fd is None else checkpoint.name, dir_fd=fd)
                if args.resume and raw is not None:
                    _require(len(raw) <= 2048 and 0 < info.st_size < pin.archive_size, 'archive_mismatch')
                    prefix.restore(raw, output, archive.stem, info.st_size)
                elif args.resume and info.st_size == pin.archive_size:
                    # A hard stop can leave the entire file before publication. The
                    # signed archive and unpacked binary still pass _check below.
                    output.seek(0, os.SEEK_END)
                else:
                    # An incomplete orphan has no trustworthy prefix length or validator.
                    output.truncate(0)
                offset = output.tell()
                try:
                    args.mirrors.request(lambda source, until: prefix.request(source, until, pin, output, unchanged))
                except (VpnError, KeyboardInterrupt) as exc:
                    if (args.resume and 0 < output.tell() < pin.archive_size
                            and (isinstance(exc, KeyboardInterrupt)
                                 or exc.code in ('download_failed', 'download_timeout', 'download_cancelled'))):
                        output.flush()
                        os.fsync(output.fileno())
                        raw = prefix.checkpoint(output, archive.stem)
                        # Cancellation stops requests and publication. A private
                        # prefix remains untrusted until the next approved attempt.
                        try:
                            unchanged()
                        except VpnError as stopped:
                            if stopped.code != 'download_cancelled':
                                raise
                        info = dist._local(partial).lstat()
                        dist._safe(info)
                        _require(os.path.samestat(opened, info), 'changed_file')
                        files.publish_private_file(checkpoint, raw, expected_parent=parent)
                        keep = True
                    raise
                output.flush()
                os.fsync(output.fileno())
            _require(os.path.samestat(opened, _check(partial, pin)), 'changed_file')
            try:
                unchanged()
            except VpnError as exc:
                # The last in-flight response can finish after cancellation.
                keep = args.resume and exc.code == 'download_cancelled'
                raise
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


@dataclass(frozen=True)
class DesktopSelection:
    default: dist._Pin
    stamp: tuple | None
    active: dist._Pin | None
    binary: tuple | None
    rollback: tuple | None
    builds: dict

    def check(self, data, staged=None):
        now = _selection(data, desktop=True)
        if staged is not None and staged == self.active:
            # Reinstalling this exact pin has just replaced the active file.
            # Verify its new contents instead of requiring its old inode.
            dist._binary(dist._root(data), staged)
            now = replace(now, binary=self.binary)
        _require(now == self, 'changed_file')


def _selection(data, *, desktop=False):
    """Keep the installed family separate from an explicitly requested build."""
    host = dist._target()
    pins = dist._pins(host)
    standard = next(iter(pins.values()))
    path = data / 'vpn-core' / 'active.json'
    stamp = _stamp(path)
    active = prior = None
    if stamp is not None:
        active, prior = dist._selection(dist._root(data), pins, strict=True)
        _require(active is not None and stamp == _stamp(path), 'changed_file')
        if active.target in dist.COMPATIBLE_TARGETS:
            pins = dist._pins(active.target)
    default = next(iter(pins.values()))
    if not desktop:
        return default, stamp

    def revision(pin):
        return _stamp(path.parent / pin.filename) if pin else None

    builds = {}
    baseline = host + '-compatible'
    if baseline in dist.COMPATIBLE_TARGETS and baseline in dist.compatible_targets():
        builds = dict(standard=standard, compatible=next(iter(dist._pins(baseline).values())))
    return DesktopSelection(default, stamp, active, revision(active), revision(pins.get(prior)), builds)


def _matches(state, pin):
    platform = pin.target.removesuffix('-compatible')
    cpu = 'compatible' if pin.target in dist.COMPATIBLE_TARGETS else None
    return (state['platform'], state.get('cpu')) == (platform, cpu)


def _signed(core, pin):
    section = 'compatible' if pin.target in dist.COMPATIBLE_TARGETS else 'targets'
    rows = core.get(section, {})
    _require(core['version'] == pin.version, 'version_mismatch')
    _require(pin.target in rows, 'platform_mismatch')
    _require(dict(rows[pin.target], target=pin.target, version=core['version']) == asdict(pin),
             'core_pin_mismatch')


def current(data, default, *, review=None):
    state = dist.status(data)
    _require(state['code'] in ('ok', 'not_installed', 'binary_mismatch'), state['code'])
    _require(_matches(state, default), 'changed_file')
    if review and review.active and state['code'] == 'not_installed':
        # A recorded selection with a missing file is a repair, not a first install.
        state['code'] = 'binary_mismatch'
    return state


def _choices(args, core, unchanged):
    """Only offer package pins present verbatim in the verified current release."""
    review = args.review
    state = current(args.data, review.default, review=review)
    options = []
    for cpu, pin in review.builds.items():
        if review.active and review.default != pin and not state['ok']:
            continue
        try:
            _signed(core, pin)
        except VpnError:
            continue
        options.append(cpu)
    choice = args.cpu or ('compatible' if review.default.target in dist.COMPATIBLE_TARGETS else 'standard')
    if args.cpu is not None or not options:
        _signed(core, review.builds[choice])
        _require(choice in options, 'binary_mismatch')
    unchanged()
    pin = review.builds[choice] if choice in options else None
    return dict(code='core_mirrors', applied=False, current=state, choices=options,
                cpu=choice if pin else None, core=asdict(pin) if pin else None)


def prepare(args, core, unchanged):
    if args.choices:
        return _choices(args, core, unchanged)
    default, stamp = args.selection
    pin = args.review.builds[args.cpu] if args.cpu is not None else default
    _signed(core, pin)
    if pin != default and stamp is not None:
        _require(current(args.data, default)['ok'], 'binary_mismatch')
    cache = dist._local(args.data / 'signed-core')
    if args.mirrors:
        cache.mkdir(mode=0o700, exist_ok=True)
    dist._safe(cache.lstat(), directory=True)
    identity = _sha(_json([args.confirm_sha256, pin.target, pin.archive_sha256]))
    archive = cache / (identity + '.archive')
    offset = 0
    revision = dist._destination(archive)
    if revision is None:
        _require(args.mirrors, 'archive_unavailable')
        offset = _download(args, archive, pin, unchanged)
    else:
        _check(archive, pin)
    state = current(args.data, default, review=args.review)
    unchanged()
    plan = _sha(_json(dict(action='install-core-v1', catalog=args.confirm_sha256, pin=asdict(pin),
                           workspace=_stamp(args.data, folder=True), selection=stamp, current=state)))
    if args.preview:
        return dict(code='core_planned', applied=False, core=asdict(pin), current=state,
                    install_sha256=plan, resume_offset=offset)
    _require(args.install_core == plan, 'install_plan_mismatch')

    def approved(candidate):
        # Called under the core writer lock before staging and before activation.
        _require(candidate == pin, 'core_pin_mismatch')
        unchanged()
        _require(revision == dist._destination(dist._local(archive)), 'changed_file')
        args.staged = candidate

    status = dist.install(args.data, archive=archive, cpu=args.cpu, guard=approved)
    _require(status['ok'], status['code'])
    _require(_matches(status, pin) and status['version'] == pin.version, 'changed_file')
    return dict(code='core_installed', applied=True, current=status)


def update(args, *, check=None, review=None, cpu=None, choices=False):
    _require(args.confirm_sha256 is not None, 'catalog_pin_required')
    if not args.preview:
        _require(not args.mirror and not args.resume, 'preview_required')
        _require(bundles._digest(args.install_core), 'invalid_digest')
    _require(not args.resume or args.mirror, 'invalid_mirrors')
    sources = asset_catalog_mirrors.sources(args.mirror, assets=True) if args.mirror else ()
    cache, key, _ = bundles._locations(args.data, allow_missing_cache=True)
    args.public_key_file = key
    args.data = cache.parent
    args.target = args.country = None
    workspace = _stamp(args.data, folder=True)
    public = catalog._key(cache, key)
    root = dist._local(cache / f'v{args.version}')
    args.review, args.cpu, args.choices, args.staged = review, cpu, choices, None
    if cpu is not None or choices:
        _require(review and review.builds and (cpu is None or cpu in review.builds), 'platform_mismatch')
        _require(not choices or args.preview, 'preview_required')
        _require(cpu is None or root.exists(), 'platform_mismatch')
    args.selection = (review.default, review.stamp) if review else _selection(args.data)

    def check_selection():
        if check is not None:
            check()
        if review:
            review.check(args.data, args.staged)
        else:
            _require(args.selection == _selection(args.data), 'changed_file')

    args.mirrors = catalog._Mirrors(sources, args.version, before_request=check_selection) if sources else None
    if args.mirrors and not root.exists():
        _require(cpu is None, 'changed_file')
        fetch = SimpleNamespace(command='fetch', preview=False, cache=cache, mirror=args.mirror,
                                public_key_file=key, version=args.version, confirm_sha256=args.confirm_sha256)
        catalog._fetch(fetch, required=('mihomo',), resume=args.resume, mirrors=args.mirrors)

    def guard():
        check_selection()
        _require(workspace == _stamp(args.data, folder=True) and catalog._workspace_key(args.data) == key,
                 'changed_file')
        for folder in (cache, root):
            dist._safe(dist._local(folder).lstat(), directory=True)
        catalog._history(cache, public, args.version, allow_current=True)

    guard()
    with dist._writer(cache):
        return catalog._verify(root, public, args, guard=guard)

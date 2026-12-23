"""Hand-carried offline kit of official, unmodified mihomo release archives.

The kit is a separate folder that the owner fills with archives they already
downloaded. Every archive is identified and checked only against the manifest
packaged with Workbench (``vpn-cores.json`` via ``vpn_distribution``). The
text listing inside the kit is informational. It is compared byte for byte
with the listing Workbench would write itself, but it is never a source of
hashes, names or links. Nothing here downloads, executes or repacks a core.

Integration interface (all paths are local; results contain no paths):

* ``verify_portable(app, app_sha256) -> dict`` checks a portable source ZIP
  against an external digest and the canonical archive format, without extraction.
* ``create(kit, archives) -> dict`` copies verified archives into a new folder
  ``kit``. An existing ``kit`` path is refused and never overwritten. Without
  archives it takes the one that a desktop package brings for its own system.
* ``verify(kit) -> dict`` checks the folder before installation. It refuses
  links, folders, extra or renamed files, a changed listing and any archive
  or contained binary whose size or SHA-256 differs from the packaged pins.
  With ``details=True``, a stable but incomplete kit returns a per-component
  report with ``ok=False``. An unsafe or changing folder still raises.
* ``install(kit, data, *, cpu=None) -> dict`` verifies the kit, then passes this
  computer's archive to ``vpn_distribution.install``, which checks it again.

By default each function returns ``{"ok": True, "code": "ok", ...}`` or
raises ``vpn_exits.VpnError`` with a fixed code. The CLI prints that JSON and exits
with 0, 1 for a refused operation, or 2 for invalid arguments.
"""
from __future__ import annotations

from contextlib import ExitStack, contextmanager, suppress
import hashlib
import io
import json
import os
from pathlib import Path
import sys

from proxy_workbench.base import local_files as corporate_bundle
from proxy_workbench.vpn import distribution as dist
from proxy_workbench.base.branding import PRODUCT_VERSION
from proxy_workbench.base.paths import closed_write_info, regular_file
from proxy_workbench.vpn.exits import VpnError


PLATFORMS = ('darwin-arm64', 'darwin-amd64', 'linux-arm64', 'linux-amd64', 'windows-arm64', 'windows-amd64')
LISTING = 'OFFLINE-KIT.txt'
_LISTING_LIMIT = 64 * 1024
_REPOSITORY = 'https://github.com/MetaCubeX/mihomo'


class _Discard:
    def write(self, block):
        return len(block)


def _current(*, app_sha256=None, targets=PLATFORMS):
    """Current packaged pin for each allowed platform. Retired pins are excluded."""
    pins = {}
    for target in targets:
        versions = dist._pins(target)
        if any(app_sha256 in (v.archive_sha256, v.sha256) for v in versions.values()):
            raise VpnError('app_matches_core')
        pin = next(iter(versions.values()))
        if pin.target != target:
            raise VpnError('invalid_manifest')
        pins[target] = pin
    if len({pin.version for pin in pins.values()}) != 1 or len({pin.archive for pin in pins.values()}) != len(pins):
        raise VpnError('invalid_manifest')
    return pins


def _kit_pins(*, app_sha256=None):
    """Additional builds are opt-in for callers. Keep the six-platform API unchanged."""
    pins = _current(app_sha256=app_sha256, targets=PLATFORMS + dist.compatible_targets())
    if len({pin.archive_sha256 for pin in pins.values()}) != len(pins):
        raise VpnError('invalid_manifest')
    return pins


def _compatible_command(pin, folder):
    return ('python -m proxy_workbench vpn --cpu compatible --data "<data-dir>" '
            f'--archive "{folder}/{pin.archive}"')


def _listing(pins):
    """Deterministic ASCII text built from trusted pins only: no dates, paths or user data."""
    version = pins[0].version
    lines = [
        'Proxy Workbench offline kit, format 1',
        '',
        'This folder holds exact, unmodified copies of official mihomo release archives.',
        'It contains no configuration, profiles, keys, servers, logs or user data.',
        'Proxy Workbench verifies every file against the manifest packaged with Workbench,',
        'not against this text. Do not run anything from this folder by hand.',
        '',
        f'Project: {_REPOSITORY}',
        f'Release: {_REPOSITORY}/releases/tag/{version}',
        f'Source code at this tag: {_REPOSITORY}/tree/{version}',
        f'License: GNU General Public License v3, {_REPOSITORY}/blob/{version}/LICENSE',
        'The archives are distributed by their authors under that license. Workbench does not modify,',
        'rebuild or repackage them.',
    ]
    for pin in pins:
        lines += [
            '',
            f'File: {pin.archive}',
            f'Platform: {pin.target}',
            f'Version: {pin.version}',
            f'Archive size: {pin.archive_size}',
            f'Archive SHA-256: {pin.archive_sha256}',
            f'Program SHA-256: {pin.sha256}' + (f' ({pin.member})' if pin.member else ''),
            f'Official download: {_REPOSITORY}/releases/download/{pin.version}/{pin.archive}',
        ]
        if pin.target in dist.COMPATIBLE_TARGETS:
            lines += [
                'Only for this OS on Intel/AMD x86-64. Verify the whole kit first. Replace both paths.',
                _compatible_command(pin, '<kit-dir>'),
            ]
    return ('\n'.join(lines) + '\n').encode('ascii')


def _summary(pins):
    return dict(ok=True, code='ok', version=pins[0].version, platforms=[pin.target for pin in pins])


def _check_binary(content, pin):
    # Decompress from verified bytes only. The program is hashed and discarded.
    dist._unpack(io.BytesIO(content), pin, _Discard())


def _snapshot(path, size, digest=None):
    """Read a regular non-linked file once. Return its bytes when the size is exact."""
    with dist._read(path, private=False) as (stream, info):
        if info.st_size != size:
            raise VpnError('archive_mismatch')
        content = stream.read(size + 1)
    if len(content) != size or (digest and hashlib.sha256(content).hexdigest() != digest):
        raise VpnError('archive_mismatch')
    return content


def _folder(path):
    info = path.lstat()
    dist._safe(info, directory=True, private=False)
    return info


@contextmanager
def _errors(missing):
    try:
        yield
    except VpnError:
        raise
    except FileNotFoundError:
        raise VpnError(missing) from None
    except (OSError, ValueError, TypeError, RuntimeError):
        raise VpnError('storage_error') from None


def _inventory(folder, allowed):
    """Retain only known names. A replacement under the same name must invalidate the check."""
    files = {}
    unexpected = False
    with os.scandir(folder) as entries:
        for entry in entries:
            if entry.name not in allowed or entry.name in files:
                unexpected = True
                continue
            if entry.is_symlink() or not entry.is_file(follow_symlinks=False):
                unexpected = True
            # DirEntry.stat() can omit file identity and link count on Windows.
            info = os.lstat(entry.path)
            files[entry.name] = (info.st_dev, info.st_ino, info.st_nlink, info.st_size,
                                 info.st_mtime_ns, info.st_ctime_ns)
    return files, unexpected


def _listed_platforms(folder, pins):
    """Recognize only complete canonical listings. Never parse names or hashes from the kit."""
    with dist._read(folder / LISTING, private=False) as (stream, info):
        if info.st_size > _LISTING_LIMIT:
            raise VpnError('listing_mismatch')
        raw = stream.read(_LISTING_LIMIT + 1)
    # Match only known, complete markers to avoid enumerating every possible
    # subset. The entire listing must still match our canonical bytes.
    subset = [pin for pin in pins.values() if f'\nPlatform: {pin.target}\n'.encode('ascii') in raw]
    if subset and raw == _listing(subset):
        return [pin.target for pin in subset]
    raise VpnError('listing_mismatch')


def verify(kit: Path, *, details=False) -> dict:
    """Check all components against packaged pins. Only a complete kit can return ok=True."""
    with _errors('kit_unavailable'):
        pins = _kit_pins()
        allowed = {pin.archive for pin in pins.values()} | {LISTING}
        folder = dist._local(kit)
        before = _folder(folder)
        files, unexpected = _inventory(folder, allowed)
        found = [pin for pin in pins.values() if pin.archive in files]
        error = None
        if unexpected:
            error = 'unexpected_file'
        elif not found:
            error = 'empty_kit'
        elif LISTING not in files:
            error = 'listing_missing'
        if error and not details:
            raise VpnError(error)

        components = {}
        for pin in found:
            try:
                with _errors('changed_file'):
                    _check_binary(_snapshot(folder / pin.archive, pin.archive_size, pin.archive_sha256), pin)
                components[pin.target] = 'matches_pin'
            except VpnError as exc:
                if not details or exc.code == 'changed_file':
                    raise
                components[pin.target] = exc.code
                error = error or exc.code

        listed = None
        listing = 'listing_missing'
        if LISTING in files:
            try:
                with _errors('changed_file'):
                    listed = _listed_platforms(folder, pins)
                listing = 'canonical'
                if listed != [pin.target for pin in found]:
                    error = error or 'listing_mismatch'
                for target in listed:
                    components.setdefault(target, 'missing')
            except VpnError as exc:
                if not details or exc.code == 'changed_file':
                    raise
                listing = exc.code
                error = error or exc.code

        if (_inventory(folder, allowed) != (files, unexpected)
                or not os.path.samestat(before, _folder(folder))):
            raise VpnError('changed_file')
        if error and not details:
            raise VpnError(error)
        result = dict(ok=False, code=error) if error else _summary(found)
        if details:
            result.update(listing=listing, listed_platforms=listed, components=components)
        return result


def _windows_private_storage(path):
    """Initialize Windows ACL helpers for a local persistent-ACL volume."""
    from pathlib import PureWindowsPath
    from proxy_workbench.base.storage.private_windows import _Windows

    return _Windows(PureWindowsPath(path))


def _check_private_directory_support(path):
    """Confirm Windows <3.13 can build an explicit owner-only directory ACL."""
    if os.name == 'nt' and sys.version_info < (3, 13):
        windows = _windows_private_storage(path)
        with windows._attributes(directory=True):
            pass


def _mkdir_private(path):
    """Create one new private directory, never overwriting an existing path."""
    if os.name == 'nt' and sys.version_info < (3, 13):
        import ctypes as c
        from ctypes import wintypes as w
        from pathlib import PureWindowsPath

        target = PureWindowsPath(path)
        windows = _windows_private_storage(target)
        windows.kernel.CreateDirectoryW.argtypes = [w.LPCWSTR, w.LPVOID]
        windows.kernel.CreateDirectoryW.restype = w.BOOL
        with windows._attributes(directory=True) as attributes:
            if not windows.kernel.CreateDirectoryW(str(target), attributes):
                error = c.get_last_error()
                if error == 183:  # ERROR_ALREADY_EXISTS
                    raise FileExistsError(str(path))
                raise c.WinError(error) if hasattr(c, 'WinError') else OSError(f'CreateDirectoryW failed ({error})')
        with ExitStack() as stack:
            windows.directory(stack, target, create=False, private=True, staged=True)
        return
    os.mkdir(path, 0o700)


class _Stage:
    """Track only our own directory entries, relative to pinned directories on POSIX."""

    def __init__(self, parent, info, fd, stack):
        self.stack = stack
        self.parent = parent
        self.directories = {parent: (info, fd)}
        self.files = {}

    def _entry(self, path):
        info, fd = self.directories[path.parent]
        if fd is None:
            if not os.path.samestat(info, _folder(dist._local(path.parent))):
                raise VpnError('changed_file')
            return path, None
        return path.name, fd

    def mkdir(self, path):
        name, fd = self._entry(path)
        if os.name == 'nt' and sys.version_info < (3, 13):
            if fd is not None:
                raise VpnError('storage_error')
            _mkdir_private(name)
        else:
            os.mkdir(name, 0o700, dir_fd=fd)
        made = os.stat(name, dir_fd=fd, follow_symlinks=False)
        dist._safe(made, directory=True, private=False)
        self.directories[path] = (made, None)
        opened = self.stack.enter_context(corporate_bundle._directory(name, fd))
        if opened is not None and not os.path.samestat(made, os.fstat(opened)):
            raise VpnError('changed_file')
        self.directories[path] = (made, opened)

    @contextmanager
    def write(self, path, *, sha256=None):
        name, parent = self._entry(path)
        # A Windows writer may see a provisional mtime until its last handle
        # closes. Keep a digest for the few streams without an external pin.
        read_back = os.name == 'nt' and sha256 is None
        flags = os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0)
        flags |= os.O_RDWR if read_back else os.O_WRONLY
        with os.fdopen(os.open(name, flags, 0o600, dir_fd=parent), 'w+b' if read_back else 'wb') as stream:
            self.files[path] = os.fstat(stream.fileno())
            if parent is not None:
                # A replacement must not reuse the original inode before cleanup.
                self.stack.callback(os.close, os.dup(stream.fileno()))
            yield stream
            stream.flush()
            os.fsync(stream.fileno())
            made = self.files[path] = os.fstat(stream.fileno())
            if read_back:
                stream.seek(0)
                sha256 = hashlib.file_digest(stream, 'sha256').hexdigest()
        if os.name == 'nt':
            current = closed_write_info(path, made, sha256)
            if current is None:
                raise VpnError('changed_file')
            self.files[path] = current

    def check(self):
        for path, (made, fd) in self.directories.items():
            if not os.path.samestat(made, _folder(dist._local(path))):
                raise VpnError('changed_file')
            if path == self.parent:
                continue
            expected = {p.name for p in (*self.files, *self.directories) if p.parent == path}
            if set(os.listdir(path if fd is None else fd)) != expected:
                raise VpnError('changed_file')
        for path, made in self.files.items():
            name, fd = self._entry(path)
            now = os.stat(name, dir_fd=fd, follow_symlinks=False)
            if (not regular_file(now) or not os.path.samestat(made, now)
                    or now.st_nlink != 1 or made.st_size != now.st_size
                    or made.st_mtime_ns != now.st_mtime_ns
                    or made.st_ctime_ns != now.st_ctime_ns):
                raise VpnError('changed_file')

    def cleanup(self):
        # A concurrent rename can put someone else's file under any old path.
        # Never recurse into an unknown directory or delete a replacement.
        entries = list(self.files.items())
        entries.extend((p, info) for p, (info, _) in reversed(self.directories.items()) if p != self.parent)
        for path, made in entries:
            with suppress(OSError, VpnError):
                name, fd = self._entry(path)
                if os.path.samestat(made, os.stat(name, dir_fd=fd, follow_symlinks=False)):
                    remove = os.rmdir if path in self.directories else os.unlink
                    remove(name, dir_fd=fd)


@contextmanager
def _staged_folder(target, parent_info, exists_code):
    """Make the complete, verified tree visible in one exclusive rename."""
    with _errors('destination_unavailable'), ExitStack() as stack:
        parent = target.parent
        if not os.path.samestat(parent_info, _folder(dist._local(parent))):
            raise VpnError('changed_file')
        fd = stack.enter_context(corporate_bundle._directory(parent))
        if not os.path.samestat(parent_info, os.fstat(fd) if fd is not None else _folder(parent)):
            raise VpnError('changed_file')
        stage = _Stage(parent, parent_info, fd, stack)
        folder = parent / ('.pwb-kit-' + os.urandom(16).hex())
        try:
            stage.mkdir(folder)
            yield folder, stage
            stage.check()
            try:
                corporate_bundle._publish(fd, folder if fd is None else folder.name,
                                          target if fd is None else target.name)
            except FileExistsError:
                raise VpnError(exists_code) from None
        except BaseException:
            stage.cleanup()
            raise


def _write_new(path, content, stage):
    digest = hashlib.sha256(content).hexdigest() if os.name == 'nt' else None
    with stage.write(path, sha256=digest) as stream:
        if stream.write(content) != len(content):
            raise VpnError('storage_error')


def _brought():
    """The archive inside of this desktop package. A bundle on a Mac reaches it through a link of its own."""
    path = dist.packed(next(iter(dist._pins(dist._target()).values())).archive)
    return [path.resolve()] if path else []


def create(kit: Path, archives) -> dict:
    """Copy the owner's verified official archives into a new kit folder."""
    archives = list(archives) or _brought()
    pins = _kit_pins()
    if not 0 < len(archives) <= len(pins):
        raise VpnError('choose_archives')
    with _errors('archive_unavailable'):
        chosen = {}
        for source in archives:
            path = dist._local(source)
            size = path.lstat().st_size
            candidates = [pin for pin in pins.values() if pin.archive_size == size]
            if not candidates:
                raise VpnError('archive_mismatch')
            content = _snapshot(path, size)
            digest = hashlib.sha256(content).hexdigest()
            pin = next((pin for pin in candidates if pin.archive_sha256 == digest), None)
            if pin is None:
                raise VpnError('archive_mismatch')
            if pin.target in chosen:
                raise VpnError('duplicate_platform')
            _check_binary(content, pin)
            chosen[pin.target] = (pin, content)
    ordered = [chosen[target] for target in pins if target in chosen]
    with _errors('destination_unavailable'):
        target = dist._local(kit)
        parent_info = _folder(target.parent)
        if os.path.lexists(target):
            raise VpnError('kit_exists')
    with _staged_folder(target, parent_info, 'kit_exists') as (folder, stage):
        for pin, content in ordered:
            _write_new(folder / pin.archive, content, stage)
        _write_new(folder / LISTING, _listing([pin for pin, _ in ordered]), stage)
        result = verify(folder)
        if result['platforms'] != [pin.target for pin, _ in ordered]:
            raise VpnError('changed_file')
        return result


def install(kit: Path, data: Path, *, cpu=None) -> dict:
    """Verify the whole kit, then install this computer's archive into ``data``."""
    checked = verify(kit)
    with _errors('kit_unavailable'):
        target = dist._target()
        if cpu not in (None, 'standard', 'compatible'):
            raise VpnError('invalid_arguments')
        selected = cpu
        if selected is None and target + '-compatible' in dist.COMPATIBLE_TARGETS:
            state = dist.status(data)
            if state['platform'] != target:
                raise VpnError('changed_file')
            selected = state.get('cpu')
        if selected == 'compatible':
            target += '-compatible'
            if target not in dist.COMPATIBLE_TARGETS:
                raise VpnError('unsupported_platform')
        if target not in checked['platforms']:
            raise VpnError('platform_not_in_kit')
        pin = _kit_pins().get(target)
        if pin is None:
            raise VpnError('invalid_manifest')
        path = dist._local(kit) / pin.archive
        try:
            path.lstat()
        except FileNotFoundError:
            raise VpnError('platform_not_in_kit') from None
    # vpn_distribution re-reads the file and checks size and SHA-256 again.
    return dist.install(data, archive=path, cpu=cpu)


def verify_portable(app: Path, app_sha256: str) -> dict:
    """Check a canonical source ZIP, never using a digest or path supplied by it."""
    from . import offline_delivery, portable_verify

    trusted = offline_delivery._trusted_sha256(app_sha256)
    with _errors('app_unavailable'):
        path = dist._local(app)
        if path.suffix.lower() != '.zip':
            raise VpnError('invalid_portable_zip')
        with dist._read(path, private=False) as (stream, info):
            if info.st_size > portable_verify.MAX_ARCHIVE:
                raise VpnError('invalid_portable_zip')
            content = stream.read(info.st_size + 1)
            if len(content) != info.st_size:
                raise VpnError('changed_file')
            try:
                return portable_verify.inspect_zip(content, trusted)
            except portable_verify.DigestMismatch:
                raise VpnError('app_mismatch') from None
            except portable_verify.ZIP_ERRORS:
                raise VpnError('invalid_portable_zip') from None


def _parser():
    parser = dist._Parser(
        prog='proxy-workbench offline-kit',
        description='Create, verify or install from an offline kit or portable delivery folder. Nothing is run.',
        allow_abbrev=False,
    )
    commands = parser.add_subparsers(dest='command', required=True)
    make = commands.add_parser('create', allow_abbrev=False)
    make.add_argument('--kit', required=True, type=Path)
    make.add_argument('archives', nargs='*', type=Path,
                      help='official archives (default: the one inside this desktop package)')
    make.add_argument('--python-wheels', action='store_true', help='use one trusted local wheelhouse directory')
    make.add_argument('--requirements', type=Path, help='local exact Python requirements for --python-wheels')
    check = commands.add_parser('verify', allow_abbrev=False)
    check.add_argument('--kit', required=True, type=Path)
    check.add_argument('--python-wheels', action='store_true', help='verify the Python wheels for this interpreter')
    check.add_argument('--lock-sha256', help='independently trusted digest for --python-wheels')
    check.add_argument('--details', action='store_true', help='report individual archives even if the kit is incomplete')
    setup = commands.add_parser('install', allow_abbrev=False)
    setup.add_argument('--kit', required=True, type=Path)
    setup.add_argument('--data', required=True, type=Path)
    setup.add_argument('--cpu', choices=('standard', 'compatible'),
                       help='choose the build for this OS (compatible requires Intel/AMD x86-64)')

    portable = commands.add_parser('verify-portable', allow_abbrev=False)
    portable.add_argument('--app', required=True, type=Path)
    portable.add_argument('--app-sha256', required=True, help='independently trusted SHA-256 of the entire ZIP')

    make_delivery = commands.add_parser('create-delivery', allow_abbrev=False)
    make_delivery.add_argument('--delivery', required=True, type=Path)
    make_delivery.add_argument('--app', required=True, type=Path)
    make_delivery.add_argument('--app-sha256', required=True,
                               help='independently trusted SHA-256 of the local application file')
    make_delivery.add_argument('--app-version', default=PRODUCT_VERSION,
                               help='application semantic version (X.Y.Z)')
    make_delivery.add_argument('archives', nargs='+', type=Path)

    check_delivery = commands.add_parser('verify-delivery', allow_abbrev=False)
    check_delivery.add_argument('--delivery', required=True, type=Path)
    check_delivery.add_argument('--app-sha256', required=True,
                                help='independently trusted SHA-256 of the local application file')
    check_delivery.add_argument('--app-version', default=None,
                                help='expected application semantic version (X.Y.Z)')
    check_delivery.add_argument('--app-name', default=None,
                                help='expected application filename inside app/')
    check_delivery.add_argument('--details', action='store_true',
                                help='report individual delivery components even if incomplete')
    for command in (make_delivery, check_delivery):
        command.add_argument('--portable-zip', action='store_true',
                             help='require the canonical Workbench portable source ZIP format')
    return parser


def main(argv=None):
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        if args.command == 'create' and args.python_wheels:
            if len(args.archives) != 1 or args.requirements is None:
                parser.error('expected one wheelhouse and --requirements')
            from . import portable_wheels
            result = portable_wheels.run(portable_wheels.create, args.kit, args.archives[0], args.requirements)
        elif args.command == 'verify' and args.python_wheels:
            if not args.lock_sha256 or args.details:
                parser.error('expected --lock-sha256')
            from . import portable_wheels
            result = portable_wheels.run(portable_wheels.verify, args.kit, args.lock_sha256)
        elif getattr(args, 'requirements', None) is not None or getattr(args, 'lock_sha256', None) is not None:
            parser.error('expected --python-wheels')
        elif args.command == 'create':
            if not args.archives and not _brought():
                parser.error('expected archives')
            result = create(args.kit, args.archives)
        elif args.command == 'verify':
            result = verify(args.kit, details=args.details)
        elif args.command == 'install':
            result = install(args.kit, args.data, cpu=args.cpu)
        elif args.command == 'verify-portable':
            result = dict(ok=True, code='ok', portable_zip=verify_portable(args.app, args.app_sha256))
        elif args.command == 'create-delivery':
            from . import offline_delivery
            # Refuse before staging. The existing copier and verifier both
            # require exactly these same bytes via the external digest.
            portable = verify_portable(args.app, args.app_sha256) if args.portable_zip else None
            result = offline_delivery.create_delivery(
                args.delivery,
                app=args.app,
                app_sha256=args.app_sha256,
                archives=args.archives,
                app_version=args.app_version,
            )
            if portable is not None:
                result['portable_zip'] = portable
        else:
            from . import offline_delivery
            result = offline_delivery.verify_delivery(
                args.delivery,
                app_sha256=args.app_sha256,
                app_version=args.app_version,
                app_name=args.app_name,
                details=args.details,
            )
            if args.portable_zip and result['ok']:
                # Use only the validated filename discovered by the delivery
                # inventory. No path is taken from the delivery manifest.
                path = args.delivery / offline_delivery.APP_DIR / result['app']['filename']
                try:
                    result['portable_zip'] = verify_portable(path, args.app_sha256)
                except VpnError as exc:
                    if not args.details or exc.code == 'changed_file':
                        raise
                    result = dict(ok=False, code=exc.code, format=result['format'],
                                  components={**result['components'], 'portable_zip': exc.code})
            if args.portable_zip and args.details:
                result['components'].setdefault('portable_zip', 'canonical' if result['ok'] else 'not_checked')
    except VpnError as exc:
        result = dict(ok=False, code=exc.code)
    print(json.dumps(result, sort_keys=True))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())

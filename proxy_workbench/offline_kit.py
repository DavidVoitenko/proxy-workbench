"""Hand-carried offline kit of official, unmodified mihomo release archives.

The kit is a separate folder that the owner fills with archives they already
downloaded. Every archive is identified and checked only against the manifest
packaged with Workbench (``vpn-cores.json`` via ``vpn_distribution``). The
text listing inside the kit is informational. It is compared byte for byte
with the listing Workbench would write itself, but it is never a source of
hashes, names or links. Nothing here downloads, executes or repacks a core.

Integration interface (all paths are local; results contain no paths):

* ``create(kit, archives) -> dict`` copies verified archives into a new folder
  ``kit``. An existing ``kit`` path is refused and never overwritten.
* ``verify(kit) -> dict`` checks the folder before installation. It refuses
  links, folders, extra or renamed files, a changed listing and any archive
  or contained binary whose size or SHA-256 differs from the packaged pins.
  With ``details=True``, a stable but incomplete kit returns a per-component
  report with ``ok=False``. An unsafe or changing folder still raises.
* ``install(kit, data) -> dict`` verifies the kit, then passes this
  computer's archive to ``vpn_distribution.install``, which checks it again.

By default each function returns ``{"ok": True, "code": "ok", ...}`` or
raises ``vpn_exits.VpnError`` with a fixed code. The CLI prints that JSON and exits
with 0, 1 for a refused operation, or 2 for invalid arguments.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import io
from itertools import combinations
import json
import os
from pathlib import Path

from . import vpn_distribution as dist
from .vpn_exits import VpnError


PLATFORMS = ('darwin-arm64', 'darwin-amd64', 'linux-arm64', 'linux-amd64', 'windows-arm64', 'windows-amd64')
LISTING = 'OFFLINE-KIT.txt'
_LISTING_LIMIT = 64 * 1024
_REPOSITORY = 'https://github.com/MetaCubeX/mihomo'


class _Discard:
    def write(self, block):
        return len(block)


def _current():
    """Current packaged pin for each allowed platform. Retired pins are excluded."""
    pins = {}
    for target in PLATFORMS:
        pin = next(iter(dist._pins(target).values()))
        if pin.target != target:
            raise VpnError('invalid_manifest')
        pins[target] = pin
    if len({pin.version for pin in pins.values()}) != 1 or len({pin.archive for pin in pins.values()}) != len(pins):
        raise VpnError('invalid_manifest')
    return pins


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
    # Six supported platforms give just 63 nonempty subsets.
    for count in range(1, len(pins) + 1):
        for subset in combinations(pins.values(), count):
            if raw == _listing(subset):
                return [pin.target for pin in subset]
    raise VpnError('listing_mismatch')


def verify(kit: Path, *, details=False) -> dict:
    """Check all components against packaged pins. Only a complete kit can return ok=True."""
    with _errors('kit_unavailable'):
        pins = _current()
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


def _write_new(path, content, created):
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0)
    fd = os.open(path, flags, 0o644)
    # Record the name only after an exclusive create succeeded: cleanup must never
    # remove a file that this call did not make.
    created.append(path.name)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(content)
        stream.flush()
        os.fsync(stream.fileno())


def create(kit: Path, archives) -> dict:
    """Copy the owner's verified official archives into a new kit folder."""
    archives = list(archives)
    if not 0 < len(archives) <= len(PLATFORMS):
        raise VpnError('choose_archives')
    with _errors('archive_unavailable'):
        pins = _current()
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
    ordered = [chosen[target] for target in PLATFORMS if target in chosen]
    with _errors('destination_unavailable'):
        folder = dist._local(kit)
        _folder(folder.parent)
        try:
            os.mkdir(folder, 0o755)
        except FileExistsError:
            raise VpnError('kit_exists') from None
    created = []
    try:
        with _errors('destination_unavailable'):
            made = _folder(folder)
            for pin, content in ordered:
                _write_new(folder / pin.archive, content, created)
            _write_new(folder / LISTING, _listing([pin for pin, _ in ordered]), created)
            if not os.path.samestat(made, _folder(folder)):
                raise VpnError('changed_file')
        result = verify(folder)
        if result['platforms'] != [pin.target for pin, _ in ordered]:
            raise VpnError('changed_file')
        return result
    except BaseException:
        # Remove only the files this call created, then the folder if it is empty.
        for name in created:
            try:
                (folder / name).unlink()
            except OSError:
                pass
        try:
            folder.rmdir()
        except OSError:
            pass
        raise


def install(kit: Path, data: Path) -> dict:
    """Verify the whole kit, then install this computer's archive into ``data``."""
    checked = verify(kit)
    with _errors('kit_unavailable'):
        target = dist._target()
        if target not in checked['platforms']:
            raise VpnError('platform_not_in_kit')
        pin = _current()[target]
        path = dist._local(kit) / pin.archive
        try:
            path.lstat()
        except FileNotFoundError:
            raise VpnError('platform_not_in_kit') from None
    # vpn_distribution re-reads the file and checks size and SHA-256 again.
    return dist.install(data, archive=path)


def main(argv=None):
    parser = dist._Parser(description='Create, verify or install from an offline kit. Nothing is run.',
                          allow_abbrev=False)
    commands = parser.add_subparsers(dest='command', required=True)
    make = commands.add_parser('create', allow_abbrev=False)
    make.add_argument('--kit', required=True, type=Path)
    make.add_argument('archives', nargs='+', type=Path)
    check = commands.add_parser('verify', allow_abbrev=False)
    check.add_argument('--kit', required=True, type=Path)
    check.add_argument('--details', action='store_true', help='report individual archives even if the kit is incomplete')
    setup = commands.add_parser('install', allow_abbrev=False)
    setup.add_argument('--kit', required=True, type=Path)
    setup.add_argument('--data', required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == 'create':
            result = create(args.kit, args.archives)
        elif args.command == 'verify':
            result = verify(args.kit, details=args.details)
        else:
            result = install(args.kit, args.data)
    except VpnError as exc:
        result = dict(ok=False, code=exc.code)
    print(json.dumps(result, sort_keys=True))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())

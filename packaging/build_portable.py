"""Pack the Windows portable kit (N32) from a Windows build that already verified.

    python packaging/build_portable.py build --dist dist [--manifest FILE] [--out DIR]
    python packaging/build_portable.py verify dist/proxy-workbench-<v>-windows-x64-portable-kit.zip

The kit is one ZIP with one folder in it.  Unpacked anywhere - a USB stick, a
folder without administrator rights - the program keeps data, cache and logs
next to itself, because the marker ``desktop.PORTABLE_MARKER_NAME`` is shipped
exactly where ``desktop.resolve_layout`` looks for it: next to the executable,
which is ``desktop.portable_root`` for a Windows program::

    proxy-workbench-<v>-windows-x64-portable/
        proxy-workbench-gui.exe
        proxy-workbench-cli.exe
        portable-README.txt
        proxy-workbench-portable.json

Nothing else is ever packed.  The list is fixed, not filtered, so user data
(``data/``, ``*.sqlite3``), keys, VPN profiles and the optional external core
(mihomo) cannot reach the archive even when they sit in the build folder.

What "already verified" means here: the build manifest written by
``packaging/build_windows.py`` records a launched GUI (``verified.launched``),
a windowed GUI and a console CLI (``subsystems``), and the size and SHA-256 of
both executables.  Each executable is streamed into the archive while it is
hashed, so the bytes packed are the bytes that were verified, and its PE header
must be an x64 program of the recorded subsystem.

The archive is reproducible: fixed member order, timestamps and permissions, so
the same build gives the same SHA-256.  The checksum goes into
``<zip>.sha256`` in the ``sha256sum`` format ``packaging/check_download.py``
reads.  Existing files are never overwritten and nothing is followed through a
symbolic link, neither on input nor on output.

Integration interface (not wired into build_windows.py, CI or the release
workflow by this module):

* ``build_kit(dist, *, manifest=None, out=None) -> KitResult`` - raises
  ``PortableError``; ``KitResult.as_dict()`` is the JSON receipt printed by the
  CLI.
* ``verify_kit(path, *, expected=None) -> dict`` - ``ok``, ``problem``,
  ``top``, ``members``, ``sha256``; ``expected`` maps executable name to the
  SHA-256 it must have.
* ``extract_kit(path, destination) -> Path`` - verifies first, then writes the
  four files with exclusive creates; returns the unpacked program folder.
* The kit is deliberately not an artifact of the Windows build manifest:
  ``package_managers.windows_release`` rejects unknown artifacts and its Scoop
  contract requires the existing ``-portable.zip`` to hold exactly the two
  executables and the opt-in note.  Publish the kit next to its ``.sha256``.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
# `packaging` is also an installed distribution, so this directory is imported
# by path rather than as a package.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from proxy_workbench import desktop
from package_managers import (CLI_EXE, GUI_EXE, PE_MACHINE_AMD64, PORTABLE_README, PRODUCT,
                              SHA256_RE, VERSION_RE, pe_info)

MARKER = desktop.PORTABLE_MARKER_NAME
SUBSYSTEMS = {GUI_EXE: 'windows-gui', CLI_EXE: 'windows-console'}
MEMBERS = (CLI_EXE, GUI_EXE, PORTABLE_README, MARKER)
MAX_MANIFEST_BYTES = 1 << 20
MAX_MEMBER_BYTES = 512 << 20
MAX_TEXT_BYTES = 64 << 10
MAX_KIT_BYTES = 1 << 30
READ_CHUNK = 1 << 20
#: 1980-01-01 is the earliest time a ZIP header can hold; fixed for reproducibility.
ZIP_TIME = (1980, 1, 1, 0, 0, 0)
EXE_MODE = 0o100755
TEXT_MODE = 0o100644
PE_HEAD = 0x10000
CORE_PINS = ROOT / 'proxy_workbench' / 'vpn-cores.json'
NAME_RE = re.compile(r'proxy-workbench-(.+)-windows-x64-portable')

KIT_README = '''Proxy Workbench - portable kit
==============================

Nothing is installed and no administrator rights are needed. Unpack this
folder anywhere you can write - a USB stick, Documents, Desktop - and run:

  proxy-workbench-gui.exe   opens the interface in your browser
  proxy-workbench-cli.exe   the command line tool

Data location:
  proxy-workbench-portable.json is in this folder, so the program keeps its
  data, cache and logs next to itself:
    data\\   cache\\   logs\\
  Move or back up the whole folder to move or back up everything.

  Delete proxy-workbench-portable.json to use the per-user folder
  %LOCALAPPDATA%\\proxy-workbench instead. PROXY_WORKBENCH_DATA, when set,
  overrides both.

Not included: no data, profiles, keys or settings of anyone, and no external
VPN core. Check the download with its .sha256 file before the first start.
'''.replace('\n', '\r\n')


class PortableError(Exception):
    """The kit cannot be built or does not hold what a portable kit must hold."""


@dataclass(frozen=True)
class KitResult:
    path: Path
    sha256: str
    checksum_file: Path
    version: str
    top: str
    members: dict = field(default_factory=dict)
    signed: dict = field(default_factory=dict)

    def as_dict(self):
        return dict(kit=str(self.path), sha256=self.sha256, checksum_file=str(self.checksum_file),
                    version=self.version, folder=self.top, members=self.members,
                    executables_signed_per_build_manifest=self.signed, archive_signed=False,
                    marker=f'{self.top}/{MARKER}')


def kit_names(version):
    """(zip file name, folder inside it) for one version."""
    top = f'{PRODUCT}-{version}-windows-x64-portable'
    return f'{top}-kit.zip', top


# --------------------------------------------------------------------------
# input: a verified build
# --------------------------------------------------------------------------

def _lstat_regular(path, what):
    try:
        info = os.lstat(path)
    except OSError as exc:
        raise PortableError(f'{what} is missing: {Path(path).name}') from exc
    if not stat.S_ISREG(info.st_mode):
        raise PortableError(f'{what} must be a regular file, not a link or folder: {Path(path).name}')
    return info


def _open_regular(path, what):
    """Open a regular file without following a link, and prove it is the file that was checked."""
    before = _lstat_regular(path, what)
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0)
    try:
        fd = os.open(path, flags)
    except OSError as exc:
        raise PortableError(f'{what} cannot be opened: {Path(path).name}') from exc
    after = os.fstat(fd)
    if (after.st_dev, after.st_ino) != (before.st_dev, before.st_ino) or not stat.S_ISREG(after.st_mode):
        os.close(fd)
        raise PortableError(f'{what} changed while it was opened: {Path(path).name}')
    return os.fdopen(fd, 'rb')


def _real_dir(path, what):
    path = Path(path)
    if path.is_symlink() or not path.is_dir():
        raise PortableError(f'{what} must be an existing folder, not a link: {path}')
    return path


def find_manifest(dist):
    """The one Windows build manifest in the build folder."""
    found = sorted(Path(dist).glob(f'{PRODUCT}-*-windows-x64.manifest.json'))
    if len(found) != 1:
        raise PortableError(f'expected exactly one {PRODUCT}-<version>-windows-x64.manifest.json in '
                            f'{dist}, found {len(found)}; name one with --manifest')
    return found[0]


def read_build_manifest(path):
    """The build manifest, with every field this tool relies on checked."""
    with _open_regular(path, 'the build manifest') as handle:
        raw = handle.read(MAX_MANIFEST_BYTES + 1)
    if len(raw) > MAX_MANIFEST_BYTES:
        raise PortableError('the build manifest is too large')
    try:
        manifest = json.loads(raw.decode('utf-8'))
    except (UnicodeError, ValueError) as exc:
        raise PortableError(f'the build manifest is not valid JSON: {exc}') from None
    if (not isinstance(manifest, dict) or manifest.get('schema') != 1
            or manifest.get('product') != PRODUCT):
        raise PortableError('not a Proxy Workbench build manifest')
    version = manifest.get('version')
    if not isinstance(version, str) or not VERSION_RE.fullmatch(version):
        raise PortableError(f'the build manifest has an invalid version: {version!r}')
    if manifest.get('subsystems') != SUBSYSTEMS:
        raise PortableError('the build manifest does not record a windowed GUI and a console CLI')
    verified = manifest.get('verified')
    if not isinstance(verified, dict) or verified.get('launched') is not True:
        raise PortableError('the build was not verified: the manifest does not record a launched GUI '
                            '(build without --no-verify)')
    entries = {}
    for entry in manifest.get('artifacts') or ():
        if isinstance(entry, dict) and entry.get('name') in SUBSYSTEMS:
            if entry['name'] in entries:
                raise PortableError(f'the build manifest lists {entry["name"]} twice')
            entries[entry['name']] = entry
    for name in SUBSYSTEMS:
        entry = entries.get(name)
        if (entry is None or not isinstance(entry.get('sha256'), str)
                or not SHA256_RE.fullmatch(entry['sha256'])
                or type(entry.get('bytes')) is not int or not 0 < entry['bytes'] <= MAX_MEMBER_BYTES):
            raise PortableError(f'the build manifest has no valid size and SHA-256 for {name}')
    return manifest, entries


def pinned_core_digests(path=CORE_PINS):
    """SHA-256 of every pinned external core binary and archive: none may be packed."""
    try:
        pins = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return frozenset()
    found = set()
    for target in (pins.get('targets') or {}).values() if isinstance(pins, dict) else ():
        if isinstance(target, dict):
            found.update(str(target.get(key, '')).lower() for key in ('sha256', 'archive_sha256'))
    return frozenset(digest for digest in found if SHA256_RE.fullmatch(digest))


def _marker_bytes(requested_at):
    """The marker exactly as the product writes it, produced by ``desktop`` itself."""
    with tempfile.TemporaryDirectory(prefix='pw-portable-marker-') as folder:
        path = desktop.write_portable_marker(folder, environ={}, now=requested_at)
        return path.read_bytes()


# --------------------------------------------------------------------------
# archive
# --------------------------------------------------------------------------

def _zip_info(name, mode):
    info = zipfile.ZipInfo(name, date_time=ZIP_TIME)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.create_system = 3
    info.external_attr = mode << 16
    return info


def _pack_executable(archive, member, source, entry, cores):
    """Stream one executable into the archive, hashing the bytes actually written."""
    digest = hashlib.sha256()
    head = b''
    size = 0
    with _open_regular(source, member) as handle, archive.open(_zip_info(member, EXE_MODE), 'w') as out:
        for block in iter(lambda: handle.read(READ_CHUNK), b''):
            size += len(block)
            if size > MAX_MEMBER_BYTES:
                raise PortableError(f'{source.name} is larger than a portable program may be')
            if len(head) < PE_HEAD:
                head += block[:PE_HEAD - len(head)]
            digest.update(block)
            out.write(block)
    actual = digest.hexdigest()
    if actual in cores:
        raise PortableError(f'{source.name} is a pinned external core binary, which the kit never ships')
    if size != entry['bytes'] or actual != entry['sha256']:
        raise PortableError(f'{source.name} is not the file the build verified (size or SHA-256 changed)')
    if pe_info(head) != (PE_MACHINE_AMD64, SUBSYSTEMS[source.name]):
        raise PortableError(f'{source.name} is not an x64 {SUBSYSTEMS[source.name]} program')
    return dict(sha256=actual, bytes=size)


def _publish(temporary, final):
    """Give a finished temporary file its final name without replacing anything."""
    try:
        os.link(temporary, final)
    except FileExistsError:
        raise PortableError(f'{Path(final).name} already exists; nothing was overwritten') from None
    except OSError as exc:
        if exc.errno not in (errno.EPERM, errno.ENOTSUP, errno.EOPNOTSUPP, errno.EXDEV, errno.EMLINK):
            raise
        # A file system without hard links: create exclusively and copy.
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0)
        try:
            fd = os.open(final, flags, 0o644)
        except FileExistsError:
            raise PortableError(f'{Path(final).name} already exists; nothing was overwritten') from None
        with os.fdopen(fd, 'wb') as out, open(temporary, 'rb') as source:
            for block in iter(lambda: source.read(READ_CHUNK), b''):
                out.write(block)


def _remove_own(path, identity):
    """Remove a file this run created, and only if it is still that file."""
    try:
        info = os.lstat(path)
    except OSError:
        return
    if (info.st_dev, info.st_ino) == identity or identity is None:
        try:
            os.unlink(path)
        except OSError:
            pass


def build_kit(dist, *, manifest=None, out=None, cores=None):
    """Build the portable kit from a verified build folder; returns ``KitResult``."""
    dist = _real_dir(dist, 'the build folder')
    out = _real_dir(out if out is not None else dist, 'the output folder')
    manifest_path = Path(manifest) if manifest is not None else find_manifest(dist)
    build, entries = read_build_manifest(manifest_path)
    version = build['version']
    name, top = kit_names(version)
    final = out / name
    checksum = out / f'{name}.sha256'
    for path in (final, checksum):
        if os.path.lexists(path):
            raise PortableError(f'{path.name} already exists; nothing was overwritten')
    cores = pinned_core_digests() if cores is None else frozenset(cores)
    built_at = build.get('built_at')
    requested_at = built_at if type(built_at) in (int, float) and built_at >= 0 else 0
    texts = {MARKER: _marker_bytes(requested_at), PORTABLE_README: KIT_README.encode('utf-8')}

    fd, temporary = tempfile.mkstemp(prefix=f'.{name}.', suffix='.partial', dir=out)
    published = []
    try:
        members = {}
        with os.fdopen(fd, 'w+b') as handle:
            with zipfile.ZipFile(handle, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9,
                                 allowZip64=True) as archive:
                for member in MEMBERS:
                    path = f'{top}/{member}'
                    if member in SUBSYSTEMS:
                        members[member] = _pack_executable(archive, path, dist / member, entries[member], cores)
                    else:
                        archive.writestr(_zip_info(path, TEXT_MODE), texts[member])
                        members[member] = dict(sha256=hashlib.sha256(texts[member]).hexdigest(),
                                               bytes=len(texts[member]))
        report = verify_kit(temporary, expected={key: entries[key]['sha256'] for key in SUBSYSTEMS},
                            name=name)
        if not report['ok']:
            raise PortableError(f'the packed kit does not verify: {report["problem"]}')
        _publish(temporary, final)
        published.append((final, _identity(final)))
        if desktop.sha256_file(final) != report['sha256']:
            raise PortableError(f'{name} changed while it was published')
        line = f'{report["sha256"]}  {name}\n'.encode('ascii')
        fd2, temporary_sum = tempfile.mkstemp(prefix=f'.{name}.sha256.', suffix='.partial', dir=out)
        try:
            with os.fdopen(fd2, 'wb') as handle:
                handle.write(line)
            _publish(temporary_sum, checksum)
            published.append((checksum, _identity(checksum)))
        finally:
            _remove_own(temporary_sum, None)
    except BaseException:
        for path, identity in published:
            _remove_own(path, identity)
        raise
    finally:
        _remove_own(temporary, None)
    signed = {key: bool((entries[key].get('signature') or {}).get('signed') is True) for key in SUBSYSTEMS}
    return KitResult(final, report['sha256'], checksum, version, top, members, signed)


def _identity(path):
    info = os.lstat(path)
    return info.st_dev, info.st_ino


# --------------------------------------------------------------------------
# verification and extraction
# --------------------------------------------------------------------------

def _member_name_problem(name):
    if (not isinstance(name, str) or not name or not name.isprintable() or '\\' in name or ':' in name
            or name.startswith('/') or name.endswith('/')):
        return f'unsafe member name {name!r}'
    parts = name.split('/')
    if len(parts) != 2 or any(part in ('', '.', '..') or part.strip() != part for part in parts):
        return f'{name!r} is not a file directly inside the kit folder'
    return ''


def verify_kit(path, *, expected=None, name=None):
    """Check a kit without running or unpacking it. Never raises for a bad archive."""
    path = Path(path)
    report = dict(ok=False, problem='', kit=path.name, top='', members={}, sha256='')
    try:
        info = _lstat_regular(path, 'the kit')
        if not 0 < info.st_size <= MAX_KIT_BYTES:
            raise PortableError('the kit is empty or too large')
        report['sha256'] = desktop.sha256_file(path)
        with _open_regular(path, 'the kit') as handle, zipfile.ZipFile(handle) as archive:
            report.update(_verify_archive(archive, expected or {}, name or path.name))
        if desktop.sha256_file(path) != report['sha256']:
            raise PortableError('the kit changed while it was verified')
    except PortableError as exc:
        report['problem'] = str(exc)
        return report
    except (OSError, zipfile.BadZipFile, RuntimeError, EOFError, ValueError) as exc:
        report['problem'] = f'cannot read the kit as a ZIP: {type(exc).__name__}: {exc}'
        return report
    report['ok'] = True
    return report


def _verify_archive(archive, expected, kit_name):
    items = archive.infolist()
    if len(items) != len(MEMBERS):
        raise PortableError(f'the kit must hold exactly {len(MEMBERS)} files, found {len(items)}: '
                            f'{[item.filename for item in items]}')
    seen = set()
    tops = set()
    for item in items:
        problem = _member_name_problem(item.filename)
        if problem:
            raise PortableError(problem)
        if item.filename.casefold() in seen:
            raise PortableError(f'{item.filename} appears twice')
        seen.add(item.filename.casefold())
        top, member = item.filename.split('/')
        tops.add(top)
        mode = item.external_attr >> 16
        if (item.is_dir() or stat.S_ISLNK(mode) or (mode and not stat.S_ISREG(mode))
                or item.flag_bits & 0x1 or item.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)):
            raise PortableError(f'{item.filename} is not a plain, unencrypted file')
        if not 0 < item.file_size <= MAX_MEMBER_BYTES:
            raise PortableError(f'{item.filename} is empty or too large')
    if len(tops) != 1:
        raise PortableError(f'the kit must hold one folder, found {sorted(tops)}')
    top = tops.pop()
    match = NAME_RE.fullmatch(top)
    if not match or not VERSION_RE.fullmatch(match[1]):
        raise PortableError(f'unexpected kit folder {top!r}')
    if kit_name != kit_names(match[1])[0]:
        raise PortableError(f'{kit_name} does not match the folder {top} it holds')
    names = {item.filename.split('/')[1] for item in items}
    if names != set(MEMBERS):
        raise PortableError(f'the kit must hold exactly {sorted(MEMBERS)}, found {sorted(names)}')
    members = {}
    for member in MEMBERS:
        item = archive.getinfo(f'{top}/{member}')
        digest = hashlib.sha256()
        head = b''
        size = 0
        with archive.open(item) as handle:
            for block in iter(lambda: handle.read(READ_CHUNK), b''):
                size += len(block)
                if size > item.file_size:
                    raise PortableError(f'{item.filename} is larger than its header says')
                if len(head) < PE_HEAD:
                    head += block[:PE_HEAD - len(head)]
                digest.update(block)
        members[member] = dict(sha256=digest.hexdigest(), bytes=size)
        if member in SUBSYSTEMS:
            if pe_info(head) != (PE_MACHINE_AMD64, SUBSYSTEMS[member]):
                raise PortableError(f'{member} is not an x64 {SUBSYSTEMS[member]} program')
            if member in expected and expected[member] != members[member]['sha256']:
                raise PortableError(f'{member} differs from the verified build')
        elif size > MAX_TEXT_BYTES:
            raise PortableError(f'{member} is too large')
    _check_marker(archive.read(f'{top}/{MARKER}'))
    readme = archive.read(f'{top}/{PORTABLE_README}').decode('utf-8', 'replace')
    if MARKER not in readme:
        raise PortableError(f'{PORTABLE_README} does not explain the portable marker')
    return dict(top=top, members=members, version=match[1])


def _check_marker(raw):
    try:
        marker = json.loads(raw.decode('utf-8'))
    except (UnicodeError, ValueError):
        raise PortableError(f'{MARKER} is not valid JSON') from None
    if (not isinstance(marker, dict) or marker.get('schema') != 1 or marker.get('product') != PRODUCT
            or (marker.get('data'), marker.get('cache'), marker.get('logs')) != ('data', 'cache', 'logs')):
        raise PortableError(f'{MARKER} is not a portable marker this product writes')


def extract_kit(path, destination):
    """Unpack a verified kit into an empty or new folder; returns the program folder."""
    report = verify_kit(path)
    if not report['ok']:
        raise PortableError(f'refusing to unpack: {report["problem"]}')
    destination = Path(destination)
    if destination.is_symlink():
        raise PortableError(f'{destination} is a link')
    destination.mkdir(parents=True, exist_ok=True)
    if any(destination.iterdir()):
        raise PortableError(f'{destination} is not empty; nothing was overwritten')
    unit = destination / report['top']
    unit.mkdir()
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0)
    with _open_regular(path, 'the kit') as handle, zipfile.ZipFile(handle) as archive:
        for member in MEMBERS:
            digest = hashlib.sha256()
            mode = 0o755 if member in SUBSYSTEMS else 0o644
            fd = os.open(unit / member, flags, mode)
            with os.fdopen(fd, 'wb') as out, archive.open(f'{report["top"]}/{member}') as source:
                for block in iter(lambda: source.read(READ_CHUNK), b''):
                    digest.update(block)
                    out.write(block)
            if digest.hexdigest() != report['members'][member]['sha256']:
                raise PortableError(f'{member} changed while it was unpacked')
    return unit


# --------------------------------------------------------------------------
# command line
# --------------------------------------------------------------------------

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest='command', required=True)
    build = commands.add_parser('build', help='pack the kit from a verified Windows build folder')
    build.add_argument('--dist', required=True, help='folder with both executables and the build manifest')
    build.add_argument('--manifest', default=None, help='the build manifest (default: the one in --dist)')
    build.add_argument('--out', default=None, help='output folder (default: --dist)')
    check = commands.add_parser('verify', help='check a kit without running or unpacking it')
    check.add_argument('kit')
    check.add_argument('--manifest', default=None, help='also compare the executables with this build manifest')
    args = parser.parse_args(argv)
    try:
        if args.command == 'build':
            result = build_kit(args.dist, manifest=args.manifest, out=args.out)
            print(json.dumps(result.as_dict(), ensure_ascii=False, indent=2, sort_keys=True))
            return 0
        expected = None
        if args.manifest:
            _, entries = read_build_manifest(args.manifest)
            expected = {key: entries[key]['sha256'] for key in SUBSYSTEMS}
    except PortableError as exc:
        print(f'portable kit refused: {exc}', file=sys.stderr)
        return 2
    report = verify_kit(args.kit, expected=expected)
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())

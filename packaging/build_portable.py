"""Pack the Windows portable kit (N32) from a Windows build that already verified.

    python packaging/build_portable.py build --dist dist [--manifest FILE] [--out DIR]
    python packaging/build_portable.py verify dist/proxy-workbench-<v>-windows-x64-portable-kit.zip
    python packaging/build_portable.py upgrade KIT.zip --current FOLDER --current-kit OLD.zip
        --current-sha256 HEX --sha256 HEX --publisher THUMBPRINT --into NEW [--confirm PLAN]
    python packaging/build_portable.py backup KIT.zip --current FOLDER --sha256 HEX
        --publisher THUMBPRINT --into BACKUP [--confirm PLAN]
    python packaging/build_portable.py restore BACKUP/KIT.zip --backup-id HEX
        --sha256 HEX --publisher THUMBPRINT --into NEW [--confirm PLAN]
    python packaging/build_portable.py verify-restored KIT.zip --current RECOVERED
        --backup-id HEX --sha256 HEX --publisher THUMBPRINT
    python packaging/build_portable.py install KIT.zip --into FOLDER --sha256 HEX [--update] [--dry-run]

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
        mihomo-windows-amd64-<v>.zip
        mihomo-LICENSE.txt
        mihomo-SOURCE.txt

Nothing else is ever packed.  The list is fixed, not filtered, so user data
(``data/``, ``*.sqlite3``), keys and VPN profiles cannot reach the archive even
when they sit in the build folder.

The last three files are the network component (``pack_core.py`` puts them into
the ``core`` folder of the build), without which the first connection would have
to download it.  Until 3.3.3 no kit had it, and a network that closes GitHub and
SourceForge left the program without any way out.  It is a program of other
authors under the GPL-3.0, so its archive travels unchanged, under its own name,
with its licence and the address of its source, and never as an unpacked program
or inside of ours.  The archive must have the SHA-256 of ``vpn-cores.json``.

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

Integration interface (used by ci_windows.py separately from the build and
release workflows):

* ``build_kit(dist, *, manifest=None, out=None) -> KitResult`` - raises
  ``PortableError``; ``KitResult.as_dict()`` is the JSON receipt printed by the
  CLI.
* ``verify_kit(path, *, expected=None) -> dict`` - ``ok``, ``problem``,
  ``top``, ``members``, ``sha256``; ``expected`` maps executable name to the
  SHA-256 it must have.
* ``extract_kit(path, destination) -> Path`` - verifies first, then writes the
  files with exclusive creates; returns the unpacked program folder.
* ``install_kit(path, target, *, sha256, update=False, expected=None,
  dry_run=False) -> dict`` - checks the archive (the kit or the older
  ``-portable.zip``) against a trusted SHA-256, then installs it into a new
  program folder or, with ``update``, replaces only the program files of an
  existing one; ``data``, ``cache``, ``logs`` and the marker decision are kept.
* The kit is deliberately not an artifact of the Windows build manifest:
  ``package_managers.windows_release`` rejects unknown artifacts and its Scoop
  contract requires the existing ``-portable.zip`` to hold exactly the two
  executables, the opt-in note and the network component.  Publish the kit next
  to its ``.sha256``.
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

if getattr(sys, 'frozen', False):
    # The parent of a one-file bundle can be the shared TEMP directory.
    ROOT = Path(sys._MEIPASS)
else:
    ROOT = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(ROOT))
    # "packaging" is also an installed distribution.
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from proxy_workbench.desktop import host as desktop
from proxy_workbench.desktop.updates import portable_profile
from windows_kit_format import (CLI_EXE, CORE_FILE, GUI_EXE, PE_MACHINE_AMD64, PORTABLE_README, PRODUCT,
                                SHA256_RE, VERSION_RE as STABLE_VERSION_RE, core_files, pe_info)

MARKER = desktop.PORTABLE_MARKER_NAME
SUBSYSTEMS = {GUI_EXE: 'windows-gui', CLI_EXE: 'windows-console'}
MEMBERS = (CLI_EXE, GUI_EXE, PORTABLE_README, MARKER)
CORE_DIR = 'core'
MAX_MANIFEST_BYTES = 1 << 20
MAX_MEMBER_BYTES = 512 << 20
MAX_TEXT_BYTES = 64 << 10
MAX_CORE_BYTES = 64 << 20
MAX_KIT_BYTES = 1 << 30
READ_CHUNK = 1 << 20
#: 1980-01-01 is the earliest time a ZIP header can hold; fixed for reproducibility.
ZIP_TIME = (1980, 1, 1, 0, 0, 0)
EXE_MODE = 0o100755
TEXT_MODE = 0o100644
PE_HEAD = 0x10000
CORE_PINS = ROOT / 'proxy_workbench' / 'vpn-cores.json'
NAME_RE = re.compile(r'proxy-workbench-(.+)-windows-x64-portable')
# Preview builds use e.g. 3.2.0b6. The package-manager feeds remain stable-only.
VERSION_RE = re.compile(STABLE_VERSION_RE.pattern + r'(?:(?:a|b|rc)(?:0|[1-9][0-9]{0,4}))?')

KIT_README = '''Proxy Workbench - portable kit
==============================

Nothing is installed and no administrator rights are needed. Unpack this
folder anywhere you can write - a USB stick, Documents, Desktop - and run:

  proxy-workbench-gui.exe   opens the interface in your browser
  proxy-workbench-cli.exe   the command line tool

For signed kits, keep a separate trusted CLI for recovery.
Run proxy-workbench-cli.exe portable-kit --help before opening a profile.

Data location:
  proxy-workbench-portable.json is in this folder, so the program keeps its
  data, cache and logs next to itself:
    data\\   cache\\   logs\\
  Use a new private folder. Quit before moving or backing up this folder.
  If the drive is read-only or cannot lock files, move the whole folder
  to a writable private NTFS directory. Do not run as administrator.
  Check paths with proxy-workbench-cli.exe --print-paths.
  Keep the folder private after first use. Share only the original ZIP.

  To switch to the per-user folder, close the app and move the marker
  outside the folder. Put it back to use this profile again. Updating
  the two executables in place keeps your choice.

Network component:
  mihomo-windows-amd64-...zip is Mihomo, the unchanged archive of its authors.
  The program takes it at the first connection, which then needs no download.
  Leave the file where it is. Mihomo is a separate program under the GNU GPL
  v3: see mihomo-LICENSE.txt and mihomo-SOURCE.txt. On Windows for Arm the
  program downloads the component for that processor instead.
  If an antivirus removes the component, the program offers it again.

Licenses:
  Proxy Workbench: AGPL-3.0-only. Copyright (c) 2026 Davyd Voitenko and Proxy Workbench contributors
  The text and the parts of other authors are in the program: open it, then
  How it works, then Licenses.

Not included: no data, profiles, keys or settings of anyone.
Check the download with its .sha256 file before the first start.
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
    if not stat.S_ISREG(info.st_mode) or _link_like(info):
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
    if not path.is_dir() or _link_like(path.lstat()):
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


def _core_pins(path=CORE_PINS):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def pinned_core(path=CORE_PINS):
    """Name and SHA-256 of the archive that a kit of this version carries."""
    try:
        entry = _core_pins(path)['targets']['windows-amd64']
        name, digest = entry['archive'], entry['archive_sha256']
        if CORE_FILE.fullmatch(name) and SHA256_RE.fullmatch(digest):
            return name, digest
    except (KeyError, TypeError):
        pass
    raise PortableError('vpn-cores.json names no Windows x64 component')


def pinned_core_digests(path=CORE_PINS):
    """SHA-256 of every pinned external core binary and archive: none may take the place of a program of ours."""
    pins = _core_pins(path)
    found = set()
    for release in (pins, pins.get('previous')) if isinstance(pins, dict) else ():
        if not isinstance(release, dict):
            continue
        for key in ('targets', 'compatible'):
            targets = release.get(key)
            if isinstance(targets, dict):
                for target in targets.values():
                    if isinstance(target, dict):
                        found.update(str(target.get(k, '')).lower() for k in ('sha256', 'archive_sha256'))
    return frozenset(digest for digest in found if SHA256_RE.fullmatch(digest))


def _component(folder):
    """The three files of the network component, whose archive must be the pinned one."""
    folder = _real_dir(folder, 'the folder of the network component')
    archive, digest = pinned_core()
    found = {}
    for name in sorted(path.name for path in folder.iterdir()):
        with _open_regular(folder / name, 'the network component') as handle:
            found[name] = handle.read(MAX_CORE_BYTES + 1)
    _with_component((), found, 'the folder of the network component')
    if archive not in found:
        raise PortableError(f'the folder of the network component must hold {archive}')
    if hashlib.sha256(found[archive]).hexdigest() != digest:
        raise PortableError(f'{archive} is not the pinned archive')
    return found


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
    component = _component(dist / CORE_DIR)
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
                for member in (*MEMBERS, *component):
                    path = f'{top}/{member}'
                    if member in SUBSYSTEMS:
                        members[member] = _pack_executable(archive, path, dist / member, entries[member], cores)
                    else:
                        content = texts.get(member) or component[member]
                        archive.writestr(_zip_info(path, TEXT_MODE), content)
                        members[member] = dict(sha256=hashlib.sha256(content).hexdigest(), bytes=len(content))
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
    if len(items) > len(MEMBERS) + 3:
        raise PortableError(f'the kit must hold at most {len(MEMBERS) + 3} files, found {len(items)}')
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
        _check_plain(item)
    if len(tops) != 1:
        raise PortableError(f'the kit must hold one folder, found {sorted(tops)}')
    top = tops.pop()
    match = NAME_RE.fullmatch(top)
    if not match or not VERSION_RE.fullmatch(match[1]):
        raise PortableError(f'unexpected kit folder {top!r}')
    if kit_name != kit_names(match[1])[0]:
        raise PortableError(f'{kit_name} does not match the folder {top} it holds')
    names = _with_component(MEMBERS, {item.filename.split('/')[1] for item in items}, 'the kit')
    members = _read_members(archive, f'{top}/', names, expected)
    _check_marker(archive.read(f'{top}/{MARKER}'))
    readme = archive.read(f'{top}/{PORTABLE_README}').decode('utf-8', 'replace')
    if MARKER not in readme:
        raise PortableError(f'{PORTABLE_README} does not explain the portable marker')
    return dict(top=top, members=members, version=match[1])


def _with_component(fixed, names, what):
    """The fixed list and the network component, which a kit of 3.3.3 or older does not have."""
    try:
        component = core_files(names)
    except ValueError as exc:
        raise PortableError(f'{what} is damaged: {exc}') from None
    if set(names) != {*fixed, *component}:
        raise PortableError(f'{what} must hold exactly {sorted(fixed)} and the network component, '
                            f'found {sorted(names)}')
    return (*fixed, *component)


def _check_plain(item):
    mode = item.external_attr >> 16
    if (item.is_dir() or stat.S_ISLNK(mode) or (mode and not stat.S_ISREG(mode))
            or item.flag_bits & 0x1 or item.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)):
        raise PortableError(f'{item.filename} is not a plain, unencrypted file')
    if not 0 < item.file_size <= MAX_MEMBER_BYTES:
        raise PortableError(f'{item.filename} is empty or too large')


def _read_members(archive, prefix, names, expected):
    """Hash every member; executables must be x64 programs of their subsystem."""
    members = {}
    for member in names:
        item = archive.getinfo(f'{prefix}{member}')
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
        elif member.endswith('.zip'):
            # A kit of another version brings another archive. Its SHA-256 is that of the whole kit.
            name, pinned = pinned_core()
            if size > MAX_CORE_BYTES or member == name and digest.hexdigest() != pinned:
                raise PortableError(f'{member} is not the pinned archive')
        elif size > MAX_TEXT_BYTES:
            raise PortableError(f'{member} is too large')
    return members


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
    if os.path.lexists(destination) and _link_like(destination.lstat()):
        raise PortableError(f'{destination} is a link')
    destination.mkdir(parents=True, exist_ok=True)
    if any(destination.iterdir()):
        raise PortableError(f'{destination} is not empty; nothing was overwritten')
    unit = destination / report['top']
    unit.mkdir()
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0)
    with _open_regular(path, 'the kit') as handle, zipfile.ZipFile(handle) as archive:
        for member in report['members']:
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
# install or update a portable folder from an archive that already exists
# --------------------------------------------------------------------------

#: The older Windows portable archive (the Scoop ``-portable.zip``): the two
#: programs, the opt-in note and the network component at the archive root, no marker.
LEGACY_NAME_RE = re.compile(r'proxy-workbench-(.+)-windows-x64-portable\.zip')
LEGACY_MEMBERS = (CLI_EXE, GUI_EXE, PORTABLE_README)
DATA_DIRS = ('data', 'cache', 'logs')
INSTALL_RECEIPT = 'proxy-workbench-install.json'
STAGE_PREFIX = portable_profile.INSTALL_STAGE_PREFIX
_REPARSE_POINT = 0x400


def _trusted_digest(value):
    digest = str(value or '').strip().lower()
    if not SHA256_RE.fullmatch(digest):
        raise PortableError('the trusted SHA-256 must be 64 hexadecimal characters')
    return digest


def _hash_regular(path, what):
    digest = hashlib.sha256()
    with _open_regular(path, what) as handle:
        for block in iter(lambda: handle.read(READ_CHUNK), b''):
            digest.update(block)
    return digest.hexdigest()


def _verify_legacy_archive(archive, expected, name):
    match = LEGACY_NAME_RE.fullmatch(name)
    if not match or not VERSION_RE.fullmatch(match[1]):
        raise PortableError(f'unexpected archive name {name!r}')
    items = archive.infolist()
    if len(items) > len(LEGACY_MEMBERS) + 3:
        raise PortableError(f'the older portable zip must hold at most {len(LEGACY_MEMBERS) + 3} files, '
                            f'found {len(items)}')
    seen = set()
    for item in items:
        member = item.filename
        if (not isinstance(member, str) or not member.isprintable() or any(c in member for c in '/\\:')
                or member in ('', '.', '..') or member.strip() != member):
            raise PortableError(f'unsafe member name {member!r}')
        if member.casefold() in seen:
            raise PortableError(f'{member} appears twice')
        seen.add(member.casefold())
        _check_plain(item)
    names = _with_component(LEGACY_MEMBERS, {item.filename for item in items}, 'the older portable zip')
    return dict(top='', members=_read_members(archive, '', names, expected), version=match[1])


def inspect_archive(path, *, sha256, expected=None):
    """Check an archive against a trusted SHA-256 before anything in it is read.

    Accepts the portable kit (``...-portable-kit.zip``) and the older portable
    zip (``...-portable.zip``).  Raises ``PortableError``; returns the format,
    version, member prefix inside the archive and the member digests.
    """
    trusted = _trusted_digest(sha256)
    path = Path(path)
    if LEGACY_NAME_RE.fullmatch(path.name):
        kind = 'legacy-zip'
    elif path.name.endswith('-portable-kit.zip'):
        kind = 'kit'
    else:
        raise PortableError(f'{path.name} is neither a portable kit nor the older portable zip')
    info = _lstat_regular(path, 'the archive')
    if not 0 < info.st_size <= MAX_KIT_BYTES:
        raise PortableError('the archive is empty or too large')
    if _hash_regular(path, 'the archive') != trusted:
        raise PortableError(f'{path.name} does not match the trusted SHA-256; nothing was read or written')
    if kind == 'kit':
        report = verify_kit(path, expected=expected)
        if not report['ok']:
            raise PortableError(report['problem'])
        prefix = f'{report["top"]}/'
    else:
        try:
            with _open_regular(path, 'the archive') as handle, zipfile.ZipFile(handle) as archive:
                report = _verify_legacy_archive(archive, expected or {}, path.name)
        except (OSError, zipfile.BadZipFile, RuntimeError, EOFError, ValueError) as exc:
            raise PortableError(f'cannot read the archive as a ZIP: {type(exc).__name__}: {exc}') from None
        prefix = ''
    if _hash_regular(path, 'the archive') != trusted:
        raise PortableError(f'{path.name} changed while it was checked')
    return dict(format=kind, version=report['version'], prefix=prefix, members=report['members'],
                sha256=trusted, archive=path.name)


def _link_like(info):
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, 'st_file_attributes', 0) & _REPARSE_POINT)


def _read_small(path, what):
    with _open_regular(path, what) as handle:
        raw = handle.read(MAX_TEXT_BYTES + 1)
    if len(raw) > MAX_TEXT_BYTES:
        raise PortableError(f'{what} is too large')
    return raw


def _inspect_target(target, update):
    """What is in the target folder now. Reads only; refuses anything unexpected."""
    if os.path.lexists(target):
        info = os.lstat(target)
        if _link_like(info) or not stat.S_ISDIR(info.st_mode):
            raise PortableError(f'{target} must be a folder, not a link or a file')
        with os.scandir(target) as scanned:
            entries = sorted(scanned, key=lambda entry: entry.name)
    else:
        if not target.parent.is_dir():
            raise PortableError(f'the parent folder of {target} does not exist; name an explicit folder')
        entries = None
    if not entries:
        if update:
            raise PortableError(f'{target} holds no portable installation to update')
        return dict(action='install', exists=entries is not None, files={}, folders=[], marker=False,
                    previous_version=None)
    if not update:
        raise PortableError(f'{target} is not empty; pass --update to update the portable folder in it')
    known = {name.casefold(): name for name in MEMBERS + DATA_DIRS + (INSTALL_RECEIPT,)}
    files, folders = {}, []
    for entry in entries:
        if entry.name.casefold().startswith(STAGE_PREFIX):
            raise PortableError('interrupted install detected; preserve this folder and recover in a new one')
        if known.get(entry.name.casefold()) != entry.name and not CORE_FILE.fullmatch(entry.name):
            raise PortableError(f'unexpected entry {entry.name!r} in {target}; nothing was changed')
        # On Windows DirEntry.stat(follow_symlinks=False) uses WIN32_FIND_DATA,
        # which reports st_dev == 0 and st_ino == 0 unlike os.lstat().
        info = os.lstat(entry.path)
        if _link_like(info):
            raise PortableError(f'{entry.name} in {target} is a link; nothing was changed')
        if entry.name in DATA_DIRS:
            if not stat.S_ISDIR(info.st_mode):
                raise PortableError(f'{entry.name} in {target} must be a folder')
            folders.append(entry.name)
        elif not stat.S_ISREG(info.st_mode):
            raise PortableError(f'{entry.name} in {target} must be a regular file')
        else:
            files[entry.name] = (info.st_dev, info.st_ino)
    for program, subsystem in SUBSYSTEMS.items():
        if program not in files:
            raise PortableError(f'{target} holds no {program}; it is not a portable installation')
        with _open_regular(target / program, program) as handle:
            if pe_info(handle.read(PE_HEAD)) != (PE_MACHINE_AMD64, subsystem):
                raise PortableError(f'{program} in {target} is not an x64 {subsystem} program')
    if MARKER in files:
        _check_marker(_read_small(target / MARKER, MARKER))
    previous = None
    if INSTALL_RECEIPT in files:
        try:
            receipt = json.loads(_read_small(target / INSTALL_RECEIPT, INSTALL_RECEIPT).decode('utf-8'))
        except (UnicodeError, ValueError):
            raise PortableError(f'{INSTALL_RECEIPT} is not valid JSON') from None
        previous = receipt.get('version') if isinstance(receipt, dict) else None
        if (not isinstance(receipt, dict) or receipt.get('product') != PRODUCT
                or not isinstance(previous, str) or not VERSION_RE.fullmatch(previous)):
            raise PortableError(f'{INSTALL_RECEIPT} is not an install receipt this tool writes')
    return dict(action='update', exists=True, files=files, folders=folders, marker=MARKER in files,
                previous_version=previous)


def _stage_member(archive, source_name, folder, name, wanted):
    """Write one member to a new hidden file in ``folder``; the bytes must hash to ``wanted``."""
    temporary = folder / f'{STAGE_PREFIX}{os.urandom(6).hex()}-{name}'
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0)
    fd = os.open(temporary, flags, 0o755 if name in SUBSYSTEMS else 0o644)
    identity = os.fstat(fd)
    digest = hashlib.sha256()
    try:
        with os.fdopen(fd, 'wb') as out:
            if archive is None:
                out.write(source_name)
                digest.update(source_name)
            else:
                with archive.open(source_name) as source:
                    for block in iter(lambda: source.read(READ_CHUNK), b''):
                        digest.update(block)
                        out.write(block)
            out.flush()
            os.fsync(out.fileno())
        if wanted is not None and digest.hexdigest() != wanted:
            raise PortableError(f'{name} changed while it was unpacked')
    except BaseException:
        _remove_own(temporary, (identity.st_dev, identity.st_ino))
        raise
    return temporary


def _receipt_bytes(source, installed, marker):
    receipt = dict(schema=1, product=PRODUCT, version=source['version'], format=source['format'],
                   archive=source['archive'], archive_sha256=source['sha256'], files=installed, marker=marker)
    return (json.dumps(receipt, ensure_ascii=False, indent=2, sort_keys=True) + '\n').encode('utf-8')


def install_kit(path, target, *, sha256, update=False, expected=None, dry_run=False):
    """Install a portable folder from an archive, or update one in place.

    ``target`` is the program folder itself: the executables, the marker and the
    ``data``, ``cache`` and ``logs`` folders sit directly in it.  A fresh
    install needs a new or empty folder; ``update=True`` needs an existing
    portable folder holding only known names.  The archive must match the
    trusted ``sha256`` before it is opened.  Every refusal happens before the
    first write.  ``data``, ``cache`` and ``logs`` are never opened, and an
    existing marker - or its deliberate absence - is kept as it is.
    """
    source = inspect_archive(path, sha256=sha256, expected=expected)
    target = Path(target)
    state = _inspect_target(target, update)
    previous = state['previous_version']
    if previous and desktop.compare_versions(source['version'], previous) < 0:
        raise PortableError(f'{target} holds {previous}; refusing to replace it with the older '
                            f'{source["version"]}, whose program may not read newer data')
    names = [name for name in source['members'] if not (name == MARKER and state['action'] == 'update')]
    # The archive of another version of the component has another name, so nothing would replace it.
    retired = [name for name in state['files'] if CORE_FILE.fullmatch(name) and name not in names]
    if state['action'] == 'update':
        marker = 'kept' if state['marker'] else 'absent'
    else:
        marker = 'installed' if MARKER in names else 'absent'
    installed = {name: source['members'][name] for name in names}
    receipt_bytes = _receipt_bytes(source, installed, marker)
    plan = dict(ok=True, action=state['action'], target=str(target), version=source['version'],
                previous_version=previous, format=source['format'], archive_sha256=source['sha256'],
                written=sorted(names + [INSTALL_RECEIPT]), marker=marker,
                data_folders_kept=state['folders'], dry_run=bool(dry_run))
    if dry_run:
        return plan

    created = False
    staged, placed, backups = {}, [], []
    try:
        if not state['exists']:
            os.mkdir(target)
            created = True
        with _open_regular(path, 'the archive') as handle, zipfile.ZipFile(handle) as archive:
            for name in names:
                staged[name] = _stage_member(archive, f'{source["prefix"]}{name}', target, name,
                                             installed[name]['sha256'])
        staged[INSTALL_RECEIPT] = _stage_member(None, receipt_bytes, target, INSTALL_RECEIPT, None)
        for name, temporary in list(staged.items()):
            final = target / name
            if os.path.lexists(final):
                info = os.lstat(final)
                if ((info.st_dev, info.st_ino) != state['files'].get(name)
                        or not stat.S_ISREG(info.st_mode) or _link_like(info)):
                    raise PortableError(f'{name} in {target} changed during the install')
                backup = target / f'{STAGE_PREFIX}old-{os.urandom(6).hex()}-{name}'
                os.rename(final, backup)
                backups.append((final, backup))
            elif name in state['files']:
                raise PortableError(f'{name} in {target} disappeared during the install')
            os.rename(temporary, final)
            del staged[name]
            placed.append(final)
        for name in retired:
            final = target / name
            info = os.lstat(final)
            if (info.st_dev, info.st_ino) != state['files'][name] or _link_like(info):
                raise PortableError(f'{name} in {target} changed during the install')
            backup = target / f'{STAGE_PREFIX}old-{os.urandom(6).hex()}-{name}'
            os.rename(final, backup)
            backups.append((final, backup))
        for name in names:
            if _hash_regular(target / name, name) != installed[name]['sha256']:
                raise PortableError(f'{name} does not hold the verified bytes after the install')
    except BaseException as exc:
        restored = True
        for final in reversed(placed):
            _remove_own(final, None)
        for final, backup in reversed(backups):
            try:
                os.rename(backup, final)
            except OSError:
                restored = False
        for temporary in staged.values():
            _remove_own(temporary, None)
        if (not restored or any(os.path.lexists(p) for p in staged.values())
                or any(p.name not in state['files'] and os.path.lexists(p) for p in placed)):
            raise PortableError('rollback incomplete; preserve this folder and recover in a new one') from exc
        if created:
            try:
                os.rmdir(target)
            except OSError:
                pass
        if isinstance(exc, (OSError, zipfile.BadZipFile)):
            raise PortableError(f'the install failed and was rolled back: {type(exc).__name__}: {exc}') from None
        raise
    for _, backup in backups:
        _remove_own(backup, None)
    if any(os.path.lexists(backup) for _, backup in backups):
        raise PortableError('update cleanup incomplete; preserve this folder and recover in a new one')
    return plan


# --------------------------------------------------------------------------
# command line
# --------------------------------------------------------------------------

def recovery_commands(commands):
    """The complete, closed command set exposed by the Windows console EXE."""
    actions = {
        'upgrade': 'upgrade a stopped Windows kit into a new folder',
        'backup': 'save the signed kit ZIP and stopped profile together',
        'restore': 'recover a verified Windows backup into a new folder',
        'verify-restored': 'verify a restored Windows folder before first use, without launching or writing',
    }
    for action, help_text in actions.items():
        cmd = commands.add_parser(action, allow_abbrev=False, help=help_text, description=help_text)
        cmd.add_argument('archive', help='portable kit ZIP (inside the backup folder for restore)')
        if action in ('restore', 'verify-restored'):
            cmd.add_argument('--backup-id', required=True, help='trusted backup_id saved when backing up')
        if action != 'restore':
            cmd.add_argument('--current', required=True, help='stopped marked portable folder')
        if action == 'upgrade':
            cmd.add_argument('--current-kit', required=True, help='original portable kit ZIP for that folder')
            cmd.add_argument('--current-sha256', required=True, help='trusted SHA-256 of the original kit')
        cmd.add_argument('--sha256', required=True, help='trusted SHA-256 of the specified ZIP')
        cmd.add_argument('--publisher', required=True, help='trusted certificate thumbprint for all programs')
        if action != 'verify-restored':
            cmd.add_argument('--into', required=True, help='unused folder under a private local parent')
            cmd.add_argument('--confirm', help='plan_id from the preview')
    return actions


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
    install = commands.add_parser('install', help='install or update a portable folder from a kit or the older '
                                                  'portable zip, after checking it against a trusted SHA-256')
    install.add_argument('archive')
    install.add_argument('--into', required=True, help='the program folder: new or empty, or with --update an '
                                                       'existing portable folder')
    install.add_argument('--sha256', required=True, help='trusted SHA-256 of the archive, from the release page')
    install.add_argument('--manifest', default=None, help='also compare the executables with this build manifest')
    install.add_argument('--update', action='store_true',
                         help='replace the program files of an existing portable folder; data is kept')
    install.add_argument('--dry-run', action='store_true', help='check everything and print the plan; write nothing')
    actions = recovery_commands(commands)
    args = parser.parse_args(argv)
    if args.command in actions:
        import portable_windows_upgrade
        return portable_windows_upgrade.main(args)
    if args.command == 'install':
        try:
            expected = None
            if args.manifest:
                _, entries = read_build_manifest(args.manifest)
                expected = {key: entries[key]['sha256'] for key in SUBSYSTEMS}
            result = install_kit(args.archive, args.into, sha256=args.sha256, update=args.update,
                                 expected=expected, dry_run=args.dry_run)
        except PortableError as exc:
            print(f'portable install refused: {exc}', file=sys.stderr)
            return 2
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
        return 0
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

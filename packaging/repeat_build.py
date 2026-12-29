"""Build a file of a release once more and compare it with the published one.

    python packaging/repeat_build.py build wheel --into mine                 source, wheel, extension or appimage
    python packaging/repeat_build.py compare mine/FILE downloads/FILE        the same bytes, or the names of what differs
    python packaging/repeat_build.py versions downloads/FILE.AppImage        the Python packages inside, ready for pip
    python packaging/repeat_build.py twice source wheel extension            two builds under different conditions

The release builds its source archive and its wheel with `build`, so there is one way and not two. Nothing here comes
from the clock, the folder, the rights or the language of the computer. Two things stay: another version of a compression
library packs the same files into other bytes, and the AppImage holds libraries of the system that built it. `compare`
opens both files and says which of them it is. It starts nothing from inside a downloaded file.
docs/development/repeat-build.md is the guide.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import importlib.metadata
import io
import os
from pathlib import Path
import shutil
import stat
import struct
import subprocess
import sys
import tarfile
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'packaging')]

from proxy_workbench.base.branding import PRODUCT_VERSION        # noqa: E402

KINDS = ('source', 'wheel', 'extension', 'appimage')
#: Files get this date, as in the Android build: the first one that a ZIP can hold.
EPOCH = (1980, 1, 1, 0, 0, 0)
#: It writes its own version and some of the metadata into the wheel, so another one gives another file. As in release.yml.
SETUPTOOLS = '84.0.0'
#: What two builds of `twice` do not have in common. The folder and the time differ anyway.
CONDITIONS = ({'TZ': 'UTC', 'LC_ALL': 'C.UTF-8', 'PYTHONHASHSEED': '1'},
              {'TZ': 'Pacific/Kiritimati', 'LC_ALL': 'C', 'PYTHONHASHSEED': '2'})
SHOWN = 40


class BuildError(Exception):
    """Nothing was built, or two files cannot be compared."""


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


# ---- Building --------------------------------------------------------------------------------------------------------

def git_archive(*arguments):
    """The commit itself. No setting of this computer changes the ends of lines or the rights."""
    options = {'tar.umask': '0002', 'core.autocrlf': 'false', 'core.eol': 'lf', 'core.attributesFile': os.devnull}
    return subprocess.run(['git', *(part for item in options.items() for part in ('-c', '='.join(item))), 'archive', *arguments],
                          cwd=ROOT, check=True, stdout=subprocess.PIPE,
                          env=dict(os.environ, GIT_NO_LAZY_FETCH='1', GIT_NO_REPLACE_OBJECTS='1')).stdout


def snapshot(folder, names):
    """Copy these files and folders of the commit, or of the unpacked source archive, which has no Git."""
    folder.mkdir()
    if (ROOT / '.git').exists():
        with tarfile.open(fileobj=io.BytesIO(git_archive('--format=tar', 'HEAD', '--', *names))) as archive:
            archive.extractall(folder, filter='data')
        return
    for name in names:
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if (ROOT / name).is_dir():
            shutil.copytree(ROOT / name, target, ignore=shutil.ignore_patterns('__pycache__'))
        else:
            shutil.copyfile(ROOT / name, target)


def _unix_lines(files):
    """On Windows setuptools ends the lines of METADATA in the way of Windows. RECORD holds the checksum of that file."""
    for name in [name for name, data in files.items() if name.endswith('.dist-info/METADATA') and b'\r\n' in data]:
        old, new = files[name], files[name].replace(b'\r\n', b'\n')
        rows = [f'{name},sha256={base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).decode().rstrip("=")},{len(raw)}'.encode() for raw in (old, new)]
        record = name.removesuffix('METADATA') + 'RECORD'
        if files[record].count(rows[0]) != 1:
            raise BuildError('The list of files in the wheel does not name its METADATA')
        files[name], files[record] = new, files[record].replace(*rows)


def level_zip(path):
    """Write the files again in the same order, without the date, the rights and the system of this computer."""
    path = Path(path)
    with zipfile.ZipFile(path) as source:
        files = {item.filename: source.read(item) for item in source.infolist()}
    _unix_lines(files)
    with tempfile.TemporaryDirectory(dir=path.parent) as temporary:
        target = Path(temporary) / path.name
        with zipfile.ZipFile(target, 'x') as output:
            for name, data in files.items():
                item = zipfile.ZipInfo(name, EPOCH)
                item.create_system = 3
                item.external_attr = (stat.S_IFREG | 0o644) << 16
                item.compress_type = zipfile.ZIP_DEFLATED
                output.writestr(item, data)
        os.replace(target, path)
    return path


def build_source(into):
    path = into / f'proxy-workbench-v{PRODUCT_VERSION}.tar.gz'
    path.write_bytes(git_archive('--format=tar.gz', '--prefix=proxy-workbench/', 'HEAD'))
    return [path]


def build_wheel(into):
    import package_files

    found = importlib.metadata.version('setuptools')
    if found != SETUPTOOLS:
        raise BuildError(f'The wheel needs setuptools {SETUPTOOLS} and not {found}: python -m pip install setuptools=={SETUPTOOLS}')
    names = {path.relative_to(ROOT).as_posix() for path in package_files.files().values()}
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary).resolve() / 'source'
        snapshot(folder, ['pyproject.toml', 'README.md', 'LICENSE', 'proxy_workbench',
                          *sorted(name for name in names if not name.startswith('proxy_workbench/'))])
        subprocess.run([sys.executable, '-I', '-W', 'ignore', '-c', "from setuptools.build_meta import build_wheel; build_wheel('dist')"],
                       cwd=folder, check=True, stdout=subprocess.DEVNULL)
        wheel, = (folder / 'dist').glob('*.whl')
        return [Path(shutil.copyfile(level_zip(wheel), into / wheel.name))]


def build_extension(into):
    import build_extension as extension

    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary) / 'source'
        name = extension.DEFAULT_SOURCE_DIR.relative_to(ROOT).as_posix()
        snapshot(folder, [name])
        return [Path(extension.build_target(target, into, source_dir=folder / name)['zip']) for target in extension.TARGETS]


def build_appimage(into):
    """The image of the release, without starting it: build_appimage_release.py does that before it publishes one."""
    import build_appimage_release as release
    import build_linux_appimage as builder

    arch = release.machine()
    path = into / release.origin.appimage_name(PRODUCT_VERSION, release.RELEASE_ARCH[arch])
    with tempfile.TemporaryDirectory() as temporary:
        runtime = release.fetch_runtime(arch, temporary)
        builder.build_image(path, runtime, release.runtime_digest(runtime, arch))
    return [path]


def build(kinds, into):
    into = Path(into).absolute()
    into.mkdir(parents=True, exist_ok=True)
    made = [path for kind in kinds for path in globals()[f'build_{kind}'](into)]
    for path in made:
        print(f'{digest(path)}  {path.name}')
    return made


def twice(kinds, into):
    """Build in two folders, time zones, languages and rights. True when no file differs."""
    folders = [Path(into).absolute() / name for name in ('first', 'second-with-a-longer-name')]
    for folder, conditions, umask in zip(folders, CONDITIONS, (0o022, 0o077), strict=True):
        room = folder / 'temporary'
        room.mkdir(parents=True)
        subprocess.run([sys.executable, '-B', str(Path(__file__).resolve()), 'build', *kinds, '--into', str(folder / 'files')], check=True,
                       env={**os.environ, **conditions, 'TMPDIR': str(room)}, **({'umask': umask} if os.name == 'posix' else {}))
    first, second = ({path.name: path for path in (folder / 'files').iterdir()} for folder in folders)
    if first.keys() != second.keys():
        raise BuildError('The two builds made different files')
    return all([compare(first[name], second[name]) for name in sorted(first)])


# ---- Comparing -------------------------------------------------------------------------------------------------------

def _unpack_image(path, folder):
    """Unpack the file system of an AppImage without starting it. Returns the program in front of it."""
    with Path(path).open('rb') as stream:
        head = stream.read(64)
        if head[:4] != b'\x7fELF' or head[8:11] != b'AI\x02':
            raise BuildError(f'{Path(path).name} is not an AppImage')
        size = struct.unpack_from('<Q', head, 40)[0] + 64 * struct.unpack_from('<H', head, 60)[0]
        stream.seek(0)
        runtime = stream.read(size)
    if shutil.which('unsquashfs') is None:
        raise BuildError('Looking into an AppImage needs unsquashfs from the package squashfs-tools')
    subprocess.run(['unsquashfs', '-no-progress', '-offset', str(size), '-dest', str(folder), str(path)],
                   check=True, stdout=subprocess.DEVNULL)
    return runtime


def _program(path):
    """Every library and every module inside a program of PyInstaller."""
    from PyInstaller.archive.readers import CArchiveReader

    archive = CArchiveReader(str(path))
    for name, (*_, kind) in archive.toc.items():
        if name == 'base_library.zip':              # The part of Python that starts first. Its order used to be random.
            with zipfile.ZipFile(io.BytesIO(archive.extract(name))) as library:
                yield from ((f'{name}/{item}', library.read(item)) for item in library.namelist())
            continue
        if kind != 'z':
            yield name, archive.extract(name)
            continue
        modules = archive.open_embedded_archive(name)
        for module in modules.toc:
            yield f'{name}/{module}', modules.extract(module, raw=True) or b''


def inside(path, room):
    """{name in the file: digest of its contents}, or nothing for a kind of file that this program does not open."""
    path, found = Path(path), {}

    def add(name, data):
        if name in found:
            raise BuildError(f'{path.name} has two entries with the name {name}')
        found[name] = hashlib.sha256(data).hexdigest()

    if path.suffix in ('.whl', '.zip', '.apk'):
        with zipfile.ZipFile(path) as archive:
            for item in archive.infolist():
                add(item.filename, archive.read(item))
    elif path.name.endswith('.tar.gz'):
        with tarfile.open(path) as archive:
            for item in archive:
                facts = f'{item.type!r} {item.mode:o} {item.linkname}\n'.encode()
                add(item.name, facts + (archive.extractfile(item).read() if item.isfile() else b''))
    elif path.suffix == '.AppImage':
        add('(runtime)', _unpack_image(path, room))
        for file in sorted(room.rglob('*')):
            name = file.relative_to(room).as_posix()
            if file.is_symlink():
                add(name, os.readlink(file).encode())
            elif name == 'usr/bin/proxy-workbench' and importlib.util.find_spec('PyInstaller'):
                for part, data in _program(file):
                    add(f'{name}: {part}', data)
            elif file.is_file():
                add(name, file.read_bytes())
    return found


def compare(mine, published, *, contents=False):
    """True for the same bytes, with `contents` also for the same files in another packing. Prints what differs."""
    name = Path(published).name
    sums = digest(mine), digest(published)
    if sums[0] == sums[1]:
        print(f'SAME       {name}  {sums[0]}')
        return True
    with tempfile.TemporaryDirectory() as temporary:
        left, right = (inside(path, Path(temporary) / side) for path, side in ((mine, 'mine'), (published, 'published')))
    rows = [(item, 'not in the second file' if item not in right else 'not in the first file' if item not in left else 'different')
            for item in sorted(left.keys() | right.keys()) if left.get(item) != right.get(item)]
    if left and not rows:
        print(f'CONTENTS   {name}  All {len(left)} files inside are the same, only the packing differs.')
    else:
        print(f'DIFFERENT  {name}' + (f'  {len(rows)} of {len(left.keys() | right.keys())} files inside:' if rows else ''))
        for item, what in rows[:SHOWN]:
            print(f'    {item}  ({what})')
        if len(rows) > SHOWN:
            print(f'    and {len(rows) - SHOWN} more')
    print(f'    first   {sums[0]}\n    second  {sums[1]}')
    return bool(contents and left and not rows)


def versions(image):
    """The list for pip: what stood in the program. Python and the libraries of the system come as remarks."""
    import notices

    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary) / 'image'
        _unpack_image(image, folder)
        text = (folder / 'usr/share/licenses/proxy-workbench' / notices.licences.NAME).read_text(encoding='utf-8')
    table = text.partition('\nName | Version | License | Source\n')[2].partition('\n\n')[0]
    lines = []
    for name, version, _, source in (line.split(' | ') for line in table.splitlines()):
        if name.startswith(('Lists of ', 'AppImage runtime')):
            continue
        foreign = name == 'Python' or name in {row[1] for row in notices.SYSTEM}
        lines.append(f'# {name} {version} {source}' if foreign else f'{name}=={version}')
    if not lines:
        raise BuildError('This AppImage does not name its parts')
    return lines


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0], allow_abbrev=False)
    actions = parser.add_subparsers(dest='action', required=True)
    for action, text in (('build', 'build files of a release from this commit'), ('twice', 'build them two times and compare')):
        item = actions.add_parser(action, help=text)
        item.add_argument('kinds', nargs='+', choices=KINDS, metavar='KIND', help=', '.join(KINDS))
        item.add_argument('--into', type=Path, required=action == 'build', help='folder for the finished files')
    item = actions.add_parser('compare', help='compare your own file with the published one')
    item.add_argument('mine', type=Path)
    item.add_argument('published', type=Path)
    item.add_argument('--contents', action='store_true', help='accept the same files in another packing')
    item = actions.add_parser('versions', help='print the Python packages inside an AppImage')
    item.add_argument('image', type=Path)
    args = parser.parse_args(argv)
    try:
        if args.action == 'build':
            build(args.kinds, args.into)
        elif args.action == 'versions':
            print('\n'.join(versions(args.image)))
        elif args.action == 'compare':
            return 0 if compare(args.mine, args.published, contents=args.contents) else 1
        elif args.into:
            return 0 if twice(args.kinds, args.into) else 1
        else:
            with tempfile.TemporaryDirectory() as folder:
                return 0 if twice(args.kinds, folder) else 1
    except (BuildError, OSError, ValueError, RuntimeError, tarfile.TarError, zipfile.BadZipFile, subprocess.CalledProcessError) as error:
        print(f'{type(error).__name__}: {error}', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

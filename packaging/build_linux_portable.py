"""Build a new portable source folder or verify a reproducible ZIP."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import struct
import subprocess
import tarfile
import tempfile
import zipfile

from linux_portable import MANIFEST, verify_bundle

ROOT = Path(__file__).resolve().parents[1]
# Use only the shipped examples and public demo, never a user's gallery.
STATIC = {
    'LICENSE', 'requirements.txt', 'packaging/linux_portable.py', 'packaging/portable-source.md', 'proxy_workbench/openapi.json',
    'proxy_workbench/source-catalog.json', 'proxy_workbench/sources.json',
    'proxy_workbench/vpn-cores.json', 'proxy_workbench/data/exit-regions.json',
    'proxy_workbench/data/service_sets.json',
    'docs/demo.html', 'docs/demo.js', 'docs/demo.css', 'docs/privacy.md', 'docs/privacy.ru.md',
    'docs/assets/social-preview.png', 'examples/gallery/demo-public-api.json',
    'examples/gallery/demo-status-page.json', 'examples/gallery/service-basic.json',
    'examples/gallery/service-search.json',
}
SOURCE = re.compile(r'proxy_workbench/(?:[A-Za-z_]\w*\.py|ui/(?:i18n/)?[\w-]+\.(?:html|css|js))')


def bundle_name(name):
    if name == 'packaging/portable-source.md':
        return 'START.md'
    return name.replace('docs/', 'proxy_workbench/demo/').replace(
        'examples/gallery/', 'proxy_workbench/gallery/')


def sources():
    """Never traverse the working copy, even if it already has a profile."""
    archive = subprocess.run(
        ['git', 'archive', '--format=tar', 'HEAD', '--', 'proxy_workbench', *sorted(STATIC)],
        cwd=ROOT, env=dict(os.environ, GIT_NO_LAZY_FETCH='1', GIT_NO_REPLACE_OBJECTS='1'),
        check=True, stdout=subprocess.PIPE).stdout
    files = {}
    with tarfile.open(fileobj=io.BytesIO(archive), mode='r:') as reader:
        for member in reader:
            name = member.name
            if name not in STATIC and not SOURCE.fullmatch(name):
                continue
            if not member.isfile():
                raise ValueError(f'not a regular source file: {name}')
            files[bundle_name(name)] = reader.extractfile(member).read()
    # Read the launcher from the same commit, never from the working tree.
    launcher = files.get('packaging/linux_portable.py', b'')
    if launcher.count(b'BUNDLED = False') != 1:
        raise ValueError('incompatible portable launcher')
    files['packaging/linux_portable.py'] = launcher.replace(b'BUNDLED = False', b'BUNDLED = True')
    return files


def manifest_for(files):
    hashes = {name: hashlib.sha256(content).hexdigest() for name, content in files.items()}
    return (json.dumps(hashes, indent=2, sort_keys=True) + '\n').encode()


def build(destination):
    files = sources()
    destination.mkdir(mode=0o700)  # exclusive, with an existing parent
    for name, content in sorted(files.items()):
        path = destination / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('xb') as stream:
            stream.write(content)
    manifest = manifest_for(files)
    with (destination / MANIFEST).open('xb') as stream:
        stream.write(manifest)
    return verify_bundle(destination, hashlib.sha256(manifest).hexdigest())


ZIP_ROOT = 'Proxy Workbench/'
MAX_ARCHIVE = 32 << 20
MAX_MEMBER = 4 << 20
MAX_ENTRIES = 512
REQUIRED = {bundle_name(name) for name in STATIC} | {
    'proxy_workbench/__init__.py', 'proxy_workbench/__main__.py',
    'proxy_workbench/ui/index.html', 'proxy_workbench/ui/app.js',
}


def archive_bytes(files):
    """Stored members keep the output independent of the installed compressor."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', allowZip64=False) as archive:
        for name, data in sorted(files.items()):
            info = zipfile.ZipInfo(ZIP_ROOT + name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | 0o600) << 16
            archive.writestr(info, data)
    return buffer.getvalue()


def inspect_zip(data, expected=None):
    if not 22 <= len(data) <= MAX_ARCHIVE:
        raise ValueError('invalid ZIP size')
    digest = hashlib.sha256(data).hexdigest()
    if expected is not None and digest != expected.lower():
        raise ValueError('ZIP SHA-256 mismatch')
    # Bound the central directory before zipfile allocates its entry table.
    # This format never needs multiple disks, comments or a ZIP64 locator.
    magic, disk, start, count, total, size, offset, comment = struct.unpack_from('<4s4H2LH', data, -22)
    if (magic != b'PK\x05\x06' or disk or start or comment or count != total
            or not 1 <= count <= MAX_ENTRIES or size > 128 * 1024
            or offset + size != len(data) - 22 or data[-42:-38] == b'PK\x06\x07'):
        raise ValueError('invalid portable ZIP directory')
    files = {}
    seen = set()
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if len(archive.infolist()) != count:
            raise ValueError('incorrect ZIP entry count')
        for info in archive.infolist():
            name = info.orig_filename.removeprefix(ZIP_ROOT)
            if (info.orig_filename != ZIP_ROOT + name or name.casefold() in seen
                    or not (name == MANIFEST or name in REQUIRED or SOURCE.fullmatch(name))):
                raise ValueError('unexpected or duplicate ZIP path')
            seen.add(name.casefold())
            if (info.compress_type != zipfile.ZIP_STORED or info.flag_bits
                    or info.file_size != info.compress_size or info.file_size > MAX_MEMBER
                    or info.external_attr != (stat.S_IFREG | 0o600) << 16):
                raise ValueError('unsafe ZIP member or size')
            files[name] = archive.read(info)
    # Derive the manifest from the checked ZIP members. Never parse names
    # from an untrusted manifest or use them as paths.
    manifest = files.pop(MANIFEST, None)
    if not REQUIRED.issubset(files) or manifest != manifest_for(files):
        raise ValueError('missing files or incorrect ZIP manifest')
    # Reject extra data, local/central header disagreements and alternate
    # encodings. Only this builder's canonical byte layout is accepted.
    if archive_bytes({**files, MANIFEST: manifest}) != data:
        raise ValueError('noncanonical portable ZIP')
    return dict(files=len(files), bytes=len(data), zip_sha256=digest,
                manifest_sha256=hashlib.sha256(manifest).hexdigest())


def verify_zip(path, expected=None):
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError('the ZIP must be a regular file')
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_ARCHIVE:
            raise ValueError('invalid ZIP file or size')
        return inspect_zip(stream.read(MAX_ARCHIVE + 1), expected)


def build_zip(destination):
    files = sources()
    files[MANIFEST] = manifest_for(files)
    with tempfile.NamedTemporaryFile(dir=destination.parent, prefix='.portable-') as staged:
        os.fchmod(staged.fileno(), 0o600)
        staged.write(archive_bytes(files))
        staged.flush()
        os.fsync(staged.fileno())
        receipt = verify_zip(Path(staged.name))
        # Publish only a verified file. link() refuses an existing name
        # atomically, including a dangling symlink or a concurrent creator.
        os.link(staged.name, destination)
        return receipt


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--into', type=Path, help='new folder in a trusted directory')
    mode.add_argument('--zip', type=Path, help='new portable ZIP in a trusted directory')
    mode.add_argument('--verify-zip', type=Path, help='verify a portable ZIP without extracting')
    parser.add_argument('--sha256', help='trusted SHA-256 of the entire ZIP for --verify-zip')
    args = parser.parse_args()
    if args.sha256 is not None and not args.verify_zip:
        parser.error('--sha256 requires --verify-zip')
    try:
        if args.verify_zip:
            result = verify_zip(args.verify_zip, args.sha256)
        elif args.zip:
            result = build_zip(args.zip)
        else:
            result = build(args.into)
        print(json.dumps(result, indent=2))
    except (OSError, ValueError, subprocess.CalledProcessError, tarfile.TarError,
            zipfile.BadZipFile, zipfile.LargeZipFile, struct.error, NotImplementedError) as exc:
        parser.error(str(exc))

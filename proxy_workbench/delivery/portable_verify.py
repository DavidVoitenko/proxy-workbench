"""Canonical portable source ZIP format. Also a standalone standard-library verifier."""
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
import zipfile


MANIFEST = 'portable-sha256.json'
ZIP_ERRORS = (ValueError, zipfile.BadZipFile, zipfile.LargeZipFile, struct.error, NotImplementedError)


class DigestMismatch(ValueError):
    """The supplied archive is not the one pinned by the caller."""


# Use only the shipped examples and public demo, never a user's gallery.
CHECKSUMS = {'docs/checksums-v3.2.0.txt', 'docs/checksums-v3.1.0.txt'}
STATIC = CHECKSUMS | {
    'LICENSE', 'requirements.txt', 'packaging/linux_portable.py', 'packaging/portable-source.md', 'proxy_workbench/openapi.json',
    'proxy_workbench/source-catalog.json', 'proxy_workbench/sources.json', 'proxy_workbench/contributors.json',
    'proxy_workbench/vpn-cores.json', 'proxy_workbench/data/exit-regions.json',
    'proxy_workbench/data/service_sets.json', 'proxy_workbench/data/dns-regions.json',
    'proxy_workbench/data/whats-new.json',
    'proxy_workbench/tray/app-icon.png', 'proxy_workbench/tray/tray-icon.png', 'proxy_workbench/tray/countries.json',
    'proxy_workbench/unblock/public_sources.json', 'proxy_workbench/unblock/whitelist_data.json',
    'proxy_workbench/unblock/seed_servers.json',
    'docs/demo.html', 'docs/demo.js', 'docs/demo.css', 'docs/privacy.md', 'docs/privacy.ru.md',
    'docs/checksums-v3.3.0.txt', 'docs/assets/social-preview.png', 'examples/gallery/demo-public-api.json',
    'examples/gallery/demo-status-page.json', 'examples/gallery/service-basic.json',
    'examples/gallery/service-search.json',
}
# Python belongs to the package or to one of its folders, never to its resources.
SOURCE = re.compile(r'proxy_workbench/(?:(?!(?:data|demo|gallery|guides|tray|ui)/)(?:[a-z][a-z0-9_]*/){0,3}[A-Za-z_]\w*\.py|'
                    r'guides/[a-z]{2}\.xz|ui/(?:i18n/)?[\w-]+\.(?:html|css|js)|ui/art/[\w-]+\.(?:webp|svg))')


def bundle_name(name):
    if name == 'packaging/portable-source.md':
        return 'START.md'
    return name.replace('docs/', 'proxy_workbench/demo/').replace(
        'examples/gallery/', 'proxy_workbench/gallery/')


def manifest_for(files):
    hashes = {name: hashlib.sha256(content).hexdigest() for name, content in files.items()}
    return (json.dumps(hashes, indent=2, sort_keys=True) + '\n').encode()


ZIP_ROOT = 'Proxy Workbench/'
# These bound the memory used for an untrusted file. With the `unblock` package an archive has
# over 920 members, almost 32 MiB and an 87 KiB directory, so the first limits (1024 members,
# 32 MiB and 128 KiB) left no room. Verifiers up to 3.3.3 still have them and refuse newer files.
MAX_ARCHIVE = 64 << 20
MAX_MEMBER = 4 << 20
MAX_ENTRIES = 2048
MAX_DIRECTORY = 256 << 10
REQUIRED = {bundle_name(name) for name in STATIC} | {
    'proxy_workbench/__init__.py', 'proxy_workbench/__main__.py',
    'proxy_workbench/ui/index.html', 'proxy_workbench/ui/app.js',
}
#: Data that older bundles lack, with the module that reads it. One without the other is damage.
ADDED = {
    'proxy_workbench/contributors.json': 'proxy_workbench/web/project_desk.py',
    'proxy_workbench/data/dns-regions.json': 'proxy_workbench/network/dns/system.py',
    'proxy_workbench/data/whats-new.json': 'proxy_workbench/web/assets.py',
    'proxy_workbench/unblock/public_sources.json': 'proxy_workbench/unblock/nodes/public_nodes.py',
    'proxy_workbench/unblock/whitelist_data.json': 'proxy_workbench/unblock/ways/whitelist.py',
    'proxy_workbench/unblock/seed_servers.json': 'proxy_workbench/unblock/nodes/seed.py',
    'proxy_workbench/demo/checksums-v3.3.0.txt': 'proxy_workbench/unblock/sharing/handoff.py',
    # The tray is older than its own files, so a module of the same release stands for each of them here.
    'proxy_workbench/tray/countries.json': 'proxy_workbench/unblock/service/controls/visited.py',
    'proxy_workbench/tray/app-icon.png': 'proxy_workbench/unblock/sharing/handoff.py',
    'proxy_workbench/tray/tray-icon.png': 'proxy_workbench/unblock/sharing/handoff.py',
    # Older menus know no names of countries.
    'proxy_workbench/tray/countries.json': 'proxy_workbench/unblock/service/controls/visited.py',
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
        raise DigestMismatch('ZIP SHA-256 mismatch')
    # Bound the central directory before zipfile allocates its entry table.
    # This format never needs multiple disks, comments or a ZIP64 locator.
    magic, disk, start, count, total, size, offset, comment = struct.unpack_from('<4s4H2LH', data, -22)
    if (magic != b'PK\x05\x06' or disk or start or comment or count != total
            or not 1 <= count <= MAX_ENTRIES or size > MAX_DIRECTORY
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
    # Earlier bundles predate the offline check and have neither list.
    lists = {bundle_name(name) for name in CHECKSUMS}
    required = REQUIRED if lists.intersection(files) else REQUIRED - lists
    required = required - {name for name, module in ADDED.items() if module not in files}
    folders = {name.rpartition('/')[0] for name in files
               if name.startswith('proxy_workbench/') and name.endswith('.py')}
    required = required | {folder + '/__init__.py' for folder in folders}
    if not required.issubset(files) or manifest != manifest_for(files):
        raise ValueError('missing files or incorrect ZIP manifest')
    # Reject extra data, local/central header disagreements and alternate
    # encodings. Only this builder's canonical byte layout is accepted.
    if archive_bytes({**files, MANIFEST: manifest}) != data:
        raise ValueError('noncanonical portable ZIP')
    return dict(files=len(files), bytes=len(data), zip_sha256=digest,
                manifest_sha256=hashlib.sha256(manifest).hexdigest())


def verify_zip(path, expected=None):
    before = path.lstat()
    if (not stat.S_ISREG(before.st_mode) or before.st_nlink != 1
            or getattr(before, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise ValueError('the ZIP must be a regular file')
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0)
    with os.fdopen(os.open(path, flags), 'rb') as stream:
        info = os.fstat(stream.fileno())
        if not os.path.samestat(info, before) or info.st_size > MAX_ARCHIVE:
            raise ValueError('invalid ZIP file or size')
        result = inspect_zip(stream.read(MAX_ARCHIVE + 1), expected)
        after = path.lstat()
        # Compare change times within the same API on Windows.
        closing_info = os.fstat(stream.fileno())
        if (not os.path.samestat(info, after) or info.st_size != after.st_size
                or info.st_mtime_ns != after.st_mtime_ns or before.st_ctime_ns != after.st_ctime_ns
                or info.st_ctime_ns != closing_info.st_ctime_ns):
            raise ValueError('ZIP changed during verification')
        return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--verify-zip', type=Path, required=True)
    parser.add_argument('--sha256', required=True, help='independently trusted SHA-256 of the entire ZIP')
    args = parser.parse_args()
    if not re.fullmatch('[a-fA-F0-9]{64}', args.sha256):
        parser.error('expected a SHA-256 digest')
    try:
        print(json.dumps(verify_zip(args.verify_zip, args.sha256), indent=2))
    except (OSError, *ZIP_ERRORS) as exc:
        parser.error(str(exc))

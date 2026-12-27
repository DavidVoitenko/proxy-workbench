"""Finish two --prepare-release builds and compare exactly what the signer will read."""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import re
import runpy
import stat
import struct
import tempfile
import zipfile


ROOT = Path(__file__).resolve().parents[1]
RELEASE = runpy.run_path(str(ROOT / 'native/android-vpn/release/release.py'))
MAX_APK = 256 * 1024**2
EPOCH = (1980, 1, 1, 0, 0, 0)


def _regular(path, limit):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or not 0 < info.st_size <= limit:
        raise ValueError('expected a bounded, regular build input')


def _build(root, marker):
    path = root / marker
    _regular(path, 4096)
    with path.open('rb') as stream:
        raw = stream.read(4097)
    if len(raw) > 4096 or raw.count(b'\n') != 1 or not raw.endswith(b'\n'):
        raise ValueError('invalid build path')
    build = Path(raw[:-1].decode('utf-8'))
    if (build.parent != root or not re.fullmatch(r'build\.[a-zA-Z0-9]{8}', build.name)
            or not stat.S_ISDIR(build.lstat().st_mode)):
        raise ValueError('expected a private build under OUT_DIR')
    return build


def _entry(name, compression, offset):
    item = zipfile.ZipInfo(name, EPOCH)
    item.create_system = 3
    mode = 0o755 if name.startswith('lib/') and name.endswith('.so') else 0o644
    item.external_attr = (stat.S_IFREG | mode) << 16
    item.compress_type = compression
    if compression == zipfile.ZIP_STORED:
        # Android maps resources.arsc directly. Use the Android alignment extra field.
        start = offset + 30 + len(name.encode('utf-8'))
        if start % 4:
            padding = -(start + 6) % 4
            item.extra = struct.pack('<HHH', 0xD935, 2 + padding, 4) + bytes(padding)
    return item


def normalize(apk, expected):
    """Only ZIP metadata changes. Never extract entries or accept unexpected paths."""
    _regular(apk, MAX_APK)
    with tempfile.TemporaryDirectory(dir=apk.parent) as temp:
        target = Path(temp) / apk.name
        hashes = {}
        with zipfile.ZipFile(apk) as source, zipfile.ZipFile(target, 'x', allowZip64=False) as output:
            if (set(source.namelist()) != expected or len(source.infolist()) != len(expected)
                    or sum(item.file_size for item in source.infolist()) > 2 * MAX_APK
                    or source.getinfo('resources.arsc').compress_type != zipfile.ZIP_STORED):
                raise ValueError('unexpected APK contents')
            for name in sorted(expected):
                old = source.getinfo(name)
                if (old.orig_filename != name or old.flag_bits & 1 or old.file_size > MAX_APK
                        or old.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)):
                    raise ValueError('unexpected APK entry')
                item = _entry(name, old.compress_type, output.fp.tell())
                digest = hashlib.sha256()
                with source.open(old) as reader, output.open(item, 'w') as writer:
                    while block := reader.read(1024**2):
                        digest.update(block)
                        writer.write(block)
                if item.file_size != old.file_size:
                    raise ValueError('truncated APK entry')
                hashes[name] = digest.digest()
        _regular(target, MAX_APK)
        with zipfile.ZipFile(target) as saved:
            for name, digest in hashes.items():
                with saved.open(name) as stream:
                    if hashlib.file_digest(stream, 'sha256').digest() != digest:
                        raise ValueError('APK payload changed')
            table = saved.getinfo('resources.arsc')
            saved.fp.seek(table.header_offset + 26)
            lengths = struct.unpack('<HH', saved.fp.read(4))
            if (saved.fp.tell() + sum(lengths)) % 4:
                raise ValueError('unaligned resources')
        os.replace(target, apk)
    with apk.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def compare(root):
    first, second = (_build(root, name) for name in ('first-build-path', 'release-build-path'))
    if first.samefile(second):
        raise ValueError('expected two separate builds')
    left, right = RELEASE['inputs'](first), RELEASE['inputs'](second)
    if left.keys() != right.keys() or left.keys() != RELEASE['ABIS'].keys():
        raise ValueError('missing Android architecture')
    for kind in sorted(left):
        expected = RELEASE['contents'](kind)
        digest = normalize(left[kind], expected)
        if normalize(right[kind], expected) != digest:
            raise ValueError(f'unsigned APKs differ for {kind}')
        print(f'{kind}  {digest}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out_dir', type=Path)
    compare(parser.parse_args().out_dir)

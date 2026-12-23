"""Pack verified local wheels and the Windows x64 CPython embeddable distribution."""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import re
import stat
import struct
import sys
import sysconfig
import tempfile
import zipfile
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'packaging'), str(ROOT)]

import build_portable as portable
import offline_index
import verify_wheel
from proxy_workbench import __version__
from proxy_workbench.delivery import portable_verify as manifest, portable_wheels as wheels

LAUNCHER = 'embedded_launcher.py'
MAX_FILES = 16384


def _host_python():
    # The lock resolver evaluates environment markers, extras and ABI tags
    # against this interpreter. Never resolve a Windows kit as a foreign host.
    if (sys.implementation.name != 'cpython' or sys.platform != 'win32'
            or sysconfig.get_platform() != 'win-amd64' or sysconfig.get_config_var('Py_GIL_DISABLED')
            or sysconfig.get_config_var('Py_DEBUG') or sys.version_info[:2] not in ((3, 13), (3, 14))
            or sys.version_info.releaselevel != 'final'):
        raise ValueError('build with regular CPython 3.13 or 3.14 on Windows x64')
    return platform.python_version()


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _members(raw):
    """Read plain ZIP entries into memory. No input path is ever extracted."""
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        entries = archive.infolist()
        if len(entries) > 8192 or sum(e.file_size for e in entries) > wheels.MAX_TOTAL:
            raise ValueError('oversized ZIP')
        seen = set()
        for item in entries:
            name = item.orig_filename.removesuffix('/')
            parts = name.split('/')
            kind = stat.S_IFMT(item.external_attr >> 16)
            if (item.orig_filename != item.filename or item.flag_bits & 1
                    or item.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                    or kind not in (0, stat.S_IFDIR if item.is_dir() else stat.S_IFREG)
                    or item.external_attr & stat.FILE_ATTRIBUTE_REPARSE_POINT
                    or item.file_size > wheels.MAX_WHEEL or len(name) > 200
                    or any(not re.fullmatch(r'[A-Za-z0-9_+@. -]+', p) or p.endswith((' ', '.'))
                           or p.startswith(' ') or re.fullmatch(
                               r'CON|PRN|AUX|NUL|(?:COM|LPT)[0-9]', p.partition('.')[0].rstrip(), re.I)
                           for p in parts)
                    or name.lower() in seen):
                raise ValueError('unsafe or duplicate Windows ZIP member')
            seen.add(name.lower())
            if not item.is_dir():
                yield name, archive.read(item)


def _pe(content, subsystem=None):
    info = portable.pe_info(content[:portable.PE_HEAD])
    if not info or info[0] != portable.PE_MACHINE_AMD64 or (subsystem and info[1] != subsystem):
        raise ValueError('unexpected Windows x64 binary or subsystem')
    offset = struct.unpack_from('<I', content, 0x3c)[0]
    flags, magic = struct.unpack_from('<HH', content, offset + 22)
    if magic != 0x20b or not flags & 2 or bool(flags & 0x2000) != (subsystem is None):
        raise ValueError('expected PE32+ application or DLL')


def _runtime(runtime, expected, version):
    if runtime.name != f'python-{version}-embed-amd64.zip':
        raise ValueError('use the matching official python-<version>-embed-amd64.zip')
    raw = wheels._read(runtime, wheels.MAX_WHEEL)
    if _sha(raw) != expected.lower():
        raise ValueError('CPython SHA-256 mismatch')
    stem = 'python' + ''.join(version.split('.')[:2])
    pth, stdlib = stem + '._pth', stem + '.zip'
    programs = {'python.exe': 'windows-console', 'pythonw.exe': 'windows-gui'}
    required = {pth, stdlib, 'LICENSE.txt', *programs, stem + '.dll', 'python3.dll',
                '_ssl.pyd', '_socket.pyd', '_sqlite3.pyd', '_ctypes.pyd', 'sqlite3.dll'}
    files = {}
    for name, data in _members(raw):
        if '/' in name or not data:
            raise ValueError('unexpected CPython archive layout')
        if name in programs:
            _pe(data, programs[name])
        elif name.lower().endswith(('.dll', '.pyd')):
            _pe(data)
        elif name not in required and name != 'python.cat':
            raise ValueError('unexpected CPython archive file')
        files[name] = data
    if not required <= files.keys():
        raise ValueError('incomplete CPython runtime')
    modules = {name for name, data in _members(files[stdlib]) if data}
    if not {'encodings/__init__.pyc', 'sqlite3/__init__.pyc'} <= modules:
        raise ValueError('missing CPython standard library')
    # No import site, inherited paths, executable .pth lines or user site.
    files[pth] = f'{stdlib}\r\n.\r\nLib\r\n'.encode('ascii')
    return files


def _dependencies(folder, expected, roots):
    folder = wheels._check_path(folder)
    lock = wheels._read(folder / wheels.LOCK, wheels.MAX_TEXT)
    if _sha(lock) != expected.lower():
        raise ValueError('wheel lock SHA-256 mismatch')
    payload, report = wheels._resolve(folder, roots)
    if (payload[wheels.LOCK] != lock or report['lock_sha256'] != expected.lower()
            or payload[wheels.ROOTS] != wheels._read(folder / wheels.ROOTS, wheels.MAX_TEXT)
            or set(os.listdir(folder)) != payload.keys()):
        raise ValueError('wheel kit mismatch')
    del payload[wheels.LOCK], payload[wheels.ROOTS]
    return payload


def _install(files, packages, application):
    # Only ordinary wheels requiring a direct purelib/platlib copy are
    # supported. Fail closed on installers, startup hooks or file collisions.
    paths = {}
    expanded = sum(map(len, files.values()))
    cores = portable.pinned_core_digests()
    for filename, raw in packages.items():
        dist_info = '-'.join(filename.split('-')[:2]) + '.dist-info'
        for name, data in _members(raw):
            top = name.partition('/')[0]
            key = name.lower()
            if (top.lower().endswith('.data') or (top.lower().endswith('.dist-info') and top != dist_info)
                    or key.endswith(('.pth', '._pth', '.pyc', '.exe', '.bat', '.cmd', '.ps1'))
                    or top.lower().split('.')[0] in ('sitecustomize', 'usercustomize')
                    or (filename == application and top not in ('proxy_workbench', dist_info))
                    or (filename != application and top.lower().split('.')[0] == 'proxy_workbench')):
                raise ValueError('unsupported wheel layout')
            if _sha(data) in cores:
                raise ValueError('external VPN core in wheel')
            if key.endswith(('.dll', '.pyd')):
                if filename.endswith('-any.whl'):
                    raise ValueError('native binary in a platform independent wheel')
                _pe(data)
            parts = name.split('/')
            for n in range(1, len(parts) + 1):
                prefix = '/'.join(parts[:n])
                entry = prefix, n == len(parts)
                prior = paths.setdefault(prefix.lower(), entry)
                if prior != entry or 'Lib/' + prefix in files:
                    raise ValueError('conflicting Windows wheel paths')
            expanded += len(data)
            if expanded > wheels.MAX_TOTAL or len(files) >= MAX_FILES:
                raise ValueError('expanded kit too large')
            files['Lib/' + name] = data
        if 'Lib/' + dist_info + '/RECORD' not in files:
            raise ValueError('unexpected wheel metadata directory')


def _cmd(executable, args=''):
    return ('@echo off\r\nsetlocal DisableDelayedExpansion\r\n'
            f'"%~dp0{executable}" -IB "%~dp0{LAUNCHER}"{args}\r\n'
            'exit /b %errorlevel%\r\n').encode('ascii')


def build(*, runtime, runtime_sha256, wheel, wheel_sha256, wheelhouse, lock_sha256, out,
          include_preview=False):
    version = _host_python()
    out = wheels._check_path(out)
    destination = out / f'proxy-workbench-{__version__}-windows-x64-embedded.zip'
    if os.path.lexists(destination):
        raise FileExistsError('embedded ZIP already exists')
    if out.is_relative_to(wheels._check_path(wheelhouse)):
        raise ValueError('use a separate output directory')
    files = _runtime(runtime, runtime_sha256, version)
    app, roots = offline_index._application(wheel, wheel_sha256, include_preview)
    verify_wheel.verify(io.BytesIO(app))
    dependencies = _dependencies(wheelhouse, lock_sha256, roots)
    _install(files, {wheel.name: app, **dependencies}, wheel.name)
    if 'Lib/proxy_workbench/desktop/updates/portable_profile.py' not in files:
        raise ValueError('missing portable profile support')
    files[portable.MARKER] = portable._marker_bytes(0)
    files[LAUNCHER] = wheels._read(ROOT / 'packaging' / LAUNCHER, wheels.MAX_TEXT)
    files['START.cmd'] = _cmd('pythonw.exe')
    files['proxy-workbench-cli.cmd'] = _cmd('python.exe', ' %*')
    files[manifest.MANIFEST] = manifest.manifest_for(files)
    payload = manifest.archive_bytes(files)
    digest = _sha(payload)
    # Hard-link a closed, read-back verified file. Never replace a previous ZIP.
    with tempfile.TemporaryDirectory(dir=out, prefix='.embedded-') as name:
        staged = Path(name) / 'payload.zip'
        with staged.open('xb') as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        del payload
        with staged.open('rb') as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest() != digest:
                raise ValueError('staged ZIP digest mismatch')
        os.link(staged, destination)
    return dict(ok=True, zip=destination.name, zip_sha256=digest, version=__version__,
                python=version, runtime_sha256=runtime_sha256.lower(), wheel_sha256=wheel_sha256.lower(),
                lock_sha256=lock_sha256.lower(), dependency_wheels=len(dependencies),
                manifest_sha256=_sha(files[manifest.MANIFEST]), files=len(files), archive_signed=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for name in ('runtime', 'wheel', 'wheelhouse', 'out'):
        parser.add_argument('--' + name, type=Path, required=True)
    for name in ('runtime', 'wheel', 'lock'):
        parser.add_argument('--' + name + '-sha256', required=True)
    parser.add_argument('--include-preview', action='store_true')
    try:
        result = build(**vars(parser.parse_args(argv)))
    except (OSError, ValueError, RuntimeError, csv.Error, zlib.error, zipfile.BadZipFile) as exc:
        parser.exit(1, f'embedded build failed: {exc}\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()

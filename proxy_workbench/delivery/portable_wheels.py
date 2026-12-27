"""Offline, host-compatible wheel selection and hash-locked handover.

Only metadata and RECORD hashes are read. Wheels are never extracted,
imported or installed. No index, subprocess, resolver or download is used.
"""
from __future__ import annotations

import argparse
import base64
import csv
from email.parser import BytesParser
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import re
import stat
import sys
import zipfile
import zlib


class WheelError(ValueError):
    """Stable diagnostics, without paths or wheel metadata."""


LOCK = 'requirements.lock'
ROOTS = 'requirements.txt'
MAX_WHEEL = 64 << 20
MAX_TOTAL = 256 << 20
MAX_TEXT = 64 << 10


def _pep():
    # Use the caller's existing PEP 440/508 and wheel tag support. Do not
    # depend on pip's installer or on anything from the supplied directory.
    try:
        from packaging import requirements, specifiers, tags, utils, version
    except ImportError:
        try:
            from pip._vendor.packaging import requirements, specifiers, tags, utils, version
        except ImportError:
            raise WheelError('wheel_parser_unavailable') from None
    return requirements, specifiers, tags, utils, version


def _check_path(path):
    if str(path).startswith(('//', '\\\\')) or '..' in path.parts:
        raise WheelError('unsafe_path')
    path = path.absolute()
    if sys.platform == 'darwin' and path.parts[1:2] in (('tmp',), ('var',)):
        path = Path('/private', *path.parts[1:])
    for part in (*reversed(path.parents), path):
        info = part.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise WheelError('unsafe_path')
    return path


def _read(path, limit):
    path = _check_path(path)
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
        raise WheelError('unsafe_path')
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0)
    with os.fdopen(os.open(path, flags), 'rb') as stream:
        info = os.fstat(stream.fileno())
        if not os.path.samestat(info, before) or not 0 < info.st_size <= limit:
            raise WheelError('wheel_kit_size')
        raw = stream.read(info.st_size + 1)
        after = path.lstat()
        # Compare change times within the same API on Windows.
        closing_info = os.fstat(stream.fileno())
        if (len(raw) != info.st_size or not os.path.samestat(after, info)
                or after.st_mtime_ns != info.st_mtime_ns or after.st_size != info.st_size
                or before.st_ctime_ns != after.st_ctime_ns
                or info.st_ctime_ns != closing_info.st_ctime_ns):
            raise WheelError('changed_file')
        return raw


def _read_member(archive, entry, limit):
    """Read a ZIP member bounded by both its declared size and `limit`."""
    bound = min(entry.file_size, limit)
    with archive.open(entry) as stream:
        data = stream.read(bound + 1)
    if len(data) > limit:
        raise WheelError('wheel_kit_size')
    if len(data) != entry.file_size:
        raise WheelError('invalid_wheel')
    return data


def _wheel_metadata(content):
    """Check all ordinary files against the wheel's own RECORD, including metadata."""
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        entries = archive.infolist()
        if len(entries) > 8192 or sum(e.file_size for e in entries) > MAX_TOTAL:
            raise WheelError('wheel_kit_size')
        files = {}
        for entry in entries:
            name = entry.orig_filename
            if (name != entry.filename or '\\' in name or ':' in name
                    or any(part in ('', '.', '..') for part in name.removesuffix('/').split('/'))
                    or entry.flag_bits & 1 or stat.S_ISLNK(entry.external_attr >> 16)
                    or entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)):
                raise WheelError('unsafe_wheel_member')
            if not entry.is_dir():
                if name in files or entry.file_size > MAX_WHEEL:
                    raise WheelError('invalid_wheel')
                files[name] = entry
        records = [name for name in files if name.endswith('.dist-info/RECORD') and name.count('/') == 1]
        if len(records) != 1 or files[records[0]].file_size > 2 << 20:
            raise WheelError('invalid_wheel_record')
        record = records[0]
        prefix = record.rpartition('/')[0] + '/'
        checked = set()
        total_unpacked = 0
        record_text = _read_member(archive, files[record], 2 << 20).decode('utf-8')
        for row in csv.reader(io.StringIO(record_text)):
            if len(row) != 3 or row[0] not in files or row[0] in checked:
                raise WheelError('invalid_wheel_record')
            name, digest, size = row
            checked.add(name)
            if name == record and not digest and not size:
                continue
            entry = files[name]
            hasher = hashlib.sha256()
            actual_size = 0
            with archive.open(entry) as stream:
                while chunk := stream.read(65536):
                    actual_size += len(chunk)
                    total_unpacked += len(chunk)
                    if actual_size > MAX_WHEEL or total_unpacked > MAX_TOTAL:
                        raise WheelError('wheel_kit_size')
                    if actual_size > entry.file_size:
                        raise WheelError('invalid_wheel')
                    hasher.update(chunk)
            if actual_size != entry.file_size:
                raise WheelError('invalid_wheel')
            actual = hasher.digest()
            encoded = base64.urlsafe_b64encode(actual).decode().rstrip('=')
            if digest != 'sha256=' + encoded or size != str(entry.file_size):
                raise WheelError('wheel_record_mismatch')
        if checked != files.keys():
            raise WheelError('invalid_wheel_record')
        result = []
        for suffix in ('METADATA', 'WHEEL'):
            name = prefix + suffix
            if name not in files or files[name].file_size > 1 << 20:
                raise WheelError('invalid_wheel')
            result.append(BytesParser().parsebytes(_read_member(archive, files[name], 1 << 20), headersonly=True))
        return result


def _select(folder, roots):
    requirements, specifiers, tags, utils, version = _pep()
    supported = set(tags.sys_tags())
    available = {}
    for path in folder.glob('*.whl'):
        if not re.fullmatch(r'[A-Za-z0-9._+-]{1,240}\.whl', path.name):
            continue
        name, release, _, wheel_tags = utils.parse_wheel_filename(path.name)
        available.setdefault(name, []).append((path, release, wheel_tags))

    pending = []
    for line in roots.decode('ascii').splitlines():
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        req = requirements.Requirement(line)
        if (req.url or req.marker or len(req.specifier) != 1 or next(iter(req.specifier)).operator != '=='
                or '*' in str(req.specifier)):
            raise WheelError('exact_python_pins_required')
        pending.append(req)
    if not pending or len(pending) > 128:
        raise WheelError('exact_python_pins_required')
    # Retain exact pins only. User comments can contain private paths.
    roots = ('\n'.join(str(req) for req in pending) + '\n').encode('ascii')
    selected, expanded = {}, set()
    total = 0
    while pending:
        req = pending.pop()
        name = utils.canonicalize_name(req.name)
        if name not in selected:
            candidates = available.get(name, [])
            if not candidates:
                raise WheelError('wheel_missing')
            matching = [item for item in candidates if item[1] in req.specifier]
            usable = [item for item in matching if item[2] & supported]
            if not matching:
                raise WheelError('wheel_version_conflict')
            if not usable:
                raise WheelError('wheel_incompatible')
            if len(usable) != 1:
                raise WheelError('wheel_ambiguous')
            path, release, wheel_tags = usable[0]
            raw = _read(path, MAX_WHEEL)
            total += len(raw)
            if total > MAX_TOTAL or len(selected) >= 128:
                raise WheelError('wheel_kit_size')
            meta, wheel = _wheel_metadata(raw)
            actual_tags = set().union(*(tags.parse_tag(t) for t in wheel.get_all('Tag', [])))
            if (utils.canonicalize_name(meta.get('Name', '')) != name
                    or version.Version(meta.get('Version', '')) != release or wheel_tags != actual_tags):
                raise WheelError('wheel_identity_mismatch')
            if platform.python_version() not in specifiers.SpecifierSet(meta.get('Requires-Python', '')):
                raise WheelError('wheel_incompatible')
            selected[name] = path.name, release, raw, meta
        _, release, _, meta = selected[name]
        if release not in req.specifier:
            raise WheelError('wheel_version_conflict')
        extras = {utils.canonicalize_name(x) for x in req.extras}
        if not extras <= {utils.canonicalize_name(x) for x in meta.get_all('Provides-Extra', [])}:
            raise WheelError('wheel_extra_missing')
        for extra in {''} | extras:
            if (name, extra) in expanded:
                continue
            expanded.add((name, extra))
            for line in meta.get_all('Requires-Dist', []):
                dep = requirements.Requirement(line)
                if dep.url:
                    raise WheelError('wheel_direct_url')
                if dep.marker is None or dep.marker.evaluate({'extra': extra}):
                    pending.append(dep)

    target = f'{sys.implementation.cache_tag}-{sys.platform}-{platform.machine()}'
    lines = ['# Proxy Workbench offline wheels 1', '# target ' + target,
             '# roots-sha256 ' + hashlib.sha256(roots).hexdigest()]
    payload = {ROOTS: roots}
    for name, (filename, release, raw, _) in sorted(selected.items()):
        payload[filename] = raw
        lines += ['# ' + filename, f'{name}=={release} --hash=sha256:{hashlib.sha256(raw).hexdigest()}']
    payload[LOCK] = ('\n'.join(lines) + '\n').encode('ascii')
    return payload, dict(ok=True, code='ok', target=target, wheels=len(selected),
                         lock_sha256=hashlib.sha256(payload[LOCK]).hexdigest())


def _resolve(folder, roots):
    try:
        return _select(folder, roots)
    except WheelError:
        raise
    except (ValueError, KeyError, TypeError, csv.Error, zipfile.BadZipFile, zlib.error, NotImplementedError):
        raise WheelError('invalid_wheel_metadata') from None


def verify(folder: Path, expected: str) -> dict:
    if not isinstance(expected, str) or not re.fullmatch('[a-fA-F0-9]{64}', expected):
        raise WheelError('trusted_lock_sha256_required')
    folder = _check_path(folder)
    before = folder.lstat()
    lock = _read(folder / LOCK, MAX_TEXT)
    if hashlib.sha256(lock).hexdigest() != expected.lower():
        raise WheelError('wheel_lock_mismatch')
    payload, report = _resolve(folder, _read(folder / ROOTS, MAX_TEXT))
    if payload[LOCK] != lock:
        raise WheelError('wheel_lock_mismatch')
    if set(os.listdir(folder)) != payload.keys():
        raise WheelError('unexpected_file')
    for name, raw in payload.items():
        if _read(folder / name, MAX_WHEEL) != raw:
            raise WheelError('changed_file')
    if not os.path.samestat(before, folder.lstat()) or folder.lstat().st_mtime_ns != before.st_mtime_ns:
        raise WheelError('changed_file')
    return report


def create(folder: Path, wheelhouse: Path, requirements: Path) -> dict:
    from . import offline_kit as kit
    from proxy_workbench.vpn import distribution as dist
    source = dist._local(wheelhouse)
    kit._folder(source)
    payload, report = _resolve(source, _read(dist._local(requirements), MAX_TEXT))
    with kit._errors('destination_unavailable'):
        target = dist._local(folder)
        parent = kit._folder(target.parent)
    if os.path.lexists(target):
        raise WheelError('kit_exists')
    with kit._staged_folder(target, parent, 'kit_exists') as (stage, transaction):
        for name, content in payload.items():
            kit._write_new(stage / name, content, transaction)
        return verify(stage, report['lock_sha256'])


def run(operation, *args):
    try:
        return operation(*args)
    except WheelError as exc:
        return dict(ok=False, code=str(exc))
    except OSError:
        return dict(ok=False, code='wheel_storage_error')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--kit', type=Path, required=True)
    parser.add_argument('--lock-sha256', required=True)
    args = parser.parse_args()
    result = run(verify, args.kit, args.lock_sha256)
    print(json.dumps(result, sort_keys=True))
    raise SystemExit(0 if result['ok'] else 1)

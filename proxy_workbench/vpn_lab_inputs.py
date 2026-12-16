"""Pin four already reviewed, private VM inputs. This module never starts a guest.

The manifest digest must reach the launcher independently of the files.
A digest authenticates neither the initial preparation nor a later path
lookup. Keep the directory free of concurrent writers through VM launch.
"""
from __future__ import annotations

from contextlib import ExitStack, contextmanager
import ctypes
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import stat
import struct
import sys


# packaging/vm_lab/prepare.py PINS['Image']. The installed package does not
# depend on importing any build scripts or running their top-level code.
IMAGE_SHA256 = '9704c5270982d8e4fabf85a9aa3a0457c130c582be47ec1b8396e784486a779a'
_LIMITS = {'Image': 64 << 20, 'tests.cpio.gz': 128 << 20, 'IsolatedLinux': 16 << 20, 'nonce': 32}
_MANIFEST = 'manifest.json'
_MAX_MANIFEST = 4096


def _local_volume(fd):
    libc = ctypes.CDLL(None)
    if sys.platform == 'darwin':
        # Darwin statvfs does not expose MNT_LOCAL. Query only the volume
        # mount flags via the descriptor (sys/attr.h and sys/mount.h).
        query = libc.fgetattrlist
        query.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_ulong]
        query.restype = ctypes.c_int
        attrs = struct.pack('=HH5I', 5, 0, 0, 0x80004000, 0, 0, 0)  # ATTR_VOL_INFO | ATTR_VOL_MOUNTFLAGS
        result = (ctypes.c_uint32 * 2)()
        return (query(fd, attrs, result, ctypes.sizeof(result), 0) == 0
                and result[0] == ctypes.sizeof(result) and bool(result[1] & 0x1000))
    if sys.platform.startswith('linux'):
        # Preparation in a local Linux test workspace. Only the leading
        # filesystem type is used (ext, xfs, btrfs, tmpfs, overlay).
        data = (ctypes.c_long * 64)()
        return libc.fstatfs(fd, data) == 0 and data[0] & 0xffffffff in (
            0xef53, 0x58465342, 0x9123683e, 0x01021994, 0x794c7630)
    return False


def _stamp(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_nlink, info.st_size,
            info.st_mtime_ns, info.st_ctime_ns)


def _directory(path, stack):
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open('/', flags)
    stack.callback(os.close, fd)
    for part in path.parts[1:]:
        fd = os.open(part, flags, dir_fd=fd)
        stack.callback(os.close, fd)
        info = os.fstat(fd)
        if info.st_uid not in (0, os.geteuid()) or (info.st_mode & 0o022 and not info.st_mode & stat.S_ISVTX):
            raise ValueError
    if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700 or not _local_volume(fd):
        raise ValueError
    return fd


@contextmanager
def _checked(directory):
    try:
        if os.name != 'posix' or not isinstance(directory, (str, Path)):
            raise ValueError
        path = Path(directory)
        if path.anchor != '/' or not path.name or '..' in path.parts or not str(path).isprintable():
            raise ValueError
        with ExitStack() as stack:
            folder = _directory(path, stack)
            entries = {}
            yield folder, entries
            # Recheck the pathname as well as each open file: a rename or
            # replacement while hashing another input must invalidate the set.
            if not os.path.samestat(os.fstat(folder), os.fstat(_directory(path, stack))):
                raise ValueError
            for name, saved in entries.items():
                if _stamp(os.stat(name, dir_fd=folder, follow_symlinks=False)) != saved:
                    raise ValueError
    except (OSError, ValueError, TypeError, AttributeError, OverflowError):
        raise ValueError('invalid_lab_inputs') from None


def _read(folder, entries, name, limit):
    before = os.stat(name, dir_fd=folder, follow_symlinks=False)
    modes = (0o500, 0o700) if name == 'IsolatedLinux' else (0o400, 0o600)
    if (not stat.S_ISREG(before.st_mode) or stat.S_IMODE(before.st_mode) not in modes
            or before.st_uid != os.geteuid() or before.st_nlink != 1
            or before.st_dev != os.fstat(folder).st_dev or not 0 < before.st_size <= limit):
        raise ValueError
    entries[name] = _stamp(before)
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
    with os.fdopen(fd, 'rb') as stream:
        if _stamp(os.fstat(fd)) != entries[name]:
            raise ValueError
        digest = hashlib.sha256()
        remaining = before.st_size
        prefix = b''
        while remaining:
            block = stream.read(min(remaining, 1 << 20))
            if not block:
                raise ValueError
            if len(prefix) < _MAX_MANIFEST:
                prefix += block[:_MAX_MANIFEST - len(prefix)]
            digest.update(block)
            remaining -= len(block)
        if stream.read(1) or _stamp(os.fstat(fd)) != entries[name]:
            raise ValueError
    return {'size': before.st_size, 'sha256': digest.hexdigest()}, prefix


def _manifest(folder, entries):
    files = {}
    for name, limit in _LIMITS.items():
        files[name], prefix = _read(folder, entries, name, limit)
        if name == 'Image' and files[name]['sha256'] != IMAGE_SHA256:
            raise ValueError
        if name == 'tests.cpio.gz' and not prefix.startswith(b'\x1f\x8b\x08'):
            raise ValueError
        if name == 'nonce':
            if not re.fullmatch(rb'[0-9a-f]{32}', prefix):
                raise ValueError
            nonce = prefix.decode('ascii')
    raw = json.dumps({'version': 1, 'files': files}, sort_keys=True, separators=(',', ':')).encode('ascii') + b'\n'
    return raw, nonce


def create(directory) -> str:
    """Create manifest.json exclusively and return its lowercase SHA-256."""
    with _checked(directory) as (folder, entries):
        raw, _ = _manifest(folder, entries)
        fd = os.open(_MANIFEST, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW,
                     0o600, dir_fd=folder)
        with os.fdopen(fd, 'wb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(fd)
        os.fsync(folder)
        info, saved = _read(folder, entries, _MANIFEST, _MAX_MANIFEST)
        if not hmac.compare_digest(saved, raw):
            raise ValueError
        return info['sha256']


def verify(directory, digest) -> str:
    """Return only the validated nonce after checking the independent manifest pin."""
    with _checked(directory) as (folder, entries):
        if type(digest) is not str or not re.fullmatch('[a-f0-9]{64}', digest):
            raise ValueError
        info, saved = _read(folder, entries, _MANIFEST, _MAX_MANIFEST)
        if not hmac.compare_digest(info['sha256'], digest):
            raise ValueError
        # Reconstruct the one permitted manifest instead of accepting any
        # filenames, paths, limits or checksums from parsed untrusted JSON.
        expected, nonce = _manifest(folder, entries)
        if not hmac.compare_digest(saved, expected):
            raise ValueError
        return nonce

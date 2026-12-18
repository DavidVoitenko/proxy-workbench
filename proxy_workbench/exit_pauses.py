"""Folder-local, bounded state for explicit dual-signal exit pauses."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import os
import secrets
import stat
import struct
import tempfile
import time

from . import corporate_bundle, file_vault, maintenance


_HOUR = 3600
_LIMIT = 1024
# One salt per active set. Each record contains only an address fingerprint
# and the wall and system-wide monotonic clocks at the last explicit finding.
_HEADER = struct.Struct('!4s16s')
_ENTRY = struct.Struct('!32sdd')
_MAX_BYTES = 32 + _HEADER.size + _LIMIT * _ENTRY.size


def _digest(salt, ip):
    return hashlib.sha256(salt + ip.encode('ascii')).digest()


@dataclass(frozen=True, repr=False)
class Snapshot:
    salt: bytes = b''
    fingerprints: frozenset = frozenset()

    def __bool__(self):
        return bool(self.fingerprints)

    def __contains__(self, ip):
        return bool(self) and ip and ip.isascii() and _digest(self.salt, ip) in self.fingerprints


def _regular(info):
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or os.name == 'posix' and (info.st_uid != os.geteuid() or info.st_mode & 0o077)):
        raise ValueError


def _stamp(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    _regular(info)
    return info.st_dev, info.st_ino, info.st_size, info.st_ctime_ns, info.st_mtime_ns


def _folder(data, create):
    folder = corporate_bundle.local_path(data / '.exit-pauses')
    parent = folder.parent.lstat()
    if os.name == 'posix' and (parent.st_uid != os.geteuid() or parent.st_mode & 0o022):
        raise ValueError
    if create:
        folder.mkdir(mode=0o700, exist_ok=True)
    info = folder.lstat()
    if (not corporate_bundle._real_directory(info) or os.name == 'posix'
            and (info.st_uid != os.geteuid() or info.st_mode & 0o077)):
        raise ValueError
    # A copied snapshot from another data folder must not apply here.
    return folder, repr((parent.st_dev, parent.st_ino)).encode('ascii')


def _read(path, scope, stamp):
    if stamp is None:
        return b'', {}
    flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    with os.fdopen(os.open(path, flags), 'rb') as stream:
        info = os.fstat(stream.fileno())
        _regular(info)
        if (info.st_dev, info.st_ino) != stamp[:2] or not 32 + _HEADER.size <= info.st_size <= _MAX_BYTES:
            raise ValueError
        raw = stream.read(info.st_size + 1)
        if len(raw) != info.st_size or _stamp(path) != stamp:
            raise ValueError
    body = raw[32:]
    if hashlib.sha256(scope + body).digest() != raw[:32] or (len(body) - _HEADER.size) % _ENTRY.size:
        raise ValueError
    magic, salt = _HEADER.unpack_from(body)
    if magic != b'PWB1':
        raise ValueError
    records = {}
    for digest, wall, tick in _ENTRY.iter_unpack(body[_HEADER.size:]):
        if digest in records or not 0 < wall < 253402300800 or not 0 <= tick < 253402300800:
            raise ValueError
        records[digest] = wall, tick
    return salt, records


def _publish(path, scope, stamp, salt, records):
    body = _HEADER.pack(b'PWB1', salt) + b''.join(_ENTRY.pack(key, *pair) for key, pair in records.items())
    fd, stage = tempfile.mkstemp(dir=path.parent, prefix='.stage-')
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(hashlib.sha256(scope + body).digest() + body)
            stream.flush()
            file_vault._durable_file(stream.fileno())
            written = os.fstat(stream.fileno())
        if (_stamp(path) != stamp or not os.path.samestat(os.lstat(stage), written)
                or _folder(path.parent.parent, False)[1] != scope):
            raise ValueError
        os.replace(stage, path)
        file_vault._sync_directory(path.parent)
    finally:
        if os.path.lexists(stage):
            os.unlink(stage)


def _remaining(pair, wall, now):
    started, tick = pair
    # A clock rollback cannot reset the hour, even after a process restart.
    # After a machine restart the new uptime is a lower bound on elapsed time.
    elapsed = now - tick if now >= tick else now
    return _HOUR - max(wall - started, elapsed)


def _pause(data, ip, clock):
    folder, scope = _folder(data, True)
    path = folder / 'active'
    lock = folder / 'writer.lock'
    # Serialize read/merge/replace across independent Desktop processes.
    try:
        os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    except FileExistsError:
        _stamp(lock)
    with maintenance.exclusive_lock(lock, blocking=True) as handle:
        info = os.fstat(handle.fileno())
        _regular(info)
        if not os.path.samestat(info, lock.lstat()):
            raise ValueError
        stamp = _stamp(path)
        salt, records = _read(path, scope, stamp)
        wall, now = time.time(), clock()
        records = {key: pair for key, pair in records.items() if _remaining(pair, wall, now) > 0}
        if not records:
            salt = secrets.token_bytes(16)
        records[_digest(salt, ip)] = wall, now
        if len(records) > _LIMIT:
            raise ValueError
        _publish(path, scope, stamp, salt, records)
        return salt, records, now, wall


class Cache:
    """The caller serializes updates off the event loop."""

    def __init__(self, data):
        self.data = data
        self.stamp = None
        self.until = {}
        self.blocked = Snapshot()

    def _install(self, salt, records, now, wall):
        active = {key: now + left for key, pair in records.items()
                  if (left := _remaining(pair, wall, now)) > 0}
        if self.blocked.salt == salt:
            for key, deadline in self.until.items():
                active[key] = max(deadline, active.get(key, 0))
        elif any(deadline > now for deadline in self.until.values()):
            raise ValueError
        self.until = active
        self._snapshot(now, salt)

    def _snapshot(self, now, salt):
        self.until = {key: deadline for key, deadline in self.until.items() if now < deadline}
        snapshot = Snapshot(salt, frozenset(self.until)) if self.until else Snapshot()
        if snapshot != self.blocked:
            self.blocked = snapshot

    def pause(self, ip, clock):
        self._install(*_pause(self.data, ip, clock))
        self.stamp = None

    def refresh(self, clock):
        try:
            # No prior lookup costs one metadata check in the refresh worker.
            (self.data / '.exit-pauses').lstat()
            folder, scope = _folder(self.data, False)
            path = folder / 'active'
            stamp = _stamp(path)
            if stamp is not None and stamp != self.stamp:
                salt, records = _read(path, scope, stamp)
                self._install(salt, records, clock(), time.time())
                self.stamp = stamp
                return
        except (OSError, ValueError):
            # An interrupted read cannot revoke a known pause.
            pass
        if self.until:
            self._snapshot(clock(), self.blocked.salt)

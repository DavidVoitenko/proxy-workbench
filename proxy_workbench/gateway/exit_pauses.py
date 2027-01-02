"""Folder-local, bounded state for explicit dual-signal exit pauses."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import os
import secrets
import stat
import struct
import tempfile
import time

from proxy_workbench.base import local_files as corporate_bundle, file_vault, maintenance
from proxy_workbench.base.held import patiently


_HOUR = 3600
_LIMIT = 1024
# One salt per active set. Each record contains only an address fingerprint
# and the wall and system-wide monotonic clocks at the last explicit finding.
_LEGACY = struct.Struct('!4s16s')
_HEADER = struct.Struct('!4s16sQ')
_COPIES = ('active', 'backup')
_UNSAFE = object()
_ENTRY = struct.Struct('!32sdd')
_MAX_BYTES = 32 + _HEADER.size + _LIMIT * _ENTRY.size


def _digest(salt, ip):
    return hashlib.sha256(salt + ip.encode('ascii')).digest()


def _manual_marker(key):
    # A second fingerprint for Desktop only. Gateways (including older
    # versions) still use a single ordinary address hash for admission.
    return hashlib.sha256(b'PX10\0' + key).digest()


@dataclass(frozen=True, repr=False)
class Snapshot:
    salt: bytes = b''
    fingerprints: frozenset = frozenset()
    manual_fingerprints: frozenset = frozenset()

    def __bool__(self):
        return bool(self.fingerprints)

    def __contains__(self, ip):
        return bool(self) and ip and ip.isascii() and _digest(self.salt, ip) in self.fingerprints

    def manual(self, ip):
        return _digest(self.salt, ip) in self.manual_fingerprints


@dataclass(frozen=True, repr=False)
class _State:
    generation: int
    salt: bytes
    records: dict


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
    flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    with os.fdopen(patiently(lambda: os.open(path, flags)), 'rb') as stream:
        info = os.fstat(stream.fileno())
        _regular(info)
        if (info.st_dev, info.st_ino) != stamp[:2] or not 32 + _LEGACY.size <= info.st_size <= _MAX_BYTES:
            raise ValueError
        raw = stream.read(info.st_size + 1)
        if len(raw) != info.st_size or _stamp(path) != stamp:
            raise ValueError
    body = raw[32:]
    if hashlib.sha256(scope + body).digest() != raw[:32]:
        raise ValueError
    if body.startswith(b'PWB1'):
        _, salt = _LEGACY.unpack_from(body)
        generation = 0
        entries = body[_LEGACY.size:]
    elif body.startswith(b'PWB2') and len(body) >= _HEADER.size:
        _, salt, generation = _HEADER.unpack_from(body)
        if not generation:
            raise ValueError
        entries = body[_HEADER.size:]
    else:
        raise ValueError
    if not entries or len(entries) % _ENTRY.size:
        raise ValueError
    records = {}
    for digest, wall, tick in _ENTRY.iter_unpack(entries):
        if digest in records or not 0 < wall < 253402300800 or not 0 <= tick < 253402300800:
            raise ValueError
        records[digest] = wall, tick
    return _State(generation, salt, records)


def _stamps(folder):
    stamps = {}
    for name in _COPIES:
        try:
            stamps[name] = _stamp(folder / name)
        except (OSError, ValueError):
            # A link or inaccessible file cannot be opened or replaced.
            stamps[name] = _UNSAFE
    return stamps


def _load(folder, scope, stamps):
    """Choose a complete generation before filtering by either clock."""
    copies = {}
    for name, stamp in stamps.items():
        if stamp is None or stamp is _UNSAFE:
            continue
        try:
            copies[name] = _read(folder / name, scope, stamp)
        except ValueError:
            continue
        except OSError:
            stamps[name] = _UNSAFE
    if not copies:
        if any(stamps.values()):
            raise ValueError
        return _State(0, b'', {}), None
    newest = max(copies.values(), key=lambda state: state.generation)
    for name in _COPIES:
        if copies.get(name) != newest:
            if name in copies and copies[name].generation == newest.generation:
                raise ValueError
            return newest, name
    return newest, None


def _publish(path, scope, stamp, state):
    header = (_HEADER.pack(b'PWB2', state.salt, state.generation) if state.generation
              else _LEGACY.pack(b'PWB1', state.salt))
    body = header + b''.join(_ENTRY.pack(key, *pair) for key, pair in state.records.items())
    fd, stage = tempfile.mkstemp(dir=path.parent, prefix='.stage-')
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(hashlib.sha256(scope + body).digest() + body)
            stream.flush()
            file_vault._durable_file(stream.fileno())
            written = os.fstat(stream.fileno())
        def _replace_checked():
            if (_stamp(path) != stamp or not os.path.samestat(os.lstat(stage), written)
                    or _folder(path.parent.parent, False)[1] != scope):
                raise ValueError
            os.replace(stage, path)
        patiently(_replace_checked)
        file_vault._sync_directory(path.parent)
        if not os.path.samestat(path.lstat(), written):
            raise ValueError
    finally:
        if os.path.lexists(stage):
            patiently(lambda: os.unlink(stage))


def _remaining(pair, wall, now):
    started, tick = pair
    # A clock rollback cannot reset the hour, even after a process restart.
    # After a machine restart the new uptime is a lower bound on elapsed time.
    elapsed = now - tick if now >= tick else now
    return _HOUR - max(wall - started, elapsed)


@contextmanager
def _writer(folder, scope):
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
        if _folder(folder.parent, False)[1] != scope:
            raise ValueError
        yield


def _save(folder, scope, stamps, state, targets):
    if _UNSAFE in stamps.values():
        raise ValueError
    for name in targets:
        _publish(folder / name, scope, stamps[name], state)
        # Never replace the last good copy until its successor is readable.
        stamps[name] = _stamp(folder / name)
        if stamps[name] is None or _read(folder / name, scope, stamps[name]) != state:
            raise ValueError
    if _stamps(folder) != stamps or _folder(folder.parent, False)[1] != scope:
        raise ValueError


class Cache:
    """The caller serializes updates off the event loop."""

    def __init__(self, data):
        self.data = data
        self.stamp = None
        self.generation = 0
        self.until = {}     # address -> the end by the wall clock and by the monotonic one, which stops in sleep
        self.blocked = Snapshot()

    def _holds(self, wall, now):
        return any(wall < ends[0] and now < ends[1] for ends in self.until.values())

    def _install(self, salt, records, now, wall):
        active = {key: (pair[0] + _HOUR, now + left) for key, pair in records.items()
                  if (left := _remaining(pair, wall, now)) > 0}
        # A later online confirmation supersedes the manual reason. Older
        # writers may leave its original timestamp in a newer snapshot.
        manual = {key for key in active if records.get(_manual_marker(key)) == records[key]}
        for key in manual:
            del active[_manual_marker(key)]
        if self.blocked.salt == salt:
            for key, ends in self.until.items():
                active[key] = tuple(map(max, ends, active.get(key, ends)))
        elif self._holds(wall, now):
            raise ValueError
        self.until = active
        self._snapshot(wall, now, salt, manual)

    def _snapshot(self, wall, now, salt, manual):
        self.until = {key: ends for key, ends in self.until.items() if wall < ends[0] and now < ends[1]}
        keys = frozenset(self.until)
        snapshot = Snapshot(salt, keys, keys.intersection(manual)) if keys else Snapshot()
        if snapshot != self.blocked:
            self.blocked = snapshot

    def pause_many(self, ips, clock, *, verify_local=None):
        """Merge the entire decision under one lock, with one timestamp and generation."""
        folder, scope = _folder(self.data, True)
        with _writer(folder, scope):
            stamps = _stamps(folder)
            previous, repair = _load(folder, scope, stamps)
            if verify_local is not None:
                # Waiting for the interprocess lock can outlive a selection.
                verify_local()
            wall, now = time.time(), clock()
            records = {key: pair for key, pair in previous.records.items() if _remaining(pair, wall, now) > 0}
            salt = previous.salt if records else secrets.token_bytes(16)
            if (self._holds(wall, now)
                    and (previous.generation < self.generation or salt != self.blocked.salt)):
                raise ValueError
            for ip in ips:
                key = _digest(salt, ip)
                if verify_local is not None:
                    # Another process may have paused the exit since selection.
                    if key in records:
                        raise ValueError
                    records[_manual_marker(key)] = wall, now
                else:
                    records.pop(_manual_marker(key), None)
                records[key] = wall, now
            if len(records) > _LIMIT or previous.generation == 2**64 - 1:
                raise ValueError
            state = _State(previous.generation + 1, salt, records)
            # Update a stale or damaged copy first. Normally publish active last.
            targets = _COPIES if repair == 'active' else reversed(_COPIES)
            _save(folder, scope, stamps, state, targets)
            self._install(salt, records, now, wall)
            self.generation = state.generation
            self.stamp = scope, stamps

    def refresh(self, clock):
        try:
            # No prior lookup costs one metadata check in the refresh worker.
            (self.data / '.exit-pauses').lstat()
            folder, scope = _folder(self.data, False)
            # Retry once if a publisher wins the race to the repair lock.
            for _ in range(2):
                stamps = _stamps(folder)
                if (scope, stamps) == self.stamp:
                    break
                state, repair = _load(folder, scope, stamps)
                wall, now = time.time(), clock()
                if state.generation < self.generation and self._holds(wall, now):
                    raise ValueError
                self._install(state.salt, state.records, now, wall)
                self.generation = state.generation
                if repair and self.blocked and _UNSAFE not in stamps.values():
                    # A concurrent writer may have published since our read.
                    # Keep the verified pause even if repair cannot complete.
                    with _writer(folder, scope):
                        if _stamps(folder) != stamps:
                            continue
                        _save(folder, scope, stamps, state, (repair,))
                self.stamp = scope, stamps
                return
        except (OSError, ValueError):
            # An interrupted read cannot revoke a known pause.
            pass
        if self.until:
            self._snapshot(time.time(), clock(), self.blocked.salt, self.blocked.manual_fingerprints)

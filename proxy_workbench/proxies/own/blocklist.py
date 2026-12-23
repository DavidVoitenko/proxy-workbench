"""Opt-in compiled domain blocklist for the personal gateway. No paths or domains leave."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import stat
import threading
import time
import weakref

from proxy_workbench.base.paths import snapshot_time_ns
from ..sources import domain_blocklist
from proxy_workbench.base import route_policy


ENV_NAME = 'PROXY_WORKBENCH_GATEWAY_BLOCKLIST'
MAX_BYTES = domain_blocklist.MAX_DOCUMENT_BYTES
MAX_SECONDS = 8.0
_CHUNK_BYTES = 1024 * 1024
_DIGEST = re.compile(r'[0-9a-f]{64}')
_LOCK = threading.RLock()


class BlocklistChanged(ValueError):
    """Raised when the configured blocklist does not match the caller's reviewed digest."""


class _Unavailable(Exception):
    def __init__(self, code, *, cacheable=True):
        self.code = code
        self.cacheable = cacheable
        super().__init__(code)


@dataclass(frozen=True, slots=True)
class _Snapshot:
    blocklist: domain_blocklist.Blocklist
    blocked: int
    exceptions: int
    digest: str


_STAMP_CACHE: tuple[Path, tuple, _Snapshot | None] | None = None
_DIGEST_CACHE: tuple[str, _Snapshot] | None = None

# Like ENV_NAME, review() and from_request() have process scope. Keep the
# optional layer on the open Desktop desk so a closed desk cannot leave one behind.
_DESKTOP_OWNER = None


@dataclass(frozen=True, slots=True)
class _Layer:
    snapshot: _Snapshot
    base: str
    digest: str


def _owner():
    desk = _DESKTOP_OWNER() if _DESKTOP_OWNER is not None else None
    return desk if desk is not None and not desk.closed else None


def _current(base, layer):
    if layer is None:
        return base
    if base['state'] == 'unavailable' or base.get('digest', '') != layer.base:
        return dict(state='unavailable')
    return dict(state='ready', digest=layer.digest,
                blocked=base.get('blocked', 0) + layer.snapshot.blocked,
                exceptions=base.get('exceptions', 0) + layer.snapshot.exceptions)


def desktop_status(desk):
    with _LOCK:
        owner = _owner()
        if owner is not None and owner is not desk:
            raise BlocklistChanged('blocklist_changed')
        layer = owner._desktop_blocklist if owner is not None else None
        base = _review_file()
        return dict(base=base, gateway=_current(base, layer),
                    selected=layer.snapshot.digest if layer else '')


def select_desktop(desk, blocklist, digest, base_digest):
    """Stage an additional refusal layer. Only the normal connect flow enables it."""
    global _DESKTOP_OWNER
    with _LOCK:
        base = _review_file()
        if (_owner() is not None or base['state'] == 'unavailable'
                or base.get('digest', '') != base_digest or not blocklist):
            raise BlocklistChanged('blocklist_changed')
        combined = digest
        if base_digest:
            combined = hashlib.sha256(b'pwb-gateway-layers-v1\0' + base_digest.encode('ascii')
                                      + digest.encode('ascii')).hexdigest()
        snapshot = _Snapshot(blocklist, len(blocklist), len(blocklist.exceptions()), digest)
        desk._desktop_blocklist = _Layer(snapshot, base_digest, combined)
        _DESKTOP_OWNER = weakref.ref(desk)


def restore_desktop(desk, digest):
    global _DESKTOP_OWNER
    with _LOCK:
        if _owner() is not desk or desk._desktop_blocklist.snapshot.digest != digest:
            raise BlocklistChanged('blocklist_changed')
        _DESKTOP_OWNER = None
        del desk._desktop_blocklist


def _clear_cache():
    global _STAMP_CACHE, _DIGEST_CACHE
    _STAMP_CACHE = None
    _DIGEST_CACHE = None


def _configured_path():
    raw = os.environ.get(ENV_NAME)
    if not raw:
        return None
    if (not isinstance(raw, str) or not raw.isprintable() or '\x00' in raw
            or '://' in raw or raw.startswith(('//', '\\\\'))):
        raise _Unavailable('invalid_path', cacheable=False)
    path = Path(raw)
    if not path.is_absolute():
        raise _Unavailable('invalid_path', cacheable=False)
    return path


def _stat_stamp(info):
    if not stat.S_ISREG(info.st_mode):
        raise _Unavailable('invalid_file', cacheable=False)
    if info.st_size > MAX_BYTES:
        raise _Unavailable('file_too_large', cacheable=False)
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, snapshot_time_ns(info)


def _lstat_stamp(path):
    try:
        info = path.lstat()
    except OSError:
        raise _Unavailable('missing', cacheable=False) from None
    return _stat_stamp(info)


def _read_bytes(path, deadline):
    before = _lstat_stamp(path)
    flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    try:
        fd = os.open(path, flags)
    except OSError:
        raise _Unavailable('open_error', cacheable=False) from None
    try:
        stream = os.fdopen(fd, 'rb')
    except OSError:
        os.close(fd)
        raise _Unavailable('open_error', cacheable=False) from None
    chunks = []
    total = 0
    hasher = hashlib.sha256()
    with stream:
        try:
            fstamp = _stat_stamp(os.fstat(stream.fileno()))
        except OSError:
            raise _Unavailable('open_error', cacheable=False) from None
        if fstamp[:2] != before[:2]:
            raise _Unavailable('file_changed', cacheable=False)
        while True:
            if time.monotonic() >= deadline:
                raise _Unavailable('time_limit', cacheable=False)
            limit = min(_CHUNK_BYTES, MAX_BYTES - total + 1)
            try:
                chunk = stream.read(limit)
            except OSError:
                raise _Unavailable('open_error', cacheable=False) from None
            if not chunk:
                break
            total += len(chunk)
            if total > MAX_BYTES:
                raise _Unavailable('file_too_large', cacheable=False)
            if b'\x00' in chunk:
                raise _Unavailable('binary_file', cacheable=True)
            hasher.update(chunk)
            chunks.append(chunk)
    if time.monotonic() >= deadline:
        raise _Unavailable('time_limit', cacheable=False)
    after = _lstat_stamp(path)
    if after != before or after != fstamp:
        raise _Unavailable('file_changed', cacheable=False)
    return b''.join(chunks), hasher.hexdigest(), after


def _reject_constant(_value):
    raise ValueError('invalid_constant')


def _parse_blocklist(raw, deadline):
    if time.monotonic() >= deadline:
        raise _Unavailable('time_limit', cacheable=False)
    try:
        text = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        raise _Unavailable('invalid_encoding', cacheable=True) from None
    if time.monotonic() >= deadline:
        raise _Unavailable('time_limit', cacheable=False)

    def unique_fields(pairs):
        if time.monotonic() >= deadline:
            raise _Unavailable('time_limit', cacheable=False)
        return route_policy.unique_fields(pairs)

    try:
        document = json.loads(text, object_pairs_hook=unique_fields, parse_constant=_reject_constant)
        if time.monotonic() >= deadline:
            raise _Unavailable('time_limit', cacheable=False)
        blocklist = domain_blocklist.Blocklist.from_document(document)
    except (ValueError, RecursionError, MemoryError, domain_blocklist.BlocklistError):
        raise _Unavailable('invalid_blocklist', cacheable=True) from None
    if time.monotonic() >= deadline:
        raise _Unavailable('time_limit', cacheable=False)
    return blocklist


def _snapshot_for(raw, digest, deadline):
    global _DIGEST_CACHE
    if _DIGEST_CACHE is not None and hmac.compare_digest(_DIGEST_CACHE[0], digest):
        return _DIGEST_CACHE[1]
    blocklist = _parse_blocklist(raw, deadline)
    snapshot = _Snapshot(blocklist=blocklist, blocked=len(blocklist),
                         exceptions=len(blocklist.exceptions()), digest=digest)
    _DIGEST_CACHE = (digest, snapshot)
    return snapshot


def _review_file():
    """Inspect the configured compiled blocklist without enabling it."""
    global _STAMP_CACHE
    with _LOCK:
        try:
            path = _configured_path()
        except _Unavailable:
            return dict(state='unavailable')
        if path is None:
            _clear_cache()
            return dict(state='disabled')
        try:
            stamp = _lstat_stamp(path)
        except _Unavailable:
            return dict(state='unavailable')
        if _STAMP_CACHE is not None and _STAMP_CACHE[0] == path and _STAMP_CACHE[1] == stamp:
            cached = _STAMP_CACHE[2]
            if cached is None:
                return dict(state='unavailable')
            return dict(state='ready', blocked=cached.blocked, exceptions=cached.exceptions, digest=cached.digest)
        deadline = time.monotonic() + MAX_SECONDS
        try:
            raw, digest, after_stamp = _read_bytes(path, deadline)
            snapshot = _snapshot_for(raw, digest, deadline)
        except _Unavailable as exc:
            if exc.cacheable:
                _STAMP_CACHE = (path, stamp, None)
            return dict(state='unavailable')
        _STAMP_CACHE = (path, after_stamp, snapshot)
        return dict(state='ready', blocked=snapshot.blocked, exceptions=snapshot.exceptions, digest=snapshot.digest)


def review():
    """Show the fingerprint of all layers that a single opt-in will pin."""
    with _LOCK:
        owner = _owner()
        return _current(_review_file(), owner._desktop_blocklist if owner is not None else None)


def from_request(body):
    """Pin an immutable DomainBlocklistFilter only when blocklist_digest is explicitly supplied."""
    global _STAMP_CACHE
    if 'blocklist_digest' not in body:
        return None
    requested = body['blocklist_digest']
    if type(requested) is not str or not _DIGEST.fullmatch(requested):
        raise BlocklistChanged('blocklist_changed')
    with _LOCK:
        try:
            owner = _owner()
            layer = owner._desktop_blocklist if owner is not None else None
            if layer:
                if not hmac.compare_digest(requested, layer.digest):
                    raise BlocklistChanged('blocklist_changed')
                requested = layer.base
            path = _configured_path()
            if path is None:
                _clear_cache()
                if layer and not requested:
                    return DomainBlocklistFilter(layer.snapshot.blocklist)
                raise BlocklistChanged('blocklist_changed')
            deadline = time.monotonic() + MAX_SECONDS
            raw, digest, stamp = _read_bytes(path, deadline)
            if not hmac.compare_digest(digest, requested):
                raise BlocklistChanged('blocklist_changed')
            snapshot = _snapshot_for(raw, digest, deadline)
            _STAMP_CACHE = (path, stamp, snapshot)
            return DomainBlocklistFilter(snapshot.blocklist, layer.snapshot.blocklist if layer else None)
        except _Unavailable:
            raise BlocklistChanged('blocklist_changed') from None


class DomainBlocklistFilter:
    """Immutable session filter for one personal listener. Only the count leaves."""

    def __init__(self, blocklist, additional=None):
        self._blocklist = blocklist
        self._additional = additional
        self.blocked = 0

    def blocks_http(self, authority, fields, host, port, default_port):
        try:
            target = route_policy.http_target(authority, fields, host, port, default_port)
        except ValueError:
            self.blocked += 1
            return True
        return isinstance(target, str) and self.blocks(target)

    def blocks(self, host):
        try:
            name = host if host.isascii() else host.encode('idna').decode('ascii')
            matched = self._blocklist.match(name)['blocked']
            if not matched and self._additional is not None:
                matched = self._additional.match(name)['blocked']
        except (UnicodeError, domain_blocklist.BlocklistError):
            # A malformed domain cannot establish an allowed destination.
            matched = True
        if matched:
            self.blocked += 1
        return matched

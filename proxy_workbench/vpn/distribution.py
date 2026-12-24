"""Install a manifest-pinned external core in private storage. Never execute it."""
from __future__ import annotations

import argparse
from contextlib import contextmanager, closing
from dataclasses import dataclass
import gzip
import hashlib
from http.client import HTTPException, HTTPSConnection
import io
import json
import os
from pathlib import Path
import platform
import re
import socket
import stat
import sys
import tempfile
import threading
from time import monotonic, sleep
from urllib.parse import urlsplit
import zipfile
import zlib

from proxy_workbench.base.held import patiently
from proxy_workbench.base.maintenance import exclusive_lock
from proxy_workbench.base.startup_help import disk_full
from .exits import VpnError


_MANIFEST = Path(__file__).parents[1].joinpath('vpn-cores.json')
_CHUNK = 256 * 1024
_VERSION = re.compile(r'v[0-9]{1,8}\.[0-9]{1,8}\.[0-9]{1,8}')
_ASSET_HOSTS = ('release-assets.githubusercontent.com', 'objects.githubusercontent.com')
_BUCKET_HOSTS = {'gcs': 'storage.googleapis.com', 's3': 's3.amazonaws.com'}
_DOWNLOAD_SECONDS = 120
#: With somebody watching the bytes a slow network may take its time. A silent one still ends after 20 seconds.
_PATIENT_SECONDS, _CUTS = 1800, 3
#: A connection that brings less than this before it ends is no progress. Some networks stop each one after 16 KB.
_WEAK = 64 * 1024
_BUCKET = re.compile(r'[a-z0-9][a-z0-9-]{1,61}[a-z0-9]')
_ASSET_PATH = re.compile(r'/github-production-release-asset/[0-9]{1,20}/[A-Za-z0-9_-]{1,128}')
#: The copy of the same releases that SourceForge keeps, for networks that close GitHub. Its files are the same to the
#: byte, and like those of GitHub they count only with the pinned SHA-256.
_COPY_HOST, _COPY_PATH = 'downloads.sourceforge.net', '/project/mihomo.mirror/'
_COPY_ASSET = re.compile(r'[a-z0-9-]{1,40}\.dl\.sourceforge\.net')


@dataclass(frozen=True, repr=False)
class _Pin:
    target: str
    version: str
    archive: str
    archive_size: int
    archive_sha256: str
    member: str | None
    size: int
    sha256: str

    @property
    def filename(self):
        return f'mihomo-{self.target}-{self.version}' + ('.exe' if self.member else '')


def _windows_machine():
    """The core runs as its own process, so use the host even under x64 emulation."""
    import ctypes

    try:
        kernel = ctypes.WinDLL('kernel32.dll', winmode=0x800)
        current = kernel.GetCurrentProcess
        current.argtypes = []
        current.restype = ctypes.c_void_p
        query = kernel.IsWow64Process2
        query.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ushort), ctypes.POINTER(ctypes.c_ushort)]
        query.restype = ctypes.c_int
        process, native = ctypes.c_ushort(), ctypes.c_ushort()
        if query(current(), ctypes.byref(process), ctypes.byref(native)):
            return {0x8664: 'amd64', 0xAA64: 'arm64'}.get(native.value)
    except (AttributeError, OSError):
        pass
    # An emulated CPU or an inherited PROCESSOR_* value cannot prove the host.
    return None


def _translated_mac():
    from .wireguard.port_guard import mac_translation
    result = mac_translation()
    if result is None:
        raise VpnError('unsupported_platform')
    return result


def _target():
    system = {'linux': 'linux', 'darwin': 'darwin', 'win32': 'windows'}.get(sys.platform)
    if system == 'windows':
        arch = _windows_machine()
    else:
        arch = {'arm64': 'arm64', 'aarch64': 'arm64', 'x86_64': 'amd64', 'amd64': 'amd64'}.get(
            platform.machine().lower())
        if system == 'darwin' and arch == 'amd64' and _translated_mac():
            arch = 'arm64'
    if not system or not arch:
        raise VpnError('unsupported_platform')
    return f'{system}-{arch}'


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result


COMPATIBLE_TARGETS = ('darwin-amd64-compatible', 'linux-amd64-compatible', 'windows-amd64-compatible')


def _manifest():
    with _read(_MANIFEST, private=False) as (stream, _):
        raw = stream.read(65537)
    if len(raw) > 65536:
        raise ValueError
    return json.loads(raw, object_pairs_hook=_unique)


def compatible_targets() -> tuple[str, ...]:
    """The extra baseline x86-64 assets are optional in older distributions."""
    try:
        manifest = _manifest()
        if 'compatible' not in manifest:
            return ()
        if not isinstance(manifest['compatible'], dict) or set(manifest['compatible']) != set(COMPATIBLE_TARGETS):
            raise ValueError
        return COMPATIBLE_TARGETS
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        raise VpnError('invalid_manifest') from None


def _pins(target):
    section = 'compatible' if target in COMPATIBLE_TARGETS else 'targets'

    def pin(entry):
        version = entry['version']
        if not _VERSION.fullmatch(version):
            raise ValueError
        win = target.startswith('windows-')
        record = _Pin(target=target, version=version, **entry[section][target])
        if (record.archive != f'mihomo-{target}-{version}.' + ('zip' if win else 'gz')
                or record.member != (f'mihomo-{target}.exe' if win else None)
                or type(record.archive_size) is not int or not 0 < record.archive_size <= 64 * 1024**2
                or type(record.size) is not int or not 0 < record.size <= 256 * 1024**2
                or not all(re.fullmatch('[a-f0-9]{64}', h) for h in (record.sha256, record.archive_sha256))):
            raise ValueError
        return record

    try:
        manifest = _manifest()
        current = pin(manifest)
        previous = manifest.get('previous')
        if section == 'compatible' and previous is not None and 'compatible' not in previous:
            previous = None
        previous = pin(previous) if previous is not None else None
        if previous and _number(previous) >= _number(current):
            raise ValueError
        return {p.version: p for p in (current, previous) if p}
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        raise VpnError('invalid_manifest') from None


def _number(pin):
    return tuple(map(int, pin.version[1:].split('.')))


def _local(path):
    path = Path(path)
    if str(path).startswith(('//', '\\\\')) or '..' in path.parts:
        raise VpnError('unsafe_path')
    path = path.absolute()
    # macOS places temporary files under the system aliases /var and /tmp.
    if sys.platform == 'darwin' and path.parts[1:2] in (('var',), ('tmp',)):
        path = Path('/private', *path.parts[1:])
    # Refuse each link before looking through it, including Windows junctions.
    for parent in (*reversed(path.parents), path):
        try:
            info = parent.lstat()
        except FileNotFoundError:
            break
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise VpnError('unsafe_path')
    return path


def _safe(info, *, directory=False, private=True):
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    if (not kind(info.st_mode) or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or (not directory and info.st_nlink != 1)):
        raise VpnError('unsafe_path')
    if private and os.name == 'posix' and (info.st_uid != os.geteuid() or info.st_mode & 0o7077):
        raise VpnError('unsafe_permissions')


def _root(data, *, create=False):
    data = _local(data)
    if os.name == 'nt' and sys.version_info < (3, 13):
        raise VpnError('private_storage_unavailable')
    root = data / 'vpn-core'
    if create:
        data.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = data.lstat()
    _safe(info, directory=True, private=False)
    if os.name == 'posix' and (info.st_uid != os.geteuid() or info.st_mode & 0o022):
        raise VpnError('unsafe_permissions')
    if create:
        root.mkdir(mode=0o700, exist_ok=True)
    _safe(root.lstat(), directory=True)
    return root


@contextmanager
def _read(path, *, private=True):
    before = path.lstat()
    _safe(before, private=private)
    flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_NOFOLLOW', 0)
    with os.fdopen(patiently(lambda: os.open(path, flags)), 'rb') as stream:
        info = os.fstat(stream.fileno())
        _safe(info, private=private)
        if not os.path.samestat(info, before):
            raise VpnError('changed_file')
        yield stream, info
        after = path.lstat()
        # Compare change times within the same API on Windows.
        closing_info = os.fstat(stream.fileno())
        if (not os.path.samestat(info, after) or info.st_size != after.st_size
                or info.st_mtime_ns != after.st_mtime_ns or before.st_ctime_ns != after.st_ctime_ns
                or info.st_ctime_ns != closing_info.st_ctime_ns):
            raise VpnError('changed_file')


def _verify(stream, size, digest, code, output=None):
    computed = hashlib.sha256()
    remaining = size
    while remaining:
        block = stream.read(min(_CHUNK, remaining))
        if not block:
            raise VpnError(code)
        remaining -= len(block)
        computed.update(block)
        if output is not None:
            output.write(block)
    if stream.read(1) or computed.hexdigest() != digest:
        raise VpnError(code)


def _archive_bytes(stream, pin):
    # Decompress the verified snapshot only, never reopen a caller's path.
    result = io.BytesIO()
    _verify(stream, pin.archive_size, pin.archive_sha256, 'archive_mismatch', result)
    result.seek(0)
    return result


def _local_archive(archive, pin):
    try:
        with _read(_local(archive), private=False) as (stream, info):
            if info.st_size != pin.archive_size:
                raise VpnError('archive_mismatch')
            return _archive_bytes(stream, pin)
    except FileNotFoundError:
        raise VpnError('archive_unavailable') from None


def _sources(mirrors):
    if mirrors is None:
        return ('github',)
    if type(mirrors) not in (list, tuple) or not 1 <= len(mirrors) <= 3:
        raise VpnError('invalid_mirrors')
    chosen = []
    for item in mirrors:
        if type(item) is not str or item in chosen or len(item) > 67:
            raise VpnError('invalid_mirrors')
        if item != 'github':
            provider, _, bucket = item.partition(':')
            if provider not in _BUCKET_HOSTS or not _BUCKET.fullmatch(bucket):
                raise VpnError('invalid_mirrors')
        chosen.append(item)
    return tuple(chosen)


def _remaining(deadline):
    remaining = deadline - monotonic()
    if remaining <= 0:
        raise VpnError('download_timeout')
    return remaining


def _connection(host, timeout, proxy=None):
    if proxy is None:
        return HTTPSConnection(host, timeout=timeout)
    connection = HTTPSConnection('127.0.0.1', proxy, timeout=timeout)
    connection.set_tunnel(host, 443)        # The certificate is checked for `host`, as without the proxy.
    return connection


@contextmanager
def _response(host, path, deadline, *, offset=0, if_range=None, proxy=None, wait=20):
    with closing(_connection(host, min(wait, _remaining(deadline)), proxy)) as connection:
        connection.connect()
        sock = connection.sock

        def expire():
            # A peer trickling data can otherwise reset the idle timeout
            # indefinitely, including while waiting for response headers.
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

        watchdog = threading.Timer(_remaining(deadline), expire)
        watchdog.daemon = True
        watchdog.start()
        try:
            headers = {'Accept-Encoding': 'identity', 'User-Agent': 'ProxyWorkbench'}
            if offset:
                headers['Range'] = f'bytes={offset}-'
                if if_range is not None:
                    headers['If-Range'] = if_range
            connection.request('GET', path, headers=headers)
            with connection.getresponse() as response:
                _remaining(deadline)
                yield response
        finally:
            watchdog.cancel()


class _Kept:
    """The beginning of an archive in a private file, for the next press and the next start of the application.

    Nothing here is trusted: only the checksum of the whole archive counts. The file is only appended to, so also a
    process that was killed leaves a true beginning. Without room or rights the download goes on without it.
    """

    def __init__(self, root, pin):
        self._root, self._place, self._limit = root, root.lstat(), pin.archive_size
        self._path = root / f'.part-{pin.archive_sha256}-{pin.archive_size}'
        self._file = self._lock = None
        self._useless = False

    def _reach(self, flags):
        """A descriptor of our own ordinary file, never of what a link points to."""
        fd = os.open(self._path, flags | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NONBLOCK', 0)
                     | getattr(os, 'O_NOFOLLOW', 0), 0o600)
        try:
            _safe(os.fstat(fd))
            _safe(self._path.lstat())
        except BaseException:
            os.close(fd)
            raise
        return fd

    def read(self):
        try:
            with os.fdopen(self._reach(os.O_RDONLY), 'rb') as stream:
                return stream.read(self._limit)
        except (OSError, VpnError):
            return b''

    def _open(self):
        """False while an earlier download still holds the file, such as one that has just been cancelled."""
        if not os.path.samestat(self._place, self._root.lstat()):
            raise VpnError('changed_file')
        lock = _writer(self._root, '.part.lock')
        try:
            lock.__enter__()
        except RuntimeError:
            return False
        self._lock = lock
        self._file = os.fdopen(self._reach(os.O_RDWR | os.O_CREAT), 'r+b')
        self._file.seek(0, os.SEEK_END)
        for old in self._root.glob('.part-*'):          # Of another version of the core.
            if old.name != self._path.name:
                old.unlink()
        return True

    def add(self, raw, block):
        """`block` has just been added to `raw`, which holds everything from the first byte."""
        if self._useless:
            return
        try:
            if self._file is None and not self._open():
                return
            if self._file.tell() != raw.tell() - len(block):
                self._file.seek(0)
                self._file.truncate()
                block = raw.getvalue()
            self._file.write(block)
            self._file.flush()
        except (OSError, VpnError):
            self._useless = True
            self.close()
            _discard_parts(self._root)          # Half a file on a full disk helps nobody.

    def clear(self):
        """These bytes were wrong. They must not come back with the next press."""
        try:
            if self._file is None:
                self._path.unlink()
            else:
                self._file.seek(0)
                self._file.truncate()
        except OSError:
            pass

    def close(self):
        file, lock, self._file, self._lock = self._file, self._lock, None, None
        try:
            if file is not None:
                empty = not file.tell()
                file.close()
                if empty:
                    self._path.unlink()
        except OSError:
            pass
        finally:
            if lock is not None:
                lock.__exit__(None, None, None)


def _discard_parts(root):
    """Somebody who still writes one of them goes on without a name for it."""
    for part in root.glob('.part-*'):
        try:
            part.unlink()
        except OSError:
            pass


class _Part:
    """What has arrived so far. A connection that was cut goes on from here, and the whole is verified at the end."""

    def __init__(self, pin, progress, kept):
        self.pin, self.raw, self._progress, self._kept = pin, io.BytesIO(), progress, kept
        self.raw.write(kept.read())
        self.earlier = self.size                # Bytes of an earlier press, as good or bad as they are.
        self.route = {}                         # How to reach the servers: more arguments of `_response`.
        progress(self.size, pin.archive_size)

    @property
    def size(self):
        return self.raw.tell()

    @property
    def complete(self):
        return self.size == self.pin.archive_size

    def verified(self):
        self.raw.seek(0)
        return _archive_bytes(self.raw, self.pin)

    def anew(self):
        self.raw, self.earlier = io.BytesIO(), 0
        self._kept.clear()
        self._progress(0, self.pin.archive_size)

    def take(self, response):
        total = self.pin.archive_size
        if response.status == 200:
            self.raw, self.earlier = io.BytesIO(), 0            # The server does not continue, it begins again.
        elif response.getheader('Content-Range') != f'bytes {self.size}-{total - 1}/{total}':
            raise VpnError('archive_mismatch')
        while self.size < total:
            block = response.read(min(_CHUNK, total - self.size))
            if not block:
                raise VpnError('download_failed')
            self.raw.write(block)
            self._kept.add(self.raw, block)
            self._progress(self.size, total)
        return self.verified()


def _fetch(pin, source, deadline, part=None):
    """One attempt. `source` is a name of this module, or (host, path) of a server that sends the file itself."""
    if type(source) is tuple:
        host, path = source
    elif source == 'github':
        host = 'github.com'
        path = f'/MetaCubeX/mihomo/releases/download/{pin.version}/{pin.archive}'
    elif source == 'copy':
        host, path = _COPY_HOST, f'{_COPY_PATH}{pin.version}/{pin.archive}'
    else:
        provider, _, bucket = source.partition(':')
        host = _BUCKET_HOSTS[provider]
        path = f'/{bucket}/mihomo/{pin.version}/{pin.archive}'
    try:
        for attempt in range(2):
            offset, route = (part.size, part.route) if part else (0, {})
            with _response(host, path, deadline, offset=offset, **route) as response:
                if response.status == 200 or response.status == 206 and offset:
                    size = response.getheader('Content-Length')
                    whole = pin.archive_size - (offset if response.status == 206 else 0)
                    if (size != str(whole) and (size is not None or source == 'copy')
                            or response.getheader('Content-Encoding', 'identity').lower() != 'identity'):
                        raise VpnError('archive_mismatch')
                    try:
                        verified = part.take(response) if part else _archive_bytes(response, pin)
                    except VpnError:
                        # Shutdown at the deadline can look like a short body.
                        _remaining(deadline)
                        raise
                    _remaining(deadline)
                    return verified
                if response.status == 416 and offset:
                    part.anew()                 # It has no such place in the file.
                if response.status not in (301, 302, 303, 307, 308):
                    raise VpnError('download_failed')
                # A signed redirect belongs only to this attempt.
                location = response.getheader('Location', '')
                if (source not in ('github', 'copy') or attempt or len(location) > 8192
                        or not location.isascii() or not location.isprintable()
                        or any(ch in location for ch in (' ', '#', '\\'))):
                    raise VpnError('download_refused')
                try:
                    url = urlsplit(location)
                except ValueError:
                    raise VpnError('download_refused') from None
                known = (url.netloc in _ASSET_HOSTS and _ASSET_PATH.fullmatch(url.path) if source == 'github' else
                         _COPY_ASSET.fullmatch(url.netloc) and url.path == path)
                if url.scheme != 'https' or not known:
                    raise VpnError('download_refused')
                host = url.netloc
                path = url.path + ('?' + url.query if url.query else '')
    except VpnError:
        raise
    except (OSError, HTTPException, ValueError):
        raise VpnError('download_failed') from None


def _download(pin, mirrors=None):
    sources = _sources(mirrors)
    deadline = monotonic() + _DOWNLOAD_SECONDS
    for index, source in enumerate(sources):
        # Reserve time for each remaining source. A redirect shares its
        # source's allocation; no fallback receives a fresh total timeout.
        left = len(sources) - index
        budget = _remaining(deadline)
        attempt_deadline = deadline - budget * (left - 1) / left
        try:
            return _fetch(pin, source, attempt_deadline)
        except VpnError as exc:
            if exc.code not in ('download_failed', 'download_timeout'):
                raise
            _remaining(deadline)
            if left == 1:
                raise


def _watched(pin, progress, detours, root):
    """The archive for a person who waits: `progress(bytes, total)`, and an exception in it ends the wait.

    It comes from GitHub or from the copy at SourceForge. `detours` return the port of a local proxy. All ways are
    tried in turn, and each goes on where the last one has ended: whatever comes together, its SHA-256 decides.
    What has arrived stays in `root`, and the next call goes on from there.
    """
    ways = [(source, way) for way in (None, *detours) for source in ('github', 'copy')]
    ways.sort(key=lambda item: item[1] is not None and item[0] == 'copy')       # GitHub knows its files best.
    return patient(pin, progress, ways, root)


def patient(pin, progress, ways, root):
    """A pinned archive by the first of `ways` that brings it: (source, None or a function with the port of a proxy)."""
    with closing(_Kept(root, pin)) as kept:
        return _patient(pin, _Part(pin, progress, kept), progress, ways)


def _patient(pin, part, progress, ways):
    deadline, misses = monotonic() + _PATIENT_SECONDS, 0
    while True:
        before, (source, way) = part.size, ways[0]
        try:
            if part.complete:                   # Only its last step was missing.
                return part.verified()
            part.route = dict(proxy=way and way(), wait=20 if before > part.earlier and not misses else 8)
            return _fetch(pin, source, deadline, part)
        except VpnError as exc:
            code = exc.code
            if code == 'archive_mismatch' and (source == 'github' or part.complete):
                earlier = part.earlier
                part.anew()
                if earlier:
                    continue                    # Its beginning was from an earlier press. The server may be right after all.
            if source != 'github' and code in ('archive_mismatch', 'download_refused'):
                code = 'download_failed'        # Its page for people, or a file of another day.
            # A connection that is cut early every time looks like progress and never ends.
            gained = part.size - before
            misses = misses + 1 if gained <= 0 else misses + .5 if gained < min(_WEAK, pin.archive_size // 100) else 0
            if code != 'download_failed' or misses >= max(_CUTS, len(ways)):
                raise VpnError(code) from None
        progress(part.size, pin.archive_size)
        if misses:
            ways.append(ways.pop(0))
        sleep(min(misses, 1) or 1)


def packed(name) -> Path | None:
    """The archive that the package of the application brings along, or None.

    On a Mac it lies in the bundle. On Windows and in an AppImage it lies beside the program: a program in one file
    unpacks itself at each start, and what it holds would be written to the disk every time.
    """
    folders = [Path(__file__).parents[1].joinpath('core')]
    if getattr(sys, 'frozen', False):
        folders.append(Path(sys.executable).parent)
    return next((path for folder in folders if name and (path := folder / name).is_file()), None)


def _packed(pin):
    """The packed archive as verified bytes, or None. It needs no network at all."""
    try:
        with open(packed(pin.archive) or os.devnull, 'rb') as stream:
            return _archive_bytes(stream, pin)
    except (OSError, VpnError):
        return None                             # Not packed, taken away or damaged: then it is downloaded.


def _unpack(archive, pin, output):
    try:
        if pin.member is None:
            with gzip.GzipFile(fileobj=archive, mode='rb') as source:
                _verify(source, pin.size, pin.sha256, 'binary_mismatch', output)
        else:
            with zipfile.ZipFile(archive) as package:
                entry, = package.infolist()
                if (entry.orig_filename != pin.member or entry.filename != pin.member
                        or entry.file_size != pin.size or entry.flag_bits & 1
                        or stat.S_IFMT(entry.external_attr >> 16) not in (0, stat.S_IFREG)):
                    raise VpnError('invalid_archive')
                with package.open(entry) as source:
                    _verify(source, pin.size, pin.sha256, 'binary_mismatch', output)
    except VpnError:
        raise
    except (gzip.BadGzipFile, zipfile.BadZipFile, ValueError, EOFError, RuntimeError, zlib.error):
        raise VpnError('invalid_archive') from None


def _binary(root, pin):
    path = root / pin.filename
    with _read(path) as (stream, info):
        if info.st_size != pin.size or (os.name == 'posix' and stat.S_IMODE(info.st_mode) != 0o500):
            raise VpnError('binary_mismatch')
        _verify(stream, pin.size, pin.sha256, 'binary_mismatch')
    return path


def _selection(root, pins, *, strict=False):
    try:
        with _read(root / 'active.json') as (stream, info):
            if info.st_size > 1024:
                raise ValueError
            state = json.loads(stream.read(1025), object_pairs_hook=_unique)
        # Only a native amd64 host may opt into its own baseline variant.
        # Neither the manifest nor the selection can add a host architecture.
        baseline = next(iter(pins.values())).target + '-compatible'
        if baseline in COMPATIBLE_TARGETS and state['platform'] == baseline:
            if set(state) != {'platform', 'version', 'previous'}:
                raise ValueError
            pins = _pins(baseline)
        active = pins[state['version']]
        prior = state['previous']
        if strict:
            if set(state) != {'platform', 'version', 'previous'} or not isinstance(state['platform'], str):
                raise ValueError
            if state['platform'] != active.target:
                raise VpnError('platform_mismatch')
            if prior is not None and (not _VERSION.fullmatch(prior)
                                      or tuple(map(int, prior[1:].split('.'))) >= _number(active)):
                raise ValueError
        # A newer package may have retired an old rollback pin. Its absence
        # must not disable the still-pinned active release.
        previous = pins.get(prior)
        if state['platform'] != active.target or (previous and _number(previous) >= _number(active)):
            raise ValueError
        return active, prior
    except FileNotFoundError:
        return None, None
    except VpnError:
        raise
    except (KeyError, ValueError, TypeError, RecursionError):
        raise VpnError('untrusted_version') from None


def _state(root, pins):
    active, prior = _selection(root, pins)
    if active and prior and active.target != next(iter(pins.values())).target:
        pins = _pins(active.target)
    return active, pins.get(prior)


@contextmanager
def _writer(root, name='.lock'):
    path = root / name
    try:
        os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    except FileExistsError:
        pass
    before = path.lstat()
    _safe(before)
    with exclusive_lock(path) as handle:
        if not os.path.samestat(os.fstat(handle.fileno()), before):
            raise VpnError('changed_file')
        yield


def _destination(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    _safe(info)
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


@contextmanager
def _publish(path, *, pin=None, selection=None):
    root = path.parent
    original = root.lstat()
    before = _destination(path)
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix='.stage-')
    staged = os.fstat(fd)
    try:
        with os.fdopen(fd, 'w+b') as stream:
            yield stream
            stream.flush()
            if pin and os.name == 'posix':
                os.fchmod(fd, 0o500)
            os.fsync(fd)
            if pin:
                # Verify what was written before replacing any installed file.
                stream.seek(0)
                _verify(stream, pin.size, pin.sha256, 'binary_mismatch')
                if _pins(pin.target).get(pin.version) != pin:
                    raise VpnError('invalid_manifest')
        def _commit():
            if not os.path.samestat(original, _root(root.parent).lstat()) or before != _destination(path):
                raise VpnError('changed_file')
            if selection is not None and selection != _destination(root / 'active.json'):
                raise VpnError('changed_file')
            ready = os.lstat(temp)
            _safe(ready)
            if not os.path.samestat(staged, ready):
                raise VpnError('changed_file')
            os.replace(temp, path)

        patiently(_commit)
    finally:
        try:
            def _remove():
                if os.path.samestat(original, root.lstat()) and os.path.samestat(staged, os.lstat(temp)):
                    Path(temp).unlink()

            patiently(_remove)
        except FileNotFoundError:
            pass


def _select(root, current, previous, *, selection=None):
    state = dict(platform=current.target, version=current.version, previous=previous.version if previous else None)
    with _publish(root / 'active.json', selection=selection) as stream:
        stream.write(json.dumps(state).encode('ascii'))


@contextmanager
def _errors():
    try:
        yield
    except VpnError:
        raise
    except FileNotFoundError:
        raise VpnError('not_installed') from None
    except (OSError, ValueError, TypeError, RuntimeError) as exc:
        raise VpnError('disk_full' if disk_full(exc) else 'storage_error') from None


def resolve_pinned(data: Path) -> tuple[Path, str, str]:
    """Private integration result: path, trusted executable SHA-256, release tag."""
    with _errors():
        pins = _pins(_target())
        root = _root(data)
        active, _ = _state(root, pins)
        if active is None:
            raise VpnError('not_installed')
        return _binary(root, active), active.sha256, active.version


def resolve(data: Path) -> Path:
    return resolve_pinned(data)[0]


def status(data: Path) -> dict:
    target = version = previous = active = None
    code = 'ok'
    try:
        with _errors():
            target = _target()
            pins = _pins(target)
            root = _root(data)
            active, prior = _state(root, pins)
            if active is None:
                raise VpnError('not_installed')
            if prior:
                try:
                    _binary(root, prior)
                    previous = prior.version
                except (OSError, VpnError):
                    pass
            _binary(root, active)
            version = active.version
    except VpnError as exc:
        code = exc.code
    result = dict(ok=code == 'ok', code=code, platform=target, version=version, previous=previous,
                  rollback_available=previous is not None)
    if active and active.target in COMPATIBLE_TARGETS:
        result['cpu'] = 'compatible'
    return result


def _inventory_entry(code, pin=None, recommendation=None):
    if recommendation is None:
        recommendation = {
            'not_installed': 'install_archive',
            'unsupported_platform': 'check_platform',
            'platform_mismatch': 'check_platform',
            'invalid_manifest': 'review_package',
            'untrusted_version': 'review_selection',
            'changed_file': 'retry',
            'no_previous': 'none',
            'retired_version': 'none',
            'not_checked': 'none',
        }.get(code, 'review_storage')
    return dict(version=pin.version if pin else None, verified=code == 'ok', code=code,
                recommendation=recommendation)


def _inspect_binary(root, pin, snapshots, recommendation):
    path = root / pin.filename
    try:
        snapshots[path] = _destination(path)
        if snapshots[path] is None:
            return _inventory_entry('binary_missing', pin)
        _binary(root, pin)
    except FileNotFoundError:
        raise VpnError('changed_file') from None
    except VpnError as exc:
        return _inventory_entry(exc.code, pin)
    except OSError:
        return _inventory_entry('storage_error', pin)
    return _inventory_entry('ok', pin, recommendation)


def inventory(data: Path) -> dict:
    """Diagnose both selected files without locking, installing or running them."""
    target = pinned = selected = None
    repair_available = rollback_available = False
    try:
        with _errors():
            target = _target()
            pins = _pins(target)
            pinned = next(iter(pins))
            root = _root(data)
            original = root.lstat()
            snapshots = {path: _destination(path) for path in (root / 'active.json', root / '.lock')}
            selected, prior = _selection(root, pins, strict=True)
            if selected is None:
                raise VpnError('not_installed' if snapshots[root / 'active.json'] is None else 'changed_file')
            if selected.target != target:
                pins = _pins(selected.target)
                if pins.get(selected.version) != selected:
                    raise VpnError('changed_file')
                pinned = next(iter(pins))
            active = _inspect_binary(root, selected, snapshots,
                                     'keep' if selected.version == pinned else 'update_optional')
            if prior in pins:
                previous = _inspect_binary(root, pins[prior], snapshots, 'rollback')
            else:
                previous = _inventory_entry('retired_version' if prior else 'no_previous')

            # Discard both verdicts if they no longer describe one selection.
            try:
                unchanged = os.path.samestat(original, _root(data).lstat())
            except FileNotFoundError:
                unchanged = False
            if (not unchanged or any(_destination(path) != stamp for path, stamp in snapshots.items())
                    or _pins(selected.target) != pins):
                raise VpnError('changed_file')

            code = active['code']
            if previous['code'] not in ('ok', 'binary_missing', 'binary_mismatch', 'no_previous', 'retired_version'):
                code = previous['code']
                active['recommendation'] = 'none'
            elif code in ('ok', 'binary_missing', 'binary_mismatch'):
                rollback_available = previous['verified']
                repair_available = not active['verified']
                if repair_available:
                    active['recommendation'] = 'repair_archive'
            elif previous['verified']:
                previous['recommendation'] = 'none'
    except VpnError as exc:
        code = exc.code
        active = _inventory_entry(code)
        previous = _inventory_entry('not_checked')
    result = dict(ok=code == 'ok', code=code, platform=target, pinned_version=pinned,
                  active=active, previous=previous, repair_available=repair_available,
                  rollback_available=rollback_available)
    if selected and selected.target in COMPATIBLE_TARGETS and code != 'changed_file':
        result['cpu'] = 'compatible'
    return result


def _linux_avx2():
    # Report what the OS exposes, never a CPUID guarantee. If processors
    # differ or the file is incomplete we cannot describe the whole host.
    with open('/proc/cpuinfo', 'rb') as stream:
        limit = 4 * 1024**2
        raw = stream.read(limit + 1)
    if len(raw) > limit or not raw.endswith(b'\n'):
        return None
    signals = set()
    for block in raw.strip().split(b'\n\n'):
        flags = [row.partition(b':')[2].split() for row in block.splitlines()
                 if row.partition(b':')[0].strip() == b'flags']
        if len(flags) != 1 or not flags[0]:
            return None
        signals.add(b'avx2' in flags[0])
    return signals.pop() if len(signals) == 1 else None


def _mac_avx2():
    import ctypes

    query = ctypes.CDLL(None, use_errno=True).sysctlbyname
    query.argtypes = [ctypes.c_char_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t),
                      ctypes.c_void_p, ctypes.c_size_t]
    query.restype = ctypes.c_int
    flag = ctypes.c_int(-1)
    size = ctypes.c_size_t(ctypes.sizeof(flag))
    if (query(b'hw.optional.avx2_0', ctypes.byref(flag), ctypes.byref(size), None, 0) == 0
            and size.value == ctypes.sizeof(flag) and flag.value in (0, 1)):
        return bool(flag.value)
    return None


def _windows_avx2():
    import ctypes

    # PF_AVX2_INSTRUCTIONS_AVAILABLE is defined from Windows 10 2004.
    if sys.getwindowsversion().build < 19041:
        return None
    query = ctypes.WinDLL('kernel32.dll', winmode=0x800).IsProcessorFeaturePresent
    query.argtypes = [ctypes.c_uint32]
    query.restype = ctypes.c_int
    return bool(query(40))


def _avx2():
    import ctypes
    try:
        if sys.platform == 'linux':
            return _linux_avx2()
        if sys.platform == 'darwin':
            return _mac_avx2()
        if sys.platform == 'win32':
            return _windows_avx2()
    except (AttributeError, ctypes.ArgumentError, OSError, TypeError, ValueError, OverflowError):
        pass
    return None


def cpu_inventory(data):
    """Add an explicitly requested local hint. Never change selection or file verification."""
    result = inventory(data)
    host = result['platform'] or ''
    active = result['active']
    info = {'selected': None, 'avx2': 'unknown', 'suggestion': None}
    result['cpu_info'] = info
    if host.endswith('-arm64'):
        info['avx2'] = 'not_required'
        info['suggestion'] = 'arm64'
    elif host + '-compatible' in COMPATIBLE_TARGETS:
        signal = _avx2()
        info['avx2'] = 'unknown' if signal is None else 'reported' if signal else 'not_reported'
        if active.get('verified'):
            info['selected'] = result.get('cpu', 'standard')
        if (signal is False and info['selected'] != 'compatible'
                and result['code'] in ('ok', 'not_installed')):
            try:
                # The build must actually be pinned for the current host.
                _pins(host + '-compatible')
                info['suggestion'] = 'compatible'
            except VpnError:
                pass
    return result


def install(data: Path, *, archive: Path | None = None, download: bool = False,
            mirrors: tuple[str, ...] | list[str] | None = None, cpu: str | None = None, guard=None,
            progress=None, detours=()) -> dict:
    if cpu not in (None, 'standard', 'compatible'):
        raise VpnError('invalid_arguments')
    if type(download) is not bool or (archive is None) != download:
        raise VpnError('choose_archive_or_download')
    if mirrors is not None:
        if not download:
            raise VpnError('invalid_mirrors')
        mirrors = _sources(mirrors)
    with _errors():
        target = _target()
        baseline = target + '-compatible'
        if cpu == 'compatible' and baseline not in COMPATIBLE_TARGETS:
            raise VpnError('unsupported_platform')
        pins = _pins(target)
        root = _root(data, create=True)
        original = root.lstat()
        before = _destination(root / 'active.json')
        # Determine the archive before reading or downloading it. Do not
        # implicitly switch a previously chosen CPU build on an update.
        selected = _selection(root, pins)[0] if before is not None else None
        variant = baseline if cpu == 'compatible' else selected.target if selected and cpu is None else target
        pin = next(iter((_pins(variant) if variant != target else pins).values()))
        if download:
            verified = _packed(pin) or (
                _download(pin, mirrors) if mirrors is not None else
                _watched(pin, progress, detours, root) if progress is not None else _download(pin))
        else:
            verified = _local_archive(archive, pin)
        # A download can take minutes. Recheck the directory before writing
        # anything, including the lock file, if it changed while we waited.
        if not os.path.samestat(original, _root(data).lstat()):
            raise VpnError('changed_file')
        with _writer(root):
            if _destination(root / 'active.json') != before:
                raise VpnError('changed_file')
            active, previous = _state(root, pins)
            if active != selected:
                raise VpnError('changed_file')
            if active and active != pin:
                _binary(root, active)
                # A rollback identifies an older *version* in the same
                # family. Never relabel a different CPU build as that file.
                previous = active if active.target == pin.target else None
            if guard is not None:
                # A higher-level catalog approval is bound to the exact build.
                guard(pin)
                if _destination(root / 'active.json') != before:
                    raise VpnError('changed_file')
            with _publish(root / pin.filename, pin=pin, selection=before) as output:
                _unpack(verified, pin, output)
            _binary(root, pin)
            if _destination(root / 'active.json') != before:
                raise VpnError('changed_file')
            if guard is not None:
                guard(pin)
                if _destination(root / 'active.json') != before:
                    raise VpnError('changed_file')
            _select(root, pin, previous, selection=before)
        _discard_parts(root)
        return status(data)


def move_from_intel(data: Path, *, archive: Path) -> dict:
    """Explicitly replace an old Mac Intel selection on Apple silicon, without launching either core."""
    with _errors():
        if _target() != 'darwin-arm64':
            raise VpnError('unsupported_platform')
        native = next(iter(_pins('darwin-arm64').values()))
        root = _root(data)
        original = root.lstat()
        with _writer(root):
            selection = _destination(root / 'active.json')
            if selection is None:
                raise VpnError('not_installed')
            old, _ = _selection(root, _pins('darwin-amd64'), strict=True)
            if old is None or _number(old) > _number(native):
                raise VpnError('untrusted_version')
            _binary(root, old)
            with _local_archive(archive, native) as verified:
                if not os.path.samestat(original, _root(data).lstat()):
                    raise VpnError('changed_file')
                if _destination(root / native.filename) is None:
                    with _publish(root / native.filename, pin=native, selection=selection) as output:
                        _unpack(verified, native, output)
            # A previous interrupted switch may already have published this file.
            # Keep the Intel binary and never nominate it as a native rollback.
            _binary(root, native)
            if (_target() != native.target or not os.path.samestat(original, _root(data).lstat())
                    or next(iter(_pins(native.target).values())) != native):
                raise VpnError('changed_file')
            _select(root, native, None, selection=selection)
        return status(data)


def repair(data: Path, *, archive: Path) -> dict:
    """Restore only the selected release, leaving the rollback record untouched."""
    with _errors():
        pins = _pins(_target())
        root = _root(data)
        original = root.lstat()
        with _writer(root):
            selection = _destination(root / 'active.json')
            active, _ = _state(root, pins)
            if selection is None or active is None:
                raise VpnError('not_installed')
            verified = _local_archive(archive, active)
            if not os.path.samestat(original, _root(data).lstat()):
                raise VpnError('changed_file')
            try:
                _binary(root, active)
            except FileNotFoundError:
                pass
            except VpnError as exc:
                if exc.code != 'binary_mismatch':
                    raise
            else:
                # A retry after a successful atomic replacement is a no-op.
                return status(data)
            with _publish(root / active.filename, pin=active, selection=selection) as output:
                _unpack(verified, active, output)
            return status(data)


def rollback(data: Path) -> dict:
    with _errors():
        pins = _pins(_target())
        root = _root(data)
        with _writer(root):
            _, previous = _state(root, pins)
            if previous is None:
                raise VpnError('rollback_unavailable')
            _binary(root, previous)
            _select(root, previous, None)
        return status(data)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse's default diagnostics can echo a private command line.
        self.exit(2, '{"ok":false,"code":"invalid_arguments"}\n')


def main(argv=None):
    parser = _Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--data', required=True, type=Path)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--archive', type=Path)
    action.add_argument('--move-from-intel', type=Path, metavar='ARCHIVE',
                        help='on Apple silicon, switch an existing Intel selection to the verified arm64 archive')
    action.add_argument('--repair', type=Path, metavar='ARCHIVE',
                        help='restore the selected release from a local archive without switching versions')
    action.add_argument('--download', action='store_true')
    parser.add_argument('--cpu', choices=('standard', 'compatible'), action='append',
                        help='with --archive or --download, explicitly choose the CPU build (compatible is x86-64 only)')
    parser.add_argument('--mirror', action='append', metavar='SOURCE',
                        help='with --download only: github, gcs:BUCKET or s3:BUCKET in request order')
    action.add_argument('--status', action='store_true')
    parser.add_argument('--cpu-info', action='store_true',
                        help='with --inventory, read local AVX2 availability without starting the core')
    action.add_argument('--inventory', action='store_true',
                        help='check the selected and rollback files and report offline recovery options')
    action.add_argument('--rollback', action='store_true')
    args = parser.parse_args(argv)
    if args.cpu_info and not args.inventory:
        parser.error('invalid_arguments')
    if args.cpu is not None and (len(args.cpu) != 1 or not (args.archive or args.download)):
        parser.error('invalid_arguments')
    if args.mirror is not None and not args.download:
        parser.error('invalid_mirrors')
    try:
        if args.status:
            result = status(args.data)
        elif args.inventory:
            result = cpu_inventory(args.data) if args.cpu_info else inventory(args.data)
        elif args.rollback:
            result = rollback(args.data)
        elif args.move_from_intel is not None:
            result = move_from_intel(args.data, archive=args.move_from_intel)
        elif args.repair is not None:
            result = repair(args.data, archive=args.repair)
        else:
            result = install(args.data, archive=args.archive, download=args.download, mirrors=args.mirror,
                             cpu=args.cpu[0] if args.cpu else None)
    except VpnError as exc:
        if exc.code == 'invalid_mirrors':
            parser.error('invalid_mirrors')
        result = dict(ok=False, code=exc.code)
    print(json.dumps(result, sort_keys=True))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())

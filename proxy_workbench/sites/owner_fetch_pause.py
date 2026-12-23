"""Private pause and HAR comparison state for the POSIX desktop signing route."""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import os
import stat


def _read_bytes(directory, name):
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    except FileNotFoundError:
        return None
    try:
        return _contents(fd)
    finally:
        os.close(fd)


def _contents(fd):
    info = os.fstat(fd)
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) != 0o600 or not 1 <= info.st_size <= 32):
        raise ValueError
    raw = os.read(fd, 33)
    if len(raw) != info.st_size:
        raise ValueError
    return raw


def _read(directory, name):
    raw = _read_bytes(directory, name)
    return 0.0 if raw is None else _parse(raw)


def _parse(raw):
    until = float(raw)
    if not 0 < until <= 253402300799 or raw != f'{until!r}\n'.encode('ascii'):
        raise ValueError
    return until


def _publish(directory, name, raw):
    stage = '.' + os.urandom(16).hex()
    fd = os.open(stage, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=directory)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(stage, name, src_dir_fd=directory, dst_dir_fd=directory)
    except BaseException:
        os.unlink(stage, dir_fd=directory)
        raise
    os.fsync(directory)


@contextmanager
def _locked(data):
    import fcntl

    folder = data / '.owner-fetch'
    folder.mkdir(mode=0o700, exist_ok=True)
    directory = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(directory)
        if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise ValueError
        fcntl.flock(directory, fcntl.LOCK_EX)
        yield directory
    finally:
        os.close(directory)


def comparison_key(data):
    """Persist only independent random bytes, never a request or a signing secret."""
    with _locked(data) as directory:
        name = 'har-key'
        key = _read_bytes(directory, name)
        if key is None:
            key = os.urandom(32)
            _publish(directory, name, key)
        if len(key) != 32:
            raise ValueError
        return key


def deadline(data, origin, *, extend_to=0.0, recover=False):
    """Read or extend the deadline under a stable lock across atomic replaces."""
    name = hashlib.sha256(origin.encode('ascii')).hexdigest()
    with _locked(data) as directory:
        if recover:
            _recover(directory, name)
        until = _read(directory, name)
        if extend_to > until:
            _publish(directory, name, f'{float(extend_to)!r}\n'.encode('ascii'))
            return extend_to
        return until


class Busy(Exception):
    """Another desktop has an active request for this origin."""


def _recover(directory, name):
    """Under the directory lock, merge a completed journal or stop on uncertainty."""
    import fcntl

    pending = name + '.pending'
    try:
        fd = os.open(pending, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    except FileNotFoundError:
        return
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Busy from None
        # A marker without a complete deadline means the outcome is unknown.
        # Never clear it automatically, even if an older deadline has expired.
        until = _parse(_contents(fd))
        if until > _read(directory, name):
            os.fsync(fd)
            os.replace(pending, name, src_dir_fd=directory, dst_dir_fd=directory)
        else:
            os.unlink(pending, dir_fd=directory)
        os.fsync(directory)
    finally:
        os.close(fd)


@contextmanager
def reserve(data, origin):
    """Fence one GET or report across desktops without holding the directory lock over I/O."""
    import fcntl

    name = hashlib.sha256(origin.encode('ascii')).hexdigest()
    pending = name + '.pending'
    with _locked(data) as directory:
        _recover(directory, name)
        fd = os.open(pending, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=directory)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if os.pwrite(fd, b'?\n', 0) != 2:
                raise OSError
            os.fsync(fd)
            os.fsync(directory)
        except BaseException:
            os.close(fd)
            os.unlink(pending, dir_fd=directory)
            raise

    keep = False

    def save(until):
        nonlocal keep
        keep = True
        raw = f'{float(until)!r}\n'.encode('ascii')
        if os.pwrite(fd, raw, 0) != len(raw):
            raise OSError
        os.fsync(fd)
        latest = deadline(data, origin, extend_to=until)
        keep = False
        return latest

    try:
        yield save
    finally:
        try:
            if not keep:
                with _locked(data) as directory:
                    os.unlink(pending, dir_fd=directory)
                    os.fsync(directory)
        finally:
            os.close(fd)

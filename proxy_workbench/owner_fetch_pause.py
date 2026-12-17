"""Private per-origin deadlines for the POSIX desktop signing route."""
from __future__ import annotations

import hashlib
import os
import stat


def _read(directory, name):
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    except FileNotFoundError:
        return 0.0
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.geteuid()
                or stat.S_IMODE(info.st_mode) != 0o600 or not 1 <= info.st_size <= 32):
            raise ValueError
        raw = os.read(fd, 33)
        until = float(raw)
        if (not 0 < until <= 253402300799 or len(raw) != info.st_size
                or raw != f'{until!r}\n'.encode('ascii')):
            raise ValueError
        return until
    finally:
        os.close(fd)


def _publish(directory, name, until):
    stage = '.' + os.urandom(16).hex()
    fd = os.open(stage, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=directory)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(f'{float(until)!r}\n'.encode('ascii'))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(stage, name, src_dir_fd=directory, dst_dir_fd=directory)
    except BaseException:
        os.unlink(stage, dir_fd=directory)
        raise
    os.fsync(directory)


def deadline(data, origin, *, extend_to=0.0):
    """Read or extend the deadline under a stable lock across atomic replaces."""
    import fcntl

    name = hashlib.sha256(origin.encode('ascii')).hexdigest()
    folder = data / '.owner-fetch'
    folder.mkdir(mode=0o700, exist_ok=True)
    directory = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(directory)
        if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise ValueError
        fcntl.flock(directory, fcntl.LOCK_EX)
        until = _read(directory, name)
        if extend_to > until:
            _publish(directory, name, extend_to)
            return extend_to
        return until
    finally:
        os.close(directory)

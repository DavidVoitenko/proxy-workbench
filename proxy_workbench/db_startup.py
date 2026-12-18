"""Bounded schema startup lock for all processes using the same local folder."""
from __future__ import annotations

from contextlib import contextmanager
import os
import time


# Allow a large pre-upgrade backup to complete, but never hang a second startup.
WAIT_SECONDS = 60.0


@contextmanager
def _posix(folder):
    import fcntl

    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    try:
        deadline = time.monotonic() + WAIT_SECONDS
        delay = 0.001
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("timed out waiting for database startup") from None
                time.sleep(min(delay, remaining))
                delay = min(delay * 2, 0.05)
        try:
            yield os.fstat(fd)
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


@contextmanager
def _windows(folder):
    import ctypes as c
    from ctypes import wintypes as w

    # A kernel mutex spans sessions, works before the database exists and
    # requires neither writes to the profile nor a stale lock file protocol.
    info = folder.stat()
    name = f"Global\\ProxyWorkbench-Startup-{info.st_dev:x}-{info.st_ino:x}"
    kernel = c.WinDLL("kernel32.dll", winmode=0x800, use_last_error=True)
    kernel.CreateMutexW.argtypes = (c.c_void_p, w.BOOL, w.LPCWSTR)
    kernel.CreateMutexW.restype = w.HANDLE
    kernel.WaitForSingleObject.argtypes = (w.HANDLE, w.DWORD)
    kernel.WaitForSingleObject.restype = w.DWORD
    kernel.ReleaseMutex.argtypes = kernel.CloseHandle.argtypes = (w.HANDLE,)
    handle = kernel.CreateMutexW(None, False, name)
    if not handle:
        raise c.WinError(c.get_last_error())
    try:
        result = kernel.WaitForSingleObject(handle, int(WAIT_SECONDS * 1000))
        if result == 258:  # WAIT_TIMEOUT
            raise TimeoutError("timed out waiting for database startup")
        if result not in (0, 0x80):  # WAIT_OBJECT_0 or WAIT_ABANDONED, both confer ownership.
            raise c.WinError(c.get_last_error())
        try:
            yield info
        finally:
            kernel.ReleaseMutex(handle)
    finally:
        kernel.CloseHandle(handle)


@contextmanager
def locked(path):
    """Serialize from the first existence check through the last schema commit.

    Keep the lock independent of the database inode. Opening/closing that
    file ourselves can interfere with SQLite's own POSIX record locks.
    """
    folder = path.resolve().parent
    with (_windows if os.name == "nt" else _posix)(folder) as locked_folder:
        if not os.path.samestat(locked_folder, path.resolve().parent.stat()):
            raise OSError("database folder changed while waiting for startup")
        yield

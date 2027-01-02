"""Explicit local data lifecycle helpers.

Only known runtime artifacts are removed. User-authored settings and denylist
files are preserved unless a caller explicitly removes them.
"""
from __future__ import annotations

from contextlib import contextmanager
import os
from pathlib import Path

from .held import remove_tree


RUNTIME_FILES = (
    "proxies.sqlite3",
    "proxies.sqlite3-wal",
    "proxies.sqlite3-shm",
    "sources-report.json",
    "source-freshness.json",
    "proxy-lists.json",
    "last-profile.txt",
    "gui-targets.json",
    "gui-sources.json",
    "gui-input.txt",
    "gui-selection.json",
    "gui-progress.json",
    "gui-job.json",
    "gui-run.log",
    "gui-address.json",
    "gui-stop",
    "gui-instance.lock",
    "workbench.lock",
)
RUNTIME_DIRS = ("exports",)


class DataBusy(RuntimeError):
    """Another part of Workbench holds the data folder. Nothing was changed."""


@contextmanager
def exclusive_lock(path, *, blocking=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = path.open('a+b')
    acquired = False
    try:
        if os.name == 'nt':
            import msvcrt
            # Lock byte zero even on an empty file. Concurrent writers must
            # not both try to initialize it before one of them gets the lock.
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK if blocking else msvcrt.LK_NBLCK, 1)
            acquired = True
            handle.seek(0, os.SEEK_END)
            if handle.tell() == 0:
                handle.write(b'0')
                handle.flush()
            handle.seek(0)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX if blocking else fcntl.LOCK_EX | fcntl.LOCK_NB)
            acquired = True
        yield handle
    except OSError as exc:
        if blocking:
            raise
        raise DataBusy('Данные уже используются другим процессом.') from exc
    finally:
        if acquired:
            try:
                if os.name == 'nt':
                    import msvcrt
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle, fcntl.LOCK_UN)
            except OSError:
                pass
        handle.close()


def clear_runtime(data, *, keep_lock=False):
    data = Path(data)
    removed = []
    for name in RUNTIME_FILES:
        if keep_lock and name.endswith(".lock"):
            continue
        path = data / name
        if path.exists() or path.is_symlink():
            path.unlink()
            removed.append(name)
    for name in RUNTIME_DIRS:
        path = data / name
        if path.exists():
            remove_tree(path)
            removed.append(name + "/")
    return removed

"""Files that another process holds for a moment, and folders with files that nobody may write."""
from __future__ import annotations

import os
import shutil
import stat
import sys
import time

#: Only Windows refuses a file that is being replaced or looked at by an antivirus. Elsewhere a refusal is about rights, and it stays.
TRIES, PAUSE = 40 if os.name == 'nt' else 1, .05
#: For a file that is written or removed while others wait, such as the connections of an event loop: a quarter of a second.
BRIEF = 5


def patiently(operation, tries=None):
    """The result of `operation`. A file that is held is no empty file: whoever takes it for one forgets what was saved there."""
    for left in reversed(range(min(TRIES, tries or TRIES))):
        try:
            return operation()
        except PermissionError:
            if not left:
                raise
            time.sleep(PAUSE)


def remove_tree(folder, *, ignore_errors=False):
    """`shutil.rmtree`, also for published results. They are read-only, and Windows does not delete a read-only file.

    Without this "Delete everything" left them on the disk there, and clearing the results failed after the first check.
    """
    root = os.fspath(folder)

    def writable(operation, path, _):
        path = os.fspath(path)
        for item in (os.path.dirname(path), path):
            if item.startswith(root) and not os.path.islink(item):  # What is around the folder keeps its rights.
                os.chmod(item, stat.S_IMODE(os.lstat(item).st_mode) | stat.S_IRWXU)
        if operation in (os.unlink, os.remove, os.rmdir):
            operation(path)
        else:                                   # The folder itself could not be read.
            shutil.rmtree(path)

    def tolerant(operation, path, problem):
        try:
            writable(operation, path, problem)
        except OSError:
            if not ignore_errors:
                raise
    shutil.rmtree(folder, **{'onexc' if sys.version_info >= (3, 12) else 'onerror': tolerant})

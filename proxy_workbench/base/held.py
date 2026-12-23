"""Files that another process holds for a moment."""
from __future__ import annotations

import os
import time

#: Only Windows refuses a file that is being replaced or looked at by an antivirus. Elsewhere a refusal is about rights, and it stays.
TRIES, PAUSE = 40 if os.name == 'nt' else 1, .05


def patiently(operation):
    """The result of `operation`. A file that is held is no empty file: whoever takes it for one forgets what was saved there."""
    for left in reversed(range(TRIES)):
        try:
            return operation()
        except PermissionError:
            if not left:
                raise
            time.sleep(PAUSE)

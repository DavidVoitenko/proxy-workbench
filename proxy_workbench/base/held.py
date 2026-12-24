"""Files that another process holds for a moment."""
from __future__ import annotations

import os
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

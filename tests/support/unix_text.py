"""The robots of the lists run on Linux only. Their tests write text as Linux does, on Windows too.

A module imports setUpModule from here, and unittest calls it before the first test of that module.
"""
from pathlib import Path
from unittest import addModuleCleanup, mock


def setUpModule():
    own = Path.write_text

    def write_text(self, data, encoding=None, errors=None, newline=None):
        return own(self, data, encoding=encoding, errors=errors, newline='\n' if newline is None else newline)

    patcher = mock.patch.object(Path, 'write_text', write_text)
    patcher.start()
    addModuleCleanup(patcher.stop)

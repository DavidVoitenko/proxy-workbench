"""Check the first write and cleanup using real local files and a Windows lock spy."""
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.base import maintenance


class WindowsExclusiveLockTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'writer.lock'
        self.events = []

        def locking(fd, mode, size):
            self.events.append((mode, size, os.lseek(fd, 0, os.SEEK_CUR), os.fstat(fd).st_size))

        self.api = SimpleNamespace(LK_LOCK=1, LK_NBLCK=2, LK_UNLCK=0, locking=Mock(side_effect=locking))
        self.enterContext(patch.object(maintenance, 'os', SimpleNamespace(name='nt', SEEK_END=os.SEEK_END)))
        self.enterContext(patch.dict(sys.modules, {'msvcrt': self.api}))

    def test_initialization_is_under_the_lock_and_does_not_repeat(self):
        for blocking in (True, False):
            with maintenance.exclusive_lock(self.path, blocking=blocking) as handle:
                self.assertEqual(handle.tell(), 0)
                self.assertEqual(handle.read(), b'0')
        self.assertEqual(self.events, [(1, 1, 0, 0), (0, 1, 0, 1), (2, 1, 0, 1), (0, 1, 0, 1)])

    def test_initialization_failure_releases_the_lock(self):
        handle = Mock(wraps=self.path.open('a+b'))
        handle.write.side_effect = PermissionError('fixture')
        with patch.object(Path, 'open', return_value=handle), self.assertRaises(PermissionError):
            with maintenance.exclusive_lock(self.path, blocking=True):
                self.fail('unexpected entry')
        self.assertEqual(self.events, [(1, 1, 0, 0), (0, 1, 0, 0)])
        handle.close.assert_called_once()

    def test_busy_file_is_not_initialized_or_unlocked(self):
        self.api.locking.side_effect = PermissionError('busy')
        with self.assertRaises(RuntimeError):
            with maintenance.exclusive_lock(self.path):
                self.fail('unexpected entry')
        self.api.locking.assert_called_once()
        self.assertEqual(self.path.stat().st_size, 0)

"""The standalone panel must read the same approved file on both Python platforms."""
from pathlib import Path
import os
import stat
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

from tests.proxies.export.test_home_assistant135 import panel


class PanelFiles(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.options = self.home / 'options.json'
        self.content = b'{"workbench_ipv4":"192.168.10.8","port":8765,"minimum":5}\r\n'
        self.options.write_bytes(self.content)
        (self.home / 'workbench.key').write_bytes(b'temporary-only\r\n')

    def test_platform_without_posix_open_flags_and_crlf(self):
        adapter = SimpleNamespace(O_RDONLY=os.O_RDONLY, O_BINARY=getattr(os, 'O_BINARY', 0),
                                  path=os.path, fdopen=os.fdopen, open=os.open, fstat=os.fstat, lstat=os.lstat)
        with patch.object(panel, 'os', adapter):
            target = panel.configure(self.options, self.home)
        self.assertEqual((target.host, target.port, target.minimum), ('192.168.10.8', 8765, 5))
        self.assertNotIn('temporary-only', repr(target))

    def test_changed_handle_metadata_and_reparse_files_are_refused(self):
        before = self.options.lstat()
        fields = dict(st_ino=before.st_ino, st_dev=before.st_dev, st_size=before.st_size,
                      st_mode=before.st_mode, st_mtime_ns=before.st_mtime_ns, st_ctime_ns=before.st_ctime_ns)
        altered = SimpleNamespace(**(fields | dict(st_ctime_ns=before.st_ctime_ns + 1)))
        with patch.object(panel.os, 'fstat', side_effect=(before, altered)), self.assertRaises(ValueError):
            panel._read(self.options, 4096)
        unsafe = SimpleNamespace(**fields, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
        with patch.object(panel.os, 'lstat', return_value=unsafe), patch.object(panel.os, 'open') as opened:
            with self.assertRaises(ValueError):
                panel._read(self.options, 4096)
            opened.assert_not_called()

    def test_replaced_same_length_file_does_not_change_destination(self):
        real_open = os.open

        def replaced(path, flags):
            other = self.home / 'replacement'
            other.write_bytes(self.content.replace(b'10.8', b'10.9'))
            os.replace(other, path)
            return real_open(path, flags)

        with patch.object(panel.os, 'open', replaced), self.assertRaises(ValueError):
            panel.configure(self.options, self.home)

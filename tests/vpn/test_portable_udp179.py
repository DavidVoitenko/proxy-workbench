"""One private pipe feeds the explicit UDP setup and then the vault unlock."""
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.vpn import udp as vpn_udp


@unittest.skipUnless(os.name == 'posix','AppImage')
class EchoInput(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(vpn_udp, '_PORTABLE_ECHO', None))
        self.key = os.urandom(32)
        self.line = '93.184.216.34:4322 ' + self.key.hex() + '\n'

    def pipe(self, line):
        read, write = os.pipe()
        with os.fdopen(write, 'w') as stream:
            stream.write(line)
        return self.enterContext(os.fdopen(read, 'r'))

    def test_password_is_left_for_existing_reader_and_key_is_never_exported(self):
        before = dict(os.environ)
        reader = self.pipe(self.line + 'next line\n')
        vpn_udp.configure_private_pipe(reader)
        self.assertEqual(reader.read(), 'next line\n')
        self.assertEqual(vpn_udp._settings(), (('93.184.216.34', 4322), self.key))
        self.assertEqual(dict(os.environ),before)
        with self.assertRaises(ValueError):
            vpn_udp.configure_private_pipe(self.pipe(self.line))

    def test_reject_untrusted_sources_incomplete_lines_and_bad_scope(self):
        with tempfile.TemporaryDirectory() as home:
            local = Path(home)/'input'
            local.write_text(self.line)
            for stream in (io.StringIO(self.line), self.enterContext(local.open()),
                           self.pipe(self.line.rstrip()), self.pipe(self.line.replace('93.184.216.34','127.0.0.1')),
                           self.pipe('x'*120+'\n'), self.pipe(self.line.replace(' ', '  '))):
                with self.assertRaises(ValueError) as caught:
                    vpn_udp.configure_private_pipe(stream)
                self.assertNotIn(self.key.hex(),str(caught.exception))
                self.assertIsNone(vpn_udp._PORTABLE_ECHO)

"""Discover the isolated Rust socket tests in the normal offline suite."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


@unittest.skipUnless(os.name == 'posix' and shutil.which('cargo'), 'requires Unix and Cargo')
class HelperProtocolTests(unittest.TestCase):
    def test_command_admission(self):
        crate = Path(__file__).resolve().parents[1] / 'native' / 'vpn-helper'
        with tempfile.TemporaryDirectory() as target:
            result = subprocess.run(
                ['cargo', 'test', '--offline', '--locked', '--all-targets'],
                cwd=crate, env=dict(os.environ, CARGO_TARGET_DIR=target), timeout=90,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            )
        self.assertEqual(result.returncode, 0, result.stdout)

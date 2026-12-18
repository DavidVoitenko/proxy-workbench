"""Home Assistant release archives are stable across Git line-ending settings."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile


class CheckoutCompatibility(unittest.TestCase):
    def test_lf_and_crlf_produce_identical_archives(self):
        source = Path(__file__).resolve().parents[1] / 'integrations/home-assistant'
        with tempfile.TemporaryDirectory() as tmp:
            builds = []
            for label, newline in (('lf', b'\n'), ('crlf', b'\r\n')):
                checkout = Path(tmp) / label
                shutil.copytree(source, checkout, ignore=shutil.ignore_patterns('__pycache__', '*.zip'))
                for path in checkout.rglob('*'):
                    if path.is_file():
                        path.write_bytes(path.read_bytes().replace(b'\r\n', b'\n').replace(b'\n', newline))
                for args in ([], ['--events']):
                    result = subprocess.run([sys.executable, '-B', 'package.py', *args], cwd=checkout,
                                            capture_output=True, text=True, timeout=10)
                    self.assertEqual(result.returncode, 0, result.stderr)
                archives = {path.name: path.read_bytes() for path in checkout.glob('*.zip')}
                self.assertEqual(len(archives), 2)
                for name in archives:
                    with ZipFile(checkout / name) as release:
                        for member in release.namelist():
                            self.assertNotIn(b'\r\n', release.read(member), member)
                builds.append(archives)
            self.assertEqual(*builds)

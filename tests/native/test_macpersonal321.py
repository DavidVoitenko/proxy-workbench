"""Compile the native UI and exercise its session offline, without signing an app."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


NATIVE = Path(__file__).resolve().parents[2] / 'native' / 'personal-vpn'


@unittest.skipUnless(sys.platform == 'darwin' and os.getuid() != 0 and
                     os.environ.get('PWB_TEST_SWIFT_PERSONAL') == '1', 'opt-in offline Swift compilation')
class MacPersonalSession(unittest.TestCase):
    def test_reviews_and_retries_without_system_preferences(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            swift = ['/usr/bin/xcrun', 'swiftc', '-module-cache-path', folder / 'cache',
                     NATIVE / 'PersonalVPN.swift']
            subprocess.run([*swift, '-typecheck', NATIVE / 'main.swift'], check=True, timeout=300)
            binary = folder / 'offline'
            subprocess.run([*swift, '-parse-as-library', NATIVE / 'OfflineTests.swift', '-o', binary],
                           check=True, timeout=300)
            result = subprocess.run([binary], check=True, stdout=subprocess.PIPE, timeout=30)
            self.assertEqual(result.stdout.strip(), b'PERSONAL_VPN_OFFLINE_OK')

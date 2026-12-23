"""Offline regression checks for the macOS PyInstaller OpenSSL collision."""
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'packaging'))

import build_macos as build
import notices
import pack_core


class MacOpenSSLTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.ssl = self.root / 'libssl.3.dylib'
        self.crypto = self.root / 'libcrypto.3.dylib'
        self.imports = self.enterContext(patch.object(build, '_cryptography_imports'))

    def test_dynamic_extension_pins_both_libraries_before_dependency_collection(self):
        self.ssl.touch()
        self.crypto.touch()
        self.imports.return_value = [('/usr/local/opt/openssl@3/lib/libssl.3.dylib', str(self.ssl)),
                                     ('/usr/lib/libSystem.B.dylib', None)]
        package = self.root / 'proxy_workbench'
        package.mkdir()
        (package / 'branding.py').write_text('PRODUCT_VERSION = "1.0"', encoding='utf-8')
        tray = self.root / 'tray'
        tray.touch()
        steps = {name: Mock() for name in ('Analysis', 'PYZ', 'EXE', 'COLLECT', 'BUNDLE')}
        steps['Analysis'].return_value.datas = []

        def compile_swift(command, **kwargs):
            Path(command[command.index('-o') + 1]).touch()

        with patch.object(sys, 'path', sys.path.copy()), \
                patch.object(build.tray_helper, 'stage', return_value=(tray, 'fixture')), \
                patch.object(build.platform, 'machine', return_value='x86_64'), \
                patch.object(pack_core, 'pack'), patch.object(pack_core, 'packed_files', return_value=[]), \
                patch.object(notices, 'frozen', return_value=[]), \
                patch.object(subprocess, 'run', side_effect=compile_swift):
            runpy.run_path(str(ROOT / 'packaging' / 'proxy-workbench-macos.spec'),
                           init_globals=dict(steps, SPECPATH=str(self.root / 'packaging')))
        binaries = list(steps['Analysis'].call_args.kwargs['binaries'])
        self.assertEqual(binaries, [(str(self.ssl), '.'), (str(self.crypto), '.')])

    def test_static_wheel_leaves_python_ssl_untouched(self):
        self.imports.return_value = [('/usr/lib/libSystem.B.dylib', None)]
        self.assertEqual(list(build.cryptography_binaries()), [])

    def test_unresolved_incomplete_or_mixed_pairs_stop_packaging(self):
        self.ssl.touch()
        for imports in (
                [(self.ssl.name, None)],
                [(self.ssl.name, str(self.ssl))],
                [(self.ssl.name, str(self.ssl)), (self.crypto.name, str(self.root / 'other' / self.crypto.name))]):
            with self.subTest(imports=imports), self.assertRaises(SystemExit):
                self.imports.return_value = imports
                list(build.cryptography_binaries())

    def test_startup_error_keeps_exit_failure_and_reports_only_missing_symbol(self):
        home = self.root / 'home'
        home.mkdir()
        process = Mock(returncode=1)
        process.poll.return_value = 1

        def launch(*args, stderr, **kwargs):
            stderr.write(b'ImportError: dlopen(/private/example): Symbol not found: _BIO_ADDR_copy\n')
            return process

        with patch.object(build, '_short_home', return_value=home), \
                patch.object(build, 'verify_local_explanation'), \
                patch.object(build, '_wait_no_helper', return_value=[]), \
                patch.object(subprocess, 'Popen', side_effect=launch), \
                self.assertRaisesRegex(build.BuildError, 'code 1.*missing symbol _BIO_ADDR_copy') as error:
            build.verify_launch(self.root, want_tray=False)
        self.assertNotIn('/private/example', str(error.exception))
        self.assertFalse(home.exists())

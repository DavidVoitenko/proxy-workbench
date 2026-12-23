"""Offline checks of the Intel package: which OpenSSL it takes, and from which macOS on every part of it runs."""
import gzip
from importlib import metadata
import json
from pathlib import Path
import plistlib
import re
import runpy
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'packaging'))

import build_macos as build
import intel_cryptography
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
        branding = package / 'base/branding.py'
        branding.parent.mkdir(parents=True)
        branding.write_text('PRODUCT_VERSION = "1.0"', encoding='utf-8')
        tray = self.root / 'tray'
        tray.touch()
        steps = {name: Mock() for name in ('Analysis', 'PYZ', 'EXE', 'COLLECT', 'BUNDLE')}
        steps['Analysis'].return_value.datas = []
        found = steps['Analysis'].return_value.binaries = [
            ('libcrypto.dylib', '/usr/local/lib/libcrypto.dylib', 'BINARY'), ('libcrypto.3.dylib', str(self.crypto), 'BINARY')]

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
        # The words that find a library on Linux must not bring the one of Homebrew beside it.
        self.assertEqual(steps['Analysis'].return_value.binaries, found[1:])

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


def native(*system, old=False):
    """The beginning of a native file of macOS for one processor, with a command before the one that names the system."""
    version = struct.pack('<BBH', *reversed(system))
    command = struct.pack('<II', 0x24, 16) + version + bytes(4) if old else struct.pack('<III', 0x32, 24, 1) + version + bytes(8)
    return b'\xcf\xfa\xed\xfe' + struct.pack('<12xI12x', 2) + struct.pack('<II', 0x1b, 24) + bytes(16) + command


def universal(*parts):
    data, place = b'\xca\xfe\xba\xbe' + struct.pack('>I', len(parts)), 4096
    for part in parts:
        data += struct.pack('>8xII4x', place, len(part))
        place += 4096
    return data.ljust(4096, b'\0') + b''.join(part.ljust(4096, b'\0') for part in parts)


class OldestSystemTests(unittest.TestCase):
    def test_reads_both_commands_every_processor_and_nothing_else(self):
        self.assertEqual(build.oldest_system(native(15, 0, 0)), (15, 0, 0))
        self.assertEqual(build.oldest_system(native(10, 13, 6, old=True)), (10, 13, 6))
        self.assertEqual(build.oldest_system(universal(native(10, 13, 0), native(11, 0, 0))), (11, 0, 0))
        for other in (b'', b'text', b'\x7fELF' + bytes(60), b'\xca\xfe\xba\xbe\0\0\0\x41' + bytes(60)):
            self.assertIsNone(build.oldest_system(other), other[:8])
        with self.assertRaises(build.BuildError):
            build.oldest_system(native(11, 0, 0)[:56] + struct.pack('<II', 0x1b, 24) + bytes(16))

    def test_a_part_that_needs_a_newer_system_than_promised_stops_the_build(self):
        bundle = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'App.app'
        folder = bundle / 'Contents' / 'Frameworks'
        folder.mkdir(parents=True)
        (bundle / 'Contents' / 'Info.plist').write_bytes(plistlib.dumps(dict(LSMinimumSystemVersion='11.0')))
        (folder / 'text.txt').write_text('no native file', encoding='utf-8')
        self.assertEqual(build.verify_system(bundle), {})
        (folder / 'library.so').write_bytes(universal(native(10, 13, 0), native(11, 0, 0)))
        (folder / 'core.gz').write_bytes(gzip.compress(native(11, 0, 0)))
        self.assertEqual(build.verify_system(bundle),
                         {'Contents/Frameworks/core.gz': (11, 0, 0), 'Contents/Frameworks/library.so': (11, 0, 0)})
        for name, data in {'libcrypto.3.dylib': native(15, 0, 0), 'core.gz': gzip.compress(native(12, 0, 0)),
                           'library.so': universal(native(10, 13, 0), native(11, 0, 1))}.items():
            before = (folder / name).read_bytes() if (folder / name).exists() else None
            (folder / name).write_bytes(data)
            with self.subTest(name=name), self.assertRaisesRegex(build.BuildError, r'promises macOS 11\.0.*\n.*' + re.escape(name)):
                build.verify_system(bundle)
            (folder / name).write_bytes(before) if before else (folder / name).unlink()

    def test_both_workflows_build_the_library_before_pip_takes_another(self):
        for name in ('ci.yml', 'release.yml'):
            text = (ROOT / '.github/workflows' / name).read_text(encoding='utf-8')
            job = text[:re.search(r'^ +[^#\n]*packaging/build_macos\.py', text, re.M).start()]
            job = job[job.rindex('- os: macos-15-intel'):]
            own, others = job.index('python packaging/intel_cryptography.py'), job.index('--requirement requirements.txt')
            self.assertLess(own, others, name)
            self.assertIn("if: matrix.arch == 'x86_64'", job[:own])

    def test_the_openssl_is_the_one_of_the_ready_builds(self):
        found = [part['version'] for file in metadata.distribution('cryptography').files or ()
                 if 'sboms' in file.parts and file.suffix == '.json' and Path(file.locate()).is_file()
                 for part in json.loads(file.read_text(encoding='utf-8')).get('components', ()) if part['name'] == 'openssl']
        # The Rust package that calls the library has the same name and versions like 0.10.
        found = [version for version in found if not version.startswith('0.')]
        if not found:
            self.skipTest('This cryptography was compiled here or by a distribution.')
        self.assertEqual(found, [intel_cryptography.OPENSSL])
        self.assertRegex(intel_cryptography.SHA256, r'\A[0-9a-f]{64}\Z')

    def test_other_machines_have_nothing_to_build(self):
        for system, machine in (('darwin', 'arm64'), ('linux', 'x86_64'), ('win32', 'AMD64')):
            with self.subTest(system=system), patch.object(sys, 'platform', system), \
                    patch.object(intel_cryptography.platform, 'machine', return_value=machine), \
                    patch.object(intel_cryptography.subprocess, 'run') as run, patch('builtins.print'):
                self.assertEqual(intel_cryptography.main(), 0)
                run.assert_not_called()

    def test_a_changed_source_of_openssl_is_refused(self):
        answer = Mock()
        answer.__enter__ = Mock(return_value=Mock(read=Mock(return_value=b'changed')))
        answer.__exit__ = Mock(return_value=False)
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with patch.object(intel_cryptography.urllib.request, 'urlopen', return_value=answer), \
                self.assertRaisesRegex(SystemExit, 'checksum'):
            intel_cryptography.source(folder)
        self.assertEqual(list(folder.iterdir()), [])

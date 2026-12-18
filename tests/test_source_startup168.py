"""Run native source launchers with temporary environments and local wheels only."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests.test_embedded176 import wheel


ROOT = Path(__file__).resolve().parents[1]
WINDOWS = os.name == 'nt'


class SourceStartupTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.project = self.home / 'source with spaces'
        self.project.mkdir()
        for name in ('Start.command', 'run.sh', 'Start.bat', 'source_dependencies.py', 'requirements.txt'):
            shutil.copy2(ROOT / name, self.project)
        (self.project / 'proxy_workbench.py').write_text(
            'import json, sys; print(json.dumps(sys.argv[1:]))\n', encoding='utf-8')
        self.venv = self.project / '.venv'
        self.python = self.venv / ('Scripts/python.exe' if WINDOWS else 'bin/python')
        self.marker = self.venv / '.dependencies-ready'
        requirements = (self.project / 'requirements.txt').read_bytes()
        self.digest = hashlib.sha256(requirements).hexdigest()
        self.wheels = self.home / 'local wheels'
        self.wheels.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(('PIP_', 'PYTHON'))}
        self.env.update(PIP_CONFIG_FILE=os.devnull, PIP_NO_INDEX='1', PIP_NO_CACHE_DIR='1',
                        PIP_FIND_LINKS=self.wheels.as_uri(), PYTHONUTF8='1', HOME=str(self.home),
                        PROXY_WORKBENCH_PAUSE_ON_ERROR='0')
        pins = dict(line.split('==') for line in requirements.decode().splitlines())
        self.tz_version = pins['tzdata']
        wheel(self.wheels, 'httpx', pins['httpx[socks]'], {'httpx/__init__.py': b'AsyncClient = object'},
              ['Provides-Extra: socks', 'Requires-Dist: socksio==1.*; extra == "socks"'])
        wheel(self.wheels, 'socksio', '1.0.0', {'socksio/__init__.py': b'SOCKS5Connection = object'})
        wheel(self.wheels, 'keyring', pins['keyring'], {'keyring/__init__.py': b'get_password = object'})
        wheel(self.wheels, 'tzdata', self.tz_version, {'tzdata/__init__.py': b''})
        wheel(self.wheels, 'cryptography', pins['cryptography'], {
            'cryptography/__init__.py': b'',
            'cryptography/hazmat/primitives/ciphers/aead.py': b'AESGCM = object',
        })

    def launch(self, *, command=False, success=True):
        args = ['--data', 'папка с пробелами']
        if WINDOWS:
            cmd = ['cmd', '/d', '/c', 'Start.bat']
        else:
            cmd = [str(self.project / ('Start.command' if command else 'run.sh'))]
        result = subprocess.run([*cmd, *args], cwd=self.project if WINDOWS else self.home,
                                env=self.env, capture_output=True, encoding='utf-8', timeout=90)
        if success:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(json.loads(result.stdout), args)
            self.assertEqual(self.marker.read_text().strip(), self.digest)
        else:
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn('--data', result.stdout)
            self.assertFalse(self.marker.exists())
        return result.stdout + result.stderr

    def test_existing_environment_and_repairs_use_only_required_wheels(self):
        self.launch(command=True)
        site = Path(subprocess.check_output([self.python, '-c', 'import sysconfig; print(sysconfig.get_path("purelib"))'],
                                            env=self.env, encoding='utf-8').strip())
        # No pip, missing marker and stale marker must all work while the packages are healthy.
        pip = site / 'pip'
        pip.rename(site / 'saved-pip')
        self.marker.unlink()
        self.launch()
        self.marker.write_bytes(b'old digest\n')
        self.launch(command=True)
        (site / 'saved-pip').rename(pip)

        # The marker is current throughout. Keep unrelated wheels unavailable during repair.
        for path in self.wheels.glob('*.whl'):
            if path.name.startswith(('httpx-', 'keyring-')):
                path.rename(self.home / path.name)
        (site / 'cryptography/hazmat/primitives/ciphers/aead.py').unlink()
        (site / 'socksio/__init__.py').unlink()
        tz_metadata = site / f'tzdata-{self.tz_version}.dist-info/METADATA'
        tz_metadata.write_bytes(tz_metadata.read_bytes().replace(self.tz_version.encode(), b'2000.1'))
        self.launch()
        self.assertIn(self.tz_version, tz_metadata.read_text())
        self.assertTrue((site / 'socksio/__init__.py').exists())
        self.assertTrue((site / 'cryptography/hazmat/primitives/ciphers/aead.py').exists())

        (site / 'keyring/__init__.py').unlink()
        self.assertIn('PIP_FIND_LINKS', self.launch(success=False))
        # pip succeeds but the replacement is still broken. The app must stay stopped.
        version = next(self.home.glob('keyring-*.whl')).name.split('-')[1]
        wheel(self.wheels, 'keyring', version, {'keyring/__init__.py': b'raise OSError("broken fixture")'})
        self.assertIn('broken fixture', self.launch(command=True, success=False))

    def test_broken_existing_venv_is_preserved(self):
        self.venv.mkdir()
        note = self.venv / 'keep'
        note.write_bytes(b'preserved')
        self.launch(success=False)
        self.assertEqual(note.read_bytes(), b'preserved')
        self.assertFalse(self.python.exists())

    @unittest.skipIf(WINDOWS, 'POSIX interpreter stand-in')
    def test_unsupported_python_stops_before_pip(self):
        self.python.parent.mkdir(parents=True)
        self.python.write_text('#!/bin/sh\ncase "$2" in *version_info*) exit 1;; esac\ntouch unexpected\n')
        self.python.chmod(0o755)
        self.assertIn('3.11', self.launch(success=False))
        self.assertFalse((self.project / 'unexpected').exists())

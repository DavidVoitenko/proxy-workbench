"""Offline local wheel metadata, selection and handover through the public CLI."""
import base64
from contextlib import redirect_stdout, redirect_stderr
import hashlib
import io
import json
import os
import shutil
import subprocess
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from proxy_workbench import __main__ as app


def wheel(directory, name, *, tag='py3-none-any', deps=(), extra=None, version='1.0', bad_record=False):
    base = f'{name}-{version}'
    info = base + '.dist-info/'
    path = directory / f'{base}-{tag}.whl'
    meta = ['Metadata-Version: 2.1', f'Name: {name}', f'Version: {version}']
    meta += [f'Requires-Dist: {dep}' for dep in deps]
    if extra:
        meta.append('Provides-Extra: ' + extra)
    files = {
        info + 'METADATA': ('\n'.join(meta) + '\n').encode(),
        info + 'WHEEL': f'Wheel-Version: 1.0\nTag: {tag}\n'.encode(),
        name + '/__init__.py': b'raise AssertionError("wheel executed")',
    }
    record = []
    for key, raw in files.items():
        digest = base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).decode().rstrip('=')
        record.append(f'{key},sha256={digest},{len(raw)}')
    record.append(info + 'RECORD,,')
    if bad_record:
        files[name + '/__init__.py'] = b'changed'
    with zipfile.ZipFile(path, 'w') as archive:
        for key, raw in files.items():
            archive.writestr(key, raw)
        archive.writestr(info + 'RECORD', '\n'.join(record) + '\n')
    return path


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'requires private Windows mkdir support')
class WheelKitTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.source = self.home / 'private wheels'
        self.source.mkdir()
        self.kit = self.home / 'clean kit'
        self.pins = self.home / 'trusted.txt'
        self.pins.write_text('client[socks]==1.0\n')
        self.client = wheel(self.source, 'client', extra='socks',
                            deps=['support>=1; extra == "socks"', 'unused; python_version < "2"'])
        self.support = wheel(self.source, 'support')
        wheel(self.source, 'spare')

    def cli(self, *args):
        output = io.StringIO()
        with redirect_stdout(output), patch('subprocess.Popen', side_effect=AssertionError('unexpected process')):
            status = app.main(['offline-kit', *map(str, args)])
        result = json.loads(output.getvalue())
        self.assertNotIn(str(self.home), output.getvalue())
        self.assertEqual(status, 0 if result['ok'] else 1)
        return result

    def create(self):
        return self.cli('create', '--kit', self.kit, '--python-wheels', '--requirements', self.pins, self.source)

    def verify(self, digest):
        return self.cli('verify', '--kit', self.kit, '--python-wheels', '--lock-sha256', digest)

    def test_selects_extra_verifies_moved_kit_and_detects_changes(self):
        made = self.create()
        self.assertEqual(made['wheels'], 2)
        self.assertEqual(self.create()['code'], 'kit_exists')
        self.kit = self.kit.rename(self.home / 'moved kit')
        self.assertEqual({p.name for p in self.kit.iterdir()},
                         {self.client.name, self.support.name, 'requirements.txt', 'requirements.lock'})
        digest = made['lock_sha256']
        self.assertEqual(self.verify(digest.upper()), made)
        self.assertEqual(self.verify('0' * 64)['code'], 'wheel_lock_mismatch')
        injected = self.kit / 'spare.py'
        injected.touch()
        self.assertEqual(self.verify(digest)['code'], 'unexpected_file')
        injected.unlink()
        local = self.kit / self.support.name
        local.write_bytes(local.read_bytes() + b'changed')
        self.assertEqual(self.verify(digest)['code'], 'wheel_lock_mismatch')
        local.unlink()
        self.assertEqual(self.verify(digest)['code'], 'wheel_missing')
        local.symlink_to(self.support)
        self.assertEqual(self.verify(digest)['code'], 'unsafe_path')

    def test_separate_verifier_on_destination_without_project(self):
        self.pins.write_text('# private home path\nclient[socks]==1.0\n')
        made = self.create()
        self.assertNotIn('private', (self.kit / 'requirements.txt').read_text())
        script = self.home / 'check.py'
        shutil.copyfile(Path(__file__).resolve().parents[2] / 'proxy_workbench/delivery/portable_wheels.py', script)
        command = [sys.executable, '-B', str(script), '--kit', str(self.kit),
                   '--lock-sha256', made['lock_sha256']]
        env = dict(os.environ, HOME=str(self.home),
                   PYTHONPATH=str(Path(__file__).resolve().parents[1] / 'fixtures/offline'))
        result = subprocess.run(command, env=env, cwd=self.home, text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), made)

    def test_incompatible_ambiguous_and_missing_dependencies(self):
        self.support.unlink()
        self.assertEqual(self.create()['code'], 'wheel_missing')
        wheel(self.source, 'support', tag='cp29-cp29-macosx_11_0_arm64')
        self.assertEqual(self.create()['code'], 'wheel_incompatible')
        wheel(self.source, 'support')
        wheel(self.source, 'support', version='1.1')
        self.assertEqual(self.create()['code'], 'wheel_ambiguous')
        self.assertFalse(self.kit.exists())

    def test_bad_record_or_direct_url_stops_before_publication(self):
        wheel(self.source, 'support', bad_record=True)
        self.assertEqual(self.create()['code'], 'wheel_record_mismatch')
        wheel(self.source, 'support', deps=['other @ https://example.invalid/other.whl'])
        self.assertEqual(self.create()['code'], 'wheel_direct_url')
        self.pins.write_text('client>=1.0\n')
        self.assertEqual(self.create()['code'], 'exact_python_pins_required')
        self.assertFalse(self.kit.exists())

    def test_verifier_requires_external_lock_digest(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
            self.cli('verify', '--kit', self.kit, '--python-wheels')
        self.assertEqual(caught.exception.code, 2)

"""Offline Windows embeddable assembly. Never execute the synthetic PE files."""
import base64
from contextlib import redirect_stdout
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import struct
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import patch
import zipfile

from proxy_workbench import __version__
from proxy_workbench.delivery import portable_wheels
from tests.support.offline_guard import offline_network

ROOT = Path(__file__).resolve().parents[2]
with patch.object(sys, 'path', [str(ROOT / 'packaging'), *sys.path]):
    import build_windows_embedded as builder


def zip_bytes(files):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            if isinstance(name, str) and '\\' in name:
                # ZipInfo normalizes backslashes on Windows before writing.
                info = zipfile.ZipInfo()
                info.filename = name
                name = info
            archive.writestr(name, data)
    return stream.getvalue()


def pe(subsystem=3, *, dll=True, machine=0x8664):
    image = bytearray(256)
    image[:2] = b'MZ'
    struct.pack_into('<I', image, 0x3c, 64)
    struct.pack_into('<4sH', image, 64, b'PE\0\0', machine)
    struct.pack_into('<HH', image, 64 + 22, 0x2002 if dll else 2, 0x20b)
    struct.pack_into('<H', image, 64 + 24 + 68, subsystem)
    return bytes(image)


def wheel(folder, name, version, files, metadata=()):
    base = f'{name.replace("-", "_")}-{version}'
    info = base + '.dist-info/'
    files[info + 'METADATA'] = ('\n'.join(['Metadata-Version: 2.1', f'Name: {name}',
                                         f'Version: {version}', *metadata]) + '\n').encode()
    files[info + 'WHEEL'] = b'Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n'
    record = io.StringIO()
    rows = csv.writer(record)
    for path, data in files.items():
        digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip('=')
        rows.writerow((path, 'sha256=' + digest, len(data)))
    rows.writerow((info + 'RECORD', '', ''))
    files[info + 'RECORD'] = record.getvalue().encode()
    path = folder / (base + '-py3-none-any.whl')
    path.write_bytes(zip_bytes(files))
    return path


def application(folder):
    config = tomllib.loads((ROOT / 'pyproject.toml').read_text('utf-8'))
    setup = config['tool']['setuptools']
    files = {path.relative_to(ROOT).as_posix(): path.read_bytes()
             for path in (ROOT / 'proxy_workbench').rglob('*.py')}
    for package, names in setup['package-data'].items():
        target = package.replace('.', '/')
        for name in names:
            files[target + '/' + name] = (ROOT / setup['package-dir'].get(package, target) / name).read_bytes()
    return wheel(folder, 'proxy-workbench', __version__, files,
                 ['Requires-Dist: ' + dep for dep in config['project']['dependencies']])


class EmbeddedTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.version = '3.14.10'
        self.runtime = self.home / f'python-{self.version}-embed-amd64.zip'
        self.files = {
            'python.exe': pe(dll=False), 'pythonw.exe': pe(2, dll=False),
            'python314._pth': b'python314.zip\n.\n#import site\n',
            'python314.zip': zip_bytes({'encodings/__init__.pyc': b'x', 'sqlite3/__init__.pyc': b'y'}),
            'python314.dll': pe(), 'python3.dll': pe(), 'sqlite3.dll': pe(),
            '_ssl.pyd': pe(), '_socket.pyd': pe(), '_sqlite3.pyd': pe(), '_ctypes.pyd': pe(),
            'LICENSE.txt': b'synthetic',
        }
        self.runtime.write_bytes(zip_bytes(self.files))

    def test_build_and_launch_with_host_python(self):
        source = self.home / 'wheel source'
        source.mkdir()
        roots = ROOT / 'requirements.txt'
        for line in roots.read_text().splitlines():
            package, version = line.split('==')
            name = package.partition('[')[0]
            meta = ['Provides-Extra: socks', 'Requires-Dist: socksio; extra == "socks"'] if name == 'httpx' else []
            wheel(source, name, version, {}, meta)
        wheel(source, 'socksio', '1.0', {})
        kit = self.home / 'kit'
        kit.mkdir()
        payload, report = portable_wheels._resolve(source, roots.read_bytes())
        for name, data in payload.items():
            (kit / name).write_bytes(data)
        app = application(self.home)
        args = ['--runtime', str(self.runtime), '--runtime-sha256', builder._sha(self.runtime.read_bytes()),
                '--wheel', str(app), '--wheel-sha256', builder._sha(app.read_bytes()), '--include-preview',
                '--wheelhouse', str(kit), '--lock-sha256', report['lock_sha256'], '--out', str(self.home)]
        output = io.StringIO()
        # Exercise the real resolver with a kit for this host. Only the
        # on-Windows builder gate is substituted for this synthetic test.
        with patch.object(builder, '_host_python', return_value=self.version), redirect_stdout(output):
            builder.main(args)
        result = json.loads(output.getvalue())
        archive = self.home / result['zip']
        self.assertEqual(result['zip_sha256'], builder._sha(archive.read_bytes()))
        self.assertEqual(result['dependency_wheels'], 5)
        with zipfile.ZipFile(archive) as built:
            self.assertTrue(all(name.startswith('Proxy Workbench/') for name in built.namelist()))
            built.extractall(self.home)
        root = self.home / 'Proxy Workbench'
        self.assertFalse((root / 'data').exists())
        self.assertEqual((root / 'python314._pth').read_bytes(), b'python314.zip\r\n.\r\nLib\r\n')
        self.assertIn('"%~dp0pythonw.exe" -IB', (root / 'START.cmd').read_text())
        self.assertIn('"%~dp0embedded_launcher.py" %*', (root / 'proxy-workbench-cli.cmd').read_text())
        self.assertEqual(builder._sha((root / 'portable-sha256.json').read_bytes()), result['manifest_sha256'])

        # The real host interpreter and installed dependencies run the packaged
        # Workbench sources. Simulate only the executable location. No Windows
        # interpreter, network, browser or child process can be started.
        bootstrap = """
import runpy, sys
from pathlib import Path
def guard(event, args):
    if event in ('socket.connect', 'socket.bind', 'socket.getaddrinfo', 'webbrowser.open', 'subprocess.Popen'):
        raise AssertionError(event)
sys.addaudithook(guard)
root = Path(sys.argv.pop(1))
sys.executable = str(root / 'python.exe')
sys.path.insert(0, str(root / 'Lib'))
runpy.run_path(str(root / 'embedded_launcher.py'), run_name='__main__')
"""

        def launch(*options, code=0):
            proc = subprocess.run([sys.executable, '-IB', '-c', bootstrap, str(root), *options],
                                  cwd=self.home, env=dict(os.environ, PROXY_WORKBENCH_DATA=str(self.home / 'bad')),
                                  capture_output=True, timeout=30)
            self.assertEqual(proc.returncode, code, proc.stderr)
            return proc.stdout

        layout = json.loads(launch('--print-paths'))['layout']
        self.assertEqual(layout['mode'], 'portable')
        self.assertEqual(Path(layout['data']), root / 'data')
        self.assertTrue((root / 'data' / '.proxy-workbench-profile-v1').is_file())
        self.assertIn(__version__.encode(), launch('--version'))
        self.assertIn(b'--no-browser', launch('gui', '--help'))
        launch('--data', str(self.home / 'bad'), code=2)
        self.assertFalse((self.home / 'bad').exists())
        (root / 'Lib/proxy_workbench/ui/index.html').write_bytes(b'changed')
        launch('--version', code=2)
        with patch.object(builder, '_host_python', return_value=self.version), self.assertRaises(FileExistsError):
            builder.build(runtime=self.runtime, runtime_sha256='', wheel=app, wheel_sha256='',
                          wheelhouse=kit, lock_sha256='', out=self.home)
        with self.assertRaisesRegex(ValueError, 'lock SHA-256'):
            builder._dependencies(kit, '0' * 64, roots.read_bytes())
        next(kit.glob('socksio*.whl')).write_bytes(b'tampered')
        with self.assertRaises(ValueError):
            builder._dependencies(kit, report['lock_sha256'], roots.read_bytes())

    def test_runtime_identity_and_pe_validation(self):
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            builder._runtime(self.runtime, '0' * 64, self.version)
        for changes in ({'python.exe': pe(dll=False, machine=0xaa64)}, {'pythonw.exe': pe(3, dll=False)},
                        {'python314.dll': pe(dll=False)}, {'python314.zip': zip_bytes({'../bad': b'x'})},
                        {'startup.py': b'bad'}, {'_socket.pyd': b''}):
            with self.subTest(files=list(changes)), self.assertRaises(ValueError):
                data = zip_bytes({**self.files, **changes})
                self.runtime.write_bytes(data)
                builder._runtime(self.runtime, builder._sha(data), self.version)
        with patch.object(sys, 'platform', 'darwin'), self.assertRaisesRegex(ValueError, 'Windows x64'):
            builder._host_python()

    def test_paths_hooks_and_collisions(self):
        link = zipfile.ZipInfo('link')
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        for path in ('../outside', '/root', 'a//file', r'a\file', 'C:/file', 'bad:stream',
                     'a/NUL.txt', 'a./b', 'a /b', 'COM1', 'AUX', 'sys.pth', 'lib.data/scripts/tool',
                     'proxy_workbench/extra.py', 'sitecustomize.py', link):
            with self.subTest(path=path), self.assertRaises(ValueError):
                builder._install({}, {'dep-1-py3-none-any.whl': zip_bytes({
                    path: b'bad', 'dep-1.dist-info/RECORD': b'fake'})}, 'application')
        for name in ('SHARED/X.py', 'shared', 'shared/x.py/subfile'):
            packages = {'one-1-py3-none-any.whl': zip_bytes({'shared/x.py': b'x', 'one-1.dist-info/RECORD': b''}),
                        'two-1-py3-none-any.whl': zip_bytes({name: b'y', 'two-1.dist-info/RECORD': b''})}
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, 'conflicting'):
                builder._install({}, packages, 'application')


if __name__ == '__main__':
    unittest.main()
